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
    exchange_window_days = models.PositiveIntegerField(default=7)
    inside_dhaka_charge = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Default charge inside Dhaka district/city. Blank = legacy DeliveryZone default.")
    outside_dhaka_charge = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Default charge outside Dhaka. Blank = legacy DeliveryZone default.")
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


class Division(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=80, unique=True, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "name"]

    def __str__(self):
        return self.name

    def save(self, *a, **kw):
        if not self.slug:
            from django.utils.text import slugify
            base = slugify(self.name) or "division"
            slug, n = base, 2
            qs = Division.objects.exclude(pk=self.pk) if self.pk else Division.objects.all()
            while qs.filter(slug=slug).exists():
                slug = f"{base}-{n}"; n += 1
            self.slug = slug
        super().save(*a, **kw)


class District(models.Model):
    division = models.ForeignKey(Division, on_delete=models.CASCADE, related_name="districts")
    name = models.CharField(max_length=80)
    slug = models.SlugField(max_length=80, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["division__sort_order", "sort_order", "name"]
        constraints = [models.UniqueConstraint(fields=["division", "name"], name="uniq_district_per_division")]

    def __str__(self):
        return self.name

    def save(self, *a, **kw):
        if not self.slug:
            from django.utils.text import slugify
            self.slug = slugify(self.name) or f"district-{self.pk or 'new'}"
        super().save(*a, **kw)


class Upazila(models.Model):
    district = models.ForeignKey(District, on_delete=models.CASCADE, related_name="upazilas")
    name = models.CharField(max_length=100)
    slug = models.SlugField(max_length=100, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["district__name", "name"]
        constraints = [models.UniqueConstraint(fields=["district", "name"], name="uniq_upazila_per_district")]

    def __str__(self):
        return f"{self.name}, {self.district.name}"

    def save(self, *a, **kw):
        if not self.slug:
            from django.utils.text import slugify
            self.slug = slugify(self.name) or "upazila"
        super().save(*a, **kw)


class DhakaLocality(models.Model):
    """Recognized delivery locality within a district.

    For Dhaka city these are neighbourhoods (Gulshan, Dhanmondi, ...) that are
    NOT official upazilas (Dhaka district's real upazilas are Dhamrai, Dohar,
    Keraniganj, Nawabganj, Savar). The same model is used for recognized
    delivery localities in any district so the checkout can present a single
    unified "Local Area / Upazila" dropdown while preserving the internal
    distinction between an official Upazila and a recognized delivery locality.

    `verified` distinguishes locality names confirmed against a credible
    geographic source (e.g. Wikipedia district/city articles) from names that
    require manual confirmation before being treated as authoritative.

    `geographic_type` classifies the kind of area the locality represents so
    administrators and the frontend can distinguish neighbourhoods from
    commercial zones, thanas, wards, etc. Administrative thana names alone do
    not prove an area is a recognized delivery locality.
    """
    class Type(models.TextChoices):
        NEIGHBOURHOOD = "neighbourhood", "Neighbourhood / residential area"
        COMMERCIAL = "commercial", "Commercial area"
        WARD = "ward", "Ward / municipality area"
        THANA = "thana", "Thana / administrative area"
        OTHER = "other", "Other"

    name = models.CharField(max_length=120)
    area_group = models.CharField(max_length=80, blank=True, help_text="e.g. Mirpur, Uttara and Airport")
    district = models.ForeignKey(District, on_delete=models.CASCADE, null=True, blank=True, related_name="localities")
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    verified = models.BooleanField(
        default=False,
        help_text="True when the locality name has been confirmed against a "
                  "credible geographic source; False when it requires manual confirmation.",
    )
    geographic_type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.OTHER,
        help_text="Geographic classification of the locality.",
    )

    class Meta:
        ordering = ["district__name", "area_group", "sort_order", "name"]
        constraints = [
            models.UniqueConstraint(fields=["district", "name"], name="uniq_locality_per_district"),
        ]
        verbose_name = "delivery locality"
        verbose_name_plural = "delivery localities"

    def __str__(self):
        return f"{self.name} ({self.district.name})"


class DeliveryRate(models.Model):
    """Admin-controlled charge rule. Priority (highest first):
    locality > upazila > district > inside/outside-Dhaka default > legacy DeliveryZone.
    """
    class Scope(models.TextChoices):
        LOCALITY = "locality", "Dhaka locality"
        UPAZILA = "upazila", "Upazila"
        DISTRICT = "district", "District"
        INSIDE_DHAKA = "inside_dhaka", "Inside Dhaka (default)"
        OUTSIDE_DHAKA = "outside_dhaka", "Outside Dhaka (default)"

    scope = models.CharField(max_length=20, choices=Scope.choices)
    locality = models.ForeignKey(DhakaLocality, on_delete=models.CASCADE, null=True, blank=True, related_name="rates")
    upazila = models.ForeignKey(Upazila, on_delete=models.CASCADE, null=True, blank=True, related_name="rates")
    district = models.ForeignKey(District, on_delete=models.CASCADE, null=True, blank=True, related_name="rates")
    charge = models.DecimalField(max_digits=10, decimal_places=2)
    estimated_days = models.CharField(max_length=60, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scope", "id"]

    def __str__(self):
        target = self.locality or self.upazila or self.district
        return f"{self.get_scope_display()}: {target or 'default'} — ৳{self.charge}"

    def clean(self):
        from django.core.exceptions import ValidationError
        super().clean()
        need = {self.Scope.LOCALITY: self.locality_id, self.Scope.UPAZILA: self.upazila_id, self.Scope.DISTRICT: self.district_id}
        if self.scope in need and not need[self.scope]:
            raise ValidationError(f"A {self.scope} rate requires its target.")
