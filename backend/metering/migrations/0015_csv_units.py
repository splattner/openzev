from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("metering", "0014_sdat_reception")]
    operations = [
        migrations.AddField(
            model_name="importlog", name="csv_decision", field=models.JSONField(blank=True, default=dict),
        ),
        migrations.CreateModel(
            name="CsvConfirmation",
            fields=[
                ("id", models.UUIDField(editable=False, primary_key=True, serialize=False)),
                ("consumed_at", models.DateTimeField(auto_now_add=True, db_index=True)),
                ("log", models.OneToOneField(
                    null=True, on_delete=models.SET_NULL, related_name="+", to="metering.importlog",
                )),
            ],
        ),
        *[
            migrations.AlterField(
                model_name=model, name="resolution",
                field=models.CharField(
                    choices=[("15min", "15 minutes"), ("30min", "30 minutes"), ("hourly", "Hourly"), ("daily", "Daily")],
                    default="15min", max_length=10,
                ),
            )
            for model in ("meterreading", "quarantinedreading")
        ],
    ]
