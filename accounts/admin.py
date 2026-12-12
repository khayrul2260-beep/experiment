from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import Address, Profile, User, WishlistItem
admin.site.register(User, UserAdmin)
admin.site.register(Profile)
admin.site.register(Address)
admin.site.register(WishlistItem)
