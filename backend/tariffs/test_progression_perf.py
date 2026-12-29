"""Fetched prices are read with one query per source, so no row carries the source id."""
from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from invoices.test_tariff_progression import JANUARY, flat, make, make_dynamic, progress, seed_period_price, seed_prices
from tariffs.models import TariffCategory
from testing import factories


@pytest.mark.django_db
def test_prices_are_read_once_per_source():
    zev = factories.ZevFactory()
    make(zev, "Energie", [flat("0.20")], valid_from=date(2026, 1, 1))
    _, spot = make_dynamic(zev, "Spot")
    # A second, distinct source: the supply tariff, as in test_dynamic_tariff_link.
    _, supply = make_dynamic(zev, "Netz", tariff_type="electricity", category=TariffCategory.ENERGY)
    seed_prices(spot, *JANUARY, lambda moment: "0.10")
    seed_prices(supply, *JANUARY, lambda moment: "0.05")

    with CaptureQueriesContext(connection) as queries:
        result = progress(zev, date_from=JANUARY[0], date_to=JANUARY[1])

    assert [slot["net"] for slot in result["intervals"][0]["slots"]] == ["0.35000"]
    assert sum("dynamicpricepoint" in query["sql"] for query in queries.captured_queries) == 2


@pytest.mark.django_db
def test_multiyear_history_reads_one_source_once():
    zev = factories.ZevFactory()
    first, last = date(2023, 1, 1), date(2026, 12, 31)
    _, source = make_dynamic(zev, valid_from=first)
    # A source outside the selected history costs no price query.
    make_dynamic(zev, "Former supply", tariff_type="electricity", category=TariffCategory.ENERGY,
                 valid_from=date(2022, 1, 1), valid_to=date(2022, 12, 31))
    # More than one 5,000-row iterator chunk, then a long interval across clock changes.
    seed_prices(source, first, date(2023, 2, 28), lambda moment: "0.08" if moment.minute < 30 else "0.16")
    seed_period_price(source, date(2023, 3, 1), last, "0.12")

    with CaptureQueriesContext(connection) as queries:
        result = progress(zev, date_from=first, date_to=last)

    assert len(result["intervals"]) == 48
    assert all(i["slots"][0]["net"] == "0.12000" and not i["incomplete"] for i in result["intervals"])
    assert sum("dynamicpricepoint" in query["sql"] for query in queries.captured_queries) == 1
