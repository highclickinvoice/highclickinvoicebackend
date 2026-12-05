from decimal import Decimal, InvalidOperation

from rest_framework import serializers


VALID_GST_RATES = {Decimal('0'), Decimal('5'), Decimal('12'), Decimal('18'), Decimal('28')}


def to_decimal(value, field_name, minimum=None):
    try:
        decimal_value = Decimal(str(value if value not in (None, '') else 0))
    except (InvalidOperation, TypeError):
        raise serializers.ValidationError({field_name: 'Enter a valid number.'})

    if minimum is not None and decimal_value < minimum:
        raise serializers.ValidationError({field_name: f'Must be at least {minimum}.'})

    return decimal_value


def validate_gst_rate(value):
    decimal_value = to_decimal(value, 'gstRate', Decimal('0'))
    if decimal_value not in VALID_GST_RATES:
        raise serializers.ValidationError({'gstRate': 'Unsupported GST rate.'})
    return decimal_value
