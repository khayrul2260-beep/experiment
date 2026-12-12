from django import forms

from store_settings.districts import DISTRICT_CHOICES

from .models import Order


class CheckoutForm(forms.Form):
    full_name = forms.CharField(max_length=120)
    phone = forms.CharField(max_length=20)
    email = forms.EmailField(required=False)
    district = forms.ChoiceField(choices=[("", "Select district")] + DISTRICT_CHOICES)
    delivery_area = forms.CharField(max_length=160, required=False)
    address = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}))
    notes = forms.CharField(widget=forms.Textarea(attrs={"rows": 2}), required=False)
    payment_method = forms.ChoiceField(choices=Order.PaymentMethod.choices, initial=Order.PaymentMethod.COD)
    coupon_code = forms.CharField(max_length=40, required=False)
    idempotency_key = forms.CharField(widget=forms.HiddenInput)

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if len(digits) < 10:
            raise forms.ValidationError("Please enter a valid mobile number.")
        return phone
