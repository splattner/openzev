from functools import cache

import yaml
from django.conf import settings
from jsonschema import Draft202012Validator, FormatChecker


@cache
def openapi_snapshot():
    return yaml.safe_load((settings.BASE_DIR / "openapi.yaml").read_text(encoding="utf-8"))


def snapshot_validator(schema):
    return Draft202012Validator(
        {**schema, "components": openapi_snapshot()["components"]}, format_checker=FormatChecker(),
    )


def json_request_validator(path, method="post"):
    operation = openapi_snapshot()["paths"][path][method]
    content = operation["requestBody"]["content"]
    if "application/json" not in content:
        raise ValueError(f"{method.upper()} {path} has no JSON request body")
    return snapshot_validator(content["application/json"]["schema"])


def validate_json_response(response, *, path=None):
    """Use the actual method and status. Supply the path template for detail routes."""
    request = response.wsgi_request
    operation = openapi_snapshot()["paths"][path or request.path_info][request.method.lower()]
    content = operation["responses"][str(response.status_code)]["content"]
    snapshot_validator(content["application/json"]["schema"]).validate(response.json())
