from datetime import date
from uuid import UUID

import pytest
from rest_framework.exceptions import ValidationError

from .query_params import parse_limit, parse_optional_date, parse_optional_uuid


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


@pytest.mark.parametrize("raw, expected", [(None, None), ("", None), ("2026-02-28", date(2026, 2, 28))])
def test_optional_date_accepts_absent_and_real_dates(raw, expected):
    assert parse_optional_date(raw, "date_from") == expected


@pytest.mark.parametrize("raw", ["abc", " ", "28.02.2026", "2026-02-30"])
def test_optional_date_rejects_malformed_and_impossible_dates(raw):
    with pytest.raises(ValidationError) as error:
        parse_optional_date(raw, "date_from")
    assert error.value.detail == {"date_from": ["Must be a valid date (YYYY-MM-DD)."]}


@pytest.mark.parametrize("raw, expected", [
    (None, 25), ("", 25), ("junk", 25), ("7", 7), ("0", 1), ("-3", 1), ("1000", 100),
])
def test_limit_is_clamped_and_falls_back_to_the_default(raw, expected):
    assert parse_limit(raw, default=25) == expected
