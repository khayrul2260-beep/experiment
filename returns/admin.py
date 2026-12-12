from django.contrib import admin
from .models import ReturnEvent, ReturnRequest
admin.site.register(ReturnRequest)
admin.site.register(ReturnEvent)
