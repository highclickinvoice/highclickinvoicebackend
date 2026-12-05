from django.db.models import Sum, Count, Q, F
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from datetime import timedelta

from invoices.models import Invoice, InvoiceItem
from quotatioins.models import Quotation
from customers.models import Customer


class ReportViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=['get'])
    def dashboard(self, request):
        """Summary stats for dashboard + reports"""
        today = timezone.now().date()
        year_start = today.replace(month=1, day=1)

        total_revenue = Invoice.objects.aggregate(
            total=Sum('grand_total')
        )['total'] or 0

        paid = Invoice.objects.filter(status='Paid').aggregate(Sum('grand_total'))['grand_total__sum'] or 0
        pending = Invoice.objects.filter(balance__gt=0).aggregate(Sum('balance'))['balance__sum'] or 0

        data = {
            'totalRevenue': float(total_revenue),
            'totalInvoices': Invoice.objects.count(),
            'totalQuotations': Quotation.objects.count(),
            'pendingPayments': float(pending),
            'paidThisYear': float(Invoice.objects.filter(
                invoice_date__gte=year_start, status='Paid'
            ).aggregate(Sum('grand_total'))['grand_total__sum'] or 0),
            # Add more as needed
        }
        return Response(data)

    @action(detail=False, methods=['get'])
    def revenue(self, request):
        """Monthly revenue for charts"""
        # Group by month (PostgreSQL/MySQL compatible; adjust for SQLite if needed)
        from django.db.models.functions import TruncMonth

        monthly = Invoice.objects.annotate(
            month=TruncMonth('invoice_date')
        ).values('month').annotate(
            revenue=Sum('grand_total'),
            invoices=Count('id'),
        ).order_by('month')

        return Response(list(monthly))

    @action(detail=False, methods=['get'], url_path='customer-wise')
    def customer_wise(self, request):
        """Top customers by revenue"""
        customers = Customer.objects.annotate(
            total_revenue=Sum('invoices__grand_total'),
            total_invoices=Count('invoices'),
            total_quotations=Count('quotations')
        ).order_by('-total_revenue')[:10]

        return Response([{
            'id': c.id,
            'name': c.name,
            'revenue': float(c.total_revenue or 0),
            'invoices': c.total_invoices,
            'quotations': c.total_quotations,
        } for c in customers])

    @action(detail=False, methods=['get'], url_path='invoice-stats')
    def invoice_stats(self, request):
        """Invoice count grouped by status, for the status pie chart"""
        status_colors = {
            'Draft': '#9CA3AF',
            'Sent': '#6C3CF0',
            'Paid': '#22C55E',
            'Partial': '#F59E0B',
            'Overdue': '#EF4444',
            'Cancelled': '#D1D5DB',
        }

        counts = Invoice.objects.values('status').annotate(value=Count('id'))

        return Response([{
            'name': row['status'],
            'value': row['value'],
            'color': status_colors.get(row['status'], '#6C3CF0'),
        } for row in counts])

    @action(detail=False, methods=['get'], url_path='quotation-stats')
    def quotation_stats(self, request):
        """Quotation count grouped by status, for the status pie chart"""
        status_colors = {
            'Draft': '#9CA3AF',
            'Sent': '#6C3CF0',
            'Accepted': '#22C55E',
            'Rejected': '#EF4444',
            'Expired': '#D1D5DB',
        }

        counts = Quotation.objects.values('status').annotate(value=Count('id'))

        return Response([{
            'name': row['status'],
            'value': row['value'],
            'color': status_colors.get(row['status'], '#6C3CF0'),
        } for row in counts])