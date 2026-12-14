import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("exports", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="exportjob", name="redacted_count", field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="exportjob", name="error_code", field=models.CharField(blank=True, default="", max_length=32),
        ),
        migrations.AlterField(
            model_name="exportjob",
            name="export_type",
            field=models.CharField(
                choices=[("annual_statements", "Annual statements"), ("participant_data", "Participant data")],
                max_length=40,
            ),
        ),
        migrations.AddField(
            model_name="exportjob",
            name="participant",
            field=models.ForeignKey(
                blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="+", to="zev.participant",
            ),
        ),
    ]
