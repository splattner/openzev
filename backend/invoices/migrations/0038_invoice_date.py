"""Store the invoice date, which was derived from ``created_at`` when a document was rendered.

Every invoice keeps the date its PDF printed: the Swiss day it was generated. A ZEV
transfer replaced ``created_at`` with the time of the import, which shows as an approval
before the creation. The due date was counted from the printed date, so it gives that back.
"""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import migrations, models

ZURICH = ZoneInfo("Europe/Zurich")


def backfill(apps, schema_editor):
    Invoice = apps.get_model("invoices", "Invoice")
    rows = Invoice.objects.values_list(
        "pk", "created_at", "approved_at", "due_date", "zev__payment_term_days",
    )
    for pk, created_at, approved_at, due_date, term in rows.iterator():
        if due_date and approved_at and approved_at < created_at:
            invoice_date = due_date - timedelta(days=term)
        else:
            invoice_date = created_at.astimezone(ZURICH).date()
        Invoice.objects.filter(pk=pk).update(invoice_date=invoice_date)


class Migration(migrations.Migration):

    dependencies = [
        ("invoices", "0037_local_sale_direction"),
    ]

    operations = [
        migrations.AddField(
            model_name="invoice",
            name="invoice_date",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.RunPython(backfill, migrations.RunPython.noop),
    ]
