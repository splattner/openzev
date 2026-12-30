import csv
from decimal import Decimal
from unittest.mock import patch

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from tariffs.management.commands.fetch_elcom_profiles import Command, FIELDS, PARTS, build_profiles
from tariffs.reference import elcom, profiles
from tariffs.reference.profiles import standard_profiles, variable_prices


def row(category, **overrides):
    fields = dict.fromkeys(FIELDS, "0")
    fields.update(obs=category, operator="625", municipality="616", plz="3110", category=category,
                  total="30.617", meteringrate="2", fixcosts="84")
    fields.update(overrides)
    return {key: {"value": value} for key, value in fields.items()}


def components(record, category):
    values = dict(zip(("operator_id", "postal_code", *Command.columns), record, strict=True))
    return tuple(values[f"{category}_{field}"] for field in PARTS)


class VariablePriceTests(SimpleTestCase):
    def test_profiles_exclude_fixed_metering_and_capacity_charges(self):
        rates = variable_prices(625, " 3110 ", 2027)
        self.assertEqual(rates["H4"], Decimal("26.750333333"))  # 30.617 - 2 - 84 * 100 / 4500
        self.assertEqual(rates["C4"], Decimal("23.023"))  # 25.657 - 0.024 - (450 + 12600) * 100 / 500000
        self.assertNotIn("C7", rates)
        self.assertEqual(variable_prices(113, "4303", 2027), {})
        self.assertEqual(variable_prices(None, "3110", 2027), {})
        self.assertEqual(variable_prices(625, "", 2027), {})

    def test_variable_prices_from_elcom_observations(self):
        observations = [
            row("H4"),
            row("C4", total="25.657", meteringrate="0.024", fixcosts="450", gridpowerprice="12600"),
            row("C7", operator="511", municipality="942", plz="3645", total="19.741",
                meteringrate="0.007", fixcosts="0", gridpowerprice="86064"),
        ]
        industrial, mixed = build_profiles(observations)
        self.assertEqual(components(industrial, "C7"), (Decimal("19.741"), Decimal("0.007"), 86064))
        self.assertEqual(components(mixed, "H4"), (Decimal("30.617"), 2, 84))
        self.assertEqual(components(mixed, "C4"), (Decimal("25.657"), Decimal("0.024"), 13050))

    def test_omit_discounted_and_conflicting_observations(self):
        observations = [row("H1"), row("H1", total="32"), row("H2", energydiscount="1"), row("H4")]
        rates = list(build_profiles(observations))
        self.assertEqual(rates[0][:3], (625, "3110", 616))
        for code in ("H1", "H2", "H3"):
            self.assertEqual(components(rates[0], code), (None, None, None))
        self.assertEqual(components(rates[0], "H4")[0], Decimal("30.617"))
        self.assertEqual(list(build_profiles([row("H4"), row("H4", obs="other")])), [])
        self.assertEqual(list(build_profiles([*observations, row("H4", municipality="777")])), [])
        with self.assertRaises(CommandError):
            list(build_profiles([row("H4", total="NaN")]))
        with patch("tariffs.management.commands.fetch_elcom_profiles.query_lindas", return_value=observations):
            with self.assertRaises(CommandError):
                Command().references(2027)

    def test_published_totals_and_fees(self):
        price = standard_profiles(625, "3110", 2027)["H4"]
        self.assertEqual((price.municipality_id, price.total, price.meter, price.annual_chf),
                         (616, Decimal("30.617"), 2, 84))
        for operator, postcode, year, total in [
            (625, "3110", 2026, "31.863"), (565, "8001", 2026, "24.758"), (565, "8001", 2027, "24.632"),
        ]:
            self.assertEqual(standard_profiles(operator, postcode, year)["H4"].total, Decimal(total))

    def test_duplicate_or_invalid_snapshot_has_no_comparison(self):
        from io import StringIO

        header = "year,operator_id,postal_code,municipality_id,H4_total,H4_meter,H4_annual_chf\n"
        valid = "2027,625,3110,616,30.617,2,84\n"
        self.addCleanup(profiles._sites.cache_clear)
        for data in (valid * 2, valid.replace("616", "0"), valid.replace("30.617", "NaN"), "broken"):
            profiles._sites.cache_clear()
            with patch.object(profiles, "PROFILE_FILE") as fixture:
                fixture.open.return_value = StringIO(header + data)
                self.assertEqual(standard_profiles(625, "3110", 2027), {})

    def test_malformed_bindings_raise_command_error(self):
        for field in ("obs", "plz", "operator", "municipality", "category", *FIELDS):
            observation = row("H4")
            del observation[field]
            with self.subTest(field=field), self.assertRaisesMessage(CommandError, "row 1"):
                list(build_profiles([observation]))
        for malformed in (row("H4", plz=""), row("H4", operator="invalid"), row("H4", obs=None)):
            with self.assertRaises(CommandError):
                list(build_profiles([malformed]))

    def test_shared_vse_observations_agree_before_annual_fee_deduction(self):
        with elcom.DATA_FILE.open(encoding="utf-8") as handle:
            references = {
                (r["year"], r["operator_id"], r["postal_code"]):
                (r["municipality_id"], Decimal(r["total"]), Decimal(r["meteringrate"]))
                for r in csv.DictReader(handle)
            }
        shared = 0
        with profiles.PROFILE_FILE.open(encoding="utf-8") as handle:
            for r in csv.DictReader(handle):
                key = r["year"], r["operator_id"], r["postal_code"]
                if r["H4_total"] and key in references:
                    shared += 1
                    self.assertEqual(references[key], (r["municipality_id"], Decimal(r["H4_total"]),
                                                       Decimal(r["H4_meter"])), key)
        self.assertGreater(shared, 0)
