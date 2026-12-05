from django.contrib import admin

from .models import Customer


@admin.register(Customer)
class CustomerAdmin(admin.ModelAdmin):
    list_display = ('name', 'email', 'phone', 'gstin', 'is_active')
    list_filter = ('is_active', 'state')
    search_fields = ('name', 'email', 'phone', 'gstin')
