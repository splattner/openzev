import json

import pytest
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from config.settings import telemetry_disabled

from . import delivery, secrets, transport
from .conftest import ACCEPTED, BASE, CONFIRM, DELETED, INVITATION, REGISTERED, UNAVAILABLE
from .helpers import act, enable, report_once, row
from .models import ReportingState

pytestmark = pytest.mark.django_db


def test_fresh_and_upgraded_installations_send_nothing(configured, collector, admin_client):
    # An upgrade only adds the empty table: no data migration can create consent.
    plan = MigrationExecutor(connection).loader.get_migration("installation_reporting", "0001_initial")
    assert [type(operation).__name__ for operation in plan.operations] == ["CreateModel"]
    delivery.tick()
    status = admin_client.get(BASE).json()
    assert status["state"] == "off" and status["installation_id"] is None
    assert not collector.calls and not ReportingState.objects.exists()


def test_hard_off_parsing_and_zero_egress(configured, collector, clock, admin_client):
    assert not any(map(telemetry_disabled, ["", " ", "false", "FALSE", "0", "no", "Off"]))
    assert all(map(telemetry_disabled, ["true", "1", "yes", "ture", "disabled", "fales"]))

    enable(admin_client, collector, UNAVAILABLE)
    configured.INSTALLATION_REPORTING_HARD_OFF = True
    for _ in range(3):
        clock.advance(days=1)
        delivery.tick()
    act(admin_client, "delete")
    clock.advance(days=8)
    delivery.tick()
    assert len(collector.calls) == 1
    assert row().state == "deleting"  # Visibly pending, not failed.


def test_withdrawal_stops_sends_and_late_results(configured, collector, clock, admin_client):
    enable(admin_client, collector)

    def withdraw_in_transit():
        act(admin_client, "disable")
        return ACCEPTED

    report_once(collector, withdraw_in_transit)
    state = row()
    assert (state.state, state.stop_reason) == ("stopped", "withdrawn")
    assert state.last_success_at is None and state.pending_report is None and state.lease_token is None
    for _ in range(3):
        clock.advance(days=1)
        delivery.tick()
    assert len(collector.calls) == 2

    # Withdrawing before anything was submitted leaves no identity behind.
    act(admin_client, "delete")
    ReportingState.objects.all().delete()
    configured.INSTALLATION_REPORTING_HARD_OFF = False
    ReportingState.objects.create(state="registering", installation_id=state.installation_id)
    act(admin_client, "disable")
    assert (row().state, row().installation_id, row().secret_ciphertext) == ("off", None, "")


def test_only_a_new_approval_resumes_after_withdrawal(configured, collector, clock, admin_client):
    enable(admin_client, collector)
    report_once(collector)
    identity, credential = row().installation_id, secrets.read(row())["credential"]
    generation = row().generation
    act(admin_client, "disable")
    response = admin_client.post(f"{BASE}enable/", {"invitation": INVITATION, **CONFIRM}, format="json")
    assert response.json()["code"] == "reporting_state_conflict"

    status = act(admin_client, "approve", CONFIRM)
    assert (status["state"], status["stop_reason"]) == ("active", "")
    assert row().generation == generation + 2
    clock.advance(seconds=1)
    report_once(collector)
    assert (row().installation_id, collector.calls[-1][2]) == (identity, credential)

    # An unconfirmed registration resumes as one, invitation included.
    ReportingState.objects.all().delete()
    enable(admin_client, collector, UNAVAILABLE)
    act(admin_client, "disable")
    assert act(admin_client, "approve", CONFIRM)["state"] == "registering"
    clock.advance(seconds=1)
    report_once(collector, REGISTERED)
    assert json.loads(collector.calls[-1][3])["invitation"] == INVITATION
    assert row().state == "active"

    # No other stop reason can be approved away.
    ReportingState.objects.filter(pk=1).update(state="stopped", stop_reason="credential_rejected")
    response = admin_client.post(f"{BASE}approve/", CONFIRM, format="json")
    assert response.json()["code"] == "reporting_state_conflict"


@pytest.mark.parametrize("answer", [(401, "invalid_credential"), (403, "installation_mismatch")])
def test_rejected_credential_never_reregisters(configured, collector, clock, admin_client, answer):
    enable(admin_client, collector)
    report_once(collector, transport.Result(status=answer[0], code=answer[1]))
    state = row()
    assert (state.state, state.stop_reason, state.last_error) == ("stopped", "credential_rejected", "credential_rejected")
    for _ in range(10):
        clock.advance(days=3)
        delivery.tick()
    assert len(collector.calls) == 2
    assert state.secret_ciphertext  # Still the authority to delete.


def test_delete_retries_fails_and_expires_unconfirmed(configured, collector, clock, admin_client):
    enable(admin_client, collector)
    report_once(collector)
    act(admin_client, "delete")
    assert row().state == "deleting"
    delays = []
    for _ in range(5):
        report_once(collector, UNAVAILABLE)
        delays.append(row().next_attempt_at - clock.now())
        clock.offset += delays[-1]
    for delay, expected in zip(delays, [0.25, 1, 4, 24, 24]):
        assert expected * 0.79 * 3600 <= delay.total_seconds() <= expected * 1.2 * 3600

    clock.advance(days=7)
    delivery.tick()
    assert (row().state, row().last_error) == ("delete_failed", "server_error")
    count = len(collector.calls)
    delivery.tick()
    assert len(collector.calls) == count

    act(admin_client, "delete")  # A new request restarts the seven days.
    assert row().state == "deleting"
    report_once(collector, UNAVAILABLE)
    configured.INSTALLATION_REPORTING_HARD_OFF = True  # Local expiry ignores blockers.
    clock.advance(days=121)
    delivery.tick()
    state = row()
    assert (state.state, state.last_outcome, state.installation_id) == ("off", "unconfirmed", None)
    assert state.secret_ciphertext == ""

    configured.INSTALLATION_REPORTING_HARD_OFF = False
    enable(admin_client, collector)
    report_once(collector)
    collector.answer(DELETED)
    act(admin_client, "delete")
    delivery.tick()
    assert (row().state, row().last_outcome) == ("off", "deleted")
    assert collector.calls[-1][:2] == ("DELETE", "https://collector.example.test/v1/installation")


def test_delete_waits_after_unconfirmed_registration(configured, collector, clock, admin_client):
    enable(admin_client, collector, transport.Result(error="timeout"))
    act(admin_client, "delete")
    delivery.tick()
    clock.advance(minutes=9)
    delivery.tick()
    assert len(collector.calls) == 1
    clock.advance(minutes=2)
    report_once(collector, DELETED)
    assert (row().state, row().last_outcome) == ("off", "deleted")

    # A registration never confirmed within seven days keeps only deletion authority.
    enable(admin_client, collector, UNAVAILABLE)
    clock.advance(days=8)
    delivery.tick()
    assert (row().state, row().stop_reason) == ("stopped", "registration_failed")


@pytest.mark.parametrize("answer", [(403, "invitation_invalid"), (409, "installation_conflict")])
def test_policy_and_destination_changes_suspend(configured, collector, clock, admin_client, monkeypatch, answer):
    status = enable(admin_client, collector, transport.Result(status=answer[0], code=answer[1]))
    assert (status["state"], status["last_outcome"], status["installation_id"]) == ("off", "invitation_rejected", None)

    enable(admin_client, collector)
    monkeypatch.setattr("installation_reporting.configuration.POLICY_VERSION", 2)
    delivery.tick()
    assert admin_client.get(BASE).json()["blockers"] == ["policy_changed"]
    assert len(collector.calls) == 2
    current = {**CONFIRM, "policy_version": 2}
    assert act(admin_client, "approve", current)["blockers"] == []
    clock.advance(seconds=1)
    report_once(collector)

    configured.INSTALLATION_REPORTING = {**configured.INSTALLATION_REPORTING, "ORIGIN": "https://new.example.test"}
    assert admin_client.get(BASE).json()["blockers"] == ["destination_changed"]
    response = admin_client.post(
        f"{BASE}approve/", {**current, "destination": "https://new.example.test"}, format="json",
    )
    assert response.json()["code"] == "reporting_blocked"
    act(admin_client, "delete")
    clock.advance(days=2)
    delivery.tick()
    assert len(collector.calls) == 3  # The credential never reaches another origin.
    assert row().state == "deleting"
