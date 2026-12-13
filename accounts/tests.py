from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase, TransactionTestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import Address, Notification, WishlistItem
from catalog.models import Category, Product, ProductSize
from orders.services import OrderError
from store_settings.models import Division, District, DhakaLocality, DeliveryZone

User = get_user_model()


class AccountsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cls.cat, price=Decimal("500"))
        cls.user = User.objects.create_user(username="a", email="a@example.com", password="TestPass123!")
        cls.other = User.objects.create_user(username="b", email="b@example.com", password="TestPass123!")

    def setUp(self):
        cache.clear()

    def test_profile_requires_login_and_updates(self):
        self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 302)
        self.client.force_login(self.user)
        r = self.client.post(reverse("accounts:profile"), {"full_name": "A B", "phone": "0171", "district": "Dhaka", "address": "Mirpur"})
        self.assertRedirects(r, reverse("accounts:profile"))
        self.user.profile.refresh_from_db()
        self.assertEqual(self.user.profile.full_name, "A B")

    def test_address_ownership_on_delete(self):
        addr = Address.objects.create(user=self.other, full_name="B", phone="017", district="Dhaka", address="X")
        self.client.force_login(self.user)
        r = self.client.post(reverse("accounts:address_delete", args=[addr.pk]))
        self.assertEqual(r.status_code, 404)
        self.assertTrue(Address.objects.filter(pk=addr.pk).exists())

    def test_address_add_sets_single_default(self):
        self.client.force_login(self.user)
        a1 = Address.objects.create(user=self.user, full_name="A", phone="017", district="Dhaka", address="X", is_default=True)
        self.client.post(reverse("accounts:address_add"), {"label": "Office", "full_name": "A", "phone": "017",
                                                           "district": "Sylhet", "area": "", "address": "Y", "is_default": "on"})
        a1.refresh_from_db()
        self.assertFalse(a1.is_default)
        self.assertTrue(self.user.addresses.filter(is_default=True).exists())

    def test_password_reset_sends_email(self):
        r = self.client.post(reverse("accounts:password_reset"), {"email": "a@example.com"})
        self.assertRedirects(r, reverse("accounts:password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("a@example.com", mail.outbox[0].to)

    def test_password_change(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("accounts:password_change"), {
            "old_password": "TestPass123!", "new_password1": "NewStr0ng!pass", "new_password2": "NewStr0ng!pass"})
        self.assertRedirects(r, reverse("accounts:dashboard"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("NewStr0ng!pass"))

    def test_login_rate_limit_blocks_after_repeated_failures(self):
        for _ in range(8):
            self.client.post(reverse("accounts:login"), {"email": "a@example.com", "password": "wrong"})
        r = self.client.post(reverse("accounts:login"), {"email": "a@example.com", "password": "TestPass123!"})
        self.assertContains(r, "Too many login attempts")

    def test_google_unconfigured_redirects_with_message(self):
        with self.settings(GOOGLE_CLIENT_ID="", GOOGLE_CLIENT_SECRET=""):
            r = self.client.get(reverse("accounts:google_login"), follow=True)
            self.assertRedirects(r, reverse("accounts:login"))
            self.assertContains(r, "not configured")
            login_page = self.client.get(reverse("accounts:login"))
            self.assertNotContains(login_page, "Continue with Google")

    def test_register_duplicate_email_rejected(self):
        r = self.client.post(reverse("accounts:register"), {
            "full_name": "Dup", "email": "a@example.com", "phone": "",
            "password1": "Str0ngPass!xyz", "password2": "Str0ngPass!xyz"})
        self.assertContains(r, "already exists")
        self.assertEqual(User.objects.filter(email="a@example.com").count(), 1)

    def test_wishlist_toggle_add_then_remove(self):
        self.client.force_login(self.user)
        self.client.post(reverse("accounts:wishlist_toggle"), {"product_id": self.product.pk})
        self.assertTrue(WishlistItem.objects.filter(user=self.user, product=self.product).exists())
        self.client.post(reverse("accounts:wishlist_toggle"), {"product_id": self.product.pk})
        self.assertFalse(WishlistItem.objects.filter(user=self.user, product=self.product).exists())


class PasswordResetFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="flow", email="flow@example.com", password="OldPass123!")

    def test_full_reset_flow_from_email_link(self):
        import re
        self.client.post(reverse("accounts:password_reset"), {"email": "flow@example.com"})
        self.assertEqual(len(mail.outbox), 1)
        body = mail.outbox[0].body
        m = re.search(r"/accounts/password-reset/([^/\s]+)/([^/\s]+)/", body)
        self.assertIsNotNone(m, f"reset link not found in email body: {body!r}")
        uidb64, token = m.group(1), m.group(2)
        # Django redirects the token URL to a ".../set-password/" URL (hides token).
        r = self.client.get(reverse("accounts:password_reset_confirm", args=[uidb64, token]), follow=True)
        self.assertEqual(r.status_code, 200)
        confirm_url = r.redirect_chain[-1][0] if r.redirect_chain else reverse("accounts:password_reset_confirm", args=[uidb64, token])
        r = self.client.post(confirm_url,
                             {"new_password1": "BrandNew!pass99", "new_password2": "BrandNew!pass99"})
        self.assertRedirects(r, reverse("accounts:password_reset_complete"))
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("BrandNew!pass99"))


# -------------------- Notification Model Tests --------------------

class NotificationModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="nuser", email="n@example.com", password="TestPass123!")
        cls.other = User.objects.create_user(username="nother", email="n2@example.com", password="TestPass123!")

    def test_notification_creation_defaults(self):
        n = Notification.objects.create(
            recipient=self.user, notification_type=Notification.Type.INFO,
            title="Hello", message="Test message",
        )
        self.assertFalse(n.is_read)
        self.assertIsNone(n.read_at)
        self.assertFalse(n.is_important)
        self.assertIsNone(n.dedupe_key)
        self.assertIsNotNone(n.created_at)
        self.assertEqual(str(n), "Hello — n@example.com")

    def test_mark_read_sets_read_at(self):
        n = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="T", message="M")
        self.assertFalse(n.is_read)
        changed = n.mark_read()
        self.assertTrue(changed)
        n.refresh_from_db()
        self.assertTrue(n.is_read)
        self.assertIsNotNone(n.read_at)

    def test_mark_read_idempotent(self):
        n = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="T", message="M")
        n.mark_read()
        changed = n.mark_read()
        self.assertFalse(changed)  # already read, no change

    def test_dedupe_prevents_duplicate_per_recipient(self):
        Notification.objects.create(
            recipient=self.user, notification_type=Notification.Type.ORDER,
            title="Order", message="Placed", dedupe_key="order:placed:SL-0001",
        )
        # Same dedupe_key for same user should violate the constraint
        # full_clean() in save() catches this as ValidationError before the DB level
        try:
            with transaction.atomic():
                Notification.objects.create(
                    recipient=self.user, notification_type=Notification.Type.ORDER,
                    title="Order", message="Placed", dedupe_key="order:placed:SL-0001",
                )
        except (ValidationError, IntegrityError):
            pass
        # Same dedupe_key for a different user is allowed
        Notification.objects.create(
            recipient=self.other, notification_type=Notification.Type.ORDER,
            title="Order", message="Placed", dedupe_key="order:placed:SL-0001",
        )
        self.assertEqual(Notification.objects.filter(dedupe_key="order:placed:SL-0001").count(), 2)

    def test_null_dedupe_key_allows_duplicates(self):
        n1 = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="T", message="M")
        n2 = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="T", message="M")
        self.assertEqual(Notification.objects.filter(recipient=self.user).count(), 2)

    def test_ordering_by_created_at_desc(self):
        n1 = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="First", message="M")
        n2 = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="Second", message="M")
        qs = Notification.objects.filter(recipient=self.user)
        self.assertEqual(qs.first(), n2)
        self.assertEqual(qs.last(), n1)

    def test_create_rejects_unsafe_target_url(self):
        """Notification.objects.create() must reject unsafe target_url values."""
        for unsafe_url in ["javascript:alert(1)", "data:text/html,<script>", "vbscript:msgbox(1)",
                           "http://evil.com/", "https://evil.com/path", "//evil.com/path",
                           "ftp://evil.com/", "file:///etc/passwd", "orders/my/SL-0001/"]:
            with self.assertRaises(ValidationError):
                Notification.objects.create(
                    recipient=self.user, notification_type=Notification.Type.INFO,
                    title="Unsafe", message="M", target_url=unsafe_url,
                )
        # No unsafe notifications should have been saved
        self.assertEqual(Notification.objects.filter(title="Unsafe").count(), 0)

    def test_save_rejects_unsafe_target_url(self):
        """Calling save() with an unsafe target_url must be rejected."""
        n = Notification(
            recipient=self.user, notification_type=Notification.Type.INFO,
            title="Unsafe", message="M", target_url="javascript:alert(1)",
        )
        with self.assertRaises(ValidationError):
            n.save()
        # The object should not exist in the database
        self.assertEqual(Notification.objects.filter(title="Unsafe").count(), 0)

    def test_save_accepts_valid_internal_url(self):
        """Valid internal paths with query strings and fragments can be saved."""
        n = Notification.objects.create(
            recipient=self.user, notification_type=Notification.Type.ORDER,
            title="Order", message="Placed", target_url="/orders/my/SL-0001/?tab=items#section",
        )
        self.assertEqual(n.target_url, "/orders/my/SL-0001/?tab=items#section")
        self.assertEqual(Notification.objects.filter(title="Order").count(), 1)

    def test_existing_unsafe_url_produces_no_clickable_link(self):
        """safe_target_url returns None for unsafe URLs (second security layer)."""
        # Simulate a pre-existing record with an unsafe URL that somehow exists in DB
        n = Notification(
            recipient=self.user, notification_type=Notification.Type.INFO,
            title="Legacy", message="M", target_url="javascript:alert(1)",
        )
        # Can't save via ORN (save() validates), so use raw SQL to insert
        from django.db import connection
        with connection.cursor() as cursor:
            cursor.execute(
                "INSERT INTO accounts_notification (recipient_id, notification_type, title, message, target_url, is_read, is_important, created_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                [self.user.pk, "info", "Legacy", "M", "javascript:alert(1)", 0, 0, timezone.now()],
            )
        n = Notification.objects.get(title="Legacy")
        self.assertIsNone(n.safe_target_url)
        # Clean up
        n.delete()

    def test_safe_target_url_accepts_internal_path(self):
        n = Notification.objects.create(
            recipient=self.user, notification_type=Notification.Type.ORDER,
            title="Order", message="M", target_url="/orders/my/SL-0001/",
        )
        self.assertEqual(n.safe_target_url, "/orders/my/SL-0001/")

    def test_safe_target_url_accepts_internal_path_with_query_and_fragment(self):
        n = Notification.objects.create(
            recipient=self.user, notification_type=Notification.Type.ORDER,
            title="Order", message="M", target_url="/orders/my/SL-0001/?tab=items#section",
        )
        self.assertEqual(n.safe_target_url, "/orders/my/SL-0001/?tab=items#section")

    def test_safe_target_url_rejects_empty(self):
        n = Notification.objects.create(
            recipient=self.user, notification_type=Notification.Type.INFO,
            title="T", message="M", target_url="",
        )
        self.assertIsNone(n.safe_target_url)

    def test_safe_target_url_rejects_unsafe_schemes(self):
        for scheme in ["javascript:", "data:", "vbscript:", "file:", "ftp:"]:
            n = Notification(
                recipient=self.user, notification_type=Notification.Type.INFO,
                title="T", message="M", target_url=scheme + "//evil.com",
            )
            with self.assertRaises(ValidationError):
                n.full_clean()
            self.assertIsNone(n.safe_target_url)

    def test_safe_target_url_rejects_external_http_https(self):
        for url in ["http://evil.com/", "https://evil.com/path", "http://evil.com/?x=1"]:
            n = Notification(
                recipient=self.user, notification_type=Notification.Type.INFO,
                title="T", message="M", target_url=url,
            )
            with self.assertRaises(ValidationError):
                n.full_clean()
            self.assertIsNone(n.safe_target_url)

    def test_safe_target_url_rejects_protocol_relative(self):
        n = Notification(
            recipient=self.user, notification_type=Notification.Type.INFO,
            title="T", message="M", target_url="//evil.com/path",
        )
        with self.assertRaises(ValidationError):
            n.full_clean()
        self.assertIsNone(n.safe_target_url)

    def test_safe_target_url_rejects_non_slash_path(self):
        n = Notification(
            recipient=self.user, notification_type=Notification.Type.INFO,
            title="T", message="M", target_url="orders/my/SL-0001/",
        )
        with self.assertRaises(ValidationError):
            n.full_clean()
        self.assertIsNone(n.safe_target_url)


# -------------------- Notification Security Tests --------------------

class NotificationSecurityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="secuser", email="sec@example.com", password="TestPass123!")
        cls.other = User.objects.create_user(username="secother", email="sec2@example.com", password="TestPass123!")
        cls.notification = Notification.objects.create(
            recipient=cls.user, notification_type=Notification.Type.ORDER,
            title="Private", message="Only for owner", dedupe_key="sec:order:1",
        )

    def test_user_sees_own_notifications(self):
        self.client.force_login(self.user)
        r = self.client.get(reverse("accounts:notifications"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Private")
        self.assertContains(r, "Only for owner")

    def test_user_cannot_see_other_users_notifications(self):
        self.client.force_login(self.user)
        # Create a notification for 'other'
        Notification.objects.create(recipient=self.other, notification_type=Notification.Type.INFO, title="Other", message="Secret")
        r = self.client.get(reverse("accounts:notifications"))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, "Secret")

    def test_user_cannot_mark_other_users_notification_read(self):
        self.client.force_login(self.user)
        r = self.client.post(reverse("accounts:notification_read", args=[self.notification.pk]))
        # Should be 404 because the notification belongs to self.user but... wait, it DOES belong to self.user
        # Let me test with other's notification instead
        other_notif = Notification.objects.create(recipient=self.other, notification_type=Notification.Type.INFO, title="Other", message="Secret")
        r = self.client.post(reverse("accounts:notification_read", args=[other_notif.pk]))
        self.assertEqual(r.status_code, 404)
        other_notif.refresh_from_db()
        self.assertFalse(other_notif.is_read)

    def test_user_cannot_mark_all_other_users_notifications_read(self):
        self.client.force_login(self.user)
        Notification.objects.create(recipient=self.other, notification_type=Notification.Type.INFO, title="Other", message="Secret")
        r = self.client.post(reverse("accounts:notification_read_all"))
        self.assertRedirects(r, reverse("accounts:notifications"))
        self.other.notifications.filter(is_read=False).exists()  # other's notifications should still be unread
        other_unread = Notification.objects.filter(recipient=self.other, is_read=False).count()
        self.assertEqual(other_unread, 1)

    def test_guest_cannot_access_notification_center(self):
        r = self.client.get(reverse("accounts:notifications"))
        self.assertEqual(r.status_code, 302)  # redirect to login

    def test_guest_cannot_mark_notification_read(self):
        r = self.client.post(reverse("accounts:notification_read", args=[self.notification.pk]))
        self.assertEqual(r.status_code, 302)  # redirect to login

    def test_unread_count_is_user_specific(self):
        self.client.force_login(self.user)
        # Create 2 unread for user, 1 unread for other
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="U1", message="M")
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="U2", message="M")
        Notification.objects.create(recipient=self.other, notification_type=Notification.Type.INFO, title="U3", message="M")

        r = self.client.get(reverse("accounts:notification_count"))
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertEqual(data["unread_count"], 3)  # 2 existing + 1 new = 3 for self.user

    def test_staff_owner_can_access_notification_admin(self):
        self.client.force_login(self.user)
        # self.user is a customer by default; make them an owner
        self.user.role = "owner"
        self.user.is_staff = True
        self.user.save(update_fields=["role", "is_staff"])
        r = self.client.get("/admin/accounts/notification/")
        self.assertEqual(r.status_code, 200)

    def test_customer_cannot_access_notification_admin(self):
        self.client.force_login(self.user)
        # self.user is a customer (role=customer, is_staff=False)
        r = self.client.get("/admin/accounts/notification/")
        self.assertEqual(r.status_code, 302)  # redirect to login (not staff)

    def test_staff_manager_can_access_notification_admin(self):
        manager = User.objects.create_user(username="mgr", email="mgr@example.com", password="TestPass123!")
        manager.role = "manager"
        manager.is_staff = True
        manager.save(update_fields=["role", "is_staff"])
        self.client.force_login(manager)
        r = self.client.get("/admin/accounts/notification/")
        self.assertEqual(r.status_code, 200)


# -------------------- Notification Functional Tests --------------------

class NotificationFunctionalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="fnuser", email="fn@example.com", password="TestPass123!")

    def setUp(self):
        self.client.force_login(self.user)

    def test_notification_center_loads(self):
        r = self.client.get(reverse("accounts:notifications"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Notifications")

    def test_empty_state(self):
        r = self.client.get(reverse("accounts:notifications"))
        self.assertContains(r, "no notifications")

    def test_filter_unread(self):
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="Unread Notif", message="M")
        n_read = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="Read Notif", message="M")
        n_read.mark_read()
        r = self.client.get(reverse("accounts:notifications") + "?filter=unread")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Unread Notif")
        self.assertNotContains(r, "Read Notif")

    def test_filter_read(self):
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="Unread Notif", message="M")
        n_read = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="Read Notif", message="M")
        n_read.mark_read()
        r = self.client.get(reverse("accounts:notifications") + "?filter=read")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Read Notif")
        self.assertNotContains(r, "Unread Notif")

    def test_filter_by_type(self):
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.ORDER, title="Order Notif", message="M")
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.PAYMENT, title="Payment Notif", message="M")
        r = self.client.get(reverse("accounts:notifications") + "?filter=order")
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Order Notif")
        self.assertNotContains(r, "Payment Notif")

    def test_mark_single_as_read(self):
        n = Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="T", message="M")
        self.assertFalse(n.is_read)
        r = self.client.post(reverse("accounts:notification_read", args=[n.pk]))
        self.assertRedirects(r, reverse("accounts:notifications"))
        n.refresh_from_db()
        self.assertTrue(n.is_read)
        self.assertIsNotNone(n.read_at)

    def test_mark_all_as_read(self):
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="T1", message="M")
        Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title="T2", message="M")
        r = self.client.post(reverse("accounts:notification_read_all"))
        self.assertRedirects(r, reverse("accounts:notifications"))
        self.assertEqual(Notification.objects.filter(recipient=self.user, is_read=False).count(), 0)

    def test_pagination(self):
        for i in range(25):
            Notification.objects.create(recipient=self.user, notification_type=Notification.Type.INFO, title=f"N{i}", message="M")
        r = self.client.get(reverse("accounts:notifications"))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Page 1 of 2")

    def test_notification_link_is_safe(self):
        n = Notification.objects.create(
            recipient=self.user, notification_type=Notification.Type.ORDER,
            title="Order", message="M", target_url="/orders/my/SL-0001/",
        )
        r = self.client.get(reverse("accounts:notifications"))
        self.assertContains(r, "/orders/my/SL-0001/")


# -------------------- Notification Event Trigger Tests --------------------

class NotificationTriggerTests(TransactionTestCase):
    def setUp(self):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        self.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"), sku="TEE1")
        self.div = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        self.district = District.objects.create(name="Dhaka", division=self.div, slug="dhaka")
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        self.user = User.objects.create_user(username="triguser", email="trig@example.com", password="TestPass123!")
        self.size = ProductSize.objects.create(product=self.product, size="M", stock=5)
        self.client.force_login(self.user)

    def _place_order(self, **kw):
        import uuid
        data = {"full_name": "Buyer", "phone": "01711111111", "email": "trig@example.com",
                "district": self.district.pk, "delivery_area": "Mirpur", "address": "House 1",
                "payment_method": "cod", "idempotency_key": uuid.uuid4().hex}
        data.update(kw)
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        return self.client.post(reverse("orders:checkout"), data)

    def test_successful_order_creates_notification(self):
        self.assertEqual(Notification.objects.count(), 0)
        r = self._place_order()
        self.assertEqual(r.status_code, 302)
        order = self.user.orders.latest("created_at")
        notif = Notification.objects.filter(recipient=self.user, notification_type=Notification.Type.ORDER).first()
        self.assertIsNotNone(notif)
        self.assertIn(order.order_number, notif.title)
        self.assertIn("placed", notif.message.lower())
        self.assertTrue(notif.is_important)
        self.assertIsNotNone(notif.dedupe_key)

    def test_order_notification_has_dedupe_key(self):
        self._place_order()
        order = self.user.orders.latest("created_at")
        notif = Notification.objects.get(recipient=self.user, dedupe_key="order:placed:%s" % order.order_number)
        self.assertIsNotNone(notif)

    def test_repeated_order_does_not_duplicate_notification(self):
        # Place first order
        self._place_order()
        order1 = self.user.orders.latest("created_at")
        # Restock for second order
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        # Place second order with different idempotency key
        self._place_order()
        order2 = self.user.orders.latest("created_at")
        # Each order should have its own notification (different dedupe keys)
        notifs = Notification.objects.filter(recipient=self.user, notification_type=Notification.Type.ORDER)
        self.assertEqual(notifs.count(), 2)

    def test_failed_order_creates_no_notification(self):
        # Mock create_order to raise OrderError: no notification should be created.
        from unittest import mock
        with mock.patch("orders.views.create_order", side_effect=OrderError("Out of stock")):
            self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
            r = self._place_order()
        self.assertEqual(r.status_code, 200)  # form re-rendered with error
        self.assertEqual(Notification.objects.count(), 0)

    def test_payment_status_change_creates_notification(self):
        # Place an order as customer
        r = self._place_order()
        self.assertEqual(r.status_code, 302)
        order = self.user.orders.latest("created_at")

        # Simulate staff updating payment status via dashboard
        staff = User.objects.create_user(username="staff", email="staff@example.com", password="TestPass123!")
        staff.role = "owner"
        staff.is_staff = True
        staff.save(update_fields=["role", "is_staff"])
        self.client.force_login(staff)

        from django.urls import reverse as _reverse
        r = self.client.post(_reverse("dashboard:order_update", args=[order.order_number]), {
            "status": order.status,
            "payment_status": "paid",
            "note": "",
        })
        self.assertEqual(r.status_code, 302)

        # Customer should receive a PAYMENT notification
        notif = Notification.objects.filter(
            recipient=self.user, notification_type=Notification.Type.PAYMENT
        ).first()
        self.assertIsNotNone(notif)
        self.assertEqual(notif.title, "Payment Status Updated")
        self.assertIn(order.order_number, notif.message)
        self.assertIn("paid", notif.message.lower())

    def test_return_status_change_creates_notification(self):
        # Place an order as customer
        r = self._place_order()
        self.assertEqual(r.status_code, 302)
        order = self.user.orders.latest("created_at")

        # Create a return request
        from returns.models import ReturnRequest
        ret = ReturnRequest.objects.create(
            order=order, user=self.user,
            request_type="return", reason="damaged",
            message="Item arrived damaged", product_name="Tee", quantity=1,
        )

        # Simulate staff updating return status via dashboard
        staff = User.objects.create_user(username="staff2", email="staff2@example.com", password="TestPass123!")
        staff.role = "manager"
        staff.is_staff = True
        staff.save(update_fields=["role", "is_staff"])
        self.client.force_login(staff)

        from django.urls import reverse as _reverse
        r = self.client.post(_reverse("dashboard:return_update", args=[ret.pk]), {
            "status": "approved",
            "admin_note": "Approved for refund",
            "customer_note": "",
            "refund_amount": "",
            "refund_method": "",
            "received_condition": "",
            "exchange_product_name": "",
            "restock": "",
        })
        self.assertEqual(r.status_code, 302)

        # Customer should receive an ACCOUNT notification
        notif = Notification.objects.filter(
            recipient=self.user, notification_type=Notification.Type.ACCOUNT
        ).first()
        self.assertIsNotNone(notif)
        self.assertEqual(notif.title, "Return/Exchange Status Updated")
        self.assertIn(order.order_number, notif.message)
        self.assertIn("approved", notif.message.lower())
