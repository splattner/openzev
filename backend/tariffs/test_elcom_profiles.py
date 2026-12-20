from decimal import Decimal
from unittest.mock import patch

from django.core.management.base import CommandError
from django.test import SimpleTestCase

from tariffs.management.commands.fetch_elcom_profiles import Command, FIELDS, build_profiles
from tariffs.reference.profiles import variable_prices


def row(category, **overrides):
    fields = dict.fromkeys(FIELDS, "0")
    fields.update(operator="625", municipality="616", plz="3110", category=category,
                  total="30.617", meteringrate="2", fixcosts="84")
    fields.update(overrides)
    return {key: {"value": value} for key, value in fields.items()}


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
        self.assertEqual(industrial[-1], Decimal("18.58648"))
        self.assertEqual(mixed[5], Decimal("26.750333333"))
        self.assertEqual(mixed[13], Decimal("23.023"))

    def test_omit_discounted_and_conflicting_observations(self):
        observations = [row("H1"), row("H1", total="32"), row("H2", energydiscount="1"), row("H4")]
        rates = list(build_profiles(observations))
        self.assertEqual(rates[0][:6], (625, "3110", None, None, None, Decimal("26.750333333")))
        self.assertEqual(list(build_profiles([*observations, row("H4", municipality="777")])), [])
        with self.assertRaises(CommandError):
            list(build_profiles([row("H4", total="NaN")]))
        with patch("tariffs.management.commands.fetch_elcom_profiles.query_lindas", return_value=observations):
            with self.assertRaises(CommandError):
                Command().references(2027)
