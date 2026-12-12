from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from cart.models import Cart
from catalog.models import Category, Product, ProductSize
from promotions.models import Coupon

User = get_user_model()


class CartTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"))
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)
        cls.user = User.objects.create_user(username="c", email="c@example.com", password="TestPass123!")
        Coupon.objects.create(code="CART10", coupon_type=Coupon.Type.PERCENT, value=Decimal(10))

    def setUp(self):
        cache.clear()

    def _add(self, qty=1):
        return self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": qty})

    def test_update_quantity_and_remove(self):
        self._add(1)
        cart = _cart_for(self.client)
        item = cart.items.get()
        r = self.client.post(reverse("cart:update", args=[item.pk]), {"quantity": 3})
        self.assertRedirects(r, reverse("cart:page"))
        item.refresh_from_db()
        self.assertEqual(item.quantity, 3)
        # Update beyond stock is rejected server-side.
        self.client.post(reverse("cart:update", args=[item.pk]), {"quantity": 99})
        item.refresh_from_db()
        self.assertEqual(item.quantity, 3)
        self.client.post(reverse("cart:remove", args=[item.pk]))
        self.assertEqual(cart.items.count(), 0)

    def test_update_to_zero_removes_item(self):
        self._add(1)
        cart = _cart_for(self.client)
        item = cart.items.get()
        self.client.post(reverse("cart:update", args=[item.pk]), {"quantity": 0})
        self.assertEqual(cart.items.count(), 0)

    def test_coupon_apply_valid_and_invalid(self):
        self._add(1)
        r = self.client.post(reverse("cart:apply_coupon"), {"code": "cart10"})
        self.assertRedirects(r, reverse("cart:page"))
        cart = _cart_for(self.client)
        self.assertEqual(cart.coupon.code, "CART10")
        self.assertEqual(cart.coupon_discount(), Decimal("100"))
        self.client.post(reverse("cart:remove_coupon"))
        cart.refresh_from_db()
        self.assertIsNone(cart.coupon)
        r = self.client.post(reverse("cart:apply_coupon"), {"code": "NOPE"})
        cart.refresh_from_db()
        self.assertIsNone(cart.coupon)

    def test_other_session_cart_is_empty(self):
        self._add(2)
        # A different test client (fresh session) sees an empty cart.
        from django.test import Client
        other = Client()
        self.assertNotContains(other.get(reverse("cart:page")), "Tee")

    def test_merge_caps_quantity_at_stock(self):
        # User already has 4 in their cart; guest adds 3 (stock 5) -> merged capped at 5.
        self.client.force_login(self.user)
        user_cart = Cart.objects.create(user=self.user)
        user_cart.items.create(product=self.product, product_size=self.size, quantity=4)
        self.client.logout()
        self._add(3)
        self.client.post(reverse("accounts:login"), {"email": "c@example.com", "password": "TestPass123!"})
        user_cart.refresh_from_db()
        self.assertEqual(user_cart.items.get().quantity, 5)

    def test_price_tampering_ignored(self):
        # Posting a fake price must not affect the server-side unit price.
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1, "price": "1"})
        cart = _cart_for(self.client)
        self.assertEqual(cart.items.get().unit_price, Decimal("1000"))



def _cart_for(client):
    # The guest cart is keyed by the session the test client already holds.
    session = client.session
    key = session.session_key
    if not key:
        session.create()
        key = session.session_key
    return Cart.objects.get(session_key=key, user__isnull=True)
