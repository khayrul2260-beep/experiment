from django.conf import settings
from django.db import models


class ReturnRequest(models.Model):
    class Type(models.TextChoices):
        RETURN = "return", "Return"
        EXCHANGE = "exchange", "Exchange"

    class Reason(models.TextChoices):
        WRONG_SIZE = "wrong_size", "Wrong size"
        DAMAGED = "damaged", "Damaged / defective"
        WRONG_ITEM = "wrong_item", "Wrong item received"
        QUALITY = "quality", "Quality issue"
        OTHER = "other", "Other"

    class Status(models.TextChoices):
        PENDING = "pending", "Requested"
        UNDER_REVIEW = "under_review", "Under Review"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        PICKUP_SCHEDULED = "pickup_scheduled", "Pickup Scheduled"
        ITEM_RECEIVED = "item_received", "Item Received"
        INSPECTION = "inspection", "Inspection"
        REFUND_PROCESSING = "refund_processing", "Refund Processing"
        REFUNDED = "refunded", "Refunded"
        EXCHANGE_PROCESSING = "exchange_processing", "Exchange Processing"
        REPLACEMENT_SHIPPED = "replacement_shipped", "Replacement Shipped"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    # Allowed forward transitions (admin workflow). Same-status notes are
    # always allowed; anything else is rejected server-side.
    TRANSITIONS = {
        "pending": {"under_review", "approved", "rejected", "cancelled"},
        "under_review": {"approved", "rejected", "cancelled"},
        "approved": {"pickup_scheduled", "refund_processing", "exchange_processing", "completed", "cancelled"},
        "rejected": set(),
        "pickup_scheduled": {"item_received", "cancelled"},
        "item_received": {"inspection", "refund_processing", "exchange_processing"},
        "inspection": {"refund_processing", "exchange_processing", "rejected"},
        "refund_processing": {"refunded", "completed"},
        "refunded": {"completed"},
        "exchange_processing": {"replacement_shipped", "completed"},
        "replacement_shipped": {"completed"},
        "completed": set(),
        "cancelled": set(),
    }

    def can_transition_to(self, new_status):
        if new_status == self.status:
            return True
        return new_status in self.TRANSITIONS.get(self.status, set())

    order = models.ForeignKey("orders.Order", on_delete=models.CASCADE, related_name="return_requests")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    request_type = models.CharField(max_length=12, choices=Type.choices, default=Type.RETURN)
    reason = models.CharField(max_length=20, choices=Reason.choices)
    message = models.TextField(blank=True)
    product_name = models.CharField(max_length=200, blank=True)
    quantity = models.PositiveIntegerField(default=1)
    status = models.CharField(max_length=24, choices=Status.choices, default=Status.PENDING)
    admin_note = models.TextField(blank=True, help_text="Internal note (staff only).")
    customer_note = models.TextField(blank=True, help_text="Comment shown to the customer.")
    refund_amount = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    refund_method = models.CharField(max_length=60, blank=True)
    exchange_product_name = models.CharField(max_length=200, blank=True)
    received_condition = models.CharField(max_length=120, blank=True, help_text="Condition recorded at inspection, e.g. good/damaged")
    supporting_image = models.ImageField(upload_to="returns/", blank=True)
    product_size = models.ForeignKey("catalog.ProductSize", on_delete=models.SET_NULL, null=True, blank=True, related_name="return_requests")
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="return_decisions")
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.request_type} for {self.order.order_number} ({self.status})"


class ReturnEvent(models.Model):
    request = models.ForeignKey(ReturnRequest, on_delete=models.CASCADE, related_name="events")
    status = models.CharField(max_length=24, choices=ReturnRequest.Status.choices)
    note = models.TextField(blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
