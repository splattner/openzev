"""Local checks for new passwords only. Never change the value passed to the hasher."""

import hashlib
from pathlib import Path

from django.contrib.auth.password_validation import CommonPasswordValidator, UserAttributeSimilarityValidator
from django.core.exceptions import ImproperlyConfigured, ValidationError

MIN_LENGTH = 15
MAX_LENGTH = 1024

# Whole-value matches, including punctuation and year variants. A passphrase
# containing one of these words alongside unrelated words is still allowed.
_SERVICE_WORDS = {
    "openzev", "openzevch", "openzevlocal", "openzevopenzev", "openzevadmin",
    "adminopenzev", "openzevadministrator", "openzevpassword", "passwordopenzev",
    "openzevpasswort", "passwortopenzev", "openzevmotdepasse", "motdepasseopenzev",
}


def _letters(value):
    return "".join(char for char in value.casefold() if char.isalpha())


class PasswordPolicyValidator:
    def __init__(self):
        self.common = CommonPasswordValidator()
        self.similarity = UserAttributeSimilarityValidator()
        # Public blocklist only, never cache a candidate or its digest. Fail
        # closed if the release was packaged without the complete snapshot.
        data = Path(__file__).with_name("blocked_passwords.sha256").read_bytes()
        if hashlib.sha256(data).hexdigest() != "e6abc18cfbb1b9183bd8ba1919ba50ce3ccfab46be10c0c7cc9fd1205b409108":
            raise ImproperlyConfigured("Invalid password blocklist.")
        self.blocked = frozenset(data.decode("ascii").splitlines())

    def validate(self, password, user=None):
        if len(password) < MIN_LENGTH:
            raise ValidationError(f"Use at least {MIN_LENGTH} characters.", code="password_too_short")
        if len(password) > MAX_LENGTH:
            raise ValidationError(f"Use at most {MAX_LENGTH} characters.", code="password_too_long")
        if "\x00" in password or any(0xD800 <= ord(char) <= 0xDFFF for char in password):
            # Match the string representation accepted by the sign-in field.
            raise ValidationError("Enter a valid password.", code="password_invalid")

        comparison = password.strip().casefold()
        if not comparison:
            raise ValidationError("Use at least one non-space character.", code="password_whitespace")
        if hashlib.sha256(comparison.encode()).hexdigest() in self.blocked:
            raise ValidationError(
                "Choose a different password. This one is common or has appeared in a breach.",
                code="password_too_common",
            )
        self.common.validate(password, user)
        key = _letters(comparison)
        if key in _SERVICE_WORDS:
            raise ValidationError("Avoid passwords based on openZEV.", code="password_too_similar")
        if user is not None:
            names = (user.username, (user.email or "").partition("@")[0], user.first_name, user.last_name)
            if key and any(key == _letters(name) for name in names if name):
                raise ValidationError("Avoid passwords based on your account.", code="password_too_similar")
            self.similarity.validate(password, user)

    def get_help_text(self):
        return (
            f"Use {MIN_LENGTH} to {MAX_LENGTH} characters. Avoid common or compromised passwords "
            "and passwords based on openZEV or your account."
        )
