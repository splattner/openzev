"""Runtime credential access and redacted diagnostics (ADR 0066)."""

import hmac
import logging

from django.conf import settings

from config.logging import Event

from . import credential_v1, public_links
from .credential_v1 import LINK_MODELS, CredentialError, InvalidKeyring, keyring

logger = logging.getLogger(__name__)


def _configured_keys():
    try:
        return keyring()
    except InvalidKeyring:
        code = "credential_key_invalid" if settings.CREDENTIAL_ENCRYPTION_KEYS else "credential_key_missing"
        logger.error(Event.CREDENTIAL_UNREADABLE, extra={"error_code": code})
        raise


def encrypt(row, value: str) -> str:
    return credential_v1.encrypt(row, value, _configured_keys())


def log_unreadable() -> None:
    logger.error(Event.CREDENTIAL_UNREADABLE, extra={"error_code": "credential_unreadable"})


def decrypt(row, ciphertext: str) -> str:
    ring = _configured_keys()
    try:
        return credential_v1.decrypt(row, ciphertext, ring)
    except CredentialError:
        log_unreadable()
        raise


def check_readable(row) -> None:
    """Verify each archived credential, including historical or revoked links."""
    if row._meta.label in LINK_MODELS:
        decrypt(row, row.secret_encrypted)
    elif row._meta.label == "accounts.OAuthProvider" and row.client_secret_encrypted:
        decrypt(row, row.client_secret_encrypted)


def matches_link(row, presented: str) -> bool:
    """Fail like any invalid public link if the stored secret is unavailable."""
    try:
        secret = row.secret
        return public_links.valid_secret(secret) and hmac.compare_digest(secret, presented)
    except (CredentialError, UnicodeError):
        return False
