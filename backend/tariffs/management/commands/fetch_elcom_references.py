"""Rebuild the offline H4 fixture, e.g. manage.py fetch_elcom_references 2026 2027."""

import csv
from collections import defaultdict
from decimal import DecimalException
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management.base import BaseCommand, CommandError

from tariffs.reference.elcom import DATA_FILE, parse_prices
from zev.management.lindas import query_lindas

MIN_OPERATORS = 400
MIN_POSTCODES = 2000

# Resolve the municipality across all categories first. For instance,
# operator 113 serves two municipalities at 4303 but only one has H4.
SITE_QUERY = """
PREFIX schema: <http://schema.org/>
PREFIX e: <https://energy.ld.admin.ch/elcom/electricityprice/dimension/>
SELECT DISTINCT ?operator ?municipality ?plz %(fields)s WHERE {
  {
    SELECT ?operator ?plz (SAMPLE(?area) AS ?municipality) WHERE {
      GRAPH <https://lindas.admin.ch/territorial> { ?area schema:postalCode ?plz }
      ?entry e:period "%(year)s"^^<http://www.w3.org/2001/XMLSchema#gYear> ;
             e:operator ?operator ; e:municipality ?area .
    } GROUP BY ?operator ?plz HAVING (COUNT(DISTINCT ?area) = 1)
  }
  ?obs e:period "%(year)s"^^<http://www.w3.org/2001/XMLSchema#gYear> ;
       e:operator ?operator ; e:municipality ?municipality ;
       e:product <https://energy.ld.admin.ch/elcom/electricityprice/product/standard> ;
       %(prices)s .
}
"""


def build_references(rows: list[dict]) -> list[tuple]:
    by_site = defaultdict(set)
    for row in rows:
        operator = int(row["operator"]["value"].rsplit("/", 1)[-1])
        municipality = int(row["municipality"]["value"].rsplit("/", 1)[-1])
        try:
            prices = parse_prices(*(row[field]["value"] for field in ("total", "meteringrate", "aidfee", "charge")))
        except (KeyError, ValueError, TypeError, DecimalException) as exc:
            raise CommandError(f"Invalid ElCom prices for operator {operator}, municipality {municipality}.") from exc
        by_site[operator, row["plz"]["value"]].add((municipality, *prices))

    # Reject conflicting observations even for a unique municipality.
    return [
        (*site, *next(iter(matches)))
        for site, matches in sorted(by_site.items()) if len(matches) == 1
    ]


class Command(BaseCommand):
    help = "Replace the ElCom H4 standard-product fixture with the specified tariff years."

    data_file = DATA_FILE
    columns = ("municipality_id", "total", "meteringrate", "aidfee", "charge")

    def references(self, year):
        query = SITE_QUERY % {
            "year": year, "fields": "?total ?meteringrate ?aidfee ?charge",
            "prices": """e:category <https://energy.ld.admin.ch/elcom/electricityprice/category/H4> ;
                e:total ?total ; e:meteringrate ?meteringrate ; e:aidfee ?aidfee ; e:charge ?charge""",
        }
        return build_references(query_lindas(query))

    def add_arguments(self, parser):
        parser.add_argument("years", nargs="+", type=int, help="All years to retain, from 2026 onwards.")
        parser.add_argument("--drop-years", action="store_true", help="Allow removal of years omitted from this run.")

    def handle(self, *args, **options):
        years = sorted(set(options["years"]))
        if min(years) < 2026:
            raise CommandError("ElCom only reports metering separately from 2026.")
        if self.data_file.exists():
            with self.data_file.open(encoding="utf-8", newline="") as handle:
                removed = {int(row["year"]) for row in csv.DictReader(handle)} - set(years)
            if removed and not options["drop_years"]:
                raise CommandError(f"Would remove {sorted(removed)}. Include these years or pass --drop-years.")

        records = []
        for year in years:
            rows = self.references(year)
            if len({row[0] for row in rows}) < MIN_OPERATORS or len({row[1] for row in rows}) < MIN_POSTCODES:
                raise CommandError(f"Insufficient ElCom coverage for {year}. Refusing to overwrite {self.data_file.name}.")
            records.extend((year, *row) for row in rows)
            self.stdout.write(f"{year}: {len(rows)} references")

        with TemporaryDirectory(dir=self.data_file.parent) as directory:
            snapshot = Path(directory) / self.data_file.name
            with snapshot.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerow(["year", "operator_id", "postal_code", *self.columns])
                writer.writerows(records)
            snapshot.replace(self.data_file)
        self.stdout.write(f"Replaced {self.data_file.name} with {len(records)} ElCom references for {years}.")
