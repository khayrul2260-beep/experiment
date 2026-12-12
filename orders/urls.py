from django.urls import path

from . import views

app_name = "orders"
urlpatterns = [
    path("checkout/", views.checkout, name="checkout"),
    path("success/<str:order_number>/", views.order_success, name="success"),
    path("track/", views.track_order, name="track"),
    path("track/<str:order_number>/", views.tracked_detail, name="tracked_detail"),
    path("my/<str:order_number>/", views.my_order_detail, name="detail"),
    path("my/<str:order_number>/return/", views.request_return, name="request_return"),
]
