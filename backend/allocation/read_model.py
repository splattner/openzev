"""Allocate each meter's readings against physical ZEV totals (ADR 0013).

``community_totals_by_timestamp`` includes every meter, even during assignment gaps.
``iter_allocated_readings`` resolves the holder at each timestamp and splits the
reading against those totals. Unassigned readings have ``holder_id is None``.

Callers decide how to price, aggregate or report the resulting shares.
"""

import uuid
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from django.db import models

from metering.models import MeterReading, ReadingDirection
from zev.models import MeteringPointType, Participant

from .split import (
    ConsumptionSplit,
    ProductionSplit,
    split_consumption,
    split_production,
)
from .validity import DateWindow
from .windows import AssignmentWindows

CONSUMPTION_METER_TYPES = [MeteringPointType.CONSUMPTION, MeteringPointType.BIDIRECTIONAL]
PRODUCTION_METER_TYPES = [MeteringPointType.PRODUCTION, MeteringPointType.BIDIRECTIONAL]

METER_DIRECTION_Q = (
    models.Q(metering_point__meter_type__in=CONSUMPTION_METER_TYPES, direction=ReadingDirection.IN)
    | models.Q(metering_point__meter_type__in=PRODUCTION_METER_TYPES, direction=ReadingDirection.OUT)
)

CONSUMPTION = "consumption"
PRODUCTION = "production"

_KINDS = {
    CONSUMPTION: (CONSUMPTION_METER_TYPES, ReadingDirection.IN),
    PRODUCTION: (PRODUCTION_METER_TYPES, ReadingDirection.OUT),
}

ParticipantShareWindow = tuple[uuid.UUID, date, date | None, Decimal]
ParticipantSharesByDate = dict[date, dict[uuid.UUID, Decimal]]


def eligible_participant_shares(
    zev,
    period_start: date,
    period_end: date,
    *,
    windows: list[ParticipantShareWindow] | None = None,
) -> ParticipantSharesByDate:
    """Return ``{day: {participant_id: normalized_weight}}``.

    A missing date means nobody was eligible. Each included day's shares
    sum to one within decimal precision.
    """
    if windows is None:
        windows = (
            Participant.objects.filter(zev=zev)
            .active_during(period_start, period_end)
            .values_list("id", "valid_from", "valid_to", "allocation_weight")
        )
    participants = [
        (participant_id, DateWindow(valid_from, valid_to), weight)
        for participant_id, valid_from, valid_to, weight in windows
    ]

    shares: ParticipantSharesByDate = {}
    for day in DateWindow(period_start, period_end).days():
        eligible = [
            (participant_id, weight) for participant_id, window, weight in participants
            if window.contains(day)
        ]
        if eligible:
            total_weight = sum(weight for _pid, weight in eligible)
            shares[day] = {pid: weight / total_weight for pid, weight in eligible}

    return shares


def community_allocation_readings(zev, start_dt: datetime, end_dt: datetime, *, kind=None):
    """Readings contributing to the physical pool, including unassigned meters."""
    readings = MeterReading.objects.filter(
        metering_point__zev=zev, timestamp__gte=start_dt, timestamp__lt=end_dt,
    )
    if kind is not None:
        meter_types, direction = _KINDS[kind]
        return readings.filter(metering_point__meter_type__in=meter_types, direction=direction)
    return readings.filter(METER_DIRECTION_Q)


def community_totals_by_timestamp(zev, start_dt: datetime, end_dt: datetime) -> tuple[dict, dict]:
    """Physical per-timestamp community totals for ``zev`` in ``[start_dt, end_dt)``.

    Returns ``(consumption_by_ts, production_by_ts)``, each mapping a UTC
    timestamp to the summed kWh across every metering point of the relevant
    type. ``zev`` is a ``Zev`` instance or its pk. *Physical* means the totals
    cover every meter regardless of assignment (ADR 0013 pool decision): a
    never-assigned meter still feeds the pool even though its readings are
    billed to nobody.
    """

    def _by_ts(kind) -> dict:
        return {
            row["timestamp"]: row["total_kwh"] or Decimal("0")
            for row in community_allocation_readings(zev, start_dt, end_dt, kind=kind)
            .values("timestamp")
            .annotate(total_kwh=models.Sum("energy_kwh"))
        }

    return (
        _by_ts(CONSUMPTION),
        _by_ts(PRODUCTION),
    )


@dataclass(frozen=True)
class AllocatedReading:
    """One reading, resolved to a holder and split.

    ``energy_kwh`` is the reading of that metering point at that
    timestamp; ``zev_consumption_kwh``/``zev_production_kwh`` are the physical
    community totals the split was computed against. ``holder_id`` is the
    participant's UUID (``Participant.id`` is a ``UUIDField``) or ``None`` for a
    gap reading (no assignment active at the timestamp) — the literal holder of
    record even when ``allocation_mode`` is ``"community"``, kept for
    provenance. ``allocation_mode`` is ``"personal"``/``"community"``, or
    ``None`` for a gap reading. Consumers that must not attribute a community
    reading to its holder personally should branch on ``allocation_mode``
    rather than assuming a non-``None`` ``holder_id`` means "bill this person".
    ``split`` is ``None`` when the caller passed ``with_split=False``.
    ``reading_resolution`` is the measurement interval stored on the reading.
    """

    metering_point_id: uuid.UUID
    timestamp: datetime
    reading_resolution: str
    holder_id: uuid.UUID | None
    allocation_mode: str | None
    energy_kwh: Decimal
    zev_consumption_kwh: Decimal
    zev_production_kwh: Decimal
    split: ConsumptionSplit | ProductionSplit | None


def iter_allocated_readings(
    zev,
    start_dt: datetime,
    end_dt: datetime,
    *,
    kind: str,
    windows: AssignmentWindows,
    consumption_by_ts: dict | None = None,
    production_by_ts: dict | None = None,
    with_split: bool = True,
    metering_point_ids=None,
):
    """Yield an :class:`AllocatedReading` per reading, in no particular order.

    ``kind`` is :data:`CONSUMPTION` or :data:`PRODUCTION`. ``windows`` resolves
    the holder at each timestamp (callers pass their ``AssignmentWindows.for_zev``
    so the index is fetched once and can be reused elsewhere). The physical
    community totals are fetched once via :func:`community_totals_by_timestamp`
    unless precomputed maps are passed in.

    The reading filter uses the caller's ``[start_dt, end_dt)`` bounds exactly,
    so migrating a consumer keeps its reading set byte-identical.
    ``metering_point_ids`` limits the yielded readings to those meters; the
    totals they are split against still cover the whole community.

    ``with_split`` controls whether the per-reading split is computed. The
    default (``True``) runs ``split_consumption``/``split_production`` — and
    their fail-fast non-negative contracts — for every yielded reading, which is
    what the invoice engine and the consumption PDF stats want. A consumer that
    only needs holder-attributed totals (e.g. the PDF stats production loop,
    which sums each holder's production and never reads ``.split``) passes
    ``False``: the split is skipped, so a corrupt reading (a meter correction
    or bad import with a negative ``energy_kwh``) is attributed to its holder
    instead of raising for the whole community. The fail-fast contract on a
    participant's *own* readings is still enforced by the invoice engine, which
    iterates that participant's meters and calls ``split_production`` directly.
    """
    if kind not in _KINDS:
        raise ValueError(f"kind must be CONSUMPTION or PRODUCTION, got {kind!r}")

    if consumption_by_ts is None or production_by_ts is None:
        fetched_cons, fetched_prod = community_totals_by_timestamp(zev, start_dt, end_dt)
        if consumption_by_ts is None:
            consumption_by_ts = fetched_cons
        if production_by_ts is None:
            production_by_ts = fetched_prod

    readings = community_allocation_readings(zev, start_dt, end_dt, kind=kind)
    if metering_point_ids is not None:
        readings = readings.filter(metering_point_id__in=metering_point_ids)
    # Streamed, because a large community has close to a million readings per quarter.
    # A meter has at most one reading per timestamp and direction, so nothing needs summing.
    rows = readings.order_by().values_list(
        "metering_point_id", "timestamp", "resolution", "energy_kwh"
    ).iterator(chunk_size=5000)

    for metering_point_id, ts, resolution, energy_kwh in rows:
        zev_consumption = consumption_by_ts.get(ts, Decimal("0"))
        zev_production = production_by_ts.get(ts, Decimal("0"))
        if not with_split:
            split = None
        elif kind == CONSUMPTION:
            split = split_consumption(energy_kwh, zev_consumption, zev_production)
        else:
            split = split_production(energy_kwh, zev_production, zev_consumption)
        assignment = windows.assignment_at(metering_point_id, ts)
        yield AllocatedReading(
            metering_point_id=metering_point_id,
            timestamp=ts,
            reading_resolution=resolution,
            holder_id=assignment.holder_id if assignment is not None else None,
            allocation_mode=assignment.allocation_mode if assignment is not None else None,
            energy_kwh=energy_kwh,
            zev_consumption_kwh=zev_consumption,
            zev_production_kwh=zev_production,
            split=split,
        )
