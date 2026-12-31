"""Credential storage, deployment failure modes and upgrades (ADR 0066)."""

import io
import os
from unittest.mock import patch

from cryptography.fernet import Fernet
from django.conf import settings
from django.core import mail
from django.core.management import CommandError, call_command
from django.db.migrations.exceptions import IrreversibleError
from django.test import TestCase, override_settings
from rest_framework.test import APIClient

from audit.models import AuditEvent
from audit.services import redact_metadata
from config.logging import Event
from config.settings import credential_encryption_keys
from invoices import access_tokens
from invoices.models import InvoiceAccessToken
from invoices.pdf import _build_access_qr
from testing.factories import InvoiceFactory, ZevFactory
from testing.helpers import authenticate, bind_oauth_exchange, make_user, zev_manager
from testing.migrations import MigrationTestCase
from testing.reauth import sensitive
from zev import onboarding
from zev.models import ParticipantOnboardingToken

from . import magic_links, stored_credentials
from .api_keys import hash_secret
from .models import EmailVerificationToken, MagicLinkToken, OAuthExchangeCode, OAuthProvider, OAuthState, UserRole
from .test_oauth import PROVIDERS_CONFIG, make_provider, redirect_state


class StoredCredentialTests(TestCase):
    def setUp(self):
        self.admin = make_user("credential_admin", UserRole.ADMIN)
        self.client = APIClient()
        authenticate(self.client, self.admin)
        self.invoice = InvoiceFactory(zev__participant_invoice_access=True)
        self.participant = self.invoice.participant
        self.provider = make_provider()
        self.url = f"{PROVIDERS_CONFIG}{self.provider.pk}/"
        self.printed = access_tokens.get_or_create_for_invoice(self.invoice)
        self.invite = onboarding.get_or_create_for_participant(self.participant)

    def test_rotation_rejects_empty_slots_before_promoting_a_fallback(self):
        old = settings.CREDENTIAL_ENCRYPTION_KEYS[0]
        new = Fernet.generate_key().decode()
        original = self.provider.client_secret_encrypted
        for raw in (f",{old}", f"{new},,{old}", f"{new}, ", ""):
            with patch.dict(os.environ, CREDENTIAL_ENCRYPTION_KEYS=raw):
                with self.settings(CREDENTIAL_ENCRYPTION_KEYS=credential_encryption_keys()):
                    for args in ([], ["--check-only"]):
                        with self.assertRaises(CommandError):
                            call_command("rotate_credential_key", *args, stdout=io.StringIO())
        self.provider.refresh_from_db()
        self.assertEqual(self.provider.client_secret_encrypted, original)
        with patch.dict(os.environ, CREDENTIAL_ENCRYPTION_KEYS=f"{new}, {old}"):
            self.assertEqual(credential_encryption_keys(), [new, old])
            with self.settings(CREDENTIAL_ENCRYPTION_KEYS=credential_encryption_keys()):
                call_command("rotate_credential_key", stdout=io.StringIO())
        with self.settings(CREDENTIAL_ENCRYPTION_KEYS=[new]):
            call_command("rotate_credential_key", "--check-only", stdout=io.StringIO())

    @override_settings(DEBUG=False, WEBAUTHN_RP_ID="localhost", CSRF_TRUSTED_ORIGINS=[])
    def test_worker_preflight_does_not_require_browser_origins(self):
        call_command("rotate_credential_key", "--check-only", skip_checks=False, stdout=io.StringIO())
        with self.settings(CREDENTIAL_ENCRYPTION_KEYS=["bad"]), self.assertRaises(CommandError):
            call_command("rotate_credential_key", "--check-only", skip_checks=False, stdout=io.StringIO())

    def test_digests_are_not_credentials_and_need_no_encryption_key(self):
        user = make_user("link_holder")
        pending = make_user("pending")
        pending.is_active = False
        pending.save(update_fields=["is_active"])
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[]):
            signup = EmailVerificationToken.objects.create(user=pending, token="v" * 64)
            magic = magic_links.issue(user)
            exchange = OAuthExchangeCode.objects.create(user=user, code="one-time-code")
            state = OAuthState.objects.create(provider=self.provider, state="random-state")
            for obj, field in ((signup, "token"), (magic, "token"), (exchange, "code"), (state, "state")):
                loaded = type(obj).objects.get(pk=obj.pk)
                self.assertFalse(hasattr(loaded, field))
                self.assertEqual(getattr(loaded, f"{field}_hash"), hash_secret(getattr(obj, field)))

            self.assertIsNone(magic_links.consume(magic.token_hash))
            self.assertEqual(magic_links.consume(magic.token), user)
            self.assertIsNone(magic_links.consume(magic.token))
            for url, field, obj in (
                ("/api/v1/auth/verify-email/", "token", signup),
                ("/api/v1/auth/oauth/token-exchange/", "code", exchange),
            ):
                for value, expected in ((getattr(obj, f"{field}_hash"), 400), (getattr(obj, field), 200), (getattr(obj, field), 400)):
                    browser = APIClient()
                    if field == "code":
                        bind_oauth_exchange(browser, value)
                    self.assertEqual(browser.post(url, {field: value}, format="json").status_code, expected)

    def test_blank_edit_and_destination_change_preserve_a_write_only_secret(self):
        original = self.provider.client_secret_encrypted
        self.assertNotIn("super-secret", original)
        result = sensitive(self.client, self.url, {"client_secret": "", "scope": "openid"}, method="patch")
        self.assertEqual(result.status_code, 200)
        self.assertTrue(result.data["has_client_secret"])
        self.assertNotIn(original, str(result.data))
        self.provider.refresh_from_db()
        self.assertEqual(self.provider.client_secret_encrypted, original)
        result = sensitive(self.client, self.url, {"token_url": "https://new.example/token", "client_id": "changed"}, method="patch")
        self.assertEqual(result.status_code, 200)
        self.provider.refresh_from_db()
        self.assertEqual(self.provider.client_secret, "super-secret")
        self.assertNotEqual(self.provider.client_secret_encrypted, original)
        self.provider.client_secret_encrypted = original
        with self.assertRaises(stored_credentials.CredentialError):
            _ = self.provider.client_secret

    def test_unavailable_key_does_not_disclose_or_replace_a_provider_secret(self):
        original = self.provider.client_secret_encrypted
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=["invalid-private-key"]):
            result = self.client.get(self.url)
            self.assertTrue(result.data["has_client_secret"])
            self.assertNotIn(original, str(result.data))
            result = sensitive(self.client, self.url, {"client_secret": "new-sensitive-value"}, method="patch")
            self.assertEqual(result.status_code, 503)
            self.assertEqual(result.data["code"], "credentials_unavailable")
            self.assertNotIn("CREDENTIAL_ENCRYPTION_KEYS", str(result.data))
            self.assertNotIn("invalid-private-key", str(result.data))
            self.assertNotIn("new-sensitive-value", str(result.data))
            self.assertNotIn(original, str(result.data))
            self.assertFalse(AuditEvent.objects.filter(action_type="oauth_provider.update").exists())
            self.provider.refresh_from_db()
            self.assertEqual(self.provider.client_secret_encrypted, original)

        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
            result = sensitive(self.client, self.url, {"client_secret": "new-sensitive-value"}, method="patch")
            self.assertEqual(result.status_code, 200)
            self.provider.refresh_from_db()
            self.assertEqual(self.provider.client_secret, "new-sensitive-value")
            self.assertEqual(self.provider.redirect_url, "https://app.example/callback")
            event = AuditEvent.objects.get(action_type="oauth_provider.update")
            self.assertTrue(event.metadata_json["client_secret_rotated"])
            self.assertNotIn("new-sensitive-value", str(vars(event)))

    def test_callback_rejects_impossible_states_before_hashing(self):
        with patch("accounts.views_oauth.hash_secret") as digest:
            for value in ("s" * 65, "ä"):
                result = self.client.get("/api/v1/auth/oauth/callback/testidp/", {"state": value, "code": "test"})
                self.assertTrue(result.url.endswith("oauth_error=invalid_state"))
            digest.assert_not_called()

    def test_callback_without_a_key_never_contacts_the_provider(self):
        browser = APIClient()
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[]), patch("accounts.views_oauth._open_oauth_json") as send:
            response = browser.post("/api/v1/auth/oauth/login/testidp/", {}, format="json")
            result = browser.get("/api/v1/auth/oauth/callback/testidp/", {"state": redirect_state(response), "code": "test"})
            self.assertTrue(result.url.endswith("oauth_error=token_exchange_failed"))
            send.assert_not_called()
            self.assertFalse(OAuthExchangeCode.objects.exists())

    def test_missing_invalid_or_wrong_keys_keep_public_errors_uniform_and_delivery_available(self):
        secret = self.printed.secret
        invitation = self.invite.secret
        self.assertNotIn(secret, InvoiceAccessToken.objects.get().secret_encrypted)
        self.assertNotIn(invitation, ParticipantOnboardingToken.objects.get().secret_encrypted)
        for keys in ([], ["invalid"], [Fernet.generate_key().decode()]):
            with self.settings(CREDENTIAL_ENCRYPTION_KEYS=keys):
                self.assertIsNone(access_tokens.resolve(self.printed.prefix, secret))
                self.assertIsNone(onboarding.resolve(self.invite.prefix, invitation))
                self.assertIsNone(_build_access_qr(self.invoice, {"available": True}))
                for action in ("onboarding-link", "send-onboarding-link"):
                    response = self.client.post(f"/api/v1/zev/participants/{self.participant.pk}/{action}/")
                    self.assertEqual(response.status_code, 503, response.content)
                    self.assertEqual(response.data["code"], "credentials_unavailable")
                    self.assertNotIn(invitation, str(response.data))
        self.assertFalse(mail.outbox)
        self.assertEqual(InvoiceAccessToken.objects.get().secret, secret)
        self.assertEqual(ParticipantOnboardingToken.objects.get().secret, invitation)
        with self.settings(CREDENTIAL_ENCRYPTION_KEYS=[]):
            onboarding.revoke(self.invite)
            access_tokens.revoke_active_for_invoice(self.invoice)
            with self.assertRaises(stored_credentials.CredentialError):
                onboarding.get_or_create_for_participant(self.participant)
            with self.assertRaises(stored_credentials.CredentialError):
                access_tokens.get_or_create_for_invoice(self.invoice)
        self.assertIsNone(access_tokens.resolve(self.printed.prefix, secret))
        self.assertIsNone(onboarding.resolve(self.invite.prefix, invitation))

    def test_key_check_reads_live_rows_without_rewriting_or_logging_credentials(self):
        before = self.printed.secret_encrypted
        new = Fernet.generate_key().decode()
        out = io.StringIO()
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new, *settings.CREDENTIAL_ENCRYPTION_KEYS]):
            call_command("rotate_credential_key", "--check-only", stdout=out)
        self.assertIn("Verified 3 credential(s)", out.getvalue())
        self.printed.refresh_from_db()
        self.assertEqual(self.printed.secret_encrypted, before)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.credential_key_rotated").exists())
        with (
            override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new]),
            self.assertLogs("accounts.stored_credentials", "ERROR") as log,
            self.assertRaises(CommandError) as error,
        ):
            call_command("rotate_credential_key", "--check-only", stdout=out, stderr=out)
        self.assertEqual(len(log.records), 1)
        self.assertEqual(log.records[0].msg, Event.CREDENTIAL_UNREADABLE)
        self.assertEqual(log.records[0].error_code, "credential_unreadable")
        self.assertIn("3 of 3", str(error.exception))
        for obj in (self.provider, self.invite, self.printed):
            self.assertIn(f"{obj._meta.label} {obj.pk}", out.getvalue())
        self.assertIn(f"participant_id={self.participant.pk}", out.getvalue())
        self.assertIn(f"invoice_id={self.invoice.pk}", out.getvalue())
        for private in (new, self.provider.client_secret, self.provider.client_secret_encrypted):
            self.assertNotIn(private, str(log.output) + str(error.exception) + out.getvalue())

    def test_retirement_requires_confirmation_a_valid_keyring_and_an_unreadable_link(self):
        args = ("retire_unreadable_link", "invoice", str(self.printed.pk))
        with self.assertRaisesMessage(CommandError, "readable"):
            call_command(*args, "--confirm-key-loss")
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[]), self.assertRaises(CommandError):
            call_command(*args, "--confirm-key-loss")
        with self.assertRaisesMessage(CommandError, "confirm-key-loss"):
            call_command(*args)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.unreadable_link_retired").exists())

    def test_retirement_rolls_back_on_audit_failure(self):
        old_ciphertext = self.printed.secret_encrypted
        with (
            override_settings(CREDENTIAL_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]),
            patch("accounts.management.commands.retire_unreadable_link.record_audit_event", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            call_command("retire_unreadable_link", "invoice", str(self.printed.pk), "--confirm-key-loss")
        self.printed.refresh_from_db()
        self.assertIsNone(self.printed.revoked_at)
        self.assertEqual(self.printed.secret_encrypted, old_ciphertext)

    def test_permanent_loss_retires_only_specified_unreadable_links_and_keeps_revocation_history(self):
        out = io.StringIO()
        old_secret = self.printed.secret
        old_ciphertext = self.printed.secret_encrypted
        onboarding.revoke(self.invite)
        revoked = self.invite.revoked_at
        new = Fernet.generate_key().decode()
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new]):
            args = ("retire_unreadable_link", "invoice", str(self.printed.pk))
            call_command(*args, "--confirm-key-loss", stdout=out)
            self.printed.refresh_from_db()
            self.assertIsNotNone(self.printed.revoked_at)
            self.assertEqual(self.printed.secret, "")
            self.invite.refresh_from_db()
            with self.assertRaises(stored_credentials.CredentialError):
                _ = self.invite.secret
            call_command("retire_unreadable_link", "onboarding", str(self.invite.pk), "--confirm-key-loss", stdout=out)
            self.invite.refresh_from_db()
            self.assertEqual(self.invite.revoked_at, revoked)
            self.assertEqual(self.invite.secret, "")
            self.provider.client_secret = "replacement"
            self.provider.save()
            call_command("rotate_credential_key", "--check-only", stdout=out)
            call_command("rotate_credential_key", stdout=out)
            self.assertNotEqual(access_tokens.get_or_create_for_invoice(self.invoice).pk, self.printed.pk)
        self.assertIsNone(access_tokens.resolve(self.printed.prefix, old_secret))
        events = AuditEvent.objects.filter(action_type="auth.unreadable_link_retired")
        self.assertEqual(set(events.values_list("target_id", flat=True)), {str(self.invite.pk), str(self.printed.pk)})
        self.assertEqual(events.get(target_id=str(self.printed.pk)).metadata_json, {"invoice_id": str(self.invoice.pk)})
        self.assertEqual(events.get(target_id=str(self.invite.pk)).metadata_json, {"participant_id": str(self.participant.pk)})
        for community, expected in ((self.invoice.zev, 200), (ZevFactory(), 404)):
            reader = APIClient()
            authenticate(reader, zev_manager(community))
            for event in events:
                self.assertEqual(event.zev_id, self.invoice.zev_id)
                self.assertEqual(reader.get(f"/api/v1/audit/events/{event.pk}/").status_code, expected)
        for private in (new, old_secret, old_ciphertext, self.printed.prefix):
            self.assertNotIn(private, str(list(events.values())) + out.getvalue())

    def test_onboarding_missing_address_is_a_client_error(self):
        participant = InvoiceFactory(participant__email="").participant
        response = self.client.post(f"/api/v1/zev/participants/{participant.pk}/send-onboarding-link/")
        self.assertEqual(response.status_code, 400)
        self.assertFalse(ParticipantOnboardingToken.objects.filter(participant=participant).exists())

    def test_onboarding_mail_failure_keeps_the_exception_type_without_the_rendered_link(self):
        url = onboarding.public_url(self.invite)
        with (
            patch("zev.emails.send_onboarding_email", side_effect=TimeoutError(url)),
            self.assertLogs("zev.services", "ERROR") as log,
        ):
            result = self.client.post(f"/api/v1/zev/participants/{self.participant.pk}/send-onboarding-link/")
        self.assertEqual(result.status_code, 503)
        self.assertEqual(result.data["code"], "onboarding_delivery_failed")
        self.assertEqual(onboarding.get_or_create_for_participant(self.participant).pk, self.invite.pk)
        self.assertEqual(log.records[0].msg, Event.ONBOARDING_LINK_FAILED)
        self.assertIs(log.records[0].exception_class, TimeoutError)
        self.assertIsNone(log.records[0].exc_info)
        event = AuditEvent.objects.get(action_type="participant.send_onboarding_link")
        self.assertNotIn(self.invite.secret, str(vars(event)) + str(result.data) + str(log.output))

    def test_rotation_preserves_printed_and_emailed_links_and_revocations(self):
        printed = access_tokens.public_url(self.printed)
        invite = onboarding.public_url(self.invite)
        expiry = self.invite.expires_at
        revoked = access_tokens.get_or_create_for_invoice(InvoiceFactory())
        access_tokens.revoke_active_for_invoice(revoked.invoice)
        new = Fernet.generate_key().decode()
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new, *settings.CREDENTIAL_ENCRYPTION_KEYS]):
            call_command("rotate_credential_key", stdout=io.StringIO())
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[new], SECRET_KEY="changed"):
            self.provider.refresh_from_db()
            self.assertEqual(self.provider.client_secret, "super-secret")
            self.printed.refresh_from_db()
            self.invite.refresh_from_db()
            revoked.refresh_from_db()
            self.assertIsNotNone(revoked.revoked_at)
            self.assertEqual(access_tokens.public_url(self.printed), printed)
            self.assertEqual(onboarding.public_url(self.invite), invite)
            self.assertEqual(self.invite.expires_at, expiry)
            self.assertIsNone(access_tokens.resolve(revoked.prefix, revoked.secret))
            self.assertEqual(access_tokens.resolve(self.printed.prefix, self.printed.secret), self.printed)
            self.assertEqual(onboarding.resolve(self.invite.prefix, self.invite.secret), self.invite)
            event = AuditEvent.objects.get(action_type="auth.credential_key_rotated")
            self.assertEqual(event.target_type, "accounts.CredentialKeyring")
            self.assertNotIn(new, str(vars(event)))
            self.assertNotIn(self.printed.secret, str(vars(event)))

    def test_rotation_keeps_every_row_across_batch_boundaries(self):
        history = [
            InvoiceAccessToken(
                invoice=self.invoice, prefix=f"retired{i}", secret=f"secret{i}", revoked_at=self.printed.created_at,
            )
            for i in range(500)
        ]
        InvoiceAccessToken.objects.bulk_create(history)
        new = Fernet.generate_key().decode()
        with self.settings(CREDENTIAL_ENCRYPTION_KEYS=[new, *settings.CREDENTIAL_ENCRYPTION_KEYS]):
            call_command("rotate_credential_key", stdout=io.StringIO())
        with self.settings(CREDENTIAL_ENCRYPTION_KEYS=[new]):
            out = io.StringIO()
            call_command("rotate_credential_key", "--check-only", stdout=out)
            self.assertIn("Verified 503 credential(s)", out.getvalue())
            recovered = {row.pk: row.secret for row in InvoiceAccessToken.objects.filter(revoked_at__isnull=False)}
            self.assertEqual(recovered, {row.pk: f"secret{i}" for i, row in enumerate(history)})

    def test_misplaced_ciphertext_fails_closed_and_rolls_back_the_entire_rotation(self):
        original = self.provider.client_secret_encrypted
        InvoiceAccessToken.objects.filter(pk=self.printed.pk).update(secret_encrypted=self.invite.secret_encrypted)
        self.assertIsNone(access_tokens.resolve(self.printed.prefix, self.invite.secret))
        with self.assertRaisesMessage(CommandError, "No credentials were changed") as error:
            call_command("rotate_credential_key", stdout=io.StringIO())
        self.assertNotIn(self.invite.secret_encrypted, str(error.exception))
        self.provider.refresh_from_db()
        self.assertEqual(self.provider.client_secret_encrypted, original)
        self.assertFalse(AuditEvent.objects.filter(action_type="auth.credential_key_rotated").exists())

    def test_shared_or_partly_malformed_keys_are_refused(self):
        key = settings.CREDENTIAL_ENCRYPTION_KEYS[0]
        for settings_override in ({"SECRET_KEY": key}, {"MFA_ENCRYPTION_KEYS": [key]}, {"CREDENTIAL_ENCRYPTION_KEYS": [key, "invalid"]}):
            with override_settings(**settings_override), self.assertRaises(stored_credentials.CredentialError) as error:
                self.provider.client_secret = "replacement"
            self.assertNotIn(key, str(error.exception))

    def test_redaction_covers_storage_and_delivery_fields(self):
        fields = ("secret", "secret_encrypted", "client_secret_encrypted", "token_hash", "code_hash", "state_hash",
                  "CREDENTIAL_ENCRYPTION_KEYS", "onboarding_url", "link_url")
        self.assertEqual(redact_metadata({"details": dict.fromkeys(fields, "private")}), {})


class CredentialMigrationTests(MigrationTestCase):
    before = [
        ("accounts", "0034_initial_password_deadline"),
        ("invoices", "0040_one_unrevoked_access_token_per_invoice"),
        ("zev", "0053_zev_tariff_overview_note"),
    ]

    def test_links_without_providers_require_a_key_before_the_login_schema_changes(self):
        invoice = InvoiceFactory()
        user = make_user("old_login")
        magic_value = "m" * 43
        old = self.migrate(self.before)
        magic = old.get_model("accounts", "MagicLinkToken").objects.create(user_id=user.pk, token=magic_value)
        printed = old.get_model("invoices", "InvoiceAccessToken").objects.create(
            invoice_id=invoice.pk, prefix="old", secret="old-print",
        )
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[]), self.assertRaises(stored_credentials.CredentialError):
            self.migrate_to_latest()
        magic.refresh_from_db()
        printed.refresh_from_db()
        self.assertEqual((magic.token, printed.secret), (magic_value, "old-print"))
        printed.delete()
        old.get_model("zev", "ParticipantOnboardingToken").objects.create(
            participant_id=invoice.participant_id, prefix="old", secret="old-mail",
            expires_at=onboarding.default_expires_at(),
        )
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=["malformed"]), self.assertRaises(stored_credentials.CredentialError):
            self.migrate_to_latest()
        magic.refresh_from_db()
        self.assertEqual(magic.token, magic_value)
        self.migrate_to_latest()
        self.assertEqual(ParticipantOnboardingToken.objects.get().secret, "old-mail")
        self.assertEqual(magic_links.consume(magic_value), user)

    def test_upgrade_preserves_issued_credentials_and_refuses_plaintext_downgrade(self):
        invoice = InvoiceFactory(zev__participant_invoice_access=True)
        user = make_user("before_upgrade")
        invoice_prefix, invoice_secret = access_tokens.generate()
        invite_prefix, invite_secret = onboarding.generate()
        magic_value = "m" * 43
        old = self.migrate(self.before)
        provider = old.get_model("accounts", "OAuthProvider").objects.create(
            name="idp", client_secret="old-client", client_id="client", token_url="https://idp.example/token",
        )
        old.get_model("accounts", "OAuthState").objects.create(provider=provider, state="before-state")
        old.get_model("accounts", "OAuthExchangeCode").objects.create(user_id=user.pk, code="before-code")
        old.get_model("accounts", "MagicLinkToken").objects.create(user_id=user.pk, token=magic_value)
        old.get_model("accounts", "EmailVerificationToken").objects.create(user_id=user.pk, token="before-email")
        old.get_model("invoices", "InvoiceAccessToken").objects.create(
            invoice_id=invoice.pk, prefix=invoice_prefix, secret=invoice_secret,
        )
        old.get_model("zev", "ParticipantOnboardingToken").objects.create(
            participant_id=invoice.participant_id, prefix=invite_prefix, secret=invite_secret,
            expires_at=onboarding.default_expires_at(),
        )
        with override_settings(CREDENTIAL_ENCRYPTION_KEYS=[]), self.assertRaises(stored_credentials.CredentialError):
            self.migrate_to_latest()
        self.migrate_to_latest()
        self.assertEqual(OAuthProvider.objects.get().client_secret, "old-client")
        self.assertEqual(OAuthState.objects.get().state_hash, hash_secret("before-state"))
        self.assertEqual(OAuthExchangeCode.objects.get().code_hash, hash_secret("before-code"))
        self.assertEqual(EmailVerificationToken.objects.get().token_hash, hash_secret("before-email"))
        self.assertEqual(MagicLinkToken.objects.get().token_hash, hash_secret(magic_value))
        self.assertEqual(magic_links.consume(magic_value), user)
        self.assertEqual(access_tokens.resolve(invoice_prefix, invoice_secret).invoice_id, invoice.pk)
        self.assertEqual(onboarding.resolve(invite_prefix, invite_secret).participant_id, invoice.participant_id)
        with self.assertRaises(IrreversibleError):
            self.migrate(self.before)
