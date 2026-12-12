import uuid
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from store_settings.models import DeliveryZone, District, Division, SiteSettings


class StoreSettingsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), estimated_days="1-2 days")
        DeliveryZone.objects.create(name="Default", charge=Decimal("120"), is_default=True)
        DeliveryZone.objects.create(name="Sylhet", charge=Decimal("999"), is_active=False)
        div = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        cls.dhaka_district = District.objects.create(name="Dhaka", division=div, slug="dhaka")
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("2000"))
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)

    def setUp(self):
        cache.clear()

    def test_charge_for_district_default_and_inactive(self):
        self.assertEqual(DeliveryZone.charge_for("Dhaka").charge, Decimal("60"))
        self.assertEqual(DeliveryZone.charge_for("dhaka").charge, Decimal("60"))  # case-insensitive
        self.assertEqual(DeliveryZone.charge_for("Rajshahi").charge, Decimal("120"))  # default fallback
        # Inactive Sylhet zone ignored -> default.
        self.assertEqual(DeliveryZone.charge_for("Sylhet").name, "Default")

    def test_site_settings_singleton(self):
        a = SiteSettings.load()
        a.announcement_text = "Test announcement"
        a.save()
        b = SiteSettings.load()
        self.assertEqual(a.pk, b.pk)
        self.assertEqual(b.pk, 1)
        self.assertEqual(SiteSettings.objects.count(), 1)

    def test_free_shipping_threshold_applies_at_checkout(self):
        site = SiteSettings.load()
        site.free_shipping_threshold = Decimal("1500")
        site.save()
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})  # ৳2000 >= 1500
        r = self.client.post(reverse("orders:checkout"), {
            "full_name": "B", "phone": "01711111111", "email": "", "district": self.dhaka_district.pk,
            "delivery_area": "", "address": "Addr", "payment_method": "cod", "idempotency_key": uuid.uuid4().hex})
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.delivery_charge, Decimal("0"))

    def test_checkout_get_shows_default_delivery_not_free(self):
        # Regression: GET checkout previously displayed ৳0/"Free" although a
        # Default-zone charge exists. Now it shows the default charge.
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        r = self.client.get(reverse("orders:checkout"))
        self.assertContains(r, "120")
        self.assertContains(r, "deliveryZonesData")
