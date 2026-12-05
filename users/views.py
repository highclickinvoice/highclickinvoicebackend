# users/views.py
from django.contrib.auth import get_user_model
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated, IsAdminUser

from .models import CompanySettings
from .serializers import CompanySettingsSerializer, UserAccountSerializer

User = get_user_model()


class IsAdminRole(BasePermission):
    """
    Only lets through users whose `role` field is Admin — this is the
    field the frontend's role dropdown (Admin/Manager/Staff) actually
    edits, unlike Django's built-in is_staff/is_superuser flags.
    """

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user
            and user.is_authenticated
            and (user.role == User.ROLE_ADMIN or user.is_superuser)
        )


class CompanySettingsViewSet(viewsets.ModelViewSet):
    queryset = CompanySettings.objects.all()
    serializer_class = CompanySettingsSerializer
    permission_classes = [IsAuthenticated]

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [IsAdminUser()]
        return super().get_permissions()

    def get_object(self):
        return CompanySettings.get_instance()

    def list(self, request, *args, **kwargs):
        instance = CompanySettings.get_instance()
        serializer = self.get_serializer(instance)
        return Response(serializer.data)

    @action(detail=False, methods=['get'])
    def current(self, request):
        """GET /api/users/company-settings/current/"""
        instance = CompanySettings.get_instance()
        serializer = self.get_serializer(instance, context={'request': request})
        return Response(serializer.data)


class UserViewSet(viewsets.ModelViewSet):
    """
    Powers the frontend "Users" page (/api/users/accounts/).
    Only users whose `role` is Admin can view/add/edit/remove team members.
    """
    queryset = User.objects.all().order_by('-created_at')
    serializer_class = UserAccountSerializer
    permission_classes = [IsAdminRole]
    search_fields = ('first_name', 'last_name', 'email', 'role')
    ordering_fields = ('created_at', 'email')

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        if instance.id == request.user.id:
            return Response(
                {'message': "You can't delete your own account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return super().destroy(request, *args, **kwargs) 