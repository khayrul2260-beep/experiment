"""Optional Google OAuth2 (stdlib only). Active only when GOOGLE_CLIENT_ID/SECRET are set."""
import json
import secrets
import urllib.parse
import urllib.request

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.shortcuts import redirect

from cart.services import merge_guest_cart

from .models import Profile
from .views import _merge_session_wishlist

User = get_user_model()
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"


def _configured():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def google_login(request):
    if not _configured():
        messages.error(request, "Google sign-in is not configured.")
        return redirect("accounts:login")
    state = secrets.token_urlsafe(16)
    request.session["google_state"] = state
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "offline",
        "prompt": "select_account",
    }
    return redirect(f"{AUTH_URL}?{urllib.parse.urlencode(params)}")


def google_callback(request):
    if not _configured() or request.GET.get("state") != request.session.pop("google_state", ""):
        messages.error(request, "Google sign-in failed. Please try again.")
        return redirect("accounts:login")
    code = request.GET.get("code", "")
    data = urllib.parse.urlencode({
        "code": code, "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI, "grant_type": "authorization_code",
    }).encode()
    try:
        req = urllib.request.Request(TOKEN_URL, data=data)
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310 - fixed Google endpoint
            token = json.loads(resp.read())
        req = urllib.request.Request(USERINFO_URL, headers={"Authorization": f"Bearer {token['access_token']}"})
        with urllib.request.urlopen(req, timeout=15) as resp:  # noqa: S310
            info = json.loads(resp.read())
    except Exception:
        messages.error(request, "Google sign-in failed. Please try again.")
        return redirect("accounts:login")
    # Never auto-link without Google-verified email.
    if not info.get("email_verified") or not info.get("email"):
        messages.error(request, "Google did not verify your email, so sign-in was blocked for security.")
        return redirect("accounts:login")
    email = info["email"].lower()
    user = User.objects.filter(email__iexact=email).first()
    if not user:
        import re
        base = re.sub(r"[^a-z0-9_]", "", email.split("@")[0].lower()) or "user"
        username, i = base, 1
        while User.objects.filter(username=username).exists():
            i += 1; username = f"{base}{i}"
        user = User.objects.create_user(username=username, email=email, password=None)
        user.set_unusable_password()
        user.save()
        Profile.objects.create(user=user, full_name=info.get("name", ""))
        from promotions.services import maybe_enroll_first_customers
        maybe_enroll_first_customers(user)
    else:
        # Existing account: Google-verified email match is the identity verification.
        if user.has_usable_password() is False and not Profile.objects.filter(user=user).exists():
            Profile.objects.create(user=user, full_name=info.get("name", ""))
    guest_key = request.session.session_key
    login(request, user)
    merge_guest_cart(request, user, guest_session_key=guest_key)
    _merge_session_wishlist(request, user)
    messages.success(request, "Signed in with Google.")
    return redirect("dashboard:home" if user.is_staff_role else "accounts:dashboard")
