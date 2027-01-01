"""Import a transfer archive as a new ZEV.

Two rules shape everything here.

**Import always creates a new ZEV with new ids.** It therefore cannot overwrite
or collide with live billing data by construction, which is what makes the
feature safe to hand to a ZEV owner rather than admins only. The price is that
this is a *copy*, not a restore: anything holding an old id — audit events,
external references, bookmarked URLs — does not follow. The manifest keeps the
original ids so an in-place restore stays available as a later feature.

**The whole import is one transaction.** The issue asked for all-or-nothing per
section; this goes further because the sections share a ZEV. A tariff section
that failed after participants had been committed would leave a half-populated
community behind that somebody then has to notice and delete. Every failure
from every section is still collected and reported in one response, so an
archive with several problems takes one round trip to diagnose.
"""

import csv
import hashlib
import io
import json
import logging
import re
import uuid
import zipfile
from datetime import UTC, date, timedelta
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.conf import settings
from django.db import DataError, IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from config.logging import Event
from config.ui_notices import UiNotice, notice_data
from inbox.models import DeliveredDocument, DocumentKind
from inbox.services import discard_file, store_file
from invoices.bank_balances import BankSnapshot
from invoices.models import (
    InvoiceReadingImpact,
    BankPaymentReference, BankTransaction, Charge, Credit, CreditApplication, Invoice, InvoiceDynamicSourceEvidence, InvoiceItem,
    InvoicePdfStatus, InvoiceStatus, ItemisedBankEntry, Payment,
)
from tariffs.dynamic.diagnostics import normalize_fetch_diagnostics
from tariffs.dynamic.evidence import lock_sources, record_invoice_evidence
from metering.boundary import valid_grid_start, validate_inventory
from metering.importers.csv_importer import _parse_datetime_utc, _parse_decimal
from metering.importers.limits import (
    MAX_REPORTED_ERRORS,
    MAX_UPLOAD_BYTES,
    mb,
    reject_unsafe_member_path,
    validate_zip,
)
from metering.models import (
    BoundaryMeter,
    BoundaryReading,
    ImportLog,
    ImportSource,
    MeterReading,
    QuarantinedReading,
    ReadingDirection,
    ReadingResolution,
    ReconciliationProfile,
    SupplementaryProvider,
    SupplementaryReading,
    SupplementarySource,
)
from tariffs.dynamic.adapters import DynamicApiVersion
from tariffs.dynamic.models import DynamicTariffSource, FetchStatus
from tariffs.dynamic.protocol import V2_PRODUCT_REQUIRED
from tariffs.models import BillingMode, PeriodType, Tariff, TariffPeriod
from zev.models import (
    PARTY_FACADE_FIELDS, SINGLE_HOLDER_ROLES, Building, MeteringPoint, MeteringPointAssignment, Participant, Party, PvPlane,
    VatMode, Zev, ZevPartyRole, ZevType,
)

logger = logging.getLogger(__name__)

from ..access import grant_manager
from ..tasks import trigger_building_geocode_if_address_present
from ..buildings import assign_buildings_from_participants, default_building, ensure_initial_building
from .export import credit_pdf_member_name, delivered_document_member_name, pdf_member_name
from .schema import (
    ASSIGNMENT_FIELDS,
    BANK_TRANSACTION_FIELDS,
    BANK_TRANSACTIONS_FILE,
    BOUNDARY_CONFIG_FILE,
    BOUNDARY_COUNTS,
    BOUNDARY_READINGS_FILE,
    BOUNDARY_READING_CSV_COLUMNS,
    BUILDING_FIELDS,
    BUILDINGS_FILE,
    DYNAMIC_SOURCE_FIELDS,
    CHARGE_FIELDS,
    INVOICE_FIELDS,
    INVOICE_ITEM_FIELDS,
    PAYMENT_FIELDS,
    CREDIT_APPLICATION_FIELDS,
    CREDIT_FIELDS,
    DELIVERED_DOCUMENT_FIELDS,
    MANIFEST_NAME,
    METERING_POINT_FIELDS,
    LEGACY_PARTICIPANT_FIELDS,
    PARTICIPANT_FIELDS,
    PV_PLANE_FIELDS,
    PARTIES_FILE,
    PARTY_FIELDS,
    PARTY_ROLE_FIELDS,
    PARTY_ROLES_FILE,
    QUARANTINE_DIR,
    READINGS_DIR,
    READING_CSV_COLUMNS,
    SECTION_CHARGES,
    SECTION_DELIVERED_DOCUMENTS,
    SECTION_FILES,
    SECTION_INVOICE_PDFS,
    SECTION_INVOICES,
    SECTION_METERING_POINTS,
    SECTION_PARTICIPANTS,
    SECTION_READINGS,
    SECTION_SUPPLEMENTARY,
    SECTION_TARIFFS,
    SECTION_ZEV,
    SUBCOUNT_SECTIONS,
    SUPPLEMENTARY_READING_CSV_COLUMNS,
    SUPPLEMENTARY_READINGS_DIR,
    SUPPLEMENTARY_SOURCE_FIELDS,
    TARIFF_FIELDS,
    TARIFF_PERIOD_FIELDS,
    ZEV_FIELDS,
    ArchiveError,
    check_dependencies,
    check_format_version,
    normalise_sections,
)

READING_BATCH_SIZE = 2000

# ``MeterReading.energy_kwh`` is a DecimalField(max_digits=12, decimal_places=4):
# the largest representable value is 99999999.9999. ``_parse_decimal`` rounds to
# four decimal places, so 99999999.99995 becomes 100000000.0000 and would fail
# at the database as a DataError — after the whole batch had been submitted.
# The per-row check below has to catch that, not the database.
MAX_ENERGY_KWH = Decimal("99999999.9999")

# A malformed readings file can produce one error per row. The response has to
# stay a response, so the list is capped and the true total reported alongside.

# Upload hardening limits — rationale: docs/specs/2026-03-metering-import-and-quality.md §4.4.
MAX_TRANSFER_DECOMPRESSED_BYTES = getattr(settings, "TRANSFER_MAX_DECOMPRESSED_MB", 500) * 1024 * 1024
MAX_TRANSFER_MEMBERS = 500
MAX_TRANSFER_COMPRESSED_BYTES = MAX_UPLOAD_BYTES
MAX_TRANSFER_RATIO = 500


def validate_archive_members(zf, *, error_cls=ArchiveError):
    infos = validate_zip(
        zf,
        label="Archive",
        max_members=MAX_TRANSFER_MEMBERS,
        max_total_bytes=MAX_TRANSFER_DECOMPRESSED_BYTES,
        max_ratio=MAX_TRANSFER_RATIO,
        error_cls=error_cls,
    )
    for info in infos:
        reject_unsafe_member_path(info.filename, error_cls=error_cls)


def open_archive(fileobj):
    """Open a transfer archive, validating limits first.

    Raises ``ArchiveError`` when the file is too large, has too many members,
    exceeds decompressed-size or compression-ratio limits, or contains unsafe
    member paths.
    """
    fileobj.seek(0)
    size_hint = getattr(fileobj, "size", None)
    if size_hint is not None and size_hint > MAX_TRANSFER_COMPRESSED_BYTES:
        raise ArchiveError(
            f"Archive too large ({mb(size_hint)}). Maximum compressed size is {mb(MAX_TRANSFER_COMPRESSED_BYTES)}."
        )
    try:
        zf = zipfile.ZipFile(fileobj)
    except zipfile.BadZipFile as exc:
        raise ArchiveError(UiNotice("The uploaded file is not a valid ZIP archive.", "archive_invalid_zip")) from exc
    try:
        validate_archive_members(zf)
    except BaseException:
        zf.close()
        raise
    return zf


class ImportFailed(Exception):
    """Collected failures; the transaction is rolled back and nothing is created."""

    def __init__(self, errors, *, total_errors=None):
        self.errors = errors
        self.total_errors = total_errors if total_errors is not None else len(errors)
        super().__init__(self.summary)

    @property
    def summary(self):
        shown = len(self.errors)
        if self.total_errors > shown:
            return f"Import rejected: {self.total_errors} problems found (showing the first {shown})."
        return f"Import rejected: {self.total_errors} {'problem' if self.total_errors == 1 else 'problems'} found."


class _Collector:
    """Accumulates per-entry failures, keeping only the first MAX_REPORTED_ERRORS."""

    def __init__(self):
        self.errors = []
        self.total = 0
        self.warnings = []

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)

    def add(self, section, position, label, detail):
        self.total += 1
        if len(self.errors) < MAX_REPORTED_ERRORS:
            errors = _normalise(detail)
            self.errors.append(
                {
                    "section": section,
                    "position": position,
                    "label": label,
                    "errors": errors,
                    "diagnostics": {field: [notice_data(value) for value in values]
                                    for field, values in errors.items()},
                }
            )

    def __bool__(self):
        return self.total > 0


def _normalise(detail):
    if isinstance(detail, DjangoValidationError):
        if hasattr(detail, "message_dict"):
            messages = detail.message_dict
            for field, errors in detail.error_dict.items():
                for index, error in enumerate(errors):
                    if error.code == "duplicate_payment_reference":
                        messages[field][index] = UiNotice(messages[field][index], error.code)
            return messages
        return {"__all__": list(detail.messages)}
    if isinstance(detail, dict):
        return detail
    return {"__all__": [str(detail)]}


# ── Reading the archive ────────────────────────────────────────────────────


def _unreadable_member(name, exc):
    code = "archive_corrupt" if isinstance(exc, zipfile.BadZipFile) else "archive_csv_invalid"
    return UiNotice(f"Unreadable readings file: {exc}", code, member=name)


def _read_member(archive, name):
    """Read one member, turning zip-level failures into ``ArchiveError``.

    ``ZipFile.read`` raises ``BadZipFile`` for members whose payload fails its
    CRC check — a truncated or corrupted upload — and that is not a subclass of
    the exceptions the callers otherwise translate, so without this a damaged
    archive would surface as an unhandled 500 instead of a readable message.
    """
    try:
        return archive.read(name)
    except zipfile.BadZipFile as exc:
        raise ArchiveError(UiNotice(f"{name} is corrupt or truncated: {exc}", "archive_corrupt", member=name)) from exc


def _load_json_document(archive, name, *, missing_message):
    """Read and JSON-parse one member, or raise ``ArchiveError``.

    Missing members and members whose payload fails its CRC check
    (``BadZipFile``) or is not UTF-8 JSON become readable errors rather than
    unhandled exceptions.
    """
    try:
        raw = _read_member(archive, name)
    except KeyError as exc:
        raise ArchiveError(missing_message) from exc
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ArchiveError(f"{name} is not readable JSON: {exc}") from exc


def read_manifest(archive):
    manifest = _load_json_document(
        archive,
        MANIFEST_NAME,
        missing_message=f"This ZIP file is not an openZEV export: it has no {MANIFEST_NAME}.",
    )
    if not isinstance(manifest, dict):
        raise ArchiveError(f"{MANIFEST_NAME} must contain a JSON object.")

    check_format_version(manifest.get("format_version"))

    sections = manifest.get("sections")
    if not isinstance(sections, list) or not sections:
        raise ArchiveError(f"{MANIFEST_NAME} does not list any sections.")
    manifest["sections"] = list(normalise_sections(sections))

    # ``counts`` is the manifest's integrity record: an archive without it can
    # quietly import missing section contents, defeating the verification step.
    # It must be present, a plain object of non-negative integers, and account
    # for every declared section. ``zev`` is the one exemption because the
    # exporter counts sections that hold lists - the settings section is a
    # single object and carries no count.
    counts = manifest.get("counts")
    if not isinstance(counts, dict):
        raise ArchiveError(f"{MANIFEST_NAME} must record section counts as a JSON object.")
    for key, value in counts.items():
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ArchiveError(
                f"{MANIFEST_NAME} count for '{key}' must be a non-negative integer."
            )
    for section in manifest["sections"]:
        if section == SECTION_ZEV:
            continue
        if section not in counts:
            raise ArchiveError(
                f"{MANIFEST_NAME} does not record a count for section '{section}'."
            )

    if manifest["format_version"] >= 9 and SECTION_READINGS in manifest["sections"] and "quarantined_readings" not in counts:
        raise ArchiveError(f"{MANIFEST_NAME} does not record a count for 'quarantined_readings'.")
    if manifest["format_version"] >= 20 and SECTION_READINGS in manifest["sections"]:
        for name in BOUNDARY_COUNTS:
            if name not in counts:
                raise ArchiveError(f"{MANIFEST_NAME} does not record a count for '{name}'.")

    source_zev = manifest.get("source_zev")
    if source_zev is not None and not isinstance(source_zev, dict):
        raise ArchiveError(f"{MANIFEST_NAME} 'source_zev' must be a JSON object.")

    return manifest


def inspect_archive(fileobj):
    """Read an archive's manifest without importing anything.

    Lets the UI show what an archive contains and pre-select its sections
    before the user commits to creating a ZEV.
    """
    with open_archive(fileobj) as archive:
        return read_manifest(archive)


def _load_json(archive, name, *, expect_list=True):
    payload = _load_json_document(
        archive,
        name,
        missing_message=f"The archive is missing {name}, which its manifest says it contains.",
    )
    if expect_list and not isinstance(payload, list):
        raise ArchiveError(f"{name} must contain a JSON array.")
    if not expect_list and not isinstance(payload, dict):
        raise ArchiveError(f"{name} must contain a JSON object.")
    return payload


def _pick(raw, names, position, section):
    if not isinstance(raw, dict):
        raise ArchiveError(f"Entry {position} in the {section} section is not a JSON object.")
    return {name: raw.get(name) for name in names if raw.get(name) is not None}


# ── Section importers ──────────────────────────────────────────────────────


def _import_parties(archive, zev, collector):
    """Create every party of a format-5 archive, returning ``archive id -> party``."""
    id_map = {}
    for position, raw in enumerate(_load_json(archive, PARTIES_FILE), start=1):
        fields = _pick(raw, PARTY_FIELDS, position, "parties")
        label = fields.get("organisation_name") or f"{fields.get('first_name', '')} {fields.get('last_name', '')}".strip() or f"#{position}"
        source_id = str(raw["id"]) if raw.get("id") else None
        if source_id is None or source_id in id_map:
            collector.add(SECTION_PARTICIPANTS, position, label, {"id": [f"Missing or duplicate party id '{source_id or ''}'."]})
            continue
        party = Party(zev=zev, **fields)
        try:
            with transaction.atomic():
                party.full_clean(exclude=["zev"])
                party.save()
        except (DjangoValidationError, ValueError, TypeError) as exc:
            collector.add(SECTION_PARTICIPANTS, position, label, exc)
            continue
        id_map[source_id] = party
    return id_map


def _import_party_roles(archive, zev, parties_by_archive_id, collector, buildings_by_archive_id=None):
    """Create the dated roles of a format-5 archive; returns how many."""
    entries = []
    for position, raw in enumerate(_load_json(archive, PARTY_ROLES_FILE), start=1):
        fields = _pick(raw, PARTY_ROLE_FIELDS, position, "party_roles")
        label = f"{fields.get('role', '')} #{position}"
        party = parties_by_archive_id.get(str(raw.get("party_id") or ""))
        if party is None:
            collector.add(SECTION_PARTICIPANTS, position, label, {"party_id": ["Unknown party."]})
            continue
        # A building travels with the metering-point section; without it the
        # landowner is imported without one.
        building = (buildings_by_archive_id or {}).get(str(raw.get("building_id") or ""))
        row = ZevPartyRole(zev=zev, party=party, building=building, **fields)
        try:
            row.full_clean(exclude=["zev"])
        except (DjangoValidationError, ValueError, TypeError) as exc:
            collector.add(SECTION_PARTICIPANTS, position, label, exc)
            continue
        entries.append((position, label, row))

    # An issuer or representative has one holder on any day; the database
    # only guards the open-ended rows, so the windows are checked here.
    by_role = {}
    for position, label, row in entries:
        if row.role in SINGLE_HOLDER_ROLES:
            by_role.setdefault(row.role, []).append((position, label, row))
    rejected = set()
    for rows in by_role.values():
        rows.sort(key=lambda entry: entry[2].valid_from)
        for (_, _, earlier), (position, label, later) in zip(rows, rows[1:]):
            if earlier.valid_to is None or earlier.valid_to >= later.valid_from:
                collector.add(SECTION_PARTICIPANTS, position, label, {"valid_from": ["Overlaps another holder of this role."]})
                rejected.add(position)

    count = 0
    for position, label, row in entries:
        if position in rejected:
            continue
        try:
            with transaction.atomic():
                row.save()
        except IntegrityError:
            collector.add(SECTION_PARTICIPANTS, position, label, {"party": ["The party already holds this role."]})
            continue
        count += 1
    return count


def _import_buildings(archive, zev, collector):
    """Create the buildings of a format-6 archive, returning ``archive id -> building``."""
    id_map = {}
    for position, raw in enumerate(_load_json(archive, BUILDINGS_FILE), start=1):
        fields = _pick(raw, BUILDING_FIELDS, position, "buildings")
        label = str(fields.get("name") or f"#{position}")
        source_id = str(raw["id"]) if raw.get("id") else None
        if source_id is None or source_id in id_map:
            collector.add(SECTION_METERING_POINTS, position, label, {"id": [f"Missing or duplicate building id '{source_id or ''}'."]})
            continue
        building = Building(zev=zev, **fields)
        try:
            with transaction.atomic():
                building.full_clean(exclude=["zev"], validate_constraints=False)
                building.save()
        except (DjangoValidationError, ValueError, TypeError, IntegrityError) as exc:
            collector.add(SECTION_METERING_POINTS, position, label, exc if not isinstance(exc, IntegrityError) else {"egid": ["Another building of this ZEV has this EGID."]})
            continue
        id_map[source_id] = building
    return id_map


def _import_participants(archive, zev, collector, *, parties_by_archive_id=None):
    """Create every participant, returning ``archive id -> new participant``.

    From format 5 on a participant names its party (``party_id``, created by
    ``_import_parties``); older archives carry the party's fields flat, and
    each participant gets a party of its own.

    Accounts are deliberately not re-linked. The archive carries no ``user``
    reference, and matching on the email address instead would let anyone who
    can edit a JSON file inside a ZIP grant an existing account access to an
    imported community's data. Participants arrive unlinked and an admin
    connects them by hand.
    """
    linked = parties_by_archive_id is not None
    id_map = {}
    seen_ids = set()
    for position, raw in enumerate(_load_json(archive, SECTION_FILES[SECTION_PARTICIPANTS]), start=1):
        fields = _pick(raw, PARTICIPANT_FIELDS if linked else LEGACY_PARTICIPANT_FIELDS, position, SECTION_PARTICIPANTS)
        if linked:
            party = parties_by_archive_id.get(str(raw.get("party_id") or ""))
            label = party.display_name if party is not None else f"#{position}"
        else:
            label = f"{fields.get('first_name', '')} {fields.get('last_name', '')}".strip() or f"#{position}"
        source_id = str(raw["id"]) if raw.get("id") else None
        if source_id is not None and source_id in seen_ids:
            # Two entries sharing an archive id would silently rewire every
            # assignment and invoice to whichever participant came last - reject
            # the duplicate before anything dependent can resolve to it.
            collector.add(
                SECTION_PARTICIPANTS,
                position,
                label,
                {"id": [f"Duplicate participant source id '{source_id}'."]},
            )
            continue
        if linked and party is None:
            collector.add(SECTION_PARTICIPANTS, position, label, {"party_id": ["Unknown party."]})
            continue
        if not linked:
            party = Party(zev=zev, **{name: value for name, value in fields.items() if name in PARTY_FACADE_FIELDS})
        participant = Participant(
            zev=zev, **{name: value for name, value in fields.items() if name not in PARTY_FACADE_FIELDS},
        )
        try:
            with transaction.atomic():  # savepoint: one rejection must not poison the rest
                if not linked:
                    party.full_clean(exclude=["zev"])
                    party.save()
                participant.party = party
                participant.full_clean(exclude=["zev", "user"])
                participant.save()
        except (DjangoValidationError, ValueError, TypeError) as exc:
            collector.add(SECTION_PARTICIPANTS, position, label, exc)
            continue
        if source_id is not None:
            seen_ids.add(source_id)
            id_map[source_id] = participant
    return id_map


def _preflight_meter_ids(entries):
    """Report meter ids already taken on this instance, by name.

    ``MeteringPoint.meter_id`` is unique instance-wide, not per ZEV, so
    importing a community into an instance that already holds its physical
    meters collides. Checking up front turns a per-row constraint violation
    into one message naming exactly which meters are in the way.
    """
    wanted = [str(raw.get("meter_id")) for raw in entries if isinstance(raw, dict) and raw.get("meter_id")]
    if not wanted:
        return []
    taken = set(
        MeteringPoint.objects.filter(meter_id__in=wanted).values_list("meter_id", flat=True)
    )
    return sorted(taken)


def _import_metering_points(archive, zev, participants_by_archive_id, collector, buildings_by_archive_id=None):
    entries = _load_json(archive, SECTION_FILES[SECTION_METERING_POINTS])

    clashes = _preflight_meter_ids(entries)
    if clashes:
        raise ImportFailed(
            [
                {
                    "section": SECTION_METERING_POINTS,
                    "position": None,
                    "label": meter_id,
                    "errors": {
                        "meter_id": [
                            f"Metering point '{meter_id}' already exists on this instance. "
                            "Meter ids are unique instance-wide, so this ZEV cannot be imported "
                            "alongside the one that already holds this meter."
                        ]
                    },
                }
                for meter_id in clashes
            ]
        )

    points_by_meter_id = {}
    assignment_count = 0
    for position, raw in enumerate(entries, start=1):
        fields = _pick(raw, METERING_POINT_FIELDS, position, SECTION_METERING_POINTS)
        label = str(fields.get("meter_id") or f"#{position}")
        # Without a building (older archive, or buildings that failed) the
        # point falls back to the ZEV's default building; the caller then
        # applies the participant-address rule.
        building = (buildings_by_archive_id or {}).get(str(raw.get("building_id") or ""))
        point = MeteringPoint(zev=zev, building=building, **fields)
        try:
            with transaction.atomic():
                # ``save()`` places a point without a building in the default one.
                point.full_clean(exclude=["zev"] if building else ["zev", "building"])
                point.save()
                from metering.pool import OperatingDaySerializer
                for window in raw.get("operating_days", []):
                    if not isinstance(window, dict):
                        raise ValueError("Invalid operating day.")
                    day = date.fromisoformat(window.get("date", ""))
                    serializer = OperatingDaySerializer(data=window, context={"day": day})
                    if not serializer.is_valid() or point.operating_days.filter(date=day).exists():
                        raise ValueError("Invalid or duplicate operating day.")
                    serializer.save(metering_point=point, date=day)
        except (DjangoValidationError, ValueError, TypeError, OverflowError) as exc:
            collector.add(SECTION_METERING_POINTS, position, label, exc)
            continue
        points_by_meter_id[point.meter_id] = point

        for plane_position, raw_plane in enumerate(raw.get("pv_planes") or [], start=1):
            _import_pv_plane(point, raw_plane, collector, label=f"{label} plane #{plane_position}", position=position)

        for assignment_position, raw_assignment in enumerate(raw.get("assignments") or [], start=1):
            if _import_assignment(
                point,
                raw_assignment,
                participants_by_archive_id,
                collector,
                label=f"{label} #{assignment_position}",
                position=position,
            ):
                assignment_count += 1

    return points_by_meter_id, assignment_count


def _import_pv_plane(point, raw, collector, *, label, position):
    """Import one roof plane of a producing point; a bad one is reported, not fatal."""
    if not isinstance(raw, dict):
        raise ArchiveError(f"PV plane {label} is not a JSON object.")
    plane = PvPlane(metering_point=point, **_pick(raw, PV_PLANE_FIELDS, position, SECTION_METERING_POINTS))
    try:
        with transaction.atomic():
            plane.full_clean(exclude=["metering_point"])
            plane.save()
    except (DjangoValidationError, ValueError, TypeError) as exc:
        collector.add(SECTION_METERING_POINTS, position, label, exc)


def _import_assignment(point, raw, participants_by_archive_id, collector, *, label, position):
    """Import one assignment; True when it was created."""
    if not isinstance(raw, dict):
        raise ArchiveError(f"Assignment {label} is not a JSON object.")
    participant = participants_by_archive_id.get(str(raw.get("participant_id")))
    if participant is None:
        # Either the participant section was not selected, or its entry failed
        # earlier. Both leave the assignment with nothing to point at.
        collector.add(
            SECTION_METERING_POINTS,
            position,
            label,
            {"participant_id": ["No imported participant matches this assignment."]},
        )
        return False

    fields = _pick(raw, ASSIGNMENT_FIELDS, position, SECTION_METERING_POINTS)
    assignment = MeteringPointAssignment(metering_point=point, participant=participant, **fields)
    try:
        with transaction.atomic():
            # full_clean() carries the rules that matter here: the assignment
            # window must sit inside the participant's validity window, and no
            # two assignments of one meter may overlap.
            assignment.full_clean(exclude=["metering_point", "participant"])
            assignment.save()
    except (DjangoValidationError, ValueError, TypeError) as exc:
        collector.add(SECTION_METERING_POINTS, position, label, exc)
        return False
    return True


def _dynamic_source_for(raw, collector, *, field="dynamic_source"):
    """Find or create the shared price source a dynamic tariff names.

    Matched on the endpoint, API version, component and product rather than on an id: the
    source is global, so the importing instance may well already have the same
    one configured for another community, and reusing it is the point.

    The recreated source starts with no prices — the archive does not carry the
    series. Enabled new sources queue a backfill after commit, except for an operator
    that serves no history, where only time can fill it.
    """
    descriptor = raw.get(field)
    if not descriptor:
        return None
    if not isinstance(descriptor, dict):
        raise ValueError(f"{field} must be a source object.")
    fields = {key: descriptor.get(key) for key in DYNAMIC_SOURCE_FIELDS if key in descriptor}
    # Archives written before protocol discovery stored a provider adapter.
    # Preserve import compatibility while all newly exported archives remain
    # provider-neutral.
    legacy_adapter = descriptor.get("adapter")
    if legacy_adapter and "api_version" not in fields:
        fields["api_version"] = DynamicApiVersion.V1_0_5
        fields["request_mode"] = "exact_url" if legacy_adapter == "bkw" else "standard"
        fields["supports_range"] = legacy_adapter != "bkw"
        fields["query_tariff_type"] = (
            "feed-in" if legacy_adapter == "groupe_e" and fields.get("tariff_type") == "feed_in"
            else fields.get("tariff_type", "")
        )
    fields.setdefault("api_version", DynamicApiVersion.V1_0_5)
    natural_key = {key: fields.pop(key) for key in ("url", "api_version", "tariff_type", "tariff_name") if key in fields}
    if len(natural_key) != 4:
        raise ValueError("A dynamic tariff source needs a url, API version, tariff type and tariff name.")
    if natural_key["api_version"] == DynamicApiVersion.V2_0_0 and not str(natural_key["tariff_name"] or "").strip():
        raise ValueError(V2_PRODUCT_REQUIRED)
    existing = DynamicTariffSource.objects.filter(**natural_key).first()
    if existing is not None:
        mismatched = [key for key, value in fields.items() if getattr(existing, key) != value]
        if mismatched:
            logger.warning(Event.SOURCE_SETTINGS_KEPT, extra={"source_id": existing.pk})
            collector.warn(UiNotice(
                f'Price source "{existing.label}" has different settings from the archive; the destination settings were kept.',
                "source_settings_kept",
                name=existing.label,
            ))
        if not existing.enabled:
            collector.warn(UiNotice(
                f'Price source "{existing.label}" is disabled and will not refresh automatically.',
                "source_disabled",
                name=existing.label,
            ))
        elif existing.last_fetch_status == FetchStatus.FAILED:
            collector.warn(UiNotice(
                f'Price source "{existing.label}" is failing: {existing.last_fetch_error}',
                "source_fetch_failed",
                name=existing.label,
                diagnostics=normalize_fetch_diagnostics(existing.last_fetch_diagnostics),
            ))
        return existing
    try:
        candidate = DynamicTariffSource(**natural_key, **fields)
        candidate.full_clean(exclude=["covers_from", "covers_to", "last_fetch_at", "last_success_at"])
    except DjangoValidationError as exc:
        raise ValueError(f"Invalid dynamic tariff source: {exc}") from exc
    source, created = DynamicTariffSource.objects.get_or_create(**natural_key, defaults=fields)
    if created and source.enabled:
        from tariffs.tasks import fetch_dynamic_prices

        transaction.on_commit(lambda: fetch_dynamic_prices.delay(str(source.pk), backfill=True), robust=True)
    return source


def _import_tariffs(archive, zev, collector, *, format_version):
    count = 0
    for position, raw in enumerate(_load_json(archive, SECTION_FILES[SECTION_TARIFFS]), start=1):
        fields = _pick(raw, TARIFF_FIELDS, position, SECTION_TARIFFS)
        label = str(fields.get("name") or f"#{position}")
        try:
            with transaction.atomic():
                dynamic_source = _dynamic_source_for(raw, collector)
                if dynamic_source is not None and (raw.get("periods") or []):
                    raise DjangoValidationError(
                        "A tariff priced from a fetched series cannot carry price bands."
                    )
                # Tariff.save() calls full_clean() itself, so the overlap and
                # series-coherence rules run without asking for them.
                tariff = Tariff.objects.create(
                    zev=zev, dynamic_source=dynamic_source,
                    rmp_source=_dynamic_source_for(raw, collector, field="rmp_source"), **fields,
                )
                # Before v4, the percentage lived on the tariff itself, not on
                # a period. ``_pick`` only ever reads the fields listed in
                # TARIFF_FIELDS/TARIFF_PERIOD_FIELDS, so this legacy top-level
                # key has to be read from ``raw`` directly. Any periods an
                # older archive did carry alongside it were never billed (the
                # engine ignored bands on a percentage tariff), so they are
                # dropped with a warning rather than imported unbilled.
                legacy_percentage = raw.get("percentage") if format_version < 4 else None
                if (
                    legacy_percentage is not None
                    and fields.get("billing_mode") == BillingMode.PERCENTAGE_OF_ENERGY
                ):
                    if raw.get("periods"):
                        collector.warn(
                            UiNotice(
                                f'Tariff "{label}" carried price bands from before percentage bands '
                                "existed; they were never billed and were not imported. A single flat "
                                "band with the archive's percentage was created instead.",
                                "percentage_bands_replaced",
                                name=label,
                            )
                        )
                    period = TariffPeriod(
                        tariff=tariff, period_type=PeriodType.FLAT, percentage=legacy_percentage,
                    )
                    period.full_clean(exclude=["tariff"])
                    period.save()
                else:
                    for raw_period in raw.get("periods") or []:
                        period_fields = _pick(raw_period, TARIFF_PERIOD_FIELDS, position, SECTION_TARIFFS)
                        period = TariffPeriod(tariff=tariff, **period_fields)
                        period.full_clean(exclude=["tariff"])
                        period.save()
        except (DjangoValidationError, ValueError, TypeError) as exc:
            collector.add(SECTION_TARIFFS, position, label, exc)
            continue
        count += 1
    return count


def _import_charges(archive, zev, participants_by_archive_id, collector):
    """Create the ZEV's one-off charges (#924), linking the participants who bear them."""
    count = 0
    for position, raw in enumerate(_load_json(archive, SECTION_FILES[SECTION_CHARGES]), start=1):
        fields = _pick(raw, CHARGE_FIELDS, position, SECTION_CHARGES)
        label = str(fields.get("description") or f"#{position}")
        bearers = []
        for archive_id in raw.get("participant_ids") or []:
            participant = participants_by_archive_id.get(str(archive_id))
            if participant is None:
                # A partial split cannot inherit the original settlement evidence.
                fields.pop("billing_revision", None)
                collector.warn(UiNotice(
                    f'Charge "{label}" named a participant that was not imported; it was left out.',
                    "charge_participant_omitted",
                    name=label,
                ))
                continue
            bearers.append(participant)
        if fields.get("allocation") == "selected_participants" and not bearers:
            collector.add(
                SECTION_CHARGES, position, label,
                {"participant_ids": ["None of the participants named by this charge was imported."]},
            )
            continue
        try:
            with transaction.atomic():
                charge = Charge(zev=zev, **fields)
                charge.full_clean(exclude=["zev"])
                charge.save()
                charge.participants.set(bearers)
        except (DjangoValidationError, ValueError, TypeError, IntegrityError) as exc:
            collector.add(SECTION_CHARGES, position, label, exc)
            continue
        count += 1
    return count


def _import_bank_transactions(archive, zev, collector):
    """Create the payments of imported bank files, returning ``archive id -> transaction``."""
    id_map = {}
    data = _load_json(archive, BANK_TRANSACTIONS_FILE, expect_list=False)
    transactions = data.get("transactions")
    if not isinstance(transactions, list):
        raise ArchiveError("Expected bank transactions.")
    pairs = _bank_pairs(data, "itemised_entries")
    covered = data.get("covered_entries")
    if not isinstance(covered, list) or not all(isinstance(key, str) for key in covered):
        raise ArchiveError("Invalid covered bank entries.")
    covered = set(covered)
    if not covered.issubset(key for key, _ in pairs):
        raise ArchiveError("Missing itemised bank entry.")
    ItemisedBankEntry.objects.bulk_create([
        ItemisedBankEntry(zev=zev, entry_key=key, detail_key=detail, transferred_cover=key in covered)
        for key, detail in pairs
    ])
    BankPaymentReference.objects.bulk_create([
        BankPaymentReference(zev=zev, dedupe_key=key, reference=ref)
        for key, ref in _bank_pairs(data, "references")
    ])
    for position, raw in enumerate(transactions, start=1):
        fields = _pick(raw, BANK_TRANSACTION_FIELDS, position, SECTION_INVOICES)
        source_id = raw.get("id")
        if not isinstance(source_id, str) or not source_id.strip() or source_id in id_map:
            collector.add(SECTION_INVOICES, position, f"#{position}", {"id": ["Missing or duplicate bank transaction id."]})
            continue
        try:
            with transaction.atomic():
                row = BankTransaction(zev=zev, **fields)
                if not re.fullmatch(r"[a-f0-9]{64}", str(row.dedupe_key)):
                    raise DjangoValidationError("Invalid bank transaction key.")
                if not {"created_at", "transferred_total_chf", "transferred_local_chf"} <= fields.keys():
                    raise DjangoValidationError("Missing bank transaction date or reserved amount.")
                row.full_clean(exclude=["zev"])
                row.save()
        except (DjangoValidationError, ValueError, TypeError, IntegrityError) as exc:
            collector.add(SECTION_INVOICES, position, f"#{position}", exc)
            continue
        id_map[source_id] = row
    return id_map


def _bank_pairs(data, name):
    pairs = data.get(name)
    if not isinstance(pairs, list):
        raise ArchiveError(f"Missing bank {name}.")
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2 or not all(isinstance(value, str) for value in pair):
            raise ArchiveError(f"Invalid bank {name}.")
        key, value = pair
        valid_value = re.fullmatch(r"[a-f0-9]{64}", value) if name == "itemised_entries" else len(value) <= 35
        if not re.fullmatch(r"[a-f0-9]{64}", key) or not valid_value:
            raise ArchiveError(f"Invalid bank {name}.")
    return set(map(tuple, pairs))


def _check_transferred_spending(zev, collector, transactions):
    """Never release a shared reservation for a booking missing from the archive."""
    snapshot = BankSnapshot.from_zev(zev)
    for position, transaction_row in enumerate(transactions, start=1):
        pk = str(transaction_row.pk)
        row = snapshot.rows[pk]
        if snapshot.payments[pk] != row["transferred_local_chf"]:
            collector.add(SECTION_INVOICES, position, f"#{position}", {"payments": ["Bank payment amounts do not match."]})
    if snapshot.conflicts(zev.pk, lock=True):
        collector.add(SECTION_INVOICES, 1, "#1", {"payments": ["Conflicting spending on a shared bank account."]})


def _invoice_records(archive):
    """Decode the bounded member one invoice at a time.

    Interval evidence dominates the size of the decoded Python objects.
    Leave the other invoices as text. The enclosing transaction rolls back
    even for a syntax error after the last invoice.
    """
    name = SECTION_FILES[SECTION_INVOICES]
    decoder = json.JSONDecoder()
    space = re.compile(r"[ \t\n\r]*")
    try:
        text = _read_member(archive, name).decode("utf-8")
        start = space.match(text).end()
        if not text.startswith("[", start):
            raise ArchiveError(f"{name} must contain a JSON array.")
        pos = space.match(text, start + 1).end()
        if not text.startswith("]", pos):
            while True:
                record, end = decoder.raw_decode(text, pos)
                yield record
                pos = space.match(text, end).end()
                if not text.startswith(",", pos):
                    break
                pos = space.match(text, pos + 1).end()
        if not text.startswith("]", pos) or space.match(text, pos + 1).end() != len(text):
            raise ArchiveError(f"{name} must contain a single JSON array.")
    except KeyError as exc:
        raise ArchiveError(f"The archive is missing {name}, which its manifest says it contains.") from exc
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ArchiveError(f"{name} is not readable JSON: {exc}") from exc


def _import_invoices(
    archive, zev, participants_by_archive_id, collector, *, format_version, parties_by_archive_id,
    bank_transactions_by_archive_id,
):
    """Create invoices and their line items, and return the highest number seen.

    The caller uses that to push ``Zev.invoice_counter`` past the imported
    history, so the next billing run cannot mint a number that already exists.
    """
    count = 0
    highest = 0
    applications = []
    for position, raw in enumerate(_invoice_records(archive), start=1):
        fields = _pick(raw, INVOICE_FIELDS, position, SECTION_INVOICES)
        label = str(fields.get("invoice_number") or f"#{position}")
        participant = participants_by_archive_id.get(str(raw.get("participant_id")))
        if participant is None:
            collector.add(
                SECTION_INVOICES,
                position,
                label,
                {"participant_id": ["No imported participant matches this invoice."]},
            )
            continue

        try:
            with transaction.atomic():
                if format_version >= 23 and type(fields.get("has_estimated_readings")) is not bool:
                    raise DjangoValidationError({"has_estimated_readings": "Missing or invalid estimate flag."})
                if format_version >= 16 and not {"reference_type", "payment_reference", "payment_iban"} <= fields.keys():
                    raise DjangoValidationError({"payment_reference": "Missing reference fields in the invoice archive record."})
                invoice = Invoice(zev=zev, participant=participant, **fields)
                if invoice.status == InvoiceStatus.DRAFT and isinstance(invoice.issuer, dict) and parties_by_archive_id:
                    issuer = parties_by_archive_id.get(str(invoice.issuer.get("party")))
                    if issuer:
                        invoice.issuer["party"] = str(issuer.pk)
                if invoice.approved_at is None and (
                    invoice.sent_at is not None
                    or invoice.status in (InvoiceStatus.APPROVED, InvoiceStatus.SENT, InvoiceStatus.PAID)
                ):
                    # An archive from before #388: issued, time unknown.
                    invoice.approved_at = invoice.sent_at or timezone.now()
                invoice.full_clean(exclude=["zev", "participant", "pdf_file"])
                if invoice.invoice_date is None:
                    # An older archive: the due date was counted from the printed date.
                    invoice.invoice_date = (
                        invoice.due_date - timedelta(days=zev.payment_term_days)
                        if invoice.due_date else timezone.localdate()
                    )
                invoice.save()
                _import_payments(invoice, raw, position, bank_transactions_by_archive_id)
                _import_credits(invoice, raw, position)
                if format_version >= 10 and "reading_impacts" not in raw:
                    raise DjangoValidationError({"reading_impacts": "Missing correction state for format 10."})
                impact_rows = raw.get("reading_impacts", [])
                if not isinstance(impact_rows, list):
                    raise DjangoValidationError({"reading_impacts": "Expected a list."})
                for entry in impact_rows:
                    if not isinstance(entry, dict) or not isinstance(entry.get("evidence"), dict):
                        raise DjangoValidationError({"reading_impacts": "Invalid correction evidence."})
                    json.dumps(entry["evidence"], allow_nan=False)
                    created_at = _parse_datetime_utc(entry.get("created_at"))
                    resolved_at = _parse_datetime_utc(entry["resolved_at"]) if entry.get("resolved_at") else None
                    resolution = entry.get("resolution", "")
                    if bool(resolution) != (resolved_at is not None):
                        raise DjangoValidationError({"reading_impacts": "Resolution and resolved_at must agree."})
                    impact = InvoiceReadingImpact(invoice=invoice, evidence=entry["evidence"],
                        resolved_at=resolved_at, resolution=resolution)
                    impact.full_clean(exclude=["invoice", "import_log"])
                    impact.save()
                    InvoiceReadingImpact.objects.filter(pk=impact.pk).update(created_at=created_at)
                items = []
                item_ids = {}
                for raw_item in raw.get("items") or []:
                    item_fields = _pick(raw_item, INVOICE_ITEM_FIELDS, position, SECTION_INVOICES)
                    if format_version >= 23 and type(item_fields.get("is_supply_demand")) is not bool:
                        raise ValueError("Missing invoice item pricing marker.")
                    item = InvoiceItem(invoice=invoice, **item_fields)
                    if format_version >= 23:
                        source = str(uuid.UUID(str(raw_item.get("id"))))
                        if source in item_ids:
                            raise ValueError("Duplicate invoice item.")
                        item_ids[source] = str(item.pk)
                    item.full_clean(exclude=["invoice"])
                    items.append(item)
                InvoiceItem.objects.bulk_create(items)
                if format_version >= 23 and "local_price_evidence" not in raw:
                    raise ValueError("Missing invoice evidence field.")
                payload = raw.get("local_price_evidence")
                if payload is not None or invoice.has_estimated_readings or any(i.is_supply_demand for i in items):
                    from invoices.local_evidence import reconcile
                    from invoices.models import InvoiceLocalPriceEvidence
                    if not isinstance(payload, dict) or not isinstance(payload.get("lines"), list):
                        raise ValueError("Missing local pricing evidence.")
                    for line in payload["lines"]:
                        if not isinstance(line, list) or len(line) != 3 or line[0] not in item_ids:
                            raise ValueError("Unknown invoice item.")
                        line[0] = item_ids[line[0]]
                    reconcile(invoice, items, payload)
                    InvoiceLocalPriceEvidence.objects.create(invoice_id=invoice.pk, payload=payload)
                if "dynamic_evidence" in raw:
                    evidence = []
                    for entry in raw["dynamic_evidence"]:
                        source = _dynamic_source_for(entry, collector)
                        row = InvoiceDynamicSourceEvidence(
                            invoice=invoice, source=source,
                            **{key: entry.get(key) for key in ("tariff_id_snapshot", "evidence_from", "evidence_to")},
                        )
                        row.full_clean()
                        evidence.append(row)
                    lock_sources({row.source_id for row in evidence})
                    InvoiceDynamicSourceEvidence.objects.bulk_create(evidence)
                else:
                    # Legacy archives have no frozen provenance; infer it once.
                    tariffs = list(Tariff.objects.filter(zev=zev).exclude(dynamic_source=None))
                    lock_sources({
                        source_id for tariff in tariffs
                        for source_id in (tariff.dynamic_source_id, tariff.rmp_source_id)
                        if source_id is not None
                    })
                    record_invoice_evidence(invoice, tariffs)
        except (DjangoValidationError, ValueError, TypeError, OverflowError, IntegrityError) as exc:
            collector.add(SECTION_INVOICES, position, label, exc)
            continue

        if raw.get("credit_applications"):
            applications.append((position, invoice, raw["credit_applications"]))
        count += 1
        highest = max(highest, _trailing_number(invoice.invoice_number))
    return count, highest, applications


def _import_payments(invoice, raw, position, bank_transactions_by_archive_id):
    """Create the invoice's payments. An archive from before #388 carries none:
    its paid invoice gets one payment for the total, like the migration that
    introduced payments, dated by delivery or else the period end."""
    if "payments" in raw:
        entries = []
        for entry in raw["payments"] or []:
            fields = _pick(entry, PAYMENT_FIELDS, position, SECTION_INVOICES)
            source_id = entry.get("bank_transaction_id")
            linked = fields.get("source") == Payment.Source.BANK_FILE
            if linked or source_id is not None:
                if not linked or not isinstance(source_id, str) or source_id not in (bank_transactions_by_archive_id or {}):
                    raise DjangoValidationError({"bank_transaction_id": "Invalid bank transaction for this payment."})
                fields["bank_transaction"] = bank_transactions_by_archive_id[source_id]
            entries.append(fields)
    elif invoice.status == InvoiceStatus.PAID and invoice.total_chf:
        paid_on = timezone.localdate(invoice.sent_at) if invoice.sent_at else invoice.period_end
        entries = [{"amount_chf": invoice.total_chf, "paid_on": paid_on, "source": Payment.Source.BACKFILL}]
    else:
        entries = []
    payments = []
    for entry in entries:
        payment = Payment(invoice=invoice, **entry)
        payment.full_clean(exclude=["invoice"])
        source = payment.bank_transaction
        if source and (payment.amount_chf <= 0 or source.currency != "CHF" or source.is_reversal or source.is_entry_total):
            raise DjangoValidationError({"bank_transaction_id": "Expected a positive allocation from a CHF credit."})
        payments.append(payment)
    Payment.objects.bulk_create(payments)


def _import_credits(invoice, raw, position):
    """Create the credit notes issued for ``invoice`` (#388). An older archive
    carries none."""
    for entry in raw.get("credits") or []:
        fields = _pick(entry, CREDIT_FIELDS, position, SECTION_INVOICES)
        created_at = fields.pop("created_at", None)
        credit = Credit(
            zev=invoice.zev, participant=invoice.participant, source_invoice=invoice,
            pdf_status=InvoicePdfStatus.NONE, **fields,
        )
        credit.full_clean(exclude=["zev", "participant", "source_invoice", "pdf_file", "created_at"])
        credit.save()
        if created_at:
            Credit.objects.filter(pk=credit.pk).update(created_at=created_at)


def _import_credit_applications(applications, zev, collector):
    """Create the credit applications of every invoice (#388), once all
    invoices and credit notes exist: an invoice may use a credit issued for
    another one. Returns how many were created. An older archive carries none."""
    credits = {c.credit_number: c for c in Credit.objects.filter(zev=zev)}
    count = 0
    for position, invoice, entries in applications:
        for entry in entries:
            label = f'{invoice.invoice_number} / {entry.get("credit_number")}'
            credit = credits.get(str(entry.get("credit_number")))
            if credit is None:
                collector.add(
                    SECTION_INVOICES, position, label,
                    {"credit_number": ["No imported credit note matches this credit application."]},
                )
                continue
            fields = _pick(entry, CREDIT_APPLICATION_FIELDS, position, SECTION_INVOICES)
            created_at = fields.pop("created_at", None)
            try:
                with transaction.atomic():
                    application = CreditApplication(credit=credit, invoice=invoice, **fields)
                    application.full_clean(exclude=["credit", "invoice", "created_at"])
                    application.save()
                    if created_at:
                        CreditApplication.objects.filter(pk=application.pk).update(created_at=created_at)
            except (DjangoValidationError, ValueError, TypeError, IntegrityError) as exc:
                collector.add(SECTION_INVOICES, position, label, exc)
                continue
            count += 1
    return count


def _trailing_number(invoice_number):
    """The numeric tail of ``INV-00042`` — 42 — or 0 when there is not one.

    Matches how ``Zev.next_invoice_number()`` composes them: prefix, dash,
    zero-padded counter.
    """
    tail = ""
    for char in reversed(str(invoice_number)):
        if not char.isdigit():
            break
        tail = char + tail
    return int(tail) if tail else 0


def _import_invoice_pdfs(archive, zev):
    """Restore issued PDFs onto the invoices ``_import_invoices`` just created.

    A second pass rather than folded into ``_import_invoices``: PDF bytes are
    looked up by the deterministic ``pdf_member_name(invoice_number)`` (same
    function the exporter used to write them, recomputed rather than read from
    a manifest — see that function's docstring), which only exists once the
    invoice row — and its ``invoice_number`` — is committed. Invoices that
    failed validation in the first pass are simply absent from this query, so
    they are silently skipped here rather than double-reported.

    ``pdf_file``/``pdf_status`` are written with a targeted ``update()``
    rather than ``invoice.save()``, the same reason ``pdf.save_invoice_pdf``
    does: nothing else about the row should move.
    """
    written = 0
    names = set(archive.namelist())
    for invoice in Invoice.objects.filter(zev=zev).only("id", "invoice_number"):
        member = pdf_member_name(invoice.invoice_number)
        if member not in names:
            continue
        with archive.open(member) as source:
            data = source.read()
        filename = f"invoice_{invoice.invoice_number}.pdf"
        invoice.pdf_file.save(filename, ContentFile(data), save=False)
        Invoice.objects.filter(pk=invoice.pk).update(
            pdf_file=invoice.pdf_file.name, pdf_status=InvoicePdfStatus.READY,
        )
        written += 1
    for credit in Credit.objects.filter(zev=zev).only("id", "credit_number"):
        member = credit_pdf_member_name(credit.credit_number)
        if member not in names:
            continue
        with archive.open(member) as source:
            data = source.read()
        credit.pdf_file.save(f"credit_{credit.credit_number}.pdf", ContentFile(data), save=False)
        Credit.objects.filter(pk=credit.pk).update(
            pdf_file=credit.pdf_file.name, pdf_status=InvoicePdfStatus.READY,
        )
        written += 1
    return written


# ── Delivered documents (format 11) ────────────────────────────────────────

_VALID_DOCUMENT_KINDS = {value for value, _ in DocumentKind.choices}
_DELIVERED_DATE_FIELDS = ("period_start", "period_end")
_DELIVERED_DATETIME_FIELDS = ("delivered_at", "superseded_at", "withdrawn_at")


def _import_delivered_documents(archive, zev, participants_by_archive_id, collector, *, written_files):
    """Create the ZEV's inbox: every delivered document with its own copy of the bytes.

    Rows are created as they were, not re-derived: ``delivered_at``,
    supersession and withdrawal travel, nothing is audited, and no account is
    attached (``delivered_by`` and ``withdrawn_by`` never travel). The bytes are
    checked against the recorded ``sha256`` and must be a PDF; the content type
    is not taken from the archive.

    A second pass restores ``superseded_by``, which can point at a record later
    in the file. ``written_files`` collects every file written so
    ``import_archive`` can remove them when the transaction rolls back.
    """
    names = set(archive.namelist())
    created = {}  # archive id -> document
    successors = {}  # document id -> archive id of the document that superseded it
    invoices_by_number = {
        invoice.invoice_number: invoice for invoice in Invoice.objects.filter(zev=zev).only("id", "invoice_number")
    }
    seen_ids = set()
    for position, raw in enumerate(_load_json(archive, SECTION_FILES[SECTION_DELIVERED_DOCUMENTS]), start=1):
        fields = _pick(raw, DELIVERED_DOCUMENT_FIELDS, position, SECTION_DELIVERED_DOCUMENTS)
        label = str(fields.get("title") or f"#{position}")
        source_id = str(raw.get("id") or "")
        if not source_id or source_id in seen_ids:
            collector.add(
                SECTION_DELIVERED_DOCUMENTS, position, label,
                {"id": ["Missing or duplicate document id."]},
            )
            continue
        seen_ids.add(source_id)

        participant = None
        if raw.get("participant_id"):
            participant = participants_by_archive_id.get(str(raw["participant_id"]))
            if participant is None:
                collector.add(
                    SECTION_DELIVERED_DOCUMENTS, position, label,
                    {"participant_id": ["No imported participant matches this document."]},
                )
                continue

        member = delivered_document_member_name(source_id)
        if member not in names:
            collector.add(
                SECTION_DELIVERED_DOCUMENTS, position, label,
                {"__all__": [f"The archive is missing {member}, which holds this document."]},
            )
            continue
        with archive.open(member) as source:
            body = source.read()
        if not body.startswith(b"%PDF-"):
            collector.add(SECTION_DELIVERED_DOCUMENTS, position, label, {"__all__": ["The document is not a PDF."]})
            continue
        digest = hashlib.sha256(body).hexdigest()
        if fields.get("sha256") and fields["sha256"] != digest:
            collector.add(
                SECTION_DELIVERED_DOCUMENTS, position, label,
                {"sha256": ["The document does not match its recorded checksum. The archive is corrupt or was modified."]},
            )
            continue

        unreadable = []
        for name, parse in (
            *((name, parse_date) for name in _DELIVERED_DATE_FIELDS),
            *((name, parse_datetime) for name in _DELIVERED_DATETIME_FIELDS),
        ):
            if name not in fields:
                continue
            try:
                fields[name] = parse(str(fields[name]))
            except ValueError:
                fields[name] = None
            if fields[name] is None:
                unreadable.append(name)
        if unreadable:
            collector.add(
                SECTION_DELIVERED_DOCUMENTS, position, label,
                {name: ["Enter a valid date."] for name in unreadable},
            )
            continue
        if fields.get("kind") not in _VALID_DOCUMENT_KINDS:
            collector.add(SECTION_DELIVERED_DOCUMENTS, position, label, {"kind": ["Unknown document kind."]})
            continue
        # Archives written before overviews carried their date: it was the day of delivery.
        if fields["kind"] == DocumentKind.TARIFF_OVERVIEW and not fields.get("period_start"):
            day = timezone.localdate(fields.get("delivered_at"))
            fields["period_start"] = fields["period_end"] = day

        stored = store_file(zev, body, str(fields.get("file_name") or ""))
        written_files.append(stored.name)
        document = DeliveredDocument(
            zev=zev,
            participant=participant,
            invoice=invoices_by_number.get(raw.get("invoice_number") or ""),
            file=stored.name,
            size_bytes=stored.size,
            sha256=digest,
            **{
                name: value
                for name, value in fields.items()
                if name not in ("file_name", "content_type", "sha256")
            },
            file_name=stored.file_name,
            content_type="application/pdf",
        )
        try:
            with transaction.atomic():
                document.full_clean(
                    exclude=["zev", "participant", "invoice", "contract_issue", "superseded_by", "delivered_by",
                             "withdrawn_by"],
                )
                document.save()
        except (DjangoValidationError, ValueError, TypeError, IntegrityError) as exc:
            collector.add(SECTION_DELIVERED_DOCUMENTS, position, label, exc)
            discard_file(stored.name)
            written_files.remove(stored.name)
            continue
        created[source_id] = document
        if raw.get("superseded_by_id"):
            successors[source_id] = str(raw["superseded_by_id"])

    for source_id, successor_id in successors.items():
        successor = created.get(successor_id)
        if successor is None:
            collector.warn(UiNotice(
                "A superseded document named a successor that was not imported; the link was left out.",
                "successor_omitted",
            ))
            continue
        DeliveredDocument.objects.filter(pk=created[source_id].pk).update(superseded_by=successor)
    return len(created)


# ── Readings ───────────────────────────────────────────────────────────────

_VALID_DIRECTIONS = {value for value, _ in ReadingDirection.choices}
_VALID_RESOLUTIONS = {value for value, _ in ReadingResolution.choices}
_VALID_SOURCES = {value for value, _ in ImportSource.choices}


def _import_readings(archive, points_by_meter_id, collector, *, batch_id, format_version):
    """Load billable CSV members in validated batches on newly imported points."""
    return _import_row_members(
        archive, READINGS_DIR, MeterReading,
        points_by_meter_id, collector, batch_id=batch_id, format_version=format_version,
    )


def _import_quarantine(archive, points_by_meter_id, collector, *, batch_id, format_version):
    """Load every ``quarantine/*.csv`` member (format 9) as held observations."""
    return _import_row_members(
        archive, QUARANTINE_DIR, QuarantinedReading,
        points_by_meter_id, collector, batch_id=batch_id, format_version=format_version,
    )


def _import_row_members(archive, directory, model, points_by_meter_id, collector, *, batch_id, format_version):
    total = 0
    members = [
        name
        for name in archive.namelist()
        if name.startswith(f"{directory}/") and name.lower().endswith(".csv")
    ]

    # (meter, timestamp, direction) already written for this import. The unique
    # constraint would catch a duplicate anyway, but only as an IntegrityError
    # that takes the whole batch down with it and names nothing useful. The set
    # spans every member, not just this file: two members naming the same meter
    # are as much a duplicate as two rows in one file.
    seen = set()

    for name in sorted(members):
        try:
            with archive.open(name) as member:
                text = io.TextIOWrapper(member, encoding="utf-8", newline="")
                reader = csv.DictReader(text)
                required = set(READING_CSV_COLUMNS) if format_version >= 9 else {"meter_id", "timestamp", "energy_kwh"}
                if format_version >= 23 and model is MeterReading:
                    required.add("estimate_ref")
                missing = required - set(reader.fieldnames or [])
                if missing:
                    collector.add(
                        SECTION_READINGS,
                        None,
                        name,
                        {"__all__": [f"Missing column(s): {', '.join(sorted(missing))}."]},
                    )
                    text.detach()
                    continue

                pending = []
                for row_number, row in enumerate(reader, start=2):
                    reading = _build_reading(row, points_by_meter_id, batch_id, model)
                    if isinstance(reading, dict):
                        collector.add(SECTION_READINGS, row_number, name, reading)
                        continue

                    key = (reading.metering_point_id, reading.timestamp, reading.direction)
                    if key in seen:
                        collector.add(
                            SECTION_READINGS,
                            row_number,
                            name,
                            {"__all__": ["Duplicate reading for this metering point, timestamp and direction."]},
                        )
                        continue
                    seen.add(key)

                    pending.append(reading)
                    if len(pending) >= READING_BATCH_SIZE:
                        total += _bulk_create_readings(pending, name, collector, model)
                        pending = []

                if pending:
                    total += _bulk_create_readings(pending, name, collector, model)
                text.detach()
        except (zipfile.BadZipFile, UnicodeDecodeError, csv.Error) as exc:
            # A member whose payload failed its CRC check, or whose text
            # cannot be decoded (a NUL byte, say) must not take the whole
            # import down with an unhandled exception — one file is reported
            # and the rest still gets its chance.
            collector.add(SECTION_READINGS, None, name, {"__all__": [_unreadable_member(name, exc)]})

    return total


# ── Physical grid connection (format 20) ──────────────────────────────────


def _import_boundary_readings(archive, meters, collector):
    """Restore every revision. Only a meter created in this import can own a row."""
    name = BOUNDARY_READINGS_FILE
    total = 0
    pending = []
    try:
        with archive.open(name) as member, io.TextIOWrapper(member, encoding="utf-8", newline="") as text:
            reader = csv.DictReader(text, strict=True)
            if reader.fieldnames != list(BOUNDARY_READING_CSV_COLUMNS):
                raise ArchiveError(f"Invalid columns in {name}.")
            for line, row in enumerate(reader, start=2):
                try:
                    meter = meters.get(row.pop("meter_id"))
                    if not meter or None in row or None in row.values():
                        raise ValueError("Unknown grid meter or incomplete row.")
                    for field in ("timestamp", "created_at"):
                        value = parse_datetime(row[field])
                        if value is None or timezone.is_naive(value):
                            raise ValueError(f"Invalid {field} or missing UTC offset.")
                        row[field] = value.astimezone(UTC)
                    if not valid_grid_start(row["timestamp"]):
                        raise ValueError("Invalid grid interval.")
                    if row["current"] not in ("True", "False") or not row["filename"].isprintable():
                        raise ValueError("Invalid revision metadata.")
                    reading = BoundaryReading(meter=meter, **row)
                    # Field validation checks the declared precision, quality and UUID.
                    # The meter is already scoped above. Avoid a DB query per reading.
                    reading.clean_fields(exclude={"meter"})
                except (DjangoValidationError, ValueError, OverflowError) as exc:
                    collector.add(SECTION_READINGS, line, name, exc)
                    continue
                pending.append(reading)
                if len(pending) >= READING_BATCH_SIZE:
                    total += _bulk_create_readings(pending, name, collector, BoundaryReading)
                    pending = []
            if pending:
                total += _bulk_create_readings(pending, name, collector, BoundaryReading)
    except (zipfile.BadZipFile, UnicodeDecodeError, csv.Error) as exc:
        collector.add(SECTION_READINGS, None, name, {"__all__": [_unreadable_member(name, exc)]})
    return total


def _import_reconciliation(archive, zev, points, collector):
    for name in (BOUNDARY_CONFIG_FILE, BOUNDARY_READINGS_FILE):
        if archive.namelist().count(name) != 1:
            raise ArchiveError(f"The readings section requires exactly one {name}.")
    config = _load_json(archive, BOUNDARY_CONFIG_FILE, expect_list=False)
    if not isinstance(config.get("meters"), list) or not isinstance(config.get("profiles"), list):
        raise ArchiveError(f"{BOUNDARY_CONFIG_FILE} must include meters and profiles arrays.")
    meters = {}
    for position, raw in enumerate(config["meters"], start=1):
        if (not isinstance(raw, dict) or set(raw) != {"meter_id", "released"}
                or not isinstance(raw["meter_id"], str) or not isinstance(raw["released"], bool)):
            raise ArchiveError("Invalid grid meter.")
        try:
            meters[raw["meter_id"]] = BoundaryMeter.objects.create(zev=zev, **raw)
        except DjangoValidationError as exc:
            collector.add(SECTION_READINGS, position, BOUNDARY_CONFIG_FILE, exc)

    profiles = 0
    for position, raw in enumerate(config["profiles"], start=1):
        if not isinstance(raw, dict) or set(raw) != {"meter_id", "signed", "valid_from", "valid_to"}:
            raise ArchiveError(f"Invalid reconciliation profile {position}.")
        identity = raw.pop("meter_id")
        point = points.get(identity) if isinstance(identity, str) else None
        if not point or not isinstance(raw["signed"], bool):
            raise ArchiveError(f"Unknown point or invalid signed series flag in profile {position}.")
        try:
            for key in ("valid_from", "valid_to"):
                if raw[key] is not None:
                    raw[key] = date.fromisoformat(raw[key])
            profile = ReconciliationProfile(metering_point=point, **raw)
            profile.full_clean()
            profile.save()
            profiles += 1
        except (DjangoValidationError, ValueError, TypeError, OverflowError) as exc:
            collector.add(SECTION_READINGS, position, BOUNDARY_CONFIG_FILE, exc)
    readings = _import_boundary_readings(archive, meters, collector)
    if meters or profiles:
        try:
            validate_inventory(zev)
        except DjangoValidationError as exc:
            collector.add(SECTION_READINGS, None, BOUNDARY_CONFIG_FILE, exc)
    return {"boundary_meters": len(meters), "boundary_profiles": profiles, "boundary_readings": readings}


# ── Supplementary energy data (format 7) ───────────────────────────────────

_SUPPLEMENTARY_VALUE_COLUMNS = tuple(
    name for name in SUPPLEMENTARY_READING_CSV_COLUMNS if name not in ("meter_id", "timestamp")
)
_SUPPLEMENTARY_DATETIME_FIELDS = ("consented_at", "covers_from", "synced_through")


def _import_supplementary_sources(archive, zev, participants_by_archive_id, points_by_meter_id, collector):
    """Recreate the energy data sources, disconnected; returns ``(history sources by meter_id, number imported)``.

    No credential or token is in the archive, and an import never starts pulling or accepting data:
    a source arrives ``enabled = False``, which the model shows as *disconnected*. Its participant
    connects it again on this instance (a new key, or a new push token), which is also where they
    consent for the instance that now holds their data.
    """
    sources_by_meter_id = {}
    imported = 0
    for position, raw in enumerate(_load_json(archive, SECTION_FILES[SECTION_SUPPLEMENTARY]), start=1):
        meter_id = (raw.get("meter_id") or "").strip() if isinstance(raw, dict) else ""
        label = meter_id or f"source {position}"
        # Older archives have no capability fields: a participant-held, history-only source on a metering point.
        target = (raw.get("target") if isinstance(raw, dict) else None) or "metering_point"
        held_by = (raw.get("held_by") if isinstance(raw, dict) else None) or "participant"
        point = points_by_meter_id.get(meter_id)
        participant = participants_by_archive_id.get(str(raw.get("participant_id") or "")) if isinstance(raw, dict) else None
        if target == "metering_point" and point is None:
            collector.add(SECTION_SUPPLEMENTARY, position, label, {"meter_id": [f"No imported metering point named '{meter_id}'."]})
            continue
        if held_by == "participant" and participant is None:
            collector.add(SECTION_SUPPLEMENTARY, position, label, {"participant_id": ["Unknown participant."]})
            continue
        fields = _pick(raw, SUPPLEMENTARY_SOURCE_FIELDS, position, SECTION_SUPPLEMENTARY)
        try:
            for name in _SUPPLEMENTARY_DATETIME_FIELDS:
                if name in fields:
                    fields[name] = _parse_datetime_utc(fields[name])
            source = SupplementarySource(
                zev=zev,
                metering_point=point if target == "metering_point" else None,
                participant=participant if held_by == "participant" else None,
                enabled=False, **fields,
            )
            if source.provider not in SupplementaryProvider.values:
                raise DjangoValidationError({"provider": [f"Unknown provider '{source.provider}'."]})
            source.full_clean(
                exclude=["credential_encrypted", "push_token_prefix", "push_token_hash", "created_by"]
            )
            source.save()
        except (DjangoValidationError, ValueError, TypeError, OverflowError) as exc:
            collector.add(SECTION_SUPPLEMENTARY, position, label, exc)
            continue
        imported += 1
        if source.provides_history and source.metering_point_id:
            sources_by_meter_id[meter_id] = source
    return sources_by_meter_id, imported


def _build_supplementary_reading(row, sources_by_meter_id):
    """A ``SupplementaryReading`` for ``row``, or a dict of errors describing why not."""
    meter_id = (row.get("meter_id") or "").strip()
    source = sources_by_meter_id.get(meter_id)
    if source is None:
        return {"meter_id": [f"No imported energy data source for '{meter_id}'."]}
    try:
        timestamp = _parse_datetime_utc(row.get("timestamp"))
    except (ValueError, TypeError, OverflowError) as exc:
        return {"timestamp": [f"Unreadable timestamp: {exc}"]}
    if timestamp.second or timestamp.microsecond or timestamp.minute % 15:
        return {"timestamp": ["Not aligned to a 15-minute interval."]}
    values = {}
    for name in _SUPPLEMENTARY_VALUE_COLUMNS:
        try:
            value = _parse_decimal(row.get(name))
        except (InvalidOperation, ValueError, TypeError) as exc:
            return {name: [f"Unreadable value: {exc}"]}
        if value < 0 or value > MAX_ENERGY_KWH:
            return {name: [f"Value {value} is outside the allowed range."]}
        values[name] = value
    return SupplementaryReading(
        source=source, metering_point_id=source.metering_point_id, timestamp=timestamp, **values
    )


def _bulk_create_supplementary(rows, member_name, collector):
    """Insert a batch; a database rejection is reported by file and does not stop the import."""
    try:
        with transaction.atomic():
            SupplementaryReading.objects.bulk_create(rows)
    except (IntegrityError, DataError):
        logger.exception(Event.SUPPLEMENTARY_REJECTED, extra={"omitted": len(rows), "error_code": "database_rejected"})
        collector.add(
            SECTION_SUPPLEMENTARY,
            None,
            member_name,
            {"__all__": ["The database rejected a batch of readings; the batch was skipped."]},
        )
        return 0
    return len(rows)


def _import_supplementary_readings(archive, sources_by_meter_id, collector):
    """Load every ``supplementary_readings/*.csv`` member; returns the number stored."""
    total = 0
    seen = set()
    members = [
        name
        for name in archive.namelist()
        if name.startswith(f"{SUPPLEMENTARY_READINGS_DIR}/") and name.lower().endswith(".csv")
    ]
    required = set(SUPPLEMENTARY_READING_CSV_COLUMNS)
    for name in sorted(members):
        try:
            with archive.open(name) as member:
                text = io.TextIOWrapper(member, encoding="utf-8", newline="")
                reader = csv.DictReader(text)
                missing = required - set(reader.fieldnames or [])
                if missing:
                    collector.add(
                        SECTION_SUPPLEMENTARY, None, name,
                        {"__all__": [f"Missing column(s): {', '.join(sorted(missing))}."]},
                    )
                    text.detach()
                    continue
                pending = []
                for row_number, row in enumerate(reader, start=2):
                    reading = _build_supplementary_reading(row, sources_by_meter_id)
                    if isinstance(reading, dict):
                        collector.add(SECTION_SUPPLEMENTARY, row_number, name, reading)
                        continue
                    key = (reading.metering_point_id, reading.timestamp)
                    if key in seen:
                        collector.add(
                            SECTION_SUPPLEMENTARY, row_number, name,
                            {"__all__": ["Duplicate reading for this metering point and timestamp."]},
                        )
                        continue
                    seen.add(key)
                    pending.append(reading)
                    if len(pending) >= READING_BATCH_SIZE:
                        total += _bulk_create_supplementary(pending, name, collector)
                        pending = []
                if pending:
                    total += _bulk_create_supplementary(pending, name, collector)
                text.detach()
        except (zipfile.BadZipFile, UnicodeDecodeError, csv.Error) as exc:
            collector.add(SECTION_SUPPLEMENTARY, None, name, {"__all__": [_unreadable_member(name, exc)]})
    return total


def _bulk_create_readings(rows, member_name, collector, model):
    """Insert inside a savepoint, reporting DB errors without breaking the transaction.

    Return the inserted row count for manifest verification.
    """
    try:
        with transaction.atomic():
            model.objects.bulk_create(rows)
    except (IntegrityError, DataError):
        logger.exception(Event.READINGS_REJECTED, extra={"omitted": len(rows), "error_code": "database_rejected"})
        collector.add(
            SECTION_READINGS,
            None,
            member_name,
            {"__all__": ["The database rejected a batch of readings; the batch was skipped."]},
        )
        return 0
    return len(rows)


def _parse_shared_row(row, points_by_meter_id):
    """Validate the identity, time, value and provenance columns of one CSV row.

    Returns ``(parsed, None)`` or ``(None, errors)``. Provenance columns
    absent from older archives default to no Creation and blank fields.
    """
    meter_id = (row.get("meter_id") or "").strip()
    point = points_by_meter_id.get(meter_id)
    if point is None:
        return None, {"meter_id": [f"No imported metering point named '{meter_id}'."]}

    try:
        timestamp = _parse_datetime_utc(row.get("timestamp"))
    except (ValueError, TypeError, OverflowError) as exc:
        return None, {"timestamp": [f"Unreadable timestamp: {exc}"]}

    try:
        energy = _parse_decimal(row.get("energy_kwh"))
    except (InvalidOperation, ValueError, TypeError) as exc:
        return None, {"energy_kwh": [f"Unreadable energy value: {exc}"]}

    if abs(energy) > MAX_ENERGY_KWH:
        return None, {
            "energy_kwh": [
                f"Energy value {energy} exceeds the maximum representable value ({MAX_ENERGY_KWH} kWh)."
            ]
        }

    direction = (row.get("direction") or ReadingDirection.IN).strip().lower()
    if direction not in _VALID_DIRECTIONS:
        return None, {"direction": [f"Invalid direction '{direction}'. Expected one of: {', '.join(sorted(_VALID_DIRECTIONS))}."]}

    resolution = (row.get("resolution") or ReadingResolution.FIFTEEN_MIN).strip()
    if resolution not in _VALID_RESOLUTIONS:
        return None, {"resolution": [f"Invalid resolution '{resolution}'. Expected one of: {', '.join(sorted(_VALID_RESOLUTIONS))}."]}

    source = (row.get("import_source") or ImportSource.CSV).strip()
    if source not in _VALID_SOURCES:
        return None, {"import_source": [f"Invalid import source '{source}'."]}

    source_creation_raw = (row.get("source_creation") or "").strip()
    try:
        source_creation = _parse_datetime_utc(source_creation_raw) if source_creation_raw else None
    except (ValueError, TypeError, OverflowError) as exc:
        return None, {"source_creation": [f"Unreadable timestamp: {exc}"]}

    provenance = {name: (row.get(name) or "").strip() for name in READING_CSV_COLUMNS[7:]}
    for name, value in provenance.items():
        limit = MeterReading._meta.get_field(name).max_length
        if len(value) > limit:
            return None, {name: [f"Value exceeds the maximum length ({limit} characters)."]}
    provenance["source_creation"] = source_creation

    return {
        "point": point,
        "timestamp": timestamp,
        "energy": energy,
        "direction": direction,
        "resolution": resolution,
        "source": source,
        "provenance": provenance,
    }, None


def _build_reading(row, points_by_meter_id, batch_id, model):
    """A billable or held row, or field errors describing why it is invalid."""
    parsed, errors = _parse_shared_row(row, points_by_meter_id)
    if errors is not None:
        return errors
    ref = (row.get("estimate_ref") or "").strip()
    if ref and (model is not MeterReading or len(ref) > 100 or parsed["resolution"] != ReadingResolution.FIFTEEN_MIN
                or parsed["source"] != ImportSource.CSV):
        return {"estimate_ref": ["Invalid estimate reference."]}
    return model(
        **({"estimate_ref": ref} if model is MeterReading else {}),
        metering_point=parsed["point"],
        timestamp=parsed["timestamp"],
        energy_kwh=parsed["energy"],
        direction=parsed["direction"],
        resolution=parsed["resolution"],
        import_source=parsed["source"],
        import_batch=batch_id,
        **parsed["provenance"],
    )


# ── Entry point ────────────────────────────────────────────────────────────


def import_archive(fileobj, *, owner, sections=None, name_override=""):
    """Create a new ZEV from ``fileobj`` and return a summary dict.

    Raises ``ArchiveError`` when the file cannot be read at all, ``ValueError``
    for an incoherent section selection, and ``ImportFailed`` when the archive
    reads but its contents do not validate. Nothing is created in any of those
    cases.
    """
    with open_archive(fileobj) as archive:
        manifest = read_manifest(archive)
        available = manifest["sections"]

        sections = normalise_sections(sections, available=available) if sections else tuple(available)
        if not sections:
            raise ValueError("Select at least one section to import.")
        check_dependencies(sections)

        batch_id = uuid.uuid4()
        collector = _Collector()
        # Files written outside the database; removed again if the import rolls back.
        written_files = []

        try:
            with transaction.atomic():
                summary = _run_import(
                    archive,
                    manifest,
                    sections,
                    owner=owner,
                    name_override=name_override,
                    collector=collector,
                    batch_id=batch_id,
                    written_files=written_files,
                )
                # Raised inside the atomic block on purpose: it is what rolls the
                # whole import back, so a rejected archive leaves no ZEV behind.
                if collector:
                    raise ImportFailed(collector.errors, total_errors=collector.total)
        except BaseException:
            for name in written_files:
                discard_file(name)
            raise

        return summary


def _run_import(archive, manifest, sections, *, owner, name_override, collector, batch_id, written_files):
    zev_fields = {}
    if SECTION_ZEV in sections:
        zev_fields = {
            key: value
            for key, value in _load_json(archive, SECTION_FILES[SECTION_ZEV], expect_list=False).items()
            if key in ZEV_FIELDS and value is not None
        }
    elif SECTION_READINGS in sections and manifest["format_version"] >= 20 and any(
        manifest["counts"][key] for key in BOUNDARY_COUNTS
    ):
        # A readings-only selection omits the ZEV settings. Grid evidence
        # identifies a physical ZEV even in this case.
        zev_fields["zev_type"] = ZevType.ZEV

    # A name is needed whether or not the settings section travels, so it falls
    # back to what the manifest recorded about the source ZEV.
    source_name = (manifest.get("source_zev") or {}).get("name") or "Imported ZEV"
    zev_fields["name"] = name_override.strip() or zev_fields.get("name") or source_name
    zev_fields.pop("invoice_counter", None)  # set from the imported invoices below
    zev_fields.pop("credit_note_counter", None)  # likewise, from the imported credits
    # A legacy archive without the setting used unstructured references on ordinary IBANs.
    zev_fields.setdefault("scor_enabled", False)

    # Archives written before vat_mode existed carry only vat_number. Apply the
    # same rule the data migration uses: a number means the source was
    # VAT-registered. Without this the model's clean() rejects the pairing.
    if zev_fields.get("vat_number") and not zev_fields.get("vat_mode"):
        zev_fields["vat_mode"] = VatMode.REGISTERED

    zev = Zev(**zev_fields)
    try:
        zev.full_clean()
    except DjangoValidationError as exc:
        raise ImportFailed([{"section": SECTION_ZEV, "position": None, "label": zev_fields["name"], "errors": _normalise(exc)}])
    zev.save()
    # The importing account manages what it imported.
    grant_manager(zev, owner)

    summary = {
        "zev_id": str(zev.id),
        "zev_name": zev.name,
        "sections": list(sections),
        "counts": {},
        "warnings": collector.warnings,
    }

    # Format 6 carries the buildings; they come before the participants section
    # so landowner roles can resolve theirs.
    buildings_by_archive_id = None
    if SECTION_METERING_POINTS in sections and (manifest.get("format_version") or 0) >= 6:
        buildings_by_archive_id = _import_buildings(archive, zev, collector)
        summary["counts"]["buildings"] = len(buildings_by_archive_id)

    participants_by_archive_id = {}
    if SECTION_PARTICIPANTS in sections:
        parties_by_archive_id = None
        if (manifest.get("format_version") or 0) >= 5:
            parties_by_archive_id = _import_parties(archive, zev, collector)
            summary["counts"]["parties"] = len(parties_by_archive_id)
            summary["counts"]["party_roles"] = _import_party_roles(
                archive, zev, parties_by_archive_id, collector, buildings_by_archive_id
            )
        participants_by_archive_id = _import_participants(
            archive, zev, collector, parties_by_archive_id=parties_by_archive_id,
        )
        summary["counts"][SECTION_PARTICIPANTS] = len(participants_by_archive_id)

    points_by_meter_id = {}
    if SECTION_METERING_POINTS in sections:
        points_by_meter_id, assignment_count = _import_metering_points(
            archive, zev, participants_by_archive_id, collector, buildings_by_archive_id
        )
        if buildings_by_archive_id is None:
            _assign_buildings(zev, points_by_meter_id.values())
        summary["counts"][SECTION_METERING_POINTS] = len(points_by_meter_id)
        summary["counts"]["assignments"] = assignment_count
    else:
        ensure_initial_building(zev)

    if SECTION_TARIFFS in sections:
        summary["counts"][SECTION_TARIFFS] = _import_tariffs(
            archive, zev, collector, format_version=manifest.get("format_version"),
        )

    if SECTION_CHARGES in sections:
        summary["counts"][SECTION_CHARGES] = _import_charges(
            archive, zev, participants_by_archive_id, collector,
        )

    if SECTION_READINGS in sections:
        imported = _import_readings(
            archive, points_by_meter_id, collector, batch_id=batch_id, format_version=manifest["format_version"]
        )
        summary["counts"][SECTION_READINGS] = imported
        from metering.pool import MERGED
        approved = MeterReading.objects.filter(import_batch=batch_id).exclude(estimate_ref__in=["", MERGED])
        for ref in list(approved.order_by().values_list("estimate_ref", flat=True).distinct()):
            batch = uuid.uuid4()
            count = approved.filter(estimate_ref=ref).update(import_batch=batch)
            imported -= count
            ImportLog.objects.create(
                batch_id=batch, zev=zev, imported_by=owner, source=ImportSource.CSV, filename=f"Estimates ({ref})",
                csv_decision={"estimate_ref": ref}, rows_total=count, rows_imported=count, rows_skipped=0,
            )
        if (manifest.get("format_version") or 0) >= 9:
            summary["counts"]["quarantined_readings"] = _import_quarantine(
                archive, points_by_meter_id, collector, batch_id=batch_id, format_version=manifest["format_version"]
            )
        if manifest["format_version"] >= 20:
            summary["counts"].update(_import_reconciliation(archive, zev, points_by_meter_id, collector))
        ImportLog.objects.create(
            batch_id=batch_id,
            zev=zev,
            imported_by=owner,
            source=ImportSource.CSV,
            filename=f"ZEV import ({zev.name})",
            rows_total=imported,
            rows_imported=imported,
            rows_skipped=0,
        )

    if SECTION_SUPPLEMENTARY in sections:
        sources_by_meter_id, imported_sources = _import_supplementary_sources(
            archive, zev, participants_by_archive_id, points_by_meter_id, collector
        )
        summary["counts"][SECTION_SUPPLEMENTARY] = imported_sources
        summary["counts"]["supplementary_readings"] = _import_supplementary_readings(
            archive, sources_by_meter_id, collector
        )
        if imported_sources:
            collector.warn(
                UiNotice(
                    f"{imported_sources} energy data source(s) were imported disconnected, without their keys "
                    "or tokens. Each participant connects theirs again before new data arrives.",
                    "sources_disconnected",
                    count=imported_sources,
                )
            )

    if SECTION_INVOICES in sections:
        bank_transactions_by_archive_id = None
        if manifest["format_version"] >= 19:
            bank_transactions_by_archive_id = _import_bank_transactions(archive, zev, collector)
            summary["counts"]["bank_transactions"] = len(bank_transactions_by_archive_id)
        count, highest, applications = _import_invoices(
            archive, zev, participants_by_archive_id, collector,
            format_version=manifest["format_version"], parties_by_archive_id=parties_by_archive_id,
            bank_transactions_by_archive_id=bank_transactions_by_archive_id,
        )
        # Rejected invoices leave an incomplete set of payments. Only compare
        # totals once all the rows used to calculate them have been accepted.
        if bank_transactions_by_archive_id is not None and not collector:
            _check_transferred_spending(zev, collector, bank_transactions_by_archive_id.values())
        summary["counts"][SECTION_INVOICES] = count
        # Past the imported history, so the next billing run cannot mint a
        # number this ZEV already carries.
        next_counter = max(highest + 1, zev.invoice_counter)
        if next_counter != zev.invoice_counter:
            zev.invoice_counter = next_counter
            zev.save(update_fields=["invoice_counter"])

        summary["counts"]["credit_applications"] = _import_credit_applications(applications, zev, collector)
        credit_numbers = list(Credit.objects.filter(zev=zev).values_list("credit_number", flat=True))
        summary["counts"]["credits"] = len(credit_numbers)
        next_credit_counter = max(
            [_trailing_number(number) + 1 for number in credit_numbers] + [zev.credit_note_counter]
        )
        if next_credit_counter != zev.credit_note_counter:
            zev.credit_note_counter = next_credit_counter
            zev.save(update_fields=["credit_note_counter"])

        if SECTION_INVOICE_PDFS in sections:
            summary["counts"][SECTION_INVOICE_PDFS] = _import_invoice_pdfs(archive, zev)

    # After the invoices, so a document can be linked to its invoice.
    if SECTION_DELIVERED_DOCUMENTS in sections:
        summary["counts"][SECTION_DELIVERED_DOCUMENTS] = _import_delivered_documents(
            archive, zev, participants_by_archive_id, collector, written_files=written_files,
        )

    # Best-effort map lookups for every building the import ended up with.
    for building in zev.buildings.all():
        trigger_building_geocode_if_address_present(building)

    _verify_manifest_counts(manifest, summary, collector)

    summary["warning_diagnostics"] = [notice_data(value) for value in collector.warnings]
    return summary


def _assign_buildings(zev, points):
    """Place points imported without buildings by the participant-address rule,
    then drop the provisional default building when nothing ended up in it."""
    assign_buildings_from_participants(zev, points)
    Building.objects.filter(zev=zev, metering_points__isnull=True, landowner_roles__isnull=True).delete()
    default_building(zev)


def _verify_manifest_counts(manifest, summary, collector):
    """Where the manifest and what the importer produced disagree, the archive
    is corrupt or tampered (a readings member dropped out of a truncated ZIP,
    say), and a backup feature must not report such an import as a success."""
    declared = manifest.get("counts") or {}
    for key, expected in declared.items():
        if key not in summary["counts"]:
            continue  # a section the user chose not to import
        # ``assignments``, ``parties``, ``party_roles`` and ``buildings`` count within a section.
        section = SUBCOUNT_SECTIONS.get(key, key)
        # Entry-level failures already explain a shortfall for that section —
        # re-reporting it as an integrity problem would just be noise. The
        # check exists for the *unexplained* discrepancy: a readings member
        # that dropped out of a truncated ZIP, say.
        if any(e["section"] == section for e in collector.errors):
            continue
        actual = summary["counts"][key]
        if actual != expected:
            name = key[:-1] if expected == 1 and key.endswith("s") else key
            collector.add(
                section,
                None,
                "manifest",
                {
                    "__all__": [
                        f"The archive declares {expected} {name}, but the import produced {actual}. "
                        "The archive is corrupt or was modified; nothing was imported."
                    ]
                },
            )
