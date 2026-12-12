from django.contrib import admin
from .models import DeliveryZone, SiteSettings
admin.site.register(SiteSettings)
admin.site.register(DeliveryZone)
