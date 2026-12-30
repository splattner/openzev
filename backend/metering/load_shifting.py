"""Historical, personal load-shifting experiments. No endpoint or stored result."""

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from allocation.errors import AllocationError
from allocation.validity import civil_date, period_window, wall_clock
from invoices.engine import DynamicTariffError
from invoices.replay import ConsumptionReplay, MissingRate, consumption_replay
from tariffs.models import EnergyType
from tariffs.periods import months_of, weekdays_of

from .models import READING_DURATIONS, ReadingResolution
from .savings import SavingsRange, consumption_meter_counts, personal_solar_assignments, replay_participant

QUARTER = READING_DURATIONS[ReadingResolution.FIFTEEN_MIN]
ZERO = Decimal(0)
MIN_WEEKS = 3
MAX_SHARE_PCT = 25


class LoadShiftParams(SavingsRange):
    participant_id = serializers.UUIDField()
    share_pct = serializers.IntegerField(min_value=1, max_value=MAX_SHARE_PCT)

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if attrs["date_to"] >= civil_date(timezone.now()):
            raise serializers.ValidationError({"date_to": "Choose a closed Swiss day."})
        return attrs


def simulate_load_shift(user, *, zev_id, participant_id, date_from, date_to, share_pct=MAX_SHARE_PCT):
    params = LoadShiftParams(data={
        "zev_id": zev_id, "participant_id": participant_id, "date_from": date_from,
        "date_to": date_to, "share_pct": share_pct,
    })
    params.is_valid(raise_exception=True)
    data = params.validated_data
    participant = replay_participant(user, data["zev_id"], data["participant_id"])
    start, end = data["date_from"], data["date_to"]
    if start < participant.valid_from:
        return {"unavailable": "outside_participation"}
    if (end - start).days + 1 < MIN_WEEKS * 7:
        return {"unavailable": "insufficient_weeks"}
    try:
        months = consumption_replay(participant, start, end)
        counts = consumption_meter_counts(participant, start, end)
        result = compare_windows(months, counts, start, end, data["share_pct"])
        if not result["unavailable"]:
            result["behind_meter"] = personal_solar_assignments(participant, start, end).exists()
        return result
    except (MissingRate, DynamicTariffError):
        return {"unavailable": "tariff"}
    except AllocationError:
        return {"unavailable": "allocation"}


@dataclass(frozen=True)
class _Move:
    source: int
    target: int
    hours: int

    def pairs(self, covered):
        # Both windows are on the same side of the Swiss clock change.
        offset = timedelta(hours=self.target - self.source)
        return {
            ts: ts + offset for ts in covered
            if self.source <= wall_clock(ts).hour < self.source + self.hours and ts + offset in covered
        }

    def window(self, hour):
        return {"from": f"{hour:02}:00", "to": f"{hour + self.hours:02}:00"}


def _grid_edges(rates, day):
    for tariff in rates.energy(EnergyType.GRID, day) + rates.percentage(EnergyType.GRID, day):
        for band in tariff.periods.all():
            if day.month in months_of(band) and day.weekday() in weekdays_of(band):
                yield band.time_from
                yield band.time_to


def _moves(months):
    """Try the solar and late-evening windows first, then earlier grid-band changes."""
    yield _Move(18, 11, 4)
    yield _Move(7, 11, 2)
    yield _Move(20, 22, 2)
    # A band edge only suggests a window. The replay prices each day, including weekends.
    edges = set()
    for month in months.values():
        for day in {row.day for row in month.readings}:
            edges.update(_grid_edges(month.rates, day))
    for hour in range(18, 22):
        if time(hour) in edges:
            yield _Move(hour - 2, hour, 2)


def _profile(months, counts):
    """Count a quarter once, only when every expected meter and a personal reading are present."""
    present = Counter()
    own = defaultdict(Decimal)
    shared = False
    for month in months.values():
        for row in month.readings:
            ts = row.timestamp
            if row.reading_resolution != ReadingResolution.FIFTEEN_MIN or ts.minute % 15 or ts.second or ts.microsecond:
                return None
            if ts not in month.consumption:
                raise AllocationError("Missing community demand for a purchase.")
            present[ts] += 1
            if row.community_share is None:
                own[ts] += row.energy_kwh
            else:
                shared = True
    covered = {ts: kwh for ts, kwh in own.items() if present[ts] == counts[civil_date(ts)]}
    return covered, bool(own), shared


def _hourly_profile(months, covered):
    """Only the participant's load and frequency of spare production, never pool quantities."""
    samples, load, surplus = Counter(), defaultdict(Decimal), Counter()
    for ts, kwh in covered.items():
        local = wall_clock(ts)
        hour = local.hour
        month = months[local.date().replace(day=1)]
        samples[hour] += 1
        load[hour] += kwh
        surplus[hour] += month.production.get(ts, ZERO) > month.consumption[ts]
    return [
        {
            "hour": hour, "quarters": samples[hour],
            "mean_personal_kwh_per_quarter": load[hour] / samples[hour] if samples[hour] else None,
            "surplus_pct": Decimal(surplus[hour] * 100) / samples[hour] if samples[hour] else None,
        }
        for hour in range(24)
    ]


def _shift(month: ConsumptionReplay, pairs: dict[datetime, datetime], fraction: Decimal) -> ConsumptionReplay:
    # All months share the original physical maps. Copy only the instants this month prices.
    demand = {row.timestamp: month.consumption[row.timestamp] for row in month.readings}
    readings = month.readings.copy()
    # Keep one reading per meter and quarter. Splitting a fully local purchase
    # into two rows can introduce a positive Decimal grid remainder.
    targets = set(pairs.values())
    destinations = {
        (row.assignment_id, row.timestamp): i for i, row in enumerate(readings)
        if row.community_share is None and row.timestamp in targets
    }
    for i, row in enumerate(month.readings):
        target = pairs.get(row.timestamp)
        if target is None or row.community_share is not None or not row.energy_kwh:
            continue
        j = destinations.get((row.assignment_id, target))
        if j is None:
            raise AllocationError("Missing destination for a personal meter.")
        destination = readings[j]
        moved = row.energy_kwh * fraction
        demand[row.timestamp] -= moved
        demand[target] += moved
        readings[i] = row._replace(energy_kwh=row.energy_kwh - moved)
        readings[j] = destination._replace(energy_kwh=destination.energy_kwh + moved)
    return replace(month, readings=readings, consumption=demand)


def _price(months, start, weeks):
    """Monthly purchase totals plus separate evidence for complete seven-day blocks."""
    chf = local = grid = ZERO
    weekly = [ZERO] * weeks
    for month in months:
        totals = month.price().totals
        chf += totals.total_chf
        local += totals.total_local_kwh
        grid += totals.total_grid_kwh
        by_week = defaultdict(list)
        for row in month.readings:
            week = (row.day - start).days // 7
            if week < weeks:
                by_week[week].append(row)
        for week, readings in by_week.items():
            weekly[week] += replace(month, readings=readings).price().totals.total_chf
    return {"total_chf": chf, "local_kwh": local, "grid_kwh": grid}, weekly


def compare_windows(
    months: dict[date, ConsumptionReplay], counts: Counter, start: date, end: date, share_pct: int,
) -> dict:
    """Compare purchases clipped to the range and keyed by the first of each Swiss month."""
    days = (end - start).days + 1
    weeks = days // 7
    if weeks < MIN_WEEKS:
        return {"unavailable": "insufficient_weeks"}
    profile = _profile(months, counts)
    if profile is None:
        return {"unavailable": "quarter_hour_required"}
    covered, personal, shared = profile
    if not personal:
        return {"unavailable": "no_personal_readings"}
    lo, hi = period_window(start, end)
    expected = (hi - lo) // QUARTER
    minimum = max(Decimal("0.95"), Decimal(str(settings.SUPPLEMENTARY_MIN_COVERAGE)))
    evidence = {
        "coverage_pct": Decimal(100 * len(covered)) / expected, "minimum_pct": minimum * 100,
        "share_pct": share_pct, "weeks": weeks, "includes_shared": shared,
    }
    if len(covered) < expected * minimum:
        return {"unavailable": "low_coverage", **evidence}

    actual, weekly = _price(months.values(), start, weeks)
    fraction = Decimal(share_pct) / 100
    best = None
    reason = "no_tested_move_saves"
    for move in _moves(months):
        pairs = move.pairs(covered)
        expected_pairs = days * move.hours * 4
        if len(pairs) < expected_pairs * minimum:
            if reason == "no_tested_move_saves":
                reason = "low_window_coverage"
            continue
        source_kwh = sum(covered[ts] for ts in pairs)
        if not source_kwh:
            continue
        alternative = (_shift(month, pairs, fraction) for month in months.values())
        shifted, shifted_weekly = _price(alternative, start, weeks)
        saved = actual["total_chf"] - shifted["total_chf"]
        if saved <= 0:
            continue
        wins = sum(after < before for before, after in zip(weekly, shifted_weekly, strict=True))
        if wins < MIN_WEEKS or wins * 2 <= weeks:
            reason = "unstable"
            continue
        if best is None or saved > best["saved_chf"]:
            best = {
                "source": move.window(move.source), "target": move.window(move.target),
                "paired_pct": Decimal(100 * len(pairs)) / expected_pairs, "saving_weeks": wins,
                "source_kwh": source_kwh, "moved_kwh": source_kwh * fraction,
                "actual": actual, "shifted": shifted, "saved_chf": saved,
                "delta_local_kwh": shifted["local_kwh"] - actual["local_kwh"],
            }
    if best is None:
        return {"unavailable": reason, **evidence}
    return {"unavailable": None, **evidence, **best, "hourly_profile": _hourly_profile(months, covered)}
