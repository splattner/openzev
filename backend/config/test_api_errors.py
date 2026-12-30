import pytest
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

    for path, success, errors in [
        ("token/", "200", ["401", "429", "503"]),
        ("token/mfa/", "200", ["429", "503"]),
        ("me/mfa/totp/", "200", ["503"]),
        ("me/mfa/totp/confirm/", "200", ["503"]),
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
