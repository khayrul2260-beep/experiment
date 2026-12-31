from django.shortcuts import render, redirect, get_object_or_404
from django.http import JsonResponse, HttpResponseForbidden
from django.contrib.auth.decorators import login_required
from django.contrib.auth import logout
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib import messages
from django.core.exceptions import ValidationError
from .models import *
from .forms import CategoryForm
from django.db import transaction
from experiment1.models import *
from django.db.models import Count, Sum, Q
from datetime import timedelta
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.db.models.functions import TruncMonth, TruncDay, TruncHour
from django.views.decorators.http import require_POST
from experiment1.coupon_utils import validate_coupon_data
from .validators import validate_product_image
from django.core.paginator import Paginator
import secrets
import hashlib
from django.contrib.auth.models import Group
from decimal import Decimal, InvalidOperation
from sms_service.services import send_order_sms
from .pagination import paginate_queryset
from .permissions import can_manage_return_exchange

def dashboard_page(request):

    context = {
        'page_title': 'Dashboard',
    }

    return render(
        request,
        "admin_dashboard/dashboard.html",
        context
    )


def products_page(request):

    # ==========================================
    # GET DATA
    # ==========================================

    search_query = request.GET.get('search', '').strip()
    stock_status = request.GET.get('stock_status', '')

    # ==========================================
    # PRODUCT CARDS
    # ==========================================

    total_products = ProductsModel.objects.count()

    featured_products = ProductsModel.objects.filter(
        is_featured=True
    ).count()

    out_of_stock = ProductsModel.objects.filter(
        stock=0
    ).count()

    available_products = ProductsModel.objects.filter(
        is_available=True
    ).count()

    # ==========================================
    # ALL PRODUCTS
    # ==========================================
    product_data = ProductsModel.objects.prefetch_related("sizes").all()

    for product in product_data:
        total_stock = sum(
            size.stock
            for size in product.sizes.all()
        )
    
        product.stock = total_stock
    
        if total_stock > 0:
            product.status = "Stock"
        else:
            product.status = "Out of Stock"
    # ==========================================
    # SEARCH
    # Product Name OR Product Code
    # ==========================================

    if search_query:

        product_data = product_data.filter(
            Q(name__icontains=search_query) |
            Q(product_code__icontains=search_query)
        )


    # ==========================================
    # STOCK FILTER
    # ==========================================

    if stock_status == 'in_stock':

        product_data = product_data.filter(
            stock__gt=0
        )

    elif stock_status == 'out_of_stock':

        product_data = product_data.filter(
            stock=0
        )
    product_data = product_data.order_by("-created_at")
    # ==========================================
    # PAGINATION
    # ==========================================

    pagination = paginate_queryset(
        request,
        product_data,
        per_page=20
    )
    # ==========================================
    # CONTEXT
    # ==========================================

    context = {
        'product_data': pagination["page_obj"].object_list,
        'page_obj': pagination["page_obj"],
        'query_string': pagination["query_string"],
        'page_numbers': pagination["page_numbers"],
        'page_title': 'Products',

        'search_query': search_query,
        'stock_status': stock_status,

        # Cards
        'total_products': total_products,
        'featured_products': featured_products,
        'out_of_stock': out_of_stock,
        'available_products': available_products,
    }


    # ==========================================
    # RENDER
    # ==========================================

    return render(
        request,
        'admin_dashboard/products.html',
        context
    )


def add_product_page(request):

    categories = Category.objects.filter(
        is_active=True
    ).order_by("name")

    product = None

    if request.method == "POST":

        # ==========================================
        # BASIC PRODUCT DATA
        # ==========================================

        product_name = request.POST.get(
            "product_name",
            ""
        ).strip()

        description = request.POST.get(
            "description",
            ""
        ).strip()

        price = request.POST.get(
            "price"
        )

        discount_price = (
            request.POST.get("discount_price")
            or None
        )

        category_id = request.POST.get(
            "category"
        )

        is_available = (
            "is_available" in request.POST
        )

        is_featured = (
            "is_featured" in request.POST
        )


        # ==========================================
        # PRODUCT IMAGES
        # ==========================================

        # Main Image
        main_image = request.FILES.get(
            "main_image"
        )

        # Secondary Image
        secondary_image = request.FILES.get(
            "secondary_image"
        )

        # Gallery Images - Optional
        gallery_images = request.FILES.getlist(
            "gallery_images"
        )


        # ==========================================
        # IMAGE VALIDATION
        # ==========================================

        # Main image is required
        if main_image is None:

            messages.error(
                request,
                "Please upload a main image."
            )

            return redirect(
                "add_product_page"
            )


        # Secondary image is required
        if secondary_image is None:

            messages.error(
                request,
                "Please upload a secondary image."
            )

            return redirect(
                "add_product_page"
            )


        # ==========================================
        # PRODUCT IMAGE SECURITY VALIDATION
        # ==========================================

        try:

            images_to_validate = [
                main_image,
                secondary_image,
                *gallery_images
            ]

            for image_file in images_to_validate:
                validate_product_image(image_file)

        except ValidationError as error:

            messages.error(
                request,
                error.messages[0]
            )

            return redirect(
                "add_product_page"
            )
        # ==========================================
        # CATEGORY-BASED STOCK
        # ==========================================

        category = Category.objects.filter(
            id=category_id,
            is_active=True
        ).first()

        if not category:
            messages.error(request, "Please select a valid category.")
            return redirect("add_product_page")

        size_stock = {}

        if category.has_sizes:

            available_sizes = category.available_sizes.all()

            selected_size_ids = request.POST.getlist("size_ids")

            if not selected_size_ids:
                messages.error(request, "Please select at least one size.")
                return redirect("add_product_page")

            for size in available_sizes:

                if str(size.id) not in selected_size_ids:
                    continue

                try:
                    stock_value = int(
                        request.POST.get(f"stock_{size.id}", "0")
                    )
                except (ValueError, TypeError):
                    messages.error(request, f"Invalid stock for size {size.name}.")
                    return redirect("add_product_page")

                if stock_value < 0:
                    messages.error(
                        request,
                        f"Stock cannot be negative for size {size.name}."
                    )
                    return redirect("add_product_page")

                size_stock[size.name] = stock_value

            if not size_stock:
                messages.error(request, "Please select a valid size.")
                return redirect("add_product_page")

            total_stock = sum(size_stock.values())

        else:

            try:
                total_stock = int(request.POST.get("stock", "0"))
            except (ValueError, TypeError):
                messages.error(request, "Please enter a valid stock quantity.")
                return redirect("add_product_page")

            if total_stock < 0:
                messages.error(request, "Stock cannot be negative.")
                return redirect("add_product_page")

        # ==========================================
        # CREATE PRODUCT + IMAGES + SIZES
        # ==========================================

        with transaction.atomic():

            # ======================================
            # CREATE MAIN PRODUCT
            # ======================================

            product = ProductsModel.objects.create(

                name=product_name,

                description=description,

                price=price,

                discount_price=discount_price,

                stock=total_stock,

                # MAIN IMAGE
                image=main_image,

                is_available=is_available,

                is_featured=is_featured,

                category_id=category_id,
            )


            # ======================================
            # CREATE SECONDARY IMAGE
            # ======================================

            ProductImage.objects.create(

                product=product,

                image=secondary_image,

                image_type="secondary",

                sort_order=0,
            )


            # ======================================
            # CREATE GALLERY IMAGES
            # ======================================

            for index, gallery_image in enumerate(
                gallery_images,
                start=1
            ):

                ProductImage.objects.create(

                    product=product,

                    image=gallery_image,

                    image_type="gallery",

                    sort_order=index,
                )


            # ======================================
            # CREATE PRODUCT SIZE RECORDS
            # ======================================

            for size, stock in size_stock.items():
            
                ProductSize.objects.create(
                
                    product=product,
            
                    size=size,
            
                    stock=stock,
            
                    is_available=stock > 0,
                )


        # ==========================================
        # SAVE ACTION
        # ==========================================

        action = request.POST.get(
            "save_action"
        )


        # ==========================================
        # SAVE
        # ==========================================

        if action == "save":

            messages.success(
                request,
                "Product added successfully."
            )

            return redirect(
                "products_page"
            )


        # ==========================================
        # SAVE & ADD ANOTHER
        # ==========================================

        elif action == "save_add":

            messages.success(
                request,
                "Product added successfully."
            )

            return redirect(
                "add_product_page"
            )


        # ==========================================
        # SAVE & CONTINUE EDITING
        # ==========================================

        elif action == "save_edit":

            messages.success(
                request,
                "Product added successfully."
            )

            return redirect(
                "edit_product_page",
                product.id
            )

    category_sizes = {
        category.id: list(
            category.available_sizes.values("id", "name")
        )
        for category in categories
        if category.has_sizes
    }

    # ==========================================
    # CONTEXT
    # ==========================================

    context = {

        "product": product,

        "page_title": "Products",

        "categories": categories,

        "category_sizes": category_sizes,
    }


    # ==========================================
    # RENDER
    # ==========================================

    return render(
        request,
        "admin_dashboard/add_product.html",
        context
    )



def edit_product_page(request, id):

    # ==========================================================
    # GET PRODUCT
    # ==========================================================

    product = get_object_or_404(
        ProductsModel,
        id=id
    )


    # ==========================================================
    # GET CATEGORIES
    # ==========================================================

    categories = Category.objects.filter(
        Q(is_active=True) |
        Q(id=product.category_id)
    ).order_by("name")


    # ==========================================================
    # GET EXISTING SIZES
    # ==========================================================

    existing_sizes = {
        item.size: item
        for item in product.sizes.all()
    }


    # ==========================================================
    # GET SECONDARY IMAGE
    # ==========================================================

    secondary_image = (
        product.images
        .filter(
            image_type="secondary"
        )
        .first()
    )


    # ==========================================================
    # GET GALLERY IMAGES
    # ==========================================================

    gallery_images = (
        product.images
        .filter(
            image_type="gallery"
        )
        .order_by(
            "sort_order",
            "id"
        )
    )


    # ==========================================================
    # POST
    # ==========================================================

    if request.method == "POST":

        # ======================================================
        # BASIC PRODUCT DATA
        # ======================================================

        product_name = request.POST.get(
            "product_name",
            ""
        ).strip()

        description = request.POST.get(
            "description",
            ""
        ).strip()

        price = request.POST.get(
            "price"
        )

        discount_price = (
            request.POST.get(
                "discount_price"
            )
            or None
        )

        category_id = request.POST.get(
            "category"
        )

        is_available = (
            "is_available" in request.POST
        )

        is_featured = (
            "is_featured" in request.POST
        )


        # ======================================================
        # IMAGE FILES
        # ======================================================

        # Main image
        main_image = request.FILES.get(
            "main_image"
        )


        # Secondary image
        secondary_image_upload = (
            request.FILES.get(
                "secondary_image"
            )
        )


        # New gallery images
        gallery_images_upload = (
            request.FILES.getlist(
                "gallery_images"
            )
        )


        # ======================================================
        # GALLERY IMAGE REPLACE
        # ======================================================

        # Existing gallery image IDs
        gallery_replace_ids = request.POST.getlist(
            "gallery_replace_ids[]"
        )

        # New files corresponding to those IDs
        gallery_replace_files = request.FILES.getlist(
            "gallery_replace_files[]"
        )


        # ------------------------------------------------------
        # Fallback
        # ------------------------------------------------------
        # If JS sends without [] Django will still support it.

        if not gallery_replace_ids:
            gallery_replace_ids = request.POST.getlist(
                "gallery_replace_ids"
            )

        if not gallery_replace_files:
            gallery_replace_files = request.FILES.getlist(
                "gallery_replace_files"
            )

        # ======================================================
        # PRODUCT IMAGE SECURITY VALIDATION
        # ======================================================

        try:

            images_to_validate = [
                main_image,
                secondary_image_upload,
                *gallery_images_upload,
                *gallery_replace_files,
            ]

            for image_file in images_to_validate:

                if image_file:
                    validate_product_image(image_file)

        except ValidationError as error:

            messages.error(
                request,
                error.messages[0]
            )

            return redirect(
                "edit_product_page",
                id=product.id
            )

        # ======================================================
        # GALLERY REORDER
        # ======================================================

        gallery_order = request.POST.getlist(
            "gallery_order[]"
        )


        # ------------------------------------------------------
        # Fallback for comma-separated order
        # ------------------------------------------------------

        if not gallery_order:

            gallery_order_string = request.POST.get(
                "gallery_order",
                ""
            ).strip()

            if gallery_order_string:

                gallery_order = [
                    item.strip()
                    for item in gallery_order_string.split(",")
                    if item.strip()
                ]


        # ======================================================
        # EXISTING IMAGE DELETE REQUESTS
        # ======================================================

        delete_image_ids = request.POST.getlist(
            "delete_image_ids"
        )

        # ======================================================
        # CATEGORY-BASED STOCK VALIDATION
        # ======================================================

        category = categories.filter(
            id=category_id
        ).first()

        if not category:
            messages.error(
                request,
                "Please select a valid category."
            )
            return redirect(
                "edit_product_page",
                id=product.id
            )

        size_stock = {}

        if category.has_sizes:

            available_sizes = list(
                category.available_sizes.all()
            )

            selected_size_ids = set(
                request.POST.getlist("size_ids")
            )

            valid_size_ids = {
                str(size.id)
                for size in available_sizes
            }

            if not selected_size_ids:
                messages.error(
                    request,
                    "Please select at least one size."
                )
                return redirect(
                    "edit_product_page",
                    id=product.id
                )

            if not selected_size_ids.issubset(valid_size_ids):
                messages.error(
                    request,
                    "Invalid size selection."
                )
                return redirect(
                    "edit_product_page",
                    id=product.id
                )

            for size in available_sizes:

                if str(size.id) not in selected_size_ids:
                    continue

                try:
                    stock_value = int(
                        request.POST.get(
                            f"stock_{size.id}",
                            "0"
                        )
                    )
                except (ValueError, TypeError):
                    messages.error(
                        request,
                        f"Invalid stock for size {size.name}."
                    )
                    return redirect(
                        "edit_product_page",
                        id=product.id
                    )

                if stock_value < 0:
                    messages.error(
                        request,
                        f"Stock cannot be negative for size {size.name}."
                    )
                    return redirect(
                        "edit_product_page",
                        id=product.id
                    )

                size_stock[size.name] = stock_value

            if not size_stock:
                messages.error(
                    request,
                    "Please select a valid size."
                )
                return redirect(
                    "edit_product_page",
                    id=product.id
                )

            total_stock = sum(
                size_stock.values()
            )

        else:

            try:
                total_stock = int(
                    request.POST.get("stock", "0")
                )
            except (ValueError, TypeError):
                messages.error(
                    request,
                    "Please enter a valid stock quantity."
                )
                return redirect(
                    "edit_product_page",
                    id=product.id
                )

            if total_stock < 0:
                messages.error(
                    request,
                    "Stock cannot be negative."
                )
                return redirect(
                    "edit_product_page",
                    id=product.id
                )

        # ======================================================
        # UPDATE BASIC PRODUCT DATA
        # ======================================================

        product.name = product_name

        product.description = description

        product.price = price

        product.discount_price = discount_price

        product.stock = total_stock

        product.category_id = category_id

        product.is_available = is_available

        product.is_featured = is_featured


        # ======================================================
        # UPDATE MAIN IMAGE
        # ======================================================

        if main_image:

            old_main_image = product.image

            product.image = main_image

            # Save first so new Cloudinary image
            # is uploaded successfully.
            product.save()


            # --------------------------------------------------
            # Delete old main image
            # --------------------------------------------------

            if (
                old_main_image
                and old_main_image.name
            ):

                try:

                    old_main_image.storage.delete(
                        old_main_image.name
                    )

                except Exception:

                    pass

        else:

            product.save()


        # ======================================================
        # DELETE SELECTED EXISTING IMAGES
        # ======================================================

        if delete_image_ids:

            images_to_delete = (
                ProductImage.objects.filter(
                    product=product,
                    id__in=delete_image_ids,
                    image_type__in=[
                        "secondary",
                        "gallery"
                    ]
                )
            )


            for image_obj in images_to_delete:

                # --------------------------------------------------
                # Delete Cloudinary file
                # --------------------------------------------------

                if image_obj.image:

                    try:

                        image_obj.image.storage.delete(
                            image_obj.image.name
                        )

                    except Exception:

                        pass


                # --------------------------------------------------
                # Delete database record
                # --------------------------------------------------

                image_obj.delete()


        # ======================================================
        # UPDATE / REPLACE SECONDARY IMAGE
        # ======================================================

        if secondary_image_upload:

            # --------------------------------------------------
            # Get current secondary image
            # --------------------------------------------------

            current_secondary = (
                ProductImage.objects.filter(
                    product=product,
                    image_type="secondary"
                )
                .first()
            )


            # --------------------------------------------------
            # Existing secondary
            # --------------------------------------------------

            if current_secondary:

                old_secondary_image = (
                    current_secondary.image
                )


                current_secondary.image = (
                    secondary_image_upload
                )

                current_secondary.sort_order = 0

                current_secondary.save()


                # --------------------------------------------------
                # Delete old Cloudinary image
                # --------------------------------------------------

                if (
                    old_secondary_image
                    and old_secondary_image.name
                ):

                    try:

                        old_secondary_image.storage.delete(
                            old_secondary_image.name
                        )

                    except Exception:

                        pass


            # --------------------------------------------------
            # No secondary image yet
            # --------------------------------------------------

            else:

                ProductImage.objects.create(
                    product=product,
                    image=secondary_image_upload,
                    image_type="secondary",
                    sort_order=0
                )


        # ======================================================
        # REPLACE INDIVIDUAL GALLERY IMAGES
        # ======================================================

        if (
            gallery_replace_ids
            and gallery_replace_files
        ):

            # --------------------------------------------------
            # Pair image ID + uploaded file
            # --------------------------------------------------

            for image_id, new_image_file in zip(
                gallery_replace_ids,
                gallery_replace_files
            ):

                # ----------------------------------------------
                # Validate ID
                # ----------------------------------------------

                try:

                    image_id = int(
                        image_id
                    )

                except (
                    ValueError,
                    TypeError
                ):

                    continue


                # ----------------------------------------------
                # Never allow deleted image to be replaced
                # ----------------------------------------------

                if str(image_id) in delete_image_ids:

                    continue


                # ----------------------------------------------
                # Get only this product's gallery image
                # ----------------------------------------------

                gallery_image = (
                    ProductImage.objects.filter(
                        id=image_id,
                        product=product,
                        image_type="gallery"
                    )
                    .first()
                )


                if not gallery_image:
                    continue


                # ----------------------------------------------
                # Keep old image reference
                # ----------------------------------------------

                old_gallery_image = (
                    gallery_image.image
                )


                # ----------------------------------------------
                # Replace image
                # ----------------------------------------------

                gallery_image.image = (
                    new_image_file
                )

                gallery_image.save()


                # ----------------------------------------------
                # Delete old Cloudinary image
                # ----------------------------------------------

                if (
                    old_gallery_image
                    and old_gallery_image.name
                ):

                    try:

                        old_gallery_image.storage.delete(
                            old_gallery_image.name
                        )

                    except Exception:

                        pass


        # ======================================================
        # NORMALIZE EXISTING GALLERY ORDER
        # ======================================================

        gallery_queryset = (
            ProductImage.objects.filter(
                product=product,
                image_type="gallery"
            )
            .order_by(
                "sort_order",
                "id"
            )
        )


        # ======================================================
        # REORDER GALLERY IMAGES
        # ======================================================

        if gallery_order:

            # ----------------------------------------------
            # Convert submitted IDs to integers
            # ----------------------------------------------

            submitted_ids = []

            for image_id in gallery_order:

                try:

                    submitted_ids.append(
                        int(image_id)
                    )

                except (
                    ValueError,
                    TypeError
                ):

                    continue


            # ----------------------------------------------
            # Get current gallery IDs
            # ----------------------------------------------

            current_ids = list(
                gallery_queryset.values_list(
                    "id",
                    flat=True
                )
            )


            # ----------------------------------------------
            # Validate submitted order
            #
            # The IDs must represent the existing
            # gallery images after deletion.
            # ----------------------------------------------

            if (
                set(submitted_ids)
                == set(current_ids)
                and len(submitted_ids)
                == len(current_ids)
            ):

                # ------------------------------------------
                # Temporarily move all sort orders
                #
                # This avoids possible uniqueness issues
                # if a future constraint is added.
                # ------------------------------------------

                for image_obj in gallery_queryset:

                    image_obj.sort_order = (
                        image_obj.sort_order + 100000
                    )

                    image_obj.save(
                        update_fields=[
                            "sort_order"
                        ]
                    )


                # ------------------------------------------
                # Save new order
                # ------------------------------------------

                for sort_order, image_id in enumerate(
                    submitted_ids
                ):

                    ProductImage.objects.filter(
                        id=image_id,
                        product=product,
                        image_type="gallery"
                    ).update(
                        sort_order=sort_order
                    )


        # ======================================================
        # NORMALIZE GALLERY ORDER
        #
        # This keeps sort_order clean:
        #
        # 0, 1, 2, 3...
        #
        # instead of:
        #
        # 0, 4, 7, 9...
        # ======================================================

        gallery_queryset = (
            ProductImage.objects.filter(
                product=product,
                image_type="gallery"
            )
            .order_by(
                "sort_order",
                "id"
            )
        )


        for sort_order, image_obj in enumerate(
            gallery_queryset
        ):

            if image_obj.sort_order != sort_order:

                ProductImage.objects.filter(
                    id=image_obj.id
                ).update(
                    sort_order=sort_order
                )


        # ======================================================
        # ADD NEW GALLERY IMAGES
        # ======================================================

        if gallery_images_upload:

            # --------------------------------------------------
            # Find current highest sort order
            # --------------------------------------------------

            last_gallery = (
                ProductImage.objects.filter(
                    product=product,
                    image_type="gallery"
                )
                .order_by(
                    "-sort_order"
                )
                .first()
            )


            if last_gallery:

                next_sort_order = (
                    last_gallery.sort_order + 1
                )

            else:

                next_sort_order = 0


            # --------------------------------------------------
            # Save new gallery images
            # --------------------------------------------------

            for index, image_file in enumerate(
                gallery_images_upload
            ):

                ProductImage.objects.create(
                    product=product,
                    image=image_file,
                    image_type="gallery",
                    sort_order=(
                        next_sort_order + index
                    )
                )


        # ======================================================
        # UPDATE PRODUCT SIZES
        # ======================================================
        if category.has_sizes:

            selected_size_names = list(
                size_stock.keys()
            )

            for size, stock in size_stock.items():

                ProductSize.objects.update_or_create(
                    product=product,
                    size=size,
                    defaults={
                        "stock": stock,
                        "is_available": stock > 0,
                    }
                )

            ProductSize.objects.filter(
                product=product
            ).exclude(
                size__in=selected_size_names
            ).delete()

        else:

            ProductSize.objects.filter(
                product=product
            ).delete()


        # ======================================================
        # SAVE ACTION
        # ======================================================

        action = request.POST.get(
            "save_action"
        )


        # ======================================================
        # SAVE
        # ======================================================

        if action == "save":

            messages.success(
                request,
                "Product updated successfully."
            )

            return redirect(
                "products_page"
            )


        # ======================================================
        # SAVE & ADD ANOTHER
        # ======================================================

        elif action == "save_add":

            messages.success(
                request,
                "Product updated successfully."
            )

            return redirect(
                "add_product_page"
            )


        # ======================================================
        # SAVE & CONTINUE EDITING
        # ======================================================

        elif action == "save_edit":

            messages.success(
                request,
                "Product updated successfully."
            )

            return redirect(
                "edit_product_page",
                id=product.id
            )


        # ======================================================
        # DEFAULT
        # ======================================================

        else:

            messages.success(
                request,
                "Product updated successfully."
            )

            return redirect(
                "products_page"
            )


    # ==========================================================
    # REFRESH IMAGE DATA
    # ==========================================================

    secondary_image = (
        product.images
        .filter(
            image_type="secondary"
        )
        .first()
    )


    gallery_images = (
        product.images
        .filter(
            image_type="gallery"
        )
        .order_by(
            "sort_order",
            "id"
        )
    )


    # ==========================================================
    # REFRESH EXISTING SIZES
    # ==========================================================

    # ======================================================
    # EXISTING PRODUCT SIZE STOCK
    # ======================================================
    existing_sizes = {
        item.size: item
        for item in product.sizes.all()
    }
    existing_size_stock = {
        item.size: item.stock
        for item in product.sizes.all()
    }
    # ======================================================
    # CATEGORY AVAILABLE SIZES
    # ======================================================
    category_sizes = {
        category.id: list(
            category.available_sizes.values("id", "name")
        )
        for category in categories
        if category.has_sizes
    }
    # ======================================================
    # PAGE CONTEXT
    # ======================================================
    context = {
        "product": product,
        "page_title": "Products",
        "categories": categories,
        "existing_sizes": existing_sizes,
        "existing_size_stock": existing_size_stock,
        "category_sizes": category_sizes,
        "secondary_image": secondary_image,
        "gallery_images": gallery_images,
    }

    # ==========================================================
    # RENDER
    # ==========================================================

    return render(
        request,
        "admin_dashboard/edit_product.html",
        context
    )

@require_POST
def delete_product_page(request, id):

    product = get_object_or_404(ProductsModel, id=id)



    if product is None:
        messages.warning(
            request, "It may have already been deleted." )
        return redirect("products_page")

    product.delete()

    messages.success(request, "Product deleted successfully.")

    return redirect("products_page")

def categories_page(request):

    search_query = request.GET.get('search', '').strip()

    # Status Filter
    status_filter = request.GET.get('status', '')

    # Base Query
    category_data = Category.objects.all()

    # Search
    if search_query:
        category_data = category_data.filter(
            Q(name__icontains=search_query) 
        )

    # Status Filter
    if status_filter == 'active':
        category_data = category_data.filter(
            is_active=True
        )

    elif status_filter == 'inactive':
        category_data = category_data.filter(
            is_active=False
        )

    # Order
    category_data = category_data.order_by('-created_at')

    pagination = paginate_queryset(
        request,
        category_data,
        per_page=20
    )

    category_data = pagination["page_obj"].object_list

    # Summary Cards
    total_categories = Category.objects.count()

    active_categories = Category.objects.filter(
        is_active=True
    ).count()

    inactive_categories = Category.objects.filter(
        is_active=False
    ).count()

    total_products = ProductsModel.objects.count()

    context = {
        'category_data': category_data,
        'page_title': 'Categories',

        'total_categories': total_categories,
        'active_categories': active_categories,
        'inactive_categories': inactive_categories,
        'total_products': total_products,

        'search_query': search_query,
        'status_filter': status_filter,
        'page_obj': pagination["page_obj"],
        'query_string': pagination["query_string"],
        'page_numbers': pagination["page_numbers"],
    }

    return render(
        request,
        'admin_dashboard/categories.html',
        context
    )



def save_category_with_sizes(form, request, category=None):

    has_sizes = form.cleaned_data.get("has_sizes", False)

    sizes = [
        size.strip()
        for size in request.POST.getlist("sizes")
        if size.strip()
    ]

    # Require at least one size
    if has_sizes and not sizes:
        form.add_error(None, "Please add at least one size.")
        return False

    # Validate size length
    if any(len(size) > 30 for size in sizes):
        form.add_error(None, "Each size must be within 30 characters.")
        return False

    # Prevent duplicate sizes (case-insensitive)
    normalized_sizes = [size.casefold() for size in sizes]

    if len(normalized_sizes) != len(set(normalized_sizes)):
        form.add_error(None, "Duplicate sizes are not allowed.")
        return False

    if category:

        product_sizes = ProductSize.objects.filter(
            product__category=category
        )

        # Prevent disabling sizes when products have size stock
        if not has_sizes and product_sizes.exists():
            form.add_error(
                "has_sizes",
                "Sizes cannot be disabled because products in this category already have size stock."
            )
            return False

        existing_sizes = set(
            category.available_sizes.values_list("name", flat=True)
        )

        removed_sizes = existing_sizes - set(sizes)

        # Prevent deleting sizes used by existing products
        if removed_sizes and product_sizes.filter(
            size__in=removed_sizes
        ).exists():
            form.add_error(
                None,
                "Some sizes are already used by products and cannot be removed."
            )
            return False

    with transaction.atomic():

        category = form.save()

        if has_sizes:

            category.available_sizes.exclude(
                name__in=sizes
            ).delete()

            for size in sizes:
                CategorySize.objects.get_or_create(
                    category=category,
                    name=size
                )

        else:
            category.available_sizes.all().delete()

    return True


def add_category(request):

    if request.method == "POST":

        form = CategoryForm(request.POST, request.FILES)

        if form.is_valid():

            if save_category_with_sizes(form, request):
                return redirect("categories_page")

    else:
        form = CategoryForm()

    context = {
        "form": form,
        "page_title": "Categories"
    }

    return render(
        request,
        "admin_dashboard/add_categories.html",
        context
    )


def edit_category(request, id):

    category = get_object_or_404(Category, id=id)

    if request.method == "POST":

        form = CategoryForm(
            request.POST,
            request.FILES,
            instance=category
        )

        if form.is_valid():

            if save_category_with_sizes(form, request, category):
                messages.success(
                    request,
                    "Category updated successfully."
                )

                return redirect("categories_page")

    else:
        form = CategoryForm(instance=category)

    context = {
        "form": form,
        "category": category,
        "page_title": "Categories",
    }

    return render(
        request,
        "admin_dashboard/edit_categories.html",
        context
    )

@require_POST
def delete_category(request, id):

    category = get_object_or_404(Category, id=id)

    if category is None:
        messages.warning(
            request, "It may have already been deleted." )
        return redirect("products_page")

    category.delete()

    messages.success(request, "Category deleted successfully.")

    return redirect("categories_page")


def orders_page(request):

    orders = (
        Order.objects
        .select_related("customer")
        .prefetch_related(
            "items",
            "return_exchange_requests",
        )
        .order_by("-created_at")
    )

    search_query = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "all").strip()
    payment_filter = request.GET.get("payment", "all").strip()

    order_counts = orders.aggregate(
        total=Count("id"),
        pending=Count(
            "id",
            filter=models.Q(status="Pending")
        ),
        confirmed=Count(
            "id",
            filter=models.Q(status="Confirmed")
        ),
        processing=Count(
            "id",
            filter=models.Q(status="Processing")
        ),
        shipped=Count(
            "id",
            filter=models.Q(status="Shipped")
        ),
        delivered=Count(
            "id",
            filter=models.Q(status="Delivered")
        ),
        cancelled=Count(
            "id",
            filter=models.Q(status="Cancelled")
        ),
    )

    filtered_orders = orders

    if search_query:
        filtered_orders = filtered_orders.filter(
            Q(order_number__icontains=search_query)
            | Q(full_name__icontains=search_query)
            | Q(phone__icontains=search_query)
        )

    if status_filter != "all":
        filtered_orders = filtered_orders.filter(status=status_filter)

    if payment_filter != "all":
        filtered_orders = filtered_orders.filter(payment_method=payment_filter)

    pagination = paginate_queryset(
        request,
        filtered_orders,
        per_page=20
    )

    orders = pagination["page_obj"].object_list
    return render(
        request,
        "admin_dashboard/orders.html",
        {
            "page_title": "Orders",
            "orders": orders,
            "order_counts": order_counts,

            "page_obj": pagination["page_obj"],
            "query_string": pagination["query_string"],
            "page_numbers": pagination["page_numbers"],
            "search_query": search_query,
            "status_filter": status_filter,
            "payment_filter": payment_filter,
        }
    )

def order_details_page(request, order_number):

    order = get_object_or_404(
        Order.objects
        .select_related("customer")
        .prefetch_related(
            "items",
            "return_exchange_requests",
        ),
        order_number=order_number,
    )

    return_requests = order.return_exchange_requests.all()

    # =====================================================
    # ORDER TIMELINE
    # =====================================================

    timeline = [
        {
            "label": "Order Placed",
            "timestamp": order.created_at,
            "completed": True,
        },
        {
            "label": "Confirmed",
            "timestamp": order.confirmed_at,
            "completed": order.confirmed_at is not None,
        },
        {
            "label": "Processing",
            "timestamp": order.processing_at,
            "completed": order.processing_at is not None,
        },
        {
            "label": "Shipped",
            "timestamp": order.shipped_at,
            "completed": order.shipped_at is not None,
        },
        {
            "label": "Delivered",
            "timestamp": order.delivered_at,
            "completed": order.delivered_at is not None,
        },
        {
            "label": "Cancelled",
            "timestamp": order.cancelled_at,
            "completed": order.cancelled_at is not None,
        },
    ]

    # =====================================================
    # ORDER DURATION
    # =====================================================

    now = timezone.now()

    order_duration = None
    delivery_duration = None
    delivered_ago = None
    return_exchange_remaining = None

    if order.created_at:

        order_duration = (
            now - order.created_at
        )

    # =====================================================
    # DELIVERY DURATION
    # =====================================================

    delivery_duration = None

    if (
        order.created_at
        and order.delivered_at
    ):

        delivery_duration = (
            order.delivered_at
            - order.created_at
        )

    # =====================================================
    # DELIVERED AGO
    # =====================================================

    delivered_ago = None

    if order.delivered_at:

        delivered_ago = (
            now - order.delivered_at
        )

    # =====================================================
    # FORMAT DURATION
    # =====================================================
    
    def format_duration(duration):
    
        if duration is None:
            return None
    
        total_seconds = int(
            duration.total_seconds()
        )
    
        days = total_seconds // 86400
    
        hours = (
            total_seconds % 86400
        ) // 3600
    
        minutes = (
            total_seconds % 3600
        ) // 60
    
        parts = []
    
        if days:
            parts.append(
                f"{days} day"
                + ("s" if days != 1 else "")
            )
    
        if hours:
            parts.append(
                f"{hours} hour"
                + ("s" if hours != 1 else "")
            )
    
        if minutes:
            parts.append(
                f"{minutes} minute"
                + ("s" if minutes != 1 else "")
            )
    
        if not parts:
            return "Less than 1 minute"
    
        return " ".join(parts)

    # =====================================================
    # RETURN / EXCHANGE DEADLINE
    # =====================================================
    return_exchange_deadline = None
    return_exchange_remaining = None
    return_exchange_window_hours = None

    if order.delivered_at:

        order_settings = OrderSettings.get_settings()

        return_exchange_window_hours = (
            order_settings.return_exchange_window_hours
        )

        return_exchange_deadline = (
            order.delivered_at
            + timedelta(
                hours=return_exchange_window_hours
            )
        )

        if now < return_exchange_deadline:
            return_exchange_remaining = (
                return_exchange_deadline - now
            )


    # FORMAT ALL DURATIONS
    order_duration_text = format_duration(order_duration)

    delivery_duration_text = format_duration(delivery_duration)

    delivered_ago_text = format_duration(delivered_ago)

    return_exchange_remaining_text = format_duration(
        return_exchange_remaining
    )
    # =====================================================
    # CONTEXT
    # =====================================================

    context = {

        "page_title": "Order Details",

        "order": order,

        "return_requests": return_requests,

        # Timeline
        "timeline": timeline,

        # Duration
        "order_duration": order_duration,

        "delivery_duration": delivery_duration,

        "delivered_ago": delivered_ago,

        "order_duration_text": order_duration_text,

        "delivery_duration_text": delivery_duration_text,

        "delivered_ago_text": delivered_ago_text,

        "return_exchange_remaining_text": (
            return_exchange_remaining_text
        ),

        # Return / Exchange window
        "return_exchange_deadline": (
            return_exchange_deadline
        ),

        "return_exchange_remaining": (
            return_exchange_remaining
        ),

        "return_exchange_window_hours": (
            return_exchange_window_hours
        ),
    }

    return render(
        request,
        "admin_dashboard/order_details.html",
        context
    )

@require_POST
def update_order_status(request, order_number):

    if request.method != "POST":
        return redirect(
            "admin_order_details",
            order_number=order_number
        )

    order = get_object_or_404(
        Order,
        order_number=order_number
    )

    new_status = request.POST.get("status")

    valid_statuses = [
        choice[0]
        for choice in Order.STATUS_CHOICES
    ]

    if new_status not in valid_statuses:
        messages.error(
            request,
            "Invalid order status."
        )

        return redirect(
            "admin_order_details",
            order_number=order.order_number
        )

    if order.status == new_status:
        messages.info(
            request,
            "Order status is already set to this status."
        )

        return redirect(
            "admin_order_details",
            order_number=order.order_number
        )

    old_status = order.status

    order.status = new_status

    # =====================================================
    # SAVE STATUS TIMESTAMP
    # =====================================================

    timestamp = timezone.now()

    if new_status == "Confirmed":

        if order.confirmed_at is None:
            order.confirmed_at = timestamp

    elif new_status == "Processing":

        if order.processing_at is None:
            order.processing_at = timestamp

    elif new_status == "Shipped":

        if order.shipped_at is None:
            order.shipped_at = timestamp

    elif new_status == "Delivered":

        if order.delivered_at is None:
            order.delivered_at = timestamp

    elif new_status == "Cancelled":

        if order.cancelled_at is None:
            order.cancelled_at = timestamp

    order.save()

    # SEND ORDER DELIVERED SMS
    if old_status != "Delivered" and new_status == "Delivered":
        transaction.on_commit(
            lambda: send_order_sms(
                order,
                "order_delivered"
            )
        )
    messages.success(
        request,
        f"Order status updated from {old_status} to {new_status}."
    )

    return redirect(
        "admin_order_details",
        order_number=order.order_number
    )
    
@require_POST
def update_payment_status(request, order_number):

    if request.method != "POST":
        return redirect(
            "admin_order_details",
            order_number=order_number
        )

    order = get_object_or_404(
        Order,
        order_number=order_number
    )

    new_payment_status = request.POST.get(
        "payment_status"
    )

    valid_payment_statuses = [
        choice[0]
        for choice in Order.PAYMENT_STATUS_CHOICES
    ]

    if new_payment_status not in valid_payment_statuses:

        messages.error(
            request,
            "Invalid payment status."
        )

        return redirect(
            "admin_order_details",
            order_number=order.order_number
        )

    if order.payment_status == new_payment_status:

        messages.info(
            request,
            "Payment status is already set to this status."
        )

        return redirect(
            "admin_order_details",
            order_number=order.order_number
        )

    old_payment_status = order.payment_status

    order.payment_status = new_payment_status

    order.save(
        update_fields=[
            "payment_status",
            "updated_at"
        ]
    )

    messages.success(
        request,
        f"Payment status updated from "
        f"{old_payment_status} to {new_payment_status}."
    )

    return redirect(
        "admin_order_details",
        order_number=order.order_number
    )


# =========================================================
# RETURN / EXCHANGE MANAGEMENT
# =========================================================

@require_POST
@transaction.atomic
def approve_return_exchange(request, request_id):
    # Check return/exchange management permission.
    if not can_manage_return_exchange(request.user):
        return HttpResponseForbidden(
            "You do not have permission to manage return/exchange requests."
        )

    return_request = get_object_or_404(
        OrderReturnExchange.objects
        .select_for_update()
        .select_related(
            "order",
            "order_item",
            "customer",
        ),
        id=request_id,
    )

    # =====================================================
    # STATUS VALIDATION
    # =====================================================

    if return_request.status != "Pending":

        messages.warning(
            request,
            "Only pending return/exchange requests can be approved."
        )

        return redirect(
            "admin_order_details",
            order_number=return_request.order.order_number
        )

    # =====================================================
    # APPROVE REQUEST
    # =====================================================

    return_request.status = "Approved"

    return_request.save(
        update_fields=[
            "status",
            "updated_at"
        ]
    )

    messages.success(
        request,
        f"{return_request.request_type} request approved successfully."
    )

    return redirect(
        "admin_order_details",
        order_number=return_request.order.order_number
    )


@require_POST
@transaction.atomic
def reject_return_exchange(request, request_id):
    # Check return/exchange management permission.
    if not can_manage_return_exchange(request.user):
        return HttpResponseForbidden(
            "You do not have permission to manage return/exchange requests."
        )
    return_request = get_object_or_404(
        OrderReturnExchange.objects
        .select_for_update()
        .select_related(
            "order",
            "order_item",
            "customer",
        ),
        id=request_id,
    )

    # Only Pending requests can be rejected
    if return_request.status != "Pending":

        messages.warning(
            request,
            "Only pending return/exchange requests can be rejected."
        )

        return redirect(
            "admin_order_details",
            order_number=return_request.order.order_number
        )

    return_request.status = "Rejected"

    return_request.save(
        update_fields=[
            "status",
            "updated_at",
        ]
    )

    messages.success(
        request,
        f"{return_request.request_type} request rejected."
    )

    return redirect(
        "admin_order_details",
        order_number=return_request.order.order_number
    )

@require_POST
def complete_return_exchange(request, request_id):
    # Check return/exchange management permission.
    if not can_manage_return_exchange(request.user):
        return HttpResponseForbidden(
            "You do not have permission to manage return/exchange requests."
        )
    return_request = get_object_or_404(
        OrderReturnExchange.objects.select_related(
            "order",
            "order_item",
            "order_item__product",
        ),
        id=request_id,
    )

    order_number = return_request.order.order_number

    try:
        with transaction.atomic():

            # Lock the request to prevent duplicate completion.
            return_request = get_object_or_404(
                OrderReturnExchange.objects
                .select_for_update()
                .select_related(
                    "order",
                    "order_item",
                    "order_item__product",
                ),
                id=request_id,
            )

            order_number = return_request.order.order_number

            if return_request.status != "Approved":
                messages.warning(
                    request,
                    "Only approved return/exchange requests can be completed.",
                )
                return redirect(
                    "admin_order_details",
                    order_number=order_number,
                )

            # Validate returned product condition.
            returned_item_condition = request.POST.get(
                "returned_item_condition"
            )

            if returned_item_condition not in (
                "sellable",
                "not_sellable",
            ):
                messages.error(
                    request,
                    "Please select the returned product condition.",
                )
                return redirect(
                    "admin_order_details",
                    order_number=order_number,
                )

            order_item = return_request.order_item
            quantity = return_request.requested_quantity

            if quantity < 1:
                messages.error(
                    request,
                    "Invalid request quantity.",
                )
                return redirect(
                    "admin_order_details",
                    order_number=order_number,
                )

            # Validate request type.
            if return_request.request_type not in (
                "Return",
                "Exchange",
            ):
                messages.error(
                    request,
                    "Invalid return/exchange request type.",
                )
                return redirect(
                    "admin_order_details",
                    order_number=order_number,
                )

            # The original product must still exist.
            product_id = order_item.product_id

            if not product_id:
                messages.error(
                    request,
                    "The product associated with this request no longer exists.",
                )
                return redirect(
                    "admin_order_details",
                    order_number=order_number,
                )

            # Lock the product row.
            product = (
                ProductsModel.objects
                .select_for_update()
                .select_related("category")
                .filter(pk=product_id)
                .first()
            )

            if not product:
                messages.error(
                    request,
                    "Product not found.",
                )
                return redirect(
                    "admin_order_details",
                    order_number=order_number,
                )
            # Determine whether the product uses sizes.
            has_sizes = (
                product.category
                and product.category.has_sizes
            )

            old_size = None
            new_size_obj = None

            # ---------------------------------------------
            # VALIDATE ORIGINAL SIZE INVENTORY
            # ---------------------------------------------

            if has_sizes:

                old_size = (
                    ProductSize.objects
                    .select_for_update()
                    .filter(
                        product=product,
                        size=order_item.size,
                    )
                    .first()
                )

                if not old_size:
                    messages.error(
                        request,
                        f"Original size {order_item.size} was not found.",
                    )
                    return redirect(
                        "admin_order_details",
                        order_number=order_number,
                    )

            # ---------------------------------------------
            # VALIDATE EXCHANGE
            # ---------------------------------------------

            if return_request.request_type == "Exchange":

                if not has_sizes:
                    messages.error(
                        request,
                        "Size exchange is not available for this product.",
                    )
                    return redirect(
                        "admin_order_details",
                        order_number=order_number,
                    )

                new_size = return_request.new_size

                valid_sizes = set(
                    product.category.available_sizes.values_list(
                        "name",
                        flat=True,
                    )
                )

                if (
                    not new_size
                    or new_size == order_item.size
                    or new_size not in valid_sizes
                ):
                    messages.error(
                        request,
                        "A valid different exchange size is required.",
                    )
                    return redirect(
                        "admin_order_details",
                        order_number=order_number,
                    )

                new_size_obj = (
                    ProductSize.objects
                    .select_for_update()
                    .filter(
                        product=product,
                        size=new_size,
                        is_available=True,
                    )
                    .first()
                )

                if not new_size_obj:
                    messages.error(
                        request,
                        f"Size {new_size} was not found in inventory.",
                    )
                    return redirect(
                        "admin_order_details",
                        order_number=order_number,
                    )

                if new_size_obj.stock < quantity:
                    messages.error(
                        request,
                        (
                            f"Not enough stock for size {new_size}. "
                            f"Available: {new_size_obj.stock}; "
                            f"required: {quantity}."
                        ),
                    )
                    return redirect(
                        "admin_order_details",
                        order_number=order_number,
                    )

            # ---------------------------------------------
            # EXCHANGE PRICE SNAPSHOTS
            # ---------------------------------------------

            original_unit_price = None
            replacement_unit_price = None
            price_difference = None

            if return_request.request_type == "Exchange":

                original_unit_price = order_item.unit_price

                if (
                    product.discount_price is not None
                    and product.discount_price > 0
                ):
                    replacement_unit_price = product.discount_price
                else:
                    replacement_unit_price = product.price

                price_difference = (
                    replacement_unit_price - original_unit_price
                ) * quantity

            # ---------------------------------------------
            # RESTORE RETURNED PRODUCT STOCK
            # ---------------------------------------------

            if returned_item_condition == "sellable":

                if has_sizes:

                    old_size.stock += quantity
                    old_size.is_available = old_size.stock > 0

                    old_size.save(
                        update_fields=[
                            "stock",
                            "is_available",
                            "updated_at",
                        ]
                    )

                else:

                    product.stock += quantity

            # ---------------------------------------------
            # DEDUCT REPLACEMENT SIZE STOCK
            # ---------------------------------------------

            if new_size_obj is not None:

                new_size_obj.stock -= quantity
                new_size_obj.is_available = new_size_obj.stock > 0

                new_size_obj.save(
                    update_fields=[
                        "stock",
                        "is_available",
                        "updated_at",
                    ]
                )

            # ---------------------------------------------
            # RECALCULATE SIZE-BASED PRODUCT TOTAL STOCK
            # ---------------------------------------------

            if has_sizes:

                product.stock = (
                    ProductSize.objects
                    .filter(product=product)
                    .aggregate(total=Sum("stock"))["total"]
                    or 0
                )

            product.save(
                update_fields=[
                    "stock",
                    "status",
                    "updated_at",
                ]
            )
            # Save price snapshots only for exchanges.
            if return_request.request_type == "Exchange":
                return_request.original_unit_price = original_unit_price
                return_request.replacement_unit_price = (
                    replacement_unit_price
                )
                return_request.price_difference = price_difference

            # Mark completed after inventory and price updates.
            return_request.status = "Completed"

            update_fields = [
                "status",
                "updated_at",
            ]

            if return_request.request_type == "Exchange":
                update_fields.extend([
                    "original_unit_price",
                    "replacement_unit_price",
                    "price_difference",
                ])

            return_request.save(
                update_fields=update_fields
            )

    except Exception:
        import logging

        logging.getLogger(__name__).exception(
            "Return/Exchange completion failed. Request ID: %s",
            request_id,
        )

        messages.error(
            request,
            (
                "Unable to complete the request. "
                "Please check the inventory and try again."
            ),
        )

        return redirect(
            "admin_order_details",
            order_number=order_number,
        )

    if returned_item_condition == "not_sellable":
        condition_message = (
            " Returned item was not added back to stock."
        )
    else:
        condition_message = (
            " Returned item was added back to stock."
        )

    messages.success(
        request,
        (
            f"{return_request.request_type} completed successfully."
            f"{condition_message}"
        ),
    )

    return redirect(
        "admin_order_details",
        order_number=order_number,
    )



def inventory_page(request):

    search_query = request.GET.get("search", "").strip()
    status_filter = request.GET.get("status", "all").strip()
    category_filter = request.GET.get("category", "all").strip()

    products = (
        ProductsModel.objects
        .select_related("category")
        .prefetch_related(
            "sizes",
            "category__available_sizes"
        )
        .order_by("-updated_at")
    )

    inventory_products = []

    for product in products:

        # -----------------------------------------
        # DYNAMIC SIZE STOCK
        # -----------------------------------------

        product_sizes = []
        size_stock_map = {}

        if product.category and product.category.has_sizes:

            existing_stock = {
                item.size: item.stock
                for item in product.sizes.all()
            }

            for category_size in product.category.available_sizes.all():

                size_name = category_size.name
                stock_value = existing_stock.get(size_name, 0)

                product_sizes.append({
                    "id": category_size.id,
                    "name": size_name,
                    "stock": stock_value,
                })

                size_stock_map[size_name] = stock_value

            total_stock = sum(
                item["stock"] for item in product_sizes
            )

        else:
            total_stock = product.stock

        # -----------------------------------------
        # INVENTORY STATUS
        # -----------------------------------------

        if total_stock == 0:
            inventory_status = "out-of-stock"

        elif total_stock <= 5:
            inventory_status = "low-stock"

        else:
            inventory_status = "in-stock"

        inventory_products.append({

            "id": product.id,
            "name": product.name,
            "product_code": product.product_code,

            "image": (
                product.image.url
                if product.image
                else ""
            ),

            "category": (
                product.category.name
                if product.category
                else ""
            ),

            "has_sizes": (
                product.category.has_sizes
                if product.category
                else False
            ),

            "sizes": product_sizes,

            "general_stock": (
                product.stock
                if not (
                    product.category
                    and product.category.has_sizes
                )
                else 0
            ),

            # Temporary compatibility with old template
            "M": size_stock_map.get("M", 0),
            "L": size_stock_map.get("L", 0),
            "XL": size_stock_map.get("XL", 0),
            "XXL": size_stock_map.get("XXL", 0),

            "total": total_stock,
            "status": inventory_status,
            "updated_at": product.updated_at,
        })

    all_inventory_products = inventory_products

    # -----------------------------------------
    # SEARCH FILTER
    # -----------------------------------------

    if search_query:

        search_value = search_query.lower()

        inventory_products = [
            product
            for product in inventory_products
            if (
                search_value in (product["name"] or "").lower()
                or search_value in (
                    product["product_code"] or ""
                ).lower()
            )
        ]

    # -----------------------------------------
    # STOCK STATUS FILTER
    # -----------------------------------------

    if status_filter in [
        "in-stock",
        "low-stock",
        "out-of-stock"
    ]:

        inventory_products = [
            product
            for product in inventory_products
            if product["status"] == status_filter
        ]

    # -----------------------------------------
    # CATEGORY FILTER
    # -----------------------------------------

    if category_filter and category_filter != "all":

        inventory_products = [
            product
            for product in inventory_products
            if (
                product["category"] or ""
            ).lower() == category_filter.lower()
        ]

    # -----------------------------------------
    # PAGINATION
    # -----------------------------------------

    pagination = paginate_queryset(
        request,
        inventory_products,
        per_page=20
    )

    inventory_products = pagination["page_obj"].object_list

    # -----------------------------------------
    # INVENTORY CATEGORIES
    # -----------------------------------------

    categories = (
        Category.objects
        .filter(products__isnull=False)
        .distinct()
        .order_by("name")
    )

    # -----------------------------------------
    # SUMMARY
    # -----------------------------------------

    total_products = len(all_inventory_products)

    in_stock_count = sum(
        1
        for product in all_inventory_products
        if product["status"] == "in-stock"
    )

    low_stock_count = sum(
        1
        for product in all_inventory_products
        if product["status"] == "low-stock"
    )

    out_of_stock_count = sum(
        1
        for product in all_inventory_products
        if product["status"] == "out-of-stock"
    )

    context = {

        "page_title": "Inventory",

        "inventory_products": inventory_products,
        "page_obj": pagination["page_obj"],
        "query_string": pagination["query_string"],
        "page_numbers": pagination["page_numbers"],

        "search_query": search_query,
        "status_filter": status_filter,
        "category_filter": category_filter,

        "categories": categories,

        "total_products": total_products,
        "in_stock_count": in_stock_count,
        "low_stock_count": low_stock_count,
        "out_of_stock_count": out_of_stock_count,
    }

    return render(
        request,
        "admin_dashboard/inventory.html",
        context
    )

# =========================================================
# INVENTORY - UPDATE STOCK
# =========================================================


def update_inventory_stock(request):

    if request.method != "POST":
        return JsonResponse({
            "success": False,
            "message": "Invalid request method."
        }, status=405)

    product_id = request.POST.get("product_id")

    if not product_id:
        return JsonResponse({
            "success": False,
            "message": "Product ID is required."
        }, status=400)

    try:

        with transaction.atomic():

            product = (
                ProductsModel.objects
                .select_for_update()
                .select_related("category")
                .get(id=product_id)
            )

            # -----------------------------------------
            # SIZE-BASED PRODUCT
            # -----------------------------------------

            if product.category and product.category.has_sizes:

                category_sizes = list(
                    CategorySize.objects.filter(
                        category=product.category
                    ).order_by("id")
                )

                if not category_sizes:
                    return JsonResponse({
                        "success": False,
                        "message": "No sizes configured for this category."
                    }, status=400)

                existing_sizes = {
                    item.size: item
                    for item in ProductSize.objects.filter(
                        product=product
                    )
                }

                size_data = []
                total_stock = 0

                for category_size in category_sizes:

                    size_name = category_size.name

                    raw_value = request.POST.get(
                        f"stock_{category_size.id}"
                    )

                    if raw_value in (None, ""):
                        raw_value = "0"

                    try:
                        stock_value = int(raw_value)
                    except (ValueError, TypeError):
                        return JsonResponse({
                            "success": False,
                            "message": f"Invalid stock value for size {size_name}."
                        }, status=400)

                    if stock_value < 0:
                        return JsonResponse({
                            "success": False,
                            "message": f"Stock cannot be negative for size {size_name}."
                        }, status=400)

                    product_size = existing_sizes.get(size_name)

                    if product_size:

                        product_size.stock = stock_value
                        product_size.is_available = stock_value > 0

                        product_size.save(update_fields=[
                            "stock",
                            "is_available",
                            "updated_at"
                        ])

                    else:

                        ProductSize.objects.create(
                            product=product,
                            size=size_name,
                            stock=stock_value,
                            is_available=stock_value > 0
                        )

                    size_data.append({
                        "id": category_size.id,
                        "name": size_name,
                        "stock": stock_value,
                    })

                    total_stock += stock_value

                # Remove sizes no longer configured in category
                valid_size_names = {
                    item.name for item in category_sizes
                }

                ProductSize.objects.filter(
                    product=product
                ).exclude(
                    size__in=valid_size_names
                ).delete()

                product.stock = total_stock
                product.save(update_fields=[
                    "stock",
                    "status",
                    "updated_at"
                ])
                has_sizes = True
                general_stock = 0

            # -----------------------------------------
            # NO-SIZE PRODUCT
            # -----------------------------------------

            else:

                raw_value = request.POST.get("general_stock")

                if raw_value in (None, ""):
                    return JsonResponse({
                        "success": False,
                        "message": "General stock is required."
                    }, status=400)

                try:
                    total_stock = int(raw_value)
                except (ValueError, TypeError):
                    return JsonResponse({
                        "success": False,
                        "message": "Invalid general stock value."
                    }, status=400)

                if total_stock < 0:
                    return JsonResponse({
                        "success": False,
                        "message": "Stock cannot be negative."
                    }, status=400)

                product.stock = total_stock
                product.save(update_fields=[
                    "stock",
                    "status",
                    "updated_at"
                ])

                size_data = []
                has_sizes = False
                general_stock = total_stock

            # -----------------------------------------
            # STATUS
            # -----------------------------------------

            if total_stock == 0:
                inventory_status = "out-of-stock"

            elif total_stock <= 5:
                inventory_status = "low-stock"

            else:
                inventory_status = "in-stock"

    except ProductsModel.DoesNotExist:

        return JsonResponse({
            "success": False,
            "message": "Product not found."
        }, status=404)

    except Exception as error:

        print("Inventory update error:", error)

        return JsonResponse({
            "success": False,
            "message": "Unable to update inventory."
        }, status=500)

    # -----------------------------------------
    # RESPONSE
    # -----------------------------------------

    return JsonResponse({
        "success": True,
        "message": "Stock updated successfully.",

        "product_id": product.id,
        "product_name": product.name,

        "has_sizes": has_sizes,
        "sizes": size_data,
        "general_stock": general_stock,

        "total": total_stock,
        "status": inventory_status,

        "updated_at": product.updated_at.strftime("%d %b %Y"),
    })
# =========================================================
# COUPON MANAGEMENT
# =========================================================


def coupons_page(request):

    search_query = request.GET.get(
        "search",
        ""
    ).strip()

    status_filter = request.GET.get(
        "status",
        ""
    ).strip()

    discount_filter = request.GET.get(
        "discount_type",
        ""
    ).strip()


    # =====================================================
    # ALL COUPONS
    # =====================================================

    coupon_data = Coupon.objects.all()


    # =====================================================
    # SEARCH
    # =====================================================

    if search_query:

        coupon_data = coupon_data.filter(
            Q(code__icontains=search_query) |
            Q(description__icontains=search_query)
        )


    # =====================================================
    # STATUS FILTER
    # =====================================================

    now = timezone.now()

    if status_filter == "active":

        coupon_data = coupon_data.filter(
            is_active=True,
            start_date__lte=now,
            expiry_date__gte=now
        )

    elif status_filter == "inactive":

        coupon_data = coupon_data.filter(
            is_active=False
        )

    elif status_filter == "expired":

        coupon_data = coupon_data.filter(
            expiry_date__lt=now
        )

    elif status_filter == "scheduled":

        coupon_data = coupon_data.filter(
            start_date__gt=now
        )


    # =====================================================
    # DISCOUNT TYPE FILTER
    # =====================================================

    if discount_filter in [
        "percentage",
        "fixed"
    ]:

        coupon_data = coupon_data.filter(
            discount_type=discount_filter
        )

    filtered_coupon_count = coupon_data.count()

    pagination = paginate_queryset(
        request,
        coupon_data,
        per_page=20
    )

    coupon_data = pagination["page_obj"].object_list

    # =====================================================
    # STATISTICS
    # =====================================================

    total_coupons = Coupon.objects.count()

    active_coupons = Coupon.objects.filter(
        is_active=True,
        start_date__lte=now,
        expiry_date__gte=now
    ).count()

    expired_coupons = Coupon.objects.filter(
        expiry_date__lt=now
    ).count()

    used_coupons = Coupon.objects.filter(
        used_count__gt=0
    ).count()


    context = {

        "page_title": "Coupons",

        "coupons": coupon_data,

        "search_query": search_query,

        "status_filter": status_filter,

        "discount_filter": discount_filter,

        "filtered_coupon_count": filtered_coupon_count,

        "page_obj": pagination["page_obj"],
        "query_string": pagination["query_string"],
        "page_numbers": pagination["page_numbers"],

        "total_coupons": total_coupons,

        "active_coupons": active_coupons,

        "expired_coupons": expired_coupons,

        "used_coupons": used_coupons,
    }


    return render(
        request,
        "admin_dashboard/coupons.html",
        context
    )


# =========================================================
# CREATE COUPON
# =========================================================


@require_POST
def create_coupon(request):

    result = validate_coupon_data(
        request.POST
    )


    if not result["valid"]:

        messages.error(
            request,
            result["message"]
        )

        return redirect(
            "coupons_page"
        )


    Coupon.objects.create(
        **result["data"]
    )


    messages.success(
        request,
        "Coupon created successfully."
    )


    return redirect(
        "coupons_page"
    )


# =========================================================
# UPDATE COUPON
# =========================================================


@require_POST
def update_coupon(request, coupon_id):

    coupon = get_object_or_404(
        Coupon,
        id=coupon_id
    )


    result = validate_coupon_data(
        request.POST,
        coupon=coupon
    )


    if not result["valid"]:

        messages.error(
            request,
            result["message"]
        )

        return redirect(
            "coupons_page"
        )


    for field, value in result["data"].items():

        setattr(
            coupon,
            field,
            value
        )


    coupon.save()


    messages.success(
        request,
        "Coupon updated successfully."
    )


    return redirect(
        "coupons_page"
    )


# =========================================================
# TOGGLE ACTIVE / INACTIVE
# =========================================================


@require_POST
def toggle_coupon(request, coupon_id):

    coupon = get_object_or_404(
        Coupon,
        id=coupon_id
    )


    coupon.is_active = not coupon.is_active

    coupon.save(
        update_fields=[
            "is_active",
            "updated_at"
        ]
    )


    if coupon.is_active:

        messages.success(
            request,
            f"Coupon {coupon.code} activated."
        )

    else:

        messages.success(
            request,
            f"Coupon {coupon.code} deactivated."
        )


    return redirect(
        "coupons_page"
    )


# =========================================================
# DELETE COUPON
# =========================================================


@require_POST
def delete_coupon(request, coupon_id):

    coupon = get_object_or_404(
        Coupon,
        id=coupon_id
    )


    # -----------------------------------------------------
    # USED COUPON
    # -----------------------------------------------------

    if coupon.used_count > 0:

        messages.error(
            request,
            (
                f"Coupon {coupon.code} has already been used. "
                "Deactivate it instead of deleting it."
            )
        )

        return redirect(
            "coupons_page"
        )


    coupon_code = coupon.code

    coupon.delete()


    messages.success(
        request,
        f"Coupon {coupon_code} deleted successfully."
    )


    return redirect(
        "coupons_page"
    )

def reviews_page(request):

    return render(request, 'admin_dashboard/reviews.html', { "page_title": "Reviews" })    




def reports_page(request):

    return render(request, 'admin_dashboard/reports.html', { "page_title": "Reports" })




def settings_page(request):

    return render(request, 'admin_dashboard/settings.html', { "page_title": "Settings" })

@require_POST
def create_admin_invitation(request):

    email = request.POST.get("email", "").strip().lower()
    role = request.POST.get("role", "").strip()

    allowed_roles = {
        "Manager",
        "Support",
        "Warehouse",
    }

    # Validate email
    try:
        from django.core.validators import validate_email
        validate_email(email)
    except ValidationError:
        messages.error(request, "Please enter a valid email address.")
        return redirect("admin_users_page")

    # Validate role
    if role not in allowed_roles:
        messages.error(request, "Invalid admin role selected.")
        return redirect("admin_users_page")

    # Check existing pending invitation
    existing_invitation = AdminInvitation.objects.filter(
        email__iexact=email,
        accepted_at__isnull=True,
        revoked_at__isnull=True,
        expires_at__gt=timezone.now(),
    ).exists()

    if existing_invitation:
        messages.warning(
            request,
            "A pending invitation already exists for this email."
        )
        return redirect("admin_users_page")

    # Generate secure invitation token
    raw_token = secrets.token_urlsafe(32)
    token_hash = hashlib.sha256(
        raw_token.encode("utf-8")
    ).hexdigest()

    # Create invitation
    AdminInvitation.objects.create(
        email=email,
        role=role,
        token_hash=token_hash,
        invited_by=request.user,
        expires_at=timezone.now() + timedelta(hours=48),
    )

    messages.success(
        request,
        "Invitation created successfully."
    )

    return redirect("admin_users_page")

def admin_users_page(request):

    User = get_user_model()

    # Get all staff accounts
    users = (
        User.objects
        .filter(is_staff=True)
        .prefetch_related("groups")
        .order_by("-date_joined")
    )

    # Search
    search_query = request.GET.get("search", "").strip()

    if search_query:
        users = users.filter(
            Q(username__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(email__icontains=search_query) |
            Q(phone__icontains=search_query)
        )

    # Status filter
    status_filter = request.GET.get("status", "")

    if status_filter == "active":
        users = users.filter(is_active=True)

    elif status_filter == "inactive":
        users = users.filter(is_active=False)

    # Role filtering
    role_filter = request.GET.get("role", "")

    admin_list = []

    for user in users:

        if user.is_superuser:
            role = "Owner"

        elif user.groups.filter(name="Manager").exists():
            role = "Manager"

        elif user.groups.filter(name="Support").exists():
            role = "Support"

        elif user.groups.filter(name="Warehouse").exists():
            role = "Warehouse"

        else:
            role = "Unassigned"

        if role_filter and role.lower() != role_filter.lower():
            continue

        admin_list.append({
            "user": user,
            "role": role,
        })

    # Statistics across all staff accounts
    all_admins = (
        User.objects
        .filter(is_staff=True)
        .prefetch_related("groups")
    )

    total_admins = all_admins.count()
    active_admins = all_admins.filter(is_active=True).count()

    manager_count = 0
    support_count = 0

    for user in all_admins:

        if user.is_superuser:
            continue

        if user.groups.filter(name="Manager").exists():
            manager_count += 1

        elif user.groups.filter(name="Support").exists():
            support_count += 1

    # ==========================================
    # CUSTOMER SEARCH FOR STAFF PROMOTION
    # ==========================================

    customer_search = request.GET.get("customer_search", "").strip()

    customer_results = []

    if customer_search:

        customer_results = (
            User.objects
            .filter(
                is_staff=False,
                is_superuser=False
            )
            .filter(
                Q(username__icontains=customer_search) |
                Q(first_name__icontains=customer_search) |
                Q(last_name__icontains=customer_search) |
                Q(email__icontains=customer_search) |
                Q(phone__icontains=customer_search)
            )
            .order_by("-date_joined")[:10]
        )
    # Pagination
    paginator = Paginator(admin_list, 10)

    page_number = request.GET.get("page", 1)
    page_obj = paginator.get_page(page_number)

    context = {
        "page_title": "Admin Users",

        "admin_users": page_obj,
        "page_obj": page_obj,

        "total_admins": total_admins,
        "active_admins": active_admins,
        "manager_count": manager_count,
        "support_count": support_count,

        "customer_search": customer_search,
        "customer_results": customer_results,
        "search_query": search_query,
        "status_filter": status_filter,
        "role_filter": role_filter,
    }

    return render(
        request,
        "admin_dashboard/admin_users.html",
        context
    )

def hidden_sidebar_page(request):
    return render(request, 'admin_dashboard/master/hidden_sidebar.html')

@require_POST
def logout_page(request):
    logout(request)
    return redirect("home_page")

# =========================================================
# ABOUT PAGE MANAGEMENT
# =========================================================

def about_management(request):
    """
    Main About Page management screen.
    Content is managed from the custom admin dashboard.
    """

    about = AboutPage.objects.first()

    if not about:
        about = AboutPage.objects.create(
            is_published=True
        )

    values = about.values.all()
    quality_items = about.quality_items.all()
    journey_items = about.journey_items.all()

    context = {
        "about": about,
        'page_title': 'About',
        "values": values,
        "quality_items": quality_items,
        "journey_items": journey_items,
    }

    return render(
        request,
        "admin_dashboard/about_management.html",
        context,
    )


# =========================================================
# UPDATE MAIN ABOUT PAGE
# =========================================================

def update_about_page(request):

    if request.method != "POST":
        return redirect("about_management")

    about = get_object_or_404(
        AboutPage,
        id=request.POST.get("about_id")
    )
    # -----------------------------------------------------
    # IMAGE SECURITY VALIDATION
    # -----------------------------------------------------

    try:
        for image_file in (
            request.FILES.get("hero_image"),
            request.FILES.get("who_image"),
            request.FILES.get("aesthetic_image"),
            request.FILES.get("final_image"),
        ):
            if image_file:
                validate_product_image(image_file)

    except ValidationError as error:
        messages.error(request, error.messages[0])
        return redirect("about_management")
    # -----------------------------------------------------
    # HERO
    # -----------------------------------------------------

    about.hero_eyebrow = request.POST.get(
        "hero_eyebrow", ""
    )

    about.hero_title = request.POST.get(
        "hero_title", ""
    )

    about.hero_description = request.POST.get(
        "hero_description", ""
    )

    if request.FILES.get("hero_image"):
        about.hero_image = request.FILES["hero_image"]


    # -----------------------------------------------------
    # WHO WE ARE
    # -----------------------------------------------------

    about.who_title = request.POST.get(
        "who_title", ""
    )

    about.who_content = request.POST.get(
        "who_content", ""
    )

    if request.FILES.get("who_image"):
        about.who_image = request.FILES["who_image"]


    # -----------------------------------------------------
    # BRAND ORIGIN
    # -----------------------------------------------------

    about.origin_title = request.POST.get(
        "origin_title", ""
    )

    about.origin_content = request.POST.get(
        "origin_content", ""
    )


    # -----------------------------------------------------
    # VISION
    # -----------------------------------------------------

    about.vision_title = request.POST.get(
        "vision_title", ""
    )

    about.vision_statement = request.POST.get(
        "vision_statement", ""
    )

    about.vision_content = request.POST.get(
        "vision_content", ""
    )


    # -----------------------------------------------------
    # MODERN MAN
    # -----------------------------------------------------

    about.modern_title = request.POST.get(
        "modern_title", ""
    )

    about.modern_content = request.POST.get(
        "modern_content", ""
    )


    # -----------------------------------------------------
    # SAFALOOM AESTHETIC
    # -----------------------------------------------------

    about.aesthetic_title = request.POST.get(
        "aesthetic_title", ""
    )

    about.aesthetic_content = request.POST.get(
        "aesthetic_content", ""
    )

    if request.FILES.get("aesthetic_image"):
        about.aesthetic_image = request.FILES[
            "aesthetic_image"
        ]


    # -----------------------------------------------------
    # QUALITY
    # -----------------------------------------------------

    about.quality_title = request.POST.get(
        "quality_title", ""
    )

    about.quality_intro = request.POST.get(
        "quality_intro", ""
    )


    # -----------------------------------------------------
    # TRANSPARENCY
    # -----------------------------------------------------

    about.transparency_title = request.POST.get(
        "transparency_title", ""
    )

    about.transparency_content = request.POST.get(
        "transparency_content", ""
    )


    # -----------------------------------------------------
    # WHY SAFALOOM
    # -----------------------------------------------------

    about.why_title = request.POST.get(
        "why_title", ""
    )

    about.why_content = request.POST.get(
        "why_content", ""
    )


    # -----------------------------------------------------
    # SAFALOOM AT A GLANCE
    # -----------------------------------------------------

    about.profile_title = request.POST.get(
        "profile_title", ""
    )

    about.profile_category = request.POST.get(
        "profile_category", ""
    )

    about.profile_focus = request.POST.get(
        "profile_focus", ""
    )

    about.profile_style = request.POST.get(
        "profile_style", ""
    )

    about.profile_values = request.POST.get(
        "profile_values", ""
    )

    about.profile_products = request.POST.get(
        "profile_products", ""
    )


    # -----------------------------------------------------
    # FINAL BRAND STATEMENT
    # -----------------------------------------------------

    about.final_title = request.POST.get(
        "final_title", ""
    )

    about.final_content = request.POST.get(
        "final_content", ""
    )

    about.final_statement = request.POST.get(
        "final_statement", ""
    )

    about.cta_text = request.POST.get(
        "cta_text", ""
    )

    if request.FILES.get("final_image"):
        about.final_image = request.FILES[
            "final_image"
        ]


    # -----------------------------------------------------
    # PUBLISH STATUS
    # -----------------------------------------------------

    about.is_published = (
        request.POST.get("is_published") == "on"
    )


    about.save()

    messages.success(
        request,
        "About page updated successfully."
    )

    return redirect("about_management")


# =========================================================
# ADD BRAND VALUE
# =========================================================

def add_about_value(request):

    if request.method == "POST":

        about = get_object_or_404(
            AboutPage,
            id=request.POST.get("about_id")
        )

        AboutValue.objects.create(
            about_page=about,
            title=request.POST.get("title", ""),
            description=request.POST.get(
                "description", ""
            ),
            icon=request.POST.get("icon", ""),
            display_order=request.POST.get(
                "display_order", 0
            ) or 0,
            is_active=True,
        )

        messages.success(
            request,
            "Brand value added successfully."
        )

    return redirect("about_management")


# =========================================================
# DELETE BRAND VALUE
# =========================================================

def delete_about_value(request, value_id):

    if request.method == "POST":

        value = get_object_or_404(
            AboutValue,
            id=value_id
        )

        value.delete()

        messages.success(
            request,
            "Brand value deleted successfully."
        )

    return redirect("about_management")

# =========================================================
# UPDATE BRAND VALUE
# =========================================================

def update_about_value(request, value_id):

    if request.method == "POST":

        value = get_object_or_404(
            AboutValue,
            id=value_id
        )

        value.title = request.POST.get(
            "title",
            ""
        )

        value.description = request.POST.get(
            "description",
            ""
        )

        value.icon = request.POST.get(
            "icon",
            ""
        )

        value.display_order = request.POST.get(
            "display_order",
            0
        ) or 0

        value.is_active = (
            request.POST.get("is_active") == "on"
        )

        value.save()

        messages.success(
            request,
            "Brand value updated successfully."
        )

    return redirect("about_management")

# =========================================================
# ADD QUALITY COMMITMENT
# =========================================================

def add_about_quality(request):

    if request.method == "POST":

        about = get_object_or_404(
            AboutPage,
            id=request.POST.get("about_id")
        )

        AboutQuality.objects.create(
            about_page=about,
            title=request.POST.get("title", ""),
            description=request.POST.get(
                "description", ""
            ),
            icon=request.POST.get("icon", ""),
            display_order=request.POST.get(
                "display_order", 0
            ) or 0,
            is_active=True,
        )

        messages.success(
            request,
            "Quality commitment added successfully."
        )

    return redirect("about_management")


# =========================================================
# DELETE QUALITY COMMITMENT
# =========================================================

def delete_about_quality(request, quality_id):

    if request.method == "POST":

        quality = get_object_or_404(
            AboutQuality,
            id=quality_id
        )

        quality.delete()

        messages.success(
            request,
            "Quality commitment deleted successfully."
        )

    return redirect("about_management")

# =========================================================
# UPDATE QUALITY COMMITMENT
# =========================================================

def update_about_quality(request, quality_id):

    if request.method == "POST":

        quality = get_object_or_404(
            AboutQuality,
            id=quality_id
        )

        quality.title = request.POST.get(
            "title",
            ""
        )

        quality.description = request.POST.get(
            "description",
            ""
        )

        quality.icon = request.POST.get(
            "icon",
            ""
        )

        quality.display_order = request.POST.get(
            "display_order",
            0
        ) or 0

        quality.is_active = (
            request.POST.get("is_active") == "on"
        )

        quality.save()

        messages.success(
            request,
            "Quality commitment updated successfully."
        )

    return redirect("about_management")
# =========================================================
# ADD JOURNEY ITEM
# =========================================================

def add_about_journey(request):

    if request.method == "POST":
        image_file = request.FILES.get("image")

        if image_file:
            try:
                validate_product_image(image_file)
            except ValidationError as error:
                messages.error(request, error.messages[0])
                return redirect("about_management")

        about = get_object_or_404(
            AboutPage,
            id=request.POST.get("about_id")
        )

        journey = AboutJourney.objects.create(
            about_page=about,
            year=request.POST.get("year", ""),
            title=request.POST.get("title", ""),
            description=request.POST.get(
                "description", ""
            ),
            display_order=request.POST.get(
                "display_order", 0
            ) or 0,
            is_active=True,
        )

        if request.FILES.get("image"):
            journey.image = request.FILES["image"]
            journey.save()

        messages.success(
            request,
            "Journey item added successfully."
        )

    return redirect("about_management")


# =========================================================
# DELETE JOURNEY ITEM
# =========================================================

def delete_about_journey(request, journey_id):

    if request.method == "POST":

        journey = get_object_or_404(
            AboutJourney,
            id=journey_id
        )

        journey.delete()

        messages.success(
            request,
            "Journey item deleted successfully."
        )

    return redirect("about_management")

# =========================================================
# UPDATE JOURNEY ITEM
# =========================================================

def update_about_journey(request, journey_id):

    if request.method == "POST":

        journey = get_object_or_404(
            AboutJourney,
            id=journey_id
        )

        # -------------------------------------------------
        # BASIC INFORMATION
        # -------------------------------------------------

        journey.year = request.POST.get(
            "year",
            ""
        )

        journey.title = request.POST.get(
            "title",
            ""
        )

        journey.description = request.POST.get(
            "description",
            ""
        )

        # -------------------------------------------------
        # DISPLAY ORDER
        # -------------------------------------------------

        journey.display_order = request.POST.get(
            "display_order",
            0
        ) or 0

        # -------------------------------------------------
        # ACTIVE / INACTIVE
        # -------------------------------------------------

        journey.is_active = (
            request.POST.get("is_active") == "on"
        )

        # -------------------------------------------------
        # IMAGE
        # -------------------------------------------------

        image_file = request.FILES.get("image")

        if image_file:
            try:
                validate_product_image(image_file)
            except ValidationError as error:
                messages.error(request, error.messages[0])
                return redirect("about_management")

            journey.image = image_file

        # -------------------------------------------------
        # SAVE
        # -------------------------------------------------

        journey.save()

        messages.success(
            request,
            "Journey item updated successfully."
        )

    return redirect("about_management")



# --------------------------------------------------------------------------------------------------
# --------------------------------------------------------------------------------------------------
# Setting section
# --------------------------------------------------------------------------------------------------
# --------------------------------------------------------------------------------------------------
def home_management(request):
    """
    Home Page management screen.
    """

    home_page = HomePage.objects.first()

    if not home_page:
        home_page = HomePage.objects.create()

    hero_slides = home_page.hero_slides.all().order_by(
        "display_order",
        "-created_at"
    )

    context = {
        "page_title": "Home Page",
        "home_page": home_page,
        "hero_slides": hero_slides,
    }

    return render(
        request,
        "admin_dashboard/home_management.html",
        context
    )

def update_home_page(request):
    """
    Update homepage text, section visibility,
    and second hero image settings.
    """

    home_page = HomePage.objects.first()

    if not home_page:
        home_page = HomePage.objects.create()

    if request.method == "POST":
        # IMAGE SECURITY VALIDATION

        second_hero_image = request.FILES.get(
            "second_hero_image"
        )

        if second_hero_image:
            try:
                validate_product_image(second_hero_image)
            except ValidationError as error:
                messages.error(request, error.messages[0])
                return redirect("home_management")
        # ==========================================
        # HERO CONTENT
        # ==========================================

        home_page.hero_subtitle = request.POST.get(
            "hero_subtitle",
            ""
        ).strip()

        home_page.hero_title = request.POST.get(
            "hero_title",
            ""
        ).strip()

        home_page.hero_button_text = request.POST.get(
            "hero_button_text",
            ""
        ).strip()

        home_page.hero_button_link = request.POST.get(
            "hero_button_link",
            ""
        ).strip()

        # ==========================================
        # SECTION VISIBILITY
        # ==========================================

        home_page.hero_is_active = (
            request.POST.get("hero_is_active") == "on"
        )

        home_page.categories_is_active = (
            request.POST.get("categories_is_active") == "on"
        )

        home_page.featured_is_active = (
            request.POST.get("featured_is_active") == "on"
        )

        home_page.new_arrivals_is_active = (
            request.POST.get("new_arrivals_is_active") == "on"
        )

        # ==========================================
        # SECOND HERO VISIBILITY
        # ==========================================

        home_page.second_hero_is_active = (
            request.POST.get("second_hero_is_active") == "on"
        )

        # ==========================================
        # SECOND HERO IMAGE
        # ==========================================

        second_hero_image = request.FILES.get(
            "second_hero_image"
        )

        if second_hero_image:
            home_page.second_hero_image = second_hero_image

        # ==========================================
        # SAVE
        # ==========================================
        home_page.full_clean()
        home_page.save()

        messages.success(
            request,
            "Homepage settings updated successfully."
        )

    return redirect("home_management")

def update_home_visibility(request):
    """
    Update homepage section visibility settings only.
    """

    home_page = HomePage.objects.first()

    if not home_page:
        home_page = HomePage.objects.create()

    if request.method == "POST":

        home_page.hero_is_active = (
            request.POST.get("hero_is_active") == "on"
        )

        home_page.categories_is_active = (
            request.POST.get("categories_is_active") == "on"
        )
        
        home_page.all_products_is_active = request.POST.get("all_products_is_active") == "on"

        home_page.featured_is_active = (
            request.POST.get("featured_is_active") == "on"
        )

        home_page.new_arrivals_is_active = (
            request.POST.get("new_arrivals_is_active") == "on"
        )

        home_page.second_hero_is_active = (
            request.POST.get("second_hero_is_active") == "on"
        )

        home_page.save()

        messages.success(
            request,
            "Homepage section visibility updated successfully."
        )

    return redirect("home_management")


def update_second_hero(request):
    """
    Update second hero image only.
    """

    home_page = HomePage.objects.first()

    if not home_page:
        home_page = HomePage.objects.create()

    if request.method == "POST":

        second_hero_image = request.FILES.get(
            "second_hero_image"
        )

        if second_hero_image:
            try:
                validate_product_image(second_hero_image)
            except ValidationError as error:
                messages.error(request, error.messages[0])
                return redirect("home_management")

        if second_hero_image:
            home_page.second_hero_image = second_hero_image

        home_page.save()

        messages.success(
            request,
            "Second hero updated successfully."
        )

    return redirect("home_management")


def add_home_slide(request):
    """
    Add a new homepage hero slide.
    """

    home_page = HomePage.objects.first()

    if not home_page:
        home_page = HomePage.objects.create()

    if request.method == "POST":

        desktop_image = request.FILES.get("desktop_image")
        mobile_image = request.FILES.get("mobile_image")

        alt_text = request.POST.get(
            "alt_text",
            ""
        ).strip()

        display_order = request.POST.get(
            "display_order",
            "0"
        )

        try:
            display_order = int(display_order)
        except (TypeError, ValueError):
            display_order = 0

        # ==========================================
        # DESKTOP IMAGE REQUIRED
        # ==========================================

        if not desktop_image:
            messages.error(
                request,
                "Desktop hero image is required."
            )

            return redirect("home_management")

        # ==========================================
        # CREATE SLIDE
        # ==========================================

        try:
            for image_file in (desktop_image, mobile_image):
                if image_file:
                    validate_product_image(image_file)

            slide = HomeHeroSlide(
                home_page=home_page,
                desktop_image=desktop_image,
                mobile_image=mobile_image,
                alt_text=alt_text,
                display_order=display_order,
                is_active=True,
            )

            # Run model validation
            slide.full_clean()

            slide.save()

            messages.success(
                request,
                "Hero slide added successfully."
            )

        except ValidationError as error:

            messages.error(
                request,
                error.messages[0]
            )

    return redirect("home_management")

def update_home_slide(request, slide_id):
    """
    Update an existing homepage hero slide.
    """

    slide = get_object_or_404(
        HomeHeroSlide,
        id=slide_id
    )

    if request.method == "POST":

        desktop_image = request.FILES.get("desktop_image")
        mobile_image = request.FILES.get("mobile_image")

        # ==========================================
        # TEXT DATA
        # ==========================================

        slide.alt_text = request.POST.get(
            "alt_text",
            ""
        ).strip()

        # ==========================================
        # DISPLAY ORDER
        # ==========================================

        display_order = request.POST.get(
            "display_order",
            slide.display_order
        )

        try:
            slide.display_order = int(display_order)
        except (TypeError, ValueError):
            slide.display_order = 0

        # ==========================================
        # ACTIVE / INACTIVE
        # ==========================================

        slide.is_active = (
            request.POST.get("is_active") == "on"
        )

        # ==========================================
        # REPLACE DESKTOP IMAGE
        # ==========================================

        if desktop_image:
            slide.desktop_image = desktop_image

        # ==========================================
        # REPLACE MOBILE IMAGE
        # ==========================================

        if mobile_image:
            slide.mobile_image = mobile_image

        # ==========================================
        # VALIDATE
        # ==========================================

        try:

            slide.full_clean()

            slide.save()

            messages.success(
                request,
                "Hero slide updated successfully."
            )

        except ValidationError as error:

            messages.error(
                request,
                error.messages[0]
            )

    return redirect("home_management")

def delete_home_slide(request, slide_id):
    """
    Delete an existing homepage hero slide.
    """

    slide = get_object_or_404(
        HomeHeroSlide,
        id=slide_id
    )

    if request.method == "POST":

        slide.delete()

        messages.success(
            request,
            "Hero slide deleted successfully."
        )

    return redirect("home_management")


def delivery_settings_page(request):

    settings = OrderSettings.get_settings()

    if request.method == "POST":

        # Delivery days
        try:
            delivery_min_days = int(
                request.POST.get("delivery_min_days", "").strip()
            )
            delivery_max_days = int(
                request.POST.get("delivery_max_days", "").strip()
            )

        except (TypeError, ValueError):
            messages.error(request, "Please enter valid delivery days.")
            return redirect("delivery_settings_page")

        if delivery_min_days < 1:
            messages.error(request, "Minimum delivery days must be at least 1.")
            return redirect("delivery_settings_page")

        if delivery_max_days < delivery_min_days:
            messages.error(
                request,
                "Maximum delivery days cannot be less than minimum delivery days."
            )
            return redirect("delivery_settings_page")

        # Delivery charges
        try:
            inside_dhaka_charge = Decimal(
                request.POST.get("inside_dhaka_charge", "").strip()
            )
            outside_dhaka_charge = Decimal(
                request.POST.get("outside_dhaka_charge", "").strip()
            )

            if (
                not inside_dhaka_charge.is_finite()
                or not outside_dhaka_charge.is_finite()
                or inside_dhaka_charge < 0
                or outside_dhaka_charge < 0
            ):
                raise InvalidOperation

        except (InvalidOperation, TypeError, ValueError):
            messages.error(
                request,
                "Please enter valid non-negative delivery charges."
            )
            return redirect("delivery_settings_page")

        # Return & Exchange policy
        return_exchange_policy = request.POST.get(
            "return_exchange_policy", ""
        ).strip()

        # Save all settings
        settings.delivery_min_days = delivery_min_days
        settings.delivery_max_days = delivery_max_days
        settings.inside_dhaka_charge = inside_dhaka_charge
        settings.outside_dhaka_charge = outside_dhaka_charge
        settings.return_exchange_policy = return_exchange_policy

        settings.save()

        messages.success(
            request,
            "Delivery settings updated successfully."
        )

        return redirect("delivery_settings_page")

    context = {
        "settings": settings,
        "page_title": "Delivery Settings",
    }

    return render(
        request,
        "admin_dashboard/delivery_settings.html",
        context
    )


@require_POST
def promote_customer_to_staff(request, user_id):

    User = get_user_model()
    role = request.POST.get("role", "").strip()

    allowed_roles = {"Manager", "Support", "Warehouse"}

    if role not in allowed_roles:
        messages.error(request, "Invalid staff role.")
        return redirect("admin_users_page")

    customer = get_object_or_404(
        User,
        pk=user_id,
        is_staff=False,
        is_superuser=False
    )

    if customer.pk == request.user.pk:
        messages.error(request, "You cannot promote your own account.")
        return redirect("admin_users_page")

    with transaction.atomic():

        group, _ = Group.objects.get_or_create(name=role)

        customer.groups.add(group)
        customer.is_staff = True
        customer.save(update_fields=["is_staff"])

    messages.success(
        request,
        f"{customer.username} has been promoted to {role}."
    )

    return redirect("admin_users_page")

@require_POST
def change_staff_role(request, user_id):

    User = get_user_model()
    role = request.POST.get("role", "").strip()

    allowed_roles = {"Manager", "Support", "Warehouse"}

    if role not in allowed_roles:
        messages.error(request, "Invalid staff role.")
        return redirect("admin_users_page")

    staff_user = get_object_or_404(
        User,
        pk=user_id,
        is_staff=True,
        is_superuser=False
    )

    if staff_user.pk == request.user.pk:
        messages.error(request, "You cannot change your own role.")
        return redirect("admin_users_page")

    with transaction.atomic():

        group, _ = Group.objects.get_or_create(name=role)

        old_roles = Group.objects.filter(
            name__in=allowed_roles
        )

        staff_user.groups.remove(*old_roles)
        staff_user.groups.add(group)

    messages.success(
        request,
        f"{staff_user.username}'s role changed to {role}."
    )

    return redirect("admin_users_page")

@require_POST
def revoke_staff_access(request, user_id):

    User = get_user_model()

    staff_user = get_object_or_404(
        User,
        pk=user_id,
        is_staff=True,
        is_superuser=False
    )

    if staff_user.pk == request.user.pk:
        messages.error(request, "You cannot revoke your own access.")
        return redirect("admin_users_page")

    allowed_roles = {"Manager", "Support", "Warehouse"}

    with transaction.atomic():

        old_roles = Group.objects.filter(
            name__in=allowed_roles
        )

        staff_user.groups.remove(*old_roles)

        staff_user.is_staff = False
        staff_user.save(update_fields=["is_staff"])

    messages.success(
        request,
        f"{staff_user.username}'s staff access has been revoked."
    )

    return redirect("admin_users_page")
