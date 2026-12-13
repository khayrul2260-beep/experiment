from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User as AppUser, Notification
from catalog.models import Category, Product, ProductImage, ProductSize
from core.models import ContactMessage, FAQ, HeroSlide, PromoBanner
from inventory.models import StockMovement
from orders.models import Order, OrderItem, OrderStatusHistory
from promotions.models import Coupon, PromotionCampaign
from returns.models import ReturnEvent, ReturnRequest
from reviews.models import Review
from store_settings.models import DeliveryRate, DhakaLocality, DeliveryZone, SiteSettings

from .forms import (BrandForm, CampaignForm, CategoryForm, CouponForm, DeliveryRateForm, DeliveryZoneForm,
                    FAQForm, HeroSlideForm, ProductForm, PromoBannerForm,
                    SiteSettingsForm, SizeFormSet, StockAdjustForm)
from .models import StaffActivityLog
from .permissions import allowed_sections, log_activity, require_section

User = get_user_model()


def _ctx(request, **kw):
    kw.setdefault("sections", allowed_sections(request.user))
    return kw


def home(request):
    if not request.user.is_authenticated:
        return redirect(f"/accounts/login/?next={request.path}")
    if not request.user.is_active or (not request.user.is_staff_role and not request.user.is_superuser):
        return redirect("accounts:dashboard")
    orders = Order.objects.all()
    site = SiteSettings.load()
    low_stock = ProductSize.objects.filter(stock__gt=0, stock__lte=site.low_stock_threshold, is_active=True).select_related("product")
    stats = {
        "total_orders": orders.count(),
        "total_revenue": orders.exclude(status=Order.Status.CANCELLED).aggregate(v=Sum("grand_total"))["v"] or Decimal("0"),
        "pending_orders": orders.filter(status=Order.Status.PENDING).count(),
        "delivered_orders": orders.filter(status=Order.Status.DELIVERED).count(),
        "total_customers": AppUser.objects.filter(role=AppUser.Role.CUSTOMER).count(),
        "total_products": Product.objects.count(),
        "low_stock_count": low_stock.count(),
    }
    sales = list(orders.exclude(status=Order.Status.CANCELLED).annotate(day=TruncDate("created_at")).values("day").annotate(total=Sum("grand_total"), count=Count("id")).order_by("-day")[:14][::-1])
    return render(request, "dashboard/home.html", _ctx(request, stats=stats, recent_orders=orders.select_related("user")[:10], low_stock=low_stock[:10], sales=sales))


# ---------- Products / Categories ----------
@require_section("products")
def product_list(request):
    q = request.GET.get("q", "")
    qs = Product.objects.select_related("category").prefetch_related("sizes").order_by("-created_at")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(sku__icontains=q) | Q(category__name__icontains=q))
    return render(request, "dashboard/products.html", _ctx(request, products=qs[:100], q=q))


@require_section("products")
def product_form(request, pk=None):
    product = get_object_or_404(Product, pk=pk) if pk else None
    if request.method == "POST":
        form = ProductForm(request.POST, instance=product)
        formset = SizeFormSet(request.POST, instance=product or Product())
        if form.is_valid() and formset.is_valid():
            obj = form.save()
            formset.instance = obj
            formset.save()
            # New images
            for img in request.FILES.getlist("product_images"):
                ProductImage.objects.create(product=obj, image=img, alt_text=obj.name)
            for img_id in request.POST.getlist("delete_images"):
                ProductImage.objects.filter(product=obj, pk=img_id).delete()
            # primary image selection
            primary_id = request.POST.get("primary_image")
            if primary_id:
                obj.images.update(is_primary=False)
                ProductImage.objects.filter(product=obj, pk=primary_id).update(is_primary=True)
            log_activity(request, "product.saved", obj.name)
            messages.success(request, "Product saved.")
            return redirect("dashboard:products")
    else:
        form = ProductForm(instance=product)
        formset = SizeFormSet(instance=product or Product())
    return render(request, "dashboard/product_form.html", _ctx(request, form=form, formset=formset, product=product))


@require_section("products")
@require_POST
def product_delete(request, pk):
    if request.user.role not in ("owner", "manager") and not request.user.is_superuser:
        messages.error(request, "Only Owner/Manager can delete products.")
        return redirect("dashboard:products")
    product = get_object_or_404(Product, pk=pk)
    log_activity(request, "product.deleted", product.name)
    product.is_active = False
    product.save(update_fields=["is_active"])  # soft-delete: preserves order snapshots
    messages.success(request, "Product deactivated (kept for order history).")
    return redirect("dashboard:products")


@require_section("categories")
def category_list(request):
    if request.method == "POST":
        form = CategoryForm(request.POST, request.FILES)
        if form.is_valid():
            form.save(); messages.success(request, "Category saved."); return redirect("dashboard:categories")
    else:
        form = CategoryForm()
    return render(request, "dashboard/categories.html", _ctx(request, categories=Category.objects.all(), form=form))


# ---------- Orders ----------
@require_section("orders")
def order_list(request):
    qs = Order.objects.select_related("user").prefetch_related("items")
    status = request.GET.get("status", "")
    q = request.GET.get("q", "")
    if status:
        qs = qs.filter(status=status)
    if q:
        qs = qs.filter(Q(order_number__icontains=q) | Q(customer_phone__icontains=q) | Q(customer_name__icontains=q) | Q(customer_email__icontains=q))
    return render(request, "dashboard/orders.html", _ctx(request, orders=qs[:200], status=status, q=q, statuses=Order.Status.choices))


@require_section("orders")
def order_detail(request, order_number):
    order = get_object_or_404(Order.objects.prefetch_related("items", "status_history"), order_number=order_number)
    return render(request, "dashboard/order_detail.html", _ctx(request, order=order, status_choices=Order.Status.choices, payment_choices=Order.PaymentStatus.choices))


@require_section("orders")
@require_POST
def order_update(request, order_number):
    """Role policy (server-enforced):
    - payment_status: owner/manager only (finance).
    - status cancelled: owner/manager only.
    - warehouse: fulfilment statuses (processing/shipped/delivered) + notes.
    - support: confirmed + notes only.
    Disallowed fields are ignored (not applied); the attempt is logged if it
    differed from the stored value.
    """
    order = get_object_or_404(Order, order_number=order_number)
    role = "owner" if request.user.is_superuser else request.user.role
    new_status = request.POST.get("status", "")
    new_payment = request.POST.get("payment_status", "")
    note = request.POST.get("note", "")
    ignored = []
    old_payment = None
    if new_status in dict(Order.Status.choices) and new_status != order.status:
        allowed = False
        if role in ("owner", "manager"):
            allowed = True
        elif role == "warehouse" and new_status in (Order.Status.PROCESSING, Order.Status.SHIPPED, Order.Status.DELIVERED):
            allowed = True
        elif role == "support" and new_status == Order.Status.CONFIRMED:
            allowed = True
        if allowed:
            was_status = order.status
            was_status_display = order.get_status_display()
            order.status = new_status
            if new_status == Order.Status.CANCELLED and was_status != Order.Status.CANCELLED:
                # Restore stock exactly once (status guard above) inside a
                # transaction with row locks + movement audit rows.
                with transaction.atomic():
                    order.save(update_fields=["status"])
                    for item in order.items.select_related("product_size").all():
                        size = item.product_size
                        if size is None:
                            continue
                        locked = ProductSize.objects.select_for_update().get(pk=size.pk)
                        locked.stock += item.quantity
                        locked.save(update_fields=["stock"])
                        StockMovement.objects.create(
                            product_size=locked, product_name=item.product_name, size_label=item.size_label,
                            reason=StockMovement.Reason.CANCEL, quantity_delta=item.quantity,
                            stock_after=locked.stock, reference=order.order_number,
                            note="Restored on cancellation.", created_by=request.user)
            else:
                order.save(update_fields=["status"])

            # Notify the customer of the order status change (after commit).
            def _notify_order_status_changed(order_=order, was_status_display_=was_status_display, new_status_=new_status):
                from accounts.models import Notification as _Notification
                _Notification.objects.create(
                    recipient=order_.user,
                    notification_type=_Notification.Type.ORDER,
                    title="Order Status Updated",
                    message=f"Your order {order_.order_number} status changed from {was_status_display_} to {order_.get_status_display()}.",
                    target_url="/orders/my/{}/".format(order_.order_number),
                    is_important=new_status_ in (Order.Status.DELIVERED, Order.Status.CANCELLED),
                    dedupe_key="order:status:%s:%s" % (order_.order_number, new_status_),
                )
            transaction.on_commit(_notify_order_status_changed)
        else:
            ignored.append(f"status->{new_status}")
    if new_payment in dict(Order.PaymentStatus.choices) and new_payment != order.payment_status:
        if role in ("owner", "manager"):
            old_payment = order.payment_status
            order.payment_status = new_payment
        else:
            ignored.append(f"payment_status->{new_payment}")
            old_payment = None
    order.save()

    # Notify the customer of payment status change (after commit).
    if old_payment is not None:
        def _notify_payment_status_changed(order_=order, old_payment_=old_payment, new_payment_=new_payment):
            from accounts.models import Notification as _Notification
            _Notification.objects.create(
                recipient=order_.user,
                notification_type=_Notification.Type.PAYMENT,
                title="Payment Status Updated",
                message=f"Your order {order_.order_number} payment status changed from {dict(Order.PaymentStatus.choices).get(old_payment_, old_payment_)} to {order_.get_payment_status_display()}.",
                target_url="/orders/my/{}/".format(order_.order_number),
                is_important=new_payment_ in (Order.PaymentStatus.FAILED, Order.PaymentStatus.REFUNDED),
                dedupe_key="order:payment:%s:%s" % (order_.order_number, new_payment_),
            )
        transaction.on_commit(_notify_payment_status_changed)
    OrderStatusHistory.objects.create(order=order, status=order.status, payment_status=order.payment_status,
                                      note=("Ignored disallowed change(s) for role "
                                            f"{role}: {', '.join(ignored)}. " if ignored else "") + note,
                                      changed_by=request.user)
    log_activity(request, "order.updated", order.order_number, f"{order.status}/{order.payment_status} ignored={ignored}")
    if ignored:
        messages.warning(request, "Some changes were ignored — your role cannot make them.")
    messages.success(request, "Order updated.")
    return redirect("dashboard:order_detail", order_number=order_number)


# ---------- Customers ----------
@require_section("customers")
def customer_list(request):
    q = request.GET.get("q", "")
    qs = AppUser.objects.filter(role=AppUser.Role.CUSTOMER).annotate(order_count=Count("orders"))
    if q:
        qs = qs.filter(Q(email__icontains=q) | Q(username__icontains=q) | Q(phone__icontains=q))
    return render(request, "dashboard/customers.html", _ctx(request, customers=qs[:200], q=q))


@require_section("customers")
def customer_detail(request, pk):
    qs = AppUser.objects.all() if (request.user.role in ("owner", "manager") or request.user.is_superuser) else AppUser.objects.filter(role=AppUser.Role.CUSTOMER)
    customer = get_object_or_404(qs, pk=pk)
    return render(request, "dashboard/customer_detail.html", _ctx(request, customer=customer, orders=customer.orders.prefetch_related("items")[:20]))


# ---------- Inventory ----------
@require_section("inventory")
def inventory_list(request):
    q = request.GET.get("q", "")
    qs = ProductSize.objects.select_related("product").filter(product__is_active=True)
    if q:
        qs = qs.filter(Q(product__name__icontains=q) | Q(size__icontains=q))
    site = SiteSettings.load()
    low = qs.filter(stock__lte=site.low_stock_threshold)
    return render(request, "dashboard/inventory.html", _ctx(request, sizes=qs[:300], low_stock=low, threshold=site.low_stock_threshold, q=q, movements=StockMovement.objects.select_related("product_size")[:30]))


@require_section("inventory")
@require_POST
def stock_adjust(request, pk):
    form = StockAdjustForm(request.POST)
    if form.is_valid():
        delta = form.cleaned_data["quantity"]
        with transaction.atomic():
            size = ProductSize.objects.select_for_update().select_related("product").get(pk=pk)
            if size.stock + delta < 0:
                messages.error(request, "Stock cannot go below zero.")
                return redirect("dashboard:inventory")
            size.stock += delta
            size.save(update_fields=["stock"])
            StockMovement.objects.create(product_size=size, product_name=size.product.name, size_label=size.label,
                                         reason=StockMovement.Reason.ADJUSTMENT, quantity_delta=delta, stock_after=size.stock,
                                         note=form.cleaned_data["note"], created_by=request.user)
        log_activity(request, "stock.adjusted", f"{size.product.name} {size.size}", f"{delta:+d}")
        messages.success(request, "Stock updated.")
    return redirect("dashboard:inventory")


# ---------- Coupons / Promotions ----------
def _coupon_form_view(request, pk=None):
    coupon = get_object_or_404(Coupon, pk=pk) if pk else None
    if request.method == "POST":
        form = CouponForm(request.POST, instance=coupon)
        if form.is_valid():
            form.save(); messages.success(request, "Coupon saved."); return redirect("dashboard:coupons")
    else:
        form = CouponForm(instance=coupon)
    return render(request, "dashboard/coupon_form.html", _ctx(request, form=form, coupon=coupon))


@require_section("coupons")
def coupon_list(request):
    return render(request, "dashboard/coupons.html", _ctx(request, coupons=Coupon.objects.all()))


@require_section("coupons")
def coupon_create(request):
    return _coupon_form_view(request)


@require_section("coupons")
def coupon_edit(request, pk):
    return _coupon_form_view(request, pk)


@require_section("promotions")
def promotion_list(request):
    if request.method == "POST":
        form = CampaignForm(request.POST)
        if form.is_valid():
            form.save(); messages.success(request, "Campaign saved."); return redirect("dashboard:promotions")
    else:
        form = CampaignForm()
    return render(request, "dashboard/promotions.html", _ctx(request, campaigns=PromotionCampaign.objects.all(), form=form))


# ---------- Reviews / Returns / Messages ----------
@require_section("reviews")
def review_list(request):
    qs = Review.objects.select_related("product", "user").order_by("-created_at")
    status = request.GET.get("status", "")
    if status == "pending":
        qs = qs.filter(is_approved=False)
    elif status == "approved":
        qs = qs.filter(is_approved=True)
    return render(request, "dashboard/reviews.html", _ctx(request, reviews=qs[:200]))


@require_section("reviews")
@require_POST
def review_moderate(request, pk):
    review = get_object_or_404(Review, pk=pk)
    action = request.POST.get("action")
    if action == "approve":
        review.is_approved = True; review.save(update_fields=["is_approved"]); log_activity(request, "review.approved", str(review))
    elif action == "reject":
        review.delete(); log_activity(request, "review.rejected", str(review))
    messages.success(request, "Review updated.")
    return redirect("dashboard:reviews")


@require_section("returns")
def return_list(request):
    return render(request, "dashboard/returns.html", _ctx(request, requests=ReturnRequest.objects.select_related("order", "user").prefetch_related("events")[:200], status_choices=ReturnRequest.Status.choices))


@require_section("returns")
@require_POST
def return_update(request, pk):
    req = get_object_or_404(ReturnRequest, pk=pk)
    status = request.POST.get("status", "")
    if status not in dict(ReturnRequest.Status.choices):
        messages.error(request, "Invalid status.")
        return redirect("dashboard:returns")
    if not req.can_transition_to(status):
        messages.error(request, f"Cannot move a {req.get_status_display()} request to {dict(ReturnRequest.Status.choices)[status]}.")
        return redirect("dashboard:returns")
    req.admin_note = request.POST.get("admin_note", req.admin_note)
    req.customer_note = request.POST.get("customer_note", req.customer_note)
    req.received_condition = request.POST.get("received_condition", req.received_condition)
    req.exchange_product_name = request.POST.get("exchange_product_name", req.exchange_product_name)
    refund_raw = (request.POST.get("refund_amount") or "").strip()
    if refund_raw:
        try:
            req.refund_amount = Decimal(refund_raw)
        except Exception:
            messages.error(request, "Invalid refund amount.")
            return redirect("dashboard:returns")
    req.refund_method = request.POST.get("refund_method", req.refund_method)
    was = req.status
    req.status = status
    req.decided_by = request.user
    req.decided_at = timezone.now()
    with transaction.atomic():
        req.save()
        # Restock ONLY on inspected completion, never on approval/receipt.
        if was != ReturnRequest.Status.COMPLETED and status == ReturnRequest.Status.COMPLETED and request.POST.get("restock") and req.product_size_id:
            size = ProductSize.objects.select_for_update().select_related("product").get(pk=req.product_size_id)
            size.stock += req.quantity
            size.save(update_fields=["stock"])
            StockMovement.objects.create(
                product_size=size, product_name=req.product_name or size.product.name, size_label=size.label,
                reason=StockMovement.Reason.RETURN, quantity_delta=req.quantity, stock_after=size.stock,
                reference=req.order.order_number, note="Inspected return restocked.", created_by=request.user)
        ReturnEvent.objects.create(request=req, status=status,
                                   note=(req.customer_note or req.admin_note), changed_by=request.user)
        # Notify the customer of return status change (after commit).
        if was != status and req.user_id:
            def _notify_return_status_changed(req_=req, was_=was, status_=status):
                from accounts.models import Notification as _Notification
                _Notification.objects.create(
                    recipient=req_.user,
                    notification_type=_Notification.Type.ACCOUNT,
                    title="Return/Exchange Status Updated",
                    message=f"Your return/exchange request for order {req_.order.order_number} status changed from {dict(ReturnRequest.Status.choices).get(was_, was_)} to {req_.get_status_display()}.",
                    target_url="/orders/my/{}/".format(req_.order.order_number),
                    is_important=status_ in (ReturnRequest.Status.REFUNDED, ReturnRequest.Status.REJECTED, ReturnRequest.Status.COMPLETED),
                    dedupe_key="return:status:%s:%s" % (req_.order.order_number, status_),
                )
            transaction.on_commit(_notify_return_status_changed)
    log_activity(request, "return.updated", str(req), f"{was}->{status}")
    messages.success(request, "Return request updated.")
    return redirect("dashboard:returns")


@require_section("messages")
def message_list(request):
    qs = ContactMessage.objects.all()
    if request.GET.get("unread"):
        qs = qs.filter(is_read=False)
    return render(request, "dashboard/messages.html", _ctx(request, messages_list=qs[:100]))


@require_section("messages")
@require_POST
def message_read(request, pk):
    msg = get_object_or_404(ContactMessage, pk=pk)
    msg.is_read = True; msg.save(update_fields=["is_read"])
    return redirect("dashboard:messages")


# ---------- Homepage / Delivery / Settings / Reports / Staff / Logs ----------
@require_section("homepage")
def homepage_manage(request):
    hero_form = HeroSlideForm(request.POST or None, request.FILES or None)
    promo_form = PromoBannerForm(request.POST or None)
    faq_form = FAQForm(request.POST or None)
    if request.method == "POST":
        kind = request.POST.get("kind")
        if kind == "hero" and hero_form.is_valid():
            hero_form.save(); messages.success(request, "Hero slide saved."); return redirect("dashboard:homepage")
        if kind == "promo" and promo_form.is_valid():
            promo_form.save(); messages.success(request, "Promo banner saved."); return redirect("dashboard:homepage")
        if kind == "faq" and faq_form.is_valid():
            faq_form.save(); messages.success(request, "FAQ saved."); return redirect("dashboard:homepage")
    from store_settings.models import SiteSettings as SS
    return render(request, "dashboard/homepage.html", _ctx(request, hero_form=hero_form, promo_form=promo_form, faq_form=faq_form,
                                                          heroes=HeroSlide.objects.all(), promos=PromoBanner.objects.all(), faqs=FAQ.objects.all()))


@require_section("delivery")
def delivery_manage(request):
    if request.method == "POST":
        kind = request.POST.get("kind", "zone")
        if kind == "rate":
            form = DeliveryRateForm(request.POST)
            if form.is_valid():
                form.save(); messages.success(request, "Delivery rate saved.")
                return redirect("dashboard:delivery")
            messages.error(request, "Please check the delivery rate form.")
        elif kind == "locality":
            loc_id = request.POST.get("locality_id", "")
            loc = DhakaLocality.objects.filter(pk=loc_id).first() if str(loc_id).isdigit() else None
            if loc:
                loc.is_active = not loc.is_active
                loc.save(update_fields=["is_active"])
                messages.success(request, f"Locality {loc.name} {'enabled' if loc.is_active else 'disabled'}.")
            return redirect("dashboard:delivery")
        else:
            form = DeliveryZoneForm(request.POST)
            if form.is_valid():
                form.save(); messages.success(request, "Delivery zone saved."); return redirect("dashboard:delivery")
    zone_form = DeliveryZoneForm()
    rate_form = DeliveryRateForm()
    return render(request, "dashboard/delivery.html", _ctx(
        request, zones=DeliveryZone.objects.all(), form=zone_form, rate_form=rate_form,
        rates=DeliveryRate.objects.select_related("locality", "upazila", "district")[:100],
        localities=DhakaLocality.objects.all()[:120]))


@require_section("settings")
def settings_manage(request):
    if request.user.role != "owner" and not request.user.is_superuser:
        messages.error(request, "Only the Owner can change store settings."); return redirect("dashboard:home")
    site = SiteSettings.load()
    if request.method == "POST":
        form = SiteSettingsForm(request.POST, instance=site)
        if form.is_valid():
            form.save(); log_activity(request, "settings.updated", "SiteSettings"); messages.success(request, "Settings saved."); return redirect("dashboard:settings")
    else:
        form = SiteSettingsForm(instance=site)
    return render(request, "dashboard/settings.html", _ctx(request, form=form))


@require_section("reports")
def reports(request):
    orders = Order.objects.exclude(status=Order.Status.CANCELLED)
    by_status = orders.values("status").annotate(count=Count("id"), total=Sum("grand_total"))
    by_payment = orders.values("payment_status").annotate(count=Count("id"))
    top_products = {}
    from orders.models import OrderItem
    for row in OrderItem.objects.values("product_name").annotate(qty=Sum("quantity"), revenue=Sum("line_total")).order_by("-qty")[:10]:
        top_products[row["product_name"]] = row
    daily = list(orders.annotate(day=TruncDate("created_at")).values("day").annotate(total=Sum("grand_total"), count=Count("id")).order_by("-day")[:30])
    return render(request, "dashboard/reports.html", _ctx(request, by_status=by_status, by_payment=by_payment, top_products=top_products, daily=daily,
                                                          revenue=orders.aggregate(v=Sum("grand_total"))["v"] or Decimal("0")))


@require_section("brands")
def brand_list(request):
    if request.method == "POST":
        form = BrandForm(request.POST, request.FILES)
        if form.is_valid():
            form.save(); messages.success(request, "Brand saved."); return redirect("dashboard:brands")
    else:
        form = BrandForm()
    from catalog.models import Brand as BrandModel
    return render(request, "dashboard/brands.html", _ctx(request, brands=BrandModel.objects.all(), form=form))


@require_section("analytics")
def analytics(request):
    """Real-data analytics. Revenue = grand_total of non-cancelled orders
    (grand_total already = subtotal - discount + delivery). Gross sales,
    discounts and delivery are shown as separate components; refunds are
    ReturnRequest.refund_amount sums; profit uses OrderItem.unit_cost
    snapshots (rows without a snapshot contribute 0 to COGS and are counted).
    Periods are Asia/Dhaka calendar periods; comparison = immediately
    preceding period of equal length."""
    from datetime import timedelta
    from django.utils import timezone as dj_tz
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Asia/Dhaka")
    today = dj_tz.now().astimezone(tz).date()
    preset = request.GET.get("preset", "last_30")
    custom_start = request.GET.get("start", "")
    custom_end = request.GET.get("end", "")
    if preset == "previous_day":
        start = end = today - timedelta(days=1)
    elif preset == "previous_week":
        monday = today - timedelta(days=today.weekday() + 7)
        start, end = monday, monday + timedelta(days=6)
    elif preset == "previous_month":
        first = today.replace(day=1)
        end = first - timedelta(days=1)
        start = end.replace(day=1)
    elif preset == "previous_year":
        start, end = today.replace(year=today.year - 1, month=1, day=1), today.replace(year=today.year - 1, month=12, day=31)
    elif preset == "custom" and custom_start and custom_end:
        try:
            from datetime import date as _d
            start = _d.fromisoformat(custom_start); end = _d.fromisoformat(custom_end)
        except ValueError:
            start, end = today - timedelta(days=29), today
        if end < start:
            start, end = end, start
    elif preset == "today":
        start = end = today
    else:
        preset = "last_30"
        start, end = today - timedelta(days=29), today
    length_days = (end - start).days + 1
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=length_days - 1)

    def window(s_, e_):
        from datetime import datetime, time as _time
        lo = dj_tz.make_aware(datetime.combine(s_, _time.min), tz)
        hi = dj_tz.make_aware(datetime.combine(e_ + timedelta(days=1), _time.min), tz)
        return Order.objects.filter(created_at__gte=lo, created_at__lt=hi)

    def metrics(qs):
        live = qs.exclude(status=Order.Status.CANCELLED)
        agg = live.aggregate(revenue=Sum("grand_total"), gross=Sum("subtotal"), discounts=Sum("discount"), delivery=Sum("delivery_charge"), count=Count("id"))
        items_qs = OrderItem.objects.filter(order__in=live)
        products_sold = items_qs.aggregate(v=Sum("quantity"))["v"] or 0
        # COGS via unit_cost snapshot: sum(unit_cost * quantity) where present.
        cogs_qs = items_qs.exclude(unit_cost__isnull=True)
        cogs_total = sum((i.unit_cost * i.quantity for i in cogs_qs.iterator()), Decimal("0"))
        missing_cost = cogs_qs.count() == 0 and items_qs.exists()
        return {
            "revenue": agg["revenue"] or Decimal("0"), "gross": agg["gross"] or Decimal("0"),
            "discounts": agg["discounts"] or Decimal("0"), "delivery": agg["delivery"] or Decimal("0"),
            "orders": agg["count"] or 0, "products_sold": products_sold,
            "aov": ((agg["revenue"] or Decimal("0")) / agg["count"]) if agg["count"] else Decimal("0"),
            "cogs": cogs_total, "profit": (agg["revenue"] or Decimal("0")) - cogs_total if not missing_cost else None,
        }

    cur_qs, prev_qs = window(start, end), window(prev_start, prev_end)
    cur, prev = metrics(cur_qs), metrics(prev_qs)
    def pct(a_, b_):
        try:
            return round(float((a_ - b_) / b_ * 100), 1) if b_ else None
        except Exception:
            return None
    cur["revenue_change"] = pct(cur["revenue"], prev["revenue"])
    cur["orders_change"] = pct(Decimal(cur["orders"]), Decimal(prev["orders"]))
    live = cur_qs.exclude(status=Order.Status.CANCELLED)
    by_status = list(cur_qs.values("status").annotate(count=Count("id")))
    status_counts = {r["status"]: r["count"] for r in by_status}
    for st, _label in Order.Status.choices:
        status_counts.setdefault(st, 0)
    daily = list(live.annotate(day=TruncDate("created_at", tzinfo=tz)).values("day").annotate(total=Sum("grand_total"), count=Count("id")).order_by("day"))
    daily_map = {str(d["day"]): d for d in daily}
    series, day_i = [], start
    while day_i <= end:
        row = daily_map.get(str(day_i), {"total": Decimal("0"), "count": 0})
        series.append({"day": day_i.isoformat(), "total": row["total"], "count": row["count"]})
        day_i += timedelta(days=1)
    max_total = max((float(x["total"]) for x in series), default=0) or 1
    max_count = max((x["count"] for x in series), default=0) or 1
    for x in series:
        x["total_pct"] = round(float(x["total"]) / max_total * 100)
        x["count_pct"] = round(x["count"] / max_count * 100)
    n = max(len(series) - 1, 1)
    revenue_points = " ".join(f"{i * 700 / n:.1f},{200 - x['total_pct'] * 1.9:.1f}" for i, x in enumerate(series))
    orders_points = " ".join(f"{i * 700 / n:.1f},{200 - x['count_pct'] * 1.9:.1f}" for i, x in enumerate(series))
    top_products = list(OrderItem.objects.filter(order__in=live).values("product_name").annotate(qty=Sum("quantity"), revenue=Sum("line_total")).order_by("-qty")[:8])
    top_categories = list(OrderItem.objects.filter(order__in=live, product__isnull=False).values("product__category__name").annotate(qty=Sum("quantity"), revenue=Sum("line_total")).order_by("-revenue")[:8])
    from datetime import datetime, time as _time
    _lo = dj_tz.make_aware(datetime.combine(start, _time.min), tz)
    _hi = dj_tz.make_aware(datetime.combine(end + timedelta(days=1), _time.min), tz)
    new_customers = AppUser.objects.filter(role=AppUser.Role.CUSTOMER, date_joined__gte=_lo, date_joined__lt=_hi).count()
    total_customers = AppUser.objects.filter(role=AppUser.Role.CUSTOMER).count()
    returned_orders = ReturnRequest.objects.filter(created_at__gte=_lo, created_at__lt=_hi).count()
    refunds = ReturnRequest.objects.filter(status=ReturnRequest.Status.REFUNDED, created_at__gte=_lo, created_at__lt=_hi).aggregate(v=Sum("refund_amount"))["v"] or Decimal("0")
    return render(request, "dashboard/analytics.html", _ctx(
        request, preset=preset, start=start, end=end, prev_start=prev_start, prev_end=prev_end,
        custom_start=custom_start, custom_end=custom_end, metrics=cur, prev_metrics=prev,
        status_counts=status_counts, status_choices=Order.Status.choices, series=series,
        revenue_points=revenue_points, orders_points=orders_points,
        top_products=top_products, top_categories=top_categories, new_customers=new_customers,
        total_customers=total_customers, returned_orders=returned_orders, refunds=refunds))


@require_section("staff")
def staff_list(request):
    if request.user.role != "owner" and not request.user.is_superuser:
        messages.error(request, "Only the Owner can manage staff."); return redirect("dashboard:home")
    if request.method == "POST":
        email = (request.POST.get("email") or "").lower().strip()
        role = request.POST.get("role", "support")
        user = AppUser.objects.filter(email__iexact=email).first()
        if user and role in dict(AppUser.Role.choices):
            if user.pk == request.user.pk and role != "owner" and request.user.role == "owner":
                messages.error(request, "Owners cannot demote themselves. Ask another owner.")
                return redirect("dashboard:staff")
            if user.role == "owner" and role != "owner" and not AppUser.objects.filter(role="owner", is_active=True).exclude(pk=user.pk).exists() and not AppUser.objects.filter(is_superuser=True, is_active=True).exclude(pk=user.pk).exists():
                messages.error(request, "Cannot demote the last active owner.")
                return redirect("dashboard:staff")
            user.role = role
            # Django-admin (is_staff) access is reserved for owner/manager;
            # support/warehouse use only the custom dashboard.
            user.is_staff = role in ("owner", "manager")
            user.save()
            log_activity(request, "staff.role_changed", email, role)
            messages.success(request, f"{email} is now {role}.")
        else:
            messages.error(request, "User not found or invalid role.")
        return redirect("dashboard:staff")
    return render(request, "dashboard/staff.html", _ctx(request, staff=AppUser.objects.exclude(role="customer").order_by("role", "email"), roles=AppUser.Role.choices))


@require_section("logs")
def activity_logs(request):
    return render(request, "dashboard/logs.html", _ctx(request, logs=StaffActivityLog.objects.select_related("user")[:200]))
