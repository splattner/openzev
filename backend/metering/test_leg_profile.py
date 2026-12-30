"""One C40 block. No test here may touch the database."""

from datetime import date

import pytest

from metering.reception.envelope import InvalidEnvelope, read_envelope, validate_schema
from metering.settlement.profile import read_series
from testing.leg import AREA, c40_block, c40_file, point, slots


def series(block, root="ValidatedMeteredData_16", **options):
    header, parsed = read_envelope([c40_file([block], root=root, **options)])
    validate_schema(header, parsed)
    return read_series(parsed)


@pytest.mark.parametrize("root", ["ValidatedMeteredData_16", "ValidatedMeteredData"])
@pytest.mark.parametrize("direction", ["consumption", "production"])
def test_both_editions(root, direction):
    item = series(c40_block(point(1), direction, "local", "1.230", conditions={2: "56"}), root)
    assert (item.source, item.direction, item.product) == (point(1), direction, "local")
    assert item.volumes == dict.fromkeys(range(1, 97), 1230) and item.conditions == {2: "56"}
    assert not item.missing and not item.repeated


@pytest.mark.parametrize("root", ["AggregatedMeteredData_13", "AggregatedMeteredData"])
def test_aggregate(root):
    item = series(c40_block(AREA, "production", "residual", "0"), root)
    assert (item.source, item.direction, item.product) == (AREA, "production", "residual")
    assert set(item.volumes.values()) == {0}


@pytest.mark.parametrize("day, count", [
    (date(2027, 3, 28), 92), (date(2026, 11, 3), 96), (date(2026, 10, 25), 100),
])
def test_positions(day, count):
    assert slots(day, day) == count
    options = dict(first=day, last=day)
    complete = series(c40_block(point(1), "consumption", "total", "1", positions=range(1, count + 1), **options), **options)
    assert complete.count == count and not complete.missing
    with pytest.raises(InvalidEnvelope, match="invalid_position"):
        series(c40_block(point(1), "consumption", "total", "1", positions=[2, 1, *range(3, count + 1)],
                         **options), **options)
    short = series(c40_block(point(1), "consumption", "total", "1", positions=range(2, count), **options), **options)
    assert short.missing == [1, count] and not short.repeated
    twice = series(c40_block(
        point(1), "consumption", "total", "1", positions=[*range(1, count + 1), 7], **options), **options)
    assert twice.repeated == {7} and 7 not in twice.volumes and not twice.missing
    with pytest.raises(InvalidEnvelope, match="invalid_position"):
        series(c40_block(point(1), "consumption", "total", "1", positions=[count + 1], **options), **options)


@pytest.mark.parametrize("old, new, code", [
    ('<ebIXCode schemeAgencyID="9">8716867000030</ebIXCode>',
     '<ebIXCode schemeAgencyID="9">8716867000047</ebIXCode>', "unsupported_product"),
    ("<Unit>MIN", "<Unit>HUR", "unsupported_resolution"),
    ("<MeasureUnit>KWH", "<MeasureUnit>K3", "unsupported_unit"),
    ("<Volume>1<", "<Volume>-1<", "invalid_volume"),
    ("<Volume>1<", "<Volume>1.0005<", "invalid_volume"),
])
def test_unsupported_block(old, new, code):
    block = c40_block(AREA, "consumption", "total", "1")
    assert old in block
    with pytest.raises(InvalidEnvelope, match=code):
        series(block.replace(old, new), "AggregatedMeteredData_13")


def test_product_namespace():
    # The local product exists only as a national code.
    block = c40_block(AREA, "consumption", "local", "1").replace(
        '<VSENationalCode schemeAgencyID="260">2404050010123</VSENationalCode>',
        '<ebIXCode schemeAgencyID="9">2404050010123</ebIXCode>')
    with pytest.raises(InvalidEnvelope, match="unsupported_product"):
        series(block, "AggregatedMeteredData_13")


def test_partial_day():
    block = c40_block(AREA, "consumption", "total", "1").replace("T23:00:00Z</End", "T22:00:00Z</End")
    with pytest.raises(InvalidEnvelope, match="unaligned_interval"):
        series(block, "AggregatedMeteredData_13")
