"""Coded API errors and DRF retry delays."""
from rest_framework import serializers
from rest_framework.exceptions import APIException, Throttled
from rest_framework.views import exception_handler

from accounts.credential_v1 import CredentialError


class ApiErrorSerializer(serializers.Serializer):
    """API error with a code and fallback message."""

    code = serializers.CharField()
    detail = serializers.CharField()
    params = serializers.DictField(required=False)


class CredentialsUnavailable(APIException):
    status_code = 503


def api_exception_handler(exc, context):
    from accounts.privileged_mfa import PrivilegedMfaRequired

    if isinstance(exc, PrivilegedMfaRequired):
        exc.record_denial(context["request"])
    if isinstance(exc, CredentialError):
        exc = CredentialsUnavailable({
            "code": "credentials_unavailable",
            "detail": "Stored credentials are unavailable. Contact the administrator.",
        })
    response = exception_handler(exc, context)
    if response is not None and isinstance(exc, Throttled) and isinstance(exc.detail, str):
        response.data["code"] = "throttled"
        # DRF rounds the wait up to whole seconds for Retry-After.
        if exc.wait is not None and exc.wait > 0:
            response.data["params"] = {"wait_seconds": exc.wait}
    return response
