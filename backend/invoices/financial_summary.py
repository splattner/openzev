"""Producer tax overview PDF covering local energy sales, purchases and grid exports."""

from collections import defaultdict
from datetime import date
from decimal import Decimal

from accounts.models import AppSettings
from .pdf_render import render_pdf

from .annual_invoices import annual_invoices, cross_year_warning
from .models import Invoice, InvoiceItem
from .pdf import _format_date_value, _render_template

FINANCIAL_SUMMARY_TEMPLATE = "invoices/financial_summary_pdf.html"


FINANCIAL_SUMMARY_TRANSLATIONS: dict[str, dict[str, str]] = {
    "de": {
        "title": "Steuerübersicht",
        "subtitle": "Stromverkauf und Eigenverbrauch im ZEV",
        "year": "Jahr",
        "zev": "ZEV",
        "producer": "Produzent",
        "generated_on": "Erstellt am",
        "energy_proceeds": "Nettoerlös aus Strom",
        "local_sold": "Verkauf Solarstrom an ZEV",
        "local_consumed": "Bezug Solarstrom aus ZEV",
        "net_local": "Netto Erlös Eigenverbrauch",
        "feed_in": "Einspeisevergütung (Netzeinspeisung)",
        "net_proceeds": "Nettoerlös gesamt",
        "zero_export_note": (
            "Mindestens eine Rechnung weist trotz Mengen in den Tarifpositionen 0 kWh Netzeinspeisung aus. "
            "Die Übersicht übernimmt die Gesamtmenge der Rechnung."
        ),
        "kwh": "kWh",
        "chf": "CHF",
        "monthly_breakdown": "Aufstellung pro Monat",
        "month": "Monat",
        "tariff_detail": "Angewandte Tarife",
        "tariff_category": "Kategorie",
        "tariff_name": "Tarif",
        "tariff_price": "Ø Preis/kWh",
        "no_data": "Keine Rechnungsdaten für dieses Jahr.",
        "cross_year_exclusion": "Die Rechnungstotale schliessen jahresübergreifende Rechnungen aus ({periods}).",
        "months": ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"],
    },
    "fr": {
        "title": "Aperçu fiscal",
        "subtitle": "Vente et autoconsommation d’électricité dans le RCP",
        "year": "Année",
        "zev": "RCP",
        "producer": "Producteur",
        "generated_on": "Généré le",
        "energy_proceeds": "Recettes nettes de l’électricité",
        "local_sold": "Vente d’énergie locale au RCP",
        "local_consumed": "Achat d’énergie locale auprès du RCP",
        "net_local": "Solde des ventes et des achats d’énergie locale",
        "feed_in": "Rétribution de l’injection sur le réseau",
        "net_proceeds": "Total net",
        "zero_export_note": (
            "Au moins une facture indique 0 kWh injecté malgré les quantités figurant dans les lignes tarifaires. "
            "L’aperçu reprend le total de la facture."
        ),
        "kwh": "kWh",
        "chf": "CHF",
        "monthly_breakdown": "Détail par mois",
        "month": "Mois",
        "tariff_detail": "Tarifs appliqués",
        "tariff_category": "Catégorie",
        "tariff_name": "Tarif",
        "tariff_price": "Prix moyen/kWh",
        "no_data": "Aucune donnée de facture pour cette année.",
        "cross_year_exclusion": "Les totaux facturés excluent les factures à cheval sur plusieurs années ({periods}).",
        "months": ["Janvier", "Février", "Mars", "Avril", "Mai", "Juin", "Juillet", "Août", "Septembre", "Octobre", "Novembre", "Décembre"],
    },
    "it": {
        "title": "Panoramica fiscale",
        "subtitle": "Proventi e costi del raggruppamento ai fini del consumo proprio (RCP)",
        "year": "Anno",
        "zev": "RCP",
        "producer": "Produttore",
        "generated_on": "Generata il",
        "energy_proceeds": "Proventi e costi",
        "local_sold": "Vendita di energia locale al RCP",
        "local_consumed": "Acquisto di energia locale dal RCP",
        "net_local": "Ricavo netto dall’energia locale",
        "feed_in": "Remunerazione dell’immissione in rete",
        "net_proceeds": "Saldo complessivo",
        "zero_export_note": (
            "Almeno una fattura indica 0 kWh immessi in rete anche se le voci tariffarie riportano quantità. "
            "Il riepilogo usa il totale della fattura."
        ),
        "kwh": "kWh",
        "chf": "CHF",
        "monthly_breakdown": "Dettaglio per mese",
        "month": "Mese",
        "tariff_detail": "Tariffe applicate",
        "tariff_category": "Categoria",
        "tariff_name": "Tariffa",
        "tariff_price": "Prezzo medio/kWh",
        "no_data": "Nessuna fattura per quest’anno.",
        "cross_year_exclusion": "I totali fatturati escludono le fatture a cavallo di più anni ({periods}).",
        "months": ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno", "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"],
    },
    "en": {
        "title": "Tax Overview",
        "subtitle": "Electricity sales and self-consumption in the ZEV",
        "year": "Year",
        "zev": "ZEV",
        "producer": "Producer",
        "generated_on": "Generated on",
        "energy_proceeds": "Net energy proceeds",
        "local_sold": "Energy sold to ZEV",
        "local_consumed": "Energy consumed from ZEV",
        "net_local": "Net local energy revenue",
        "feed_in": "Feed-in compensation (grid export)",
        "net_proceeds": "Total net proceeds",
        "zero_export_note": (
            "At least one invoice records 0 kWh exported despite quantities on its tariff lines. "
            "The overview uses the invoice total."
        ),
        "kwh": "kWh",
        "chf": "CHF",
        "monthly_breakdown": "Breakdown by month",
        "month": "Month",
        "tariff_detail": "Applied tariffs",
        "tariff_category": "Category",
        "tariff_name": "Tariff",
        "tariff_price": "Avg. price/kWh",
        "no_data": "No invoice data for this year.",
        "cross_year_exclusion": "Invoice totals exclude bills spanning calendar years ({periods}).",
        "months": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    },
}


def _fmt_money(value: Decimal) -> str:
    return f"{value:z.2f}"


def _fmt_kwh(value: Decimal) -> str:
    rounded = f"{value:z.2f}"
    return f"{value:.4f}" if value and rounded == "0.00" else rounded


def generate_financial_summary_pdf(zev, participant, year: int) -> bytes:
    """Generate a financial summary PDF for a specific producer participant.

    Looks at the participant's own invoices and computes:
    - local_sold:  signed proceeds of local production
    - local_consumed: signed cost of local consumption
    - net_local:  local_sold - local_consumed
    - feed_in:   signed proceeds of grid exports
    """
    lang = zev.invoice_language or "de"
    tr = FINANCIAL_SUMMARY_TRANSLATIONS.get(lang, FINANCIAL_SUMMARY_TRANSLATIONS["de"])
    app_settings = AppSettings.load()

    all_invoices, crossing = annual_invoices(zev, year, participant)

    # ── deduplicate overlapping periods ─────────────────────────────
    # Keep the most recently created invoice for any overlapping window.
    invoices: list[Invoice] = []
    for inv in sorted(all_invoices, key=lambda x: x.created_at, reverse=True):
        overlaps = any(
            not (inv.period_end < existing.period_start or inv.period_start > existing.period_end)
            for existing in invoices
        )
        if not overlaps:
            invoices.append(inv)

    # ── aggregate revenue from the participant's own invoices ────────
    total_local_sold = Decimal("0")
    total_local_consumed = Decimal("0")
    total_feed_in = Decimal("0")
    total_local_sold_kwh = Decimal("0")
    total_local_consumed_kwh = Decimal("0")
    total_feed_in_kwh = Decimal("0")
    has_zero_export_with_lines = False

    monthly_local_sold: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    monthly_local_consumed: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    monthly_feed_in: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))

    tariff_details: dict[tuple[str, str], dict] = {}

    for invoice in invoices:
        # Determine covered months for even distribution in monthly breakdown.
        start_month = invoice.period_start.month
        end_month = invoice.period_end.month
        covered_months = list(range(start_month, end_month + 1))
        n_months = len(covered_months)

        # A base tariff and an add-on can cover the same exports.
        total_feed_in_kwh += invoice.total_feed_in_kwh
        items = list(invoice.items.all())
        # Only legacy local lines need the sign-based quantity fallback.
        local_items = [item for item in items if item.item_type == InvoiceItem.ItemType.LOCAL_ENERGY]
        legacy_local = bool(local_items) and all(item.is_local_sale is None for item in local_items)
        if not legacy_local:
            total_local_sold_kwh += invoice.total_local_sold_kwh
            total_local_consumed_kwh += invoice.total_local_kwh

        for item in items:
            if item.item_type == InvoiceItem.ItemType.LOCAL_ENERGY:
                if legacy_local and not item.total_chf:
                    continue
                amount = -item.total_chf if item.sold else item.total_chf
                if item.sold:
                    total_local_sold += amount
                    if legacy_local:
                        total_local_sold_kwh += item.quantity_kwh
                    per_month = amount / n_months
                    for m in covered_months:
                        monthly_local_sold[m] += per_month
                    category = "local_sold"
                else:
                    total_local_consumed += amount
                    if legacy_local:
                        total_local_consumed_kwh += item.quantity_kwh
                    per_month = amount / n_months
                    for m in covered_months:
                        monthly_local_consumed[m] += per_month
                    category = "local_consumed"
            elif item.item_type == InvoiceItem.ItemType.FEED_IN:
                if not invoice.total_feed_in_kwh and item.quantity_kwh:
                    has_zero_export_with_lines = True
                # A negative rate charges the producer and reduces proceeds.
                amount = -item.total_chf
                total_feed_in += amount
                per_month = amount / n_months
                for m in covered_months:
                    monthly_feed_in[m] += per_month
                category = "feed_in"
            else:
                continue

            # Accumulate tariff detail line — key by category + description
            # so items with the same tariff across periods merge even if
            # unit_price differs by rounding.
            key = (category, item.description)
            if key not in tariff_details:
                tariff_details[key] = {
                    "category": category,
                    "description": item.description,
                    "quantity_kwh": Decimal("0"),
                    "total_chf": Decimal("0"),
                }
            tariff_details[key]["quantity_kwh"] += item.quantity_kwh
            tariff_details[key]["total_chf"] += amount

    net_local = total_local_sold - total_local_consumed
    net_proceeds = net_local + total_feed_in

    # ── build template rows ──────────────────────────────────────────
    monthly_rows = []
    for idx in range(1, 13):
        sold = monthly_local_sold.get(idx, Decimal("0"))
        consumed = monthly_local_consumed.get(idx, Decimal("0"))
        fi = monthly_feed_in.get(idx, Decimal("0"))
        net = sold - consumed
        monthly_rows.append({
            "month": tr["months"][idx - 1],
            "local_sold": _fmt_money(sold),
            "local_consumed": _fmt_money(consumed),
            "net_local": _fmt_money(net),
            "feed_in": _fmt_money(fi),
            "total": _fmt_money(net + fi),
        })

    # ── build tariff detail rows ───────────────────────────────────
    # Group by category, sorted: local_sold, local_consumed, feed_in
    category_order = {"local_sold": 0, "local_consumed": 1, "feed_in": 2}
    category_labels = {
        "local_sold": tr["local_sold"],
        "local_consumed": tr["local_consumed"],
        "feed_in": tr["feed_in"],
    }
    tariff_rows = []
    for key in sorted(tariff_details.keys(), key=lambda k: (category_order.get(k[0], 9), k[1])):
        detail = tariff_details[key]
        qty = detail["quantity_kwh"]
        total = detail["total_chf"]
        unit_price = total / qty if qty else Decimal("0")
        tariff_rows.append({
            "category": category_labels.get(detail["category"], detail["category"]),
            "description": detail["description"],
            "quantity_kwh": _fmt_kwh(qty),
            "unit_price": f"{unit_price:z.5f}",
            "total_chf": _fmt_money(total),
        })

    context = {
        "lang": lang,
        "tr": tr,
        "year": year,
        "zev": zev,
        "producer_name": participant.full_name,
        "cross_year_warning": cross_year_warning(crossing, tr["cross_year_exclusion"], app_settings.date_format_short),
        "formatted_dates": {
            "generated_on": _format_date_value(date.today(), app_settings.date_format_short),
        },
        "totals": {
            "local_sold": _fmt_money(total_local_sold),
            "local_consumed": _fmt_money(total_local_consumed),
            "consumption_effect": _fmt_money(Decimal(0) - total_local_consumed),
            "net_local": _fmt_money(net_local),
            "feed_in": _fmt_money(total_feed_in),
            "net_proceeds": _fmt_money(net_proceeds),
            "local_sold_kwh": _fmt_kwh(total_local_sold_kwh),
            "local_consumed_kwh": _fmt_kwh(total_local_consumed_kwh),
            "feed_in_kwh": _fmt_kwh(total_feed_in_kwh),
        },
        "monthly_rows": monthly_rows if tariff_rows else [],
        "tariff_rows": tariff_rows,
        "has_zero_export_with_lines": has_zero_export_with_lines,
        # Invoices can record local energy or grid exports without a matching tariff.
        "has_data": (
            bool(tariff_rows)
            or total_local_sold_kwh > 0
            or total_local_consumed_kwh > 0
            or total_feed_in_kwh > 0
        ),
    }

    html_string = _render_template(FINANCIAL_SUMMARY_TEMPLATE, context)
    return render_pdf(html_string)
