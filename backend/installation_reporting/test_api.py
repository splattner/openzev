import json

import pytest
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from accounts.permissions import IsAdmin, NotWhileImpersonating
from accounts.test_api_keys import create_api_key
from audit.models import AuditEvent
from testing.factories import UserFactory
from testing.helpers import authenticate
from zev.models import ZevAccessGrant, ZevAccessRole

from . import configuration, secrets, views
from .conftest import BASE, CONFIRM, DELETED, INVITATION, UNAVAILABLE
from .helpers import act, enable, report_once, row
from .models import ReportingState

pytestmark = pytest.mark.django_db
ACTIONS = ("enable", "approve", "disable", "delete")


def test_only_admin_sessions_have_access(
    configured, collector, admin_client, owner_client, participant_client, api_client, admin_user, zev,
):
    viewer = UserFactory()
    ZevAccessGrant.objects.create(zev=zev, user=viewer, role=ZevAccessRole.VIEWER)
    viewer_client = APIClient()
    authenticate(viewer_client, viewer)
    _, key = create_api_key(admin_user)
    key_client = APIClient()
    key_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
    impersonating = APIClient()
    authenticate(impersonating, admin_user)
    assert impersonating.post(f"/api/v1/auth/users/{viewer.pk}/impersonate/").status_code == 200
    impersonating.credentials()  # Leaves the impersonation session cookies.

    refused = [(owner_client, 403), (participant_client, 403), (viewer_client, 403),
               (key_client, 401), (impersonating, 403), (api_client, 401)]
    for client, status in refused:
        assert client.get(BASE).status_code == status
        for action in ACTIONS:
            assert client.post(f"{BASE}{action}/", CONFIRM, format="json").status_code in (401, status)
    assert not ReportingState.objects.exists()

    response = admin_client.get(BASE)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    for view in (views.StatusView, views.EnableView, views.ApproveView, views.DisableView, views.DeleteView):
        assert view.permission_classes == [IsAdmin, NotWhileImpersonating]
    schema = SchemaGenerator().get_schema(public=True)
    operations = [operation for path, item in schema["paths"].items() if path.startswith(BASE)
                  for operation in item.values()]
    assert len(operations) == 5
    assert all(operation["security"] == [{"CookieJwtAuth": []}] for operation in operations)


def test_enable_requires_current_disclosure_and_invitation(configured, collector, admin_client):
    url = f"{BASE}enable/"
    for body in ({}, CONFIRM, {**CONFIRM, "invitation": "short"}, {**CONFIRM, "invitation": "!" * 32}):
        response = admin_client.post(url, body, format="json")
        assert response.status_code == 400
        assert response.json()["code"] == "validation_error"
    for stale in ({"policy_version": configuration.POLICY_VERSION + 1}, {"destination": "https://other.example.test"}):
        response = admin_client.post(url, {**CONFIRM, "invitation": INVITATION, **stale}, format="json")
        assert response.status_code == 409
        assert response.json()["code"] == "reporting_disclosure_changed"
    assert not collector.calls

    status = enable(admin_client, collector)
    assert status["state"] == "active"
    method, sent_to, credential, body = collector.calls[0]
    assert (method, sent_to) == ("POST", f"{configured.INSTALLATION_REPORTING['ORIGIN']}/v1/installations")
    assert len(credential) == 43
    assert json.loads(body) == {
        "schema_version": 1, "installation_id": status["installation_id"], "invitation": INVITATION,
    }
    assert "invitation" not in secrets.read(row())

    response = admin_client.post(url, {**CONFIRM, "invitation": INVITATION}, format="json")
    assert response.status_code == 409
    assert response.json()["code"] == "reporting_state_conflict"


@pytest.mark.parametrize(("blocker", "change"), [
    ("hard_off", {"INSTALLATION_REPORTING_HARD_OFF": True}),
    ("not_configured", {"ORIGIN": ""}),
    ("not_configured", {"PRIVACY_CONTACT": ""}),
    ("not_configured", {"ORIGIN": "http://collector.example.test"}),
    ("not_configured", {"ORIGIN": "https://collector.example.test/path"}),
    ("not_configured", {"ORIGIN": "https://user@collector.example.test"}),
    ("keys_unavailable", {"CREDENTIAL_ENCRYPTION_KEYS": []}),
    ("keys_unavailable", {"CREDENTIAL_ENCRYPTION_KEYS": ["not-a-key"]}),
])
def test_each_blocker_refuses_enable(configured, collector, admin_client, blocker, change):
    for name, value in change.items():
        if name in configured.INSTALLATION_REPORTING:
            configured.INSTALLATION_REPORTING = {**configured.INSTALLATION_REPORTING, name: value}
        else:
            setattr(configured, name, value)
    assert blocker in admin_client.get(BASE).json()["blockers"]
    body = {**CONFIRM, "destination": configured.INSTALLATION_REPORTING["ORIGIN"], "invitation": INVITATION}
    response = admin_client.post(f"{BASE}enable/", body, format="json")
    assert response.status_code == 409
    assert response.json()["code"] == "reporting_blocked"
    assert not collector.calls
    assert not ReportingState.objects.exclude(state="off").exists()


def test_status_never_exposes_secrets(configured, collector, admin_client):
    responses = [enable(admin_client, collector, UNAVAILABLE)]  # Invitation still stored.
    secret = secrets.read(row())
    assert secret["invitation"] == INVITATION
    responses += [admin_client.get(BASE).json(), act(admin_client, "disable")]
    responses += [act(admin_client, "approve", CONFIRM)]
    for response in responses:
        text = json.dumps(response)
        for hidden in (secret["credential"], INVITATION, row().secret_ciphertext):
            assert hidden not in text
    assert secret["credential"] not in row().secret_ciphertext


def test_actions_are_audited_without_identity(configured, collector, clock, admin_client, admin_user):
    enable(admin_client, collector)
    report_once(collector)
    secret = secrets.read(row())
    identity = str(row().installation_id)
    act(admin_client, "disable")
    act(admin_client, "approve", CONFIRM)
    collector.answer(DELETED)
    act(admin_client, "delete")

    events = list(AuditEvent.objects.filter(action_type__startswith="installation_reporting.").order_by("created_at"))
    assert [event.action_type.split(".")[1] for event in events] == [
        "enabled", "disabled", "approved", "deletion_requested",
    ]
    for event in events:
        assert event.actor_user == admin_user
        assert event.action_category == "governance"
        assert event.metadata_json == {"policy_version": configuration.POLICY_VERSION}
        text = json.dumps([event.summary, event.target_id, event.target_display, event.changes_json, event.reason])
        for hidden in (identity, secret["credential"], INVITATION):
            assert hidden not in text
