"""New credentials share an offline policy. Existing credentials still authenticate exactly."""

import hashlib
import io
import json
import os
from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.password_validation import get_default_password_validators, validate_password
from django.core.cache import cache
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.management import CommandError, call_command
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import path
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent
from testing.helpers import authenticate, delivered_token, make_user
from testing.reauth import sensitive

from . import password_reset
from .admin import IndependentPasswordChangeForm
from .checks import password_blocklist_available
from .initial_password import generate_temporary_password
from .models import EmailVerificationToken, User, UserRole
from .password_policy import PasswordPolicyValidator
from .passwords import recover_password

AUTH = "/api/v1/auth/"
PASSPHRASE = "  café 💧 " + "oak meadow " * 8 + "  "
CONTEXT = "openZEV-Admin-2026"
SHORT = "🌿" * 14
urlpatterns = [path("admin/", admin.site.urls)]


class PasswordPolicyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = APIClient()

    def post(self, path, **data):
        return self.client.post(AUTH + path, data, format="json")

    def test_boundaries_and_composition(self):
        for value in ("🌿" * 15, "a long unbroken sentence", "609831724057492", "🔆" * 1024, " \ttrail and meadow\t ",
                      "many trails through openZEV and back"):
            validate_password(value)
        for value, code in ((SHORT, "password_too_short"), ("🔆" * 1025, "password_too_long"),
                            (" " * 15, "password_whitespace"), (CONTEXT, "password_too_similar"),
                            ("embedded\x00null value", "password_invalid")):
            with self.subTest(code=code), self.assertRaises(ValidationError) as rejected:
                validate_password(value)
            self.assertEqual(rejected.exception.error_list[0].code, code)

    def test_local_blocklist_is_loaded_and_checks_whole_values_without_disclosure(self):
        validator = next(v for v in get_default_password_validators() if isinstance(v, PasswordPolicyValidator))
        self.assertEqual(len(validator.blocked), 3000)
        # Synthetic repeated/sequential patterns in the packaged snapshot.
        for value in ("1" * 15, "1234567890" * 2):
            self.assertIn(hashlib.sha256(value.encode()).hexdigest(), validator.blocked)
        candidate = "  Synthetic Straße example  "
        digest = hashlib.sha256(candidate.strip().casefold().encode()).hexdigest()
        user = make_user("local_check")
        authenticate(self.client, user)
        with patch.object(validator, "blocked", {digest}), patch("socket.socket.connect") as connect:
            validate_password(candidate + " unrelated words", user=user)
            response = self.post("me/change-password/", old_password="pass1234", new_password=candidate)
            connect.assert_not_called()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "password_too_common")
        self.assertIn("new_password", response.data)
        user.refresh_from_db()
        self.assertTrue(user.check_password("pass1234"))
        self.assertEqual(user.session_version, 0)
        for material in (candidate.strip(), digest):
            self.assertNotIn(material, str(response.data))
            self.assertNotIn(material, str(list(AuditEvent.objects.values())))

    def test_common_list_also_screens_short_padded_and_case_folded_values(self):
        validator = PasswordPolicyValidator()
        with patch.object(validator.common, "passwords", {"strasse"}):
            with self.assertRaises(ValidationError) as rejected:
                validator.validate("  Straße        ")
        self.assertEqual(rejected.exception.error_list[0].code, "password_too_common")

    def test_character_rejections_keep_field_lists_and_policy_code(self):
        authenticate(self.client, make_user("character_admin", UserRole.ADMIN))
        for char in ("\x00", "\ud800"):
            value = "river path through" + char + " fields"
            for route, field, payload in (
                ("users/", "password", {"username": "fieldtest", "email": "field@example.test",
                                        "role": "user", "password2": value}),
                ("me/change-password/", "new_password", {"old_password": "incorrect"}),
            ):
                with self.subTest(route=route, character=repr(char)):
                    response = self.client.post(AUTH + route, json.dumps({field: value, **payload}),
                                                content_type="application/json")
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.data["code"], "password_invalid")
                    self.assertEqual(response.data[field], [response.data["detail"]])
                    if field == "new_password":
                        self.assertNotIn("old_password", response.data)

    def test_system_check_reports_a_missing_or_damaged_snapshot(self):
        self.assertEqual(password_blocklist_available(None), [])
        for failure in ({"return_value": b"incomplete"}, {"side_effect": FileNotFoundError}):
            with patch("accounts.password_policy.Path.read_bytes", **failure):
                self.assertEqual(password_blocklist_available(None)[0].id, "accounts.E017")

    def test_context_checks_combinations_without_fuzzy_letter_matching(self):
        user = User(username="hmeier", first_name="Hans", last_name="Meier", email="hmeier@example.test")
        for value in ("HansMeier2026!!", "meier meier meier", "openZEV openZEV openZEV", "openZEV Login 2026",
                      "ZEV Passwort 2026", "hmeier@example.test"):
            with self.assertRaises(ValidationError):
                validate_password(value, user)
        validate_password("cedar planet shimmer", User(username="andrea.steiner", email="andrea.steiner@example.ch"))
        validate_password("openZEV by the lakeshore", user)
        with self.assertRaises(ValidationError):
            validate_password("Meier Hans 2026!", User(username="hans.meier"))
        with self.assertRaises(ValidationError):
            validate_password("Peter Meier 2026!", User(first_name="Hans Peter", last_name="Meier"))

    def test_registration_defers_the_password_until_verification_and_allows_retry(self):
        email = "skyline.meadows@example.test"
        response = self.post("register/", email=email, password=PASSPHRASE)
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email=email)
        self.assertFalse(user.has_usable_password())
        token = delivered_token(user.email_verification_tokens.get())
        self.assertEqual(self.post("verify-email/", token=token).status_code, 200)
        for value in (SHORT, CONTEXT, email, 609831724057492, PASSPHRASE + "\r", "valley\n" + PASSPHRASE):
            response = self.post("me/set-initial-password/", new_password=value)
            self.assertEqual(response.status_code, 400)
        user.refresh_from_db()
        self.assertFalse(user.has_usable_password())
        self.assertTrue(user.must_change_password)
        self.assertEqual(self.post("me/set-initial-password/", new_password=PASSPHRASE).status_code, 200)
        self.assertEqual(self.post("token/", email=email, password=PASSPHRASE.strip()).status_code, 401)
        self.assertEqual(self.post("token/", email=email, password=PASSPHRASE).status_code, 200)

    def test_admin_create_matches_confirmation_exactly_and_checks_prospective_account(self):
        authenticate(self.client, make_user("policy_admin", UserRole.ADMIN))
        attrs = {"username": "highland.meadows", "email": "hill@example.test", "role": "user"}
        for value, confirmation in ((SHORT, SHORT), (PASSPHRASE, PASSPHRASE.strip()),
                                    (attrs["username"], attrs["username"]), (CONTEXT, CONTEXT),
                                    (609831724057492, 609831724057492)):
            response = self.post("users/", password=value, password2=confirmation, **attrs)
            self.assertEqual(response.status_code, 400)
            self.assertFalse(User.objects.filter(username=attrs["username"]).exists())
            if value == SHORT:
                self.assertEqual(response.data["code"], "password_too_short")
                self.assertEqual(response.data["password"], [response.data["detail"]])
        response = sensitive(self.client, AUTH + "users/", {**attrs, "password": PASSPHRASE, "password2": PASSPHRASE})
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.data)
        self.assertNotIn("generated_password", response.data)
        user = User.objects.get(pk=response.data["id"])
        self.assertTrue(user.check_password(PASSPHRASE))
        self.assertTrue(user.must_change_password)

    def test_legacy_login_and_change_use_exact_strings_and_the_locked_account(self):
        trimmed = make_user("legacy_trimmed", password="old")
        self.assertEqual(self.post("token/", username=trimmed.username, password="  old  ").status_code, 401)
        self.assertEqual(self.post("token/", username=trimmed.username, password="old").status_code, 200)
        user = User.objects.create_user(username="riverside.meadows", password="  old  ")
        self.assertEqual(self.post("token/", username=user.username, password="old").status_code, 401)
        self.assertEqual(self.post("token/", username=user.username, password="  old  ").status_code, 200)
        for old, new in (("old", PASSPHRASE), ("  old  ", SHORT), ("  old  ", user.username),
                         ("  old  ", 609831724057492), ("  old  ", CONTEXT)):
            self.assertEqual(self.post("me/change-password/", old_password=old, new_password=new).status_code, 400)
        self.assertEqual(self.post("me/change-password/", old_password="  old  ", new_password=PASSPHRASE).status_code, 200)
        self.assertEqual(self.post("token/", username=user.username, password=PASSPHRASE.rstrip()).status_code, 401)
        self.assertEqual(self.post("token/", username=user.username, password=PASSPHRASE).status_code, 200)

    def test_an_issued_password_cannot_become_permanent(self):
        temporary = generate_temporary_password(username="issued")
        user = make_user("issued", password=temporary)
        user.must_change_password = True
        user.save(update_fields=["must_change_password"])
        authenticate(self.client, user)
        token = password_reset.issue_token(user)
        for route, extra in (
            ("me/change-password/", {"old_password": temporary}),
            ("me/set-initial-password/", {}),
            ("password-reset/confirm/", {"token": token}),
        ):
            response = self.post(route, new_password=temporary, **extra)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data["code"], "initial_password_reused")
        user.refresh_from_db()
        self.assertTrue(user.must_change_password)
        self.assertEqual(user.session_version, 0)
        self.assertEqual(self.post("password-reset/confirm/", token=token, new_password=PASSPHRASE).status_code, 200)

    def test_email_reset_rechecks_context_after_resolution_and_preserves_the_link(self):
        user = make_user("reset_policy")
        token = password_reset.issue_token(user)
        resolve = password_reset.resolve_token
        name = "updatedfirstname"

        def update_after_read(value, **kwargs):
            resolved = resolve(value, **kwargs)
            if "user" not in kwargs:
                User.objects.filter(pk=resolved.pk).update(first_name=name)
            return resolved

        with patch("accounts.views_security.password_reset.resolve_token", side_effect=update_after_read):
            response = self.post("password-reset/confirm/", token=token, new_password=name)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["code"], "password_too_similar")
        self.assertEqual(self.post("password-reset/confirm/", token=token, new_password=PASSPHRASE).status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSPHRASE))
        self.assertEqual(user.session_version, 1)

    def test_recovery_and_admin_form_obey_the_same_policy(self):
        user = make_user("operator_policy")
        for value in (SHORT, CONTEXT, user.username):
            form = IndependentPasswordChangeForm(user, data={
                "usable_password": "true", "password1": value, "password2": value,
            })
            self.assertFalse(form.is_valid())
            with patch("accounts.management.commands.recover_password.getpass", return_value=value), \
                    self.assertRaises(CommandError):
                call_command("recover_password", user.username, stdout=io.StringIO())
        User.objects.filter(pk=user.pk).update(first_name="a_different_name")
        with self.assertRaises(ValidationError):
            recover_password(user, "a_different_name")
        user.refresh_from_db()
        self.assertEqual(user.session_version, 0)
        with patch("accounts.management.commands.recover_password.getpass", return_value=PASSPHRASE):
            call_command("recover_password", user.username, stdout=io.StringIO())
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSPHRASE))
        self.assertEqual(user.session_version, 1)

    def test_pending_signup_and_invitation_must_activate_before_operator_recovery(self):
        for purpose in EmailVerificationToken.Purpose.values:
            user = User.objects.create_user(username=f"pending_{purpose}", is_active=False)
            token = EmailVerificationToken.objects.create(user=user, token=f"synthetic-{purpose}", purpose=purpose)
            form = IndependentPasswordChangeForm(user, data={"password1": PASSPHRASE, "password2": PASSPHRASE})
            self.assertFalse(form.is_valid())
            for command in ("recover_password", "changepassword"):
                with patch("accounts.management.commands.recover_password.getpass") as prompt, \
                        self.assertRaisesMessage(CommandError, "must activate the account"):
                    call_command(command, user.username, stdout=io.StringIO())
                prompt.assert_not_called()
            user.refresh_from_db()
            token.refresh_from_db()
            self.assertFalse(user.has_usable_password())
            self.assertFalse(user.is_active)
            self.assertEqual(user.session_version, 0)
            self.assertTrue(token.is_valid())

    def test_noninteractive_bootstrap_cannot_skip_validation(self):
        options = dict(interactive=False, username="policy_root", email="root@example.test", stdout=io.StringIO())
        with patch.dict(os.environ, DJANGO_SUPERUSER_PASSWORD=CONTEXT), self.assertRaises(CommandError):
            call_command("createsuperuser", **options)
        with patch.dict(os.environ, DJANGO_SUPERUSER_PASSWORD=PASSPHRASE):
            call_command("createsuperuser", **options)
        self.assertTrue(User.objects.get(username="policy_root").check_password(PASSPHRASE))

    def test_interactive_bootstrap_cannot_bypass_the_policy(self):
        with (
            patch("getpass.getpass", return_value=CONTEXT),
            patch("builtins.input", return_value="y"),
            self.assertRaises(CommandError),
        ):
            call_command("createsuperuser", interactive=True, username="policy_root", email="root@example.test",
                         stdin=object(), stdout=io.StringIO(), stderr=io.StringIO())
        self.assertFalse(User.objects.filter(username="policy_root").exists())

    def test_django_staff_self_change_requires_an_unchanged_password_and_retires_api_sessions(self):
        user = make_user("staff_account", password="  old  ")
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        authenticate(self.client, user)

        def form(old, new):
            return admin.site.password_change_form(user, data={
                "old_password": old, "new_password1": new, "new_password2": new,
            })

        self.assertFalse(form("old", PASSPHRASE).is_valid())
        self.assertFalse(form("  old  ", CONTEXT).is_valid())
        first = form("  old  ", PASSPHRASE)
        stale = form("  old  ", "another sentence for staff")
        self.assertTrue(first.is_valid(), first.errors)
        self.assertTrue(stale.is_valid(), stale.errors)
        first.save()
        with self.assertRaises(PermissionDenied):
            stale.save()
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSPHRASE))
        self.assertEqual(user.session_version, 1)
        self.assertEqual(self.client.get(AUTH + "me/").status_code, 401)

    def test_changepassword_retires_sessions_without_upgrading_ownership(self):
        user = make_user("command_policy")
        user.password_from_participant_link = user.must_change_password = True
        user.save(update_fields=["password_from_participant_link", "must_change_password"])
        with patch("accounts.management.commands.recover_password.getpass", return_value=CONTEXT), self.assertRaises(CommandError):
            call_command("changepassword", user.username, stdout=io.StringIO())
        with patch("accounts.management.commands.recover_password.getpass", return_value=PASSPHRASE):
            call_command("changepassword", user.username, stdout=io.StringIO())
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSPHRASE))
        self.assertEqual(user.session_version, 1)
        self.assertTrue(user.password_from_participant_link)
        self.assertTrue(user.must_change_password)

    def test_changepassword_refuses_expired_temporary_password_before_prompt_and_under_lock(self):
        user = User.objects.create_user(username="expired", password="temporary phrase", must_change_password=True)
        original = user.password
        # Only the locked account has the expired deadline, not the caller's snapshot.
        User.objects.filter(pk=user.pk).update(temporary_password_expires_at=timezone.now())
        with self.assertRaisesMessage(ValidationError, "recover_password"):
            recover_password(user, PASSPHRASE, independent=False)
        with patch("accounts.management.commands.recover_password.getpass") as prompt, \
                self.assertRaisesMessage(CommandError, "recover_password"):
            call_command("changepassword", user.username, stdout=io.StringIO())
        prompt.assert_not_called()
        user.refresh_from_db()
        self.assertEqual(user.password, original)
        self.assertTrue(user.temporary_password_expired)
        self.assertEqual(user.session_version, 0)
        with patch("accounts.management.commands.recover_password.getpass", return_value=PASSPHRASE):
            call_command("recover_password", user.username, stdout=io.StringIO())
        user.refresh_from_db()
        self.assertTrue(user.check_password(PASSPHRASE))
        self.assertFalse(user.must_change_password)
        self.assertIsNone(user.temporary_password_expires_at)
        self.assertEqual(user.session_version, 1)

    def test_email_change_requires_the_exact_current_password(self):
        user = make_user("current_policy", password=PASSPHRASE)
        authenticate(self.client, user)
        for value in (PASSPHRASE.strip(), 123456):
            response = self.post("me/email-change/", new_email="fresh@example.test", current_password=value)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.data["code"], "bad_password")
        response = self.post("me/email-change/", new_email="fresh@example.test", current_password=PASSPHRASE)
        self.assertEqual(response.status_code, 202)

    def test_temporary_generation_retries_a_rejected_candidate(self):
        name = "syntheticaccountname"
        accepted = "othergeneratedstring"
        with patch("accounts.initial_password.secrets.choice", side_effect=name + accepted):
            self.assertEqual(generate_temporary_password(username=name), accepted)


@override_settings(ROOT_URLCONF=__name__)
class AdminPasswordRouteTests(TransactionTestCase):
    """Exercise the real admin transactions without a TestCase outer lock."""

    def test_pending_activation_explained_on_reset_and_disable(self):
        self.client.force_login(User.objects.create_superuser("staff", password=PASSPHRASE))
        for purpose in EmailVerificationToken.Purpose.values:
            user = User.objects.create_user(username=f"pending_{purpose}", is_active=False)
            token = EmailVerificationToken.objects.create(user=user, token=f"pending-{purpose}", purpose=purpose)
            url = f"/admin/accounts/user/{user.pk}/password/"
            response = self.client.post(url, {"password1": PASSPHRASE, "password2": PASSPHRASE})
            self.assertContains(response, "must activate the account")
            user.refresh_from_db()
            self.assertFalse(user.has_usable_password())
            user.set_password(PASSPHRASE)
            user.save(update_fields=["password"])
            response = self.client.post(url, {"usable_password": "false", "unset-password": "1"})
            self.assertContains(response, "must activate the account")
            user.refresh_from_db()
            token.refresh_from_db()
            self.assertTrue(user.check_password(PASSPHRASE))
            self.assertTrue(token.is_valid())
            self.assertEqual(user.session_version, 0)

    def test_add_recover_and_change_own_password(self):
        operator = User.objects.create_superuser("robin", email="robin@example.test", password=PASSPHRASE)
        self.client.force_login(operator)
        data = {"username": "hillside.meadows", "email": "hillside@example.test", "role": UserRole.USER, "usable_password": "true"}
        create = "/admin/accounts/user/add/"
        self.client.post(create, {**data, "password1": data["username"], "password2": data["username"]})
        self.assertFalse(User.objects.filter(username=data["username"]).exists())
        self.assertEqual(self.client.post(create, {**data, "password1": PASSPHRASE, "password2": PASSPHRASE}).status_code, 302)
        user = User.objects.get(username=data["username"])
        self.assertTrue(user.check_password(PASSPHRASE))
        unused = EmailVerificationToken.objects.create(user=user, token="unused-verification")
        update = f"/admin/accounts/user/{user.pk}/password/"
        new = "  maple ridge and lake  "
        for value, expected in ((SHORT, 200), (new, 302)):
            response = self.client.post(update, {"password1": value, "password2": value, "usable_password": "true"})
            self.assertEqual(response.status_code, expected)
        user.refresh_from_db()
        self.assertTrue(user.check_password(new))
        self.assertEqual(user.session_version, 1)
        unused.refresh_from_db()
        self.assertFalse(unused.is_valid())
        own = self.client.post(f"/admin/accounts/user/{operator.pk}/password/", {
            "password1": new, "password2": new, "usable_password": "true",
        })
        self.assertRedirects(own, "/admin/password_change/", fetch_redirect_response=False)
        response = self.client.post("/admin/password_change/", {
            "old_password": PASSPHRASE, "new_password1": new, "new_password2": new,
        })
        self.assertEqual(response.status_code, 302)
        operator.refresh_from_db()
        self.assertTrue(operator.check_password(new))
        self.assertEqual(operator.session_version, 1)
        self.assertTrue(AuditEvent.objects.filter(action_type="password.change", target_id=str(operator.pk)).exists())
        self.assertEqual(self.client.get("/admin/password_change/done/").status_code, 200)
