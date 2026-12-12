"""Final QA audit (real-world flows) — regression tests over full journeys."""
import re
import tempfile
import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from catalog.models import Brand, Category, Product, ProductSize
from inventory.models import StockMovement
from orders.models import Order
from promotions.models import Coupon
from returns.models import ReturnRequest
from store_settings.models import DeliveryRate, DeliveryZone, District, Division, Upazila

User = get_user_model()
COST_SENTINEL = "271828"  # must never appear on any customer-facing page


@override_settings(MEDIA_ROOT=tempfile.mkdtemp(prefix="safaloom-qa-media-"))
class QAAuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_locations", stdout=open("/tmp/kilo2/qa_seed.txt", "w"))
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        DeliveryZone.objects.create(name="Chattogram", charge=Decimal("120"))
        div = Division.objects.get(name="Dhaka")
        cls.dhaka_district = District.objects.get(name="Dhaka", division=div)
        cls.cat = Category.objects.create(name="QA Shirts")
        cls.sub = Category.objects.create(name="QA Punjabi", parent=cls.cat)
        cls.brand = Brand.objects.create(name="QA Brand")
        cls.product = Product.objects.create(
            name="QA Kurta", category=cls.sub, brand=cls.brand, price=Decimal("1234"),
            compare_at_price=Decimal("2000"), cost_price=Decimal("271828.00"),
            tags="kurta, qa", sku="QA-1")
        cls.size = ProductSize.objects.create(product=cls.product, size="M", color="White", stock=10)
        cls.size0 = ProductSize.objects.create(product=cls.product, size="XXL", color="Black", stock=0)
        cls.customer = User.objects.create_user(username="qa_cust", email="qa_cust@example.com", password="TestPass123!")
        cls.other = User.objects.create_user(username="qa_other", email="qa_other@example.com", password="TestPass123!")
        cls.owner = User.objects.create_user(username="qa_owner", email="qa_owner@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)
        cls.manager = User.objects.create_user(username="qa_mgr", email="qa_mgr@example.com", password="TestPass123!", role=User.Role.MANAGER, is_staff=True)
        cls.support = User.objects.create_user(username="qa_sup", email="qa_sup@example.com", password="TestPass123!", role=User.Role.SUPPORT)
        cls.warehouse = User.objects.create_user(username="qa_wh", email="qa_wh@example.com", password="TestPass123!", role=User.Role.WAREHOUSE)

    def setUp(self):
        cache.clear()

    # ---------- customer journey ----------
    def test_register_login_logout_journey(self):
        r = self.client.get(reverse("accounts:register"))
        self.assertEqual(r.status_code, 200)
        r = self.client.post(reverse("accounts:register"), {
            "full_name": "New Person", "email": "newperson@example.com", "phone": "01700000000",
            "password1": "Str0ngPass!99", "password2": "Str0ngPass!99"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(User.objects.filter(email="newperson@example.com").exists())
        self.client.post(reverse("accounts:logout"))
        r = self.client.post(reverse("accounts:login"), {"email": "newperson@example.com", "password": "wrong"})
        self.assertEqual(r.status_code, 200)  # invalid login re-renders, no 500
        r = self.client.post(reverse("accounts:login"), {"email": "newperson@example.com", "password": "Str0ngPass!99"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get(reverse("accounts:dashboard")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:my_orders")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:wishlist")).status_code, 200)
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)

    def test_browse_search_filters_no_cost_leak(self):
        for url in [reverse("core:home"), reverse("catalog:list"),
                    reverse("catalog:list") + "?category=" + self.cat.slug,
                    reverse("catalog:list") + "?brand=" + self.brand.slug,
                    reverse("catalog:list") + "?q=kurta&sort=price_low",
                    reverse("catalog:list") + "?min_price=1000&max_price=1500&size=M&color=White&availability=in_stock",
                    reverse("catalog:list") + "?min_price=abc&max_price=&sort=bogus&page=999",
                    reverse("catalog:list") + "?min_price=5000&max_price=10",
                    self.product.get_absolute_url(),
                    reverse("catalog:suggest") + "?q=kur",
                    reverse("catalog:compare"),
                    reverse("core:about"), reverse("core:faq"), reverse("core:contact"),
                    reverse("core:shipping"), reverse("core:returns_policy"),
                    reverse("core:privacy"), reverse("core:terms")]:
            r = self.client.get(url)
            self.assertLess(r.status_code, 500, url)
            self.assertNotContains(r, COST_SENTINEL, msg_prefix=url)
        # descendant category filter includes sub product
        self.assertContains(self.client.get(reverse("catalog:list") + "?category=" + self.cat.slug), "QA Kurta")
        # quick view must not leak cost either
        r = self.client.get(reverse("catalog:quick_view", args=[self.product.pk]))
        self.assertNotContains(r, COST_SENTINEL)

    def test_cart_edges_and_checkout_totals(self):
        self.client.force_login(self.customer)
        # out-of-stock / bad qty / bad size id must not 500 or add
        for data in [{"size_id": self.size0.pk, "quantity": 1},
                     {"size_id": self.size.pk, "quantity": 0},
                     {"size_id": self.size.pk, "quantity": -3},
                     {"size_id": self.size.pk, "quantity": "abc"},
                     {"size_id": 999999, "quantity": 1},
                     {"size_id": self.size.pk, "quantity": 9999}]:
            r = self.client.post(reverse("cart:add"), data)
            self.assertLess(r.status_code, 500, str(data))
        self.assertEqual(self.client.get(reverse("cart:page")).status_code, 200)
        # valid add then checkout (Dhaka zone 60)
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 2})
        r = self.client.post(reverse("orders:checkout"), {
            "full_name": "QA", "phone": "01711111111", "email": "qa_cust@example.com", "district": self.dhaka_district.pk,
            "address": "House 1", "payment_method": "bkash", "idempotency_key": uuid.uuid4().hex})
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.subtotal, Decimal("2468"))
        self.assertEqual(order.delivery_charge, Decimal("60"))
        self.assertEqual(order.grand_total, order.subtotal - order.discount + order.delivery_charge)
        self.assertEqual(order.payment_method, "bkash")  # recorded-only method
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 8)
        # duplicate submit with same key: no second order
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        r = self.client.post(reverse("orders:checkout"), {
            "full_name": "QA", "phone": "01711111111", "email": "", "district": self.dhaka_district.pk,
            "address": "House 1", "payment_method": "cod", "idempotency_key": order.idempotency_key})
        self.assertEqual(Order.objects.count(), 1)

    def test_location_endpoints_and_checkout_validation(self):
        dhaka_div = Division.objects.get(districts__name="Dhaka")
        r = self.client.get(reverse("store_settings:districts_for_division"), {"division": dhaka_div.pk})
        names = [d["name"] for d in r.json()["districts"]]
        self.assertIn("Dhaka", names)
        self.assertNotIn("Sylhet", names)
        self.assertEqual(self.client.get(reverse("store_settings:districts_for_division"), {"division": "x"}).json(), {"districts": []})
        dhaka = District.objects.get(name="Dhaka")
        r = self.client.get(reverse("store_settings:upazilas_for_district"), {"district": dhaka.pk})
        self.assertEqual({u["name"] for u in r.json()["upazilas"]}, {"Dhamrai", "Dohar", "Keraniganj", "Nawabganj", "Savar"})
        r = self.client.get(reverse("store_settings:upazilas_for_district"), {"district_name": "Nowhere"})
        self.assertEqual(r.json()["upazilas"], [])
        r = self.client.get(reverse("store_settings:dhaka_localities"))
        locs = [x["name"] for x in r.json()["localities"]]
        self.assertIn("Gulshan 1", locs)
        self.assertTrue(all(not Upazila.objects.filter(name=n).exists() for n in locs[:10]))

    def test_guest_tracking_and_order_privacy(self):
        self.client.force_login(self.customer)
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        self.client.post(reverse("orders:checkout"), {
            "full_name": "QA", "phone": "01722222222", "email": "", "district": self.dhaka_district.pk,
            "address": "Addr", "payment_method": "cod", "idempotency_key": uuid.uuid4().hex})
        order = Order.objects.get()
        self.client.post(reverse("accounts:logout"))
        # wrong mobile -> generic failure redirect, then page without order data
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01999999999"})
        self.assertEqual(r.status_code, 302)
        r = self.client.get(r.url)
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, order.order_number)
        self.assertNotContains(r, "01722222222")
        # correct mobile -> detail
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01722222222"}, follow=True)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, order.order_number)
        # other customer cannot open my-order detail
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("orders:detail", args=[order.order_number])).status_code, 404)
        # owner can
        self.client.force_login(self.customer)
        self.assertEqual(self.client.get(reverse("orders:detail", args=[order.order_number])).status_code, 200)

    def test_return_with_image_and_guards(self):
        self.client.force_login(self.customer)
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 2})
        self.client.post(reverse("orders:checkout"), {
            "full_name": "QA", "phone": "01711111111", "email": "", "district": self.dhaka_district.pk,
            "address": "Addr", "payment_method": "cod", "idempotency_key": uuid.uuid4().hex})
        order = Order.objects.get()
        img = SimpleUploadedFile("proof.png", b"\x89PNG\r\n\x1a\nfake", content_type="image/png")
        r = self.client.post(reverse("orders:request_return", args=[order.order_number]), {
            "request_type": "exchange", "reason": "damaged", "product_name": "QA Kurta",
            "quantity": 3, "message": "too many"}, )
        self.assertEqual(ReturnRequest.objects.count(), 0)  # qty > ordered blocked
        r = self.client.post(reverse("orders:request_return", args=[order.order_number]), {
            "request_type": "exchange", "reason": "damaged", "product_name": "QA Kurta",
            "quantity": 1, "message": "stitch broken", "supporting_image": img})
        req = ReturnRequest.objects.get()
        self.assertEqual(req.request_type, "exchange")
        self.assertTrue(req.supporting_image.name.endswith(".png"))
        self.assertEqual(req.product_size_id, self.size.pk)
        # detail page renders history + form guardrails
        r = self.client.get(reverse("orders:detail", args=[order.order_number]))
        self.assertContains(r, "multipart/form-data")
        self.assertContains(r, 'name="supporting_image"')
        self.assertContains(r, 'name="quantity"')

    # ---------- dashboard ----------
    DASHBOARD_GETS = [
        "dashboard:home", "dashboard:products", "dashboard:product_create", "dashboard:categories",
        "dashboard:brands", "dashboard:orders", "dashboard:customers", "dashboard:inventory",
        "dashboard:coupons", "dashboard:coupon_create", "dashboard:promotions", "dashboard:reviews",
        "dashboard:returns", "dashboard:messages", "dashboard:homepage", "dashboard:delivery",
        "dashboard:reports", "dashboard:analytics",
    ]

    def test_dashboard_sections_owner_no_500(self):
        self.client.force_login(self.owner)
        for name in self.DASHBOARD_GETS:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 200, name)
        for name in ["dashboard:settings", "dashboard:staff", "dashboard:logs"]:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        self.assertEqual(self.client.get(reverse("dashboard:product_edit", args=[self.product.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:coupon_edit", args=[Coupon.objects.create(code="QA10", coupon_type="percent", value=Decimal("10")).pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:customer_detail", args=[self.customer.pk])).status_code, 200)

    def test_dashboard_permissions_matrix_no_500(self):
        # anon -> login redirect everywhere
        for name in self.DASHBOARD_GETS:
            r = self.client.get(reverse(name))
            self.assertEqual(r.status_code, 302, name)
            self.assertLess(r.status_code, 500)
        # customer -> denied (302 chain to account, never 200/500)
        self.client.force_login(self.customer)
        for name in self.DASHBOARD_GETS + ["dashboard:settings", "dashboard:staff", "dashboard:logs"]:
            r = self.client.get(reverse(name))
            self.assertIn(r.status_code, (302, 403), name)
        # support/warehouse cannot reach analytics/settings/staff/logs/products
        for user in (self.support, self.warehouse):
            self.client.force_login(user)
            for name in ["dashboard:analytics", "dashboard:settings", "dashboard:staff", "dashboard:logs", "dashboard:brands"]:
                self.assertIn(self.client.get(reverse(name)).status_code, (302, 403), f"{user.username} {name}")
        # manager CAN reach analytics+brands, cannot settings/staff/logs
        self.client.force_login(self.manager)
        self.assertEqual(self.client.get(reverse("dashboard:analytics")).status_code, 200)
        self.assertEqual(self.client.get(reverse("dashboard:brands")).status_code, 200)
        for name in ["dashboard:settings", "dashboard:staff", "dashboard:logs"]:
            self.assertIn(self.client.get(reverse(name)).status_code, (302, 403), name)

    def test_dashboard_writes(self):
        self.client.force_login(self.owner)
        # brand create (auto slug)
        r = self.client.post(reverse("dashboard:brands"), {"name": "QA New Brand"})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(Brand.objects.filter(name="QA New Brand", slug="qa-new-brand").exists())
        # category create with parent
        r = self.client.post(reverse("dashboard:categories"), {"name": "QA Child Cat", "parent": self.cat.pk, "slug": ""})
        self.assertLess(r.status_code, 500)
        # delivery rate create invalid scope target -> error, not 500
        r = self.client.post(reverse("dashboard:delivery"), {
            "kind": "rate", "scope": "locality", "charge": "50", "estimated_days": "1 day", "is_active": "on"})
        self.assertLess(r.status_code, 500)
        self.assertFalse(DeliveryRate.objects.filter(charge=Decimal("50")).exists())
        # delivery zone create
        r = self.client.post(reverse("dashboard:delivery"), {"kind": "zone", "name": "Khulna", "charge": "110", "estimated_days": "2 days", "is_active": "on"})
        self.assertTrue(DeliveryZone.objects.filter(name="Khulna").exists())
        # locality toggle
        from store_settings.models import DhakaLocality
        loc = DhakaLocality.objects.get(name="Gulshan 1")
        before = loc.is_active
        self.client.post(reverse("dashboard:delivery"), {"kind": "locality", "locality_id": loc.pk})
        loc.refresh_from_db()
        self.assertEqual(loc.is_active, not before)
        # stock adjust (form field is "quantity")
        self.size.refresh_from_db()
        _before = self.size.stock
        self.client.post(reverse("dashboard:stock_adjust", args=[self.size.pk]), {"quantity": 5, "note": "qa"})
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, _before + 5)
        self.assertTrue(StockMovement.objects.filter(product_size=self.size).exists())
        # analytics bad inputs must not 500
        for qs in [{"preset": "custom"}, {"preset": "custom", "start": "junk", "end": "alsojunk"},
                   {"preset": "previous_week"}, {"preset": "previous_year"}, {"preset": "bogus"}]:
            self.assertEqual(self.client.get(reverse("dashboard:analytics"), qs).status_code, 200, str(qs))

    def test_return_double_restock_guard(self):
        """Re-submitting completed+restock must not restock twice."""
        self.client.force_login(self.customer)
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        self.client.post(reverse("orders:checkout"), {
            "full_name": "QA", "phone": "01711111111", "email": "", "district": self.dhaka_district.pk,
            "address": "Addr", "payment_method": "cod", "idempotency_key": uuid.uuid4().hex})
        order = Order.objects.get()
        self.client.post(reverse("orders:request_return", args=[order.order_number]), {
            "request_type": "return", "reason": "other", "product_name": "QA Kurta", "quantity": 1})
        req = ReturnRequest.objects.get()
        self.size.refresh_from_db()
        baseline = self.size.stock
        self.client.force_login(self.support)
        for st in ["approved", "pickup_scheduled", "item_received", "inspection", "refund_processing", "refunded"]:
            self.client.post(reverse("dashboard:return_update", args=[req.pk]), {"status": st})
        self.client.post(reverse("dashboard:return_update", args=[req.pk]), {"status": "completed", "restock": "on"})
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, baseline + 1)
        # second identical submission (same-status completed + restock)
        self.client.post(reverse("dashboard:return_update", args=[req.pk]), {"status": "completed", "restock": "on"})
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, baseline + 1, "double restock bug")

    def test_static_assets_and_internal_links(self):
        urls = [reverse("core:home"), reverse("catalog:list"), self.product.get_absolute_url()]
        seen_static = set()
        for u in urls:
            r = self.client.get(u)
            self.assertEqual(r.status_code, 200, u)
            html = r.content.decode(errors="ignore")
            for path in re.findall(r'(?:src|href)="(/static/[^"?#]+)', html):
                seen_static.add(path)
            for path in set(re.findall(r'href="(/[^"]*)"', html)):
                if path.startswith("//") or path.startswith("/static/"):
                    continue
                rr = self.client.get(path)
                self.assertLess(rr.status_code, 500, f"broken link {path} from {u} -> {rr.status_code}")
                self.assertNotEqual(rr.status_code, 404, f"404 link {path} from {u}")
        missing = [p for p in sorted(seen_static) if finders.find(p[len("/static/"):]) is None]
        self.assertEqual(missing, [], f"missing static files: {missing}")

    def test_http_method_guards(self):
        # POST-only endpoints must 405 on GET, and vice versa no 500s
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("dashboard:return_update", args=[1])).status_code, 405)
        self.assertEqual(self.client.get(reverse("catalog:compare_toggle")).status_code, 405)
        self.assertEqual(self.client.post(reverse("catalog:compare_toggle"), {"product_id": "x"}).status_code, 302)
        # home accepts any method by design (function view); POST must not 500
        self.assertLess(self.client.post(reverse("core:home")).status_code, 500)


    def test_open_redirect_referer_blocked(self):
        evil = "https://evil.example/phish"
        r = self.client.post(reverse("catalog:compare_toggle"), {"product_id": self.product.pk},
                             HTTP_REFERER=evil)
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("evil.example", r.url)
        r = self.client.post(reverse("core:newsletter"), {"email": "x@example.com"}, HTTP_REFERER=evil)
        self.assertEqual(r.status_code, 302)
        self.assertNotIn("evil.example", r.url)
        # same-host referer still works
        r = self.client.post(reverse("catalog:compare_toggle"), {"product_id": self.product.pk},
                             HTTP_REFERER="http://testserver/shop/")
        self.assertEqual(r.url, "http://testserver/shop/")
