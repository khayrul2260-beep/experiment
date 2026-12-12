import secrets
from decimal import Decimal

from django.utils import timezone

from .models import Coupon, PromotionCampaign, PromotionEnrollment


def maybe_enroll_first_customers(user):
    """Enroll newly registered user in active capped campaigns (e.g. first 100). Returns coupon code or ''."""
    if not user or not user.is_authenticated:
        return ""
    issued = ""
    for campaign in PromotionCampaign.objects.filter(is_active=True):
        if not campaign.is_running() or PromotionEnrollment.objects.filter(campaign=campaign, user=user).exists():
            continue
        code = f"{campaign.name.upper()[:8].replace(' ','')}-{secrets.token_hex(3).upper()}"
        coupon = Coupon.objects.create(
            code=code, coupon_type=Coupon.Type.PERCENT, value=campaign.discount_percent,
            max_discount=campaign.max_discount, expires_at=campaign.expires_at,
            per_customer_limit=1, is_active=True,
        )
        PromotionEnrollment.objects.create(campaign=campaign, user=user, coupon=coupon)
        issued = code
    return issued
