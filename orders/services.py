"""Server-side order creation: transactions, row locking, stock + coupon validation."""
from decimal import Decimal

from django.db import transaction

from inventory.models import StockMovement
from promotions.models import CouponRedemption
from store_settings.models import DeliveryZone, SiteSettings

from .models import Order, OrderItem, OrderStatusHistory


class OrderError(Exception):
    pass


def _delivery_charge(district, subtotal_after_discount):
    settings_obj = SiteSettings.load()
    if settings_obj.free_shipping_threshold and subtotal_after_discount >= settings_obj.free_shipping_threshold:
        return Decimal("0"), None
    zone = DeliveryZone.charge_for(district)
    return (zone.charge if zone else Decimal("0")), zone


@transaction.atomic
def create_order(*, user, customer_name, customer_phone, customer_email, district,
                 delivery_area, delivery_address, notes, payment_method,
                 cart_items, coupon=None, idempotency_key=""):
    """
    cart_items: list of (product_size, quantity) — prices/stock re-read & locked here.
    Raises OrderError with user-safe message.
    """
    if idempotency_key:
        existing = Order.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing, False

    locked = []
    subtotal = Decimal("0")
    for size, qty in cart_items:
        if qty < 1:
            raise OrderError("Invalid quantity.")
        from catalog.models import ProductSize
        locked_size = ProductSize.objects.select_for_update().select_related("product").get(pk=size.pk)
        if not locked_size.is_active or not locked_size.product.is_active:
            raise OrderError(f"{locked_size.product.name} ({locked_size.size}) is unavailable.")
        if qty > locked_size.stock:
            raise OrderError(f"Only {locked_size.stock} left for {locked_size.product.name} ({locked_size.size}).")
        locked.append((locked_size, qty))
        subtotal += locked_size.unit_price * qty

    discount = Decimal("0")
    if coupon:
        ok, msg, discount = coupon.validate(subtotal, user=user, email=customer_email)
        if not ok:
            raise OrderError(msg)

    delivery_charge, zone = _delivery_charge(district, subtotal - discount)
    grand_total = subtotal - discount + delivery_charge

    order = Order.objects.create(
        user=user if (user and user.is_authenticated) else None,
        customer_name=customer_name, customer_phone=customer_phone, customer_email=customer_email or "",
        district=district, delivery_area=delivery_area, delivery_address=delivery_address,
        delivery_zone=zone, notes=notes or "",
        subtotal=subtotal, discount=discount, delivery_charge=delivery_charge, grand_total=grand_total,
        coupon=coupon if discount > 0 else None, coupon_code=coupon.code if (coupon and discount > 0) else "",
        payment_method=payment_method, idempotency_key=idempotency_key or None,
    )
    for size, qty in locked:
        unit = size.unit_price
        OrderItem.objects.create(
            order=order, product=size.product, product_size=size,
            product_name=size.product.name, size_label=size.size,
            unit_price=unit, quantity=qty, line_total=unit * qty,
        )
        size.stock -= qty
        size.save(update_fields=["stock"])
        StockMovement.objects.create(
            product_size=size, product_name=size.product.name, size_label=size.size,
            reason=StockMovement.Reason.ORDER, quantity_delta=-qty, stock_after=size.stock,
            reference=order.order_number, created_by=user if (user and user.is_authenticated) else None,
        )
    if coupon and discount > 0:
        CouponRedemption.objects.create(
            coupon=coupon, user=user if (user and user.is_authenticated) else None,
            email=customer_email or "", order=order, discount_amount=discount,
        )
    OrderStatusHistory.objects.create(order=order, status=Order.Status.PENDING, note="Order placed.")
    return order, True
