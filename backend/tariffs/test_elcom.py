"""ElCom import benchmarks. No requests to LINDAS during tests or preview."""

import csv
from decimal import Decimal
from unittest.mock import mock_open, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from tariffs.management.commands.fetch_elcom_references import build_references
from tariffs.reference import elcom
from tariffs.reference.elcom import standard_references


class ElcomReferenceTests(SimpleTestCase):
    def test_muensingen_by_site_and_year_excludes_metering(self):
        refs = {ref.year: ref for ref in standard_references(625, " 3110 ")}
        self.assertEqual(refs[2026].reference_rp_per_kwh, Decimal("30.396"))
        self.assertEqual(refs[2027].reference_rp_per_kwh, Decimal("28.617"))
        self.assertEqual(refs[2027].aidfee_rp_per_kwh, Decimal("2.300"))
        self.assertEqual(refs[2027].charge_rp_per_kwh, Decimal("1.500"))

    def test_snapshot_has_one_valid_reference_per_site_and_year(self):
        with elcom.DATA_FILE.open(encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        keys = {(row["year"], row["operator_id"], row["postal_code"]) for row in rows}
        self.assertEqual(len(keys), len(rows))
        self.assertEqual(sum(map(len, elcom._load().values())), len(rows))

    def test_no_guess_from_postcode_or_operator_alone(self):
        for operator, postal_code in [(None, "3110"), (625, ""), (625, "0000"), (999999, "3110")]:
            self.assertEqual(standard_references(operator, postal_code), ())

    def test_only_one_of_two_municipalities_publishes_h4(self):
        # Operator 113 serves both 2822 and 2826 at 4303, only 2826 has H4.
        self.assertEqual(standard_references(113, "4303"), ())

    def test_missing_file_is_retried_and_one_bad_row_does_not_hide_other_sites(self):
        elcom._load.cache_clear()
        self.addCleanup(elcom._load.cache_clear)
        data = (
            "year,operator_id,postal_code,municipality_id,total,meteringrate,aidfee,charge\n"
            "2027,1,1000,1,invalid,2,2.3,1.5\n"
            "2027,1,1000,1,Infinity,2,2.3,1.5\n"
            "2027,1,1000,1,1000000,2,2.3,1.5\n"
            "2027,625,3110,616,30.617,2.000,2.300,1.500\n"
        )
        with patch.object(elcom, "DATA_FILE") as fixture:
            fixture.open.side_effect = [FileNotFoundError, mock_open(read_data=data)()]
            self.assertEqual(standard_references(625, "3110"), ())
            self.assertEqual(standard_references(1, "1000"), ())
            self.assertEqual(len(standard_references(625, "3110")), 1)

    def test_ambiguous_municipalities_are_excluded_even_at_the_same_price(self):
        def row(operator, municipality):
            return {
                "operator": {"value": f"operator/{operator}"},
                "municipality": {"value": f"municipality/{municipality}"},
                "plz": {"value": "4101"},
                "total": {"value": "31.977"},
                "meteringrate": {"value": "1.067"},
                "aidfee": {"value": "2.300"},
                "charge": {"value": "1.500"},
            }

        rows = [row(70, 2767), row(70, 2765), row(71, 2767), row(71, 2767)]
        self.assertEqual(build_references(rows), [
            (71, "4101", 2767, Decimal("31.977"), Decimal("1.067"), Decimal("2.300"), Decimal("1.500")),
        ])

    @patch("tariffs.management.commands.fetch_elcom_references.query_lindas", return_value=[])
    def test_empty_year_cannot_replace_the_fixture(self, query):
        with self.assertRaisesMessage(CommandError, "Insufficient ElCom coverage"):
            call_command("fetch_elcom_references", "2027", drop_years=True)

    @patch("tariffs.management.commands.fetch_elcom_references.query_lindas")
    def test_refresh_cannot_silently_drop_years_or_import_undefined_metering(self, query):
        with self.assertRaisesMessage(CommandError, "Would remove"):
            call_command("fetch_elcom_references", "2027")
        with self.assertRaisesMessage(CommandError, "from 2026"):
            call_command("fetch_elcom_references", "2025")
        query.assert_not_called()
        with self.assertRaisesMessage(CommandError, "Invalid ElCom prices"):
            build_references([{
                "operator": {"value": "operator/625"}, "municipality": {"value": "municipality/616"},
                "total": {"value": "30.617"}, "meteringrate": {"value": ""},
                "aidfee": {"value": "2.300"}, "charge": {"value": "1.500"},
            }])
