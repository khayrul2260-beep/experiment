from django.db import models
from django.core.exceptions import ValidationError
from PIL import Image
from django.conf import settings
from admin_dashboard.models import *

def validate_desktop_hero_image(image):
    """
    Desktop hero image must be exactly 1968 x 799 pixels.
    """

    required_width = 1968
    required_height = 799

    if image:
        width = image.width
        height = image.height

        if width != required_width or height != required_height:
            raise ValidationError(
                f"Desktop hero image must be exactly "
                f"{required_width} × {required_height} pixels. "
                f"Uploaded image is {width} × {height} pixels."
            )


def validate_mobile_hero_image(image):
    """
    Mobile hero image must be exactly 900 x 1600 pixels.
    """

    required_width = 900
    required_height = 1600

    if image:
        width = image.width
        height = image.height

        if width != required_width or height != required_height:
            raise ValidationError(
                f"Mobile hero image must be exactly "
                f"{required_width} × {required_height} pixels. "
                f"Uploaded image is {width} × {height} pixels."
            )


class HomePage(models.Model):
    """
    Main homepage configuration.
    Ideally only one HomePage record should exist.
    """

    second_hero_image = models.ImageField(
        upload_to="home/second-hero/",
        blank=True,
        null=True
    )
    
    second_hero_is_active = models.BooleanField(
        default=True
    )


    hero_subtitle = models.CharField(
        max_length=150,
        default="PREMIUM MEN'S FASHION"
    )

    hero_title = models.CharField(
        max_length=200,
        default="STYLE THAT DEFINES YOU."
    )

    hero_button_text = models.CharField(
        max_length=100,
        default="EXPLORE COLLECTION"
    )

    hero_button_link = models.CharField(
        max_length=255,
        default="/shop/"
    )

    hero_is_active = models.BooleanField(
        default=True
    )

    categories_is_active = models.BooleanField(
        default=True
    )

    all_products_is_active = models.BooleanField(
        default=True
    )

    featured_is_active = models.BooleanField(
        default=True
    )

    new_arrivals_is_active = models.BooleanField(
        default=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    def __str__(self):
        return "SAFALOOM Homepage Settings"

    class Meta:
        verbose_name = "Home Page"
        verbose_name_plural = "Home Page"


class HomeHeroSlide(models.Model):
    """
    Homepage hero slider images.
    """

    home_page = models.ForeignKey(
        HomePage,
        on_delete=models.CASCADE,
        related_name="hero_slides"
    )

    desktop_image = models.ImageField(
        upload_to="home/hero/desktop/",
        validators=[validate_desktop_hero_image]
    )

    mobile_image = models.ImageField(
        upload_to="home/hero/mobile/",
        blank=True,
        null=True,
        validators=[validate_mobile_hero_image]
    )

    alt_text = models.CharField(
        max_length=255,
        blank=True
    )

    display_order = models.PositiveIntegerField(
        default=0
    )

    is_active = models.BooleanField(
        default=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    def __str__(self):
        return f"Hero Slide #{self.display_order}"

    class Meta:
        ordering = ["display_order", "-created_at"]
        verbose_name = "Home Hero Slide"
        verbose_name_plural = "Home Hero Slides"




# =========================================================
# CART
# =========================================================

class Cart(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="cart"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    def __str__(self):
        return f"Cart - {self.user}"

    @property
    def total_items(self):
        return sum(
            item.quantity
            for item in self.items.all()
        )

    @property
    def subtotal(self):
        return sum(
            item.total_price
            for item in self.items.all()
        )


# =========================================================
# CART ITEM
# =========================================================

class CartItem(models.Model):

    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="items"
    )

    product = models.ForeignKey(
        ProductsModel,
        on_delete=models.CASCADE,
        related_name="cart_items"
    )

    size = models.CharField(
        max_length=30,
        blank=True,
        default=""
    )

    quantity = models.PositiveIntegerField(
        default=1
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "cart",
                    "product",
                    "size"
                ],
                name="unique_cart_product_size"
            )
        ]

    def __str__(self):
        return (
            f"{self.product.name} - "
            f"{self.size} × {self.quantity}"
        )

    @property
    def unit_price(self):
        return (
            self.product.discount_price
            if self.product.discount_price
            else self.product.price
        )

    @property
    def total_price(self):
        return self.unit_price * self.quantity


# =========================================================
# WISHLIST
# =========================================================

class Wishlist(models.Model):

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlist"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    def __str__(self):
        return f"Wishlist - {self.user}"


# =========================================================
# WISHLIST ITEM
# =========================================================

class WishlistItem(models.Model):

    wishlist = models.ForeignKey(
        Wishlist,
        on_delete=models.CASCADE,
        related_name="items"
    )

    product = models.ForeignKey(
        ProductsModel,
        on_delete=models.CASCADE,
        related_name="wishlist_items"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "wishlist",
                    "product"
                ],
                name="unique_wishlist_product"
            )
        ]

    def __str__(self):
        return self.product.name

# =========================================================
# ORDER
# =========================================================

class Order(models.Model):

    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Confirmed", "Confirmed"),
        ("Processing", "Processing"),
        ("Shipped", "Shipped"),
        ("Delivered", "Delivered"),
        ("Cancelled", "Cancelled"),
    ]

    PAYMENT_METHOD_CHOICES = [
        ("COD", "Cash on Delivery"),
        ("Online", "Online Payment"),
    ]

    PAYMENT_STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Paid", "Paid"),
        ("Failed", "Failed"),
    ]

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders"
    )

    order_number = models.CharField(
        max_length=30,
        unique=True,
        editable=False
    )

    full_name = models.CharField(max_length=150)
    phone = models.CharField(max_length=30)
    email = models.EmailField(blank=True)

    address = models.TextField()
    city = models.CharField(max_length=100, blank=True)
    area = models.CharField(max_length=100, blank=True)
    delivery_note = models.TextField(blank=True)

    subtotal = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    delivery_charge = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    discount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    coupon = models.ForeignKey(
        "admin_dashboard.Coupon",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders"
    )
    
    coupon_code = models.CharField(
        max_length=50,
        blank=True
    )

    total_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="Pending"
    )

    payment_method = models.CharField(
        max_length=20,
        choices=PAYMENT_METHOD_CHOICES,
        default="COD"
    )

    payment_status = models.CharField(
        max_length=20,
        choices=PAYMENT_STATUS_CHOICES,
        default="Pending"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    expected_delivery_from = models.DateField(
        null=True,
        blank=True
    )
    
    expected_delivery_to = models.DateField(
        null=True,
        blank=True
    )

    confirmed_at = models.DateTimeField(
        null=True,
        blank=True
    )

    processing_at = models.DateTimeField(
        null=True,
        blank=True
    )

    shipped_at = models.DateTimeField(
        null=True,
        blank=True
    )

    delivered_at = models.DateTimeField(
        null=True,
        blank=True
    )

    cancelled_at = models.DateTimeField(
        null=True,
        blank=True
    )
    
    updated_at = models.DateTimeField(
        auto_now=True
    )
    
    def save(self, *args, **kwargs):
    
        if not self.order_number:
        
            from django.utils import timezone
            import random
            import string
    
            date_part = timezone.localtime().strftime("%y%m%d")
    
            while True:
            
                random_part = "".join(
                    random.choices(
                        string.ascii_uppercase + string.digits,
                        k=6
                    )
                )
    
                order_number = (
                    f"SAFALOOM-{date_part}-{random_part}"
                )
    
                if not Order.objects.filter(
                    order_number=order_number
                ).exists():
    
                    self.order_number = order_number
                    break
                
        super().save(*args, **kwargs)
    
    
    def __str__(self):
        return f"{self.order_number} - {self.full_name}"

class OrderSettings(models.Model):

    return_exchange_window_hours = models.PositiveIntegerField(
        default=24,
        help_text="Return / Exchange request window in hours."
    )
    inside_dhaka_charge = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    outside_dhaka_charge = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    return_exchange_policy = models.TextField(
        blank=True,
        default="",
        help_text="Return and Exchange policy displayed to customers."
    )
    updated_at = models.DateTimeField(
        auto_now=True
    )

    delivery_min_days = models.PositiveIntegerField(
        default=3,
        help_text="Minimum delivery time in business days."
    )

    delivery_max_days = models.PositiveIntegerField(
        default=5,
        help_text="Maximum delivery time in business days."
    )

    class Meta:
        verbose_name = "Order Settings"
        verbose_name_plural = "Order Settings"

    def __str__(self):
        return "Order Settings"

    @classmethod
    def get_settings(cls):
        settings, created = cls.objects.get_or_create(
            pk=1,
            defaults={
                "return_exchange_window_hours": 24,
                "delivery_min_days": 3,
                "delivery_max_days": 5,
                "inside_dhaka_charge": 0,
                "outside_dhaka_charge": 0,
                "return_exchange_policy": ""
            }
        )

        return settings
# =========================================================
# ORDER ITEM
# =========================================================

class OrderItem(models.Model):

    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="items"
    )

    product = models.ForeignKey(
        ProductsModel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_items"
    )

    product_name = models.CharField(
        max_length=200
    )

    product_code = models.CharField(
        max_length=30
    )

    size = models.CharField(
        max_length=30,
        blank=True,
        default=""
    )

    quantity = models.PositiveIntegerField(
        default=1
    )

    unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    total_price = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    def __str__(self):
        return (
            f"{self.product_name} - "
            f"{self.size} × {self.quantity}"
        )


# =========================================================
# SAFALOOM ORDER — RETURN / EXCHANGE REQUEST
# =========================================================

class OrderReturnExchange(models.Model):

    REQUEST_TYPE_CHOICES = [
        ("Return", "Return"),
        ("Exchange", "Exchange"),
    ]

    STATUS_CHOICES = [
        ("Pending", "Pending"),
        ("Approved", "Approved"),
        ("Rejected", "Rejected"),
        ("Completed", "Completed"),
    ]

    REASON_CHOICES = [
        ("Wrong Size", "Wrong Size"),
        ("Wrong Product", "Wrong Product"),
        ("Damaged Product", "Damaged Product"),
        ("Defective Product", "Defective Product"),
        ("Different From Description", "Different From Description"),
        ("Quality Issue", "Quality Issue"),
        ("Other", "Other"),
    ]

    order = models.ForeignKey(
        "Order",
        on_delete=models.CASCADE,
        related_name="return_exchange_requests"
    )

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="return_exchange_requests"
    )

    order_item = models.ForeignKey(
        "OrderItem",
        on_delete=models.CASCADE,
        related_name="return_exchange_requests"
    )

    request_type = models.CharField(
        max_length=20,
        choices=REQUEST_TYPE_CHOICES
    )

    requested_quantity = models.PositiveIntegerField(
        default=1
    )
    new_size = models.CharField(
        max_length=30,
        blank=True,
        null=True
    )

    # Exchange price snapshots
    original_unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    replacement_unit_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    price_difference = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    reason = models.CharField(
        max_length=80,
        choices=REASON_CHOICES
    )

    note = models.TextField(
        blank=True
    )

    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default="Pending"
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        ordering = [
            "-created_at"
        ]

        verbose_name = "Return / Exchange Request"
        verbose_name_plural = "Return / Exchange Requests"

    def __str__(self):
        return (
            f"{self.request_type} — "
            f"{self.order.order_number} — "
            f"{self.order_item.product_name}"
        )

        