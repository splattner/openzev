"""Fetched prices are read with one query per source, so no row carries the source id."""
from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from invoices.test_tariff_progression import JANUARY, flat, make, make_dynamic, progress, seed_prices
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
