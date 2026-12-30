"""Tariff band rows and footnotes for printed documents."""

from dataclasses import dataclass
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
        "formula": "Produzentenanteil · Einspeisung + {share} × (Netz − Einspeisung)",
        "add_ons": "Einspeisung inkl. Zuschlägen",
        "floor": "mindestens 0",
        "cap": "höchstens {cap} des Netzpreises",
        "cap_first": "(geht vor)",
        "invoice_average": "mengengewichtetes Mittel",
        "daily_mean": "Tagesmittel am {date}",
        "unavailable": "Tagesmittel nicht verfügbar",
    },
    "fr": {
        "formula": "Part du producteur · injection + {share} × (réseau − injection)",
        "add_ons": "injection avec suppléments",
        "floor": "minimum 0",
        "cap": "au plus {cap} du prix du réseau",
        "cap_first": "(prioritaire)",
        "invoice_average": "moyenne pondérée par les kWh",
        "daily_mean": "Moyenne du {date}",
        "unavailable": "Moyenne journalière indisponible",
    },
    "it": {
        "formula": "Quota del produttore · immissione + {share} × (rete − immissione)",
        "add_ons": "immissione con supplementi",
        "floor": "minimo 0",
        "cap": "al massimo {cap} del prezzo di rete",
        "cap_first": "(prevale)",
        "invoice_average": "media ponderata per kWh",
        "daily_mean": "Media del {date}",
        "unavailable": "Media giornaliera non disponibile",
    },
    "en": {
        "formula": "Producer share · feed-in + {share} × (grid − feed-in)",
        "add_ons": "feed-in includes add-ons",
        "floor": "minimum 0",
        "cap": "at most {cap} of the grid price",
        "cap_first": "(takes precedence)",
        "invoice_average": "kWh-weighted average",
        "daily_mean": "Daily mean on {date}",
        "unavailable": "Daily mean unavailable",
    },
}


@dataclass(frozen=True)
class SupplyText:
    name: str
    legend: str
    estimated: str
    uncapped: str
    base: str
    explanation: str


_SUPPLY = {
    "en": SupplyText("Supply and demand", "C consumption, P production, F feed-in, G grid", "Estimated readings", "no cap", "base feed-in only",
           "Every 15 min, C = consumption, P = production, F = feed-in, G = direct grid costs. "
           "Example before limits in Rp/kWh for C = 1 and P = 3 kWh, F = 8 and G = 27.6 gives 12.9. "
           "Quarterly prices may delay billing. When F exceeds G the uncapped rate can exceed G. A negative G overrides the floor with a cap."),
    "de": SupplyText("Angebot und Nachfrage", "C Verbrauch, P Produktion, F Einspeisung, G Netz", "Geschätzte Messwerte", "ohne Obergrenze", "nur Grundvergütung",
           "Je 15 Min. gilt C = Verbrauch, P = Produktion, F = Einspeisung, G = direkte Netzkosten. "
           "Beispiel vor Begrenzung in Rp./kWh bei C = 1 und P = 3 kWh, F = 8 und G = 27,6 ergibt 12,9. "
           "Quartalspreise können die Abrechnung verzögern. Bei F über G kann der Preis ohne Obergrenze G übersteigen. Bei negativem G geht die Obergrenze vor."),
    "fr": SupplyText("Offre et demande", "C consommation, P production, F injection, G réseau", "Relevés estimés", "sans plafond", "injection de base seule",
           "Par quart d’heure, C = consommation, P = production, F = injection, G = coûts directs du réseau. "
           "Exemple avant limites en ct./kWh avec C = 1 et P = 3 kWh, F = 8 et G = 27,6 donne 12,9. "
           "Les prix trimestriels peuvent retarder la facture. Si F dépasse G, le prix sans plafond peut dépasser G. Si G est négatif, le plafond prime."),
    "it": SupplyText("Domanda e offerta", "C consumo, P produzione, F immissione, G rete", "Letture stimate", "senza tetto", "solo rimunerazione di base",
           "Ogni 15 min, C = consumo, P = produzione, F = immissione, G = costi diretti di rete. "
           "Esempio prima dei limiti in ct./kWh con C = 1 e P = 3 kWh, F = 8 e G = 27,6 dà 12,9. "
           "I prezzi trimestrali possono ritardare la fattura. Se F supera G, il prezzo senza tetto può superare G. Se G è negativo, prevale il tetto."),
}


def supply_text(lang):
    return _SUPPLY.get(lang, _SUPPLY["de"])


def estimated_note(lang):
    return supply_text(lang).estimated


def fixed_share_label(tariff, lang: str, *, invoice: bool = False, show_mode: bool = True) -> str:
    text = _FIXED_SHARE.get(lang, _FIXED_SHARE["de"])
    # The annual financial summary groups stored invoice lines by exact description.
    unit = "%" if invoice else "\u00a0%"
    supply = tariff.billing_mode == "supply_demand"
    words = supply_text(lang)
    if supply:
        parts = [words.name] if show_mode else []
        parts.append("min(F, G) + C/(C + P) × |G − F|")
        if not tariff.include_feed_in_add_ons:
            parts.append(words.base)
    else:
        parts = [text["formula"].format(share=f"{tariff.producer_share_percent:.2f}{unit}")]
    if tariff.include_feed_in_add_ons:
        parts.append(text["add_ons"])
    if tariff.local_zero_floor:
        parts.append(text["floor"])
    if tariff.grid_price_cap_percent is not None:
        cap = text["cap"].format(cap=f"{tariff.grid_price_cap_percent:.2f}{unit}")
        parts.append(f'{cap} {text["cap_first"]}' if tariff.local_zero_floor else cap)
    elif supply:
        parts.append(words.uncapped)
    if invoice:
        parts.append(text["invoice_average"])
    return " · ".join(parts)


def fixed_share_row(tariff, summary: dict | None, date_pattern: str, *, show_mode=True) -> tuple[str, str, str | None]:
    """The formula, a dated note and the daily mean in Rp./kWh, or ``None`` when it is unavailable."""
    lang = tariff.zev.invoice_language
    text = _FIXED_SHARE.get(lang, _FIXED_SHARE["de"])
    if tariff.billing_mode == "supply_demand":
        return fixed_share_label(tariff, lang, show_mode=show_mode), supply_text(lang).explanation, None
    label, price = fixed_share_label(tariff, lang), summary["price_chf_per_kwh"]
    if price is None:
        return label, text["unavailable"], None
    day = format_date_value(date.fromisoformat(summary["reference_date"]), date_pattern)
    return label, text["daily_mean"].format(date=day), f"{Decimal(price) * 100:.3f}"
