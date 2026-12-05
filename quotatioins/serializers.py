from decimal import Decimal
from users.models import CompanySettings

from django.db import transaction
from rest_framework import serializers

from customers.models import Customer
from products.models import Product

from .models import Quotation, QuotationItem
from .services import generate_quotation_number, sync_quotation_items
from invoices.validators import to_decimal  # Reuse from invoices


class MoneyField(serializers.DecimalField):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault('max_digits', 12)
        kwargs.setdefault('decimal_places', 2)
        super().__init__(*args, **kwargs)

    def to_representation(self, value):
        return float(super().to_representation(value))


class QuotationItemSerializer(serializers.ModelSerializer):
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
        model = QuotationItem
        fields = (
            'id', 'productId', 'name', 'description', 'quantity', 'rate',
            'gstRate', 'discount', 'taxableAmount', 'cgst', 'sgst', 'igst', 'total',
        )
        read_only_fields = ('id', 'taxableAmount', 'cgst', 'sgst', 'igst', 'total')


class QuotationSerializer(serializers.ModelSerializer):
    customerId = serializers.PrimaryKeyRelatedField(
        source='customer',
        queryset=Customer.objects.filter(is_active=True),
        required=False,
        allow_null=True,
    )
    quotationNo = serializers.CharField(source='quotation_no', read_only=True)
    quotationDate = serializers.DateField(source='quotation_date')
    validUntil = serializers.DateField(source='valid_until', required=False, allow_null=True)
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
    subtotal = MoneyField(read_only=True)
    cgst = MoneyField(read_only=True)
    sgst = MoneyField(read_only=True)
    igst = MoneyField(read_only=True)
    discount = MoneyField(required=False)
    itemDiscountTotal = serializers.SerializerMethodField()
    totalDiscount = serializers.SerializerMethodField()
    items = QuotationItemSerializer(many=True)

    class Meta:
        model = Quotation
        fields = (
            'id', 'customerId', 'quotationNo', 'quotationDate', 'validUntil',
            'paymentTerms', 'status', 'customerName', 'customerEmail',
            'customerPhone', 'customerAddress', 'customerGstin',
            'clientBrand', 'projectScope', 'volumeAngles', 'durationCrew',
            'items',
            'discount', 'itemDiscountTotal', 'totalDiscount', 'subtotal',
            'cgst', 'sgst', 'igst', 'grandTotal',
            'notes', 'terms', 'created_at', 'updated_at',
        )
        read_only_fields = (
            'id', 'quotationNo', 'subtotal', 'cgst', 'sgst', 'igst',
            'grandTotal', 'created_at', 'updated_at',
        )

    def validate(self, attrs):
        items = self.initial_data.get('items', [])
        if not items:
            raise serializers.ValidationError({'items': 'At least one quotation item is required.'})

        for index, item in enumerate(items):
            if not item.get('name'):
                raise serializers.ValidationError({'items': f'Item {index + 1} name is required.'})
            to_decimal(item.get('quantity'), 'quantity', minimum=Decimal('0.01'))
            to_decimal(item.get('rate'), 'rate', minimum=0)
            to_decimal(item.get('discount', 0), 'discount', minimum=0)

        status = attrs.get('status') or getattr(self.instance, 'status', Quotation.STATUS_DRAFT)
        valid_statuses = {choice[0] for choice in Quotation.STATUS_CHOICES}
        if status not in valid_statuses:
            raise serializers.ValidationError({'status': 'Invalid quotation status.'})

        return attrs

    def get_itemDiscountTotal(self, obj):
        """Sum of every line item's own discount (as distinct from the
        header-level 'discount' field, which is a separate extra reduction)."""
        total = sum((item.discount for item in obj.items.all()), Decimal('0'))
        return float(total.quantize(Decimal('0.01')))

    def get_totalDiscount(self, obj):
        """The combined discount actually applied to this quotation: every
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
        validated_data['quotation_no'] = generate_quotation_number()
        quotation = Quotation.objects.create(**validated_data)
        return sync_quotation_items(quotation, items)

    @transaction.atomic
    def update(self, instance, validated_data):
        items = self.initial_data.get('items', [])
        validated_data.pop('items', None)
        validated_data['customer'] = self._get_or_create_customer(validated_data)

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()

        return sync_quotation_items(instance, items)


class QuotationListSerializer(QuotationSerializer):
    class Meta(QuotationSerializer.Meta):
        fields = (
            'id', 'customerId', 'quotationNo', 'quotationDate', 'validUntil',
            'paymentTerms', 'status', 'customerName', 'customerEmail',
            'customerPhone', 'customerGstin',
            'clientBrand', 'projectScope', 'volumeAngles', 'durationCrew',
            'discount', 'itemDiscountTotal',
            'totalDiscount', 'subtotal', 'cgst', 'sgst', 'igst', 'grandTotal',
            'created_at', 'updated_at',
        )


class QuotationPreviewSerializer(QuotationSerializer):
    """Preview serializer with company details"""
    company = serializers.SerializerMethodField()

    class Meta(QuotationSerializer.Meta):
        fields = list(QuotationSerializer.Meta.fields) + ['company']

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
            'pan': company.pan,
            'gstin': company.gstin,
            'logo_url': logo_url,
        }