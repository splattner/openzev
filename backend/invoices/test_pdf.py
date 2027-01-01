import io
import re
from datetime import date, datetime
from datetime import timezone as dt_timezone
from zoneinfo import ZoneInfo
from decimal import Decimal
from html import unescape
from unittest.mock import MagicMock, patch

import pytest

from accounts.models import AppSettings, User, UserRole
from django.conf import settings
from django.test import SimpleTestCase, TestCase
from tariffs.models import TariffCategory
from metering.models import MeterReading, ReadingDirection
from testing.helpers import make_named_participant, create_managed_zev
from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType, Participant, PartyKind

from .models import Invoice, InvoiceItem, InvoiceStatus
from .pdf import (
    TEMPLATE_NAME,
    _build_qr_svg,
    _build_template_context,
    _count_qr_slips,
    _find_qr_clip_rect,
    _render_template,
    build_invoice_pdf_period_context,
    generate_pdf,
)
from .generated_chart_tokens import (
    _CHART_BG,
    _CHART_INK,
    _CHART_LABEL,
    _CHART_LABEL_ON_FILL,
    _CHART_LOCAL,
    _CHART_MUTED,
)
from .pdf_charts import (
    _build_energy_chart_svg,
    _build_energy_flow_svg,
    _build_hourly_profile_chart_svg,
)
from .pdf_stats import _build_energy_summary, _build_savings_data
from .pdf_translations import INVOICE_TRANSLATIONS
from .template_context import (
    build_sample_annual_statement_context,
    build_sample_credit_note_context,
    build_sample_invoice_context,
)
from .test_helpers import pdf_text
from zev.parties import ensure_initial_roles


_STYLE_BLOCK_RE = re.compile(r"<style>.*?</style>", re.DOTALL)


def _render_invoice_markup(invoice):
    """Render the invoice template to markup, stylesheet removed.

    The ``<style>`` block renders on every invoice, so a bare class name found
    in the full HTML may be nothing but a CSS selector. Asserting against the
    markup alone keeps a structural check from passing on the stylesheet while
    the element it names is gone (#427).
    """
    from .pdf import TEMPLATE_NAME
    html = _render_template(TEMPLATE_NAME, _build_template_context(invoice))
    return _STYLE_BLOCK_RE.sub("", html)


def _boxes_with_class(root, class_name):
    return [
        box for box in root.descendants()
        if box.element is not None and class_name in box.element.get("class", "").split()
    ]


class InvoicePdfQrTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            username="pdf_owner",
            password="pass1234",
            role=UserRole.USER,
        )
        self.zev = create_managed_zev(
            name="QR ZEV",
            owner=self.owner,
            zev_type="vzev",
            start_date=date(2026, 1, 1),
            billing_interval="monthly",
            invoice_prefix="Q",
            bank_iban="CH9300762011623852957",
        )
        self.owner_participant = Participant.objects.create(
            zev=self.zev,
            user=self.owner,
            first_name="Test",
            last_name="Owner",
            email="owner@example.com",
            address_line1="Bahnhofstrasse 1",
            postal_code="8001",
            city="Zuerich",
            valid_from=date(2026, 1, 1),
        )
        ensure_initial_roles(self.owner_participant.zev, self.owner_participant.party, self.owner_participant.valid_from)
        self.participant = Participant.objects.create(
            zev=self.zev,
            first_name="Alice",
            last_name="Muster",
            email="alice@example.com",
            address_line1="Musterweg 3",
            postal_code="3000",
            city="Bern",
            valid_from=date(2026, 1, 1),
        )

    def _invoice(self):
        return Invoice.objects.create(
            invoice_number="Q-00001",
            zev=self.zev,
            participant=self.participant,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
            total_chf=Decimal("42.00"),
        )

    def test_build_qr_svg_skips_when_debtor_postal_code_missing(self):
        self.participant.postal_code = ""
        self.participant.save(update_fields=["postal_code"])
        invoice = self._invoice()

        with patch("qrbill.QRBill") as qrbill_cls:
            qr_svg = _build_qr_svg(invoice)

        self.assertIsNone(qr_svg)
        qrbill_cls.assert_not_called()

    def test_build_qr_svg_returns_svg_when_required_data_present(self):
        invoice = self._invoice()

        with patch("qrbill.QRBill") as qrbill_cls:
            bill = MagicMock()
            qrbill_cls.return_value = bill

            def write_svg(output):
                output.write(b"<svg>ok</svg>")

            bill.as_svg.side_effect = write_svg
            qr_svg = _build_qr_svg(invoice)

        self.assertEqual(qr_svg, "<svg>ok</svg>")
        qrbill_cls.assert_called_once()
        kwargs = qrbill_cls.call_args.kwargs
        self.assertEqual(kwargs["debtor"]["pcode"], "3000")
        self.assertEqual(kwargs["creditor"]["pcode"], "8001")

    def test_build_qr_svg_handles_text_writer(self):
        invoice = self._invoice()

        with patch("qrbill.QRBill") as qrbill_cls:
            bill = MagicMock()
            qrbill_cls.return_value = bill

            def write_svg(output):
                output.write("<svg>ok-text</svg>")

            bill.as_svg.side_effect = write_svg
            qr_svg = _build_qr_svg(invoice)

        self.assertEqual(qr_svg, "<svg>ok-text</svg>")
        qrbill_cls.assert_called_once()

    def test_build_qr_svg_skips_when_qrbill_rejects_data(self):
        invoice = self._invoice()

        with patch("qrbill.QRBill", side_effect=ValueError("The debtor address is invalid: Postal code is mandatory")):
            qr_svg = _build_qr_svg(invoice)

        self.assertIsNone(qr_svg)

    def test_build_qr_svg_builds_in_all_four_languages(self):
        for i, lang in enumerate(("de", "fr", "it", "en"), start=1):
            with self.subTest(lang=lang):
                self.zev.invoice_language = lang
                self.zev.save(update_fields=["invoice_language"])
                invoice = Invoice.objects.create(
                    invoice_number=f"QL-{i:05d}",
                    zev=self.zev,
                    participant=self.participant,
                    period_start=date(2026, 1, 1),
                    period_end=date(2026, 1, 31),
                    total_chf=Decimal("42.00"),
                )

                with patch("qrbill.QRBill") as qrbill_cls:
                    bill = MagicMock()
                    qrbill_cls.return_value = bill

                    def write_svg(output):
                        output.write(b"<svg>ok</svg>")

                    bill.as_svg.side_effect = write_svg
                    qr_svg = _build_qr_svg(invoice)

                self.assertIsNotNone(qr_svg, f"QR SVG should not be None for lang={lang}")
                kwargs = qrbill_cls.call_args.kwargs
                self.assertEqual(kwargs["language"], lang)

    def test_template_context_uses_app_date_settings(self):
        invoice = self._invoice()
        invoice.due_date = date(2026, 2, 15)
        invoice.invoice_date = date(2026, 2, 1)
        invoice.save(update_fields=["due_date", "invoice_date"])

        settings_obj = AppSettings.load()
        settings_obj.date_format_short = AppSettings.SHORT_DATE_YYYY_MM_DD
        settings_obj.save(update_fields=["date_format_short", "updated_at"])

        context = _build_template_context(invoice)

        self.assertEqual(context["formatted_dates"]["invoice_date"], "2026-02-01")
        self.assertEqual(context["formatted_dates"]["period_start"], "2026-01-01")
        self.assertEqual(context["formatted_dates"]["period_end"], "2026-01-31")
        self.assertEqual(context["formatted_dates"]["due_date"], "2026-02-15")

    def test_missing_invoice_date_uses_the_swiss_creation_day(self):
        invoice = self._invoice()
        invoice.created_at = datetime(2026, 1, 31, 23, 30, tzinfo=dt_timezone.utc)
        self.assertEqual(_build_template_context(invoice)["formatted_dates"]["invoice_date"], "01.02.2026")

    def test_invoice_number_split_at_last_hyphen(self):
        invoice = self._invoice()
        context = _build_template_context(invoice)
        self.assertEqual(context["invoice_number_prefix"], "Q-")
        self.assertEqual(context["invoice_number_suffix"], "00001")

    def test_invoice_number_split_long_prefix(self):
        invoice = self._invoice()
        invoice.invoice_number = "INV-2026-001"
        invoice.save(update_fields=["invoice_number"])
        context = _build_template_context(invoice)
        self.assertEqual(context["invoice_number_prefix"], "INV-2026-")
        self.assertEqual(context["invoice_number_suffix"], "001")

    def test_invoice_number_split_no_hyphen(self):
        invoice = self._invoice()
        invoice.invoice_number = "FLATNUM"
        invoice.save(update_fields=["invoice_number"])
        context = _build_template_context(invoice)
        self.assertEqual(context["invoice_number_prefix"], "FLATNUM")
        self.assertEqual(context["invoice_number_suffix"], "")

    def test_template_context_does_not_mutate_shared_translations(self):
        invoice = self._invoice()

        context = _build_template_context(invoice)

        self.assertNotIn("{email}", context["tr"]["notes_question"])
        self.assertIn(settings.DEFAULT_FROM_EMAIL, context["tr"]["notes_question"])
        # The module-level dict must keep its raw placeholder across renders.
        self.assertIn("{email}", INVOICE_TRANSLATIONS["de"]["notes_question"])

    def test_template_context_strips_repeated_period_from_item_description(self):
        invoice = self._invoice()
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY,
            description="Solar Work Tariff 2026-01-01 – 2026-01-31",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.12345"),
            total_chf=Decimal("1.23"),
        )

        context = _build_template_context(invoice)
        first_group = context["grouped_items"][0]
        first_item = first_group["items"][0]

        self.assertEqual(first_item["description"], "Solar Work Tariff")

    def test_energy_comparison_is_rendered_without_a_prior_period(self):
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        chart = _build_energy_chart_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(chart)
        self.assertTrue(chart.startswith("<svg"))
        self.assertIn("<rect", chart)  # bars exist
        # White on gold is below 4.5:1 for text, so the local label is ink; grid keeps white.
        self.assertIn(f'fill="{_CHART_INK}" font-weight="600">10.0</text>', chart)
        self.assertIn(f'fill="{_CHART_LABEL_ON_FILL}" font-weight="600">20.0</text>', chart)

    def test_energy_comparison_is_rendered_when_a_prior_period_exists(self):
        Invoice.objects.create(
            invoice_number="Q-00000",
            zev=self.zev,
            participant=self.participant,
            period_start=date(2025, 1, 1),
            period_end=date(2025, 1, 31),
            total_local_kwh=Decimal("8.00"),
            total_grid_kwh=Decimal("22.00"),
            total_chf=Decimal("42.00"),
            status=InvoiceStatus.PAID,
        )
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        chart = _build_energy_chart_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(chart)
        self.assertTrue(chart.startswith("<svg"))
        self.assertIn("<rect", chart)
        self.assertIn("<text", chart)
        self.assertIn("2025", chart)  # prior year label proves comparison data is rendered

    def test_energy_comparison_excludes_draft_prior_invoices(self):
        Invoice.objects.create(
            invoice_number="Q-00000",
            zev=self.zev,
            participant=self.participant,
            period_start=date(2025, 1, 1),
            period_end=date(2025, 1, 31),
            total_local_kwh=Decimal("8.00"),
            total_grid_kwh=Decimal("22.00"),
            total_chf=Decimal("42.00"),
            status=InvoiceStatus.DRAFT,
        )
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        chart = _build_energy_chart_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(chart)
        self.assertNotIn("2025", chart)  # draft prior invoice must be excluded

    @pytest.mark.slow
    def test_default_template_uses_dedicated_invoice_and_payment_layouts(self):
        """Verify structural properties of the rendered PDF instead of CSS text."""
        from pypdf import PdfReader

        owner = User.objects.create_user(
            username="struct_owner", password="pass1234", role=UserRole.USER,
        )
        zev = create_managed_zev(
            name="Struct ZEV", owner=owner, zev_type="vzev",
            start_date=date(2026, 1, 1), billing_interval="monthly",
            invoice_prefix="Q", bank_iban="CH9300762011623852957",
            invoice_language="de",
        )
        participant = Participant.objects.create(
            zev=zev, user=owner, first_name="Test", last_name="Owner",
            email="owner@example.com", address_line1="Bahnhofstrasse 1",
            postal_code="8001", city="Zuerich", valid_from=date(2026, 1, 1),
        )
        ensure_initial_roles(participant.zev, participant.party, participant.valid_from)
        invoice = Invoice.objects.create(
            invoice_number="Q-00010", zev=zev, participant=participant,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
            total_local_kwh=Decimal("100.00"), total_grid_kwh=Decimal("50.00"),
            total_chf=Decimal("42.00"),
        )
        InvoiceItem.objects.create(
            invoice=invoice, item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY, description="Solar energy",
            quantity_kwh=Decimal("100.00"), unit="kWh",
            unit_price_chf=Decimal("0.15"), total_chf=Decimal("15.00"),
        )
        # Grid item at a higher rate so savings_data (and the savings card) renders
        InvoiceItem.objects.create(
            invoice=invoice, item_type=InvoiceItem.ItemType.GRID_ENERGY,
            tariff_category=TariffCategory.ENERGY, description="Grid energy",
            quantity_kwh=Decimal("50.00"), unit="kWh",
            unit_price_chf=Decimal("0.32"), total_chf=Decimal("16.00"),
        )

        pdf_bytes = generate_pdf(invoice)
        reader = PdfReader(io.BytesIO(pdf_bytes))
        self.assertGreaterEqual(len(reader.pages), 2)  # invoice + insights at minimum

        markup = _render_invoice_markup(invoice)
        # Structural checks on the rendered markup
        self.assertIn('class="line-items"', markup)
        self.assertIn('quantity-cell', markup)
        self.assertNotIn('<th>{{ tr.unit }}</th>', markup)  # unit merged into quantity
        self.assertIn('savings-breakdown', markup)  # savings card variant renders

    def test_structural_markers_are_absent_when_their_element_does_not_render(self):
        """Guards the assertions above.

        Both markers also exist as CSS selectors, and the stylesheet renders on
        every invoice — so asserting them against the full HTML passed even with
        the elements deleted from the template (#427). An invoice with no items
        has no line-item table and no savings card; if these markers still turn
        up, the structural checks have stopped proving anything again.
        """
        markup = _render_invoice_markup(self._invoice())

        self.assertNotIn('savings-breakdown', markup)
        self.assertNotIn('quantity-cell', markup)

    def test_template_context_enables_inline_qr_payment_for_small_invoices(self):
        invoice = self._invoice()
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY,
            description="Solar Work Tariff",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.12345"),
            total_chf=Decimal("1.23"),
        )

        context = _build_template_context(invoice)

        self.assertTrue(context["inline_qr_payment"])

    def test_hourly_profile_buckets_by_swiss_hour(self):
        """Readings are UTC instants; the profile buckets by the Swiss hour (ADR 0026)."""
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType

        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH00000000000000000000000000TEST01",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=mp,
            participant=self.participant,
            valid_from=date(2026, 1, 1),
        )

        prod_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH00000000000000000000000000TEST02",
            meter_type=MeteringPointType.PRODUCTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=prod_mp,
            participant=self.participant,
            valid_from=date(2026, 1, 1),
        )

        # 22:30 UTC is 23:30 in Zurich (CET), so it buckets into hour 23.
        ts_utc = datetime(2026, 1, 15, 22, 30, tzinfo=dt_timezone.utc)
        MeterReading.objects.create(
            metering_point=mp,
            timestamp=ts_utc,
            energy_kwh=Decimal("5.0000"),
            direction=ReadingDirection.IN,
            resolution=ReadingResolution.HOURLY,
        )
        MeterReading.objects.create(
            metering_point=prod_mp,
            timestamp=ts_utc,
            energy_kwh=Decimal("3.0000"),
            direction=ReadingDirection.OUT,
            resolution=ReadingResolution.HOURLY,
        )

        chart = _build_hourly_profile_chart_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(chart)
        # The reading must land in the hour-23 bucket (Swiss hour), and no
        # other hour may have a bar.
        hours_with_bars = set(re.findall(r'data-hour="(\d+)"', chart))
        self.assertEqual(hours_with_bars, {"23"})

        period = build_invoice_pdf_period_context(invoice)
        # Changed production intervals invalidate both live charts, even
        # though the participant's consumption is still entirely hourly.
        prod_mp.readings.update(resolution=ReadingResolution.DAILY)
        # A batch already in progress keeps one consistent view for all invoices.
        with self.assertNumQueries(0):
            flow, hourly = period.live_charts(invoice, INVOICE_TRANSLATIONS["de"])
        self.assertIsNotNone(flow)
        self.assertEqual(hourly, chart)
        self.assertIsNone(_build_hourly_profile_chart_svg(invoice, INVOICE_TRANSLATIONS["de"]))
        self.assertIsNone(_build_energy_flow_svg(invoice, INVOICE_TRANSLATIONS["de"]))
        context = _build_template_context(invoice)
        self.assertIsNone(context["hourly_profile_chart_svg"])
        self.assertIsNone(context["energy_flow_svg"])
        self.assertIsNotNone(context["energy_chart_svg"])

    def test_hourly_profile_skips_readings_outside_the_assignment_window(self):
        """A mid-period transfer must not let the new holder's profile absorb
        readings from before their assignment started (ADR 0013)."""
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType

        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH00000000000000000000000000TEST03",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        # The participant only holds the point from Jan 16 onward.
        MeteringPointAssignment.objects.create(
            metering_point=mp,
            participant=self.participant,
            valid_from=date(2026, 1, 16),
        )
        prod_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH00000000000000000000000000TEST04",
            meter_type=MeteringPointType.PRODUCTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=prod_mp,
            participant=self.participant,
            valid_from=date(2026, 1, 1),
        )
        # One reading before the assignment (must be skipped), one after.
        early = datetime(2026, 1, 15, 10, 0, tzinfo=ZoneInfo("Europe/Zurich"))
        late = datetime(2026, 1, 20, 10, 0, tzinfo=ZoneInfo("Europe/Zurich"))
        for ts in (early, late):
            MeterReading.objects.create(
                metering_point=mp, timestamp=ts, energy_kwh=Decimal("5.0000"),
                direction=ReadingDirection.IN, resolution=ReadingResolution.HOURLY,
            )
            MeterReading.objects.create(
                metering_point=prod_mp, timestamp=ts, energy_kwh=Decimal("9.0000"),
                direction=ReadingDirection.OUT, resolution=ReadingResolution.HOURLY,
            )

        chart = _build_hourly_profile_chart_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(chart)
        # Only the post-assignment reading contributes: exactly one bar at
        # hour 10 (local), and no grid bar — the pre-assignment 5 kWh would
        # otherwise produce a second, grid bar there.
        hour_10 = re.findall(r'fill="([^"]+)"[^>]*data-hour="10"', chart)
        self.assertEqual(hour_10, [_CHART_LOCAL])

    def test_hourly_profile_reaches_a_community_only_participant(self):
        """A participant with no personally-held meter — their only stake in
        the ZEV is a community share — must still get a chart. Before the fix
        (shared metering points, docs/specs/2026-08-shared-metering-points.md
        §7.7), consumption_mps was scoped to literal holders only, so this
        participant's readings queryset was empty and the function returned
        None before ever reaching the attribution logic."""
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType

        holder = Participant.objects.create(
            zev=self.zev, first_name="Hans", last_name="Halter",
            email="hans@example.com", valid_from=date(2026, 1, 1),
            allocation_weight=Decimal("3"),
        )
        self.participant.allocation_weight = Decimal("1")
        self.participant.save(update_fields=["allocation_weight"])

        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        community_mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000TEST05",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=community_mp, participant=holder,
            valid_from=date(2026, 1, 1), allocation_mode=AllocationMode.COMMUNITY,
        )
        MeterReading.objects.create(
            metering_point=community_mp,
            timestamp=datetime(2026, 1, 15, 9, 0, tzinfo=ZoneInfo("Europe/Zurich")),
            energy_kwh=Decimal("5.0000"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.HOURLY,
        )

        chart = _build_hourly_profile_chart_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(chart)
        self.assertIn('data-hour="9"', chart)

    def test_period_window_uses_swiss_civil_days(self):
        """pdf_stats and pdf_charts query the engine's range: Swiss midnights, as UTC."""
        from allocation.validity import period_window

        period_start = date(2026, 4, 1)
        period_end = date(2026, 6, 30)

        start_dt, end_dt = period_window(period_start, period_end)

        self.assertEqual(start_dt.tzinfo, dt_timezone.utc)
        self.assertEqual(start_dt, datetime(2026, 3, 31, 22, 0, tzinfo=dt_timezone.utc))
        self.assertEqual(end_dt, datetime(2026, 6, 30, 22, 0, tzinfo=dt_timezone.utc))

    def test_sample_invoice_context_has_all_template_keys(self):
        invoice = self._invoice()
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY,
            description="Solar Work Tariff",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.12345"),
            total_chf=Decimal("1.23"),
        )

        real_keys = set(_build_template_context(invoice).keys())
        sample_keys = set(build_sample_invoice_context().keys())

        missing = real_keys - sample_keys - {"invoice"}
        self.assertEqual(missing, set(), f"Sample context is missing keys: {missing}")

        real_tr_keys = set(_build_template_context(invoice)["tr"].keys())
        sample_tr_keys = set(build_sample_invoice_context()["tr"].keys())
        missing_tr = real_tr_keys - sample_tr_keys
        self.assertEqual(missing_tr, set(), f"Sample tr is missing keys: {missing_tr}")

    def test_savings_data_returns_none_when_no_local_energy(self):
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("0")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        result = _build_savings_data(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNone(result)

    def test_savings_data_returns_none_when_local_rate_exceeds_grid(self):
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("10.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        # Local rate (30 rp/kWh) > Grid rate (20 rp/kWh)
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY,
            description="Local energy",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.30"),
            total_chf=Decimal("3.00"),
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.GRID_ENERGY,
            tariff_category=TariffCategory.GRID_FEES,
            description="Grid energy",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.20"),
            total_chf=Decimal("2.00"),
        )

        result = _build_savings_data(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNone(result)

    def test_savings_data_computes_bar_percentages(self):
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("10.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        # Local rate (15 rp/kWh) < Grid rate (20 rp/kWh)
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY,
            description="Local energy",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.15"),
            total_chf=Decimal("1.50"),
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.GRID_ENERGY,
            tariff_category=TariffCategory.GRID_FEES,
            description="Grid energy",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.20"),
            total_chf=Decimal("2.00"),
        )

        result = _build_savings_data(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(result)
        bar_pct = float(result["bar_pct"])
        savings_bar_pct = float(result["savings_bar_pct"])
        self.assertAlmostEqual(bar_pct + savings_bar_pct, 100.0, places=1)

    def test_energy_flow_svg_returns_none_when_no_readings(self):
        invoice = self._invoice()

        result = _build_energy_flow_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNone(result)

    def test_energy_flow_svg_renders_with_valid_data(self):
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType

        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        cons_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH00000000000000000000000000FLOW01",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=cons_mp,
            participant=self.participant,
            valid_from=date(2026, 1, 1),
        )
        prod_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH00000000000000000000000000FLOW02",
            meter_type=MeteringPointType.PRODUCTION,
        )

        ts = datetime(2026, 1, 15, 12, 0, tzinfo=dt_timezone.utc)
        MeterReading.objects.create(
            metering_point=cons_mp, timestamp=ts,
            energy_kwh=Decimal("5.0000"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.DAILY,
        )
        MeterReading.objects.create(
            metering_point=prod_mp, timestamp=ts,
            energy_kwh=Decimal("8.0000"), direction=ReadingDirection.OUT,
            resolution=ReadingResolution.DAILY,
        )

        result = _build_energy_flow_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNotNone(result)
        self.assertIn("<svg", result)

    def test_energy_summary_computes_local_share(self):
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("60.00")
        invoice.total_grid_kwh = Decimal("40.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        result = _build_energy_summary(invoice)

        self.assertIsNotNone(result)
        self.assertEqual(result["local_kwh"], "60.0")
        self.assertEqual(result["grid_kwh"], "40.0")
        self.assertEqual(result["total_kwh"], "100.0")
        self.assertEqual(result["local_share_pct"], "60")

    def test_energy_summary_returns_none_when_no_energy(self):
        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("0")
        invoice.total_grid_kwh = Decimal("0")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        result = _build_energy_summary(invoice)

        self.assertIsNone(result)

    def test_overlapping_assignments_omit_live_charts_but_preserve_the_invoice(self):
        from allocation.errors import OverlappingAssignmentWindowsError

        invoice = self._invoice()
        error = OverlappingAssignmentWindowsError("mp", ("a", "c"), ("b", "d"))
        with patch("invoices.pdf_stats.AssignmentWindows.for_zev", side_effect=error):
            context = _build_template_context(invoice)
        self.assertIsNone(context["energy_flow_svg"])
        self.assertIsNone(context["hourly_profile_chart_svg"])
        self.assertIs(context["invoice"], invoice)

    def test_hourly_profile_returns_none_for_daily_only_resolution(self):
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType

        invoice = self._invoice()
        invoice.total_local_kwh = Decimal("10.00")
        invoice.total_grid_kwh = Decimal("20.00")
        invoice.save(update_fields=["total_local_kwh", "total_grid_kwh"])

        mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH00000000000000000000000000DAILY01",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=mp, participant=self.participant, valid_from=date(2026, 1, 1),
        )

        ts = datetime(2026, 1, 15, 0, 0, tzinfo=dt_timezone.utc)
        MeterReading.objects.create(
            metering_point=mp, timestamp=ts,
            energy_kwh=Decimal("10.0000"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.DAILY,
        )

        result = _build_hourly_profile_chart_svg(invoice, INVOICE_TRANSLATIONS["de"])

        self.assertIsNone(result)
        period = build_invoice_pdf_period_context(invoice)
        self.assertIsNotNone(period.participant_stats)
        with self.assertNumQueries(0):
            self.assertIsNone(period.live_charts(invoice, INVOICE_TRANSLATIONS["de"])[1])

        MeterReading.objects.create(
            metering_point=mp, timestamp=datetime(2026, 1, 15, 12, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("1.0000"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.FIFTEEN_MIN,
        )
        self.assertIsNone(_build_hourly_profile_chart_svg(invoice, INVOICE_TRANSLATIONS["de"]))

    def test_inline_qr_disabled_for_long_invoice(self):
        invoice = self._invoice()
        # Create 5 categories x 3 items = 15 items = 25 table rows (> 12)
        for i in range(15):
            InvoiceItem.objects.create(
                invoice=invoice,
                item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
                tariff_category=TariffCategory.ENERGY,
                description=f"Item {i}",
                quantity_kwh=Decimal("1.00"),
                unit="kWh",
                unit_price_chf=Decimal("0.10"),
                total_chf=Decimal("0.10"),
            )

        context = _build_template_context(invoice)

        self.assertFalse(context["inline_qr_payment"])

    def test_inline_qr_disabled_when_notes_present(self):
        invoice = self._invoice()
        invoice.notes = "Custom notes"
        invoice.save(update_fields=["notes"])
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY,
            description="Solar Work Tariff",
            quantity_kwh=Decimal("10.00"),
            unit="kWh",
            unit_price_chf=Decimal("0.12345"),
            total_chf=Decimal("1.23"),
        )

        context = _build_template_context(invoice)

        self.assertFalse(context["inline_qr_payment"])

    def test_inline_qr_disabled_when_no_bank_iban(self):
        invoice = self._invoice()
        invoice.zev.bank_iban = ""
        invoice.zev.save(update_fields=["bank_iban"])

        context = _build_template_context(invoice)

        self.assertFalse(context["inline_qr_payment"])

    def test_due_date_empty_when_not_set(self):
        invoice = self._invoice()
        invoice.due_date = None
        invoice.save(update_fields=["due_date"])

        context = _build_template_context(invoice)

        self.assertEqual(context["formatted_dates"]["due_date"], "")


class InvoicePdfVatLabelTests(TestCase):
    """The VAT label shows percent form, not the stored fraction."""

    def setUp(self):
        self.owner = User.objects.create_user(
            username="vat_label_owner", password="pass1234", role=UserRole.USER,
        )
        self.zev = create_managed_zev(
            name="VAT Label ZEV", owner=self.owner, zev_type="vzev",
            start_date=date(2026, 1, 1), billing_interval="monthly",
            invoice_prefix="V", bank_iban="CH9300762011623852957",
            invoice_language="de",
        )
        self.participant = Participant.objects.create(
            zev=self.zev, first_name="Alice", last_name="Muster",
            email="alice@example.com", address_line1="Musterweg 3",
            postal_code="3000", city="Bern", valid_from=date(2026, 1, 1),
        )

    def _invoice(self, **kwargs):
        defaults = dict(
            invoice_number="V-00001", zev=self.zev, participant=self.participant,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
            subtotal_chf=Decimal("120.00"), vat_rate=Decimal("0.0810"),
            vat_chf=Decimal("9.72"), total_chf=Decimal("129.72"),
        )
        defaults.update(kwargs)
        return Invoice.objects.create(**defaults)

    def test_context_exposes_vat_rate_percent(self):
        context = _build_template_context(self._invoice())

        self.assertEqual(context["vat_rate_percent"], Decimal("8.1000"))

    def test_vat_row_shows_percent_not_fraction(self):
        invoice = self._invoice()

        for rate, expected_label in (
            ("0.0260", "MWST (2.6\u00a0%)"),
            ("0.0380", "MWST (3.8\u00a0%)"),
            ("0.0810", "MWST (8.1\u00a0%)"),
        ):
            with self.subTest(rate=rate):
                invoice.vat_rate = Decimal(rate)
                markup = unescape(_render_invoice_markup(invoice))
                self.assertIn(expected_label, markup)
                self.assertNotIn(f"{Decimal(rate):.1f}\u00a0%", markup)

    def test_no_vat_row_when_rate_is_zero(self):
        invoice = self._invoice(vat_rate=Decimal("0"), vat_chf=Decimal("0.00"))
        markup = _render_invoice_markup(invoice)

        self.assertNotIn(f"<td>{INVOICE_TRANSLATIONS['de']['vat']} (", markup)

    def test_totals_list_the_producer_credit_apart_from_the_vat(self):
        # Supplies 100.00 + VAT 8.10, then the producer remuneration -40.00.
        invoice = self._invoice(
            subtotal_chf=Decimal("60.00"), vat_base_chf=Decimal("100.00"),
            vat_chf=Decimal("8.10"), total_chf=Decimal("68.10"),
        )
        tr = INVOICE_TRANSLATIONS["de"]

        context = _build_template_context(invoice)
        markup = _render_invoice_markup(invoice)

        self.assertEqual(context["producer_credit_chf"], Decimal("-40.00"))
        text = pdf_text(markup)
        self.assertIn(f"{tr['supplies_subtotal']} CHF 100.00", text)
        self.assertIn(f"{tr['producer_credit']} CHF -40.00", text)
        self.assertNotIn(f"<td>{tr['subtotal']}</td>", markup)

    def test_totals_list_pass_through_charges_apart_from_the_producer_credit(self):
        # Taxable 50.00, VAT 4.05; pass-through 100.00 sits outside the VAT base.
        invoice = self._invoice(
            subtotal_chf=Decimal("150.00"), vat_base_chf=Decimal("50.00"),
            pass_through_chf=Decimal("100.00"), vat_chf=Decimal("4.05"),
            total_chf=Decimal("154.05"),
        )
        tr = INVOICE_TRANSLATIONS["de"]

        context = _build_template_context(invoice)
        markup = _render_invoice_markup(invoice)

        self.assertIsNone(context["producer_credit_chf"])
        self.assertEqual(context["pass_through_chf"], Decimal("100.00"))
        text = pdf_text(markup)
        self.assertIn(f"{tr['supplies_subtotal']} CHF 50.00", text)
        self.assertIn(f"{tr['pass_through']} CHF 100.00", text)
        self.assertNotIn(tr["producer_credit"], markup)

    def test_producer_credit_is_listed_without_a_vat_row_at_zero_rate(self):
        invoice = self._invoice(
            vat_rate=Decimal("0"), vat_chf=Decimal("0.00"),
            subtotal_chf=Decimal("60.00"), vat_base_chf=Decimal("100.00"),
            total_chf=Decimal("60.00"),
        )
        tr = INVOICE_TRANSLATIONS["de"]

        markup = _render_invoice_markup(invoice)

        self.assertIn(tr["supplies_subtotal"], markup)
        self.assertIn(tr["producer_credit"], markup)
        self.assertNotIn(f"<td>{tr['vat']} (", markup)

    def test_totals_keep_the_plain_layout_without_a_producer_credit(self):
        for number, vat_base in (("V-00002", None), ("V-00003", Decimal("120.00"))):
            with self.subTest(vat_base=vat_base):
                invoice = self._invoice(invoice_number=number, vat_base_chf=vat_base)
                tr = INVOICE_TRANSLATIONS["de"]

                markup = _render_invoice_markup(invoice)

                self.assertIsNone(_build_template_context(invoice)["producer_credit_chf"])
                self.assertIn(f"<td>{tr['subtotal']}</td>", markup)
                self.assertNotIn(tr["producer_credit"], markup)

    def test_sample_context_renders_vat_row(self):
        from .pdf import TEMPLATE_NAME

        html = unescape(_render_template(TEMPLATE_NAME, build_sample_invoice_context()))

        self.assertIn("8.1\u00a0%", html)
        self.assertIn('64.1\u00a0<span class="kpi-unit kpi-unit--percent">%</span>', html)


class InvoicePdfRenderingTests(TestCase):
    """Template and integration tests for invoice PDF content and layout."""

    def setUp(self):
        self.owner = User.objects.create_user(
            username="render_owner", password="pass1234", role=UserRole.USER,
        )
        self.zev = create_managed_zev(
            name="Render ZEV", owner=self.owner, zev_type="vzev",
            start_date=date(2026, 1, 1), billing_interval="monthly",
            invoice_prefix="Q", bank_iban="CH9300762011623852957",
            invoice_language="de",
        )
        self.owner_participant = Participant.objects.create(
            zev=self.zev, user=self.owner, first_name="Test", last_name="Owner",
            email="owner@example.com", address_line1="Bahnhofstrasse 1",
            postal_code="8001", city="Zuerich", valid_from=date(2026, 1, 1),
        )
        ensure_initial_roles(self.owner_participant.zev, self.owner_participant.party, self.owner_participant.valid_from)
        self.participant = Participant.objects.create(
            zev=self.zev, first_name="Alice", last_name="Muster",
            email="alice@example.com", address_line1="Musterweg 3",
            postal_code="3000", city="Bern", valid_from=date(2026, 1, 1),
        )

    def _invoice(self, **kwargs):
        defaults = dict(
            invoice_number="Q-00001", zev=self.zev, participant=self.participant,
            period_start=date(2026, 1, 1), period_end=date(2026, 1, 31),
            total_chf=Decimal("42.00"), total_local_kwh=Decimal("10.00"),
            total_grid_kwh=Decimal("20.00"),
        )
        defaults.update(kwargs)
        return Invoice.objects.create(**defaults)

    def _page_count(self, pdf_bytes: bytes) -> int:
        from pypdf import PdfReader
        return len(PdfReader(io.BytesIO(pdf_bytes)).pages)

    def _make_items(self, invoice, count, category=TariffCategory.ENERGY):
        for i in range(count):
            InvoiceItem.objects.create(
                invoice=invoice, item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
                tariff_category=category, description=f"Item {i}",
                quantity_kwh=Decimal("10.00"), unit="kWh",
                unit_price_chf=Decimal("0.12"), total_chf=Decimal("1.20"),
            )

    def test_address_line2_renders_from_frozen_copy(self):
        from .workflow import approve_invoice

        address_line2 = "c/o Muster & Partner <Haus B>"
        self.participant.address_line2 = address_line2
        self.participant.save(update_fields=["address_line2"])
        invoice = self._invoice()
        approve_invoice(invoice)
        self.participant.address_line2 = "New address after approval"
        self.participant.save(update_fields=["address_line2"])

        invoice = Invoice.objects.get(pk=invoice.pk)
        self.assertEqual(invoice.recipient["address_line2"], address_line2)
        self.assertEqual(invoice.participant.address_line2, "New address after approval")
        markup = _render_invoice_markup(invoice)
        block = re.search(r'<div class="recipient-address">(.*?)</div>', markup, re.DOTALL)
        self.assertIsNotNone(block)
        self.assertHTMLEqual(
            block.group(1),
            "Musterweg 3<br>c/o Muster &amp; Partner &lt;Haus B&gt;<br>3000 Bern",
        )

    def test_blank_address_line2_adds_no_break(self):
        self.participant.address_line2 = ""
        self.participant.save(update_fields=["address_line2"])
        markup = _render_invoice_markup(self._invoice())
        block = re.search(r'<div class="recipient-address">(.*?)</div>', markup, re.DOTALL)
        self.assertIsNotNone(block)
        self.assertHTMLEqual(block.group(1), "Musterweg 3<br>3000 Bern")

    @pytest.mark.slow
    def test_short_invoice_renders_two_pages(self):
        """Short invoice: page 1 = invoice+inline QR, page 2 = insights."""
        invoice = self._invoice()
        self._make_items(invoice, 3)

        pdf = generate_pdf(invoice)

        self.assertEqual(self._page_count(pdf), 2)

    @pytest.mark.slow
    def test_long_recipient_text_stays_inside_its_column(self):
        from django.template.loader import render_to_string
        from weasyprint import HTML

        cases = {
            "words": ("Stockwerkeigentümergemeinschaft Musterstrasse " * 5)[:200],
            "unbroken": "W" * 200,
        }
        tolerance = 0.1  # CSS pixels; allow layout rounding.
        for label, text in cases.items():
            with self.subTest(case=label):
                context = build_sample_invoice_context()
                fields = {name: f"{name}: {text}"[:200] for name in (
                    "full_name", "name_addition", "address_line1", "address_line2",
                )}
                email_domain = "@example.ch"
                fields["email"] = "e" * (254 - len(email_domain)) + email_domain
                for name, value in fields.items():
                    setattr(context["participant"], name, value)
                document = HTML(string=render_to_string("invoices/invoice_pdf.html", context)).render()
                # Private layout boxes expose overflow that PDF text extraction misses.
                recipients = [
                    (page._page_box, box) for page in document.pages
                    for box in _boxes_with_class(page._page_box, "recipient-block")
                ]
                self.assertEqual(len(recipients), 1)
                page_box, recipient = recipients[0]
                recipient_right = recipient.position_x + recipient.width
                recipient_bottom = recipient.position_y + recipient.height
                neighbors = _boxes_with_class(page_box, "facts") + _boxes_with_class(page_box, "amount-card")
                self.assertTrue(neighbors)
                self.assertLessEqual(recipient_right, min(box.position_x for box in neighbors) + tolerance)
                text_boxes = [box for box in recipient.descendants() if hasattr(box, "text")]
                for box in text_boxes:
                    self.assertGreaterEqual(box.position_x, recipient.position_x - tolerance)
                    self.assertLessEqual(box.position_x + box.width, recipient_right + tolerance)
                    self.assertLessEqual(box.position_y + box.height, recipient_bottom + tolerance)
                tables = _boxes_with_class(page_box, "line-items")
                if tables:
                    self.assertGreaterEqual(tables[0].position_y, recipient_bottom - tolerance)
                rendered_text = "".join("".join(box.text.split()) for box in text_boxes)
                for name, value in fields.items():
                    self.assertIn("".join(value.split()), rendered_text, msg=name)

    @pytest.mark.slow
    def test_long_address_forces_dedicated_payment_slip(self):
        from pypdf import PdfReader

        self.participant.address_line2 = "W" * 200
        self.participant.save(update_fields=["address_line2"])
        invoice = self._invoice()
        self._make_items(invoice, 9)
        # Exercise the render-time fallback after the estimate allows inline payment.
        self.assertTrue(_build_template_context(invoice)["inline_qr_payment"])

        pdf = generate_pdf(invoice)
        reader = PdfReader(io.BytesIO(pdf))
        payment_pages = [page for page in reader.pages if _find_qr_clip_rect(page) is not None]
        self.assertEqual(len(payment_pages), 1)
        self.assertIsNone(_find_qr_clip_rect(reader.pages[0]))
        payment_text = payment_pages[0].extract_text()
        self.assertIn(INVOICE_TRANSLATIONS["de"]["payment_page_title"], payment_text)
        rect = self._find_payment_slip_rect(reader)
        top_y, height_css, page_h = rect
        self.assertAlmostEqual(height_css, self._QR_HEIGHT_CSS, delta=self._TOLERANCE_CSS)
        self.assertLessEqual(page_h - (top_y + height_css), self._TOLERANCE_CSS)
        text = "".join(page.extract_text() for page in reader.pages)
        self.assertIn("W" * 200, "".join(text.split()))
        for i in range(9):
            self.assertIn(f"Item {i}", text)
            self.assertNotIn(f"Item {i}", payment_text)

    @pytest.mark.slow
    def test_long_invoice_forces_three_pages(self):
        """Long invoice: page 1 = invoice, page 2 = payment+QR, page 3 = insights."""
        invoice = self._invoice()
        self._make_items(invoice, 10)

        pdf = generate_pdf(invoice)

        self.assertEqual(self._page_count(pdf), 3)

    @pytest.mark.slow
    def test_invoice_with_savings_and_many_items_forces_three_pages(self):
        invoice = self._invoice(
            total_local_kwh=Decimal("100.00"),
            total_grid_kwh=Decimal("50.00"),
        )
        # Local energy item
        InvoiceItem.objects.create(
            invoice=invoice, item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
            tariff_category=TariffCategory.ENERGY, description="Local solar",
            quantity_kwh=Decimal("100.00"), unit="kWh",
            unit_price_chf=Decimal("0.15"), total_chf=Decimal("15.00"),
        )
        # Grid energy item
        InvoiceItem.objects.create(
            invoice=invoice, item_type=InvoiceItem.ItemType.GRID_ENERGY,
            tariff_category=TariffCategory.GRID_FEES, description="Grid import",
            quantity_kwh=Decimal("50.00"), unit="kWh",
            unit_price_chf=Decimal("0.22"), total_chf=Decimal("11.00"),
        )
        # Additional items to push over the limit
        self._make_items(invoice, 6, TariffCategory.LEVIES)

        pdf = generate_pdf(invoice)

        self.assertEqual(self._page_count(pdf), 3)

    @pytest.mark.slow
    def test_realistic_many_levies_invoice_paginates_with_single_slip(self):
        """Maintainer concern: an EVU-style invoice with ~5 Abgaben no longer
        fits on one page. The layout must paginate the line items across pages
        while keeping exactly one QR-Rechnung slip on its payment page."""
        invoice = self._invoice(
            invoice_number="Q-00030",
            period_start=date(2026, 1, 1),
            period_end=date(2026, 3, 31),
            total_local_kwh=Decimal("120.00"),
            total_grid_kwh=Decimal("150.00"),
            subtotal_chf=Decimal("120.00"),
            vat_rate=Decimal("0.0810"),
            vat_chf=Decimal("9.72"),
            total_chf=Decimal("129.72"),
        )

        def add(item_type, category, description, qty, unit, price, total):
            InvoiceItem.objects.create(
                invoice=invoice, item_type=item_type, tariff_category=category,
                description=description, quantity_kwh=Decimal(qty), unit=unit,
                unit_price_chf=Decimal(price), total_chf=Decimal(total),
            )

        add(InvoiceItem.ItemType.LOCAL_ENERGY, TariffCategory.ENERGY,
            "Local Solar Energy", "120.00", "kWh", "0.18000", "21.60")
        add(InvoiceItem.ItemType.GRID_ENERGY, TariffCategory.ENERGY,
            "Grid Energy HT/NT", "150.00", "kWh", "0.29500", "44.25")
        add(InvoiceItem.ItemType.FEE, TariffCategory.GRID_FEES,
            "Netznutzung", "150.00", "kWh", "0.07500", "11.25")
        for name, price, total in [
            ("Bundesabgaben", "0.02300", "3.45"),
            ("Stromreserve", "0.00410", "0.62"),
            ("Solidarisierte Kosten", "0.00050", "0.08"),
            ("Förderung Energieeffizienz", "0.00160", "0.24"),
            ("Konzessionsabgabe", "0.00300", "0.45"),
        ]:
            add(InvoiceItem.ItemType.FEE, TariffCategory.LEVIES,
                name, "150.00", "kWh", price, total)
        add(InvoiceItem.ItemType.FEE, TariffCategory.METERING,
            "Metering Service Fee (3 Monate)", "3.00", "Monat", "8.50000", "25.50")

        # All four cost categories render as separate groups.
        context = _build_template_context(invoice)
        self.assertEqual(
            {group["key"] for group in context["grouped_items"]},
            {TariffCategory.ENERGY, TariffCategory.GRID_FEES,
             TariffCategory.LEVIES, TariffCategory.METERING},
        )
        # Too tall for the inline single-page layout.
        self.assertFalse(context["inline_qr_payment"])

        pdf = generate_pdf(invoice)
        self.assertGreaterEqual(self._page_count(pdf), 3)
        self.assertEqual(
            _count_qr_slips(pdf), 1,
            "Many-line invoice must carry exactly one QR-Rechnung slip",
        )

    @pytest.mark.slow
    def test_all_four_languages_render_without_error(self):
        for lang in ("de", "fr", "it", "en"):
            self.zev.invoice_language = lang
            self.zev.save(update_fields=["invoice_language"])
            invoice = self._invoice(invoice_number=f"Q-{lang.upper()}")
            self._make_items(invoice, 3)

            pdf = generate_pdf(invoice)

            self.assertGreater(len(pdf), 1000, f"PDF for {lang} is too small")
            self.assertEqual(self._page_count(pdf), 2, f"PDF for {lang} should be 2 pages (invoice + insights)")

    @pytest.mark.slow
    def test_shared_lines_render_with_marker(self):
        """A community-allocated line item's marker text must actually reach
        the rendered PDF, in every invoice language (§7.6) — not just the
        description string the engine builds (covered in
        ``test_shared_metering.py``)."""
        from pypdf import PdfReader

        markers = {
            "de": "Gemeinschaftsanteil",
            "fr": "Part communautaire",
            "it": "Quota comunitaria",
            "en": "Community share",
        }
        for lang, marker in markers.items():
            with self.subTest(lang=lang):
                self.zev.invoice_language = lang
                self.zev.save(update_fields=["invoice_language"])
                invoice = self._invoice(invoice_number=f"Q-SHARED-{lang.upper()}")
                InvoiceItem.objects.create(
                    invoice=invoice, item_type=InvoiceItem.ItemType.GRID_ENERGY,
                    tariff_category=TariffCategory.ENERGY,
                    description=f"Netzenergie ({marker})",
                    quantity_kwh=Decimal("5.00"), unit="kWh",
                    unit_price_chf=Decimal("0.20000"), total_chf=Decimal("1.00"),
                )

                pdf = generate_pdf(invoice)
                reader = PdfReader(io.BytesIO(pdf))
                text = "\n".join(page.extract_text() for page in reader.pages)

                self.assertIn(marker, text)

    # ── QR-Rechnung placement tests ──────────────────────────────────────
    # The Swiss payment slip must be exactly 106 mm tall and flush with the
    # page bottom.  We verify this by parsing the PDF content stream for the
    # clip rect (re + W) that defines the QR section area.

    _QR_HEIGHT_MM = 106
    _QR_HEIGHT_CSS = _QR_HEIGHT_MM * 96 / 25.4  # ≈ 400.6 CSS px
    _TOLERANCE_MM = 1.5  # accounts for WeasyPrint sub-pixel rounding (~0.7 mm inline gap)
    _TOLERANCE_CSS = _TOLERANCE_MM * 96 / 25.4  # ≈ 5.7 CSS px

    def _find_payment_slip_rect(self, reader):
        """Return the QR slip clip rect from whichever page carries it.

        The insights page is appended *after* the dedicated payment page, so
        the slip is not necessarily on the last page; locate it by scanning.
        """
        for page in reader.pages:
            rect = _find_qr_clip_rect(page)
            if rect is not None:
                return rect
        return None

    @pytest.mark.slow
    def test_inline_qr_is_106mm_high(self):
        """Short invoice: inline QR section must be 106 mm tall."""
        from pypdf import PdfReader

        invoice = self._invoice()
        self._make_items(invoice, 3)

        pdf = generate_pdf(invoice)
        reader = PdfReader(io.BytesIO(pdf))
        rect = _find_qr_clip_rect(reader.pages[0])

        self.assertIsNotNone(rect, "QR clip rect not found on page 0")
        _, height_css, _ = rect
        self.assertAlmostEqual(
            height_css, self._QR_HEIGHT_CSS, delta=self._TOLERANCE_CSS,
            msg=f"QR height should be ~106 mm, got {height_css * 25.4 / 96:.1f} mm",
        )

    @pytest.mark.slow
    def test_inline_qr_bottom_aligns_with_page_bottom(self):
        """Short invoice: inline QR bottom edge must reach the page bottom."""
        from pypdf import PdfReader

        invoice = self._invoice()
        self._make_items(invoice, 3)

        pdf = generate_pdf(invoice)
        reader = PdfReader(io.BytesIO(pdf))
        rect = _find_qr_clip_rect(reader.pages[0])

        self.assertIsNotNone(rect, "QR clip rect not found on page 0")
        top_y, height_css, page_h = rect
        bottom = top_y + height_css
        gap = page_h - bottom
        self.assertLessEqual(
            gap, self._TOLERANCE_CSS,
            msg=f"QR bottom is {gap * 25.4 / 96:.1f} mm from page bottom, "
                f"must be ≤ {self._TOLERANCE_MM} mm",
        )

    @pytest.mark.slow
    def test_separate_payment_qr_is_106mm_high(self):
        """Long invoice: payment page QR section must be 106 mm tall."""
        from pypdf import PdfReader

        invoice = self._invoice()
        self._make_items(invoice, 10)

        pdf = generate_pdf(invoice)
        reader = PdfReader(io.BytesIO(pdf))
        # The insights page follows the payment page, so locate the slip by
        # scanning rather than assuming a fixed page index.
        rect = self._find_payment_slip_rect(reader)

        self.assertIsNotNone(rect, "QR clip rect not found on payment page")
        _, height_css, _ = rect
        self.assertAlmostEqual(
            height_css, self._QR_HEIGHT_CSS, delta=self._TOLERANCE_CSS,
            msg=f"QR height should be ~106 mm, got {height_css * 25.4 / 96:.1f} mm",
        )

    @pytest.mark.slow
    def test_separate_payment_qr_bottom_aligns_with_page_bottom(self):
        """Long invoice: payment page QR bottom edge must reach page bottom."""
        from pypdf import PdfReader

        invoice = self._invoice()
        self._make_items(invoice, 10)

        pdf = generate_pdf(invoice)
        reader = PdfReader(io.BytesIO(pdf))
        # The insights page follows the payment page, so locate the slip by
        # scanning rather than assuming a fixed page index.
        rect = self._find_payment_slip_rect(reader)

        self.assertIsNotNone(rect, "QR clip rect not found on payment page")
        top_y, height_css, page_h = rect
        bottom = top_y + height_css
        gap = page_h - bottom
        self.assertLessEqual(
            gap, self._TOLERANCE_CSS,
            msg=f"QR bottom is {gap * 25.4 / 96:.1f} mm from page bottom, "
                f"must be ≤ {self._TOLERANCE_MM} mm",
        )

    @pytest.mark.slow
    def test_qr_clip_rect_not_found_on_insights_page(self):
        """Insights page must not contain a QR clip rect."""
        from pypdf import PdfReader

        invoice = self._invoice()
        self._make_items(invoice, 3)

        pdf = generate_pdf(invoice)
        reader = PdfReader(io.BytesIO(pdf))
        # 2-page inline QR: page 0 = invoice, page 1 = insights
        rect = _find_qr_clip_rect(reader.pages[1])

        self.assertIsNone(rect, "Insights page should not have a QR clip rect")

    # A description long enough to wrap onto three lines in the 48% column.
    _WRAPPING_DESC = (
        "Solar energy local consumption tariff for the shared photovoltaic "
        "installation on the rooftop including winter reserve adjustment"
    )

    def _make_wrapping_items(self, invoice, count):
        for i in range(count):
            InvoiceItem.objects.create(
                invoice=invoice, item_type=InvoiceItem.ItemType.LOCAL_ENERGY,
                tariff_category=TariffCategory.ENERGY,
                description=f"{self._WRAPPING_DESC} {i}",
                quantity_kwh=Decimal("10.00"), unit="kWh",
                unit_price_chf=Decimal("0.12"), total_chf=Decimal("1.20"),
            )

    @pytest.mark.slow
    def test_wrapping_descriptions_do_not_duplicate_qr(self):
        """Regression: wrapping rows that overflow the inline estimate must
        not render the payment slip on more than one page.  The fast estimate
        still flags these as inline, so the render-time guard must downgrade
        them to the dedicated payment page (exactly one slip)."""
        invoice = self._invoice()
        self._make_wrapping_items(invoice, 9)

        # The estimate (pre-filter) thinks this fits inline ...
        self.assertTrue(_build_template_context(invoice)["inline_qr_payment"])

        pdf = generate_pdf(invoice)

        # ... but the real layout must carry a single slip.
        self.assertEqual(
            _count_qr_slips(pdf), 1,
            "QR-Rechnung must appear on exactly one page even when line "
            "items wrap and overflow the inline height estimate",
        )

    @pytest.mark.slow
    def test_many_rows_render_single_qr_on_payment_page(self):
        """A long invoice (dedicated payment page) must carry exactly one
        slip, flush with the bottom of its page."""
        from pypdf import PdfReader

        invoice = self._invoice()
        self._make_items(invoice, 30)

        pdf = generate_pdf(invoice)

        self.assertEqual(_count_qr_slips(pdf), 1)
        reader = PdfReader(io.BytesIO(pdf))
        rect = self._find_payment_slip_rect(reader)
        self.assertIsNotNone(rect, "Slip must be on the payment page")
        top_y, height_css, page_h = rect
        self.assertLessEqual(
            page_h - (top_y + height_css), self._TOLERANCE_CSS,
            msg="Slip on the payment page must be bottom-aligned",
        )


@pytest.mark.slow
class PdfLabelLayoutTests(SimpleTestCase):
    def _pages(self, template, context):
        from django.template.loader import render_to_string
        from weasyprint import HTML

        return HTML(string=render_to_string(template, context)).render().pages

    def _text(self, box):
        return " ".join(b.text for b in box.descendants() if hasattr(b, "text"))

    def _assert_text_fits(self, container):
        left = container.content_box_x()
        right = left + container.width
        for box in container.descendants():
            if hasattr(box, "text"):
                self.assertGreaterEqual(box.position_x, left - 0.1, box.text)
                self.assertLessEqual(box.position_x + box.width, right + 0.1, box.text)

    def _assert_chf_columns(self, block):
        currencies = [box for box in _boxes_with_class(block, "currency") if hasattr(box, "text")]
        amounts = [box for box in _boxes_with_class(block, "numeric") if hasattr(box, "text")]
        self.assertGreaterEqual(len(currencies), 2)
        self.assertEqual(len(currencies), len(amounts))
        right = amounts[0].position_x + amounts[0].width
        for currency, amount in zip(currencies, amounts, strict=True):
            self.assertEqual(currency.text, "CHF")
            self.assertAlmostEqual(currency.position_x, currencies[0].position_x, delta=0.1)
            self.assertLess(currency.position_x + currency.width, amount.position_x)
            self.assertAlmostEqual(amount.position_x + amount.width, right, delta=0.1)
            self.assertEqual(amount.style["font_size"], amounts[0].style["font_size"])
            self.assertIn("tabular-nums", amount.style["font_variant_numeric"])

    def test_invoice_and_credit_totals_align_with_their_breakdown(self):
        for template, context, block in (
            (TEMPLATE_NAME, build_sample_invoice_context(), "totals"),
            ("invoices/credit_note_pdf.html", build_sample_credit_note_context(), "credit-totals"),
        ):
            with self.subTest(template=template):
                page = self._pages(template, context)[0]
                totals = _boxes_with_class(page._page_box, block)[0]
                self._assert_text_fits(totals)
                self._assert_chf_columns(totals)

    def _assert_print_layout(self, pages):
        from weasyprint.formatting_structure.boxes import TableCellBox

        # WeasyPrint reports computed font sizes in CSS pixels (96 px per 72 pt).
        for page in pages:
            for box in page._page_box.descendants():
                if isinstance(box, TableCellBox):
                    self._assert_text_fits(box)
                elif hasattr(box, "text") and box.text.strip():
                    self.assertGreaterEqual(box.style["font_size"], 7.5 * 96 / 72, box.text)

    def test_contract_caption_size_and_rate_fit(self):
        from .contract_pdf import CONTRACT_TEMPLATE_NAME
        from .contract_translations import CONTRACT_TRANSLATIONS
        from .template_context import build_sample_contract_context

        for lang, tr in CONTRACT_TRANSLATIONS.items():
            with self.subTest(lang=lang):
                context = build_sample_contract_context()
                retention = zip(tr["privacy_retention_categories"], tr["privacy_retention_periods"], strict=True)
                context.update(lang=lang, tariff_pct_line=None, tariff_rule=tr["clause_tariff_rule_flat"])
                context["tr"] = dict(tr, payment_terms_unit=tr["payment_terms_unit_pl"], privacy_retention_rows=retention)
                row = context["local_tariff_rows"][0]
                row.update(unit=tr["tariff_rp_unit"], rate_note=tr["tariff_dynamic_average_note"])
                flat = dict(row, name="Solar" * 24, pct=None, rate_description=tr["tariff_flat"], rate_note="")
                context["local_tariff_rows"].insert(0, flat)
                pages = self._pages(CONTRACT_TEMPLATE_NAME, context)
                self._assert_print_layout(pages)
                card = _boxes_with_class(pages[0]._page_box, "tariff-card")[0]
                self._assert_text_fits(card)
                self.assertIn(flat["name"], "".join(self._text(card).split()))
                amount = _boxes_with_class(card, "amount")[0]
                self.assertEqual(len(amount.children), 1, "The rate and its unit must share a line")
                self.assertEqual(self._text(amount).split(), [flat["rate_rp"], flat["unit"]])
                text = " ".join(self._text(page._page_box) for page in pages)
                self.assertIn("".join(row["rate_note"].split()), "".join(text.split()))

    def test_tariff_overview_caption_size_and_wrapping(self):
        from .tariff_overview import TARIFF_OVERVIEW_TEMPLATE
        from .tariff_overview_translations import TARIFF_OVERVIEW_TRANSLATIONS

        for lang, tr in TARIFF_OVERVIEW_TRANSLATIONS.items():
            with self.subTest(lang=lang):
                tariff = {
                    "name": "Solar" * 24, "is_current": True,
                    "notes": "Sonnenhof " + "A" * 120,  # Unbroken product reference.
                    "billing_mode_label": tr["billing_modes"]["percentage_of_energy"],
                    "validity": tr["valid_open"].format(date="01.01.2026"),
                    "inline_price": {
                        "label": f"80.00\u00a0% × 22.50 {tr['unit_rp']}", "footnote_index": 1,
                        "recurrence": "06:00–22:00",
                        "amount": "18.00", "unit": tr["unit_rp"],
                    },
                }
                price = tariff["inline_price"]
                bands = dict(tariff, inline_price=None, notes="", price_rows=[
                    dict(price, label="Peak" * 24),
                    dict(price, label="Off-peak", recurrence="22:00–06:00"),
                ])
                pages = self._pages(TARIFF_OVERVIEW_TEMPLATE, {
                    "zev": {"name": "Sonnenhof", "invoice_language": lang},
                    "tr": tr, "scope": "all", "as_of_display": "01.06.2026",
                    "vat_display": tr["vat_inclusive"], "vat_note": tr["vat_note_inclusive"],
                    "groups": [{"label": INVOICE_TRANSLATIONS[lang]["cat_energy"], "tariffs": [tariff, bands]}],
                    "footnotes": [(1, tr["footnote_dynamic_average"])],
                })
                self.assertEqual(len(pages), 1)
                self._assert_print_layout(pages)
                first = pages[0]._page_box
                self.assertTrue(_boxes_with_class(first, "footnote-marker"))
                label = _boxes_with_class(first, "inline-price-label")[0]
                self.assertEqual(len(label.children), 1, "The short formula and its marker should share a line")
                self.assertIn(price["label"], self._text(label))
                text = "".join(self._text(first).split())
                self.assertIn("".join(tr["footnote_dynamic_average"].split()), text)
                self.assertIn("A" * 120, text)
                self._assert_text_fits(_boxes_with_class(first, "overview-page")[0])
                schedules = [b for b in _boxes_with_class(first, "price-recurrence") if hasattr(b, "text")]
                self.assertEqual([b.text for b in schedules], ["06:00–22:00", "06:00–22:00", "22:00–06:00"])
                unit = next(b for b in _boxes_with_class(first, "numeric") if getattr(b, "text", "") == price["unit"])
                for schedule in schedules:
                    self.assertAlmostEqual(schedule.style["font_size"], 8.2 * 96 / 72)
                    self.assertEqual(schedule.style["color"], unit.style["color"])

    def test_overview_keeps_notes_and_bands_with_their_tariff(self):
        from .tariff_overview import TARIFF_OVERVIEW_TEMPLATE
        from .tariff_overview_translations import TARIFF_OVERVIEW_TRANSLATIONS

        tariffs = [{
            "name": f"Solar {i:02}", "notes": f"Reference {i:02}", "is_current": True,
            "price_rows": [{"label": f"Peak {i:02}"}, {"label": f"Off-peak {i:02}"}],
        } for i in range(24)]
        pages = self._pages(TARIFF_OVERVIEW_TEMPLATE, {
            "zev": {"name": "Sonnenhof"}, "tr": TARIFF_OVERVIEW_TRANSLATIONS["en"],
            "groups": [{"label": "Energy", "tariffs": tariffs}],
        })
        self.assertGreater(len(pages), 1)
        texts = [self._text(page._page_box) for page in pages]
        for tariff in tariffs:
            [text] = [page for page in texts if tariff["name"] in page]
            self.assertIn(tariff["notes"], text)
            for band in tariff["price_rows"]:
                self.assertIn(band["label"], text)

    def test_savings_labels_leave_room_for_the_whole_chf_value(self):
        for lang, tr in INVOICE_TRANSLATIONS.items():
            with self.subTest(lang=lang):
                context = build_sample_invoice_context()
                context["invoice"].zev.invoice_language = lang
                context["tr"] = tr
                savings = context["savings_data"]
                savings.update(local_chf="12345.67", hypothetical_chf="14691.35", saved_chf="2345.68")
                page = self._pages("invoices/invoice_pdf.html", context)[0]
                card = _boxes_with_class(page._page_box, "amount-card")[0]
                self._assert_text_fits(card)
                self._assert_chf_columns(card)
                rows = _boxes_with_class(card, "savings-row")
                self.assertEqual(len(rows), 3)
                for row, key in zip(rows, ("local_chf", "hypothetical_chf", "saved_chf"), strict=True):
                    lines = [box for box in _boxes_with_class(row, "savings-label") if hasattr(box, "text")]
                    self.assertIn(f"CHF {savings[key]}", self._text(row))
                    self.assertEqual(len(lines), 1, key)
                    currency = next(box for box in _boxes_with_class(row, "currency") if hasattr(box, "text"))
                    self.assertLessEqual(lines[0].position_x + lines[0].width, currency.position_x)

    def test_long_invoice_keeps_identifiers_in_running_margins_and_amounts_in_card(self):
        context = build_sample_invoice_context()
        context["zev"].name = ("Energiegenossenschaft Sonnenhof am Zürichsee " * 5)[:200]
        context["qr_svg"] = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 210 106"></svg>'
        context["tr"] = dict(context["tr"], savings_grid_label="Cost of the same energy from the grid")
        context["savings_data"].update(local_kwh="99999999.99", hypothetical_chf="1234567.89")
        pages = self._pages(TEMPLATE_NAME, context)
        first = pages[0]._page_box
        card = _boxes_with_class(first, "amount-card")[0]
        self._assert_text_fits(card)
        self.assertIn("99999999.99 kWh", self._text(card))
        self.assertIn("CHF 1234567.89", self._text(card))
        issuer = _boxes_with_class(first, "company-name")[0]
        self.assertEqual(self._text(issuer), context["zev"].name)
        footer = _boxes_with_class(first, "page-meta--footer")[0]
        header = _boxes_with_class(pages[1]._page_box, "page-meta--header")[0]
        self.assertGreaterEqual(footer.position_y, pages[0].height - first.margin_bottom)
        self.assertLessEqual(footer.position_y + footer.height, pages[0].height)
        self.assertGreaterEqual(header.position_y, 0)
        self.assertLessEqual(header.position_y + header.height, pages[1]._page_box.margin_top)
        for meta in (header, footer):
            self.assertIn(context["invoice"].invoice_number, self._text(meta))

    def test_tax_headings_wrap_between_words(self):
        from .financial_summary import FINANCIAL_SUMMARY_TRANSLATIONS

        for lang in ("de", "fr"):
            with self.subTest(lang=lang):
                tr = FINANCIAL_SUMMARY_TRANSLATIONS[lang]
                context = build_sample_invoice_context()
                amounts = dict.fromkeys(("local_sold", "local_consumed", "net_local", "feed_in", "total"), "1234.56")
                context.update(
                    lang=lang, tr=tr, has_data=True, year=2026,
                    monthly_rows=[dict(amounts, month=m) for m in tr["months"]],
                )
                page = self._pages("invoices/financial_summary_pdf.html", context)[0]
                table = _boxes_with_class(page._page_box, "doc-table")[0]
                headings = self._text(next(b for b in table.descendants() if b.element_tag == "thead"))
                for key in ("net_local", "feed_in"):
                    self.assertIn(tr[key].upper(), headings)

    def test_percentage_tiles_leave_only_the_nonbreaking_space_before_the_sign(self):
        for template, context in (
            (TEMPLATE_NAME, build_sample_invoice_context()),
            ("invoices/annual_statement_pdf.html", build_sample_annual_statement_context()),
        ):
            with self.subTest(template=template):
                pages = self._pages(template, context)
                units = [
                    unit for page in pages
                    for unit in _boxes_with_class(page._page_box, "kpi-unit")
                    if unit.element.text == "%" and not hasattr(unit, "text")
                ]
                self.assertEqual(len(units), 1)
                self.assertEqual(units[0].margin_left, 0)

    def test_annual_statement_distinguishes_zero_share_from_missing_data(self):
        from django.template.loader import render_to_string

        from .annual_statement import ANNUAL_TRANSLATIONS

        context = build_sample_annual_statement_context()
        context.update(lang="de", tr=ANNUAL_TRANSLATIONS["de"])
        context["monthly_data"][0]["self_sufficiency_pct"] = 0
        context["monthly_data"][1]["self_sufficiency_pct"] = None
        html = unescape(render_to_string("invoices/annual_statement_pdf.html", context))
        self.assertIn('<td class="numeric">0\u00a0%</td>', html)
        self.assertIn('\u00a0<span class="kpi-unit kpi-unit--percent">%</span>', html)
        self.assertIn('<td class="numeric">—</td>', html)
        self.assertIn("MWST", html)

    def test_annual_statement_tables_fit_before_the_footer_on_their_own_pages(self):
        from .annual_statement import ANNUAL_TRANSLATIONS, _build_monthly_chart_svg

        for lang, tr in ANNUAL_TRANSLATIONS.items():
            with self.subTest(lang=lang):
                context = build_sample_annual_statement_context()
                context["totals"]["total_consumed_kwh"] = "99999999.99"
                context.update(lang=lang, tr=tr)
                for row, month in zip(context["monthly_data"], tr["months"], strict=True):
                    row["month_label"] = month
                context["monthly_chart_svg"] = _build_monthly_chart_svg(context["monthly_data"], tr)
                pages = self._pages("invoices/annual_statement_pdf.html", context)
                self.assertEqual(len(pages), 2)
                cards = _boxes_with_class(pages[0]._page_box, "kpi-card")
                self.assertEqual(len(cards), 4)
                for card in cards:
                    self._assert_text_fits(card)
                self.assertTrue(_boxes_with_class(pages[1]._page_box, "statement-ledger"))
                for page in pages:
                    body = _boxes_with_class(page._page_box, "statement-page")[0]
                    table = _boxes_with_class(page._page_box, "doc-table")[0]
                    footer = _boxes_with_class(page._page_box, "page-meta--footer")[0]
                    self.assertGreaterEqual(table.position_x, body.content_box_x())
                    self.assertLessEqual(table.position_x + table.width, body.content_box_x() + body.width + 0.1)
                    self.assertGreaterEqual(footer.position_y, page.height - page._page_box.margin_bottom)
                    self.assertLessEqual(table.position_y + table.height, footer.position_y + 0.1)
                    self.assertLessEqual(footer.position_y + footer.height, page.height + 0.1)


class TranslationParityTests(TestCase):
    def test_all_locales_have_identical_keys_with_nonempty_values(self):
        locales = list(INVOICE_TRANSLATIONS.values())
        key_sets = [sorted(d.keys()) for d in locales]
        self.assertEqual(len(set(map(tuple, key_sets))), 1, "All locales must define the same keys")
        for locale_name, keys in zip(INVOICE_TRANSLATIONS.keys(), key_sets):
            for key in keys:
                val = INVOICE_TRANSLATIONS[locale_name][key]
                if isinstance(val, dict):
                    for sub_key, sub_val in val.items():
                        self.assertIsInstance(sub_val, str, f"{locale_name}.{key}.{sub_key} must be a string")
                        self.assertTrue(sub_val.strip(), f"{locale_name}.{key}.{sub_key} must be non-empty")
                    continue
                self.assertIsInstance(val, str, f"{locale_name}.{key} must be a string")
                self.assertTrue(val.strip(), f"{locale_name}.{key} must be non-empty")

    def test_all_locales_have_identical_status_values_keys(self):
        key_sets = {
            tuple(sorted(d["status_values"].keys()))
            for d in INVOICE_TRANSLATIONS.values()
        }
        self.assertEqual(len(key_sets), 1, "All locales must define the same status_values keys")


class PaletteConsistencyTests(TestCase):
    """Python chart palette constants must match the CSS :root custom properties."""

    # Expected mappings: Python constant → CSS variable name → hex value
    _MAPPINGS = {
        "_CHART_INK": "#0f172a",     # --ink
        "_CHART_MUTED": "#64748b",   # --muted
        "_CHART_LABEL": "#334155",   # --ink-soft
        "_CHART_BG": "#fbfcfb",      # --chart-surface
    }

    def test_chart_constants_match_css_variables(self):
        actual = {
            "_CHART_INK": _CHART_INK,
            "_CHART_MUTED": _CHART_MUTED,
            "_CHART_LABEL": _CHART_LABEL,
            "_CHART_BG": _CHART_BG,
        }
        for name, expected_hex in self._MAPPINGS.items():
            self.assertEqual(
                actual[name], expected_hex,
                f"{name} = {actual[name]} does not match expected {expected_hex}",
            )


class StatusTranslationTests(TestCase):
    """Status pill must use translated status, not Django's English get_status_display."""

    def test_status_display_is_translated_in_context(self):
        """_build_template_context includes a translated status_display key."""
        owner = User.objects.create_user(
            username="status_owner",
            password="pass1234",
            role=UserRole.USER,
        )
        zev = create_managed_zev(
            name="Status ZEV",
            owner=owner,
            zev_type="vzev",
            start_date=date(2026, 1, 1),
            billing_interval="monthly",
            invoice_prefix="S",
            invoice_language="de",
        )
        participant = Participant.objects.create(
            zev=zev,
            first_name="Alice",
            last_name="Muster",
            email="alice@example.com",
            address_line1="Musterweg 3",
            postal_code="3000",
            city="Bern",
            valid_from=date(2026, 1, 1),
        )
        invoice = Invoice.objects.create(
            invoice_number="S-00001",
            zev=zev,
            participant=participant,
            period_start=date(2025, 1, 1),
            period_end=date(2025, 3, 31),
            status="sent",
        )
        ctx = _build_template_context(invoice)

        # Must have a status_display key that is not the English label
        self.assertIn("status_display", ctx)
        self.assertNotEqual(ctx["status_display"], "Sent",
                            "status_display should be translated, not English")
        self.assertEqual(ctx["status_display"], "Versendet")

    def _invoice(self, status, language="de"):
        owner = User.objects.create_user(
            username=f"marking_owner_{status}_{language}", password="pass1234", role=UserRole.USER,
        )
        zev = create_managed_zev(
            name="Marking ZEV", owner=owner, zev_type="vzev", start_date=date(2026, 1, 1),
            billing_interval="monthly", invoice_prefix="M", invoice_language=language,
        )
        participant = Participant.objects.create(
            zev=zev, first_name="Alice", last_name="Muster", email="alice@example.com",
            address_line1="Musterweg 3", postal_code="3000", city="Bern", valid_from=date(2026, 1, 1),
        )
        return Invoice.objects.create(
            invoice_number="M-00001", zev=zev, participant=participant,
            period_start=date(2025, 1, 1), period_end=date(2025, 3, 31), status=status,
        )

    def test_ordinary_issued_invoice_has_no_marking_or_status_line(self):
        for status in ("approved", "sent", "paid"):
            with self.subTest(status=status):
                invoice = self._invoice(status)
                ctx = _build_template_context(invoice)
                self.assertIsNone(ctx["document_marking"])
                html = _render_template(TEMPLATE_NAME, ctx)
                self.assertNotIn('class="document-status"', html)
                self.assertNotIn('class="document-marking', html)
                self.assertNotIn("Status:", html)

    def test_draft_and_cancelled_documents_carry_a_plain_marking(self):
        expected = {
            ("draft", "de"): "Entwurf", ("cancelled", "de"): "Storniert",
            ("draft", "fr"): "Brouillon", ("cancelled", "fr"): "Annulée",
            ("draft", "it"): "Bozza", ("cancelled", "it"): "Annullata",
            ("draft", "en"): "Draft", ("cancelled", "en"): "Cancelled",
        }
        for (status, language), label in expected.items():
            with self.subTest(status=status, language=language):
                invoice = self._invoice(status, language)
                ctx = _build_template_context(invoice)
                self.assertEqual(ctx["document_marking"], {"kind": status, "label": label})
                html = _render_template(TEMPLATE_NAME, ctx)
                self.assertIn(f'document-marking document-marking-{status}">{label}<', html)



class PeriodParticipantStatsTests(TestCase):
    """``_compute_period_participant_stats`` attributes readings per timestamp
    (ADR 0013) and must not double-count readings across assignments."""

    PERIOD_START = date(2026, 1, 1)
    PERIOD_END = date(2026, 1, 31)

    def setUp(self):
        self.zev = create_managed_zev(
            name="Stats ZEV",
            owner=User.objects.create_user(
                username="stats_owner", password="pass1234", role=UserRole.USER),
            zev_type="vzev",
            start_date=self.PERIOD_START,
            billing_interval="monthly",
            invoice_prefix="ST",
        )
        self.zev.refresh_from_db()

    def _reading(self, metering_point, day, kwh):
        return MeterReading.objects.create(
            metering_point=metering_point,
            timestamp=datetime(day.year, day.month, day.day, 12, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal(kwh),
            direction=ReadingDirection.IN,
        )

    def _stats(self):
        from .pdf_stats import _compute_period_participant_stats
        invoice = Invoice.objects.create(
            invoice_number=f"ST-{Invoice.objects.count() + 1:05d}",
            zev=self.zev,
            participant=self.participant,
            period_start=self.PERIOD_START,
            period_end=self.PERIOD_END,
            status=InvoiceStatus.DRAFT,
        )
        return _compute_period_participant_stats(invoice)

    def test_mid_period_transfer_is_attributed_per_reading(self):
        """A metering point handed over mid-period attributes each reading to
        its holder without double-counting (join fan-out regression)."""
        alice = make_named_participant(self.zev, "Alice Muster", self.PERIOD_START, date(2026, 1, 15))
        bob = make_named_participant(self.zev, "Bob Beispiel", date(2026, 1, 16))
        self.participant = alice
        metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=alice,
            valid_from=self.PERIOD_START, valid_to=date(2026, 1, 15))
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=bob,
            valid_from=date(2026, 1, 16), valid_to=None)
        self._reading(metering_point, date(2026, 1, 5), "4")
        self._reading(metering_point, date(2026, 1, 20), "6")

        _, stats = self._stats()
        by_name = {s["participant_name"]: s for s in stats}

        assert by_name["Alice Muster"]["total_consumed_kwh"] == 4.0
        assert by_name["Bob Beispiel"]["total_consumed_kwh"] == 6.0

    def test_an_organisation_goes_by_its_own_name(self):
        """Not by its contact person, and not blank without one."""
        self.participant = Participant.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Soleil SA",
            first_name="Rita", last_name="Kontakt", valid_from=self.PERIOD_START)
        metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=self.participant, valid_from=self.PERIOD_START)
        self._reading(metering_point, date(2026, 1, 5), "4")

        _, stats = self._stats()

        assert [s["participant_name"] for s in stats] == ["Soleil SA"]

    def test_readings_in_an_assignment_gap_appear_in_no_participants_stats(self):
        alice = make_named_participant(self.zev, "Alice Muster", self.PERIOD_START, date(2026, 1, 10))
        bob = make_named_participant(self.zev, "Bob Beispiel", date(2026, 1, 20))
        self.participant = alice
        metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=alice,
            valid_from=self.PERIOD_START, valid_to=date(2026, 1, 10))
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=bob,
            valid_from=date(2026, 1, 20), valid_to=None)
        self._reading(metering_point, date(2026, 1, 5), "2")
        self._reading(metering_point, date(2026, 1, 15), "3")  # gap

        _, stats = self._stats()
        by_name = {s["participant_name"]: s for s in stats}

        # The gap reading never lands on anyone.
        assert by_name["Alice Muster"]["total_consumed_kwh"] == 2.0
        assert "Bob Beispiel" not in by_name

    def test_a_holder_who_left_the_zev_keeps_their_name_in_the_period_stats(self):
        """The stats are a historical document: a participant who held a meter
        during the billed period but has since left the ZEV must still be
        named — the lookup is keyed off the assignment windows, not the
        current participant list."""
        alice = make_named_participant(self.zev, "Alice Muster", self.PERIOD_START)
        bob = make_named_participant(self.zev, "Bob Beispiel", self.PERIOD_START)
        self.participant = bob
        metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=alice,
            valid_from=self.PERIOD_START, valid_to=date(2026, 1, 15))
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=bob,
            valid_from=date(2026, 1, 16), valid_to=None)
        self._reading(metering_point, date(2026, 1, 5), "4")
        self._reading(metering_point, date(2026, 1, 20), "6")

        # Alice leaves the ZEV after the period: her assignments stay with the
        # metering point, but she is no longer in zev.participants.
        other_zev = create_managed_zev(
            name="Other ZEV",
            owner=User.objects.create_user(
                username="other_owner", password="pass1234", role=UserRole.USER),
            zev_type="vzev",
            start_date=self.PERIOD_START,
            billing_interval="monthly",
            invoice_prefix="OT",
        )
        alice.zev = other_zev
        alice.save()

        _, stats = self._stats()
        by_id = {s["participant_id"]: s for s in stats}

        assert by_id[str(alice.id)]["participant_name"] == "Alice Muster"
        assert by_id[str(alice.id)]["total_consumed_kwh"] == 4.0
        assert by_id[str(bob.id)]["participant_name"] == "Bob Beispiel"

    def test_stats_reconcile_with_the_engine_for_full_period_assignments(self):
        """For unchanged data the PDF stats split matches the billed invoice
        totals exactly."""
        from .engine import generate_invoice
        alice = make_named_participant(self.zev, "Alice Muster", self.PERIOD_START)
        self.participant = alice
        metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=metering_point, participant=alice,
            valid_from=self.PERIOD_START, valid_to=None)
        for day in (5, 15, 25):
            self._reading(metering_point, date(2026, 1, day), "2")

        invoice = generate_invoice(alice, self.PERIOD_START, self.PERIOD_END)
        _, stats = self._stats()
        row = next(s for s in stats if s["participant_name"] == "Alice Muster")

        assert float(invoice.total_local_kwh) == row["from_zev_kwh"]
        assert float(invoice.total_grid_kwh) == row["from_grid_kwh"]


class SaveInvoicePdfConcurrencyTests(TestCase):
    """PDF rendering outlives the ORM instance that started it.

    ``save_invoice_pdf`` must only write back ``pdf_file``: a concurrent
    workflow transition must survive the save, and a concurrent delete must
    not resurrect the row. ``generate_pdf`` is stubbed with a side effect
    that performs the concurrent change, reproducing the interleaving
    without threads.
    """

    def setUp(self):
        self.owner = User.objects.create_user(
            username="pdf_race_owner",
            password="pass1234",
            role=UserRole.USER,
        )
        self.zev = create_managed_zev(
            name="Race ZEV",
            owner=self.owner,
            zev_type="vzev",
            start_date=date(2026, 1, 1),
            billing_interval="monthly",
            invoice_prefix="R",
        )
        self.participant = Participant.objects.create(
            zev=self.zev,
            first_name="Alice",
            last_name="Muster",
            email="alice@example.com",
            valid_from=date(2026, 1, 1),
        )

    def _invoice(self, number="R-00001"):
        invoice = Invoice.objects.create(
            invoice_number=number,
            zev=self.zev,
            participant=self.participant,
            period_start=date(2026, 1, 1),
            period_end=date(2026, 1, 31),
            total_chf=Decimal("42.00"),
        )
        InvoiceItem.objects.create(
            invoice=invoice,
            item_type=InvoiceItem.ItemType.FEE,
            description="Base fee",
            total_chf=Decimal("42.00"),
        )
        return invoice

    def test_concurrent_approval_survives_pdf_save(self):
        from django.utils import timezone as djtimezone

        from .models import InvoiceStatus
        from .pdf import save_invoice_pdf

        invoice = self._invoice()
        stale = Invoice.objects.get(pk=invoice.pk)

        def _approve_mid_render(inv, period_context=None):
            Invoice.objects.filter(pk=invoice.pk).update(
                status=InvoiceStatus.APPROVED, updated_at=djtimezone.now(),
            )
            return b"%PDF-1.4 concurrent-approval"

        with patch("invoices.pdf.generate_pdf", side_effect=_approve_mid_render):
            save_invoice_pdf(stale)

        fresh = Invoice.objects.get(pk=invoice.pk)
        self.assertEqual(fresh.status, InvoiceStatus.APPROVED)
        self.assertTrue(bool(fresh.pdf_file))
        self.assertEqual(fresh.items.count(), 1)

    def test_concurrent_delete_does_not_resurrect_invoice(self):
        from .pdf import save_invoice_pdf

        invoice = self._invoice()
        invoice_id = invoice.pk
        stale = Invoice.objects.get(pk=invoice_id)

        def _delete_mid_render(inv, period_context=None):
            Invoice.objects.get(pk=invoice_id).delete()
            return b"%PDF-1.4 concurrent-delete"

        with patch("invoices.pdf.generate_pdf", side_effect=_delete_mid_render):
            with self.assertRaises(Invoice.DoesNotExist):
                save_invoice_pdf(stale)

        self.assertFalse(Invoice.objects.filter(pk=invoice_id).exists())
        self.assertEqual(InvoiceItem.objects.filter(invoice_id=invoice_id).count(), 0)

    def test_failed_database_update_removes_just_written_file(self):
        from django.db import DatabaseError

        from .pdf import save_invoice_pdf

        invoice = self._invoice()
        stale = Invoice.objects.get(pk=invoice.pk)

        with (
            patch("invoices.pdf.generate_pdf", return_value=b"%PDF-1.4 update-failure"),
            patch(
                "django.db.models.query.QuerySet.update",
                side_effect=DatabaseError("store unavailable"),
            ),
        ):
            with self.assertRaises(DatabaseError):
                save_invoice_pdf(stale)

        self.assertFalse(stale.pdf_file.storage.exists(stale.pdf_file.name))

    def test_cleanup_failure_preserves_original_delete_error(self):
        from .pdf import save_invoice_pdf

        invoice = self._invoice()
        invoice_id = invoice.pk
        stale = Invoice.objects.get(pk=invoice_id)

        def _delete_mid_render(inv, period_context=None):
            Invoice.objects.get(pk=invoice_id).delete()
            return b"%PDF-1.4 concurrent-delete"

        with (
            patch("invoices.pdf.generate_pdf", side_effect=_delete_mid_render),
            patch.object(
                stale.pdf_file.storage, "delete", side_effect=OSError("disk gone"),
            ),
        ):
            with self.assertRaises(Invoice.DoesNotExist):
                save_invoice_pdf(stale)

        self.assertFalse(Invoice.objects.filter(pk=invoice_id).exists())
