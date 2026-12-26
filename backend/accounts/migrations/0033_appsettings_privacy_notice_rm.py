from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0032_appsettings_map_and_privacy")]

    operations = [
        migrations.AddField(
            model_name="appsettings",
            name="privacy_notice_rm",
            field=models.TextField(blank=True, default="", max_length=4000),
        ),
    ]
