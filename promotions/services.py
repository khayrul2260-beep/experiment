import secrets

from django.db import transaction

from .models import Coupon, PromotionCampaign, PromotionEnrollment


@transaction.atomic
def maybe_enroll_first_customers(user):
    """Enroll newly registered user in active capped campaigns (e.g. first 100).

    The campaign row is locked (select_for_update) so concurrent registrations
    cannot exceed max_customers. Returns coupon code or ''.
    """
    if not user or not user.is_authenticated:
        return ""
    issued = ""
    campaign_ids = list(PromotionCampaign.objects.filter(is_active=True).values_list("id", flat=True))
    for cid in campaign_ids:
        campaign = PromotionCampaign.objects.select_for_update().get(pk=cid)
        if not campaign.is_running():
            continue
        if PromotionEnrollment.objects.filter(campaign=campaign, user=user).exists():
            continue
        code = f"{campaign.name.upper()[:8].replace(' ', '')}-{secrets.token_hex(3).upper()}"
        coupon = Coupon.objects.create(
            code=code, coupon_type=Coupon.Type.PERCENT, value=campaign.discount_percent,
            max_discount=campaign.max_discount, expires_at=campaign.expires_at,
            per_customer_limit=1, is_active=True,
        )
        PromotionEnrollment.objects.create(campaign=campaign, user=user, coupon=coupon)
        issued = code
    return issued
