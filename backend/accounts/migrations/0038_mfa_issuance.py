from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0032_appsettings_map_and_privacy")]

    operations = [
        migrations.AddField(
            model_name="apikey",
            name="issued_with_mfa",
            field=models.BooleanField(default=False, db_default=False, editable=False),
        ),
        migrations.AddField(
            model_name="oauthstate",
            name="linked_with_mfa",
            field=models.BooleanField(default=False, db_default=False, editable=False),
        ),
    ]
