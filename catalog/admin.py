from django.contrib import admin
from .models import Category, Product, ProductImage, ProductSize, SizeGuideRow
class SizeInline(admin.TabularInline):
    model = ProductSize
    extra = 1
class ImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "price", "is_active", "is_featured")
    list_filter = ("is_active", "is_featured", "category")
    search_fields = ("name", "sku")
    prepopulated_fields = {"slug": ("name",)}
    inlines = [SizeInline, ImageInline]
admin.site.register(Category)
admin.site.register(ProductSize)
admin.site.register(ProductImage)
admin.site.register(SizeGuideRow)
