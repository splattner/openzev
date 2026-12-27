"""Shared constants for the audit app.

``REQUEST_ID_PATTERN`` lives here — rather than in the middleware — so both
the request boundary (``audit.middleware``) and the service boundary
(``audit.services``) can validate request IDs without one importing the other.
"""

import re

# Accept bounded request IDs only; anything else gets a server UUID.
REQUEST_ID_PATTERN = re.compile(r"[A-Za-z0-9._:-]{1,64}")

# Shared by audit metadata and operational log fields.
SENSITIVE_KEYS = {
    "password",
    "initial_password_hash",
    "temporary_password",
    "generated_password",
    "user_password",
    "token",
    "access_token",
    "refresh",
    "access",
    "client_secret",
    "code_verifier",
    "client_secret_encrypted",
    "secret",
    "secret_encrypted",
    "credential_encryption_keys",
    "token_hash",
    "code_hash",
    "state_hash",
    "onboarding_url",
    "link_url",
    "secret_key",
    "email_host_password",
    "authorization",
    "api_key",
    "api_key_value",
    "push_token",
    "refresh_token",
}
