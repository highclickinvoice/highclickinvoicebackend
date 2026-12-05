from rest_framework import viewsets

from .models import Product
from .serializers import ProductSerializer


class ProductViewSet(viewsets.ModelViewSet):
    serializer_class = ProductSerializer
    search_fields = ('name', 'description')
    ordering_fields = ('name', 'rate', 'created_at')
    ordering = ('name',)

    def get_queryset(self):
        return Product.objects.filter(is_active=True)
