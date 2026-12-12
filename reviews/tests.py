import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from reviews.models import Review
from store_settings.models import DeliveryZone, District, Division

User = get_user_model()


class ReviewModerationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"))
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)
        div = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        cls.dhaka_district = District.objects.create(name="Dhaka", division=div, slug="dhaka")
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        cls.user = User.objects.create_user(username="rev", email="rev@example.com", password="TestPass123!")
        cls.owner = User.objects.create_user(username="o", email="o@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)
        cls.support = User.objects.create_user(username="s", email="s@example.com", password="TestPass123!", role=User.Role.SUPPORT)

    def setUp(self):
        cache.clear()

    def _buy(self):
        self.client.force_login(self.user)
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        self.client.post(reverse("orders:checkout"), {
            "full_name": "Rev", "phone": "01711111111", "email": "rev@example.com", "district": self.dhaka_district.pk,
            "delivery_area": "", "address": "Addr", "payment_method": "cod", "idempotency_key": uuid.uuid4().hex})
        self.assertEqual(Order.objects.count(), 1)

    def test_verified_purchase_flag_set_after_order(self):
        self._buy()
        self.client.post(self.product.get_absolute_url(), {"rating": 5, "body": "Great"})
        review = Review.objects.get()
        self.assertTrue(review.is_verified_purchase)

    def test_unverified_without_purchase(self):
        self.client.force_login(self.user)
        self.client.post(self.product.get_absolute_url(), {"rating": 4, "body": "Ok"})
        self.assertFalse(Review.objects.get().is_verified_purchase)

    def test_dashboard_approve_and_reject(self):
        self.client.force_login(self.user)
        self.client.post(self.product.get_absolute_url(), {"rating": 5, "body": "Great"})
        review = Review.objects.get()
        # Customer cannot moderate.
        r = self.client.post(reverse("dashboard:review_moderate", args=[review.pk]), {"action": "approve"})
        self.assertEqual(r.status_code, 302)  # denied -> dashboard home -> customer account
        review.refresh_from_db()
        self.assertFalse(review.is_approved)
        # Support can approve.
        self.client.force_login(self.support)
        self.client.post(reverse("dashboard:review_moderate", args=[review.pk]), {"action": "approve"})
        review.refresh_from_db()
        self.assertTrue(review.is_approved)
        # Owner can reject (deletes).
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:review_moderate", args=[review.pk]), {"action": "reject"})
        self.assertFalse(Review.objects.filter(pk=review.pk).exists())

    def test_unapproved_review_not_shown_publicly(self):
        self.client.force_login(self.user)
        self.client.post(self.product.get_absolute_url(), {"rating": 5, "body": "SecretBodyText"})
        self.client.logout()
        self.assertNotContains(self.client.get(self.product.get_absolute_url()), "SecretBodyText")
