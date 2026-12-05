from rest_framework import viewsets

from .models import Customer
from .serializers import CustomerSerializer


class CustomerViewSet(viewsets.ModelViewSet):
    serializer_class = CustomerSerializer
    search_fields = ('name', 'email', 'phone', 'gstin')
    ordering_fields = ('name', 'created_at')
    ordering = ('name',)

    def get_queryset(self):
        return Customer.objects.filter(is_active=True)
