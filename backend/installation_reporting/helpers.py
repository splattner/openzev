"""Drive the state machine the way the admin API and the task do."""

from . import delivery
from .conftest import ACCEPTED, BASE, CONFIRM, INVITATION, REGISTERED
from .models import ReportingState


def row() -> ReportingState:
    return ReportingState.objects.get(pk=1)


def enable(client, collector, result=REGISTERED):
    collector.answer(result)
    response = client.post(f"{BASE}enable/", {"invitation": INVITATION, **CONFIRM}, format="json")
    assert response.status_code == 200, response.json()
    return response.json()


def report_once(collector, result=ACCEPTED):
    collector.answer(result)
    delivery.tick()


def act(client, action, body=None):
    response = client.post(f"{BASE}{action}/", body or {}, format="json")
    assert response.status_code == 200, response.json()
    return response.json()
