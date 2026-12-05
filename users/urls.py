# users/urls.py
from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import CompanySettingsViewSet, UserViewSet

router = DefaultRouter()
router.register(r'company-settings', CompanySettingsViewSet, basename='company-settings')
router.register(r'accounts', UserViewSet, basename='user-account')

urlpatterns = [
    path('', include(router.urls)),
]