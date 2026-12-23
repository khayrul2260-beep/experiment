
from django.shortcuts import render
from django.http import JsonResponse
from django.views.decorators.http import require_POST
from django.contrib.auth.decorators import login_required
from .providers import get_sms_balance
from .models import SMSLog
from admin_dashboard.pagination import paginate_queryset

def sms_dashboard(request):

    sms_logs = (
        SMSLog.objects
        .select_related("order")
        .all()
        .order_by("-created_at")
    )

    total_sms = sms_logs.count()

    total_sent = sms_logs.filter(
        status__in=["sent", "delivered"]
    ).count()

    total_failed = sms_logs.filter(status="failed").count()

    total_pending = sms_logs.filter(status="pending").count()

    balance_data = get_sms_balance()

    current_balance = balance_data.get("balance")

    # Estimated remaining SMS based on ৳0.35 per SMS
    estimated_remaining_sms = (
        int(current_balance / 0.35)
        if current_balance is not None
        else None
    )

    pagination = paginate_queryset(
        request,
        sms_logs,
        per_page=20
    )

    context = {
        "total_sms": total_sms,
        "total_sent": total_sent,
        "total_failed": total_failed,
        "total_pending": total_pending,
        "sms_logs": pagination["page_obj"].object_list,
        "page_obj": pagination["page_obj"],
        "query_string": pagination["query_string"],
        "page_numbers": pagination["page_numbers"],

        "sms_balance": current_balance,
        "estimated_remaining_sms": estimated_remaining_sms,
        "sms_provider_connected": balance_data.get("success", False),
    }

    return render(
        request,
        "admin_dashboard/sms_dashboard.html",
        context
    )
@login_required
@require_POST
def manual_sms_send(request):
    recipient = request.POST.get("recipient", "").strip()
    message = request.POST.get("message", "").strip()

    if not recipient or not message:
        return JsonResponse({
            "success": False,
            "error": "Mobile number and message are required."
        }, status=400)

    recipient = recipient.replace(" ", "").replace("-", "")

    if recipient.startswith("+880"):
        recipient = recipient[1:]

    if recipient.startswith("01"):
        recipient = "88" + recipient

    if (
        len(recipient) != 13
        or not recipient.startswith("8801")
        or not recipient[4:].isdigit()
        or recipient[4] not in "3456789"
    ):
        return JsonResponse({
            "success": False,
            "error": "Please enter a valid Bangladeshi mobile number."
        }, status=400)

    if len(message) > 1000:
        return JsonResponse({
            "success": False,
            "error": "Message cannot exceed 1000 characters."
        }, status=400)

    from django.utils import timezone
    from .models import SMSLog
    from .providers import send_sms

    log = SMSLog.objects.create(
        event=SMSLog.EventType.MANUAL,
        recipient=recipient,
        message=message,
        status=SMSLog.Status.PENDING,
    )

    try:
        result = send_sms(
            recipient=recipient,
            message=message,
        )

        log.provider_response = str(result.get("response", ""))
        log.provider_message_id = result.get("message_id", "")

        if result.get("success"):
            log.status = SMSLog.Status.SENT
            log.sent_at = timezone.now()
            log.save()

            return JsonResponse({
                "success": True,
                "message": "SMS submitted successfully to the provider."
            })

        log.status = SMSLog.Status.FAILED
        log.error_message = result.get(
            "error", "SMS sending failed."
        )
        log.save()

        return JsonResponse({
            "success": False,
            "error": log.error_message
        }, status=502)

    except Exception:
        log.status = SMSLog.Status.FAILED
        log.error_message = "Unexpected error while sending SMS."
        log.save()

        return JsonResponse({
            "success": False,
            "error": log.error_message
        }, status=500)