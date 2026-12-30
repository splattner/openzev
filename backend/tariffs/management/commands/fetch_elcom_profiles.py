"""Retain annual price components separately from the VSE preview’s H4 average."""

from collections import defaultdict
from decimal import Decimal, DecimalException

from django.core.management.base import CommandError

from tariffs.reference.profiles import ANNUAL_KWH, PROFILE_FILE, Profile
from zev.management.lindas import query_lindas

from .fetch_elcom_references import Command as ReferenceCommand, SITE_QUERY

FIELDS = ("total", "meteringrate", "fixcosts", "energyfixcost", "gridpowerprice", "energypowerprice",
          "gridusagediscount", "energydiscount")
PARTS = ("total", "meter", "annual_chf")
COLUMNS = ("municipality_id", *(f"{key}_{part}" for key in ANNUAL_KWH for part in PARTS))


def _binding(row, field):
    text = row[field]["value"]
    if not isinstance(text, str) or not text.strip():
        raise ValueError
    return text.strip()


def build_profiles(rows):
    by_site = defaultdict(lambda: defaultdict(set))
    for number, row in enumerate(rows, 1):
        try:
            operator = int(_binding(row, "operator").rsplit("/", 1)[-1])
            municipality = int(_binding(row, "municipality").rsplit("/", 1)[-1])
            postcode = _binding(row, "plz")
            observation = _binding(row, "obs")
            category = _binding(row, "category").rsplit("/", 1)[-1]
            if operator <= 0 or municipality <= 0 or not postcode.isdecimal():
                raise ValueError
            if category not in ANNUAL_KWH:
                continue
            amounts = [Decimal(_binding(row, field)) for field in FIELDS]
            if not all(n.is_finite() and n >= 0 for n in amounts):
                raise ValueError
            total, meter, fixed, energy_fixed, power, energy_power, grid_discount, energy_discount = amounts
            # Annual CHF, unlike total and metering in Rp/kWh.
            annual = fixed + energy_fixed + power + energy_power
            profile = Profile(municipality, total, meter, annual, ANNUAL_KWH[category])
            # A discount cannot reliably be split between fixed and variable costs.
            value = None if grid_discount or energy_discount or not profile.usable() else profile
        except (KeyError, TypeError, DecimalException, ValueError) as exc:
            raise CommandError(f"Invalid ElCom observation at row {number}.") from exc
        # Different observations are ambiguous even if the displayed amounts agree.
        by_site[operator, postcode][category].add((municipality, observation, value))

    for site, profiles in sorted(by_site.items()):
        municipalities = {m for values in profiles.values() for m, _, _ in values}
        if len(municipalities) != 1:
            continue
        prices = {key: next(iter(values))[2] for key, values in profiles.items() if len(values) == 1}
        if any(prices.values()):
            columns = []
            for key in ANNUAL_KWH:
                price = prices.get(key)
                columns.extend(getattr(price, part, None) for part in PARTS)
            yield (*site, municipalities.pop(), *columns)


class Command(ReferenceCommand):
    help = "Replace the offline ElCom standard-product profiles for savings and tariff comparisons."
    data_file = PROFILE_FILE
    columns = COLUMNS

    def references(self, year):
        query = SITE_QUERY % {
            "year": year, "fields": "?obs ?category " + " ".join("?" + f for f in FIELDS),
            "prices": "e:category ?category ; " + " ; ".join(f"e:{f} ?{f}" for f in FIELDS),
        }
        rows = list(build_profiles(query_lindas(query)))
        header = ("operator_id", "postal_code", *self.columns)
        totals = [header.index(f"{key}_total") for key in ANNUAL_KWH]
        if any(not any(row[i] is not None for row in rows) for i in totals):
            raise CommandError(f"Missing ElCom category for {year}.")
        return rows
