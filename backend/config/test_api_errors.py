import pytest
from django.conf import settings
from drf_spectacular.generators import SchemaGenerator
from rest_framework.exceptions import AuthenticationFailed, Throttled, ValidationError

from config.api_errors import api_exception_handler


def test_throttled_wait_matches_rounded_retry_after():
    response = api_exception_handler(Throttled(wait=1.2), {})
    assert response["Retry-After"] == "2"
    assert response.data["params"] == {"wait_seconds": 2}


def test_legacy_validation_errors_keep_their_field_shape():
    response = api_exception_handler(ValidationError({"email": ["Required."]}), {})
    assert response.status_code == 400
    assert response.data == {"email": ["Required."]}


def test_unhandled_exceptions_still_propagate():
    assert api_exception_handler(ValueError("Unexpected"), {}) is None


@pytest.mark.parametrize("code", ["no_active_account", "token_not_valid"])
def test_other_authentication_failures_keep_their_detail(code):
    response = api_exception_handler(AuthenticationFailed("Token rejected.", code=code), {})
    assert response.status_code == 401
    assert response.data == {"detail": "Token rejected."}


@pytest.mark.parametrize("wait", [None, 0])
def test_throttled_without_a_wait_omits_retry_parameters(wait):
    response = api_exception_handler(Throttled(wait=wait), {})
    assert response.status_code == 429
    assert response.data["code"] == "throttled"
    assert "params" not in response.data
    assert "Retry-After" not in response


def test_openapi_documents_coded_auth_errors(db):
    schema = SchemaGenerator().get_schema(public=True)

    def response_schema(response):
        body = response["content"]["application/json"]["schema"]
        if "$ref" in body:
            return schema["components"]["schemas"][body["$ref"].split("/")[-1]]
        return body

    rejection = response_schema(schema["paths"]["/api/v1/auth/token/refresh/"]["post"]["responses"]["401"])
    assert rejection["required"] == ["detail"]
    assert rejection["properties"]["code"]["type"] == "string"
    for path, success, errors in [
        ("token/", "200", ["401", "429", "503"]),
        ("token/mfa/", "200", ["429", "503"]),
        ("me/mfa/totp/", "200", ["403", "429", "503"]),
        ("me/mfa/totp/confirm/", "200", ["429", "503"]),
        ("me/mfa/recovery-codes/", "200", ["429"]),
        ("me/passkeys/register/begin/", "200", ["429"]),
        ("me/passkeys/register/complete/", "201", ["429"]),
        ("register/", "201", ["429", "503"]),
    ]:
        responses = schema["paths"]["/api/v1/auth/" + path]["post"]["responses"]
        assert response_schema(responses[success])["type"] == "object"
        for status in errors:
            envelope = response_schema(responses[status])
            assert set(envelope["required"]) == {"code", "detail"}
            fields = envelope["properties"]
            assert fields["code"]["type"] == fields["detail"]["type"] == "string"
            assert fields["params"]["type"] == "object"


def test_openapi_documents_anonymous_sign_in_csrf(db):
    schema = SchemaGenerator().get_schema(public=True)
    paths = schema["paths"]
    assert "200" in paths["/api/v1/auth/csrf/"]["get"]["responses"]
    for path, fields in {
        "auth/token/": {"email", "password"},
        "auth/token/mfa/": {"mfa_token", "code"},
        "auth/verify-email/": {"token"},
        "auth/passkeys/authenticate/begin/": {"email"},
        "auth/passkeys/authenticate/complete/": {"credential"},
        "auth/oauth/login/{provider_slug}/": set(),
        "auth/oauth/token-exchange/": {"code"},
        "public/magic-link/consume/": {"token"},
        "public/onboarding/consume/": {"prefix", "s"},
    }.items():
        operation = paths["/api/v1/" + path]["post"]
        assert not operation.get("security")
        denial = operation["responses"]["403"]["content"]["application/json"]["schema"]
        envelope = schema["components"]["schemas"][denial["$ref"].split("/")[-1]]
        assert envelope["required"] == ["detail"]
        assert "csrf_failed" in envelope["properties"]["code"]["description"]
        required = {(p["in"], p["name"]) for p in operation["parameters"] if p.get("required")}
        assert {("cookie", settings.CSRF_COOKIE_NAME), ("header", "X-CSRFToken")} <= required
        assert operation["requestBody"]["required"] is True
        content = operation["requestBody"]["content"]
        assert set(content) == {"application/json"}
        body = content["application/json"]["schema"]
        if "$ref" in body:
            body = schema["components"]["schemas"][body["$ref"].split("/")[-1]]
        assert body["type"] == "object"
        assert fields <= set(body.get("properties", {}))
    assert "cookie" in paths["/api/v1/auth/oauth/token-exchange/"]["post"]["description"]
