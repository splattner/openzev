"""Policy for the first password issued to an account by someone else."""
import secrets
import string
from datetime import timedelta

from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

TEMPORARY_PASSWORD_LIFETIME = timedelta(hours=24)


def generate_temporary_password(**attributes) -> str:
    from .models import User

    user = User(**attributes)
    for _ in range(10):
        candidate = "".join(secrets.choice(string.ascii_letters + string.digits) for _ in range(20))
        try:
            validate_password(candidate, user=user)
        except ValidationError:
            continue
        return candidate
    raise ValidationError("Could not generate a password that meets the password policy.")


def validate_replacement(password, user, *, initial_only=False):
    """Report initial password reuse with a consistent API code."""
    from rest_framework.exceptions import ValidationError as ApiValidationError

    try:
        if initial_only:
            InitialPasswordValidator().validate(password, user)
        else:
            validate_password(password, user=user)
    except ValidationError as exc:
        if any(error.code == "initial_password_reused" for error in exc.error_list):
            raise ApiValidationError({
                "code": "initial_password_reused", "detail": InitialPasswordValidator().get_help_text(),
            }) from exc
        raise


class InitialPasswordValidator:
    """The issued secret must never become the account holder's chosen password."""

    def validate(self, password, user=None):
        if user is None or any("\ud800" <= char <= "\udfff" for char in password):
            return
        # No setter: checking a candidate must never upgrade the login hash
        # (which would also consume a password reset link).
        issued = user.initial_password_hash
        if ((issued and check_password(password, issued))
                or (user.must_change_password and user.password != issued and check_password(password, user.password))):
            raise ValidationError(self.get_help_text(), code="initial_password_reused")

    def get_help_text(self):
        return "Choose a password different from your initial password."
