"""Pure computation for the readiness and attention endpoints (spec §7).

Mirrors ``period_overview.py``: query logic without a request layer, so it can
be unit-tested independently of DRF.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from itertools import pairwise
from uuid import UUID

from django.db.models import Exists, F, OuterRef, Q, Subquery, Window
from django.db.models.functions import RowNumber, TruncDate
from django.utils.timezone import is_aware, now

from allocation.read_model import community_allocation_readings
from allocation.validity import business_tz, civil_date, is_active_during, period_start_dt, period_window
from metering.coverage import ReadingDays, reading_days
from metering.pool import aligned, supply_days
from metering.models import ReadingResolution
from tariffs.dynamic import protocol
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.fetch import coverage_gaps
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource, FetchStatus
from tariffs.models import DERIVED_LOCAL_MODES, ENERGY_BILLING_MODES, BillingMode, EnergyType, Tariff, TariffCategory
from tariffs.pricing import DynamicSeries, fixed_share_inputs, floored, is_active, is_statutory_premium, quarter_bounds, quarterly_reference_price
from zev.models import PARTY_NAME_FIELDS, InvoiceLanguage, MeteringPoint, MeteringPointAssignment, Participant
from zev.iban import is_valid_iban
from zev.parties import issuers_on

from .charges import CHARGE_SORT_ORDER, ChargeLine, lines_for_charge
from .document_parties import draft_needs_regeneration
from .payment_reference import payment_address_error
from .models import Charge, EmailLog, Invoice, InvoiceItem, InvoiceReadingImpact, InvoiceStatus, period_invoice_order
from .overlap import InvoiceOverlap, covering_invoice, load_overlaps, replacement_blockers, spans_cover
from .workflow import market_approval_blocked, market_evidence

# Zurich quarter start -> confirmed joint publication instant.
# Only use dates announced at https://www.bfe.admin.ch/de/referenz-marktpreise.
PUBLICATION_TARGETS: dict[date, datetime] = {}


# Billing-period alignment

INTERVAL_MONTHS = {
    "monthly": 1,
    "quarterly": 3,
    "semi_annual": 6,
    "annual": 12,
}

HISTORY_FLOOR = date(2020, 1, 1)
MIN_SUPPORTED_DATE = date(1900, 1, 1)
MAX_SUPPORTED_DATE = date(9998, 12, 31)


def period_starts(
    start: date, interval: str, months: int | None = None, today: date | None = None
) -> list[date]:
    """Aligned period starts, newest first, each on or after ``start``.

    A partial first period (start off an aligned boundary) is skipped;
    ``months`` caps the walkback; ``today`` pins "now" for tests.
    """
    step = INTERVAL_MONTHS[interval]
    # A mid-period start skips its partial containing period.
    anchor_month = (start.year * 12 + start.month - 1) - ((start.month - 1) % step)
    aligned = start.day == 1 and start.month - 1 == anchor_month % 12
    first_month = anchor_month if aligned else anchor_month + step
    first_year, first_mon = divmod(first_month, 12)
    first_start = date(first_year, first_mon + 1, 1)

    today = today or date.today()
    current_month = today.year * 12 + today.month - 1
    current_anchor_month = current_month - ((today.month - 1) % step)
    current_year, current_mon = divmod(current_anchor_month, 12)
    current_start = date(current_year, current_mon + 1, 1)

    starts: list[date] = []
    cursor = current_start
    while months is None or len(starts) < months:
        if cursor >= first_start:
            starts.append(cursor)
        month_index = cursor.year * 12 + cursor.month - 1 - step
        if month_index < first_month:
            break
        year, mon = divmod(month_index, 12)
        cursor = date(year, mon + 1, 1)
    return starts


def period_end(start: date, interval: str) -> date:
    months = INTERVAL_MONTHS[interval]
    month_index = start.year * 12 + start.month - 1 + months
    year, mon = divmod(month_index, 12)
    return date(year, mon + 1, 1) - timedelta(days=1)


def is_ended(end: date, today: date | None = None) -> bool:
    today = today or date.today()
    return end < today



# Cockpit period resolution


def _history_anchor(zev) -> date:
    """Oldest billing period considered for the ZEV (``start_date`` floor)."""
    return max(zev.start_date, HISTORY_FLOOR)


def _billing_participant_ids(participants: Iterable[Participant], start: date, end: date) -> set[UUID]:
    """In-memory equivalent of participants.for_billing_period for the preloaded history."""
    return {p.id for p in participants if p.anonymized_at is None and is_active_during(p, start, end)}


def resolve_cockpit_period(zev, today: date | None = None) -> tuple[date, date] | None:
    """Most recent ENDED period with open work: a draft/approved invoice, or
    a billable participant missing one (partial batches stay open)."""
    today = today or date.today()
    interval = zev.billing_interval
    anchor = _history_anchor(zev)
    ended = [
        (start, period_end(start, interval))
        for start in period_starts(anchor, interval, today=today)
        if is_ended(period_end(start, interval), today)
    ]

    participants = list(
        zev.participants.for_billing_period(anchor, today)
        .select_related(None).only("id", "zev_id", "valid_from", "valid_to", "anonymized_at").order_by()
    )

    # Invoices cover only their exact (start, end) — a January invoice must
    # not count for the Jan–Mar quarter after an interval change — unless the
    # whole period is already settled by sent/paid sub-period invoices.
    # Cancelled invoices are not work: they neither cover a period nor gate it.
    # One query feeds all three structures below (was three full-table scans).
    generated_by_period: dict[tuple[date, date], set[UUID]] = {}
    pending_periods: set[tuple[date, date]] = set()
    settled_spans: dict[UUID, list[tuple[date, date]]] = {}
    for pid, start, end, status in (
        Invoice.objects.filter(zev=zev).values_list(
            "participant_id", "period_start", "period_end", "status"
        ).iterator()
    ):
        if status == InvoiceStatus.CANCELLED or start is None or end is None:
            continue
        generated_by_period.setdefault((start, end), set()).add(pid)
        if status in (InvoiceStatus.DRAFT, InvoiceStatus.APPROVED):
            pending_periods.add((start, end))
        if status in (InvoiceStatus.SENT, InvoiceStatus.PAID):
            settled_spans.setdefault(pid, []).append((start, end))

    candidates: list[tuple[date, date]] = []
    for start, end in ended:
        if (start, end) in pending_periods:
            candidates.append((start, end))
            continue
        have = generated_by_period.get((start, end), set())
        if any(
            not spans_cover(settled_spans.get(pid, ()), start, end)
            for pid in _billing_participant_ids(participants, start, end) - have
        ):
            candidates.append((start, end))
    # A leftover draft from an earlier interval never aligns to the current
    # one, so ended pending periods join the candidates explicitly.
    candidates.extend(
        (ps, pe)
        for ps, pe in pending_periods
        if ps is not None and pe is not None and pe < today
    )
    if not candidates:
        return None
    return max(candidates, key=lambda p: (p[1], p[0]))


# Readiness steps

@dataclass
class StepResult:
    key: str
    status: str  # ok | warn | todo | done
    count: int
    total: int | None = None
    failed: int | None = None
    unconfirmed: int | None = None
    detail: str | None = None
    link: str | None = None
    # Structured fields the UI localizes from; `detail` is the English fallback.
    detail_data: dict = field(default_factory=dict)


def _load_energy_tariffs(zev) -> list[Tariff]:
    """Load direct and percentage tariffs in every category, as the resolver does."""
    return list(
        Tariff.objects.filter(
            zev=zev,
            billing_mode__in=ENERGY_BILLING_MODES,
        ).annotate(
            primary_api_version=F("dynamic_source__api_version"),
            primary_fetch_status=F("dynamic_source__last_fetch_status"),
            reference_fetch_status=F("rmp_source__last_fetch_status"),
        ).prefetch_related("periods")
    )


def _dynamic_uncovered_days_by_source(
    source_ids: set, start: date, end: date
) -> dict:
    """Days in ``[start, end]`` each dynamic source's series has a gap in.

    One ``coverage_gaps`` query per source for the *whole* span — this is the
    span-wide preload ``_load_bulk`` does once, not something recomputed per
    period when ``compute_readiness_many`` reuses one ``BulkData`` across many.

    A day counts as uncovered if the series has a gap anywhere inside it.
    Never derived from an interval count: a quarter-hourly day is 92, 96 or
    100 intervals depending on daylight saving, so counting would flag a
    perfectly priced DST day as broken twice a year.
    """
    if not source_ids:
        return {}
    span_start, span_end = period_window(start, end)
    uncovered_by_source: dict = {}
    for source in DynamicTariffSource.objects.filter(pk__in=source_ids):
        uncovered: set[date] = set()
        for gap_start, gap_end in coverage_gaps(source, span_start, span_end):
            day = civil_date(gap_start)
            last_day = civil_date(gap_end - timedelta(microseconds=1))
            while day <= last_day:
                uncovered.add(day)
                day += timedelta(days=1)
        uncovered_by_source[source.pk] = uncovered
    return uncovered_by_source


def _supply_price_conflicts(tariffs, pool):
    """Check boundaries once per source, applying the same effective floors as settlement."""
    conflicts = {}
    if not pool:
        return conflicts
    begin, end = period_window(min(pool), max(pool))
    by_source = {}
    for tariff in tariffs:
        if tariff.dynamic_source_id:
            by_source.setdefault(tariff.dynamic_source_id, []).append(tariff)
    for source, active in by_source.items():
        points = DynamicPricePoint.objects.filter(
            source_id=source, valid_from__lt=end, valid_to__gt=begin,
        ).order_by("valid_from").values_list("valid_from", "valid_to", "price_chf_per_kwh")
        for (_, stop, before), (start, _, after) in pairwise(points.iterator()):
            if stop < start or (stop == start and (aligned(start) or before == after)):
                continue
            day = civil_date(max(start, begin))
            if day not in pool:
                continue
            for tariff in active:
                if not is_active(tariff, day):
                    continue
                if stop > start:
                    conflicts.setdefault(day, set()).add("dynamic_price_overlap")
                elif not is_statutory_premium(tariff) and floored(tariff, before) != floored(tariff, after):
                    conflicts.setdefault(day, set()).add("dynamic_reading_price_change")
    return conflicts


def _quarterly_reference_missing_days(source_ids: set, start: date, end: date) -> dict:
    """Days each reference source lacks a point spanning exactly the day's Zurich quarter.

    Checked once per quarter: every day of a quarter resolves the same point.
    """
    if not source_ids:
        return {}
    span_start, span_end = period_window(start, end)
    missing_by_source: dict = {}
    for source_id in source_ids:
        series = DynamicSeries.load(source_id, start=span_start, end=span_end)
        missing: set[date] = set()
        day = start
        while day <= end:
            quarter_end = min(quarter_bounds(day)[1] - timedelta(days=1), end)
            if quarterly_reference_price(series, period_start_dt(day)) is None:
                missing.update(day + timedelta(days=offset) for offset in range((quarter_end - day).days + 1))
            day = quarter_end + timedelta(days=1)
        missing_by_source[source_id] = missing
    return missing_by_source


def _dynamic_price_issues(
    tariff: Tariff, day: date, dynamic_uncovered: dict, reference_missing: dict,
    coarse_days: set[date], as_of: datetime,
) -> set[str]:
    """Describe actionable gaps without assuming a failed fetch means BFE has not published."""
    missing_price = day in dynamic_uncovered.get(tariff.dynamic_source_id, ())
    if tariff.primary_api_version != DynamicApiVersion.BFE_MARKET_PRICE:
        return {"dynamic_price_gap"} if missing_price else set()

    issues = set()
    if not protocol.BFE_MARKET_BILLING_RELEASED:
        issues.add(protocol.BFE_BILLING_CODE)
    if tariff.rmp_source_id:
        if not tariff.feed_in_settlement_confirmed:
            issues.add("premium_settlement_required")
        if day in coarse_days:
            issues.add("premium_reading_resolution")
    missing_reference = day in reference_missing.get(tariff.rmp_source_id, ())

    # Refresh status covers the entire source, possibly an older quarter.
    price_failed = tariff.primary_fetch_status == FetchStatus.FAILED
    reference_failed = tariff.reference_fetch_status == FetchStatus.FAILED
    if missing_price and price_failed:
        issues.add("bfe_market_import_failed")
    if missing_reference and reference_failed:
        issues.add("bfe_reference_import_failed")
    if missing_price and missing_reference:
        first, after = quarter_bounds(day)
        target = PUBLICATION_TARGETS.get(first)
        close = period_start_dt(after)
        if as_of < close:
            return issues | {"bfe_publication_pending"}
        if target is not None and is_aware(target) and target >= close:
            return issues | {"bfe_publication_pending" if as_of < target else "bfe_publication_overdue"}
    if missing_price and not price_failed:
        issues.add("dynamic_price_gap")
    if missing_reference and not reference_failed:
        issues.add("quarterly_rmp_missing")
    return issues


def _uncovered_tariff_days(
    energy_tariffs: list[Tariff],
    pct_tariffs: list[Tariff],
    start: date,
    end: date,
    dynamic_uncovered: dict | None = None,
    reference_missing: dict | None = None,
    coarse_days: set[date] | None = None,
) -> tuple[list[date], set[str], dict]:
    """Days the billing engine cannot price end-to-end and the pricing and configuration issues found.

    Every configured energy type — direct or percentage — must be priced every
    day: a priced tariff of one type must not mask a missing one of another.
    Nor may it mask an unpriced dynamic tariff of its own type (an HKN add-on
    beside a premium tariff, say): the engine bills every active tariff and
    refuses a dynamic one it cannot price. A percentage tariff with any
    non-zero band needs a priced grid tariff on the days it applies.
    """
    dynamic_uncovered = dynamic_uncovered or {}
    reference_missing = reference_missing or {}
    tariffs = [*energy_tariffs, *pct_tariffs]
    # Static charges outside Energy can supply a grid base or conflict with a
    # premium without requiring that energy type throughout unrelated periods.
    needed_types = {
        t.energy_type for t in energy_tariffs if t.category == TariffCategory.ENERGY or t.dynamic_source_id
    }
    needed_types.update(t.energy_type for t in pct_tariffs)
    problems = {}
    issues: set[str] = set()
    missing_tariff = False
    coarse_days = coarse_days or set()
    as_of = now()
    # Once per call, not per day: ``periods.all()`` clones a queryset each time.
    banded = {t.pk for t in tariffs if len(t.periods.all()) > 0}
    needs_grid = {t.pk for t in pct_tariffs if any(b.percentage for b in t.periods.all())}
    bases = [t for t in tariffs if t.is_feed_in_base()]
    uncovered: list[date] = []
    day = start
    while day <= end:
        covered: set = set()
        unpriced_dynamic: set = set()
        invalid = False
        for t in energy_tariffs:
            if not is_active(t, day):
                continue
            if t.billing_mode in DERIVED_LOCAL_MODES:
                _, problem = fixed_share_inputs(t, [a for a in tariffs if is_active(a, day)], banded)
                if problem:
                    issues.add(problem)
                    invalid = True
                covered.add(EnergyType.LOCAL)
                continue
            if is_statutory_premium(t):
                other = next((b for b in bases if b.pk != t.pk and is_active(b, day)), None)
                if other:
                    problems.setdefault("premium_overlap", {
                        "tariff_name": t.name, "other_name": other.name, "overlap_from": day.isoformat(),
                    })
                    invalid = True
            if t.dynamic_source_id:
                gaps = _dynamic_price_issues(t, day, dynamic_uncovered, reference_missing, coarse_days, as_of)
                if gaps:
                    issues.update(gaps)
                    unpriced_dynamic.add(t.energy_type)
                    invalid = True
                    continue
            elif t.pk not in banded:
                continue
            covered.add(t.energy_type)
        pct_types = set()
        missing_base = False
        for t in pct_tariffs:
            if not is_active(t, day):
                continue
            if t.pk in banded:
                pct_types.add(t.energy_type)
                if t.pk in needs_grid and EnergyType.GRID not in covered:
                    missing_base = True
            elif t.energy_type == EnergyType.FEED_IN:
                problems.setdefault("missing_feed_in_bands", t.name)
                invalid = True
        missing_types = needed_types - (covered | pct_types)
        if not covered or invalid or missing_base or missing_types:
            uncovered.append(day)
            # A dynamic series gap is distinct from an absent tariff.
            missing = missing_types - unpriced_dynamic
            if missing_base and EnergyType.GRID not in unpriced_dynamic:
                issues.add("missing_percentage_grid_base")
                missing.discard(EnergyType.GRID)
            if missing:
                missing_tariff = True
        day += timedelta(days=1)
    if issues and missing_tariff:
        # Keep the original warning for periods with only configuration gaps.
        issues.add("tariff_missing")
    return uncovered, issues, problems


def _day_ranges(uncovered_days):
    ranges: list[dict] = []
    range_start = prev = uncovered_days[0]
    for day in uncovered_days[1:]:
        if day == prev + timedelta(days=1):
            prev = day
            continue
        ranges.append({"from": range_start.isoformat(), "to": prev.isoformat()})
        range_start = prev = day
    ranges.append({"from": range_start.isoformat(), "to": prev.isoformat()})

    return ranges


def _tariffs_step_from_list(
    energy: list[Tariff],
    pct: list[Tariff],
    period_start: date,
    period_end: date,
    dynamic_uncovered: dict | None = None,
    reference_missing: dict | None = None,
    coarse_days: set[date] | None = None,
    conflicts: dict | None = None,
) -> StepResult:
    tariffs_link = "/tariffs"
    if not energy and not pct:
        return StepResult(
            "tariffs",
            "todo",
            0,
            total=(period_end - period_start).days + 1,
            detail="No energy tariff configured",
            link=tariffs_link,
        )

    uncovered_days, issues, problems = _uncovered_tariff_days(
        energy, pct, period_start, period_end, dynamic_uncovered, reference_missing, coarse_days,
    )
    if conflicts:
        days = {day for day in conflicts if period_start <= day <= period_end}
        for day in days:
            issues.update(conflicts[day])
        uncovered_days = sorted(days.union(uncovered_days))
    if not uncovered_days:
        return StepResult("tariffs", "ok", 0)
    ranges = _day_ranges(uncovered_days)
    visible = ranges[:4]
    extra = max(0, len(ranges) - len(visible))
    detail = ("Incomplete tariff pricing: " if issues or problems else "No energy tariff covers: ") + ", ".join(
        _fmt_range_str(r["from"], r["to"]) for r in visible
    ) + ("…" if extra else "")
    if overlap := problems.get("premium_overlap"):
        detail += f'. Change the overlapping dates of "{overlap["tariff_name"]}" and "{overlap["other_name"]}".'
    elif name := problems.get("missing_feed_in_bands"):
        detail += f'. Add percentage bands to "{name}".'
    return StepResult(
        "tariffs",
        "warn",
        len(uncovered_days),
        total=(period_end - period_start).days + 1,
        detail=detail,
        detail_data={
            "ranges": visible, "more_ranges": extra, **problems,
            **({"price_issues": sorted(issues)} if issues else {}),
        },
        link="/metering/imports" if "premium_reading_resolution" in issues else tariffs_link,
    )


def _fmt_range_str(from_iso: str, to_iso: str) -> str:
    if from_iso == to_iso:
        return from_iso
    return f"{from_iso}..{to_iso}"


NEXT_ACTION_BY_STEP = {
    "metering": "fix_metering",
    "assignments": "fix_assignments",
    "tariffs": "fix_tariffs",
    "data_corrections": "review_data_corrections",
    "generated": "generate",
    # A draft that predates a charge is regenerated, as a missing one is generated.
    "charges": "generate",
    "generation_conflicts": "review_generation_conflicts",
    "approved": "approve",
    "sent": "send",
    "paid": "track_payments",
}


def _select_next_action(steps: list[StepResult]) -> str:
    for step in steps:
        if step.status in ("warn", "todo"):
            return NEXT_ACTION_BY_STEP.get(step.key, "none")
    return "none"


def compute_readiness(zev, period_start: date, period_end: date) -> dict:
    """The readiness payload for one period (frozen contract, spec §7).

    Loads the bounded period dataset and runs the same step computations
    as the bulk path, so single and bulk results match structurally.
    """
    data = _load_bulk(zev, period_start, period_end)
    return _bulk_period_readiness(zev, data, period_start, period_end)


def step_to_dict(step: StepResult) -> dict:
    data = {
        "key": step.key,
        "status": step.status,
        "count": step.count,
    }
    if step.total is not None:
        data["total"] = step.total
    if step.failed is not None:
        data["failed"] = step.failed
    if step.unconfirmed is not None:
        data["unconfirmed"] = step.unconfirmed
    if step.detail is not None:
        data["detail"] = step.detail
    if step.detail_data:
        data["detail_data"] = step.detail_data
    if step.link is not None:
        data["link"] = step.link
    return data


@dataclass
class BulkData:
    meter_id_by_mp: dict[UUID, str]
    participants: dict[UUID, Participant]
    assignments: list[tuple[UUID, UUID, date, date | None]]  # (pid, mp, vf, vt)
    readings: dict[UUID, ReadingDays]
    unassigned: dict[UUID, dict[date, int]]  # meter -> day -> rows without a holder
    energy: list[Tariff]
    pct: list[Tariff]
    dynamic_uncovered: dict  # dynamic source id -> {uncovered day, ...}, span-wide
    reference_missing: dict  # premium rmp_source id -> {day without its quarter's point, ...}, span-wide
    invoice_rows: list[InvoiceOverlap]
    latest_email_status: dict[UUID, str]  # per invoice id
    impacts: list[tuple]  # open reading impacts: (invoice id, pid, ps, pe, status, number, name, delivery id, created)
    coarse_days: set[date] = field(default_factory=set)
    charges: list[Charge] = field(default_factory=list)  # dated in the span, participants prefetched
    unbilled_charge_ids: set[UUID] = field(default_factory=set)
    stale_charge_drafts: list[Invoice] = field(default_factory=list)
    draft_payment_address_issues: dict[UUID, dict] = field(default_factory=dict)
    drafts_to_regenerate: set[UUID] = field(default_factory=set)
    pool: dict = field(default_factory=dict)
    supply_conflicts: dict = field(default_factory=dict)
    blocked_market_drafts: set[UUID] = field(default_factory=set)


def newest_email_attempts(logs):
    """Latest attempt on each live invoice in the caller's scope."""
    return (
        logs.exclude(invoice__status__in=[InvoiceStatus.PAID, InvoiceStatus.CANCELLED])
        .annotate(
            _attempt_rank=Window(
                expression=RowNumber(),
                partition_by=[F("invoice_id")],
                order_by=["-created_at", "-id"],
            )
        )
        .filter(_attempt_rank=1)
    )


def _draft_payment_issues(zev, drafts: list[Invoice]) -> tuple[dict[UUID, dict], set[UUID]]:
    issuer_by_end = issuers_on(zev, {draft.period_end for draft in drafts})
    regenerate = set()
    issues = {}
    for invoice in drafts:
        issuer = issuer_by_end[invoice.period_end]
        if draft_needs_regeneration(
            invoice, zev.bank_iban, str(issuer.pk) if issuer else "", issuer.display_name if issuer else zev.name,
        ):
            regenerate.add(invoice.pk)
        if invoice.reference_type == "NON":
            continue
        recipient = invoice.participant.party
        missing = {}
        if not _has_payment_address(issuer):
            missing["issuer"] = issuer.display_name if issuer else None
        if not _has_payment_address(recipient):
            missing["recipient"] = recipient.display_name or invoice.invoice_number
        if missing:
            issues[invoice.pk] = missing
    return issues, regenerate


def _load_bulk(zev, span_start: date, span_end: date) -> BulkData:
    meter_id_by_mp = dict(
        MeteringPoint.objects.filter(zev=zev).values_list("id", "meter_id")
    )
    mp_ids = list(meter_id_by_mp)
    participants = {
        p.id: p
        for p in Participant.objects.filter(zev=zev).only(
            "id", "valid_from", "valid_to", "allocation_weight", "party", "anonymized_at",
            *(f"party__{name}" for name in PARTY_NAME_FIELDS),
        )
    }
    assignments = list(
        MeteringPointAssignment.objects.filter(metering_point_id__in=mp_ids)
        .values_list("participant_id", "metering_point_id", "valid_from", "valid_to")
    )
    readings = reading_days(mp_ids, span_start, span_end)
    unassigned = {mp_id: days.counts for mp_id, days in readings.items()}
    for _pid, mp_id, vf, vt in assignments:
        if unassigned.get(mp_id):
            unassigned[mp_id] = {
                day: count for day, count in unassigned[mp_id].items()
                if day < vf or (vt is not None and day > vt)
            }
    start_dt, end_dt = period_window(span_start, span_end)
    tariffs = _load_energy_tariffs(zev)
    energy = [t for t in tariffs if t.billing_mode != BillingMode.PERCENTAGE_OF_ENERGY]
    pct = [t for t in tariffs if t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY]
    dynamic_source_ids = {t.dynamic_source_id for t in tariffs if t.dynamic_source_id}
    dynamic_uncovered = _dynamic_uncovered_days_by_source(dynamic_source_ids, span_start, span_end)
    reference_ids = {
        t.rmp_source_id for t in energy if t.rmp_source_id and is_active_during(t, span_start, span_end)
    }
    reference_missing = _quarterly_reference_missing_days(reference_ids, span_start, span_end)
    coarse_days = set()
    if reference_ids:
        # Match the engine's physical pool, including meters without assignments.
        coarse_days = set(
            community_allocation_readings(zev.pk, start_dt, end_dt)
            .exclude(resolution=ReadingResolution.FIFTEEN_MIN)
            .order_by()
            .annotate(day=TruncDate("timestamp", tzinfo=business_tz()))
            .values_list("day", flat=True).distinct()
        )
    # Live invoices first per participant so `_bulk_invoice_steps` picks the same
    # invoice as the period overview when duplicates exist. Bounded to the
    # requested span so old ZEVs don't load their entire invoice history.
    invoices = load_overlaps(
        Invoice.objects.filter(zev=zev).order_by("participant_id", *period_invoice_order()),
        span_start, span_end,
    )
    latest_email_status: dict[UUID, str] = {}
    for invoice_id, status in newest_email_attempts(EmailLog.objects.filter(invoice__zev=zev)).values_list(
        "invoice_id", "status"
    ):
        latest_email_status.setdefault(invoice_id, status)
    drafts = list(
        Invoice.objects.filter(
            zev=zev, status=InvoiceStatus.DRAFT,
            period_start__lte=span_end, period_end__gte=span_start,
        ).annotate(has_market_evidence=market_evidence()).select_related("participant__party").defer("recipient", "notes")
    )
    # A draft carries the charges dated in its own period, which may reach past
    # the span, so the charges are read over the drafts' reach too.
    charge_start = min([span_start, *(draft.period_start for draft in drafts)])
    charge_end = max([span_end, *(draft.period_end for draft in drafts)])
    charges = list(
        Charge.objects.filter(zev=zev, charge_date__gte=charge_start, charge_date__lte=charge_end)
        .prefetch_related("participants")
        .order_by("charge_date", "created_at", "id")
    )
    unbilled, stale = _charge_review(charges, participants.values(), drafts)
    impacts = [
        (
            impact.invoice_id,
            impact.invoice.participant_id,
            impact.invoice.period_start,
            impact.invoice.period_end,
            impact.invoice.status,
            impact.invoice.invoice_number,
            impact.invoice.participant.full_name,
            (impact.evidence or {}).get("delivery_id", ""),
            impact.created_at.isoformat(),
        )
        for impact in InvoiceReadingImpact.objects.filter(
            resolved_at__isnull=True,
            invoice__zev=zev,
            invoice__period_start__lte=span_end,
            invoice__period_end__gte=span_start,
        )
        .select_related("invoice__participant__party")
        .order_by("-created_at", "id")
    ]
    address_issues, regenerate = _draft_payment_issues(zev, [draft for draft in drafts if draft.amount_due_chf > 0])
    pool = supply_days(zev, energy, span_start, span_end)
    return BulkData(
        pool=pool, supply_conflicts=_supply_price_conflicts(energy, pool),
        meter_id_by_mp=meter_id_by_mp,
        participants=participants,
        assignments=assignments,
        readings=readings,
        unassigned=unassigned,
        energy=energy,
        pct=pct,
        dynamic_uncovered=dynamic_uncovered,
        reference_missing=reference_missing,
        coarse_days=coarse_days,
        invoice_rows=invoices,
        latest_email_status=latest_email_status,
        charges=charges,
        unbilled_charge_ids=unbilled,
        stale_charge_drafts=stale,
        draft_payment_address_issues=address_issues,
        drafts_to_regenerate=regenerate,
        blocked_market_drafts={draft.pk for draft in drafts if market_approval_blocked(draft)},
        impacts=impacts,
    )


@dataclass(frozen=True)
class MeterGap:
    missing_days: int
    partial_days: int
    first: date
    last: date


def _count_days(days: Collection[date], start: date, end: date) -> int:
    # A long overview can be sparse. A short period can share years of bulk data.
    if len(days) <= (end - start).days + 1:
        return sum(start <= day <= end for day in days)
    return sum(date.fromordinal(n) in days for n in range(start.toordinal(), end.toordinal() + 1))


def meter_coverage(
    assignments: Iterable[tuple[UUID, date, date | None]],
    readings: dict[UUID, ReadingDays],
    period_start: date,
    period_end: date,
) -> dict[UUID, MeterGap | None]:
    """One entry per assigned point in encounter order, with None for complete coverage.

    Callers select the holders in scope. Only the union of their assigned Swiss
    calendar days requires readings, even when the allocation mode changes.
    """
    windows_by_mp: dict[UUID, list[tuple[date, date]]] = {}
    for mp_id, valid_from, valid_to in assignments:
        start = max(period_start, valid_from)
        end = min(period_end, valid_to or period_end)
        if start <= end:
            windows_by_mp.setdefault(mp_id, []).append((start, end))

    one_day = timedelta(days=1)
    coverage: dict[UUID, MeterGap | None] = {}
    for mp_id, windows in windows_by_mp.items():
        days = readings.get(mp_id, ReadingDays())
        missing_days = partial_days = 0
        first = last = through = None
        for start, end in sorted(windows):
            if through is not None:
                if end <= through:
                    continue
                start = max(start, through + one_day)
            through = end

            missing = (end - start).days + 1 - _count_days(days.counts, start, end)
            partial = _count_days(days.partial, start, end)
            if not missing and not partial:
                continue
            missing_days += missing
            partial_days += partial
            if first is None:
                while start in days.counts and start not in days.partial:
                    start += one_day
                first = start
            while end in days.counts and end not in days.partial:
                end -= one_day
            last = end
        coverage[mp_id] = MeterGap(missing_days, partial_days, first, last) if first is not None else None
    return coverage


def _gap_days_text(missing: int, partial: int) -> str:
    return ", ".join(
        f"{count} {kind} day{'s' if count != 1 else ''}"
        for count, kind in ((missing, "missing"), (partial, "partial")) if count
    )


def _bulk_metering(data: BulkData, period_start: date, period_end: date, billable: set[UUID]) -> StepResult:
    readings = data.readings
    reports = {d: r for d, r in data.pool.items() if period_start <= d <= period_end}
    if reports:
        failed = [day for day, report in reports.items() if report.problems]
        if failed:
            examples = []
            for day in failed:
                for (code, meter, direction), ts in reports[day].examples.items():
                    examples.append({
                        "meter_id": meter, "direction": direction, "start": ts.astimezone(business_tz()).isoformat(),
                        "code": code,
                    })
                    if len(examples) == 8:
                        break
                if len(examples) == 8:
                    break
            ranges = _day_ranges(failed)
            return StepResult(
                "metering", "warn", len(failed),
                detail="Check both directions, operating times and quarter-hour readings.",
                detail_data={
                    "price_issues": sorted({code for report in reports.values() for code in report.problems}),
                    "ranges": ranges[:4], "more_ranges": max(0, len(ranges) - 4),
                    "supply_gaps": examples,
                    "more_supply_gaps": sum(r.failure_count for r in reports.values()) - len(examples),
                },
                link=f"/metering/quality?period_start={period_start}&period_end={period_end}",
            )
        readings = dict(readings)
        covered = {}
        for day, report in reports.items():
            for mp_id in report.meters:
                covered.setdefault(mp_id, set()).add(day)
        for mp_id, days in covered.items():
            old = readings.get(mp_id, ReadingDays())
            readings[mp_id] = ReadingDays(old.counts | dict.fromkeys(days, 1), old.partial - days)
    coverage = meter_coverage(
        ((mp_id, vf, vt) for pid, mp_id, vf, vt in data.assignments if pid in billable),
        readings, period_start, period_end,
    )
    if not coverage:
        return StepResult("metering", "ok", 0)

    meter_gaps: list[dict] = []
    missing_days_total = partial_days_total = 0
    for mp_id, gap in sorted(coverage.items()):
        if gap:
            meter_gaps.append(
                {
                    "meter_id": data.meter_id_by_mp.get(mp_id, str(mp_id)),
                    "missing_days": gap.missing_days,
                    "partial_days": gap.partial_days,
                    "from": gap.first.isoformat(),
                    "to": gap.last.isoformat(),
                }
            )
            missing_days_total += gap.missing_days
            partial_days_total += gap.partial_days

    total_points = len(coverage)
    if not meter_gaps:
        return StepResult("metering", "ok", 0, total=total_points)
    visible = meter_gaps[:3]
    extra = max(0, len(meter_gaps) - len(visible))
    detail_meters = ", ".join(
        f"{g['meter_id']}: {_gap_days_text(g['missing_days'], g['partial_days'])}" for g in visible
    ) + (", …" if extra else "")
    return StepResult(
        "metering",
        "warn",
        len(meter_gaps),
        total=total_points,
        detail=(
            f"{_gap_days_text(missing_days_total, partial_days_total)} "
            f"across {len(meter_gaps)} metering point(s) ({detail_meters})"
        ),
        detail_data={
            "missing_days": missing_days_total,
            "partial_days": partial_days_total,
            "meters": visible,
            "more_meters": extra,
        },
        link=f"/metering/quality?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}",
    )


def _bulk_assignments(data: BulkData, period_start: date, period_end: date) -> StepResult:
    unassigned_days: set[date] = set()
    unassigned_readings = 0
    for days in data.unassigned.values():
        for day, count in days.items():
            if period_start <= day <= period_end:
                unassigned_readings += count
                unassigned_days.add(day)
    if unassigned_readings == 0:
        return StepResult("assignments", "ok", 0)
    return StepResult(
        "assignments",
        "warn",
        unassigned_readings,
        detail=f"{unassigned_readings} reading(s) on days with no assignment holder",
        detail_data={
            "unassigned_readings": unassigned_readings,
            "unassigned_days": len(unassigned_days),
        },
        link=f"/metering/quality?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}",
    )


def _bulk_invoice_steps(data: BulkData, period_start: date, period_end: date) -> list[StepResult]:
    exact_invoices = [
        invoice for invoice in data.invoice_rows
        if (invoice.period_start, invoice.period_end) == (period_start, period_end)
    ]
    invoice_map: dict[UUID, InvoiceOverlap] = {}
    for invoice in exact_invoices:
        invoice_map.setdefault(invoice.participant_id, invoice)
    by_status = Counter(
        invoice.status for invoice in invoice_map.values() if invoice.status != InvoiceStatus.CANCELLED
    )
    draft = by_status.get(InvoiceStatus.DRAFT, 0)
    approved = by_status.get(InvoiceStatus.APPROVED, 0)
    sent = by_status.get(InvoiceStatus.SENT, 0)
    paid = by_status.get(InvoiceStatus.PAID, 0)
    pool_size = sum(by_status.values())

    failed_emails = {
        invoice.id for invoice in exact_invoices
        if invoice.status not in (InvoiceStatus.PAID, InvoiceStatus.CANCELLED)
        and data.latest_email_status.get(invoice.id) == EmailLog.Status.FAILED
    }

    link = f"/billing/invoices?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}"

    if draft:
        issues = [data.draft_payment_address_issues[row.id] for row in invoice_map.values()
                  if row.id in data.draft_payment_address_issues]
        detail_data = {}
        detail = f"{draft} draft invoice(s) awaiting approval"
        if any(row.id in data.blocked_market_drafts for row in invoice_map.values()):
            detail_data["price_issues"] = [protocol.BFE_BILLING_CODE]
            detail += f". {protocol.BFE_BILLING_MESSAGE}"
        if issues:
            detail_data["missing_payment_addresses"] = len(issues)
            # All invoices in this step have the same period-end issuer.
            if "issuer" in issues[0]:
                detail_data["missing_issuer_address"] = issues[0]["issuer"]
            names = sorted(issue["recipient"] for issue in issues if "recipient" in issue)
            detail_data["missing_recipient_addresses"] = names[:3]
            if len(names) > 3:
                detail_data["more_recipient_addresses"] = len(names) - 3
            detail += f"; {len(issues)} need an address correction for the QR payment slip"
        regenerate = sum(row.id in data.drafts_to_regenerate for row in invoice_map.values())
        if regenerate:
            detail_data["drafts_to_regenerate"] = regenerate
            detail += f"; {regenerate} need regeneration for the current payment details"
        approved_step = StepResult(
            "approved", "todo", draft, total=pool_size,
            detail=detail, link=link,
            detail_data=detail_data,
        )
    else:
        approved_step = StepResult("approved", "done", 0, total=pool_size)

    # An interrupted send may have arrived, so it is not counted as waiting to be sent.
    unconfirmed = sum(
        invoice.status == InvoiceStatus.APPROVED
        and data.latest_email_status.get(invoice.id) == EmailLog.Status.UNKNOWN
        for invoice in invoice_map.values()
    )
    awaiting_send = approved - unconfirmed
    if not pool_size:
        sent_step = StepResult("sent", "done", 0, total=0)
    elif awaiting_send or failed_emails or unconfirmed:
        detail = [
            text for count, text in (
                (awaiting_send, f"{awaiting_send} approved invoice(s) not sent"),
                (len(failed_emails), f"{len(failed_emails)} failed email(s)"),
                (unconfirmed, f"{unconfirmed} email(s) with unknown delivery"),
            ) if count
        ]
        sent_step = StepResult(
            "sent", "todo", awaiting_send, total=pool_size,
            failed=len(failed_emails) or None,
            unconfirmed=unconfirmed or None,
            detail="; ".join(detail),
            link=link,
        )
    elif draft:
        sent_step = StepResult("sent", "todo", 0, total=pool_size)
    else:
        sent_step = StepResult("sent", "done", 0, total=pool_size)

    unpaid_active = pool_size - paid
    if unpaid_active:
        paid_step = StepResult(
            "paid", "todo", sent, total=pool_size,
            detail=(
                f"{sent} sent invoice(s) awaiting payment"
                if sent
                else f"{unpaid_active} invoice(s) not yet paid"
            ),
            detail_data={"unpaid": unpaid_active},
            link=link if sent else None,
        )
    else:
        paid_step = StepResult("paid", "done", 0, total=pool_size)

    return [approved_step, sent_step, paid_step]


def _charge_review(
    charges: list[Charge], participants: Collection[Participant], drafts: list[Invoice],
) -> tuple[set[UUID], list[Invoice]]:
    """Compute current shares and compare each draft once across the entire span."""
    unbilled = set()
    draft_participants = {draft.participant_id for draft in drafts}
    by_participant: dict[UUID, list[ChargeLine]] = defaultdict(list)
    for charge in charges:
        unbilled.add(charge.pk)
        for participant_id, line in lines_for_charge(charge, participants):
            unbilled.discard(charge.pk)
            if participant_id in draft_participants:
                by_participant[participant_id].append(line)

    # Shares and titles can change without a new revision.
    billed = defaultdict(Counter)
    for invoice_id, revision, amount, description in InvoiceItem.objects.filter(
        invoice_id__in=[draft.pk for draft in drafts], sort_order=CHARGE_SORT_ORDER,
    ).order_by().values_list("invoice_id", "charge_revision", "total_chf", "description"):
        billed[invoice_id][revision, amount, description] += 1

    stale = []
    for draft in drafts:
        due = [
            line for line in by_participant[draft.participant_id]
            if draft.period_start <= line.charge.charge_date <= draft.period_end
        ]
        actual = billed[draft.pk]
        # Old drafts lack revisions. A membership swap can change the VAT
        # treatment without changing either charge's title, amount or timestamp.
        legacy = bool(actual) and all(revision is None for revision, _, _ in actual)
        if legacy and (
            any(draft.created_at < line.charge.updated_at for line in due)
            or (
                draft.vat_base_chf is not None
                and draft.pass_through_chf != sum(line.total_chf for line in due if line.pass_through)
            )
        ):
            stale.append(draft)
            continue

        # The shared marker uses the language at generation, which can change.
        if not any(
            actual == Counter(
                (None if legacy else line.charge.billing_revision, line.total_chf, line.description(lang))
                for line in due
            )
            for lang in InvoiceLanguage
        ):
            stale.append(draft)
    return unbilled, stale


def _bulk_charges(data: BulkData, period_start: date, period_end: date) -> StepResult:
    """Flag overlapping stale drafts and charges with no billable share."""
    charges = [c for c in data.charges if period_start <= c.charge_date <= period_end]
    unbilled = [c.description for c in charges if c.pk in data.unbilled_charge_ids]
    stale = sum(
        draft.period_start <= period_end and draft.period_end >= period_start
        for draft in data.stale_charge_drafts
    )
    link = f"/billing/invoices?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}"
    detail_data = {}
    if stale:
        detail_data["stale_drafts"] = stale
    if unbilled:
        detail_data["unbilled_charges"] = unbilled[:3]
        detail_data["more_unbilled"] = max(0, len(unbilled) - 3)
    if stale:
        return StepResult(
            "charges", "todo", len(charges),
            detail=f"{stale} draft invoice(s) have outdated charges and need review",
            detail_data=detail_data, link=link,
        )
    if unbilled:
        return StepResult(
            "charges", "warn", len(charges),
            detail=f"{len(unbilled)} charge(s) have no participant to bill",
            detail_data=detail_data,
        )
    return StepResult("charges", "done", len(charges))


def _bulk_generation_steps(
    data: BulkData, period_start: date, period_end: date, billable: set[UUID],
) -> tuple[StepResult, StepResult]:
    link = f"/billing/invoices?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}"
    covered = set()
    overlaps_by_pid: dict[UUID, list[InvoiceOverlap]] = {}
    for invoice in data.invoice_rows:
        pid = invoice.participant_id
        if pid not in billable or invoice.period_start > period_end or invoice.period_end < period_start:
            continue
        if (invoice.period_start, invoice.period_end) == (period_start, period_end) and invoice.status != InvoiceStatus.CANCELLED:
            covered.add(pid)
        else:
            overlaps_by_pid.setdefault(pid, []).append(invoice)

    # An exact-period draft already counts as generated, even if another invoice blocks regeneration.
    blockers_by_pid: dict[UUID, list[InvoiceOverlap]] = {}
    for pid, overlaps in overlaps_by_pid.items():
        if pid in covered:
            continue
        if covering_invoice(overlaps, period_start, period_end) is not None:
            covered.add(pid)
            continue
        blockers = [invoice for invoice, _reason in replacement_blockers(overlaps, period_start, period_end)]
        if blockers:
            blockers_by_pid[pid] = blockers

    # Conflicted participants leave the missing set and get a separate review action.
    missing_ids = billable - covered - blockers_by_pid.keys()
    if missing_ids:
        missing_names = [
            data.participants[pid].full_name
            for pid in sorted(
                missing_ids,
                key=lambda pid: (
                    data.participants[pid].last_name,
                    data.participants[pid].first_name,
                    pid,
                ),
            )
        ]
        generated = StepResult(
            "generated",
            "todo",
            len(covered),
            total=len(billable),
            detail=(
                f"{len(missing_ids)} of {len(billable)} participant(s) still "
                "have no invoice for this period"
            ),
            detail_data={
                "missing": len(missing_ids),
                "missing_participants": missing_names[:3],
                "more_missing": max(0, len(missing_names) - 3),
            },
            link=link,
        )
    else:
        generated = StepResult("generated", "done", len(covered), total=len(billable))
    return generated, _bulk_generation_conflicts(data, blockers_by_pid, link)


def _bulk_generation_conflicts(
    data: BulkData, blockers_by_pid: dict[UUID, list[InvoiceOverlap]], link: str,
) -> StepResult:
    """Report regeneration blockers for uncovered billable participants."""
    ordered = sorted(
        blockers_by_pid,
        key=lambda pid: (
            data.participants[pid].last_name,
            data.participants[pid].first_name,
        ),
    )
    if not ordered:
        return StepResult("generation_conflicts", "ok", 0)
    visible = [
        {
            "participant_id": str(pid),
            "participant_name": data.participants[pid].full_name,
            "invoices": [
                {
                    "id": str(invoice.id),
                    "number": invoice.invoice_number,
                    "status": invoice.status,
                    "start": invoice.period_start.isoformat(),
                    "end": invoice.period_end.isoformat(),
                }
                for invoice in sorted(
                    blockers_by_pid[pid], key=lambda inv: (inv.period_start, inv.period_end, inv.id)
                )
            ],
        }
        for pid in ordered[:3]
    ]
    extra = len(ordered) - len(visible)
    names = ", ".join(c["participant_name"] for c in visible) + ("…" if extra else "")
    return StepResult(
        "generation_conflicts",
        "warn",
        len(ordered),
        detail=(
            f"{len(ordered)} participant(s) blocked by overlapping invoices: {names}"
        ),
        detail_data={
            "conflict_count": len(ordered),
            "conflicts": visible,
            "more_conflicts": extra,
        },
        link=link,
    )


def _bulk_data_corrections(
    data: BulkData, period_start: date, period_end: date
) -> StepResult:
    """Invoices of the exact period tainted by a committed reading correction.

    Drafts need explicit regeneration; issued invoices need the
    cancel-and-regenerate workflow. Paid invoices keep their flag: payment is
    not a data resolution (invoice-lifecycle spec §4.6).
    """
    link = f"/billing/invoices?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}"
    rows = [
        {
            "invoice_id": str(inv_id),
            "invoice_number": number,
            "participant_name": name,
            "status": status,
            "delivery_id": delivery_id,
            "flagged_at": created,
        }
        for inv_id, _pid, ps, pe, status, number, name, delivery_id, created in data.impacts
        if (ps, pe) == (period_start, period_end)
    ]
    if not rows:
        return StepResult("data_corrections", "ok", 0)
    by_invoice: dict[str, dict] = {}
    for row in rows:
        entry = by_invoice.setdefault(row["invoice_id"], {**row, "correction_count": 0})
        entry["correction_count"] += 1
    affected = sorted(by_invoice.values(), key=lambda row: (row["participant_name"], row["invoice_id"]))
    visible = affected[:3]
    extra = len(affected) - len(visible)
    names = ", ".join(row["participant_name"] for row in visible) + ("…" if extra else "")
    return StepResult(
        "data_corrections",
        "warn",
        len(affected),
        detail=(
            f"{len(affected)} invoice(s) may be outdated by corrected metering data: {names}"
        ),
        detail_data={
            "correction_count": len(rows),
            "corrections": visible,
            "more_corrections": extra,
        },
        link=link,
    )


def _bulk_period_readiness(
    zev, data: BulkData, period_start: date, period_end: date
) -> dict:
    billable = _billing_participant_ids(data.participants.values(), period_start, period_end)
    generated, generation_conflicts = _bulk_generation_steps(data, period_start, period_end, billable)
    steps = [
        _bulk_metering(data, period_start, period_end, billable),
        _bulk_assignments(data, period_start, period_end),
        _tariffs_step_from_list(
            data.energy, data.pct, period_start, period_end, data.dynamic_uncovered, data.reference_missing,
            data.coarse_days, data.supply_conflicts,
        ),
        generation_conflicts,
        _bulk_data_corrections(data, period_start, period_end),
        generated,
        _bulk_charges(data, period_start, period_end),
        *_bulk_invoice_steps(data, period_start, period_end),
    ]
    next_action = _select_next_action(steps)
    return {
        "period": {
            "start": period_start.isoformat(),
            "end": period_end.isoformat(),
            "interval": zev.billing_interval,
        },
        "steps": [step_to_dict(step) for step in steps],
        "next_action": next_action,
    }


def compute_readiness_many(zev, starts: list[date]) -> list[dict]:
    """Readiness for a run of periods from one dataset (constant queries)."""
    if not starts:
        return []
    interval = zev.billing_interval
    span_start = min(starts)
    span_end = period_end(max(starts), interval)
    data = _load_bulk(zev, span_start, span_end)
    return [
        _bulk_period_readiness(zev, data, start, period_end(start, interval))
        for start in starts
    ]


def invoice_exact_periods(
    zev, anchor: date, today: date
) -> list[tuple[date, date]]:
    """Exact invoice (start, end) pairs inside the supported history, any
    status: cancellation must not erase historical navigation."""
    rows = (
        Invoice.objects.filter(
            zev=zev, period_start__gte=anchor, period_end__lte=today
        )
        .exclude(period_start__isnull=True)
        .exclude(period_end__isnull=True)
        .values_list("period_start", "period_end")
        .distinct()
    )
    return sorted(set(rows))


def list_periods(zev, today: date | None = None) -> list[tuple[date, date, str]]:
    """Union of current-calendar periods and exact invoice periods within the
    supported history, deduplicated by both dates, newest first by
    (end, start) — so a January monthly row coexists with its Jan–Mar
    quarter after an interval switch."""
    today = today or date.today()
    anchor = _history_anchor(zev)
    interval = zev.billing_interval
    calendar = {
        (start, period_end(start, interval))
        for start in period_starts(anchor, interval, today=today)
    }
    entries = [(start, end, "calendar") for start, end in calendar]
    entries.extend(
        (start, end, "invoice")
        for start, end in invoice_exact_periods(zev, anchor, today)
        if (start, end) not in calendar
    )
    entries.sort(key=lambda entry: (entry[1], entry[0]), reverse=True)
    return entries


def compute_period_list(zev, today: date | None = None) -> list[dict]:
    """Full history entries from one dataset: explicit-period rules per entry,
    with current-calendar versus historical provenance. An invoice entry only
    carries the configured interval when its dates align to the current
    calendar; custom ranges stay exact-dated without a false interval."""
    today = today or date.today()
    pairs = list_periods(zev, today)
    if not pairs:
        return []
    interval = zev.billing_interval
    calendar = {
        (start, period_end(start, interval))
        for start in period_starts(
            _history_anchor(zev), interval, today=today
        )
    }
    data = _load_bulk(zev, min(s for s, _e, _src in pairs), max(e for _s, e, _src in pairs))
    result = []
    for start, end, source in pairs:
        payload = _bulk_period_readiness(zev, data, start, end)
        payload["period"] = {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "interval": interval if (start, end) in calendar else None,
            "source": source,
            "ended": is_ended(end, today),
        }
        result.append(payload)
    return result


# First-run setup block

def _has_payment_address(party) -> bool:
    return party is not None and not payment_address_error(party.qr_name, party.address_line1, party.postal_code, party.city)


def _issuer_missing(zev, today: date) -> str | None:
    """Why today's invoices would have no QR bill for want of an issuer:
    ``"issuer"`` when nobody holds the role, ``"address"`` when the issuer's
    address is incomplete, else ``None``."""
    from zev.parties import issuer_on

    party = issuer_on(zev, today)
    if party is None:
        return "issuer"
    if not _has_payment_address(party):
        return "address"
    return None


def first_run_setup(zev, today: date | None = None) -> dict:
    """Report setup gaps and payment advisories independently of the billing period."""
    today = today or date.today()
    meter_count = MeteringPoint.objects.filter(zev=zev).count()
    participant_count = Participant.objects.filter(zev=zev).count()
    tariff_count = Tariff.objects.filter(zev=zev).count()
    billing_settings_complete = is_valid_iban(zev.bank_iban or "")
    billing_link = "/zev-settings/billing" if not billing_settings_complete else None
    issuer_missing = _issuer_missing(zev, today)
    issuer = {
        "issuer_complete": issuer_missing is None,
        "issuer_missing": issuer_missing,
        "issuer_link": "/zev-settings/people" if issuer_missing else None,
    }
    if not meter_count or not participant_count:
        return {
            "complete": False,
            "reason": "no_master_data",
            "assignment_link": "/metering/points",
            "billing_settings_complete": billing_settings_complete,
            "billing_settings_link": billing_link,
            "settings_complete": billing_settings_complete,
            **issuer,
            "metering_points": meter_count,
            "participants": participant_count,
            "tariffs": tariff_count,
        }
    active_ids = set(
        Participant.objects.filter(zev=zev)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today))
        .values_list("id", flat=True)
    )
    has_current_assignment = (
        MeteringPointAssignment.objects.filter(
            metering_point__zev=zev, participant_id__in=active_ids
        )
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today))
        .exists()
        if active_ids
        else True
    )
    complete = has_current_assignment
    return {
        "complete": complete,
        "reason": None if complete else "no_billable_assignment",
        "assignment_link": "/metering/points" if not complete else None,
        "billing_settings_complete": billing_settings_complete,
        "billing_settings_link": billing_link,
        "settings_complete": billing_settings_complete,
        **issuer,
        "metering_points": meter_count,
        "participants": participant_count,
        "tariffs": tariff_count,
    }


# Attention items (ZEV-level, cross-period)

def compute_attention(zev, today: date | None = None) -> list[dict]:
    """ZEV-level cross-period operator attention with stable type-prefixed ids.

    Only items the readiness cockpit cannot show live here: unresolved failed
    emails (per-recipient), emails whose delivery is unknown, overdue invoices
    and participant-validity endings.
    Period-scoped gaps (tariff/metering/assignment coverage) and setup state
    are cockpit-step concerns and must not be duplicated here.
    """
    today = today or date.today()
    items: list[dict] = []

    # 1. Failed email deliveries whose newest attempt failed (any period) —
    #    a later successful delivery or an in-flight retry clears the item.
    #    Invoices whose newest attempt failed are selected in SQL; only one
    #    (newest) log row per failed invoice is loaded via the ranked query,
    #    so retry history never all lands in Python.
    latest_status = Subquery(
        EmailLog.objects.filter(invoice_id=OuterRef("invoice_id"))
        .order_by("-created_at", "-id")
        .values("status")[:1]
    )
    live_logs = EmailLog.objects.filter(invoice__zev=zev).exclude(
        invoice__status__in=[InvoiceStatus.PAID, InvoiceStatus.CANCELLED]
    )
    failed_invoice_ids = list(
        live_logs.annotate(_latest_status=latest_status)
        .filter(_latest_status=EmailLog.Status.FAILED)
        .values_list("invoice_id", flat=True)
        .distinct()
    )
    unresolved: list[EmailLog] = []
    if failed_invoice_ids:
        # One row per failed invoice (its newest attempt), newest by attempt
        # time — the 20-item cap applies after sorting by recency.
        unresolved = list(
            newest_email_attempts(EmailLog.objects.filter(invoice__zev=zev))
            .filter(invoice_id__in=failed_invoice_ids)
            .select_related("invoice")
            .order_by("-created_at", "-id")[:20]
        )
    _interval = zev.billing_interval
    for log in unresolved:
        inv = log.invoice
        items.append(
            {
                "type": "email_failed",
                "id": f"email_failed:{inv.id}",
                "invoice_id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "recipient": log.recipient,
                "period": _invoice_period(inv, _interval),
                "link": _invoice_period_link(inv),
                "label": f"{inv.invoice_number} — email to {log.recipient} failed",
            }
        )

    # 2. An interrupted send that may have arrived. "Mark as sent" and a new
    #    send both settle it, so only approved invoices are listed.
    unconfirmed = (
        Invoice.objects.filter(zev=zev, status=InvoiceStatus.APPROVED)
        .annotate(_latest_status=Subquery(
            EmailLog.objects.filter(invoice=OuterRef("pk")).order_by("-created_at", "-id").values("status")[:1]
        ))
        .filter(_latest_status=EmailLog.Status.UNKNOWN)
        .order_by("-period_end", "invoice_number")[:20]
    )
    for inv in unconfirmed:
        items.append(
            {
                "type": "email_unconfirmed",
                "id": f"email_unconfirmed:{inv.id}",
                "invoice_id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "period": _invoice_period(inv, _interval),
                "link": _invoice_period_link(inv),
                "label": f"{inv.invoice_number} — email delivery unknown",
            }
        )

    # 3. Overdue sent invoices, most overdue first.
    overdue = Invoice.objects.filter(
        zev=zev,
        status=InvoiceStatus.SENT,
        due_date__lt=today,
    ).order_by("due_date")[:20]
    for inv in overdue:
        items.append(
            {
                "type": "invoice_overdue",
                "id": f"invoice_overdue:{inv.id}",
                "invoice_id": str(inv.id),
                "invoice_number": inv.invoice_number,
                "due_date": inv.due_date.isoformat() if inv.due_date else None,
                "period": _invoice_period(inv, _interval),
                "link": _invoice_period_link(inv),
                "label": f"{inv.invoice_number} overdue since {inv.due_date.isoformat()}",
            }
        )

    # 4. Participant ending (or ended) while still holding assignments,
    #    including finite ones running on past the participant's valid_to.
    #    One Exists annotation answers the assignment question for everyone.
    holds_assignments = Exists(
        MeteringPointAssignment.objects.filter(
            participant_id=OuterRef("id")
        ).filter(Q(valid_to__isnull=True) | Q(valid_to__gt=OuterRef("valid_to")))
    )
    expiring = Participant.objects.filter(
        zev=zev, valid_to__isnull=False
    ).annotate(_holds_assignments=holds_assignments)
    for participant in expiring:
        valid_to = participant.valid_to
        expired = valid_to < today
        if not expired and valid_to > today + timedelta(days=60):
            continue
        if not participant._holds_assignments:
            continue
        items.append(
            {
                "type": "participant_validity",
                "id": f"participant_validity:{participant.id}",
                "participant_id": str(participant.id),
                "participant_name": participant.full_name,
                "valid_to": valid_to.isoformat(),
                "expired": expired,
                "period": None,
                "link": f"/participants?focus={participant.id}&field=valid_to",
                "label": (
                    f"{participant.full_name} ended {valid_to.isoformat()} but still holds meter assignments"
                    if expired
                    else f"{participant.full_name} ends {valid_to.isoformat()} — check meter assignments"
                ),
            }
        )

    return items


def _invoice_period(invoice: Invoice, interval: str | None = None) -> dict | None:
    """The invoice's period; ``interval`` avoids a per-invoice ZEV lookup."""
    if invoice.period_start is None:
        return None
    return {
        "start": invoice.period_start.isoformat(),
        "end": invoice.period_end.isoformat(),
        "interval": interval or invoice.zev.billing_interval,
    }


def _invoice_period_link(invoice: Invoice) -> str:
    """The billing page for the invoice's period (retry/mark-paid live there),
    falling back to the detail route when it has no period dates."""
    if invoice.period_start is None:
        return f"/billing/invoices/{invoice.id}"
    return (
        f"/billing/invoices?period_start={invoice.period_start.isoformat()}"
        f"&period_end={invoice.period_end.isoformat()}"
    )
