"""Server-side order creation: transactions, row locking, stock + coupon validation.

Locking order (to avoid deadlocks under concurrency):
  1. Coupon row (if any) — serializes usage-limit / per-customer checks.
  2. ProductSize rows in PK order.
All inside a single transaction; any failure rolls back stock and order.
"""
from decimal import Decimal

from django.db import IntegrityError, transaction

from inventory.models import StockMovement
from promotions.models import Coupon as CouponModel
from promotions.models import CouponRedemption
from store_settings.delivery import resolve_delivery_charge
from store_settings.models import DeliveryZone, SiteSettings

from .models import Order, OrderItem, OrderStatusHistory


class OrderError(Exception):
    pass


def _delivery_charge(district, subtotal_after_discount, *, district_ref=None, upazila=None, locality=None):
    settings_obj = SiteSettings.load()
    if settings_obj.free_shipping_threshold and subtotal_after_discount >= settings_obj.free_shipping_threshold:
        return Decimal("0"), None, "free_shipping_threshold"
    charge, snapshot, _days, zone = resolve_delivery_charge(
        district_name=district, district=district_ref, upazila=upazila, locality=locality)
    return charge, zone, snapshot


@transaction.atomic
def create_order(*, user, customer_name, customer_phone, customer_email, district,
                 delivery_area, delivery_address, notes, payment_method,
                 cart_items, coupon=None, idempotency_key="",
                 division=None, district_ref=None, upazila=None, dhaka_locality=None):
    """
    cart_items: list of (product_size, quantity) — prices/stock re-read & locked here.
    Raises OrderError with user-safe message. Duplicate idempotency_key returns
    the original order (created=False) instead of creating a second one, even
    under concurrent duplicate submissions.
    """
    if idempotency_key:
        existing = Order.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing, False

    # 1) Lock + re-validate the coupon row so usage limits cannot be raced.
    locked_coupon = None
    if coupon:
        locked_coupon = CouponModel.objects.select_for_update().filter(pk=coupon.pk).first()
        if locked_coupon is None:
            raise OrderError("Coupon not found.")
        coupon = locked_coupon

    # 2) Lock sizes in a deterministic (PK) order to prevent deadlocks.
    from catalog.models import ProductSize
    ordered = sorted(cart_items, key=lambda sq: sq[0].pk)
    # Aggregate duplicate sizes defensively (same size twice in one order).
    qty_by_size = {}
    for size, qty in ordered:
        if qty < 1:
            raise OrderError("Invalid quantity.")
        qty_by_size[size.pk] = qty_by_size.get(size.pk, 0) + qty

    locked = []
    subtotal = Decimal("0")
    for size_pk in sorted(qty_by_size):
        qty = qty_by_size[size_pk]
        locked_size = ProductSize.objects.select_for_update().select_related("product").get(pk=size_pk)
        if not locked_size.is_active or not locked_size.product.is_active:
            raise OrderError(f"{locked_size.product.name} ({locked_size.size}) is unavailable.")
        if qty > locked_size.stock:
            raise OrderError(f"Only {locked_size.stock} left for {locked_size.product.name} ({locked_size.size}).")
        locked.append((locked_size, qty))
        subtotal += locked_size.unit_price * qty

    # 3) Coupon discount computed from locked, re-validated state.
    discount = Decimal("0")
    if coupon:
        ok, msg, discount = coupon.validate(subtotal, user=user, email=customer_email)
        if not ok:
            raise OrderError(msg)

    delivery_charge, zone, rule_snapshot = _delivery_charge(
        district, subtotal - discount, district_ref=district_ref, upazila=upazila, locality=dhaka_locality)
    grand_total = subtotal - discount + delivery_charge

    # 4) Create the order inside a savepoint: a concurrent duplicate submit
    #    losing the idempotency unique-constraint race returns the winner's
    #    order instead of erroring or double-decrementing stock.
    try:
        with transaction.atomic():
            order = Order.objects.create(
                user=user if (user and user.is_authenticated) else None,
                customer_name=customer_name, customer_phone=customer_phone, customer_email=customer_email or "",
                district=district, delivery_area=delivery_area, delivery_address=delivery_address,
                delivery_zone=zone, division=division, district_ref=district_ref,
                upazila=upazila, dhaka_locality=dhaka_locality, delivery_rule_snapshot=rule_snapshot,
                notes=notes or "",
                subtotal=subtotal, discount=discount, delivery_charge=delivery_charge, grand_total=grand_total,
                coupon=coupon if discount > 0 else None, coupon_code=coupon.code if (coupon and discount > 0) else "",
                payment_method=payment_method, idempotency_key=idempotency_key or None,
            )
    except IntegrityError:
        if idempotency_key:
            existing = Order.objects.filter(idempotency_key=idempotency_key).first()
            if existing:
                return existing, False
        raise OrderError("Could not place your order. Please retry.")

    # 5) Items, stock decrement (rows already locked), movements, redemption.
    for size, qty in locked:
        unit = size.unit_price
        OrderItem.objects.create(
            order=order, product=size.product, product_size=size,
            product_name=size.product.name, size_label=size.label[:200],
            unit_price=unit, unit_cost=size.product.cost_price, quantity=qty, line_total=unit * qty,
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
