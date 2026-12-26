"""Test tariff overview access and parameters through the endpoint.

Check amounts and footnote flags in the template context to avoid relying
on PDF text layout. Full renders cover the empty state and PDF/A output.
"""

import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock

from pypdf import PdfReader

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from tariffs.models import BillingMode, EnergyType, PeriodType, SplitKey, Tariff, TariffCategory, TariffPeriod
from testing.helpers import authenticate as auth, make_user
from zev.models import VatMode

from .band_labels import band_description, translations_for
from .contract_pdf import _build_local_tariff_display
from .contract_translations import CONTRACT_TRANSLATIONS
from .test_helpers import make_participant, make_zev
from .test_pdfa import assert_is_pdfa
from .tariff_overview import _build_template_context, generate_tariff_overview_pdf
from .tariff_overview_translations import TARIFF_OVERVIEW_TRANSLATIONS

TARIFF_OVERVIEW_URL = "/api/v1/invoices/invoices/tariff-overview/"


def _flat_period(tariff, price="0.20000"):
    return TariffPeriod.objects.create(tariff=tariff, price_chf_per_kwh=Decimal(price))


def _pdf_text(pdf_bytes: bytes) -> str:
    """All pages' extracted text, joined."""
    return "\n".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(pdf_bytes)).pages)


def _squash(text: str) -> str:
    """Collapse whitespace: WeasyPrint line-wraps, the translation string does not."""
    return " ".join(text.split())


class TariffOverviewTestCase(TestCase):
    """A ZEV plus a second, unrelated one, for cross-tenant checks."""

    def setUp(self):
        self.client = APIClient()
        self.admin = make_user("tov_admin", UserRole.ADMIN)

        self.owner = make_user("tov_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Overview ZEV")
        self.puser = make_user("tov_participant", UserRole.USER)
        self.participant = make_participant(self.zev, user=self.puser, first="Pia", last="Muster")

        self.other_owner = make_user("tov_other_owner", UserRole.USER)
        self.other_zev = make_zev(self.other_owner, "Other Overview ZEV")

    def _get(self, user, **params):
        auth(self.client, user)
        return self.client.get(TARIFF_OVERVIEW_URL, params)

    def _energy_tariff(self, *, name, category=TariffCategory.ENERGY,
                        energy_type=EnergyType.LOCAL, zev=None, **kwargs):
        return Tariff.objects.create(
            zev=zev or self.zev,
            name=name,
            category=category,
            billing_mode=BillingMode.ENERGY,
            energy_type=energy_type,
            valid_from=kwargs.pop("valid_from", date(2026, 1, 1)),
            **kwargs,
        )


class TariffOverviewAccessTests(TariffOverviewTestCase):
    def test_owner_downloads_own_zev(self):
        self._energy_tariff(name="Solarstrom")
        _flat_period(Tariff.objects.get(name="Solarstrom"))

        resp = self._get(self.owner, zev_id=str(self.zev.pk))

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertTrue(resp["Content-Disposition"].startswith("attachment"))

    def test_admin_downloads_any_zev(self):
        resp = self._get(self.admin, zev_id=str(self.zev.pk))
        self.assertEqual(resp.status_code, 200)

    def test_owner_cannot_read_another_owners_zev(self):
        resp = self._get(self.owner, zev_id=str(self.other_zev.pk))
        self.assertEqual(resp.status_code, 403)

    def test_participant_is_refused(self):
        resp = self._get(self.puser, zev_id=str(self.zev.pk))
        self.assertEqual(resp.status_code, 403)

    def test_anonymous_is_rejected(self):
        resp = self.client.get(TARIFF_OVERVIEW_URL, {"zev_id": str(self.zev.pk)})
        self.assertEqual(resp.status_code, 401)

    def test_zev_id_is_required(self):
        resp = self._get(self.owner)
        self.assertEqual(resp.status_code, 400)

    def test_malformed_zev_id_is_404(self):
        resp = self._get(self.owner, zev_id="not-a-uuid")
        self.assertEqual(resp.status_code, 404)


class TariffOverviewParameterTests(TariffOverviewTestCase):
    def test_as_of_defaults_to_today(self):
        resp = self._get(self.owner, zev_id=str(self.zev.pk))
        self.assertEqual(resp.status_code, 200)
        self.assertIn(f"tariff-overview-{date.today().isoformat()}.pdf", resp["Content-Disposition"])

    def test_as_of_selects_the_version_in_force(self):
        old = self._energy_tariff(name="Series", valid_from=date(2025, 1, 1), valid_to=date(2025, 12, 31))
        _flat_period(old, "0.10000")
        new = Tariff.objects.create(
            zev=self.zev, name="Series", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        _flat_period(new, "0.20000")

        ctx_2025 = _build_template_context(self.zev, date(2025, 6, 1), "valid")
        ctx_2026 = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        amount_2025 = ctx_2025["groups"][0]["tariffs"][0]["price_rows"][0]["amount"]
        amount_2026 = ctx_2026["groups"][0]["tariffs"][0]["price_rows"][0]["amount"]
        self.assertEqual(amount_2025, "10.00")
        self.assertEqual(amount_2026, "20.00")

    def test_unparseable_as_of_is_400(self):
        resp = self._get(self.owner, zev_id=str(self.zev.pk), as_of="not-a-date")
        self.assertEqual(resp.status_code, 400)
        self.assertIn("YYYY-MM-DD", resp.json()["error"])

    def test_scope_all_includes_superseded_versions(self):
        old = self._energy_tariff(name="Series", valid_from=date(2025, 1, 1), valid_to=date(2025, 12, 31))
        _flat_period(old)
        new = Tariff.objects.create(
            zev=self.zev, name="Series", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        _flat_period(new)

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "all")
        self.assertEqual(len(ctx["groups"][0]["tariffs"]), 2)
        current_flags = {row["is_current"] for row in ctx["groups"][0]["tariffs"]}
        self.assertEqual(current_flags, {True, False})

    def test_unknown_scope_is_400(self):
        resp = self._get(self.owner, zev_id=str(self.zev.pk), scope="everything")
        self.assertEqual(resp.status_code, 400)


class TariffOverviewContentTests(TariffOverviewTestCase):
    def test_categories_appear_in_invoice_order(self):
        self._energy_tariff(name="Energy T", category=TariffCategory.ENERGY)
        _flat_period(Tariff.objects.get(name="Energy T"))
        self._energy_tariff(name="Levy T", category=TariffCategory.LEVIES, energy_type=EnergyType.GRID)
        _flat_period(Tariff.objects.get(name="Levy T"))
        self._energy_tariff(name="Metering T", category=TariffCategory.METERING, energy_type=EnergyType.GRID)
        _flat_period(Tariff.objects.get(name="Metering T"))

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        self.assertEqual(
            [g["key"] for g in ctx["groups"]],
            [TariffCategory.ENERGY, TariffCategory.LEVIES, TariffCategory.METERING],
        )

    def test_empty_category_is_omitted(self):
        self._energy_tariff(name="Only energy")
        _flat_period(Tariff.objects.get(name="Only energy"))

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        self.assertEqual([g["key"] for g in ctx["groups"]], [TariffCategory.ENERGY])

    def test_every_band_of_a_multi_band_tariff_is_listed(self):
        from datetime import time

        tariff = self._energy_tariff(name="Multi-band", energy_type=EnergyType.GRID)
        TariffPeriod.objects.create(
            tariff=tariff, period_type="high", price_chf_per_kwh=Decimal("0.30000"),
            time_from=time(6, 0), time_to=time(22, 0),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type="low", price_chf_per_kwh=Decimal("0.10000"),
            time_from=time(22, 0), time_to=time(23, 59, 59),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        price_rows = ctx["groups"][0]["tariffs"][0]["price_rows"]

        self.assertEqual(len(price_rows), 2)
        amounts = {row["amount"] for row in price_rows}
        self.assertEqual(amounts, {"30.00", "10.00"})

    def test_band_labels_match_the_contract(self):
        from datetime import time

        tariff = self._energy_tariff(name="Local bands", energy_type=EnergyType.LOCAL)
        TariffPeriod.objects.create(
            tariff=tariff, period_type="high", price_chf_per_kwh=Decimal("0.25000"),
            time_from=time(7, 0), time_to=time(20, 0),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type="low", price_chf_per_kwh=Decimal("0.15000"),
            time_from=time(20, 0), time_to=time(23, 59, 59),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        overview_labels = {row["label"] for row in ctx["groups"][0]["tariffs"][0]["price_rows"]}

        contract_rows = _build_local_tariff_display(
            self.zev, CONTRACT_TRANSLATIONS["de"], "dd.MM.yyyy", date(2026, 6, 1)
        )
        contract_labels = {row["rate_description"] for row in contract_rows}

        self.assertEqual(overview_labels, contract_labels)

        self.zev.invoice_language = "fr"
        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        prices = ctx["groups"][0]["tariffs"][0]["price_rows"]
        self.assertEqual(
            {(row["label"], row["amount"], row["unit"]) for row in prices},
            {("Heures pleines (HP)", "25.00", "ct./kWh"), ("Heures creuses (HC)", "15.00", "ct./kWh")},
        )

    def test_seasonal_band_carries_its_season(self):
        tariff = self._energy_tariff(name="Seasonal", energy_type=EnergyType.GRID)
        period = TariffPeriod.objects.create(
            tariff=tariff, period_type="high", price_chf_per_kwh=Decimal("0.28000"),
            months="10,11,12,1,2,3",
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        label = ctx["groups"][0]["tariffs"][0]["price_rows"][0]["label"]

        self.assertEqual(label, band_description(period, translations_for("de")))
        self.assertIn("Okt", label)

    def test_prices_are_printed_in_rappen(self):
        self._energy_tariff(name="Rappen T")
        _flat_period(Tariff.objects.get(name="Rappen T"), "0.22500")

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        row = ctx["groups"][0]["tariffs"][0]["price_rows"][0]

        self.assertEqual(row["amount"], "22.50")
        self.assertEqual(row["unit"], "Rp./kWh")

    def test_single_band_tariff_folds_onto_one_row(self):
        """One price needs no second line, and most tariffs have one price."""
        self._energy_tariff(name="Single")
        _flat_period(Tariff.objects.get(name="Single"), "0.22500")

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        tariff = ctx["groups"][0]["tariffs"][0]

        self.assertIsNotNone(tariff["inline_price"])
        self.assertEqual(tariff["inline_price"]["amount"], "22.50")
        # "Einheitstarif" under a tariff with no other band says nothing.
        self.assertEqual(tariff["inline_price"]["label"], "")

    def test_multi_band_tariff_keeps_its_band_rows(self):
        tariff = self._energy_tariff(name="HT/NT")
        TariffPeriod.objects.create(
            tariff=tariff, period_type="high", price_chf_per_kwh=Decimal("0.28000"),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type="low", price_chf_per_kwh=Decimal("0.18000"),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        row = ctx["groups"][0]["tariffs"][0]

        self.assertIsNone(row["inline_price"])
        self.assertEqual(len(row["price_rows"]), 2)

    def test_inline_form_keeps_a_label_that_carries_information(self):
        """Only the flat band's name is dropped — a fee names its split key and
        a percentage row carries its formula, and both must survive folding.
        """
        Tariff.objects.create(
            zev=self.zev, name="Shared", category=TariffCategory.METERING,
            billing_mode=BillingMode.SHARED_MONTHLY_FEE, split_key=SplitKey.WEIGHT,
            fixed_price_chf=Decimal("12.00"), valid_from=date(2026, 1, 1),
        )
        grid = self._energy_tariff(name="Grid", energy_type=EnergyType.GRID)
        _flat_period(grid, "0.29500")
        pct = Tariff.objects.create(
            zev=self.zev, name="Pct", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=pct, period_type=PeriodType.FLAT, percentage=Decimal("65.00"),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        by_name = {
            t["name"]: t for group in ctx["groups"] for t in group["tariffs"]
        }

        self.assertEqual(
            by_name["Shared"]["inline_price"]["label"],
            TARIFF_OVERVIEW_TRANSLATIONS["de"]["fee_shared_weight"],
        )
        self.assertIn("65.00", by_name["Pct"]["inline_price"]["label"])

    def test_context_carries_exactly_one_date(self):
        """The as-of date. The generation date, the "valid as of" restatement
        and the footer copy all said the same thing three more times.
        """
        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        self.assertIn("as_of_display", ctx)
        for dropped in ("generated_on_display", "valid_at_display", "tariff_count"):
            self.assertNotIn(dropped, ctx)

    def test_shared_fee_names_its_split(self):
        Tariff.objects.create(
            zev=self.zev, name="Shared fee", category=TariffCategory.METERING,
            billing_mode=BillingMode.SHARED_MONTHLY_FEE, split_key=SplitKey.WEIGHT,
            fixed_price_chf=Decimal("500.00"), valid_from=date(2026, 1, 1),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        row = ctx["groups"][0]["tariffs"][0]["price_rows"][0]

        tr = TARIFF_OVERVIEW_TRANSLATIONS["de"]
        self.assertEqual(row["label"], tr["fee_shared_weight"])
        self.assertEqual(row["amount"], "500.00")
        self.assertEqual(row["unit"], "CHF/Mt.")

    def _grid_sheet(self):
        """A grid tariff as an operator actually files one: the Arbeitspreis in
        ENERGY, network usage in GRID_FEES, levies in LEVIES. Only the first is
        category ENERGY, which is what makes this the case that catches a base
        selected by category. Sums to 0.28890 CHF/kWh.
        """
        for name, category, price in (
            ("Arbeitspreis", TariffCategory.ENERGY, "0.13600"),
            ("Netznutzung", TariffCategory.GRID_FEES, "0.10400"),
            ("KEV", TariffCategory.LEVIES, "0.02380"),
            ("SDL", TariffCategory.LEVIES, "0.00290"),
            ("Gemeinwesen", TariffCategory.LEVIES, "0.01620"),
            ("WiRes", TariffCategory.LEVIES, "0.00440"),
            ("SGF", TariffCategory.LEVIES, "0.00110"),
            ("Solidarisierte Kosten", TariffCategory.LEVIES, "0.00050"),
        ):
            _flat_period(
                self._energy_tariff(name=name, category=category, energy_type=EnergyType.GRID),
                price,
            )

    def _local_pct(self, percentage="65.00"):
        tariff = Tariff.objects.create(
            zev=self.zev, name="Local pct", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.FLAT, percentage=Decimal(percentage),
        )
        return tariff

    def _pct_row(self, as_of=date(2026, 6, 1)):
        ctx = _build_template_context(self.zev, as_of, "valid")
        return next(
            row for group in ctx["groups"] for tariff in group["tariffs"]
            for row in tariff["price_rows"] if tariff["name"] == "Local pct"
        )

    def test_percentage_row_matches_the_contract_figure(self):
        grid = self._energy_tariff(name="Grid", energy_type=EnergyType.GRID)
        _flat_period(grid, "0.29500")
        self._local_pct("18.00")

        overview_row = self._pct_row()

        contract_rows = _build_local_tariff_display(
            self.zev, CONTRACT_TRANSLATIONS["de"], "dd.MM.yyyy", date(2026, 6, 1)
        )
        contract_row = next(r for r in contract_rows if r["name"] == "Local pct")

        self.assertEqual(overview_row["amount"], contract_row["rate_rp"])
        self.assertIsNone(overview_row["footnote"])

    def test_all_versions_labels_expired_percentage_price_as_illustrative(self):
        local = self._local_pct("50.00")
        local.valid_to = date(2026, 5, 31)
        local.save()
        grid = self._energy_tariff(name="Grid", energy_type=EnergyType.GRID, valid_from=date(2026, 6, 1))
        _flat_period(grid, "0.20000")

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "all")
        row = next(t for group in ctx["groups"] for t in group["tariffs"] if t["name"] == local.name)
        self.assertFalse(row["is_current"])
        self.assertEqual(row["inline_price"]["amount"], "10.00")
        pdf = generate_tariff_overview_pdf(self.zev, date(2026, 6, 1), "all")
        self.assertIn("31.05.2026 · Beispielpreis mit Netztarifen vom 01.06.2026", _squash(_pdf_text(pdf)))

        before_grid = _build_template_context(self.zev, date(2025, 12, 31), "all")
        future_row = next(t for group in before_grid["groups"] for t in group["tariffs"] if t["name"] == local.name)
        self.assertEqual(future_row["grid_base_note"], "Stichtag für Netztarife 31.12.2025")

    def test_percentage_base_spans_every_grid_category(self):
        """The base is the whole grid price, not just its ENERGY component.

        Selecting by category kept only the 13.60 Arbeitspreis and printed
        8.84 instead of 18.78 — less than half the rate actually billed.
        """
        self._grid_sheet()
        self._local_pct("65.00")

        row = self._pct_row()

        self.assertEqual(row["amount"], "18.78")
        self.assertIn("28.89", row["label"])

    def test_percentage_row_matches_the_contract_across_grid_categories(self):
        """The parity the spec asks for, on a grid sheet that spans categories.

        The single-tariff case above agrees whichever way the base is selected,
        so it cannot see a divergence between the two documents.
        """
        self._grid_sheet()
        self._local_pct("65.00")

        contract_rows = _build_local_tariff_display(
            self.zev, CONTRACT_TRANSLATIONS["de"], "dd.MM.yyyy", date(2026, 6, 1)
        )
        contract_row = next(r for r in contract_rows if r["name"] == "Local pct")

        self.assertEqual(self._pct_row()["amount"], contract_row["rate_rp"])

    def test_multiband_grid_base_adds_the_footnote(self):
        from datetime import time

        grid = self._energy_tariff(name="Grid multi", energy_type=EnergyType.GRID)
        TariffPeriod.objects.create(
            tariff=grid, period_type="high", price_chf_per_kwh=Decimal("0.30000"),
            time_from=time(6, 0), time_to=time(22, 0),
        )
        TariffPeriod.objects.create(
            tariff=grid, period_type="low", price_chf_per_kwh=Decimal("0.10000"),
            time_from=time(22, 0), time_to=time(23, 59, 59),
        )
        multi_pct = Tariff.objects.create(
            zev=self.zev, name="Local pct", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=multi_pct, period_type=PeriodType.FLAT, percentage=Decimal("18.00"),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        overview_row = next(
            row for group in ctx["groups"] for tariff in group["tariffs"]
            for row in tariff["price_rows"] if tariff["name"] == "Local pct"
        )

        self.assertEqual(overview_row["footnote"], "multiband_base")
        self.assertEqual(len(ctx["footnotes"]), 1)
        self.assertEqual(ctx["footnotes"][0][1], TARIFF_OVERVIEW_TRANSLATIONS["de"]["footnote_multiband_base"])

    def test_a_two_band_percentage_tariff_prints_one_row_per_band(self):
        """SPEC-2026-percentage-tariff-bands §5.4: one row per band, not the
        averaged formula a single number would otherwise force."""
        from datetime import time

        grid = self._energy_tariff(name="Grid", energy_type=EnergyType.GRID)
        _flat_period(grid, "0.20000")
        pct = Tariff.objects.create(
            zev=self.zev, name="Local pct bands", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=pct, period_type=PeriodType.HIGH, percentage=Decimal("90.00"),
            time_from=time(10, 0), time_to=time(16, 0),
        )
        TariffPeriod.objects.create(
            tariff=pct, period_type=PeriodType.LOW, percentage=Decimal("60.00"),
            time_from=time(16, 0), time_to=time(10, 0),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        row = next(t for group in ctx["groups"] for t in group["tariffs"] if t["name"] == "Local pct bands")

        self.assertEqual(len(row["price_rows"]), 2)
        self.assertIsNone(row["inline_price"])
        amounts = {r["amount"] for r in row["price_rows"]}
        # 90% of 20 Rp. = 18.00; 60% of 20 Rp. = 12.00
        self.assertEqual(amounts, {"18.00", "12.00"})

    def test_a_single_flat_band_percentage_row_matches_the_pre_band_row(self):
        """A percentage tariff with exactly one flat band still prints the
        pre-band single row, with no band-label prefix."""
        grid = self._energy_tariff(name="Grid", energy_type=EnergyType.GRID)
        _flat_period(grid, "0.20000")
        self._local_pct("65.00")

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        row = next(t for group in ctx["groups"] for t in group["tariffs"] if t["name"] == "Local pct")

        self.assertEqual(len(row["price_rows"]), 1)
        self.assertEqual(row["price_rows"][0]["label"], "65.00\u00a0% × 20.00 Rp./kWh")


class TariffOverviewDynamicTariffTests(TariffOverviewTestCase):
    """A dynamic tariff has no bands at all — its price lives in a fetched
    series — so it needs its own path through every place this document
    would otherwise print "nothing" or silently sum it as zero."""

    def _dynamic_grid_tariff(self, *, name="Grid (dynamic)"):
        from tariffs.dynamic.models import DynamicTariffSource

        source = DynamicTariffSource.objects.create(
            label=name, url=f"https://api.example.ch/{name}", api_version="v1_0_5",
            tariff_type="grid", tariff_name="",
        )
        return self._energy_tariff(name=name, energy_type=EnergyType.GRID, dynamic_source=source), source

    def _store(self, source, price="0.20000"):
        from tariffs.dynamic.models import DynamicPricePoint

        DynamicPricePoint.objects.create(
            source=source,
            valid_from=datetime(2026, 6, 1, 10, tzinfo=timezone.utc),
            valid_to=datetime(2026, 6, 1, 10, 15, tzinfo=timezone.utc),
            price_chf_per_kwh=Decimal(price),
        )

    def _local_pct(self, percentage="65.00"):
        tariff = Tariff.objects.create(
            zev=self.zev, name="Local pct", category=TariffCategory.ENERGY,
            billing_mode=BillingMode.PERCENTAGE_OF_ENERGY, energy_type=EnergyType.LOCAL,
            valid_from=date(2026, 1, 1),
        )
        TariffPeriod.objects.create(
            tariff=tariff, period_type=PeriodType.FLAT, percentage=Decimal(percentage),
        )
        return tariff

    def _pct_row(self, as_of=date(2026, 6, 1)):
        ctx = _build_template_context(self.zev, as_of, "valid")
        return next(
            row for group in ctx["groups"] for tariff in group["tariffs"]
            for row in tariff["price_rows"] if tariff["name"] == "Local pct"
        )

    def test_a_future_date_explains_dynamic_pricing_instead_of_quoting_a_price(self):
        _tariff, source = self._dynamic_grid_tariff()
        self._store(source)
        self._local_pct()
        ahead = date.today() + timedelta(days=30)

        ctx = _build_template_context(self.zev, ahead, "valid")

        rows = {t["name"]: t["price_rows"][0] for group in ctx["groups"] for t in group["tariffs"]}
        for name in ("Grid (dynamic)", "Local pct"):
            self.assertEqual(rows[name]["amount"], "—", name)
            self.assertEqual(rows[name]["footnote"], "dynamic_future", name)
        self.assertEqual(
            [text for _index, text in ctx["footnotes"]],
            [TARIFF_OVERVIEW_TRANSLATIONS["de"]["footnote_dynamic_future"]],
        )

    def test_an_unfetched_dynamic_tariff_is_shown_as_unavailable(self):
        self._dynamic_grid_tariff()

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        tariff = next(
            t for group in ctx["groups"] for t in group["tariffs"]
            if t["name"] == "Grid (dynamic)"
        )
        self.assertEqual(tariff["price_rows"][0]["amount"], "—")
        self.assertEqual(tariff["price_rows"][0]["footnote"], "dynamic_unavailable")

    def test_a_fetched_dynamic_tariff_shows_its_average_with_a_footnote(self):
        tariff, source = self._dynamic_grid_tariff()
        self._store(source, "0.20000")

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        row = next(
            row for group in ctx["groups"] for t in group["tariffs"]
            for row in t["price_rows"] if t["name"] == "Grid (dynamic)"
        )
        self.assertEqual(row["amount"], "20.00")
        self.assertEqual(row["footnote"], "dynamic_partial")
        self.assertIn(
            TARIFF_OVERVIEW_TRANSLATIONS["de"]["footnote_dynamic_partial"],
            [text for _index, text in ctx["footnotes"]],
        )

    def test_a_floored_feed_in_tariff_states_its_minimum_beside_the_figure(self):
        # The floor is what this tariff actually pays when the series dips
        # below it, and it is knowable even when the series is not — a reader
        # of the printed document should not have to infer it from a
        # suspiciously flat average.
        from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource

        source = DynamicTariffSource.objects.create(
            label="BFE reference market price — PV",
            url="https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv",
            api_version="bfe_rmp", request_mode="exact_url", supports_range=False,
            tariff_type="feed_in", tariff_name="pv",
        )
        DynamicPricePoint.objects.create(
            source=source,
            valid_from=datetime(2026, 5, 1, tzinfo=timezone.utc),
            valid_to=datetime(2026, 7, 1, tzinfo=timezone.utc),
            price_chf_per_kwh=Decimal("0.03896"),
        )
        self._energy_tariff(
            name="Feed-in (BFE)", energy_type=EnergyType.FEED_IN, dynamic_source=source,
            minimum_price_chf_per_kwh=Decimal("0.08000"),
        )

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        row = next(
            row for group in ctx["groups"] for t in group["tariffs"]
            for row in t["price_rows"] if t["name"] == "Feed-in (BFE)"
        )
        # Billed at the floor, not at the 3.90 Rp. the series published.
        self.assertEqual(row["amount"], "8.00")
        self.assertIn("mindestens 8.00 Rp./kWh", row["label"])

    def _premium_feed_in_tariff(self, *, reference_price="0.04210", market_from=None):
        """A premium feed-in tariff on the 2027-Q1 BFE series, market prices from ``market_from``."""
        from tariffs.dynamic.adapters import DynamicApiVersion
        from tariffs.dynamic.bfe_rmp import QUARTERLY_URL
        from tariffs.dynamic.models import DynamicTariffSource
        from tariffs.dynamic.storage import store_points
        from tariffs.dynamic.vse_v1 import PricePoint
        from tariffs.models import FeedInPricingMode
        from testing.feed_in import seed_market_display

        market = DynamicTariffSource(
            label="Synthetic BFE day-ahead prices", url="https://example.invalid/bfe-market-prices",
            api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type="feed_in", enabled=True,
        )
        # Only the BFE importer (Phase C) may create this source; tests bypass the gate.
        DynamicTariffSource.objects.bulk_create([market])
        reference = DynamicTariffSource.objects.create(
            label="BFE reference market price — PV", url=QUARTERLY_URL,
            api_version=DynamicApiVersion.BFE_RMP, tariff_type="feed_in", tariff_name="pv",
        )
        q1 = (datetime(2026, 12, 31, 23, tzinfo=timezone.utc), datetime(2027, 3, 31, 22, tzinfo=timezone.utc))
        seed_market_display(market, ((market_from or q1[0], q1[1]), "-0.01000"))
        if reference_price is not None:
            store_points(reference, [PricePoint(*q1, Decimal(reference_price))])
        self._energy_tariff(
            name="Feed-in (premium)", energy_type=EnergyType.FEED_IN, valid_from=date(2027, 1, 1),
            feed_in_settlement_confirmed=True,
            dynamic_source=market, feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM,
            rmp_source=reference, minimum_price_chf_per_kwh=Decimal("0.06000"),
        )

    def _premium_feed_in_row(self, lang="de"):
        """The premium tariff's row, read mid-May while 2027-Q2 is pending."""
        self.zev.invoice_language = lang
        self.zev.save()
        with mock.patch("django.utils.timezone.localdate", return_value=date(2027, 5, 15)):
            ctx = _build_template_context(self.zev, date(2027, 5, 15), "valid")
        row = next(
            row for group in ctx["groups"] for t in group["tariffs"]
            for row in t["price_rows"] if t["name"] == "Feed-in (premium)"
        )
        return row, ctx

    def test_a_premium_feed_in_tariff_states_its_formula_not_a_floor(self):
        self._premium_feed_in_tariff()

        row, ctx = self._premium_feed_in_row()

        # The negative market price plus the 1.79 Rp. Q1 premium, not the 6.00 floor.
        self.assertEqual(row["amount"], "0.79")
        self.assertIn("(Q1 2027: 01.01.2027 – 31.03.2027)", row["label"])
        self.assertIn("Marktpreis + max(0, 6.00 Rp./kWh − Referenzmarktpreis des Quartals)", row["label"])
        self.assertNotIn("mindestens", row["label"])
        self.assertEqual(row["footnote"], "premium_average")
        self.assertIn(
            TARIFF_OVERVIEW_TRANSLATIONS["de"]["footnote_premium_average"],
            [text for _index, text in ctx["footnotes"]],
        )

    def test_a_premium_tariff_names_the_quarter_in_each_language(self):
        self._premium_feed_in_tariff()
        for lang, quarter in {"fr": "T1 2027", "it": "T1 2027", "en": "Q1 2027"}.items():
            with self.subTest(lang=lang):
                row, _ctx = self._premium_feed_in_row(lang)
                tr = TARIFF_OVERVIEW_TRANSLATIONS[lang]
                self.assertIn(quarter, row["label"])
                self.assertIn(tr["premium_formula"].format(price="6.00", unit=tr["unit_rp"]), row["label"])

    def test_a_partial_premium_average_has_its_own_footnote(self):
        self._premium_feed_in_tariff(market_from=datetime(2027, 1, 31, 23, tzinfo=timezone.utc))

        row, _ctx = self._premium_feed_in_row()

        self.assertEqual(row["amount"], "0.79")
        self.assertEqual(row["footnote"], "premium_partial")

    def test_a_premium_tariff_without_its_reference_price_shows_no_rate(self):
        self._premium_feed_in_tariff(reference_price=None)

        row, _ctx = self._premium_feed_in_row()

        self.assertEqual(row["amount"], "—")
        self.assertEqual(row["footnote"], "premium_unavailable")
        self.assertIn("Marktpreis + max(0, 6.00 Rp./kWh", row["label"])

    def test_an_unfloored_dynamic_tariff_states_no_minimum(self):
        tariff, source = self._dynamic_grid_tariff()
        self._store(source, "0.20000")

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        row = next(
            row for group in ctx["groups"] for t in group["tariffs"]
            for row in t["price_rows"] if t["name"] == "Grid (dynamic)"
        )
        self.assertNotIn("mindestens", row["label"])

    def test_a_percentage_tariff_on_a_dynamic_base_gets_the_dynamic_footnote(self):
        _tariff, source = self._dynamic_grid_tariff()
        self._store(source, "0.20000")
        self._local_pct("50.00")

        row = self._pct_row()

        self.assertEqual(row["footnote"], "dynamic_partial")
        self.assertNotEqual(row["footnote"], "multiband_base")

    def test_a_dynamic_base_prices_the_percentage_tariff_correctly(self):
        _tariff, source = self._dynamic_grid_tariff()
        self._store(source, "0.20000")
        self._local_pct("50.00")

        row = self._pct_row()

        # 50% of the 0.20000 CHF/kWh average = 10.00 Rp./kWh.
        self.assertEqual(row["amount"], "10.00")


class TariffOverviewVatTests(TariffOverviewTestCase):
    def test_inclusive_states_prices_are_net(self):
        self.zev.vat_mode = VatMode.INCLUSIVE
        self.zev.save()

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        tr = TARIFF_OVERVIEW_TRANSLATIONS["de"]
        self.assertEqual(ctx["vat_display"], tr["vat_inclusive"])
        self.assertEqual(ctx["vat_note"], tr["vat_note_inclusive"])

    def test_registered_states_prices_exclude_vat(self):
        self.zev.vat_mode = VatMode.REGISTERED
        self.zev.vat_number = "CHE-123.456.789 MWST"
        self.zev.save()

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        tr = TARIFF_OVERVIEW_TRANSLATIONS["de"]
        self.assertEqual(ctx["vat_note"], tr["vat_note_registered"])
        self.assertEqual(ctx["tr"]["vat_label"], "MWST")
        self.assertEqual(ctx["vat_display"], "MWST-pflichtig (CHE-123.456.789 MWST)")

    def test_not_registered_has_no_vat_footnote(self):
        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        tr = TARIFF_OVERVIEW_TRANSLATIONS["de"]
        self.assertEqual(ctx["vat_display"], tr["vat_not_registered"])
        self.assertIsNone(ctx["vat_note"])

    def test_inclusive_net_note_reaches_the_rendered_page(self):
        """§13's top risk, asserted where it actually matters.

        Under ``inclusive`` the printed prices are net and the invoice grosses
        them per line, so a participant comparing this document against a bill
        concludes they were overcharged unless the note is on the page. The
        other VAT tests read the context, which cannot see the note being
        dropped from — or moved within — the template.
        """
        self.zev.vat_mode = VatMode.INCLUSIVE
        self.zev.save()
        self._energy_tariff(name="Solarstrom")
        _flat_period(Tariff.objects.get(name="Solarstrom"), "0.22500")

        text = _pdf_text(generate_tariff_overview_pdf(self.zev, date(2026, 6, 1)))

        tr = TARIFF_OVERVIEW_TRANSLATIONS["de"]
        self.assertIn(_squash(tr["vat_note_inclusive"]), _squash(text))
        # Beside the VAT mode at the top, ahead of the prices it qualifies —
        # a caveat met after the prices has already been read past.
        self.assertLess(
            _squash(text).index(_squash(tr["vat_note_inclusive"])),
            _squash(text).index("22.50"),
        )


class TariffOverviewEdgeTests(TariffOverviewTestCase):
    def test_zev_without_tariffs_renders_an_empty_state(self):
        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")
        self.assertEqual(ctx["groups"], [])

        text = _pdf_text(generate_tariff_overview_pdf(self.zev, date(2026, 6, 1)))
        self.assertIn("keine Tarife", text)

    def test_energy_tariff_without_periods_is_skipped(self):
        self._energy_tariff(name="No bands")

        ctx = _build_template_context(self.zev, date(2026, 6, 1), "valid")

        self.assertEqual(ctx["groups"], [])

    def test_output_is_pdfa(self):
        self._energy_tariff(name="PDFA check")
        _flat_period(Tariff.objects.get(name="PDFA check"))

        pdf_bytes = generate_tariff_overview_pdf(self.zev, date(2026, 6, 1))
        assert_is_pdfa(self, pdf_bytes)


class TariffOverviewNoteTests(TariffOverviewTestCase):
    NOTE = "The grid operator merged two tariffs.\n<b>Nothing</b> was dropped."

    def setUp(self):
        super().setUp()
        _flat_period(self._energy_tariff(name="Solar"))
        self.zev.tariff_overview_note = f"  {self.NOTE}\n"
        self.zev.save(update_fields=["tariff_overview_note"])

    def test_note_is_printed_before_the_prices_as_written(self):
        text = _pdf_text(generate_tariff_overview_pdf(self.zev, date(2026, 6, 1)))

        first, second = self.NOTE.split("\n")
        self.assertLess(text.index(first), text.index("Solar"))
        # Markup is text, and the line break survives.
        self.assertIn(f"{first}\n{second}", text)

    def test_all_versions_overview_has_no_note(self):
        self.assertEqual(_build_template_context(self.zev, date(2026, 6, 1), "all")["note"], "")

    def test_owner_saves_the_note_up_to_the_limit(self):
        auth(self.client, self.owner)
        url = f"/api/v1/zev/zevs/{self.zev.pk}/"

        too_long = self.client.patch(url, {"tariff_overview_note": "x" * 1001}, format="json")
        saved = self.client.patch(url, {"tariff_overview_note": "x" * 1000}, format="json")

        self.assertEqual(too_long.status_code, 400)
        self.assertIn("tariff_overview_note", too_long.data)
        self.assertEqual(saved.status_code, 200)


class TariffOverviewTranslationParityTests(TestCase):
    def test_all_locales_have_identical_keys_and_structure(self):
        reference = TARIFF_OVERVIEW_TRANSLATIONS["de"]
        for locale_name, tr in TARIFF_OVERVIEW_TRANSLATIONS.items():
            self.assertEqual(set(tr), set(reference), f"{locale_name} translation keys differ")
            for key in tr:
                if isinstance(reference[key], dict):
                    self.assertIsInstance(tr[key], dict, f"{locale_name}.{key} must be a dict")
                    self.assertEqual(
                        set(tr[key]), set(reference[key]), f"{locale_name}.{key} subkeys differ"
                    )
                    for sub_val in tr[key].values():
                        self.assertIsInstance(sub_val, str, f"{locale_name}.{key} values must be strings")
                else:
                    self.assertIsInstance(tr[key], str, f"{locale_name}.{key} must be a string")
