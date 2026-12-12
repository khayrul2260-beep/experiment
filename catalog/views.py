from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Avg, Q
from django.db import IntegrityError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from reviews.models import Review

from .models import Category, Product, SizeGuideRow


def product_list(request):
    category_slug = request.GET.get("category", "")
    q = request.GET.get("q", "").strip()
    sort = request.GET.get("sort", "newest")
    qs = Product.objects.filter(is_active=True).select_related("category").prefetch_related("images", "sizes")
    if category_slug:
        qs = qs.filter(category__slug=category_slug)
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(short_description__icontains=q) | Q(description__icontains=q) | Q(sku__icontains=q))
    if sort == "price_low":
        qs = qs.order_by("price")
    elif sort == "price_high":
        qs = qs.order_by("-price")
    elif sort == "popular":
        qs = qs.annotate(avg_rating=Avg("reviews__rating")).order_by("-avg_rating", "-created_at")
    else:
        qs = qs.order_by("-is_new_arrival", "-created_at")
    paginator = Paginator(qs, 12)
    page = paginator.get_page(request.GET.get("page"))
    categories = Category.objects.filter(is_active=True)
    active_category = Category.objects.filter(slug=category_slug).first() if category_slug else None
    return render(request, "catalog/list.html", {
        "page_obj": page, "products": page.object_list, "categories": categories,
        "active_category": active_category, "q": q, "sort": sort,
        "title": active_category.name if active_category else "Shop All",
    })


def product_detail(request, slug):
    product = get_object_or_404(Product.objects.select_related("category").prefetch_related("images", "sizes", "reviews__user"), slug=slug, is_active=True)
    verified = False
    if request.method == "POST" and request.user.is_authenticated:
        rating = int(request.POST.get("rating", 0) or 0)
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
    return render(request, "catalog/detail.html", {
        "product": product, "related": related, "reviews": reviews,
        "size_guide": SizeGuideRow.objects.all(), "in_wishlist": in_wishlist,
        "avg_rating": reviews.aggregate(a=Avg("rating"))["a"],
    })


@require_GET
def quick_view(request, pk):
    product = get_object_or_404(Product.objects.prefetch_related("images", "sizes"), pk=pk, is_active=True)
    viewer = render(request, "catalog/_quick_view.html", {"product": product})
    html = viewer.content.decode() if hasattr(viewer, "content") else ""
    # render() returns HttpResponse with template rendered for this request
    from django.template.loader import render_to_string
    html = render_to_string("catalog/_quick_view.html", {"product": product}, request=request)
    return JsonResponse({"html": html, "name": product.name, "url": product.get_absolute_url()})


@require_POST
@login_required
def submit_review(request, slug):
    return redirect("catalog:detail", slug=slug)
