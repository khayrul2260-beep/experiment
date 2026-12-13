from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _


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
