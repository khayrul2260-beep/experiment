from django import forms
from django.forms import inlineformset_factory

from catalog.models import Category, Product, ProductSize
from core.models import FAQ, HeroSlide, PromoBanner
from promotions.models import Coupon, PromotionCampaign
from store_settings.models import DeliveryZone, SiteSettings


class ProductForm(forms.ModelForm):
    class Meta:
        model = Product
        fields = ["name", "slug", "category", "short_description", "description", "price", "compare_at_price", "sku", "is_active", "is_featured", "is_new_arrival", "is_best_seller", "meta_title", "meta_description"]


SizeFormSet = inlineformset_factory(Product, ProductSize, fields=["size", "price_delta", "stock", "sort_order", "is_active"], extra=3, can_delete=True)


class CategoryForm(forms.ModelForm):
    class Meta:
        model = Category
        fields = ["name", "slug", "description", "image", "is_active", "sort_order"]


class CouponForm(forms.ModelForm):
    class Meta:
        model = Coupon
        fields = ["code", "coupon_type", "value", "min_order_amount", "max_discount", "starts_at", "expires_at", "usage_limit", "per_customer_limit", "is_active"]


class CampaignForm(forms.ModelForm):
    class Meta:
        model = PromotionCampaign
        fields = ["name", "description", "discount_percent", "max_discount", "max_customers", "gift_description", "is_active", "starts_at", "expires_at"]


class DeliveryZoneForm(forms.ModelForm):
    class Meta:
        model = DeliveryZone
        fields = ["name", "charge", "estimated_days", "is_default", "is_active", "sort_order"]


class SiteSettingsForm(forms.ModelForm):
    class Meta:
        model = SiteSettings
        fields = ["store_name", "tagline", "announcement_text", "support_email", "support_phone", "store_address", "facebook_url", "instagram_url", "story_title", "story_body", "free_shipping_threshold", "return_window_days", "low_stock_threshold"]


class HeroSlideForm(forms.ModelForm):
    class Meta:
        model = HeroSlide
        fields = ["title", "subtitle", "image", "button_text", "button_url", "is_active", "sort_order"]


class PromoBannerForm(forms.ModelForm):
    class Meta:
        model = PromoBanner
        fields = ["title", "text", "button_text", "button_url", "is_active"]


class FAQForm(forms.ModelForm):
    class Meta:
        model = FAQ
        fields = ["question", "answer", "sort_order", "is_active"]


class StockAdjustForm(forms.Form):
    quantity = forms.IntegerField(help_text="Positive = add stock, negative = remove")
    note = forms.CharField(required=False, widget=forms.Textarea(attrs={"rows": 2}))
