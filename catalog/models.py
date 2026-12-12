from decimal import Decimal

from django.db import models
from django.urls import reverse


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to="categories/", blank=True)
    is_active = models.BooleanField(default=True)
    sort_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("catalog:list") + f"?category={self.slug}"


class Product(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="products")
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
        return 0 < self.total_stock <= 5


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
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="sizes")
    size = models.CharField(max_length=20)
    price_delta = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    stock = models.PositiveIntegerField(default=0)
    sort_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["sort_order", "id"]
        constraints = [models.UniqueConstraint(fields=["product", "size"], name="uniq_product_size")]

    def __str__(self):
        return f"{self.product.name} — {self.size}"

    @property
    def unit_price(self):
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
