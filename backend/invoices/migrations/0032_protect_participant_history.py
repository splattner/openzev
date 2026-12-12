import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("invoices", "0031_feed_in_premium"),
        ("zev", "0050_participant_anonymized_at"),
    ]

    operations = [
        migrations.AlterField(
            model_name="invoice",
            name="participant",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name="invoices", to="zev.participant",
            ),
        ),
        migrations.AlterField(
            model_name="credit",
            name="participant",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT, related_name="credits", to="zev.participant",
            ),
        ),
    ]
