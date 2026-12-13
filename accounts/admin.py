from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth import get_user_model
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
    readonly_fields = ["recipient", "notification_type", "title", "message", "target_url", "is_important", "dedupe_key", "created_at", "read_at"]

    def has_module_permission(self, request):
        """Only staff (owner/manager roles) may access notification admin."""
        return bool(
            request.user.is_authenticated
            and request.user.is_active
            and request.user.is_staff
        )

    def has_view_permission(self, request, obj=None):
        return self.has_module_permission(request)

    def has_add_permission(self, request):
        # Notifications are created by business logic, not manually via admin.
        return False

    def has_delete_permission(self, request, obj=None):
        # Notifications should not be deleted via admin; they expire naturally.
        return False
