import uuid

from django.db import migrations, models


def seed_revisions(apps, schema_editor):
    # Existing items cannot be attributed safely by description or amount.
    apps.get_model("invoices", "Charge").objects.using(schema_editor.connection.alias).update(
        billing_revision=models.F("pk"),
    )


class Migration(migrations.Migration):
    dependencies = [("invoices", "0032_protect_participant_history")]

    operations = [
        migrations.AddField(
            model_name="invoiceitem", name="charge_revision",
            field=models.UUIDField(null=True, blank=True, editable=False),
        ),
        migrations.AddField(
            model_name="charge", name="billing_revision", field=models.UUIDField(null=True, editable=False),
        ),
        migrations.RunPython(seed_revisions, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="charge", name="billing_revision", field=models.UUIDField(default=uuid.uuid4, editable=False),
        ),
        migrations.AddConstraint(
            model_name="charge",
            constraint=models.UniqueConstraint(fields=["zev", "billing_revision"], name="charge_revision_per_zev"),
        ),
    ]
