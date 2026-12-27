"""drf-spectacular extensions.

Without these, the schema generator sees a bare ``BaseAuthentication`` subclass
and emits nothing — so ``/api/schema/`` would document every endpoint while
telling a reader nothing about how to authenticate against it.
"""

from django.conf import settings
from drf_spectacular.extensions import OpenApiAuthenticationExtension
from drf_spectacular.openapi import AutoSchema
from drf_spectacular.utils import OpenApiParameter, extend_schema

from rest_framework import serializers

from config.api_errors import ApiErrorSerializer


class RequiredJsonBody(AutoSchema):
    """Initiation accepts {}, but clients still need to send JSON."""

    def get_operation(self, *args, **kwargs):
        operation = super().get_operation(*args, **kwargs)
        if operation and "requestBody" in operation:
            operation["requestBody"]["required"] = True
        return operation


class SignInDeniedSerializer(ApiErrorSerializer):
    # Authentication can reject a request before the CSRF permission runs.
    code = serializers.CharField(required=False, help_text="csrf_failed for CSRF rejections.")


def sign_in_schema(**kwargs):
    """SignInCsrf allows anonymous callers, with the bootstrap cookie and header."""
    responses = kwargs.pop("responses", {200: dict})
    return extend_schema(
        auth=[],
        responses={**responses, 403: SignInDeniedSerializer, 415: dict},
        parameters=[
            OpenApiParameter(
                settings.CSRF_COOKIE_NAME, location=OpenApiParameter.COOKIE, required=True,
                description="Retain the cookie from GET /api/v1/auth/csrf/.",
            ),
            OpenApiParameter(
                "X-CSRFToken", location=OpenApiParameter.HEADER, required=True,
                description="Send the csrfToken returned by GET /api/v1/auth/csrf/.",
            ),
        ],
        **kwargs,
    )


class ApiKeyAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "accounts.authentication.ApiKeyAuthentication"
    name = "ApiKeyAuth"

    def get_security_definition(self, _auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": (
                "A personal API key, created under Account → API Keys.\n\n"
                "Send it as `Authorization: Api-Key ozv_<prefix>_<secret>`.\n\n"
                "A key acts with its owner's permissions. Read-only keys are "
                "refused on any method other than GET, HEAD and OPTIONS. "
                "Endpoints under `/auth/` that mint a session, change how the "
                "owner signs in, or manage keys are closed to key "
                "authentication entirely."
            ),
        }


class CookieJWTAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "accounts.authentication.CookieJWTAuthentication"
    match_subclasses = True
    name = "CookieJwtAuth"

    def get_security_definition(self, _auto_schema):
        return {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": (
                "The browser session uses the HttpOnly cookie `__Host-openzev_access` "
                "(`openzev_access` in debug). API clients can send `Authorization: Bearer <token>`."
            ),
        }
