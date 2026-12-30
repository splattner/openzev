"""Admin actions against each other and against delivery, on real row locks."""

import threading

import pytest
from django.db import connection
from rest_framework.test import APIClient

from audit.models import AuditEvent
from testing.factories import AdminFactory
from testing.helpers import authenticate

from . import delivery
from .conftest import ACCEPTED, BASE, CONFIRM, INVITATION, REGISTERED
from .helpers import act, enable, row
from .models import ReportingState
from .test_delivery import in_thread

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture(autouse=True)
def _row_locks():
    if not connection.features.has_select_for_update:
        pytest.skip("Needs row locks (PostgreSQL).")


def test_concurrent_enables_create_one_identity(configured, collector):
    clients = []
    for _ in range(4):
        client = APIClient()
        authenticate(client, AdminFactory())
        clients.append(client)
    collector.answer(REGISTERED, ACCEPTED, ACCEPTED, ACCEPTED)
    barrier, statuses, errors = threading.Barrier(len(clients)), [], []

    def post(client):
        barrier.wait(10)
        response = client.post(f"{BASE}enable/", {"invitation": INVITATION, **CONFIRM}, format="json")
        statuses.append(response.status_code)

    threads = [in_thread(lambda client=client: post(client), errors) for client in clients]
    for thread in threads:
        thread.join(20)
    assert not errors
    assert sorted(statuses) == [200, 409, 409, 409]
    assert ReportingState.objects.count() == 1 and row().generation == 1
    assert [method for method, url, *_ in collector.calls if url.endswith("/installations")] == ["POST"]
    assert AuditEvent.objects.filter(action_type="installation_reporting.enabled").count() == 1


def test_disable_does_not_wait_for_a_request_in_flight(configured, collector, admin_client):
    enable(admin_client, collector)
    sending, release, errors = threading.Event(), threading.Event(), []

    def slow():
        sending.set()
        assert release.wait(10)
        return ACCEPTED

    collector.answer(slow)
    worker = in_thread(delivery.tick, errors)
    assert sending.wait(10)
    act(admin_client, "disable")  # Would time out if the row stayed locked.
    assert worker.is_alive()
    release.set()
    worker.join(10)
    assert not errors
    assert row().state == "stopped" and row().last_success_at is None
