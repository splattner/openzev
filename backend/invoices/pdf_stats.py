"""Invoice PDF statistics — savings, period stats, and energy summary computations."""

from decimal import Decimal

from allocation.read_model import (
    CONSUMPTION,
    PRODUCTION,
    ParticipantSharesByDate,
    community_totals_by_timestamp,
    eligible_participant_shares,
    iter_allocated_readings,
)
from allocation.validity import civil_date, period_window
from allocation.windows import AssignmentWindows
from metering.analytics import _participant_names


def local_savings(invoices) -> dict[str, float] | None:
    """Compare local purchases with their cost at the average grid rate.

    Free and negatively priced local energy counts. Returns ``None`` without local and
    grid purchases to compare, or when local energy was not cheaper.
    """
    from .models import InvoiceItem

    local_kwh = float(sum(invoice.total_local_kwh for invoice in invoices))
    grid_kwh = float(sum(invoice.total_grid_kwh for invoice in invoices))
    if local_kwh <= 0 or grid_kwh <= 0:
        return None

    items = [item for invoice in invoices for item in invoice.items.all()]
    purchases = [i for i in items if i.item_type == InvoiceItem.ItemType.LOCAL_ENERGY and not i.sold]
    grid_chf = sum(float(i.total_chf) for i in items if i.item_type == InvoiceItem.ItemType.GRID_ENERGY)
    if not purchases or grid_chf <= 0:
        return None

    local_chf = sum(float(i.total_chf) for i in purchases)
    local_rp = local_chf / local_kwh * 100
    grid_rp = grid_chf / grid_kwh * 100
    if local_rp >= grid_rp:
        return None

    hypothetical_chf = local_kwh * grid_rp / 100
    return {
        "local_kwh": local_kwh,
        "local_chf": local_chf,
        "local_rp": local_rp,
        "grid_rp": grid_rp,
        "hypothetical_chf": hypothetical_chf,
        "saved_chf": hypothetical_chf - local_chf,
    }


def format_savings(savings: dict[str, float]) -> dict[str, str]:
    return {key: f"{value:.2f}" for key, value in savings.items()}


def _build_savings_data(invoice, tr: dict) -> dict | None:
    """Display-ready savings of one invoice, with the shares of the savings bar."""
    savings = local_savings([invoice])
    if savings is None:
        return None
    # A negative local price saves more than the grid cost. The bar stops at its full width.
    savings_bar_pct = min(round(savings["saved_chf"] / savings["hypothetical_chf"] * 100, 1), 100.0)
    return {
        **format_savings(savings),
        "saved_rp": f"{savings['grid_rp'] - savings['local_rp']:.2f}",
        "bar_pct": str(round(100 - savings_bar_pct, 1)),
        "savings_bar_pct": str(savings_bar_pct),
    }


def _compute_period_participant_stats(
    invoice,
    *,
    shares_by_date: ParticipantSharesByDate | None = None,
    zev_totals_by_ts: tuple[dict, dict] | None = None,
    assignment_windows: AssignmentWindows | None = None,
) -> tuple[dict, list[dict]]:
    """Compute ZEV-level totals and per-participant energy stats for the invoice
    period, using the same local-pool allocation logic as the dashboard.

    Returns (totals, participant_stats) where:
      totals = {produced_kwh, consumed_kwh, imported_kwh, exported_kwh}
      participant_stats = [{participant_id, participant_name, total_consumed_kwh,
                            total_produced_kwh, from_zev_kwh, from_grid_kwh}, ...]

    Batch callers may provide the ZEV totals and assignment windows already
    held by their period context.
    """
    zev = invoice.zev
    ps = invoice.period_start
    pe = invoice.period_end
    start_dt, end_dt = period_window(ps, pe)

    # Physical per-timestamp community totals — every meter in the ZEV
    # regardless of assignment (ADR 0013): unassigned meters still feed the
    # community pool, even though their readings are billed to nobody.
    # Attribution to participants happens per timestamp below.
    if zev_totals_by_ts is None:
        zev_totals_by_ts = community_totals_by_timestamp(zev, start_dt, end_dt)
    cons_by_ts, prod_by_ts = zev_totals_by_ts

    totals = {"produced_kwh": Decimal("0"), "consumed_kwh": Decimal("0"),
              "imported_kwh": Decimal("0"), "exported_kwh": Decimal("0")}
    all_ts = set(cons_by_ts) | set(prod_by_ts)
    for ts in all_ts:
        c = cons_by_ts.get(ts, Decimal("0"))
        p = prod_by_ts.get(ts, Decimal("0"))
        totals["consumed_kwh"] += c
        totals["produced_kwh"] += p
        totals["imported_kwh"] += max(c - p, Decimal("0"))
        totals["exported_kwh"] += max(p - c, Decimal("0"))

    # Per-participant consumption with local-pool allocation (ADR 0013): each
    # reading is attributed to the holder active at its timestamp — a
    # period-level join would fan out every reading across every assignment
    # overlapping the period and double-count transfers. Readings in an
    # assignment gap (holder None) belong to no participant.
    windows = assignment_windows
    if windows is None:
        windows = AssignmentWindows.for_zev(zev, ps, pe)

    # Weight shares for community-allocated readings, keyed by UTC civil date
    # — matches participant_on/assignment_at's date granularity. Fetched once
    # regardless of whether this period has any community meter.
    if shares_by_date is None:
        shares_by_date = eligible_participant_shares(zev, ps, pe)

    # Names are keyed off the assignment windows *and* every participant who
    # ever receives a community share — not just literal holders, since a
    # community-only participant (never the holder of record for any meter)
    # would otherwise appear with an empty name. The invoice is a historical
    # document, so a holder who has since left the ZEV must keep their name.
    share_participant_ids = {
        pid for day_shares in shares_by_date.values() for pid in day_shares
    }
    participant_names = _participant_names(windows.participant_ids | share_participant_ids)

    participant_map: dict[str, dict] = {}

    def _entry(pid: str) -> dict:
        if pid not in participant_map:
            participant_map[pid] = {
                "participant_id": pid,
                "participant_name": participant_names.get(pid, ""),
                "total_consumed_kwh": Decimal("0"),
                "total_produced_kwh": Decimal("0"),
                "from_zev_kwh": Decimal("0"),
                "from_grid_kwh": Decimal("0"),
            }
        return participant_map[pid]

    for reading in iter_allocated_readings(
        zev, start_dt, end_dt, kind=CONSUMPTION, windows=windows,
        consumption_by_ts=cons_by_ts, production_by_ts=prod_by_ts,
    ):
        if reading.holder_id is None:
            continue
        if reading.allocation_mode == "community":
            day = civil_date(reading.timestamp)
            for pid, share in shares_by_date.get(day, {}).items():
                entry = _entry(str(pid))
                entry["total_consumed_kwh"] += reading.energy_kwh * share
                entry["from_zev_kwh"] += reading.split.local_kwh * share
                entry["from_grid_kwh"] += reading.split.grid_kwh * share
            continue
        entry = _entry(str(reading.holder_id))
        entry["total_consumed_kwh"] += reading.energy_kwh
        entry["from_zev_kwh"] += reading.split.local_kwh
        entry["from_grid_kwh"] += reading.split.grid_kwh

    # Per-participant production, attributed the same way. The PDF only reports
    # each participant's total production, so the split is not needed here —
    # with_split=False skips split_production (and its fail-fast non-negative
    # contract) for every community reading, so a corrupt production meter
    # (a meter correction with a negative energy_kwh) is attributed to its
    # holder instead of making the PDF unrenderable for the whole ZEV.
    for reading in iter_allocated_readings(
        zev, start_dt, end_dt, kind=PRODUCTION, windows=windows,
        consumption_by_ts=cons_by_ts, production_by_ts=prod_by_ts,
        with_split=False,
    ):
        if reading.holder_id is None:
            continue
        if reading.allocation_mode == "community":
            day = civil_date(reading.timestamp)
            for pid, share in shares_by_date.get(day, {}).items():
                _entry(str(pid))["total_produced_kwh"] += reading.energy_kwh * share
            continue
        _entry(str(reading.holder_id))["total_produced_kwh"] += reading.energy_kwh

    float_totals = {k: float(v) for k, v in totals.items()}
    stats = sorted(
        [
            {
                "participant_id": v["participant_id"],
                "participant_name": v["participant_name"],
                "total_consumed_kwh": float(v["total_consumed_kwh"]),
                "total_produced_kwh": float(v["total_produced_kwh"]),
                "from_zev_kwh": float(v["from_zev_kwh"]),
                "from_grid_kwh": float(v["from_grid_kwh"]),
            }
            for v in participant_map.values()
        ],
        key=lambda x: x["total_consumed_kwh"],
        reverse=True,
    )
    return float_totals, stats


def _build_energy_summary(invoice) -> dict | None:
    """Compact KPI values for the insights page header."""
    local_kwh = float(invoice.total_local_kwh or 0)
    grid_kwh = float(invoice.total_grid_kwh or 0)
    total = local_kwh + grid_kwh
    if total <= 0:
        return None
    share = (local_kwh / total) * 100
    return {
        "local_kwh": f"{local_kwh:.1f}",
        "grid_kwh": f"{grid_kwh:.1f}",
        "total_kwh": f"{total:.1f}",
        "local_share_pct": f"{share:.0f}",
    }
