from django.contrib import admin

from .models import Invoice, InvoiceItem, Payment


class InvoiceItemInline(admin.TabularInline):
    model = InvoiceItem
    extra = 0
    readonly_fields = ('taxable_amount', 'cgst', 'sgst', 'igst', 'total')


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    readonly_fields = ('payment_date', 'created_at')


@admin.register(Invoice)
class InvoiceAdmin(admin.ModelAdmin):
    list_display = ('invoice_no', 'customer_name', 'invoice_date', 'due_date', 'grand_total', 'amount_paid', 'balance', 'status')
    list_filter = ('status', 'invoice_date')
    search_fields = ('invoice_no', 'customer_name', 'customer_email', 'customer_phone')
    readonly_fields = ('invoice_no', 'subtotal', 'cgst', 'sgst', 'igst', 'grand_total', 'amount_paid', 'balance')
    inlines = (InvoiceItemInline, PaymentInline)


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('invoice', 'amount', 'method', 'reference', 'payment_date')
    list_filter = ('method', 'payment_date')
    search_fields = ('invoice__invoice_no', 'reference')
