from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from inventory.models import StockMovement

User = get_user_model()


class InventoryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("500"))
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)
        cls.owner = User.objects.create_user(username="o", email="o@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)
        cls.support = User.objects.create_user(username="s", email="s@example.com", password="TestPass123!", role=User.Role.SUPPORT)

    def setUp(self):
        cache.clear()
        self.size.stock = 5
        self.size.save(update_fields=["stock"])

    def test_owner_adjustment_recorded_with_movement(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:stock_adjust", args=[self.size.pk]), {"quantity": 10, "note": "restock"})
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 15)
        move = StockMovement.objects.get(product_size=self.size)
        self.assertEqual(move.quantity_delta, 10)
        self.assertEqual(move.stock_after, 15)

    def test_adjustment_below_zero_blocked(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:stock_adjust", args=[self.size.pk]), {"quantity": -99})
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 5)
        self.assertEqual(StockMovement.objects.count(), 0)

    def test_support_cannot_adjust_stock(self):
        self.client.force_login(self.support)
        r = self.client.post(reverse("dashboard:stock_adjust", args=[self.size.pk]), {"quantity": 5}, follow=True)
        self.assertRedirects(r, reverse("dashboard:home"))
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 5)
