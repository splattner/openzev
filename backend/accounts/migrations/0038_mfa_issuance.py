from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0037_protect_login_credentials")]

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
