"""Operator quarter-hours for one physical connection, independent of the allocation pool."""

import csv
import hashlib
import io
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from itertools import batched
from typing import NamedTuple

from django.conf import settings
from django.core import signing
from django.core.exceptions import ValidationError
from django.db.models import Count, F, Q
from django.db.models.functions import ExtractMinute, ExtractYear, TruncMinute
from django.utils.timezone import now

from zev.models import validate_meter_identities

from .models import BoundaryMeter, BoundaryReading, GridQuality, ReconciliationProfile

INTERVAL = timedelta(minutes=15)
# About three years of readings, and small enough for the default 10 MB proxy limit.
MAX_GRID_BYTES = 8 * 1024 * 1024
PREVIEW_SALT = "metering.boundary.preview"
HEADER = ["meter_id", "start", "import_kwh", "export_kwh", "quality"]
ENERGY = re.compile(r"[0-9]{1,8}(?:\.[0-9]{1,4})?")
INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(?::00)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])")


def valid_grid_start(ts):
    return 1900 <= ts.year <= 9998 and ts.minute % 15 == 0 and ts.second == ts.microsecond == 0


def validate_inventory(zev):
    """Raw restore bypasses model saves and the importer's one-current-pair check."""
    for meter in BoundaryMeter.objects.filter(zev=zev).select_related("zev"):
        meter.clean()
        if meter.released == meter.readings.filter(current=True).exists():
            raise ValidationError("Only grid meters with active readings may reserve an ID.")
    profiles = ReconciliationProfile.objects.filter(metering_point__zev=zev)
    for profile in profiles.select_related("metering_point__zev"):
        profile.clean()
    rows = BoundaryReading.objects.filter(meter__zev=zev)
    if rows.filter(current=True).values("timestamp").annotate(n=Count("*")).filter(n__gt=1).exists():
        raise ValidationError("Several grid meters cover the same interval.")
    batches = rows.values("batch_id").annotate(
        meters=Count("meter_id", distinct=True), files=Count("filename", distinct=True),
        receipts=Count("created_at", distinct=True), slots=Count("timestamp", distinct=True), revisions=Count("*"),
    )
    if batches.filter(Q(meters__gt=1) | Q(files__gt=1) | Q(receipts__gt=1) | Q(revisions__gt=F("slots"))).exists():
        raise ValidationError("A grid batch must contain distinct intervals from a single delivery.")
    if rows.alias(
        minute=ExtractMinute("timestamp", tzinfo=timezone.utc),
        year=ExtractYear("timestamp", tzinfo=timezone.utc),
    ).exclude(
        year__range=(1900, 9998), minute__in=(0, 15, 30, 45),
        timestamp=TruncMinute("timestamp", tzinfo=timezone.utc), quality__in=GridQuality.values,
    ).exists():
        raise ValidationError("Invalid grid interval or status.")


class BoundaryError(ValueError):
    def __init__(self, code, message, row=None):
        super().__init__(message)
        self.payload = {"code": code, "detail": message}
        if row is not None:
            self.payload["params"] = {"row": row}


class Pair(NamedTuple):
    import_kwh: Decimal
    export_kwh: Decimal
    quality: str


@dataclass
class Delivery:
    meter_id: str
    filename: str
    digest: str
    slots: dict[datetime, Pair]


def parse_delivery(upload) -> Delivery:
    """Require explicit units, both directions and an unambiguous interval convention."""
    if not upload or not upload.name or not upload.name.isprintable():
        raise BoundaryError("boundary_format", "Select a grid meter CSV file.")
    if upload.size > MAX_GRID_BYTES:
        raise BoundaryError("boundary_limit", "Grid meter file is too large.")
    upload.seek(0)
    digest = hashlib.file_digest(upload.file, "sha256").hexdigest()
    upload.seek(0)
    text = io.TextIOWrapper(upload.file, encoding="utf-8-sig", newline="")
    rows = csv.reader(text, strict=True)
    slots = {}
    meter_id = None
    qualities = GridQuality.values
    try:
        header = next(rows, None)
        if header == HEADER:
            offset = timedelta()
        elif header == ["meter_id", "end", *HEADER[2:]]:
            offset = INTERVAL
        else:
            raise BoundaryError("boundary_format", "Expected meter_id,start or end,import_kwh,export_kwh,quality.", 1)
        for number, row in enumerate(rows, 2):
            if number > settings.IMPORT_MAX_ROWS + 1:
                raise BoundaryError("boundary_limit", "Too many grid readings.", number)
            if len(row) != len(HEADER):
                raise BoundaryError("boundary_format", "Expected five columns.", number)
            identity, value, incoming, outgoing, quality = row
            if (not identity or identity != identity.strip() or len(identity) > 100 or not identity.isprintable()
                    or (meter_id is not None and identity != meter_id)):
                raise BoundaryError("boundary_format", "Expected one grid meter ID per file.", number)
            meter_id = identity
            if not INSTANT.fullmatch(value):
                raise BoundaryError("boundary_format", "Expected an ISO timestamp with Z or an offset.", number)
            ts = datetime.fromisoformat(value).astimezone(timezone.utc) - offset
            if not valid_grid_start(ts) or ts in slots:
                raise BoundaryError("boundary_format", "Invalid or repeated quarter-hour.", number)
            quality = quality or GridQuality.MEASURED
            if quality not in qualities or not ENERGY.fullmatch(incoming) or not ENERGY.fullmatch(outgoing):
                raise BoundaryError("boundary_format", "Expected two nonnegative kWh values and W or E.", number)
            slots[ts] = Pair(Decimal(incoming), Decimal(outgoing), quality)
    except BoundaryError:
        raise
    except (csv.Error, ValueError, OverflowError) as exc:
        raise BoundaryError("boundary_format", "Invalid grid CSV or timestamp.", rows.line_num) from exc
    finally:
        text.detach()
    if not slots:
        raise BoundaryError("boundary_format", "No grid readings found.")
    return Delivery(meter_id, upload.name, digest, slots)


def _current_rows(zev, slots):
    """Query exact keys even for sparse deliveries. Detect corrupt overlaps instead of picking one."""
    current = {}
    readings = BoundaryReading.objects.filter(meter__zev=zev, current=True)
    for chunk in batched(slots, 500):
        for row in readings.filter(timestamp__in=chunk).values_list(
            "timestamp", "id", "meter_id", "import_kwh", "export_kwh", "quality",
        ):
            ts, revision, meter_pk, *pair = row
            if ts in current:
                raise BoundaryError("boundary_conflict", "Several grid meters cover the same interval.")
            current[ts] = (revision, meter_pk, Pair(*pair))
    return current


def release_unused_meters(ids):
    """Keep retired readings attached to their source without reserving a mistyped ID forever."""
    BoundaryMeter.objects.filter(pk__in=ids).exclude(readings__current=True).update(released=True)


def _verify_preview(token, expected):
    try:
        if signing.loads(token, salt=PREVIEW_SALT, max_age=900) == expected:
            return
    except signing.BadSignature:
        pass
    raise BoundaryError("boundary_stale", "Preview the current file and grid readings again.")


def process_delivery(zev, actor, delivery, token, *, registering=False):
    """BoundaryView locks the ZEV for commits and the identity namespace for registration."""
    meter = BoundaryMeter.objects.filter(zev=zev, meter_id=delivery.meter_id).first()
    try:
        validate_meter_identities(
            meter_id=delivery.meter_id, exclude_boundary_pk=meter.pk if meter else None, grid_meter=True,
        )
    except ValidationError as exc:
        raise BoundaryError("boundary_conflict", "This grid meter ID is unavailable.") from exc

    current = _current_rows(zev, delivery.slots)
    # A correction can change the evidence without changing any preview count.
    versions = hashlib.sha256()
    pending = []
    superseded = []
    replaced_meters = set()
    for ts, pair in delivery.slots.items():
        previous = current.get(ts)
        if previous:
            revision, meter_pk, old_pair = previous
            versions.update(revision.bytes)
            if meter and meter.pk == meter_pk and pair == old_pair:
                continue
            superseded.append(revision)
            replaced_meters.add(meter_pk)
        else:
            versions.update(b"\0" * 16)
        pending.append((ts, pair))

    fingerprint = [str(zev.pk), str(actor.pk), delivery.filename, delivery.digest, versions.hexdigest(),
                   str(meter.pk) if meter else None]
    batch_id = None
    if token is not None:
        _verify_preview(token, fingerprint)
        if pending:
            if not registering and (meter is None or meter.released):
                raise BoundaryError("boundary_stale", "Preview the current grid meter again.")
            if meter is None:
                meter = BoundaryMeter.objects.create(zev=zev, meter_id=delivery.meter_id)
            elif meter.released:
                BoundaryMeter.objects.filter(pk=meter.pk).update(released=False)
            batch_id = uuid.uuid4()
            received = now()
            for chunk in batched(superseded, 500):
                BoundaryReading.objects.filter(pk__in=chunk, meter__zev=zev).update(current=False)
            release_unused_meters(replaced_meters - {meter.pk})
            for chunk in batched(pending, 500):
                BoundaryReading.objects.bulk_create([
                    BoundaryReading(
                        meter=meter, timestamp=ts, import_kwh=pair.import_kwh, export_kwh=pair.export_kwh,
                        quality=pair.quality, filename=delivery.filename, batch_id=batch_id, created_at=received,
                    )
                    for ts, pair in chunk
                ])

    return {
        "meter_id": delivery.meter_id,
        "first": min(delivery.slots).isoformat(),
        "last": max(delivery.slots).isoformat(),
        "added": len(pending) - len(superseded),
        "changed": len(superseded),
        "unchanged": len(delivery.slots) - len(pending),
        "estimated": sum(pair.quality == GridQuality.REPLACEMENT for _, pair in pending),
        "preview_token": signing.dumps(fingerprint, salt=PREVIEW_SALT) if token is None else "",
    }, batch_id, meter
