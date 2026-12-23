"""Celery tasks for supplementary energy data sources (SPEC §6.3).

``refresh_supplementary_sources`` is the beat entry: it fans out one
``sync_supplementary_source`` per pull source, so one unreachable vendor account cannot delay
the others. ``disable_orphaned_supplementary_sources`` is the consent boundary of ADR 0030:
when a participant no longer holds the metering point, their source stops.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from uuid import uuid4

from celery import shared_task
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event

from allocation.validity import civil_date

from .live import forecast as forecast_service
from .live import store as live_store
from .live.source_state import holder_gone, touch_last_seen
from .models import SourceHolder, SourceTarget, SupplementaryProvider, SupplementarySource, SupplementaryStatus
from .supplementary import permissions, sync
from .supplementary.providers import PROVIDERS
from .supplementary.providers import ForecastDeferred, ProviderAuthError, ProviderError, ProviderRateLimited
from .supplementary.stats import personal_windows

logger = logging.getLogger(__name__)

SOURCE_LOCK_SECONDS = 30 * 60
AUDIT_TARGET = "metering.SupplementarySource"


@contextmanager
def source_lock(source_id):
    """One sync per source at a time, as a cache lease (same pattern as ``dynamic_source_lock``)."""
    key = f"supplementary-source-lock:{source_id}"
    token = str(uuid4())
    acquired = cache.add(key, token, timeout=SOURCE_LOCK_SECONDS)
    try:
        yield acquired
    finally:
        # Do not delete a successor's lease if ours expired while we were still running.
        if acquired and cache.get(key) == token:
            cache.delete(key)


def source_audit_metadata(source) -> dict:
    """What every source audit event says about the source's shape."""
    return {"capabilities": source.capabilities, "target": source.target, "held_by": source.held_by}


def _audit_best_effort(source, action_type, summary, *, status, metadata=None):
    """Record the outcome without ever replacing it: a failed audit write must not fail a sync."""
    try:
        record_audit_event(
            action_category=AuditActionCategory.METERING,
            action_type=f"supplementary_source.{action_type}",
            target_type=AUDIT_TARGET,
            target=source,
            target_id=str(source.pk),
            target_display=source.display_name,
            source=AuditEventSource.CELERY,
            status=status,
            summary=summary,
            metadata={**source_audit_metadata(source), **(metadata or {})},
        )
    except Exception:  # pragma: no cover - defensive
        logger.exception("Could not record audit event for supplementary source %s", source.pk)


def sync_supplementary_source_impl(source_id, *, backfill: bool = False) -> dict:
    """Sync one source. Split out of the task so tests can call it directly.

    Raises ``ProviderError`` for anything the retry should pick up; an auth failure is final
    (the source is ``reconnect_required``) and returns normally.
    """
    source = (
        SupplementarySource.objects.select_related("metering_point", "zev", "participant").filter(pk=source_id).first()
    )
    if source is None:
        # Deleted between fan-out and execution.
        return {"source_id": str(source_id), "skipped": "missing"}

    with source_lock(source.pk) as acquired:
        if not acquired:
            return {"source_id": str(source.pk), "skipped": "busy"}
        base = {"zev_id": str(source.zev_id), "provider": source.provider, "backfill": backfill}
        try:
            result = sync.sync_source(source, backfill=backfill)
        except sync.SyncSkipped as skipped:
            return {"source_id": str(source.pk), "skipped": skipped.reason}
        except ProviderAuthError as exc:
            _audit_best_effort(
                source, "sync", f"Energy data sync needs a new key: {exc}",
                status=AuditEventStatus.FAILED, metadata={**base, "outcome": "reconnect_required"},
            )
            return {"source_id": str(source.pk), "error": "reconnect_required"}
        except ProviderError as exc:
            _audit_best_effort(
                source, "sync", f"Energy data sync failed: {exc}",
                status=AuditEventStatus.FAILED, metadata={**base, "outcome": "error"},
            )
            raise
        _audit_best_effort(
            source, "sync",
            f"Synced {result.accepted} reading(s) for {source.display_name}.",
            status=AuditEventStatus.SUCCESS, metadata={**base, **result.as_dict()},
        )
    return {"source_id": str(source.pk), **result.as_dict()}


@shared_task(bind=True, max_retries=2, default_retry_delay=600)
def sync_supplementary_source(self, source_id, backfill: bool = False):
    """Sync one source, retrying transient vendor problems.

    The next beat tick would pick a failure up anyway; retrying shortens the hole, and honours
    the vendor's ``Retry-After`` when it sent one.
    """
    try:
        return sync_supplementary_source_impl(source_id, backfill=backfill)
    except ProviderRateLimited as exc:
        raise self.retry(exc=exc, countdown=max(exc.retry_after, self.default_retry_delay))
    except ProviderError as exc:
        raise self.retry(exc=exc)


@shared_task
def refresh_supplementary_sources() -> dict:
    """Queue a sync for every enabled pull source, when the feature is on."""
    if not permissions.feature_enabled():
        return {"queued": 0, "skipped": "feature_off"}
    ids = list(
        SupplementarySource.objects.filter(enabled=True, provides_history=True)
        .exclude(provider=SupplementaryProvider.PUSH)
        .exclude(status=SupplementaryStatus.RECONNECT_REQUIRED)
        .filter(zev__disabled_at__isnull=True)
        .values_list("pk", flat=True)
    )
    for source_id in ids:
        sync_supplementary_source.delay(str(source_id))
    return {"queued": len(ids)}


#: A back-off is at least one pull interval, and never longer than this, whatever the vendor asks.
LIVE_BACKOFF_MAX_S = 15 * 60


def pull_live_source_impl(source_id) -> dict:
    """Pull one current-power sample for a Solar Manager source (SPEC-2026-live-energy-data §6.2).

    Never raises for vendor trouble and writes nothing per sample but the cache and, at coarse
    resolution, ``live_last_seen_at``. An auth failure is final for the whole source
    (``reconnect_required``, audited once because the next ticks skip it); a ``429`` backs the source
    off; anything else is a missed sample that simply expires, and does not touch ``last_error``, which
    belongs to the history sync.
    """
    if not permissions.live_feature_enabled():
        return {"source_id": str(source_id), "skipped": "feature_off"}
    source = (
        SupplementarySource.objects.select_related("metering_point", "zev", "participant")
        .filter(pk=source_id, provider=SupplementaryProvider.SOLAR_MANAGER)
        .first()
    )
    if source is None:
        return {"source_id": str(source_id), "skipped": "missing"}
    result = {"source_id": str(source.pk)}
    now = timezone.now()
    provider = PROVIDERS.get(source.provider)
    if provider is None:
        return {**result, "skipped": "no_provider"}
    if not source.enabled or not source.provides_live:
        return {**result, "skipped": "disabled"}
    if source.status == SupplementaryStatus.RECONNECT_REQUIRED:
        return {**result, "skipped": "reconnect_required"}
    if source.zev.disabled_at is not None:
        return {**result, "skipped": "zev_disabled"}
    if holder_gone(source, civil_date(now)):
        return {**result, "skipped": "holder_gone"}

    try:
        sample = provider.fetch_live(source)
    except ProviderAuthError as exc:
        sync.record_failure(source, SupplementaryStatus.RECONNECT_REQUIRED, str(exc), now=now)
        _audit_best_effort(
            source, "sync", f"Live data needs a new key: {exc}", status=AuditEventStatus.FAILED,
            metadata={"zev_id": str(source.zev_id), "provider": source.provider, "capability": "live",
                      "outcome": "reconnect_required"},
        )
        return {**result, "error": "reconnect_required"}
    except ProviderRateLimited as exc:
        wait = min(max(exc.retry_after, settings.LIVE_PULL_INTERVAL_S), LIVE_BACKOFF_MAX_S)
        live_store.set_backoff(source.pk, wait)
        logger.warning("Solar Manager is limiting live pulls for source %s; backing off %s s", source.pk, wait)
        return {**result, "error": "rate_limited", "backoff_s": wait}
    except ProviderError as exc:
        logger.warning("Live pull failed for source %s: %s", source.pk, exc)
        return {**result, "error": "unavailable"}

    live_store.put_sample(sample)
    touch_last_seen(source, now)
    if not source.provides_history and source.status in (SupplementaryStatus.PENDING, SupplementaryStatus.ERROR):
        # A live-only source has no sync to settle its status: a reading arriving is what "ok" means.
        SupplementarySource.objects.filter(pk=source.pk, enabled=True, status=source.status).update(
            status=SupplementaryStatus.OK, last_error="", updated_at=now
        )
    return {**result, "stored": True}


@shared_task(max_retries=0)
def pull_live_source(source_id):
    """Pull one live sample. No retries: the next beat tick is the retry, and a late sample is worthless."""
    return pull_live_source_impl(source_id)


@shared_task
def poll_live_sources() -> dict:
    """Queue a live pull for every watched Solar Manager source that is due (beat, ``LIVE_PULL_INTERVAL_S``).

    Demand-driven: a ZEV nobody has the live view open for (``store.is_watched``) costs no vendor
    calls.
    """
    if not permissions.live_feature_enabled():
        return {"queued": 0, "skipped": "feature_off"}
    candidates = (
        SupplementarySource.objects.filter(
            provider=SupplementaryProvider.SOLAR_MANAGER, enabled=True, provides_live=True,
            zev__disabled_at__isnull=True,
        )
        .exclude(status=SupplementaryStatus.RECONNECT_REQUIRED)
        .values_list("pk", "zev_id")
    )
    watched: dict = {}
    queued = 0
    for source_id, zev_id in candidates:
        if zev_id not in watched:
            watched[zev_id] = live_store.is_watched(zev_id)
        if not watched[zev_id] or live_store.in_backoff(source_id) or not live_store.claim_pull_slot(source_id):
            continue
        try:
            pull_live_source.delay(str(source_id))
        except Exception:  # a broker outage must not stop the other sources
            logger.exception("Could not queue a live pull for supplementary source %s", source_id)
            continue
        queued += 1
    return {"queued": queued}


def refresh_forecast_source_impl(source_id, *, force: bool = False) -> dict:
    """Fetch and store one source's production forecast (SPEC-2026-live-energy-data §6.3).

    ``force`` skips the minimum refresh interval of forecast.solar (a manual refresh); the call budget still
    applies. A source that provides only a forecast keeps its status like a history source; one that also
    provides history or live leaves ``status`` and ``last_error`` to those, except that an auth failure makes
    the whole source ``reconnect_required``. Nothing is audited per refresh.
    """
    source = (
        SupplementarySource.objects.select_related("metering_point__building", "zev").filter(pk=source_id).first()
    )
    if source is None or not source.provides_forecast or not source.enabled:
        return {"source_id": str(source_id), "skipped": "missing"}
    if not permissions.live_feature_enabled():
        return {"source_id": str(source_id), "skipped": "feature_off"}
    with source_lock(f"forecast-{source.pk}") as acquired:
        if not acquired:
            return {"source_id": str(source.pk), "skipped": "busy"}
        now = timezone.now()
        if source.provider == SupplementaryProvider.FORECAST_SOLAR and not force:
            fetched = forecast_service.latest_fetch([source.pk]).get(source.pk)
            if fetched is not None and (now - fetched).total_seconds() < settings.FORECAST_SOLAR_MIN_REFRESH_S:
                return {"source_id": str(source.pk), "skipped": "recent"}
        only_forecast = not (source.provides_history or source.provides_live)
        try:
            hours = forecast_service.fetch_hours(source)
        except ForecastDeferred:
            return {"source_id": str(source.pk), "skipped": "budget"}
        except ProviderAuthError as exc:
            sync.record_failure(source, SupplementaryStatus.RECONNECT_REQUIRED, str(exc))
            _audit_best_effort(
                source, "sync", f"Forecast needs a new key: {exc}", status=AuditEventStatus.FAILED,
                metadata={"zev_id": str(source.zev_id), "capability": "forecast", "outcome": "reconnect_required"},
            )
            return {"source_id": str(source.pk), "error": "reconnect_required"}
        except ProviderError as exc:
            if only_forecast:
                sync.record_failure(source, SupplementaryStatus.ERROR, str(exc))
            else:
                logger.warning("Forecast refresh failed for supplementary source %s: %s", source.pk, exc)
            return {"source_id": str(source.pk), "error": "provider"}
        stored = forecast_service.store_hours(source, hours, now)
        if only_forecast:
            sync.record_success(source, now)
        return {"source_id": str(source.pk), "stored": stored}


@shared_task(max_retries=0)
def refresh_forecast_source(source_id, force: bool = False):
    """The next beat tick is the retry; a forecast only changes slowly."""
    return refresh_forecast_source_impl(source_id, force=force)


@shared_task
def refresh_production_forecasts() -> dict:
    """Queue a forecast refresh for every enabled forecast source, oldest first (beat, ``FORECAST_REFRESH_INTERVAL_S``)."""
    if not permissions.live_feature_enabled():
        return {"queued": 0, "skipped": "feature_off"}
    ids = list(
        SupplementarySource.objects.filter(enabled=True, provides_forecast=True, zev__disabled_at__isnull=True)
        .exclude(status=SupplementaryStatus.RECONNECT_REQUIRED)
        .values_list("pk", flat=True)
    )
    fetched = forecast_service.latest_fetch(ids)
    ids.sort(key=lambda pk: (fetched.get(pk) is not None, fetched.get(pk) or timezone.now()))
    queued = 0
    for source_id in ids:
        try:
            refresh_forecast_source.delay(str(source_id))
        except Exception:  # a broker outage must not stop the other sources
            logger.exception("Could not queue a forecast refresh for supplementary source %s", source_id)
            continue
        queued += 1
    return {"queued": queued}


def queue_forecast_refresh(source, *, force: bool = False) -> None:
    """Queue a forecast refresh once the surrounding transaction commits."""
    if not source.provides_forecast:
        return

    def enqueue():
        try:
            refresh_forecast_source.delay(str(source.pk), force=force)
        except Exception:  # a broker outage must not fail the request that already committed
            logger.exception("Could not queue a forecast refresh for supplementary source %s", source.pk)

    transaction.on_commit(enqueue)


def queue_sync(source, *, backfill: bool = False) -> None:
    """Queue a sync once the surrounding transaction commits (never for a push source)."""
    if source.provider == SupplementaryProvider.PUSH or not source.provides_history:
        return

    def enqueue():
        try:
            sync_supplementary_source.delay(str(source.pk), backfill=backfill)
        except Exception:  # a broker outage must not fail the request that already committed
            logger.exception("Could not queue a sync for supplementary source %s", source.pk)

    transaction.on_commit(enqueue)


@shared_task
def disable_orphaned_supplementary_sources() -> dict:
    """Disconnect every source whose holder is gone.

    Run daily. The readings stay; the credential or push token is wiped.

    * A participant-held source stops when the participant no longer holds the metering point
      personally (reason ``assignment_ended``).
    * A ZEV-held source on a metering point stops once somebody holds it personally
      (reason ``personal_holder_assigned``): a household's live data must not keep flowing to
      the manager without the household's consent.
    * Grid connection point sources are never orphaned.
    """
    if not permissions.feature_enabled():
        return {"disabled": 0, "skipped": "feature_off"}
    now = timezone.now()
    today = timezone.localdate()
    disabled = 0
    for source in SupplementarySource.objects.filter(enabled=True).select_related("metering_point"):
        if source.target == SourceTarget.CONNECTION_POINT:
            continue
        if source.held_by == SourceHolder.ZEV:
            if not permissions.personally_held_today(source.metering_point, today):
                continue
            reason, text = "personal_holder_assigned", "a participant now holds the metering point"
        else:
            if any(start <= now < end for start, end in personal_windows(source)):
                continue
            reason, text = "assignment_ended", "the tenancy has ended"
        with transaction.atomic():
            # A concurrent departure may already have scrubbed the source.
            source = SupplementarySource.objects.select_for_update().filter(pk=source.pk, enabled=True).first()
            if source is None:
                continue
            source.disconnect()
            source.save()
            _audit_best_effort(
                source, "disconnect",
                f"Disconnected the energy data source for {source.display_name}: {text}.",
                status=AuditEventStatus.SUCCESS,
                metadata={"reason": reason, "zev_id": str(source.zev_id)},
            )
        disabled += 1
    return {"disabled": disabled}


@shared_task(ignore_result=True, soft_time_limit=780, time_limit=840)
def process_sdat_intake(intake_id, revision):
    from .reception.jobs import process

    process(intake_id, revision)


@shared_task(ignore_result=True, soft_time_limit=780, time_limit=840)
def poll_sdat_route(route_id):
    from .reception.jobs import collect

    collect(route_id)


@shared_task(ignore_result=True, soft_time_limit=780, time_limit=840)
def consume_sdat_readings(delivery_id):
    from .reception.jobs import consume

    consume(delivery_id)


@shared_task(ignore_result=True)
def sweep_sdat_intakes():
    from .reception.jobs import sweep

    sweep()
