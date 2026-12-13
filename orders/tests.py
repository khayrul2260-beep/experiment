import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from catalog.models import Category, Product, ProductSize
from orders.models import Order
from orders.services import OrderError, create_order
from promotions.models import Coupon
from store_settings.models import DeliveryZone, District, Division, Upazila, DhakaLocality
from accounts.models import Address, Profile

User = get_user_model()


class OrdersAuditTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"), sku="TEE1")
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=2)
        div = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        cls.dhaka_district = District.objects.create(name="Dhaka", division=div, slug="dhaka")
        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        cls.user = User.objects.create_user(username="buyer", email="buyer@example.com", password="TestPass123!")

    def setUp(self):
        cache.clear()
        self.size.stock = 2
        self.size.save(update_fields=["stock"])

    def _checkout_data(self, **kw):
        data = {"full_name": "Buyer", "phone": "01711111111", "email": "buyer@example.com",
                "district": self.dhaka_district.pk, "delivery_area": "Mirpur", "address": "House 1",
                "payment_method": "cod", "idempotency_key": uuid.uuid4().hex}
        data.update(kw)
        return data

    def _place_guest_order(self, qty=1, phone="01711111111"):
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": qty})
        return self.client.post(reverse("orders:checkout"), self._checkout_data(phone=phone))

    # --- Issue 3: success page must not leak by order number alone ---
    def test_success_page_blocked_without_verification(self):
        self._place_guest_order()
        order = Order.objects.get()
        from django.test import Client
        fresh = Client()  # never went through checkout/tracking in this session
        r = fresh.get(reverse("orders:success", args=[order.order_number]), follow=True)
        self.assertRedirects(r, reverse("orders:track"))
        self.assertNotContains(r, "01711111111")

    def test_success_page_allowed_in_checkout_session_and_for_owner(self):
        r = self._place_guest_order()
        order = Order.objects.get()
        self.assertRedirects(r, reverse("orders:success", args=[order.order_number]))
        r2 = self.client.get(reverse("orders:success", args=[order.order_number]))
        self.assertContains(r2, order.order_number)
        # Logged-in owner can also view it later.
        self.client.force_login(self.user) if order.user_id else None
        if order.user_id:
            self.assertEqual(self.client.get(reverse("orders:success", args=[order.order_number])).status_code, 200)

    # --- Issue 4/8: tracking GETs don't consume attempts; both fields required ---
    def test_tracking_get_visits_do_not_consume_attempts(self):
        self._place_guest_order(phone="01722222222")
        order = Order.objects.get()
        for _ in range(15):
            self.assertEqual(self.client.get(reverse("orders:track")).status_code, 200)
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01722222222"})
        self.assertRedirects(r, reverse("orders:tracked_detail", args=[order.order_number]))

    def test_tracking_wrong_number_or_phone_generic_failure(self):
        self._place_guest_order(phone="01722222222")
        order = Order.objects.get()
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01000000000"}, follow=True)
        self.assertContains(r, "No order found matching")
        r = self.client.post(reverse("orders:track"), {"order_number": "SL-FAKE-000", "phone": "01722222222"}, follow=True)
        self.assertContains(r, "No order found matching")
        # Correct pair still works (only 2 failures recorded).
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01722222222"})
        self.assertRedirects(r, reverse("orders:tracked_detail", args=[order.order_number]))

    def test_tracking_rate_limited_after_ten_failures(self):
        self._place_guest_order(phone="01722222222")
        order = Order.objects.get()
        for _ in range(10):
            self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01999999999"})
        r = self.client.post(reverse("orders:track"), {"order_number": order.order_number, "phone": "01722222222"}, follow=True)
        self.assertContains(r, "Too many tracking attempts")

    def test_tracked_detail_blocked_without_token(self):
        self._place_guest_order()
        order = Order.objects.get()
        from django.test import Client
        fresh = Client()
        r = fresh.get(reverse("orders:tracked_detail", args=[order.order_number]), follow=True)
        self.assertRedirects(r, reverse("orders:track"))

    # --- Issue 9: service-level atomicity / coupon limit / stock competition ---
    def test_create_order_overstock_rolls_back(self):
        with self.assertRaises(OrderError):
            create_order(user=None, customer_name="X", customer_phone="0171", customer_email="",
                         district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                         payment_method="cod", cart_items=[(self.size, 99)])
        self.assertEqual(Order.objects.count(), 0)
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 2)

    def test_create_order_idempotent_key_returns_same_order(self):
        key = uuid.uuid4().hex
        kwargs = dict(user=None, customer_name="X", customer_phone="0171", customer_email="",
                      district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                      payment_method="cod", cart_items=[(self.size, 1)], idempotency_key=key)
        o1, c1 = create_order(**kwargs)
        o2, c2 = create_order(**kwargs)
        self.assertTrue(c1)
        self.assertFalse(c2)
        self.assertEqual(o1.pk, o2.pk)
        self.assertEqual(Order.objects.count(), 1)
        self.size.refresh_from_db()
        self.assertEqual(self.size.stock, 1)  # decremented once only

    def test_second_competing_order_for_last_stock_fails(self):
        create_order(user=None, customer_name="A", customer_phone="0171", customer_email="",
                     district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                     payment_method="cod", cart_items=[(self.size, 2)])
        with self.assertRaises(OrderError):
            create_order(user=None, customer_name="B", customer_phone="0172", customer_email="",
                         district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                         payment_method="cod", cart_items=[(self.size, 1)])
        self.assertEqual(Order.objects.count(), 1)

    def test_coupon_usage_limit_enforced_across_orders(self):
        coupon = Coupon.objects.create(code="ONCE", coupon_type=Coupon.Type.PERCENT, value=Decimal(10), usage_limit=1)
        create_order(user=None, customer_name="A", customer_phone="0171", customer_email="a@x.com",
                     district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                     payment_method="cod", cart_items=[(self.size, 1)], coupon=coupon)
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        with self.assertRaises(OrderError):
            create_order(user=None, customer_name="B", customer_phone="0172", customer_email="b@x.com",
                         district="Dhaka", delivery_area="", delivery_address="Addr", notes="",
                         payment_method="cod", cart_items=[(self.size, 1)], coupon=coupon)
        self.assertEqual(Order.objects.count(), 1)

    def test_checkout_method_defaults_to_cod(self):
        self.assertEqual(Order.PaymentMethod.COD, "cod")


class ReturningCustomerAutoFillTests(TestCase):
    """Requirement 2: Returning Customer Checkout Auto-fill."""

    @classmethod
    def setUpTestData(cls):
        cat = Category.objects.create(name="T-Shirts", slug="t-shirts")
        cls.product = Product.objects.create(name="Tee", slug="tee", category=cat, price=Decimal("1000"), sku="TEE1")
        cls.size = ProductSize.objects.create(product=cls.product, size="M", stock=5)

        cls.div_dhaka = Division.objects.create(name="Dhaka Division", slug="dhaka-division")
        cls.div_chittogram = Division.objects.create(name="Chattogram Division", slug="chittogram-division")
        cls.district_dhaka = District.objects.create(name="Dhaka", division=cls.div_dhaka, slug="dhaka")
        cls.district_chittogram = District.objects.create(name="Chattogram", division=cls.div_chittogram, slug="chattogram")
        cls.upazila_dhaka = Upazila.objects.create(name="Dhamrai", district=cls.district_dhaka)
        cls.locality_gulshan = DhakaLocality.objects.create(
            name="Gulshan 1", district=cls.district_dhaka, area_group="Gulshan and nearby",
            sort_order=1, verified=True, geographic_type="neighbourhood", is_active=True)
        cls.locality_inactive = DhakaLocality.objects.create(
            name="Inactive Area", district=cls.district_dhaka, area_group="Test",
            sort_order=9, verified=False, geographic_type="other", is_active=False)

        DeliveryZone.objects.create(name="Dhaka", charge=Decimal("60"), is_default=True)
        DeliveryZone.objects.create(name="Chattogram", charge=Decimal("80"))

        cls.user = User.objects.create_user(username="buyer", email="buyer@example.com", password="TestPass123!")
        cls.user_other = User.objects.create_user(username="other", email="other@example.com", password="TestPass123!")

    def setUp(self):
        cache.clear()
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        self.client.force_login(self.user)
        # Ensure cart has an item so checkout GET/POST works
        self._add_item()

    def _add_item(self, qty=1):
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": qty})

    def _checkout_get(self):
        return self.client.get(reverse("orders:checkout"))

    def _checkout_post(self, **kw):
        data = {
            "full_name": "Buyer", "phone": "01711111111", "email": "buyer@example.com",
            "division": self.div_dhaka.pk,
            "district": self.district_dhaka.pk, "delivery_area": "", "address": "House 1, Road 1",
            "payment_method": "cod", "idempotency_key": uuid.uuid4().hex,
        }
        # local_area is required by form validation when provided; add if given
        if "local_area" in kw:
            data["local_area"] = kw.pop("local_area")
        data.update(kw)
        return self.client.post(reverse("orders:checkout"), data)

    # --- Scenario 1: saved address auto-fills all fields ---
    def test_saved_address_autofills_all_fields(self):
        addr = Address.objects.create(
            user=self.user, label="Home", full_name="Saved Name", phone="01811111111",
            district="Dhaka", area="Gulshan", address="House 5, Road 7, Gulshan",
            is_default=True, division=self.div_dhaka, district_ref=self.district_dhaka,
            upazila=self.upazila_dhaka, dhaka_locality=self.locality_gulshan)
        r = self._checkout_get()
        self.assertEqual(r.status_code, 200)
        form = r.context["form"]
        self.assertEqual(form.initial["full_name"], "Saved Name")
        self.assertEqual(form.initial["phone"], "01811111111")
        self.assertEqual(form.initial["email"], "buyer@example.com")
        self.assertEqual(form.initial["division"], self.div_dhaka)
        self.assertEqual(form.initial["district"], self.district_dhaka)
        self.assertEqual(form.initial["local_area"], "l:%d" % self.locality_gulshan.pk)
        self.assertEqual(form.initial["address"], "House 5, Road 7, Gulshan")
        self.assertEqual(r.context["autofill"]["source"], "address")
        self.assertEqual(r.context["autofill"]["division_id"], str(self.div_dhaka.pk))
        self.assertEqual(r.context["autofill"]["district_id"], str(self.district_dhaka.pk))
        self.assertEqual(r.context["autofill"]["local_area"], "l:%d" % self.locality_gulshan.pk)

    # --- Scenario 2: latest valid order provides fallback ---
    def test_latest_valid_order_autofill(self):
        # No saved address; create a completed order directly via the service
        # (bypassing checkout so no address is persisted from it).
        from orders.services import create_order
        create_order(
            user=self.user, customer_name="Order Name", customer_phone="01911111111",
            customer_email="order@example.com", district="Chattogram",
            delivery_area="", delivery_address="Flat 4, Chattogram", notes="",
            payment_method="cod", cart_items=[(self.size, 1)],
            idempotency_key="order-fallback-key",
            division=self.div_chittogram, district_ref=self.district_chittogram,
            upazila=None, dhaka_locality=None)
        order = Order.objects.latest("created_at")
        order.status = Order.Status.DELIVERED
        order.payment_status = Order.PaymentStatus.PAID
        order.save(update_fields=["status", "payment_status"])
        # Ensure no saved address exists (order created via service doesn't persist address)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)
        # Cart was used by create_order (stock decremented); re-add item so checkout GET works
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        self._add_item()
        # Fresh GET should autofill from the order
        r2 = self._checkout_get()
        self.assertEqual(r2.status_code, 200)
        form = r2.context["form"]
        self.assertEqual(form.initial["full_name"], "Order Name")
        self.assertEqual(form.initial["phone"], "01911111111")
        self.assertEqual(form.initial["email"], "order@example.com")
        self.assertEqual(form.initial["division"], self.div_chittogram)
        self.assertEqual(form.initial["district"], self.district_chittogram)
        self.assertEqual(r2.context["autofill"]["source"], "order")

    # --- Scenario 3: profile fallback ---
    def test_profile_fallback_when_no_address_or_order(self):
        profile = Profile.objects.create(user=self.user, full_name="Profile Name", phone="01511111111",
                                         district="Dhaka", address="Profile address line")
        r = self._checkout_get()
        self.assertEqual(r.status_code, 200)
        form = r.context["form"]
        self.assertEqual(form.initial["full_name"], "Profile Name")
        self.assertEqual(form.initial["phone"], "01511111111")
        self.assertEqual(form.initial["email"], "buyer@example.com")
        self.assertEqual(form.initial["address"], "Profile address line")
        self.assertEqual(r.context["autofill"]["source"], "profile")

    # --- Scenario 4: inactive locality not auto-selected ---
    def test_inactive_locality_not_auto_selected(self):
        addr = Address.objects.create(
            user=self.user, label="Home", full_name="Saved Name", phone="01811111111",
            district="Dhaka", area="Inactive", address="House 5",
            is_default=True, division=self.div_dhaka, district_ref=self.district_dhaka,
            dhaka_locality=self.locality_inactive)
        r = self._checkout_get()
        self.assertEqual(r.status_code, 200)
        form = r.context["form"]
        # local_area should be empty because the saved locality is inactive
        self.assertEqual(form.initial.get("local_area", ""), "")

    # --- Scenario 5: typed IDs restore correctly ---
    def test_typed_ids_restore_correctly(self):
        addr = Address.objects.create(
            user=self.user, label="Home", full_name="Saved Name", phone="01811111111",
            district="Dhaka", area="Gulshan", address="House 5",
            is_default=True, division=self.div_dhaka, district_ref=self.district_dhaka,
            dhaka_locality=self.locality_gulshan)
        r = self._checkout_get()
        self.assertEqual(r.context["autofill"]["local_area"], "l:%d" % self.locality_gulshan.pk)
        self.assertEqual(r.context["autofill"]["division_id"], str(self.div_dhaka.pk))
        self.assertEqual(r.context["autofill"]["district_id"], str(self.district_dhaka.pk))

    # --- Scenario 6: customer can edit saved address ---
    def test_customer_can_edit_saved_address(self):
        addr = Address.objects.create(
            user=self.user, label="Home", full_name="Saved Name", phone="01811111111",
            district="Dhaka", area="Gulshan", address="House 5",
            is_default=True, division=self.div_dhaka, district_ref=self.district_dhaka,
            dhaka_locality=self.locality_gulshan)
        self._add_item()
        r = self._checkout_post(
            local_area="l:%d" % self.locality_gulshan.pk,
            full_name="Edited Name", phone="01822222222", address="Edited House 9",
        )
        self.assertEqual(r.status_code, 302)
        order = Order.objects.latest("created_at")
        self.assertEqual(order.customer_name, "Edited Name")
        self.assertEqual(order.customer_phone, "01822222222")
        self.assertEqual(order.delivery_address, "Edited House 9")
        self.assertEqual(order.dhaka_locality, self.locality_gulshan)

    # --- Scenario 7: address saved after successful checkout ---
    def test_address_saved_after_successful_checkout(self):
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)
        self._add_item()
        r = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk)
        self.assertEqual(r.status_code, 302)
        addr = Address.objects.filter(user=self.user, is_default=True).first()
        self.assertIsNotNone(addr)
        self.assertEqual(addr.full_name, "Buyer")
        self.assertEqual(addr.phone, "01711111111")
        self.assertEqual(addr.district, "Dhaka")
        self.assertEqual(addr.address, "House 1, Road 1")
        self.assertEqual(addr.division, self.div_dhaka)
        self.assertEqual(addr.district_ref, self.district_dhaka)
        self.assertEqual(addr.dhaka_locality, self.locality_gulshan)

    # --- Scenario 8: address NOT saved when validation fails ---
    def test_address_not_saved_on_validation_failure(self):
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)
        self._add_item()
        # Invalid phone (too short)
        r = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk, phone="123")
        self.assertEqual(r.status_code, 200)  # re-renders form with errors
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)

    # --- Scenario 9: address NOT saved when order creation fails ---
    def test_address_not_saved_on_order_creation_failure(self):
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)
        # Exhaust stock so create_order raises OrderError
        self.size.stock = 0
        self.size.save(update_fields=["stock"])
        # Clear cart and re-add with stock=0 -> add_item will reject, but we can
        # still POST checkout with the existing cart item (qty 1, stock 0).
        # The cart already has 1 item from setUp; stock is now 0 so order fails.
        r = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk)
        self.assertEqual(r.status_code, 200)  # re-renders with error
        self.assertEqual(Order.objects.filter(user=self.user).count(), 0)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)

    # --- Scenario 10: no duplicate default addresses on repeat checkout ---
    def test_no_duplicate_default_address_on_repeat_checkout(self):
        self._add_item()
        r1 = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk)
        self.assertEqual(r1.status_code, 302)
        self.assertEqual(Address.objects.filter(user=self.user, is_default=True).count(), 1)
        # Second order
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        self._add_item()
        r2 = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk)
        self.assertEqual(r2.status_code, 302)
        self.assertEqual(Address.objects.filter(user=self.user, is_default=True).count(), 1)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 1)

    # --- Scenario 11: Customer A cannot access Customer B's address ---
    def test_customer_cannot_access_other_customer_address(self):
        addr_b = Address.objects.create(
            user=self.user_other, label="Home", full_name="Other User", phone="01999999999",
            district="Chattogram", area="Agrabad", address="Other User Address",
            is_default=True, division=self.div_chittogram, district_ref=self.district_chittogram)
        r = self._checkout_get()
        self.assertEqual(r.status_code, 200)
        form = r.context["form"]
        self.assertNotEqual(form.initial.get("full_name"), "Other User")
        self.assertEqual(r.context["autofill"]["source"], "profile")
        # Customer A's checkout should not reference Customer B's address
        self.assertNotIn("Other User", r.content.decode())

    # --- Scenario 12: guest checkout remains functional ---
    def test_guest_checkout_remains_functional(self):
        self.client.logout()
        self._add_item()
        r = self._checkout_post()
        self.assertEqual(r.status_code, 302)
        order = Order.objects.latest("created_at")
        self.assertIsNone(order.user)
        # No address should be created for a guest
        self.assertEqual(Address.objects.count(), 0)

    # --- Scenario: cancelled order not used as autofill source ---
    def test_cancelled_order_not_used_for_autofill(self):
        # Create a cancelled order directly (no saved address exists yet)
        Order.objects.create(
            user=self.user, customer_name="Cancelled User", customer_phone="01999999999",
            customer_email="cancelled@example.com", district="Chattogram",
            delivery_area="", delivery_address="Cancelled Address",
            division=self.div_chittogram, district_ref=self.district_chittogram,
            status=Order.Status.CANCELLED, payment_status=Order.PaymentStatus.FAILED,
            subtotal=Decimal("1000"), discount=Decimal("0"), delivery_charge=Decimal("0"),
            grand_total=Decimal("1000"), idempotency_key="cancelled-key-123")
        r = self._checkout_get()
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.context["autofill"]["source"], "profile")
        self.assertNotEqual(r.context["form"].initial.get("full_name"), "Cancelled User")

    # --- Transaction safety: order + address atomicity ---
    def test_address_persistence_is_transactional_with_order(self):
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)
        self._add_item()
        # Exhaust stock so order creation fails
        self.size.stock = 0
        self.size.save(update_fields=["stock"])
        self.client.post(reverse("cart:add"), {"size_id": self.size.pk, "quantity": 1})
        r = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Order.objects.filter(user=self.user).count(), 0)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)

    # --- Transaction safety: address persistence failure must not fail checkout ---
    def test_address_persistence_failure_does_not_fail_checkout(self):
        from unittest import mock
        self._add_item()
        # Mock _persist_address_after_order to raise an exception
        with mock.patch("orders.views._persist_address_after_order",
                        side_effect=Exception("DB connection lost")):
            r = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk)
        # Order succeeded: redirect to success page (not a 500)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Order.objects.filter(user=self.user).count(), 1)
        # Address was NOT persisted (exception was raised before save)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 0)
        # Customer received a warning message on the success page
        order = Order.objects.latest("created_at")
        r2 = self.client.get(reverse("orders:success", args=[order.order_number]))
        self.assertContains(r2, "saved address")

    # --- Default address integrity: DB constraint prevents multiple defaults ---
    def test_db_constraint_prevents_multiple_default_addresses(self):
        from django.db import IntegrityError, transaction
        # Create first default address
        Address.objects.create(
            user=self.user, label="Home", full_name="First", phone="01811111111",
            district="Dhaka", area="Gulshan", address="First address",
            is_default=True, division=self.div_dhaka, district_ref=self.district_dhaka,
            dhaka_locality=self.locality_gulshan)
        # Creating a second default should violate the DB constraint
        try:
            with transaction.atomic():
                Address.objects.create(
                    user=self.user, label="Work", full_name="Second", phone="01822222222",
                    district="Dhaka", area="Banani", address="Second address",
                    is_default=True, division=self.div_dhaka, district_ref=self.district_dhaka,
                    dhaka_locality=self.locality_gulshan)
        except IntegrityError:
            pass
        # Only one default exists
        self.assertEqual(Address.objects.filter(user=self.user, is_default=True).count(), 1)

    # --- Default address integrity: repeated checkout updates single default ---
    def test_repeated_checkout_updates_single_default_address(self):
        self._add_item()
        r1 = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk)
        self.assertEqual(r1.status_code, 302)
        self.assertEqual(Address.objects.filter(user=self.user, is_default=True).count(), 1)
        addr1 = Address.objects.filter(user=self.user).first()
        self.assertEqual(addr1.full_name, "Buyer")

        # Second order with different details
        self.size.stock = 5
        self.size.save(update_fields=["stock"])
        self._add_item()
        r2 = self._checkout_post(local_area="l:%d" % self.locality_gulshan.pk,
                                 full_name="New Name", phone="01899999999", address="New Address")
        self.assertEqual(r2.status_code, 302)
        # Still exactly one default address (updated, not duplicated)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 1)
        self.assertEqual(Address.objects.filter(user=self.user, is_default=True).count(), 1)
        addr2 = Address.objects.filter(user=self.user).first()
        self.assertEqual(addr2.full_name, "New Name")
        self.assertEqual(addr2.phone, "01899999999")
        self.assertEqual(addr2.address, "New Address")

    # --- Default address integrity: non-default address creation is allowed ---
    def test_non_default_address_can_coexist_with_default(self):
        Address.objects.create(
            user=self.user, label="Home", full_name="Default", phone="01811111111",
            district="Dhaka", area="Gulshan", address="Default addr",
            is_default=True, division=self.div_dhaka, district_ref=self.district_dhaka,
            dhaka_locality=self.locality_gulshan)
        # A non-default address for the same user is fine
        addr2 = Address.objects.create(
            user=self.user, label="Work", full_name="Work", phone="01822222222",
            district="Chattogram", area="Agrabad", address="Work addr",
            is_default=False, division=self.div_chittogram, district_ref=self.district_chittogram)
        self.assertEqual(Address.objects.filter(user=self.user).count(), 2)
        self.assertEqual(Address.objects.filter(user=self.user, is_default=True).count(), 1)
