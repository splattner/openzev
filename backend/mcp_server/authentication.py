"""Authenticate MCP clients with API keys (MCP server spec §§3, 7).

Reuse ``ApiKeyAuthentication`` for expiry, revocation, account status and
usage tracking. Support ``Bearer`` for clients that cannot send ``Api-Key``.
MCP uses POST for every tool, so enforce read access per tool instead of
applying the accounts URL allowlist and HTTP method check.
"""

from __future__ import annotations

from rest_framework import exceptions
from rest_framework.authentication import get_authorization_header

from accounts.api_keys import touch_last_used
from accounts.authentication import ApiKeyAuthentication
from audit.models import AuditEventSource


class McpApiKeyAuthentication(ApiKeyAuthentication):
    """``Authorization: Api-Key ozv_…`` or ``Authorization: Bearer ozv_…``."""

    def authenticate(self, request):
        auth_header = get_authorization_header(request).split()
        if not auth_header:
            return None
        scheme = auth_header[0].lower()
        if scheme not in (b"api-key", b"bearer"):
            return None
        if len(auth_header) != 2:
            raise exceptions.AuthenticationFailed(
                "Invalid Authorization header. Expected '<scheme> <key>'."
            )

        try:
            raw_key = auth_header[1].decode("utf-8")
        except UnicodeError:
            raise exceptions.AuthenticationFailed("Invalid Authorization header encoding.")

        api_key = self._resolve_key(raw_key)
        user = api_key.user

        if not user.is_active:
            raise exceptions.AuthenticationFailed("User inactive or deleted.")

        self._mark_request(request, api_key)
        touch_last_used(api_key)
        return user, api_key

    def authenticate_header(self, request):
        return 'Bearer realm="openzev-mcp"'

    def _mark_request(self, request, api_key) -> None:
        """Label the request as MCP traffic, skipping the base class's
        ``_enforce_scope`` (accounts allow-list + read-only-by-method check).
        """
        request.audit_source = AuditEventSource.MCP
        request.api_key = api_key
        underlying = getattr(request, "_request", None)
        if underlying is not None:
            underlying.audit_source = AuditEventSource.MCP
            underlying.api_key = api_key
