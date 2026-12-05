from django.contrib import admin

from .models import Product


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'rate', 'gst_rate', 'is_active')
    list_filter = ('is_active', 'gst_rate')
    search_fields = ('name', 'description')
