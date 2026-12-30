import json
import socket
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db import connection
from django.test.utils import CaptureQueriesContext

from audit.models import AuditEvent

from .conftest import UNAVAILABLE
from .helpers import enable, report_once, row
from .models import ReportingState

pytestmark = pytest.mark.django_db


@pytest.fixture
def no_network(monkeypatch):
    def refuse(*args, **kwargs):
        pytest.fail("network access")

    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    for name in ("connect", "connect_ex", "sendto"):
        monkeypatch.setattr(socket.socket, name, refuse)


def dry_run():
    out, err = StringIO(), StringIO()
    with CaptureQueriesContext(connection) as queries:
        call_command("report_installation_statistics", "--dry-run", stdout=out, stderr=err)
    assert all(query["sql"].startswith("SELECT") for query in queries)
    return json.loads(out.getvalue()), err.getvalue()


def test_dry_run_has_no_network_or_writes(configured, collector, admin_client, no_network):
    body, notes = dry_run()
    assert body["installation_id"] == "preview-installation"
    assert "state: off" in notes and not ReportingState.objects.exists()

    enable(admin_client, collector)
    body, _ = dry_run()
    assert body["installation_id"] == str(row().installation_id) and row().pending_report is None

    report_once(collector, UNAVAILABLE)
    body, notes = dry_run()
    assert body == row().pending_report and "state: active" in notes
    assert len(collector.calls) == 2

    configured.INSTALLATION_REPORTING_HARD_OFF = True
    assert "blockers: hard_off" in dry_run()[1]
    call_command("report_installation_statistics")  # A blocked tick is a success.


def test_reset_erases_without_network(configured, collector, admin_client, no_network):
    enable(admin_client, collector)
    configured.INSTALLATION_REPORTING_HARD_OFF = True
    configured.CREDENTIAL_ENCRYPTION_KEYS = []
    with pytest.raises(CommandError, match="--yes"):
        call_command("reset_installation_reporting")
    assert ReportingState.objects.exists()
    out = StringIO()
    call_command("reset_installation_reporting", "--yes", stdout=out)
    assert not ReportingState.objects.exists() and len(collector.calls) == 1
    event = AuditEvent.objects.get(action_type="installation_reporting.reset")
    assert event.source == "management_command" and event.actor_user is None
    call_command("reset_installation_reporting", "--yes", stdout=out)
    assert "no reporting state" in out.getvalue()
