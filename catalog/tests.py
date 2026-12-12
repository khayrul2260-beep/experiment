from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from reviews.models import Review

User = get_user_model()


class CatalogTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.tees = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.shirts = Category.objects.create(name="Shirts", slug="shirts")
        cls.cheap = Product.objects.create(name="Cheap Tee", slug="cheap-tee", category=cls.tees, price=Decimal("300"), is_new_arrival=True)
        cls.pricey = Product.objects.create(name="Pricey Shirt", slug="pricey-shirt", category=cls.shirts, price=Decimal("900"))
        ProductSize.objects.create(product=cls.cheap, size="M", stock=4)
        cls.user = User.objects.create_user(username="r", email="r@example.com", password="TestPass123!")
        cls.other = User.objects.create_user(username="r2", email="r2@example.com", password="TestPass123!")

    def setUp(self):
        cache.clear()

    def test_category_filter(self):
        r = self.client.get(reverse("catalog:list"), {"category": "shirts"})
        self.assertContains(r, "Pricey Shirt")
        self.assertNotContains(r, "Cheap Tee")

    def test_sort_price_low_first(self):
        r = self.client.get(reverse("catalog:list"), {"sort": "price_low"})
        content = r.content.decode()
        self.assertLess(content.index("Cheap Tee"), content.index("Pricey Shirt"))

    def test_search_by_sku_and_name(self):
        self.cheap.sku = "SKU-TEE-1"
        self.cheap.save(update_fields=["sku"])
        self.assertContains(self.client.get(reverse("catalog:list"), {"q": "SKU-TEE-1"}), "Cheap Tee")
        self.assertNotContains(self.client.get(reverse("catalog:list"), {"q": "SKU-TEE-1"}), "Pricey Shirt")

    def test_inactive_product_404_and_hidden_from_list(self):
        self.cheap.is_active = False
        self.cheap.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(self.cheap.get_absolute_url()).status_code, 404)
        self.assertNotContains(self.client.get(reverse("catalog:list")), "Cheap Tee")

    def test_quick_view_json(self):
        r = self.client.get(reverse("catalog:quick_view", args=[self.pricey.pk]))
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["name"], "Pricey Shirt")
        self.assertIn("Add to Cart", data["html"])

    def test_review_duplicate_blocked(self):
        self.client.force_login(self.user)
        self.client.post(self.cheap.get_absolute_url(), {"rating": 4, "body": "Nice"})
        self.client.post(self.cheap.get_absolute_url(), {"rating": 5, "body": "Second attempt"})
        self.assertEqual(Review.objects.filter(product=self.cheap, user=self.user).count(), 1)

    def test_review_invalid_rating_rejected(self):
        self.client.force_login(self.user)
        self.client.post(self.cheap.get_absolute_url(), {"rating": 9, "body": "Too high"})
        self.assertEqual(Review.objects.count(), 0)
        self.client.post(self.cheap.get_absolute_url(), {"rating": 3, "body": ""})
        self.assertEqual(Review.objects.count(), 0)

    def test_pagination(self):
        for i in range(15):
            Product.objects.create(name=f"Extra {i}", slug=f"extra-{i}", category=self.tees, price=Decimal("100"))
        r = self.client.get(reverse("catalog:list"))
        self.assertTrue(r.context["page_obj"].has_next())
        r2 = self.client.get(reverse("catalog:list"), {"page": 2})
        self.assertEqual(r2.context["page_obj"].number, 2)
