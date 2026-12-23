
from functools import wraps
from django.urls import path
from django.http import Http404
from django.shortcuts import redirect
from django.views.decorators.http import require_POST
from .permissions import (
    get_admin_role,
    can_update_payment_status,
    can_update_order_status,
    can_manage_return_exchange,
    can_manage_products,
    can_manage_inventory,
    can_manage_coupons,
    can_view_orders,
    can_view_customers,
    can_view_reviews,
    can_view_reports,
    can_manage_store_content,
    can_manage_support_center,
    can_manage_general_settings,
)

def admin_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        user = request.user
        if get_admin_role(user) is None:
            raise Http404("Page not found.")

        if (
            request.session.get("admin_verified") is not True
            or request.session.get("admin_verified_user_id") != user.pk
            or request.session.get("admin_verified_auth_hash")
            != user.get_session_auth_hash()
        ):
            return redirect("admin_password_verify")

        return view_func(request, *args, **kwargs)

    return protected_view

def owner_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):

        user = request.user

        # Owner authorization
        if (
            not user.is_authenticated
            or not user.is_active
            or not user.is_staff
            or not user.is_superuser
        ):
            raise Http404("Page not found.")

        # Password verification
        if (
            request.session.get("admin_verified") is not True
            or request.session.get("admin_verified_user_id") != user.pk
            or request.session.get("admin_verified_auth_hash")
            != user.get_session_auth_hash()
        ):
            return redirect("admin_password_verify")

        return view_func(request, *args, **kwargs)

    return protected_view

def admin_session_verification_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):

        user = request.user

        # Only authorized Admin users
        if get_admin_role(user) is None:
            raise Http404("Page not found.")

        # Verify current session
        if (
            request.session.get("admin_verified") is not True
            or request.session.get("admin_verified_user_id") != user.pk
            or request.session.get("admin_verified_auth_hash")
            != user.get_session_auth_hash()
        ):
            return redirect("admin_password_verify")

        return view_func(request, *args, **kwargs)

    return protected_view
def admin_logout_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if get_admin_role(request.user) is None:
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view
def payment_status_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_update_payment_status(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def order_status_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_update_order_status(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def return_exchange_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_manage_return_exchange(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def product_management_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_manage_products(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view


def inventory_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_manage_inventory(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def coupon_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_manage_coupons(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def order_view_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_view_orders(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def customer_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_view_customers(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def reviews_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_view_reviews(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view


def reports_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_view_reports(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view


def store_content_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_manage_store_content(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def support_center_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_manage_support_center(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view

def general_settings_access_required(view_func):
    @wraps(view_func)
    def protected_view(request, *args, **kwargs):
        if not can_manage_general_settings(request.user):
            raise Http404("Page not found.")

        return view_func(request, *args, **kwargs)

    return protected_view


from .views import *
from .contact_views import *
from .customer_views import *
from .support_views import *
from .notification_views import *
from .staff_notification_views import *
from sms_service.views import sms_dashboard, manual_sms_send

urlpatterns = [
    path("", dashboard_page, name="dashboard_page"),
    path('products/', products_page, name='products_page'),
    path('categories/', categories_page, name='categories_page'),

    path('orders/', orders_page, name='orders_page'),
    path("orders/<str:order_number>/", order_details_page, name="admin_order_details"),
    path("orders/<str:order_number>/update-status/", update_order_status, name="update_order_status"),
    path("orders/<str:order_number>/update-payment-status/", update_payment_status, name="update_payment_status"),
    path("orders/return-exchange/<int:request_id>/approve/",approve_return_exchange,name="approve_return_exchange"),
    path("orders/return-exchange/<int:request_id>/reject/",reject_return_exchange,name="reject_return_exchange"),
    path("orders/return-exchange/<int:request_id>/complete/",complete_return_exchange,name="complete_return_exchange"),

    path('customers/', customers_page, name='customers_page'),
    path("customers/<str:customer_id>/", customer_details_page, name="customer_details"),

    path('inventory/', inventory_page, name='inventory_page'),
    path('inventory/update-stock/', update_inventory_stock, name='update_inventory_stock'),

    path('coupons/', coupons_page, name='coupons_page'),
    path('coupons/create/',create_coupon,name='create_coupon'),
    path('coupons/<int:coupon_id>/update/', update_coupon, name='update_coupon'),
    path('coupons/<int:coupon_id>/toggle/', toggle_coupon, name='toggle_coupon'),
    path('coupons/<int:coupon_id>/delete/', delete_coupon, name='delete_coupon'),

    path('reviews/', reviews_page, name='reviews_page'),
    path('reports/', reports_page, name='reports_page'),
    path("sms/", sms_dashboard, name="sms_dashboard"),
    path("sms/send/", manual_sms_send, name="manual_sms_send"),

    path('settings/', settings_page, name='settings_page'),
    path('settings/delivery/', delivery_settings_page, name='delivery_settings_page'),
    path('settings/home/', home_management, name='home_management'),
    path('settings/home/update/', update_home_page, name='update_home_page'),
    path("settings/home/visibility/update/", update_home_visibility, name="update_home_visibility"),
    path("settings/home/second-hero/update/", update_second_hero, name="update_second_hero"),
    path('settings/home/slide/add/', add_home_slide, name='add_home_slide'),
    path('settings/home/slide/<int:slide_id>/update/', update_home_slide, name='update_home_slide'),
    path('settings/home/slide/<int:slide_id>/delete/', delete_home_slide, name='delete_home_slide'),
    path("settings/about/", about_management, name="about_management"),
    path("settings/about/update/", update_about_page, name="update_about_page"),
    path("settings/about/value/add/", add_about_value, name="add_about_value"),
    path("settings/about/value/<int:value_id>/delete/", delete_about_value, name="delete_about_value"),
    path("settings/about/quality/add/", add_about_quality, name="add_about_quality"),
    path("settings/about/quality/<int:quality_id>/delete/", delete_about_quality, name="delete_about_quality"),
    path("settings/about/journey/add/", add_about_journey, name="add_about_journey"),
    path("settings/about/journey/<int:journey_id>/delete/", delete_about_journey, name="delete_about_journey"),
    path("settings/about/value/<int:value_id>/update/", update_about_value, name="update_about_value"),
    path("settings/about/quality/<int:quality_id>/update/", update_about_quality, name="update_about_quality"),
    path("settings/about/journey/<int:journey_id>/update/", update_about_journey, name="update_about_journey"),

    path("settings/contact/", contact_management, name="contact_management"),
    path("settings/contact/service/add/", add_contact_service, name="add_contact_service"),
    path("settings/contact/service/<int:service_id>/update/", update_contact_service, name="update_contact_service"),
    path("settings/contact/service/<int:service_id>/delete/", delete_contact_service, name="delete_contact_service"),
    path("settings/contact/faq/add/", add_contact_faq, name="add_contact_faq"),
    path("settings/contact/faq/<int:faq_id>/update/", update_contact_faq, name="update_contact_faq"),
    path("settings/contact/faq/<int:faq_id>/delete/", delete_contact_faq, name="delete_contact_faq"),
    path("settings/contact/social/add/",add_contact_social_link,name="add_contact_social_link"),
    path("settings/contact/social/<int:social_id>/update/",update_contact_social_link,name="update_contact_social_link"),
    path("settings/contact/social/<int:social_id>/delete/",delete_contact_social_link,name="delete_contact_social_link"),
    
    path("support/", support_center_dashboard, name="support_center_dashboard"),
    path("support/settings/", support_settings_page, name="support_settings_page"),
    path("support/categories/", support_categories_page, name="support_categories_page"),
    path("support/categories/add/", support_category_create, name="support_category_create"),
    path("support/categories/<int:pk>/edit/", support_category_edit, name="support_category_edit"),
    path("support/categories/<int:pk>/toggle/", support_category_toggle, name="support_category_toggle"),
    path("support/categories/<int:pk>/delete/", support_category_delete, name="support_category_delete"),
    path("support/articles/", support_articles_page, name="support_articles_page"),
    path("support/articles/add/", support_article_create, name="support_article_create"),
    path("support/articles/<int:pk>/edit/", support_article_edit, name="support_article_edit"),
    path("support/articles/<int:pk>/toggle/", support_article_toggle, name="support_article_toggle"),
    path("support/articles/<int:pk>/delete/", support_article_delete, name="support_article_delete"),
    path("support/faqs/", support_faqs_page, name="support_faqs_page"),
    path("support/faqs/add/", support_faq_create, name="support_faq_create"),
    path("support/faqs/<int:pk>/edit/", support_faq_edit, name="support_faq_edit"),
    path("support/faqs/<int:pk>/toggle/", support_faq_toggle, name="support_faq_toggle"),
    path("support/faqs/<int:pk>/delete/", support_faq_delete, name="support_faq_delete"),

    path("notifications/", notification_center, name="notification_center"),
    path("notifications/create/", create_notification, name="create_notification"),
    path("notifications/<int:notification_id>/delete/", delete_notification, name="delete_notification"),

    path("staff-notifications/", staff_notification_center, name="staff_notification_center"),
    path("staff-notifications/<int:recipient_id>/", staff_notification_detail, name="staff_notification_detail"),

    path("admin_users/invitation/create/", create_admin_invitation, name="create_admin_invitation"),
    path('admin_users/', admin_users_page, name='admin_users_page'),
    path("admin_users/<int:user_id>/promote/", promote_customer_to_staff, name="promote_customer_to_staff"),
    path("admin_users/<int:user_id>/role/", change_staff_role, name="change_staff_role"),
    path("admin_users/<int:user_id>/revoke/", revoke_staff_access, name="revoke_staff_access"),
    path('logout/', logout_page, name='logout_page'),
    path('hidden_sidebar/', hidden_sidebar_page, name='hidden_sidebar_page'),
    path("product/add/", add_product_page, name="add_product_page"),
    path("product/edit/<int:id>/", edit_product_page, name="edit_product_page"),
    path("delete/<int:id>/", delete_product_page, name="delete_product_page"),
    path("categories/add/", add_category, name='add_category'),
    path("categories/delete/<int:id>/", delete_category, name="delete_category"),
    path("category/edit/<int:id>/", edit_category, name="edit_category"),
]


# Protect every custom admin dashboard endpoint.
# Guest and non-staff users receive HTTP 404.
# Admin Users is restricted to the Owner (superuser).

RETURN_EXCHANGE_ACTIONS = {
    "approve_return_exchange",
    "reject_return_exchange",
    "complete_return_exchange",
}

PRODUCT_MANAGEMENT_ACTIONS = {
    "products_page",
    "categories_page",
    "add_product_page",
    "edit_product_page",
    "delete_product_page",
    "add_category",
    "edit_category",
    "delete_category",
}

INVENTORY_ACTIONS = {
    "inventory_page",
    "update_inventory_stock",
}

COUPON_ACTIONS = {
    "coupons_page",
    "create_coupon",
    "update_coupon",
    "toggle_coupon",
    "delete_coupon",
}

CUSTOMER_ACTIONS = {
    "customers_page",
    "customer_details",
}


STORE_CONTENT_ACTIONS = {
    "delivery_settings_page",
    "home_management",
    "update_home_page",
    "update_home_visibility",
    "update_second_hero",
    "add_home_slide",
    "update_home_slide",
    "delete_home_slide",
    "about_management",
    "update_about_page",
    "add_about_value",
    "delete_about_value",
    "add_about_quality",
    "delete_about_quality",
    "add_about_journey",
    "delete_about_journey",
    "update_about_value",
    "update_about_quality",
    "update_about_journey",
    "contact_management",
    "add_contact_service",
    "update_contact_service",
    "delete_contact_service",
    "add_contact_faq",
    "update_contact_faq",
    "delete_contact_faq",
    "add_contact_social_link",
    "update_contact_social_link",
    "delete_contact_social_link",
}


POST_ONLY_ACTIONS = {
    # Order and payment
    "update_order_status",
    "update_payment_status",
    "approve_return_exchange",
    "reject_return_exchange",
    "complete_return_exchange",

    # Products and categories
    "delete_product_page",
    "delete_category",

    # Coupons
    "create_coupon",
    "update_coupon",
    "toggle_coupon",
    "delete_coupon",

    # Admin management
    "create_admin_invitation",
    "promote_customer_to_staff",
    "change_staff_role",
    "revoke_staff_access",

    # Homepage management
    "update_home_page",
    "update_home_visibility",
    "update_second_hero",
    "add_home_slide",
    "update_home_slide",
    "delete_home_slide",

    # About page management
    "update_about_page",
    "add_about_value",
    "delete_about_value",
    "add_about_quality",
    "delete_about_quality",
    "add_about_journey",
    "delete_about_journey",
    "update_about_value",
    "update_about_quality",
    "update_about_journey",

    # Contact page management
    "add_contact_service",
    "update_contact_service",
    "delete_contact_service",
    "add_contact_faq",
    "update_contact_faq",
    "delete_contact_faq",
    "add_contact_social_link",
    "update_contact_social_link",
    "delete_contact_social_link",

    # Inventory
    "update_inventory_stock",

    "delete_notification",
    "manual_sms_send",
}

OWNER_ONLY_ACTIONS = {
    "admin_users_page",
    "create_admin_invitation",
    "promote_customer_to_staff",
    "change_staff_role",
    "revoke_staff_access",
}

PERMISSION_GUARDS = {
    "update_payment_status": payment_status_access_required,
    "update_order_status": order_status_access_required,
    "approve_return_exchange": return_exchange_access_required,
    "reject_return_exchange": return_exchange_access_required,
    "complete_return_exchange": return_exchange_access_required,
    "products_page": product_management_access_required,
    "categories_page": product_management_access_required,
    "add_product_page": product_management_access_required,
    "edit_product_page": product_management_access_required,
    "delete_product_page": product_management_access_required,
    "add_category": product_management_access_required,
    "edit_category": product_management_access_required,
    "delete_category": product_management_access_required,
    "inventory_page": inventory_access_required,
    "update_inventory_stock": inventory_access_required,
    "coupons_page": coupon_access_required,
    "create_coupon": coupon_access_required,
    "update_coupon": coupon_access_required,
    "toggle_coupon": coupon_access_required,
    "delete_coupon": coupon_access_required,
    "orders_page": order_view_access_required,
    "admin_order_details": order_view_access_required,
    "customers_page": customer_access_required,
    "customer_details": customer_access_required,
    "reviews_page": reviews_access_required,
    "reports_page": reports_access_required,
    "settings_page": general_settings_access_required,
    "support_center_dashboard": support_center_access_required,
    "support_settings_page": support_center_access_required,
    "support_categories_page": support_center_access_required,
    "support_category_create": support_center_access_required,
    "support_category_edit": support_center_access_required,
    "support_category_toggle": support_center_access_required,
    "support_category_delete": support_center_access_required,
    "support_articles_page": support_center_access_required,
    "support_article_create": support_center_access_required,
    "support_article_edit": support_center_access_required,
    "support_article_toggle": support_center_access_required,
    "support_article_delete": support_center_access_required,
    "support_faqs_page": support_center_access_required,
    "support_faq_create": support_center_access_required,
    "support_faq_edit": support_center_access_required,
    "support_faq_toggle": support_center_access_required,
    "support_faq_delete": support_center_access_required,
    "notification_center": support_center_access_required,
    "create_notification": support_center_access_required,
    "delete_notification": support_center_access_required,
}

for pattern in urlpatterns:
    name = pattern.name
    view = pattern.callback

    if name == "logout_page":
        pattern.callback = admin_logout_access_required(view)
        continue

    if name in OWNER_ONLY_ACTIONS:
        verified_view = owner_access_required(view)
        protected_view = (
            require_POST(verified_view)
            if name in POST_ONLY_ACTIONS
            else verified_view
        )

    elif name in PERMISSION_GUARDS:
        verified_view = admin_session_verification_required(view)
        method_view = (
            require_POST(verified_view)
            if name in POST_ONLY_ACTIONS
            else verified_view
        )
        protected_view = PERMISSION_GUARDS[name](method_view)

    elif name in STORE_CONTENT_ACTIONS:
        verified_view = admin_session_verification_required(view)
        method_view = (
            require_POST(verified_view)
            if name in POST_ONLY_ACTIONS
            else verified_view
        )
        protected_view = store_content_access_required(method_view)

    else:
        protected_view = admin_access_required(view)

    pattern.callback = protected_view
