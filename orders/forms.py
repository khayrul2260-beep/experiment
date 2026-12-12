from django import forms

from store_settings.districts import DISTRICT_CHOICES
from store_settings.models import DhakaLocality, District, Division, Upazila

from .models import Order


class CheckoutForm(forms.Form):
    full_name = forms.CharField(max_length=120)
    phone = forms.CharField(max_length=20)
    email = forms.EmailField(required=False)
    # Country is fixed to Bangladesh (single-country store). Division /
    # upazila / Dhaka locality are optional for backward-compatible payloads
    # but strictly validated server-side when supplied: district must belong
    # to the division, upazila to the district, locality only for Dhaka.
    division = forms.ModelChoiceField(queryset=Division.objects.filter(is_active=True), required=False, empty_label="Select division (optional)")
    district = forms.ChoiceField(choices=[("", "Select district")] + DISTRICT_CHOICES)
    upazila = forms.ModelChoiceField(queryset=Upazila.objects.filter(is_active=True).select_related("district"), required=False, empty_label="Select upazila (optional)")
    dhaka_locality = forms.ModelChoiceField(queryset=DhakaLocality.objects.filter(is_active=True), required=False, empty_label="Select Dhaka delivery area (if applicable)")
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

    def clean(self):
        cleaned = super().clean()
        district_name = (cleaned.get("district") or "").strip()
        division = cleaned.get("division")
        upazila = cleaned.get("upazila")
        locality = cleaned.get("dhaka_locality")
        # Resolve the canonical District row when locations are seeded.
        district_obj = None
        if district_name:
            district_obj = District.objects.filter(name__iexact=district_name).select_related("division").first()
            if district_obj is None and District.objects.exists():
                # Tolerate spelling variants (Comilla/Cumilla, Chapainawabganj/
                # Chapai Nawabganj) by comparing space-insensitive names.
                norm = district_name.replace(" ", "").lower()
                for cand in District.objects.select_related("division").all():
                    if cand.name.replace(" ", "").lower() == norm:
                        district_obj = cand
                        break
                if district_obj is None:
                    self.add_error("district", "Please select a valid district.")
        cleaned["district_ref"] = district_obj
        if division and district_obj and district_obj.division_id != division.pk:
            self.add_error("division", "Selected district does not belong to this division.")
        if upazila:
            if not district_obj:
                self.add_error("upazila", "Select a district before choosing an upazila.")
            elif upazila.district_id != district_obj.pk:
                self.add_error("upazila", "Selected upazila does not belong to the chosen district.")
        if locality and district_name.strip().lower() != "dhaka":
            self.add_error("dhaka_locality", "Dhaka delivery areas only apply to Dhaka district.")
        return cleaned
