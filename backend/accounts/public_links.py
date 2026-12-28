"""Credential format shared by printed invoice and participant onboarding links.

Both use token_hex(8) and token_urlsafe(32). If issuance changes, keep accepting
this format for existing links, including printed QR codes with no expiry.
One-time sign-in tokens use the same format as the secret.
"""
import re
from typing import TypeGuard


def credentials_from_body(data: object) -> tuple[object, object]:
    """Return the original prefix and secret, or two None values for a non-object body."""
    if not isinstance(data, dict):
        return None, None
    return data.get("prefix"), data.get("s")


def valid_prefix(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{16}", value) is not None


def valid_secret(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{43}", value) is not None
