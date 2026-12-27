"""Synthetic canonical inputs only. No assumptions about a future BFE file."""

import subprocess
import sys
from collections import Counter
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from tariffs.dynamic.bfe_market_price import quarter_points, quarter_window
from tariffs.dynamic.testdata.market_prices import BOUNDARIES, synthetic_quarter
from tariffs.dynamic.vse_v1 import DynamicTariffResponseError

ZURICH = ZoneInfo("Europe/Zurich")


@pytest.mark.parametrize(("quarter", "count"), [(1, 8636), (2, 8736), (3, 8832), (4, 8836)])
def test_full_quarter_in_utc_even_if_decoded_out_of_order(quarter, count):
    points = quarter_points(year=2027, quarter=quarter, intervals=reversed(synthetic_quarter(quarter)))
    assert len(points) == count
    assert (points[0].valid_from, points[-1].valid_to) == BOUNDARIES[quarter - 1:quarter + 1]
    assert all(a.valid_to == b.valid_from for a, b in zip(points, points[1:]))
    assert all(p.valid_to - p.valid_from == timedelta(minutes=15) for p in points)
    assert [p.price_chf_per_kwh for p in points[:3]] == [Decimal("-0.03875"), Decimal(0), Decimal("0.02350")]
    local = [p.valid_from.astimezone(ZURICH) for p in points]
    counts = Counter(ts.date() for ts in local)
    if quarter == 1:
        assert counts[date(2027, 3, 28)] == 92
    if quarter == 4:
        assert counts[date(2027, 10, 31)] == 100
        assert [ts.fold for ts in local if ts.date() == date(2027, 10, 31) and ts.hour == 2] == [0] * 4 + [1] * 4


def test_offline_rehearsal_runs_without_installed_packages_and_reports_dst():
    report = subprocess.run(
        [sys.executable, "-ES", "-m", "tariffs.dynamic.testdata.market_prices"],
        cwd=Path(__file__).resolve().parents[1], check=True, capture_output=True, text=True,
    ).stdout
    assert "SYNTHETIC" in report
    assert "2027-03-28 Europe/Zurich  92 intervals" in report
    assert "2027-10-31 Europe/Zurich  100 intervals" in report
    assert "-0.03875 to 0.09120 CHF/kWh" in report


@pytest.mark.parametrize(("year", "quarter"), [(2026, 4), (2027, 0), (2027, 5), (2027, True), (9999, 4)])
def test_requires_an_explicit_supported_quarter(year, quarter):
    with pytest.raises(DynamicTariffResponseError):
        quarter_window(year, quarter)


@pytest.fixture(scope="module")
def q1():
    return synthetic_quarter(1)


@pytest.mark.parametrize("change", [
    lambda rows: [],
    lambda rows: rows[1:],
    lambda rows: rows[:-1],
    lambda rows: rows[:100] + rows[101:],
    lambda rows: rows + [rows[-1]],
    lambda rows: [rows[0], rows[0], *rows[2:]],  # same count, duplicate and a gap
    lambda rows: [replace(rows[0], price=Decimal("1")), *rows],
    lambda rows: rows + synthetic_quarter(2)[:1],
])
def test_incomplete_duplicate_or_extra_intervals_are_not_repaired(q1, change):
    with pytest.raises(DynamicTariffResponseError) as error:
        quarter_points(year=2027, quarter=1, intervals=change(q1))
    assert error.value.code == "bfe_market_coverage"


@pytest.mark.parametrize("change", [
    lambda p: replace(p, valid_from=p.valid_from.replace(tzinfo=None)),
    lambda p: replace(p, valid_to=p.valid_to.replace(tzinfo=None)),
    lambda p: replace(p, valid_from=p.valid_from + timedelta(seconds=1), valid_to=p.valid_to + timedelta(seconds=1)),
    lambda p: replace(p, valid_to=p.valid_to + timedelta(microseconds=1)),
    lambda p: replace(p, valid_to=p.valid_from),
    lambda p: replace(p, valid_to=p.valid_from + timedelta(hours=1)),
    lambda p: replace(p, valid_to=p.valid_from + timedelta(minutes=5)),
])
def test_off_grid_ambiguous_or_overlapping_bounds_are_rejected(q1, change):
    with pytest.raises(DynamicTariffResponseError) as error:
        quarter_points(year=2027, quarter=1, intervals=[change(q1[0]), *q1[1:]])
    assert error.value.code == "bfe_market_coverage"


def test_a_repeated_wall_clock_label_needs_a_resolved_utc_instant():
    rows = synthetic_quarter(4)
    index = next(i for i, row in enumerate(rows) if row.valid_from == datetime(2027, 10, 31, 0, tzinfo=UTC))
    # Both instants read 02:00 in Zurich. They can carry different prices.
    rows[index + 4] = replace(rows[index + 4], price=Decimal("17.10"))
    points = quarter_points(year=2027, quarter=4, intervals=rows)
    assert points[index].price_chf_per_kwh == Decimal("-0.03875")
    assert points[index + 4].price_chf_per_kwh == Decimal("0.01710")
    rows[index] = replace(rows[index], valid_from=datetime(2027, 10, 31, 2, tzinfo=ZURICH))
    with pytest.raises(DynamicTariffResponseError, match="UTC bounds"):
        quarter_points(year=2027, quarter=4, intervals=rows)


@pytest.mark.parametrize("fields", [
    {"price": Decimal("NaN")}, {"price": Decimal("sNaN")}, {"price": Decimal("Infinity")},
    {"price": Decimal("-Infinity")}, {"price": Decimal("12.345")}, {"price": Decimal("-1000000")},
    {"price": Decimal("10.000000000000000000000000000000001")}, {"price": Decimal("1E-10000")},
    {"price": 0.5}, {"price": "sensitive"}, {"unit": "EUR/MWh"}, {"unit": "CHF/kWh"}, {"unit": "sensitive"},
])
def test_prices_must_fit_exactly_and_diagnostics_exclude_raw_values(q1, fields):
    with pytest.raises(DynamicTariffResponseError) as error:
        quarter_points(year=2027, quarter=1, intervals=[replace(q1[0], **fields), *q1[1:]])
    assert error.value.code == "bfe_market_price_invalid"
    assert error.value.params == {}
    assert "sensitive" not in str(error.value)


def test_exact_conversion_is_independent_of_caller_precision(q1):
    rows = [replace(q1[0], price=Decimal("-999999.9900")), *q1[1:]]
    with localcontext() as context:
        context.prec = 3
        points = quarter_points(year=2027, quarter=1, intervals=rows)
    assert points[0].price_chf_per_kwh == Decimal("-999.99999")
