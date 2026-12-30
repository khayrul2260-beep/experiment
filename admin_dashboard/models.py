from django.db import models
import random
import string
from django.apps import apps
from datetime import datetime
from django.utils.text import slugify
from django.conf import settings
from django.utils import timezone

# Create your models here.

def generate_product_code():

    ProductsModel = apps.get_model("admin_dashboard", "ProductsModel")
    year = str(datetime.now().year)[-2:]

    while True:

        random_code = ''.join(
            random.choices(
                string.ascii_uppercase + string.digits,
                k=7
            )
        )

        code = f"SAFALOOM-KK-{year}-{random_code}"

        if not ProductsModel.objects.filter(product_code=code).exists():
            return code


class Category(models.Model):

    name = models.CharField(
        max_length=100,
        unique=True
    )

    slug = models.SlugField(
        max_length=120,
        unique=True,
        blank=True
    )

    description = models.TextField(
        blank=True,
        null=True
    )

    has_sizes = models.BooleanField(
        default=False,
        help_text="Enable this if products in this category require sizes."
    )

    image = models.ImageField(
        upload_to='categories/',
        blank=True,
        null=True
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


    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.name)

        super().save(*args, **kwargs)


    def __str__(self):
        return f'{self.name}'


class CategorySize(models.Model):

    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="available_sizes"
    )

    name = models.CharField(
        max_length=30
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["id"]

        constraints = [
            models.UniqueConstraint(
                fields=["category", "name"],
                name="unique_category_size"
            )
        ]

    def __str__(self):
        return f"{self.category.name} - {self.name}"

class ProductsModel(models.Model):


    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='products'
    )    
    

    STATUS_TYPE = [
        ('Stock', 'Stock'),
        ('Out of stock', 'Out of stock')
    ]


    name = models.CharField(max_length=200)

    product_code = models.CharField(
        max_length=30,
        unique=True,
        editable=False,
        blank=True
    )
    
    slug = models.SlugField(unique=True, blank=True)

    description = models.TextField()

    price = models.DecimalField(max_digits=10, decimal_places=2)
    discount_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        blank=True,
        null=True
    )


    stock = models.PositiveIntegerField(default=0)

    image = models.ImageField(upload_to="products/")

    is_available = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    status = models.CharField(
        choices=STATUS_TYPE,
        max_length=30,
        default="Stock"
    )



    def save(self, *args, **kwargs):

        if not self.product_code:
            self.product_code = generate_product_code()

        if not self.slug:
            self.slug = slugify(
                f"{self.name}-{self.product_code}"
            )

        # stock status
        if self.stock > 0:
            self.status = "Stock"
        else:
            self.status = "Out of stock"


        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.name} - {self.price}'


class ProductImage(models.Model):

    IMAGE_TYPE_CHOICES = [
        ("secondary", "Secondary"),
        ("gallery", "Gallery"),
    ]

    product = models.ForeignKey(
        ProductsModel,
        on_delete=models.CASCADE,
        related_name="images"
    )

    image = models.ImageField(
        upload_to="products/gallery/"
    )

    image_type = models.CharField(
        max_length=20,
        choices=IMAGE_TYPE_CHOICES
    )

    sort_order = models.PositiveIntegerField(
        default=0
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["sort_order", "created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["product", "image_type"],
                condition=models.Q(
                    image_type="secondary"
                ),
                name="unique_secondary_image_per_product"
            )
        ]

    def __str__(self):
        return f"{self.product.name} - {self.image_type}"

        

class ProductSize(models.Model):

    SIZE_CHOICES = [
        ('M', 'M'),
        ('L', 'L'),
        ('XL', 'XL'),
        ('XXL', 'XXL'),
    ]

    product = models.ForeignKey(
        ProductsModel,
        on_delete=models.CASCADE,
        related_name='sizes'
    )

    size = models.CharField(
        max_length=30
    )

    stock = models.PositiveIntegerField(
        default=0
    )

    is_available = models.BooleanField(
        default=True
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
                fields=['product', 'size'],
                name='unique_product_size'
            )
        ]
        ordering = ['size']

    def __str__(self):
        return f'{self.product.name} - {self.size}'


# =========================================================
# COUPON
# =========================================================

class Coupon(models.Model):

    DISCOUNT_TYPE_CHOICES = [
        ("percentage", "Percentage"),
        ("fixed", "Fixed Amount"),
    ]

    code = models.CharField(
        max_length=50,
        unique=True
    )

    description = models.CharField(
        max_length=255,
        blank=True
    )

    discount_type = models.CharField(
        max_length=20,
        choices=DISCOUNT_TYPE_CHOICES,
        default="percentage"
    )

    discount_value = models.DecimalField(
        max_digits=10,
        decimal_places=2
    )

    minimum_order_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0
    )

    maximum_discount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True
    )

    start_date = models.DateTimeField()

    expiry_date = models.DateTimeField()

    usage_limit = models.PositiveIntegerField(
        null=True,
        blank=True
    )

    used_count = models.PositiveIntegerField(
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
        return self.code

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Coupon"
        verbose_name_plural = "Coupons"

# =========================================================
# SAFALOOM ABOUT PAGE
# =========================================================

class AboutPage(models.Model):
    """
    Main editable content for the SAFALOOM public About / Brand Profile page.
    Keep only ONE active AboutPage record.
    """

    # -----------------------------------------------------
    # HERO
    # -----------------------------------------------------
    hero_eyebrow = models.CharField(
        max_length=80,
        default="SAFALOOM"
    )

    hero_title = models.CharField(
        max_length=160,
        default="DEFINED BY SIMPLICITY."
    )

    hero_description = models.TextField(
        blank=True
    )

    hero_image = models.ImageField(
        upload_to="about/",
        blank=True,
        null=True
    )

    # -----------------------------------------------------
    # WHO WE ARE
    # -----------------------------------------------------
    who_title = models.CharField(
        max_length=160,
        default="WHO IS SAFALOOM?"
    )

    who_content = models.TextField(
        blank=True
    )

    who_image = models.ImageField(
        upload_to="about/",
        blank=True,
        null=True
    )

    # -----------------------------------------------------
    # BRAND ORIGIN
    # -----------------------------------------------------
    origin_title = models.CharField(
        max_length=160,
        default="WHERE IT BEGAN"
    )

    origin_content = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # VISION
    # -----------------------------------------------------
    vision_title = models.CharField(
        max_length=160,
        default="OUR VISION"
    )

    vision_statement = models.CharField(
        max_length=300,
        blank=True
    )

    vision_content = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # MADE FOR THE MODERN MAN
    # -----------------------------------------------------
    modern_title = models.CharField(
        max_length=160,
        default="MADE FOR THE MODERN MAN"
    )

    modern_content = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # SAFALOOM AESTHETIC
    # -----------------------------------------------------
    aesthetic_title = models.CharField(
        max_length=160,
        default="THE SAFALOOM AESTHETIC"
    )

    aesthetic_content = models.TextField(
        blank=True
    )

    aesthetic_image = models.ImageField(
        upload_to="about/",
        blank=True,
        null=True
    )

    # -----------------------------------------------------
    # QUALITY
    # -----------------------------------------------------
    quality_title = models.CharField(
        max_length=160,
        default="QUALITY IS NOT AN OPTION."
    )

    quality_intro = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # TRANSPARENCY
    # -----------------------------------------------------
    transparency_title = models.CharField(
        max_length=160,
        default="OUR COMMITMENT TO TRANSPARENCY"
    )

    transparency_content = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # WHY SAFALOOM
    # -----------------------------------------------------
    why_title = models.CharField(
        max_length=160,
        default="WHY SAFALOOM?"
    )

    why_content = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # SAFALOOM AT A GLANCE
    # -----------------------------------------------------
    profile_title = models.CharField(
        max_length=160,
        default="SAFALOOM AT A GLANCE"
    )

    profile_category = models.CharField(
        max_length=120,
        default="Men's Fashion"
    )

    profile_focus = models.CharField(
        max_length=120,
        default="Modern Menswear"
    )

    profile_style = models.CharField(
        max_length=120,
        default="Minimal & Refined"
    )

    profile_values = models.CharField(
        max_length=255,
        default="Quality • Design • Comfort • Confidence"
    )

    profile_products = models.CharField(
        max_length=255,
        default="T-Shirts • Shirts • Punjabi"
    )

    # -----------------------------------------------------
    # FINAL BRAND STATEMENT
    # -----------------------------------------------------
    final_title = models.CharField(
        max_length=160,
        default="MINIMAL. MASCULINE. TIMELESS."
    )

    final_content = models.TextField(
        blank=True
    )

    final_statement = models.CharField(
        max_length=160,
        default="WEAR YOUR CONFIDENCE."
    )

    cta_text = models.CharField(
        max_length=80,
        default="EXPLORE COLLECTION"
    )

    final_image = models.ImageField(
        upload_to="about/",
        blank=True,
        null=True
    )

    # -----------------------------------------------------
    # STATUS
    # -----------------------------------------------------
    is_published = models.BooleanField(
        default=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        verbose_name = "About Page"
        verbose_name_plural = "About Page"

    def __str__(self):
        return "SAFALOOM About Page"


# =========================================================
# SAFALOOM ABOUT — BRAND VALUES
# =========================================================

class AboutValue(models.Model):

    about_page = models.ForeignKey(
        AboutPage,
        on_delete=models.CASCADE,
        related_name="values"
    )

    title = models.CharField(
        max_length=80
    )

    description = models.TextField()

    icon = models.CharField(
        max_length=80,
        blank=True,
        help_text="Example: bi bi-gem"
    )

    display_order = models.PositiveIntegerField(
        default=0
    )

    is_active = models.BooleanField(
        default=True
    )

    class Meta:
        ordering = [
            "display_order",
            "id"
        ]

    def __str__(self):
        return self.title


# =========================================================
# SAFALOOM ABOUT — QUALITY COMMITMENTS
# =========================================================

class AboutQuality(models.Model):

    about_page = models.ForeignKey(
        AboutPage,
        on_delete=models.CASCADE,
        related_name="quality_items"
    )

    title = models.CharField(
        max_length=100
    )

    description = models.TextField()

    icon = models.CharField(
        max_length=80,
        blank=True,
        help_text="Example: bi bi-check2-circle"
    )

    display_order = models.PositiveIntegerField(
        default=0
    )

    is_active = models.BooleanField(
        default=True
    )

    class Meta:
        ordering = [
            "display_order",
            "id"
        ]

        verbose_name = "About Quality Commitment"
        verbose_name_plural = "About Quality Commitments"

    def __str__(self):
        return self.title


# =========================================================
# SAFALOOM ABOUT — BRAND JOURNEY
# =========================================================

class AboutJourney(models.Model):

    about_page = models.ForeignKey(
        AboutPage,
        on_delete=models.CASCADE,
        related_name="journey_items"
    )

    year = models.CharField(
        max_length=20
    )

    title = models.CharField(
        max_length=160
    )

    description = models.TextField(
        blank=True
    )

    image = models.ImageField(
        upload_to="about/journey/",
        blank=True,
        null=True
    )

    display_order = models.PositiveIntegerField(
        default=0
    )

    is_active = models.BooleanField(
        default=True
    )

    class Meta:
        ordering = [
            "display_order",
            "year",
            "id"
        ]

    def __str__(self):
        return f"{self.year} — {self.title}"



# =========================================================
# SAFALOOM CONTACT PAGE
# =========================================================

class ContactPage(models.Model):

    # -----------------------------------------------------
    # MAIN CONTACT / HERO
    # -----------------------------------------------------

    hero_eyebrow = models.CharField(
        max_length=80,
        default="CONTACT SAFALOOM"
    )

    hero_title = models.CharField(
        max_length=160,
        default="GET IN TOUCH"
    )

    hero_description = models.TextField(
        blank=True
    )

    form_button_text = models.CharField(
        max_length=80,
        default="SEND MESSAGE"
    )

    desktop_image = models.ImageField(
        upload_to="contact/",
        blank=True,
        null=True
    )

    mobile_image = models.ImageField(
        upload_to="contact/",
        blank=True,
        null=True
    )

    image_alt = models.CharField(
        max_length=255,
        default="SAFALOOM Contact"
    )

    # -----------------------------------------------------
    # CONTACT INFORMATION
    # -----------------------------------------------------

    contact_info_title = models.CharField(
        max_length=160,
        default="CONTACT INFORMATION"
    )

    email = models.EmailField(
        blank=True
    )

    phone = models.CharField(
        max_length=30,
        blank=True
    )

    whatsapp = models.CharField(
        max_length=30,
        blank=True
    )

    address = models.TextField(
        blank=True
    )

    support_hours = models.CharField(
        max_length=160,
        blank=True
    )

    # -----------------------------------------------------
    # HOW CAN WE HELP
    # -----------------------------------------------------

    help_title = models.CharField(
        max_length=160,
        default="HOW CAN WE HELP?"
    )

    help_description = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # FAQ
    # -----------------------------------------------------

    faq_title = models.CharField(
        max_length=160,
        default="FREQUENTLY ASKED QUESTIONS"
    )

    # -----------------------------------------------------
    # SOCIAL
    # -----------------------------------------------------

    social_title = models.CharField(
        max_length=160,
        default="STAY CONNECTED"
    )

    social_description = models.TextField(
        blank=True
    )

    # -----------------------------------------------------
    # FINAL CTA
    # -----------------------------------------------------

    final_title = models.CharField(
        max_length=160,
        default="READY TO TALK?"
    )

    final_description = models.TextField(
        blank=True
    )

    final_button_text = models.CharField(
        max_length=80,
        default="CONTACT US"
    )

    final_button_link = models.CharField(
        max_length=255,
        default="/contact/"
    )

    # -----------------------------------------------------
    # SECTION VISIBILITY
    # -----------------------------------------------------

    main_is_active = models.BooleanField(
        default=True
    )

    info_is_active = models.BooleanField(
        default=True
    )

    help_is_active = models.BooleanField(
        default=True
    )

    faq_is_active = models.BooleanField(
        default=True
    )

    social_is_active = models.BooleanField(
        default=True
    )

    final_is_active = models.BooleanField(
        default=True
    )

    # -----------------------------------------------------
    # SECTION DISPLAY ORDER
    # -----------------------------------------------------

    main_order = models.PositiveIntegerField(
        default=1
    )

    info_order = models.PositiveIntegerField(
        default=2
    )

    help_order = models.PositiveIntegerField(
        default=3
    )

    faq_order = models.PositiveIntegerField(
        default=4
    )

    social_order = models.PositiveIntegerField(
        default=5
    )

    final_order = models.PositiveIntegerField(
        default=6
    )

    # -----------------------------------------------------
    # STATUS
    # -----------------------------------------------------

    is_published = models.BooleanField(
        default=True
    )

    updated_at = models.DateTimeField(
        auto_now=True
    )

    class Meta:
        verbose_name = "Contact Page"
        verbose_name_plural = "Contact Page"

    def __str__(self):
        return "SAFALOOM Contact Page"


# =========================================================
# SAFALOOM CONTACT — SERVICES
# =========================================================

class ContactService(models.Model):

    contact_page = models.ForeignKey(
        ContactPage,
        on_delete=models.CASCADE,
        related_name="services"
    )

    title = models.CharField(
        max_length=120
    )

    description = models.TextField()

    icon = models.CharField(
        max_length=80,
        blank=True,
        help_text="Example: bi bi-headset"
    )

    display_order = models.PositiveIntegerField(
        default=0
    )

    is_active = models.BooleanField(
        default=True
    )

    class Meta:
        ordering = [
            "display_order",
            "id"
        ]

        verbose_name = "Contact Service"
        verbose_name_plural = "Contact Services"

    def __str__(self):
        return self.title

# =========================================================
# SAFALOOM CONTACT — FAQ
# =========================================================

class ContactFAQ(models.Model):

    contact_page = models.ForeignKey(
        ContactPage,
        on_delete=models.CASCADE,
        related_name="faqs"
    )

    question = models.CharField(
        max_length=255
    )

    answer = models.TextField()

    display_order = models.PositiveIntegerField(
        default=0
    )

    is_active = models.BooleanField(
        default=True
    )

    class Meta:
        ordering = [
            "display_order",
            "id"
        ]

        verbose_name = "Contact FAQ"
        verbose_name_plural = "Contact FAQs"

    def __str__(self):
        return self.question



# =========================================================
# SAFALOOM CONTACT — SOCIAL LINKS
# =========================================================

class ContactSocialLink(models.Model):

    contact_page = models.ForeignKey(
        ContactPage,
        on_delete=models.CASCADE,
        related_name="social_links"
    )

    platform = models.CharField(
        max_length=50
    )

    url = models.URLField(
        max_length=500
    )

    icon = models.CharField(
        max_length=80,
        blank=True,
        help_text="Example: bi bi-instagram"
    )

    display_order = models.PositiveIntegerField(
        default=0
    )

    is_active = models.BooleanField(
        default=True
    )

    class Meta:
        ordering = [
            "display_order",
            "id"
        ]

        verbose_name = "Contact Social Link"
        verbose_name_plural = "Contact Social Links"

    def __str__(self):
        return self.platform


# =========================================================
# SAFALOOM CONTACT — CUSTOMER MESSAGES
# =========================================================

class ContactMessage(models.Model):

    name = models.CharField(
        max_length=120
    )

    email = models.EmailField()

    phone = models.CharField(
        max_length=30,
        blank=True
    )

    subject = models.CharField(
        max_length=200,
        blank=True
    )

    message = models.TextField()

    is_read = models.BooleanField(
        default=False
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = [
            "-created_at"
        ]

        verbose_name = "Contact Message"
        verbose_name_plural = "Contact Messages"

    def __str__(self):
        return f"{self.name} — {self.subject or 'No Subject'}"

# =========================================================
# SAFALOOM ADMIN INVITATION
# =========================================================

class AdminInvitation(models.Model):

    ROLE_CHOICES = [
        ("Manager", "Manager"),
        ("Support", "Support"),
        ("Warehouse", "Warehouse"),
    ]

    email = models.EmailField(
        db_index=True
    )

    role = models.CharField(
        max_length=20,
        choices=ROLE_CHOICES
    )

    token_hash = models.CharField(
        max_length=64,
        unique=True
    )

    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="sent_admin_invitations"
    )

    accepted_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="accepted_admin_invitations"
    )

    expires_at = models.DateTimeField()

    accepted_at = models.DateTimeField(
        null=True,
        blank=True
    )

    revoked_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Admin Invitation"
        verbose_name_plural = "Admin Invitations"

    @property
    def status(self):

        if self.revoked_at:
            return "Revoked"

        if self.accepted_at:
            return "Accepted"

        if self.expires_at <= timezone.now():
            return "Expired"

        return "Pending"

    def __str__(self):
        return f"{self.email} - {self.role}"


# =========================================================
# SAFALOOM SUPPORT CENTER
# =========================================================

class HelpCenterSettings(models.Model):

    hero_eyebrow = models.CharField(
        max_length=80,
        default="SAFALOOM SUPPORT"
    )

    hero_title = models.CharField(
        max_length=160,
        default="HOW CAN WE HELP YOU?"
    )

    hero_description = models.TextField(
        blank=True,
        default="Find answers and get the support you need."
    )

    search_placeholder = models.CharField(
        max_length=160,
        default="Search for help..."
    )

    # WhatsApp Support
    whatsapp_is_active = models.BooleanField(default=True)
    whatsapp_number = models.CharField(
        max_length=30,
        blank=True,
        help_text="Include country code. Example: 8801XXXXXXXXX"
    )

    # Messenger Support
    messenger_is_active = models.BooleanField(default=True)
    messenger_url = models.URLField(blank=True)

    # Other Contact Options
    phone_is_active = models.BooleanField(default=True)
    support_phone = models.CharField(max_length=30, blank=True)

    email_is_active = models.BooleanField(default=True)
    support_email = models.EmailField(blank=True)

    support_hours = models.CharField(
        max_length=160,
        blank=True
    )

    response_time = models.CharField(
        max_length=160,
        blank=True,
        help_text="Example: We usually respond within 24 hours."
    )

    is_published = models.BooleanField(default=True)

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Support Center Settings"
        verbose_name_plural = "Support Center Settings"

    def __str__(self):
        return "SAFALOOM Support Center Settings"

    @classmethod
    def get_settings(cls):
        settings, created = cls.objects.get_or_create(pk=1)
        return settings


class HelpCategory(models.Model):

    title = models.CharField(max_length=120)

    slug = models.SlugField(
        max_length=140,
        unique=True,
        blank=True
    )

    description = models.TextField(blank=True)

    display_order = models.PositiveIntegerField(default=0)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Help Category"
        verbose_name_plural = "Help Categories"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class HelpArticle(models.Model):

    category = models.ForeignKey(
        HelpCategory,
        on_delete=models.CASCADE,
        related_name="articles"
    )

    title = models.CharField(max_length=180)

    slug = models.SlugField(
        max_length=200,
        unique=True,
        blank=True
    )

    content = models.TextField()

    display_order = models.PositiveIntegerField(default=0)

    is_featured = models.BooleanField(default=False)

    is_published = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Help Article"
        verbose_name_plural = "Help Articles"

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title


class HelpFAQ(models.Model):

    category = models.ForeignKey(
        HelpCategory,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="faqs"
    )

    question = models.CharField(max_length=255)

    answer = models.TextField()

    display_order = models.PositiveIntegerField(default=0)

    is_active = models.BooleanField(default=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "id"]
        verbose_name = "Support FAQ"
        verbose_name_plural = "Support FAQs"

    def __str__(self):
        return self.question


class Notification(models.Model):

    CATEGORY_CHOICES = [
        ("order", "Order"),
        ("payment", "Payment"),
        ("message", "Message"),
        ("offer", "Offer"),
        ("return_exchange", "Return & Exchange"),
        ("announcement", "Announcement"),
        ("system", "System"),
    ]

    AUDIENCE_CHOICES = [
        ("all", "All Customers & Guests"),
        ("registered", "Registered Customers"),
        ("guests", "Guest Visitors"),
        ("selected", "Selected Customers"),
    ]

    title = models.CharField(max_length=180)
    message = models.TextField()

    category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        default="announcement"
    )

    audience = models.CharField(
        max_length=20,
        choices=AUDIENCE_CHOICES,
        default="all"
    )

    action_url = models.CharField(max_length=500, blank=True)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="created_notifications"
    )

    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Notification"
        verbose_name_plural = "Notifications"

    def __str__(self):
        return self.title


class NotificationRecipient(models.Model):

    notification = models.ForeignKey(
        Notification,
        on_delete=models.CASCADE,
        related_name="recipients"
    )

    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="received_notifications"
    )

    guest_token = models.CharField(
        max_length=64,
        blank=True,
        default=""
    )

    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["notification", "customer"],
                condition=models.Q(customer__isnull=False),
                name="unique_notification_customer"
            ),
            models.UniqueConstraint(
                fields=["notification", "guest_token"],
                condition=~models.Q(guest_token=""),
                name="unique_notification_guest"
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(customer__isnull=False, guest_token="")
                    | (
                        models.Q(customer__isnull=True)
                        & ~models.Q(guest_token="")
                    )
                ),
                name="notification_recipient_one_target"
            ),
        ]

    def __str__(self):
        if self.customer:
            return f"{self.notification.title} — {self.customer.username}"

        return f"{self.notification.title} — Guest"


# =========================================================
# SAFALOOM STAFF NOTIFICATION SYSTEM
# =========================================================

class StaffNotification(models.Model):

    CATEGORY_CHOICES = [
        ("contact_message", "Contact Message"),
    ]

    title = models.CharField(max_length=180)

    message = models.TextField()

    category = models.CharField(
        max_length=30,
        choices=CATEGORY_CHOICES,
        default="contact_message"
    )

    contact_message = models.ForeignKey(
        ContactMessage,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="staff_notifications"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

class StaffNotificationRecipient(models.Model):

    notification = models.ForeignKey(
        StaffNotification,
        on_delete=models.CASCADE,
        related_name="recipients"
    )

    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="received_staff_notifications"
    )

    is_read = models.BooleanField(default=False)

    read_at = models.DateTimeField(
        null=True,
        blank=True
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

        constraints = [
            models.UniqueConstraint(
                fields=["notification", "staff"],
                name="unique_staff_notification_recipient"
            )
        ]

    def __str__(self):
        return f"{self.notification.title} — {self.staff.username}"
