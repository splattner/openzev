from django.db import migrations, models
from django.utils import timezone


def date_existing_overviews(apps, schema_editor):
    """Every overview so far showed the prices of the day it was delivered."""
    documents = apps.get_model("inbox", "DeliveredDocument").objects
    for document in documents.filter(kind="tariff_overview", period_start__isnull=True).iterator():
        document.period_start = document.period_end = timezone.localdate(document.delivered_at)
        document.save(update_fields=["period_start", "period_end"])


class Migration(migrations.Migration):
    dependencies = [("inbox", "0003_credit_note_kind")]

    operations = [
        migrations.RemoveConstraint(model_name="delivereddocument", name="inbox_one_current_tariff_overview"),
        migrations.RemoveConstraint(model_name="delivereddocument", name="inbox_one_current_report"),
        migrations.RunPython(date_existing_overviews, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="delivereddocument",
            constraint=models.UniqueConstraint(
                condition=models.Q(
                    ("kind__in", ["annual_statement", "financial_summary", "tariff_overview"]),
                    ("superseded_at__isnull", True),
                ),
                fields=("participant", "kind", "period_start", "period_end"),
                name="inbox_one_current_report",
            ),
        ),
    ]
