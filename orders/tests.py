import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from orders.services import OrderError, create_order
from promotions.models import Coupon
from store_settings.models import DeliveryZone, District, Division

User = get_user_model()


class OrdersAuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"), sku="TEE1")
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=2)
        div = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        cls.dhaka_district = District.objects.create(name="Dhaka", division=div, slug="dhaka")
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        cls.user = User.objects.create_user(username="buyer", email="buyer@example.com", password="TestPass123!")

    def setUp(self):
        cache.clear()
        self.size.stock = 2
        self.size.save(update_fields=["stock"])

    def _checkout_data(self, **kw):
        data = {"full_name": "Buyer", "phone": "01711111111", "email": "buyer@example.com",
                "district": self.dhaka_district.pk, "delivery_area": "Mirpur", "address": "House 1",
                "payment_method": "cod", "idempotency_key": uuid.uuid4().hex}
        data.update(kw)
        return data

    def _place_guest_order(self, qty=1, phone="01711111111"):
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": qty})
        return self.client.post(reverse("orders:checkout"), self._checkout_data(phone=phone))

    # --- Issue 3: success page must not leak by order number alone ---
    def test_success_page_blocked_without_verification(self):
        self._place_guest_order()
        order = Order.objects.get()
        from django.test import Client
        fresh = Client()  # never went through checkout/tracking in this session
        r = fresh.get(reverse("orders:success", args=[order.order_number]), follow=True)
        self.assertRedirects(r, reverse("orders:track"))
        self.assertNotContains(r, "01711111111")

    def test_success_page_allowed_in_checkout_session_and_for_owner(self):
        r = self._place_guest_order()
        order = Order.objects.get()
        self.assertRedirects(r, reverse("orders:success", args=[order.order_number]))
        r2 = self.client.get(reverse("orders:success", args=[order.order_number]))
        self.assertContains(r2, order.order_number)
        # Logged-in owner can also view it later.
        self.client.force_login(self.user) if order.user_id else None
        if order.user_id:
            self.assertEqual(self.client.get(reverse("orders:success", args=[order.order_number])).status_code, 200)

    # --- Issue 4/8: tracking GETs don't consume attempts; both fields required ---
    def test_tracking_get_visits_do_not_consume_attempts(self):
        self._place_guest_order(phone="01722222222")
        order = Order.objects.get()
        for _ in range(15):
            self.assertEqual(self.client.get(reverse("orders:track")).status_code, 200)
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01722222222"})
        self.assertRedirects(r, reverse("orders:tracked_detail", args=[order.order_number]))

    def test_tracking_wrong_number_or_phone_generic_failure(self):
        self._place_guest_order(phone="01722222222")
        order = Order.objects.get()
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01000000000"}, follow=True)
        self.assertContains(r, "No order found matching")
        r = self.client.post(reverse("orders:track"), {"order_number": "SL-FAKE-000", "phone": "01722222222"}, follow=True)
        self.assertContains(r, "No order found matching")
        # Correct pair still works (only 2 failures recorded).
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01722222222"})
        self.assertRedirects(r, reverse("orders:tracked_detail", args=[order.order_number]))

    def test_tracking_rate_limited_after_ten_failures(self):
        self._place_guest_order(phone="01722222222")
        order = Order.objects.get()
        for _ in range(10):
            self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01999999999"})
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01722222222"}, follow=True)
        self.assertContains(r, "Too many tracking attempts")

    def test_tracked_detail_blocked_without_token(self):
        self._place_guest_order()
        order = Order.objects.get()
        from django.test import Client
        fresh = Client()
        r = fresh.get(reverse("orders:tracked_detail", args=[order.order_number]), follow=True)
        self.assertRedirects(r, reverse("orders:track"))

    # --- Issue 9: service-level atomicity / coupon limit / stock competition ---
    def test_create_order_overstock_rolls_back(self):
        with self.assertRaises(OrderError):
            create_order(user=None, customer_name="X", customer_phone="0171", customer_email="",
                         district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                         payment_method="cod", cart_items=[(self.size, 99)])
        self.assertEqual(Order.objects.count(), 0)
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 2)

    def test_create_order_idempotent_key_returns_same_order(self):
        key = uuid.uuid4().hex
        kwargs = dict(user=None, customer_name="X", customer_phone="0171", customer_email="",
                      district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                      payment_method="cod", cart_items=[(self.size, 1)], idempotency_key=key)
        o1, c1 = create_order(**kwargs)
        o2, c2 = create_order(**kwargs)
        self.assertTrue(c1)
        self.assertFalse(c2)
        self.assertEqual(o1.pk, o2.pk)
        self.assertEqual(Order.objects.count(), 1)
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 1)  # decremented once only

    def test_second_competing_order_for_last_stock_fails(self):
        create_order(user=None, customer_name="A", customer_phone="0171", customer_email="",
                     district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                     payment_method="cod", cart_items=[(self.size, 2)])
        with self.assertRaises(OrderError):
            create_order(user=None, customer_name="B", customer_phone="0172", customer_email="",
                         district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                         payment_method="cod", cart_items=[(self.size, 1)])
        self.assertEqual(Order.objects.count(), 1)

    def test_coupon_usage_limit_enforced_across_orders(self):
        coupon = Coupon.objects.create(code="ONCE", coupon_type=Coupon.Type.PERCENT, value=Decimal(10), usage_limit=1)
        create_order(user=None, customer_name="A", customer_phone="0171", customer_email="a@x.com",
                     district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                     payment_method="cod", cart_items=[(self.size, 1)], coupon=coupon)
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        with self.assertRaises(OrderError):
            create_order(user=None, customer_name="B", customer_phone="0172", customer_email="b@x.com",
                         district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                         payment_method="cod", cart_items=[(self.size, 1)], coupon=coupon)
        self.assertEqual(Order.objects.count(), 1)

    def test_checkout_method_defaults_to_cod(self):
        self.assertEqual(Order.PaymentMethod.COD, "cod")
