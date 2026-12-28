"""Local checks for new passwords only. Never change the value passed to the hasher."""

import hashlib
from pathlib import Path

from django.contrib.auth.hashers import check_password
from django.contrib.auth.password_validation import CommonPasswordValidator
from django.core.exceptions import ImproperlyConfigured, ValidationError

MIN_LENGTH = 15
MAX_LENGTH = 1024

_SERVICE_WORDS = {
    "openzev", "zev", "openzevch", "openzevlocal", "admin", "administrator",
    "login", "anmeldung", "connexion", "accesso", "password", "passwort", "motdepasse",
}


def _letters(value):
    return "".join(char for char in value.casefold() if char.isalpha())


def _context_only(value, user):
    """Can the entire sequence of letters be formed from known words?"""
    key = _letters(value)
    if not key:
        return False
    words = _SERVICE_WORDS.copy()
    if user is not None:
        email = user.email or ""
        for name in (user.username, email, email.partition("@")[0], user.first_name, user.last_name):
            if word := _letters(name or ""):
                words.add(word)

    # Track reachable word boundaries. This handles overlapping names,
    # repetitions and punctuation/year suffixes without regex backtracking.
    boundaries = {0}
    for index in range(len(key)):
        if index in boundaries:
            boundaries.update(index + len(word) for word in words if key.startswith(word, index))
    return len(key) in boundaries


class PasswordPolicyValidator:
    def __init__(self):
        self.common = CommonPasswordValidator()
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
        # HTML password controls remove CR and LF. Reject new credentials
        # that could not round-trip through a single-line sign-in field.
        if any(c in password for c in "\r\n\x00") or any(0xD800 <= ord(char) <= 0xDFFF for char in password):
            raise ValidationError("Use a single line of valid text.", code="password_invalid")

        comparison = password.strip().casefold()
        if not comparison:
            raise ValidationError("Use at least one non-space character.", code="password_whitespace")
        if hashlib.sha256(comparison.encode()).hexdigest() in self.blocked:
            raise ValidationError(
                "Choose a different password. This one is common or has appeared in a breach.",
                code="password_too_common",
            )
        self.common.validate(password, user)
        # Keep Django's literal lowercase matches as well as folded variants.
        if comparison != password.strip().lower():
            self.common.validate(comparison, user)
        if _context_only(comparison, user):
            raise ValidationError("Avoid login terms, openZEV and your account details.", code="password_too_similar")
        # Do not turn an issued temporary password into a permanent one.
        # Checking the encoded value directly avoids a hash upgrade on failure.
        if user is not None and user.must_change_password and user.has_usable_password() and check_password(password, user.password):
            raise ValidationError("Choose a password different from your initial password.", code="initial_password_reused")

    def get_help_text(self):
        return (
            f"Use {MIN_LENGTH} to {MAX_LENGTH} characters. Avoid common or compromised passwords "
            "and passwords based on openZEV or your account."
        )
