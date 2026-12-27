"""Admin health probes report failures individually so the other results stay visible."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from config.broker_health import probe_celery

from . import mfa_crypto, stored_credentials
from .installation_statistics import InstallationStatisticsPreviewSerializer, installation_statistics_preview
from .permissions import IsAdmin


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


def _probe_mfa() -> dict:
    """An unset key is expected until an instance enables TOTP (ADR 0021). A malformed one is a fault."""
    configured = bool(settings.MFA_ENCRYPTION_KEYS)
    malformed = configured and mfa_crypto.key_problem() is not None
    return {
        "status": "degraded" if malformed else "ok" if configured else "unknown",
        "encryption_key_configured": configured,
        "encryption_key_problem": malformed,
    }


def _probe_credentials() -> dict:
    """Check configuration only. The offline check reads all stored rows."""
    configured = bool(settings.CREDENTIAL_ENCRYPTION_KEYS)
    try:
        stored_credentials.keyring()
    except stored_credentials.InvalidKeyring:
        return {"status": "degraded" if configured else "unknown", "encryption_key_configured": configured}
    return {"status": "ok", "encryption_key_configured": True}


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
                "celery": probe_celery(),
                "mfa": _probe_mfa(),
                "credentials": _probe_credentials(),
                "email": _probe_email(),
                "backups": _probe_backups(),
                "supplementary": _probe_supplementary(),
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        )


class InstallationStatisticsPreviewView(APIView):
    """Preview local installation totals as a signed-in platform administrator. API keys are refused."""

    permission_classes = [IsAdmin]

    @extend_schema(auth=[{"CookieJwtAuth": []}], responses=InstallationStatisticsPreviewSerializer)
    def get(self, request):
        return Response(installation_statistics_preview())
