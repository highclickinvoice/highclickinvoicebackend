from decimal import Decimal

from django.db import transaction
from rest_framework import serializers
from users.models import CompanySettings
from customers.models import Customer
from products.models import Product

from .models import Invoice, InvoiceItem, Payment
from .services import generate_invoice_number, sync_invoice_items, update_invoice_payment_status
from .validators import to_decimal


class MoneyField(serializers.DecimalField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('max_digits', 12)
        kwargs.setdefault('decimal_places', 2)
        super().__init__(*args, **kwargs)

    def to_representation(self, value):
        return float(super().to_representation(value))


class InvoiceItemSerializer(serializers.ModelSerializer):
    productId = serializers.PrimaryKeyRelatedField(
        source='product',
        queryset=Product.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    gstRate = serializers.DecimalField(source='gst_rate', max_digits=5, decimal_places=2)
    taxableAmount = MoneyField(source='taxable_amount', read_only=True)
    cgst = MoneyField(read_only=True)
    sgst = MoneyField(read_only=True)
    igst = MoneyField(read_only=True)
    total = MoneyField(read_only=True)

    class Meta:
        model = InvoiceItem
        fields = (
            'id',
            'productId',
            'name',
            'description',
            'quantity',
            'rate',
            'gstRate',
            'discount',
            'taxableAmount',
            'cgst',
            'sgst',
            'igst',
            'total',
        )
        read_only_fields = ('id', 'taxableAmount', 'cgst', 'sgst', 'igst', 'total')


class PaymentSerializer(serializers.ModelSerializer):
    invoiceId = serializers.PrimaryKeyRelatedField(source='invoice', read_only=True)
    invoiceNo = serializers.CharField(source='invoice.invoice_no', read_only=True)
    customerName = serializers.CharField(source='invoice.customer_name', read_only=True)
    paymentDate = serializers.DateField(source='payment_date', read_only=True)
    amount = MoneyField()

    class Meta:
        model = Payment
        fields = (
            'id',
            'invoiceId',
            'invoiceNo',
            'customerName',
            'amount',
            'method',
            'reference',
            'notes',
            'paymentDate',
            'created_at',
        )
        read_only_fields = ('id', 'invoiceId', 'invoiceNo', 'customerName', 'paymentDate', 'created_at')


class RecordPaymentSerializer(serializers.Serializer):
    amount = MoneyField()
    method = serializers.CharField(max_length=50)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)
    notes = serializers.CharField(required=False, allow_blank=True)

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError('Payment amount must be greater than zero.')
        return value


class InvoiceSerializer(serializers.ModelSerializer):
    customerId = serializers.PrimaryKeyRelatedField(
        source='customer',
        queryset=Customer.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    invoiceNo = serializers.CharField(source='invoice_no', read_only=True)
    invoiceDate = serializers.DateField(source='invoice_date')
    dueDate = serializers.DateField(source='due_date', required=False, allow_null=True)
    paymentTerms = serializers.CharField(source='payment_terms', required=False, allow_blank=True)
    customerName = serializers.CharField(source='customer_name')
    customerEmail = serializers.EmailField(source='customer_email', required=False, allow_blank=True)
    customerPhone = serializers.CharField(source='customer_phone', required=False, allow_blank=True)
    customerAddress = serializers.CharField(source='customer_address', required=False, allow_blank=True)
    customerGstin = serializers.CharField(source='customer_gstin', required=False, allow_blank=True)
    clientBrand = serializers.CharField(source='client_brand', required=False, allow_blank=True)
    projectScope = serializers.CharField(source='project_scope', required=False, allow_blank=True)
    volumeAngles = serializers.CharField(source='volume_angles', required=False, allow_blank=True)
    durationCrew = serializers.CharField(source='duration_crew', required=False, allow_blank=True)
    grandTotal = MoneyField(source='grand_total', read_only=True)
    amountPaid = MoneyField(source='amount_paid', read_only=True)
    subtotal = MoneyField(read_only=True)
    cgst = MoneyField(read_only=True)
    sgst = MoneyField(read_only=True)
    igst = MoneyField(read_only=True)
    discount = MoneyField(required=False)
    itemDiscountTotal = serializers.SerializerMethodField()
    totalDiscount = serializers.SerializerMethodField()
    balance = MoneyField(read_only=True)
    items = InvoiceItemSerializer(many=True)
    payments = PaymentSerializer(many=True, read_only=True)

    class Meta:
        model = Invoice
        fields = (
            'id',
            'customerId',
            'invoiceNo',
            'invoiceDate',
            'dueDate',
            'paymentTerms',
            'status',
            'customerName',
            'customerEmail',
            'customerPhone',
            'customerAddress',
            'customerGstin',
            'clientBrand',
            'projectScope',
            'volumeAngles',
            'durationCrew',
            'items',
            'discount',
            'itemDiscountTotal',
            'totalDiscount',
            'subtotal',
            'cgst',
            'sgst',
            'igst',
            'grandTotal',
            'amountPaid',
            'balance',
            'notes',
            'terms',
            'payments',
            'created_at',
            'updated_at',
        )
        read_only_fields = (
            'id',
            'invoiceNo',
            'subtotal',
            'cgst',
            'sgst',
            'igst',
            'grandTotal',
            'amountPaid',
            'balance',
            'payments',
            'created_at',
            'updated_at',
        )

    def validate(self, attrs):
        items = self.initial_data.get('items', [])
        if not items:
            raise serializers.ValidationError({'items': 'At least one invoice item is required.'})

        for index, item in enumerate(items):
            if not item.get('name'):
                raise serializers.ValidationError({'items': f'Item {index + 1} name is required.'})
            to_decimal(item.get('quantity'), 'quantity', minimum=0)
            to_decimal(item.get('rate'), 'rate', minimum=0)
            to_decimal(item.get('discount', 0), 'discount', minimum=0)

        status = attrs.get('status') or getattr(self.instance, 'status', Invoice.STATUS_DRAFT)
        valid_statuses = {choice[0] for choice in Invoice.STATUS_CHOICES}
        if status not in valid_statuses:
            raise serializers.ValidationError({'status': 'Invalid invoice status.'})

        return attrs

    def get_itemDiscountTotal(self, obj):
        """Sum of every line item's own discount (as distinct from the
        header-level 'discount' field, which is a separate extra reduction)."""
        total = sum((item.discount for item in obj.items.all()), Decimal('0'))
        return float(total.quantize(Decimal('0.01')))

    def get_totalDiscount(self, obj):
        """The combined discount actually applied to this invoice: every
        line item's discount plus the header-level discount. This is what
        should be shown as the single 'Discounts' figure on the summary."""
        item_total = sum((item.discount for item in obj.items.all()), Decimal('0'))
        return float((item_total + (obj.discount or Decimal('0'))).quantize(Decimal('0.01')))

    def _get_or_create_customer(self, validated_data):
        customer = validated_data.get('customer')
        if customer:
            return customer

        customer_name = validated_data.get('customer_name')
        if not customer_name:
            raise serializers.ValidationError({'customerName': 'Customer name is required.'})

        customer, _ = Customer.objects.get_or_create(
            name=customer_name,
            defaults={
                'email': validated_data.get('customer_email', ''),
                'phone': validated_data.get('customer_phone', ''),
                'address': validated_data.get('customer_address', ''),
                'gstin': validated_data.get('customer_gstin', ''),
            },
        )
        return customer

    @transaction.atomic
    def create(self, validated_data):
        items = self.initial_data.get('items', [])
        validated_data.pop('items', None)
        validated_data['customer'] = self._get_or_create_customer(validated_data)
        validated_data['created_by'] = self.context['request'].user
        validated_data['invoice_no'] = generate_invoice_number()
        validated_data['amount_paid'] = 0
        invoice = Invoice.objects.create(**validated_data)
        return sync_invoice_items(invoice, items)

    @transaction.atomic
    def update(self, instance, validated_data):
        items = self.initial_data.get('items', [])
        validated_data.pop('items', None)
        validated_data['customer'] = self._get_or_create_customer(validated_data)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        return sync_invoice_items(instance, items)


class InvoiceListSerializer(InvoiceSerializer):
    class Meta(InvoiceSerializer.Meta):
        fields = (
            'id',
            'customerId',
            'invoiceNo',
            'invoiceDate',
            'dueDate',
            'paymentTerms',
            'status',
            'customerName',
            'customerEmail',
            'customerPhone',
            'customerGstin',
            'discount',
            'itemDiscountTotal',
            'totalDiscount',
            'subtotal',
            'cgst',
            'sgst',
            'igst',
            'grandTotal',
            'amountPaid',
            'balance',
            'created_at',
            'updated_at',
        )


class InvoicePreviewSerializer(InvoiceSerializer):
    """Preview serializer with company details"""
    company = serializers.SerializerMethodField()

    class Meta(InvoiceSerializer.Meta):
        fields = list(InvoiceSerializer.Meta.fields) + ['company']

    def get_company(self, obj):
        company = CompanySettings.get_instance()
        request = self.context.get('request')
        logo_url = request.build_absolute_uri(company.logo.url) if company.logo and request else None
        
        return {
            'company_name': company.company_name,
            'tagline': company.tagline,
            'email': company.email,
            'phone': company.phone,
            'address': company.address,
            'gstin': company.gstin,
            'pan': company.pan,
            'logo_url': logo_url,
        }