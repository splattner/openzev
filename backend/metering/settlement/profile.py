"""Read the quantities of one C40 block. Independent of storage, clock and network.

Quantities are whole watt-hours, because both editions limit a volume to three
decimals of a kilowatt-hour. That keeps every sum and comparison exact.
"""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta

from lxml import etree

from allocation.validity import civil_date, period_start_dt
from metering.reception.envelope import InvalidEnvelope

SLOT = timedelta(minutes=15)
TOTAL, LOCAL, RESIDUAL = PRODUCTS = ("total", "local", "residual")
# The element is part of the code. The same digits under the other one are invalid.
_PRODUCT_CODES = {
    ("ebIXCode", "8716867000030"): TOTAL,
    ("VSENationalCode", "2404050010123"): LOCAL,
    ("VSENationalCode", "2404050010124"): RESIDUAL,
}
_NS = {"": "http://www.strom.ch"}


@dataclass(frozen=True, repr=False)
class Series:
    """One product of one point or grid area. Positions start at 1."""

    source: str
    direction: str
    product: str
    start: datetime
    count: int
    volumes: dict[int, int]
    conditions: dict[int, str]
    repeated: frozenset[int]

    @property
    def missing(self):
        return sorted(set(range(1, self.count + 1)) - self.volumes.keys() - self.repeated)


def _require(condition, code):
    if not condition:
        raise InvalidEnvelope(code)


def _watt_hours(text):
    match = re.fullmatch(r"([0-9]{1,15})(?:\.([0-9]{1,3})0*)?", text or "")
    _require(match, "invalid_volume")
    return int(match[1]) * 1000 + int((match[2] or "").ljust(3, "0"))


def read_series(block):
    """Qualify unit, resolution, product and bounds of an envelope ``Block``.

    Report gaps and repeated positions instead of raising, so that a diagnosis can
    count them. Adoption must refuse a series that has either. A repeated position
    has no usable value, even if the copies agree.
    """
    node = etree.fromstring(block.xml)

    def text(path):
        return node.findtext(path, namespaces=_NS)

    _require(text("Product/MeasureUnit") == "KWH", "unsupported_unit")
    _require((text("Resolution/Resolution"), text("Resolution/Unit")) == ("15", "MIN"), "unsupported_resolution")
    code = node.find("Product/ID/*", _NS)
    product = code is not None and _PRODUCT_CODES.get((etree.QName(code).localname, code.text))
    _require(product, "unsupported_product")
    _require(all(period_start_dt(civil_date(at)) == at for at in (block.start, block.end)), "unaligned_interval")

    count = (block.end - block.start) // SLOT
    volumes, conditions, repeated = {}, {}, set()
    last = 0
    for item in node.iterfind("Observation", _NS):
        position = item.findtext("Position/Sequence", namespaces=_NS) or ""
        _require(re.fullmatch("[0-9]{1,6}", position) and 1 <= int(position) <= count, "invalid_position")
        position = int(position)
        volume = _watt_hours(item.findtext("Volume", namespaces=_NS))
        if position in volumes:
            repeated.add(position)
        else:
            _require(position > last, "invalid_position")
            last = position
        volumes[position] = volume
        condition = item.find("Condition", _NS)
        if condition is not None:
            conditions[position] = condition.text or "?"
    for position in repeated:
        del volumes[position]
    return Series(
        block.source, block.direction, product, block.start, count, volumes, conditions, frozenset(repeated),
    )
