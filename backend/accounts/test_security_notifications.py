"""Security notification emails: what is sent, to whom, and that sending can
never break the action it reports.

Spec: docs/specs/2026-03-community-and-access.md §5.6c.
"""

from unittest import mock

import pyotp
from cryptography.fernet import Fernet
from django.core import mail
from django.test import RequestFactory, TestCase
from django.test.utils import override_settings
from testing.reauth import sensitive
from rest_framework.test import APIClient

from testing.helpers import authenticate as auth, make_user

from . import mfa, notifications
from .models import TotpDevice, UserRole
from .tasks import send_security_notification
from .test_mfa import MFA_URL, RECOVERY_CODES_URL, TOTP_CONFIRM_URL, TOTP_DEVICE_URL
from testing.passkeys import (
    ORIGIN,
    PASSKEYS_URL,
    RP_ID,
    SoftAuthenticator,
    register_passkey,
)

TEST_KEY = Fernet.generate_key().decode()

CHANGE_PASSWORD = "/api/v1/auth/me/change-password/"


def _subjects() -> list[str]:
    return [message.subject for message in mail.outbox]


class ComposeTests(TestCase):
    def setUp(self):
        self.user = make_user("nt_compose", UserRole.USER)
        self.user.first_name = "Ada"

    def test_every_event_composes(self):
        for event in notifications.EVENTS:
            subject, body = notifications.compose(self.user, event, detail="Laptop")
            self.assertTrue(subject, event)
            self.assertIn("When:", body, event)
            self.assertNotIn("{detail}", body, event)

    def test_italian_notices_cover_every_event_and_keep_the_security_advice(self):
        for event, (_, _, audience) in notifications.EVENTS.items():
            subject, body = notifications.compose(self.user, event, detail="Laptop", language="it")
            self.assertTrue(subject, event)
            self.assertIn("Buongiorno Ada,", body)
            self.assertIn("Data e ora:", body)
            self.assertIn("Non può disattivarlo.", body)
            self.assertEqual("cambi la password" in body, audience in (notifications.SELF, notifications.RECOVERY))
            if event.startswith(("passkey_", "login_")) or event == "api_key_created":
                self.assertIn("«Laptop»", body)

    def test_french_notices_preserve_details_and_distinguish_admin_actions(self):
        for event, (_, _, audience) in notifications.EVENTS.items():
            subject, body = notifications.compose(
                self.user, event, detail="3" if audience == notifications.RECOVERY else "Portable",
                language="fr", ip="203.0.113.7",
            )
            self.assertIn("openZEV", subject)
            self.assertTrue(body.startswith("Bonjour Ada,"))
            if audience == notifications.ADMIN:
                self.assertNotIn("203.0.113.7", body)
            else:
                self.assertIn("Adresse IP : 203.0.113.7", body)
            self.assertIn("désactiver ces avis", body)
            self.assertEqual("changez votre mot de passe" in body, audience == notifications.SELF)
            if event.startswith(("passkey_", "login_")) or event == "api_key_created":
                self.assertIn("« Portable »", body.replace("\u00a0", " "))
            if audience == notifications.RECOVERY:
                self.assertIn("générez de nouveaux codes", body)
                self.assertIn("restants\u00a0: 3", body)

    def test_names_the_passkey_and_the_person(self):
        subject, body = notifications.compose(self.user, "passkey_added", detail="MacBook Touch ID")
        self.assertIn("passkey", subject.lower())
        self.assertIn('"MacBook Touch ID"', body)
        self.assertTrue(body.startswith("Hello Ada,"))

    def test_greets_without_a_name_and_says_when_and_from_where(self):
        self.user.first_name = ""
        _, body = notifications.compose(
            self.user, "password_changed", when="2026-09-20T15:31:00+00:00", ip="203.0.113.7"
        )
        self.assertTrue(body.startswith("Hello,\n"))
        self.assertIn("When: 2026-09-20 15:31 UTC", body)
        self.assertIn("From: 203.0.113.7", body)

    def test_omits_the_origin_line_when_unknown(self):
        for event in ("password_changed", "recovery_code_used"):
            _, body = notifications.compose(self.user, event)
            self.assertNotIn("From:", body, event)

    def test_an_unparseable_time_falls_back_to_now_instead_of_failing(self):
        _, body = notifications.compose(self.user, "password_changed", when="not a date")
        self.assertIn("UTC", body)

    def test_advice_differs_when_an_administrator_did_it(self):
        _, own = notifications.compose(self.user, "passkey_added", detail="x")
        _, admin = notifications.compose(self.user, "mfa_reset_by_admin")
        self.assertIn("change your password", own)
        self.assertNotIn("change your password", admin)
        self.assertIn("contact your administrator", admin)

    def test_admin_addresses_stay_out_of_the_queue_and_older_queued_notices(self):
        request = RequestFactory().post("/")
        request.audit_ip_address = "203.0.113.7"
        for event in ("mfa_reset_by_admin", "sessions_revoked_by_admin"):
            with self.subTest(event=event), mock.patch.object(send_security_notification, "delay") as queued:
                with self.captureOnCommitCallbacks(execute=True):
                    notifications.notify(self.user, event, request=request)
                    queued.assert_not_called()
                queued.assert_called_once()
                self.assertNotIn("ip", queued.call_args.args[2])
                _, body = notifications.compose(self.user, event, ip=request.audit_ip_address)
                self.assertNotIn(request.audit_ip_address, body)

    def test_says_it_cannot_be_turned_off(self):
        _, body = notifications.compose(self.user, "totp_enabled")
        self.assertIn("cannot be turned off", body)

    def test_an_unknown_event_is_a_programming_error(self):
        with self.assertRaises(ValueError):
            notifications.notify(self.user, "made_up")


class NotifyGuardTests(TestCase):
    def test_no_mail_without_an_address(self):
        user = make_user("nt_noaddr", UserRole.USER)
        user.email = ""
        with self.captureOnCommitCallbacks(execute=True):
            notifications.notify(user, "password_changed")
        self.assertEqual(mail.outbox, [])

    def test_no_mail_to_an_inactive_account(self):
        user = make_user("nt_inactive", UserRole.USER)
        user.is_active = False
        with self.captureOnCommitCallbacks(execute=True):
            notifications.notify(user, "password_changed")
        self.assertEqual(mail.outbox, [])

    def test_an_account_gone_by_send_time_gets_nothing(self):
        user = make_user("nt_gone", UserRole.USER)
        user_id = user.pk
        user.delete()
        send_security_notification(user_id, "password_changed", {})
        self.assertEqual(mail.outbox, [])

    def test_an_account_deactivated_before_send_time_gets_nothing(self):
        user = make_user("nt_late", UserRole.USER)
        type(user).objects.filter(pk=user.pk).update(is_active=False)
        send_security_notification(user.pk, "password_changed", {})
        self.assertEqual(mail.outbox, [])


@override_settings(MFA_ENCRYPTION_KEYS=[TEST_KEY], WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
class NotificationHookTests(TestCase):
    def setUp(self):
        self.user = make_user("nt_user", UserRole.USER)
        self.client = APIClient()
        auth(self.client, self.user)

    def _enrol_totp(self):
        secret = sensitive(self.client, TOTP_DEVICE_URL).data["secret"]
        return self.client.post(TOTP_CONFIRM_URL, {"code": pyotp.TOTP(secret).now()})

    def test_enabling_an_authenticator_sends_a_notice_to_the_account(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self._enrol_totp().status_code, 200)
            self.assertEqual(mail.outbox, [])
        self.assertEqual(_subjects(), ["An authenticator app was added to your openZEV account"])
        self.assertEqual(mail.outbox[0].to, ["nt_user@example.com"])
        self.assertIn("From: 127.0.0.1", mail.outbox[0].body)

    def test_italian_request_language_survives_delivery_through_the_worker(self):
        self.client.defaults["HTTP_ACCEPT_LANGUAGE"] = "it-CH"
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self._enrol_totp().status_code, 200)
        self.assertIn("app di autenticazione", mail.outbox[0].subject)
        self.assertIn("Indirizzo IP: 127.0.0.1", mail.outbox[0].body)

    def test_italian_recovery_notice_reports_the_remaining_count_and_security_advice(self):
        codes = self._enrol_totp().data["recovery_codes"]
        payload = {"mfa_token": mfa.issue_challenge(self.user), "code": codes[0]}
        with self.captureOnCommitCallbacks(execute=True):
            response = APIClient().post(MFA_URL, payload, format="json", HTTP_ACCEPT_LANGUAGE="it-CH")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(mail.outbox, [])
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("codice di recupero", mail.outbox[0].subject)
        self.assertIn("Codici di recupero inutilizzati rimasti: 9.", mail.outbox[0].body)
        self.assertIn("Indirizzo IP: 127.0.0.1", mail.outbox[0].body)
        self.assertIn("disconnetta gli altri dispositivi", mail.outbox[0].body)
        self.assertNotIn(codes[0], mail.outbox[0].body)

    def test_beginning_enrolment_without_confirming_sends_nothing(self):
        sensitive(self.client, TOTP_DEVICE_URL)
        self.assertEqual(mail.outbox, [])

    def test_removing_an_active_authenticator_sends_a_notice(self):
        code = self._enrol_totp().data["recovery_codes"][0]
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(sensitive(self.client, TOTP_DEVICE_URL, method="delete", code=code).status_code, 204)
            self.assertEqual(mail.outbox, [])
        self.assertEqual(_subjects(), ["The authenticator app was removed from your openZEV account"])

    def test_discarding_an_unconfirmed_enrolment_sends_nothing(self):
        sensitive(self.client, TOTP_DEVICE_URL)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(sensitive(self.client, TOTP_DEVICE_URL, method="delete").status_code, 204)
        self.assertEqual(mail.outbox, [])

    def test_regenerating_recovery_codes_sends_a_notice(self):
        code = self._enrol_totp().data["recovery_codes"][0]
        mail.outbox.clear()
        with self.captureOnCommitCallbacks(execute=True):
            response = sensitive(self.client, RECOVERY_CODES_URL, code=code)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(mail.outbox, [])
        self.assertEqual(_subjects(), ["New recovery codes were generated for your openZEV account"])
        for code in response.data["recovery_codes"]:
            self.assertNotIn(code, mail.outbox[0].body)

    def test_recovery_sign_in_sends_the_remaining_count_once_after_commit(self):
        codes = self._enrol_totp().data["recovery_codes"]
        payload = {"mfa_token": mfa.issue_challenge(self.user), "code": codes[0]}
        with self.captureOnCommitCallbacks(execute=True):
            response = APIClient().post(MFA_URL, payload, format="json", REMOTE_ADDR="203.0.113.7")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(mail.outbox, [])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(APIClient().post(MFA_URL, payload, format="json").status_code, 400)
        self.assertEqual(_subjects(), ["A recovery code was used to sign in to your openZEV account"])
        self.assertEqual(mail.outbox[0].to, [self.user.email])
        self.assertIn("From: 203.0.113.7", mail.outbox[0].body)
        self.assertIn("Unused codes remaining: 9.", mail.outbox[0].body)
        self.assertIn("sign out other devices", mail.outbox[0].body)
        for code in codes:
            self.assertNotIn(code, mail.outbox[0].body)

    def test_adding_and_removing_a_passkey_name_it_in_the_notice(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = register_passkey(self.client, SoftAuthenticator(), name="Work laptop")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(_subjects(), ["A passkey was added to your openZEV account"])
        self.assertIn('"Work laptop"', mail.outbox[0].body)

        mail.outbox.clear()
        passkey_id = response.data["passkey"]["id"]
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(sensitive(self.client, f"{PASSKEYS_URL}{passkey_id}/", method="delete").status_code, 204)
            self.assertEqual(mail.outbox, [])
        self.assertEqual(_subjects(), ["A passkey was removed from your openZEV account"])
        self.assertIn('"Work laptop"', mail.outbox[0].body)

    def test_changing_the_password_sends_a_notice(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                CHANGE_PASSWORD, {"old_password": "pass1234", "new_password": "Uniquely-Long-9164!"}, format="json"
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(_subjects(), ["Your openZEV password was changed"])

    def test_password_change_delivers_a_notice_in_the_request_language(self):
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                CHANGE_PASSWORD, {"old_password": "pass1234", "new_password": "Uniquely-Long-9164!"},
                format="json", HTTP_ACCEPT_LANGUAGE="fr-CH",
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(_subjects(), ["Votre mot de passe openZEV a été modifié"])
        self.assertIn("vos autres appareils", mail.outbox[0].body)

    def test_a_failed_password_change_sends_nothing(self):
        self.client.post(CHANGE_PASSWORD, {"old_password": "wrong", "new_password": "Uniquely-Long-9164!"}, format="json")
        self.assertEqual(mail.outbox, [])


@override_settings(MFA_ENCRYPTION_KEYS=[TEST_KEY])
class AdminActionNotificationTests(TestCase):
    def setUp(self):
        self.admin = make_user("nt_admin", UserRole.ADMIN)
        self.target = make_user("nt_target", UserRole.USER)
        self.client = APIClient()
        auth(self.client, self.admin)

    def _give_target_a_totp(self):
        device = TotpDevice(user=self.target)
        device.set_secret(pyotp.random_base32())
        device.confirmed_at = self.target.date_joined
        device.save()

    def test_an_mfa_reset_tells_the_account_not_the_admin(self):
        self._give_target_a_totp()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(sensitive(self.client, f"/api/v1/auth/users/{self.target.pk}/mfa/", method="delete").status_code, 200)
            self.assertEqual(_subjects(), [])
        self.assertEqual(_subjects(), ["Two-factor authentication was reset on your openZEV account"])
        self.assertEqual(mail.outbox[0].to, ["nt_target@example.com"])
        self.assertIn("contact your administrator", mail.outbox[0].body)
        self.assertNotIn("From:", mail.outbox[0].body)

    def test_resetting_an_account_that_had_nothing_to_reset_sends_nothing(self):
        self.assertEqual(sensitive(self.client, f"/api/v1/auth/users/{self.target.pk}/mfa/", method="delete").status_code, 200)
        self.assertEqual(mail.outbox, [])

    def test_an_admin_signing_an_account_out_tells_it(self):
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(f"/api/v1/auth/users/{self.target.pk}/revoke-sessions/").status_code, 200)
            self.assertEqual(mail.outbox, [])
        self.assertEqual(_subjects(), ["You were signed out of openZEV everywhere"])
        self.assertEqual(mail.outbox[0].to, ["nt_target@example.com"])
        self.assertNotIn("From:", mail.outbox[0].body)

    def test_signing_yourself_out_of_other_devices_sends_nothing(self):
        # You did it; you do not need an email about it.
        self.assertEqual(self.client.post("/api/v1/auth/me/sessions/revoke/").status_code, 200)
        self.assertEqual(mail.outbox, [])


class SendingCanNeverBreakTheAction(TestCase):
    def setUp(self):
        self.user = make_user("nt_resilient", UserRole.USER)
        self.client = APIClient()
        auth(self.client, self.user)
        self.body = {"old_password": "pass1234", "new_password": "Uniquely-Long-9164!"}

    def test_a_broker_outage_does_not_fail_the_password_change(self):
        with mock.patch.object(send_security_notification, "delay", side_effect=ConnectionError("broker down")):
            with self.assertLogs("accounts.notifications", level="ERROR"), self.captureOnCommitCallbacks(execute=True):
                response = self.client.post(CHANGE_PASSWORD, self.body, format="json")
        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Uniquely-Long-9164!"))

    def test_a_mail_failure_does_not_fail_the_password_change(self):
        with mock.patch("accounts.notifications.EmailMessage.send", side_effect=OSError("smtp down")), \
                self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(CHANGE_PASSWORD, self.body, format="json")
        self.assertEqual(response.status_code, 200)
