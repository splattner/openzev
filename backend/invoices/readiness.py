"""Pure computation for the readiness and attention endpoints (spec §7).

Mirrors ``period_overview.py``: query logic without a request layer, so it can
be unit-tested independently of DRF.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from uuid import UUID

from django.db import connection
from django.db.models import Count, Exists, F, OuterRef, Q, Subquery, Window
from django.db.models.functions import RowNumber, TruncDate

from allocation.validity import active_during, business_tz, civil_date, period_start_dt, period_window
from metering.models import MeterReading
from tariffs.dynamic.fetch import coverage_gaps
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, Tariff, TariffCategory
from tariffs.pricing import DynamicSeries, is_active, quarter_bounds, quarterly_reference_price
from zev.models import PARTY_NAME_FIELDS, MeteringPoint, MeteringPointAssignment, Participant, PartyRole, ZevPartyRole
from zev.iban import is_valid_iban, normalize_iban

from .charges import CHARGE_SORT_ORDER, bearers_among, split_charge
from .document_parties import kept_account
from .payment_reference import payment_address_error
from .models import Charge, EmailLog, Invoice, InvoiceItem, InvoiceReadingImpact, InvoiceStatus
from .overlap import InvoiceOverlap, covering_invoice, load_overlaps, replacement_blockers, spans_cover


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


def _overlaps(valid_from: date, valid_to: date | None, start: date, end: date) -> bool:
    return valid_from <= end and (valid_to is None or valid_to >= start)


def _history_anchor(zev) -> date:
    """Oldest billing period considered for the ZEV (``start_date`` floor)."""
    return max(zev.start_date, HISTORY_FLOOR)


def _eligible_assignment_rows(
    participants: dict[int, "Participant"],
    assignments: list[tuple[int, int, date, date | None]],
    period_start: date,
    period_end: date,
) -> list[tuple[int, int, date, date]]:
    """(participant, meter point, effective start, effective end) for
    assignments whose holder is active in the period (the period-overview
    row membership)."""
    rows = []
    for pid, mp_id, vf, vt in assignments:
        participant = participants.get(pid)
        if participant is None:
            continue
        if not _overlaps(participant.valid_from, participant.valid_to, period_start, period_end):
            continue
        if not _overlaps(vf, vt, period_start, period_end):
            continue
        effective_start = max(period_start, vf)
        effective_end = min(period_end, vt if vt is not None else period_end)
        if effective_start <= effective_end:
            rows.append((pid, mp_id, effective_start, effective_end))
    return rows


def _billable_participant_ids_from(
    participants: dict[int, "Participant"],
    assignments: list[tuple[int, int, date, date | None]],
    period_start: date,
    period_end: date,
) -> set[int]:
    """Ids of the participants Generate must invoice for the period."""
    return {
        pid
        for pid, _mp_id, _start, _end in _eligible_assignment_rows(
            participants, assignments, period_start, period_end
        )
    }


def resolve_cockpit_period(zev, today: date | None = None) -> tuple[date, date] | None:
    """Most recent ENDED period with open work: a draft/approved invoice, or
    a billable participant missing one (partial batches stay open)."""
    today = today or date.today()
    if not _has_master_data(zev):
        return None
    interval = zev.billing_interval
    ended = [
        (start, period_end(start, interval))
        for start in period_starts(_history_anchor(zev), interval, today=today)
        if is_ended(period_end(start, interval), today)
    ]

    participants = {
        p.id: (p.valid_from, p.valid_to)
        for p in Participant.objects.filter(zev=zev).select_related(None).only("id", "valid_from", "valid_to")
    }
    assignments: dict[int, list[tuple[date, date | None]]] = {}
    for pid, valid_from, valid_to in (
        MeteringPointAssignment.objects.filter(metering_point__zev=zev)
        .values_list("participant_id", "valid_from", "valid_to")
    ):
        assignments.setdefault(pid, []).append((valid_from, valid_to))

    # Invoices cover only their exact (start, end) — a January invoice must
    # not count for the Jan–Mar quarter after an interval change — unless the
    # whole period is already settled by sent/paid sub-period invoices.
    # Cancelled invoices are not work: they neither cover a period nor gate it.
    # One query feeds all three structures below (was three full-table scans).
    generated_by_period: dict[tuple[date, date], set[int]] = {}
    pending_periods: set[tuple[date, date]] = set()
    settled_spans: dict[int, list[tuple[date, date]]] = {}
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
        eligible = [
            pid
            for pid, (valid_from, valid_to) in participants.items()
            if _overlaps(valid_from, valid_to, start, end)
            and any(
                _overlaps(vf, vt, start, end)
                for vf, vt in assignments.get(pid, ())
            )
        ]
        have = generated_by_period.get((start, end), set())
        open_participants = [
            pid
            for pid in eligible
            if pid not in have
            and not spans_cover(settled_spans.get(pid, ()), start, end)
        ]
        if open_participants:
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


def _has_master_data(zev) -> bool:
    return MeteringPoint.objects.filter(zev=zev).exists() and Participant.objects.filter(zev=zev).exists()


# Readiness steps

@dataclass
class StepResult:
    key: str
    status: str  # ok | warn | todo | done
    count: int
    total: int | None = None
    failed: int | None = None
    detail: str | None = None
    link: str | None = None
    # Structured fields the UI localizes from; `detail` is the English fallback.
    detail_data: dict = field(default_factory=dict)


def _load_energy_tariffs(zev) -> list[Tariff]:
    """Energy-mode and percentage tariffs with their price bands.

    A dynamic tariff is included regardless of ``category``: #530's own
    mapping table files a dynamic *grid* series under ``grid_fees`` rather
    than ``energy``, and the engine's ``TariffResolver`` prices it there too
    — it buckets purely on ``billing_mode``/``energy_type`` with no category
    filter (``engine.py`` builds it from every tariff of the ZEV). Excluding
    those tariffs here would let readiness report "ok" for a period the
    engine then refuses to generate, because a gap in a dynamic series is a
    hard error (``DynamicPriceGapError``), not a silent zero. A static
    tariff keeps the existing ``category=ENERGY`` restriction — that is a
    separate, pre-existing limitation this fix does not touch.
    """
    return list(
        Tariff.objects.filter(
            Q(category=TariffCategory.ENERGY) | Q(dynamic_source_id__isnull=False),
            zev=zev,
            billing_mode__in=[BillingMode.ENERGY, BillingMode.PERCENTAGE_OF_ENERGY],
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


def _tariff_is_priced_on(
    tariff: Tariff, day: date, dynamic_uncovered: dict, banded: set, reference_missing: dict,
) -> bool:
    """Whether ``tariff`` has an actual price to bill with on ``day``.

    A static tariff needs at least one price band — the engine falls back to
    the season's first band once any band exists, so the mere presence of a
    band (any season, any window) counts as coverage. A dynamic tariff instead
    needs its fetched series to have no gap that day: a band existing tells
    you nothing about whether a series was ever fetched, and the engine
    refuses to bill a gap rather than falling back to anything (#530). A
    premium tariff also needs its quarter's reference price.
    """
    if tariff.dynamic_source_id:
        if day in dynamic_uncovered.get(tariff.dynamic_source_id, ()):
            return False
        return not tariff.rmp_source_id or day not in reference_missing.get(tariff.rmp_source_id, ())
    return tariff.pk in banded


def _uncovered_tariff_days(
    energy_tariffs: list[Tariff],
    pct_tariffs: list[Tariff],
    start: date,
    end: date,
    dynamic_uncovered: dict | None = None,
    reference_missing: dict | None = None,
) -> list[date]:
    """Days the billing engine cannot price end-to-end.

    Every configured energy type — direct or percentage — must be priced every
    day: a priced tariff of one type must not mask a missing one of another.
    Nor may it mask an unpriced dynamic tariff of its own type (an HKN add-on
    beside a premium tariff, say): the engine bills every active tariff and
    refuses a dynamic one it cannot price. A percentage tariff prices its own
    energy type through the grid rate, so it needs a priced grid tariff on the
    days it applies.
    """
    dynamic_uncovered = dynamic_uncovered or {}
    reference_missing = reference_missing or {}
    needed_types = {t.energy_type for t in energy_tariffs} | {
        t.energy_type for t in pct_tariffs
    }
    if not needed_types:
        return []
    # Once per call, not per day: ``periods.all()`` clones a queryset each time.
    banded = {t.pk for t in (*energy_tariffs, *pct_tariffs) if len(t.periods.all()) > 0}
    uncovered: list[date] = []
    day = start
    while day <= end:
        priced: set = set()
        unpriced_dynamic: set = set()
        for t in energy_tariffs:
            if not is_active(t, day):
                continue
            if _tariff_is_priced_on(t, day, dynamic_uncovered, banded, reference_missing):
                priced.add(t.energy_type)
            elif t.dynamic_source_id:
                unpriced_dynamic.add(t.energy_type)
        covered = priced - unpriced_dynamic
        pct_active = [
            t
            for t in pct_tariffs
            if is_active(t, day) and t.pk in banded
        ]
        # A percentage tariff prices its own type through the grid rate: when
        # the grid is priced it covers its type, otherwise the grid itself
        # becomes an additional missing type for that day.
        day_needed = needed_types
        if pct_active and EnergyType.GRID in covered:
            covered = covered | {t.energy_type for t in pct_active}
        elif pct_active:
            day_needed = needed_types | {EnergyType.GRID}
        if day_needed - covered:
            uncovered.append(day)
        day += timedelta(days=1)
    return uncovered


def _tariffs_step_from_list(
    energy: list[Tariff],
    pct: list[Tariff],
    period_start: date,
    period_end: date,
    dynamic_uncovered: dict | None = None,
    reference_missing: dict | None = None,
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

    uncovered_days = _uncovered_tariff_days(
        energy, pct, period_start, period_end, dynamic_uncovered, reference_missing,
    )
    if not uncovered_days:
        return StepResult("tariffs", "ok", 0)
    ranges: list[dict] = []
    range_start = prev = uncovered_days[0]
    for day in uncovered_days[1:]:
        if day == prev + timedelta(days=1):
            prev = day
            continue
        ranges.append({"from": range_start.isoformat(), "to": prev.isoformat()})
        range_start = prev = day
    ranges.append({"from": range_start.isoformat(), "to": prev.isoformat()})

    visible = ranges[:4]
    extra = max(0, len(ranges) - len(visible))
    detail = "No energy tariff covers: " + ", ".join(
        _fmt_range_str(r["from"], r["to"]) for r in visible
    ) + ("…" if extra else "")
    return StepResult(
        "tariffs",
        "warn",
        len(uncovered_days),
        total=(period_end - period_start).days + 1,
        detail=detail,
        detail_data={"ranges": visible, "more_ranges": extra},
        link=tariffs_link,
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
    if step.detail is not None:
        data["detail"] = step.detail
    if step.detail_data:
        data["detail_data"] = step.detail_data
    if step.link is not None:
        data["link"] = step.link
    return data


def reading_days(mp_ids, first: date, last: date) -> dict[UUID, set[date]]:
    """Civil days from ``first`` to ``last`` with at least one reading, per metering point.

    On PostgreSQL this is one index probe per point and day (``LIMIT 1`` on the
    ``(point, timestamp, direction)`` index). Elsewhere the portable aggregate
    (``TruncDate``, never ``timestamp__date``, ADR 0026) gives the same days.
    """
    if not mp_ids:
        return {}
    if connection.vendor == "postgresql":
        with connection.cursor() as cursor:
            cursor.execute(
                f"""
                SELECT r.mp, array_agg(g.day::date)
                FROM unnest(%(mps)s::uuid[]) AS r(mp)
                CROSS JOIN generate_series(%(first)s::date, %(last)s::date, interval '1 day') AS g(day)
                CROSS JOIN LATERAL (
                    SELECT 1 FROM {MeterReading._meta.db_table} m
                    WHERE m.metering_point_id = r.mp
                      AND m.timestamp >= g.day::date::timestamp AT TIME ZONE %(tz)s
                      AND m.timestamp < (g.day::date + 1)::timestamp AT TIME ZONE %(tz)s
                    LIMIT 1
                ) AS hit
                GROUP BY r.mp
                """,
                {"mps": [str(mp) for mp in mp_ids], "first": first, "last": last, "tz": business_tz().key},
            )
            return {mp_id: set(mp_days) for mp_id, mp_days in cursor.fetchall()}
    start_dt, end_dt = period_window(first, last)
    days: dict[UUID, set[date]] = {}
    for mp_id, day in (
        MeterReading.objects.filter(metering_point_id__in=mp_ids, timestamp__gte=start_dt, timestamp__lt=end_dt)
        .annotate(day=TruncDate("timestamp", tzinfo=business_tz()))
        .values_list("metering_point_id", "day")
        .distinct()
        .order_by()
    ):
        days.setdefault(mp_id, set()).add(day)
    return days


@dataclass
class BulkData:
    meter_id_by_mp: dict[int, str]
    participants: dict[int, "Participant"]
    assignments: list[tuple[int, int, date, date | None]]  # (pid, mp, vf, vt)
    readings: dict[UUID, set[date]]  # meter -> days with a reading
    reading_counts: dict[UUID, dict[date, int]]  # meter -> {day: reading count}, meters with unassigned readings
    energy: list[Tariff]
    pct: list[Tariff]
    dynamic_uncovered: dict  # dynamic source id -> {uncovered day, ...}, span-wide
    reference_missing: dict  # premium rmp_source id -> {day without its quarter's point, ...}, span-wide
    invoice_rows: list[InvoiceOverlap]
    latest_email_status: dict[int, str]  # per invoice id
    impacts: list[tuple]  # open reading impacts: (invoice id, pid, ps, pe, status, number, name, delivery id, created)
    charges: list[Charge] = field(default_factory=list)  # dated in the span, participants prefetched
    drafts: list[Invoice] = field(default_factory=list)
    # What each draft already bills as one-off charges: invoice id -> (lines, total)
    draft_charge_lines: dict = field(default_factory=dict)
    draft_payment_address_issues: dict[UUID, dict] = field(default_factory=dict)
    # Payable drafts that approval would bill to an account other than the ZEV's current one.
    drafts_on_previous_account: set[UUID] = field(default_factory=set)


def _newest_email_logs_qs(zev):
    """The newest email log per invoice (statuses of live invoices only)."""
    return (
        EmailLog.objects.filter(invoice__zev=zev)
        .exclude(invoice__status__in=[InvoiceStatus.PAID, InvoiceStatus.CANCELLED])
        .annotate(
            _attempt_rank=Window(
                expression=RowNumber(),
                partition_by=[F("invoice_id")],
                order_by=["-created_at", "-id"],
            )
        )
        .filter(_attempt_rank=1)
    )


def _drafts_on_previous_account(zev, drafts: list[Invoice]) -> set[UUID]:
    """Drafts whose approval keeps an account the ZEV no longer uses; regenerating moves them to the current one."""
    current = normalize_iban(zev.bank_iban)
    return {
        invoice.pk for invoice in drafts
        if (kept := kept_account(invoice, zev.bank_iban)) is not None and normalize_iban(kept) != current
    }


def _draft_payment_address_issues(zev, drafts: list[Invoice]) -> dict[UUID, dict]:
    invoices = [invoice for invoice in drafts if invoice.reference_type in ("SCOR", "QRR")]
    if not invoices:
        return {}

    # Draft approval uses live addresses and the issuer in office at period end.
    ends = {invoice.period_end for invoice in invoices}
    issuer_roles = list(
        active_during(ZevPartyRole.objects.filter(zev=zev, role=PartyRole.ISSUER), min(ends), max(ends))
        .select_related("party")
        .order_by("-valid_from")
    )
    issuer_by_end = {
        day: next(
            (role.party for role in issuer_roles if role.valid_from <= day and (role.valid_to is None or day <= role.valid_to)),
            None,
        )
        for day in ends
    }
    issues = {}
    for invoice in invoices:
        issuer = issuer_by_end[invoice.period_end]
        recipient = invoice.participant.party
        missing = {}
        if not _has_payment_address(issuer):
            missing["issuer"] = issuer.display_name if issuer else None
        if not _has_payment_address(recipient):
            missing["recipient"] = recipient.display_name or invoice.invoice_number
        if missing:
            issues[invoice.pk] = missing
    return issues


def _load_bulk(zev, span_start: date, span_end: date) -> BulkData:
    meter_id_by_mp = dict(
        MeteringPoint.objects.filter(zev=zev).values_list("id", "meter_id")
    )
    mp_ids = list(meter_id_by_mp)
    participants = {
        p.id: p
        for p in Participant.objects.filter(zev=zev).only(
            "id", "valid_from", "valid_to", "allocation_weight", "party",
            *(f"party__{name}" for name in PARTY_NAME_FIELDS),
        )
    }
    assignments = list(
        MeteringPointAssignment.objects.filter(metering_point_id__in=mp_ids)
        .values_list("participant_id", "metering_point_id", "valid_from", "valid_to")
    )
    readings = reading_days(mp_ids, span_start, span_end)
    # Readings are counted only on meters with a reading no assignment covers (``_bulk_assignments``).
    unheld_days = dict(readings)
    for _pid, mp_id, vf, vt in assignments:
        unheld_days[mp_id] = {day for day in unheld_days.get(mp_id, ()) if day < vf or (vt is not None and day > vt)}
    unheld = [mp_id for mp_id, days in unheld_days.items() if days]
    start_dt, end_dt = period_window(span_start, span_end)
    reading_counts: dict[UUID, dict[date, int]] = {}
    if unheld:
        # The database buckets the days (never ``timestamp__date``, ADR 0026),
        # so only one row per meter and day reaches Python, not one per reading.
        reading_rows = (
            MeterReading.objects.filter(
                metering_point_id__in=unheld,
                timestamp__gte=start_dt,
                timestamp__lt=end_dt,
            )
            .annotate(day=TruncDate("timestamp", tzinfo=business_tz()))
            .values_list("metering_point_id", "day")
            .annotate(count=Count("id"))
            .order_by()
        )
        for mp_id, day, count in reading_rows:
            reading_counts.setdefault(mp_id, {})[day] = count
    tariffs = _load_energy_tariffs(zev)
    energy = [t for t in tariffs if t.billing_mode == BillingMode.ENERGY]
    pct = [t for t in tariffs if t.billing_mode == BillingMode.PERCENTAGE_OF_ENERGY]
    dynamic_source_ids = {t.dynamic_source_id for t in tariffs if t.dynamic_source_id}
    dynamic_uncovered = _dynamic_uncovered_days_by_source(dynamic_source_ids, span_start, span_end)
    reference_missing = _quarterly_reference_missing_days(
        {t.rmp_source_id for t in tariffs if t.rmp_source_id}, span_start, span_end,
    )
    # Newest first per participant so `_bulk_invoice_steps` picks the same
    # invoice as the single-period path when duplicates exist. Bounded to the
    # requested span so old ZEVs don't load their entire invoice history.
    invoices = load_overlaps(
        Invoice.objects.filter(zev=zev).order_by("participant_id", "-created_at", "-id"),
        span_start, span_end,
    )
    latest_email_status: dict[int, str] = {}
    for invoice_id, status in _newest_email_logs_qs(zev).values_list(
        "invoice_id", "status"
    ):
        latest_email_status.setdefault(invoice_id, status)
    drafts = list(
        Invoice.objects.filter(
            zev=zev, status=InvoiceStatus.DRAFT,
            period_start__lte=span_end, period_end__gte=span_start,
        ).select_related("participant__party")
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
    draft_charge_lines: dict = {}
    if drafts:
        for invoice_id, total in InvoiceItem.objects.filter(
            invoice_id__in=[draft.pk for draft in drafts], sort_order=CHARGE_SORT_ORDER,
        ).values_list("invoice_id", "total_chf"):
            lines, running = draft_charge_lines.get(invoice_id, (0, Decimal("0")))
            draft_charge_lines[invoice_id] = (lines + 1, running + total)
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
    payable_drafts = [draft for draft in drafts if draft.amount_due_chf > 0]
    return BulkData(
        meter_id_by_mp=meter_id_by_mp,
        participants=participants,
        assignments=assignments,
        readings=readings,
        reading_counts=reading_counts,
        energy=energy,
        pct=pct,
        dynamic_uncovered=dynamic_uncovered,
        reference_missing=reference_missing,
        invoice_rows=invoices,
        latest_email_status=latest_email_status,
        charges=charges,
        drafts=drafts,
        draft_charge_lines=draft_charge_lines,
        draft_payment_address_issues=_draft_payment_address_issues(zev, payable_drafts),
        drafts_on_previous_account=_drafts_on_previous_account(zev, payable_drafts),
        impacts=impacts,
    )


def _bulk_metering(data: BulkData, period_start: date, period_end: date) -> StepResult:
    eligible = [
        (mp_id, eff_start, eff_end)
        for _pid, mp_id, eff_start, eff_end in _eligible_assignment_rows(
            data.participants, data.assignments, period_start, period_end
        )
    ]
    if not eligible:
        return StepResult("metering", "ok", 0)

    windows_by_mp: dict[int, list[tuple[date, date]]] = {}
    for mp_id, eff_start, eff_end in eligible:
        windows_by_mp.setdefault(mp_id, []).append((eff_start, eff_end))

    meter_gaps: list[dict] = []
    missing_days_total = 0
    for mp_id in sorted(windows_by_mp):
        expected: set[date] = set()
        for eff_start, eff_end in windows_by_mp[mp_id]:
            day = eff_start
            while day <= eff_end:
                expected.add(day)
                day += timedelta(days=1)
        missing = sorted(expected - data.readings.get(mp_id, set()))
        if missing:
            meter_gaps.append(
                {
                    "meter_id": data.meter_id_by_mp.get(mp_id, str(mp_id)),
                    "missing_days": len(missing),
                    "from": missing[0].isoformat(),
                    "to": missing[-1].isoformat(),
                }
            )
            missing_days_total += len(missing)

    total_points = len(windows_by_mp)
    if not meter_gaps:
        return StepResult("metering", "ok", 0, total=total_points)
    visible = meter_gaps[:3]
    extra = max(0, len(meter_gaps) - len(visible))
    detail_meters = ", ".join(
        f"{g['meter_id']}: {g['missing_days']} day(s) missing" for g in visible
    ) + (", …" if extra else "")
    return StepResult(
        "metering",
        "warn",
        len(meter_gaps),
        total=total_points,
        detail=(
            f"{len(meter_gaps)} point(s) with gaps totalling "
            f"{missing_days_total} day(s)"
            + (f"; {detail_meters}" if detail_meters else "")
        ),
        detail_data={
            "missing_days": missing_days_total,
            "meters": visible,
            "more_meters": extra,
        },
        link=f"/metering/quality?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}",
    )


def _bulk_assignments(data: BulkData, period_start: date, period_end: date) -> StepResult:
    windows_by_mp: dict[int, list[tuple[date, date | None]]] = {}
    for _pid, mp_id, vf, vt in data.assignments:
        windows_by_mp.setdefault(mp_id, []).append((vf, vt))
    unassigned_days: set[date] = set()
    unassigned_readings = 0
    for mp_id, days in data.reading_counts.items():
        for day, count in days.items():
            if day < period_start or day > period_end:
                continue
            windows = windows_by_mp.get(mp_id, ())
            if not any(vf <= day and (vt is None or vt >= day) for vf, vt in windows):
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
        previous_account = sum(1 for row in invoice_map.values() if row.id in data.drafts_on_previous_account)
        if previous_account:
            detail_data["drafts_on_previous_account"] = previous_account
            detail += f"; {previous_account} use a previous bank account (regenerate to use the current one)"
        approved_step = StepResult(
            "approved", "todo", draft, total=pool_size,
            detail=detail, link=link,
            detail_data=detail_data,
        )
    else:
        approved_step = StepResult("approved", "done", 0, total=pool_size)

    awaiting_send = approved
    if not pool_size:
        sent_step = StepResult("sent", "done", 0, total=0)
    elif awaiting_send or failed_emails:
        detail = (
            (f"{awaiting_send} approved invoice(s) not sent" if awaiting_send else "")
            + (
                f"; {len(failed_emails)} failed email delivery"
                + ("s" if len(failed_emails) != 1 else "")
                if failed_emails
                else ""
            )
        )
        sent_step = StepResult(
            "sent", "todo", awaiting_send, total=pool_size,
            failed=len(failed_emails) or None,
            detail=detail or None,
            link=link if (awaiting_send or failed_emails) else None,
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


def _bulk_charges(data: BulkData, period_start: date, period_end: date) -> StepResult:
    """One-off charges (#924) dated in the period.

    ``todo`` when a draft no longer bills the charges that apply to it (it would
    be approved with a line that is gone, or without one that is new): a charge
    changed after the draft was generated, or was deleted, re-dated or taken off
    a participant. ``warn`` when nobody can be billed for a charge. An issued
    invoice is never stale: the charge is locked then.
    """
    participants = list(data.participants.values())
    shares_by_charge = {}
    for charge in data.charges:
        bearers = bearers_among(
            participants, charge.charge_date, charge.allocation, [p.pk for p in charge.participants.all()],
        )
        shares_by_charge[charge.pk] = split_charge(charge.amount_chf, charge.split_key, bearers)
    charges = [c for c in data.charges if period_start <= c.charge_date <= period_end]
    unbilled = [c.description for c in charges if not shares_by_charge[c.pk]]
    stale = 0
    for draft in data.drafts:
        if draft.period_start > period_end or draft.period_end < period_start:
            continue
        due = [
            c for c in data.charges
            if draft.period_start <= c.charge_date <= draft.period_end and draft.participant_id in shares_by_charge[c.pk]
        ]
        expected = (len(due), sum((shares_by_charge[c.pk][draft.participant_id] for c in due), Decimal("0")))
        if (
            data.draft_charge_lines.get(draft.pk, (0, Decimal("0"))) != expected
            or any(draft.created_at < c.updated_at for c in due)
        ):
            stale += 1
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
            detail=f"{stale} draft invoice(s) predate a charge change and need regenerating",
            detail_data=detail_data, link=link,
        )
    if unbilled:
        return StepResult(
            "charges", "warn", len(charges),
            detail=f"{len(unbilled)} charge(s) have no participant to bill",
            detail_data=detail_data,
        )
    return StepResult("charges", "done", len(charges))


def _bulk_generation_steps(data: BulkData, period_start: date, period_end: date) -> tuple[StepResult, StepResult]:
    link = f"/billing/invoices?period_start={period_start.isoformat()}&period_end={period_end.isoformat()}"
    billable = _billable_participant_ids_from(
        data.participants, data.assignments, period_start, period_end
    )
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
    generated, generation_conflicts = _bulk_generation_steps(data, period_start, period_end)
    steps = [
        _bulk_metering(data, period_start, period_end),
        _bulk_assignments(data, period_start, period_end),
        _tariffs_step_from_list(
            data.energy, data.pct, period_start, period_end, data.dynamic_uncovered, data.reference_missing,
        ),
        generation_conflicts,
        _bulk_data_corrections(data, period_start, period_end),
        # Between "generated" and "approved": stale drafts are regenerated before approval.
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
    return party is not None and not payment_address_error(party.address_line1, party.postal_code, party.city)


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
    """Setup/completeness state, independent of any billing period.

    ``complete`` is False only for actionable setup omissions: no master data
    at all, or active participants with no current-or-future billable
    assignment (readings-independent, so first-run ZEVs are caught before any
    metering exists). Historical zero-billable periods are not setup gaps —
    they never reach this block. A blank IBAN stays advisory: reported via
    ``billing_settings_complete`` (mirrored in the legacy
    ``settings_complete`` flag) without failing ``complete`` or gating
    generation. The IBAN is the one billing setting that is blank-able on the
    model yet required to issue a payable QR-Rechnung — payment terms default
    to 30 days and VAT registration is enforced by Zev.clean(). The issuer is
    advisory the same way (``issuer_complete``/``issuer_missing``/
    ``issuer_link``). Drafts with structured references need complete
    addresses before approval, which the period's approval step reports.
    """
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
    emails (per-recipient), overdue invoices and participant-validity endings.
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
            _newest_email_logs_qs(zev)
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

    # 2. Overdue sent invoices, most overdue first.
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

    # 3. Participant ending (or ended) while still holding assignments,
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
