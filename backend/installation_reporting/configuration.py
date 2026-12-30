"""Destination, disclosure and the computed blockers (spec §5.2 and §5.7)."""

from urllib.parse import urlsplit

from django.conf import settings

from accounts import credential_v1

from . import secrets as stored_secrets

# Raise when the payload, its precision or the disclosed handling widens.
POLICY_VERSION = 1

_DISCLOSURE = (
    ("destination", "ORIGIN"),
    ("operator_name", "OPERATOR_NAME"),
    ("hosting_region", "HOSTING_REGION"),
    ("privacy_contact", "PRIVACY_CONTACT"),
)


def origin() -> str:
    return settings.INSTALLATION_REPORTING["ORIGIN"]


def disclosure() -> dict:
    return {
        "policy_version": POLICY_VERSION,
        **{field: settings.INSTALLATION_REPORTING[key] for field, key in _DISCLOSURE},
    }


def _is_bare_https_origin(value: str) -> bool:
    try:
        parsed = urlsplit(value)
        parsed.port  # noqa: B018 - raises for a malformed port.
    except ValueError:
        return False
    return bool(parsed.hostname) and "@" not in parsed.netloc and value == f"https://{parsed.netloc}"


def is_configured() -> bool:
    values = settings.INSTALLATION_REPORTING
    return all(values[key] for _, key in _DISCLOSURE) and _is_bare_https_origin(values["ORIGIN"])


def _keys_available(row) -> bool:
    try:
        ring = credential_v1.keyring()
        if row is not None and row.secret_ciphertext:
            stored_secrets.read(row, ring)
    except credential_v1.CredentialError:
        return False
    return True


def blockers(row) -> list[str]:
    """``row`` may be None (no state yet). Order matches the API type."""
    found = []
    if settings.INSTALLATION_REPORTING_HARD_OFF:
        found.append("hard_off")
    if not is_configured():
        found.append("not_configured")
    if not _keys_available(row):
        found.append("keys_unavailable")
    if row is not None and row.installation_id:
        if row.policy_version != POLICY_VERSION:
            found.append("policy_changed")
        if row.destination != origin():
            found.append("destination_changed")
    return found


def traffic_blockers(row, operation: str) -> list[str]:
    """Deletion continues after a policy change; nothing else does."""
    found = blockers(row)
    if operation == "delete":
        found = [blocker for blocker in found if blocker != "policy_changed"]
    return found
