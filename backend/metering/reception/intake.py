"""Shared, resumable byte custody for web sessions and transport adapters."""

from datetime import timedelta
from hashlib import sha256
from uuid import uuid4

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event
from zev import access
from zev.locks import lock_sdat_capacity, lock_zev_key_share

from .envelope import GZIP_LIMIT, XML_LIMIT
from .models import SdatChunk, SdatIntake, SdatReceiptProof, SdatRoute

CHUNK_LIMIT = 4 * 1024 * 1024
MAX_CHUNKS = 512
SESSION_TTL = timedelta(hours=24)
RETENTION = timedelta(days=30)
MAX_ATTEMPTS = 4
LEASE = timedelta(minutes=15)
# A readings delivery the worker still picks up by itself. Other errors wait for a person.
PENDING = ("", "not_authorised", "uploader_access", "mapping_changed")
# Reservations count before any data arrives. One community cannot use up the web share,
# and web uploads together leave half the space to central pickup.
WEB_SESSIONS, WEB_RECEIPTS, WEB_COMMUNITY_BYTES, WEB_BYTES = 4, 500, 1_000_000_000, 5_000_000_000
PICKUP_SESSIONS, PICKUP_RECEIPTS, PICKUP_ROUTE_BYTES = 8, 4096, 2_000_000_000
TOTAL_BYTES = 10_000_000_000


class Refused(Exception):
    def __init__(self, code="not_authorised", status=403):
        super().__init__(code)
        self.code = code
        self.status = status


def audit(item, *, request=None, failed=False, event=None, source=None):
    event = event or item.state
    record_audit_event(
        request=request, zev=item.zev, action_category=AuditActionCategory.IMPORT,
        source=source or (AuditEventSource.CELERY if request is None else AuditEventSource.API),
        action_type=f"sdat.{event}", target_type="metering.SdatIntake", target_id=str(item.pk),
        status=AuditEventStatus.FAILED if failed else AuditEventStatus.SUCCESS,
        summary=f"SDAT reception {event}.", metadata={"error": item.error, "channel": item.channel},
    )


def live(route, at):
    return route.revoked_at is None and route.valid_from <= at < route.valid_to


def check_session(item, route):
    now = timezone.now()
    if not live(route, now) or item.purged_at or item.expires_at <= now:
        raise Refused()
    if item.channel == "web":
        if not route.web_enabled or item.zev.is_disabled:
            raise Refused()
        if not item.actor_id or not item.actor.is_active or not access.can_manage(item.actor, item.zev_id):
            raise Refused("uploader_access")


def _full(route, zev, length):
    """Check the caller's own share first, then the installation. Hold the capacity lock."""
    active = SdatIntake.objects.filter(purged_at=None)

    def exceeds(rows, limit):
        return (rows.aggregate(size=Sum("length"))["size"] or 0) + length > limit

    web = active.filter(channel="web")
    if zev:
        own, sessions, receipts, size = web.filter(zev=zev), WEB_SESSIONS, WEB_RECEIPTS, WEB_COMMUNITY_BYTES
    else:
        own = active.filter(route=route, zev=None)
        sessions, receipts, size = PICKUP_SESSIONS, PICKUP_RECEIPTS, PICKUP_ROUTE_BYTES
    return (own.filter(state="receiving").count() >= sessions or own.count() >= receipts or exceeds(own, size)
            or (zev and exceeds(web, WEB_BYTES)) or exceeds(active, TOTAL_BYTES))


@transaction.atomic
def reserve(*, route_id, length, sha256, request=None, zev=None, period_start=None, period_end=None,
            receipt_ref=None, channel="web", transport_id=None, received_at=None, transmitted_at=None, proof=""):
    lock_sdat_capacity()
    route = SdatRoute.objects.select_for_update().filter(pk=route_id).first()
    now = timezone.now()
    if not route or not live(route, now):
        raise Refused()
    if not 0 < length <= XML_LIMIT:
        raise Refused("file_too_large", 413)
    restart = None
    if channel == "web":
        if not route.web_enabled or not zev or zev.is_disabled or not access.can_manage(request.user, zev):
            raise Refused()
        if not route.mandates.filter(
            zev=zev, valid_from__lte=now, valid_to__gt=now, revoked_at=None,
            supply_from__lte=period_end, supply_to__gte=period_start,
        ).exists():
            raise Refused()
        if receipt_ref:
            evidence = SdatReceiptProof.objects.filter(pk=receipt_ref, route=route, zev=zev, sha256=sha256).first()
            if not evidence or not evidence.transmitted_at <= evidence.received_at <= now:
                raise Refused()
            transmitted_at, received_at, proof = evidence.transmitted_at, evidence.received_at, evidence.reference
        transport_id = str(uuid4())
    elif not transport_id or not received_at or received_at > now or (transmitted_at and transmitted_at > received_at):
        raise Refused()
    else:
        existing = SdatIntake.objects.select_for_update().filter(route=route, transport_id=transport_id).first()
        if existing:
            if (existing.sha256, existing.length) != (sha256, length):
                raise Refused("transport_conflict", 409)
            if existing.sealed_at or existing.expires_at > now:
                return existing
            # Closed remote files may still be present after local staging timed out.
            # Reuse their immutable receipt and identity, but start at byte zero.
            purge(existing)
            existing.state = "expired"
            existing.save()
            restart = existing
    if _full(route, zev, length):
        raise Refused("capacity", 429)
    if restart:
        restart.offset = 0
        restart.state = "receiving"
        restart.purged_at = None
        restart.expires_at = now + SESSION_TTL
        restart.revision += 1
        restart.save()
        audit(restart)
        return restart
    item = SdatIntake.objects.create(
        route=route, zev=zev, actor=request.user if request else None,
        channel=channel, transport_id=transport_id, received_at=received_at, transmitted_at=transmitted_at,
        proof=proof, period_start=period_start, period_end=period_end, length=length, sha256=sha256,
        created_at=now, expires_at=now + SESSION_TTL,
    )
    audit(item, request=request)
    return item


@transaction.atomic
def append(item_id, offset, total, digest, data):
    if not data or len(data) > CHUNK_LIMIT or sha256(data).hexdigest() != digest:
        raise Refused("invalid_chunk", 400)
    item = SdatIntake.objects.select_for_update().get(pk=item_id)
    check_session(item, item.route)
    if total != item.length or offset + len(data) > total or item.state != "receiving":
        raise Refused("range_conflict", 409)
    if item.offset != offset:
        if item.chunks.filter(offset=offset, sha256=digest).exists():
            return item
        raise Refused("range_conflict", 409)
    if not offset and total > GZIP_LIMIT and (len(data) < 2 or data.startswith(b"\x1f\x8b")):
        raise Refused("file_too_large", 413)
    if item.chunks.count() >= MAX_CHUNKS:
        raise Refused("too_many_chunks", 413)
    SdatChunk.objects.create(intake=item, offset=offset, sha256=digest, data=data)
    item.offset += len(data)
    item.revision += 1
    item.save(update_fields=["offset", "revision"])
    return item


def original(item):
    """Exhaust this iterator before making the data visible."""
    digest = sha256()
    offset = 0
    for chunk in item.chunks.order_by("offset").iterator(chunk_size=1):
        data = bytes(chunk.data)
        if chunk.offset != offset or sha256(data).hexdigest() != chunk.sha256:
            raise Refused("checksum", 400)
        digest.update(data)
        offset += len(data)
        yield data
    if offset != item.length or digest.hexdigest() != item.sha256:
        raise Refused("checksum", 400)


def dispatch(item):
    from metering.tasks import process_sdat_intake

    def publish():
        try:
            process_sdat_intake.delay(str(item.pk), item.revision)
        except Exception:
            # The queued database row is the outbox. Beat will pick it up.
            return

    transaction.on_commit(publish)


def queue(item, request=None, *, source=None):
    item.state, item.error, item.token = "queued", "", None
    item.attempt = 0
    item.due_at = timezone.now()
    item.revision += 1
    item.save()
    audit(item, request=request, source=source)
    dispatch(item)


def seal(item, request=None):
    if item.state != "receiving" and not item.sealed_at:
        raise Refused("state_conflict", 409)
    if item.offset != item.length:
        raise Refused("incomplete", 409)
    if item.sealed_at:
        return item
    # The worker checks the declared digest of the whole original before routing it.
    with transaction.atomic():
        item = SdatIntake.objects.select_for_update().get(pk=item.pk)
        check_session(item, item.route)
        if item.sealed_at:
            return item
        if item.state != "receiving":
            raise Refused("state_conflict", 409)
        item.sealed_at = timezone.now()
        item.received_at = item.received_at or item.sealed_at
        item.expires_at = item.sealed_at + RETENTION
        queue(item, request)
        return item


def purge(item):
    item.chunks.all().delete()
    item.purged_at = timezone.now()
    item.token = None
    if item.state == "stored":
        item.deliveries.filter(
            consumed_at=None, consumer_error__in=(*PENDING, "mapping"),
        ).update(consumer_error="original_expired", proposals=[])
        if not item.deliveries.filter(consumed_at__isnull=False).exists():
            item.document_key = None  # Nobody has a result, so the document may be sent again.
    elif item.state != "duplicate":
        item.deliveries.all().delete()
        item.document_key = None


@transaction.atomic
def control(item, action, request):
    lock_zev_key_share(item.zev_id)
    item = SdatIntake.objects.select_for_update().get(pk=item.pk, zev_id=item.zev_id, channel="web")
    access.lock_zevs(item.zev_id)
    access.refresh_write_access(request.user, item.zev)
    if item.zev.is_disabled or not access.can_manage(request.user, item.zev):
        raise Refused()
    waiting = item.state == "stored" and not item.purged_at and item.deliveries.filter(
        consumed_at=None,
    ).exclude(consumer_error="").exists()
    if action == "cancel" and (waiting or item.state in {"receiving", "queued", "inspecting", "failed"}):
        item.state, item.error = "cancelled", ""
        item.revision += 1
        purge(item)
        item.save()
        audit(item, request=request)
    elif action == "resume" and item.state == "failed":
        check_session(item, item.route)
        queue(item, request)
    else:
        raise Refused("state_conflict", 409)
    return item


def receive(route, channel, file, **evidence):
    """Adapter entry point. A repeated pickup can finish a partially copied object."""
    digest = sha256()
    size = 0
    while data := file.read(CHUNK_LIMIT):
        size += len(data)
        if size > XML_LIMIT:
            raise Refused("file_too_large", 413)
        digest.update(data)
    item = reserve(route_id=route.pk, length=size, sha256=digest.hexdigest(), channel=channel, **evidence)
    if item.state == "receiving":
        file.seek(item.offset)
        while data := file.read(CHUNK_LIMIT):
            item = append(item.pk, item.offset, size, sha256(data).hexdigest(), data)
        item = seal(item)
    return item
