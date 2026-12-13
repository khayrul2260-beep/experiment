from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models
from django.urls import reverse

from .slugs import unique_slug


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    parent = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True, related_name="children", help_text="Leave empty for a top-level category.")
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="categories/", blank=True)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)
    seo_title = models.CharField(max_length=200, blank=True)
    seo_description = models.CharField(max_length=320, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def clean(self):
        super().clean()
        if self.pk and self.parent_id == self.pk:
            raise ValidationError({"parent": "A category cannot be its own parent."})
        # Walk up the proposed parent chain to reject cycles (A -> B -> A).
        seen, node = set(), self.parent
        while node is not None:
            if self.pk and node.pk == self.pk:
                raise ValidationError({"parent": "Circular category parent assignment."})
            if node.pk in seen:
                raise ValidationError({"parent": "Circular category parent assignment."})
            seen.add(node.pk)
            node = node.parent

    def save(self, *a, **kw):
        # Preserve existing slug on unrelated updates; generate only when blank,
        # slugify manual edits, and de-duplicate against the DB.
        # Bounded retry on IntegrityError protects against concurrent duplicate
        # slug creation (two requests picking the same slug before either saves).
        from django.db import IntegrityError, transaction
        max_retries = 5
        for attempt in range(max_retries):
            self.slug = unique_slug(Category, self.name, pk=self.pk, provided_slug=self.slug or "", max_length=120)
            try:
                with transaction.atomic():
                    return super().save(*a, **kw)
            except IntegrityError:
                if attempt == max_retries - 1:
                    raise

    def descendant_ids(self):
        ids = []
        stack = list(self.children.values_list("pk", flat=True))
        while stack:
            cid = stack.pop()
            if cid in ids:
                continue
            ids.append(cid)
            stack.extend(Category.objects.filter(parent_id=cid).values_list("pk", flat=True))
        return ids

    @property
    def is_top_level(self):
        return self.parent_id is None

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:list") + f"?category={self.slug}"


class Brand(models.Model):
    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    logo = models.ImageField(upload_to="brands/", blank=True)
    description = models.TextField(blank=True)
    website = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)
    seo_title = models.CharField(max_length=200, blank=True)
    seo_description = models.CharField(max_length=320, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def save(self, *a, **kw):
        self.slug = unique_slug(Brand, self.name, pk=self.pk, provided_slug=self.slug or "", max_length=120)
        super().save(*a, **kw)

    def get_absolute_url(self):
        return reverse("catalog:list") + f"?brand={self.slug}"


class Product(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
    brand = models.ForeignKey(Brand, on_delete=models.SET_NULL, null=True, blank=True, related_name="products")
    barcode = models.CharField(max_length=80, blank=True)
    cost_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Internal only — never shown to customers. Used for profit analytics.")
    tags = models.CharField(max_length=300, blank=True, help_text="Comma-separated")
    low_stock_threshold = models.PositiveIntegerField(null=True, blank=True, help_text="Per-product; blank = store default.")
    short_description = models.CharField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, help_text="Current selling price (BDT)")
    compare_at_price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Previous price when discounted")
    sku = models.CharField(max_length=60, blank=True, null=True, unique=True)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    is_new_arrival = models.BooleanField(default=False)
    is_best_seller = models.BooleanField(default=False)
    meta_title = models.CharField(max_length=200, blank=True)
    meta_description = models.CharField(max_length=320, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.name

    def save(self, *a, **kw):
        # Preserve existing slug on unrelated updates; generate only when blank,
        # slugify manual edits, and de-duplicate against the DB.
        # Bounded retry on IntegrityError protects against concurrent duplicate
        # slug creation (two requests picking the same slug before either saves).
        from django.db import IntegrityError, transaction
        max_retries = 5
        for attempt in range(max_retries):
            self.slug = unique_slug(Product, self.name, pk=self.pk, provided_slug=self.slug or "", max_length=220)
            try:
                with transaction.atomic():
                    return super().save(*a, **kw)
            except IntegrityError:
                if attempt == max_retries - 1:
                    raise

    @property
    def effective_low_stock_threshold(self):
        return self.low_stock_threshold if self.low_stock_threshold is not None else 5

    def get_absolute_url(self):
        return reverse("catalog:detail", kwargs={"slug": self.slug})

    @property
    def primary_image(self):
        imgs = list(self.images.all())
        if not imgs:
            return None
        return next((i for i in imgs if i.is_primary), imgs[0])

    @property
    def discount_percent(self):
        if self.compare_at_price and self.compare_at_price > self.price and self.compare_at_price > 0:
            return int((Decimal(1) - self.price / self.compare_at_price) * 100)
        return 0

    @property
    def total_stock(self):
        return sum(s.stock for s in self.sizes.all())

    @property
    def is_in_stock(self):
        return self.total_stock > 0

    @property
    def is_low_stock(self):
        return 0 < self.total_stock <= self.effective_low_stock_threshold


class ProductImage(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image = models.ImageField(upload_to="products/")
    alt_text = models.CharField(max_length=160, blank=True)
    sort_order = models.PositiveIntegerField(default=0)
    is_primary = models.BooleanField(default=False)

    class Meta:
        ordering = ["sort_order", "id"]

    def __str__(self):
        return f"{self.product.name} image {self.pk}"


class ProductSize(models.Model):
    """Flexible product variant (historical name kept: cart/orders reference ProductSize).

    `size` is the variant label (clothing/shoe size, perfume volume, ...);
    color/material/volume_label carry non-clothing attributes so perfumes,
    sneakers and accessories are not forced into clothing semantics.
    """
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="sizes")
    size = models.CharField(max_length=60)
    color = models.CharField(max_length=60, blank=True)
    material = models.CharField(max_length=80, blank=True, help_text="Fabric/material, e.g. Cotton, Leather")
    volume_label = models.CharField(max_length=40, blank=True, help_text="e.g. 100ml for fragrances")
    sku = models.CharField(max_length=60, blank=True, null=True, unique=True)
    price = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="Variant-specific price; blank = product price + delta.")
    image = models.ForeignKey(ProductImage, on_delete=models.SET_NULL, null=True, blank=True, related_name="variants")
    price_delta = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    stock = models.PositiveIntegerField(default=0)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [models.UniqueConstraint(fields=["product", "size", "color", "volume_label"], name="uniq_product_variant")]

    def __str__(self):
        return f"{self.product.name} — {self.size}"

    @property
    def label(self):
        parts = [self.size]
        if self.color:
            parts.append(self.color)
        if self.volume_label:
            parts.append(self.volume_label)
        if self.material:
            parts.append(self.material)
        return " / ".join(p for p in parts if p)

    @property
    def unit_price(self):
        if self.price is not None:
            return self.price
        return self.product.price + (self.price_delta or Decimal("0"))

    @property
    def is_in_stock(self):
        return self.is_active and self.stock > 0


class SizeGuideRow(models.Model):
    size = models.CharField(max_length=20, unique=True)
    chest = models.CharField(max_length=30, blank=True)
    length = models.CharField(max_length=30, blank=True)
    shoulder = models.CharField(max_length=30, blank=True)
    sleeve = models.CharField(max_length=30, blank=True)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order"]

    def __str__(self):
        return self.size
