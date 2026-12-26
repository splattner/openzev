"""Tariff band rows and footnotes for printed documents."""

from datetime import date
from decimal import Decimal

from tariffs.display_pricing import GridBaseSummary

from .band_labels import band_description, band_recurrence
from .dates import format_date_value


def percentage_band_rows(tariff, grid_base: GridBaseSummary, band_tr: dict) -> list[dict]:
    """Return percentage rows in tariff band order.

    Each band's effective_chf is None when the grid base has no effective price.
    """
    rows = []
    for period in tariff.periods.all():
        pct = Decimal(str(period.percentage or 0))
        effective_chf = (
            grid_base.price_chf_per_kwh * pct / Decimal("100")
            if grid_base.has_effective_price
            else None
        )
        rows.append({
            "period": period,
            "label": band_description(period, band_tr),
            "recurrence": band_recurrence(period, band_tr),
            "pct": pct,
            "effective_chf": effective_chf,
        })
    return rows


def grid_base_is_multiband(grid_tariffs) -> bool:
    """Static multi-band bases need an approximation footnote.

    Dynamic tariffs carry their own status. Use prefetched periods in memory.
    """
    return any(
        not tariff.dynamic_source_id and len(list(tariff.periods.all())) > 1
        for tariff in grid_tariffs
    )


_FIXED_SHARE = {
    "de": {
        "formula": "Produzentenanteil · Einspeisung + {share}% × (Netz − Einspeisung)",
        "add_ons": "Einspeisung inkl. Zuschlägen",
        "floor": "mindestens 0",
        "cap": "höchstens {cap}% des Netzpreises",
        "cap_first": "(geht vor)",
        "invoice_average": "mengengewichtetes Mittel",
        "daily_mean": "Tagesmittel am {date}",
        "unavailable": "Tagesmittel nicht verfügbar",
    },
    "fr": {
        "formula": "Part du producteur · injection + {share}% × (réseau − injection)",
        "add_ons": "injection avec suppléments",
        "floor": "minimum 0",
        "cap": "au plus {cap}% du prix du réseau",
        "cap_first": "(prioritaire)",
        "invoice_average": "moyenne pondérée par les kWh",
        "daily_mean": "Moyenne du {date}",
        "unavailable": "Moyenne journalière indisponible",
    },
    "it": {
        "formula": "Quota del produttore · immissione + {share}% × (rete − immissione)",
        "add_ons": "immissione con supplementi",
        "floor": "minimo 0",
        "cap": "al massimo {cap}% del prezzo di rete",
        "cap_first": "(prevale)",
        "invoice_average": "media ponderata per kWh",
        "daily_mean": "Media del {date}",
        "unavailable": "Media giornaliera non disponibile",
    },
    "en": {
        "formula": "Producer share · feed-in + {share}% × (grid − feed-in)",
        "add_ons": "feed-in includes add-ons",
        "floor": "minimum 0",
        "cap": "at most {cap}% of the grid price",
        "cap_first": "(takes precedence)",
        "invoice_average": "kWh-weighted average",
        "daily_mean": "Daily mean on {date}",
        "unavailable": "Daily mean unavailable",
    },
    "rm": {
        "formula": "Part dal producent · alimentaziun + {share} % × (rait − alimentaziun)",
        "add_ons": "alimentaziun incl. supplements",
        "floor": "almain 0",
        "cap": "maximalmain {cap} % dal pretsch da la rait",
        "cap_first": "(ha la precedenza)",
        "invoice_average": "media ponderada tenor ils kWh",
        "daily_mean": "Media dal di {date}",
        "unavailable": "Media dal di betg disponibla",
    },
}


def fixed_share_label(tariff, lang: str, *, invoice: bool = False) -> str:
    text = _FIXED_SHARE.get(lang, _FIXED_SHARE["de"])
    parts = [text["formula"].format(share=f"{tariff.producer_share_percent:.2f}")]
    if tariff.include_feed_in_add_ons:
        parts.append(text["add_ons"])
    if tariff.local_zero_floor:
        parts.append(text["floor"])
    if tariff.grid_price_cap_percent is not None:
        cap = text["cap"].format(cap=f"{tariff.grid_price_cap_percent:.2f}")
        parts.append(f'{cap} {text["cap_first"]}' if tariff.local_zero_floor else cap)
    if invoice:
        parts.append(text["invoice_average"])
    return " · ".join(parts)


def fixed_share_row(tariff, summary: dict, date_pattern: str) -> tuple[str, str, str | None]:
    """The formula, a dated note and the daily mean in Rp./kWh, or ``None`` when it is unavailable."""
    lang = tariff.zev.invoice_language
    text = _FIXED_SHARE.get(lang, _FIXED_SHARE["de"])
    label, price = fixed_share_label(tariff, lang), summary["price_chf_per_kwh"]
    if price is None:
        return label, text["unavailable"], None
    day = format_date_value(date.fromisoformat(summary["reference_date"]), date_pattern)
    return label, text["daily_mean"].format(date=day), f"{Decimal(price) * 100:.3f}"
