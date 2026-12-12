from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from catalog.models import Product, ProductSize
from promotions.models import Coupon

from core.safe_redirect import safe_referer

from .services import get_cart


def _parse_size_product(request):
    size_id = request.POST.get("size_id") or request.POST.get("product_size")
    qty = request.POST.get("quantity", "1")
    qty = int(qty)  # ValueError propagates: invalid quantity is rejected by caller
    size = get_object_or_404(ProductSize.objects.select_related("product"), pk=size_id, is_active=True, product__is_active=True)
    return size, qty


def cart_page(request):
    cart = get_cart(request)
    return render(request, "cart/cart.html", {"cart": cart, "items": cart.items_list})


@require_POST
def add_item(request):
    try:
        size, qty = _parse_size_product(request)
    except Exception:
        messages.error(request, "Please select a valid size and quantity.")
        return redirect(safe_referer(request, "catalog:list"))
    if qty < 1 or qty > size.stock:
        messages.error(request, f"Only {size.stock} available for size {size.size}.")
        return redirect(size.product.get_absolute_url())
    cart = get_cart(request)
    item, created = cart.items.get_or_create(product_size=size, defaults={"product": size.product, "quantity": qty})
    if not created:
        new_qty = item.quantity + qty
        if new_qty > size.stock:
            messages.error(request, f"Only {size.stock} available for size {size.size}.")
            return redirect(size.product.get_absolute_url())
        item.quantity = new_qty
        item.save(update_fields=["quantity"])
    messages.success(request, f"Added {size.product.name} ({size.size}) to cart.")
    if request.POST.get("next") == "buy_now" or request.path.endswith("buy-now/"):
        request.session["buy_now"] = {"size_id": size.pk, "quantity": qty}
        return redirect("orders:checkout")
    request.session.pop("buy_now", None)
    return redirect("cart:page")


@require_POST
def buy_now(request):
    return add_item(request)


@require_POST
def update_item(request, pk):
    cart = get_cart(request)
    item = get_object_or_404(cart.items, pk=pk)
    try:
        qty = int(request.POST.get("quantity", "1"))
    except ValueError:
        qty = 1
    if qty <= 0:
        item.delete()
        messages.success(request, "Item removed from cart.")
    elif qty > item.product_size.stock:
        messages.error(request, f"Only {item.product_size.stock} available.")
    else:
        item.quantity = qty
        item.save(update_fields=["quantity"])
    return redirect("cart:page")


@require_POST
def remove_item(request, pk):
    cart = get_cart(request)
    get_object_or_404(cart.items, pk=pk).delete()
    messages.success(request, "Removed from cart.")
    return redirect("cart:page")


@require_POST
def apply_coupon(request):
    code = (request.POST.get("code") or request.POST.get("coupon_code") or "").strip().upper()
    cart = get_cart(request)
    if not code:
        return redirect("cart:page")
    coupon = Coupon.objects.filter(code__iexact=code).first()
    if not coupon:
        messages.error(request, "Coupon not found.")
        return redirect("cart:page")
    email = request.user.email if request.user.is_authenticated else ""
    ok, msg, _ = coupon.validate(cart.subtotal, user=request.user if request.user.is_authenticated else None, email=email)
    if not ok:
        messages.error(request, msg)
        return redirect("cart:page")
    cart.coupon = coupon
    cart.save(update_fields=["coupon"])
    messages.success(request, f"Coupon {code} applied.")
    return redirect("cart:page")


@require_POST
def remove_coupon(request):
    cart = get_cart(request)
    cart.coupon = None
    cart.save(update_fields=["coupon"])
    return redirect("cart:page")
