import re

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import UserCreationForm

from store_settings.districts import DISTRICT_CHOICES

from .models import Address, Profile

User = get_user_model()


class RegisterForm(UserCreationForm):
    full_name = forms.CharField(max_length=120)
    email = forms.EmailField()
    phone = forms.CharField(max_length=20, required=False)

    class Meta:
        model = User
        fields = ["full_name", "email", "phone"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Please log in.")
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        user.email = self.cleaned_data["email"].lower()
        base = re.sub(r"[^a-z0-9_]", "", user.email.split("@")[0].lower()) or "user"
        username, i = base, 1
        while User.objects.filter(username=username).exists():
            i += 1
            username = f"{base}{i}"
        user.username = username
        user.role = User.Role.CUSTOMER
        if commit:
            user.save()
            Profile.objects.create(user=user, full_name=self.cleaned_data["full_name"], phone=self.cleaned_data.get("phone", ""))
        return user


class LoginForm(forms.Form):
    email = forms.EmailField()
    password = forms.CharField(widget=forms.PasswordInput)


class ProfileForm(forms.ModelForm):
    class Meta:
        model = Profile
        fields = ["full_name", "phone", "district", "address"]


class AddressForm(forms.ModelForm):
    district = forms.ChoiceField(choices=[("", "Select district")] + DISTRICT_CHOICES)

    class Meta:
        model = Address
        fields = ["label", "full_name", "phone", "district", "area", "address", "is_default"]
