
from django.utils import timezone

from .models import SMSLog
from .messages import get_order_sms_message
from .providers import send_sms

def send_order_sms(order, event):
    """
    Send an order-related SMS and save its result.
    """

    log, created = SMSLog.objects.get_or_create(
        order=order,
        event=event,
        defaults={
            "recipient": order.phone,
            "message": get_order_sms_message(order, event),
        },
    )

    if not created and log.status in [
        SMSLog.Status.SENT,
        SMSLog.Status.DELIVERED,
    ]:
        return log

    log.recipient = order.phone
    log.message = get_order_sms_message(order, event)
    log.status = SMSLog.Status.PENDING
    log.error_message = ""
    log.save()

    try:
        result = send_sms(
            recipient=log.recipient,
            message=log.message,
        )

        log.provider_message_id = result.get("message_id", "")
        log.provider_response = str(result.get("response", ""))

        if result.get("success"):
            log.status = SMSLog.Status.SENT
            log.sent_at = timezone.now()
        else:
            log.status = SMSLog.Status.FAILED
            log.error_message = result.get(
                "error", "SMS sending failed."
            )

    except Exception as exc:
        log.status = SMSLog.Status.FAILED
        log.error_message = str(exc)

    log.save()

    return log