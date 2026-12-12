from django.contrib import admin
from .models import Coupon, CouponRedemption, PromotionCampaign, PromotionEnrollment
admin.site.register(Coupon)
admin.site.register(CouponRedemption)
admin.site.register(PromotionCampaign)
admin.site.register(PromotionEnrollment)
