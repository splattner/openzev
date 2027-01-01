"""Real cookie, bearer, API-key and mocked provider flows at the MFA boundary."""

import re
from datetime import timedelta
from io import StringIO
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pyotp
from cryptography.fernet import Fernet
from django.core import mail, signing
from django.core.exceptions import ImproperlyConfigured
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

from audit.models import AuditEvent, AuditEventSource, AuditEventStatus
from config.settings import privileged_mfa_cutover
from exports.models import ExportJob, ExportJobStatus, ExportType
from exports.scope import lock_export_participant
from testing.factories import ParticipantFactory, ZevFactory
from testing.helpers import authenticate, make_user
from testing.passkeys import (
    ORIGIN, REGISTER_BEGIN_URL, REGISTER_COMPLETE_URL, RP_ID, SoftAuthenticator, register_passkey, sign_in_with,
)
from testing.reauth import REAUTH, sensitive
from zev import access
from zev.models import Party, PartyRole, Team, TeamMembership, ZevAccessGrant
from zev.parties import assign_role
from zev.services import ensure_participant_account, issue_invitation

from . import mfa, privileged_mfa
from .api_keys import touch_last_used
from .cookies import ACCESS_COOKIE, ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE, REFRESH_COOKIE
from .jwt_utils import MFA_SETUP_CLAIM, MFA_VERIFIED_CLAIM, make_jwt_for_user
from .models import (
    ApiKey, AppSettings, EmailVerificationToken, FeatureFlag, SocialAccount, TotpDevice, User, UserRole,
)
from .session_revocation import revoke_sessions
from .test_api_keys import create_api_key
from .test_oauth import OAuthTestCase, fake_provider_http

BASE = "/api/v1/auth/"
ME = BASE + "me/"
KEYS = ME + "api-keys/"
TOTP = ME + "mfa/totp/"
USERS = BASE + "users/"
INVOICES = "/api/v1/invoices/invoices/"
PASSWORD = "Stronger-Battery-Deck-481"
TEST_KEY = Fernet.generate_key().decode()


def login(client, user, password="pass1234"):
    return client.post(BASE + "token/", {"username": user.username, "password": password}, format="json")


def finish(client, challenge, code):
    return client.post(BASE + "token/mfa/", {"mfa_token": challenge.data["mfa_token"], "code": code}, format="json")


def enrol(client, password="pass1234"):
    secret = sensitive(client, TOTP, password=password).data["secret"]
    confirmed = client.post(TOTP + "confirm/", {"code": pyotp.TOTP(secret).now()}, format="json")
    return confirmed.data["recovery_codes"]


@override_settings(PRIVILEGED_MFA_ENFORCE_AT=None, MFA_ENCRYPTION_KEYS=[TEST_KEY],
                   WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
class PrivilegedMfaTests(TestCase):
    def setUp(self):
        self.admin = make_user("secure_admin", UserRole.ADMIN)
        self.client = APIClient()

    def sign_in_verified_admin(self):
        self.assertEqual(login(self.client, self.admin).status_code, 200)
        codes = enrol(self.client)
        self.assertEqual(finish(self.client, login(self.client, self.admin), codes[0]).status_code, 200)
        return codes

    def assert_gated(self, response):
        self.assertEqual(response.status_code, 403, response.content)
        self.assertEqual(response.data["code"], "privileged_mfa_required")

    def test_password_bootstrap_and_recovery_require_a_new_session(self):
        login(self.client, self.admin)
        self.assertEqual(self.client.get(ME).data["privileged_mfa"], "enrol")
        self.assertEqual(self.client.head(ME).status_code, 200)
        self.assert_gated(self.client.get(USERS))
        self.assert_gated(self.client.post(KEYS, {"name": "early"}))
        self.assert_gated(self.client.patch(BASE + "app-settings/", {"mfa_required": False}, format="json"))
        self.assert_gated(self.client.post(BASE + "oauth/link/provider/"))
        self.assert_gated(self.client.post(ME + "mfa/recovery-codes/"))
        self.assertEqual(AuditEvent.objects.filter(action_type="auth.mfa.privileged_required").count(), 5)
        self.assertTrue(AuditEvent.objects.get(action_type="auth.login").metadata_json["privileged_setup"])
        codes = enrol(self.client)
        self.assertEqual(self.client.get(ME).data["privileged_mfa"], "sign_in")
        self.assert_gated(self.client.post(ME + "reauth/"))
        self.assert_gated(self.client.post(ME + "passkeys/register/begin/"))
        self.assert_gated(self.client.get(USERS))
        self.assertEqual(self.client.post(BASE + "token/refresh/").status_code, 200)
        self.assert_gated(self.client.get(USERS))
        challenge = login(self.client, self.admin)
        self.assertNotIn(ACCESS_COOKIE, challenge.cookies)
        self.assertEqual(finish(self.client, challenge, codes[0]).status_code, 200)
        self.assertEqual(self.client.get(USERS).status_code, 200)
        self.assertEqual(self.client.post(BASE + "token/refresh/").status_code, 200)
        proof = self.client.post(ME + "sessions/inspect/", {"password": "pass1234"}).data["proof"]
        self.assertEqual(self.client.post(ME + "sessions/revoke/", {"proof": proof}).status_code, 200)
        self.assertEqual(self.client.get(USERS).status_code, 200)
        self.assertEqual(self.client.delete(TOTP).status_code, 409)
        self.assertEqual(finish(self.client, login(self.client, self.admin), codes[0]).status_code, 400)

    def test_setup_deadline_survives_refresh_and_first_password_replacement(self):
        self.admin.must_change_password = True
        self.admin.save(update_fields=["must_change_password"])
        AppSettings.load()
        AppSettings.objects.update(mfa_required=True, mfa_grace_period_days=0)
        login(self.client, self.admin)
        until = AccessToken(self.client.cookies[ACCESS_COOKIE].value)[MFA_SETUP_CLAIM]
        session = self.admin.browser_sessions.get()
        with patch("django.utils.timezone.now", return_value=session.deadline - timedelta(seconds=110)):
            profile = self.client.get(ME).data
            self.assertEqual(profile["privileged_mfa"], "password")
            self.assertEqual(profile["session_context"], str(session.handle))
            self.assertEqual(profile["session_remaining_seconds"], 110)
            self.assertEqual(profile["memberships"], [])
        self.assert_gated(self.client.post(TOTP))
        changed = self.client.post(ME + "change-password/", {
            "old_password": "pass1234", "new_password": PASSWORD,
        }, format="json")
        self.assertEqual(changed.status_code, 200, changed.content)
        self.assertEqual(RefreshToken(self.client.cookies[REFRESH_COOKIE].value)[MFA_SETUP_CLAIM], until)
        self.assertEqual(self.client.post(BASE + "token/refresh/").status_code, 200)
        self.assertEqual(AccessToken(self.client.cookies[ACCESS_COOKIE].value)[MFA_SETUP_CLAIM], until)
        self.assertEqual(sensitive(self.client, TOTP, password=PASSWORD).status_code, 200)
        self.admin.refresh_from_db()
        expired = make_jwt_for_user(self.admin, mfa_setup_until=int(timezone.now().timestamp()))
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + expired["access"])
        # The browser session and its JWTs now expire at the setup deadline.
        self.assertEqual(self.client.post(TOTP).status_code, 401)
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_signup_can_set_a_password_before_community_setup(self):
        user = User.objects.create_user(
            username="new", email="new@example.com", may_create_zev=True, must_change_password=True, is_active=False,
        )
        token = EmailVerificationToken.objects.create(user=user, token="signup")
        self.client.post(BASE + "verify-email/", {"token": token.token}, format="json")
        self.assert_gated(self.client.post(TOTP))
        self.assertEqual(self.client.post(ME + "set-initial-password/", {"new_password": PASSWORD},
                                          format="json").status_code, 200)
        self.assert_gated(self.client.get(INVOICES))
        self.assertEqual(sensitive(self.client, TOTP, password=PASSWORD).status_code, 200)

    def test_privileged_invitations_set_password_then_enrol_before_community_access(self):
        zev = ZevFactory()
        team = Team.objects.create(name="Managers")
        ZevAccessGrant.objects.create(team=team, zev=zev, role="manager")
        for kind in ("direct", "team", "participant"):
            with self.subTest(kind=kind):
                email = f"{kind}@example.com"
                if kind == "participant":
                    user = ensure_participant_account(ParticipantFactory(zev=zev, user=None, email=email))
                    user.is_active = False
                    user.save(update_fields=["is_active"])
                else:
                    user = User.objects.create_user(username=kind, email=email, is_active=False)
                token = issue_invitation(user)
                if kind == "team":
                    TeamMembership.objects.create(user=user, team=team)
                else:
                    ZevAccessGrant.objects.create(user=user, zev=zev, role="viewer")
                client = APIClient()
                self.assertEqual(client.post(BASE + "verify-email/", {"token": token.token}, format="json").status_code, 200)
                profile = client.get(ME).data
                self.assertTrue(profile["must_change_password"])
                self.assertEqual(profile["privileged_mfa"], "password")
                self.assert_gated(client.post(TOTP))
                changed = client.post(ME + "set-initial-password/", {"new_password": PASSWORD}, format="json")
                self.assertEqual(changed.status_code, 200, changed.content)
                codes = enrol(client, PASSWORD)
                self.assert_gated(client.get(INVOICES))
                self.assertEqual(finish(client, login(client, user, PASSWORD), codes[0]).status_code, 200)
                self.assertTrue(client.get(ME).data["memberships"])

    def test_expired_signup_and_invitation_can_recover_first_password_without_privileged_access(self):
        for signup in (True, False):
            with self.subTest(signup=signup):
                user = User.objects.create_user(
                    username=f"expired{signup}", email=f"expired{signup}@example.com", is_active=False,
                    may_create_zev=signup, must_change_password=signup,
                )
                if signup:
                    token = EmailVerificationToken.objects.create(user=user, token="expired-setup")
                else:
                    token = issue_invitation(user)
                    ZevAccessGrant.objects.create(user=user, zev=ZevFactory(), role="manager")
                client = APIClient()
                with patch("accounts.privileged_mfa.SETUP_WINDOW", timedelta(0)):
                    self.assertEqual(client.post(BASE + "verify-email/", {"token": token.token}, format="json").status_code, 200)
                self.assertEqual(client.get(ME).status_code, 401)
                denied = client.post(ME + "set-initial-password/", {"new_password": PASSWORD}, format="json")
                self.assertEqual(denied.status_code, 401)
                before = len(mail.outbox)
                self.assertEqual(client.post(BASE + "password-reset/", {"email": user.email}).status_code, 202)
                reset = re.search(r"/reset-password#token=(\S+)", mail.outbox[before].body).group(1)
                result = client.post(BASE + "password-reset/confirm/", {
                    "token": reset, "new_password": PASSWORD,
                }, format="json")
                self.assertEqual(result.status_code, 200)
                self.assertEqual(client.get(ME).status_code, 401)
                login(client, user, PASSWORD)
                self.assertEqual(client.get(ME).data["privileged_mfa"], "enrol")
                self.assert_gated(client.get(INVOICES))

    def test_a_passwordless_account_must_keep_a_way_to_start_sign_in(self):
        user = make_user("passwordless")
        login(self.client, user)
        key = SoftAuthenticator()
        self.assertEqual(register_passkey(self.client, key).status_code, 201)
        user.set_unusable_password()
        user.save(update_fields=["password"])
        self.assertEqual(sign_in_with(self.client, key).status_code, 200)
        url = ME + f"passkeys/{user.webauthn_credentials.get().pk}/"
        for participant in (False, True):
            with self.subTest(participant=participant):
                if participant:
                    ParticipantFactory(user=user, valid_to=None)
                denied = self.client.delete(url)
                self.assertEqual(denied.status_code, 409)
                self.assertEqual(denied.data["code"], "last_login_method")
                self.assertTrue(user.webauthn_credentials.exists())

    def test_removing_an_optional_final_factor_ends_sessions_and_revokes_verified_keys(self):
        for last in ("totp", "passkey"):
            with self.subTest(last=last):
                user = make_user(f"ordinary_{last}")
                client = APIClient()
                login(client, user)
                codes = enrol(client)
                self.assertEqual(finish(client, login(client, user), codes[0]).status_code, 200)
                self.assertEqual(register_passkey(client, SoftAuthenticator(), code=codes[1]).status_code, 201)
                sensitive(client, KEYS, {"name": "issued"})
                key = user.api_keys.get()
                self.assertTrue(key.issued_with_mfa)
                passkey = ME + f"passkeys/{user.webauthn_credentials.get().pk}/"
                first_url, last_url = (TOTP, passkey) if last == "passkey" else (passkey, TOTP)
                first = sensitive(client, first_url, method="delete")
                self.assertEqual(first.status_code, 204)
                self.assertNotIn("X-OpenZEV-Session-Ended", first)
                self.assertEqual(client.get(ME).status_code, 200)
                key.refresh_from_db()
                self.assertTrue(key.is_active)
                credentials = {"code": codes[2]} if last == "totp" else {}
                final = sensitive(client, last_url, method="delete", **credentials)
                self.assertEqual(final.status_code, 204)
                self.assertEqual(final["X-OpenZEV-Session-Ended"], "true")
                self.assertEqual(final.cookies[ACCESS_COOKIE].value, "")
                self.assertEqual(final.cookies[REFRESH_COOKIE].value, "")
                self.assertEqual(client.get(ME).status_code, 401)
                key.refresh_from_db()
                self.assertFalse(key.is_active)

    @override_settings(MFA_ENCRYPTION_KEYS=[])
    def test_verified_passkey_works_without_a_totp_key(self):
        login(self.client, self.admin)
        self.assertEqual(sensitive(self.client, TOTP).data["code"], "totp_not_configured")
        key = SoftAuthenticator()
        self.assertEqual(register_passkey(self.client, key).status_code, 201)
        self.assert_gated(self.client.get(USERS))
        self.assertEqual(sign_in_with(self.client, key).status_code, 200)
        self.assertIs(AccessToken(self.client.cookies[ACCESS_COOKIE].value)[MFA_VERIFIED_CLAIM], True)
        self.assertEqual(self.client.get(USERS).status_code, 200)
        self.assertEqual(self.client.delete(ME + f"passkeys/{self.admin.webauthn_credentials.get().pk}/").status_code, 409)

    def test_revocation_during_last_use_stops_rest_and_mcp_keys(self):
        FeatureFlag.objects.update_or_create(name=FeatureFlag.MCP_SERVER_ENABLED, defaults={"enabled": True})
        codes = self.sign_in_verified_admin()

        def revoke_then_touch(key):
            counts = privileged_mfa.revoke_verified_keys(self.admin)
            self.assertEqual(counts["verified_keys_revoked"], 1)
            return touch_last_used(key)

        for scheme, code in zip(("Api-Key", "Bearer"), codes[1:3], strict=True):
            with self.subTest(scheme=scheme):
                raw = sensitive(self.client, KEYS, {"name": scheme}, code=code).data["key"]
                script = APIClient()
                script.credentials(HTTP_AUTHORIZATION=f"{scheme} {raw}")
                with patch("accounts.authentication.touch_last_used", side_effect=revoke_then_touch) as touch:
                    response = script.get(ME) if scheme == "Api-Key" else script.post("/api/v1/mcp/", {}, format="json")
                    touch.assert_called_once()
                    self.assertEqual(response.status_code, 401)

    def test_session_and_key_do_not_inherit_an_activated_grant(self):
        FeatureFlag.objects.update_or_create(name=FeatureFlag.MCP_SERVER_ENABLED, defaults={"enabled": True})
        user = make_user("future")
        zev = ZevFactory()
        tomorrow = timezone.localdate() + timedelta(days=1)
        ZevAccessGrant.objects.create(user=user, zev=zev, role="viewer", valid_from=tomorrow, valid_to=tomorrow)
        login(self.client, user)
        actor = self.client.get(ME).wsgi_request.user
        key = sensitive(self.client, KEYS, {"name": "early"}).data["key"]
        script = APIClient()
        script.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
        self.assertEqual(script.get(ME).status_code, 200)
        with patch("zev.access._today", return_value=tomorrow):
            with self.assertRaises(PermissionDenied):
                access.refresh_write_access(actor, zev)
            self.assert_gated(self.client.get(INVOICES))
            self.assert_gated(self.client.post(TOTP))
            self.assertEqual(self.client.get(ME).data["memberships"], [])
            self.assertEqual(script.get(ME).status_code, 401)
            script.credentials(HTTP_AUTHORIZATION=f"Bearer {key}")
            self.assertEqual(script.post("/api/v1/mcp/", {}, format="json").status_code, 401)
            login(self.client, user)
            self.assertEqual(self.client.get(ME).data["privileged_mfa"], "enrol")
        with patch("zev.access._today", return_value=tomorrow + timedelta(days=1)):
            self.assertEqual(self.client.get(ME).data["privileged_mfa"], "sign_in")
            login(self.client, user)
            self.assertNotIn("privileged_mfa", self.client.get(ME).data)

    def test_live_grant_and_party_paths_and_participant_boundaries(self):
        zev = ZevFactory()
        member = make_user("member")
        team = Team.objects.create(name="Staff")
        TeamMembership.objects.create(team=team, user=member)
        manager = make_user("manager")
        ZevAccessGrant.objects.create(user=manager, zev=zev, role="manager")
        team_admin = make_user("team_admin")
        TeamMembership.objects.create(team=team, user=team_admin, role="admin")
        self.assertFalse(privileged_mfa.privileged(member))
        self.assertTrue(privileged_mfa.privileged(team_admin))
        ZevAccessGrant.objects.create(team=team, zev=zev, role="viewer")
        issuer = make_user("issuer")
        representative = make_user("representative")
        assign_role(zev, Party.objects.create(zev=zev, user=issuer, last_name="Issuer"),
                    PartyRole.ISSUER, timezone.localdate())
        participant = ParticipantFactory(zev=zev, user=representative, email=representative.email)
        assign_role(zev, participant.party, PartyRole.REPRESENTATIVE, timezone.localdate())
        for user in (manager, member, team_admin, issuer, representative):
            with self.subTest(user=user.username):
                user.refresh_from_db()
                authenticate(self.client, user)
                self.assert_gated(self.client.get(INVOICES))
                self.assert_gated(self.client.patch(f"/api/v1/zev/zevs/{zev.pk}/", {}, format="json"))
                self.assertEqual(self.client.get(ME).data["memberships"], [])

        participant_only = make_user("participant")
        ParticipantFactory(zev=zev, user=participant_only, email=participant_only.email)
        token = make_jwt_for_user(participant_only, participant_link=True, mfa_verified=True)
        self.assertNotIn(MFA_VERIFIED_CLAIM, AccessToken(token["access"]))
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token["access"])
        self.assertNotIn("privileged_mfa", self.client.get(ME).data)
        self.assertEqual(self.client.get(USERS).status_code, 403)
        ZevAccessGrant.objects.create(user=participant_only, zev=zev, role="viewer")
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_cutover_during_a_locked_team_write_returns_the_same_coded_denial(self):
        team = Team.objects.create(name="Before")
        reload_actor = access.refresh_write_access

        def after_cutover(actor, zev=None):
            with self.settings(PRIVILEGED_MFA_ENFORCE_AT=None):
                reload_actor(actor, zev)

        with self.settings(PRIVILEGED_MFA_ENFORCE_AT=timezone.now() + timedelta(hours=1)):
            login(self.client, self.admin)
            with patch("zev.access.refresh_write_access", side_effect=after_cutover):
                response = self.client.patch(f"/api/v1/zev/teams/{team.pk}/", {"name": "After"}, format="json")
        self.assert_gated(response)
        team.refresh_from_db()
        self.assertEqual(team.name, "Before")
        event = AuditEvent.objects.get(action_type="auth.mfa.privileged_required")
        self.assertEqual(event.status, AuditEventStatus.DENIED)
        self.assertEqual(event.metadata_json["url_name"], "team-detail")

    def export_job(self):
        participant = ParticipantFactory()
        return ExportJob.objects.create(
            requester=self.admin, zev=participant.zev, participant=participant,
            params={"participant_id": str(participant.pk)}, export_type=ExportType.PARTICIPANT_DATA,
            status=ExportJobStatus.COMPLETED, result_file="exports/example.zip",
            file_expires_at=timezone.now() + timedelta(days=1),
        )

    def test_unverified_key_crossing_cutover_during_download_returns_401(self):
        job = self.export_job()
        _, raw = create_api_key(self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Api-Key {raw}")
        reload_actor = access.refresh_write_access

        def after_cutover(actor, zev=None):
            with self.settings(PRIVILEGED_MFA_ENFORCE_AT=None):
                reload_actor(actor, zev)

        with (
            self.settings(PRIVILEGED_MFA_ENFORCE_AT=timezone.now() + timedelta(hours=1)),
            patch("zev.access.refresh_write_access", side_effect=after_cutover) as refresh,
            patch("django.db.models.fields.files.FieldFile.open") as opened,
        ):
            response = self.client.get(f"/api/v1/exports/jobs/{job.pk}/download/")
            refresh.assert_called_once()
            self.assertEqual(response.status_code, 401)
            self.assertFalse(AuditEvent.objects.filter(action_type="auth.mfa.privileged_required").exists())
            opened.assert_not_called()

    def test_reset_during_export_lock_wait_blocks_both_credentials_even_before_cutover(self):
        codes = self.sign_in_verified_admin()
        raw = sensitive(self.client, KEYS, {"name": "verified"}, code=codes[1]).data["key"]
        script = APIClient()
        script.credentials(HTTP_AUTHORIZATION=f"Api-Key {raw}")
        job = self.export_job()

        def reset_during_wait(zev_id, participant_id):
            # The rejected download rolls back this simulated reset, so each
            # subtest starts with the same valid credentials.
            user = User.objects.locked().get(pk=self.admin.pk)
            privileged_mfa.reset_factors(user)
            revoke_sessions(user)
            return lock_export_participant(zev_id, participant_id)

        for at in (None, timezone.now() + timedelta(hours=1)):
            for credential, client in (("session", self.client), ("key", script)):
                with (
                    self.subTest(at=at, credential=credential),
                    self.settings(PRIVILEGED_MFA_ENFORCE_AT=at),
                    patch("exports.views.lock_export_participant", side_effect=reset_during_wait) as lock,
                    patch("django.db.models.fields.files.FieldFile.open") as opened,
                ):
                    response = client.get(f"/api/v1/exports/jobs/{job.pk}/download/")
                    lock.assert_called_once()
                    self.assertEqual(response.status_code, 401)
                    self.assertFalse(AuditEvent.objects.filter(action_type="auth.mfa.privileged_required").exists())
                    opened.assert_not_called()
                    self.assertFalse(AuditEvent.objects.filter(action_type="participant_data_export.downloaded").exists())

    def test_unavailable_audit_sink_preserves_the_coded_denial(self):
        login(self.client, self.admin)
        with patch("audit.services.record_audit_event", side_effect=RuntimeError) as record:
            self.assert_gated(self.client.get(USERS))
            record.assert_called_once()

    def test_factor_write_refused_under_the_lock_keeps_one_audit_event(self):
        from .session_revocation import lock_current_session

        def after_cutover(request):
            with self.settings(PRIVILEGED_MFA_ENFORCE_AT=None):
                return lock_current_session(request)

        with self.settings(PRIVILEGED_MFA_ENFORCE_AT=timezone.now() + timedelta(hours=1)):
            login(self.client, self.admin)
            with patch("accounts.views.lock_current_session", side_effect=after_cutover):
                self.assert_gated(self.client.post(TOTP))
        self.assertFalse(TotpDevice.objects.exists())
        event = AuditEvent.objects.get(action_type="auth.mfa.privileged_required")
        self.assertEqual(event.status, AuditEventStatus.DENIED)
        self.assertEqual(event.metadata_json["url_name"], "mfa-totp-device")

    def test_deferred_enforcement_still_challenges_after_optional_enrolment(self):
        cutover = timezone.now() + timedelta(hours=1)
        with self.settings(PRIVILEGED_MFA_ENFORCE_AT=cutover):
            login(self.client, self.admin)
            self.assertEqual(self.client.get(USERS).status_code, 200)
            status = self.client.get(ME + "mfa/").data
            self.assertTrue(status["required"])
            self.assertEqual(status["grace_until"], cutover.isoformat())
            codes = enrol(self.client)
            client = APIClient()
            challenge = login(client, self.admin)
            self.assertNotIn(ACCESS_COOKIE, challenge.cookies)
            self.assertEqual(finish(client, challenge, codes[0]).status_code, 200)
            self.assertEqual(client.get(USERS).status_code, 200)

    def test_cutover_restricts_legacy_sessions_and_keys_without_restarting(self):
        legacy, raw = create_api_key(self.admin)
        script = APIClient()
        script.credentials(HTTP_AUTHORIZATION=f"Api-Key {raw}")
        with self.settings(PRIVILEGED_MFA_ENFORCE_AT=timezone.now() + timedelta(hours=1)):
            login(self.client, self.admin)
            self.assertEqual(self.client.get(USERS).status_code, 200)
            self.assertEqual(script.get(USERS).status_code, 200)
        self.assert_gated(self.client.get(USERS))
        self.assert_gated(self.client.post(TOTP))
        self.assertEqual(script.get(USERS).status_code, 401)
        self.assertFalse(legacy.issued_with_mfa)
        self.assertIsNone(privileged_mfa_cutover(""))
        with self.assertRaises(ImproperlyConfigured):
            privileged_mfa_cutover("2030-01-01")

    def test_emergency_reset_is_audited_and_retires_assurance(self):
        codes = self.sign_in_verified_admin()
        raw = sensitive(self.client, KEYS, {"name": "verified"}, code=codes[1]).data["key"]
        script = APIClient()
        script.credentials(HTTP_AUTHORIZATION=f"Api-Key {raw}")
        self.assertEqual(script.get(USERS).status_code, 200)
        with patch("accounts.management.commands.recover_password.getpass", return_value=PASSWORD):
            call_command("recover_password", self.admin.username, "--reset-mfa", stdout=StringIO())
            with self.assertRaises(CommandError):
                call_command("recover_password", make_user("ordinary").username, "--reset-mfa", stdout=StringIO())
        self.assertEqual(self.client.get(USERS).status_code, 401)
        self.assertEqual(script.get(USERS).status_code, 401)
        self.assertIsNotNone(ApiKey.objects.get().revoked_at)
        event = AuditEvent.objects.get(action_type="auth.mfa.reset")
        self.assertEqual(event.source, AuditEventSource.MANAGEMENT_COMMAND)
        self.assertEqual(event.metadata_json["verified_keys_revoked"], 1)
        login(self.client, self.admin, PASSWORD)
        self.assertEqual(self.client.get(ME).data["privileged_mfa"], "enrol")

    def test_changed_password_state_invalidates_challenge_before_spending_recovery(self):
        login(self.client, self.admin)
        codes = enrol(self.client)
        old = signing.TimestampSigner(salt=mfa.MFA_CHALLENGE_SALT).sign_object({
            "user": self.admin.pk, "sv": self.admin.session_version,
        })
        self.assertEqual(self.client.post(BASE + "token/mfa/", {
            "mfa_token": old, "code": codes[0],
        }, format="json").status_code, 400)
        challenge = login(self.client, self.admin)
        User.objects.filter(pk=self.admin.pk).update(must_change_password=True)
        self.assertEqual(finish(self.client, challenge, codes[0]).status_code, 400)
        self.assertEqual(finish(self.client, login(self.client, self.admin), codes[0]).status_code, 200)
        self.assertEqual(self.client.get(ME).data["privileged_mfa"], "password")
        self.assert_gated(self.client.get(USERS))
        self.assert_gated(self.client.post(TOTP))
        changed = self.client.post(ME + "change-password/", {
            "old_password": "pass1234", "new_password": PASSWORD,
        }, format="json")
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.client.get(USERS).status_code, 200)

    def test_impersonation_requires_live_admin_proof(self):
        target = make_user("target")
        ZevAccessGrant.objects.create(user=target, zev=ZevFactory(), role="viewer")
        url = USERS + f"{target.pk}/impersonate/"
        login(self.client, self.admin)
        self.assert_gated(self.client.post(url))
        codes = enrol(self.client)
        finish(self.client, login(self.client, self.admin), codes[0])
        self.assertEqual(self.client.post(url).status_code, 200)
        self.assertEqual(self.client.get(ME).data["impersonated_by"]["id"], self.admin.pk)
        self.assertEqual(self.client.post(BASE + "token/refresh/").status_code, 200)
        stop = USERS + "stop-impersonation/"
        self.assertEqual(self.client.post(stop).status_code, 200)
        self.assertEqual(self.client.get(USERS).status_code, 200)
        self.assertEqual(self.client.post(url).status_code, 200)
        revoke_sessions(self.admin)
        self.assertEqual(self.client.get(ME).status_code, 401)
        response = self.client.post(stop)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "impersonation_session_expired")
        for name in (ACCESS_COOKIE, REFRESH_COOKIE, ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE):
            self.assertEqual(response.cookies[name]["max-age"], 0)
        self.assertEqual(AuditEvent.objects.filter(action_type="impersonation.end").count(), 2)

    def test_expired_access_then_rejected_impersonation_refresh_clears_the_browser(self):
        target = make_user("target")
        self.sign_in_verified_admin()
        self.assertEqual(self.client.post(USERS + f"{target.pk}/impersonate/").status_code, 200)
        revoke_sessions(self.admin)
        del self.client.cookies[ACCESS_COOKIE]
        stop = USERS + "stop-impersonation/"
        self.assertEqual(self.client.post(stop).status_code, 401)
        response = self.client.post(BASE + "token/refresh/")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["code"], "impersonation_session_expired")
        for name in (ACCESS_COOKIE, REFRESH_COOKIE, ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE):
            self.assertEqual(response.cookies[name]["max-age"], 0)
        self.assertEqual(self.client.post(stop).status_code, 401)
        self.assertEqual(self.client.get(ME).status_code, 401)
        event = AuditEvent.objects.get(action_type="impersonation.end")
        self.assertEqual(event.target_id, str(target.pk))
        self.assertEqual(event.metadata_json["impersonated_by"], self.admin.pk)
        self.assertEqual(event.metadata_json["reason"], "refresh_rejected")

    def test_pending_administrator_cannot_start_impersonation_during_preparation(self):
        target = make_user("target")
        User.objects.filter(pk=self.admin.pk).update(must_change_password=True)
        with self.settings(PRIVILEGED_MFA_ENFORCE_AT=timezone.now() + timedelta(hours=1)):
            login(self.client, self.admin)
            response = self.client.post(USERS + f"{target.pk}/impersonate/")
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.data["code"], "initial_password_required")
            for name in (ACCESS_COOKIE, REFRESH_COOKIE, ADMIN_ACCESS_COOKIE, ADMIN_REFRESH_COOKIE):
                self.assertNotIn(name, response.cookies)
            self.assertEqual(self.client.get(ME).data["id"], self.admin.pk)
        event = AuditEvent.objects.get(action_type="auth.initial_password_required")
        self.assertEqual(event.status, AuditEventStatus.DENIED)

    def test_locked_team_write_rechecks_impersonator(self):
        target = make_user("team_lead")
        team = Team.objects.create(name="Team")
        TeamMembership.objects.create(team=team, user=target, role="admin")
        member = make_user("candidate")
        self.sign_in_verified_admin()
        self.assertEqual(self.client.post(USERS + f"{target.pk}/impersonate/").status_code, 200)
        url = f"/api/v1/zev/teams/{team.pk}/members/"
        with patch("zev.views_teams._deliver", return_value=True):
            response = self.client.post(url, {"email": member.email}, format="json")
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(team.memberships.filter(user=member).exists())
        reload_actor = access.refresh_write_access

        def after_revocation(actor):
            revoke_sessions(self.admin)
            reload_actor(actor)

        for at in (None, timezone.now() + timedelta(hours=1)):
            with (
                self.subTest(at=at),
                self.settings(PRIVILEGED_MFA_ENFORCE_AT=at),
                patch("zev.access.refresh_write_access", side_effect=after_revocation),
            ):
                response = self.client.post(url, {"email": "another@example.com"}, format="json")
                self.assertEqual(response.status_code, 401)
                self.assertFalse(User.objects.filter(email="another@example.com").exists())

    def test_restricted_cookie_preserves_public_registration_and_email_confirmation(self):
        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.ZEV_SELF_REGISTRATION_ENABLED, defaults={"enabled": True, "follows_default": False},
        )
        login(self.client, self.admin)
        for endpoint in ("register/", "confirm-email-change/"):
            self.assertEqual(self.client.post(BASE + endpoint, {}, format="json").status_code, 400)
        self.assert_gated(self.client.get(USERS))

    def test_administrator_cannot_reset_own_factors(self):
        self.sign_in_verified_admin()
        self.assertEqual(self.client.delete(USERS + f"{self.admin.pk}/mfa/").status_code, 400)
        self.assertTrue(mfa.has_any_factor(self.admin))
        self.assertEqual(self.client.get(USERS).status_code, 200)

    def test_admin_writes_recheck_after_target_lock_and_audit_cutover_once(self):
        target = make_user("other")
        url = USERS + f"{target.pk}/"
        reload_actor = access.refresh_write_access

        def after_cutover(actor, zev=None):
            with self.settings(PRIVILEGED_MFA_ENFORCE_AT=None):
                reload_actor(actor, zev)

        with self.settings(PRIVILEGED_MFA_ENFORCE_AT=timezone.now() + timedelta(hours=1)):
            login(self.client, self.admin)
            with patch("zev.access.refresh_write_access", side_effect=after_cutover):
                self.assert_gated(self.client.patch(url, {"is_active": False}, format="json"))
                self.assert_gated(self.client.delete(url + "mfa/"))
                self.assert_gated(self.client.delete(url))
        target.refresh_from_db()
        self.assertTrue(target.is_active)
        self.assertEqual(target.session_version, 0)
        self.assertEqual(AuditEvent.objects.filter(action_type="auth.mfa.privileged_required").count(), 3)
        self.assertFalse(AuditEvent.objects.filter(action_type__in=["user.delete", "auth.mfa.reset"]).exists())

    def test_preflight_counts_unreadable_devices_and_keys_without_identifiers(self):
        login(self.client, self.admin)
        enrol(self.client)
        create_api_key(self.admin)
        result = StringIO()
        with self.settings(MFA_ENCRYPTION_KEYS=[]):
            call_command("privileged_mfa_status", stdout=result)
        self.assertNotIn(self.admin.username, result.getvalue())
        self.assertIn("Unreadable TOTP devices: 1. Active API keys requiring rotation: 1.", result.getvalue())


@override_settings(PRIVILEGED_MFA_ENFORCE_AT=None, WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
class PasskeyResetRaceTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_rename_waiting_for_an_operator_reset_cannot_restore_a_credential(self):
        from concurrent.futures import ThreadPoolExecutor
        from django.db import transaction

        from testing.postgres import blocked_call

        admin = make_user("reset_admin", UserRole.ADMIN)
        client = APIClient()
        login(client, admin)
        key = SoftAuthenticator()
        self.assertEqual(register_passkey(client, key).status_code, 201)
        self.assertEqual(sign_in_with(client, key).status_code, 200)
        url = ME + f"passkeys/{admin.webauthn_credentials.get().pk}/"

        def rename():
            return client.patch(url, {"name": "Changed"}, format="json")

        with ThreadPoolExecutor(1) as pool:
            with transaction.atomic():
                User.objects.locked().get(pk=admin.pk)
                future = blocked_call(pool, rename, User._meta.db_table)
                with patch("accounts.management.commands.recover_password.getpass", return_value=PASSWORD):
                    call_command("recover_password", admin.username, "--reset-mfa", stdout=StringIO())
            self.assertEqual(future.result(timeout=10).status_code, 401)
        self.assertFalse(admin.webauthn_credentials.exists())


@override_settings(PRIVILEGED_MFA_ENFORCE_AT=None, MFA_ENCRYPTION_KEYS=[TEST_KEY])
class PrivilegedOAuthTests(OAuthTestCase):
    def setUp(self):
        super().setUp()
        self.user = make_user("provider_admin", UserRole.ADMIN)
        SocialAccount.objects.create(provider=self.provider, uid="subject", user=self.user)

    def exchange(self, **claims):
        self.start_state()
        with fake_provider_http({"access_token": "at"}, {"sub": "subject", **claims}):
            result = self.callback(code="c", state="state-token")
        if "oauth_error" in result.url:
            return result
        code = parse_qs(urlsplit(result.url).query)["code"][0]
        return self.client.post(BASE + "oauth/token-exchange/", {"code": code}, format="json")

    @override_settings(WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
    def test_oauth_only_admin_confirms_mailbox_for_first_passkey_then_signs_in(self):
        self.user.set_unusable_password()
        self.user.save(update_fields=["password"])
        self.assertEqual(self.exchange(email=self.user.email, email_verified=True).status_code, 200)
        self.assertEqual(self.client.get(ME).data["privileged_mfa"], "enrol")
        required = self.client.post(REGISTER_BEGIN_URL)
        self.assertEqual(required.data["code"], "reauth_required")
        self.assertEqual(required.data["params"]["methods"], ["email"])
        challenge = required.data["params"]["challenge"]
        self.assertEqual(self.client.post(REAUTH, {"challenge": challenge, "method": "send_email"}).status_code, 202)
        self.assertEqual(mail.outbox[-1].to, [self.user.email])
        code = mail.outbox[-1].body.splitlines()[0].split(": ")[-1]
        proof = self.client.post(REAUTH, {"challenge": challenge, "method": "email", "email_code": code}).data["proof"]
        options = self.client.post(REGISTER_BEGIN_URL, HTTP_X_REAUTH_TOKEN=proof).data
        key = SoftAuthenticator()
        result = self.client.post(REGISTER_COMPLETE_URL, {"credential": key.register(options)}, format="json")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(self.client.get(USERS).data["code"], "privileged_mfa_required")
        self.assertEqual(sign_in_with(self.client, key).status_code, 200)
        self.assertEqual(self.client.get(USERS).status_code, 200)

    def test_missing_or_weak_provider_assurance_requires_local_mfa(self):
        self.assertEqual(self.exchange().status_code, 200)
        self.assertEqual(self.client.get(ME).data["privileged_mfa"], "enrol")
        codes = enrol(self.client)
        for claim in (["pwd"], ["otp"], ["mfa"], "pwd otp", None):
            challenge = self.exchange(amr=claim)
            self.assertTrue(challenge.data["mfa_required"])
            self.assertNotIn(ACCESS_COOKIE, challenge.cookies)
        self.assertEqual(finish(self.client, challenge, codes[0]).status_code, 200)
        self.assertEqual(self.client.get(USERS).status_code, 200)

    def test_provider_challenge_binds_password_state_before_spending_recovery(self):
        self.exchange()
        codes = enrol(self.client)
        challenge = self.exchange(amr=["mfa"])
        User.objects.filter(pk=self.user.pk).update(must_change_password=True)
        self.assertEqual(finish(self.client, challenge, codes[0]).status_code, 400)
        self.assertEqual(finish(self.client, self.exchange(amr=["mfa"]), codes[0]).status_code, 200)
        self.assertEqual(self.client.get(ME).data["privileged_mfa"], "password")

    def test_link_callback_rechecks_assurance_after_cutover(self):
        with override_settings(PRIVILEGED_MFA_ENFORCE_AT=timezone.now() + timedelta(hours=1)):
            self.start_state(user=self.user)
        with fake_provider_http({"access_token": "at"}, {"sub": "another"}):
            result = self.callback(code="c", state="state-token")
        self.assertIn("oauth_error=privileged_mfa_required", result.url)
        self.assertFalse(SocialAccount.objects.filter(uid="another").exists())

    def test_provider_requirement_is_additive_to_local_totp(self):
        self.provider.require_mfa_claim = True
        self.provider.save(update_fields=["require_mfa_claim"])
        self.assertIn("mfa_claim_missing", self.exchange(amr=["pwd"]).url)
        device = TotpDevice(user=self.user, confirmed_at=timezone.now())
        device.set_secret(pyotp.random_base32())
        device.save()
        challenge = self.exchange(amr=["mfa"])
        self.assertTrue(challenge.data["mfa_required"])
        self.assertEqual(finish(self.client, challenge, pyotp.TOTP(device.secret).now()).status_code, 200)
        self.assertEqual(self.client.get(USERS).status_code, 200)
