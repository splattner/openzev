"""The two ways to preview the same local, read-only payload."""

import json
import socket
from datetime import UTC, date, datetime, timedelta
from io import StringIO

import pytest
from django.core.management import call_command
from drf_spectacular.generators import SchemaGenerator

from config import release
from testing.factories import ParticipantFactory, UserFactory, ZevFactory
from testing.helpers import authenticate
from zev.models import Participant, ZevAccessGrant, ZevAccessRole

from . import installation_statistics
from .test_api_keys import create_api_key

pytestmark = pytest.mark.django_db
URL = "/api/v1/auth/installation-statistics/preview/"


def test_only_platform_admins_can_preview(api_client, zev, owner_client, participant_user, participant_client, admin_user):
    ParticipantFactory(zev=zev, user=participant_user)
    assert api_client.get(URL).status_code == 401
    assert owner_client.get(URL).status_code == 403
    assert participant_client.get(URL).status_code == 403
    _, key = create_api_key(admin_user)
    assert api_client.get(URL, HTTP_AUTHORIZATION=f"Api-Key {key}").status_code == 403
    viewer = UserFactory()
    ZevAccessGrant.objects.create(zev=zev, user=viewer, role=ZevAccessRole.VIEWER)
    authenticate(api_client, viewer)
    assert api_client.get(URL).status_code == 403


def test_preview_schema_requires_jwt():
    schema = SchemaGenerator().get_schema(public=True)
    operation = schema["paths"][URL]["get"]
    assert operation["security"] == [{"CookieJwtAuth": []}]
    assert "CookieJwtAuth" in schema["components"]["securitySchemes"]


def test_preview_is_read_only_and_separate_from_settings(admin_client, owner_client, api_client):
    assert admin_client.post(URL, {"enabled": True}, format="json").status_code == 405
    assert admin_client.patch(URL, {"enabled": True}, format="json").status_code == 405
    fields = set(admin_client.get(URL).json())
    for client in (admin_client, owner_client):
        settings = client.get("/api/v1/auth/app-settings/")
        assert settings.status_code == 200
        assert fields.isdisjoint(settings.json())
    assert set(api_client.get("/api/v1/auth/privacy-notice/").json()) == {"de", "en", "fr", "it"}


def test_empty_installation_has_no_identity(admin_client, monkeypatch, tmp_path, settings):
    monkeypatch.setattr(release, "_VERSION_FILE", tmp_path / "missing")
    settings.OPENZEV_VERSION = "v9.8.7"
    settings.INSTANCE_NAME = "private-host.example.test"
    response = admin_client.get(URL)
    assert response.status_code == 200
    assert "no-store" in response["Cache-Control"]
    assert response.json() == {
        "schema_version": 1, "installation_id": "preview-installation", "report_id": "preview-report",
        "release_version": "dev", "zevs_total": 0, "zevs_enabled": 0,
        "participations_total": 0, "participations_current": 0,
    }


def test_preview_and_command_only_read_local_counts(admin_client, monkeypatch, tmp_path, django_assert_num_queries):
    # Just past midnight in Zurich. Boundaries are inclusive, including a one-day contract.
    instant = datetime(2026, 3, 28, 23, 30, tzinfo=UTC)
    today = date(2026, 3, 29)
    yesterday = today - timedelta(days=1)
    zev = ZevFactory(name="Private community")
    ZevFactory()  # Enabled, with no participations.
    disabled = ZevFactory(disabled_at=instant)
    member = ParticipantFactory(zev=zev, valid_from=today, valid_to=today)
    Participant.objects.create(zev=zev, party=member.party, valid_from=yesterday)
    # Keep the expired row outside *both* dates so a UTC date cannot accidentally give the same count.
    expired = yesterday - timedelta(days=1)
    ParticipantFactory(zev=zev, valid_from=expired, valid_to=expired)
    ParticipantFactory(zev=zev, valid_from=today + timedelta(days=1))
    ParticipantFactory(zev=disabled, valid_from=yesterday)
    ParticipantFactory(valid_from=yesterday, valid_to=today)
    monkeypatch.setattr(installation_statistics, "now", lambda: instant)
    version = tmp_path / "release-version"
    version.write_text("1.32.0")
    monkeypatch.setattr(release, "_VERSION_FILE", version)

    def unexpected_network(*args, **kwargs):
        pytest.fail("The preview attempted network access")

    monkeypatch.setattr(socket, "getaddrinfo", unexpected_network)
    monkeypatch.setattr(socket.socket, "connect", unexpected_network)
    monkeypatch.setattr(socket.socket, "connect_ex", unexpected_network)
    monkeypatch.setattr(socket.socket, "sendto", unexpected_network)
    if hasattr(socket.socket, "sendmsg"):
        monkeypatch.setattr(socket.socket, "sendmsg", unexpected_network)

    expected = {
        "schema_version": 1, "installation_id": "preview-installation", "report_id": "preview-report",
        "release_version": "1.32.0", "zevs_total": 4, "zevs_enabled": 3,
        "participations_total": 6, "participations_current": 3,
    }
    assert admin_client.get(URL).json() == expected
    output = StringIO()
    with django_assert_num_queries(1) as queries:
        call_command("preview_installation_statistics", stdout=output)
    assert all(query["sql"].startswith("SELECT") for query in queries)
    assert json.loads(output.getvalue()) == expected
