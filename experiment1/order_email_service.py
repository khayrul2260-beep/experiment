import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


def send_order_received_email(order):

    if not order.email:
        return False

    try:
        context = {
            "order": order,
            "order_items": order.items.all(),
        }

        subject = "Your SAFALOOM Order Confirmation"

        text_content = render_to_string(
            "emails/order_received.txt",
            context
        )

        html_content = render_to_string(
            "emails/order_received.html",
            context
        )

        email = EmailMultiAlternatives(
            subject=subject,
            body=text_content,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[order.email],
        )

        email.attach_alternative(html_content, "text/html")

        email.send(fail_silently=False)

        return True

    except Exception:
        logger.exception(
            "Failed to send order received email for %s",
            order.order_number
        )
        return False