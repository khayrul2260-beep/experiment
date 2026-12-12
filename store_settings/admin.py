from django.contrib import admin
from .models import DeliveryZone, SiteSettings, Division, District, Upazila, DhakaLocality, DeliveryRate


@admin.register(Division)
class DivisionAdmin(admin.ModelAdmin):
    list_display = ["name", "sort_order", "is_active"]
    list_editable = ["sort_order", "is_active"]
    list_filter = ["is_active"]
    search_fields = ["name"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ["name", "division", "sort_order", "is_active"]
    list_editable = ["sort_order", "is_active"]
    list_filter = ["is_active", "division"]
    search_fields = ["name", "division__name"]
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Upazila)
class UpazilaAdmin(admin.ModelAdmin):
    list_display = ["name", "district", "division_link", "is_active"]
    list_editable = ["is_active"]
    list_filter = ["is_active", "district__division", "district"]
    search_fields = ["name", "district__name"]

    def division_link(self, obj):
        return obj.district.division.name
    division_link.short_description = "Division"


@admin.register(DhakaLocality)
class DhakaLocalityAdmin(admin.ModelAdmin):
    list_display = ["name", "district", "area_group", "sort_order", "is_active"]
    list_editable = ["sort_order", "is_active"]
    list_filter = ["is_active", "district__division", "district"]
    search_fields = ["name", "district__name", "area_group"]


@admin.register(DeliveryRate)
class DeliveryRateAdmin(admin.ModelAdmin):
    list_display = ["scope", "target", "charge", "estimated_days", "is_active"]
    list_editable = ["charge", "estimated_days", "is_active"]
    list_filter = ["scope", "is_active"]
    search_fields = ["locality__name", "upazila__name", "district__name"]

    def target(self, obj):
        return obj.locality or obj.upazila or obj.district or "default"
    target.short_description = "Target"


admin.site.register(SiteSettings)
admin.site.register(DeliveryZone)
