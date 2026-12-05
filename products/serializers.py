from rest_framework import serializers

from .models import Product


class ProductSerializer(serializers.ModelSerializer):
    gstRate = serializers.DecimalField(source='gst_rate', max_digits=5, decimal_places=2, required=False)

    class Meta:
        model = Product
        fields = (
            'id',
            'name',
            'description',
            'rate',
            'gstRate',
            'is_active',
            'created_at',
            'updated_at',
        )
        read_only_fields = ('id', 'created_at', 'updated_at')
