from django.db.models import Prefetch
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .models import Quotation, QuotationItem
from .serializers import (
    QuotationListSerializer,
    QuotationPreviewSerializer,
    QuotationSerializer,
)
from .services import create_invoice_from_quotation
from invoices.serializers import InvoiceSerializer


class QuotationPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = 'perPage'
    max_page_size = 100


class QuotationViewSet(viewsets.ModelViewSet):
    pagination_class = QuotationPagination
    filterset_fields = ('status',)
    search_fields = ('quotation_no', 'customer_name', 'customer_email', 'customer_phone')
    ordering_fields = ('quotation_date', 'valid_until', 'grand_total', 'created_at')
    ordering = ('-quotation_date', '-id')

    def get_queryset(self):
        return (
            Quotation.objects.select_related('customer', 'created_by')
            .prefetch_related(
                Prefetch('items', queryset=QuotationItem.objects.select_related('product')),
            )
        )

    def get_serializer_class(self):
        if self.action == 'list':
            return QuotationListSerializer
        if self.action == 'preview':
            return QuotationPreviewSerializer
        return QuotationSerializer

    # TEMP DEBUG: log the raw request body and the exact DRF error dict for any
    # 400 on create/update, regardless of which field/check is failing, and
    # regardless of whether it's raised during is_valid() or during save().
    # Remove once diagnosed.
    def create(self, request, *args, **kwargs):
        from rest_framework.exceptions import ValidationError as DRFValidationError

        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            print('=== QUOTATION CREATE 400 DEBUG (is_valid failed) ===')
            print('Content-Type header:', request.content_type)
            print('request.data:', request.data)
            print('serializer.errors:', serializer.errors)
            print('======================================================')
        try:
            serializer.is_valid(raise_exception=True)
            self.perform_create(serializer)
        except DRFValidationError as exc:
            print('=== QUOTATION CREATE 400 DEBUG (raised during save) ===')
            print('Content-Type header:', request.content_type)
            print('request.data:', request.data)
            print('exception detail:', exc.detail)
            print('=========================================================')
            raise
        headers = self.get_success_headers(serializer.data)
        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)

    @action(detail=True, methods=['get'])
    def preview(self, request, pk=None):
        """GET /api/quotations/<id>/preview/"""
        quotation = self.get_object()
        serializer = QuotationPreviewSerializer(quotation, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def send(self, request, pk=None):
        """POST /api/quotations/<id>/send/"""
        quotation = self.get_object()
        if quotation.status == Quotation.STATUS_DRAFT:
            quotation.status = Quotation.STATUS_SENT
            quotation.save(update_fields=('status', 'updated_at'))
        serializer = QuotationSerializer(quotation, context={'request': request})
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def accept(self, request, pk=None):
        """POST /api/quotations/<id>/accept/

        Marks the quotation Accepted and, the first time this happens,
        automatically generates a matching draft Invoice from its line items.
        """
        quotation = self.get_object()
        invoice = None
        if quotation.status in [Quotation.STATUS_SENT, Quotation.STATUS_DRAFT]:
            quotation.status = Quotation.STATUS_ACCEPTED
            quotation.save(update_fields=('status', 'updated_at'))
            invoice = create_invoice_from_quotation(quotation, request.user)

        serializer = QuotationSerializer(quotation, context={'request': request})
        data = serializer.data
        if invoice is not None:
            data['invoice'] = InvoiceSerializer(invoice, context={'request': request}).data
        return Response(data)

    @action(detail=True, methods=['post'])
    def cancel(self, request, pk=None):
        """POST /api/quotations/<id>/cancel/"""
        quotation = self.get_object()
        quotation.status = Quotation.STATUS_CANCELLED
        quotation.save(update_fields=('status', 'updated_at'))
        serializer = QuotationSerializer(quotation, context={'request': request})
        return Response(serializer.data)