from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('users', '0003_companysettings_pan'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='role',
            field=models.CharField(
                choices=[('Admin', 'Admin'), ('Manager', 'Manager'), ('Staff', 'Staff')],
                default='Staff',
                max_length=20,
            ),
        ),
    ]