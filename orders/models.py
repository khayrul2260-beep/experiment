import secrets
import string

from django.conf import settings
from django.db import models
from django.utils import timezone


def generate_order_number():
    suffix = "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(8))
    return f"SL-{timezone.now():%Y%m%d}-{suffix}"


class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        PROCESSING = "processing", "Processing"
        SHIPPED = "shipped", "Shipped"
        DELIVERED = "delivered", "Delivered"
        CANCELLED = "cancelled", "Cancelled"

    class PaymentStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        PAID = "paid", "Paid"
        FAILED = "failed", "Failed"
        REFUNDED = "refunded", "Refunded"

    class PaymentMethod(models.TextChoices):
        COD = "cod", "Cash on Delivery"
        BKASH = "bkash", "bKash"
        NAGAD = "nagad", "Nagad"
        BANK = "bank", "Bank Transfer"

    order_number = models.CharField(max_length=30, unique=True, editable=False, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    customer_name = models.CharField(max_length=120)
    customer_phone = models.CharField(max_length=20)
    customer_email = models.EmailField(blank=True)
    district = models.CharField(max_length=80)
    delivery_area = models.CharField(max_length=160, blank=True)
    delivery_address = models.TextField()
    delivery_zone = models.ForeignKey("store_settings.DeliveryZone", on_delete=models.SET_NULL, null=True, blank=True)
    division = models.ForeignKey("store_settings.Division", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    district_ref = models.ForeignKey("store_settings.District", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    upazila = models.ForeignKey("store_settings.Upazila", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    dhaka_locality = models.ForeignKey("store_settings.DhakaLocality", on_delete=models.SET_NULL, null=True, blank=True, related_name="orders")
    delivery_rule_snapshot = models.CharField(max_length=200, blank=True, help_text="Rule that priced this order, frozen at checkout.")
    notes = models.TextField(blank=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    discount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    delivery_charge = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    grand_total = models.DecimalField(max_digits=12, decimal_places=2)
    coupon = models.ForeignKey("promotions.Coupon", on_delete=models.SET_NULL, null=True, blank=True)
    coupon_code = models.CharField(max_length=40, blank=True)
    payment_method = models.CharField(max_length=20, choices=PaymentMethod.choices, default=PaymentMethod.COD)
    payment_status = models.CharField(max_length=12, choices=PaymentStatus.choices, default=PaymentStatus.PENDING)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    idempotency_key = models.CharField(max_length=64, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *a, **kw):
        if not self.order_number:
            self.order_number = generate_order_number()
        super().save(*a, **kw)

    def __str__(self):
        return self.order_number

    @property
    def progress_percent(self):
        steps = [self.Status.PENDING, self.Status.CONFIRMED, self.Status.PROCESSING, self.Status.SHIPPED, self.Status.DELIVERED]
        if self.status == self.Status.CANCELLED:
            return 0
        try:
            return int((steps.index(self.status) + 1) / len(steps) * 100)
        except ValueError:
            return 0


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.SET_NULL, null=True, blank=True)
    product_size = models.ForeignKey("catalog.ProductSize", on_delete=models.SET_NULL, null=True, blank=True)
    product_name = models.CharField(max_length=200)
    size_label = models.CharField(max_length=200)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True, help_text="Cost snapshot at order time for profit analytics.")
    quantity = models.PositiveIntegerField()
    line_total = models.DecimalField(max_digits=12, decimal_places=2)

    def __str__(self):
        return f"{self.product_name} ({self.size_label}) ×{self.quantity}"


class OrderStatusHistory(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="status_history")
    status = models.CharField(max_length=12, choices=Order.Status.choices)
    payment_status = models.CharField(max_length=12, choices=Order.PaymentStatus.choices, blank=True)
    note = models.TextField(blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
