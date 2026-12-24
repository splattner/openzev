"""Parse query values before they reach typed ORM lookups."""

from datetime import date
from uuid import UUID

from django.utils.dateparse import parse_date
from rest_framework.exceptions import ValidationError


def parse_optional_uuid(raw: str | UUID | None, field_name: str) -> UUID | None:
    """Treat an omitted or empty filter as absent and reject malformed UUIDs."""
    if not raw:
        return None
    try:
        return UUID(str(raw))
    except ValueError:
        raise ValidationError({field_name: ["Must be a valid UUID."]}) from None


def parse_optional_date(raw: str | None, field_name: str) -> date | None:
    """Treat an omitted or empty bound as absent and reject malformed or impossible dates."""
    if not raw:
        return None
    try:
        parsed = parse_date(raw)
    except (TypeError, ValueError):
        parsed = None
    if parsed is None:
        raise ValidationError({field_name: ["Must be a valid date (YYYY-MM-DD)."]})
    return parsed


def parse_limit(raw: str | None, *, default: int, maximum: int = 100) -> int:
    """How many rows to list: at least one, at most ``maximum``, ``default`` unless a number is given."""
    try:
        return max(1, min(int(raw), maximum))
    except (TypeError, ValueError):
        return default
