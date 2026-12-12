from django.urls import path

from . import views

app_name = "dashboard"
urlpatterns = [
    path("", views.home, name="home"),
    path("products/", views.product_list, name="products"),
    path("products/new/", views.product_form, name="product_create"),
    path("products/<int:pk>/edit/", views.product_form, name="product_edit"),
    path("products/<int:pk>/delete/", views.product_delete, name="product_delete"),
    path("categories/", views.category_list, name="categories"),
    path("orders/", views.order_list, name="orders"),
    path("orders/<str:order_number>/", views.order_detail, name="order_detail"),
    path("orders/<str:order_number>/update/", views.order_update, name="order_update"),
    path("customers/", views.customer_list, name="customers"),
    path("customers/<int:pk>/", views.customer_detail, name="customer_detail"),
    path("inventory/", views.inventory_list, name="inventory"),
    path("inventory/<int:pk>/adjust/", views.stock_adjust, name="stock_adjust"),
    path("coupons/", views.coupon_list, name="coupons"),
    path("coupons/new/", views.coupon_create, name="coupon_create"),
    path("coupons/<int:pk>/edit/", views.coupon_edit, name="coupon_edit"),
    path("promotions/", views.promotion_list, name="promotions"),
    path("reviews/", views.review_list, name="reviews"),
    path("reviews/<int:pk>/moderate/", views.review_moderate, name="review_moderate"),
    path("returns/", views.return_list, name="returns"),
    path("returns/<int:pk>/update/", views.return_update, name="return_update"),
    path("messages/", views.message_list, name="messages"),
    path("messages/<int:pk>/read/", views.message_read, name="message_read"),
    path("homepage/", views.homepage_manage, name="homepage"),
    path("delivery/", views.delivery_manage, name="delivery"),
    path("settings/", views.settings_manage, name="settings"),
    path("reports/", views.reports, name="reports"),
    path("analytics/", views.analytics, name="analytics"),
    path("brands/", views.brand_list, name="brands"),
    path("staff/", views.staff_list, name="staff"),
    path("logs/", views.activity_logs, name="logs"),
]
