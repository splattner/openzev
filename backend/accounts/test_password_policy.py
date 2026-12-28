"""New credentials share an offline policy. Existing credentials still authenticate exactly."""

import hashlib
import io
import os
from unittest.mock import patch

from django.contrib.auth.password_validation import get_default_password_validators, validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.management import CommandError, call_command
from django.test import TestCase
from rest_framework.test import APIClient

from audit.models import AuditEvent
from testing.helpers import authenticate, make_user

from . import password_reset
from .admin import IndependentPasswordChangeForm
from .initial_password import generate_temporary_password
from .models import User, UserRole
from .password_policy import PasswordPolicyValidator
from .passwords import recover_password

AUTH = "/api/v1/auth/"
PASSPHRASE = "  café 💧 " + "oak meadow " * 8 + "  "
CONTEXT = "openZEV-Admin-2026"
SHORT = "🌿" * 14


class PasswordPolicyTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.client = APIClient()

    def post(self, path, **data):
        return self.client.post(AUTH + path, data, format="json")

    def test_boundaries_and_composition(self):
        for value in ("🌿" * 15, "a long unbroken sentence", "609831724057492", "🔆" * 1024,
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
        self.assertGreaterEqual(len(validator.blocked), 3000)
        candidate = "  Synthetic denied example  "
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

    def test_registration_defers_the_password_until_verification_and_allows_retry(self):
        email = "skyline.meadows@example.test"
        response = self.post("register/", email=email, password=PASSPHRASE)
        self.assertEqual(response.status_code, 201)
        user = User.objects.get(email=email)
        self.assertFalse(user.has_usable_password())
        token = user.email_verification_tokens.get().token
        self.assertEqual(self.post("verify-email/", token=token).status_code, 200)
        for value in (SHORT, CONTEXT, email, 609831724057492):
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
        response = self.post("users/", password=PASSPHRASE, password2=PASSPHRASE, **attrs)
        self.assertEqual(response.status_code, 201)
        self.assertNotIn("password", response.data)
        self.assertNotIn("generated_password", response.data)
        user = User.objects.get(pk=response.data["id"])
        self.assertTrue(user.check_password(PASSPHRASE))
        self.assertTrue(user.must_change_password)

    def test_legacy_login_and_change_use_exact_strings_and_the_locked_account(self):
        user = User.objects.create_user(username="riverside.meadows", password="  old  ")
        self.assertEqual(self.post("token/", username=user.username, password="old").status_code, 401)
        self.assertEqual(self.post("token/", username=user.username, password="  old  ").status_code, 200)
        for old, new in (("old", PASSPHRASE), ("  old  ", SHORT), ("  old  ", user.username),
                         ("  old  ", 609831724057492), ("  old  ", CONTEXT)):
            self.assertEqual(self.post("me/change-password/", old_password=old, new_password=new).status_code, 400)
        self.assertEqual(self.post("me/change-password/", old_password="  old  ", new_password=PASSPHRASE).status_code, 200)
        self.assertEqual(self.post("token/", username=user.username, password=PASSPHRASE.rstrip()).status_code, 401)
        self.assertEqual(self.post("token/", username=user.username, password=PASSPHRASE).status_code, 200)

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

    def test_noninteractive_bootstrap_cannot_skip_validation(self):
        options = dict(interactive=False, username="policy_root", email="root@example.test", stdout=io.StringIO())
        with patch.dict(os.environ, DJANGO_SUPERUSER_PASSWORD=CONTEXT), self.assertRaises(CommandError):
            call_command("createsuperuser", **options)
        with patch.dict(os.environ, DJANGO_SUPERUSER_PASSWORD=PASSPHRASE):
            call_command("createsuperuser", **options)
        self.assertTrue(User.objects.get(username="policy_root").check_password(PASSPHRASE))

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
