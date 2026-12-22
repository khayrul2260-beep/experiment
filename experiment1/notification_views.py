
import secrets
from datetime import timedelta

from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.http import require_POST, require_GET
from django.http import JsonResponse
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.core.paginator import Paginator

from admin_dashboard.models import Notification, NotificationRecipient


GUEST_TOKEN_COOKIE = "safaloom_guest_notification_token"
GUEST_TOKEN_MAX_AGE = 60 * 60 * 24 * 365


def _get_guest_token(request):
    return request.COOKIES.get(GUEST_TOKEN_COOKIE)


def _get_active_notifications():
    now = timezone.now()

    thirty_days_ago = now - timedelta(days=30)
    ninety_days_ago = now - timedelta(days=90)

    return Notification.objects.filter(
        is_active=True
    ).filter(
        Q(expires_at__isnull=True) |
        Q(expires_at__gt=now)
    ).filter(
        (
            Q(
                category__in=["announcement", "system"],
                created_at__gte=thirty_days_ago
            )
        ) |
        (
            Q(
                category="offer",
                created_at__gte=thirty_days_ago
            )
        ) |
        (
            Q(
                category__in=[
                    "order",
                    "payment",
                    "return_exchange",
                    "message"
                ],
                created_at__gte=ninety_days_ago
            )
        )
    )


def _sync_guest_notifications(guest_token):
    public_notifications = _get_active_notifications().filter(
        audience__in=["all", "guests"]
    )

    existing_ids = NotificationRecipient.objects.filter(
        guest_token=guest_token
    ).values_list("notification_id", flat=True)

    new_notifications = public_notifications.exclude(
        id__in=existing_ids
    )

    NotificationRecipient.objects.bulk_create(
        [
            NotificationRecipient(
                notification=notification,
                guest_token=guest_token
            )
            for notification in new_notifications
        ],
        batch_size=500,
        ignore_conflicts=True
    )


def customer_notifications(request):

    guest_token = None
    create_guest_cookie = False

    if request.user.is_authenticated:
        recipients = NotificationRecipient.objects.filter(
            customer=request.user
        )

    else:
        guest_token = _get_guest_token(request)

        if not guest_token:
            guest_token = secrets.token_urlsafe(32)
            create_guest_cookie = True

        _sync_guest_notifications(guest_token)

        recipients = NotificationRecipient.objects.filter(
            guest_token=guest_token
        )

    recipients = recipients.filter(
        notification__in=_get_active_notifications()
    ).select_related(
        "notification"
    ).order_by(
        "-notification__created_at"
    )

    now = timezone.now()
    seven_days_ago = now - timedelta(days=7)

    total_notifications = recipients.count()

    unread_count = recipients.filter(
        is_read=False,
        notification__created_at__gte=seven_days_ago
    ).count()

    current_filter = request.GET.get("filter", "all")

    if current_filter not in ["all", "unread", "older"]:
        current_filter = "all"

    filtered_recipients = recipients

    if current_filter == "unread":
        filtered_recipients = filtered_recipients.filter(
            is_read=False
        )

    elif current_filter == "older":
        filtered_recipients = filtered_recipients.filter(
            notification__created_at__lt=seven_days_ago
        )

    paginator = Paginator(filtered_recipients, 20)

    page_obj = paginator.get_page(
        request.GET.get("page")
    )

    context = {
        "page_title": "Notifications",
        "notification_recipients": page_obj.object_list,
        "unread_count": unread_count,
        "total_notifications": total_notifications,
        "page_obj": page_obj,
        "current_filter": current_filter,
    }

    response = render(
        request,
        "customer/notifications/notification_center.html",
        context
    )

    if create_guest_cookie:
        response.set_cookie(
            GUEST_TOKEN_COOKIE,
            guest_token,
            max_age=GUEST_TOKEN_MAX_AGE,
            httponly=True,
            secure=request.is_secure(),
            samesite="Lax"
        )

    return response


@require_GET
def notification_poll(request):
    """
    Returns the latest unread count and notifications created
    after the browser's previous polling timestamp.
    """

    guest_token = None
    create_guest_cookie = False

    now = timezone.now()
    seven_days_ago = now - timedelta(days=7)

    active_notifications = _get_active_notifications()
    recent_notifications = active_notifications.filter(
        created_at__gte=seven_days_ago
    )

    if request.user.is_authenticated:

        recipients = NotificationRecipient.objects.filter(
            customer=request.user
        )

    else:

        guest_token = _get_guest_token(request)

        if not guest_token:
            guest_token = secrets.token_urlsafe(32)
            create_guest_cookie = True

        _sync_guest_notifications(guest_token)

        recipients = NotificationRecipient.objects.filter(
            guest_token=guest_token,
            customer__isnull=True
        )

    unread_count = recipients.filter(
        is_read=False,
        notification__in=recent_notifications
    ).count()

    # Only return notifications newer than the browser's last check.
    since_value = request.GET.get("since")
    since = parse_datetime(since_value) if since_value else None

    new_notifications = []

    if since and timezone.is_naive(since):
        since = timezone.make_aware(
            since,
            timezone.get_current_timezone()
        )

    if since:
        new_recipients = recipients.filter(
            notification__in=active_notifications,
            notification__created_at__gt=since
        ).select_related(
            "notification"
        ).order_by(
            "-notification__created_at"
        )[:5]

        new_notifications = [
            {
                "id": recipient.id,
                "title": recipient.notification.title,
                "message": recipient.notification.message,
                "category": recipient.notification.category,
                "action_url": recipient.notification.action_url or "",
                "created_at": recipient.notification.created_at.isoformat(),
            }
            for recipient in new_recipients
        ]

    response = JsonResponse({
        "unread_count": unread_count,
        "notifications": new_notifications,
        "server_time": now.isoformat(),
    })

    if create_guest_cookie:
        response.set_cookie(
            GUEST_TOKEN_COOKIE,
            guest_token,
            max_age=GUEST_TOKEN_MAX_AGE,
            httponly=True,
            secure=request.is_secure(),
            samesite="Lax"
        )

    return response


@require_POST
def mark_notification_read(request, recipient_id):

    if request.user.is_authenticated:
        recipient = get_object_or_404(
            NotificationRecipient,
            id=recipient_id,
            customer=request.user
        )

    else:
        guest_token = _get_guest_token(request)

        if not guest_token:
            return redirect("customer_notifications")

        recipient = get_object_or_404(
            NotificationRecipient,
            id=recipient_id,
            guest_token=guest_token,
            customer__isnull=True
        )

    if not recipient.is_read:
        recipient.is_read = True
        recipient.read_at = timezone.now()

        recipient.save(
            update_fields=["is_read", "read_at"]
        )

    return redirect("customer_notifications")


@require_POST
def mark_all_notifications_read(request):

    if request.user.is_authenticated:
        recipients = NotificationRecipient.objects.filter(
            customer=request.user,
            is_read=False
        )

    else:
        guest_token = _get_guest_token(request)

        if not guest_token:
            return redirect("customer_notifications")

        recipients = NotificationRecipient.objects.filter(
            guest_token=guest_token,
            customer__isnull=True,
            is_read=False
        )

    recipients.update(
        is_read=True,
        read_at=timezone.now()
    )

    return redirect("customer_notifications")
