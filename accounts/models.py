from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _
from urllib.parse import urlparse

UNSAFE_URL_SCHEMES = {"javascript", "data", "vbscript", "file", "ftp"}


def validate_internal_url(value):
    """Validate that target_url is a safe internal application URL.

    Rejects unsafe schemes (javascript:, data:, vbscript:, etc.),
    external domains, and protocol-relative URLs. Allows relative
    paths with optional query strings and fragments.
    """
    if not value:
        return
    parsed = urlparse(value)
    scheme = parsed.scheme.lower()
    if scheme and scheme in UNSAFE_URL_SCHEMES:
        raise ValidationError("Unsafe URL scheme.")
    if scheme in ("http", "https") and parsed.netloc:
        raise ValidationError("External URLs are not allowed.")
    if not scheme and parsed.netloc:
        raise ValidationError("Protocol-relative URLs are not allowed.")
    if value and not value.startswith("/"):
        raise ValidationError("URL must be an internal path starting with /.")


class User(AbstractUser):
    class Role(models.TextChoices):
        CUSTOMER = "customer", _("Customer")
        OWNER = "owner", _("Owner")
        MANAGER = "manager", _("Manager")
        SUPPORT = "support", _("Support")
        WAREHOUSE = "warehouse", _("Warehouse")

    email = models.EmailField(_("email address"), unique=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CUSTOMER)
    phone = models.CharField(max_length=20, blank=True)
    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["username"]

    @property
    def is_staff_role(self):
        return self.role != self.Role.CUSTOMER

    def __str__(self):
        return self.email


class Profile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=120, blank=True)
    phone = models.CharField(max_length=20, blank=True)
    district = models.CharField(max_length=80, blank=True)
    address = models.TextField(blank=True)
    updated_at = models.DateTimeField(auto_now=True)


class Address(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="addresses")
    label = models.CharField(max_length=60, default="Home")
    full_name = models.CharField(max_length=120)
    phone = models.CharField(max_length=20)
    district = models.CharField(max_length=80, help_text="District name (kept for legacy display).")
    area = models.CharField(max_length=120, blank=True, help_text="Local area / upazila name (kept for legacy display).")
    address = models.TextField()
    is_default = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    # Structured location references for reliable auto-fill restoration.
    # district_ref / upazila / dhaka_locality are FKs so the checkout can
    # restore by database ID instead of fragile name matching.
    division = models.ForeignKey("store_settings.Division", on_delete=models.SET_NULL, null=True, blank=True, related_name="addresses")
    district_ref = models.ForeignKey("store_settings.District", on_delete=models.SET_NULL, null=True, blank=True, related_name="addresses")
    upazila = models.ForeignKey("store_settings.Upazila", on_delete=models.SET_NULL, null=True, blank=True, related_name="addresses")
    dhaka_locality = models.ForeignKey("store_settings.DhakaLocality", on_delete=models.SET_NULL, null=True, blank=True, related_name="addresses")

    class Meta:
        ordering = ["-is_default", "-created_at"]
        constraints = [
            # Ensure a customer can have at most one default shipping address.
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(is_default=True),
                name="uniq_default_address_per_user",
            ),
        ]

    def __str__(self):
        return f"{self.label} — {self.district}"

    @property
    def local_area_typed_id(self):
        """Return the typed identifier used by the checkout form: u:<pk> or l:<pk>."""
        if self.dhaka_locality_id:
            return "l:%d" % self.dhaka_locality_id
        if self.upazila_id:
            return "u:%d" % self.upazila_id
        return ""


class WishlistItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="wishlist_items")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE, related_name="wishlisted_by")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "product"], name="uniq_wishlist_user_product")]
        ordering = ["-created_at"]


class Notification(models.Model):
    """Database-backed persistent notification for an authenticated user."""

    class Type(models.TextChoices):
        SUCCESS = "success", "Success"
        INFO = "info", "Info"
        WARNING = "warning", "Warning"
        ERROR = "error", "Error"
        ORDER = "order", "Order"
        PAYMENT = "payment", "Payment"
        ACCOUNT = "account", "Account"

    recipient = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="notifications",
    )
    notification_type = models.CharField(
        max_length=12, choices=Type.choices, default=Type.INFO,
    )
    title = models.CharField(max_length=160)
    message = models.TextField()
    target_url = models.CharField(
        max_length=500, blank=True,
        validators=[validate_internal_url],
        help_text="Optional internal destination URL (relative path only).",
    )
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    is_important = models.BooleanField(default=False)
    dedupe_key = models.CharField(max_length=200, blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "-created_at"]),
            models.Index(fields=["-created_at"]),
        ]
        constraints = [
            # Dedupe: at most one notification per recipient per dedupe_key.
            models.UniqueConstraint(
                fields=["recipient", "dedupe_key"],
                condition=models.Q(dedupe_key__isnull=False),
                name="uniq_notification_dedupe_per_recipient",
            ),
        ]

    def save(self, *args, **kwargs):
        """Run full model validation before every save.

        Django does not call full_clean() in save() or create() by default,
        so field validators alone would not block unsafe target_url values.
        Overriding save() ensures the validate_internal_url validator runs
        on every creation and update path.
        """
        self.full_clean()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.title} — {self.recipient.email}"

    def mark_read(self, commit=True):
        """Mark this notification as read. Returns True if state changed."""
        if not self.is_read:
            self.is_read = True
            self.read_at = timezone.now()
            if commit:
                self.save(update_fields=["is_read", "read_at"])
            return True
        return False

    @property
    def safe_target_url(self):
        """Return target_url only if it passes internal URL validation.

        Returns None for empty or unsafe URLs so templates never render
        a clickable link to an unsafe destination.
        """
        if not self.target_url:
            return None
        try:
            validate_internal_url(self.target_url)
        except ValidationError:
            return None
        return self.target_url
