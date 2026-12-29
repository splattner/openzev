from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0038_mfa_issuance"),
        ("accounts", "0036_wrap_recovery_codes"),
    ]

    operations = []
