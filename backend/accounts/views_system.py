"""Admin-only platform health reporting (nav-regroup phase 3).

Backs the "System health" tab of the admin Overview hub: a read-only snapshot
of database, Celery worker/broker, and email-backend status. Every probe is
best-effort — a probe that cannot run (no broker in a test/dev environment,
unreachable broker) reports ``status: "unknown"`` with the reason instead
of failing the whole endpoint, so the tab degrades gracefully the same way
the readiness cockpit does.
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from functools import partial

from django.conf import settings
from django.db import connection
from kombu import Producer
from kombu.pidbox import Mailbox

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .permissions import IsAdmin

# Short, fixed timeouts: this view backs a dashboard tab that refreshes
# occasionally, not a load balancer probe — waiting tens of seconds on a dead
# broker would hang the admin's page for no diagnostic value.
PING_TIMEOUT_SECONDS = 1.0
QUEUE_TIMEOUT_SECONDS = 1.0


class _ProbeMailbox(Mailbox):
    """Publish only on the probe connection, without publication retries.

    Celery's shared control mailbox can acquire a producer from the normal
    application pool even when ping receives an explicit connection. Kombu
    also retries publication independently of connection establishment.
    """

    @contextmanager
    def producer_or_acquire(self, producer=None, channel=None):
        with Producer(channel, auto_declare=False) as probe_producer:
            probe_producer.publish = partial(
                probe_producer.publish, retry_policy={"max_retries": 0}
            )
            yield probe_producer


def _ping_workers(app, conn):
    mailbox = _ProbeMailbox(
        app.conf.control_exchange,
        type="fanout",
        connection=conn,
        serializer=app.conf.task_serializer,
        accept=app.conf.accept_content,
    )
    try:
        # Stop once every worker queue bound to the control exchange replied, instead of
        # always waiting out the timeout; a crashed or slow worker still gets the full timeout.
        limit = len({queue for *_, queue in conn.default_channel.get_table(mailbox.exchange.name)}) or None
    except Exception:  # noqa: BLE001 — a transport without a binding table: wait as before
        limit = None
    return mailbox.multi_call("ping", timeout=PING_TIMEOUT_SECONDS, limit=limit)


def _probe_database() -> dict:
    engine = settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1]
    size_bytes: int | None = None
    status = "ok"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
            if engine == "postgresql":
                cursor.execute("SELECT pg_database_size(current_database())")
                size_bytes = int(cursor.fetchone()[0])
            elif engine == "sqlite3":
                # Includes in-memory databases and pages still in the WAL;
                # a SQLite URI is not necessarily an on-disk filename.
                cursor.execute("PRAGMA page_count")
                pages = int(cursor.fetchone()[0])
                cursor.execute("PRAGMA page_size")
                size_bytes = pages * int(cursor.fetchone()[0])
    except Exception:  # noqa: BLE001 — any probe failure degrades, never 500s
        status = "degraded"

    return {
        "status": status,
        "engine": engine,
        "size_bytes": size_bytes,
    }


def _probe_celery() -> dict:
    """Worker ping + broker queue depth, both best-effort.

    Returns ``status: "unknown"`` when no broker is reachable (local dev
    without a broker, CI, test suite) — that is a valid, reportable state, not
    an error.
    """
    workers_responding: int | None = None
    queue_depth: int | None = None
    error: str | None = None

    try:
        from config.celery import app as celery_app

        # The ping timeout only bounds waiting for replies. Bound connection
        # establishment and broker socket operations too, and disable Kombu's
        # default connection retries for this interactive diagnostic.
        with celery_app.connection_for_write(
            connect_timeout=QUEUE_TIMEOUT_SECONDS,
            transport_options={
                **celery_app.conf.broker_transport_options,
                "socket_connect_timeout": QUEUE_TIMEOUT_SECONDS,
                "socket_timeout": QUEUE_TIMEOUT_SECONDS,
                "max_retries": 0,
            },
        ) as conn:
            conn.ensure_connection(max_retries=0)
            try:
                replies = _ping_workers(celery_app, conn)
                workers_responding = len(replies or [])
            except Exception as exc:  # noqa: BLE001
                error = type(exc).__name__
            try:
                if conn.transport.driver_type == "redis":
                    queue = celery_app.conf.task_default_queue
                    # queue_declare(passive=True) uses the Redis transport's size
                    # calculation, including every configured priority bucket.
                    queue_depth = int(conn.default_channel.queue_declare(queue=queue, passive=True).message_count)
            except Exception:  # noqa: BLE001 — queue depth is optional diagnostics
                pass
    except Exception as exc:  # noqa: BLE001 — broker may simply not be running
        # Exception messages can contain broker URLs/credentials. The class is
        # sufficient diagnostic detail for this admin payload.
        error = type(exc).__name__

    if workers_responding is None:
        status = "unknown"
    elif workers_responding == 0:
        status = "degraded"
    else:
        status = "ok"

    payload: dict = {
        "status": status,
        "workers_responding": workers_responding,
        "queue_depth": queue_depth,
        "broker_configured": bool(settings.CELERY_BROKER_URL),
    }
    if error:
        payload["detail"] = error[:200]
    return payload


def _probe_mfa() -> dict:
    """Whether TOTP secrets can be encrypted at rest — see ADR 0021.

    "unknown" rather than "degraded": an unconfigured key is the expected
    state on a fresh or upgraded instance that has not opted into MFA, not a
    fault. Mirrors how the Celery probe above uses "unknown" for "no broker
    reachable in dev" rather than treating that as broken.
    """
    configured = bool(settings.MFA_ENCRYPTION_KEYS)
    return {
        "status": "ok" if configured else "unknown",
        "encryption_key_configured": configured,
    }


def _probe_email() -> dict:
    backend = settings.EMAIL_BACKEND
    if "smtp" in backend:
        mode = "smtp"
    elif "console" in backend:
        mode = "console"
    elif "locmem" in backend or "memory" in backend:
        mode = "memory"
    else:
        mode = "other"

    return {
        # Configuration reporting only: actually dialing the SMTP host here
        # would make the tab slow and flappy; misconfiguration shows up in
        # the email retry banners where users can act on it.
        "status": "ok",
        "mode": mode,
        "backend": backend.rsplit(".", 1)[-1],
    }


def _probe_backups() -> dict:
    """Is the instance protected by a recent backup? See ``backups.health``.

    "unknown" when no backup destination is enabled (backups are not set up, which
    is a state, not a fault); "degraded" when the schedule has fallen behind, the
    last run failed after the last success, or nothing has ever succeeded.
    """
    try:
        from backups.health import backup_health

        health = backup_health()
    except Exception:  # noqa: BLE001 — any probe failure degrades, never 500s
        return {"status": "unknown"}
    return {
        "status": health["status"],
        "destinations_enabled": health["destinations_enabled"],
        "schedule_enabled": health["schedule_enabled"],
        "last_successful_at": health["last_successful_at"],
        "age_hours": health["age_hours"],
        "stale": health["stale"],
        "encrypted": health["encrypted"],
        "encryption_required": health["encryption_required"],
        "encryption_key_problem": health["encryption_key_problem"],
    }


def _probe_supplementary() -> dict:
    """Can the supplementary energy data feature (SPEC-2026-supplementary-energy-data) do its job?

    "unknown" while the feature flag is off: not in use is a state, not a fault. "degraded" when
    it is on and Solar Manager keys cannot be stored (``INTEGRATION_ENCRYPTION_KEYS`` unset), or
    an enabled pull source has not synced successfully for several sync intervals.
    """
    try:
        from django.db.models import Count, Min, Q

        from accounts.models import FeatureFlag
        from metering.models import SupplementaryProvider, SupplementarySource, SupplementaryStatus
        from metering.supplementary.crypto import encryption_configured

        configured = encryption_configured()
        if not FeatureFlag.is_enabled(FeatureFlag.SUPPLEMENTARY_ENERGY_DATA_ENABLED):
            return {"status": "unknown", "feature_enabled": False, "encryption_key_configured": configured}

        counts = dict(
            SupplementarySource.objects.values_list("status").annotate(n=Count("id")).values_list("status", "n")
        )
        pull = SupplementarySource.objects.filter(enabled=True, provides_history=True).exclude(
            provider=SupplementaryProvider.PUSH
        )
        stale_before = datetime.now(timezone.utc) - 6 * timedelta(seconds=settings.SUPPLEMENTARY_SYNC_INTERVAL_S)
        stale = pull.exclude(status__in=[SupplementaryStatus.RECONNECT_REQUIRED, SupplementaryStatus.PENDING]).filter(
            Q(last_success_at__lt=stale_before) | Q(last_success_at__isnull=True)
        ).count()
        oldest = pull.aggregate(oldest=Min("last_success_at"))["oldest"]
        # Live freshness never degrades health: a device going offline is the participant's matter.
        live_enabled = FeatureFlag.is_enabled(FeatureFlag.LIVE_ENERGY_DATA_ENABLED)
        live = SupplementarySource.objects.filter(enabled=True, provides_live=True)
        live_sources = live.count()
        live_fresh = live.filter(
            live_last_seen_at__gte=datetime.now(timezone.utc) - timedelta(seconds=settings.LIVE_MAX_AGE_S)
        ).count()
        from metering.live import forecast as forecast_service
        from metering.live import store as live_store

        forecast = list(
            SupplementarySource.objects.filter(enabled=True, provides_forecast=True)
            .exclude(status=SupplementaryStatus.RECONNECT_REQUIRED).values_list("pk", "created_at")
        )
        fetched = forecast_service.latest_fetch([pk for pk, _ in forecast])
        forecast_cutoff = datetime.now(timezone.utc) - 3 * timedelta(seconds=settings.FORECAST_REFRESH_INTERVAL_S)
        # Never fetched counts from creation, so a source added a moment ago is not stale yet.
        forecast_stale = sum(1 for pk, created in forecast if (fetched.get(pk) or created) < forecast_cutoff)
        forecast_degraded = bool(forecast) and forecast_stale * 2 > len(forecast)
        forecast_solar_calls = live_store.forecast_solar_calls_last_hour()
    except Exception:  # noqa: BLE001 — any probe failure degrades, never 500s
        return {"status": "unknown"}
    return {
        "status": "ok" if configured and not stale and not forecast_degraded else "degraded",
        "feature_enabled": True,
        "encryption_key_configured": configured,
        "sources_by_status": {str(name): count for name, count in counts.items()},
        "stale_sources": stale,
        "oldest_last_success_at": oldest.isoformat() if oldest else None,
        "live_flag_enabled": live_enabled,
        "live_sources": live_sources,
        "live_fresh": live_fresh,
        "forecast_sources": len(forecast),
        "forecast_stale": forecast_stale,
        "forecast_solar_calls_last_hour": forecast_solar_calls,
    }


class SystemHealthView(APIView):
    """Snapshot of platform health for the admin System health tab.

    Admin-only: the payload names infrastructure details (broker backend,
    database engine and size) that only platform admins should see.
    """

    permission_classes = [IsAuthenticated, IsAdmin]

    def get(self, request, *args, **kwargs):
        return Response(
            {
                "database": _probe_database(),
                "celery": _probe_celery(),
                "mfa": _probe_mfa(),
                "email": _probe_email(),
                "backups": _probe_backups(),
                "supplementary": _probe_supplementary(),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        )
