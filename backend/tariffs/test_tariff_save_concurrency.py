"""Tariff saves, version planning and series renames share one lock per community (ADR 0038)."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Event
from time import monotonic, sleep

import pytest
from django.db import connection, connections, transaction
from rest_framework.test import APIClient

from tariffs.dynamic.models import DynamicTariffSource
from tariffs.models import FeedInRole, Tariff
from testing import factories
from testing.feed_in import feed_in_tariff, make_premium_sources, reference_source, static_feed_in
from testing.helpers import authenticate

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL advisory locks and pg_blocking_pids"),
]
URL = "/api/v1/tariffs/tariffs/"
BANDS = "/api/v1/tariffs/periods/"


def concurrent_request(admin, save, path, payload, *, method="post"):
    """Commit the first save only after PostgreSQL reports that it blocks the second."""
    connected = Event()
    contender_pid = []

    def request():
        try:
            client = APIClient()
            authenticate(client, admin)
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '15s'")
                cursor.execute("SELECT pg_backend_pid()")
                contender_pid.append(cursor.fetchone()[0])
            connected.set()
            return getattr(client, method)(path, payload, format="json")
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            save()
            contender = pool.submit(request)
            if not connected.wait(10):
                if contender.done():
                    contender.result()
                pytest.fail("The competing request did not start")
            deadline = monotonic() + 10
            while monotonic() < deadline:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid() = ANY(pg_blocking_pids(%s))", [contender_pid[0]])
                    if cursor.fetchone()[0]:
                        break
                if contender.done():
                    pytest.fail(f"Request completed without waiting for the tariff lock: {contender.result().data}")
                sleep(0.05)
            else:
                pytest.fail("Request did not wait for this transaction's tariff lock")
        return contender.result(timeout=15)


def test_tariff_insert_allows_concurrent_invoice_numbering(zev):
    market, reference = make_premium_sources()

    def allocate_number():
        try:
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL lock_timeout = '2s'")
                DynamicTariffSource.objects.select_for_update().get(pk=market.pk)
                return zev.next_invoice_number()
        finally:
            connections.close_all()

    # The generator must use a separate connection while the insert is uncommitted.
    with ThreadPoolExecutor(max_workers=1) as pool, transaction.atomic():
        feed_in_tariff(market, reference, zev=zev)
        assert pool.submit(allocate_number).result(timeout=10)


def test_a_base_feed_in_tariff_saved_concurrently_waits_for_the_premium_tariff(zev, admin_user):
    sources = make_premium_sources()

    def save_premium():
        feed_in_tariff(*sources, zev=zev, name="Statutory premium")

    response = concurrent_request(
        admin_user, save_premium, URL,
        {"zev": str(zev.pk), "name": "Fixed feed-in", "valid_from": "2026-07-01",
         "billing_mode": "energy", "energy_type": "feed_in"},
    )
    assert response.status_code == 400, response.data
    entry = next(e for e in response.json()["validation_errors"] if e["code"] == "premium_base_overlap")
    assert entry["field"] == "valid_from"
    assert entry["params"] == {"name": "Statutory premium", "date": "2027-01-01"}
    assert list(Tariff.objects.filter(zev=zev).values_list("name", flat=True)) == ["Statutory premium"]


def test_patch_preserves_the_concurrently_changed_role(zev, admin_user):
    tariff = static_feed_in(zev)
    tariff.feed_in_role = FeedInRole.ADD_ON
    response = concurrent_request(admin_user, tariff.save, f"{URL}{tariff.pk}/", {"notes": "HKN"}, method="patch")
    assert response.status_code == 200, response.data
    assert response.json()["feed_in_role"] == FeedInRole.ADD_ON
    assert response.json()["notes"] == "HKN"
    tariff.refresh_from_db()
    assert (tariff.feed_in_role, tariff.notes) == (FeedInRole.ADD_ON, "HKN")


def test_patch_validates_after_the_last_band_is_removed(zev, admin_user, admin_client):
    tariff = static_feed_in(zev)
    band = factories.TariffPeriodFactory(tariff=tariff)
    source = reference_source()

    def remove_band():
        assert admin_client.delete(f"{BANDS}{band.pk}/").status_code == 204

    response = concurrent_request(
        admin_user, remove_band, f"{URL}{tariff.pk}/", {"dynamic_source": str(source.pk)}, method="patch",
    )
    assert response.status_code == 200, response.data
    assert response.json()["dynamic_source"] == str(source.pk)
    assert response.json()["periods"] == []


def test_band_creation_checks_the_committed_parent(zev, admin_user):
    tariff = static_feed_in(zev)
    tariff.dynamic_source = reference_source()
    response = concurrent_request(
        admin_user, tariff.save, BANDS, {"tariff": str(tariff.pk), "period_type": "flat", "price_chf_per_kwh": "0.1"},
    )
    assert response.status_code == 400, response.data
    assert response.json()["validation_errors"][0]["code"] == "dynamic_bands"
    assert not tariff.periods.exists()


@pytest.mark.parametrize("hold_destination", [False, True])
def test_tariff_move_waits_for_both_communities(zev, admin_user, hold_destination):
    destination = factories.ZevFactory()
    tariff = static_feed_in(zev)
    locked = destination if hold_destination else zev
    response = concurrent_request(
        admin_user, lambda: static_feed_in(locked, name="Export"),
        f"{URL}{tariff.pk}/", {"zev": str(destination.pk)}, method="patch",
    )
    assert response.status_code == 200, response.data
    tariff.refresh_from_db()
    assert tariff.zev == destination


def test_rename_checks_the_committed_series_name(zev, admin_user):
    tariff = static_feed_in(zev)
    response = concurrent_request(
        admin_user, lambda: static_feed_in(zev, name="Export"), f"{URL}{tariff.pk}/rename-series/", {"name": "Export"},
    )
    assert response.status_code == 400, response.data
    assert response.json()["validation_errors"][0]["code"] == "name_exists"
    tariff.refresh_from_db()
    assert tariff.name == "HKN"


def test_version_planning_respects_a_concurrent_successor(zev, admin_user):
    tariff = static_feed_in(zev)

    def schedule_july():
        tariff.valid_to = date(2027, 6, 30)
        tariff.save()
        static_feed_in(zev, valid_from=date(2027, 7, 1))

    response = concurrent_request(
        admin_user, schedule_july, f"{URL}{tariff.pk}/new-version/", {"valid_from": "2027-04-01"},
    )
    assert response.status_code == 201, response.data
    assert response.json()["valid_to"] == "2027-06-30"
    tariff.refresh_from_db()
    assert tariff.valid_to == date(2027, 3, 31)
