"""The offline check end to end. Without a database mark any query fails the test."""

import gzip
import json
import socket
from datetime import date
from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from testing.leg import AREA, COMMUNITY, DAY, RECEIVER, SENDER, c40_block, c40_file, c40_member, point

C1, C2, C3, P1 = map(point, range(1, 5))
MEMBERS = ((C1, "consumption"), (C2, "consumption"), (P1, "production"))


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("network")

    monkeypatch.setattr(socket, "socket", refuse)


def split(**options):
    """6 and 4 kWh consumed, 5 kWh produced."""
    return [
        *c40_member(C1, "consumption", "6", "3", "3", **options),
        *c40_member(C2, "consumption", "4", "2", "2", **options),
        *c40_member(P1, "production", "5", "5", "0", **options),
    ]


def aggregate(local="5", **options):
    return [
        *c40_member(AREA, "consumption", "10", local, "5", **options),
        *c40_member(AREA, "production", "5", "5", "0", **options),
    ]


@pytest.fixture
def check(tmp_path):
    def run(*files, members=MEMBERS, first=DAY, last=DAY, **fields):
        roster = tmp_path / "roster.json"
        roster.write_text(json.dumps({
            "community_id": COMMUNITY, "community_type": "CT01", "sender": SENDER, "receiver": RECEIVER,
            "grid_area": AREA, "first": str(first), "last": str(last),
            "points": [{"label": f"M{n}", "source": source, "direction": direction}
                       for n, (source, direction) in enumerate(members, 1)],
            **fields,
        }))
        paths = []
        for n, data in enumerate(files):
            paths.append(tmp_path / f"private-name-{n}.xml")
            paths[-1].write_bytes(data)
        out = StringIO()
        try:
            call_command("leg_delivery_check", *paths, roster=roster, stdout=out)
            error = ""
        except CommandError as exc:
            error = str(exc)
        text = out.getvalue() + error
        for secret in (C1, C2, P1, AREA, SENDER, RECEIVER, "synthetic-1", "private-name", "<"):
            assert secret not in text
        return text, error
    return run


def test_clean_month(check):
    month = dict(first=date(2026, 11, 1), last=date(2026, 11, 30))
    text, error = check(
        gzip.compress(c40_file(split(**month), **month)),
        c40_file(aggregate(**month), root="AggregatedMeteredData_13", document="synthetic-2", **month),
        **month,
    )
    assert not error, text
    assert "ValidatedMeteredData_16 (E66 1p6), C40, MDR to CEM, status 9 (original)" in text
    assert "AggregatedMeteredData_13 (E31 1p3), C40, DEA to CEM" in text
    assert "(one Swiss month), created 57.0 hours after its end" in text
    assert "Points: 3 of 3 delivered" in text
    assert "Balances: 2880 of 2880 intervals complete" in text
    assert "consumption in kWh: total 28800.000, local 14400.000, residual 14400.000" in text
    assert "E31 consumption in kWh: total 28800.000, local 14400.000, residual 14400.000" in text
    assert "E31 local consumption: 2880 exact, 0 within the bound, 0 outside" in text
    assert "- Purpose. No schema field names a monthly run." in text
    assert "This approves nothing." in text


@pytest.mark.parametrize("day, count", [(date(2027, 3, 28), 92), (date(2026, 10, 25), 100)])
def test_clock_change(check, day, count):
    options = dict(first=day, last=day)
    text, error = check(c40_file(split(**options), created="2027-04-01T08:00:00Z", **options), **options)
    assert not error, text
    assert f"(one Swiss day, {count} intervals)" in text and f"{count} of {count} intervals complete" in text


def test_balanced_shortfall(check):
    text, error = check(c40_file([
        *c40_member(C1, "consumption", "10", "4", "6"), *c40_member(P1, "production", "8", "4", "4"),
    ]), members=(MEMBERS[0], MEMBERS[2]))
    assert "leg_balance_mismatch" in error
    assert "exchange consumption fails in 96 intervals, first at 2026-11-03T00:00+01:00 by -4000.000 Wh" in text
    assert "sides: 96 exact" in text


def test_wrong_proportion(check):
    text, error = check(c40_file([
        *c40_member(C1, "consumption", "6", "4", "2"), *c40_member(C2, "consumption", "4", "1", "3"),
        *c40_member(P1, "production", "5", "5", "0"),
    ]))
    assert "leg_balance_mismatch" in error
    assert "share consumption fails in 96 intervals for M1, M2" in text and "exchange consumption: 96 exact" in text


def test_three_thirds(check):
    blocks = [row for source in (C1, C2, C3) for row in c40_member(source, "consumption", "1", "0.333", "0.667")]
    text, error = check(
        c40_file([*blocks, *c40_member(P1, "production", "1", "1", "0")]),
        c40_file([
            *c40_member(AREA, "consumption", "3", "1", "2"),
            *c40_member(AREA, "production", "1", "1", "0"),
        ], root="AggregatedMeteredData_13", document="synthetic-2"),
        members=((C1, "consumption"), (C2, "consumption"), (C3, "consumption"), (P1, "production")),
    )
    assert not error, text
    assert "share consumption: 0 exact, 288 within the bound, 0 outside" in text
    assert "Deviation -0.333 to +0.000 Wh, mean -0.333, sum -96.000. Sizes in Wh: up to 0.5: 288" in text
    assert "INFO leg_rounding_difference" in text
    assert "consumption in kWh: total 288.000, local 95.904, residual 192.096" in text
    assert "E31 consumption in kWh: total 288.000, local 96.000, residual 192.000" in text
    assert "E31 local minus E66: +96 Wh, within the accumulated bound of 192.0 Wh" in text


@pytest.mark.parametrize("positions, found", [
    ([n for n in range(1, 97) if n != 5], "1 intervals missing"),
    ([*range(1, 97), 5], "1 intervals delivered more than once"),
])
def test_missing_and_repeated_slot(check, positions, found):
    blocks = split()
    blocks[1] = c40_block(C1, "consumption", "local", "3", positions=positions)
    text, error = check(c40_file(blocks))
    assert "leg_coverage_gap" in error
    assert f"M1 consumption local: {found}, first at 2026-11-03T01:00+01:00." in text
    assert "95 of 96 intervals complete" in text and "in kWh" not in text


def test_split_and_overlapping_files(check):
    blocks = split()
    text, error = check(c40_file(blocks[:3]), c40_file(blocks[3:], document="synthetic-2"))
    assert not error, text
    text, error = check(c40_file(blocks), c40_file(blocks[:1], document="synthetic-2", status="5"))
    assert "M1 consumption total: 96 intervals delivered more than once" in text and "0 of 96 intervals" in text
    assert "leg_coverage_gap" in error and "in kWh" not in text
    text, error = check(c40_file(blocks), c40_file(blocks[:3]))
    assert "leg_document_conflict" in error
    text, error = check(c40_file(blocks), c40_file(blocks))
    assert not error and "Repeats an earlier file" in text


def test_foreign_last_block(check):
    foreign = c40_block(C3, "consumption", "total", "1", community="987654-OTHER1")
    text, error = check(c40_file([*split(), foreign]))
    assert "PROBLEM routing: File 1 refused. 1 of 10 blocks name another community" in text and "routing" in error
    assert "OTHER1" not in text and "Balances" not in text


def test_unknown_and_absent_point(check):
    text, error = check(c40_file([*split()[3:], *c40_member(C3, "consumption", "1", "0", "1")]))
    assert "leg_mapping_missing: 1 delivered points are not in the roster" in text
    assert "M1 consumption: total is missing" in text and "Balances:" not in text


def test_quality(check):
    blocks = split()
    blocks[0] = c40_block(C1, "consumption", "total", "6", conditions={1: "56"})
    text, error = check(c40_file(blocks))
    assert not error and "E66 quality: 56 on 1 values." in text
    blocks[3] = c40_block(C2, "consumption", "total", "4", conditions={1: "21", 2: "21"})
    text, error = check(c40_file(blocks))
    assert "leg_quality_unfit" in error and "E66 quality 21 at M2." in text


@pytest.mark.parametrize("index, position", [(None, None), (0, 2), (1, 1), (3, 1), (0, 1)])
def test_aggregate_quality(check, index, position):
    members, totals = split(), aggregate()
    members[0] = c40_block(C1, "consumption", "total", "6", conditions={1: "56"})
    if index is not None:
        direction, product, value = {
            0: ("consumption", "total", "10"), 1: ("consumption", "local", "5"), 3: ("production", "total", "5"),
        }[index]
        totals[index] = c40_block(AREA, direction, product, value, conditions={position: "56"})
    text, error = check(
        c40_file(members), c40_file(totals, root="AggregatedMeteredData_13", document="synthetic-2"))
    if (index, position) == (0, 1):
        assert not error, text
    else:
        assert "leg_quality_unfit" in error
        assert "E31 consumption total reports better quality than its contributors" in text
        assert "first at 2026-11-03T00:00+01:00" in text


def test_rejected_aggregate_withholds_totals(check):
    invalid = c40_file(aggregate(), root="AggregatedMeteredData_13", document="synthetic-2", status="1")
    text, error = check(c40_file(split()), invalid)
    assert "leg_format_invalid" in error
    assert "E31: none" not in text and "in kWh" not in text and "final totals withheld" in text


def test_aggregate_gap_withholds_totals(check):
    blocks = aggregate()
    blocks[1] = c40_block(AREA, "consumption", "local", "5", positions=range(1, 96))
    text, error = check(
        c40_file(split()), c40_file(blocks, root="AggregatedMeteredData_13", document="synthetic-2"))
    assert "leg_coverage_gap" in error
    assert "95 of 96 intervals complete" in text and "in kWh" not in text


def test_aggregate_mismatch(check):
    text, error = check(
        c40_file(split()), c40_file(aggregate(local="4"), root="AggregatedMeteredData_13", document="synthetic-2"))
    assert "leg_balance_mismatch" in error
    assert "E31 local consumption fails in 96 intervals, first at 2026-11-03T00:00+01:00 by -1000.000 Wh" in text
    assert "E31 local minus E66: -96000 Wh, outside the accumulated bound of 144.0 Wh" in text


def test_other_party_or_area(check):
    text, _ = check(c40_file(split()).replace(b"SENDER-TEST-1", b"SENDER-TEST-2"))
    assert "PROBLEM wrong_route: File 1 refused." in text and "Balances" not in text
    text, _ = check(
        c40_file(split()), c40_file(aggregate(), root="AggregatedMeteredData_13", document="synthetic-2"), grid_area="")
    assert "PROBLEM routing: File 2 refused. Its grid areas differ from the roster." in text
    assert "E31: none" not in text and "in kWh" not in text and "final totals withheld" in text


def test_edition_window(check):
    text, error = check(c40_file(split(), root="ValidatedMeteredData"))
    assert "edition 2p0 was not valid at creation" in text and "wrong_edition" in error


def test_creation_outside_swiss_calendar(check):
    # This instant fits in UTC but falls on 1 January 10000 in Zurich.
    text, error = check(c40_file(split(), created="9999-12-31T23:00:00Z"))
    assert "leg_format_invalid" in error
    assert "File 1 refused. Date out of range in Swiss time." in text
    assert "in kWh" not in text


@pytest.mark.parametrize("before, after, code", [
    (b"<ValidatedMeteredData_16 ", b"<!DOCTYPE x [<!ENTITY a 'b'>]><ValidatedMeteredData_16 ", "invalid_xml"),
    (b"</ValidatedMeteredData_16>", b"", "invalid_xml"),
    (b"<Unit>MIN", b"<Unit>XXX", "invalid_schema"),
    (b"<Status>9", b"<Status>1", "invalid_envelope"),
])
def test_unsafe_xml(check, before, after, code):
    data = c40_file(split())
    assert before in data
    text, error = check(data.replace(before, after))
    assert f"File 1 refused with {code}." in text and "leg_format_invalid" in error


@pytest.mark.parametrize("fields, named", [
    ({"community_id": "secret"}, "community_id"), ({"extra": 1}, "fields"), ({"points": []}, "points"),
    ({"points": [{"label": "M1", "source": "secret", "direction": "consumption"}]}, "points[0].source"),
    ({"last": "2027-01-31"}, "last"),
    ({"first": date.min, "last": date.min}, "first"),
    ({"first": date.max, "last": date.max}, "last"),
])
def test_roster_refusal(check, fields, named):
    _, error = check(c40_file(split()), **fields)
    assert error == f"Roster refused. Check {named}."
