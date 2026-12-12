from django import forms

from store_settings.models import DhakaLocality, District, Division, Upazila

from .models import Order


class CheckoutForm(forms.Form):
    full_name = forms.CharField(max_length=120)
    phone = forms.CharField(max_length=20)
    email = forms.EmailField(required=False)
    # Country is fixed to Bangladesh (single-country store). Division and
    # district are selected with stable IDs. The single "Local Area / Upazila"
    # dropdown contains both official Upazilas and recognized delivery
    # localities for the chosen district; submissions use "u:<pk>" or
    # "l:<pk>" so the type is explicit and name-based matching is avoided.
    division = forms.ModelChoiceField(queryset=Division.objects.filter(is_active=True), required=False, empty_label="Select division (optional)")
    district = forms.ModelChoiceField(queryset=District.objects.filter(is_active=True), required=False, empty_label="Select district")
    local_area = forms.CharField(required=False, label="Local Area / Upazila")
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
        division = cleaned.get("division")
        district = cleaned.get("district")  # District object or None
        local_area = (cleaned.get("local_area") or "").strip()

        cleaned["district_ref"] = district
        cleaned["upazila"] = None
        cleaned["dhaka_locality"] = None

        if district and division and district.division_id != division.pk:
            self.add_error("division", "Selected district does not belong to this division.")

        if local_area:
            if ":" not in local_area:
                self.add_error("local_area", "Please select a valid local area or upazila.")
                return cleaned
            prefix, id_str = local_area.split(":", 1)
            if not id_str.isdigit():
                self.add_error("local_area", "Please select a valid local area or upazila.")
                return cleaned
            loc_id = int(id_str)
            if prefix == "u":
                upazila = Upazila.objects.filter(pk=loc_id, is_active=True).first()
                if not upazila:
                    self.add_error("local_area", "Selected upazila is not active or does not exist.")
                    return cleaned
                if not district or upazila.district_id != district.pk:
                    self.add_error("local_area", "Selected upazila does not belong to the chosen district.")
                    return cleaned
                cleaned["upazila"] = upazila
            elif prefix == "l":
                locality = DhakaLocality.objects.filter(pk=loc_id, is_active=True).first()
                if not locality:
                    self.add_error("local_area", "Selected delivery area is not active or does not exist.")
                    return cleaned
                if not district or locality.district_id != district.pk:
                    self.add_error("local_area", "Selected delivery area does not belong to the chosen district.")
                    return cleaned
                cleaned["dhaka_locality"] = locality
            else:
                self.add_error("local_area", "Please select a valid local area or upazila.")

        return cleaned
