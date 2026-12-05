from decouple import config
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = 'Create or update the development admin user.'

    def handle(self, *args, **options):
        User = get_user_model()
        email = config('DEV_ADMIN_EMAIL', default='admin@highclick.com')
        password = config('DEV_ADMIN_PASSWORD', default='Admin@123')

        user, created = User.objects.get_or_create(
            email=email,
            defaults={
                'first_name': 'Admin',
                'last_name': 'User',
                'is_staff': True,
                'is_superuser': True,
                'is_active': True,
            },
        )
        user.first_name = 'Admin'
        user.last_name = 'User'
        user.is_staff = True
        user.is_superuser = True
        user.is_active = True
        user.set_password(password)
        user.save()

        action = 'Created' if created else 'Updated'
        self.stdout.write(self.style.SUCCESS(f'{action} dev admin: {email}'))
