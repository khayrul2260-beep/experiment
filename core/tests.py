import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from promotions.models import Coupon
from store_settings.models import DeliveryZone, District, Division

User = get_user_model()


class BaseShopTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(
            name="Test Tee", slug="test-tee", category=cls.cat,
            price=Decimal("1000"), compare_at_price=Decimal("1250"), sku="TEST1")
        cls.size_m = ProductSize.objects.create(product=cls.product, size="M", stock=5)
        cls.size_l = ProductSize.objects.create(product=cls.product, size="L", stock=0)
        div = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        cls.dhaka_district = District.objects.create(name="Dhaka", division=div, slug="dhaka")
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        cls.user = User.objects.create_user(username="buyer", email="buyer@example.com", password="TestPass123!")
        cls.owner = User.objects.create_user(username="owner", email="owner@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)
        cls.support = User.objects.create_user(username="support", email="support@example.com", password="TestPass123!", role=User.Role.SUPPORT, is_staff=True)

    def add_to_cart(self, size=None, qty=1):
        return self.client.post(reverse("cart:add"), {"size_id": (size or self.size_m).pk, "quantity": qty})

    def checkout_data(self, **kw):
        data = {"full_name": "Test Buyer", "phone": "01711111111", "email": "buyer@example.com",
                "district": self.dhaka_district.pk, "delivery_area": "Mirpur", "address": "House 1, Road 2",
                "payment_method": "cod", "idempotency_key": uuid.uuid4().hex}
        data.update(kw)
        return data


class CatalogTests(BaseShopTest):
    def test_home_and_list(self):
        self.assertEqual(self.client.get(reverse("core:home")).status_code, 200)
        r = self.client.get(reverse("catalog:list"))
        self.assertContains(r, "Test Tee")
        r = self.client.get(reverse("catalog:list"), {"q": "nope-not-found"})
        self.assertNotContains(r, "Test Tee")

    def test_detail_shows_sizes_and_out_of_stock(self):
        r = self.client.get(self.product.get_absolute_url())
        self.assertContains(r, "Test Tee")
        self.assertContains(r, "Out of stock")  # L size

    def test_cannot_add_out_of_stock_size(self):
        r = self.add_to_cart(size=self.size_l, qty=1)
        self.assertEqual(r.status_code, 302)
        from cart.services import get_cart
        # fresh request cart check via page
        self.assertNotContains(self.client.get(reverse("cart:page")), "Test Tee")

    def test_cannot_exceed_stock(self):
        r = self.add_to_cart(qty=99)
        self.assertRedirects(r, self.product.get_absolute_url())
        self.assertNotContains(self.client.get(reverse("cart:page")), "Test Tee")


class CartAndCheckoutTests(BaseShopTest):
    def test_guest_cart_and_checkout_creates_order_and_decrements_stock(self):
        self.add_to_cart(qty=2)
        r = self.client.get(reverse("cart:page"))
        self.assertContains(r, "Test Tee")
        r = self.client.post(reverse("orders:checkout"), self.checkout_data())
        self.assertEqual(r.status_code, 302)
        order = Order.objects.get()
        self.assertEqual(order.subtotal, Decimal("2000"))
        self.assertEqual(order.delivery_charge, Decimal("60"))
        self.assertEqual(order.grand_total, Decimal("2060"))
        self.size_m.refresh_from_db()
        self.assertEqual(self.size_m.stock, 3)

    def test_duplicate_submission_same_idempotency_no_second_order(self):
        self.add_to_cart(qty=1)
        key = uuid.uuid4().hex
        self.client.post(reverse("orders:checkout"), self.checkout_data(idempotency_key=key))
        self.add_to_cart(qty=1)
        self.client.post(reverse("orders:checkout"), self.checkout_data(idempotency_key=key))
        self.assertEqual(Order.objects.count(), 1)

    def test_coupon_percent_and_minimum(self):
        coupon = Coupon.objects.create(code="SAVE15", coupon_type=Coupon.Type.PERCENT, value=Decimal(15), min_order_amount=Decimal(500))
        ok, _, discount = coupon.validate(Decimal("1000"))
        self.assertTrue(ok)
        self.assertEqual(discount, Decimal("150"))
        coupon2 = Coupon.objects.create(code="MIN5000", coupon_type=Coupon.Type.PERCENT, value=Decimal(10), min_order_amount=Decimal(5000))
        ok, _, _ = coupon2.validate(Decimal("1000"))
        self.assertFalse(ok)

    def test_coupon_applied_at_checkout(self):
        Coupon.objects.create(code="SAVE15", coupon_type=Coupon.Type.PERCENT, value=Decimal(15), min_order_amount=Decimal(500))
        self.add_to_cart(qty=1)
        self.client.post(reverse("orders:checkout"), self.checkout_data(coupon_code="SAVE15"))
        order = Order.objects.get()
        self.assertEqual(order.discount, Decimal("150"))

    def test_guest_cart_merges_on_login(self):
        self.add_to_cart(qty=1)
        self.client.post(reverse("accounts:login"), {"email": "buyer@example.com", "password": "TestPass123!"})
        r = self.client.get(reverse("cart:page"))
        self.assertContains(r, "Test Tee")

    def test_buy_now_checkout(self):
        r = self.client.post(reverse("cart:buy_now"), {"size_id": self.size_m.pk, "quantity": 1})
        self.assertRedirects(r, reverse("orders:checkout"))
        r = self.client.post(reverse("orders:checkout"), self.checkout_data())
        self.assertEqual(Order.objects.count(), 1)


class TrackingTests(BaseShopTest):
    def _make_order(self):
        self.add_to_cart(qty=1)
        self.client.post(reverse("orders:checkout"), self.checkout_data(phone="01799999999"))
        return Order.objects.get()

    def test_guest_tracking_requires_matching_phone(self):
        order = self._make_order()
        self.client.logout()
        # wrong phone
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01000000000"})
        self.assertRedirects(r, reverse("orders:track"))
        # correct phone
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01799999999"})
        self.assertRedirects(r, reverse("orders:tracked_detail", args=[order.order_number]))
        r = self.client.get(reverse("orders:tracked_detail", args=[order.order_number]))
        self.assertContains(r, order.order_number)

    def test_other_user_cannot_view_order_detail(self):
        order = self._make_order()
        other = User.objects.create_user(username="other", email="other@example.com", password="TestPass123!")
        self.client.force_login(other)
        r = self.client.get(reverse("orders:detail", args=[order.order_number]))
        self.assertEqual(r.status_code, 404)  # no leak / no existence oracle content

    def test_my_orders_login_protected(self):
        r = self.client.get(reverse("accounts:my_orders"))
        self.assertEqual(r.status_code, 302)


class AuthTests(BaseShopTest):
    def test_register_and_login_logout(self):
        r = self.client.post(reverse("accounts:register"), {
            "full_name": "New User", "email": "newuser@example.com", "phone": "01700000000",
            "password1": "Str0ngPass!xyz", "password2": "Str0ngPass!xyz"})
        self.assertTrue(User.objects.filter(email="newuser@example.com").exists())
        self.client.post(reverse("accounts:logout"))
        r = self.client.post(reverse("accounts:login"), {"email": "newuser@example.com", "password": "Str0ngPass!xyz"})
        self.assertRedirects(r, reverse("accounts:dashboard"))

    def test_wrong_password_rejected(self):
        r = self.client.post(reverse("accounts:login"), {"email": "buyer@example.com", "password": "wrong"})
        self.assertContains(r, "Invalid email or password")

    def test_wishlist_login_required_persistence(self):
        self.client.force_login(self.user)
        self.client.post(reverse("accounts:wishlist_toggle"), {"product_id": self.product.pk})
        r = self.client.get(reverse("accounts:wishlist"))
        self.assertContains(r, "Test Tee")

    def test_guest_wishlist_session(self):
        self.client.post(reverse("accounts:wishlist_toggle"), {"product_id": self.product.pk})
        r = self.client.get(reverse("accounts:wishlist"))
        self.assertContains(r, "Test Tee")


class ReviewReturnContactTests(BaseShopTest):
    def test_review_needs_login_and_moderation(self):
        self.client.post(self.product.get_absolute_url(), {"rating": 5, "body": "Great"})
        from reviews.models import Review
        self.assertEqual(Review.objects.count(), 0)  # guest blocked
        self.client.force_login(self.user)
        self.client.post(self.product.get_absolute_url(), {"rating": 5, "body": "Great quality"})
        review = Review.objects.get()
        self.assertFalse(review.is_approved)  # pending moderation

    def test_return_request_flow(self):
        self.client.force_login(self.user)
        self.add_to_cart(qty=1)
        self.client.post(reverse("orders:checkout"), self.checkout_data())
        order = Order.objects.get()
        r = self.client.post(reverse("orders:request_return", args=[order.order_number]),
                             {"request_type": "return", "reason": "damaged", "message": "Broken", "product_name": "Test Tee"})
        self.assertEqual(r.status_code, 302)
        from returns.models import ReturnRequest
        self.assertTrue(ReturnRequest.objects.exists())

    def test_contact_form(self):
        r = self.client.post(reverse("core:contact"), {"name": "A", "email": "a@example.com", "subject": "Hi", "message": "Hello"})
        self.assertRedirects(r, reverse("core:contact"))
        from core.models import ContactMessage
        self.assertTrue(ContactMessage.objects.exists())

    def test_contact_form_invalid_displays_field_errors(self):
        r = self.client.post(reverse("core:contact"), {"email": "not-an-email", "message": "Hello"})
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn("name", html)
        self.assertIn("This field is required", html)

    def test_contact_form_invalid_repopulates_values(self):
        r = self.client.post(reverse("core:contact"), {"name": "John Doe", "email": "bad-email", "message": "Test message"})
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn('value="John Doe"', html)
        self.assertIn('value="bad-email"', html)
        self.assertIn("Test message", html)

    def test_contact_form_valid_still_succeeds(self):
        r = self.client.post(reverse("core:contact"), {"name": "A", "email": "a@example.com", "subject": "Hi", "message": "Hello"})
        self.assertRedirects(r, reverse("core:contact"))
        from core.models import ContactMessage
        self.assertTrue(ContactMessage.objects.exists())


class DashboardPermissionTests(BaseShopTest):
    def test_customer_cannot_access_dashboard(self):
        self.client.force_login(self.user)
        r = self.client.get(reverse("dashboard:home"), follow=True)
        self.assertContains(r, "My Account")  # redirected to customer dashboard, not admin

    def test_support_can_view_orders_but_not_products(self):
        self.client.force_login(self.support)
        self.assertEqual(self.client.get(reverse("dashboard:orders")).status_code, 200)
        r = self.client.get(reverse("dashboard:products"), follow=True)
        self.assertRedirects(r, reverse("dashboard:home"))

    def test_owner_dashboard_and_order_update(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("dashboard:home")).status_code, 200)
        self.client.logout()
        self.add_to_cart(qty=1)
        self.client.post(reverse("orders:checkout"), self.checkout_data())
        order = Order.objects.get()
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:order_update", args=[order.order_number]),
                         {"status": "confirmed", "payment_status": "paid", "note": "ok"})
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CONFIRMED)
        self.assertEqual(order.payment_status, Order.PaymentStatus.PAID)

    def test_inventory_adjustment(self):
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:stock_adjust", args=[self.size_m.pk]), {"quantity": 10, "note": "restock"})
        self.size_m.refresh_from_db()
        self.assertEqual(self.size_m.stock, 15)


class AuditRegressionTests(BaseShopTest):
    """Post-development audit (2026-12-12) regression coverage."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_seed_demo_never_creates_users_in_production(self):
        from django.contrib.auth import get_user_model as _gum
        from django.core.management import call_command
        from django.test import override_settings
        from io import StringIO
        U = _gum()
        U.objects.filter(email__in=["admin@safaloom.com", "customer@example.com"]).delete()
        out = StringIO()
        import tempfile
        with override_settings(DEBUG=False, MEDIA_ROOT=tempfile.mkdtemp(prefix="safaloom-seed-test-")):
            call_command("seed_demo", stdout=out, verbosity=0)
        self.assertIn("skipping demo user creation", out.getvalue())
        self.assertFalse(U.objects.filter(email="admin@safaloom.com").exists())
        self.assertFalse(U.objects.filter(email="customer@example.com").exists())

    def test_production_refuses_dev_secret_key(self):
        import os
        import subprocess
        import sys
        from django.conf import settings as dj_settings
        env = {k: v for k, v in os.environ.items() if k not in ("SECRET_KEY", "DATABASE_URL")}
        env["DEBUG"] = "False"
        result = subprocess.run(
            [sys.executable, "manage.py", "check"],
            cwd=str(dj_settings.BASE_DIR), env=env,
            capture_output=True, text=True, timeout=120,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("SECRET_KEY must be set", result.stdout + result.stderr)

    def test_order_success_requires_verification_for_guest(self):
        self.add_to_cart(qty=1)
        self.client.post(reverse("orders:checkout"), self.checkout_data(phone="01733333333"))
        order = Order.objects.get()
        from django.test import Client
        fresh = Client()
        r = fresh.get(reverse("orders:success", args=[order.order_number]), follow=True)
        self.assertRedirects(r, reverse("orders:track"))

    def test_tracking_page_gets_do_not_lock_out(self):
        self.add_to_cart(qty=1)
        self.client.post(reverse("orders:checkout"), self.checkout_data(phone="01744444444"))
        order = Order.objects.get()
        for _ in range(12):
            self.client.get(reverse("orders:track"))
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01744444444"})
        self.assertRedirects(r, reverse("orders:tracked_detail", args=[order.order_number]))


class LegacyUiReplicationTests(BaseShopTest):
    """Visual-replication regression checks (legacy experiment UI)."""

    def test_about_page_renders_story(self):
        r = self.client.get(reverse("core:about"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "nafi-topbar")
        self.assertContains(r, "Modesty")  # story title/body from SiteSettings

    def test_home_legacy_section_order_and_nav(self):
        r = self.client.get(reverse("core:home"))
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        for marker in ["hero-slider", "second-hero", "feature-strip", "Shop by Category", "nafi-navbar", "shopDropdown", "logo_brand"]:
            self.assertIn(marker, html)
        # Section order: categories before featured/all/new (when present in seeded test data)
        self.assertLess(html.index("Shop by Category"), html.index("nafi-footer"))

    def test_dashboard_legacy_shell_hooks(self):
        from django.contrib.auth import get_user_model
        owner = get_user_model().objects.create_user(username="uiowner", email="uiowner@example.com", password="TestPass123!", role="owner", is_staff=True)
        self.client.force_login(owner)
        r = self.client.get(reverse("dashboard:home"))
        self.assertEqual(r.status_code, 200)
        for marker in ["top-navbar", "sidebar-header", "sidebar-collapse-btn", "search-box", "menu-title"]:
            self.assertContains(r, marker)
