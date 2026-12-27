from datetime import timedelta

from django.db import migrations, models
from django.db.models.functions import Least
from django.utils import timezone


def bound_existing_passwords(apps, schema_editor):
    db = schema_editor.connection.alias
    User = apps.get_model("accounts", "User")
    # The old flag did not distinguish admin-chosen and random passwords.
    # Never restart a lifetime at upgrade, or expire a passwordless signup.
    pending = User.objects.using(db).filter(must_change_password=True).exclude(
        password__startswith="!",
    ).exclude(password="")
    pending.update(
        temporary_password_expires_at=Least(models.F("date_joined"), models.Value(timezone.now())) + timedelta(hours=24),
        initial_password_hash=models.F("password"),
        session_version=models.F("session_version") + 1,
    )
    apps.get_model("accounts", "OAuthExchangeCode").objects.using(db).filter(
        user_id__in=pending.values("pk"),
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0032_appsettings_map_and_privacy")]

    operations = [
        migrations.AddField(
            model_name="user",
            name="initial_password_hash",
            field=models.CharField(blank=True, default="", editable=False, max_length=128),
        ),
        migrations.AddField(
            model_name="user",
            name="temporary_password_expires_at",
            field=models.DateTimeField(editable=False, null=True),
        ),
        migrations.RunPython(bound_existing_passwords, migrations.RunPython.noop),
    ]
