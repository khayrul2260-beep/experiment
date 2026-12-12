from django.db import transaction

from .models import Cart


def _get_session_key(request):
    if not request.session.session_key:
        request.session.create()
    return request.session.session_key


def get_cart(request):
    """Return current cart (authenticated or guest session cart)."""
    if request.user.is_authenticated:
        cart, _ = Cart.objects.get_or_create(user=request.user)
        return cart
    key = _get_session_key(request)
    cart, _ = Cart.objects.get_or_create(session_key=key, user__isnull=True)
    return cart


def merge_guest_cart(request, user, guest_session_key=None):
    """Merge session guest cart into user cart on login/register. Validates stock, caps quantities.

    Callers MUST capture `guest_session_key` BEFORE calling login(), because
    login() rotates the session key and the guest cart row is keyed by the
    pre-login key.
    """
    key = guest_session_key or request.session.session_key
    if not key:
        return
    guest_qs = Cart.objects.filter(session_key=key, user__isnull=True)
    if not guest_qs.exists():
        return
    guest = guest_qs.first()
    user_cart, _ = Cart.objects.get_or_create(user=user)
    with transaction.atomic():
        for item in guest.items.select_related("product_size", "product"):
            size = item.product_size
            if not size.is_active or not size.is_in_stock:
                continue
            qty = min(item.quantity, size.stock)
            if qty <= 0:
                continue
            existing = user_cart.items.filter(product_size=size).first()
            if existing:
                existing.quantity = min(existing.quantity + qty, size.stock)
                existing.save(update_fields=["quantity"])
            else:
                user_cart.items.create(product=item.product, product_size=size, quantity=qty)
        if guest.coupon and not user_cart.coupon:
            user_cart.coupon = guest.coupon
            user_cart.save(update_fields=["coupon"])
        guest.items.all().delete()
        guest.delete()
