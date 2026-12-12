from decimal import Decimal

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User as AppUser
from catalog.models import Category, Product, ProductImage, ProductSize
from core.models import ContactMessage, FAQ, HeroSlide, PromoBanner
from inventory.models import StockMovement
from orders.models import Order, OrderStatusHistory
from promotions.models import Coupon, PromotionCampaign
from returns.models import ReturnEvent, ReturnRequest
from reviews.models import Review
from store_settings.models import DeliveryZone, SiteSettings

from .forms import (CampaignForm, CategoryForm, CouponForm, DeliveryZoneForm,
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
    if new_status in dict(Order.Status.choices) and new_status != order.status:
        allowed = False
        if role in ("owner", "manager"):
            allowed = True
        elif role == "warehouse" and new_status in (Order.Status.PROCESSING, Order.Status.SHIPPED, Order.Status.DELIVERED):
            allowed = True
        elif role == "support" and new_status == Order.Status.CONFIRMED:
            allowed = True
        if allowed:
            order.status = new_status
        else:
            ignored.append(f"status->{new_status}")
    if new_payment in dict(Order.PaymentStatus.choices) and new_payment != order.payment_status:
        if role in ("owner", "manager"):
            order.payment_status = new_payment
        else:
            ignored.append(f"payment_status->{new_payment}")
    order.save()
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
            StockMovement.objects.create(product_size=size, product_name=size.product.name, size_label=size.size,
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
    if status in dict(ReturnRequest.Status.choices):
        req.status = status
        req.admin_note = request.POST.get("admin_note", req.admin_note)
        req.decided_by = request.user
        req.decided_at = timezone.now()
        req.save()
        ReturnEvent.objects.create(request=req, status=status, note=req.admin_note, changed_by=request.user)
        log_activity(request, "return.updated", str(req), status)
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
        form = DeliveryZoneForm(request.POST)
        if form.is_valid():
            form.save(); messages.success(request, "Delivery zone saved."); return redirect("dashboard:delivery")
    else:
        form = DeliveryZoneForm()
    return render(request, "dashboard/delivery.html", _ctx(request, zones=DeliveryZone.objects.all(), form=form))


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
