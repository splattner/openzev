import uuid

from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("accounts", "0039_merge_login_credentials_and_recovery_codes")]

    operations = [
        migrations.AddField(
            model_name="oauthstate", name="login_id", field=models.UUIDField(editable=False, null=True),
        ),
        migrations.CreateModel(
            name="BrowserSession",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("handle", models.UUIDField(default=uuid.uuid4, editable=False, unique=True)),
                ("version", models.PositiveIntegerField()),
                ("started_at", models.DateTimeField()),
                ("last_active_at", models.DateTimeField(db_index=True)),
                ("expires_at", models.DateTimeField(db_index=True)),
                ("device", models.CharField(max_length=32)),
                ("refresh_digest", models.CharField(max_length=64)),
                ("previous_digest", models.CharField(blank=True, max_length=64)),
                ("rotated_at", models.DateTimeField(null=True)),
                ("parent", models.ForeignKey(null=True, on_delete=models.CASCADE,
                                            related_name="impersonations", to="accounts.browsersession")),
                ("user", models.ForeignKey(on_delete=models.CASCADE,
                                          related_name="browser_sessions", to="accounts.user")),
            ],
        ),
    ]
