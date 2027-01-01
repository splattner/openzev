"""First sign-in is a limited session until password ownership is established."""
from datetime import timedelta
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.hashers import make_password
from django.core.exceptions import ValidationError
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from analytics.testing import enable_tokens
from audit.models import AuditEvent
from testing.helpers import authenticate, bind_oauth_exchange, create_managed_zev, make_user
from testing.migrations import MigrationTestCase
from testing.reauth import sensitive
from testing.passkeys import ORIGIN, RP_ID, SoftAuthenticator, register_passkey, sign_in_with
from zev.models import Zev
from zev.services import has_independent_login_credentials

from . import email_change, magic_links, mfa, password_reset
from .jwt_utils import IMPERSONATOR_CLAIM, SESSION_CLAIM, make_jwt_for_user
from .models import AppSettings, EmailVerificationToken, OAuthExchangeCode, User, UserRole
from .passwords import recover_password
from .session_revocation import revoke_sessions
from .test_api_keys import create_api_key

AUTH = "/api/v1/auth/"
ME = AUTH + "me/"
SET = ME + "set-initial-password/"
CHANGE = ME + "change-password/"
REFRESH = AUTH + "token/refresh/"
CONFIRM = AUTH + "password-reset/confirm/"
ZEVS = "/api/v1/zev/zevs/"
TEMPORARY = "First-credential-3591!"
CHOSEN = "Replacement-password-7825!"


class InitialPasswordTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="pending", email="pending@example.com", password=TEMPORARY,
            role=UserRole.ADMIN, must_change_password=True, is_staff=True,
        )
        self.client = APIClient()

    def login(self):
        return self.client.post(AUTH + "token/", {"email": self.user.email, "password": TEMPORARY}, format="json")

    def test_password_spaces_survive_setup_login_change_and_recovery(self):
        password = f" {CHOSEN} "
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.post(SET, {"new_password": password}).status_code, 200)
        self.assertEqual(self.client.post(AUTH + "logout/").status_code, 200)

        def login_with(value):
            return self.client.post(AUTH + "token/", {"email": self.user.email, "password": value}, format="json")

        self.assertEqual(login_with(CHOSEN).status_code, 401)
        self.assertEqual(login_with(password).status_code, 200)
        changed = password + "again "
        self.assertEqual(self.client.post(CHANGE, {"old_password": password, "new_password": changed}).status_code, 200)
        self.assertEqual(self.client.post(AUTH + "logout/").status_code, 200)
        self.assertEqual(login_with(changed).status_code, 200)
        self.user.refresh_from_db()
        self.assertEqual(self.client.post(CONFIRM, {
            "token": password_reset.issue_token(self.user), "new_password": password,
        }).status_code, 200)
        self.assertEqual(login_with(password).status_code, 200)

    def test_weak_legacy_password_reports_reuse_before_other_policy_errors(self):
        User.objects.filter(pk=self.user.pk).update(initial_password_hash=make_password("1234"))
        self.assertEqual(self.login().status_code, 200)
        response = self.client.post(CHANGE, {"old_password": TEMPORARY, "new_password": "1234"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "initial_password_reused")
        self.assertIn("new_password", self.client.post(CHANGE, {
            "old_password": TEMPORARY, "new_password": "5678",
        }).data)

    @override_settings(CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                                          "LOCATION": "pending-admin-refusals"}})
    def test_pending_admin_cookie_and_bearer_have_no_business_or_credential_access(self):
        enable_tokens()
        self.assertEqual(self.login().status_code, 200)
        bearer = APIClient()
        bearer.credentials(HTTP_AUTHORIZATION="Bearer " + self.client.cookies["openzev_access"].value)
        for client in (self.client, bearer):
            me = client.get(ME)
            self.assertEqual(me.status_code, 200)
            self.assertTrue(me.data["must_change_password"])
            self.assertFalse(me.data["can_change_email"])
            self.assertEqual(me.data["memberships"], [])
            self.assertNotIn("initial_password_hash", me.data)
            self.assertEqual(client.get(ME + "mfa/").status_code, 200)
            for method, path in (
                ("get", ZEVS), ("head", ZEVS), ("post", ZEVS), ("post", ZEVS + "self-setup/"),
                ("get", AUTH + "users/"), ("get", AUTH + "app-settings/"), ("patch", ME),
                ("post", ME + "api-keys/"), ("post", ME + "email-change/"),
                ("post", ME + "passkeys/register/begin/"), ("post", ME + "passkeys/register/complete/"),
                ("post", ME + "mfa/totp/"), ("post", ME + "mfa/recovery-codes/"),
                ("post", AUTH + "oauth/link/example/"), ("post", AUTH + "users/1/impersonate/"),
                ("post", "/api/v1/analytics/tokens/"),
            ):
                with self.subTest(method=method, path=path):
                    response = getattr(client, method)(path)
                    self.assertEqual(response.status_code, 403)
                    self.assertEqual(response.data["code"], "initial_password_required")
        self.assertFalse(self.user.api_keys.exists())
        denied = AuditEvent.objects.filter(action_type="auth.initial_password_required", status="denied")
        self.assertCountEqual([event.metadata_json["method"] for event in denied], ["GET", "POST"])
        self.assertEqual(self.client.post(AUTH + "logout/").status_code, 200)
        self.assertEqual(bearer.get(ME).status_code, 401)

    def test_live_state_overrides_stale_claims_and_suspends_api_keys_including_mcp(self):
        user = make_user("existing", UserRole.ADMIN)
        token = make_jwt_for_user(user)
        key, raw = create_api_key(user)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + token["access"])
        self.assertEqual(self.client.get(ZEVS).status_code, 200)
        User.objects.filter(pk=user.pk).update(must_change_password=True)
        self.assertEqual(self.client.get(ZEVS).status_code, 403)
        self.assertEqual(self.client.get(ME).status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION="Api-Key " + raw)
        self.assertEqual(self.client.get(ME).status_code, 401)
        self.assertEqual(self.client.get(ZEVS).status_code, 401)
        with patch("mcp_server.views.FeatureFlag.is_enabled", return_value=True):
            self.client.credentials(HTTP_AUTHORIZATION="Bearer " + raw)
            self.assertEqual(self.client.post("/api/v1/mcp/").status_code, 401)
        key.refresh_from_db()
        self.assertIsNone(key.last_used_at)

    def test_setup_rejects_reuse_and_retires_every_old_access_and_refresh(self):
        self.assertEqual(self.login().status_code, 200)
        old = APIClient()
        old.cookies.update(self.client.cookies)
        for url in (SET, CHANGE, CONFIRM):
            response = self.client.post(url, {
                "old_password": TEMPORARY, "new_password": TEMPORARY, "token": password_reset.issue_token(self.user),
            })
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data["code"], "initial_password_reused")
        with self.assertRaises(ValidationError):
            recover_password(self.user, TEMPORARY)
        self.user.refresh_from_db()
        self.assertTrue(self.user.must_change_password)
        self.assertEqual(self.user.session_version, 0)
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        self.assertEqual(self.client.get(ZEVS).status_code, 403)
        self.assertEqual(self.client.post(SET, {"new_password": CHOSEN}).status_code, 200)
        self.user.refresh_from_db()
        self.assertFalse(self.user.must_change_password)
        self.assertIsNone(self.user.temporary_password_expires_at)
        self.assertEqual(self.user.session_version, 1)
        self.assertEqual(old.get(ME).status_code, 401)
        self.assertEqual(old.post(REFRESH).status_code, 401)
        self.assertEqual(self.client.get(ZEVS).status_code, 200)
        self.assertEqual(self.client.post(CHANGE, {"old_password": CHOSEN, "new_password": TEMPORARY}).status_code, 400)
        self.assertEqual(self.login().status_code, 401)

    def test_deadline_includes_refreshed_sessions_but_not_mailbox_recovery(self):
        expiry = self.user.temporary_password_expires_at
        self.assertAlmostEqual((expiry - self.user.date_joined).total_seconds(), 86400, delta=5)
        self.assertEqual(self.login().status_code, 200)
        self.assertEqual(self.client.post(REFRESH).status_code, 200)
        self.assertEqual(self.client.post(ME + "sessions/revoke/").status_code, 403)
        self.user.refresh_from_db()
        legacy = APIClient()
        legacy.credentials(HTTP_AUTHORIZATION="Bearer " + make_jwt_for_user(self.user)["access"])
        with patch("django.utils.timezone.now", return_value=expiry):
            self.assertFalse(has_independent_login_credentials(self.user))
            self.assertEqual(legacy.post(SET, {"new_password": CHOSEN}).status_code, 401)
            self.assertEqual(self.client.post(SET, {"new_password": CHOSEN}).status_code, 401)
            self.assertEqual(self.client.post(REFRESH).status_code, 401)
            self.assertEqual(self.login().data["code"], "invalid_credentials")
            self.assertFalse(self.user.check_password(TEMPORARY))
            token = password_reset.issue_token(self.user)
            self.assertEqual(self.client.post(CONFIRM, {"token": token, "new_password": TEMPORARY}).status_code, 400)
            self.assertEqual(self.client.post(CONFIRM, {"token": token, "new_password": CHOSEN}).status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password(CHOSEN))

    def test_mfa_may_finish_login_but_cannot_extend_password_lifetime(self):
        with patch("accounts.mfa.requires_challenge", return_value=True):
            challenge = self.login()
        self.assertNotIn("openzev_access", challenge.cookies)
        data = {"mfa_token": challenge.data["mfa_token"], "code": "123456"}
        with patch("accounts.mfa.verify_mfa_code", return_value=(True, mfa.LocalMfa.TOTP, None)) as verify:
            with patch("django.utils.timezone.now", return_value=self.user.temporary_password_expires_at):
                self.assertEqual(self.client.post(AUTH + "token/mfa/", data, format="json").status_code, 400)
            verify.assert_not_called()
            self.assertEqual(self.client.post(AUTH + "token/mfa/", data, format="json").status_code, 200)
        self.assertEqual(self.client.get(ZEVS).status_code, 403)
        AppSettings.load()
        AppSettings.objects.update(mfa_required=True, mfa_grace_period_days=0)
        self.assertEqual(self.client.post(SET, {"new_password": CHOSEN}).status_code, 200)
        self.assertEqual(self.client.post(ME + "api-keys/", {"name": "key"}).data["code"], "mfa_enrolment_required")

    def test_signup_and_first_use_invitation_can_finish_setup(self):
        for purpose in EmailVerificationToken.Purpose:
            user = User.objects.create_user(
                username=purpose.value, is_active=False, may_create_zev=purpose.value == "signup",
                must_change_password=purpose.value == "signup",
            )
            token = EmailVerificationToken.objects.create(user=user, token=purpose.value, purpose=purpose)
            client = APIClient()
            response = client.post(AUTH + "verify-email/", {"token": token.token}, format="json")
            self.assertEqual(response.data["purpose"], purpose)
            self.assertTrue(client.get(ME).data["must_change_password"])
            self.assertEqual(client.post(ZEVS + "self-setup/").status_code, 403)
            self.assertEqual(client.post(SET, {"new_password": CHOSEN}).status_code, 200)
            self.assertFalse(client.get(ME).data["must_change_password"])
            self.assertEqual(client.get(ME).data["may_create_zev"], purpose.value == "signup")

    def test_participant_sign_in_retires_pending_sessions_and_preserves_reuse_guard(self):
        user = User.objects.create_user(username="participant", password=TEMPORARY, must_change_password=True)
        old = APIClient()
        self.assertEqual(old.post(AUTH + "token/", {"username": user.username, "password": TEMPORARY}, format="json").status_code, 200)
        link = magic_links.issue(user)
        self.assertEqual(self.client.post("/api/v1/public/magic-link/consume/", {"token": link.token}, format="json").status_code, 200)
        self.assertEqual(old.get(ME).status_code, 401)
        self.assertEqual(old.post(REFRESH).status_code, 401)
        me = self.client.get(ME)
        self.assertFalse(me.data["must_change_password"])
        self.assertFalse(me.data["has_usable_password"])
        for url in (SET, ME + "reset-password/"):
            self.assertEqual(self.client.post(url, {"new_password": TEMPORARY}).status_code, 400)
        self.assertEqual(self.client.post(SET, {"new_password": CHOSEN}).status_code, 200)

    def test_preexisting_email_change_is_refused_even_without_a_cookie(self):
        user = make_user("old_address")
        token = email_change.issue_token(user, "new@example.com")
        User.objects.filter(pk=user.pk).update(must_change_password=True)
        response = self.client.post(AUTH + "confirm-email-change/", {"token": token})
        self.assertEqual(response.status_code, 400)
        user.refresh_from_db()
        self.assertEqual(user.email, "old_address@example.com")

    def test_reactivated_invitation_revokes_old_sessions_before_the_mfa_challenge(self):
        user = User.objects.create_user(username="returning", independent_login_required=True)
        old = APIClient()
        authenticate(old, user)
        User.objects.filter(pk=user.pk).update(is_active=False)
        token = EmailVerificationToken.objects.create(
            user=user, token="returning", purpose=EmailVerificationToken.Purpose.INVITATION,
        )
        with patch("accounts.mfa.requires_challenge", return_value=True):
            response = self.client.post(AUTH + "verify-email/", {"token": token.token}, format="json")
        self.assertTrue(response.data["mfa_required"])
        self.assertEqual(old.post(SET, {"new_password": CHOSEN}).status_code, 401)
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_impersonation_requires_a_current_nonpending_admin_for_access_and_refresh(self):
        admin = make_user("issuer", UserRole.ADMIN)
        target = make_user("impersonated")
        create_managed_zev(name="Impersonated community", owner=target)
        authenticate(self.client, admin)
        response = self.client.post(f"{AUTH}users/{target.pk}/impersonate/")
        self.assertEqual(response.status_code, 200)
        self.client.credentials()
        self.assertEqual(self.client.get(ZEVS).status_code, 200)
        User.objects.filter(pk=admin.pk).update(must_change_password=True)
        self.assertEqual(self.client.get(ZEVS).status_code, 401)
        self.assertEqual(self.client.post(REFRESH).status_code, 401)
        revoke_sessions(admin)
        User.objects.filter(pk=admin.pk).update(must_change_password=False)
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + response.cookies["openzev_access"].value)
        self.assertEqual(self.client.get(ZEVS).status_code, 401)
        legacy = RefreshToken.for_user(target)
        legacy[SESSION_CLAIM] = target.session_version
        legacy[IMPERSONATOR_CLAIM] = admin.pk
        self.client.credentials(HTTP_AUTHORIZATION="Bearer " + str(legacy.access_token))
        self.assertEqual(self.client.get(ZEVS).status_code, 401)

    def test_staff_creation_requires_email_only_when_issuing_a_password(self):
        request = RequestFactory().get("/admin/")
        request.user = self.user
        users = admin.site.get_model_admin(User)
        form_class = users.get_form(request)
        data = {"username": "staff", "role": UserRole.USER, "usable_password": "true",
                "password1": TEMPORARY, "password2": TEMPORARY}
        self.assertIn("email", form_class(data).errors)
        for usable, fields in (
            (True, {**data, "email": "staff@example.com"}),
            (False, {"username": "external", "role": UserRole.USER, "usable_password": "false"}),
        ):
            form = form_class(fields)
            self.assertTrue(form.is_valid(), form.errors)
            account = form.save(commit=False)
            users.save_model(request, account, form, change=False)
            account.refresh_from_db()
            self.assertEqual(account.has_usable_password(), usable)
            self.assertEqual(account.must_change_password, usable)
            self.assertEqual(account.temporary_password_expires_at is not None, usable)

    def test_pending_staff_cannot_start_or_continue_an_admin_session(self):
        request = RequestFactory().get("/admin/")
        request.user = self.user
        self.assertFalse(admin.site.has_permission(request))
        form = admin.site.login_form(request, data={
            "username": self.user.username, "password": TEMPORARY,
        })
        self.assertFalse(form.is_valid())

    def test_admin_cannot_clear_the_flag_or_impersonate_a_pending_user(self):
        authenticate(self.client, make_user("other_admin", UserRole.ADMIN))
        user = make_user("target")
        stale = APIClient()
        authenticate(stale, user)
        url = f"{AUTH}users/{user.pk}/"
        self.assertEqual(sensitive(self.client, url, {"must_change_password": True}, method="patch").status_code, 200)
        self.assertEqual(stale.get(ME).status_code, 401)
        user.first_name = "Stale"
        user.save()
        self.assertEqual(self.client.patch(url, {"must_change_password": False}).status_code, 400)
        self.assertEqual(self.client.post(url + "impersonate/").status_code, 400)

    @override_settings(WEBAUTHN_RP_ID=RP_ID, WEBAUTHN_ORIGIN=ORIGIN)
    def test_independent_credentials_can_complete_setup_after_password_expiry(self):
        user = make_user("independent")
        authenticate(self.client, user)
        key = SoftAuthenticator()
        self.assertEqual(register_passkey(self.client, key).status_code, 201)
        User.objects.filter(pk=user.pk).update(must_change_password=True, temporary_password_expires_at=timezone.now())
        oauth = OAuthExchangeCode.objects.create(user=user, code="independent-login")
        browser = APIClient()
        self.assertEqual(sign_in_with(browser, key).status_code, 200)
        self.assertEqual(browser.get(ZEVS).status_code, 403)
        other = APIClient()
        bind_oauth_exchange(other, oauth.code)
        self.assertEqual(other.post(AUTH + "oauth/token-exchange/", {"code": oauth.code}, format="json").status_code, 200)
        self.assertEqual(other.get(ZEVS).status_code, 403)
        self.assertEqual(sensitive(other, SET, {"new_password": CHOSEN}, passkey=key).status_code, 200)
        self.assertEqual(browser.get(ME).status_code, 401)
        self.assertEqual(sign_in_with(browser, key).status_code, 200)
        self.assertFalse(browser.get(ME).data["must_change_password"])


class InitialPasswordMigrationTests(MigrationTestCase):
    def test_only_existing_pending_passwords_gain_a_deadline_and_lose_old_sessions(self):
        zev = Zev.objects.create(name="Existing community")
        old = self.migrate([
            ("accounts", "0032_appsettings_map_and_privacy"),
            ("analytics", "0001_initial"), ("tariffs", "0025_price_feed_token"),
        ])
        Users = old.get_model("accounts", "User").objects
        joined = timezone.now() - timedelta(days=30)
        pending = Users.create(username="pending", date_joined=joined, password=make_password(TEMPORARY),
                               must_change_password=True)
        old.get_model("accounts", "ApiKey").objects.create(user=pending, prefix="legacy", hashed_key="unused")
        Codes = old.get_model("accounts", "OAuthExchangeCode").objects
        Codes.create(user=pending, code="pending-exchange")
        Users.create(username="verified", password=make_password(None), must_change_password=True)
        established = Users.create(username="established", password=make_password(CHOSEN))
        token_models = (("analytics", "AnalyticsToken"), ("tariffs", "PriceFeedToken"))
        for model in token_models:
            for owner in (pending, established):
                old.get_model(*model).objects.create(
                    created_by_id=owner.pk, zev_id=zev.pk, name=owner.username, prefix=owner.username, hashed_key="unused",
                )
        new = self.migrate([("accounts", "0034_initial_password_deadline")])
        users = new.get_model("accounts", "User").objects
        issued = users.get(pk=pending.pk)
        self.assertEqual(issued.initial_password_hash, pending.password)
        self.assertEqual(issued.temporary_password_expires_at, joined + timedelta(hours=24))
        self.assertEqual(issued.session_version, 1)
        self.assertIsNotNone(new.get_model("accounts", "ApiKey").objects.get(prefix="legacy").revoked_at)
        self.assertFalse(new.get_model("accounts", "OAuthExchangeCode").objects.filter(user_id=pending.pk).exists())
        for model in token_models:
            tokens = new.get_model(*model).objects
            self.assertIsNotNone(tokens.get(created_by_id=pending.pk).revoked_at)
            self.assertIsNone(tokens.get(created_by_id=established.pk).revoked_at)
        for name in ("verified", "established"):
            untouched = users.get(username=name)
            self.assertEqual(untouched.session_version, 0)
            self.assertEqual(untouched.initial_password_hash, "")
            self.assertIsNone(untouched.temporary_password_expires_at)
