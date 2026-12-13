import json
import uuid
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from catalog.models import ProductSize
from cart.services import get_cart
from core.ratelimit import is_rate_limited, record_failure, reset_rate_limit
from promotions.models import Coupon
from store_settings.models import DeliveryZone, DhakaLocality, Division, District, SiteSettings, Upazila

from .forms import CheckoutForm
from .models import Order
from .services import OrderError, create_order
from accounts.models import Address, Notification


def _checkout_items(request):
    """Returns (items=[(size,qty)], source, cart). Buy-Now takes precedence."""
    buy_now = request.session.get("buy_now")
    if buy_now:
        size = ProductSize.objects.filter(pk=buy_now.get("size_id"), is_active=True).select_related("product").first()
        if size:
            return [(size, int(buy_now.get("quantity", 1)))], "buy_now", None
    cart = get_cart(request)
    items = [(i.product_size, i.quantity) for i in cart.items_list if i.product_size.is_active]
    return items, "cart", cart


def _saved_address_for_user(user):
    """Return the latest valid saved shipping address for the user.

    Priority: default address first, then most recently created.
    Only active location references are considered valid.
    """
    if not user or not user.is_authenticated:
        return None
    return (
        Address.objects.filter(user=user)
        .select_related("division", "district_ref", "upazila", "dhaka_locality")
        .order_by("-is_default", "-created_at")
        .first()
    )


def _latest_valid_order_for_user(user):
    """Return the customer's latest successful (non-cancelled, non-failed) order."""
    if not user or not user.is_authenticated:
        return None
    return (
        Order.objects.filter(user=user)
        .exclude(status=Order.Status.CANCELLED)
        .exclude(payment_status=Order.PaymentStatus.FAILED)
        .select_related("division", "district_ref", "upazila", "dhaka_locality")
        .order_by("-created_at")
        .first()
    )


def _autofill_initial(request):
    """Build checkout form initial data from the best available source.

    Priority:
      1. Customer's latest valid saved shipping address.
      2. Customer's latest successful order shipping information.
      3. Customer profile information as fallback.
    """
    user = request.user if request.user.is_authenticated else None
    initial = {"idempotency_key": uuid.uuid4().hex, "payment_method": Order.PaymentMethod.COD}

    source = None
    saved_address = _saved_address_for_user(user)
    if saved_address:
        source = "address"
    else:
        latest_order = _latest_valid_order_for_user(user)
        if latest_order:
            source = "order"

    if source == "address" and saved_address:
        a = saved_address
        # Only auto-select an active locality/upazila; inactive ones are left
        # for the customer to choose manually.
        local_area_id = ""
        if a.dhaka_locality_id and a.dhaka_locality.is_active:
            local_area_id = "l:%d" % a.dhaka_locality_id
        elif a.upazila_id and a.upazila.is_active:
            local_area_id = "u:%d" % a.upazila_id
        initial.update({
            "full_name": a.full_name,
            "phone": a.phone,
            "email": request.user.email,
            "division": a.division,
            "district": a.district_ref,
            "local_area": local_area_id,
            "address": a.address,
            "_autofill_source": "address",
            "_autofill_division_id": str(a.division_id) if a.division_id else "",
            "_autofill_district_id": str(a.district_ref_id) if a.district_ref_id else "",
            "_autofill_local_area": local_area_id,
            "_autofill_address_id": a.pk,
        })
    elif source == "order" and latest_order:
        o = latest_order
        # Only auto-select an active locality/upazila.
        local_area_id = ""
        if o.dhaka_locality_id:
            try:
                loc = DhakaLocality.objects.get(pk=o.dhaka_locality_id)
                if loc.is_active:
                    local_area_id = "l:%d" % loc.pk
            except DhakaLocality.DoesNotExist:
                pass
        elif o.upazila_id:
            try:
                upa = Upazila.objects.get(pk=o.upazila_id)
                if upa.is_active:
                    local_area_id = "u:%d" % upa.pk
            except Upazila.DoesNotExist:
                pass
        initial.update({
            "full_name": o.customer_name,
            "phone": o.customer_phone,
            "email": o.customer_email or request.user.email,
            "division": o.division,
            "district": o.district_ref,
            "local_area": local_area_id,
            "address": o.delivery_address,
            "_autofill_source": "order",
            "_autofill_division_id": str(o.division_id) if o.division_id else "",
            "_autofill_district_id": str(o.district_ref_id) if o.district_ref_id else "",
            "_autofill_local_area": local_area_id,
        })
    elif user:
        profile = getattr(user, "profile", None)
        district_obj = None
        if profile and getattr(profile, "district", ""):
            district_obj = District.objects.filter(name__iexact=profile.district).first()
        initial.update({
            "full_name": getattr(profile, "full_name", "") or user.get_full_name(),
            "phone": getattr(profile, "phone", "") or user.phone,
            "email": user.email,
            "district": district_obj.pk if district_obj else "",
            "address": getattr(profile, "address", ""),
            "_autofill_source": "profile",
        })

    if cart_has_coupon := getattr(request, "_cart_coupon_code", None):
        initial["coupon_code"] = cart_has_coupon

    return initial, source


def checkout(request):
    items, source, cart = _checkout_items(request)
    if not items:
        messages.error(request, "Your cart is empty.")
        return redirect("catalog:list")
    subtotal = sum((s.unit_price * q for s, q in items), Decimal("0"))

    # Capture coupon code for initial data before form processing.
    request._cart_coupon_code = (cart.coupon.code if cart and cart.coupon else "")

    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            coupon = None
            code = (form.cleaned_data.get("coupon_code") or (cart.coupon.code if cart and cart.coupon else "") or "").strip().upper()
            if code:
                coupon = Coupon.objects.filter(code__iexact=code).first()
                if not coupon:
                    messages.error(request, "Coupon not found.")
                    return render(request, "orders/checkout.html", _checkout_ctx(request, form, items, subtotal, source, cart))
            try:
                order, created = create_order(
                    user=request.user,
                    customer_name=form.cleaned_data["full_name"],
                    customer_phone=form.cleaned_data["phone"],
                    customer_email=form.cleaned_data.get("email") or (request.user.email if request.user.is_authenticated else ""),
                    district=form.cleaned_data["district"].name if form.cleaned_data.get("district") else "",
                    delivery_area=form.cleaned_data.get("delivery_area", ""),
                    delivery_address=form.cleaned_data["address"],
                    notes=form.cleaned_data.get("notes", ""),
                    payment_method=form.cleaned_data["payment_method"],
                    cart_items=items, coupon=coupon,
                    idempotency_key=form.cleaned_data["idempotency_key"],
                    division=form.cleaned_data.get("division"),
                    district_ref=form.cleaned_data.get("district_ref"),
                    upazila=form.cleaned_data.get("upazila"),
                    dhaka_locality=form.cleaned_data.get("dhaka_locality"),
                )
            except OrderError as exc:
                # Order creation failed: do NOT save/update any address.
                messages.error(request, str(exc))
                return render(request, "orders/checkout.html", _checkout_ctx(request, form, items, subtotal, source, cart))

            # --- Save/update customer's default address only after successful order ---
            user = request.user if request.user.is_authenticated else None
            if user:
                try:
                    _persist_address_after_order(user, order, form.cleaned_data)
                except Exception as exc:
                    # Address persistence failed AFTER the order was already committed.
                    # Do not fail the checkout — the order succeeded. Log and warn
                    # the customer without claiming the address was saved.
                    import logging
                    logger = logging.getLogger(__name__)
                    logger.exception("Failed to persist saved address after successful order %s: %s",
                                     order.order_number, exc)
                    messages.warning(request,
                        "Your order was placed, but we couldn't update your saved address. "
                        "You can save it from your account page.")

            # --- Persistent notification for successful order placement ---
            # Runs after commit so the notification is never created for a rolled-back order.
            if user:
                def _notify_order_placed():
                    from django.utils import timezone as _tz
                    Notification.objects.create(
                        recipient=user,
                        notification_type=Notification.Type.ORDER,
                        title="Order Placed — %s" % order.order_number,
                        message="Your order %s has been placed successfully." % order.order_number,
                        target_url="/orders/my/{}/".format(order.order_number),
                        is_important=True,
                        dedupe_key="order:placed:%s" % order.order_number,
                    )
                transaction.on_commit(_notify_order_placed)

            if source == "cart" and cart:
                cart.items.all().delete()
                cart.coupon = None
                cart.save(update_fields=["coupon"])
            else:
                request.session.pop("buy_now", None)
                if cart:  # remove bought item from cart if present
                    for size, _q in items:
                        cart.items.filter(product_size=size).delete()
            request.session["tracked_order"] = _tracking_token(order)
            return redirect("orders:success", order_number=order.order_number)
    else:
        initial, autofill_source = _autofill_initial(request)
        form = CheckoutForm(initial=initial)
    return render(request, "orders/checkout.html", _checkout_ctx(request, form, items, subtotal, source, cart))


def _persist_address_after_order(user, order, cleaned):
    """Create or update the user's default shipping address from a successful order.

    Never creates duplicates: updates the existing default address if one exists,
    otherwise creates a new one and marks it default (demoting any prior default).
    """
    division = cleaned.get("division")
    district_ref = cleaned.get("district_ref")
    upazila = cleaned.get("upazila")
    dhaka_locality = cleaned.get("dhaka_locality")

    # Build legacy text fields for display fallback.
    district_name = district_ref.name if district_ref else (order.district or "")
    area_name = ""
    if upazila:
        area_name = upazila.name
    elif dhaka_locality:
        area_name = dhaka_locality.name

    existing_default = (
        Address.objects.filter(user=user, is_default=True)
        .select_for_update()
        .order_by("-created_at")
        .first()
    )

    if existing_default:
        existing_default.full_name = order.customer_name
        existing_default.phone = order.customer_phone
        existing_default.district = district_name
        existing_default.area = area_name
        existing_default.address = order.delivery_address
        existing_default.division = division
        existing_default.district_ref = district_ref
        existing_default.upazila = upazila
        existing_default.dhaka_locality = dhaka_locality
        existing_default.save()
    else:
        Address.objects.create(
            user=user,
            label="Home",
            full_name=order.customer_name,
            phone=order.customer_phone,
            district=district_name,
            area=area_name,
            address=order.delivery_address,
            is_default=True,
            division=division,
            district_ref=district_ref,
            upazila=upazila,
            dhaka_locality=dhaka_locality,
        )


def _checkout_ctx(request, form, items, subtotal, source, cart):
    code = form.cleaned_data.get("coupon_code", "") if request.method == "POST" else (cart.coupon.code if cart and cart.coupon else "")
    coupon = Coupon.objects.filter(code__iexact=code.strip()).first() if code else None
    discount = Decimal("0")
    if coupon:
        ok, _, discount = coupon.validate(subtotal, user=request.user if request.user.is_authenticated else None,
                                           email=(form.cleaned_data.get("email") if request.method == "POST" else (request.user.email if request.user.is_authenticated else "")) or "")
        if not ok:
            discount = Decimal("0")
    district_obj = None
    district_name = ""
    if request.method == "POST" and form.is_valid():
        district_obj = form.cleaned_data.get("district")
        district_name = district_obj.name if district_obj else ""
    elif request.method == "GET" and request.user.is_authenticated:
        profile = getattr(request.user, "profile", None)
        district_name = getattr(profile, "district", "") or ""
        if district_name:
            district_obj = District.objects.filter(name__iexact=district_name).first()
    zone = DeliveryZone.charge_for(district_name)  # falls back to Default zone
    delivery = zone.charge if zone else Decimal("0")
    site = SiteSettings.load()
    if site.free_shipping_threshold and (subtotal - discount) >= site.free_shipping_threshold:
        delivery = Decimal("0")
    zones = list(DeliveryZone.objects.filter(is_active=True).order_by("sort_order", "name"))
    zones_payload = {z.name.lower(): str(z.charge) for z in zones}
    default_zone = next((z for z in zones if z.is_default), zones[0] if zones else None)
    # Autofill context for JS: typed IDs and source so the frontend can restore
    # the dependent dropdowns without name-based matching.
    autofill_source = form.initial.get("_autofill_source", "") if form.initial else ""
    autofill = {
        "source": autofill_source,
        "division_id": form.initial.get("_autofill_division_id", "") if form.initial else "",
        "district_id": form.initial.get("_autofill_district_id", "") if form.initial else "",
        "local_area": form.initial.get("_autofill_local_area", "") if form.initial else "",
        "address_id": form.initial.get("_autofill_address_id", "") if form.initial else "",
    }
    return {"form": form, "items": items, "subtotal": subtotal, "discount": discount,
            "delivery_charge": delivery, "grand_total": subtotal - discount + delivery,
            "source": source, "delivery_zones": zones,
            "delivery_zones_json": json.dumps(zones_payload),
            "default_delivery_charge": str(default_zone.charge) if default_zone else "0",
            "free_shipping_threshold": str(site.free_shipping_threshold) if site.free_shipping_threshold else "",
            "divisions": Division.objects.filter(is_active=True),
            "dhaka_localities": DhakaLocality.objects.filter(is_active=True),
            "autofill": autofill,
            "autofill_json": json.dumps(autofill)}


def _norm_phone(p):
    return "".join(ch for ch in (p or "") if ch.isdigit())


def _tracking_token(order):
    return signing.dumps({"order_number": order.order_number, "phone": _norm_phone(order.customer_phone)})


def _token_verified_order(request, order_number):
    """Return the order only if the signed session token proves order# + mobile."""
    token = request.session.get("tracked_order")
    if not token:
        return None
    try:
        data = signing.loads(token, max_age=60 * 60 * 2)
    except Exception:
        return None
    order = Order.objects.filter(order_number__iexact=order_number).first()
    if not order:
        return None
    if data.get("order_number") == order.order_number and data.get("phone") == _norm_phone(order.customer_phone):
        return order
    return None


def order_success(request, order_number):
    # SECURITY: never expose order details from the public order number alone.
    # Requires either the signed token issued at checkout (proves mobile) or
    # being logged in as the order's owner.
    order = _token_verified_order(request, order_number)
    if order is None and request.user.is_authenticated:
        order = Order.objects.filter(order_number__iexact=order_number, user=request.user).first()
    if order is None:
        messages.error(request, "Please verify your order number and mobile number to view this order.")
        return redirect("orders:track")
    items = list(order.items.all())
    return render(request, "orders/success.html", {"order": order, "items": items})


def track_order(request):
    """Guest tracking: requires order number + checkout phone. Rate-limited. Generic errors.

    Only failed POST verification attempts are counted — ordinary GET page
    visits never consume the allowance.
    """
    key = f"track:{request.META.get('REMOTE_ADDR', '')}"
    if request.method == "POST":
        if is_rate_limited(key, 10):
            messages.error(request, "Too many tracking attempts. Please try again later.")
            return redirect("orders:track")
        number = (request.POST.get("order_number") or "").strip().upper()
        phone = (request.POST.get("phone") or "").strip()
        order = Order.objects.filter(order_number__iexact=number).first()
        if order and _norm_phone(phone) and _norm_phone(order.customer_phone) == _norm_phone(phone):
            reset_rate_limit(key)
            request.session["tracked_order"] = _tracking_token(order)
            return redirect("orders:tracked_detail", order_number=order.order_number)
        record_failure(key, 600)
        messages.error(request, "No order found matching that number and mobile number.")
        return redirect("orders:track")
    return render(request, "orders/track.html", {})


def tracked_detail(request, order_number):
    order = _token_verified_order(request, order_number)
    user_ok = False
    if order is None and request.user.is_authenticated:
        order = Order.objects.filter(order_number__iexact=order_number, user=request.user).select_related("division", "district_ref", "upazila", "dhaka_locality", "delivery_zone").prefetch_related("items", "status_history", "return_requests__events").first()
        user_ok = order is not None
    if order is None:
        messages.error(request, "Please verify your order number and mobile number to view this order.")
        return redirect("orders:track")
    if not user_ok:
        order = Order.objects.select_related("division", "district_ref", "upazila", "dhaka_locality", "delivery_zone").prefetch_related("items", "status_history", "return_requests__events").get(pk=order.pk)
    return render(request, "orders/tracked_detail.html", {"order": order, "can_request_return": _can_return(order)})


def _can_return(order):
    if order.status == Order.Status.CANCELLED:
        return False
    site = SiteSettings.load()
    days = site.return_window_days or 7
    return (timezone.now() - order.created_at).days <= days


@login_required
def my_order_detail(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related("items", "status_history", "return_requests__events", "division", "district_ref", "upazila", "dhaka_locality"), order_number=order_number, user=request.user)
    return render(request, "orders/tracked_detail.html", {"order": order, "can_request_return": _can_return(order)})


@login_required
@require_POST
def request_return(request, order_number):
    from returns.models import ReturnEvent, ReturnRequest
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    if not _can_return(order):
        messages.error(request, "This order is outside the return/exchange window.")
        return redirect("orders:detail", order_number=order_number)
    product_name = (request.POST.get("product_name") or "")[:200]
    active_statuses = [k for k in ReturnRequest.Status.values if k not in ("rejected", "completed", "cancelled", "refunded")]
    if product_name and ReturnRequest.objects.filter(order=order, status__in=active_statuses, product_name__iexact=product_name).exists():
        messages.error(request, "A request for this item is already being processed.")
        return redirect("orders:detail", order_number=order_number)
    _qty_raw = request.POST.get("quantity", "1")
    _qty = int(_qty_raw) if str(_qty_raw).isdigit() else 1
    if product_name:
        _ordered = order.items.filter(product_name__iexact=product_name).first()
        if _ordered and not (1 <= _qty <= _ordered.quantity):
            messages.error(request, "Quantity must be between 1 and the ordered quantity for this item.")
            return redirect("orders:detail", order_number=order_number)
    _size = None
    if product_name:
        _item = order.items.filter(product_name__iexact=product_name).select_related("product_size").first()
        _size = _item.product_size if _item else None
    _img = request.FILES.get("supporting_image")
    if _img is not None and not str(_img.name).lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        messages.error(request, "Supporting image must be JPG, PNG or WebP.")
        return redirect("orders:detail", order_number=order_number)
    req = ReturnRequest.objects.create(
        order=order, user=request.user,
        request_type=request.POST.get("request_type", "return") if request.POST.get("request_type") in ("return", "exchange") else "return",
        reason=request.POST.get("reason") if request.POST.get("reason") in dict(ReturnRequest.Reason.choices) else "other",
        message=(request.POST.get("message") or "")[:2000],
        product_name=(request.POST.get("product_name") or "")[:200],
        quantity=_qty,
        product_size=_size, supporting_image=_img,
    )
    ReturnEvent.objects.create(request=req, status=req.status, note="Customer submitted request.", changed_by=request.user)
    messages.success(request, "Your return/exchange request was submitted. We will review it shortly.")
    return redirect("orders:detail", order_number=order_number)
