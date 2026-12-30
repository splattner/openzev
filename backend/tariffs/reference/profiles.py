"""Annual standard-product benchmarks, net Rp/kWh, from ElCom's electricity price cube.

Source https://energy.ld.admin.ch/elcom/electricityprice
Licence https://ld.admin.ch/vocabulary/TermsOfUse/Provide-the-Source
"""

import csv
from dataclasses import dataclass
from decimal import Decimal, DecimalException, ROUND_HALF_UP
from functools import cache
from pathlib import Path

PROFILE_FILE = Path(__file__).with_name("elcom_profiles.csv")
ANNUAL_KWH = {
    "H1": 1600, "H2": 2500, "H3": 4500, "H4": 4500,
    "H5": 7500, "H6": 25000, "H7": 13000, "H8": 7500,
    "C1": 8000, "C2": 30000, "C3": 150000, "C4": 500000,
    "C5": 500000, "C6": 1500000, "C7": 7500000,
}


@dataclass(frozen=True)
class Profile:
    municipality_id: int
    total: Decimal
    meter: Decimal
    annual_chf: Decimal
    annual_kwh: int

    @property
    def variable(self):
        # Preserve fractional rappen until after spreading annual base and demand charges.
        value = self.total - self.meter - self.annual_chf * 100 / self.annual_kwh
        return value.quantize(Decimal("0.000000001"), rounding=ROUND_HALF_UP).normalize()

    def usable(self):
        values = (self.total, self.meter, self.annual_chf)
        return (self.municipality_id > 0 and all(n.is_finite() and n >= 0 for n in values)
                and self.total < 1000 and self.variable > 0)


@cache
def _sites():
    sites = {}
    with PROFILE_FILE.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            key = int(row["operator_id"]), row["postal_code"], int(row["year"])
            # A second row could refer to a different municipality. Never pick the last one.
            sites[key] = None if key in sites else row
    return sites


def standard_profiles(operator_id, postal_code, year) -> dict[str, Profile]:
    """Only offer complete, unambiguous observations for the connection."""
    if not operator_id or not postal_code:
        return {}
    try:
        row = _sites().get((operator_id, postal_code.strip(), year))
        if not row:
            return {}
        profiles = {}
        for key, kwh in ANNUAL_KWH.items():
            if not row.get(f"{key}_total"):
                continue
            profile = Profile(int(row["municipality_id"]), Decimal(row[f"{key}_total"]),
                              Decimal(row[f"{key}_meter"]), Decimal(row[f"{key}_annual_chf"]), kwh)
            if profile.usable():
                profiles[key] = profile
        return profiles
    except (OSError, csv.Error, UnicodeError, DecimalException, ValueError, KeyError, TypeError):
        return {}


def variable_prices(operator_id, postal_code, year):
    return {key: profile.variable for key, profile in standard_profiles(operator_id, postal_code, year).items()}
