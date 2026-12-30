"""Stable v1 format shared with the three credential data migrations.

Keep this module independent of runtime models, logging and delivery code.
Future encodings must leave this reader and migration writer available.
"""

import base64
import json

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings


class CredentialError(Exception):
    """Safe to report without a key, submitted secret, or ciphertext."""


class InvalidKeyring(CredentialError):
    """The local key configuration cannot be used."""


LINK_MODELS = {"invoices.InvoiceAccessToken": "invoice_id", "zev.ParticipantOnboardingToken": "participant_id"}


def keyring() -> MultiFernet:
    keys = settings.CREDENTIAL_ENCRYPTION_KEYS
    if not keys:
        raise InvalidKeyring("CREDENTIAL_ENCRYPTION_KEYS is not configured.")
    other_keys = {
        settings.SECRET_KEY, getattr(settings, "JWT_SIGNING_KEY", ""),
        *settings.MFA_ENCRYPTION_KEYS, *settings.BACKUP_ENCRYPTION_KEYS, *settings.INTEGRATION_ENCRYPTION_KEYS,
    }
    try:
        for key in keys:
            # Fernet's base64 decoder tolerates stray characters. Reject typos,
            # including a broken fallback, before encrypting with any key.
            if key in other_keys or base64.urlsafe_b64encode(base64.urlsafe_b64decode(key)).decode() != key:
                raise ValueError
        return MultiFernet([Fernet(key) for key in keys])
    except (TypeError, ValueError):
        raise InvalidKeyring("CREDENTIAL_ENCRYPTION_KEYS requires independent, valid Fernet keys.") from None


def _context(row) -> bytes:
    """Authenticate the purpose and destination along with the secret."""
    label = row._meta.label
    if label == "accounts.OAuthProvider":
        target = [row.name, row.client_id, row.token_url]
    elif label in LINK_MODELS:
        target = [str(row.pk), str(getattr(row, LINK_MODELS[label])), row.prefix]
    elif label == "installation_reporting.ReportingState":
        target = [str(row.installation_id), row.destination]
    else:
        raise ValueError("Unsupported credential type.")
    return json.dumps([1, label, target], separators=(",", ":")).encode() + b"\0"


def encrypt(row, value: str, ring: MultiFernet) -> str:
    return ring.encrypt(_context(row) + value.encode()).decode("ascii")


def decrypt(row, ciphertext: str, ring: MultiFernet) -> str:
    try:
        if not isinstance(ciphertext, str):
            raise InvalidToken
        payload = ring.decrypt(ciphertext.encode("ascii"))
        context = _context(row)
        if not payload.startswith(context):
            raise InvalidToken
        return payload[len(context):].decode()
    except (InvalidToken, UnicodeError):
        raise CredentialError("Cannot read a stored credential. Check CREDENTIAL_ENCRYPTION_KEYS.") from None
