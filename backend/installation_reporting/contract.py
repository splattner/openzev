"""The version 1 wire contract: the JSON Schemas plus the rules they cannot express."""

import json
from functools import cache

from django.conf import settings
from jsonschema import Draft202012Validator

DIRECTORY = settings.BASE_DIR / "contracts" / "installation_reporting" / "v1"
MAX_BYTES = 2048


class ContractError(ValueError):
    """The body does not meet the contract. The message never echoes it."""


@cache
def validator(kind: str) -> Draft202012Validator:
    return Draft202012Validator(json.loads((DIRECTORY / f"{kind}.schema.json").read_text(encoding="utf-8")))


def _unique_keys(pairs):
    if len({key for key, _ in pairs}) != len(pairs):
        raise ContractError("duplicate key")
    return dict(pairs)


def _reject_constant(_):
    raise ContractError("not a JSON number")


def check(kind: str, raw: bytes) -> dict:
    """Parse and validate a ``registration`` or ``report`` body."""
    if len(raw) > MAX_BYTES:
        raise ContractError("too large")
    try:
        body = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys, parse_constant=_reject_constant)
    except ContractError:
        raise
    except (ValueError, RecursionError):
        raise ContractError("not JSON") from None
    if not validator(kind).is_valid(body):
        raise ContractError("schema")
    integers = [key for key in body if key == "schema_version" or key.startswith(("zevs_", "participations_"))]
    if any(type(body[key]) is not int for key in integers):
        raise ContractError("not an integer literal")
    if kind == "report" and (
        body["zevs_enabled"] > body["zevs_total"]
        or body["participations_current"] > body["participations_total"]
        or (not body["zevs_enabled"] and body["participations_current"])
    ):
        raise ContractError("inconsistent counts")
    return body


def encode(body: dict) -> bytes:
    """Stable bytes, so a resent report is identical after a database round trip."""
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
