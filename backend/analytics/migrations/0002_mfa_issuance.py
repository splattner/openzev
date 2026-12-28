from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("analytics", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="analyticstoken",
            name="issued_with_mfa",
            field=models.BooleanField(default=False, db_default=False, editable=False),
        ),
    ]
