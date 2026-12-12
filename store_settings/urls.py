from django.urls import path

from . import views

app_name = "store_settings"
urlpatterns = [
    path("locations/districts/", views.districts_for_division, name="districts_for_division"),
    path("locations/upazilas/", views.upazilas_for_district, name="upazilas_for_district"),
    path("locations/areas/", views.areas_for_district, name="areas_for_district"),
    path("locations/dhaka-localities/", views.localities, name="dhaka_localities"),
]
