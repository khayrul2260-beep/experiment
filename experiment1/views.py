from django.shortcuts import render, redirect, get_object_or_404
from admin_dashboard.models import *
from .models import *
from django.http import JsonResponse
from types import SimpleNamespace
from django.db import transaction
from django.views.decorators.http import require_POST
from django.db.models import Q, Sum
from decimal import Decimal
from datetime import timedelta
from django.utils import timezone
from .coupon_utils import validate_coupon
from .location_data import (
    DISTRICT_AREAS,
    DISTRICTS,
    DHAKA_CITY_AREAS,
)
from django.contrib import messages
from django.contrib.auth import get_user_model
from admin_dashboard.permissions import get_admin_role
from sms_service.services import send_order_sms
from .order_email_service import send_order_received_email

def add_business_days(start_date, business_days):
    current_date = start_date
    added_days = 0

    while added_days < business_days:

        current_date += timedelta(days=1)

        # Friday = 4
        # Saturday = 5
        if current_date.weekday() in (4, 5):
            continue

        added_days += 1

    return current_date

# =========================================================
# GUEST CART HELPERS
# =========================================================

def _get_guest_cart(request):

    return request.session.get(
        "guest_cart",
        {}
    )


def _save_guest_cart(request, guest_cart):

    request.session["guest_cart"] = guest_cart

    request.session.modified = True


def _clear_guest_cart(request):

    request.session.pop(
        "guest_cart",
        None
    )

    request.session.modified = True



# =========================================================
# BUILD GUEST CART ITEMS
# =========================================================
def _get_guest_cart_items(request):

    guest_cart = _get_guest_cart(request)

    cart_items = []

    valid_cart = {}

    for cart_key, data in guest_cart.items():

        product = ProductsModel.objects.filter(
            id=data.get("product_id"),
            is_available=True
        ).first()

        if not product:
            continue

        # ==========================================
        # SIZE-BASED PRODUCT
        # ==========================================

        if product.category.has_sizes:

            product_size = ProductSize.objects.filter(
                id=data.get("size_id"),
                product=product,
                is_available=True,
                stock__gt=0
            ).first()

            if not product_size:
                continue

            stock = product_size.stock
            size = product_size.size

            valid_cart[cart_key] = {
                "product_id": product.id,
                "size_id": product_size.id,
                "quantity": data.get("quantity", 1),
            }

        # ==========================================
        # NO-SIZE PRODUCT
        # ==========================================

        else:

            product_size = None
            stock = product.stock
            size = ""

            if stock <= 0:
                continue

            valid_cart[cart_key] = {
                "product_id": product.id,
                "size_id": None,
                "quantity": data.get("quantity", 1),
            }

        # ==========================================
        # QUANTITY VALIDATION
        # ==========================================

        try:
            quantity = int(data.get("quantity", 1))
        except (TypeError, ValueError):
            quantity = 1

        if quantity < 1:
            continue

        if quantity > stock:
            quantity = stock

        valid_cart[cart_key]["quantity"] = quantity

        # ==========================================
        # PRICE CALCULATION
        # ==========================================

        unit_price = (
            product.discount_price
            if product.discount_price
            else product.price
        )

        total_price = unit_price * quantity

        cart_item = SimpleNamespace(
            key=cart_key,
            product=product,
            product_size=product_size,
            size=size,
            quantity=quantity,
            unit_price=unit_price,
            total_price=total_price,
        )

        cart_items.append(cart_item)

    # ==========================================
    # SAVE VALID CART
    # ==========================================

    _save_guest_cart(
        request,
        valid_cart
    )

    return cart_items

# =========================================================
# GUEST CART SUMMARY
# =========================================================

def _get_guest_cart_summary(cart_items):

    total_items = sum(
        item.quantity
        for item in cart_items
    )


    subtotal = sum(
        item.total_price
        for item in cart_items
    )


    return SimpleNamespace(

        total_items=total_items,

        subtotal=subtotal,

    )

# =========================================================
# BUY NOW CHECKOUT ITEMS
# =========================================================

def _get_buy_now_cart_items(request):

    data = request.session.get("buy_now_checkout")

    if not data:
        return []

    product = ProductsModel.objects.filter(
        id=data.get("product_id"),
        is_available=True
    ).first()

    if not product:
        return []

    product_size = None

    # SIZE-BASED PRODUCT
    if product.category.has_sizes:

        product_size = ProductSize.objects.filter(
            id=data.get("size_id"),
            product=product,
            is_available=True,
            stock__gt=0
        ).first()

        if not product_size:
            return []

        stock = product_size.stock
        size = product_size.size
        key = f"{product.id}_{product_size.id}"

    # NO-SIZE PRODUCT
    else:

        stock = product.stock
        size = ""
        key = f"{product.id}_no_size"

    try:
        quantity = int(data.get("quantity", 1))
    except (TypeError, ValueError):
        return []

    if quantity < 1 or quantity > stock:
        return []

    unit_price = (
        product.discount_price
        if product.discount_price
        else product.price
    )

    total_price = unit_price * quantity

    return [
        SimpleNamespace(
            key=key,
            product=product,
            product_size=product_size,
            size=size,
            quantity=quantity,
            unit_price=unit_price,
            total_price=total_price,
        )
    ]

# =========================================================
# DELIVERY CHARGE CALCULATION
# =========================================================

def _get_delivery_charge(city="", area=""):

    # No delivery location selected
    if not city or not area:
        return Decimal("0.00")

    settings = OrderSettings.get_settings()

    # Inside Dhaka City
    if (
        city == "Dhaka"
        and area in DHAKA_CITY_AREAS
    ):
        return Decimal(
            str(settings.inside_dhaka_charge)
        )

    # Outside Dhaka City
    return Decimal(
        str(settings.outside_dhaka_charge)
    )
# =========================================================
# CART PRICING + COUPON SUMMARY
# =========================================================

def _get_cart_pricing(
    request,
    cart_items,
    is_guest=False,
    is_buy_now=False,
    city="",
    area=""
):

    subtotal = Decimal("0.00")

    # -----------------------------------------------------
    # CALCULATE SUBTOTAL
    # -----------------------------------------------------

    for item in cart_items:

        subtotal += Decimal(
            str(item.total_price)
        )

    # -----------------------------------------------------
    # DEFAULT VALUES
    # -----------------------------------------------------

    delivery_charge = _get_delivery_charge(
        city,
        area
    )

    discount = Decimal("0.00")

    coupon = None

    coupon_session_key = (
        "buy_now_coupon_code"
        if is_buy_now
        else "coupon_code"
    )

    coupon_code = request.session.get(
        coupon_session_key
    )

    coupon_error = None

    # -----------------------------------------------------
    # VALIDATE SESSION COUPON
    # -----------------------------------------------------

    if coupon_code:

        try:

            coupon = Coupon.objects.get(
                code__iexact=coupon_code
            )

        except Coupon.DoesNotExist:

            request.session.pop(
                coupon_session_key,
                None
            )

            request.session.modified = True

            coupon = None

        if coupon:

            result = validate_coupon(
                coupon.code,
                subtotal,
                coupon=coupon
            )

            if result["valid"]:

                discount = result["discount"]

            else:

                coupon_error = result["message"]

                request.session.pop(
                    coupon_session_key,
                    None
                )

                request.session.modified = True

                coupon = None

    # -----------------------------------------------------
    # FINAL TOTAL
    # -----------------------------------------------------

    total_amount = (
        subtotal
        + delivery_charge
        - discount
    )

    if total_amount < Decimal("0.00"):

        total_amount = Decimal("0.00")

    # -----------------------------------------------------
    # RETURN PRICING DATA
    # -----------------------------------------------------

    return {
        "subtotal": subtotal,
        "coupon": coupon,
        "coupon_code": (
            coupon.code
            if coupon
            else ""
        ),
        "discount": discount,
        "delivery_charge": delivery_charge,
        "total_amount": total_amount,
        "coupon_error": coupon_error,
    }

# =========================================================
# HOME MAIN
# ========================================================= 

def home_page(request):

    home_page = HomePage.objects.first()

    if not home_page:
        home_page = HomePage.objects.create()

    hero_slides = home_page.hero_slides.filter(
        is_active=True
    ).order_by("display_order")

    new_arrivals = ProductsModel.objects.filter(
        is_available=True,
    ).order_by("-created_at")[:15]

    for product in new_arrivals:

        if product.category and product.category.has_sizes:

            product.first_available_size = product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).order_by("id").first()

            product.is_out_of_stock = (
                product.first_available_size is None
            )

        else:
            product.first_available_size = None
            product.is_out_of_stock = product.stock <= 0

    all_products = ProductsModel.objects.filter(
        is_available=True
    ).order_by("-created_at")[:15]

    for product in all_products:

        if product.category and product.category.has_sizes:

            product.first_available_size = product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).order_by("id").first()

            product.is_out_of_stock = (
                product.first_available_size is None
            )

        else:

            product.first_available_size = None
            product.is_out_of_stock = product.stock <= 0
    featured_products = ProductsModel.objects.filter(
        is_available=True,
        is_featured=True
    ).order_by("-created_at")[:10]

    for product in featured_products:

        if product.category and product.category.has_sizes:

            product.first_available_size = product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).order_by("id").first()

            product.is_out_of_stock = (
                product.first_available_size is None
            )

        else:

            product.first_available_size = None
            product.is_out_of_stock = product.stock <= 0

    categories = Category.objects.all()

    context = {
        "home_page": home_page,
        "hero_slides": hero_slides,
        "new_arrivals": new_arrivals,
        "all_products": all_products,
        "featured_products": featured_products,
        "categories": categories,
    }

    return render(
        request,
        "customer/home.html",
        context
    )


def product_detail_page(request, slug):

    # ==================================================
    # GET PRODUCT
    # ==================================================

    product = get_object_or_404(
        ProductsModel,
        slug=slug,
        is_available=True
    )
    # ==================================================
    # GET ORDER SETTINGS
    # ==================================================

    order_settings = OrderSettings.get_settings()

    # ==================================================
    # GET PRODUCT SIZES
    # ==================================================

    sizes = product.sizes.all()

    # ==================================================
    # CHECK STOCK
    # ==================================================
    # ==================================================
    # CHECK STOCK
    # ==================================================

    if product.category.has_sizes:

        has_stock = product.sizes.filter(
            is_available=True,
            stock__gt=0
        ).exists()

    else:

        has_stock = product.stock > 0
    # ==================================================
    # GET PRODUCT IMAGES
    # ==================================================

    product_images = product.images.all().order_by(
        "sort_order",
        "created_at"
    )

    secondary_image = product_images.filter(
        image_type="secondary"
    ).first()

    gallery_images = product_images.filter(
        image_type="gallery"
    )

    # ==================================================
    # SUGGESTED PRODUCTS
    # ==================================================

    related_products = []

    if product.category_id:
        related_products = list(
            ProductsModel.objects.filter(
                category_id=product.category_id,
                is_available=True,
                stock__gt=0
            )
            .exclude(id=product.id)
            .prefetch_related("sizes")
            .order_by("-is_featured", "-created_at")[:8]
        )

    # ==================================================
    # FALLBACK PRODUCTS
    # ==================================================

    if len(related_products) < 8:

        existing_ids = [product.id] + [
            item.id for item in related_products
        ]

        remaining_products = ProductsModel.objects.filter(
            is_available=True,
            stock__gt=0
        ).exclude(
            id__in=existing_ids
        ).prefetch_related(
            "sizes"
        ).order_by(
            "-is_featured",
            "-created_at"
        )[:8 - len(related_products)]

        related_products.extend(remaining_products)

    # ==================================================
    # FIRST AVAILABLE SIZE
    # ==================================================

    for item in related_products:
        item.suggested_first_size = item.sizes.filter(
            is_available=True,
            stock__gt=0
        ).first()

    # ==================================================
    # WISHLIST PRODUCTS
    # ==================================================

    wishlist_product_ids = set()

    if request.user.is_authenticated:
        wishlist_product_ids = set(
            WishlistItem.objects.filter(
                wishlist__user=request.user,
                product__in=related_products
            ).values_list(
                "product_id",
                flat=True
            )
        )

    # ==================================================
    # CONTEXT
    # ==================================================

    context = {
        "product": product,
        "order_settings": order_settings,
        "sizes": sizes,
        "has_stock": has_stock,
        "main_image": product.image,
        "secondary_image": secondary_image,
        "gallery_images": gallery_images,
        "related_products": related_products,
        "wishlist_product_ids": wishlist_product_ids,

    }

    # ==================================================
    # RENDER
    # ==================================================

    return render(
        request,
        "customer/product_detail.html",
        context
    )
    
def category_products_page(request, slug):

    # ==================================================
    # GET CATEGORY
    # ==================================================

    category = get_object_or_404(
        Category,
        slug=slug,
        is_active=True
    )


    # ==================================================
    # GET CATEGORY PRODUCTS
    # ==================================================

    products = category.products.filter(
        is_available=True
    ).order_by('-created_at')


    # ==================================================
    # CHECK PRODUCT STOCK
    # ==================================================

    for product in products:

        if category.has_sizes:

            product.first_available_size = product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).order_by("id").first()

            product.is_out_of_stock = (
                product.first_available_size is None
            )

        else:

            product.first_available_size = None
            product.is_out_of_stock = product.stock <= 0



    # ==================================================
    # WISHLIST PRODUCTS
    # ==================================================

    wishlist_product_ids = set()

    if request.user.is_authenticated:
        wishlist_product_ids = set(
            WishlistItem.objects.filter(
                wishlist__user=request.user,
                product__in=products
            ).values_list(
                "product_id",
                flat=True
            )
        )


    # ==================================================
    # CONTEXT
    # ==================================================

    context = {
        'category': category,
        'products': products,
        'wishlist_product_ids': wishlist_product_ids,
    }
    # ==================================================
    # RENDER
    # ==================================================

    return render(
        request,
        'customer/category_products.html',
        context
    )

def about_page(request):
    """
    Display the published SAFALOOM About Page.
    Content is managed from Django Admin.
    """

    about = (
        AboutPage.objects
        .filter(is_published=True)
        .prefetch_related(
            "values",
            "quality_items",
            "journey_items",
        )
        .first()
    )

    return render(
        request,
        "customer/about.html",
        {
            "about": about,
        },
    )

# =========================================================
# CONTACT PAGE
# =========================================================

def contact_page(request):
    # -----------------------------------------
    # HANDLE CONTACT FORM SUBMISSION
    # -----------------------------------------

    if request.method == "POST":

        name = request.POST.get("name", "").strip()
        email = request.POST.get("email", "").strip()
        phone = request.POST.get("phone", "").strip()
        subject = request.POST.get("subject", "").strip()
        message_text = request.POST.get("message", "").strip()

        if not name or not email or not message_text:

            messages.error(
                request,
                "Please fill in all required fields."
            )

            return redirect(request.path)

        # Save customer message
        contact_message = ContactMessage.objects.create(
            name=name,
            email=email,
            phone=phone,
            subject=subject,
            message=message_text,
        )

        # Create staff notification
        notification = StaffNotification.objects.create(
            title=f"New contact message from {name}",
            message=(
                f"Subject: {subject or 'No Subject'}"
            ),
            category="contact_message",
            contact_message=contact_message,
        )

        # Find all active admin staff
        User = get_user_model()

        staff_members = [
            staff
            for staff in User.objects.filter(
                is_active=True,
                is_staff=True
            )
            if get_admin_role(staff)
        ]

        # Create individual notification recipients
        StaffNotificationRecipient.objects.bulk_create([
            StaffNotificationRecipient(
                notification=notification,
                staff=staff
            )
            for staff in staff_members
        ])

        messages.success(
            request,
            "Your message has been sent successfully."
        )

        return redirect(request.path)

    contact = ContactPage.objects.filter(
        is_published=True
    ).first()


    # -----------------------------------------
    # CONTACT PAGE NOT AVAILABLE
    # -----------------------------------------

    if not contact:

        return render(
            request,
            "customer/contact.html",
            {
                "contact_page": None,
                "services": [],
                "faqs": [],
                "social_links": [],
                "sections": [],
            }
        )


    # -----------------------------------------
    # DYNAMIC SECTIONS
    # -----------------------------------------

    sections = []


    if contact.main_is_active:

        sections.append({
            "name": "main",
            "order": contact.main_order,
        })


    if contact.info_is_active:

        sections.append({
            "name": "info",
            "order": contact.info_order,
        })


    if contact.help_is_active:

        sections.append({
            "name": "help",
            "order": contact.help_order,
        })


    if contact.faq_is_active:

        sections.append({
            "name": "faq",
            "order": contact.faq_order,
        })


    if contact.social_is_active:

        sections.append({
            "name": "social",
            "order": contact.social_order,
        })


    if contact.final_is_active:

        sections.append({
            "name": "final",
            "order": contact.final_order,
        })


    sections.sort(
        key=lambda section: (
            section["name"] == "social",
            section["order"]
        )
    )

    # -----------------------------------------
    # SERVICES
    # -----------------------------------------

    services = ContactService.objects.filter(
        contact_page=contact,
        is_active=True,
    ).order_by(
        "display_order",
        "id"
    )


    # -----------------------------------------
    # FAQ
    # -----------------------------------------

    faqs = ContactFAQ.objects.filter(
        contact_page=contact,
        is_active=True,
    ).order_by(
        "display_order",
        "id"
    )


    # -----------------------------------------
    # SOCIAL LINKS
    # -----------------------------------------

    social_links = ContactSocialLink.objects.filter(
        contact_page=contact,
        is_active=True,
    ).order_by(
        "display_order",
        "id"
    )


    # -----------------------------------------
    # CONTEXT
    # -----------------------------------------

    context = {

        "contact_page": contact,

        "services": services,

        "faqs": faqs,

        "social_links": social_links,

        "sections": sections,

    }


    return render(
        request,
        "customer/contact.html",
        context
    )

# =========================================================
# SAFALOOM SUPPORT CENTER
# =========================================================

def support_center_page(request):

    support = HelpCenterSettings.get_settings()

    if not support.is_published:
        return render(
            request,
            "customer/support_center.html",
            {
                "support": None,
                "categories": [],
                "faqs": [],
            }
        )

    categories = HelpCategory.objects.filter(
        is_active=True
    ).prefetch_related(
        "articles",
        "faqs"
    ).order_by(
        "display_order",
        "id"
    )

    faqs = HelpFAQ.objects.filter(
        is_active=True
    ).select_related(
        "category"
    ).order_by(
        "display_order",
        "id"
    )

    return render(
        request,
        "customer/support_center.html",
        {
            "support": support,
            "categories": categories,
            "faqs": faqs,
        }
    )

# =========================================================
# GUEST UPDATE CART
# =========================================================

def guest_update_cart(request, item_key):

    guest_cart = _get_guest_cart(request)

    if item_key not in guest_cart:
        return redirect("cart_page")

    data = guest_cart[item_key]

    product = ProductsModel.objects.filter(
        id=data.get("product_id"),
        is_available=True
    ).first()

    if not product:
        guest_cart.pop(item_key, None)
        _save_guest_cart(request, guest_cart)
        return redirect("cart_page")

    # SIZE-BASED PRODUCT
    if product.category.has_sizes:

        product_size = ProductSize.objects.filter(
            id=data.get("size_id"),
            product=product,
            is_available=True
        ).first()

        if not product_size:
            guest_cart.pop(item_key, None)
            _save_guest_cart(request, guest_cart)
            return redirect("cart_page")

        stock = product_size.stock

    # NO-SIZE PRODUCT
    else:

        stock = product.stock

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity <= 0 or stock <= 0:

        guest_cart.pop(item_key, None)

    else:

        if quantity > stock:
            quantity = stock

        guest_cart[item_key]["quantity"] = quantity

    _save_guest_cart(request, guest_cart)

    return redirect("cart_page")

# =========================================================
# GUEST REMOVE
# =========================================================

def guest_remove_from_cart(request, item_key):

    guest_cart = _get_guest_cart(request)


    guest_cart.pop(
        item_key,
        None
    )


    _save_guest_cart(
        request,
        guest_cart
    )


    return redirect("cart_page")

def clear_cart(request):

    if request.user.is_authenticated:

        cart = get_object_or_404(
            Cart,
            user=request.user
        )

        cart.items.all().delete()

        return redirect("cart_page")


    # Guest
    _clear_guest_cart(request)

    return redirect("cart_page")

def guest_add_another_size(request, item_key):

    guest_cart = _get_guest_cart(request)

    if item_key not in guest_cart:
        return redirect("cart_page")

    data = guest_cart[item_key]

    product = ProductsModel.objects.filter(
        id=data.get("product_id"),
        is_available=True
    ).first()

    if not product:
        return redirect("cart_page")

    size_id = request.POST.get("size_id")

    if not size_id:
        return redirect("cart_page")

    product_size = ProductSize.objects.filter(
        id=size_id,
        product=product,
        is_available=True
    ).first()

    if not product_size:
        return redirect("cart_page")

    if product_size.stock <= 0:
        return redirect("cart_page")

    try:
        quantity = int(
            request.POST.get(
                "quantity",
                1
            )
        )
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        quantity = 1

    if quantity > product_size.stock:
        quantity = product_size.stock

    new_key = f"{product.id}_{product_size.id}"

    # Same product + same size already exists
    if new_key in guest_cart:

        existing_quantity = int(
            guest_cart[new_key].get(
                "quantity",
                1
            )
        )

        new_quantity = (
            existing_quantity +
            quantity
        )

        if new_quantity > product_size.stock:
            new_quantity = product_size.stock

        guest_cart[new_key]["quantity"] = new_quantity

    else:

        guest_cart[new_key] = {
            "product_id": product.id,
            "size_id": product_size.id,
            "quantity": quantity,
        }

    _save_guest_cart(request, guest_cart)

    return redirect("cart_page")
# =========================================================
# GUEST UPDATE CART SIZE
# =========================================================

def guest_update_cart_size(request, item_key):

    guest_cart = _get_guest_cart(request)


    if item_key not in guest_cart:

        return redirect("cart_page")


    data = guest_cart[item_key]


    product = ProductsModel.objects.filter(
        id=data.get("product_id"),
        is_available=True
    ).first()


    if not product:

        return redirect("cart_page")


    size_id = request.POST.get("size_id")


    if not size_id:

        return redirect("cart_page")


    product_size = ProductSize.objects.filter(
        id=size_id,
        product=product,
        is_available=True
    ).first()


    if not product_size:

        return redirect("cart_page")


    if product_size.stock <= 0:

        return redirect("cart_page")


    quantity = data.get(
        "quantity",
        1
    )


    if quantity > product_size.stock:

        quantity = product_size.stock


    new_key = (
        f"{product.id}_{product_size.id}"
    )


    # Same product + same size already exists
    if (
        new_key != item_key
        and new_key in guest_cart
    ):

        existing_quantity = (
            guest_cart[new_key]["quantity"]
        )


        new_quantity = (
            existing_quantity +
            quantity
        )


        if new_quantity > product_size.stock:

            new_quantity = product_size.stock


        guest_cart[new_key]["quantity"] = (
            new_quantity
        )


        guest_cart.pop(
            item_key,
            None
        )


    else:

        guest_cart[new_key] = {

            "product_id": product.id,

            "size_id": product_size.id,

            "quantity": quantity,

        }


        if new_key != item_key:

            guest_cart.pop(
                item_key,
                None
            )


    _save_guest_cart(
        request,
        guest_cart
    )


    return redirect("cart_page")


# =========================================================
# BUY NOW — DIRECT CHECKOUT
# =========================================================

@require_POST
def buy_now_checkout(request, product_id):

    product = get_object_or_404(
        ProductsModel,
        id=product_id,
        is_available=True
    )

    size_id = request.POST.get("size_id")
    product_size = None

    # SIZE-BASED PRODUCT
    if product.category.has_sizes:

        if not size_id:
            return redirect(
                "product_detail_page",
                slug=product.slug
            )

        product_size = get_object_or_404(
            ProductSize,
            id=size_id,
            product=product,
            is_available=True
        )

        stock = product_size.stock

    # NO-SIZE PRODUCT
    else:

        stock = product.stock

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1 or stock < quantity:
        return redirect(
            "product_detail_page",
            slug=product.slug
        )

    request.session["buy_now_checkout"] = {
        "product_id": product.id,
        "size_id": product_size.id if product_size else None,
        "quantity": quantity,
    }

    request.session.modified = True

    return redirect("checkout_page")


# =========================================================
# SAFALOOM CART
# =========================================================

def add_to_cart(request, product_id):

    product = get_object_or_404(
        ProductsModel,
        id=product_id,
        is_available=True
    )

    size_id = request.POST.get("size_id")

    # ==========================================
    # SIZE-BASED PRODUCT
    # ==========================================

    if product.category.has_sizes:

        if not size_id:
            return redirect(
                "product_detail_page",
                slug=product.slug
            )

        product_size = get_object_or_404(
            ProductSize,
            id=size_id,
            product=product,
            is_available=True
        )

        stock = product_size.stock
        cart_size = product_size.size

        if stock <= 0:
            return redirect("cart_page")

        guest_size_id = product_size.id

    # ==========================================
    # NO-SIZE PRODUCT
    # ==========================================

    else:

        product_size = None
        cart_size = ""
        stock = product.stock
        guest_size_id = None

        if stock <= 0:
            return redirect("cart_page")

    # ==========================================
    # QUANTITY VALIDATION
    # ==========================================

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        quantity = 1

    if quantity > stock:
        quantity = stock

    # ==========================================
    # LOGGED-IN USER CART
    # ==========================================

    if request.user.is_authenticated:

        cart, created = Cart.objects.get_or_create(
            user=request.user
        )

        cart_item, created = CartItem.objects.get_or_create(
            cart=cart,
            product=product,
            size=cart_size,
            defaults={"quantity": quantity}
        )

        if not created:

            new_quantity = cart_item.quantity + quantity

            if new_quantity > stock:
                new_quantity = stock

            cart_item.quantity = new_quantity
            cart_item.save()

        return redirect("cart_page")

    # ==========================================
    # GUEST CART
    # ==========================================

    guest_cart = _get_guest_cart(request)

    cart_key = (
        f"{product.id}_{guest_size_id}"
        if guest_size_id
        else f"{product.id}_no_size"
    )

    if cart_key in guest_cart:

        new_quantity = (
            guest_cart[cart_key]["quantity"] + quantity
        )

        if new_quantity > stock:
            new_quantity = stock

        guest_cart[cart_key]["quantity"] = new_quantity

    else:

        guest_cart[cart_key] = {
            "product_id": product.id,
            "size_id": guest_size_id,
            "quantity": quantity,
        }

    _save_guest_cart(request, guest_cart)

    return redirect("cart_page")
# =========================================================
# CART PAGE
# =========================================================

def cart_page(request):

    # =====================================================
    # LOGGED-IN USER CART
    # =====================================================

    if request.user.is_authenticated:

        cart, created = Cart.objects.get_or_create(
            user=request.user
        )

        cart_items = (
            cart.items
            .select_related(
                "product"
            )
            .order_by(
                "-created_at"
            )
        )

        is_guest_cart = False

    # =====================================================
    # GUEST CART
    # =====================================================

    else:

        cart = None

        cart_items = _get_guest_cart_items(
            request
        )

        is_guest_cart = True

    # =====================================================
    # CART PRICING + COUPON
    # =====================================================

    pricing = _get_cart_pricing(
        request,
        cart_items,
        is_guest=is_guest_cart
    )

    # =====================================================
    # TOTAL ITEMS
    # =====================================================

    if is_guest_cart:

        guest_summary = _get_guest_cart_summary(
            cart_items
        )

        total_items = (
            guest_summary.total_items
        )

    else:

        total_items = sum(
            item.quantity
            for item in cart_items
        )

    # =====================================================
    # CONTEXT
    # =====================================================

    context = {

        # -------------------------------------------------
        # CART
        # -------------------------------------------------

        "cart": cart,

        "cart_items": cart_items,

        "is_guest_cart": is_guest_cart,

        "total_items": total_items,

        # -------------------------------------------------
        # PRICING
        # -------------------------------------------------

        "subtotal": pricing[
            "subtotal"
        ],

        "coupon": pricing[
            "coupon"
        ],

        "coupon_code": pricing[
            "coupon_code"
        ],

        "discount": pricing[
            "discount"
        ],

        "delivery_charge": pricing[
            "delivery_charge"
        ],

        "total_amount": pricing[
            "total_amount"
        ],

        "coupon_error": pricing[
            "coupon_error"
        ],
    }

    # =====================================================
    # RENDER
    # =====================================================

    return render(
        request,
        "customer/cart.html",
        context
    )

# =========================================================
# UPDATE CART
# =========================================================

def update_cart(request, item_id):
    if not request.user.is_authenticated:
        return redirect("customer_login")

    cart = get_object_or_404(
        Cart,
        user=request.user
    )

    cart_item = get_object_or_404(
        CartItem,
        id=item_id,
        cart=cart
    )

    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1

    if quantity <= 0:
        cart_item.delete()
        return redirect("cart_page")

    product = cart_item.product

    # ==========================================
    # SIZE-BASED PRODUCT
    # ==========================================

    if product.category.has_sizes:

        product_size = ProductSize.objects.filter(
            product=product,
            size=cart_item.size,
            is_available=True
        ).first()

        if not product_size or product_size.stock <= 0:
            cart_item.delete()
            return redirect("cart_page")

        stock = product_size.stock

    # ==========================================
    # NO-SIZE PRODUCT
    # ==========================================

    else:

        stock = product.stock

        if stock <= 0:
            cart_item.delete()
            return redirect("cart_page")

    if quantity > stock:
        quantity = stock

    cart_item.quantity = quantity
    cart_item.save()

    return redirect("cart_page")
# =========================================================
# UPDATE CART SIZE
# =========================================================

def update_cart_size(request, item_id):

    if not request.user.is_authenticated:
        return redirect("customer_login")


    # -----------------------------------------------------
    # GET USER CART
    # -----------------------------------------------------

    cart = get_object_or_404(
        Cart,
        user=request.user
    )


    # -----------------------------------------------------
    # GET CART ITEM
    # -----------------------------------------------------

    cart_item = get_object_or_404(
        CartItem,
        id=item_id,
        cart=cart
    )


    # -----------------------------------------------------
    # GET NEW SIZE
    # -----------------------------------------------------

    size_id = request.POST.get("size_id")

    if not size_id:
        return redirect("cart_page")


    # -----------------------------------------------------
    # GET PRODUCT SIZE
    # -----------------------------------------------------

    product_size = get_object_or_404(
        ProductSize,
        id=size_id,
        product=cart_item.product,
        is_available=True
    )


    # -----------------------------------------------------
    # CHECK STOCK
    # -----------------------------------------------------

    if product_size.stock <= 0:
        return redirect("cart_page")


    # -----------------------------------------------------
    # CHECK SAME PRODUCT + SAME SIZE
    # -----------------------------------------------------

    existing_item = CartItem.objects.filter(
        cart=cart,
        product=cart_item.product,
        size=product_size.size
    ).exclude(
        id=cart_item.id
    ).first()


    # -----------------------------------------------------
    # IF SAME SIZE ALREADY EXISTS
    # -----------------------------------------------------

    if existing_item:

        new_quantity = (
            existing_item.quantity +
            cart_item.quantity
        )

        if new_quantity > product_size.stock:
            new_quantity = product_size.stock

        existing_item.quantity = new_quantity
        existing_item.save()

        cart_item.delete()

        return redirect("cart_page")


    # -----------------------------------------------------
    # UPDATE SIZE
    # -----------------------------------------------------

    if cart_item.quantity > product_size.stock:
        cart_item.quantity = product_size.stock


    cart_item.size = product_size.size

    cart_item.save()


    return redirect("cart_page")

# =========================================================
# ADD ANOTHER SIZE FROM CART
# =========================================================

def add_another_size(request, item_id):

    if not request.user.is_authenticated:
        return redirect("customer_login")

    cart = get_object_or_404(
        Cart,
        user=request.user
    )

    cart_item = get_object_or_404(
        CartItem,
        id=item_id,
        cart=cart
    )

    size_id = request.POST.get("size_id")

    if not size_id:
        return redirect("cart_page")

    product_size = get_object_or_404(
        ProductSize,
        id=size_id,
        product=cart_item.product,
        is_available=True
    )

    if product_size.stock <= 0:
        return redirect("cart_page")

    quantity = request.POST.get("quantity", 1)

    try:
        quantity = int(quantity)
    except (TypeError, ValueError):
        quantity = 1

    if quantity < 1:
        quantity = 1

    if quantity > product_size.stock:
        quantity = product_size.stock

    # Check whether this product + size
    # already exists in cart
    existing_item = CartItem.objects.filter(
        cart=cart,
        product=cart_item.product,
        size=product_size.size
    ).first()

    if existing_item:

        new_quantity = (
            existing_item.quantity + quantity
        )

        if new_quantity > product_size.stock:
            new_quantity = product_size.stock

        existing_item.quantity = new_quantity
        existing_item.save()

    else:

        CartItem.objects.create(
            cart=cart,
            product=cart_item.product,
            size=product_size.size,
            quantity=quantity
        )

    return redirect("cart_page")

# =========================================================
# REMOVE CART ITEM
# =========================================================


def remove_from_cart(request, item_id):

    if not request.user.is_authenticated:
        return redirect("customer_login")


    # -----------------------------------------------------
    # GET CART
    # -----------------------------------------------------

    cart = get_object_or_404(
        Cart,
        user=request.user
    )


    # -----------------------------------------------------
    # GET CART ITEM
    # -----------------------------------------------------

    cart_item = get_object_or_404(
        CartItem,
        id=item_id,
        cart=cart
    )


    # -----------------------------------------------------
    # DELETE ITEM
    # -----------------------------------------------------

    cart_item.delete()


    # -----------------------------------------------------
    # REDIRECT
    # -----------------------------------------------------

    return redirect("cart_page")



# =========================================================
# CLEAR CART
# =========================================================


def clear_cart(request):

    if not request.user.is_authenticated:
        return redirect("customer_login")


    # -----------------------------------------------------
    # GET CART
    # -----------------------------------------------------

    cart = get_object_or_404(
        Cart,
        user=request.user
    )


    # -----------------------------------------------------
    # DELETE ALL ITEMS
    # -----------------------------------------------------

    cart.items.all().delete()


    # -----------------------------------------------------
    # REDIRECT
    # -----------------------------------------------------

    return redirect("cart_page")



# =========================================================
# WISHLIST
# =========================================================


def add_to_wishlist(request, product_id):

    if not request.user.is_authenticated:

        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({
                "success": False,
                "message": "Login required"
            }, status=401)

        return redirect("customer_login")

    product = get_object_or_404(
        ProductsModel,
        id=product_id,
        is_available=True
    )

    wishlist, created = Wishlist.objects.get_or_create(
        user=request.user
    )

    wishlist_item = WishlistItem.objects.filter(
        wishlist=wishlist,
        product=product
    ).first()

    if wishlist_item:
        wishlist_item.delete()
        is_wishlisted = False
    else:
        WishlistItem.objects.create(
            wishlist=wishlist,
            product=product
        )
        is_wishlisted = True

    wishlist_count = wishlist.items.count()

    # AJAX request: Return JSON for homepage buttons.
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({
            "success": True,
            "is_wishlisted": is_wishlisted,
            "wishlist_count": wishlist_count
        })

    # Normal form submission: Return to wishlist page.
    return redirect("wishlist_page")

# =========================================================
# WISHLIST PAGE
# =========================================================


def wishlist_page(request):

    if not request.user.is_authenticated:
        return redirect("customer_login")


    # -----------------------------------------------------
    # GET / CREATE WISHLIST
    # -----------------------------------------------------

    wishlist, created = Wishlist.objects.get_or_create(
        user=request.user
    )


    # -----------------------------------------------------
    # WISHLIST ITEMS
    # -----------------------------------------------------

    wishlist_items = (
        wishlist.items
        .select_related("product")
        .order_by("-created_at")
    )


    # -----------------------------------------------------
    # CONTEXT
    # -----------------------------------------------------

    context = {
        "wishlist": wishlist,
        "wishlist_items": wishlist_items,
    }


    # -----------------------------------------------------
    # RENDER
    # -----------------------------------------------------

    return render(
        request,
        "customer/wishlist.html",
        context
    )

def new_arrivals_page(request):

    new_arrivals = ProductsModel.objects.filter(
        is_available=True
    ).order_by("-created_at")

    for product in new_arrivals:

        if product.category and product.category.has_sizes:

            product.first_available_size = product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).order_by("id").first()

            product.is_out_of_stock = (
                product.first_available_size is None
            )

        else:

            product.first_available_size = None
            product.is_out_of_stock = product.stock <= 0

    context = {
        "new_arrivals": new_arrivals,
    }

    return render(request, "customer/new_arrivals_page.html", context)


def all_products_page(request):

    all_products = ProductsModel.objects.filter(
        is_available=True
    ).order_by("-created_at")

    for product in all_products:

        if product.category and product.category.has_sizes:

            product.first_available_size = product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).order_by("id").first()

            product.is_out_of_stock = (
                product.first_available_size is None
            )

        else:

            product.first_available_size = None
            product.is_out_of_stock = product.stock <= 0

    context = {
        "all_products": all_products,
    }

    return render(
        request,
        "customer/all_products.html",
        context
    )


# =========================================================
# PRODUCT SEARCH
# =========================================================

def product_search_page(request):

    query = request.GET.get("q", "").strip()[:100]

    products = ProductsModel.objects.filter(
        is_available=True
    )

    if query:
        products = products.filter(
            Q(name__icontains=query) |
            Q(product_code__icontains=query) |
            Q(description__icontains=query) |
            Q(category__name__icontains=query)
        ).distinct().order_by("-created_at")
    else:
        products = ProductsModel.objects.none()

    for product in products:

        if product.category and product.category.has_sizes:

            product.first_available_size = product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).order_by("id").first()

            product.is_out_of_stock = (
                product.first_available_size is None
            )

        else:

            product.first_available_size = None
            product.is_out_of_stock = product.stock <= 0
    # ==================================================
    # WISHLIST PRODUCTS
    # ==================================================

    wishlist_product_ids = set()

    if request.user.is_authenticated:
        wishlist_product_ids = set(
            WishlistItem.objects.filter(
                wishlist__user=request.user,
                product__in=products
            ).values_list(
                "product_id",
                flat=True
            )
        )
    context = {
        "query": query,
        "search_products": products,
        "result_count": products.count(),
        "wishlist_product_ids": wishlist_product_ids,
    }

    return render(
        request,
        "customer/search_results.html",
        context
    )


# =========================================================
# LIVE PRODUCT SEARCH API
# =========================================================

def live_product_search(request):

    query = request.GET.get("q", "").strip()[:100]

    if len(query) < 2:
        return JsonResponse({
            "results": []
        })

    products = ProductsModel.objects.filter(
        is_available=True
    ).filter(
        Q(name__icontains=query) |
        Q(product_code__icontains=query) |
        Q(description__icontains=query) |
        Q(category__name__icontains=query)
    ).select_related(
        "category"
    ).order_by(
        "-created_at"
    ).distinct()[:8]

    results = []

    for product in products:

        # STOCK STATUS
        if product.category and product.category.has_sizes:

            is_out_of_stock = not product.sizes.filter(
                is_available=True,
                stock__gt=0
            ).exists()

        else:
            is_out_of_stock = product.stock <= 0

        # PRODUCT IMAGE
        image_url = ""

        if product.image:
            image_url = product.image.url

        # PRODUCT PRICE
        display_price = (
            product.discount_price
            if product.discount_price
            else product.price
        )

        results.append({
            "name": product.name,
            "product_code": product.product_code,
            "image": image_url,
            "price": str(display_price),
            "url": f"/product/{product.slug}/",
            "is_out_of_stock": is_out_of_stock,
        })

    return JsonResponse({
        "results": results
    })

# =========================================================
# APPLY COUPON
# =========================================================

@require_POST
def apply_coupon(request):
    code = request.POST.get("code", "").strip()

    city = request.POST.get("city", "").strip()
    area = request.POST.get("area", "").strip()

    is_buy_now = bool(
        request.session.get("buy_now_checkout")
    )

    coupon_session_key = (
        "buy_now_coupon_code"
        if is_buy_now
        else "coupon_code"
    )

    if is_buy_now:
        cart_items = _get_buy_now_cart_items(request)

    elif request.user.is_authenticated:
        cart = Cart.objects.filter(
            user=request.user
        ).first()

        cart_items = (
            list(
                cart.items
                .select_related("product")
                .order_by("-created_at")
            )
            if cart
            else []
        )

    else:
        cart_items = _get_guest_cart_items(request)

    if not cart_items:
        return JsonResponse({
            "success": False,
            "message": "Your cart is empty.",
        }, status=400)

    subtotal = Decimal("0.00")

    for item in cart_items:
        subtotal += Decimal(str(item.total_price))

    delivery_charge = _get_delivery_charge(
        city,
        area
    )

    result = validate_coupon(
        code,
        subtotal
    )

    if not result["valid"]:
        request.session.pop(
            coupon_session_key,
            None
        )
        request.session.modified = True

        total_amount = subtotal + delivery_charge

        return JsonResponse({
            "success": False,
            "message": result["message"],
            "subtotal": str(subtotal),
            "discount": "0.00",
            "delivery_charge": str(delivery_charge),
            "total_amount": str(total_amount),
        }, status=400)

    coupon = result["coupon"]

    request.session[coupon_session_key] = coupon.code
    request.session.modified = True

    discount = result["discount"]

    total_amount = (
        subtotal
        + delivery_charge
        - discount
    )

    if total_amount < Decimal("0.00"):
        total_amount = Decimal("0.00")

    return JsonResponse({
        "success": True,
        "message": result["message"],
        "coupon_code": coupon.code,
        "discount_type": coupon.discount_type,
        "discount_value": str(coupon.discount_value),
        "subtotal": str(subtotal),
        "discount": str(discount),
        "delivery_charge": str(delivery_charge),
        "total_amount": str(total_amount),
    })


# =========================================================
# CLEAR COUPON
# =========================================================

@require_POST
def clear_coupon(request):
    city = request.POST.get("city", "").strip()
    area = request.POST.get("area", "").strip()

    is_buy_now = bool(
        request.session.get("buy_now_checkout")
    )

    coupon_session_key = (
        "buy_now_coupon_code"
        if is_buy_now
        else "coupon_code"
    )

    if is_buy_now:
        cart_items = _get_buy_now_cart_items(request)

    elif request.user.is_authenticated:
        cart = Cart.objects.filter(
            user=request.user
        ).first()

        cart_items = (
            list(
                cart.items
                .select_related("product")
                .order_by("-created_at")
            )
            if cart
            else []
        )

    else:
        cart_items = _get_guest_cart_items(request)

    subtotal = Decimal("0.00")

    for item in cart_items:
        subtotal += Decimal(str(item.total_price))

    request.session.pop(
        coupon_session_key,
        None
    )
    request.session.modified = True

    delivery_charge = _get_delivery_charge(
        city,
        area
    )

    discount = Decimal("0.00")

    total_amount = subtotal + delivery_charge

    return JsonResponse({
        "success": True,
        "message": "Coupon removed successfully.",
        "subtotal": str(subtotal),
        "discount": str(discount),
        "delivery_charge": str(delivery_charge),
        "total_amount": str(total_amount),
    })

# =========================================================
# CHECKOUT — GET LAST CUSTOMER INFORMATION
# =========================================================

def _get_checkout_customer_data(request):

    if not request.user.is_authenticated:
        return {}

    last_order = (
        Order.objects
        .filter(
            customer=request.user
        )
        .order_by("-created_at")
        .first()
    )

    if not last_order:
        return {}

    return {
        "full_name": last_order.full_name or "",
        "phone": last_order.phone or "",
        "email": last_order.email or "",
        "address": last_order.address or "",
        "city": last_order.city or "",
        "area": last_order.area or "",
        "delivery_note": last_order.delivery_note or "",
    }


# =========================================================
# CHECKOUT PAGE
# =========================================================
def checkout_page(request):

    # =====================================================
    # DELIVERY SETTINGS
    # =====================================================

    order_settings = OrderSettings.get_settings()

    delivery_min_days = order_settings.delivery_min_days
    delivery_max_days = order_settings.delivery_max_days
    inside_dhaka_charge = order_settings.inside_dhaka_charge
    outside_dhaka_charge = order_settings.outside_dhaka_charge
    dhaka_city_areas = list(DHAKA_CITY_AREAS)
    # =====================================================
    # CHECKOUT CUSTOMER DATA
    # =====================================================
    if request.user.is_authenticated:
    
        checkout_customer_data = (
            _get_checkout_customer_data(request) or {}
        )
    
    else:
    
        checkout_customer_data = (
            request.session.get(
                "guest_checkout_data",
                {}
            ) or {}
        )
    
    
    checkout_customer_data = {
        "full_name": checkout_customer_data.get(
            "full_name",
            ""
        ),
        "phone": checkout_customer_data.get(
            "phone",
            ""
        ),
        "email": checkout_customer_data.get(
            "email",
            ""
        ),
        "address": checkout_customer_data.get(
            "address",
            ""
        ),
        "city": checkout_customer_data.get(
            "city",
            ""
        ),
        "area": checkout_customer_data.get(
            "area",
            ""
        ),
        "delivery_note": checkout_customer_data.get(
            "delivery_note",
            ""
        ),
    }
    # =====================================================
    # HANDLE CHECKOUT PAGE — GET REQUEST
    # =====================================================

    if request.method == "GET":

        is_buy_now = bool(
            request.session.get("buy_now_checkout")
        )

        if is_buy_now:

            cart_items = _get_buy_now_cart_items(request)

            if not cart_items:
                request.session.pop("buy_now_checkout", None)
                request.session.modified = True
                return redirect("cart_page")

            cart = _get_guest_cart_summary(cart_items)

        elif request.user.is_authenticated:

            cart = Cart.objects.filter(
                user=request.user
            ).first()

            if not cart:
                return redirect("cart_page")

            cart_items = list(
                cart.items
                .select_related("product")
                .prefetch_related("product__sizes")
            )

            if not cart_items:
                return redirect("cart_page")

        else:

            cart_items = _get_guest_cart_items(request)

            if not cart_items:
                return redirect("cart_page")

            cart = _get_guest_cart_summary(cart_items)

        pricing = _get_cart_pricing(
            request,
            cart_items,
            is_guest=(
                is_buy_now or not request.user.is_authenticated
            ),
            is_buy_now=is_buy_now,
            city=checkout_customer_data["city"],
            area=checkout_customer_data["area"]
        )

        context = {
            "cart": cart,
            "cart_items": cart_items,
            "is_guest_checkout": not request.user.is_authenticated,
            "is_buy_now_checkout": is_buy_now,
            "checkout_customer_data": checkout_customer_data,
            "districts": DISTRICTS,
            "district_areas": DISTRICT_AREAS,
            "dhaka_city_areas": dhaka_city_areas,
            "inside_dhaka_charge": inside_dhaka_charge,
            "outside_dhaka_charge": outside_dhaka_charge,
            "delivery_min_days": delivery_min_days,
            "delivery_max_days": delivery_max_days,
            "subtotal": pricing["subtotal"],
            "coupon": pricing["coupon"],
            "coupon_code": pricing["coupon_code"],
            "discount": pricing["discount"],
            "delivery_charge": pricing["delivery_charge"],
            "total_amount": pricing["total_amount"],
            "coupon_error": pricing["coupon_error"],
        }

        return render(
            request,
            "customer/checkout.html",
            context
        )
    # =====================================================
    # HANDLE CHECKOUT FORM SUBMISSION
    # =====================================================

    if request.method == "POST":
        is_buy_now = bool(
            request.session.get("buy_now_checkout")
        )
        # =================================================
        # CUSTOMER INFORMATION
        # =================================================

        full_name = request.POST.get(
            "full_name",
            ""
        ).strip()

        phone = request.POST.get(
            "phone",
            ""
        ).strip()

        email = request.POST.get(
            "email",
            ""
        ).strip()


        # =================================================
        # SHIPPING INFORMATION
        # =================================================

        address = request.POST.get(
            "address",
            ""
        ).strip()

        city = request.POST.get(
            "city",
            ""
        ).strip()

        area = request.POST.get(
            "area",
            ""
        ).strip()

        delivery_note = request.POST.get(
            "delivery_note",
            ""
        ).strip()


        # =================================================
        # PAYMENT
        # =================================================

        payment_method = request.POST.get(
            "payment_method",
            "COD"
        ).strip()


        # =================================================
        # BASIC VALIDATION
        # =================================================

        error_message = None

        if not full_name:
        
            error_message = (
                "Please enter your full name."
            )

        elif not phone:
        
            error_message = (
                "Please enter your phone number."
            )

        elif not address:
        
            error_message = (
                "Please enter your full address."
            )

        elif not city:
        
            error_message = (
                "Please select a city / district."
            )

        elif city not in DISTRICT_AREAS:
        
            error_message = (
                "Please select a valid city / district."
            )

        elif not area:
        
            error_message = (
                "Please select an area."
            )

        elif area not in DISTRICT_AREAS.get(city, []):
        
            error_message = (
                "Please select a valid area "
                "for the selected city / district."
            )

        elif payment_method not in [
            "COD",
            "Online"
        ]:

            error_message = (
                "Invalid payment method."
            )


        # =================================================
        # VALIDATION ERROR
        # =================================================

        if error_message:
            if is_buy_now:

                cart_items = _get_buy_now_cart_items(request)

                if not cart_items:
                    request.session.pop("buy_now_checkout", None)
                    request.session.modified = True
                    return redirect("cart_page")

                cart = _get_guest_cart_summary(cart_items)

                pricing = _get_cart_pricing(
                    request,
                    cart_items,
                    is_guest=True,
                    is_buy_now=True,
                    city=city,
                    area=area
                )
                context = {
                    "cart": cart,
                    "cart_items": cart_items,
                    "is_guest_checkout": not request.user.is_authenticated,
                    "is_buy_now_checkout": True,
                    "checkout_error": error_message,
                    "checkout_customer_data": checkout_customer_data,
                    "districts": DISTRICTS,
                    "district_areas": DISTRICT_AREAS,
                    "dhaka_city_areas": dhaka_city_areas,
                    "inside_dhaka_charge": inside_dhaka_charge,
                    "outside_dhaka_charge": outside_dhaka_charge,
                    "delivery_min_days": delivery_min_days,
                    "delivery_max_days": delivery_max_days,
                    "subtotal": pricing["subtotal"],
                    "coupon": pricing["coupon"],
                    "coupon_code": pricing["coupon_code"],
                    "discount": pricing["discount"],
                    "delivery_charge": pricing["delivery_charge"],
                    "total_amount": pricing["total_amount"],
                    "coupon_error": pricing["coupon_error"],
                }

                return render(
                    request,
                    "customer/checkout.html",
                    context
                )
            # =================================================
            # LOGGED-IN USER
            # =================================================

            if request.user.is_authenticated:

                cart = Cart.objects.filter(
                    user=request.user
                ).first()

                if not cart:

                    return redirect(
                        "cart_page"
                    )


                cart_items = (
                    cart.items
                    .select_related(
                        "product"
                    )
                    .prefetch_related(
                        "product__sizes"
                    )
                )


                if not cart_items.exists():

                    return redirect(
                        "cart_page"
                    )


                # ---------------------------------------------
                # GET CURRENT PRICING
                # ---------------------------------------------

                pricing = _get_cart_pricing(
                    request,
                    cart_items,
                    city=city,
                    area=area
                )

                checkout_customer_data = (
                    _get_checkout_customer_data(request)
                ) 

                # ---------------------------------------------
                # CONTEXT
                # ---------------------------------------------

                context = {

                    "cart": cart,

                    "cart_items": cart_items,

                    "is_guest_checkout": False,

                    "checkout_error": error_message,

                    "districts": DISTRICTS,
                    
                    "district_areas": DISTRICT_AREAS,
                    "dhaka_city_areas": dhaka_city_areas,
                    "inside_dhaka_charge": inside_dhaka_charge,
                    "outside_dhaka_charge": outside_dhaka_charge,
                    "delivery_min_days": delivery_min_days,

                    "delivery_max_days": delivery_max_days,

                    "checkout_customer_data": checkout_customer_data,

                    "subtotal": pricing[
                        "subtotal"
                    ],

                    "coupon": pricing[
                        "coupon"
                    ],

                    "coupon_code": pricing[
                        "coupon_code"
                    ],

                    "discount": pricing[
                        "discount"
                    ],

                    "delivery_charge": pricing[
                        "delivery_charge"
                    ],

                    "total_amount": pricing[
                        "total_amount"
                    ],

                    "coupon_error": pricing[
                        "coupon_error"
                    ],
                }


                return render(
                    request,
                    "customer/checkout.html",
                    context
                )


            # =================================================
            # GUEST USER
            # =================================================

            cart_items = _get_guest_cart_items(
                request
            )


            if not cart_items:

                return redirect(
                    "cart_page"
                )


            cart = _get_guest_cart_summary(
                cart_items
            )


            # ---------------------------------------------
            # GET CURRENT PRICING
            # ---------------------------------------------

            pricing = _get_cart_pricing(
                request,
                cart_items,
                is_guest=True,
                city=city,
                area=area
            )

            # ---------------------------------------------
            # CONTEXT
            # ---------------------------------------------

            context = {

                "cart": cart,

                "cart_items": cart_items,

                "is_guest_checkout": True,

                "checkout_error": error_message,

                "checkout_customer_data": checkout_customer_data,

                "districts": DISTRICTS,
                
                "district_areas": DISTRICT_AREAS,
                "dhaka_city_areas": dhaka_city_areas,
                "inside_dhaka_charge": inside_dhaka_charge,
                "outside_dhaka_charge": outside_dhaka_charge,
                "delivery_min_days": delivery_min_days,

                "delivery_max_days": delivery_max_days,

                "subtotal": pricing[
                    "subtotal"
                ],

                "coupon": pricing[
                    "coupon"
                ],

                "coupon_code": pricing[
                    "coupon_code"
                ],

                "discount": pricing[
                    "discount"
                ],

                "delivery_charge": pricing[
                    "delivery_charge"
                ],

                "total_amount": pricing[
                    "total_amount"
                ],

                "coupon_error": pricing[
                    "coupon_error"
                ],
            }


            return render(
                request,
                "customer/checkout.html",
                context
            )

        # =================================================
        # GET CURRENT CART OR BUY NOW ITEM
        # =================================================

        is_buy_now = bool(
            request.session.get("buy_now_checkout")
        )

        if is_buy_now:

            cart_items = _get_buy_now_cart_items(request)

            if not cart_items:
                request.session.pop("buy_now_checkout", None)
                request.session.modified = True
                return redirect("cart_page")

            cart = _get_guest_cart_summary(cart_items)

            customer = (
                request.user
                if request.user.is_authenticated
                else None
            )

        elif request.user.is_authenticated:

            cart = Cart.objects.filter(
                user=request.user
            ).first()

            if not cart:
                return redirect("cart_page")

            cart_items = list(
                cart.items
                .select_related("product")
                .prefetch_related("product__sizes")
            )

            if not cart_items:
                return redirect("cart_page")

            customer = request.user

        else:

            cart_items = _get_guest_cart_items(request)

            if not cart_items:
                return redirect("cart_page")

            cart = _get_guest_cart_summary(cart_items)

            customer = None
        # =================================================
        # CREATE ORDER
        # =================================================

        try:

            with transaction.atomic():

                # =================================================
                # PREPARE ORDER ITEMS
                # =================================================

                order_items_data = []

                subtotal = Decimal(
                    "0.00"
                )



                # =================================================
                # VALIDATE CART ITEMS + STOCK
                # =================================================

                for cart_item in cart_items:

                    product = cart_item.product

                    quantity = int(cart_item.quantity)

                    product_size = None

                    # ---------------------------------------------
                    # SIZE-BASED PRODUCT
                    # ---------------------------------------------

                    if product.category.has_sizes:

                        if request.user.is_authenticated:

                            product_size = (
                                ProductSize.objects
                                .select_for_update()
                                .filter(
                                    product=product,
                                    size=cart_item.size,
                                    is_available=True
                                )
                                .first()
                            )

                        else:

                            product_size = (
                                ProductSize.objects
                                .select_for_update()
                                .filter(
                                    product=product,
                                    pk=cart_item.product_size.pk,
                                    is_available=True
                                )
                                .first()
                            )

                        if not product_size:

                            raise ValueError(
                                f"{product.name} - "
                                "selected size is no longer available."
                            )

                        stock = product_size.stock
                        selected_size = product_size.size

                    # ---------------------------------------------
                    # NO-SIZE PRODUCT
                    # ---------------------------------------------

                    else:

                        product = (
                            ProductsModel.objects
                            .select_for_update()
                            .get(pk=product.pk)
                        )

                        stock = product.stock
                        selected_size = ""

                    # ---------------------------------------------
                    # STOCK CHECK
                    # ---------------------------------------------

                    if stock < quantity:

                        raise ValueError(
                            f"{product.name} - "
                            f"only {stock} piece(s) are available."
                        )
                    # ---------------------------------------------
                    # GET CURRENT PRODUCT PRICE
                    # ---------------------------------------------

                    unit_price = (
                        product.discount_price
                        if product.discount_price
                        else product.price
                    )


                    unit_price = Decimal(
                        str(unit_price)
                    )


                    # ---------------------------------------------
                    # CALCULATE ITEM TOTAL
                    # ---------------------------------------------

                    item_total = (
                        unit_price *
                        quantity
                    )


                    subtotal += item_total


                    # ---------------------------------------------
                    # STORE ORDER ITEM DATA
                    # ---------------------------------------------

                    order_items_data.append({
                    
                        "product": product,

                        "product_name": product.name,

                        "product_code": product.product_code,

                        "size": selected_size,

                        "quantity": quantity,

                        "unit_price": unit_price,

                        "total_price": item_total,

                        "product_size": product_size,

                    })
                # =================================================
                # DELIVERY CHARGE
                # =================================================

                # Delivery charge will be implemented later.

                # =================================================
                # DELIVERY CHARGE
                # =================================================

                delivery_charge = _get_delivery_charge(
                    city,
                    area
                )


                # =================================================
                # COUPON
                # =================================================

                coupon = None

                coupon_session_key = (
                    "buy_now_coupon_code"
                    if is_buy_now
                    else "coupon_code"
                )
                
                coupon_code = request.session.get(
                    coupon_session_key
                )

                discount = Decimal(
                    "0.00"
                )


                # =================================================
                # RE-VALIDATE COUPON
                # =================================================

                if coupon_code:

                    # ---------------------------------------------
                    # LOCK COUPON
                    # ---------------------------------------------

                    try:

                        coupon = (
                            Coupon.objects
                            .select_for_update()
                            .get(
                                code__iexact=coupon_code
                            )
                        )

                    except Coupon.DoesNotExist:

                        request.session.pop(
                            coupon_session_key,
                            None
                        )

                        request.session.modified = True


                        raise ValueError(
                            "The selected coupon is no longer available."
                        )


                    # ---------------------------------------------
                    # VALIDATE COUPON AGAINST FRESH SUBTOTAL
                    # ---------------------------------------------

                    coupon_result = validate_coupon(
                        coupon.code,
                        subtotal,
                        coupon=coupon
                    )


                    if not coupon_result["valid"]:

                        request.session.pop(
                            coupon_session_key,
                            None
                        )

                        request.session.modified = True

                        raise ValueError(
                            coupon_result["message"]
                        )


                    # ---------------------------------------------
                    # GET FINAL DISCOUNT
                    # ---------------------------------------------

                    discount = Decimal(
                        str(
                            coupon_result[
                                "discount"
                            ]
                        )
                    )


                # =================================================
                # CALCULATE FINAL TOTAL
                # =================================================

                total_amount = (
                    subtotal
                    + delivery_charge
                    - discount
                )


                if total_amount < Decimal(
                    "0.00"
                ):

                    total_amount = Decimal(
                        "0.00"
                    )

                # =================================================
                # EXPECTED DELIVERY DATE
                # =================================================
                
                order_settings = OrderSettings.get_settings()
                
                today = timezone.localtime().date()
                
                expected_delivery_from = add_business_days(
                    today,
                    order_settings.delivery_min_days
                )
                
                expected_delivery_to = add_business_days(
                    today,
                    order_settings.delivery_max_days
                )
                # =================================================
                # CREATE ORDER
                # =================================================

                order = Order.objects.create(

                    customer=customer,

                    full_name=full_name,

                    phone=phone,

                    email=email,

                    address=address,

                    city=city,

                    area=area,

                    delivery_note=delivery_note,

                    subtotal=subtotal,

                    delivery_charge=delivery_charge,

                    discount=discount,

                    coupon=coupon,

                    coupon_code=(
                        coupon.code
                        if coupon
                        else ""
                    ),

                    total_amount=total_amount,

                    expected_delivery_from=expected_delivery_from,

                    expected_delivery_to=expected_delivery_to,
                    
                    status="Pending",

                    payment_method=payment_method,

                    payment_status="Pending",

                )


                # =================================================
                # CREATE ORDER ITEMS
                # =================================================

                for item_data in order_items_data:

                    # ---------------------------------------------
                    # CREATE ORDER ITEM
                    # ---------------------------------------------

                    OrderItem.objects.create(

                        order=order,

                        product=item_data[
                            "product"
                        ],

                        product_name=item_data[
                            "product_name"
                        ],

                        product_code=item_data[
                            "product_code"
                        ],

                        size=item_data[
                            "size"
                        ],

                        quantity=item_data[
                            "quantity"
                        ],

                        unit_price=item_data[
                            "unit_price"
                        ],

                        total_price=item_data[
                            "total_price"
                        ],

                    )


                    # ---------------------------------------------
                    # REDUCE SIZE STOCK
                    # ---------------------------------------------

                    product_size = item_data["product_size"]

                    quantity = item_data["quantity"]

                    if product_size:

                        # SIZE-BASED PRODUCT

                        product_size.stock -= quantity

                        product_size.is_available = (
                            product_size.stock > 0
                        )

                        product_size.save(
                            update_fields=[
                                "stock",
                                "is_available",
                                "updated_at",
                            ]
                        )

                        product = product_size.product

                        total_stock = (
                            ProductSize.objects
                            .filter(product=product)
                            .aggregate(
                                total=Sum("stock")
                            )["total"]
                            or 0
                        )

                        product.stock = total_stock

                    else:

                        # NO-SIZE PRODUCT

                        product = item_data["product"]

                        product.stock -= quantity

                    product.save(
                        update_fields=[
                            "stock",
                            "status",
                            "updated_at",
                        ]
                    )

                # =================================================
                # INCREMENT COUPON USAGE
                # =================================================

                if coupon:

                    coupon.used_count += 1

                    coupon.save(
                        update_fields=[
                            "used_count"
                        ]
                    )


                # =================================================
                # CLEAR CART
                # =================================================

                if is_buy_now:

                    request.session.pop(
                        "buy_now_checkout",
                        None
                    )

                    request.session.modified = True

                elif request.user.is_authenticated:

                    cart.items.all().delete()

                else:

                    _clear_guest_cart(request)
                # =================================================
                # CLEAR COUPON SESSION
                # =================================================
                if coupon_code:
                
                    request.session.pop(
                        coupon_session_key,
                        None
                    )
                
                    request.session.modified = True
                # SEND ORDER PLACED SMS AFTER COMMIT
                transaction.on_commit(
                    lambda: send_order_sms(
                        order,
                        "order_placed"
                    )
                )
                # SEND ORDER RECEIVED EMAIL AFTER COMMIT
                transaction.on_commit(
                    lambda: send_order_received_email(order)
                )
        # =========================================================
        # CHECKOUT ERROR
        # =========================================================

        except ValueError as e:

            error_message = str(e)

            if is_buy_now:

                cart_items = _get_buy_now_cart_items(request)

                if not cart_items:
                    request.session.pop("buy_now_checkout", None)
                    request.session.modified = True
                    return redirect("cart_page")

                cart = _get_guest_cart_summary(cart_items)

                pricing = _get_cart_pricing(
                    request,
                    cart_items,
                    is_guest=True,
                    is_buy_now=True
                )

                context = {
                    "cart": cart,
                    "cart_items": cart_items,
                    "is_guest_checkout": not request.user.is_authenticated,
                    "is_buy_now_checkout": True,
                    "checkout_error": error_message,
                    "checkout_customer_data": checkout_customer_data,
                    "districts": DISTRICTS,
                    "district_areas": DISTRICT_AREAS,
                    "delivery_min_days": delivery_min_days,
                    "delivery_max_days": delivery_max_days,
                    "subtotal": pricing["subtotal"],
                    "coupon": pricing["coupon"],
                    "coupon_code": pricing["coupon_code"],
                    "discount": pricing["discount"],
                    "delivery_charge": pricing["delivery_charge"],
                    "total_amount": pricing["total_amount"],
                    "coupon_error": pricing["coupon_error"],
                }

                return render(
                    request,
                    "customer/checkout.html",
                    context
                )
            # =================================================
            # LOGGED-IN USER
            # =================================================

            if request.user.is_authenticated:

                cart = Cart.objects.filter(
                    user=request.user
                ).first()


                if not cart:

                    return redirect(
                        "cart_page"
                    )


                cart_items = (
                    cart.items
                    .select_related(
                        "product"
                    )
                    .prefetch_related(
                        "product__sizes"
                    )
                )


                if not cart_items.exists():

                    return redirect(
                        "cart_page"
                    )


                # ---------------------------------------------
                # RECALCULATE PRICING
                # ---------------------------------------------

                pricing = _get_cart_pricing(
                    request,
                    cart_items
                )


                # ---------------------------------------------
                # CONTEXT
                # ---------------------------------------------

                context = {

                    "cart": cart,

                    "cart_items": cart_items,

                    "is_guest_checkout": False,

                    "checkout_error": error_message,

                    "checkout_customer_data": checkout_customer_data,

                    "districts": DISTRICTS,
                                    
                    "district_areas": DISTRICT_AREAS,

                    "delivery_min_days": delivery_min_days,

                    "delivery_max_days": delivery_max_days,

                    "subtotal": pricing[
                        "subtotal"
                    ],

                    "coupon": pricing[
                        "coupon"
                    ],

                    "coupon_code": pricing[
                        "coupon_code"
                    ],

                    "discount": pricing[
                        "discount"
                    ],

                    "delivery_charge": pricing[
                        "delivery_charge"
                    ],

                    "total_amount": pricing[
                        "total_amount"
                    ],

                    "coupon_error": pricing[
                        "coupon_error"
                    ],
                }


                return render(
                    request,
                    "customer/checkout.html",
                    context
                )


            # =================================================
            # GUEST USER
            # =================================================

            cart_items = _get_guest_cart_items(
                request
            )


            if not cart_items:

                return redirect(
                    "cart_page"
                )


            cart = _get_guest_cart_summary(
                cart_items
            )


            # ---------------------------------------------
            # RECALCULATE PRICING
            # ---------------------------------------------

            pricing = _get_cart_pricing(
                request,
                cart_items,
                is_guest=True
            )


            # ---------------------------------------------
            # CONTEXT
            # ---------------------------------------------

            context = {

                "cart": cart,

                "cart_items": cart_items,

                "is_guest_checkout": True,

                "checkout_error": error_message,

                "checkout_customer_data": checkout_customer_data,

                "districts": DISTRICTS,
                                                    
                "district_areas": DISTRICT_AREAS,


                "delivery_min_days": delivery_min_days,

                "delivery_max_days": delivery_max_days,

                "subtotal": pricing[
                    "subtotal"
                ],

                "coupon": pricing[
                    "coupon"
                ],

                "coupon_code": pricing[
                    "coupon_code"
                ],

                "discount": pricing[
                    "discount"
                ],

                "delivery_charge": pricing[
                    "delivery_charge"
                ],

                "total_amount": pricing[
                    "total_amount"
                ],

                "coupon_error": pricing[
                    "coupon_error"
                ],
            }


            return render(
                request,
                "customer/checkout.html",
                context
            )


        # =================================================
        # ORDER CREATED SUCCESSFULLY
        # =================================================

        # DO NOT REDIRECT TO order_confirmation.
        #
        # Instead render checkout.html with the newly
        # created order so the confirmation modal can
        # appear on top of the checkout page.

        # =========================================================
        # SAVE GUEST CHECKOUT DATA
        # =========================================================

        if not request.user.is_authenticated:
        
            request.session["guest_checkout_data"] = {
                "full_name": full_name,
                "phone": phone,
                "email": email,
                "address": address,
                "city": city,
                "area": area,
                "delivery_note": delivery_note,
            }

            # Allow guest to view only this newly created order
            request.session[
                f"track_order_verified_{order.order_number}"
            ] = True

            request.session.modified = True

            checkout_customer_data = request.session[
                "guest_checkout_data"
            ]


        success_context = {

            "cart": cart,

            "cart_items": cart_items,

            "districts": DISTRICTS,

            "district_areas": DISTRICT_AREAS,

            "delivery_min_days": delivery_min_days,

            "delivery_max_days": delivery_max_days,

            "checkout_customer_data": checkout_customer_data,

            "is_guest_checkout": (
                not request.user.is_authenticated
            ),

            "subtotal": subtotal,

            "coupon": coupon,

            "coupon_code": (
                coupon.code
                if coupon
                else ""
            ),

            "discount": discount,

            "delivery_charge": delivery_charge,

            "total_amount": total_amount,

            "coupon_error": None,

            # ---------------------------------------------
            # ORDER CONFIRMATION MODAL DATA
            # ---------------------------------------------

            "order_success": True,

            "order": order,

            "order_number": order.order_number,

            "order_total": order.total_amount,

            "order_delivery_charge": order.delivery_charge,

            "order_created_at": order.created_at,

        }


        return render(
            request,
            "customer/checkout.html",
            success_context
        )


    # =====================================================
    # GET — LOGGED-IN USER
    # =====================================================

    if request.user.is_authenticated:

        cart = Cart.objects.filter(
            user=request.user
        ).first()


        if not cart:

            return redirect(
                "cart_page"
            )


        cart_items = (
            cart.items
            .select_related(
                "product"
            )
            .prefetch_related(
                "product__sizes"
            )
        )


        if not cart_items.exists():

            return redirect(
                "cart_page"
            )


        # ---------------------------------------------
        # GET CURRENT PRICING
        # ---------------------------------------------

        pricing = _get_cart_pricing(
            request,
            cart_items
        )


        # ---------------------------------------------
        # CONTEXT
        # ---------------------------------------------

        context = {

            "cart": cart,

            "cart_items": cart_items,

            "is_guest_checkout": False,

            "checkout_customer_data": checkout_customer_data,

            "districts": DISTRICTS,

            "district_areas": DISTRICT_AREAS,

            "delivery_min_days": delivery_min_days,
        
            "delivery_max_days": delivery_max_days,

            "subtotal": pricing[
                "subtotal"
            ],

            "coupon": pricing[
                "coupon"
            ],

            "coupon_code": pricing[
                "coupon_code"
            ],

            "discount": pricing[
                "discount"
            ],

            "delivery_charge": pricing[
                "delivery_charge"
            ],

            "total_amount": pricing[
                "total_amount"
            ],

            "coupon_error": pricing[
                "coupon_error"
            ],
        }


        return render(
            request,
            "customer/checkout.html",
            context
        )


    # =====================================================
    # GET — GUEST USER
    # =====================================================

    cart_items = _get_guest_cart_items(
        request
    )


    if not cart_items:

        return redirect(
            "cart_page"
        )


    cart = _get_guest_cart_summary(
        cart_items
    )


    # ---------------------------------------------
    # GET CURRENT PRICING
    # ---------------------------------------------

    pricing = _get_cart_pricing(
        request,
        cart_items,
        is_guest=True
    )


    # ---------------------------------------------
    # CONTEXT
    # ---------------------------------------------

    context = {

        "cart": cart,

        "cart_items": cart_items,

        "is_guest_checkout": True,

        "checkout_customer_data": checkout_customer_data,

        "districts": DISTRICTS,
        
        "district_areas": DISTRICT_AREAS,

        "delivery_min_days": delivery_min_days,

        "delivery_max_days": delivery_max_days,

        "subtotal": pricing[
            "subtotal"
        ],

        "coupon": pricing[
            "coupon"
        ],

        "coupon_code": pricing[
            "coupon_code"
        ],

        "discount": pricing[
            "discount"
        ],

        "delivery_charge": pricing[
            "delivery_charge"
        ],

        "total_amount": pricing[
            "total_amount"
        ],

        "coupon_error": pricing[
            "coupon_error"
        ],
    }


    return render(
        request,
        "customer/checkout.html",
        context
    )


def my_orders_page(request):
    if not request.user.is_authenticated:
        return redirect("customer_login")

    orders = (
        Order.objects
        .filter(customer=request.user)
        .prefetch_related("items")
        .order_by("-created_at")
    )

    context = {
        "orders": orders,
    }

    return render(
        request,
        "customer/my_orders.html",
        context
    )

# =========================================================
# TRACK ORDER — VERIFY ORDER NUMBER + PHONE
# =========================================================

def normalize_bd_mobile_number(phone):
    """
    Normalize Bangladesh mobile numbers to 01XXXXXXXXX format.
    Supports 01XXXXXXXXX, 8801XXXXXXXXX and +8801XXXXXXXXX.
    """
    phone = str(phone or "").translate(
        str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
    ).strip()

    phone = "".join(
        character
        for character in phone
        if character.isdigit() or character == "+"
    )

    if phone.startswith("+880"):
        phone = phone[4:]
    elif phone.startswith("880"):
        phone = phone[3:]

    if len(phone) == 11 and phone.startswith("01") and phone.isdigit():
        return phone

    if len(phone) == 10 and phone.startswith("1") and phone.isdigit():
        return "0" + phone

    return None

def track_order_page(request):

    error = None

    if request.method == "POST":

        order_number = request.POST.get(
            "order_number", ""
        ).strip()

        phone = request.POST.get(
            "phone", ""
        ).strip()

        if not order_number or not phone:

            error = "Please enter both order number and phone number."

        else:

            order = Order.objects.filter(
                order_number=order_number,
            ).first()

            submitted_phone = normalize_bd_mobile_number(phone)

            saved_phone = (
                normalize_bd_mobile_number(order.phone)
                if order else None
            )

            if order and submitted_phone and submitted_phone == saved_phone:

                # Store verification in the user's server-side session.
                session_key = (
                    f"track_order_verified_{order.order_number}"
                )

                request.session[session_key] = True

                return redirect(
                    "guest_order_details",
                    order_number=order.order_number,
                )

            error = (
                "We could not verify your order. "
                "Please check both details and try again."
            )

    return render(
        request,
        "customer/track_order.html",
        {
            "error": error,
        }
    )

# =========================================================
# TRACKED ORDER DETAILS — READ ONLY
# =========================================================

def guest_order_details_page(request, order_number):

    session_key = (
        f"track_order_verified_{order_number}"
    )

    if not request.session.get(session_key):

        return redirect("track_order")

    order = get_object_or_404(
        Order.objects.prefetch_related("items"),
        order_number=order_number,
    )

    tracking_steps = [
        {
            "key": "Pending",
            "title": "Order Placed",
            "description": "Your order has been received successfully.",
        },
        {
            "key": "Confirmed",
            "title": "Order Confirmed",
            "description": "Your order has been confirmed by SAFALOOM.",
        },
        {
            "key": "Processing",
            "title": "Processing",
            "description": "Your order is being prepared for shipment.",
        },
        {
            "key": "Shipped",
            "title": "Shipped",
            "description": "Your order has been handed over for delivery.",
        },
        {
            "key": "Delivered",
            "title": "Delivered",
            "description": "Your order has been delivered successfully.",
        },
    ]

    if order.status != "Cancelled":

        current_index = next(
            (
                index
                for index, step in enumerate(tracking_steps)
                if step["key"] == order.status
            ),
            0,
        )

        for index, step in enumerate(tracking_steps):

            if index < current_index:
                step["state"] = "completed"

            elif index == current_index:
                step["state"] = "current"

            else:
                step["state"] = "upcoming"

    return render(
        request,
        "customer/guest_order_details.html",
        {
            "order": order,
            "tracking_steps": tracking_steps,
        }
    )

# =========================================================
# ORDER DETAILS
# =========================================================

def order_details_page(request, order_number):

    if not request.user.is_authenticated:
        return redirect("customer_login")

    order = get_object_or_404(
        Order.objects.prefetch_related(
            "items__product__sizes",
            "items__product__category__available_sizes",
        ),
        order_number=order_number,
        customer=request.user,
    )

    tracking_steps = [
        {
            "key": "Pending",
            "title": "Order Placed",
            "description": "Your order has been received successfully.",
        },
        {
            "key": "Confirmed",
            "title": "Order Confirmed",
            "description": "Your order has been confirmed by SAFALOOM.",
        },
        {
            "key": "Processing",
            "title": "Processing",
            "description": "Your order is being prepared for shipment.",
        },
        {
            "key": "Shipped",
            "title": "Shipped",
            "description": "Your order has been handed over for delivery.",
        },
        {
            "key": "Delivered",
            "title": "Delivered",
            "description": "Your order has been delivered successfully.",
        },
    ]

    if order.status != "Cancelled":
        current_index = next(
            (
                index
                for index, step in enumerate(tracking_steps)
                if step["key"] == order.status
            ),
            0,
        )

        for index, step in enumerate(tracking_steps):
            if index < current_index:
                step["state"] = "completed"
            elif index == current_index:
                step["state"] = "current"
            else:
                step["state"] = "upcoming"


    # =========================================
    # ITEM-WISE RETURN / EXCHANGE ELIGIBILITY
    # =========================================

    order_settings = OrderSettings.get_settings()

    deadline_valid = False

    if (
        order.status == "Delivered"
        and order.delivered_at is not None
    ):
        deadline = (
            order.delivered_at
            + timedelta(
                hours=order_settings.return_exchange_window_hours
            )
        )

        deadline_valid = timezone.now() <= deadline

    # Get all return/exchange requests for this order.
    return_exchange_requests = list(
        OrderReturnExchange.objects.filter(
            order=order,
            customer=request.user,
        ).order_by("-created_at")
    )

    # Calculate eligibility separately for each order item.
    for item in order.items.all():

        item_requests = [
            req
            for req in return_exchange_requests
            if req.order_item_id == item.id
        ]

        # Latest request for this particular product.
        item.return_exchange_latest_request = (
            item_requests[0] if item_requests else None
        )

        # A Pending or Approved request blocks another request
        # for this same order item.
        has_active_request = any(
            req.status in ("Pending", "Approved")
            for req in item_requests
        )

        # Only Completed quantities count as already processed.
        completed_quantity = sum(
            req.requested_quantity
            for req in item_requests
            if req.status == "Completed"
        )

        item.return_exchange_remaining_quantity = max(
            0,
            item.quantity - completed_quantity,
        )

        item.can_request_return_exchange = (
            deadline_valid
            and item.return_exchange_remaining_quantity > 0
            and not has_active_request
        )

        # Prepare dynamic exchange sizes for this order item.
        item.return_exchange_sizes = []

        product = item.product

        if (
            product
            and product.category
            and product.category.has_sizes
        ):
            product_sizes = {
                size.size: size
                for size in product.sizes.all()
            }

            for category_size in product.category.available_sizes.all():

                product_size = product_sizes.get(category_size.name)

                stock = product_size.stock if product_size else 0

                available = (
                    product_size is not None
                    and product_size.is_available
                    and stock > 0
                )

                item.return_exchange_sizes.append({
                    "name": category_size.name,
                    "stock": stock,
                    "available": available,
                })
    
    context = {
        "order": order,
        "tracking_steps": tracking_steps,

    }

    return render(
        request,
        "customer/order_details.html",
        context,
    )


# =========================================================
# RETURN / EXCHANGE REQUEST
# =========================================================



@require_POST
def request_return_exchange(request, order_number):

    if not request.user.is_authenticated:
        return redirect("customer_login")

    with transaction.atomic():

        # Verify ownership and lock the order during validation.
        order = get_object_or_404(
            Order.objects.select_for_update(),
            order_number=order_number,
            customer=request.user,
            status="Delivered",
        )

        # Delivery timestamp is required.
        if order.delivered_at is None:
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # Check the configured return/exchange deadline.
        order_settings = OrderSettings.get_settings()

        deadline = (
            order.delivered_at
            + timedelta(
                hours=order_settings.return_exchange_window_hours
            )
        )

        if timezone.now() > deadline:
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # Validate order item ID.
        try:
            order_item_id = int(
                request.POST.get("order_item_id", "")
            )
        except (TypeError, ValueError):
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # The selected item must belong to this order.
        order_item = get_object_or_404(
            OrderItem.objects.select_for_update(),
            id=order_item_id,
            order=order,
        )

        # Validate request type.
        request_type = request.POST.get("request_type", "")

        if request_type not in ("Return", "Exchange"):
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # Validate exchange size.
        new_size = request.POST.get("new_size", "").strip()

        if request_type == "Exchange":

            product = order_item.product

            if (
                not product
                or not product.category
                or not product.category.has_sizes
            ):
                return redirect(
                    "order_details",
                    order_number=order.order_number,
                )

            valid_sizes = set(
                product.category.available_sizes.values_list(
                    "name",
                    flat=True
                )
            )

            if new_size not in valid_sizes:
                return redirect(
                    "order_details",
                    order_number=order.order_number,
                )

            if new_size == order_item.size:
                return redirect(
                    "order_details",
                    order_number=order.order_number,
                )

        else:
            new_size = None

        # Validate reason against model choices.
        reason = request.POST.get("reason", "")

        valid_reasons = {
            choice[0]
            for choice in OrderReturnExchange.REASON_CHOICES
        }

        if reason not in valid_reasons:
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # Quantity must be a valid positive integer.
        try:
            requested_quantity = int(
                request.POST.get("requested_quantity", "")
            )
        except (TypeError, ValueError):
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        if requested_quantity < 1:
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # Validate replacement size stock for exchange.
        if request_type == "Exchange":

            replacement_size = (
                ProductSize.objects
                .filter(
                    product=order_item.product,
                    size=new_size,
                    is_available=True,
                    stock__gte=requested_quantity,
                )
                .first()
            )

            if not replacement_size:
                return redirect(
                    "order_details",
                    order_number=order.order_number,
                )

        # Block another request while one is pending or approved.
        has_active_request = (
            OrderReturnExchange.objects
            .filter(
                order=order,
                order_item=order_item,
                status__in=("Pending", "Approved"),
            )
            .exists()
        )

        if has_active_request:
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # Count quantities already completed for this order item.
        completed_quantity = (
            OrderReturnExchange.objects
            .filter(
                order=order,
                order_item=order_item,
                status="Completed",
            )
            .aggregate(
                total=Sum("requested_quantity")
            )["total"]
            or 0
        )

        remaining_quantity = (
            order_item.quantity - completed_quantity
        )

        # Never allow a request beyond the remaining quantity.
        if (
            remaining_quantity < 1
            or requested_quantity > remaining_quantity
        ):
            return redirect(
                "order_details",
                order_number=order.order_number,
            )

        # Create the request only after all validations pass.
        OrderReturnExchange.objects.create(
            order=order,
            customer=request.user,
            order_item=order_item,
            request_type=request_type,
            requested_quantity=requested_quantity,
            new_size=new_size,
            reason=reason,
            note=request.POST.get("note", "").strip(),
            status="Pending",
        )

    return redirect(
        "order_details",
        order_number=order.order_number,
    )

# =========================================================
# CANCEL ORDER
# =========================================================

@require_POST
def cancel_order(request, order_number):

    if not request.user.is_authenticated:
        return redirect("customer_login")


    with transaction.atomic():

        order = get_object_or_404(
            Order.objects.select_for_update(),
            order_number=order_number,
            customer=request.user
        )


        # -------------------------------------------------
        # ONLY PENDING / CONFIRMED ORDERS CAN BE CANCELLED
        # -------------------------------------------------

        if order.status not in [
            "Pending",
            "Confirmed"
        ]:

            return redirect(
                "order_details",
                order_number=order.order_number
            )

        # -------------------------------------------------
        # RESTORE PRODUCT STOCK
        # -------------------------------------------------
        items = order.items.all()

        affected_products = set()

        for item in items:

            if not item.product_id:
                continue

            product = (
                ProductsModel.objects
                .select_for_update()
                .select_related("category")
                .filter(id=item.product_id)
                .first()
            )

            if not product:
                continue

            # ---------------------------------------------
            # SIZE-BASED PRODUCT
            # ---------------------------------------------

            if (
                product.category
                and product.category.has_sizes
            ):

                product_size = (
                    ProductSize.objects
                    .select_for_update()
                    .filter(
                        product=product,
                        size=item.size
                    )
                    .first()
                )

                if not product_size:
                    continue

                product_size.stock += item.quantity
                product_size.is_available = product_size.stock > 0
                product_size.save(
                    update_fields=[
                        "stock",
                        "is_available",
                        "updated_at"
                    ]
                )

                affected_products.add(product.id)

            # ---------------------------------------------
            # NO-SIZE PRODUCT
            # ---------------------------------------------

            else:

                product.stock += item.quantity

                product.save(
                    update_fields=[
                        "stock",
                        "status",
                        "updated_at"
                    ]
                )

        # -------------------------------------------------
        # RECALCULATE SIZE-BASED PRODUCT TOTAL STOCK
        # -------------------------------------------------

        for product_id in affected_products:

            product = (
                ProductsModel.objects
                .select_for_update()
                .get(id=product_id)
            )

            total_stock = (
                ProductSize.objects
                .filter(product=product)
                .aggregate(
                    total=Sum("stock")
                )["total"]
                or 0
            )

            product.stock = total_stock

            product.save(
                update_fields=[
                    "stock",
                    "status",
                    "updated_at"
                ]
            )

        # -------------------------------------------------
        # CANCEL ORDER
        # -------------------------------------------------

        order.status = "Cancelled"

        order.save(
            update_fields=[
                "status",
                "updated_at"
            ]
        )


    return redirect(
        "order_details",
        order_number=order.order_number
    )

def privacy_policy_page(request):
    return render(
        request,
        "customer/privacy_policy.html"
    )