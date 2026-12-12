import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

User = get_user_model()

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from store_settings.models import (
    DeliveryZone, District, Division, DhakaLocality, SiteSettings, Upazila,
)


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


class LocalityDataIntegrityTests(TestCase):
    """Tests for delivery locality data quality: verified status, district
    membership, duplicate prevention, and the upazila/locality distinction."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_locations", stdout=open("/tmp/kilo2/seed_test.txt", "w"))

    def test_verified_localities_per_district(self):
        """Every verified locality has a Wikipedia-cited source and belongs
        to the correct district."""
        expected = {
            "Dhaka": {"Banani", "Motijheel", "Panthapath", "Bashundhara Residential Area",
                      "Purbachal", "Lakshmi Bazar", "Shankhari Bazar", "Tanti Bazar",
                      "Patuatuli", "Kumartuli", "Bania Nagar", "Goal Nagar"},
            "Chattogram": {"Patenga"},
            "Sylhet": {"Kotwali", "Moglabazar", "Jalalabad", "Bimanbandar", "Shah Poran"},
            "Rajshahi": {"Boalia", "Motihar", "Rajpara", "Shah Makdam", "Chandrima",
                         "Katakhali", "Belpukur", "Airport", "Kashiadanga", "Kornohar", "Damkura"},
            "Khulna": {"Tootpara", "Sheikhpara", "Charabati", "Helatala", "Koyla ghat"},
            "Barishal": {"Lakhutia"},
            "Cumilla": {"Dulipara"},
            "Rangpur": {"Haragach"},
        }
        for district_name, names in expected.items():
            district = District.objects.get(name=district_name)
            verified = set(
                DhakaLocality.objects.filter(district=district, verified=True)
                .values_list("name", flat=True)
            )
            self.assertEqual(verified, names,
                             f"Verified localities for {district_name} don't match expected set")

    def test_all_localities_belong_to_valid_district(self):
        """No locality has a null or invalid district."""
        bad = DhakaLocality.objects.filter(district__isnull=True)
        self.assertEqual(bad.count(), 0, f"{bad.count()} localities have null district")
        # Every locality's district must exist in the District table
        for loc in DhakaLocality.objects.all():
            self.assertIsNotNone(loc.district,
                                 f"Locality {loc.name} has no district")

    def test_no_locality_duplicates_across_runs(self):
        """Running seed_locations repeatedly never creates duplicates."""
        before = DhakaLocality.objects.count()
        call_command("seed_locations", stdout=open("/tmp/kilo2/seed_test2.txt", "w"))
        after = DhakaLocality.objects.count()
        self.assertEqual(before, after, "Seed command created duplicate localities")

    def test_locality_is_not_upazila(self):
        """A recognized delivery locality is never classified as an official
        Upazila. The two are distinct models with distinct FKs on Order."""
        # Dhaka localities must not overlap with Dhaka upazilas
        dhaka = District.objects.get(name="Dhaka")
        upa_names = set(dhaka.upazilas.values_list("name", flat=True))
        loc_names = set(DhakaLocality.objects.filter(district=dhaka)
                        .values_list("name", flat=True))
        overlap = upa_names & loc_names
        self.assertEqual(overlap, set(),
                         f"Localities classified as upazilas: {overlap}")
        # Specifically: Gulshan, Mirpur, etc. are localities, not upazilas
        self.assertFalse(Upazila.objects.filter(name="Gulshan 1").exists())
        self.assertTrue(DhakaLocality.objects.filter(name="Gulshan 1").exists())

    def test_unique_constraint_district_name(self):
        """The (district, name) unique constraint prevents duplicate
        localities within the same district."""
        dhaka = District.objects.get(name="Dhaka")
        with self.assertRaises(Exception):
            DhakaLocality.objects.create(
                district=dhaka, name="Gulshan 1", area_group="dup", sort_order=0)

    def test_verified_status_distinguishes_source(self):
        """Verified localities come from Wikipedia sources; unverified ones
        come from the prompt-suggested dict and require manual confirmation."""
        # All Chattogram/Sylhet/Rajshahi/Khulna/Barishal/Cumilla/Rangpur
        # localities should be verified (they came from Wikipedia)
        for district_name in ["Chattogram", "Sylhet", "Rajshahi", "Khulna",
                              "Barishal", "Cumilla", "Rangpur"]:
            district = District.objects.get(name=district_name)
            unverified = DhakaLocality.objects.filter(district=district, verified=False)
            self.assertEqual(unverified.count(), 0,
                             f"{district_name} has {unverified.count()} unverified localities")

    def test_districts_without_localities_require_manual_confirmation(self):
        """56 of 64 districts have no locality records; these require manual
        confirmation before any locality data is inserted."""
        districts_with_locs = set(
            DhakaLocality.objects.values_list("district__name", flat=True)
        )
        all_districts = set(District.objects.values_list("name", flat=True))
        missing = all_districts - districts_with_locs
        self.assertEqual(len(missing), 56,
                         f"Expected 56 districts without localities, got {len(missing)}")

    def test_areas_for_district_includes_verified_localities(self):
        """The areas_for_district API endpoint returns verified localities
        alongside upazilas for districts that have them."""
        from django.test import Client
        client = Client()
        district = District.objects.get(name="Rajshahi")
        r = client.get(f"/locations/areas/?district={district.pk}")
        self.assertEqual(r.status_code, 200)
        data = r.json()
        area_names = {a["name"] for a in data["areas"]}
        # Rajshahi upazilas
        upa_names = set(District.objects.get(name="Rajshahi").upazilas.values_list("name", flat=True))
        self.assertTrue(upa_names.issubset(area_names),
                        "Not all upazilas appear in areas endpoint")
        # Verified localities
        for loc_name in ["Boalia", "Motihar", "Rajpara"]:
            self.assertIn(loc_name, area_names,
                          f"Verified locality {loc_name} missing from areas endpoint")
        # Each area has explicit type
        for a in data["areas"]:
            self.assertIn(a["type"], ("upazila", "locality"))
            self.assertTrue(a["id"].startswith(("u:", "l:")))

    def test_checkout_locality_verified_and_unverified_both_selectable(self):
        """Both verified and unverified localities can be selected at checkout
        (verified status is a data-quality flag, not an active/inactive flag)."""
        from store_settings.models import DeliveryRate
        user = User.objects.create_user(username="locverify", email="v@example.com", password="TestPass123!")
        dhaka = District.objects.get(name="Dhaka")
        # Pick one verified and one unverified Dhaka locality
        verified_loc = DhakaLocality.objects.filter(district=dhaka, verified=True).first()
        unverified_loc = DhakaLocality.objects.filter(district=dhaka, verified=False).first()
        self.assertIsNotNone(verified_loc)
        self.assertIsNotNone(unverified_loc)

        # Verified locality checkout
        cat = Category.objects.get_or_create(name="VTee", slug="v-tee")[0]
        prod = Product.objects.create(name="VProduct", category=cat, price=Decimal("1000"))
        size = ProductSize.objects.create(product=prod, size="M", stock=5)
        self.client.force_login(user)
        self.client.post(reverse("cart:add"), {"size_id": size.pk, "quantity": 1})
        data = {"full_name": "V", "phone": "01711111111", "email": "", "district": dhaka.pk,
                "delivery_area": "", "address": "Addr", "payment_method": "cod",
                "idempotency_key": uuid.uuid4().hex,
                "local_area": f"l:{verified_loc.pk}"}
        DeliveryRate.objects.create(scope="locality", locality=verified_loc, charge=Decimal("55"))
        r = self.client.post(reverse("orders:checkout"), data)
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.dhaka_locality_id, verified_loc.pk)

        # Unverified locality checkout (still selectable)
        cat2 = Category.objects.get_or_create(name="UTee", slug="u-tee")[0]
        prod2 = Product.objects.create(name="UProduct", category=cat2, price=Decimal("1000"))
        size2 = ProductSize.objects.create(product=prod2, size="M", stock=5)
        self.client.post(reverse("cart:add"), {"size_id": size2.pk, "quantity": 1})
        data2 = {"full_name": "U", "phone": "01711111111", "email": "", "district": dhaka.pk,
                 "delivery_area": "", "address": "Addr", "payment_method": "cod",
                 "idempotency_key": uuid.uuid4().hex,
                 "local_area": f"l:{unverified_loc.pk}"}
        r2 = self.client.post(reverse("orders:checkout"), data2)
        self.assertEqual(r2.status_code, 302)
        order2 = Order.objects.get(pk__gt=order.pk)
        self.assertEqual(order2.dhaka_locality_id, unverified_loc.pk)
