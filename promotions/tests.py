from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase
from django.utils import timezone
from datetime import timedelta

from promotions.models import Coupon, PromotionCampaign, PromotionEnrollment
from promotions.services import maybe_enroll_first_customers

User = get_user_model()


class PromotionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="p", email="p@example.com", password="TestPass123!")
        self.other = User.objects.create_user(username="p2", email="p2@example.com", password="TestPass123!")

    def test_fixed_coupon_and_max_discount_cap(self):
        fixed = Coupon.objects.create(code="FIX200", coupon_type=Coupon.Type.FIXED, value=Decimal(200))
        ok, _, d = fixed.validate(Decimal("1000"))
        self.assertTrue(ok)
        self.assertEqual(d, Decimal("200"))
        capped = Coupon.objects.create(code="CAP50", coupon_type=Coupon.Type.PERCENT, value=Decimal(50), max_discount=Decimal(300))
        ok, _, d = capped.validate(Decimal("2000"))
        self.assertEqual(d, Decimal("300"))  # 50% of 2000 = 1000 capped to 300

    def test_expired_and_not_yet_active_coupons(self):
        now = timezone.now()
        expired = Coupon.objects.create(code="OLD", value=Decimal(10), expires_at=now - timedelta(days=1))
        self.assertFalse(expired.validate(Decimal("1000"))[0])
        future = Coupon.objects.create(code="LATER", value=Decimal(10), starts_at=now + timedelta(days=1))
        self.assertFalse(future.validate(Decimal("1000"))[0])
        inactive = Coupon.objects.create(code="OFF", value=Decimal(10), is_active=False)
        self.assertFalse(inactive.validate(Decimal("1000"))[0])

    def test_discount_never_exceeds_subtotal(self):
        c = Coupon.objects.create(code="BIGFIX", coupon_type=Coupon.Type.FIXED, value=Decimal(5000))
        ok, _, d = c.validate(Decimal("800"))
        self.assertTrue(ok)
        self.assertEqual(d, Decimal("800"))

    def test_per_customer_limit_by_email_for_guests(self):
        c = Coupon.objects.create(code="GUEST1", coupon_type=Coupon.Type.PERCENT, value=Decimal(10), per_customer_limit=1)
        from promotions.models import CouponRedemption
        CouponRedemption.objects.create(coupon=c, email="guest@example.com", discount_amount=Decimal(50))
        ok, msg, _ = c.validate(Decimal("1000"), user=None, email="guest@example.com")
        self.assertFalse(ok)

    def test_campaign_enrollment_respects_cap(self):
        campaign = PromotionCampaign.objects.create(name="FIRST1", discount_percent=Decimal(15), max_customers=1, is_active=True)
        code1 = maybe_enroll_first_customers(self.user)
        self.assertTrue(code1)
        code2 = maybe_enroll_first_customers(self.other)
        self.assertEqual(code2, "")
        self.assertEqual(PromotionEnrollment.objects.filter(campaign=campaign).count(), 1)
        # Re-enrolling the same user is idempotent (no second coupon).
        again = maybe_enroll_first_customers(self.user)
        self.assertEqual(again, "")
        self.assertEqual(PromotionEnrollment.objects.filter(campaign=campaign, user=self.user).count(), 1)

    def test_campaign_inactive_or_future_not_enrolled(self):
        PromotionCampaign.objects.create(name="OFFCAMP", max_customers=10, is_active=False)
        self.assertEqual(maybe_enroll_first_customers(self.user), "")
        PromotionCampaign.objects.create(name="FUTURE", max_customers=10, is_active=True,
                                         starts_at=timezone.now() + timedelta(days=2))
        self.assertEqual(maybe_enroll_first_customers(self.user), "")
