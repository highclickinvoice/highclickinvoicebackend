from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.db.models import Prefetch
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .models import Invoice, InvoiceItem, Payment
from .serializers import (
    InvoiceListSerializer,
    InvoicePreviewSerializer,
    InvoiceSerializer,
    PaymentSerializer,
    RecordPaymentSerializer,
)
from .services import update_invoice_payment_status


class InvoicePagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'perPage'
    max_page_size = 100


class InvoiceViewSet(viewsets.ModelViewSet):
    pagination_class = InvoicePagination
    filterset_fields = ('status',)
    search_fields = ('invoice_no', 'customer_name', 'customer_email', 'customer_phone')
    ordering_fields = ('invoice_date', 'due_date', 'grand_total', 'balance', 'created_at')
    ordering = ('-invoice_date', '-id')

    def get_queryset(self):
        return (
            Invoice.objects.select_related('customer', 'created_by')
            .prefetch_related(
                Prefetch('items', queryset=InvoiceItem.objects.select_related('product')),
                'payments',
            )
        )

    def get_serializer_class(self):
        if self.action == 'list':
            return InvoiceListSerializer
        if self.action == 'preview':
            return InvoicePreviewSerializer
        return InvoiceSerializer

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        invoice = self.get_object()
        serializer = InvoicePreviewSerializer(invoice, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'], url_path='save-draft')
    def save_draft(self, request, pk=None):
        invoice = self.get_object()
        invoice.status = Invoice.STATUS_DRAFT
        invoice.save(update_fields=('status', 'updated_at'))
        serializer = InvoiceSerializer(invoice, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def generate(self, request, pk=None):
        invoice = self.get_object()
        if invoice.balance <= 0 and invoice.grand_total > 0:
            invoice.status = Invoice.STATUS_PAID
        elif invoice.amount_paid > 0:
            invoice.status = Invoice.STATUS_PARTIAL
        else:
            invoice.status = Invoice.STATUS_SENT
        invoice.save(update_fields=('status', 'updated_at'))
        serializer = InvoiceSerializer(invoice, context={'request': request})
        return Response(serializer.data)

    @action(detail=False, methods=['get'], url_path='payments')
    def payments(self, request):
        """List every payment recorded across all invoices.

        Backs the frontend's Payments page (GET /api/invoices/payments/).
        """
        queryset = (
            Payment.objects.select_related('invoice')
            .order_by('-payment_date', '-id')
        )

        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = PaymentSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)

        serializer = PaymentSerializer(queryset, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], url_path='record-payment')
    @transaction.atomic
    def record_payment(self, request, pk=None):
        invoice = self.get_object()
        serializer = RecordPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        payment = Payment.objects.create(
            invoice=invoice,
            amount=serializer.validated_data['amount'],
            method=serializer.validated_data['method'],
            reference=serializer.validated_data.get('reference', ''),
            notes=serializer.validated_data.get('notes', ''),
            created_by=request.user,
        )

        invoice.amount_paid = Payment.objects.filter(invoice=invoice).aggregate(total=Sum('amount'))['total'] or Decimal('0.00')
        invoice.balance = max(invoice.grand_total - invoice.amount_paid, Decimal('0.00'))
        update_invoice_payment_status(invoice)
        invoice.save(update_fields=('amount_paid', 'balance', 'status', 'updated_at'))

        return Response(
            {
                'payment': PaymentSerializer(payment).data,
                'invoice': InvoiceSerializer(invoice, context={'request': request}).data,
            },
            status=status.HTTP_201_CREATED,
        )