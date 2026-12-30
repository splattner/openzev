import io
import zipfile

import pytest
from cryptography.fernet import Fernet
from django.core.management import CommandError, call_command

from backups import archive, restore
from backups.registry import EXCLUDED_MODELS, backed_up_labels
from testing.factories import ZevFactory
from zev.transfer import build_archive as build_transfer_archive
from zev.transfer.schema import SECTIONS

from . import secrets
from .conftest import BASE, UNAVAILABLE
from .helpers import act, enable, report_once, row
from .models import ReportingState

pytestmark = pytest.mark.django_db
LABEL = "installation_reporting.ReportingState"


def members(raw: bytes) -> bytes:
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        return b"".join(zf.read(name) for name in zf.namelist())


def secrets_of_row():
    state = row()
    return [str(state.installation_id).encode(), state.secret_ciphertext.encode()]


def test_backup_excludes_state_and_restore_keeps_live_row(configured, collector, admin_client):
    enable(admin_client, collector)
    assert LABEL in EXCLUDED_MODELS and LABEL not in backed_up_labels()
    buffer = io.BytesIO()
    archive.build_archive(buffer, scope="instance")
    content = members(buffer.getvalue())
    # Audit events travel; identity and credential must not.
    assert b"installation_reporting.enabled" in content
    assert not any(value in content for value in secrets_of_row())

    act(admin_client, "disable")
    before = ReportingState.objects.values().get()
    buffer.seek(0)
    restore.restore_instance(buffer, force=True)
    assert ReportingState.objects.values().get() == before  # The withdrawal stays.

    ReportingState.objects.all().delete()
    buffer.seek(0)
    restore.restore_instance(buffer, force=True)
    assert not ReportingState.objects.exists()  # A fresh server must opt in again.


def test_zev_transfer_excludes_state(configured, collector, admin_client):
    zev = ZevFactory()
    enable(admin_client, collector)
    buffer = io.BytesIO()
    build_transfer_archive(zev, list(SECTIONS), buffer)
    content = members(buffer.getvalue())
    assert b"installation_reporting" not in content
    assert not any(value in content for value in secrets_of_row())


def test_key_rotation_and_missing_keys(configured, collector, clock, admin_client):
    enable(admin_client, collector)
    report_once(collector, UNAVAILABLE)
    credential = secrets.read(row())["credential"]
    old_key = configured.CREDENTIAL_ENCRYPTION_KEYS[0]
    new_key = Fernet.generate_key().decode()

    configured.CREDENTIAL_ENCRYPTION_KEYS = [new_key, old_key]
    call_command("rotate_credential_key", stdout=io.StringIO())
    configured.CREDENTIAL_ENCRYPTION_KEYS = [new_key]
    out = io.StringIO()
    call_command("rotate_credential_key", "--check-only", stdout=out)
    assert "Verified 1 " in out.getvalue() and secrets.read(row())["credential"] == credential

    configured.CREDENTIAL_ENCRYPTION_KEYS = [old_key]
    with pytest.raises(CommandError, match="1 of 1"):
        call_command("rotate_credential_key", "--check-only", stdout=io.StringIO(), stderr=io.StringIO())
    for keys in ([old_key], []):
        configured.CREDENTIAL_ENCRYPTION_KEYS = keys
        assert admin_client.get(BASE).json()["blockers"] == ["keys_unavailable"]
        clock.advance(days=1)
        report_count = len(collector.calls)
        call_command("report_installation_statistics")
        assert len(collector.calls) == report_count
    # Withdrawal and the deletion request still work; the request waits.
    assert act(admin_client, "disable")["state"] == "stopped"
    assert act(admin_client, "delete")["state"] == "deleting"

    # The context binds the secret to its installation and destination.
    configured.CREDENTIAL_ENCRYPTION_KEYS = [new_key]
    ReportingState.objects.update(destination="https://elsewhere.example.test")
    assert "keys_unavailable" in admin_client.get(BASE).json()["blockers"]
