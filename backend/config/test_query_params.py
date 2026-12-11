from uuid import UUID

import pytest
from rest_framework.exceptions import ValidationError

from .query_params import parse_optional_uuid


@pytest.mark.parametrize("raw", [None, ""])
def test_optional_uuid_accepts_absent_values(raw):
    assert parse_optional_uuid(raw, "zev_id") is None


def test_optional_uuid_accepts_a_string_or_uuid():
    value = UUID(int=0)
    assert parse_optional_uuid(str(value), "zev_id") == value
    assert parse_optional_uuid(value, "zev_id") == value


@pytest.mark.parametrize("raw", ["abc", " ", "0"])
def test_optional_uuid_rejects_malformed_values(raw):
    with pytest.raises(ValidationError) as error:
        parse_optional_uuid(raw, "zev_id")
    assert error.value.detail == {"zev_id": ["Must be a valid UUID."]}
