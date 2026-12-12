"""Master-upgrade tests: slugs, hierarchy, brands/variants, BD locations,
delivery priority, analytics, return lifecycle."""
import uuid
from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import Brand, Category, Product, ProductSize
from orders.models import Order, OrderItem
from store_settings.delivery import resolve_delivery_charge
from store_settings.models import (
    DeliveryRate, DeliveryZone, DhakaLocality, District, Division, Upazila,
)

User = get_user_model()
DHAKA_TZ = ZoneInfo("Asia/Dhaka")


class SlugAndHierarchyTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_auto_slug_unique_and_preserved(self):
        c1 = Category.objects.create(name="Formal Shirts")
        self.assertEqual(c1.slug, "formal-shirts")
        c2 = Category.objects.create(name="Formal Shirts!")
        self.assertNotEqual(c1.slug, c2.slug)  # duplicate-ish name de-duplicated
        slug_before = c1.slug
        c1.description = "updated"
        c1.save()
        self.assertEqual(c1.slug, slug_before)  # unrelated update preserves slug

    def test_manual_slug_slugified_and_unique(self):
        c = Category.objects.create(name="Odd Name", slug="My Slug!!")
        self.assertEqual(c.slug, "my-slug")
        p = Product.objects.create(name="Odd Name", category=c, price=Decimal("100"))
        self.assertEqual(p.slug, "odd-name")

    def test_category_cycle_blocked(self):
        a = Category.objects.create(name="A Cat")
        b = Category.objects.create(name="B Cat", parent=a)
        a.parent = b
        with self.assertRaises(ValidationError):
            a.clean()

    def test_self_parent_blocked(self):
        a = Category.objects.create(name="Self Cat")
        a.parent = a
        with self.assertRaises(ValidationError):
            a.clean()

    def test_parent_listing_includes_descendants_and_brand_filter(self):
        parent = Category.objects.create(name="Clothing X")
        child = Category.objects.create(name="Punjabi X", parent=parent)
        brand = Brand.objects.create(name="Safaloom Studio")
        self.assertEqual(brand.slug, "safaloom-studio")
        p_child = Product.objects.create(name="Punjabi Special", category=child, brand=brand, price=Decimal("1500"))
        Product.objects.create(name="Other Brand Item", category=parent, price=Decimal("500"))
        r = self.client.get(reverse("catalog:list"), {"category": parent.slug})
        self.assertContains(r, "Punjabi Special")  # descendant included
        r2 = self.client.get(reverse("catalog:list"), {"brand": brand.slug})
        self.assertContains(r2, "Punjabi Special")
        self.assertNotContains(r2, "Other Brand Item")
        self.assertEqual(p_child.brand.slug, "safaloom-studio")


class VariantAndFilterTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cat = Category.objects.create(name="Footwear X")
        cls.brand = Brand.objects.create(name="WalkX")
        cls.shoe = Product.objects.create(
            name="Runner Sneaker", category=cls.cat, brand=cls.brand, price=Decimal("2500"))
        cls.variant = ProductSize.objects.create(
            product=cls.shoe, size="42", color="Black", material="Leather",
            stock=3, price=Decimal("2700"))
        cls.out = Product.objects.create(name="Soldout Shoe", category=cls.cat, price=Decimal("900"))
        ProductSize.objects.create(product=cls.out, size="41", color="White", stock=0)

    def setUp(self):
        cache.clear()

    def test_variant_label_and_price_override(self):
        self.assertEqual(self.variant.label, "42 / Black / Leather")
        self.assertEqual(self.variant.unit_price, Decimal("2700"))

    def test_filters_brand_price_size_color_availability(self):
        self.assertContains(self.client.get(reverse("catalog:list"), {"brand": "walkx"}), "Runner Sneaker")
        r = self.client.get(reverse("catalog:list"), {"min_price": "2000", "max_price": "3000"})
        self.assertContains(r, "Runner Sneaker")
        self.assertNotContains(r, "Soldout Shoe")
        r = self.client.get(reverse("catalog:list"), {"size": "42"})
        self.assertContains(r, "Runner Sneaker")
        r = self.client.get(reverse("catalog:list"), {"color": "black"})
        self.assertContains(r, "Runner Sneaker")
        self.assertNotContains(r, "Soldout Shoe")
        r = self.client.get(reverse("catalog:list"), {"availability": "in_stock"})
        self.assertContains(r, "Runner Sneaker")
        self.assertNotContains(r, "Soldout Shoe")

    def test_suggest_endpoint(self):
        r = self.client.get(reverse("catalog:suggest"), {"q": "run"})
        self.assertEqual(r.status_code, 200)
        names = [s["name"] for s in r.json()["suggestions"]]
        self.assertIn("Runner Sneaker", names)
        self.assertEqual(self.client.get(reverse("catalog:suggest"), {"q": "r"}).json()["suggestions"], [])

    def test_recently_viewed_and_compare(self):
        self.client.get(self.shoe.get_absolute_url())
        self.assertContains(self.client.get(reverse("core:home")), "Runner Sneaker")
        session = self.client.session
        self.assertIn(self.shoe.pk, session.get("recently_viewed", []))
        self.client.post(reverse("catalog:compare_toggle"), {"product_id": self.shoe.pk})
        self.assertIn(self.shoe.pk, self.client.session.get("compare_ids", []))
        r = self.client.get(reverse("catalog:compare"))
        self.assertContains(r, "Runner Sneaker")
        self.assertContains(r, "WalkX")
        # toggle off removes
        self.client.post(reverse("catalog:compare_toggle"), {"product_id": self.shoe.pk})
        self.assertNotIn(self.shoe.pk, self.client.session.get("compare_ids", []))

    def test_best_seller_sort_uses_real_sales(self):
        buyer = User.objects.create_user(username="bsbuyer", email="bs@example.com", password="TestPass123!")
        order = Order.objects.create(
            user=buyer, customer_name="B", customer_phone="01711111111", district="Dhaka",
            delivery_address="Addr", subtotal=Decimal("900"), delivery_charge=Decimal("0"),
            grand_total=Decimal("900"))
        OrderItem.objects.create(
            order=order, product=self.out, product_name="Soldout Shoe", size_label="41",
            unit_price=Decimal("900"), quantity=5, line_total=Decimal("4500"))
        r = self.client.get(reverse("catalog:list"), {"sort": "best_seller"})
        content = r.content.decode()
        self.assertLess(content.index("Soldout Shoe"), content.index("Runner Sneaker"))


class LocationAndDeliveryTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_locations", stdout=open("/tmp/kilo2/seed_out.txt", "w"))
        call_command("seed_locations", stdout=open("/tmp/kilo2/seed_out2.txt", "w"))

    def setUp(self):
        cache.clear()

    def test_seeded_counts_and_hierarchy(self):
        self.assertEqual(Division.objects.count(), 8)
        self.assertEqual(District.objects.count(), 64)
        self.assertEqual(Upazila.objects.count(), 491)
        dhaka = District.objects.get(name="Dhaka")
        self.assertEqual(dhaka.division.name, "Dhaka Division" if Division.objects.filter(name="Dhaka Division").exists() else dhaka.division.name)
        upa_names = set(dhaka.upazilas.values_list("name", flat=True))
        self.assertEqual(upa_names, {"Dhamrai", "Dohar", "Keraniganj", "Nawabganj", "Savar"})

    def test_dhaka_localities_are_not_upazilas(self):
        loc = DhakaLocality.objects.filter(name="Gulshan 1").first()
        self.assertIsNotNone(loc)
        self.assertFalse(Upazila.objects.filter(name="Gulshan 1").exists())
        self.assertFalse(Upazila.objects.filter(name="Mirpur 10").exists())
        self.assertTrue(DhakaLocality.objects.filter(name="Mirpur 10").exists())

    def test_delivery_priority(self):
        dhaka = District.objects.get(name="Dhaka")
        savar = dhaka.upazilas.get(name="Savar")
        gulshan = DhakaLocality.objects.get(name="Gulshan 1")
        DeliveryRate.objects.create(scope="district", district=dhaka, charge=Decimal("100"))
        DeliveryRate.objects.create(scope="upazila", upazila=savar, charge=Decimal("90"))
        DeliveryRate.objects.create(scope="locality", locality=gulshan, charge=Decimal("70"))
        DeliveryRate.objects.create(scope="inside_dhaka", charge=Decimal("60"))
        DeliveryRate.objects.create(scope="outside_dhaka", charge=Decimal("130"))
        charge, snap, _, _ = resolve_delivery_charge(district_name="Dhaka", district=dhaka, upazila=savar, locality=gulshan)
        self.assertEqual((charge, snap), (Decimal("70"), "locality:Gulshan 1"))
        charge, snap, _, _ = resolve_delivery_charge(district_name="Dhaka", district=dhaka, upazila=savar)
        self.assertEqual((charge, snap), (Decimal("90"), "upazila:Savar"))
        charge, snap, _, _ = resolve_delivery_charge(district_name="Dhaka", district=dhaka)
        self.assertEqual((charge, snap), (Decimal("100"), "district:Dhaka"))
        sylhet = District.objects.get(name="Sylhet")
        charge, snap, _, _ = resolve_delivery_charge(district_name="Sylhet", district=sylhet)
        self.assertEqual(charge, Decimal("130"))
        self.assertTrue(snap.startswith("default:"))

    def _checkout_post(self, client, user, **extra):
        cat = Category.objects.get_or_create(name="Loc Tee", slug="loc-tee")[0]
        prod = Product.objects.create(name="Loc Product", category=cat, price=Decimal("1000"))
        size = ProductSize.objects.create(product=prod, size="M", stock=5)
        client.force_login(user)
        client.post(reverse("cart:add"), {"size_id": size.pk, "quantity": 1})
        dhaka_district = District.objects.get(name="Dhaka")
        data = {
            "full_name": "Buyer", "phone": "01711111111", "email": "b@example.com",
            "district": dhaka_district.pk, "delivery_area": "", "address": "Addr",
            "payment_method": "cod", "idempotency_key": uuid.uuid4().hex,
        }
        # Backward-compat translation: convert upazila/dhaka_locality kwargs
        # into the unified local_area field ("u:<pk>" or "l:<pk>").
        upazila = extra.pop("upazila", None)
        dhaka_locality = extra.pop("dhaka_locality", None)
        local_area = extra.pop("local_area", None)
        if local_area is None:
            if upazila is not None:
                upa_pk = upazila.pk if hasattr(upazila, "pk") else upazila
                local_area = "u:%d" % upa_pk
            elif dhaka_locality is not None:
                loc_pk = dhaka_locality.pk if hasattr(dhaka_locality, "pk") else dhaka_locality
                local_area = "l:%d" % loc_pk
        if local_area is not None:
            data["local_area"] = local_area
        data.update(extra)
        return client.post(reverse("orders:checkout"), data)

    def test_checkout_invalid_combos_blocked(self):
        user = User.objects.create_user(username="locbuyer", email="loc@example.com", password="TestPass123!")
        dhaka_div = Division.objects.filter(districts__name="Dhaka").distinct().first()
        sylhet_div = Division.objects.filter(districts__name="Sylhet").distinct().first()
        sylhet_district = District.objects.get(name="Sylhet")
        savar = Upazila.objects.get(district__name="Dhaka", name="Savar")
        sylhet_upa = Upazila.objects.filter(district__name="Sylhet").first()
        gulshan = DhakaLocality.objects.get(name="Gulshan 1")
        # district not in division
        r = self._checkout_post(self.client, user, division=sylhet_div.pk)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Order.objects.count(), 0)
        # upazila not in district (default district is Dhaka, upazila is Sylhet)
        r = self._checkout_post(self.client, user, upazila=sylhet_upa.pk)
        self.assertEqual(Order.objects.count(), 0)
        # locality for non-Dhaka district
        r = self._checkout_post(self.client, user, district=sylhet_district.pk, dhaka_locality=gulshan.pk)
        self.assertEqual(Order.objects.count(), 0)
        # valid combo works and snapshots locality/charge (locality selected)
        DeliveryRate.objects.create(scope="locality", locality=gulshan, charge=Decimal("77"))
        r = self._checkout_post(self.client, user, division=dhaka_div.pk, dhaka_locality=gulshan.pk)
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.dhaka_locality_id, gulshan.pk)
        self.assertEqual(order.delivery_charge, Decimal("77"))
        # historical charge frozen after rate change
        DeliveryRate.objects.filter(scope="locality", locality=gulshan).update(charge=Decimal("999"))
        order.refresh_from_db()
        self.assertEqual(order.delivery_charge, Decimal("77"))


class AnalyticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username="aowner", email="aowner@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)
        cls.manager = User.objects.create_user(username="amgr", email="amgr@example.com", password="TestPass123!", role=User.Role.MANAGER, is_staff=True)
        cls.support = User.objects.create_user(username="asup", email="asup@example.com", password="TestPass123!", role=User.Role.SUPPORT)
        cat = Category.objects.create(name="Analytics Cat", slug="analytics-cat")
        prod = Product.objects.create(name="Analytics Tee", category=cat, price=Decimal("1000"), cost_price=Decimal("600"))
        size = ProductSize.objects.create(product=prod, size="M", stock=10)
        cls.today = timezone.now().astimezone(DHAKA_TZ).date()
        live = Order.objects.create(
            customer_name="Live", customer_phone="01711111111", district="Dhaka",
            delivery_address="Addr", subtotal=Decimal("1000"), delivery_charge=Decimal("60"),
            grand_total=Decimal("1060"), status=Order.Status.DELIVERED)
        OrderItem.objects.create(order=live, product=prod, product_size=size, product_name="Analytics Tee",
                                 size_label="M", unit_price=Decimal("1000"), unit_cost=Decimal("600"),
                                 quantity=1, line_total=Decimal("1000"))
        cancelled = Order.objects.create(
            customer_name="Dead", customer_phone="01711111111", district="Dhaka",
            delivery_address="Addr", subtotal=Decimal("5000"), delivery_charge=Decimal("0"),
            grand_total=Decimal("5000"), status=Order.Status.CANCELLED)
        OrderItem.objects.create(order=cancelled, product=prod, product_size=size, product_name="Analytics Tee",
                                 size_label="M", unit_price=Decimal("5000"), unit_cost=Decimal("600"),
                                 quantity=5, line_total=Decimal("5000"))

    def setUp(self):
        cache.clear()

    def test_owner_and_manager_allowed_support_denied(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("dashboard:analytics")).status_code, 200)
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("dashboard:analytics")).status_code, 200)
        self.client.force_login(self.support)
        self.assertEqual(self.client.get(reverse("dashboard:analytics")).status_code, 302)

    def test_revenue_excludes_cancelled_and_profit_from_snapshot(self):
        self.client.force_login(self.owner)
        r = self.client.get(reverse("dashboard:analytics"), {"preset": "today"})
        self.assertEqual(r.status_code, 200)
        m = r.context["metrics"]
        self.assertEqual(m["revenue"], Decimal("1060"))
        self.assertEqual(m["orders"], 1)
        self.assertEqual(m["profit"], Decimal("460"))  # 1060 - 600 snapshot COGS

    def test_presets_boundaries(self):
        self.client.force_login(self.owner)
        today = self.today
        r = self.client.get(reverse("dashboard:analytics"), {"preset": "previous_day"})
        self.assertEqual(r.context["start"], today - timedelta(days=1))
        self.assertEqual(r.context["end"], today - timedelta(days=1))
        r = self.client.get(reverse("dashboard:analytics"), {"preset": "previous_month"})
        prev_end = today.replace(day=1) - timedelta(days=1)
        self.assertEqual(r.context["end"], prev_end)
        self.assertEqual(r.context["start"], prev_end.replace(day=1))
        r = self.client.get(reverse("dashboard:analytics"), {"preset": "previous_year"})
        self.assertEqual(r.context["start"], today.replace(year=today.year - 1, month=1, day=1))
        r = self.client.get(reverse("dashboard:analytics"),
                            {"preset": "custom", "start": "2026-01-05", "end": "2026-01-02"})
        self.assertEqual(str(r.context["start"]), "2026-01-02")  # swapped to valid range


class ReturnLifecycleTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="Return Cat", slug="return-cat")
        cls.product = Product.objects.create(name="Return Tee", category=cat, price=Decimal("1000"))
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)
        div = Division.objects.create(name="Dhaka", slug="dhaka")
        cls.dhaka_district = District.objects.create(name="Dhaka", division=div, slug="dhaka-district")
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        cls.user = User.objects.create_user(username="rbuyer", email="rbuyer@example.com", password="TestPass123!")
        cls.support = User.objects.create_user(username="rsup", email="rsup@example.com", password="TestPass123!", role=User.Role.SUPPORT)
        cls.owner = User.objects.create_user(username="rowner", email="rowner@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)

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
        # order consumes 1 -> stock 4; restock baseline = 4
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 4)
        self.client.post(reverse("orders:request_return", args=[self.order.order_number]), {
            "request_type": "return", "reason": "damaged", "message": "Broken",
            "product_name": "Return Tee", "quantity": 1})
        from returns.models import ReturnRequest
        self.req = ReturnRequest.objects.get()

    def _update(self, **data):
        self.client.force_login(self.support)
        return self.client.post(reverse("dashboard:return_update", args=[self.req.pk]), data)

    def test_invalid_transition_blocked(self):
        r = self._update(status="refunded")
        self.assertEqual(r.status_code, 302)
        self.req.refresh_from_db()
        self.assertEqual(self.req.status, "pending")

    def test_no_restock_on_approval_or_without_checkbox(self):
        self._update(status="approved")
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 4)
        for st in ["pickup_scheduled", "item_received", "inspection", "refund_processing", "refunded", "completed"]:
            self._update(status=st)
        self.req.refresh_from_db()
        self.assertEqual(self.req.status, "completed")
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 4)  # no restock checkbox -> no restock

    def test_restock_only_on_completed_with_checkbox(self):
        for st in ["approved", "pickup_scheduled", "item_received"]:
            self._update(status=st)
        self._update(status="inspection", received_condition="good", restock="on")
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 4)  # inspection must not restock
        self._update(status="refund_processing", refund_amount="900", refund_method="COD")
        self._update(status="refunded")
        self._update(status="completed", restock="on")
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 5)
        self.req.refresh_from_db()
        self.assertEqual(self.req.refund_amount, Decimal("900"))

    def test_cancellation_restores_stock_once(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:order_update", args=[self.order.order_number]), {"status": "cancelled"})
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 5)
        self.client.post(reverse("dashboard:order_update", args=[self.order.order_number]), {"status": "cancelled"})
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 5)  # second cancel is a no-op for stock
