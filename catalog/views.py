from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.db.models import Avg, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from core.safe_redirect import safe_referer
from reviews.models import Review

from .models import Brand, Category, Product, ProductSize, SizeGuideRow

RECENT_KEY = "recently_viewed"
COMPARE_KEY = "compare_ids"
COMPARE_MAX = 4


def _session_ids(request, key):
    ids = request.session.get(key, [])
    return [int(x) for x in ids if str(x).isdigit()]


def _decimal_param(raw):
    try:
        return Decimal(raw) if raw not in (None, "") else None
    except (InvalidOperation, ValueError):
        return None


def product_list(request):
    category_slug = request.GET.get("category", "").strip()
    brand_slug = request.GET.get("brand", "").strip()
    q = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "newest")
    min_price = _decimal_param(request.GET.get("min_price", ""))
    max_price = _decimal_param(request.GET.get("max_price", ""))
    size_filter = request.GET.get("size", "").strip()
    color_filter = request.GET.get("color", "").strip()
    availability = request.GET.get("availability", "").strip()

    qs = Product.objects.filter(is_active=True).select_related("category", "brand").prefetch_related("images", "sizes")
    active_category = Category.objects.filter(slug=category_slug, is_active=True).first() if category_slug else None
    if active_category:
        ids = [active_category.pk] + active_category.descendant_ids()
        qs = qs.filter(category_id__in=ids)
    active_brand = Brand.objects.filter(slug=brand_slug, is_active=True).first() if brand_slug else None
    if brand_slug:
        qs = qs.filter(brand__slug=brand_slug)
    if q:
        qs = qs.filter(
            Q(name__icontains=q) | Q(short_description__icontains=q) | Q(description__icontains=q)
            | Q(sku__icontains=q) | Q(tags__icontains=q) | Q(brand__name__icontains=q) | Q(category__name__icontains=q)
        )
    if min_price is not None:
        qs = qs.filter(price__gte=min_price)
    if max_price is not None:
        qs = qs.filter(price__lte=max_price)
    if size_filter:
        qs = qs.filter(sizes__is_active=True, sizes__size__iexact=size_filter)
    if color_filter:
        qs = qs.filter(sizes__is_active=True, sizes__color__iexact=color_filter)
    if availability == "in_stock":
        qs = qs.annotate(_variant_stock=Sum("sizes__stock", filter=Q(sizes__is_active=True))).filter(_variant_stock__gt=0)
    qs = qs.distinct()
    if sort == "price_low":
        qs = qs.order_by("price")
    elif sort == "price_high":
        qs = qs.order_by("-price")
    elif sort == "popular":
        qs = qs.annotate(avg_rating=Avg("reviews__rating")).order_by("-avg_rating", "-created_at")
    elif sort == "best_seller":
        # Real sold quantity from non-cancelled orders (no fake counters).
        qs = qs.annotate(
            sold_qty=Sum(
                "orderitem__quantity",
                filter=~Q(orderitem__order__status="cancelled"),
            )
        ).order_by("-sold_qty", "-created_at")
    else:
        sort = "newest"
        qs = qs.order_by("-is_new_arrival", "-created_at")
    paginator = Paginator(qs, 12)
    page = paginator.get_page(request.GET.get("page"))
    categories = Category.objects.filter(is_active=True).select_related("parent")
    brands = Brand.objects.filter(is_active=True)
    sizes = (
        ProductSize.objects.filter(is_active=True, product__is_active=True)
        .exclude(size="").values_list("size", flat=True).distinct().order_by("size")
    )
    colors = (
        ProductSize.objects.filter(is_active=True, product__is_active=True)
        .exclude(color="").values_list("color", flat=True).distinct().order_by("color")
    )
    params = request.GET.copy()
    params.pop("page", None)
    query_string = params.urlencode()
    return render(request, "catalog/list.html", {
        "page_obj": page, "products": page.object_list, "categories": categories,
        "brands": brands, "sizes": sizes, "colors": colors,
        "active_category": active_category, "active_brand": active_brand,
        "q": q, "sort": sort,
        "min_price": str(min_price) if min_price is not None else "",
        "max_price": str(max_price) if max_price is not None else "",
        "size_filter": size_filter, "color_filter": color_filter,
        "availability": availability,
        "query_string": query_string,
        "compare_ids": _session_ids(request, COMPARE_KEY),
        "title": active_category.name if active_category else (active_brand.name if active_brand else "Shop All"),
    })


def product_detail(request, slug):
    product = get_object_or_404(
        Product.objects.select_related("category", "brand").prefetch_related("images", "sizes", "reviews__user"),
        slug=slug, is_active=True,
    )
    # Recently viewed (session, most-recent first, capped).
    recent = [pk for pk in _session_ids(request, RECENT_KEY) if pk != product.pk]
    recent.insert(0, product.pk)
    request.session[RECENT_KEY] = recent[:8]
    request.session.modified = True
    verified = False
    if request.method == "POST" and request.user.is_authenticated:
        try:
            rating = int(request.POST.get("rating", 0) or 0)
        except (TypeError, ValueError):
            rating = 0
        body = (request.POST.get("body") or "").strip()
        if not (1 <= rating <= 5) or not body:
            messages.error(request, "Please choose a star rating and write a review.")
        elif Review.objects.filter(product=product, user=request.user).exists():
            messages.error(request, "You have already reviewed this product.")
        else:
            from orders.models import Order
            verified = Order.objects.filter(user=request.user, items__product=product).exclude(status=Order.Status.CANCELLED).exists()
            try:
                Review.objects.create(product=product, user=request.user, rating=rating,
                                      title=(request.POST.get("title") or "")[:160], body=body,
                                      is_verified_purchase=verified, is_approved=False)
            except IntegrityError:
                messages.error(request, "You have already reviewed this product.")
                return redirect(product.get_absolute_url())
            messages.success(request, "Thanks! Your review was submitted and is awaiting moderation.")
        return redirect(product.get_absolute_url())
    related = Product.objects.filter(category=product.category, is_active=True).exclude(pk=product.pk).prefetch_related("images", "sizes")[:4]
    reviews = product.reviews.filter(is_approved=True).select_related("user")
    in_wishlist = False
    if request.user.is_authenticated:
        in_wishlist = request.user.wishlist_items.filter(product=product).exists()
    else:
        in_wishlist = str(product.pk) in [str(x) for x in request.session.get("wishlist", [])]
    recent_products = list(
        Product.objects.filter(pk__in=recent[:8], is_active=True).select_related("category", "brand").prefetch_related("images", "sizes")
    )
    recent_products.sort(key=lambda p: recent.index(p.pk) if p.pk in recent else 99)
    recent_products = [p for p in recent_products if p.pk != product.pk][:4]
    return render(request, "catalog/detail.html", {
        "product": product, "related": related, "reviews": reviews,
        "size_guide": SizeGuideRow.objects.all(), "in_wishlist": in_wishlist,
        "compare_ids": _session_ids(request, COMPARE_KEY),
        "recently_viewed": recent_products,
        "avg_rating": reviews.aggregate(a=Avg("rating"))["a"],
    })


@require_GET
def quick_view(request, pk):
    product = get_object_or_404(Product.objects.select_related("category", "brand").prefetch_related("images", "sizes"), pk=pk, is_active=True)
    from django.template.loader import render_to_string
    html = render_to_string("catalog/_quick_view.html", {"product": product}, request=request)
    return JsonResponse({"html": html, "name": product.name, "url": product.get_absolute_url()})


@require_GET
def search_suggest(request):
    q = request.GET.get("q", "").strip()
    if len(q) < 2:
        return JsonResponse({"suggestions": []})
    rows = (
        Product.objects.filter(is_active=True)
        .filter(Q(name__icontains=q) | Q(tags__icontains=q) | Q(sku__icontains=q) | Q(brand__name__icontains=q))
        .select_related("brand").order_by("name")[:6]
    )
    return JsonResponse({"suggestions": [
        {"name": p.name, "url": p.get_absolute_url(), "price": str(p.price),
         "brand": p.brand.name if p.brand else ""}
        for p in rows
    ]})


@require_POST
def compare_toggle(request):
    pk_raw = request.POST.get("product_id", "")
    if not str(pk_raw).isdigit():
        messages.error(request, "Invalid product.")
        return redirect("catalog:list")
    pk = int(pk_raw)
    product = get_object_or_404(Product, pk=pk, is_active=True)
    ids = _session_ids(request, COMPARE_KEY)
    if pk in ids:
        ids.remove(pk)
        messages.success(request, f"{product.name} removed from comparison.")
    elif len(ids) >= COMPARE_MAX:
        messages.error(request, f"You can compare up to {COMPARE_MAX} products.")
        return redirect(safe_referer(request, product.get_absolute_url()))
    else:
        ids.append(pk)
        messages.success(request, f"{product.name} added to comparison.")
    request.session[COMPARE_KEY] = ids
    request.session.modified = True
    return redirect(safe_referer(request, "catalog:compare"))


@require_POST
def compare_clear(request):
    request.session[COMPARE_KEY] = []
    request.session.modified = True
    messages.success(request, "Comparison cleared.")
    return redirect("catalog:compare")


def compare(request):
    ids = _session_ids(request, COMPARE_KEY)
    products_by_id = {
        p.pk: p for p in Product.objects.filter(pk__in=ids, is_active=True)
        .select_related("category", "brand").prefetch_related("images", "sizes")
    }
    products = [products_by_id[pk] for pk in ids if pk in products_by_id]
    return render(request, "catalog/compare.html", {
        "compare_products": products, "compare_ids": ids,
    })


@require_POST
@login_required
def submit_review(request, slug):
    return redirect("catalog:detail", slug=slug)
