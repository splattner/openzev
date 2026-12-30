"""Protect existing login credentials in place. Roll back populated installations from backup."""

from django.db import migrations, models
from django.db.migrations.exceptions import IrreversibleError

from accounts.credential_v1 import keyring
from accounts.migrations._credentials_v1 import protect_field

DIGESTS = (
    ("EmailVerificationToken", "token_hash"),
    ("MagicLinkToken", "token_hash"),
    ("OAuthState", "state_hash"),
    ("OAuthExchangeCode", "code_hash"),
)


def preflight(apps, schema_editor):
    # Do not commit one-way login changes and only then discover that a
    # later link migration needs a key. Writers must be stopped for the upgrade.
    alias = schema_editor.connection.alias
    if (
        apps.get_model("accounts", "OAuthProvider").objects.using(alias).exclude(client_secret="").exists()
        or apps.get_model("invoices", "InvoiceAccessToken").objects.using(alias).exists()
        or apps.get_model("zev", "ParticipantOnboardingToken").objects.using(alias).exists()
    ):
        keyring()


def protect(apps, schema_editor):
    alias = schema_editor.connection.alias
    rows = apps.get_model("accounts", "OAuthProvider").objects.using(alias)
    protect_field(rows.exclude(client_secret_encrypted=""), "client_secret_encrypted")
    for model, field in DIGESTS:
        protect_field(apps.get_model("accounts", model).objects.using(alias), field, digest=True)


def reverse_empty_only(apps, schema_editor):
    for model in ["OAuthProvider", *(name for name, _ in DIGESTS)]:
        if apps.get_model("accounts", model).objects.using(schema_editor.connection.alias).exists():
            raise IrreversibleError("Restore the pre-upgrade backup. Login credentials cannot be downgraded.")


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0034_initial_password_deadline"),
        ("invoices", "0040_one_unrevoked_access_token_per_invoice"),
        ("zev", "0053_zev_tariff_overview_note"),
    ]

    operations = [
        migrations.RunPython(preflight, migrations.RunPython.noop),
        migrations.RenameField("oauthprovider", "client_secret", "client_secret_encrypted"),
        migrations.AlterField("oauthprovider", "client_secret_encrypted", models.TextField(blank=True, editable=False)),
        migrations.RenameField("emailverificationtoken", "token", "token_hash"),
        migrations.AlterField(
            "emailverificationtoken", "token_hash",
            models.CharField(db_index=True, editable=False, max_length=64, unique=True),
        ),
        migrations.RenameField("magiclinktoken", "token", "token_hash"),
        migrations.AlterField(
            "magiclinktoken", "token_hash",
            models.CharField(db_index=True, editable=False, max_length=64, unique=True),
        ),
        migrations.RenameField("oauthstate", "state", "state_hash"),
        migrations.AlterField(
            "oauthstate", "state_hash",
            models.CharField(db_index=True, editable=False, max_length=64, unique=True),
        ),
        migrations.RenameField("oauthexchangecode", "code", "code_hash"),
        migrations.AlterField(
            "oauthexchangecode", "code_hash",
            models.CharField(db_index=True, editable=False, max_length=64, unique=True),
        ),
        migrations.RunPython(protect, reverse_empty_only),
    ]
