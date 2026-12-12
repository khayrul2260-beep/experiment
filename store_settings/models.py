from django.db import models


class SiteSettings(models.Model):
    """Singleton store settings, editable in dashboard / Django admin."""
    store_name = models.CharField(max_length=80, default="SAFALOOM")
    tagline = models.CharField(max_length=120, default="Modesty Is True Elegance")
    announcement_text = models.CharField(max_length=200, blank=True, default="Cash on Delivery available across Bangladesh")
    support_email = models.EmailField(blank=True)
    support_phone = models.CharField(max_length=30, blank=True, help_text="Leave blank until officially supplied — never invent numbers.")
    store_address = models.TextField(blank=True, help_text="Leave blank until officially supplied.")
    facebook_url = models.URLField(blank=True)
    instagram_url = models.URLField(blank=True)
    story_title = models.CharField(max_length=160, default="Modesty is true elegance")
    story_body = models.TextField(blank=True, default="SAFALOOM creates premium men's essentials with a calm, modest philosophy — honest fabrics, careful cuts, and timeless design made for everyday confidence.")
    free_shipping_threshold = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    return_window_days = models.PositiveIntegerField(default=7)
    low_stock_threshold = models.PositiveIntegerField(default=5)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Site settings"

    def save(self, *a, **kw):
        self.pk = 1
        super().save(*a, **kw)

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    def __str__(self):
        return self.store_name


class DeliveryZone(models.Model):
    """Configurable Bangladesh delivery charges (district or area)."""
    name = models.CharField(max_length=120, unique=True, help_text="District name e.g. Dhaka, or 'Default'")
    charge = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_days = models.CharField(max_length=60, default="2–4 working days")
    is_default = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return f"{self.name} — ৳{self.charge}"

    @classmethod
    def charge_for(cls, district):
        zones = cls.objects.filter(is_active=True)
        match = zones.filter(name__iexact=(district or "").strip()).first()
        if match:
            return match
        return zones.filter(is_default=True).first() or zones.first()
