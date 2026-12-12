import uuid
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from returns.models import ReturnRequest
from store_settings.models import DeliveryZone, District, Division

User = get_user_model()


class ReturnsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"))
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)
        div = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        cls.dhaka_district = District.objects.create(name="Dhaka", division=div, slug="dhaka")
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        cls.user = User.objects.create_user(username="buyer", email="buyer@example.com", password="TestPass123!")
        cls.other = User.objects.create_user(username="other", email="other@example.com", password="TestPass123!")
        cls.support = User.objects.create_user(username="s", email="s@example.com", password="TestPass123!", role=User.Role.SUPPORT)

    def setUp(self):
        cache.clear()
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        self.client.force_login(self.user)
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        self.client.post(reverse("orders:checkout"), {
            "full_name": "Buyer", "phone": "01711111111", "email": "buyer@example.com", "district": self.dhaka_district.pk,
            "delivery_area": "", "address": "Addr", "payment_method": "cod", "idempotency_key": uuid.uuid4().hex})
        self.order = Order.objects.get()

    def _request(self, **kw):
        data = {"request_type": "return", "reason": "damaged", "message": "Broken", "product_name": "Tee", "quantity": 1}
        data.update(kw)
        return self.client.post(reverse("orders:request_return", args=[self.order.order_number]), data)

    def test_owner_of_order_can_request(self):
        r = self._request()
        self.assertEqual(r.status_code, 302)
        req = ReturnRequest.objects.get()
        self.assertEqual(req.status, "pending")
        self.assertTrue(req.events.exists())

    def test_other_user_cannot_request_return(self):
        self.client.force_login(self.other)
        r = self._request()
        self.assertEqual(r.status_code, 404)
        self.assertEqual(ReturnRequest.objects.count(), 0)

    def test_duplicate_pending_request_blocked(self):
        self._request()
        self._request(message="again")
        self.assertEqual(ReturnRequest.objects.count(), 1)

    def test_outside_window_blocked(self):
        Order.objects.filter(pk=self.order.pk).update(created_at=timezone.now() - timedelta(days=30))
        self._request()
        self.assertEqual(ReturnRequest.objects.count(), 0)

    def test_dashboard_decision_audited(self):
        self._request()
        req = ReturnRequest.objects.get()
        self.client.force_login(self.support)
        self.client.post(reverse("dashboard:return_update", args=[req.pk]),
                         {"status": "approved", "admin_note": "Approved, pickup scheduled"})
        req.refresh_from_db()
        self.assertEqual(req.status, "approved")
        self.assertEqual(req.decided_by, self.support)
        self.assertIsNotNone(req.decided_at)
        self.assertEqual(req.events.last().status, "approved")
