"""Allocate a verified operator bill once, across the same grid kWh as invoice pricing."""

import hashlib
import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Exists, OuterRef

from allocation.errors import AllocationError
from allocation.read_model import (
    CONSUMPTION, CONSUMPTION_METER_TYPES, PRODUCTION, PRODUCTION_METER_TYPES,
    community_totals_by_timestamp, eligible_participant_shares, iter_allocated_readings,
)
from allocation.validity import (
    DateWindow, active_during, civil_date, is_active_during, period_window, period_start_dt,
)
from allocation.windows import AssignmentWindows
from metering.models import READING_DURATIONS
from tariffs.demand import CENT, gross_amount, month_end, validate_month
from tariffs.models import BillingMode, Tariff, TariffCategory, lock_tariff_writes
from tariffs.pricing import invoice_vat_rate
from zev.locks import lock_billing_inputs, lock_zev_key_share
from zev.models import AllocationMode, MeteringPointAssignment, Participant, VatMode

from .models import Invoice, InvoiceItem, InvoiceStatus
from .overlap import load_overlaps


class DemandError(ValueError):
    def __init__(self, code, *, point=None, day=None):
        self.tariff = self.month = None
        self.point, self.day = point, day
        self.code = code
        super().__init__(code)

    def details(self):
        values = {
            "tariff_name": self.tariff.name if self.tariff else None,
            "tariff_id": self.tariff.pk if self.tariff else None,
            "month": self.month, "metering_point": self.point, "day": self.day,
        }
        return {k: str(v) for k, v in values.items() if v is not None}


def _grid_energy(zev, month, end):
    """Require each assigned direction on the complete, common civil-day grid."""
    start_dt, end_dt = period_window(month, end)
    windows = AssignmentWindows.for_zev(zev, month, end)
    shares = eligible_participant_shares(zev, month, end)
    consumption, production = community_totals_by_timestamp(zev, start_dt, end_dt)
    grid = defaultdict(Decimal)
    shared = defaultdict(Decimal)
    counts = Counter()
    step = None
    for kind in (CONSUMPTION, PRODUCTION):
        for row in iter_allocated_readings(
            zev, start_dt, end_dt, kind=kind, windows=windows,
            consumption_by_ts=consumption, production_by_ts=production,
        ):
            duration = READING_DURATIONS.get(row.reading_resolution)
            step = step or duration
            if (
                not duration or duration != step or (row.timestamp - start_dt) % step
                or row.holder_id is None or row.energy_kwh < 0
            ):
                raise DemandError("demand_readings", point=row.metering_point_id, day=civil_date(row.timestamp))
            day = civil_date(row.timestamp)
            counts[row.metering_point_id, kind, day] += 1
            if row.holder_id not in shares.get(day, {}):
                raise DemandError("demand_readings", point=row.metering_point_id, day=day)
            if kind == PRODUCTION:
                continue
            if row.allocation_mode == AllocationMode.COMMUNITY:
                shared[day] += row.split.grid_kwh
            else:
                grid[row.holder_id] += row.split.grid_kwh

    # The weight changes only at a civil-day boundary.
    for day, kwh in shared.items():
        for pid, share in shares[day].items():
            grid[pid] += kwh * share
    if not step:
        raise DemandError("demand_readings")
    assignments = MeteringPointAssignment.objects.filter(
        metering_point__zev=zev,
    ).active_during(month, end).values_list(
        "metering_point_id", "metering_point__meter_type", "valid_from", "valid_to",
    )
    for point, meter_type, first, last in assignments:
        for day in DateWindow(max(month, first), min(end, last or end)).days():
            expected = (period_start_dt(day + timedelta(days=1)) - period_start_dt(day)) // step
            for kind, types in ((CONSUMPTION, CONSUMPTION_METER_TYPES), (PRODUCTION, PRODUCTION_METER_TYPES)):
                if meter_type in types and counts[point, kind, day] != expected:
                    raise DemandError("demand_readings", point=point, day=day)
    # Integer weights make centime comparisons exact, including equal remainders.
    return {pid: int((kwh * 10**8).to_integral_value(ROUND_HALF_UP)) for pid, kwh in grid.items()}


def apportion(amount, weights):
    total = sum(weights.values())
    if not total:
        raise DemandError("demand_zero")
    cents = int(amount * 100)
    parts = {pid: divmod(cents * weight, total) for pid, weight in weights.items() if weight}
    remaining = cents - sum(whole for whole, _ in parts.values())
    ordered = sorted(parts, key=lambda pid: (-parts[pid][1], pid))
    return {pid: (parts[pid][0] + (rank < remaining)) * CENT for rank, pid in enumerate(ordered)}


def _kwh(value):
    return format(Decimal(value).scaleb(-8), "f").rstrip("0").rstrip(".") or "0"


def _allocation_digest(tariff, plan, rows):
    data = [tariff.pk, tariff.price_chf_per_kw, plan, rows]
    return hashlib.sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def distribution(tariff, terms, zev, period_end):
    """Recompute under the billing lock. A changed share requires another review."""
    month = date.fromisoformat(terms["month"])
    end = month_end(month)
    if (expected := zev.grid_connection_point.strip()) and terms["connection"] != expected:
        raise DemandError("demand_changed")
    try:
        validate_month(tariff, month)
        weights = _grid_energy(zev, month, end)
    except AllocationError:
        raise DemandError("demand_readings") from None
    except ValueError as exc:
        if isinstance(exc, DemandError):
            raise
        raise DemandError("demand_dates") from None
    net = Decimal(terms["net_chf"])
    rate = invoice_vat_rate(period_end) if zev.vat_mode != VatMode.NOT_REGISTERED else Decimal(0)
    if zev.vat_mode != VatMode.NOT_REGISTERED and invoice_vat_rate(end) != rate:
        raise DemandError("demand_vat")
    gross = gross_amount(net, rate, zev.vat_mode == VatMode.INCLUSIVE)
    if gross >= 100000000:
        raise DemandError("demand_amount")
    amounts = apportion(gross, weights)
    # Distribute the input VAT contained in the rounded shares. Computing an
    # inverse rate per invoice can manufacture or lose a centime.
    embedded = apportion(gross - net, {pid: int(v * 100) for pid, v in amounts.items()}) if gross > net else {}
    bearers = Participant.objects.for_billing_period(month, end, include_archived=True).filter(zev=zev)
    names = {p.pk: p.display_name for p in bearers}
    archived = {p.pk for p in bearers if p.anonymized_at and p.pk in amounts}
    if archived:
        paid = existing_items(zev, month).filter(invoice__status=InvoiceStatus.PAID)
        if archived.difference(paid.values_list("invoice__participant_id", flat=True)):
            raise DemandError("demand_conflict")
    if not amounts.keys() <= names.keys():
        raise DemandError("demand_readings")
    rows = [
        {
            "participant": str(pid), "grid_kwh": _kwh(weights[pid]), "amount_chf": str(amounts[pid]),
            "embedded_vat": str(embedded.get(pid, Decimal("0.00"))),
        }
        for pid in sorted(amounts)
    ]
    result = {
        **terms, "total_chf": str(gross), "grid_kwh": _kwh(sum(weights.values())),
        "vat_mode": zev.vat_mode, "vat_rate": str(rate),
    }
    digest = _allocation_digest(tariff, result, rows)
    return {
        **result, "digest": digest,
        "shares": [{**row, "name": names[pid]} for row, pid in zip(rows, sorted(amounts))],
    }


def existing_items(zev, month):
    return InvoiceItem.objects.filter(
        invoice__zev=zev, invoice__period_start__lte=month_end(month), invoice__period_end__gte=month,
        item_type=InvoiceItem.ItemType.DEMAND, demand_evidence__month=month.isoformat(),
    ).exclude(invoice__status=InvoiceStatus.CANCELLED)


def same_monthly_charge(left, right):
    """Issued evidence stays frozen. Reconfirmation may document the same charge differently."""
    return (
        all(left[key] == right[key] for key in ("month", "connection", "vat_mode"))
        and all(Decimal(left[key]) == Decimal(right[key]) for key in (
            "peak_kw", "minimum_kw", "billable_kw", "price_chf_per_kw",
            "net_chf", "vat_rate", "total_chf", "grid_kwh",
        ))
    )


def _matches_share(plan, row, amount, evidence, *, draft):
    if (
        not row or Decimal(row["amount_chf"]) != amount
        or Decimal(evidence["participant_kwh"]) != Decimal(row["grid_kwh"])
        or Decimal(evidence["embedded_vat"]) != Decimal(row["embedded_vat"])
    ):
        return False
    if draft:
        # Drafts must still carry the latest evidence before approval.
        return all(evidence.get(k) == v for k, v in plan.items() if k not in ("digest", "shares"))
    return same_monthly_charge(evidence, plan)


class DemandLedger:
    """Compare monthly shares against both issued invoices and replaceable drafts."""

    def __init__(self, zev, start, end, invoices=None, *, items=None):
        self.invoices = invoices
        self.lines = defaultdict(dict)
        self.plans = {}
        self.zev, self.start, self.end = zev, start, end
        if items is None:
            items = InvoiceItem.objects.filter(
                invoice__zev=zev, invoice__period_start__lte=end, invoice__period_end__gte=start,
                item_type=InvoiceItem.ItemType.DEMAND,
            ).exclude(invoice__status=InvoiceStatus.CANCELLED).values_list(
                "invoice_id", "total_chf", "demand_evidence",
            )
        for invoice_id, amount, evidence in items:
            month = date.fromisoformat(evidence["month"])
            if month <= end and month_end(month) >= start:
                if invoice_id in self.lines[month]:
                    raise DemandError("demand_conflict")
                self.lines[month][invoice_id] = amount, evidence

    def settled(self, tariff, month, saved, impacted):
        """Readiness only. Fully paid history is evidenced by the issued lines."""
        lines = self.lines[month]
        if not lines or len(lines) != saved.get("share_count") or impacted.intersection(lines):
            return False
        plan = {**saved["terms"], **saved["summary"]}
        rows = []
        for invoice in self.invoices:
            if invoice.period_end < month or invoice.period_start > month_end(month):
                continue
            if invoice.status == InvoiceStatus.DRAFT:
                return False
            if invoice.id not in lines:
                continue
            amount, evidence = lines[invoice.id]
            if invoice.status != InvoiceStatus.PAID or not same_monthly_charge(evidence, plan):
                return False
            rows.append({
                "participant": str(invoice.participant_id), "grid_kwh": evidence["participant_kwh"],
                "amount_chf": str(amount), "embedded_vat": evidence["embedded_vat"],
            })
        # Restore remaps IDs. Compare the actual paid shares with the new confirmation
        # without rewriting the original evidence or rescanning live readings.
        rows.sort(key=lambda row: row["participant"])
        return _allocation_digest(tariff, plan, rows) == saved["digest"]

    def conflicts(self, plan):
        month = date.fromisoformat(plan["month"])
        if self.invoices is None:
            self.invoices = load_overlaps(Invoice.objects.filter(zev=self.zev), self.start, self.end)
        rows = {row["participant"]: row for row in plan["shares"]}
        seen = set()
        conflicts = []
        for invoice in self.invoices:
            if (invoice.status == InvoiceStatus.CANCELLED or invoice.period_end < month
                    or invoice.period_start > month_end(month)):
                continue
            row = rows.get(str(invoice.participant_id))
            line = self.lines[month].get(invoice.id)
            if not line and not row:
                continue
            if line:
                amount, evidence = line
                if invoice.participant_id in seen:
                    raise DemandError("demand_conflict")
                seen.add(invoice.participant_id)
                if _matches_share(plan, row, amount, evidence, draft=invoice.status == InvoiceStatus.DRAFT):
                    continue
            conflicts.append(invoice)
        return conflicts


def lock_demand_inputs(zev_id):
    lock_zev_key_share(zev_id)
    lock_billing_inputs(zev_id)
    lock_tariff_writes(zev_id, key_share_held=True)


def _cache_key(zev, tariff, month, saved, end):
    # Reading imports and tariff writers share our transaction locks. Membership
    # and assignments can change independently, so include their current values.
    members = Participant.objects.filter(zev=zev).order_by("pk").values_list(
        "pk", "valid_from", "valid_to", "allocation_weight", "anonymized_at",
    )
    assignments = MeteringPointAssignment.objects.filter(metering_point__zev=zev).order_by("pk").values_list(
        "metering_point_id", "metering_point__meter_type", "participant_id", "allocation_mode", "valid_from", "valid_to",
    )
    return (
        tariff.pk, month, saved["digest"], zev.grid_connection_point, zev.vat_mode,
        (invoice_vat_rate(end), invoice_vat_rate(month_end(month))) if zev.vat_mode != VatMode.NOT_REGISTERED else None,
        tuple(members), tuple(assignments),
    )


def with_demand_check(invoices):
    """Use on the locked row after serializing changes to rates and readings."""
    tariffs = active_during(
        Tariff.objects.filter(zev_id=OuterRef("zev_id"), billing_mode=BillingMode.DEMAND),
        OuterRef("period_start"), OuterRef("period_end"),
    )
    historical = Invoice.objects.filter(
        zev_id=OuterRef("zev_id"), items__item_type=InvoiceItem.ItemType.DEMAND,
        period_start__lte=OuterRef("period_end"), period_end__gte=OuterRef("period_start"),
    ).exclude(status=InvoiceStatus.CANCELLED)
    return invoices.annotate(needs_demand_check=Exists(tariffs) | Exists(historical))


def validate_draft(invoice, cache):
    tariffs = active_during(
        Tariff.objects.filter(zev=invoice.zev, billing_mode=BillingMode.DEMAND),
        invoice.period_start, invoice.period_end,
    )
    list(plans_for_period(invoice.zev, tariffs, invoice.period_start, invoice.period_end,
                          cache=cache, approving=invoice.pk))


def plans_for_period(zev, tariffs, start, end, *, cache=None, ledger=None, approving=None, regenerate=None, impacted=None):
    ledger = ledger or DemandLedger(zev, start, end)
    seen = set()
    for tariff in tariffs:
        if tariff.billing_mode != BillingMode.DEMAND or not is_active_during(tariff, start, end):
            continue
        month = max(start, tariff.valid_from)
        last = min(end, tariff.valid_to or end)
        try:
            if month.day != 1 or last != month_end(last):
                raise DemandError("demand_dates")
            while month <= last:
                if month in seen:
                    raise DemandError("demand_overlap")
                seen.add(month)
                saved = tariff.demand_months.get(month.isoformat())
                if not saved or not saved.get("digest"):
                    raise DemandError("demand_pending")
                if impacted is not None and ledger.settled(tariff, month, saved, impacted):
                    month = month_end(month) + timedelta(days=1)
                    continue
                if impacted is not None:
                    # Read-only, request-local snapshot shared by calendar and custom periods.
                    cache = ledger.plans
                    key = (tariff.pk, month, invoice_vat_rate(end) if zev.vat_mode != VatMode.NOT_REGISTERED else None)
                else:
                    key = _cache_key(zev, tariff, month, saved, end) if cache is not None else None
                plan = cache.get(key) if cache is not None else None
                if plan is None:
                    plan = distribution(tariff, saved["terms"], zev, end)
                    if plan["digest"] != saved["digest"]:
                        raise DemandError("demand_changed")
                    if cache is not None:
                        cache[key] = plan
                for conflict in ledger.conflicts(plan):
                    if conflict.status != InvoiceStatus.DRAFT:
                        raise DemandError("demand_conflict")
                    if approving == conflict.id:
                        raise DemandError("demand_regenerate")
                    if regenerate is not None:
                        regenerate.add(conflict.id)
                yield tariff, plan
                month = month_end(month) + timedelta(days=1)
        except DemandError as exc:
            exc.tariff, exc.month = tariff, month
            raise
    # An invoice-only restore must never lose the charge on regeneration.
    missing = {m for m, lines in ledger.lines.items() if lines and m <= end and month_end(m) >= start} - seen
    if missing:
        error = DemandError("demand_restore")
        error.month = min(missing)
        raise error


_LABELS = {
    "en": ("Grid demand", "peak", "minimum", "grid share", "operator", "intervals", "time unknown"),
    "de": ("Netzleistung", "Spitze", "Minimum", "Netzanteil", "Netzbetreiber", "Intervalle", "Zeit unbekannt"),
    "fr": ("Puissance réseau", "pic", "minimum", "part réseau", "gestionnaire", "intervalles", "heure inconnue"),
    "it": ("Potenza di rete", "picco", "minimo", "quota rete", "gestore", "intervalli", "ora ignota"),
}


def demand_item(tariff, plan, pid, lang):
    share = next((row for row in plan["shares"] if row["participant"] == str(pid)), None)
    if not share:
        return None
    amount = Decimal(share["amount_chf"])
    label, peak, floor, grid, operator, intervals, unknown = _LABELS.get(lang, _LABELS["de"])
    source = intervals if plan["source"] == "intervals" else operator

    def number(key):
        return format(Decimal(plan[key]).normalize(), "f")

    instant = datetime.fromisoformat(plan["peak_at"]) if plan["peak_at"] else None
    display_time = instant.strftime("%d.%m.%Y %H:%M %z") if instant else unknown
    description = (
        f"{label} · {tariff.name[:80]} · {plan['month'][:7]} · {source} · "
        f"{peak} 15 min {number('peak_kw')} kW ({display_time}), "
        f"{floor} {number('minimum_kw')} kW · {number('billable_kw')} kW × {number('price_chf_per_kw')} CHF/kW "
        f"= CHF {plan['net_chf']}"
    )
    if plan["net_chf"] != plan["total_chf"]:
        description += f" + {(Decimal(plan['vat_rate']) * 100).normalize():f}% = CHF {plan['total_chf']}"
    description += f" · {grid} {share['grid_kwh']} / {plan['grid_kwh']} kWh"
    evidence = {k: v for k, v in plan.items() if k != "shares"}
    evidence.update(
        participant_kwh=share["grid_kwh"], embedded_vat=share["embedded_vat"],
        tariff_name=tariff.name, tariff_id=str(tariff.pk),
    )
    return InvoiceItem(
        item_type=InvoiceItem.ItemType.DEMAND, tariff_category=TariffCategory.GRID_FEES,
        quantity_kwh=1, unit="flat", unit_price_chf=amount, total_chf=amount, sort_order=490,
        description=description, demand_evidence=evidence,
    )
