from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone


class Coupon(models.Model):
    class Type(models.TextChoices):
        PERCENT = "percent", "Percentage"
        FIXED = "fixed", "Fixed amount"

    code = models.CharField(max_length=40, unique=True)
    coupon_type = models.CharField(max_length=10, choices=Type.choices, default=Type.PERCENT)
    value = models.DecimalField(max_digits=10, decimal_places=2, help_text="Percent (e.g. 15) or BDT amount")
    min_order_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    max_discount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    usage_limit = models.PositiveIntegerField(null=True, blank=True)
    per_customer_limit = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *a, **kw):
        self.code = (self.code or "").strip().upper()
        super().save(*a, **kw)

    def __str__(self):
        return self.code

    def discount_for(self, subtotal):
        subtotal = Decimal(subtotal)
        if subtotal < (self.min_order_amount or 0):
            return Decimal("0")
        if self.coupon_type == self.Type.PERCENT:
            d = subtotal * self.value / Decimal("100")
        else:
            d = self.value
        if self.max_discount:
            d = min(d, self.max_discount)
        return min(d, subtotal)

    def validate(self, subtotal, user=None, email=""):
        """Returns (ok, message, discount). Server-side only."""
        if user is not None and not getattr(user, "is_authenticated", False):
            user = None
        now = timezone.now()
        if not self.is_active:
            return False, "This coupon is inactive.", Decimal("0")
        if self.starts_at and now < self.starts_at:
            return False, "This coupon is not active yet.", Decimal("0")
        if self.expires_at and now > self.expires_at:
            return False, "This coupon has expired.", Decimal("0")
        if Decimal(subtotal) < (self.min_order_amount or 0):
            return False, f"Minimum order ৳{self.min_order_amount} required.", Decimal("0")
        if self.usage_limit is not None and self.redemptions.count() >= self.usage_limit:
            return False, "This coupon usage limit has been reached.", Decimal("0")
        if self.per_customer_limit:
            qs = self.redemptions.filter(models.Q(user=user) | models.Q(email__iexact=email)) if (user or email) else self.redemptions.none()
            if qs.count() >= self.per_customer_limit:
                return False, "You have already used this coupon.", Decimal("0")
        return True, "", self.discount_for(subtotal)


class CouponRedemption(models.Model):
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name="redemptions")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    email = models.EmailField(blank=True)
    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="coupon_redemption", null=True, blank=True)
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.coupon.code} → {self.email or self.user}"


class PromotionCampaign(models.Model):
    """Configurable campaign, e.g. first-100-registered promo (not hardcoded)."""
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    discount_percent = models.DecimalField(max_digits=6, decimal_places=2, default=15)
    max_discount = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    max_customers = models.PositiveIntegerField(default=100)
    gift_description = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=False)
    starts_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name

    def is_running(self):
        now = timezone.now()
        if not self.is_active:
            return False
        if self.starts_at and now < self.starts_at:
            return False
        if self.expires_at and now > self.expires_at:
            return False
        return self.enrollments.count() < self.max_customers


class PromotionEnrollment(models.Model):
    campaign = models.ForeignKey(PromotionCampaign, on_delete=models.CASCADE, related_name="enrollments")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="promotion_enrollments")
    coupon = models.ForeignKey(Coupon, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["campaign", "user"], name="uniq_campaign_user")]
