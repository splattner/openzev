"""The installation credential and invitation, encrypted with the ADR 0066 ring.

The authenticated context binds them to the installation ID and destination
(``accounts.credential_v1``).
"""

import json
import secrets

from accounts import credential_v1, stored_credentials


def new_credential() -> str:
    return secrets.token_urlsafe(32)


def write(row, *, credential: str, invitation: str | None = None) -> None:
    value = {"credential": credential}
    if invitation:
        value["invitation"] = invitation
    row.secret_ciphertext = stored_credentials.encrypt(row, json.dumps(value, separators=(",", ":")))


def read(row, ring=None) -> dict:
    """Raise ``CredentialError`` if the keys cannot open the ciphertext."""
    return json.loads(credential_v1.decrypt(row, row.secret_ciphertext, ring or credential_v1.keyring()))
