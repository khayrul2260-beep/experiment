import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from promotions.models import Coupon
from store_settings.models import DeliveryZone

User = get_user_model()


class DashboardPermissionMatrixTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"))
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        cls.owner = User.objects.create_user(username="owner", email="owner@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)
        cls.manager = User.objects.create_user(username="mgr", email="mgr@example.com", password="TestPass123!", role=User.Role.MANAGER, is_staff=True)
        cls.support = User.objects.create_user(username="sup", email="sup@example.com", password="TestPass123!", role=User.Role.SUPPORT)
        cls.warehouse = User.objects.create_user(username="wh", email="wh@example.com", password="TestPass123!", role=User.Role.WAREHOUSE)
        cls.customer = User.objects.create_user(username="cus", email="cus@example.com", password="TestPass123!")
        cls.buyer = User.objects.create_user(username="buyer", email="buyer@example.com", password="TestPass123!")
        # One order owned by buyer (via the service layer; no test client here).
        from orders.services import create_order
        cls.order, _ = create_order(user=cls.buyer, customer_name="Buy", customer_phone="01711111111",
                                    customer_email="buyer@example.com", district="Dhaka", delivery_area="",
                                    delivery_address="Addr", notes="", payment_method="cod",
                                    cart_items=[(cls.size, 1)])

    def setUp(self):
        cache.clear()
        self.order.refresh_from_db()
        self.order.status = Order.Status.PENDING
        self.order.payment_status = Order.PaymentStatus.PENDING
        self.order.save(update_fields=["status", "payment_status"])

    def _get(self, user, url_name, **kw):
        self.client.force_login(user)
        return self.client.get(reverse(url_name, kwargs=kw) if kw else reverse(url_name))

    def _denied(self, user, url_name):
        # Denied dashboard views 302 to dashboard home (they never render 200
        # with the protected section's content).
        self.client.force_login(user)
        r = self.client.get(reverse(url_name))
        self.assertEqual(r.status_code, 302)

    def test_warehouse_access_matrix(self):
        self.assertEqual(self._get(self.warehouse, "dashboard:inventory").status_code, 200)
        self.assertEqual(self._get(self.warehouse, "dashboard:orders").status_code, 200)
        for name in ["dashboard:products", "dashboard:coupons", "dashboard:settings", "dashboard:staff", "dashboard:customers"]:
            self._denied(self.warehouse, name)

    def test_support_access_matrix(self):
        self.assertEqual(self._get(self.support, "dashboard:reviews").status_code, 200)
        self.assertEqual(self._get(self.support, "dashboard:messages").status_code, 200)
        self.assertEqual(self._get(self.support, "dashboard:returns").status_code, 200)
        for name in ["dashboard:inventory", "dashboard:products", "dashboard:coupons"]:
            self._denied(self.support, name)

    def test_manager_cannot_access_owner_only_sections(self):
        for name in ["dashboard:settings", "dashboard:staff", "dashboard:logs"]:
            self._denied(self.manager, name)
        self.assertEqual(self._get(self.manager, "dashboard:products").status_code, 200)
        self.assertEqual(self._get(self.manager, "dashboard:reports").status_code, 200)

    def test_customer_redirected_from_dashboard_home(self):
        self.client.force_login(self.customer)
        r = self.client.get(reverse("dashboard:home"), follow=True)
        self.assertRedirects(r, reverse("accounts:dashboard"))

    def test_inactive_staff_has_no_access(self):
        inactive = User.objects.create_user(username="inact", email="inact@example.com", password="TestPass123!", role=User.Role.MANAGER, is_active=False)
        self.client.force_login(inactive)
        r = self.client.get(reverse("dashboard:products"))
        self.assertEqual(r.status_code, 302)
        # Home must also refuse inactive staff (no overview leak).
        r = self.client.get(reverse("dashboard:home"), follow=True)
        # Inactive users are anonymous to the auth layer -> bounced to login.
        self.assertContains(r, "Log In")

    def test_warehouse_cannot_mark_paid_but_can_ship(self):
        self.client.force_login(self.warehouse)
        self.client.post(reverse("dashboard:order_update", args=[self.order.order_number]),
                         {"status": "shipped", "payment_status": "paid", "note": "packed"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.SHIPPED)
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.PENDING)  # finance ignored

    def test_support_can_confirm_but_not_cancel_or_pay(self):
        self.client.force_login(self.support)
        self.client.post(reverse("dashboard:order_update", args=[self.order.order_number]),
                         {"status": "cancelled", "payment_status": "paid", "note": ""})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.PENDING)
        self.client.post(reverse("dashboard:order_update", args=[self.order.order_number]),
                         {"status": "confirmed", "payment_status": "pending", "note": "called customer"})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CONFIRMED)

    def test_manager_can_update_payment_and_cancel(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("dashboard:order_update", args=[self.order.order_number]),
                         {"status": "cancelled", "payment_status": "refunded", "note": ""})
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)
        self.assertEqual(self.order.payment_status, Order.PaymentStatus.REFUNDED)

    def test_staff_role_assignment_rules(self):
        self.client.force_login(self.owner)
        target = User.objects.create_user(username="tgt", email="tgt@example.com", password="TestPass123!")
        self.client.post(reverse("dashboard:staff"), {"email": "tgt@example.com", "role": "warehouse"})
        target.refresh_from_db()
        self.assertEqual(target.role, "warehouse")
        self.assertFalse(target.is_staff)  # warehouse gets no Django-admin access
        self.client.post(reverse("dashboard:staff"), {"email": "tgt@example.com", "role": "manager"})
        target.refresh_from_db()
        self.assertTrue(target.is_staff)
        # Manager cannot use staff endpoint at all.
        self.client.force_login(self.manager)
        self.client.post(reverse("dashboard:staff"), {"email": "tgt@example.com", "role": "owner"})
        target.refresh_from_db()
        self.assertEqual(target.role, "manager")
        # Owner cannot demote themselves.
        self.client.force_login(self.owner)
        self.client.post(reverse("dashboard:staff"), {"email": "owner@example.com", "role": "support"})
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, "owner")

    def test_support_cannot_view_staff_customer_detail(self):
        # Support may view customers, but not staff accounts via customer_detail.
        self.client.force_login(self.support)
        r = self.client.get(reverse("dashboard:customer_detail", args=[self.owner.pk]))
        self.assertEqual(r.status_code, 404)
        r = self.client.get(reverse("dashboard:customer_detail", args=[self.buyer.pk]))
        self.assertEqual(r.status_code, 200)

    def test_order_detail_selects_render_choices(self):
        self.client.force_login(self.owner)
        r = self.client.get(reverse("dashboard:order_detail", args=[self.order.order_number]))
        self.assertContains(r, '<option value="confirmed"')
        self.assertContains(r, '<option value="paid"')

    def test_dashboard_product_creation(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("dashboard:product_create"), {
            "name": "Dash Tee", "slug": "dash-tee", "category": self.product.category.pk,
            "short_description": "s", "description": "d", "price": "700", "compare_at_price": "",
            "sku": "DASH1", "is_active": "on",
            "sizes-TOTAL_FORMS": "1", "sizes-INITIAL_FORMS": "0", "sizes-MIN_NUM_FORMS": "0", "sizes-MAX_NUM_FORMS": "1000",
            "sizes-0-size": "M", "sizes-0-price_delta": "0", "sizes-0-stock": "7", "sizes-0-sort_order": "0", "sizes-0-is_active": "on",
        })
        self.assertRedirects(r, reverse("dashboard:products"))
        p = Product.objects.get(slug="dash-tee")
        self.assertEqual(p.sizes.get().stock, 7)

    def test_dashboard_coupon_creation(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("dashboard:coupon_create"), {
            "code": "dash20", "coupon_type": "percent", "value": "20", "min_order_amount": "0",
            "max_discount": "", "starts_at": "", "expires_at": "", "usage_limit": "", "per_customer_limit": "1", "is_active": "on"})
        self.assertTrue(Coupon.objects.filter(code="DASH20").exists())


class DashboardContentActionsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = User.objects.create_user(username="o2", email="o2@example.com", password="TestPass123!", role=User.Role.OWNER, is_staff=True)
        cls.manager = User.objects.create_user(username="m2", email="m2@example.com", password="TestPass123!", role=User.Role.MANAGER, is_staff=True)

    def setUp(self):
        cache.clear()

    def test_homepage_faq_and_delivery_zone_save(self):
        from core.models import FAQ
        from store_settings.models import DeliveryZone
        self.client.force_login(self.manager)
        r = self.client.post(reverse("dashboard:homepage"), {"kind": "faq", "question": "Test Q?", "answer": "Test A.", "sort_order": 5, "is_active": "on"})
        self.assertRedirects(r, reverse("dashboard:homepage"))
        self.assertTrue(FAQ.objects.filter(question="Test Q?").exists())
        r = self.client.post(reverse("dashboard:delivery"), {"name": "Barishal", "charge": "130", "estimated_days": "3-5 working days", "is_default": "", "is_active": "on", "sort_order": 9})
        self.assertRedirects(r, reverse("dashboard:delivery"))
        self.assertEqual(DeliveryZone.objects.get(name="Barishal").charge, Decimal("130"))

    def test_settings_owner_only_post(self):
        self.client.force_login(self.manager)
        r = self.client.post(reverse("dashboard:settings"), {"store_name": "HACKED"})
        self.assertEqual(r.status_code, 302)  # bounced by section guard
        from store_settings.models import SiteSettings
        self.assertNotEqual(SiteSettings.load().store_name, "HACKED")
        self.client.force_login(self.owner)
        r = self.client.get(reverse("dashboard:settings"))
        self.assertEqual(r.status_code, 200)
