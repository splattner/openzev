"""Tariff saves serialize per ZEV.

``Tariff.clean()`` checks a tariff against the ZEV's other tariffs before it is
written (same-name overlap, one base feed-in remuneration, feed-in premium spec
§6.1). Without the lock, two concurrent saves would each pass against the
other's absence.
"""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from threading import Event
from time import monotonic, sleep

import pytest
from django.db import connection, connections, transaction
from rest_framework.test import APIClient

from accounts.models import UserRole
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.bfe_rmp import QUARTERLY_URL
from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import BillingMode, EnergyType, FeedInPricingMode, Tariff, TariffCategory
from testing import factories
from testing.helpers import authenticate, make_user

FEED_IN = {"category": TariffCategory.ENERGY, "billing_mode": BillingMode.ENERGY, "energy_type": EnergyType.FEED_IN}


@pytest.mark.django_db(transaction=True)
def test_a_base_feed_in_tariff_saved_concurrently_waits_for_the_premium_tariff():
    if connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL advisory locks and pg_blocking_pids")
    zev = factories.ZevFactory()
    admin = make_user("tariff_lock_admin", UserRole.ADMIN)
    market = DynamicTariffSource(
        label="Synthetic BFE day-ahead prices", url="https://example.invalid/bfe-market-prices",
        api_version=DynamicApiVersion.BFE_MARKET_PRICE, tariff_type=EnergyType.FEED_IN, enabled=False,
    )
    # Only the BFE importer (Phase C) may create this source; tests bypass the gate.
    DynamicTariffSource.objects.bulk_create([market])
    reference = DynamicTariffSource.objects.create(
        label="BFE reference price", api_version=DynamicApiVersion.BFE_RMP, tariff_type=EnergyType.FEED_IN,
        url=QUARTERLY_URL, tariff_name="pv",
    )
    ready, release, connected = Event(), Event(), Event()
    contender_pid = holder_pid = None

    def hold_premium_save():
        nonlocal holder_pid
        try:
            with transaction.atomic():
                Tariff.objects.create(
                    zev=zev, name="Statutory premium", valid_from=date(2027, 1, 1), dynamic_source=market,
                    feed_in_pricing_mode=FeedInPricingMode.STATUTORY_PREMIUM, rmp_source=reference,
                    minimum_price_chf_per_kwh=Decimal("0.06000"), **FEED_IN,
                )
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    holder_pid = cursor.fetchone()[0]
                ready.set()
                assert release.wait(10), "The premium tariff's transaction was not released"
        finally:
            connections.close_all()

    def post_base_tariff():
        nonlocal contender_pid
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                contender_pid = cursor.fetchone()[0]
            connected.set()
            client = APIClient()
            authenticate(client, admin)
            return client.post("/api/v1/tariffs/tariffs/", {
                "zev": str(zev.pk), "name": "Fixed feed-in", "valid_from": "2026-07-01", **FEED_IN,
            }, format="json")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        holder = pool.submit(hold_premium_save)
        try:
            assert ready.wait(10)
            # Generation must still be able to lock its source and allocate a
            # number while a new tariff referencing that source awaits commit.
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout = '2s'")
                DynamicTariffSource.objects.select_for_update().get(pk=market.pk)
                zev.next_invoice_number()
            contender = pool.submit(post_base_tariff)
            assert connected.wait(10)
            deadline = monotonic() + 5
            blocked = False
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT %s = ANY(pg_blocking_pids(%s))", [holder_pid, contender_pid])
                    blocked = cursor.fetchone()[0]
                if blocked:
                    break
                sleep(0.01)
            assert blocked, "The base feed-in tariff did not wait for the premium tariff's advisory lock"
        finally:
            release.set()
        holder.result(timeout=10)
        refused = contender.result(timeout=10)

    assert refused.status_code == 400, refused.data
    entry = next(e for e in refused.json()["validation_errors"] if e["code"] == "premium_base_overlap")
    assert entry["field"] == "valid_from"
    assert entry["params"] == {"name": "Statutory premium", "date": "2027-01-01"}
    assert list(Tariff.objects.filter(zev=zev).values_list("name", flat=True)) == ["Statutory premium"]
