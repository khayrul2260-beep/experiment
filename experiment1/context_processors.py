from admin_dashboard.models import Category
from .models import *

def navbar_categories(request):

    categories = Category.objects.filter(
        is_active=True
    ).order_by("created_at")

    return {
        "navbar_categories": categories
    }


def navbar_cart_count(request):

    cart_count = 0


    # =====================================================
    # LOGGED-IN USER
    # =====================================================

    if request.user.is_authenticated:

        try:

            cart_count = (
                request.user.cart.total_items
            )

        except Cart.DoesNotExist:

            cart_count = 0


    # =====================================================
    # GUEST USER
    # =====================================================

    else:

        guest_cart = request.session.get(
            "guest_cart",
            {}
        )


        cart_count = sum(

            item.get(
                "quantity",
                0
            )

            for item in guest_cart.values()

        )


    return {

        "navbar_cart_count": cart_count

    }

def navbar_wishlist_count(request):

    wishlist_count = 0

    if request.user.is_authenticated:

        try:
            wishlist_count = request.user.wishlist.items.count()

        except Wishlist.DoesNotExist:
            wishlist_count = 0

    return {
        "navbar_wishlist_count": wishlist_count
    }


def wishlist_product_ids(request):

    product_ids = set()

    if request.user.is_authenticated:

        try:
            product_ids = set(
                request.user.wishlist.items.values_list(
                    "product_id",
                    flat=True
                )
            )

        except Wishlist.DoesNotExist:
            product_ids = set()

    return {
        "wishlist_product_ids": product_ids
    }


def navbar_notification_count(request):
    from datetime import timedelta
    from django.db.models import Q
    from django.utils import timezone
    from admin_dashboard.models import Notification, NotificationRecipient

    now = timezone.now()
    seven_days_ago = now - timedelta(days=7)

    active_notifications = Notification.objects.filter(
        is_active=True
    ).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )

    recent_notifications = active_notifications.filter(
        created_at__gte=seven_days_ago
    )

    if request.user.is_authenticated:
        unread_count = NotificationRecipient.objects.filter(
            customer=request.user,
            is_read=False,
            notification__in=recent_notifications
        ).count()

    else:
        guest_token = request.COOKIES.get(
            "safaloom_guest_notification_token"
        )

        if guest_token:
            existing_recipients = NotificationRecipient.objects.filter(
                guest_token=guest_token,
                customer__isnull=True,
                notification__in=recent_notifications
            )

            unread_existing = existing_recipients.filter(
                is_read=False
            ).count()

            existing_notification_ids = existing_recipients.values_list(
                "notification_id",
                flat=True
            )

            unseen_public = recent_notifications.filter(
                audience__in=["all", "guests"]
            ).exclude(
                id__in=existing_notification_ids
            ).count()

            unread_count = unread_existing + unseen_public

        else:
            unread_count = recent_notifications.filter(
                audience__in=["all", "guests"]
            ).count()

    return {
        "navbar_notification_count": unread_count
    }
