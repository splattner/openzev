"""
Annual participant statement (Jahresabrechnung) PDF generation.

Produces a year-end summary document for a participant showing:
- Monthly consumption/production breakdown with local-pool allocation
- All invoices issued in the year
- Savings compared to grid tariff
- Energy self-sufficiency ratio
"""
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from accounts.models import AppSettings
from allocation.read_model import (
    CONSUMPTION_METER_TYPES,
    METER_DIRECTION_Q,
    PRODUCTION_METER_TYPES,
    ParticipantSharesByDate,
    community_totals_by_timestamp,
    eligible_participant_shares,
)
from allocation.validity import active_during, civil_date, period_window
from allocation.split import split_consumption
from allocation.windows import AssignmentWindows
from .pdf_render import render_pdf

from metering.analytics import net_metered_participant_ids
from metering.models import MeterReading, ReadingDirection
from metering.supplementary.surfaces import statement_gross
from zev.models import AllocationMode, MeteringPointAssignment
from .generated_chart_tokens import (
    _CHART_FONT_FAMILY,
    _CHART_GRID,
    _CHART_GRIDLINE,
    _CHART_LABEL,
    _CHART_LOCAL,
    _CHART_MUTED,
)
from .document_parties import issuer_context
from .models import Credit, CreditKind, billed_invoices, sent_to_participant
from .pdf import _format_date_value, _render_template
from .pdf_stats import format_savings, local_savings

ANNUAL_STATEMENT_TEMPLATE = "invoices/annual_statement_pdf.html"

# ── Translations ────────────────────────────────────────────────────────────

ANNUAL_TRANSLATIONS: dict[str, dict[str, str]] = {
    "de": {
        "title": "Jahresabrechnung",
        "statement_date": "Erstellungsdatum",
        "from_label": "Von",
        "to_label": "An",
        "total_consumption": "Gesamtverbrauch",
        "from_zev": "Aus ZEV",
        "from_grid": "Aus dem Netz",
        "self_sufficiency": "Eigenversorgung",
        "autarky": "Autarkiegrad",
        "behind_meter_note": "Ihre Photovoltaikanlage liegt hinter dem Zähler. Erfasst werden nur der eingespeiste Überschuss und der Netzbezug; Ihr Eigenverbrauch direkt ab Anlage ist nicht enthalten. Deshalb wird keine Autarkie ausgewiesen.",
        "behind_meter_supplementary_note": "Ihre Photovoltaikanlage liegt hinter dem Zähler. Die ausgewiesene Autarkie beruht auf den Messwerten Ihres eigenen Systems (z. B. Solar Manager), nicht auf der Zählerablesung des Netzbetreibers. Monate ohne ausreichende Daten sind mit — gekennzeichnet.",
        "monthly_breakdown": "Monatliche Übersicht",
        "monthly_chart_description": "Monatlicher Energieverbrauch — aufgeteilt in lokale ZEV-Energie und Netzbezug.",
        "month_col": "Monat",
        "consumption_col": "Verbrauch",
        "from_zev_col": "Aus ZEV",
        "from_grid_col": "Aus Netz",
        "production_col": "Produktion",
        "self_sufficiency_col": "Autarkie",
        "total_label": "Total",
        "invoices_title": "Rechnungen",
        "invoice_number_col": "Rechnungs-Nr.",
        "period_col": "Periode",
        "status_col": "Status",
        "subtotal_col": "Subtotal",
        "vat_col": "MwSt.",
        "total_col": "Total",
        "no_invoices": "Keine Rechnungen für dieses Jahr.",
        "credit_note": "Gutschrift",
        "savings_title": "Ersparnisse durch lokale Solarenergie",
        "savings_local_label": "Lokale ZEV-Energie (tatsächlich verrechnet)",
        "savings_grid_label": "Hypothetische Netzkosten (gleiche kWh)",
        "savings_saved_label": "Ihre Ersparnisse",
        "rp_unit": "Rp./kWh",
        "generated_on": "Erstellt am",
        "months": ["Januar", "Februar", "März", "April", "Mai", "Juni",
                    "Juli", "August", "September", "Oktober", "November", "Dezember"],
    },
    "fr": {
        "title": "Décompte annuel",
        "statement_date": "Date d'émission",
        "from_label": "De",
        "to_label": "À",
        "total_consumption": "Consommation totale",
        "from_zev": "Depuis CEL",
        "from_grid": "Depuis le réseau",
        "self_sufficiency": "Autosuffisance",
        "autarky": "Taux d'autarcie",
        "behind_meter_note": "Votre installation photovoltaïque se trouve derrière votre compteur. Seuls le surplus injecté et le soutirage du réseau sont enregistrés ; votre autoconsommation directe depuis l'installation n'est pas comprise. Aucun taux d'autarcie n'est donc indiqué.",
        "behind_meter_supplementary_note": "Votre installation photovoltaïque se trouve derrière votre compteur. Le taux d'autarcie indiqué repose sur les valeurs mesurées par votre propre système (p. ex. Solar Manager), et non sur le relevé du compteur du gestionnaire de réseau. Les mois sans données suffisantes sont signalés par —.",
        "monthly_breakdown": "Aperçu mensuel",
        "monthly_chart_description": "Consommation énergétique mensuelle — répartie en énergie locale CEL et importation réseau.",
        "month_col": "Mois",
        "consumption_col": "Consommation",
        "from_zev_col": "Depuis CEL",
        "from_grid_col": "Depuis réseau",
        "production_col": "Production",
        "self_sufficiency_col": "Autarcie",
        "total_label": "Total",
        "invoices_title": "Factures",
        "invoice_number_col": "Facture n°",
        "period_col": "Période",
        "status_col": "Statut",
        "subtotal_col": "Sous-total",
        "vat_col": "TVA",
        "total_col": "Total",
        "no_invoices": "Aucune facture pour cette année.",
        "credit_note": "Note de crédit",
        "savings_title": "Économies grâce à l'énergie solaire locale",
        "savings_local_label": "Énergie locale CEL (effectivement facturée)",
        "savings_grid_label": "Coût réseau hypothétique (mêmes kWh)",
        "savings_saved_label": "Vos économies",
        "rp_unit": "ct./kWh",
        "generated_on": "Généré le",
        "months": ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin",
                    "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"],
    },
    "it": {
        "title": "Conteggio annuale",
        "statement_date": "Data di emissione",
        "from_label": "Da",
        "to_label": "A",
        "total_consumption": "Consumo totale",
        "from_zev": "Dal RCP",
        "from_grid": "Dalla rete",
        "self_sufficiency": "Autosufficienza",
        "autarky": "Grado di autosufficienza",
        "behind_meter_note": "Il suo impianto fotovoltaico si trova a valle del contatore. Il contatore registra solo l’eccedenza in uscita e il prelievo residuo. Non rileva l’energia che consuma direttamente dal suo impianto. Per questo motivo non è indicato il grado di autosufficienza. Altri partecipanti del RCP possono consumare parte dell’eccedenza.",
        "behind_meter_supplementary_note": "Il suo impianto fotovoltaico si trova a valle del contatore. Il grado di autosufficienza si basa sui dati del suo sistema (ad es. Solar Manager), non sulle letture del contatore del gestore di rete. Un trattino (—) indica i mesi con dati insufficienti.",
        "monthly_breakdown": "Panoramica mensile",
        "monthly_chart_description": "Consumo energetico mensile — suddiviso in energia locale del RCP e prelievo dalla rete.",
        "month_col": "Mese",
        "consumption_col": "Consumo",
        "from_zev_col": "Dal RCP",
        "from_grid_col": "Dalla rete",
        "production_col": "Produzione",
        "self_sufficiency_col": "Autosufficienza",
        "total_label": "Totale",
        "invoices_title": "Fatture",
        "invoice_number_col": "Fattura n.",
        "period_col": "Periodo",
        "status_col": "Stato",
        "subtotal_col": "Subtotale",
        "vat_col": "IVA",
        "total_col": "Totale",
        "no_invoices": "Nessuna fattura per quest'anno.",
        "credit_note": "Nota di credito",
        "savings_title": "Risparmi grazie all'energia solare locale",
        "savings_local_label": "Energia locale del RCP (effettivamente fatturata)",
        "savings_grid_label": "Costo ipotetico del prelievo dalla rete (stessi kWh)",
        "savings_saved_label": "Il suo risparmio",
        "rp_unit": "ct./kWh",
        "generated_on": "Generato il",
        "months": ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno",
                    "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"],
    },
    "en": {
        "title": "Annual Statement",
        "statement_date": "Statement Date",
        "from_label": "From",
        "to_label": "To",
        "total_consumption": "Total Consumption",
        "from_zev": "From ZEV",
        "from_grid": "From Grid",
        "self_sufficiency": "Self-Sufficiency",
        "autarky": "Autarky Rate",
        "behind_meter_note": "Your PV system sits behind your meter. Only the surplus fed in and the energy drawn from the grid are recorded; what you use directly from your system is not included. No self-sufficiency rate is therefore shown.",
        "behind_meter_supplementary_note": "Your PV system sits behind your meter. The self-sufficiency shown is based on the measurements of your own system (e.g. Solar Manager), not on the grid operator's meter reading. Months without enough data are marked —.",
        "monthly_breakdown": "Monthly Overview",
        "monthly_chart_description": "Monthly energy consumption — split between local ZEV energy and grid import.",
        "month_col": "Month",
        "consumption_col": "Consumption",
        "from_zev_col": "From ZEV",
        "from_grid_col": "From Grid",
        "production_col": "Production",
        "self_sufficiency_col": "Autarky",
        "total_label": "Total",
        "invoices_title": "Invoices",
        "invoice_number_col": "Invoice #",
        "period_col": "Period",
        "status_col": "Status",
        "subtotal_col": "Subtotal",
        "vat_col": "VAT",
        "total_col": "Total",
        "no_invoices": "No invoices for this year.",
        "credit_note": "Credit note",
        "savings_title": "Savings from Local Solar Energy",
        "savings_local_label": "Local ZEV energy (actually billed)",
        "savings_grid_label": "Hypothetical grid cost (same kWh)",
        "savings_saved_label": "Your savings",
        "rp_unit": "Rp./kWh",
        "generated_on": "Generated on",
        "months": ["January", "February", "March", "April", "May", "June",
                    "July", "August", "September", "October", "November", "December"],
    },
    "rm": {
        "title": "Quint annual",
        "statement_date": "Data da creaziun",
        "from_label": "Da",
        "to_label": "A",
        "total_consumption": "Consum total",
        "from_zev": "Dal ZEV",
        "from_grid": "Da la rait",
        "self_sufficiency": "Autoprovediment",
        "autarky": "Grad d'autonomia",
        "behind_meter_note": (
            "Voss implant fotovoltaic sa chatta davos il quintader. Il quintader registrescha mo il surpli furnì "
            "a la rait e la retratga da la rait. Voss agen consum direct da l'implant n'è betg cumpiglià. "
            "Perquai na vegn inditgà nagin grad d'autonomia."
        ),
        "behind_meter_supplementary_note": (
            "Voss implant fotovoltaic sa chatta davos il quintader. Il grad d'autonomia inditgà sa basa sin las "
            "valurs mesiradas da Voss agen sistem (p.ex. Solar Manager) enstagl sin la lectura dal quintader "
            "tras il gestiunari da la rait. Ils mais cun datas insuffizientas èn marcads cun —."
        ),
        "monthly_breakdown": "Survista mensila",
        "monthly_chart_description": "Consum d'energia per mais, repartì sin energia locala dal ZEV ed energia da la rait.",
        "month_col": "Mais",
        "consumption_col": "Consum",
        "from_zev_col": "Dal ZEV",
        "from_grid_col": "Da la rait",
        "production_col": "Producziun",
        "self_sufficiency_col": "Autonomia",
        "total_label": "Total",
        "invoices_title": "Quints",
        "invoice_number_col": "Nr. dal quint",
        "period_col": "Perioda",
        "status_col": "Status",
        "subtotal_col": "Total intermediar",
        "vat_col": "TPV",
        "total_col": "Total",
        "no_invoices": "Nagins quints per quest onn.",
        "credit_note": "Nota da credit",
        "savings_title": "Respargn grazia a l'energia solara locala",
        "savings_local_label": "Energia locala dal ZEV (messa a quint)",
        "savings_grid_label": "Custs ipotetics da la rait (medems kWh)",
        "savings_saved_label": "Voss respargn",
        "rp_unit": "Rp./kWh",
        "generated_on": "Creà ils",
        "months": [
            "schaner",
            "favrer",
            "mars",
            "avrigl",
            "matg",
            "zercladur",
            "fanadur",
            "avust",
            "settember",
            "october",
            "november",
            "december",
        ],
    },
}


def _compute_monthly_data(
    participant,
    zev,
    year: int,
    tr: dict,
    *,
    shares_by_date: ParticipantSharesByDate | None = None,
    zev_totals_by_ts: tuple[dict, dict] | None = None,
) -> tuple[list[dict], dict]:
    """Compute monthly consumption/production with per-timestamp local-pool allocation.

    Mirrors the billing engine and dashboard: the local-pool split is computed at
    each 15-min timestamp, then aggregated into monthly buckets for display.
    Batch callers may provide the ZEV-wide timestamp totals to avoid rebuilding
    the same maps for every participant.

    Returns (monthly_rows, totals_dict).
    """
    from django.db.models import Q, Sum

    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)
    year_start_dt, year_end_dt = period_window(year_start, year_end)

    # This participant's own assignments, plus every community-allocated
    # assignment in the ZEV regardless of who literally holds it — a meter
    # this participant is only weight-eligible for (not the holder of
    # record) must still reach the readings fetch and the windows below, or
    # a community-only stake in the ZEV never shows up here at all (the same
    # gap fixed for the dashboards in metering/analytics.py and views.py).
    assignments = list(
        active_during(
            MeteringPointAssignment.objects.filter(
                Q(participant=participant) | Q(allocation_mode=AllocationMode.COMMUNITY),
                metering_point__zev=zev,
            ),
            year_start,
            year_end,
        ).select_related("metering_point")
    )

    cons_mp_ids = [
        a.metering_point_id for a in assignments
        if a.metering_point.meter_type in CONSUMPTION_METER_TYPES
    ]
    prod_mp_ids = [
        a.metering_point_id for a in assignments
        if a.metering_point.meter_type in PRODUCTION_METER_TYPES
    ]

    # ── Physical community pool per timestamp (ADR 0013) ────────────────────
    # Every metering point of the ZEV feeds the pool regardless of assignment
    # or is_active, matching the engine, PDF stats, and the dashboards. Shared
    # read-model helper: one definition of the pool across all consumers.
    if zev_totals_by_ts is None:
        zev_totals_by_ts = community_totals_by_timestamp(
            zev, year_start_dt, year_end_dt,
        )
    zev_consumption_by_ts, zev_production_by_ts = zev_totals_by_ts

    # ── Participant consumption per timestamp ───────────────────────────────
    participant_consumption_rows = (
        MeterReading.objects.filter(
            metering_point_id__in=cons_mp_ids,
            direction=ReadingDirection.IN,
            timestamp__gte=year_start_dt,
            timestamp__lt=year_end_dt,
        )
        .values("metering_point_id", "timestamp")
        .annotate(consumed_kwh=Sum("energy_kwh"))
        .order_by("timestamp")
    )

    # ── Participant production per timestamp ────────────────────────────────
    participant_production_rows = (
        MeterReading.objects.filter(
            metering_point_id__in=prod_mp_ids,
            direction=ReadingDirection.OUT,
            timestamp__gte=year_start_dt,
            timestamp__lt=year_end_dt,
        )
        .values("metering_point_id", "timestamp")
        .annotate(produced_kwh=Sum("energy_kwh"))
        .order_by("timestamp")
    )

    # ── Per-timestamp attribution windows (ADR 0013) ────────────────────────
    # Readings are only counted for the participant while their assignment is
    # active at the reading's timestamp — a mid-year transfer must not hand
    # the new holder the old holder's readings. ``a.participant_id`` is the
    # literal holder (which may be someone else, for a community window);
    # ``_participant_share`` below is what decides this participant's own
    # cut, personal or weighted.
    windows = AssignmentWindows(
        (a.metering_point_id, a.valid_from, a.valid_to, a.participant_id, a.allocation_mode, a.id)
        for a in assignments
    )
    if shares_by_date is None:
        shares_by_date = eligible_participant_shares(zev, year_start, year_end)

    # Use the same eligible readings as the annual report for the generation flag.
    net_metered_readings_qs = MeterReading.objects.filter(
        METER_DIRECTION_Q,
        metering_point_id__in=set(cons_mp_ids) | set(prod_mp_ids),
        timestamp__gte=year_start_dt,
        timestamp__lt=year_end_dt,
    )
    has_behind_meter_generation = str(participant.id) in net_metered_participant_ids(
        windows, net_metered_readings_qs
    )

    def _participant_share(metering_point_id, ts) -> Decimal:
        """This participant's share of a reading at (mp, ts): 1 for a
        personal assignment they hold, their normalized weight share for a
        community assignment (0 if not eligible that date), 0 for a gap or
        somebody else's personal meter."""
        resolution = windows.assignment_at(metering_point_id, ts)
        if resolution is None:
            return Decimal("0")
        if resolution.allocation_mode == AllocationMode.COMMUNITY:
            day = civil_date(ts)
            return shares_by_date.get(day, {}).get(participant.id, Decimal("0"))
        return Decimal("1") if resolution.holder_id == participant.id else Decimal("0")

    # ── Accumulate per-timestamp, bucket into months ────────────────────────
    month_acc = {m: {"consumed": Decimal("0"), "from_zev": Decimal("0"),
                     "from_grid": Decimal("0"), "produced": Decimal("0")}
                 for m in range(1, 13)}

    # Consumption with local-pool allocation per timestamp
    for row in participant_consumption_rows:
        ts = row["timestamp"]
        share = _participant_share(row["metering_point_id"], ts)
        if share == 0:
            continue
        month_num = civil_date(ts).month
        consumed = (row["consumed_kwh"] or Decimal("0")) * share

        zev_consumed = zev_consumption_by_ts.get(ts, Decimal("0"))
        zev_produced = zev_production_by_ts.get(ts, Decimal("0"))
        from_zev, from_grid = split_consumption(consumed, zev_consumed, zev_produced)

        month_acc[month_num]["consumed"] += consumed
        month_acc[month_num]["from_zev"] += from_zev
        month_acc[month_num]["from_grid"] += from_grid

    # Production (just sum per month, no allocation needed)
    for row in participant_production_rows:
        ts = row["timestamp"]
        share = _participant_share(row["metering_point_id"], ts)
        if share == 0:
            continue
        month_num = civil_date(ts).month
        produced = (row["produced_kwh"] or Decimal("0")) * share
        month_acc[month_num]["produced"] += produced

    # ── Build output rows ───────────────────────────────────────────────────
    months_data = []
    acc_consumed = Decimal("0")
    acc_from_zev = Decimal("0")
    acc_from_grid = Decimal("0")
    acc_produced = Decimal("0")

    for month_idx in range(12):
        month_num = month_idx + 1
        m = month_acc[month_num]

        consumed_f = float(m["consumed"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        from_zev_f = float(m["from_zev"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        from_grid_f = float(m["from_grid"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
        produced_f = float(m["produced"].quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

        self_suf = None
        if not has_behind_meter_generation:
            self_suf = round(from_zev_f / consumed_f * 100) if consumed_f > 0 else 0

        months_data.append({
            "month_label": tr["months"][month_idx],
            "consumed_kwh": f"{consumed_f:.2f}",
            "from_zev_kwh": f"{from_zev_f:.2f}",
            "from_grid_kwh": f"{from_grid_f:.2f}",
            "produced_kwh": f"{produced_f:.2f}",
            "self_sufficiency_pct": self_suf,
        })

        acc_consumed += m["consumed"]
        acc_from_zev += m["from_zev"]
        acc_from_grid += m["from_grid"]
        acc_produced += m["produced"]

    total_consumed = float(acc_consumed.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    total_from_zev = float(acc_from_zev.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    total_from_grid = float(acc_from_grid.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    total_produced = float(acc_produced.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    total_self_suf = None
    if not has_behind_meter_generation:
        total_self_suf = round(total_from_zev / total_consumed * 100) if total_consumed > 0 else 0

    totals = {
        "total_consumed_kwh": f"{total_consumed:.2f}",
        "from_zev_kwh": f"{total_from_zev:.2f}",
        "from_grid_kwh": f"{total_from_grid:.2f}",
        "total_produced_kwh": f"{total_produced:.2f}",
        "self_sufficiency_pct": total_self_suf,
        "has_behind_meter_generation": has_behind_meter_generation,
    }

    return months_data, totals


def _apply_gross_self_sufficiency(participant, year: int, monthly_data: list[dict], totals: dict) -> str | None:
    """Fill the self-sufficiency of a net-metered participant from their own system's data.

    The meter records only surplus and residual grid draw for them, so the rate stays ``None``
    (``—``) unless a source of theirs covers a month well enough (SPEC-2026-supplementary-energy-data
    §5.1). A month below the minimum coverage stays ``—``; the year shows a figure only when its
    own coverage passes too. Returns the provider the figures came from, or ``None`` when no
    figure was filled in (the template then keeps the plain behind-the-meter note).
    """
    if not totals["has_behind_meter_generation"]:
        return None
    months, year_total = statement_gross(participant.id, year)
    if months is None:
        return None

    def rate(gross):
        value = gross["self_sufficiency_rate"] if gross else None
        return None if value is None else round(value)

    shown = []
    for row, gross in zip(monthly_data, months):
        row["self_sufficiency_pct"] = rate(gross)
        if row["self_sufficiency_pct"] is not None:
            shown.append(gross)
    totals["self_sufficiency_pct"] = rate(year_total)
    if totals["self_sufficiency_pct"] is not None:
        shown.append(year_total)
    return shown[0]["source_provider"] if shown else None


def compute_savings(invoices) -> dict | None:
    """Savings from local purchases across one participant's non-cancelled invoices of a year."""
    savings = local_savings(invoices)
    return format_savings(savings) if savings else None


def _build_monthly_chart_svg(monthly_data: list[dict], tr: dict) -> str | None:
    """Build a stacked bar chart SVG showing monthly from_zev vs from_grid."""
    if not monthly_data:
        return None

    values = []
    for row in monthly_data:
        values.append((float(row["from_zev_kwh"]), float(row["from_grid_kwh"])))

    max_val = max((zev + grid) for zev, grid in values) if values else 1
    if max_val <= 0:
        return None

    chart_w = 520
    chart_h = 180
    margin_l = 50
    margin_b = 30
    margin_t = 10
    bar_area_w = chart_w - margin_l - 10
    bar_area_h = chart_h - margin_b - margin_t
    bar_w = bar_area_w / 12 * 0.7
    gap = bar_area_w / 12 * 0.3

    svg_parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {chart_w} {chart_h}" class="bar-chart"'
        f' font-family=\'{_CHART_FONT_FAMILY}\'>'
    ]

    # Y-axis labels
    for i in range(5):
        y_val = max_val * i / 4
        y_pos = margin_t + bar_area_h - (bar_area_h * i / 4)
        svg_parts.append(
            f'<text x="{margin_l - 5}" y="{y_pos + 3}" text-anchor="end" '
            f'font-size="7" fill="{_CHART_MUTED}">{y_val:.0f}</text>'
        )
        svg_parts.append(
            f'<line x1="{margin_l}" y1="{y_pos}" x2="{chart_w - 10}" y2="{y_pos}" '
            f'stroke="{_CHART_GRIDLINE}" stroke-width="0.5"/>'
        )

    # Bars
    for i, (zev_val, grid_val) in enumerate(values):
        x = margin_l + i * (bar_w + gap) + gap / 2

        # ZEV portion (bottom)
        zev_h = (zev_val / max_val) * bar_area_h if max_val > 0 else 0
        zev_y = margin_t + bar_area_h - zev_h
        if zev_h > 0:
            svg_parts.append(
                f'<rect x="{x:.1f}" y="{zev_y:.1f}" width="{bar_w:.1f}" height="{zev_h:.1f}" '
                f'fill="{_CHART_LOCAL}" rx="1"/>'
            )

        # Grid portion (top)
        grid_h = (grid_val / max_val) * bar_area_h if max_val > 0 else 0
        grid_y = zev_y - grid_h
        if grid_h > 0:
            svg_parts.append(
                f'<rect x="{x:.1f}" y="{grid_y:.1f}" width="{bar_w:.1f}" height="{grid_h:.1f}" '
                f'fill="{_CHART_GRID}" rx="1"/>'
            )

        # Month label (abbreviated)
        label = tr["months"][i][:3]
        label_x = x + bar_w / 2
        svg_parts.append(
            f'<text x="{label_x:.1f}" y="{margin_t + bar_area_h + 15}" text-anchor="middle" '
            f'font-size="7" fill="{_CHART_LABEL}">{label}</text>'
        )

    # Legend
    legend_y = chart_h - 5
    svg_parts.append(
        f'<rect x="{margin_l}" y="{legend_y - 6}" width="8" height="8" fill="{_CHART_LOCAL}" rx="1"/>'
        f'<text x="{margin_l + 11}" y="{legend_y}" font-size="7" fill="{_CHART_LABEL}">{tr["from_zev_col"]}</text>'
        f'<rect x="{margin_l + 80}" y="{legend_y - 6}" width="8" height="8" fill="{_CHART_GRID}" rx="1"/>'
        f'<text x="{margin_l + 93}" y="{legend_y}" font-size="7" fill="{_CHART_LABEL}">{tr["from_grid_col"]}</text>'
    )

    svg_parts.append("</svg>")
    return "\n".join(svg_parts)


def generate_annual_statement_pdf(
    participant,
    zev,
    year: int,
    *,
    shares_by_date: ParticipantSharesByDate | None = None,
    zev_totals_by_ts: tuple[dict, dict] | None = None,
    sent_only: bool = False,
) -> bytes:
    """Generate an annual statement, reusing optional ZEV-wide batch data.

    ``sent_only`` limits the invoice figures to invoices already sent to the
    participant — set when the statement is issued to the participant's inbox, which
    must not add in drafts or approved-but-undelivered amounts (#861).
    """
    lang = zev.invoice_language or "de"
    tr = ANNUAL_TRANSLATIONS.get(lang, ANNUAL_TRANSLATIONS["de"])
    app_settings = AppSettings.load()

    monthly_data, totals = _compute_monthly_data(
        participant,
        zev,
        year,
        tr,
        shares_by_date=shares_by_date,
        zev_totals_by_ts=zev_totals_by_ts,
    )
    gross_energy_source = _apply_gross_self_sufficiency(participant, year, monthly_data, totals)

    # Invoices for this year
    year_start = date(year, 1, 1)
    year_end = date(year, 12, 31)

    year_invoices_qs = billed_invoices(zev, year_start, year_end, participant)
    if sent_only:
        year_invoices_qs = year_invoices_qs.filter(sent_to_participant())
    year_invoices = list(year_invoices_qs.prefetch_related("items").order_by("period_start"))

    date_pattern = app_settings.date_format_short
    invoice_rows = []
    sum_subtotal = Decimal("0")
    sum_vat = Decimal("0")
    sum_total = Decimal("0")
    for inv in year_invoices:
        invoice_rows.append({
            "invoice_number": inv.invoice_number,
            "period_start_formatted": _format_date_value(inv.period_start, date_pattern),
            "period_end_formatted": _format_date_value(inv.period_end, date_pattern),
            "status_display": inv.get_status_display(),
            "subtotal_chf": f"{inv.subtotal_chf:.2f}",
            "vat_chf": f"{inv.vat_chf:.2f}",
            "total_chf": f"{inv.total_chf:.2f}",
        })
        sum_subtotal += inv.subtotal_chf
        sum_vat += inv.vat_chf
        sum_total += inv.total_chf

    # Partial credits (#388) reduce what the year billed. A full reversal is
    # not listed: its invoice is cancelled and already left out above.
    credits = Credit.objects.filter(
        kind=CreditKind.ADJUSTMENT, source_invoice__in=year_invoices_qs,
    ).select_related("source_invoice").order_by("created_at")
    for credit in credits:
        # Net of VAT and of the 5-Rappen rounding, like an invoice's subtotal.
        net = credit.amount_chf - credit.rounding_chf - credit.vat_chf
        invoice_rows.append({
            "invoice_number": credit.credit_number,
            "period_start_formatted": _format_date_value(credit.source_invoice.period_start, date_pattern),
            "period_end_formatted": _format_date_value(credit.source_invoice.period_end, date_pattern),
            "status_display": tr["credit_note"],
            "subtotal_chf": f"{-net:.2f}",
            "vat_chf": f"{-credit.vat_chf:.2f}",
            "total_chf": f"{-credit.amount_chf:.2f}",
        })
        sum_subtotal -= net
        sum_vat -= credit.vat_chf
        sum_total -= credit.amount_chf

    invoice_totals = {
        "subtotal_chf": f"{sum_subtotal:.2f}",
        "vat_chf": f"{sum_vat:.2f}",
        "total_chf": f"{sum_total:.2f}",
    }

    savings = compute_savings(year_invoices)

    monthly_chart_svg = _build_monthly_chart_svg(monthly_data, tr)

    context = {
        "lang": lang,
        "tr": tr,
        "year": year,
        "participant": participant,
        # Who the statement is from: the issuer on the year's last day (#761).
        **issuer_context(zev, date(year, 12, 31)),
        "monthly_data": monthly_data,
        "totals": totals,
        "has_behind_meter_generation": totals["has_behind_meter_generation"],
        "gross_energy_source": gross_energy_source,
        "monthly_chart_svg": monthly_chart_svg,
        "invoices": invoice_rows,
        "invoice_totals": invoice_totals,
        "savings": savings,
        "formatted_dates": {
            "statement_date": _format_date_value(date.today(), date_pattern),
        },
    }

    html_string = _render_template(ANNUAL_STATEMENT_TEMPLATE, context)
    return render_pdf(html_string)
