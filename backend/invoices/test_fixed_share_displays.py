"""Daily means, printed documents, charts and yearly reports for fixed-share local energy."""
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils.html import escape

from accounts.models import VatRate
from allocation.validity import period_window
from feasibility.prefill import _internal_energy_price
from inbox.issuing import summary_participant_ids
from invoices.annual_statement import compute_savings
from invoices.contract_pdf import _build_contract_context, _build_local_tariff_display, _render_contract_html
from invoices.contract_translations import CONTRACT_TRANSLATIONS
from invoices.engine import generate_invoice
from invoices.financial_summary import generate_financial_summary_pdf
from invoices.models import InvoiceStatus
from invoices.pdf import _build_template_context as invoice_context
from invoices.pdf_stats import _build_savings_data
from invoices.tariff_overview import _build_template_context
from invoices.tariff_pricing import fixed_share_label
from invoices.tariff_progression import build_progression
from tariffs.display_pricing import build_tariff_display_summaries
from tariffs.models import EnergyType, Tariff, TariffCategory
from testing import factories
from testing.helpers import clear_vat_rates
from zev.models import VatMode

from .test_dynamic_pricing import dynamic_tariff, make_source, store
from .test_fixed_share import END, JAN, TS, WEEK, fixed, inputs, meter, priced_item, trade

pytestmark = pytest.mark.django_db


def test_display_requires_a_complete_day_and_floors_each_slot(zev):
    zev.invoice_language = "en"
    zev.save()
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(zev, source, energy_type=EnergyType.FEED_IN)
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".1")
    fixed(zev, local_zero_floor=True)
    start, _ = period_window(JAN, JAN)
    store(source, start, "-.3", minutes=720)

    def progression():
        return build_progression(zev, zev.tariffs.prefetch_related("periods"), "local", date_from=JAN, date_to=JAN)

    assert progression()["intervals"][0]["slots"] == []
    assert "Daily mean unavailable" in str(_build_template_context(zev, JAN, "valid"))
    store(source, start + timedelta(hours=12), ".3", minutes=720)
    assert progression()["intervals"][0]["slots"][0]["net"] == "0.10000"
    assert _internal_energy_price(zev, JAN) == Decimal(".1")
    row = _build_local_tariff_display(zev, CONTRACT_TRANSLATIONS["en"], "dd.MM.yyyy", JAN)[0]
    assert "minimum 0" in row["rate_description"] and row["rate_rp"] == "10.000"
    assert "Producer share" in str(_build_template_context(zev, JAN, "valid"))


def test_displays_cap_each_slot_before_averaging(zev):
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(zev, source, energy_type=EnergyType.FEED_IN)
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".1")
    fixed(zev, grid_price_cap_percent=Decimal("100"))
    start, _ = period_window(JAN, JAN)
    store(source, start, "-.3", minutes=720)
    store(source, start + timedelta(hours=12), ".3", minutes=720)
    # -0.1 and 0.2 capped to 0.1. Capping the mean of 0.05 would change nothing.
    assert _internal_energy_price(zev, JAN) == 0
    chart = build_progression(zev, zev.tariffs.prefetch_related("periods"), "local", date_from=JAN, date_to=JAN)
    assert Decimal(chart["intervals"][0]["slots"][0]["net"]) == 0


@pytest.mark.parametrize("floor", [False, True])
def test_summary_direction_and_recipients_survive_negative_or_zero_prices(zev, floor):
    clear_vat_rates()
    VatRate.objects.create(valid_from=JAN, rate=Decimal(".081"))
    zev.invoice_language = "en"
    zev.vat_mode = VatMode.REGISTERED
    zev.vat_number = "CHE-123.456.789 MWST"
    zev.save()
    source = make_source(tariff_type=EnergyType.FEED_IN)
    dynamic_tariff(zev, source, energy_type=EnergyType.FEED_IN)
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".1")
    fixed(zev, local_zero_floor=floor)
    start, _ = period_window(TS.date(), TS.date())
    store(source, start, "-.30", minutes=1440)
    assert _internal_energy_price(zev, TS.date()) == (0 if floor else Decimal("-.1"))
    buyer, seller = trade(zev)
    for person in (buyer, seller):
        invoice = generate_invoice(person, JAN, END)
        invoice.status = InvoiceStatus.APPROVED
        invoice.save(update_fields=["status"])
        item = invoice.items.get()
        assert item.is_local_sale == (person == seller)
        assert ("Local sale" if person == seller else "Local purchase") in item.description
        if person == seller and not floor:
            assert invoice.vat_chf == 0
            assert invoice_context(invoice)["tr"]["producer_credit"] == "Producer settlement"
        with patch("invoices.financial_summary._render_template") as render, patch("invoices.financial_summary.render_pdf"):
            generate_financial_summary_pdf(zev, person, 2026)
        report = render.call_args.args[1]
        direction = "local_sold" if person == seller else "local_consumed"
        assert report["has_data"]
        assert report["totals"][direction + "_kwh"] == "100.00"
        assert Decimal(report["totals"][direction]) == (0 if floor else -10)
        assert Decimal(report["tariff_rows"][0]["total_chf"]) == (0 if floor else -10)
    assert summary_participant_ids(zev, 2026) == {seller.pk}


@pytest.mark.parametrize("directed", [True, False])
def test_savings_exclude_sales_made_by_the_same_buyer(zev, directed):
    inputs(zev)
    fixed(zev)
    buyer, seller = trade(zev)
    meter(buyer, True, [(TS + WEEK, "50")])
    meter(seller, False, [(TS + WEEK, "50")])
    meter(buyer, False, [(TS + 2 * WEEK, "20")])
    invoice = generate_invoice(buyer, JAN, END)
    assert invoice.total_local_sold_kwh == 50 and invoice.total_local_kwh == 100
    if not directed:
        invoice.items.update(is_local_sale=None)  # billed before the direction was stored
    assert compute_savings([invoice])["local_rp"] == "17.80"
    assert _build_savings_data(invoice, {})["local_rp"] == "17.80"


@pytest.mark.parametrize("feed_in,local_chf,saved", [("0", "0.00", "10.00"), ("-.1", "-10.00", "20.00")])
def test_free_and_negative_local_energy_counts_as_savings(zev, feed_in, local_chf, saved):
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".1")
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=feed_in)
    fixed(zev, "0")
    buyer, _ = trade(zev)
    meter(buyer, False, [(TS + WEEK, "50")])
    invoice = generate_invoice(buyer, JAN, END)
    data = _build_savings_data(invoice, {})
    assert (data["local_chf"], data["saved_chf"]) == (local_chf, saved)
    assert (data["bar_pct"], data["savings_bar_pct"]) == ("0.0", "100.0")
    assert compute_savings([invoice])["saved_chf"] == saved
    invoice.items.filter(item_type="local_energy").delete()
    assert compute_savings([invoice]) is None


def test_half_up_daily_mean_matches_a_constant_invoice_rate(zev):
    factories.flat_tariff(zev, energy_type=EnergyType.GRID, price=".27601")
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=".08000")
    fixed(zev)
    buyer, _ = trade(zev)
    invoice = generate_invoice(buyer, JAN, END)
    assert _internal_energy_price(zev, JAN) == priced_item(invoice).unit_price_chf == Decimal(".17801")


@pytest.mark.parametrize("language", ["en", "fr", "it", "de"])
def test_inclusive_contract_and_overview_state_the_vat_basis(zev, language):
    zev.invoice_language = language
    zev.vat_mode = VatMode.INCLUSIVE
    zev.save()
    inputs(zev)
    fixed(zev)
    # The clause must describe the energy tariff even with another local charge.
    levy = factories.flat_tariff(zev, category=TariffCategory.LEVIES)
    Tariff.objects.filter(pk=levy.pk).update(name="A levy")
    context = _build_contract_context(factories.ParticipantFactory(zev=zev), as_of=JAN)
    terms = CONTRACT_TRANSLATIONS[language]
    assert terms["fixed_share_vat"]["inclusive"] in context["tariff_rule"]
    assert "50.00\u00a0%" in context["tariff_rule"]
    assert context["tr"]["info_tariff_text"] == terms["fixed_share_info"]
    overview = _build_template_context(zev, JAN, "valid")
    assert overview["vat_note"] == overview["tr"]["fixed_share_vat"]


@pytest.mark.parametrize("language,promise,precedence", [
    ("en", "must not exceed", "takes precedence"), ("de", "nicht übersteigen", "geht vor"),
    ("fr", "ne doit pas dépasser", "le plafond prime sur le plancher"), ("it", "non deve superare", "prevale"),
])
def test_only_an_uncapped_contract_drops_the_grid_limit(zev, language, promise, precedence):
    zev.invoice_language = language
    zev.save()
    inputs(zev)
    local = fixed(zev)
    person = factories.ParticipantFactory(zev=zev)
    terms = CONTRACT_TRANSLATIONS[language]
    promises = [escape(terms["grid_limit_clause"]), escape(terms["grid_limit_right"])]
    others = [escape(text) for text in (terms["clause_tariff_cap"], *terms["info_rights_items"])]
    uncapped = _render_contract_html(person, as_of=JAN)
    assert promise not in uncapped
    assert all(text in uncapped for text in others)
    local.grid_price_cap_percent = Decimal("80")
    local.local_zero_floor = True
    local.save()
    capped = _render_contract_html(person, as_of=JAN)
    assert "50.00\u00a0%" in capped and "80.00\u00a0%" in capped
    stored = fixed_share_label(local, language, invoice=True)
    assert "50.00%" in stored and "80.00%" in stored
    assert all(text in capped for text in [*promises, *others])
    assert escape(terms["fixed_share_info_capped"].format(cap="80.00")) in capped
    assert f"({precedence})" in capped
    local.delete()
    factories.flat_tariff(zev)
    assert all(text in _render_contract_html(person, as_of=JAN) for text in promises)


def test_one_source_read_for_multiple_versions_and_inclusive_month_change(zev):
    clear_vat_rates()
    VatRate.objects.create(valid_from=JAN, rate=Decimal(".081"))
    zev.vat_mode = VatMode.INCLUSIVE
    zev.save()
    source = make_source()
    dynamic_tariff(zev, source)
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=".08")
    feb = date(2026, 2, 1)
    old = fixed(zev, valid_from=JAN, valid_to=END)
    new = fixed(zev, "25", valid_from=feb)
    start, _ = period_window(END, feb)
    store(source, start, ".276", minutes=2880)
    tariffs = list(zev.tariffs.select_related("dynamic_source", "rmp_source").prefetch_related("periods"))
    # A concurrent edit must not replace the version being serialized.
    Tariff.objects.filter(pk=old.pk).update(producer_share_percent=0)
    with CaptureQueriesContext(connection) as queries:
        summaries = build_tariff_display_summaries(tariffs, as_of=feb)
    assert sum("dynamicpricepoint" in q["sql"].lower() for q in queries) == 1
    assert summaries.fixed_shares[old.pk]["price_chf_per_kwh"] == "0.18918"
    assert summaries.fixed_shares[new.pk]["price_chf_per_kwh"] == "0.13459"
    with CaptureQueriesContext(connection) as queries:
        _build_template_context(zev, feb, "all")
    assert sum("dynamicpricepoint" in q["sql"].lower() for q in queries) == 1
    # An additional percentage fee and the local rule share the same dynamic grid source.
    factories.percentage_tariff(zev, category=TariffCategory.LEVIES, percentage="10")
    tariffs.extend(zev.tariffs.filter(category=TariffCategory.LEVIES).prefetch_related("periods"))
    with CaptureQueriesContext(connection) as queries:
        chart = build_progression(zev, tariffs, "local", date_from=END, date_to=feb)
    assert sum("dynamicpricepoint" in q["sql"].lower() for q in queries) == 1
    assert [(i["slots"][0]["net"], i["slots"][0]["gross"]) for i in chart["intervals"]] == [
        ("0.20560", "0.21901"), ("0.15660", "0.16442"),
    ]


def test_ambiguous_restored_grid_prices_withhold_the_local_chart_and_daily_mean(zev):
    source = make_source()
    dynamic_tariff(zev, source)
    factories.flat_tariff(zev, energy_type=EnergyType.FEED_IN, price=".08")
    fixed(zev)
    factories.percentage_tariff(zev, category=TariffCategory.LEVIES, percentage="10")
    start, _ = period_window(JAN, JAN)
    store(source, start, ".276", minutes=1440)
    store(source, start + timedelta(hours=1), ".1")
    chart = build_progression(zev, zev.tariffs.prefetch_related("periods"), "local", date_from=JAN, date_to=JAN)
    interval = chart["intervals"][0]
    assert interval["slots"] == []
    assert [issue["reason"] for issue in interval["incomplete"]] == ["fixed_share_unavailable"]
    assert _internal_energy_price(zev, JAN) is None


def test_calendar_limits_do_not_break_displays(zev):
    inputs(zev)
    fixed(zev, valid_to=date.max)
    overview = _build_template_context(zev, date.max, "valid")
    assert "17.800" in str(overview["groups"])
    chart = build_progression(zev, zev.tariffs.prefetch_related("periods"), "local", today=END)
    assert chart["to"] == END.isoformat()
    assert build_progression(
        zev, zev.tariffs.prefetch_related("periods"), "local", date_from=JAN, date_to=date.max,
    )["intervals"][-1]["slots"][0]["net"] == "0.17800"
