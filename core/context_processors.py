from store_settings.models import SiteSettings

from cart.services import get_cart

from accounts.models import Notification


def site_settings(request):
    try:
        settings_obj = SiteSettings.load()
    except Exception:
        settings_obj = None
    return {"site": settings_obj}


def cart_counts(request):
    count = 0
    wishlist_count = 0
    try:
        if hasattr(request, "user"):
            if request.user.is_authenticated:
                from accounts.models import WishlistItem
                wishlist_count = WishlistItem.objects.filter(user=request.user).count()
            else:
                wishlist_count = len(request.session.get("wishlist", []))
            count = get_cart(request).total_quantity
    except Exception:
        pass
    return {"cart_count": count, "wishlist_count": wishlist_count}


def notification_count(request):
    """Unread notification count for the header badge (authenticated users only)."""
    count = 0
    try:
        if hasattr(request, "user") and request.user.is_authenticated:
            count = Notification.objects.filter(recipient=request.user, is_read=False).count()
    except Exception:
        pass
    return {"unread_notification_count": count}


def nav_categories(request):
    try:
        from catalog.models import Category
        cats = list(Category.objects.filter(is_active=True).order_by("sort_order", "name")[:20])
    except Exception:
        cats = []
    return {"nav_categories": cats}
