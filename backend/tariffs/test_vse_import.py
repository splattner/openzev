"""Check VSE imports through the prices the billing engine reads.

Use InfraWerke Münsingen's published 2027 tariffs unchanged. Synthetic
documents cover formats absent from that fixture.
"""
import io
import json
import socket
import ssl
import urllib.error
import urllib.response
from datetime import date, datetime, time, timezone, timedelta
from decimal import Decimal
from pathlib import Path
from unittest import mock

import datetime as datetime_module

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from audit.models import AuditEvent
from tariffs.dynamic.discovery import SourceCapabilities
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.dynamic.vse_v1 import PricePoint
from tariffs.pricing import price_at
from tariffs.importers.planner import CandidateStatus, Selection, apply_import, plan_import
from tariffs.importers.remote import TariffFetchError, fetch_tariff_document
from tariffs.importers.vse_json import (
    FEE_BILLING_MODE_OPTIONS,
    TariffDocumentError,
    parse_document,
)
from tariffs.models import BillingMode, EnergyType, PeriodType, Tariff, TariffCategory
from testing.helpers import authenticate, make_user, create_managed_zev
from testing.openapi import json_request_validator, validate_json_response
from testing.outbound import dns_answer, mock_http, sent_bytes


PREVIEW_URL = "/api/v1/tariffs/imports/vse/preview/"
APPLY_URL = "/api/v1/tariffs/imports/vse/apply/"

#: A document actually published by a Swiss grid operator, not a fixture written
#: to match this importer. Provenance is in the spec.
REAL_DOCUMENT_PATH = Path(__file__).resolve().parent / "testdata" / "vse_tariffs_iwm_2027.json"


def real_document() -> dict:
    with REAL_DOCUMENT_PATH.open(encoding="utf-8") as handle:
        return json.load(handle)


def document(*entries) -> dict:
    return {"dsoName": "Test Werke", "dsoNumber": 10355012345, "tariffs": list(entries)}


def entry(**overrides) -> dict:
    base = {
        "tariffName": "Netznutzung Basis",
        "tariffType": "grid",
        "tariffForm": "constant",
        "startDate": "2027-01-01",
        "endDate": "2027-12-31",
        "customerType": "Haushalte",
        "prices": {"energy": [{"from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"}]},
    }
    base.update(overrides)
    return base


def by_name(parsed, name):
    return next(candidate for candidate in parsed.candidates if candidate.name == name)


def probe_capabilities(*, api_version="v1_0_5", supports_range=True, warnings=None):
    start = datetime(2027, 1, 1, tzinfo=timezone.utc)
    return SourceCapabilities(
        api_version=api_version,
        tariff_name="standard" if api_version == "v2_0_0" else "",
        request_mode="standard",
        query_tariff_type="grid",
        supports_range=supports_range,
        points=[PricePoint(start, start + timedelta(minutes=15), Decimal("0.12345"))],
        warnings=warnings or [],
    )


class RealDocumentTests(SimpleTestCase):
    """The published document has to come through without hand-holding."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.parsed = parse_document(real_document())

    def test_every_published_entry_is_understood(self):
        self.assertEqual(self.parsed.errors, [])
        self.assertEqual(self.parsed.dso_name, "InfraWerkeMünsingen")
        self.assertTrue(all(candidate.is_importable for candidate in self.parsed.candidates))

    def test_only_the_operators_own_default_product_is_pre_selected(self):
        """A community needs only a handful of the published components.

        Pre-ticking everything would be worse than pre-ticking nothing, so the
        recommendation follows the operator's own ``standardBasegroup`` flag.
        """
        recommended = sorted(c.name for c in self.parsed.candidates if c.recommended)

        self.assertEqual(recommended, [
            "Energie Basis Infra Blau (Arbeitspreis)",
            "Netznutzung Basis (Arbeitspreis)",
            "Netznutzung Basis (Grundpreis)",
        ])

    def test_a_base_and_energy_entry_becomes_two_tariffs(self):
        """One published tariff, two openZEV tariffs: ``Tariff`` carries a
        single ``billing_mode``, so a fee and a per-kWh price cannot share one."""
        fee = by_name(self.parsed, "Netznutzung Basis (Grundpreis)")
        energy = by_name(self.parsed, "Netznutzung Basis (Arbeitspreis)")

        self.assertEqual(fee.billing_mode, BillingMode.SHARED_MONTHLY_FEE)
        self.assertEqual(fee.fixed_price_chf, Decimal("7.00"))
        self.assertEqual(fee.category, TariffCategory.GRID_FEES)
        self.assertEqual(energy.billing_mode, BillingMode.ENERGY)
        self.assertEqual(energy.energy_type, EnergyType.GRID)
        self.assertEqual([p.price_chf_per_kwh for p in energy.periods], [Decimal("0.10600")])

    def test_a_three_window_two_price_tariff_maps_onto_HT_and_NT(self):
        """The document prices day, evening and night separately but with only
        two distinct prices, so it fits openZEV's HT/NT pair — the evening and
        night windows both become NT rows."""
        candidate = by_name(self.parsed, "Netznutzung Leistung (Arbeitspreis)")

        self.assertEqual(
            [(p.period_type, str(p.price_chf_per_kwh), p.time_from, p.time_to) for p in candidate.periods],
            [
                (PeriodType.HIGH, "0.07300", time(7, 0), time(21, 0)),
                (PeriodType.LOW, "0.06800", time(21, 0), time(23, 59)),
                (PeriodType.LOW, "0.06800", time(0, 0), time(7, 0)),
            ],
        )
        self.assertTrue(any("higher price" in warning for warning in candidate.warnings))

    def test_a_municipal_surcharge_becomes_its_own_levy(self):
        candidate = by_name(
            self.parsed,
            "Abgaben und Leistungen an das Gemeinwesen für alle Tarife – Münsingen (BFS 616) (Arbeitspreis)",
        )

        self.assertEqual(candidate.category, TariffCategory.LEVIES)
        self.assertEqual(candidate.periods[0].price_chf_per_kwh, Decimal("0.01500"))

    def test_power_and_reactive_charges_are_reported_not_dropped(self):
        candidate = by_name(self.parsed, "Netznutzung Leistung (Grundpreis)")

        demand = by_name(self.parsed, "Netznutzung Leistung (Leistungspreis)")
        self.assertEqual(demand.price_chf_per_kw, Decimal("7"))
        self.assertFalse(demand.recommended)
        self.assertEqual(demand.published_power[0]["to"], "23:59")
        self.assertTrue(any("reactive-power" in warning for warning in candidate.warnings))

    def test_components_priced_at_zero_are_offered_but_never_pre_selected(self):
        candidate = by_name(self.parsed, "Netznutzung OEB (Grundpreis)")

        self.assertEqual(candidate.fixed_price_chf, Decimal("0.00"))
        self.assertTrue(candidate.is_importable)
        self.assertFalse(candidate.recommended)


class DefensiveParsingTests(SimpleTestCase):
    """The OpenAPI definition is normative, but the NNMV-CH annex example has
    already drifted from it, so published documents follow either."""

    def test_swiss_dotted_dates_are_accepted(self):
        parsed = parse_document(document(entry(startDate="01.01.2027", endDate="31.12.2027")))

        self.assertEqual(parsed.candidates[0].valid_from, date(2027, 1, 1))
        self.assertEqual(parsed.candidates[0].valid_to, date(2027, 12, 31))

    def test_a_bare_number_is_accepted_as_a_base_price(self):
        """The annex prints ``"base": 5.52``; the OpenAPI models an object."""
        parsed = parse_document(document(entry(prices={"base": 5.52})))

        self.assertEqual(by_name(parsed, "Netznutzung Basis (Grundpreis)").fixed_price_chf, Decimal("5.52"))

    def test_weekday_and_month_codes_are_case_insensitive(self):
        parsed = parse_document(document(entry(prices={"energy": [
            {"months": ["JAN", "feb", "Mar", "apr", "may", "jun",
                        "jul", "aug", "sep", "oct", "nov", "dec"],
             "weekdays": ["mo", "TU", "We", "th", "fr", "sa", "su"],
             "from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"},
        ]})))

        self.assertTrue(parsed.candidates[0].is_importable)

    def test_a_window_that_wraps_past_midnight_is_split_in_two(self):
        """``TariffPeriod`` matches ``from <= t < to``; one row spanning
        midnight would match nothing at all."""
        parsed = parse_document(document(entry(tariffForm="multilevel", prices={"energy": [
            {"from": "06:00", "to": "22:00", "price": 0.2, "priceUnit": "CHF/kWh"},
            {"from": "22:00", "to": "06:00", "price": 0.1, "priceUnit": "CHF/kWh"},
        ]})))

        periods = parsed.candidates[0].periods

        self.assertEqual(
            [(p.period_type, p.time_from, p.time_to) for p in periods],
            [
                (PeriodType.HIGH, time(6, 0), time(22, 0)),
                (PeriodType.LOW, time(22, 0), time(23, 59)),
                (PeriodType.LOW, time(0, 0), time(6, 0)),
            ],
        )

    def test_one_bad_entry_does_not_block_the_rest(self):
        """A malformed entry for a customer group this ZEV does not use must
        not cost it the one it does."""
        parsed = parse_document(document(
            entry(tariffName="Broken", startDate="not-a-date"),
            entry(tariffName="Good"),
        ))

        self.assertEqual([error["tariff"] for error in parsed.errors], ["Broken"])
        self.assertEqual([c.name for c in parsed.candidates], ["Good (Arbeitspreis)"])

    def test_a_document_without_a_tariffs_array_is_rejected_outright(self):
        with self.assertRaises(TariffDocumentError):
            parse_document({"dsoName": "Test"})

    def test_a_json_array_is_rejected_outright(self):
        with self.assertRaises(TariffDocumentError):
            parse_document([{"tariffName": "x"}])

    def test_duplicate_tariff_names_are_reported_and_only_the_first_kept(self):
        parsed = parse_document(document(entry(), entry()))

        self.assertEqual(len(parsed.candidates), 1)
        self.assertIn("Duplicate tariff name", parsed.errors[0]["error"])


class UnsupportedConstructTests(SimpleTestCase):
    """Everything the model cannot express has to say so per entry. Silently
    dropping a construct is how a tariff ends up priced at the wrong number."""

    def test_a_dynamic_grid_tariff_is_importable_and_carries_its_url(self):
        parsed = parse_document(document(entry(
            tariffForm="dynamic",
            prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        candidate = parsed.candidates[0]
        self.assertTrue(candidate.is_importable)
        self.assertEqual(candidate.dynamic_url, "https://api.example.ch/v1/tariffs")
        self.assertEqual(candidate.dynamic_tariff_type, "grid")
        self.assertEqual(candidate.energy_type, EnergyType.GRID)
        self.assertEqual(candidate.periods, [])

    def test_a_dynamic_tariff_with_no_url_is_blocked(self):
        parsed = parse_document(document(entry(tariffForm="dynamic", prices={"dynamic": {}})))

        candidate = parsed.candidates[0]
        self.assertFalse(candidate.is_importable)
        self.assertIn("no URL", candidate.blocked_reason)

    def test_a_v2_dynamic_metering_tariff_is_reachable(self):
        parsed = parse_document(document(entry(
            tariffType="metering", tariffForm="dynamic",
            prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        candidate = parsed.candidates[0]
        self.assertTrue(candidate.is_importable)
        self.assertEqual(candidate.category, TariffCategory.METERING)
        self.assertEqual(candidate.energy_type, EnergyType.GRID)

    def test_only_dynamic_feed_in_maps_to_export_credits(self):
        for tariff_type, category in (
            ("feed_in", TariffCategory.ENERGY),
            ("refund", TariffCategory.GRID_FEES),
        ):
            parsed = parse_document(document(entry(
                tariffType=tariff_type,
                tariffForm="dynamic",
                prices={"dynamic": {"url": "https://api.example.ch/tariffs"}},
            )))

            candidate = parsed.candidates[0]
            if tariff_type == "refund":
                self.assertFalse(candidate.is_importable)
                self.assertIn("storage-qualified", candidate.blocked_reason)
                continue
            self.assertTrue(candidate.is_importable)
            self.assertEqual(candidate.category, category)
            self.assertEqual(candidate.energy_type, EnergyType.FEED_IN)

    def test_an_aggregate_dynamic_type_warns_about_double_billing(self):
        parsed = parse_document(document(entry(
            tariffType="integrated",
            tariffForm="dynamic",
            prices={"dynamic": {"url": "https://api.example.ch/tariffs"}},
        )))

        self.assertTrue(any(
            "already includes electricity, grid" in warning
            for warning in parsed.candidates[0].warnings
        ))

    def test_a_dynamic_tariff_warns_that_the_document_names_no_product(self):
        parsed = parse_document(document(entry(
            tariffForm="dynamic",
            prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        self.assertTrue(any("product" in warning for warning in parsed.candidates[0].warnings))

    def test_a_dynamic_feed_in_tariff_is_never_free(self):
        # is_free's static formula is all(price == 0 for period in periods),
        # which is vacuously True over an empty list — a dynamic candidate
        # always has an empty periods list, so this must be checked directly.
        parsed = parse_document(document(entry(
            tariffForm="dynamic",
            prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        self.assertFalse(parsed.candidates[0].is_free)

    def test_an_energy_price_in_the_wrong_unit_is_blocked(self):
        parsed = parse_document(document(entry(prices={"energy": [
            {"from": "00:00", "to": "00:00", "price": 7, "priceUnit": "CHF/kW/M"},
        ]})))

        self.assertIn("CHF/kW/M", parsed.candidates[0].blocked_reason)

    def test_a_base_price_in_the_wrong_unit_is_blocked(self):
        parsed = parse_document(document(entry(prices={"base": {"price": 90, "priceUnit": "CHF/kW/Y"}})))

        self.assertIn("CHF/kW/Y", parsed.candidates[0].blocked_reason)

    def test_a_negative_price_is_blocked(self):
        parsed = parse_document(document(entry(prices={"base": {"price": -1, "priceUnit": "CHF/M"}})))

        self.assertIn("negative", parsed.candidates[0].blocked_reason)

    def test_excess_precision_is_rounded_and_said_so(self):
        parsed = parse_document(document(entry(prices={"energy": [
            {"from": "00:00", "to": "00:00", "price": 0.1234567, "priceUnit": "CHF/kWh"},
        ]})))

        candidate = parsed.candidates[0]

        self.assertEqual(candidate.periods[0].price_chf_per_kwh, Decimal("0.12346"))
        self.assertTrue(any("rounded" in warning for warning in candidate.warnings))


WINTER = ["Oct", "Nov", "Dec", "Jan", "Feb", "Mar"]
SUMMER = ["Apr", "May", "Jun", "Jul", "Aug", "Sep"]


class SeasonalPriceTests(SimpleTestCase):
    """Winter/summer pricing is ordinary in Switzerland, and it combines with
    HT/NT — so the flat/HT/NT question has to be answered per season, not once
    for the whole entry."""

    def _parse(self, energy):
        return parse_document(document(entry(tariffForm="multilevel", prices={"energy": energy})))

    def test_a_two_season_flat_tariff_becomes_one_band_per_season(self):
        parsed = self._parse([
            {"months": WINTER, "from": "00:00", "to": "00:00", "price": 0.2, "priceUnit": "CHF/kWh"},
            {"months": SUMMER, "from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"},
        ])
        candidate = parsed.candidates[0]

        self.assertTrue(candidate.is_importable)
        self.assertEqual(
            [(p.period_type, str(p.price_chf_per_kwh), p.months) for p in candidate.periods],
            [
                (PeriodType.FLAT, "0.20000", "1,2,3,10,11,12"),
                (PeriodType.FLAT, "0.10000", "4,5,6,7,8,9"),
            ],
        )

    def test_four_distinct_prices_fit_when_they_are_two_per_season(self):
        """Globally there are four prices, which the old rule refused. But a
        winter band never competes with a summer one, so each season has its
        own HT and NT slot."""
        parsed = self._parse([
            {"months": WINTER, "from": "07:00", "to": "22:00", "price": 0.24, "priceUnit": "CHF/kWh"},
            {"months": WINTER, "from": "22:00", "to": "07:00", "price": 0.18, "priceUnit": "CHF/kWh"},
            {"months": SUMMER, "from": "07:00", "to": "22:00", "price": 0.14, "priceUnit": "CHF/kWh"},
            {"months": SUMMER, "from": "22:00", "to": "07:00", "price": 0.11, "priceUnit": "CHF/kWh"},
        ])
        candidate = parsed.candidates[0]

        self.assertTrue(candidate.is_importable, candidate.blocked_reason)
        self.assertEqual(
            [(p.period_type, str(p.price_chf_per_kwh), p.months) for p in candidate.periods],
            [
                (PeriodType.HIGH, "0.24000", "1,2,3,10,11,12"),
                (PeriodType.LOW, "0.18000", "1,2,3,10,11,12"),
                (PeriodType.LOW, "0.18000", "1,2,3,10,11,12"),
                (PeriodType.HIGH, "0.14000", "4,5,6,7,8,9"),
                (PeriodType.LOW, "0.11000", "4,5,6,7,8,9"),
                (PeriodType.LOW, "0.11000", "4,5,6,7,8,9"),
            ],
        )

    def test_three_prices_become_plain_bands_rather_than_being_refused(self):
        """HT and NT are the names of a two-band tariff. A third price has no
        such name — the standard does not label its bands — so the bands are
        told apart by their windows instead of being turned away."""
        parsed = self._parse([
            {"from": "00:00", "to": "08:00", "price": 0.1, "priceUnit": "CHF/kWh"},
            {"from": "08:00", "to": "16:00", "price": 0.2, "priceUnit": "CHF/kWh"},
            {"from": "16:00", "to": "23:59", "price": 0.3, "priceUnit": "CHF/kWh"},
        ])
        candidate = parsed.candidates[0]

        self.assertTrue(candidate.is_importable, candidate.blocked_reason)
        self.assertEqual(
            [(p.period_type, str(p.price_chf_per_kwh), p.time_from, p.time_to) for p in candidate.periods],
            [
                (PeriodType.BAND, "0.10000", time(0, 0), time(8, 0)),
                (PeriodType.BAND, "0.20000", time(8, 0), time(16, 0)),
                (PeriodType.BAND, "0.30000", time(16, 0), time(23, 59)),
            ],
        )

    def test_three_prices_carry_no_HT_NT_guess(self):
        """The heuristic only exists to name a pair. With three bands there is
        no pair, so nothing is assumed and nothing is warned about."""
        parsed = self._parse([
            {"from": "00:00", "to": "08:00", "price": 0.1, "priceUnit": "CHF/kWh"},
            {"from": "08:00", "to": "16:00", "price": 0.2, "priceUnit": "CHF/kWh"},
            {"from": "16:00", "to": "23:59", "price": 0.3, "priceUnit": "CHF/kWh"},
        ])

        self.assertEqual([w for w in parsed.candidates[0].warnings if "higher price" in w], [])

    def test_two_prices_still_become_HT_and_NT(self):
        """The common case has to keep its names: the contract PDF and the
        price chart both look bands up by them."""
        parsed = self._parse([
            {"from": "07:00", "to": "22:00", "price": 0.2, "priceUnit": "CHF/kWh"},
            {"from": "22:00", "to": "07:00", "price": 0.1, "priceUnit": "CHF/kWh"},
        ])

        self.assertEqual(
            {p.period_type for p in parsed.candidates[0].periods},
            {PeriodType.HIGH, PeriodType.LOW},
        )

    def test_a_year_round_band_stores_no_months_at_all(self):
        """Blank already means "every month" to the engine, so a non-seasonal
        import is byte-for-byte what it was before seasons existed."""
        parsed = self._parse([
            {"months": [], "from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"},
        ])

        self.assertEqual(parsed.candidates[0].periods[0].months, "")

    def test_seasons_that_overlap_are_refused_rather_than_guessed(self):
        """Grouping is by exact month set, so two groups sharing months would
        be mapped as if they never competed — and the engine would price those
        months from whichever sorted first."""
        parsed = self._parse([
            {"months": ["Jan", "Feb", "Mar"], "from": "00:00", "to": "00:00",
             "price": 0.2, "priceUnit": "CHF/kWh"},
            {"months": ["Mar", "Apr"], "from": "00:00", "to": "00:00",
             "price": 0.1, "priceUnit": "CHF/kWh"},
        ])

        self.assertIn("apply in the same months", parsed.candidates[0].blocked_reason)

    def test_a_year_only_partly_priced_is_imported_but_flagged(self):
        parsed = self._parse([
            {"months": WINTER, "from": "00:00", "to": "00:00", "price": 0.2, "priceUnit": "CHF/kWh"},
        ])
        candidate = parsed.candidates[0]

        self.assertTrue(candidate.is_importable)
        self.assertTrue(any("only 6 of 12 months" in w for w in candidate.warnings))

    def test_the_HT_NT_heuristic_is_reported_per_season(self):
        """The two seasons pick different prices, so one warning naming one
        pair would be telling the user about half of what happened."""
        parsed = self._parse([
            {"months": WINTER, "from": "07:00", "to": "22:00", "price": 0.24, "priceUnit": "CHF/kWh"},
            {"months": WINTER, "from": "22:00", "to": "07:00", "price": 0.18, "priceUnit": "CHF/kWh"},
            {"months": SUMMER, "from": "07:00", "to": "22:00", "price": 0.14, "priceUnit": "CHF/kWh"},
            {"months": SUMMER, "from": "22:00", "to": "07:00", "price": 0.11, "priceUnit": "CHF/kWh"},
        ])
        heuristic = [w for w in parsed.candidates[0].warnings if "higher price" in w]

        self.assertEqual(len(heuristic), 2)
        self.assertTrue(any("0.24" in w for w in heuristic))
        self.assertTrue(any("0.14" in w for w in heuristic))


class PlanningTests(TestCase):
    """What an import would do to *this* ZEV, which is where a careless import
    doubles somebody's bill."""

    def setUp(self):
        self.owner = make_user("vse_plan_owner", UserRole.USER)
        self.zev = create_managed_zev(name="Plan ZEV", owner=self.owner, zev_type="zev")

    def _apply(self, doc, selections=None, url="https://example.ch/tariffs.json"):
        parsed = parse_document(doc)
        if selections is None:
            selections = [Selection(c.key) for c in parsed.candidates if c.is_importable]
        return apply_import(
            zev=self.zev, document=parsed, selections=selections,
            source_url=url, imported_on=date(2026, 9, 2),
        )

    def test_a_name_the_zev_has_never_seen_is_new(self):
        planned = plan_import(self.zev.id, parse_document(document(entry())))

        self.assertEqual(planned[0].status, CandidateStatus.NEW)

    def test_importing_the_same_document_twice_changes_nothing(self):
        """Idempotency is not a nicety: the second run must not trip the
        same-name overlap guard, and must not create a second copy that would
        bill twice."""
        doc = document(entry())
        self._apply(doc)

        planned = plan_import(self.zev.id, parse_document(doc))
        report, created = self._apply(doc)

        self.assertEqual(planned[0].status, CandidateStatus.DUPLICATE)
        self.assertEqual(created, [])
        self.assertEqual(len(report.skipped), 1)
        self.assertEqual(Tariff.objects.filter(zev=self.zev).count(), 1)

    def test_next_years_document_appends_a_version_and_closes_the_previous_one(self):
        self._apply(document(entry(prices={"energy": [
            {"from": "00:00", "to": "00:00", "price": 0.10, "priceUnit": "CHF/kWh"},
        ]})))
        next_year = document(entry(startDate="2028-01-01", endDate="2028-12-31", prices={"energy": [
            {"from": "00:00", "to": "00:00", "price": 0.12, "priceUnit": "CHF/kWh"},
        ]}))

        planned = plan_import(self.zev.id, parse_document(next_year))
        self._apply(next_year)

        self.assertEqual(planned[0].status, CandidateStatus.NEW_VERSION)
        versions = list(Tariff.objects.filter(zev=self.zev).order_by("valid_from"))
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[0].valid_to, date(2027, 12, 31))
        self.assertEqual(versions[1].valid_from, date(2028, 1, 1))
        self.assertEqual(versions[1].periods.first().price_chf_per_kwh, Decimal("0.12000"))

    def test_a_later_version_caps_the_preview_and_import_in_the_same_year(self):
        self._apply(document(entry()))
        earlier = document(entry(startDate="2026-01-01", endDate="2027-12-31"))
        planned, = plan_import(self.zev.id, parse_document(earlier))
        self.assertEqual(planned.status, CandidateStatus.NEW_VERSION)
        self.assertEqual(planned.candidate.valid_to, date(2027, 12, 31))
        self.assertEqual(planned.effective_valid_to, date(2026, 12, 31))

        report, _ = self._apply(earlier)
        self.assertEqual(report.errors, [])
        imported = Tariff.objects.get(zev=self.zev, valid_from=date(2026, 1, 1))
        self.assertEqual(imported.valid_to, planned.effective_valid_to)

    def test_an_open_ended_predecessor_is_closed_rather_than_colliding(self):
        """A hand-entered tariff usually has no end date, so the first import
        under that name has to truncate it or the overlap guard rejects it."""
        Tariff.objects.create(
            zev=self.zev, name="Netznutzung Basis (Arbeitspreis)",
            category=TariffCategory.GRID_FEES, billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID, valid_from=date(2025, 1, 1),
        )

        report, _ = self._apply(document(entry()))

        self.assertEqual(report.errors, [])
        self.assertEqual(len(report.created), 1)
        predecessor = Tariff.objects.get(zev=self.zev, valid_from=date(2025, 1, 1))
        self.assertEqual(predecessor.valid_to, date(2026, 12, 31))

    def test_a_name_that_already_means_something_else_is_a_conflict(self):
        """Versions of one tariff must agree on what the tariff is; importing
        a grid fee over a local-energy tariff of the same name would make the
        series incoherent."""
        Tariff.objects.create(
            zev=self.zev, name="Netznutzung Basis (Arbeitspreis)",
            category=TariffCategory.ENERGY, billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.LOCAL, valid_from=date(2025, 1, 1),
        )

        planned = plan_import(self.zev.id, parse_document(document(entry())))
        report, created = self._apply(document(entry()))

        self.assertEqual(planned[0].status, CandidateStatus.CONFLICT)
        self.assertEqual(created, [])
        self.assertIn("already exists in this ZEV", report.skipped[0]["reason"])
        self.assertEqual(planned[0].detail.code, "tariff_conflict")

    # ── Re-importing a fee whose billing mode the user already chose ───────
    #
    # The document does not record which of the three monthly modes a fee was
    # imported as — that answer is the user's. So next year's document
    # proposes the default again, and the plan has to reconcile it with the
    # choice already made rather than refuse.

    FEE_DOC = {
        "base": {"price": 7, "priceUnit": "CHF/M"},
        "energy": [{"from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"}],
    }

    def _existing_fee(self, billing_mode, valid_from=date(2025, 1, 1)):
        return Tariff.objects.create(
            zev=self.zev, name="Netznutzung Basis (Grundpreis)",
            category=TariffCategory.GRID_FEES, billing_mode=billing_mode,
            energy_type=None, fixed_price_chf=Decimal("6.00"), valid_from=valid_from,
        )

    def _fee_plan(self, **kwargs):
        planned = plan_import(self.zev.id, parse_document(document(entry(prices=self.FEE_DOC))))
        return next(p for p in planned if p.candidate.name == "Netznutzung Basis (Grundpreis)")

    def test_a_fee_billed_differently_is_matched_to_the_series_not_refused(self):
        """The reported bug: the preview called this a conflict, and a
        conflicting row is unselectable — which disables the billing-mode
        dropdown that was the only way to resolve it."""
        self._existing_fee(BillingMode.MONTHLY_FEE)

        fee = self._fee_plan()

        self.assertEqual(fee.status, CandidateStatus.NEW_VERSION)
        self.assertEqual(fee.candidate.billing_mode, BillingMode.MONTHLY_FEE)
        self.assertIn("to match the versions already here", fee.detail)

    def test_matching_the_series_survives_through_to_what_is_created(self):
        self._existing_fee(BillingMode.PER_METERING_POINT_MONTHLY_FEE)

        report, created = self._apply(document(entry(prices=self.FEE_DOC)))

        self.assertEqual(report.errors, [])
        fee = next(t for t in created if t.name == "Netznutzung Basis (Grundpreis)")
        self.assertEqual(fee.billing_mode, BillingMode.PER_METERING_POINT_MONTHLY_FEE)

    def test_an_explicit_choice_is_never_silently_overruled(self):
        """Matching the series is for an unanswered question. Someone who
        picked a mode outright gets told it cannot be, rather than having the
        import quietly bill it another way."""
        self._existing_fee(BillingMode.MONTHLY_FEE)
        parsed = parse_document(document(entry(prices=self.FEE_DOC)))
        fee = by_name(parsed, "Netznutzung Basis (Grundpreis)")

        report, created = apply_import(
            zev=self.zev, document=parsed,
            selections=[Selection(fee.key, billing_mode=BillingMode.SHARED_MONTHLY_FEE)],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
        )

        self.assertEqual(created, [])
        self.assertIn("must agree", report.skipped[0]["reason"])
        self.assertEqual(report.skipped[0]["reason"].code, "tariff_mode_conflict")
        self.assertEqual(Tariff.objects.filter(name="Netznutzung Basis (Grundpreis)").count(), 1)

    def test_choosing_the_mode_the_series_already_uses_is_accepted(self):
        self._existing_fee(BillingMode.MONTHLY_FEE)
        parsed = parse_document(document(entry(prices=self.FEE_DOC)))
        fee = by_name(parsed, "Netznutzung Basis (Grundpreis)")

        report, created = apply_import(
            zev=self.zev, document=parsed,
            selections=[Selection(fee.key, billing_mode=BillingMode.MONTHLY_FEE)],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
        )

        self.assertEqual(report.errors, [])
        self.assertEqual(len(created), 1)
        self.assertEqual(created[0].billing_mode, BillingMode.MONTHLY_FEE)

    def test_a_mode_the_candidate_cannot_be_imported_as_is_still_a_conflict(self):
        """An energy tariff offers no modes at all, so there is nothing to
        match it to — that mismatch stays a dead end."""
        Tariff.objects.create(
            zev=self.zev, name="Netznutzung Basis (Arbeitspreis)",
            category=TariffCategory.GRID_FEES, billing_mode=BillingMode.MONTHLY_FEE,
            energy_type=EnergyType.GRID, valid_from=date(2025, 1, 1),
        )

        planned = plan_import(self.zev.id, parse_document(document(entry())))

        self.assertEqual(planned[0].status, CandidateStatus.CONFLICT)

    # ── Provenance: a series keeps its identity through a rename ───────────

    def test_a_renamed_series_gets_the_new_version_not_a_second_series(self):
        """The reported failure mode: the component suffix was the only record
        of where a tariff came from, so renaming the series made next year's
        document fork a parallel one and bill both."""
        first, _ = self._apply(document(entry()))
        self.assertEqual(len(first.created), 1)
        tariff = Tariff.objects.get(zev=self.zev)
        tariff.name = "Netznutzung (unser Name)"
        tariff.save()

        planned = plan_import(self.zev.id, parse_document(document(entry(
            startDate="2028-01-01", endDate="2028-12-31"))))

        self.assertEqual(planned[0].status, CandidateStatus.NEW_VERSION)
        self.assertEqual(planned[0].series_name, "Netznutzung (unser Name)")
        self.assertIn("Netznutzung (unser Name)", planned[0].detail)

    def test_the_new_version_is_written_under_the_name_the_series_answers_to(self):
        self._apply(document(entry()))
        tariff = Tariff.objects.get(zev=self.zev)
        tariff.name = "Netznutzung (unser Name)"
        tariff.save()

        report, created = self._apply(document(entry(
            startDate="2028-01-01", endDate="2028-12-31")))

        self.assertEqual(report.errors, [])
        self.assertEqual([t.name for t in created], ["Netznutzung (unser Name)"])
        self.assertEqual(
            Tariff.objects.filter(zev=self.zev).count(), 2,
            "a second series would mean both versions bill at once",
        )
        # The predecessor is still closed, which is what stops double billing.
        self.assertEqual(
            Tariff.objects.get(zev=self.zev, valid_from=date(2027, 1, 1)).valid_to,
            date(2027, 12, 31),
        )

    def test_provenance_is_recorded_on_what_the_import_creates(self):
        _, created = self._apply(document(entry(prices={
            "base": {"price": 7, "priceUnit": "CHF/M"},
            "energy": [{"from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"}],
        })))

        by_component = {t.source_component: t for t in created}
        self.assertEqual(set(by_component), {"base", "energy"})
        self.assertEqual(
            {t.source_series_name for t in created}, {"Netznutzung Basis"},
            "both components belong to the operator's one tariff",
        )

    def test_a_tariff_entered_by_hand_still_matches_on_its_name(self):
        """Nothing imported before provenance existed carries it, and neither
        does anything typed in, so the name has to keep working."""
        Tariff.objects.create(
            zev=self.zev, name="Netznutzung Basis (Arbeitspreis)",
            category=TariffCategory.GRID_FEES, billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID, valid_from=date(2025, 1, 1),
        )

        planned = plan_import(self.zev.id, parse_document(document(entry())))

        self.assertEqual(planned[0].status, CandidateStatus.NEW_VERSION)
        self.assertEqual(planned[0].series_name, "Netznutzung Basis (Arbeitspreis)")

    def test_renaming_does_not_capture_an_unrelated_tariff_of_the_same_name(self):
        """Provenance is more specific than the name, so a hand-made tariff
        that happens to be called what the document proposes is left alone."""
        self._apply(document(entry()))
        imported = Tariff.objects.get(zev=self.zev)
        imported.name = "Netznutzung (unser Name)"
        imported.save()
        unrelated = Tariff.objects.create(
            zev=self.zev, name="Netznutzung Basis (Arbeitspreis)",
            category=TariffCategory.GRID_FEES, billing_mode=BillingMode.ENERGY,
            energy_type=EnergyType.GRID, valid_from=date(2020, 1, 1),
            valid_to=date(2020, 12, 31),
        )

        report, created = self._apply(document(entry(
            startDate="2028-01-01", endDate="2028-12-31")))

        self.assertEqual(report.errors, [])
        self.assertEqual([t.name for t in created], ["Netznutzung (unser Name)"])
        unrelated.refresh_from_db()
        self.assertEqual(unrelated.valid_to, date(2020, 12, 31))

    def test_only_the_selected_candidates_are_created(self):
        parsed = parse_document(real_document())
        wanted = [c for c in parsed.candidates if c.recommended]

        report, _ = apply_import(
            zev=self.zev, document=parsed, selections=[Selection(c.key) for c in wanted],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
        )

        self.assertEqual(len(report.created), 3)
        self.assertEqual(Tariff.objects.filter(zev=self.zev).count(), 3)

    def test_a_blocked_candidate_is_never_written_even_if_asked_for(self):
        parsed = parse_document(document(entry(
            tariffType="grid", tariffForm="dynamic",
            prices={"dynamic": {"url": ""}},
        )))

        report, created = apply_import(
            zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
        )

        self.assertEqual(created, [])
        self.assertIn("no URL", report.skipped[0]["reason"])

    def test_a_dynamic_candidate_creates_a_tariff_linked_to_a_probed_source(self):
        from tariffs.dynamic.models import DynamicTariffSource

        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        with mock.patch(
            "tariffs.importers.planner.probe_source_configuration",
            return_value=probe_capabilities(),
        ) as probe:
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        probe.assert_called_once()
        self.assertEqual(len(created), 1)
        self.assertEqual(report.created[0]["dynamic"], True)
        tariff = created[0]
        self.assertIsNotNone(tariff.dynamic_source_id)
        source = DynamicTariffSource.objects.get(pk=tariff.dynamic_source_id)
        self.assertEqual(source.url, "https://api.example.ch/v1/tariffs")
        self.assertEqual(source.tariff_type, "grid")
        self.assertEqual(source.tariff_name, "")
        self.assertEqual(source.last_fetch_status, "ok")
        self.assertIsNotNone(source.last_fetch_at)
        self.assertIsNotNone(source.last_success_at)
        self.assertEqual(source.points.count(), 1)

    def test_the_probe_auto_detects_the_api_version_rather_than_assuming_v1(self):
        # The VSE tariff document names a tariffType (electricity/grid/
        # regional_fees), never a protocol version, and both v1.0.5 and
        # v2.0.0 define that vocabulary — so a document must be able to link
        # to either generation of endpoint.
        from tariffs.dynamic.models import DynamicTariffSource

        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v2/tariffs"}},
        )))

        with mock.patch(
            "tariffs.importers.planner.probe_source_configuration",
            return_value=probe_capabilities(api_version="v2_0_0"),
        ) as probe:
            _report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        self.assertNotIn("api_version", probe.call_args.kwargs)
        source = DynamicTariffSource.objects.get(pk=created[0].dynamic_source_id)
        self.assertEqual(source.api_version, "v2_0_0")

    def test_a_new_dynamic_source_reports_units_it_cannot_bill(self):
        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))
        warning = "The grid series also publishes a fixed charge (CHF_m) which is not billed here."

        with mock.patch(
            "tariffs.importers.planner.probe_source_configuration",
            return_value=probe_capabilities(warnings=[warning]),
        ):
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        self.assertEqual(len(created), 1)
        self.assertEqual(report.created[0]["dynamic_source_warnings"], [warning])

    def test_an_integrated_import_upgrades_the_warning_to_the_probed_version(self):
        parsed = parse_document(document(entry(
            tariffType="integrated",
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))
        preview_warning = " ".join(parsed.candidates[0].warnings)
        self.assertIn("already includes electricity, grid", preview_warning)
        self.assertIn("also includes metering, national_fees", preview_warning)

        with mock.patch(
            "tariffs.importers.planner.probe_source_configuration",
            return_value=probe_capabilities(api_version="v2_0_0"),
        ):
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        self.assertEqual(len(created), 1)
        self.assertTrue(any(
            "already includes electricity, grid, metering, national_fees" in warning
            for warning in report.created[0]["dynamic_source_warnings"]
        ))

    def test_a_new_dynamic_source_queues_one_backfill_after_commit(self):
        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        with (
            mock.patch(
                "tariffs.importers.planner.probe_source_configuration",
                return_value=probe_capabilities(),
            ),
            mock.patch("tariffs.importers.planner.fetch_dynamic_prices.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            _report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        delay.assert_called_once_with(str(created[0].dynamic_source_id), backfill=True)

    def test_a_failed_tariff_write_does_not_queue_the_initial_backfill(self):
        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        with (
            mock.patch(
                "tariffs.importers.planner.probe_source_configuration",
                return_value=probe_capabilities(),
            ),
            mock.patch("tariffs.importers.planner._create", side_effect=DjangoValidationError("invalid")),
            mock.patch("tariffs.importers.planner.fetch_dynamic_prices.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        self.assertEqual(created, [])
        self.assertEqual(len(report.errors), 1)
        delay.assert_not_called()
        self.assertFalse(DynamicTariffSource.objects.exists())

    def test_a_constraint_violation_is_a_per_candidate_row_not_a_crash(self):
        """IntegrityError has no .messages — it must not escape as a 500."""
        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        with (
            mock.patch(
                "tariffs.importers.planner.probe_source_configuration",
                return_value=probe_capabilities(),
            ),
            mock.patch(
                "tariffs.importers.planner._create",
                side_effect=IntegrityError('duplicate key value violates unique constraint "x"'),
            ),
            mock.patch("tariffs.importers.planner.fetch_dynamic_prices.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        self.assertEqual(created, [])
        self.assertEqual(len(report.errors), 1)
        self.assertIn("constraint", report.errors[0]["error"])
        delay.assert_not_called()
        self.assertFalse(DynamicTariffSource.objects.exists())

    def test_conflicting_probe_points_are_a_per_candidate_row(self):
        from tariffs.dynamic.fetch import PriceIntervalConflict

        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        with (
            mock.patch(
                "tariffs.importers.planner.probe_source_configuration",
                return_value=probe_capabilities(),
            ),
            mock.patch(
                "tariffs.importers.planner.initialise_source_from_probe",
                side_effect=PriceIntervalConflict(
                    "Price interval 2027-01-01T00:00:00+00:00 overlaps stored or incoming evidence."
                ),
            ),
            mock.patch("tariffs.importers.planner.fetch_dynamic_prices.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        self.assertEqual(created, [])
        self.assertEqual(len(report.errors), 1)
        self.assertIn("overlaps", report.errors[0]["error"])
        delay.assert_not_called()
        self.assertFalse(DynamicTariffSource.objects.exists())
        self.assertFalse(Tariff.objects.filter(zev=self.zev).exists())

    def test_dynamic_import_requires_an_explicit_product_choice(self):
        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/tariffs"}},
        )))
        with mock.patch("tariffs.importers.planner.probe_source_configuration") as probe:
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key)],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )
        self.assertFalse(created)
        self.assertIn("Choose a dynamic product", report.errors[0]["error"])
        probe.assert_not_called()

    def test_a_second_zev_reuses_the_source_after_confirming_its_version(self):
        from tariffs.dynamic.models import DynamicTariffSource

        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))
        with mock.patch(
            "tariffs.importers.planner.probe_source_configuration",
            return_value=probe_capabilities(),
        ):
            apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )
        self.assertEqual(DynamicTariffSource.objects.count(), 1)

        other_owner = make_user("vse_plan_other_owner", UserRole.USER)
        other_zev = create_managed_zev(name="Other Plan ZEV", owner=other_owner, zev_type="zev")
        other_document = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))
        with (
            mock.patch("tariffs.importers.planner.probe_source_configuration", return_value=probe_capabilities()) as probe,
            mock.patch("tariffs.importers.planner.fetch_dynamic_prices.delay") as delay,
            self.captureOnCommitCallbacks(execute=True),
        ):
            report, created = apply_import(
                zev=other_zev, document=other_document,
                selections=[Selection(other_document.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        probe.assert_called_once()
        self.assertEqual(len(created), 1)
        self.assertEqual(DynamicTariffSource.objects.count(), 1)
        delay.assert_not_called()

    @mock.patch("tariffs.importers.planner.probe_source_configuration")
    def test_reusing_a_failed_source_reports_its_operational_state(self, probe):
        from tariffs.dynamic.models import DynamicTariffSource

        warning = "The grid series also publishes a fixed charge (CHF_m) which is not billed here."
        probe.return_value = probe_capabilities(warnings=[warning])
        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))
        DynamicTariffSource.objects.create(
            label="Known broken source",
            url="https://api.example.ch/v1/tariffs",
            api_version="v1_0_5",
            tariff_type="grid",
            tariff_name="",
            last_fetch_status="failed",
            last_fetch_error="The operator endpoint is unavailable.",
            last_fetch_diagnostics=[{"code": "http_status", "params": {"status": 503}}],
        )

        report, created = apply_import(
            zev=self.zev,
            document=parsed,
            selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
            source_url="https://example.ch/t.json",
            imported_on=date(2026, 9, 2),
        )

        self.assertEqual(len(created), 1)
        warnings = report.created[0]["dynamic_source_warnings"]
        self.assertIn(warning, warnings)
        self.assertTrue(any("currently failing" in message for message in warnings))

        from tariffs.serializers import VseTariffImportCreatedSerializer
        result = VseTariffImportCreatedSerializer(report.created[0]).data
        self.assertIsNone(result["dynamic_source_warning_diagnostics"][0])
        self.assertEqual(result["dynamic_source_warning_diagnostics"][1], {
            "code": "source_fetch_failed", "params": {
                "name": "Known broken source",
                "diagnostics": [{"code": "http_status", "params": {"status": 503}}],
            },
        })

    def test_an_unreachable_dynamic_url_is_reported_and_creates_nothing(self):
        from tariffs.importers.remote import TariffFetchError

        parsed = parse_document(document(entry(
            tariffForm="dynamic", prices={"dynamic": {"url": "https://api.example.ch/v1/tariffs"}},
        )))

        with mock.patch(
            "tariffs.importers.planner.probe_source_configuration",
            side_effect=TariffFetchError("The operator's server answered HTTP 410."),
        ):
            report, created = apply_import(
                zev=self.zev, document=parsed, selections=[Selection(parsed.candidates[0].key, dynamic_tariff_name="")],
                source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
            )

        self.assertEqual(created, [])
        self.assertIn("410", report.errors[0]["error"])

    def test_two_versions_inside_one_document_are_chained_not_collided(self):
        """A document that publishes this year and next year under one name has
        to leave a closed timeline, which means each write plans against the
        one before it rather than against a list read once up front."""
        doc = document(
            entry(startDate="2027-01-01", endDate="2027-12-31"),
            entry(startDate="2028-01-01", endDate="2028-12-31", prices={"energy": [
                {"from": "00:00", "to": "00:00", "price": 0.12, "priceUnit": "CHF/kWh"},
            ]}),
        )

        report, _ = self._apply(doc)

        self.assertEqual(report.errors, [])
        versions = list(Tariff.objects.filter(zev=self.zev).order_by("valid_from"))
        self.assertEqual(len(versions), 2)
        self.assertEqual(versions[0].valid_to, date(2027, 12, 31))
        self.assertEqual(versions[1].valid_from, date(2028, 1, 1))

    def test_a_key_that_is_no_longer_in_the_document_is_an_error(self):
        report, _ = apply_import(
            zev=self.zev, document=parse_document(document(entry())),
            selections=[Selection("Something Else@2027-01-01")],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
        )

        self.assertIn("Run the preview again", report.errors[0]["error"])

    def test_the_source_url_is_recorded_on_every_imported_tariff(self):
        """A year later, whoever looks at the tariff has to be able to tell
        where the number came from without asking anyone."""
        self._apply(document(entry()), url="https://werke.example.ch/tarife.json")

        notes = Tariff.objects.get(zev=self.zev).notes

        self.assertIn("https://werke.example.ch/tarife.json", notes)
        self.assertIn("Test Werke", notes)
        self.assertIn("Haushalte", notes)


class BillingModeChoiceTests(TestCase):
    """A published base price is an amount per month; *who* pays it is the one
    thing the document cannot say. The preview asks rather than guessing, so
    the offered set and what the write path accepts must be the same set."""

    def setUp(self):
        self.owner = make_user("vse_mode_owner", UserRole.USER)
        self.zev = create_managed_zev(name="Mode ZEV", owner=self.owner, zev_type="zev")

    def _fee_and_energy(self):
        parsed = parse_document(document(entry(prices={
            "base": {"price": 7, "priceUnit": "CHF/M"},
            "energy": [{"from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"}],
        })))
        return (
            parsed,
            by_name(parsed, "Netznutzung Basis (Grundpreis)"),
            by_name(parsed, "Netznutzung Basis (Arbeitspreis)"),
        )

    def test_a_fee_offers_the_three_monthly_modes_and_defaults_to_the_shared_one(self):
        """Shared leads because the operator bills the community once for its
        connection; billing it per participant would collect it N times over."""
        _, fee, _ = self._fee_and_energy()

        self.assertEqual(fee.billing_mode, BillingMode.SHARED_MONTHLY_FEE)
        self.assertEqual(fee.billing_mode_options, FEE_BILLING_MODE_OPTIONS)

    def test_no_yearly_mode_is_ever_offered(self):
        """The yearly modes read ``fixed_price_chf`` as a per-year amount, so
        offering one for a CHF/M price would bill a twelfth of it."""
        self.assertEqual(
            [mode for mode in FEE_BILLING_MODE_OPTIONS if "yearly" in mode], []
        )

    def test_an_energy_candidate_offers_no_choice(self):
        _, _, energy = self._fee_and_energy()

        self.assertEqual(energy.billing_mode_options, ())

    def test_the_chosen_mode_is_what_gets_created(self):
        """A vZEV whose participants each hold their own contract picks the
        plain monthly fee."""
        parsed, fee, _ = self._fee_and_energy()

        report, _ = apply_import(
            zev=self.zev, document=parsed,
            selections=[Selection(fee.key, billing_mode=BillingMode.MONTHLY_FEE)],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 3),
        )

        self.assertEqual(report.created[0]["billing_mode"], BillingMode.MONTHLY_FEE)
        self.assertEqual(Tariff.objects.get(zev=self.zev).billing_mode, BillingMode.MONTHLY_FEE)

    def test_a_per_meter_charge_can_be_billed_per_metering_point(self):
        """The Messtarif is charged per meter, which is exactly the case the
        shared default gets wrong."""
        parsed, fee, _ = self._fee_and_energy()

        apply_import(
            zev=self.zev, document=parsed,
            selections=[Selection(fee.key, billing_mode=BillingMode.PER_METERING_POINT_MONTHLY_FEE)],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 3),
        )

        self.assertEqual(
            Tariff.objects.get(zev=self.zev).billing_mode,
            BillingMode.PER_METERING_POINT_MONTHLY_FEE,
        )

    def test_a_mode_that_was_never_offered_is_refused(self):
        """The candidate's own option list is the allowlist, so a client cannot
        reach a mode the preview did not render."""
        parsed, fee, _ = self._fee_and_energy()

        report, created = apply_import(
            zev=self.zev, document=parsed,
            selections=[Selection(fee.key, billing_mode=BillingMode.SHARED_YEARLY_FEE)],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 3),
        )

        self.assertEqual(created, [])
        self.assertIn("not a billing mode this tariff can be imported as", report.errors[0]["error"])

    def test_an_override_on_an_energy_tariff_is_refused_not_ignored(self):
        """Silently billing per kWh what somebody asked to be billed monthly is
        exactly what this feature must not do."""
        parsed, _, energy = self._fee_and_energy()

        report, created = apply_import(
            zev=self.zev, document=parsed,
            selections=[Selection(energy.key, billing_mode=BillingMode.MONTHLY_FEE)],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 3),
        )

        self.assertEqual(created, [])
        self.assertEqual(len(report.errors), 1)


class EnginePricingTests(TestCase):
    """The point of the import is that the engine reads back what the operator
    published — asserting on the stored rows alone would not show that."""

    def setUp(self):
        self.owner = make_user("vse_price_owner", UserRole.USER)
        self.zev = create_managed_zev(name="Pricing ZEV", owner=self.owner, zev_type="zev")
        parsed = parse_document(real_document())
        wanted = by_name(parsed, "Netznutzung Leistung (Arbeitspreis)")
        apply_import(
            zev=self.zev, document=parsed, selections=[Selection(wanted.key)],
            source_url="https://example.ch/t.json", imported_on=date(2026, 9, 2),
        )
        self.tariff = Tariff.objects.get(zev=self.zev)

    def _price_at(self, hour, minute=0):
        stamp = datetime_module.datetime(2027, 3, 15, hour, minute)
        _price, period = price_at(self.tariff, stamp)
        return period.price_chf_per_kwh if period is not None else None

    def test_daytime_consumption_is_priced_at_the_high_band(self):
        self.assertEqual(self._price_at(12), Decimal("0.07300"))

    def test_night_and_evening_consumption_are_priced_at_the_low_band(self):
        self.assertEqual(self._price_at(3), Decimal("0.06800"))
        self.assertEqual(self._price_at(22), Decimal("0.06800"))

    def test_the_band_boundaries_fall_the_way_the_document_wrote_them(self):
        self.assertEqual(self._price_at(6, 59), Decimal("0.06800"))
        self.assertEqual(self._price_at(7, 0), Decimal("0.07300"))
        self.assertEqual(self._price_at(20, 59), Decimal("0.07300"))
        self.assertEqual(self._price_at(21, 0), Decimal("0.06800"))


def fake_public_dns(*args, **kwargs):
    return dns_answer("93.184.216.34")


def fake_private_dns(*args, **kwargs):
    """An internal name resolving into RFC1918 space — what the guard is for."""
    return dns_answer("10.0.0.5", port=80)


def _fetch_with_body(body: bytes):
    url = "https://werke.example.ch/tarife.json"
    with (
        mock.patch("tariffs.importers.remote.socket.getaddrinfo", fake_public_dns),
        mock.patch("tariffs.importers.remote.build_pinned_opener") as opener,
    ):
        opener.return_value.open.return_value = urllib.response.addinfourl(io.BytesIO(body), {}, url)
        return fetch_tariff_document(url)


class RemoteFetchTests(SimpleTestCase):
    """The URL comes from the user — there is no registry of these documents —
    so this is a server-side request to an address a user chose."""

    def test_shared_address_space_is_refused_before_downloading(self):
        with mock.patch("tariffs.importers.remote.socket.getaddrinfo", return_value=dns_answer("100.64.0.1")), \
                mock.patch("urllib.request.OpenerDirector.open") as transport:
            with self.assertRaises(TariffFetchError):
                fetch_tariff_document("https://operator.example/tariffs.json")
            transport.assert_not_called()

    def test_overlong_dns_label_is_a_user_correctable_fetch_error(self):
        with self.assertRaises(TariffFetchError):
            fetch_tariff_document("https://" + "x" * 64 + ".example/tariffs.json")

    def test_malformed_urls_are_user_correctable_fetch_errors(self):
        for url in ("https://operator.example:65536/data", "https://operator.example:bad/data", "https://[broken/data"):
            with self.subTest(url=url), mock.patch("urllib.request.OpenerDirector.open") as transport:
                with self.assertRaises(TariffFetchError):
                    fetch_tariff_document(url)
                transport.assert_not_called()

    def test_a_url_resolving_into_private_space_is_refused(self):
        """Otherwise an authenticated user could aim the import at an internal
        service and read the answer back through the preview."""
        with mock_http(dns=[dns_answer("127.0.0.1", port=8000)]), self.assertRaises(TariffFetchError) as caught:
            fetch_tariff_document("http://127.0.0.1:8000/tariffs.json")

        self.assertIn("does not resolve to a public address", str(caught.exception))

    def test_localhost_is_refused_by_name_too(self):
        """Asserting on the message, not just the exception: without the
        address check this URL still fails, but with a connection error, which
        would make the test pass while the guard was gone."""
        with mock_http(dns=[dns_answer("::1", port=80)]), self.assertRaises(TariffFetchError) as caught:
            fetch_tariff_document("http://localhost/tariffs.json")

        self.assertIn("does not resolve to a public address", str(caught.exception))

    def test_the_refusal_does_not_report_what_the_name_resolved_to(self):
        """Blocking the request but naming the address turns a failed import
        into a way of mapping internal DNS: aim it at an internal hostname and
        read the answer off the error.

        The resolver is faked rather than pointed at ``localhost``: which of
        ``127.0.0.1`` and ``::1`` that yields depends on the host, so asserting
        on a literal made the test pass here and fail on CI.
        """
        with mock.patch("tariffs.importers.remote.socket.getaddrinfo", fake_private_dns):
            with self.assertRaises(TariffFetchError) as caught:
                fetch_tariff_document("http://internal-db.corp/tariffs.json")

        self.assertNotIn("10.0.0.5", str(caught.exception))
        self.assertIn("internal-db.corp", str(caught.exception))
        self.assertEqual(caught.exception.log_code, "public_url")

    def test_socket_errors_stay_internal_to_the_exception(self):
        """A raw URLError carries TLS and library detail about the deployment,
        none of which helps the user fix their URL."""
        with mock_http(b"", dns=[fake_public_dns()]) as (resolve, sockets, tls):
            tls.side_effect = ssl.SSLCertVerificationError(
                "[SSL: CERTIFICATE_VERIFY_FAILED] unable to get local issuer "
                "certificate (_ssl.c:1006) /etc/ssl/internal-ca.pem"
            )
            with self.assertRaises(TariffFetchError) as caught:
                fetch_tariff_document("https://werke.example.ch/tarife.json")

        resolve.assert_called_once()
        sockets[0].sendall.assert_not_called()
        self.assertEqual(caught.exception.code, "download_failed")
        self.assertNotIn("_ssl.c", str(caught.exception))
        self.assertNotIn("internal-ca.pem", str(caught.exception))
        self.assertEqual(caught.exception.log_code, "download_failed")

    def test_timeout_has_a_distinct_log_code(self):
        failure = TariffFetchError("Download failed.", code="download_failed")
        failure.__cause__ = urllib.error.URLError(TimeoutError("private address"))
        self.assertEqual(failure.log_code, "timeout")
        self.assertEqual(failure.code, "download_failed")

    def test_only_http_and_https_are_fetched(self):
        with self.assertRaises(TariffFetchError) as caught:
            fetch_tariff_document("file:///etc/passwd")

        self.assertIn("Only http and https", str(caught.exception))

    def test_each_hop_uses_its_checked_address_and_original_http_and_tls_host(self):
        with mock_http(
            b"HTTP/1.1 302 Found\r\nLocation: https://cdn.example:9443/data?year=2027\r\n\r\n",
            b'HTTP/1.1 200 OK\r\n\r\n{"year": 2027}',
            dns=[dns_answer("93.184.216.34", port=8080), dns_answer("2606:4700:4700::1111", port=9443)],
            proxies={"http": "http://proxy.example", "https": "http://proxy.example",
                     "no": "operator.example,cdn.example"},
        ) as (resolve, sockets, tls):
            payload, _ = fetch_tariff_document("http://operator.example:8080/tariffs.json")
        self.assertEqual(payload, {"year": 2027})
        self.assertEqual(resolve.call_args_list, [
            mock.call("operator.example", 8080, type=socket.SOCK_STREAM),
            mock.call("cdn.example", 9443, type=socket.SOCK_STREAM),
        ])
        first, second = sockets
        first.connect.assert_called_once_with(("93.184.216.34", 8080))
        second.connect.assert_called_once_with(("2606:4700:4700::1111", 9443, 0, 0))
        for sock in sockets:
            sock.settimeout.assert_called_with(20)
        self.assertIn(b"\r\nHost: operator.example:8080\r\n", sent_bytes(first))
        self.assertIn(b"\r\nHost: cdn.example:9443\r\n", sent_bytes(second))
        self.assertTrue(sent_bytes(second).startswith(b"GET /data?year=2027 "))
        tls.assert_called_once_with(mock.ANY, second, server_hostname="cdn.example")
        context = tls.call_args.args[0]
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)

    def test_a_redirect_into_private_space_is_refused_too(self):
        """Even a relative redirect needs a fresh, entirely public answer."""
        with mock_http(
            b"HTTP/1.1 302 Found\r\nLocation: /data\r\n\r\n",
            dns=[fake_public_dns(), dns_answer("93.184.216.34", "10.0.0.5")],
        ) as (resolve, sockets, _):
            with self.assertRaises(TariffFetchError) as caught:
                fetch_tariff_document("https://operator.example/tariffs.json")
        self.assertEqual(resolve.call_count, 2)
        sockets[0].connect.assert_called_once_with(("93.184.216.34", 443))
        self.assertEqual(caught.exception.code, "public_url")
        self.assertNotIn("10.0.0.5", str(caught.exception))

    def test_proxy_exceptions_do_not_carry_over_to_the_redirect_target(self):
        for proxy in ("http", "all"):
            with self.subTest(proxy=proxy), mock_http(
                b"HTTP/1.1 302 Found\r\nLocation: http://cdn.example/data\r\n\r\n",
                dns=[fake_public_dns(), dns_answer("93.184.216.34", port=80)],
                proxies={proxy: "http://user:secret@proxy.example", "no": "operator.example"},
            ) as (_, sockets, _):
                with self.assertRaises(TariffFetchError) as caught:
                    fetch_tariff_document("https://operator.example/tariffs.json")
                sockets[0].connect.assert_called_once_with(("93.184.216.34", 443))
                self.assertEqual(caught.exception.code, "download_failed")
                self.assertEqual(caught.exception.log_code, "proxy_required")
                self.assertNotIn("proxy", str(caught.exception).lower())
                self.assertIn("NO_PROXY", str(caught.exception.__cause__))
                self.assertNotIn("secret", str(caught.exception.__cause__))

    def test_an_oversized_document_is_refused_even_without_a_content_length(self):
        oversized = b"x" * (6 * 1024 * 1024)
        with self.assertRaises(TariffFetchError) as caught:
            _fetch_with_body(oversized)

        self.assertIn("larger than", str(caught.exception))

    def test_the_operators_own_error_text_is_not_echoed_back(self):
        """The status code is what the user needs; the reason phrase comes from
        a server we were merely pointed at."""
        with mock.patch("tariffs.importers.remote.socket.getaddrinfo", fake_public_dns), \
             mock.patch("tariffs.importers.remote.build_pinned_opener") as opener:
            opener.return_value.open.side_effect = urllib.error.HTTPError(
                "https://werke.example.ch/tarife.json", 403, "Forbidden by WAF rule 42",
                {}, None,
            )
            with self.assertRaises(TariffFetchError) as caught:
                fetch_tariff_document("https://werke.example.ch/tarife.json")

        self.assertIn("403", str(caught.exception))
        self.assertNotIn("WAF rule 42", str(caught.exception))

    def test_a_web_page_instead_of_json_gives_an_actionable_message(self):
        with self.assertRaises(TariffFetchError) as caught:
            _fetch_with_body(b"<!doctype html><html>")

        self.assertIn("not valid JSON", str(caught.exception))

    def test_the_digest_covers_the_bytes_that_were_downloaded(self):
        body = json.dumps(document(entry())).encode()
        payload, digest = _fetch_with_body(body)

        from hashlib import sha256
        self.assertEqual(digest, sha256(body).hexdigest())
        self.assertEqual(payload["dsoName"], "Test Werke")


class ImportEndpointTests(TestCase):
    URL = "https://werke.example.ch/tarife.json"

    def setUp(self):
        self.owner = make_user("vse_api_owner", UserRole.USER)
        self.zev = create_managed_zev(name="API ZEV", owner=self.owner, zev_type="zev")
        self.client = APIClient()
        authenticate(self.client, self.owner)
        self.document = document(entry())
        self.digest = "a" * 64

    def _patched(self):
        return mock.patch(
            "tariffs.views_import.fetch_tariff_document",
            return_value=(self.document, self.digest),
        )

    def _preview(self, **overrides):
        payload = {"zev": str(self.zev.id), "url": self.URL}
        payload.update(overrides)
        with self._patched():
            return self.client.post(PREVIEW_URL, payload, format="json")

    def _apply(self, keys, modes=None, **overrides):
        modes = modes or {}
        payload = {
            "zev": str(self.zev.id), "url": self.URL,
            "selections": [
                {"key": key, **({"billing_mode": modes[key]} if key in modes else {})}
                for key in keys
            ],
            "document_digest": self.digest,
        }
        payload.update(overrides)
        with self._patched():
            return self.client.post(APPLY_URL, payload, format="json")

    def test_preview_requires_authentication(self):
        self.assertEqual(APIClient().post(PREVIEW_URL, {}, format="json").status_code, 401)

    def test_participants_cannot_import_tariffs(self):
        client = APIClient()
        authenticate(client, make_user("vse_api_participant", UserRole.USER))

        response = client.post(PREVIEW_URL, {"zev": str(self.zev.id)}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_an_owner_cannot_import_into_somebody_elses_zev(self):
        """The role check alone would let any ZEV owner write tariffs into any
        other ZEV."""
        other = make_user("vse_api_other_owner", UserRole.USER)
        other_zev = create_managed_zev(name="Other ZEV", owner=other, zev_type="zev")

        response = self.client.post(PREVIEW_URL, {"zev": str(other_zev.id)}, format="json")

        self.assertEqual(response.status_code, 403)

    def test_preview_reports_the_candidates_without_writing_anything(self):
        response = self._preview()

        self.assertEqual(response.status_code, 200)
        validate_json_response(response)
        body = response.json()
        self.assertEqual(body["dso_name"], "Test Werke")
        self.assertEqual(body["document_digest"], self.digest)
        self.assertEqual(body["elcom_references"], [])
        self.assertEqual(body["candidates"][0]["status"], CandidateStatus.NEW)
        self.assertEqual(Tariff.objects.count(), 0)

    def test_elcom_benchmark_is_offline_and_preview_only(self):
        self.document = real_document()
        # Simulate the missing surcharge with the municipal charge left unticked.
        self.document["tariffs"][1]["prices"]["energy"][0]["price"] = 0.11150
        self.zev.grid_operator_elcom_id = 625
        self.zev.postal_code = "3110"
        self.zev.save()
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("unexpected network call")):
            response = self._preview()
        validate_json_response(response)
        body = response.json()
        self.assertEqual(body["elcom_references"], [{
            "year": 2027, "category": "H4", "annual_kwh": 4500,
            "reference_rp_per_kwh": "28.617", "aidfee_rp_per_kwh": "2.300", "charge_rp_per_kwh": "1.500",
        }])
        self.assertFalse(Tariff.objects.exists())
        recommended = [row for row in body["candidates"] if row["recommended"]]
        self.assertCountEqual([row["category"] for row in recommended], ["energy", "grid_fees", "grid_fees"])
        self.assertTrue(all(row["unrestricted_rate"] for row in recommended if row["billing_mode"] == "energy"))
        keys = [row["key"] for row in recommended]
        with mock.patch("tariffs.views_import.standard_references", side_effect=AssertionError):
            response = self._apply(keys)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(Tariff.objects.count(), 3)
        grid = Tariff.objects.get(category=TariffCategory.GRID_FEES, billing_mode=BillingMode.ENERGY)
        self.assertEqual(grid.periods.get().price_chf_per_kwh, Decimal("0.11150"))

    def test_preview_preserves_source_restrictions_even_when_normalized_to_flat(self):
        for restriction in [{"months": ["Jan"]}, {"weekdays": ["Mo"]}, {"from": "08:00", "to": "18:00"}]:
            with self.subTest(restriction=restriction):
                self.document = document(entry())
                self.document["tariffs"][0]["prices"]["energy"][0].update(restriction)
                row = self._preview().json()["candidates"][0]
                self.assertEqual(row["periods"][0]["period_type"], "flat")
                self.assertFalse(row["unrestricted_rate"])

    def test_missing_vse_number_does_not_change_site_lookup(self):
        self.zev.grid_operator_elcom_id = 625
        self.zev.postal_code = "3110"
        self.zev.save()
        del self.document["dsoNumber"]
        self.assertEqual(len(self._preview().json()["elcom_references"]), 1)

    def test_known_other_provider_url_suppresses_comparison_only(self):
        self.zev.grid_operator_elcom_id = 625
        self.zev.postal_code = "3110"
        self.zev.save()
        other = {"id": 113, "tariff_url": self.URL, "tariff_url_is_direct": True}
        with mock.patch("tariffs.views_import.load_grid_operators", return_value={"operators": [other]}):
            body = self._preview().json()
        self.assertEqual(body["elcom_references"], [])
        self.assertEqual(self._apply([body["candidates"][0]["key"]]).status_code, 201)

    def test_preview_never_substitutes_a_different_tariff_year(self):
        self.zev.grid_operator_elcom_id = 625
        self.zev.postal_code = "3110"
        self.zev.save()
        self.document = document(entry(startDate="2025-01-01", endDate="2025-12-31"))
        self.assertEqual(self._preview().json()["elcom_references"], [])

    def test_preview_offers_a_refreshed_fee_as_a_new_version_with_its_mode_intact(self):
        """What the wizard keys off: a conflicting row is rendered
        unselectable, which disables the billing-mode dropdown too — so a fee
        whose mode was chosen last year has to come back selectable, already
        showing the mode the series uses."""
        self.document = document(entry(prices={
            "base": {"price": 7, "priceUnit": "CHF/M"},
            "energy": [{"from": "00:00", "to": "00:00", "price": 0.1, "priceUnit": "CHF/kWh"}],
        }))
        Tariff.objects.create(
            zev=self.zev, name="Netznutzung Basis (Grundpreis)",
            category=TariffCategory.GRID_FEES, billing_mode=BillingMode.MONTHLY_FEE,
            energy_type=None, fixed_price_chf=Decimal("6.00"), valid_from=date(2025, 1, 1),
        )

        body = self._preview().json()
        fee = next(c for c in body["candidates"] if c["name"] == "Netznutzung Basis (Grundpreis)")

        self.assertEqual(fee["status"], CandidateStatus.NEW_VERSION)
        self.assertEqual(fee["billing_mode"], BillingMode.MONTHLY_FEE)
        self.assertIn(BillingMode.MONTHLY_FEE, fee["billing_mode_options"])

    def test_preview_names_the_series_a_renamed_tariff_would_rejoin(self):
        """The name column shows what the document proposes, so a row that
        would land in a renamed series has to say where it is going."""
        with self._patched():
            self.client.post(APPLY_URL, {
                "zev": str(self.zev.id), "url": self.URL,
                "selections": [{"key": "Netznutzung Basis (Arbeitspreis)@2027-01-01"}],
                "document_digest": self.digest,
            }, format="json")
        tariff = Tariff.objects.get(zev=self.zev)
        tariff.name = "Netznutzung (unser Name)"
        tariff.save()
        self.document = document(entry(startDate="2028-01-01", endDate="2028-12-31"))

        candidate = self._preview().json()["candidates"][0]

        self.assertEqual(candidate["status"], CandidateStatus.NEW_VERSION)
        self.assertEqual(candidate["name"], "Netznutzung Basis (Arbeitspreis)")
        self.assertEqual(candidate["series_name"], "Netznutzung (unser Name)")

    def test_preview_falls_back_to_the_url_stored_on_the_zev(self):
        self.zev.tariff_source_url = self.URL
        self.zev.save()

        with self._patched() as fetch:
            response = self.client.post(PREVIEW_URL, {"zev": str(self.zev.id)}, format="json")

        self.assertEqual(response.status_code, 200)
        fetch.assert_called_once_with(self.URL)

    def test_a_zev_with_no_url_is_told_what_is_missing(self):
        response = self.client.post(PREVIEW_URL, {"zev": str(self.zev.id)}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("No tariff URL is set", response.json()["detail"])

    def test_a_fetch_failure_is_reported_as_a_message_not_a_500(self):
        with mock.patch("tariffs.views_import.fetch_tariff_document",
                        side_effect=TariffFetchError("The operator's server answered 404 Not Found.")):
            response = self.client.post(PREVIEW_URL, {"zev": str(self.zev.id), "url": self.URL},
                                        format="json")

        self.assertEqual(response.status_code, 400)
        self.assertIn("404", response.json()["detail"])

    def test_apply_creates_only_what_was_ticked_and_remembers_the_url(self):
        key = self._preview().json()["candidates"][0]["key"]

        response = self._apply([key])

        self.assertEqual(response.status_code, 201)
        validate_json_response(response)
        self.assertEqual(len(response.json()["created"]), 1)
        self.zev.refresh_from_db()
        self.assertEqual(self.zev.tariff_source_url, self.URL)
        self.assertEqual(Tariff.objects.filter(zev=self.zev).count(), 1)

        repeated = self._apply([key])
        self.assertEqual(repeated.status_code, 200)
        validate_json_response(repeated)
        self.assertEqual(repeated.json()["created"], [])

    def test_apply_requires_at_least_one_selection_in_the_api_and_schema(self):
        response = self._apply([])
        self.assertEqual(response.status_code, 400)
        validate_json_response(response)
        validator = json_request_validator(APPLY_URL)
        body = {"zev": str(self.zev.id), "document_digest": self.digest}
        self.assertFalse(validator.is_valid({**body, "selections": []}))
        validator.validate({**body, "selections": [{"key": "Selected tariff"}]})

    def test_disabled_zev_refuses_apply_before_fetching_or_writing(self):
        from tariffs.views_import import _load

        self.zev.disabled_at = datetime.now(timezone.utc)
        self.zev.save()
        with mock.patch("tariffs.views_import._load", wraps=_load) as load:
            response = self._apply(["Netznutzung Basis (Arbeitspreis)@2027-01-01"])
        self.assertEqual(response.status_code, 400, response.content)
        self.assertIn("disabled", response.json()["detail"])
        load.assert_not_called()
        self.assertFalse(Tariff.objects.filter(zev=self.zev).exists())
        self.zev.refresh_from_db()
        self.assertEqual(self.zev.tariff_source_url, "")

    def test_disabled_zev_keeps_preview_and_admin_apply(self):
        self.zev.disabled_at = datetime.now(timezone.utc)
        self.zev.save()
        preview = self._preview()
        self.assertEqual(preview.status_code, 200, preview.content)
        key = preview.json()["candidates"][0]["key"]
        authenticate(self.client, make_user("vse_disabled_admin", UserRole.ADMIN))
        response = self._apply([key])
        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(Tariff.objects.filter(zev=self.zev).exists())

    def test_apply_is_audited_with_its_source(self):
        key = self._preview().json()["candidates"][0]["key"]

        self._apply([key])

        event = AuditEvent.objects.get(action_type="tariff.import_vse")
        self.assertEqual(event.zev_id, self.zev.id)
        self.assertEqual(event.metadata_json["source_url"], self.URL)
        self.assertEqual(
            event.metadata_json["created"],
            [{"name": "Netznutzung Basis (Arbeitspreis)", "billing_mode": "energy"}],
        )

    def test_a_document_that_changed_since_the_preview_is_refused(self):
        """Apply re-fetches rather than trusting tariff data from the browser,
        so the digest is what ties the confirmation to what was reviewed."""
        key = self._preview().json()["candidates"][0]["key"]

        response = self._apply([key], document_digest="b" * 64)

        self.assertEqual(response.status_code, 409)
        validate_json_response(response)
        self.assertEqual(response.json()["validation_errors"][0]["code"], "import_changed")
        self.assertEqual(Tariff.objects.count(), 0)

    def test_the_preview_tells_the_client_which_billing_modes_it_may_offer(self):
        """The frontend renders exactly this list, so a mode can never appear in
        the picker that the apply step would then refuse."""
        self.document = document(entry(prices={"base": {"price": 7, "priceUnit": "CHF/M"}}))

        candidate = self._preview().json()["candidates"][0]

        self.assertEqual(candidate["billing_mode"], "shared_monthly_fee")
        self.assertEqual(
            candidate["billing_mode_options"],
            ["shared_monthly_fee", "monthly_fee", "per_metering_point_monthly_fee"],
        )

    def test_a_billing_mode_picked_in_the_preview_reaches_the_created_tariff(self):
        self.document = document(entry(prices={"base": {"price": 7, "priceUnit": "CHF/M"}}))
        key = self._preview().json()["candidates"][0]["key"]

        response = self._apply([key], modes={key: "monthly_fee"})

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["created"][0]["billing_mode"], "monthly_fee")
        self.assertEqual(Tariff.objects.get(zev=self.zev).billing_mode, "monthly_fee")

    def test_the_url_is_not_stored_when_the_user_declines(self):
        key = self._preview().json()["candidates"][0]["key"]

        self._apply([key], remember_url=False)

        self.zev.refresh_from_db()
        self.assertEqual(self.zev.tariff_source_url, "")
