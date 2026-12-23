from django.db import models

class SMSLog(models.Model):
    class EventType(models.TextChoices):
        ORDER_PLACED = "order_placed", "Order Placed"
        ORDER_DELIVERED = "order_delivered", "Order Delivered"
        MANUAL = "manual", "Manual SMS"
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SENT = "sent", "Sent"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"

    order = models.ForeignKey(
        "experiment1.Order",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="sms_logs"
    )

    event = models.CharField(
        max_length=30,
        choices=EventType.choices
    )

    recipient = models.CharField(max_length=20)

    message = models.TextField()

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )

    provider_message_id = models.CharField(
        max_length=150,
        blank=True,
        null=True
    )

    provider_response = models.TextField(blank=True)

    error_message = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    updated_at = models.DateTimeField(auto_now=True)

    sent_at = models.DateTimeField(blank=True, null=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["order", "event"],
                name="unique_order_sms_event"
            )
        ]

    def __str__(self):
        if self.order:
            return f"{self.order.order_number} - {self.get_event_display()}"
        return f"Manual SMS - {self.recipient}"
