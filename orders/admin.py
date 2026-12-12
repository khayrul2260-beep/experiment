from django.contrib import admin
from .models import Order, OrderItem, OrderStatusHistory
class ItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ("order_number", "customer_name", "customer_phone", "status", "payment_status", "grand_total", "created_at")
    list_filter = ("status", "payment_status", "payment_method")
    search_fields = ("order_number", "customer_phone", "customer_email")
    inlines = [ItemInline]
admin.site.register(OrderStatusHistory)
