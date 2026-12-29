"""Keep the full rendered subject of each invoice email."""

from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError
from django.db.models.functions import Length


def require_short_subjects(apps, schema_editor):
    EmailLog = apps.get_model("invoices", "EmailLog")
    if schema_editor.connection.vendor == "postgresql":
        # Take the ALTER lock up front so no writer can race the length check.
        table = schema_editor.quote_name(EmailLog._meta.db_table)
        schema_editor.execute(f"LOCK TABLE {table} IN ACCESS EXCLUSIVE MODE")
    logs = EmailLog.objects.using(schema_editor.connection.alias)
    if logs.alias(subject_length=Length("subject")).filter(subject_length__gt=500).exists():
        raise IrreversibleError(
            "Invoice email logs contain subjects longer than 500 characters. "
            "Keep the widened column when rolling back the application."
        )


class Migration(migrations.Migration):
    dependencies = [
        ("invoices", "0041_encrypt_invoice_links"),
    ]

    operations = [
        migrations.AlterField(
            model_name='emaillog',
            name='error_code',
            field=models.CharField(blank=True, choices=[('interrupted', 'Interrupted before sending'), ('replaced', 'Replaced by a newer attempt'), ('cancelled', 'Invoice cancelled before sending'), ('invalid_subject', 'Line break in email subject'), ('not_sent', 'No message sent'), ('unexpected_result', 'Unexpected mail backend result')], db_default='', default='', editable=False, max_length=20),
        ),
        migrations.AlterField(
            model_name="emaillog",
            name="subject",
            field=models.CharField(),
        ),
        migrations.RunPython(migrations.RunPython.noop, require_short_subjects),
    ]
