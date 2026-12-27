"""Instance privacy settings, their anonymous projection and the map reader boundary (#796)."""
import pytest
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.models import AppSettings, FeatureFlag, UserRole
from audit.models import AuditEvent
from testing import factories
from testing.helpers import make_user
from zev.models import ZevAccessGrant, ZevAccessRole

pytestmark = pytest.mark.django_db

SETTINGS = "/api/v1/auth/app-settings/"
NOTICE = "/api/v1/auth/privacy-notice/"
MAP = "/api/v1/zev/participants/geocoding-enabled/"
URL = "https://{s}.tiles.example.org:8443/{z}/{x}/{y}{r}.png?key=browser-key"


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.fixture
def admin():
    return client_for(make_user("privacy-admin", UserRole.ADMIN))


def enable_map():
    FeatureFlag.objects.update_or_create(
        name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED, defaults={"enabled": True}
    )


def test_public_defaults_are_read_only_and_ignore_stale_credentials():
    AppSettings.objects.all().delete()
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION="Bearer expired")
    assert client.get(NOTICE).json() == {"de": "", "en": "", "fr": "", "it": "", "rm": ""}
    assert client.patch(NOTICE, {"en": "changed"}, format="json").status_code == 405
    assert not AppSettings.objects.exists()
    assert client.get(SETTINGS).status_code == 401
    assert client.get(MAP).status_code == 401


def test_only_the_notice_texts_are_public(admin):
    notices = {"en": "Operator\nContact", "de": "Betreiber", "fr": "Exploitant", "it": "<b>Gestore</b>", "rm": "Operatur"}
    payload = {
        **{f"privacy_notice_{lang}": text for lang, text in notices.items()},
        "map_tile_url": URL,
        "map_tile_attribution": "Example tiles",
    }
    saved = admin.patch(SETTINGS, payload, format="json")
    assert saved.status_code == 200
    for key, value in payload.items():
        assert saved.json()[key] == value
    event = AuditEvent.objects.get(action_type="app_settings.update")
    assert set(event.metadata_json["changed_fields"]) == set(payload)
    assert not event.changes_json
    assert APIClient().get(NOTICE).json() == notices
    assert admin.get(NOTICE).json() == notices
    assert admin.patch(SETTINGS, {"privacy_notice_de": " "}, format="json").status_code == 200
    assert APIClient().get(NOTICE).json() == {**notices, "de": ""}
    assert admin.patch(SETTINGS, {"privacy_notice_it": "x" * 4001}, format="json").status_code == 400


def test_map_provider_is_only_returned_to_map_readers_while_enabled(admin):
    manager, viewer, tenant = (make_user(name) for name in ("manager", "viewer", "tenant"))
    zev = factories.ZevFactory(owner=manager)
    ZevAccessGrant.objects.create(zev=zev, user=viewer, role=ZevAccessRole.VIEWER)
    factories.ParticipantFactory(zev=zev, user=tenant)
    payload = {"map_tile_url": URL, "map_tile_attribution": "Example tiles"}
    assert admin.patch(SETTINGS, payload, format="json").status_code == 200
    assert admin.get(MAP).json() == {"enabled": False}
    enable_map()
    for user in (manager, viewer, tenant):
        client = client_for(user)
        assert client.patch(SETTINGS, {"privacy_notice_en": "changed", **payload}, format="json").status_code == 403
        assert set(client.get(SETTINGS).json()) == {
            "date_format_short", "date_format_long", "date_time_format", "updated_at",
        }
    assert client_for(tenant).get(MAP).json() == {"enabled": True}
    for client in (admin, client_for(manager), client_for(viewer)):
        assert client.get(MAP).json() == {"enabled": True, "tiles": {"url": URL, "attribution": "Example tiles"}}


def test_default_reset_and_partial_updates(admin):
    enable_map()
    default = {"enabled": True, "tiles": {"url": "https://tile.openstreetmap.org/{z}/{x}/{y}.png", "attribution": ""}}
    assert admin.get(MAP).json() == default
    assert admin.patch(SETTINGS, {"map_tile_url": URL}, format="json").status_code == 400
    assert admin.patch(SETTINGS, {"map_tile_attribution": "Alone"}, format="json").status_code == 400
    assert admin.patch(SETTINGS, {"map_tile_url": URL, "map_tile_attribution": "Tiles"}, format="json").status_code == 200
    assert admin.patch(SETTINGS, {"map_tile_attribution": "Updated"}, format="json").status_code == 200
    assert admin.get(MAP).json()["tiles"] == {"url": URL, "attribution": "Updated"}
    assert admin.patch(SETTINGS, {"map_tile_attribution": "  "}, format="json").status_code == 400
    assert admin.patch(SETTINGS, {"map_tile_url": "", "map_tile_attribution": ""}, format="json").status_code == 200
    assert admin.get(MAP).json() == default


@pytest.mark.parametrize("url", [
    "http://tiles.example.org/{z}/{x}/{y}", "//tiles.example.org/{z}/{x}/{y}",
    "javascript:alert(1)//{z}/{x}/{y}", "https://user:pass@tiles.example.org/{z}/{x}/{y}",
    "https://tiles.example.org/{z}/{x}", "https://tiles.example.org/{z}/{x}/#{y}",
    "https://tiles.example.org/{z}/{x}/{y}?bad={constructor}", "https://tiles.example.org/{z}/{x}/{{y}}",
    "https://tiles.example.org/{z}/{x}/{y}\n.png", "https://{x}.example.org/{z}/{y}",
    "https://tiles.example.org:65536/{z}/{x}/{y}", "https://tiles.example.org\\foo/{z}/{x}/{y}",
])
def test_invalid_templates_rejected_before_publish_and_on_read(admin, url):
    payload = {"map_tile_url": url, "map_tile_attribution": "Tiles"}
    response = admin.patch(SETTINGS, payload, format="json")
    assert response.status_code == 400
    assert "map_tile_url" in response.json()
    with pytest.raises(ValidationError):
        AppSettings(**payload).clean()
    AppSettings.objects.update_or_create(pk=1, defaults=payload)  # A restore can bypass form validation.
    enable_map()
    assert admin.get(MAP).json() == {"enabled": True}
