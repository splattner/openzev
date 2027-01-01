"""Schema 1. Never infer historical inputs from current meters, tariffs or VAT."""
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from uuid import UUID

from allocation.split import split_consumption, split_production
from allocation.validity import business_tz, civil_date
from metering.pool import QUARTER, aligned
from zev.models import VatMode

from .models import InvoiceItem
from .pricing import CENT, KWH_QUANT, PRODUCER_CREDIT_BUCKETS, UNIT_PRICE_QUANT, SupplyDemandRate


def freeze(invoice, pool, fraction, marked, trades):
    versions = []
    by_id = {}
    for day, report in pool.items():
        t = report.tariff
        if t.pk not in by_id:
            by_id[t.pk] = len(versions)
            cap = t.grid_price_cap_percent
            versions.append([str(t.pk), day.isoformat(), day.isoformat(), t.include_feed_in_add_ons,
                             t.local_zero_floor, str(cap) if cap is not None else None])
        versions[by_id[t.pk]][2] = day.isoformat()
    lines = [[str(item.pk), by_id[tid], bucket] for (tid, bucket), item in marked.items()]
    indexes = {key: i for i, key in enumerate(marked)}
    starts = {}
    slots, entries = [], []
    for rate, reading, bucket, consumption, production in trades:
        ts = reading.timestamp.astimezone(UTC)
        if ts not in starts:
            starts[ts] = len(slots)
            slots.append([ts.isoformat().replace("+00:00", "Z"), str(consumption), str(production),
                          str(rate.feed_in), str(rate.grid), ts in pool[reading.day].estimates])
        share = reading.community_share
        entries.append([indexes[rate.tariff_id, bucket], starts[ts], str(reading.energy_kwh),
                        None if share is None else str(share)])
    return dict(schema=1, vat_mode=invoice.zev.vat_mode, vat_date=invoice.period_end.isoformat(),
                vat_fraction=str(fraction), versions=versions, lines=lines, slots=slots, entries=entries)


class InvalidEvidence(ValueError):
    pass


def require(ok):
    if not ok:
        raise InvalidEvidence("Invalid local pricing evidence.")


def number(value):
    require(isinstance(value, str) and 0 < len(value) <= 100)
    result = Decimal(value)
    require(result.is_finite() and -100 <= result.as_tuple().exponent <= 30)
    return result


def index(value, seq):
    require(type(value) is int and 0 <= value < len(seq))
    return seq[value]


def reconcile(invoice, items, payload, requested=None):
    try:
        return _replay(invoice, items, payload, requested)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, DecimalException, OverflowError) as exc:
        raise InvalidEvidence("Inconsistent local pricing evidence.") from exc


def _replay(invoice, items, data, requested):
    marked = {str(i.pk): i for i in items if i.is_supply_demand}
    require(isinstance(data, dict) and set(data) == {
        "schema", "vat_mode", "vat_date", "vat_fraction", "versions", "lines", "slots", "entries",
    })
    require(type(data["schema"]) is int and data["schema"] == 1)
    require(data["vat_mode"] in VatMode.values and data["vat_date"] == invoice.period_end.isoformat())
    vat = number(data["vat_fraction"])
    require(vat >= 0 and (data["vat_mode"] == VatMode.INCLUSIVE or vat == invoice.vat_rate))
    if data["vat_mode"] != VatMode.REGISTERED:
        require(invoice.vat_rate == 0)
    for key in ("versions", "lines", "slots", "entries"):
        require(isinstance(data[key], list) and all(isinstance(row, list) for row in data[key]))

    versions, ids = [], set()
    for tid, first, last, supplements, floor, cap in data["versions"]:
        begin, end = date.fromisoformat(first), date.fromisoformat(last)
        require(invoice.period_start <= begin <= end <= invoice.period_end)
        require(not versions or versions[-1][2] < begin)
        require(str(UUID(tid)) == tid and tid not in ids and type(supplements) is bool and type(floor) is bool)
        ids.add(tid)
        cap = None if cap is None else number(cap)
        require(cap is None or Decimal("0.01") <= cap <= 100 and cap == cap.quantize(CENT))
        versions.append((UUID(tid), begin, end, floor, cap))
    require(versions)
    lines, seen, groups = [], set(), set()
    for key, version, bucket in data["lines"]:
        require(key not in seen and key in marked and (version, bucket) not in groups)
        seen.add(key)
        groups.add((version, bucket))
        item = marked[key]
        require(bucket in ("default", "shared", *PRODUCER_CREDIT_BUCKETS))
        require(item.item_type == InvoiceItem.ItemType.LOCAL_ENERGY and item.unit == "kWh")
        require(item.is_local_sale is (bucket in PRODUCER_CREDIT_BUCKETS))
        lines.append((item, index(version, versions), bucket.startswith("shared")))
    require(seen == set(marked))
    slots, instants = [], set()
    for start, c, p, f, g, estimated in data["slots"]:
        ts = datetime.fromisoformat(start)
        require(start.endswith("Z") and aligned(ts) and ts not in instants and type(estimated) is bool)
        instants.add(ts)
        c, p = number(c), number(p)
        require(c > 0 and p > 0)
        require(not estimated or invoice.has_estimated_readings)
        slots.append((ts, c, p, number(f), number(g), estimated))

    used = set()
    totals = defaultdict(lambda: [Decimal(0), Decimal(0)])
    rows = {}
    for li, si, energy, share in data["entries"]:
        item, (tid, first, last, floor, cap), shared = index(li, lines)
        ts, c, p, f, g, estimated = index(si, slots)
        used.add(si)
        day = civil_date(ts)
        require(first <= day <= last and shared == (share is not None))
        kwh = number(energy)
        sale = item.is_local_sale
        require(0 < kwh <= (p if sale else c))
        q, _ = split_production(kwh, p, c) if sale else split_consumption(kwh, c, p)
        if shared:
            factor = number(share)
            require(0 < factor <= 1)
            q *= factor
        require(q > 0)
        price = SupplyDemandRate(tid, f, g, floor, cap).resolve(c, p).price
        amount = (-q if sale else q) * price
        totals[item.pk][0] += q
        totals[item.pk][1] += amount
        if requested == day:
            key = (str(item.pk), ts)
            if key not in rows:
                rows[key] = dict(
                    item_id=key[0], start=ts.astimezone(business_tz()).isoformat(),
                    end=(ts + QUARTER).astimezone(business_tz()).isoformat(),
                    direction="sale" if sale else "purchase", feed_in=str(f), grid=str(g),
                    weight=str(c / (c + p)), local=str(price), estimated=estimated,
                    kwh=Decimal(0), amount_chf=Decimal(0),
                )
            rows[key]["kwh"] += q
            rows[key]["amount_chf"] += amount
    require(len(used) == len(slots))
    for item in marked.values():
        q, amount = totals[item.pk]
        require(q > 0 and q.quantize(KWH_QUANT, rounding=ROUND_HALF_UP) == item.quantity_kwh)
        require(amount.quantize(CENT, rounding=ROUND_HALF_UP) == item.total_chf)
        require((amount / q).quantize(UNIT_PRICE_QUANT, rounding=ROUND_HALF_UP) == item.unit_price_chf)
    order = {key: i for i, key in enumerate(marked)}
    return [
        dict(row, kwh=str(row["kwh"]), amount_chf=str(row["amount_chf"]))
        for _, row in sorted(rows.items(), key=lambda pair: (order[pair[0][0]], pair[0][1]))
    ]
