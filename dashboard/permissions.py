from functools import wraps

from django.contrib import messages
from django.shortcuts import redirect

from .models import StaffActivityLog

# Server-side role map. Frontend hiding is never authorization.
ROLE_SECTIONS = {
    "owner": {"overview", "products", "categories", "brands", "orders", "customers", "inventory", "coupons", "promotions", "reviews", "returns", "messages", "homepage", "delivery", "settings", "reports", "analytics", "staff", "logs"},
    "manager": {"overview", "products", "categories", "brands", "orders", "customers", "inventory", "coupons", "promotions", "reviews", "returns", "messages", "homepage", "delivery", "reports", "analytics"},
    "support": {"overview", "orders", "customers", "reviews", "returns", "messages"},
    "warehouse": {"overview", "orders", "inventory"},
    "customer": set(),
}


def allowed_sections(user):
    if not user.is_authenticated or not getattr(user, "is_active", True):
        return set()
    if getattr(user, "is_superuser", False):
        return ROLE_SECTIONS["owner"]
    return ROLE_SECTIONS.get(getattr(user, "role", "customer"), set())


def require_section(section):
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect(f"/accounts/login/?next={request.path}")
            if section not in allowed_sections(request.user):
                messages.error(request, "You do not have permission to access that area.")
                return redirect("dashboard:home")
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def log_activity(request, action, target="", details=""):
    StaffActivityLog.objects.create(user=request.user if request.user.is_authenticated else None, action=action, target=target, details=details)
