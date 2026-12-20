"""Refresh the savings benchmarks independently of the VSE preview's H4 average."""

from collections import defaultdict
from decimal import Decimal, DecimalException, ROUND_HALF_UP

from django.core.management.base import CommandError

from tariffs.reference.profiles import ANNUAL_KWH, PROFILE_FILE
from zev.management.lindas import query_lindas

from .fetch_elcom_references import Command as ReferenceCommand, SITE_QUERY

FIELDS = ("total", "meteringrate", "fixcosts", "energyfixcost", "gridpowerprice", "energypowerprice",
          "gridusagediscount", "energydiscount")


def build_profiles(rows):
    by_site = defaultdict(lambda: defaultdict(set))
    for row in rows:
        operator = int(row["operator"]["value"].split("/")[-1])
        municipality = int(row["municipality"]["value"].split("/")[-1])
        category = row["category"]["value"].split("/")[-1]
        if category not in ANNUAL_KWH:
            continue
        try:
            amounts = [Decimal(row[field]["value"]) for field in FIELDS]
            if not all(n.is_finite() and n >= 0 for n in amounts):
                raise ValueError
        except (KeyError, TypeError, DecimalException, ValueError) as exc:
            raise CommandError(f"Invalid price for {operator}, {municipality}, {category}") from exc
        total, meter, fixed, energy_fixed, power, energy_power, grid_discount, energy_discount = amounts
        # These four amounts are annual CHF. Total and metering are already Rp/kWh.
        annual = fixed + energy_fixed + power + energy_power
        # Preserve fractional rappen from spreading annual fees over the profile.
        rate = total - meter - annual * 100 / ANNUAL_KWH[category]
        # Do not guess how a discount is split between fixed and variable costs.
        value = None if grid_discount or energy_discount or not 0 < rate < 1000 else rate.quantize(
            Decimal("0.000000001"), rounding=ROUND_HALF_UP,
        ).normalize()
        by_site[operator, row["plz"]["value"]][category].add((municipality, value))

    for site, profiles in sorted(by_site.items()):
        municipalities = {m for values in profiles.values() for m, _ in values}
        if len(municipalities) != 1:
            continue
        rates = {key: next(iter(values))[1] for key, values in profiles.items() if len(values) == 1}
        if any(rates.values()):
            yield (*site, *[rates.get(key) for key in ANNUAL_KWH])


class Command(ReferenceCommand):
    help = "Replace the offline ElCom standard-product benchmarks for savings."
    data_file = PROFILE_FILE
    columns = tuple(ANNUAL_KWH)

    def references(self, year):
        query = SITE_QUERY % {
            "year": year, "fields": "?category " + " ".join("?" + f for f in FIELDS),
            "prices": "e:category ?category ; " + " ; ".join(f"e:{f} ?{f}" for f in FIELDS),
        }
        rows = list(build_profiles(query_lindas(query)))
        if any(not any(row[i] for row in rows) for i in range(2, 2 + len(self.columns))):
            raise CommandError(f"Missing ElCom category for {year}.")
        return rows
