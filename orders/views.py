import uuid
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from catalog.models import ProductSize
from cart.services import get_cart
from core.ratelimit import rate_limited
from promotions.models import Coupon
from store_settings.models import DeliveryZone, SiteSettings

from .forms import CheckoutForm
from .models import Order
from .services import OrderError, create_order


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


def checkout(request):
    items, source, cart = _checkout_items(request)
    if not items:
        messages.error(request, "Your cart is empty.")
        return redirect("catalog:list")
    subtotal = sum((s.unit_price * q for s, q in items), Decimal("0"))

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
                    district=form.cleaned_data["district"],
                    delivery_area=form.cleaned_data.get("delivery_area", ""),
                    delivery_address=form.cleaned_data["address"],
                    notes=form.cleaned_data.get("notes", ""),
                    payment_method=form.cleaned_data["payment_method"],
                    cart_items=items, coupon=coupon,
                    idempotency_key=form.cleaned_data["idempotency_key"],
                )
            except OrderError as exc:
                messages.error(request, str(exc))
                return render(request, "orders/checkout.html", _checkout_ctx(request, form, items, subtotal, source, cart))
            if source == "cart" and cart:
                cart.items.all().delete()
                cart.coupon = None
                cart.save(update_fields=["coupon"])
            else:
                request.session.pop("buy_now", None)
                if cart:  # remove bought item from cart if present
                    for size, _q in items:
                        cart.items.filter(product_size=size).delete()
            return redirect("orders:success", order_number=order.order_number)
    else:
        initial = {"idempotency_key": uuid.uuid4().hex, "payment_method": Order.PaymentMethod.COD}
        if request.user.is_authenticated:
            profile = getattr(request.user, "profile", None)
            initial.update({
                "full_name": getattr(profile, "full_name", "") or request.user.get_full_name(),
                "phone": getattr(profile, "phone", "") or request.user.phone,
                "email": request.user.email,
                "district": getattr(profile, "district", ""),
                "address": getattr(profile, "address", ""),
            })
            if cart and cart.coupon:
                initial["coupon_code"] = cart.coupon.code
        form = CheckoutForm(initial=initial)
    return render(request, "orders/checkout.html", _checkout_ctx(request, form, items, subtotal, source, cart))


def _checkout_ctx(request, form, items, subtotal, source, cart):
    code = form.cleaned_data.get("coupon_code", "") if request.method == "POST" else (cart.coupon.code if cart and cart.coupon else "")
    coupon = Coupon.objects.filter(code__iexact=code.strip()).first() if code else None
    discount = Decimal("0")
    if coupon:
        ok, _, discount = coupon.validate(subtotal, user=request.user if request.user.is_authenticated else None,
                                           email=(form.cleaned_data.get("email") if request.method == "POST" else (request.user.email if request.user.is_authenticated else "")) or "")
        if not ok:
            discount = Decimal("0")
    district = form.cleaned_data.get("district", "") if request.method == "POST" and form.is_valid() else ""
    zone = DeliveryZone.charge_for(district) if district else None
    delivery = zone.charge if zone else Decimal("0")
    site = SiteSettings.load()
    if site.free_shipping_threshold and (subtotal - discount) >= site.free_shipping_threshold:
        delivery = Decimal("0")
    return {"form": form, "items": items, "subtotal": subtotal, "discount": discount,
            "delivery_charge": delivery, "grand_total": subtotal - discount + delivery,
            "source": source, "delivery_zones": DeliveryZone.objects.filter(is_active=True)}


def order_success(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related("items"), order_number=order_number)
    return render(request, "orders/success.html", {"order": order})


def track_order(request):
    """Guest tracking: requires order number + checkout phone. Rate-limited. Generic errors."""
    if rate_limited(f"track:{request.META.get('REMOTE_ADDR','')}", 10, 600):
        messages.error(request, "Too many tracking attempts. Please try again later.")
        return render(request, "orders/track.html", {})
    if request.method == "POST":
        number = (request.POST.get("order_number") or "").strip().upper()
        phone = (request.POST.get("phone") or "").strip()
        order = Order.objects.filter(order_number__iexact=number).first()
        def norm(p):
            return "".join(ch for ch in (p or "") if ch.isdigit())
        if order and norm(order.customer_phone) == norm(phone) and norm(phone):
            token = signing.dumps({"order_number": order.order_number, "phone": norm(phone)})
            request.session["tracked_order"] = token
            return redirect("orders:tracked_detail", order_number=order.order_number)
        messages.error(request, "No order found matching that number and mobile number.")
        return redirect("orders:track")
    return render(request, "orders/track.html", {})


def tracked_detail(request, order_number):
    token = request.session.get("tracked_order")
    user_ok = request.user.is_authenticated and Order.objects.filter(order_number=order_number, user=request.user).exists()
    verified = False
    if token:
        try:
            data = signing.loads(token, max_age=60 * 60 * 2)
            order = Order.objects.filter(order_number__iexact=order_number).first()
            if order and data.get("order_number") == order.order_number:
                verified = True
        except Exception:
            verified = False
    if not (verified or user_ok):
        messages.error(request, "Please verify your order number and mobile number to view this order.")
        return redirect("orders:track")
    order = get_object_or_404(Order.objects.prefetch_related("items", "status_history"), order_number__iexact=order_number)
    return render(request, "orders/tracked_detail.html", {"order": order, "can_request_return": _can_return(order)})


def _can_return(order):
    if order.status == Order.Status.CANCELLED:
        return False
    site = SiteSettings.load()
    days = site.return_window_days or 7
    return (timezone.now() - order.created_at).days <= days


@login_required
def my_order_detail(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related("items", "status_history"), order_number=order_number, user=request.user)
    return render(request, "orders/tracked_detail.html", {"order": order, "can_request_return": _can_return(order)})


@login_required
@require_POST
def request_return(request, order_number):
    from returns.models import ReturnEvent, ReturnRequest
    order = get_object_or_404(Order, order_number=order_number, user=request.user)
    if not _can_return(order):
        messages.error(request, "This order is outside the return/exchange window.")
        return redirect("orders:detail", order_number=order_number)
    req = ReturnRequest.objects.create(
        order=order, user=request.user,
        request_type=request.POST.get("request_type", "return") if request.POST.get("request_type") in ("return", "exchange") else "return",
        reason=request.POST.get("reason") if request.POST.get("reason") in dict(ReturnRequest.Reason.choices) else "other",
        message=(request.POST.get("message") or "")[:2000],
        product_name=(request.POST.get("product_name") or "")[:200],
        quantity=max(1, int(request.POST.get("quantity", 1) or 1)) if str(request.POST.get("quantity", "1")).isdigit() else 1,
    )
    ReturnEvent.objects.create(request=req, status=req.status, note="Customer submitted request.", changed_by=request.user)
    messages.success(request, "Your return/exchange request was submitted. We will review it shortly.")
    return redirect("orders:detail", order_number=order_number)
