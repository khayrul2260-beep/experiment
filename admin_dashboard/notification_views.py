
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, Q
from django.views.decorators.http import require_POST
from datetime import timedelta
from django.utils import timezone
from .models import Notification, NotificationRecipient
from .pagination import paginate_queryset


User = get_user_model()


def notification_center(request):

    ninety_days_ago = timezone.now() - timedelta(days=90)

    notifications = Notification.objects.filter(
        created_at__gte=ninety_days_ago
    ).annotate(
        recipient_count=Count("recipients", distinct=True),
        read_count=Count(
            "recipients",
            filter=Q(recipients__is_read=True),
            distinct=True
        )
    ).order_by("-created_at")

    recipients = NotificationRecipient.objects.filter(
        notification__created_at__gte=ninety_days_ago
    )

    total_notifications = notifications.count()

    pagination = paginate_queryset(
        request,
        notifications,
        per_page=20
    )

    notifications = pagination["page_obj"].object_list

    context = {
        "page_title": "Notification Center",
        "notifications": notifications,
        "total_notifications": total_notifications,
        "total_recipients": recipients.count(),
        "unread_count": recipients.filter(
            is_read=False
        ).count(),
        "page_obj": pagination["page_obj"],
        "query_string": pagination["query_string"],
        "page_numbers": pagination["page_numbers"],
    }

    return render(
        request,
        "admin_dashboard/notification_center.html",
        context
    )

def create_notification(request):

    customers = User.objects.filter(
        is_active=True,
    ).order_by("username")

    if request.method == "POST":

        title = request.POST.get("title", "").strip()
        message = request.POST.get("message", "").strip()
        category = request.POST.get("category", "announcement")
        audience = request.POST.get("audience", "all")
        action_url = request.POST.get("action_url", "").strip()
        selected_ids = request.POST.getlist("customers")

        valid_categories = dict(Notification.CATEGORY_CHOICES)
        valid_audiences = dict(Notification.AUDIENCE_CHOICES)

        if not title or not message:
            messages.error(
                request,
                "Title and message are required."
            )
            return redirect("create_notification")

        if len(title) > 180 or len(action_url) > 500:
            messages.error(
                request,
                "Notification title or action link is too long."
            )
            return redirect("create_notification")

        if category not in valid_categories or audience not in valid_audiences:
            messages.error(
                request,
                "Invalid notification category or audience."
            )
            return redirect("create_notification")

        selected_customers = User.objects.none()

        if audience == "selected":

            try:
                selected_ids = list(set(int(pk) for pk in selected_ids))
            except (ValueError, TypeError):
                messages.error(
                    request,
                    "Invalid customer selection."
                )
                return redirect("create_notification")

            selected_customers = customers.filter(
                pk__in=selected_ids
            )

            if not selected_ids or selected_customers.count() != len(selected_ids):
                messages.error(
                    request,
                    "Please select valid customers."
                )
                return redirect("create_notification")

        try:
            with transaction.atomic():

                notification = Notification.objects.create(
                    title=title,
                    message=message,
                    category=category,
                    audience=audience,
                    action_url=action_url,
                    created_by=request.user
                )

                if audience in ["all", "registered"]:
                    recipient_customers = customers

                elif audience == "selected":
                    recipient_customers = selected_customers

                else:
                    recipient_customers = User.objects.none()

                NotificationRecipient.objects.bulk_create(
                    [
                        NotificationRecipient(
                            notification=notification,
                            customer=customer
                        )
                        for customer in recipient_customers
                    ],
                    batch_size=500,
                    ignore_conflicts=True
                )

        except Exception:
            messages.error(
                request,
                "Something went wrong while creating the notification."
            )
            return redirect("create_notification")

        if audience == "all":
            success_message = (
                "Notification created for registered customers "
                "and saved as a public broadcast for guests."
            )

        elif audience == "guests":
            success_message = (
                "Public notification broadcast created for guest visitors."
            )

        elif audience == "registered":
            success_message = (
                "Notification sent to all registered customers."
            )

        else:
            success_message = (
                "Notification sent to selected customers."
            )

        messages.success(request, success_message)

        return redirect("notification_center")

    context = {
        "page_title": "Create Notification",
        "categories": Notification.CATEGORY_CHOICES,
        "audiences": Notification.AUDIENCE_CHOICES,
        "customers": customers,
    }

    return render(
        request,
        "admin_dashboard/create_notification.html",
        context
    )


@require_POST
def delete_notification(request, notification_id):

    notification = get_object_or_404(
        Notification,
        id=notification_id
    )

    notification.delete()

    messages.success(
        request,
        "Notification deleted successfully."
    )

    return redirect("notification_center")
