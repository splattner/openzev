"""Prove complete routing before publishing any tenant projection."""

from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
from uuid import uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from allocation.validity import civil_date
from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event
from zev import access
from zev.locks import lock_meter_identities, lock_zev_key_share
from zev.models import MeteringPoint, NonImportedMeterId, Zev

from .envelope import profile_valid_on, read_envelope, validate_schema
from .intake import PENDING, Refused, audit, check_session, live, original, purge
from .models import ROUTE_FIELDS, SdatDelivery, SdatIntake, SdatMandate, SdatReceiptProof, SdatRoute


def route_key(message):
    return tuple(getattr(message, key) for key in ROUTE_FIELDS)


def inspect(item, renew=lambda: None):
    def stream():
        for data in original(item):
            yield data
            renew()

    fragments = read_envelope(stream())
    header = next(fragments)
    # Validate every block before routing.
    blocks = []
    for ordinal, block in enumerate(fragments):
        validate_schema(header, block)
        blocks.append(manifest_entry(ordinal, block))
    return header, blocks


def manifest_entry(ordinal, block):
    return {
        "ordinal": ordinal, "sha256": sha256(block.xml).hexdigest(),
        "source": block.source, "direction": block.direction,
        "community_id": block.community_id, "community_type": block.community_type,
        "first": civil_date(block.start).isoformat(),
        "last": civil_date(block.end - timedelta(microseconds=1)).isoformat(),
    }


def check_header(item, route, header):
    if route_key(header) != route_key(route):
        raise Refused("wrong_route", 400)
    # Absent a transport timestamp, admit only the edition current at custody.
    # Keep transmitted_at null. Later submission of an old edition requires proof.
    exchange = item.transmitted_at or item.received_at
    if not live(route, item.received_at) or not live(route, exchange) or exchange > item.received_at:
        raise Refused()
    if not profile_valid_on(route.profile, civil_date(exchange)):
        raise Refused("wrong_edition", 400)
    if header.created_at > exchange:
        raise Refused("future_document", 400)
    if item.zev_id and (
        civil_date(header.start) < item.period_start
        or civil_date(header.end - timedelta(microseconds=1)) > item.period_end
    ):
        raise Refused("wrong_period", 400)


def _identity(block):
    return tuple(block[key] for key in ("source", "direction", "community_id", "community_type"))


def authorise(item, route, blocks, *, lock=False):
    """Resolve every source using independent grants. Never filter out a foreign block."""
    check_session(item, route)
    now = timezone.now()
    mandates = route.mandates.filter(
        revoked_at=None, valid_from__lte=item.transmitted_at or item.received_at, valid_to__gt=now,
        source__in={block["source"] for block in blocks},
    ).exclude(reference="")
    if lock:
        mandates = mandates.select_for_update()
    by_identity = defaultdict(list)
    for grant in mandates:
        by_identity[(grant.source, grant.direction, grant.community_id, grant.community_type)].append(grant)
    groups = defaultdict(list)
    may_split = True
    for block in blocks:
        matches = [grant for grant in by_identity[_identity(block)]
                   if grant.supply_from <= date.fromisoformat(block["first"])
                   and date.fromisoformat(block["last"]) <= grant.supply_to]
        if len(matches) != 1:
            raise Refused()
        grant = matches[0]
        if item.zev_id and grant.zev_id != item.zev_id:
            raise Refused()
        may_split &= grant.allow_partition
        groups[grant.zev_id].append(dict(block))
    if not groups or (len(groups) > 1 and not may_split):
        raise Refused()
    if Zev.objects.filter(pk__in=groups, disabled_at=None).count() != len(groups):
        raise Refused()
    return groups


def _points(blocks):
    sources = {block["source"] for block in blocks}
    by_source = {}
    for point in MeteringPoint.objects.filter(Q(meter_id__in=sources) | Q(secondary_meter_id__in=sources)):
        for key in (point.meter_id, point.secondary_meter_id):
            if key in sources:
                if key in by_source:
                    raise Refused()
                by_source[key] = point
    return by_source


def _fits(point, zev_id, direction):
    return point.zev_id == zev_id and point.meter_type in (direction, "bidirectional")


def resolve(zev_id, blocks, confirmed=()):
    """Set each block's current point. Return one proposal per source that has none.

    A meter ID or alias wins over an earlier confirmation, and never leads to another community.
    An ID recorded as not imported needs no point: mark its blocks to be skipped. Settlement
    blocks name a community and never use this list.
    """
    skipped = set(NonImportedMeterId.objects.filter(
        zev_id=zev_id, meter_id__in={block["source"] for block in blocks if not block["community_id"]},
    ).values_list("meter_id", flat=True))
    by_source = _points(blocks)
    chosen = {(entry["source"], entry["direction"]): entry["point_id"] for entry in confirmed if entry.get("point_id")}
    targets = {str(key): point for key, point in MeteringPoint.objects.in_bulk(chosen.values()).items()}
    proposals = {}
    for block in blocks:
        key = block["source"], block["direction"]
        block.pop("skip", None)
        if block["source"] in skipped and not block["community_id"]:
            block.pop("point_id", None)
            block["skip"] = True
            continue
        point = by_source.get(block["source"])
        if point and not _fits(point, zev_id, block["direction"]):
            raise Refused()
        point = point or targets.get(chosen.get(key))
        if point and _fits(point, zev_id, block["direction"]):
            block["point_id"] = str(point.pk)
        else:
            block.pop("point_id", None)
            proposals.setdefault(key, {"id": str(uuid4()), "source": key[0], "direction": key[1]})
    return list(proposals.values())


def assign(delivery):
    """Match against current points, keep the confirmations that still apply and ask for the rest."""
    blocks = [dict(block) for block in delivery.manifest]
    try:
        missing = resolve(delivery.zev_id, blocks, delivery.proposals)
    except Refused:
        raise Refused("mapping_changed", 409) from None
    used = {(block["source"], block["direction"], block.get("point_id")) for block in blocks}
    kept = [entry for entry in delivery.proposals
            if entry.get("point_id") and (entry["source"], entry["direction"], entry["point_id"]) in used]
    delivery.manifest, delivery.proposals = blocks, kept + missing
    delivery.consumer_error = "mapping" if missing else ""
    delivery.consumer_attempt, delivery.consumer_due_at = 0, timezone.now()
    delivery.save(update_fields=["manifest", "proposals", "consumer_error", "consumer_attempt", "consumer_due_at"])


def reassign_source(zev_id, source):
    """Match this community's unfinished deliveries again after recording or removing a non-imported ID.

    Run in the transaction of that change, under the meter identity lock: no new delivery can
    appear meanwhile. Lock all rows of one kind before the next, in the order used elsewhere.
    """
    waiting = SdatDelivery.objects.filter(
        zev_id=zev_id, consumer="readings", consumed_at=None, consumer_error__in=(*PENDING, "mapping"),
        intake__state="stored", intake__purged_at=None,
    )
    found = [
        (pk, intake_id, route_id)
        for pk, intake_id, route_id, manifest in waiting.values_list("pk", "intake_id", "intake__route_id", "manifest")
        if any(block["source"] == source for block in manifest)
    ]
    if not found:
        return
    deliveries, intakes, routes = map(set, zip(*found))
    for model, keys in ((SdatRoute, routes), (SdatIntake, intakes)):
        list(model.objects.select_for_update().filter(pk__in=keys).order_by("pk").values_list("pk", flat=True))
    for delivery in waiting.select_for_update(of=("self",)).filter(pk__in=deliveries).order_by("pk"):
        try:
            assign(delivery)
        except Refused:
            continue  # Another source changed as well. The worker puts the delivery on hold.


def scoped_hash(blocks):
    digest = sha256(b"openzev-sdat-blocks-v1\0")
    for block in blocks:
        digest.update(bytes.fromhex(block["sha256"]))
    return digest.hexdigest()


def _document_key(header):
    return sha256("\0".join((header.sender, header.receiver, header.document_id)).encode()).hexdigest()


def _is_duplicate(item, existing, groups):
    """A fresh authorised pickup can rescue an unfinished document. Never replay a committed result."""
    previous = dict(existing.deliveries.values_list("zev_id", "sha256"))
    if existing.sha256 != item.sha256 or previous != {zev: scoped_hash(blocks) for zev, blocks in groups.items()}:
        raise Refused("document_conflict", 409)
    if not existing.deliveries.filter(consumed_at=None).exists():
        return True
    retired = existing.route_id != item.route_id and not live(existing.route, timezone.now())
    if existing.purged_at or (retired and existing.deliveries.filter(consumed_at__isnull=False).exists()):
        raise Refused("document_pending", 409)
    if not item.zev_id and (existing.zev_id or retired):
        # The old uploader or route can no longer be relied on. Rebuild every mapping under the new authority.
        existing.deliveries.all().delete()
        existing.document_key = None
        existing.state, existing.duplicate_of = "duplicate", item
        existing.revision += 1
        purge(existing)
        existing.save()
        audit(existing)
        return False
    return True


@transaction.atomic
def adopt(item_id, token, header, blocks):
    # Restore also takes the meter identity lock first. Never hold it during parsing or I/O.
    lock_meter_identities()
    route_id = SdatIntake.objects.values_list("route_id", flat=True).get(pk=item_id)
    route = SdatRoute.objects.select_for_update().get(pk=route_id)
    item = SdatIntake.objects.select_for_update().get(pk=item_id)
    if item.state != "inspecting" or item.token != token or item.due_at <= timezone.now():
        return
    check_header(item, route, header)
    groups = authorise(item, route, blocks, lock=True)
    # Cancellation locks its intake before the ZEV. Follow the same order for a prior copy.
    key = _document_key(header)
    existing = SdatIntake.objects.select_for_update().filter(document_key=key).exclude(pk=item.pk).first()
    access.lock_zevs(*groups)
    if item.zev_id:
        item.refresh_from_db()
    check_session(item, route)
    if Zev.objects.filter(pk__in=groups, disabled_at__isnull=False).exists():
        raise Refused()
    proposals = {}
    if route.document_type == "E66":
        proposals = {zev_id: resolve(zev_id, manifest) for zev_id, manifest in groups.items()}
    item.source_creation = header.created_at
    item.token = None
    item.revision += 1
    if existing and _is_duplicate(item, existing, groups):
        item.state, item.duplicate_of = "duplicate", existing
        purge(item)
    else:
        item.document_key = key
        item.state = "stored"
        # The whole original is proven. From here every community maps and imports on its own.
        for zev_id, manifest in groups.items():
            missing = proposals.get(zev_id, [])
            event = "needs_mapping" if missing else "stored"
            delivery = SdatDelivery.objects.create(
                intake=item, zev_id=zev_id, consumer="settlement" if route.process == "C40" else "readings",
                sha256=scoped_hash(manifest), manifest=manifest, consumer_due_at=timezone.now(),
                proposals=missing, consumer_error="mapping" if missing else "",
            )
            if not item.zev_id:
                record_audit_event(
                    action_category=AuditActionCategory.IMPORT, action_type=f"sdat.{event}",
                    target_type="metering.SdatDelivery", target_id=str(delivery.pk), zev=delivery.zev,
                    summary=f"SDAT delivery {event}.", source=AuditEventSource.CELERY,
                )
    item.save()
    audit(item, event="needs_mapping" if item.zev_id and any(proposals.values()) and item.state == "stored" else None)


@transaction.atomic
def confirm(delivery, proposal_id, point_id, request):
    lock_zev_key_share(delivery.zev_id)  # A restore of this community deletes the delivery.
    route = SdatRoute.objects.select_for_update().get(pk=delivery.intake.route_id)
    item = SdatIntake.objects.select_for_update().filter(pk=delivery.intake_id, purged_at=None).first()
    delivery = SdatDelivery.objects.select_for_update().filter(
        pk=delivery.pk, intake=item, consumer_error="mapping",
    ).first() if item else None
    if not delivery or not access.can_manage(request.user, delivery.zev_id):
        raise Refused("state_conflict", 409)
    authorise(item, route, delivery.manifest, lock=True)
    access.lock_zevs(delivery.zev_id)
    access.refresh_write_access(request.user, delivery.zev)
    if delivery.zev.is_disabled or not access.can_manage(request.user, delivery.zev):
        raise Refused()
    proposal = next((p for p in delivery.proposals if p["id"] == str(proposal_id)), None)
    point = MeteringPoint.objects.filter(pk=point_id).first()
    if not proposal or proposal.get("point_id") or not point or not _fits(point, delivery.zev_id, proposal["direction"]):
        raise Refused()
    proposal["point_id"] = str(point.pk)
    delivery.save(update_fields=["proposals"])
    record_audit_event(
        request=request, action_category=AuditActionCategory.IMPORT, action_type="sdat.mapped",
        target_type="metering.SdatDelivery", target_id=str(delivery.pk), zev=delivery.zev,
        summary="SDAT source mapping confirmed.", metadata={"proposal_id": proposal_id, "point_id": point_id},
    )
    if all(entry.get("point_id") for entry in delivery.proposals):
        assign(delivery)


def invalidate_for_restore(zev_id):
    """Clear this community's inbox and authority under the restore identity lock. Leave others alone."""
    SdatIntake.objects.filter(zev_id=zev_id).delete()
    SdatDelivery.objects.filter(zev_id=zev_id).delete()
    # The restored readings may predate these documents. Accept them again once nobody else holds a copy.
    SdatIntake.objects.filter(state="stored", deliveries=None).update(document_key=None)
    SdatMandate.objects.filter(zev_id=zev_id, revoked_at=None).update(revoked_at=timezone.now())
    SdatReceiptProof.objects.filter(zev_id=zev_id).delete()
