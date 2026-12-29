"""Check access and response shape even when external services are unavailable."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from django.test import override_settings
from kombu.exceptions import ChannelError

from config import broker_health

pytestmark = pytest.mark.django_db

URL = "/api/v1/auth/system-health/"


@pytest.fixture(autouse=True)
def broker(monkeypatch):
    """No test relies on the developer's broker or broadcasts to real workers."""
    from config.celery import app

    connection = MagicMock()
    connection.transport.driver_type = "redis"
    connection.default_channel.queue_declare.return_value.message_count = 3
    factory = MagicMock()
    factory.return_value.__enter__.return_value = connection
    monkeypatch.setattr(app, "connection_for_write", factory)
    monkeypatch.setattr(broker_health, "_ping_workers", MagicMock(return_value=[{"worker": {"ok": "pong"}}]))
    return connection, factory


def _assert_probe_shape(payload: dict) -> None:
    assert isinstance(payload, dict)
    assert payload["status"] in {"ok", "degraded", "unknown"}


def test_system_health_requires_authentication(api_client):
    response = api_client.get(URL)

    assert response.status_code == 401


def test_system_health_forbidden_for_non_admin(owner_client, participant_client):
    for client in (owner_client, participant_client):
        response = client.get(URL)

        assert response.status_code == 403


def test_system_health_returns_probe_snapshot(admin_client):
    response = admin_client.get(URL)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"database", "celery", "mfa", "credentials", "email", "backups", "supplementary", "checked_at"}
    _assert_probe_shape(body["database"])
    _assert_probe_shape(body["celery"])
    _assert_probe_shape(body["mfa"])
    _assert_probe_shape(body["credentials"])
    _assert_probe_shape(body["email"])
    _assert_probe_shape(body["backups"])
    _assert_probe_shape(body["supplementary"])
    # Configuration facts the tab renders directly.
    assert body["database"]["engine"]
    assert body["database"]["status"] == "ok"
    assert isinstance(body["database"]["size_bytes"], int | None)
    assert isinstance(body["celery"]["workers_responding"], int | None)
    assert isinstance(body["celery"]["queue_depth"], int | None)
    assert isinstance(body["mfa"]["encryption_key_configured"], bool)
    assert body["email"]["mode"] in {"smtp", "console", "memory", "other"}
    assert body["checked_at"]


@pytest.mark.parametrize("status", ["ok", "unknown", "degraded"])
def test_system_health_only_reports_credential_key_configuration(admin_client, status):
    key = Fernet.generate_key().decode()
    keys = {"ok": [key], "unknown": [], "degraded": [key, "invalid"]}[status]
    with override_settings(CREDENTIAL_ENCRYPTION_KEYS=keys):
        response = admin_client.get(URL)
    assert response.json()["credentials"] == {"status": status, "encryption_key_configured": bool(keys)}
    assert key not in response.content.decode()


@override_settings(MFA_ENCRYPTION_KEYS=[])
def test_system_health_mfa_probe_unconfigured_by_default(admin_client):
    """This is also the "fresh install" case: unconfigured reports "unknown",
    not "degraded" — it is an expected state, not a fault (ADR 0021)."""
    response = admin_client.get(URL)

    assert response.json()["mfa"] == {
        "status": "unknown", "encryption_key_configured": False, "encryption_key_problem": False,
    }


@pytest.mark.parametrize("extra, status, problem", [([], "ok", False), (["malformed"], "degraded", True)])
def test_system_health_mfa_probe_checks_the_configured_keys(admin_client, extra, status, problem):
    """One malformed key makes the whole list unusable, even next to a good one."""
    with override_settings(MFA_ENCRYPTION_KEYS=[Fernet.generate_key().decode(), *extra]):
        response = admin_client.get(URL)

    assert response.json()["mfa"] == {
        "status": status, "encryption_key_configured": True, "encryption_key_problem": problem,
    }


def test_system_health_celery_probe_shape_without_broker(admin_client, broker):
    """Celery probe reports a shape even with no broker reachable (CI/dev).

    Connection failure must not expose broker credentials in the response.
    """
    connection, factory = broker
    connection.ensure_connection.side_effect = RuntimeError("redis://user:secret@broker")
    response = admin_client.get(URL)

    assert response.status_code == 200
    connection.ensure_connection.assert_called_once_with(max_retries=0)
    assert factory.call_args.kwargs["connect_timeout"] == 1.0
    assert "secret" not in response.content.decode()
    probe = response.json()["celery"]
    assert probe["status"] == "unknown"
    assert probe["status"] in {"ok", "degraded", "unknown"}
    assert "broker_configured" in probe


def test_system_health_database_degrades_gracefully(admin_client, monkeypatch):
    """A database probe failure downgrades the probe, not the endpoint."""

    from accounts import views_system

    class BrokenConnection:
        def cursor(self):
            raise RuntimeError("connection lost")

    # Patch only the module-local reference so the test client's own queries
    # (auth, DB access) keep using the real connection.
    monkeypatch.setattr(views_system, "connection", BrokenConnection())

    response = admin_client.get(URL)

    assert response.status_code == 200
    assert response.json()["database"]["status"] == "degraded"


def test_system_health_uses_configured_queue(admin_client, broker, monkeypatch):
    from config.celery import app

    monkeypatch.setitem(app.conf, "task_default_queue", "billing")
    response = admin_client.get(URL)
    assert response.status_code == 200
    assert response.json()["celery"]["queue_depth"] == 3
    broker[0].default_channel.queue_declare.assert_called_once_with(queue="billing", passive=True)


@pytest.mark.parametrize(("error", "expected"), [
    (ChannelError("no list", (50, 10), "Channel.queue_declare", "404"), 0),
    (ChannelError("no access", (50, 10), "Channel.queue_declare", "403"), None),
    (ChannelError("unrelated", (60, 40), "Basic.publish", "404"), None),
    (TimeoutError("private"), None),
])
def test_queue_depth_distinguishes_empty_from_unknown(admin_client, broker, error, expected):
    broker[0].default_channel.queue_declare.side_effect = error
    response = admin_client.get(URL)
    assert response.json()["celery"]["queue_depth"] == expected
    assert response.json()["celery"]["workers_responding"] == 1
    assert b"private" not in response.content


def test_probe_mailbox_uses_its_connection_without_publication_retries():
    """Exercise real Kombu publication, including a dropped connection.

    No application producer pool or network is involved. A broken publish
    must propagate immediately, rather than reconnecting with infinite retries.
    """
    from unittest.mock import patch

    from kombu import Connection
    from kombu.exceptions import OperationalError
    from config.broker_health import _ProbeMailbox

    with Connection("memory://") as conn:
        mailbox = _ProbeMailbox("probe-test", connection=conn)
        with mailbox.producer_or_acquire(channel=conn.default_channel) as producer:
            assert producer.channel is conn.default_channel
            def broken_publish(*args, **kwargs):
                raise conn.recoverable_connection_errors[0]("lost")

            with (
                patch.object(producer, "_publish", broken_publish),
                patch.object(conn, "_ensure_connection") as reconnect,
                pytest.raises(OperationalError),
            ):
                producer.publish({"method": "ping"}, retry=True)
            reconnect.assert_not_called()


def test_system_health_reports_no_workers_as_degraded(admin_client, monkeypatch):
    monkeypatch.setattr(broker_health, "_ping_workers", lambda app, conn: [])
    response = admin_client.get(URL)
    assert response.json()["celery"]["status"] == "degraded"
    assert response.json()["celery"]["workers_responding"] == 0


def _flag(enabled: bool) -> None:
    from accounts.models import FeatureFlag

    FeatureFlag.objects.update_or_create(
        name=FeatureFlag.SUPPLEMENTARY_ENERGY_DATA_ENABLED, defaults={"enabled": enabled}
    )


def _pull_source(status="ok", last_success_at=None):
    from testing import factories

    from metering.models import SupplementarySource

    zev = factories.ZevFactory()
    point = factories.MeteringPointFactory(zev=zev, has_behind_meter_generation=True)
    participant = factories.ParticipantFactory(zev=zev)
    return SupplementarySource.objects.create(
        metering_point=point, participant=participant, provider="solar_manager", external_id="ABC123",
        status=status, last_success_at=last_success_at,
    )


@override_settings(INTEGRATION_ENCRYPTION_KEYS=[])
def test_system_health_supplementary_probe_is_unknown_while_the_feature_is_off(admin_client):
    _flag(False)

    probe = admin_client.get(URL).json()["supplementary"]

    assert probe == {"status": "unknown", "feature_enabled": False, "encryption_key_configured": False}


@override_settings(INTEGRATION_ENCRYPTION_KEYS=[])
def test_system_health_supplementary_probe_degrades_when_the_feature_is_on_without_a_key(admin_client):
    _flag(True)

    probe = admin_client.get(URL).json()["supplementary"]

    assert probe["status"] == "degraded"
    assert probe["encryption_key_configured"] is False


def test_system_health_supplementary_probe_reports_counts_and_the_oldest_success(admin_client):
    from datetime import timedelta

    from cryptography.fernet import Fernet
    from django.utils import timezone

    _flag(True)
    recent = timezone.now() - timedelta(minutes=10)
    older = timezone.now() - timedelta(minutes=30)
    _pull_source("ok", recent)
    _pull_source("ok", older)
    _pull_source("reconnect_required")

    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]

    assert probe["status"] == "ok"
    assert probe["sources_by_status"] == {"ok": 2, "reconnect_required": 1}
    assert probe["stale_sources"] == 0
    assert probe["oldest_last_success_at"].startswith(older.strftime("%Y-%m-%dT%H:%M"))


def test_system_health_supplementary_probe_flags_a_source_that_has_stopped_syncing(admin_client):
    from datetime import timedelta

    from cryptography.fernet import Fernet
    from django.utils import timezone

    _flag(True)
    inactive = _pull_source("error", timezone.now() - timedelta(days=3))
    inactive.zev.disabled_at = timezone.now()
    inactive.zev.save(update_fields=["disabled_at"])
    _pull_source("error", timezone.now() - timedelta(days=2))
    _pull_source("reconnect_required", timezone.now() - timedelta(days=9))  # the participant's to fix, not the platform's

    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]

    assert probe["status"] == "degraded"
    assert probe["stale_sources"] == 1


def test_system_health_supplementary_probe_reports_live_sources_without_degrading(admin_client):
    from datetime import timedelta

    from cryptography.fernet import Fernet
    from django.utils import timezone

    from accounts.models import FeatureFlag
    from metering.models import SupplementarySource
    from testing import factories

    _flag(True)
    FeatureFlag.objects.update_or_create(name=FeatureFlag.LIVE_ENERGY_DATA_ENABLED, defaults={"enabled": True})
    zev = factories.ZevFactory()
    now = timezone.now()
    for point_kwargs, seen in (({}, now - timedelta(seconds=10)), ({}, now - timedelta(hours=3)), ({}, None)):
        point = factories.MeteringPointFactory(zev=zev)
        SupplementarySource.objects.create(
            zev=zev, metering_point=point, held_by="zev", provider="push", provides_history=False,
            provides_live=True, live_last_seen_at=seen,
        )

    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]

    assert probe["live_flag_enabled"] is True
    assert (probe["live_sources"], probe["live_fresh"]) == (3, 1)
    assert probe["status"] == "ok"  # devices going offline is not the platform's fault


def _forecast_source(zev, fetched_ago, **extra):
    from decimal import Decimal

    from django.utils import timezone

    from metering.models import ProductionForecastPoint, SupplementarySource
    from testing import factories

    point = factories.MeteringPointFactory(zev=zev, meter_type="production")
    source = SupplementarySource.objects.create(
        zev=zev, metering_point=point, held_by="zev", provider="forecast_solar", provides_history=False,
        provides_forecast=True, **extra,
    )
    if fetched_ago is not None:
        ProductionForecastPoint.objects.create(
            source=source, metering_point=point, timestamp=timezone.now(), power_w=Decimal(1),
            fetched_at=timezone.now() - fetched_ago,
        )
    return source


def test_system_health_supplementary_probe_reports_forecast_sources_and_degrades_when_most_are_stale(admin_client):
    from datetime import timedelta

    from cryptography.fernet import Fernet
    from django.core.cache import cache

    from accounts.models import FeatureFlag
    from metering.live import store
    from testing import factories

    cache.clear()
    _flag(True)
    FeatureFlag.objects.update_or_create(name=FeatureFlag.LIVE_ENERGY_DATA_ENABLED, defaults={"enabled": True})
    zev = factories.ZevFactory()
    _forecast_source(zev, timedelta(minutes=30))
    store.take_forecast_solar_calls(2)

    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]
    assert (probe["forecast_sources"], probe["forecast_stale"], probe["forecast_solar_calls_last_hour"]) == (1, 0, 2)
    assert probe["status"] == "ok"

    # Two of three sources have not been fetched for more than three refresh intervals: more than half.
    _forecast_source(zev, timedelta(hours=10))
    _forecast_source(zev, timedelta(hours=10))
    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]
    assert (probe["forecast_sources"], probe["forecast_stale"]) == (3, 2)
    assert probe["status"] == "degraded"


def test_health_excludes_forecasts_that_are_not_scheduled(admin_client):
    from datetime import timedelta

    from cryptography.fernet import Fernet

    from django.utils import timezone

    from accounts.models import FeatureFlag
    from testing import factories

    _flag(True)
    live, _ = FeatureFlag.objects.update_or_create(name=FeatureFlag.LIVE_ENERGY_DATA_ENABLED, defaults={"enabled": True})
    _forecast_source(factories.ZevFactory(), timedelta(hours=10), status="reconnect_required")
    _forecast_source(factories.ZevFactory(disabled_at=timezone.now()), timedelta(hours=10))
    _forecast_source(factories.ZevFactory(), timedelta(hours=10), enabled=False)
    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]
    assert (probe["forecast_sources"], probe["forecast_stale"]) == (0, 0)
    assert probe["status"] == "ok"

    live.enabled = False
    live.save()
    _forecast_source(factories.ZevFactory(), timedelta(hours=10))
    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]
    assert (probe["forecast_sources"], probe["forecast_stale"]) == (0, 0)
    assert probe["status"] == "ok"


@override_settings(FORECAST_REFRESH_INTERVAL_S=3600, FORECAST_SOLAR_MIN_REFRESH_S=10800)
def test_health_allows_a_tick_after_the_solar_minimum_but_not_before_the_first_fetch(admin_client):
    from datetime import timedelta

    from django.utils import timezone

    from accounts.models import FeatureFlag
    from metering.models import SupplementarySource
    from testing import factories

    _flag(True)
    FeatureFlag.objects.update_or_create(name=FeatureFlag.LIVE_ENERGY_DATA_ENABLED, defaults={"enabled": True})
    zev = factories.ZevFactory()
    age = timedelta(hours=3, minutes=40)
    _forecast_source(zev, age)
    pending = _forecast_source(zev, None)
    SupplementarySource.objects.filter(pk=pending.pk).update(created_at=timezone.now() - age)
    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[Fernet.generate_key().decode()]):
        probe = admin_client.get(URL).json()["supplementary"]
    assert (probe["forecast_sources"], probe["forecast_stale"]) == (2, 1)
    assert probe["status"] == "ok"  # Exactly half.
