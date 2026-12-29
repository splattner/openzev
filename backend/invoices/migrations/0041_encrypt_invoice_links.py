"""Protect existing links in place. Roll back populated installations from backup."""

from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError

from accounts.migrations._credentials_v1 import protect_field


def protect(apps, schema_editor):
    alias = schema_editor.connection.alias
    rows = apps.get_model("invoices", "InvoiceAccessToken").objects.using(alias)
    protect_field(rows, "secret_encrypted")


def reverse_empty_only(apps, schema_editor):
    if apps.get_model("invoices", "InvoiceAccessToken").objects.using(schema_editor.connection.alias).exists():
        raise IrreversibleError("Restore the pre-upgrade backup. Encrypted links cannot be downgraded.")


class Migration(migrations.Migration):
    dependencies = [("invoices", "0040_one_unrevoked_access_token_per_invoice"), ("accounts", "0037_protect_login_credentials")]

    operations = [
        migrations.RenameField("invoiceaccesstoken", "secret", "secret_encrypted"),
        migrations.AlterField("invoiceaccesstoken", "secret_encrypted", models.TextField(editable=False)),
        migrations.RunPython(protect, reverse_empty_only),
    ]
