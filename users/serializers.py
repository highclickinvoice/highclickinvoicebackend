# users/serializers.py
from django.contrib.auth import get_user_model
from rest_framework import serializers
from .models import CompanySettings

User = get_user_model()


class UserAccountSerializer(serializers.ModelSerializer):
    """Used by the Users admin page (list/create/update/delete team members)."""

    name = serializers.CharField(write_only=True, required=False, allow_blank=True)
    status = serializers.SerializerMethodField()
    lastLogin = serializers.SerializerMethodField()
    createdAt = serializers.DateTimeField(source='created_at', read_only=True, format='%Y-%m-%d')
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    isActive = serializers.BooleanField(source='is_active', required=False)

    class Meta:
        model = User
        fields = [
            'id',
            'name',
            'email',
            'role',
            'status',
            'lastLogin',
            'createdAt',
            'password',
            'isActive',
        ]
        read_only_fields = ['id']

    def get_status(self, obj):
        return 'Active' if obj.is_active else 'Inactive'

    def get_lastLogin(self, obj):
        return obj.last_login.strftime('%Y-%m-%d') if obj.last_login else '-'

    def to_representation(self, instance):
        ret = super().to_representation(instance)
        ret['name'] = instance.get_full_name().strip() or instance.email
        return ret

    def _split_name(self, name):
        parts = (name or '').strip().split(' ', 1)
        first = parts[0] if parts else ''
        last = parts[1] if len(parts) > 1 else ''
        return first, last

    def create(self, validated_data):
        name = validated_data.pop('name', '')
        password = validated_data.pop('password', None)
        first_name, last_name = self._split_name(name)

        if not password:
            raise serializers.ValidationError({'password': 'Password is required.'})

        user = User(
            email=validated_data['email'],
            first_name=first_name,
            last_name=last_name,
            role=validated_data.get('role', User.ROLE_STAFF),
            is_active=validated_data.get('is_active', True),
        )
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        name = validated_data.pop('name', None)
        password = validated_data.pop('password', None)

        if name is not None:
            instance.first_name, instance.last_name = self._split_name(name)
        if 'email' in validated_data:
            instance.email = validated_data['email']
        if 'role' in validated_data:
            instance.role = validated_data['role']
        if 'is_active' in validated_data:
            instance.is_active = validated_data['is_active']
        if password:
            instance.set_password(password)

        instance.save()
        return instance


class CompanySettingsSerializer(serializers.ModelSerializer):
    logo_url = serializers.SerializerMethodField()

    class Meta:
        model = CompanySettings
        fields = [
            'id',
            'company_name',
            'tagline',
            'email',
            'phone',
            'address',
            'gstin',
            'pan',
            'logo',
            'logo_url',
            'created_at',
            'updated_at',
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']

    def get_logo_url(self, obj):
        if obj.logo:
            request = self.context.get('request')
            return request.build_absolute_uri(obj.logo.url) if request else obj.logo.url
        return None