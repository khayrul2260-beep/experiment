from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.core import signing
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from cart.services import merge_guest_cart
from core.ratelimit import is_rate_limited, record_failure, reset_rate_limit
from core.safe_redirect import safe_referer

from .forms import AddressForm, LoginForm, ProfileForm, RegisterForm
from .models import Address, Notification, Profile, WishlistItem

User = get_user_model()


def _merge_session_wishlist(request, user):
    from .models import WishlistItem
    from catalog.models import Product
    for pid in request.session.get("wishlist", []):
        try:
            WishlistItem.objects.get_or_create(user=user, product_id=int(pid))
        except (ValueError, Product.DoesNotExist):
            continue
    request.session["wishlist"] = []


def register(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            if settings.EMAIL_VERIFICATION:
                token = signing.dumps({"uid": user.pk})
                user.is_active = False
                user.save(update_fields=["is_active"])
                from django.core.mail import send_mail
                from django.urls import reverse
                link = request.build_absolute_uri(reverse("accounts:verify_email", args=[token]))
                send_mail("Verify your SAFALOOM account", f"Welcome to SAFALOOM. Verify: {link}", settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)
                messages.success(request, "Account created. Please check your email to verify your account.")
                return redirect("accounts:login")
            from promotions.services import maybe_enroll_first_customers
            code = maybe_enroll_first_customers(user)
            guest_key = request.session.session_key
            login(request, user)
            merge_guest_cart(request, user, guest_session_key=guest_key)
            _merge_session_wishlist(request, user)
            messages.success(request, f"Welcome to SAFALOOM, {user.profile.full_name or ''}." + (f" Your promo code: {code}" if code else ""))
            return redirect("accounts:dashboard")
    else:
        form = RegisterForm()
    return render(request, "accounts/register.html", {"form": form, "google_enabled": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)})


def verify_email(request, token):
    try:
        data = signing.loads(token, max_age=60 * 60 * 24)
        user = User.objects.get(pk=data["uid"])
        user.is_active = True
        user.save(update_fields=["is_active"])
        messages.success(request, "Email verified. You can now log in.")
    except Exception:
        messages.error(request, "This verification link is invalid or expired.")
    return redirect("accounts:login")


def login_view(request):
    if request.user.is_authenticated:
        return redirect("accounts:dashboard")
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            email = form.cleaned_data["email"].lower()
            ip = request.META.get("REMOTE_ADDR", "")
            if is_rate_limited(f"login:{ip}:{email}", 8):
                messages.error(request, "Too many login attempts. Please try again later.")
                return render(request, "accounts/login.html", {"form": form, "google_enabled": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)})
            user = User.objects.filter(email__iexact=email).first()
            if user and user.is_active and user.check_password(form.cleaned_data["password"]):
                reset_rate_limit(f"login:{ip}:{email}")
                guest_key = request.session.session_key
                login(request, user)
                merge_guest_cart(request, user, guest_session_key=guest_key)
                _merge_session_wishlist(request, user)
                messages.success(request, "Welcome back.")
                nxt = request.GET.get("next") or request.POST.get("next") or ""
                if nxt and not nxt.startswith("http"):
                    return redirect(nxt)
                return redirect("dashboard:home" if user.is_staff_role else "accounts:dashboard")
            record_failure(f"login:{ip}:{email}", 900)
            messages.error(request, "Invalid email or password.")
    else:
        form = LoginForm()
    return render(request, "accounts/login.html", {"form": form, "next": request.GET.get("next", ""), "google_enabled": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)})


@require_POST
def logout_view(request):
    from django.contrib.auth import logout
    logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("core:home")


@login_required
def dashboard(request):
    orders_count = request.user.orders.count()
    return render(request, "accounts/dashboard.html", {"orders_count": orders_count})


@login_required
def profile_edit(request):
    profile, _ = Profile.objects.get_or_create(user=request.user)
    if request.method == "POST":
        form = ProfileForm(request.POST, instance=profile)
        address_form = AddressForm(request.POST)
        if form.is_valid():
            obj = form.save()
            request.user.phone = obj.phone
            request.user.save(update_fields=["phone"])
            messages.success(request, "Profile updated.")
            return redirect("accounts:profile")
    else:
        form, address_form = ProfileForm(instance=profile), AddressForm()
    return render(request, "accounts/profile.html", {"form": form, "address_form": address_form, "addresses": request.user.addresses.all()})


@login_required
def address_add(request):
    if request.method == "POST":
        form = AddressForm(request.POST)
        if form.is_valid():
            addr = form.save(commit=False)
            addr.user = request.user
            if addr.is_default:
                request.user.addresses.update(is_default=False)
            addr.save()
            messages.success(request, "Address saved.")
            return redirect("accounts:profile")
    return redirect("accounts:profile")


@login_required
@require_POST
def address_delete(request, pk):
    get_object_or_404(Address, pk=pk, user=request.user).delete()
    messages.success(request, "Address removed.")
    return redirect("accounts:profile")


@login_required
def my_orders(request):
    orders = request.user.orders.prefetch_related("items").all()
    return render(request, "accounts/my_orders.html", {"orders": orders})


@login_required
def password_change(request):
    if request.method == "POST":
        form = PasswordChangeForm(request.user, request.POST)
        if form.is_valid():
            user = form.save()
            update_session_auth_hash(request, user)
            messages.success(request, "Password changed.")
            return redirect("accounts:dashboard")
    else:
        form = PasswordChangeForm(request.user)
    return render(request, "accounts/password_change.html", {"form": form})


def wishlist(request):
    from .models import WishlistItem
    if request.user.is_authenticated:
        items = WishlistItem.objects.filter(user=request.user).select_related("product")
        products = [i.product for i in items]
    else:
        from catalog.models import Product
        products = Product.objects.filter(pk__in=request.session.get("wishlist", []))
    return render(request, "accounts/wishlist.html", {"products": products})


@require_POST
def wishlist_toggle(request):
    """POST product_id. Works for guests (session) and users (DB)."""
    from .models import WishlistItem
    from catalog.models import Product
    pid = request.POST.get("product_id")
    product = get_object_or_404(Product, pk=pid, is_active=True)
    if request.user.is_authenticated:
        obj, created = WishlistItem.objects.get_or_create(user=request.user, product=product)
        if not created:
            obj.delete()
            action = "removed"
        else:
            action = "added"
    else:
        wl = request.session.get("wishlist", [])
        if str(product.pk) in [str(x) for x in wl]:
            wl = [x for x in wl if str(x) != str(product.pk)]
            action = "removed"
        else:
            wl.append(product.pk)
            action = "added"
        request.session["wishlist"] = wl
    if request.headers.get("X-Requested-With") == "fetch":
        from django.http import JsonResponse
        return JsonResponse({"action": action, "wishlist_count": (WishlistItem.objects.filter(user=request.user).count() if request.user.is_authenticated else len(request.session.get("wishlist", [])))})
    return redirect(safe_referer(request, "accounts:wishlist"))


# -------------------- Notification Center --------------------

@login_required
def notification_list(request):
    """Notification history page with filters and pagination."""
    qs = (
        Notification.objects.filter(recipient=request.user)
        .select_related("recipient")
        .order_by("-created_at")
    )

    # Filters
    filter_type = request.GET.get("filter", "all")
    if filter_type == "unread":
        qs = qs.filter(is_read=False)
    elif filter_type == "read":
        qs = qs.filter(is_read=True)
    elif filter_type in dict(Notification.Type.choices):
        qs = qs.filter(notification_type=filter_type)

    paginator = Paginator(qs, 20)
    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    unread_count = Notification.objects.filter(recipient=request.user, is_read=False).count()

    context = {
        "page_obj": page_obj,
        "filter": filter_type,
        "unread_count": unread_count,
        "types": Notification.Type.choices,
    }
    return render(request, "accounts/notifications.html", context)


@login_required
@require_POST
def notification_read(request, pk):
    """Mark a single notification as read. Ownership enforced."""
    notification = get_object_or_404(Notification, pk=pk, recipient=request.user)
    notification.mark_read()
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": True, "read": True, "unread_count": Notification.objects.filter(recipient=request.user, is_read=False).count()})
    messages.success(request, "Notification marked as read.")
    return redirect("accounts:notifications")


@login_required
@require_POST
def notification_read_all(request):
    """Mark all of the user's unread notifications as read."""
    Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True, read_at=timezone.now())
    if request.headers.get("X-Requested-With") == "fetch":
        return JsonResponse({"ok": True, "read_all": True, "unread_count": 0})
    messages.success(request, "All notifications marked as read.")
    return redirect("accounts:notifications")


@login_required
def notification_count(request):
    """JSON endpoint: unread notification count for the current user."""
    count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    return JsonResponse({"unread_count": count})
