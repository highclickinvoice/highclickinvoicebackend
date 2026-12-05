from django.contrib import admin

from .models import Quotation, QuotationItem


class QuotationItemInline(admin.TabularInline):
    model = QuotationItem
    extra = 0
    readonly_fields = ('taxable_amount', 'cgst', 'sgst', 'igst', 'total')


@admin.register(Quotation)
class QuotationAdmin(admin.ModelAdmin):
    list_display = ('quotation_no', 'customer_name', 'quotation_date', 'valid_until', 'grand_total', 'status')
    list_filter = ('status', 'quotation_date')
    search_fields = ('quotation_no', 'customer_name', 'customer_email', 'customer_phone')
    readonly_fields = ('quotation_no', 'subtotal', 'cgst', 'sgst', 'igst', 'grand_total')
    inlines = (QuotationItemInline,)


@admin.register(QuotationItem)
class QuotationItemAdmin(admin.ModelAdmin):
    list_display = ('quotation', 'name', 'quantity', 'rate', 'total')
    list_filter = ('quotation__status',)
    search_fields = ('name', 'quotation__quotation_no')