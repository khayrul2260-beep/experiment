from django.conf import settings
from django.db import models


class StockMovement(models.Model):
    class Reason(models.TextChoices):
        INITIAL = "initial", "Initial stock"
        RESTOCK = "restock", "Restock"
        ORDER = "order", "Order placed"
        CANCEL = "cancel", "Order cancelled"
        RETURN = "return", "Return completed"
        ADJUSTMENT = "adjustment", "Manual adjustment"

    product_size = models.ForeignKey("catalog.ProductSize", on_delete=models.CASCADE, related_name="stock_movements")
    product_name = models.CharField(max_length=200, blank=True)
    size_label = models.CharField(max_length=20, blank=True)
    reason = models.CharField(max_length=20, choices=Reason.choices, default=Reason.ADJUSTMENT)
    quantity_delta = models.IntegerField()
    stock_after = models.IntegerField()
    reference = models.CharField(max_length=80, blank=True, help_text="e.g. order number")
    note = models.TextField(blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.product_name} {self.size_label}: {self.quantity_delta:+d} ({self.reason})"
