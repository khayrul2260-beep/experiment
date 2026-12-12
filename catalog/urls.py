from django.urls import path

from . import views

app_name = "catalog"
urlpatterns = [
    path("", views.product_list, name="list"),
    path("product/<slug:slug>/", views.product_detail, name="detail"),
    path("quick-view/<int:pk>/", views.quick_view, name="quick_view"),
    path("suggest/", views.search_suggest, name="suggest"),
    path("compare/", views.compare, name="compare"),
    path("compare/toggle/", views.compare_toggle, name="compare_toggle"),
    path("compare/clear/", views.compare_clear, name="compare_clear"),
]
