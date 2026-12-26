"""Variable standard-product benchmarks, net Rp/kWh, from ElCom's electricity price cube.

Source https://energy.ld.admin.ch/elcom/electricityprice
Licence https://ld.admin.ch/vocabulary/TermsOfUse/Provide-the-Source
"""

import csv
from decimal import Decimal, DecimalException
from functools import cache
from pathlib import Path

PROFILE_FILE = Path(__file__).with_name("elcom_profiles.csv")
ANNUAL_KWH = {
    "H1": 1600, "H2": 2500, "H3": 4500, "H4": 4500,
    "H5": 7500, "H6": 25000, "H7": 13000, "H8": 7500,
    "C1": 8000, "C2": 30000, "C3": 150000, "C4": 500000,
    "C5": 500000, "C6": 1500000, "C7": 7500000,
}


@cache
def _sites():
    with PROFILE_FILE.open(encoding="utf-8", newline="") as handle:
        return {
            (int(row["operator_id"]), row["postal_code"], int(row["year"])): row
            for row in csv.DictReader(handle)
        }


def variable_prices(operator_id, postal_code, year):
    """Only offer a profile with a complete, unambiguous price for the connection."""
    if not operator_id or not postal_code:
        return {}
    try:
        row = _sites().get((operator_id, postal_code.strip(), year), {})
        rates = {key: Decimal(row[key]) for key in ANNUAL_KWH if row.get(key)}
        return {key: value for key, value in rates.items() if value.is_finite() and 0 < value < 1000}
    except (OSError, csv.Error, UnicodeError, DecimalException, ValueError, KeyError, TypeError):
        return {}
