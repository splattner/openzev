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
    now = timezone.now()
    pending.update(
        temporary_password_expires_at=Least(models.F("date_joined"), models.Value(now)) + timedelta(hours=24),
        initial_password_hash=models.F("password"),
        session_version=models.F("session_version") + 1,
    )
    user_ids = pending.values("pk")
    apps.get_model("accounts", "OAuthExchangeCode").objects.using(db).filter(user_id__in=user_ids).delete()
    # Before enforcement these could be issued using the temporary password.
    apps.get_model("accounts", "ApiKey").objects.using(db).filter(
        user_id__in=user_ids, revoked_at__isnull=True,
    ).update(revoked_at=now)
    for app, model in (("analytics", "AnalyticsToken"), ("tariffs", "PriceFeedToken")):
        apps.get_model(app, model).objects.using(db).filter(
            created_by_id__in=user_ids, revoked_at__isnull=True,
        ).update(revoked_at=now)


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0032_appsettings_map_and_privacy"),
        ("analytics", "0001_initial"),
        ("tariffs", "0025_price_feed_token"),
    ]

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
