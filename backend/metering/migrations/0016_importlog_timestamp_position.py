from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("metering", "0015_csv_units"),
    ]

    operations = [
        migrations.AddField(
            model_name="importlog",
            name="timestamp_position",
            field=models.CharField(blank=True, db_default="", default="", help_text="Interval edge marked by standard CSV timestamps (start or end). Empty for older and other imports.", max_length=8),
        ),
    ]
