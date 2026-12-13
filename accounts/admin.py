from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Address, Notification, Profile, User, WishlistItem
admin.site.register(User, UserAdmin)
admin.site.register(Profile)
admin.site.register(Address)
admin.site.register(WishlistItem)


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ["title", "recipient", "notification_type", "is_read", "is_important", "created_at"]
    list_filter = ["notification_type", "is_read", "is_important", "created_at"]
    search_fields = ["title", "message", "recipient__email"]
    list_select_related = ["recipient"]
    date_hierarchy = "created_at"
    ordering = ["-created_at"]
    readonly_fields = ["created_at", "read_at"]
