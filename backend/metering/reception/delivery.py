"""Trusted in-process consumers. Never expose a grant or original to an API."""

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from uuid import UUID

from django.db import transaction
from django.utils import timezone

from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event
from metering.importers import sdatch_importer as readings
from metering.models import ReadingDirection, SdatResultStatus
from notifications import producers
from zev import access
from zev.locks import lock_participant_links, lock_zev_key_share

from .envelope import read_envelope
from .intake import Refused, audit, original, purge
from .models import SdatDelivery, SdatIntake, SdatRoute
from .routing import _document_key, authorise, check_header, manifest_entry, resolve, scoped_hash


@dataclass(repr=False)
class _Grant:
    delivery: SdatDelivery
    item: SdatIntake
    route: SdatRoute

    def snapshot(self):
        return (
            self.item.pk, self.item.revision, self.item.sha256, self.item.length,
            self.item.document_key, self.item.source_creation, self.item.zev_id,
            self.item.actor_id, self.item.received_at, self.item.transmitted_at,
            self.route.pk, self.delivery.sha256, self.delivery.manifest,
        )


def authorise_delivery(delivery_id, zev_id, consumer, *, lock=False, mapped=True):
    """Recheck this delivery's own blocks against current authority and mappings.

    Other communities in the same original neither block nor extend it. Take the
    community key-share lock before the lock variant.
    """
    def fetch(model, **key):
        row = (model.objects.select_for_update() if lock else model.objects).filter(**key).first()
        if row is None:
            raise Refused()
        return row

    key = dict(pk=delivery_id, zev_id=zev_id, consumer=consumer)
    selected = SdatDelivery.objects.select_related("intake").filter(**key).first()
    if not selected:
        raise Refused()
    route = fetch(SdatRoute, pk=selected.intake.route_id)
    item = fetch(SdatIntake, pk=selected.intake_id)
    delivery = fetch(SdatDelivery, **key)
    grant = _Grant(delivery, item, route)
    if delivery.consumed_at:
        return grant  # The committed result outlives the authority and the original.
    if item.state != "stored":
        raise Refused()
    if lock:
        access.lock_zevs(zev_id)
    groups = authorise(item, route, delivery.manifest, lock=lock)
    if set(groups) != {zev_id}:
        raise Refused()
    if mapped and route.document_type == "E66":
        blocks = groups[zev_id]
        try:
            changed = resolve(zev_id, blocks, delivery.proposals) or blocks != delivery.manifest
        except Refused:
            changed = True
        if changed:
            raise Refused("mapping_changed")
    return grant


def _fragments(grant):
    """Yield this delivery's blocks. Exhaust to verify the digest of the whole original."""
    stream = read_envelope(original(grant.item))
    header = next(stream)
    check_header(grant.item, grant.route, header)
    if _document_key(header) != grant.item.document_key or header.created_at != grant.item.source_creation:
        raise Refused("checksum", 400)
    yield header
    expected = {entry["ordinal"]: entry for entry in grant.delivery.manifest}
    for ordinal, block in enumerate(stream):
        entry = expected.pop(ordinal, None)
        if entry is None:
            continue
        if any(entry.get(key) != value for key, value in manifest_entry(ordinal, block).items()):
            raise Refused("checksum", 400)
        yield block
    if expected or scoped_hash(grant.delivery.manifest) != grant.delivery.sha256:
        raise Refused("checksum", 400)


@transaction.atomic
def _publish(grant, header, commit):
    """Write under this community's locks only, then recheck everything just before the commit.

    Writing can take minutes. Until then, hold no lock that reception, revocation or
    metering point edits elsewhere wait for.
    """
    zev_id = grant.delivery.zev_id

    def recheck(*, lock=False):
        current = authorise_delivery(grant.delivery.pk, zev_id, grant.delivery.consumer, lock=lock)
        if current.snapshot() != grant.snapshot():
            raise Refused()
        delivery = current.delivery
        if not delivery.consumed_at:
            check_header(current.item, current.route, header)
            if (delivery.consumer_attempt != grant.delivery.consumer_attempt
                    or delivery.consumer_due_at != grant.delivery.consumer_due_at
                    or delivery.consumer_error != grant.delivery.consumer_error):
                raise RuntimeError("superseded_attempt")
        return current

    # One publication per community. Generation and credit notes number invoices
    # after billing inputs, so wait for them before any other lock.
    lock_participant_links(zev_id)
    lock_zev_key_share(zev_id)
    done = recheck().delivery
    if done.consumed_at:
        return done.result_id
    result_id, error = commit()
    if not isinstance(result_id, UUID):
        raise ValueError("missing_delivery_result")
    current = recheck(lock=True)
    delivery = current.delivery
    delivery.result_id = result_id
    delivery.consumer_error = error
    delivery.consumed_at = timezone.now()
    delivery.save(update_fields=["result_id", "consumer_error", "consumed_at"])
    record_audit_event(
        action_category=AuditActionCategory.IMPORT, action_type="sdat.consumed",
        target_type="metering.SdatDelivery", target_id=str(delivery.pk), zev=delivery.zev,
        status=AuditEventStatus.FAILED if error else AuditEventStatus.SUCCESS,
        summary="SDAT delivery processed.", source=AuditEventSource.CELERY,
        metadata={"consumer": delivery.consumer, "result_id": str(result_id), "error": error},
    )
    item = current.item
    if not item.deliveries.exclude(consumed_at__isnull=False, consumer_error="").exists():
        # Every community has its readings. Keep the original only while something needs explaining.
        purge(item)
        item.save(update_fields=["purged_at", "token"])
        audit(item, event="purged")
    return result_id


def consume_readings(delivery_id, *, attempt=None):
    """Worker entry. Only the local canonical E66 projection enters the importer."""
    zev_id = SdatDelivery.objects.filter(pk=delivery_id, consumer="readings").values_list("zev_id", flat=True).first()
    if not zev_id:
        raise Refused()
    grant = authorise_delivery(delivery_id, zev_id, "readings")
    delivery = grant.delivery
    if delivery.consumed_at:
        return delivery.result_id
    if attempt is not None and (delivery.consumer_attempt != attempt or delivery.consumer_error):
        return None

    fragments = _fragments(grant)
    header = next(fragments)
    with BytesIO() as stream:
        stream.name = f"{delivery.pk}.xml"
        stream.write(f'<{header.root} xmlns="http://www.strom.ch">'.encode())
        stream.write(header.xml)
        closing = f"</{header.root}>".encode()
        for block in fragments:
            if stream.tell() + len(block.xml) + len(closing) > readings.MAX_SDAT_DECOMPRESSED_BYTES:
                raise Refused("projection_too_large", 413)
            stream.write(block.xml)
        stream.write(closing)
        stream.seek(0)
        prepared = readings.prepare_sdatch(
            stream, delivery.zev, grant.item.actor, local_id=delivery.pk,
            non_imported={entry["source"] for entry in delivery.manifest if entry.get("skip")},
        )

    if any(issue["code"] in {readings.ISSUE_VALIDATION_UNAVAILABLE, readings.ISSUE_INTERNAL_ERROR}
           for issue in prepared.run.issues):
        raise RuntimeError("readings_unavailable")

    def commit():
        points = {
            (entry["source"], ReadingDirection.IN if entry["direction"] == "consumption" else ReadingDirection.OUT):
            UUID(entry["point_id"]) for entry in delivery.manifest if not entry.get("skip")
        }
        log = prepared.commit(points=points)
        transaction.on_commit(lambda: producers.notify_metering_data(log))
        transaction.on_commit(lambda: producers.notify_import_outcome(log))
        return log.pk, "readings_rejected" if log.result_status == SdatResultStatus.REJECTED else ""

    return _publish(grant, header, commit)


@dataclass(frozen=True)
class SettlementDelivery:
    delivery_id: UUID
    zev_id: UUID
    route_id: UUID
    channel: str
    transmitted_at: datetime | None
    sha256: str
    profile: str
    document_type: str
    status: str
    created_at: datetime
    received_at: datetime


def consume_settlement(delivery_id, zev_id, prepare):
    """Trusted C40 seam. prepare(metadata, blocks) must fully read (Block, point_id)
    pairs without publishing and return a no-argument database commit returning
    the local result UUID. E31 has no point_id. Never pass raw XML to a tenant.
    """
    grant = authorise_delivery(delivery_id, zev_id, "settlement")
    delivery = grant.delivery
    if delivery.consumed_at:
        return delivery.result_id
    # Verify the whole sealed stream before the consumer sees its first block.
    # A second pass avoids a potentially 500 MB temporary copy.
    verified = _fragments(grant)
    header = next(verified)
    for _ in verified:
        pass
    current = authorise_delivery(delivery_id, zev_id, "settlement")
    if current.snapshot() != grant.snapshot():
        raise Refused()
    fragments = _fragments(current)
    if next(fragments) != header:
        raise Refused()
    metadata = SettlementDelivery(
        delivery_id=delivery.pk, zev_id=delivery.zev_id, route_id=grant.route.pk,
        channel=grant.item.channel, transmitted_at=grant.item.transmitted_at,
        sha256=delivery.sha256, profile=grant.route.profile, document_type=header.document_type,
        status=header.status, created_at=header.created_at, received_at=grant.item.received_at,
    )
    exhausted = False

    def pairs():
        nonlocal exhausted
        for block, entry in zip(fragments, delivery.manifest, strict=True):
            yield block, UUID(entry["point_id"]) if "point_id" in entry else None
        exhausted = True

    commit = prepare(metadata, pairs())
    if not exhausted:
        raise Refused("incomplete", 409)
    return _publish(grant, header, lambda: (commit(), ""))
