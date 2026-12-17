from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("invoices", "0034_structured_payment_references"),
    ]

    operations = [
        migrations.AddField(
            model_name='emaillog',
            name='payment_error',
            field=models.JSONField(blank=True, editable=False, null=True),
        ),
    ]
