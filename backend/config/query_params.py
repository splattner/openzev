"""Parse query values before they reach typed ORM lookups."""

from uuid import UUID

from rest_framework.exceptions import ValidationError


def parse_optional_uuid(raw: str | UUID | None, field_name: str) -> UUID | None:
    """Treat an omitted or empty filter as absent and reject malformed UUIDs."""
    if not raw:
        return None
    try:
        return UUID(str(raw))
    except ValueError:
        raise ValidationError({field_name: ["Must be a valid UUID."]}) from None
