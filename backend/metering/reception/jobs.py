"""Recoverable inspection and transport polling. Celery messages contain opaque keys only."""

import logging
from datetime import timedelta
from functools import partial
from time import time
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event
from config.job_alerts import mark_job_failed
from config.logging import Event
from zev import access
from zev.locks import lock_sdat_capacity, lock_zev_key_share

from . import transport
from .envelope import InvalidEnvelope, read_envelope
from .intake import LEASE, MAX_ATTEMPTS, PENDING, Refused, audit, dispatch, live, purge, receive
from .models import SdatDelivery, SdatIntake, SdatRoute
from .routing import adopt, assign, inspect, route_key


logger = logging.getLogger(__name__)

POLL_INTERVAL = timedelta(minutes=2)
POLL_BACKOFF = timedelta(minutes=10)
AUTHORITY_RETRY = timedelta(hours=1)
FAILURE_MEMORY = 24 * 60 * 60
# Each import can hold a whole projection in memory. Leave workers free for other jobs.
IMPORTS_PER_SWEEP = 10


class LostLease(Exception):
    pass


def _record_failure(item):
    audit(item, failed=True)
    if item.state in {"failed", "quarantined"}:
        mark_job_failed()
        transaction.on_commit(partial(logger.warning, Event.SDAT_REVIEW, extra={"job_id": item.pk}))


@transaction.atomic
def claim(pk, revision):
    lock_sdat_capacity()
    item = SdatIntake.objects.select_for_update().filter(pk=pk, revision=revision).first()
    now = timezone.now()
    if (not item or item.state not in {"queued", "inspecting"}
            or item.due_at > now or item.expires_at <= now):
        return None
    if item.attempt >= MAX_ATTEMPTS:
        item.state, item.error, item.token = "failed", "worker", None
        item.save()
        _record_failure(item)
        return None
    busy = SdatIntake.objects.filter(state="inspecting", due_at__gt=now)
    if busy.filter(route=item.route).exists() or busy.count() >= 4:
        return None
    item.state, item.error, item.token = "inspecting", "", uuid4()
    item.due_at = now + LEASE
    item.revision += 1
    item.attempt += 1
    item.save()
    return item


@transaction.atomic
def finish_error(pk, token, exc):
    item = SdatIntake.objects.select_for_update().filter(
        pk=pk, token=token, state="inspecting", due_at__gt=timezone.now(),
    ).first()
    if not item:
        return
    item.token = None
    item.revision += 1
    if isinstance(exc, (Refused, InvalidEnvelope)):
        # Tell an uploader what to correct, never what another community's document or grant holds.
        private = isinstance(exc, Refused) and exc.status != 400 and exc.code != "uploader_access"
        item.error = "routing" if private and item.zev_id else exc.code
        item.state = "rejected" if item.zev_id else "quarantined"
        item.document_key = None
        item.deliveries.all().delete()
        if item.zev_id:
            purge(item)
    else:
        item.error = "worker"
        item.state = "queued" if item.attempt < MAX_ATTEMPTS else "failed"
        item.due_at = timezone.now() + timedelta(minutes=2 ** (item.attempt - 1))
    item.save()
    _record_failure(item)


def process(pk, revision):
    item = claim(pk, revision)
    if not item:
        return

    def renew():
        now = timezone.now()
        updated = SdatIntake.objects.filter(
            pk=pk, token=item.token, state="inspecting", due_at__gt=now,
        ).update(due_at=now + LEASE)
        if not updated:
            raise LostLease

    try:
        header, blocks = inspect(item, renew)
        adopt(pk, item.token, header, blocks)
    except LostLease:
        return
    except Exception as exc:
        # Neither Celery's result backend nor logs may receive parser/DB diagnostics.
        if not isinstance(exc, (Refused, InvalidEnvelope)):
            logger.warning(Event.SDAT_FAILED, extra={"job_id": item.pk, "exception_class": type(exc)})
        finish_error(pk, item.token, exc)


def _pickup(routes, channel, file, **evidence):
    # The bounded header selects a candidate only. Inspection still validates the
    # sealed original, every grant and the selected route before any publication.
    route = next(iter(routes.values()))
    if len(routes) > 1:
        try:
            header = next(read_envelope(iter(partial(file.read, 65536), b"")))
            route = routes.get(route_key(header), route)
        except InvalidEnvelope:
            # Malformed or unmatched files go through the same private quarantine.
            pass
        file.seek(0)
    receive(route, channel, file, **evidence)


def collect(route_id):
    endpoint = SdatRoute.objects.filter(pk=route_id).values_list("endpoint", flat=True).first()
    config = settings.SDAT_TRANSPORTS.get(endpoint)
    if not config:
        return
    mailbox = SdatRoute.objects.filter(endpoint=endpoint)
    with transaction.atomic():
        siblings = list(mailbox.select_for_update().order_by("pk"))
        now = timezone.now()
        routes = {route_key(row): row for row in siblings if live(row, now)}
        if not routes or any(row.next_poll > now for row in siblings):
            return
        deadline = now + LEASE
        mailbox.update(next_poll=deadline)
    failed_before = any(row.poll_error for row in routes.values())
    memory = f"sdat-pickup-failures:{endpoint}"
    recent = time() - FAILURE_MEMORY
    failures = {key: at for key, at in (cache.get(memory) or {}).items() if at > recent}
    interval, error = POLL_INTERVAL, ""
    try:
        channel = config.get("kind")
        if channel == "gateway":
            channel = f"{config.get('protocol')}_push"

        def seen(key):
            return SdatIntake.objects.filter(
                route__endpoint=endpoint, transport_id=key, sealed_at__isnull=False,
            ).exists()

        transport.poll(config, partial(_pickup, routes, channel), seen=seen, failures=failures)
    except transport.TransportError as exc:
        interval, error = POLL_BACKOFF, exc.reason
        logger.warning(Event.SDAT_PICKUP_FAILED, extra={"exception_class": exc.cause})
        if failed_before:  # One failed attempt is routine for a remote mailbox.
            mark_job_failed()
    cache.set(memory, failures, timeout=FAILURE_MEMORY)
    updated = mailbox.filter(next_poll=deadline).update(
        next_poll=timezone.now() + interval, poll_error=error,
    )
    if updated and any(bool(row.poll_error) != bool(error) for row in routes.values()):
        record_audit_event(
            action_category=AuditActionCategory.IMPORT, action_type="sdat.poll",
            target_type="metering.SdatRoute", target_id=str(route_id), summary=f"SDAT pickup {'failed' if error else 'recovered'}.",
            source=AuditEventSource.CELERY, status=AuditEventStatus.FAILED if error else AuditEventStatus.SUCCESS,
            metadata={"error": error},
        )


def consume(pk):
    from .delivery import consume_readings

    # A joined UPDATE can evaluate due-at in a subquery before waiting for another
    # claimant. Recheck the delivery under its row lock and release before parsing.
    with transaction.atomic():
        row = SdatDelivery.objects.select_for_update(of=("self",)).select_related("intake").only(
            "consumed_at", "consumer_error", "consumer_attempt", "consumer_due_at",
            "intake__state", "intake__purged_at", "intake__expires_at",
        ).filter(pk=pk, consumer="readings").first()
        now = timezone.now()
        if (not row or row.consumed_at or row.consumer_error not in PENDING or row.consumer_due_at > now
                or row.intake.state != "stored" or row.intake.purged_at or row.intake.expires_at <= now):
            return
        if row.consumer_attempt >= MAX_ATTEMPTS:
            row.consumer_error = "consumer_failed"
            row.save(update_fields=["consumer_error"])
            mark_job_failed()
            return
        row.consumer_error = ""
        row.consumer_attempt += 1
        row.consumer_due_at = now + LEASE
        row.save(update_fields=["consumer_error", "consumer_attempt", "consumer_due_at"])
    attempt = SdatDelivery.objects.filter(
        pk=pk, consumed_at=None, consumer_error="", consumer_attempt=row.consumer_attempt,
        consumer_due_at=row.consumer_due_at,
    )
    try:
        consume_readings(pk, attempt=row.consumer_attempt)
        return
    except Refused as exc:
        error = exc.code
        if error in PENDING:
            # Renewed authority or a corrected metering point lets the same delivery finish later.
            attempt.update(consumer_error=error, consumer_attempt=0, consumer_due_at=timezone.now() + AUTHORITY_RETRY)
            return
    except Exception as exc:
        logger.warning(Event.SDAT_FAILED, extra={"job_id": pk, "exception_class": type(exc)})
        if row.consumer_attempt < MAX_ATTEMPTS:
            return
        error = "consumer_failed"
    if attempt.update(consumer_error=error) and error != "projection_too_large":
        mark_job_failed()


@transaction.atomic
def retry_consumer(delivery, request):
    from .delivery import authorise_delivery

    lock_zev_key_share(delivery.zev_id)
    row = authorise_delivery(delivery.pk, delivery.zev_id, "readings", lock=True, mapped=False).delivery
    access.refresh_write_access(request.user, row.zev)
    if not access.can_manage(request.user, row.zev) or row.zev.is_disabled:
        raise Refused()
    if not row.can_retry_readings:
        raise Refused("state_conflict", 409)
    assign(row)
    record_audit_event(
        request=request, action_category=AuditActionCategory.IMPORT, action_type="sdat.retry",
        target_type="metering.SdatDelivery", target_id=str(row.pk), zev=row.zev,
        summary="SDAT processing restarted.",
    )


def sweep():
    from metering.tasks import consume_sdat_readings, poll_sdat_route

    now = timezone.now()
    expired = SdatIntake.objects.filter(purged_at=None, expires_at__lte=now)
    for pk in expired.values_list("pk", flat=True)[:100]:
        with transaction.atomic():
            item = expired.select_for_update().filter(pk=pk).first()
            if not item:
                continue
            if item.state not in {"stored", "duplicate", "quarantined"}:
                item.state = "expired"
            purge(item)
            item.save()
            audit(item, event="purged")
    for item in SdatIntake.objects.filter(
        state__in=["queued", "inspecting"], due_at__lte=now, expires_at__gt=now,
    ).order_by("due_at")[:100]:
        dispatch(item)
    ready = SdatDelivery.objects.filter(
        consumer="readings", consumed_at=None, consumer_error__in=PENDING, consumer_due_at__lte=now,
        intake__state="stored", intake__expires_at__gt=now, intake__purged_at=None,
    ).order_by("consumer_due_at")
    for key in ready.values_list("pk", flat=True)[:IMPORTS_PER_SWEEP]:
        consume_sdat_readings.delay(str(key))
    due_routes = SdatRoute.objects.filter(
        endpoint__in=settings.SDAT_TRANSPORTS, revoked_at=None,
        valid_from__lte=now, valid_to__gt=now, next_poll__lte=now,
    ).values_list("endpoint", "pk")
    for key in dict(due_routes).values():
        poll_sdat_route.delay(str(key))
