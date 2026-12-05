from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from .models import Quotation, QuotationItem
from invoices.validators import to_decimal, validate_gst_rate  # Reuse from invoices app


MONEY_QUANT = Decimal('0.01')


def money(value):
    return Decimal(value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def generate_quotation_number():
    """Generate unique quotation number like HCS-QUO-2026-0007"""
    year = timezone.localdate().year
    prefix = f'HCS-QUO-{year}-'
    minimum_start = 7  # next quotation should not be numbered below this

    last_quotation = (
        Quotation.objects.filter(quotation_no__startswith=prefix)
        .order_by('-quotation_no')
        .first()
    )

    if not last_quotation:
        return f'{prefix}{minimum_start:04d}'

    last_sequence = int(last_quotation.quotation_no.rsplit('-', 1)[-1])
    next_sequence = max(last_sequence + 1, minimum_start)
    return f'{prefix}{next_sequence:04d}'


def calculate_item_totals(item):
    quantity = to_decimal(item.get('quantity'), 'quantity', Decimal('0.01'))
    rate = to_decimal(item.get('rate'), 'rate', Decimal('0'))
    gst_rate = validate_gst_rate(item.get('gstRate', item.get('gst_rate', 0)))
    discount = to_decimal(item.get('discount'), 'discount', Decimal('0'))

    gross = quantity * rate
    taxable_amount = max(gross - discount, Decimal('0'))
    gst_amount = taxable_amount * gst_rate / Decimal('100')
    cgst = gst_amount / Decimal('2')
    sgst = gst_amount / Decimal('2')
    total = taxable_amount + cgst + sgst

    return {
        'quantity': quantity,
        'rate': rate,
        'gst_rate': gst_rate,
        'discount': discount,
        'taxable_amount': money(taxable_amount),
        'cgst': money(cgst),
        'sgst': money(sgst),
        'igst': Decimal('0.00'),
        'total': money(total),
    }


def calculate_quotation_totals(items, quotation_discount=0):
    calculated_items = [calculate_item_totals(item) for item in items]
    subtotal = sum((item['taxable_amount'] for item in calculated_items), Decimal('0'))
    cgst = sum((item['cgst'] for item in calculated_items), Decimal('0'))
    sgst = sum((item['sgst'] for item in calculated_items), Decimal('0'))
    igst = sum((item['igst'] for item in calculated_items), Decimal('0'))
    discount = to_decimal(quotation_discount, 'discount', Decimal('0'))
    grand_total = max(subtotal + cgst + sgst + igst - discount, Decimal('0'))

    return {
        'items': calculated_items,
        'subtotal': money(subtotal),
        'cgst': money(cgst),
        'sgst': money(sgst),
        'igst': money(igst),
        'discount': money(discount),
        'grand_total': money(grand_total),
    }


@transaction.atomic
def sync_quotation_items(quotation, items):
    """Sync items and recalculate totals"""
    totals = calculate_quotation_totals(items, quotation.discount)
    quotation.items.all().delete()

    item_instances = []
    for raw_item, calculated in zip(items, totals['items']):
        item_instances.append(
            QuotationItem(
                quotation=quotation,
                product_id=raw_item.get('productId') or raw_item.get('product'),
                name=raw_item.get('name', ''),
                description=raw_item.get('description', ''),
                quantity=calculated['quantity'],
                rate=calculated['rate'],
                gst_rate=calculated['gst_rate'],
                discount=calculated['discount'],
                taxable_amount=calculated['taxable_amount'],
                cgst=calculated['cgst'],
                sgst=calculated['sgst'],
                igst=calculated['igst'],
                total=calculated['total'],
            )
        )

    QuotationItem.objects.bulk_create(item_instances)
    quotation.subtotal = totals['subtotal']
    quotation.cgst = totals['cgst']
    quotation.sgst = totals['sgst']
    quotation.igst = totals['igst']
    quotation.grand_total = totals['grand_total']
    quotation.save()
    return quotation


@transaction.atomic
def create_invoice_from_quotation(quotation, user):
    """Convert an accepted Quotation into a brand-new Invoice, copying the
    customer details and line items (including per-item discounts) across."""
    # Imported here (rather than top-of-file) to avoid a hard import-time
    # dependency between the two apps beyond what's already needed.
    from invoices.models import Invoice
    from invoices.services import generate_invoice_number, sync_invoice_items

    items_payload = [
        {
            'productId': item.product_id,
            'name': item.name,
            'description': item.description,
            'quantity': item.quantity,
            'rate': item.rate,
            'gstRate': item.gst_rate,
            'discount': item.discount,
        }
        for item in quotation.items.all()
    ]

    invoice = Invoice.objects.create(
        customer=quotation.customer,
        invoice_no=generate_invoice_number(),
        invoice_date=timezone.localdate(),
        payment_terms=quotation.payment_terms,
        status=Invoice.STATUS_DRAFT,
        customer_name=quotation.customer_name,
        customer_email=quotation.customer_email,
        customer_phone=quotation.customer_phone,
        customer_address=quotation.customer_address,
        customer_gstin=quotation.customer_gstin,
        discount=quotation.discount,
        notes=quotation.notes,
        terms=quotation.terms,
        client_brand=quotation.client_brand,
        project_scope=quotation.project_scope,
        volume_angles=quotation.volume_angles,
        duration_crew=quotation.duration_crew,
        created_by=user,
        amount_paid=Decimal('0'),
    )
    return sync_invoice_items(invoice, items_payload)