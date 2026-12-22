from django.shortcuts import render, get_object_or_404
from django.utils import timezone

from .models import StaffNotificationRecipient


def staff_notification_center(request):

    recipients = (
        StaffNotificationRecipient.objects
        .filter(
            staff=request.user,
            notification__is_active=True
        )
        .select_related(
            "notification",
            "notification__contact_message"
        )
        .order_by("-created_at")
    )

    context = {
        "page_title": "Staff Notifications",
        "notifications": recipients,
        "total_notifications": recipients.count(),
        "unread_count": recipients.filter(
            is_read=False
        ).count(),
    }

    return render(
        request,
        "admin_dashboard/staff_notification_center.html",
        context
    )


def staff_notification_detail(request, recipient_id):

    recipient = get_object_or_404(
        StaffNotificationRecipient.objects.select_related(
            "notification",
            "notification__contact_message"
        ),
        id=recipient_id,
        staff=request.user,
        notification__is_active=True
    )

    if not recipient.is_read:

        recipient.is_read = True
        recipient.read_at = timezone.now()

        recipient.save(
            update_fields=["is_read", "read_at"]
        )

    context = {
        "page_title": "Notification Details",
        "recipient": recipient,
        "contact_message": recipient.notification.contact_message,
    }

    return render(
        request,
        "admin_dashboard/staff_notification_detail.html",
        context
    )