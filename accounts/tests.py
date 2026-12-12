from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from accounts.models import Address, WishlistItem
from catalog.models import Category, Product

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
