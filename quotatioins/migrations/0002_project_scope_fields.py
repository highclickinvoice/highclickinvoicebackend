from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('quotatioins', '0001_initial'),
    ]

    operations = [
        migrations.AddField(
            model_name='quotation',
            name='client_brand',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='quotation',
            name='project_scope',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='quotation',
            name='volume_angles',
            field=models.CharField(blank=True, max_length=255),
        ),
        migrations.AddField(
            model_name='quotation',
            name='duration_crew',
            field=models.CharField(blank=True, max_length=255),
        ),
    ]
