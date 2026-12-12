from decimal import Decimal

from django.conf import settings
from django.db import models


class Cart(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="carts")
    session_key = models.CharField(max_length=40, null=True, blank=True, db_index=True)
    coupon = models.ForeignKey("promotions.Coupon", on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Cart {self.pk} ({self.user or self.session_key})"

    @property
    def items_list(self):
        return list(self.items.select_related("product", "product_size").order_by("created_at"))

    @property
    def subtotal(self):
        return sum((i.line_total for i in self.items_list), Decimal("0"))

    def coupon_discount(self):
        if not self.coupon:
            return Decimal("0")
        # Re-validate server-side against current subtotal & owner
        ok, _, discount = self.coupon.validate(self.subtotal, user=self.user, email=(self.user.email if self.user else ""))
        return discount if ok else Decimal("0")

    @property
    def total_quantity(self):
        return sum(i.quantity for i in self.items_list)


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name="items")
    product = models.ForeignKey("catalog.Product", on_delete=models.CASCADE)
    product_size = models.ForeignKey("catalog.ProductSize", on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["cart", "product_size"], name="uniq_cart_size")]

    @property
    def unit_price(self):
        return self.product_size.unit_price

    @property
    def line_total(self):
        return self.unit_price * self.quantity
