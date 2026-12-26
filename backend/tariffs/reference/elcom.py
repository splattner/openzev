"""Offline H4 standard-product prices in Rp./kWh excluding VAT.

Source: ElCom, https://energy.ld.admin.ch/elcom/electricityprice
Licence: https://ld.admin.ch/vocabulary/TermsOfUse/Provide-the-Source
Refresh with manage.py fetch_elcom_references YEAR [YEAR ...].
"""

import csv
import logging
from dataclasses import dataclass
from decimal import Decimal, DecimalException
from functools import cache
from pathlib import Path

DATA_FILE = Path(__file__).with_name("elcom_h4.csv")
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ElcomReference:
    year: int
    reference_rp_per_kwh: Decimal
    aidfee_rp_per_kwh: Decimal
    charge_rp_per_kwh: Decimal
    category: str = "H4"
    annual_kwh: int = 4500


def parse_prices(total: str, meteringrate: str, aidfee: str, charge: str) -> tuple[Decimal, ...]:
    prices = tuple(map(Decimal, (total, meteringrate, aidfee, charge)))
    if not all(p.is_finite() and 0 <= p <= Decimal("99999.999") for p in prices):
        raise ValueError("Invalid ElCom price")
    gross, meter, levy, regional = prices
    if gross <= meter or levy + regional > gross - meter:
        raise ValueError("Inconsistent ElCom components")
    return prices


@cache
def _load() -> dict[tuple[int, str], list[ElcomReference]]:
    by_site = {}
    with DATA_FILE.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            try:
                key = int(row["operator_id"]), row["postal_code"]
                total, meter, levy, regional = parse_prices(
                    row["total"], row["meteringrate"], row["aidfee"], row["charge"]
                )
                reference = ElcomReference(int(row["year"]), total - meter, levy, regional)
            except (KeyError, ValueError, TypeError, DecimalException):
                logger.warning("Skipping invalid ElCom reference for %s", row.get("year"))
                continue
            by_site.setdefault(key, []).append(reference)
    return by_site


def standard_references(operator_id: int | None, postal_code: str) -> tuple[ElcomReference, ...]:
    """Only unambiguous operator + site postcodes are included in the fixture."""
    postal_code = postal_code.strip()
    if not operator_id or not postal_code:
        return ()
    try:
        return tuple(_load().get((operator_id, postal_code), ()))
    except (OSError, csv.Error, UnicodeError):
        # Keep import available and retry on the next preview.
        logger.warning("Cannot read the optional ElCom fixture", exc_info=True)
        return ()
