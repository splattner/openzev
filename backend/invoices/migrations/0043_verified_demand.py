from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError


def require_no_demand(apps, schema_editor):
    rows = apps.get_model("invoices", "InvoiceItem").objects.using(schema_editor.connection.alias)
    if rows.filter(item_type="demand").exists():
        raise IrreversibleError("Preserve verified demand records before rolling back.")


class Migration(migrations.Migration):

    dependencies = [
        ('invoices', '0042_email_delivery'),
    ]

    operations = [
        migrations.AddField(
            model_name='invoiceitem',
            name='demand_evidence',
            field=models.JSONField(blank=True, editable=False, null=True),
        ),
        migrations.AlterField(
            model_name='invoiceitem',
            name='item_type',
            field=models.CharField(choices=[('local_energy', 'Local Energy (Solar)'), ('grid_energy', 'Grid Energy (Netzstrom)'), ('feed_in', 'Feed-in Credit'), ('demand', 'Connection demand'), ('fee', 'Fee'), ('credit', 'Credit')], max_length=20),
        ),
        migrations.RunPython(migrations.RunPython.noop, require_no_demand),
    ]
