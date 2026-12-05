from decimal import Decimal, ROUND_HALF_UP

from django.db import transaction
from django.utils import timezone

from .models import Invoice, InvoiceItem
from .validators import to_decimal, validate_gst_rate


MONEY_QUANT = Decimal('0.01')


def money(value):
    return Decimal(value).quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)


def generate_invoice_number():
    year = timezone.localdate().year
    prefix = f'HCS-INV-{year}-'
    minimum_start = 5  # next invoice should not be numbered below this

    last_invoice = (
        Invoice.objects.filter(invoice_no__startswith=prefix)
        .order_by('-invoice_no')
        .first()
    )

    if not last_invoice:
        return f'{prefix}{minimum_start:04d}'

    last_sequence = int(last_invoice.invoice_no.rsplit('-', 1)[-1])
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


def calculate_invoice_totals(items, invoice_discount=0, amount_paid=0):
    calculated_items = [calculate_item_totals(item) for item in items]
    subtotal = sum((item['taxable_amount'] for item in calculated_items), Decimal('0'))
    cgst = sum((item['cgst'] for item in calculated_items), Decimal('0'))
    sgst = sum((item['sgst'] for item in calculated_items), Decimal('0'))
    igst = sum((item['igst'] for item in calculated_items), Decimal('0'))
    discount = to_decimal(invoice_discount, 'discount', Decimal('0'))
    paid = to_decimal(amount_paid, 'amountPaid', Decimal('0'))
    grand_total = max(subtotal + cgst + sgst + igst - discount, Decimal('0'))
    balance = max(grand_total - paid, Decimal('0'))

    return {
        'items': calculated_items,
        'subtotal': money(subtotal),
        'cgst': money(cgst),
        'sgst': money(sgst),
        'igst': money(igst),
        'discount': money(discount),
        'grand_total': money(grand_total),
        'amount_paid': money(paid),
        'balance': money(balance),
    }


def update_invoice_payment_status(invoice):
    if invoice.status == Invoice.STATUS_CANCELLED:
        return
    if invoice.balance <= 0 and invoice.grand_total > 0:
        invoice.status = Invoice.STATUS_PAID
    elif invoice.amount_paid > 0:
        invoice.status = Invoice.STATUS_PARTIAL
    elif invoice.status == Invoice.STATUS_PAID:
        invoice.status = Invoice.STATUS_SENT


@transaction.atomic
def sync_invoice_items(invoice, items):
    totals = calculate_invoice_totals(items, invoice.discount, invoice.amount_paid)
    invoice.items.all().delete()

    item_instances = []
    for raw_item, calculated in zip(items, totals['items']):
        item_instances.append(
            InvoiceItem(
                invoice=invoice,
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

    InvoiceItem.objects.bulk_create(item_instances)
    invoice.subtotal = totals['subtotal']
    invoice.cgst = totals['cgst']
    invoice.sgst = totals['sgst']
    invoice.igst = totals['igst']
    invoice.grand_total = totals['grand_total']
    invoice.balance = totals['balance']
    update_invoice_payment_status(invoice)
    invoice.save()
    return invoice