from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("invoices", "0036_job_recovery"),
    ]

    operations = [
        migrations.AddField(
            model_name="invoiceitem",
            name="is_local_sale",
            field=models.BooleanField(blank=True, editable=False, null=True),
        ),
    ]
