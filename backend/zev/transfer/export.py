"""Build a transfer archive for one ZEV.

The archive builder is deliberately a plain function over a file object rather
than a view helper. Readings are the part that does not fit in memory — the
demo ZEV alone holds ~35k rows for three meters over four months, and a
twenty-meter community over three years is on the order of two million — so
every reading query is iterated and streamed straight into the ZIP member, and
the caller supplies somewhere to put the result (a temporary file today, object
storage from a Celery task later). Moving this off the request path is then a
change of caller, not a rewrite.
"""

import csv
import hashlib
import io
import json
import time
import zipfile
from datetime import datetime, timezone
from decimal import Decimal
from itertools import batched, chain

from django.core.serializers.json import DjangoJSONEncoder
from django.db import connection, transaction
from django.db.models import Exists, F, OuterRef, Prefetch, Q, Sum

from config.ui_notices import UiNotice
from inbox.models import DeliveredDocument
from invoices.models import BankTransaction, Charge, Credit, Invoice, ItemisedBankEntry
from metering.models import (
    BoundaryMeter, BoundaryReading, MeterReading, QuarantinedReading, ReconciliationProfile, SourceHolder,
    SupplementaryReading, SupplementarySource,
)
from tariffs.models import Tariff, TariffPeriod
from zev.models import Building, MeteringPoint, MeteringPointAssignment, Participant, Party, PvPlane, ZevPartyRole

from .limits import (
    check_archive_members, check_compressed_size, check_expanded_size, check_member_counts, check_member_ratio,
)
from .schema import (
    BOUNDARY_CONFIG_FILE,
    BOUNDARY_READINGS_FILE,
    BOUNDARY_READING_CSV_COLUMNS,
    CHARGE_FIELDS,
    ASSIGNMENT_FIELDS,
    BANK_TRANSACTION_FIELDS,
    BANK_TRANSACTIONS_FILE,
    DYNAMIC_SOURCE_FIELDS,
    FORMAT_VERSION,
    INVOICE_FIELDS,
    INVOICE_ITEM_FIELDS,
    PAYMENT_FIELDS,
    CREDIT_APPLICATION_FIELDS,
    CREDIT_FIELDS,
    DELIVERED_DOCUMENT_FIELDS,
    DELIVERED_DOCUMENTS_DIR,
    INVOICE_PDFS_DIR,
    MANIFEST_NAME,
    BUILDING_FIELDS,
    BUILDINGS_FILE,
    METERING_POINT_FIELDS,
    PV_PLANE_FIELDS,
    PARTICIPANT_FIELDS,
    PARTIES_FILE,
    PARTY_FIELDS,
    PARTY_ROLE_FIELDS,
    PARTY_ROLES_FILE,
    QUARANTINE_DIR,
    READING_CSV_COLUMNS,
    READINGS_DIR,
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
    SUPPLEMENTARY_READING_CSV_COLUMNS,
    SUPPLEMENTARY_READING_PROVIDERS,
    SUPPLEMENTARY_READINGS_DIR,
    SUPPLEMENTARY_SOURCE_FIELDS,
    TARIFF_FIELDS,
    TARIFF_PERIOD_FIELDS,
    ZEV_FIELDS,
    check_dependencies,
    normalise_sections,
)

# Rows pulled from the database at a time while streaming readings out.
READING_CHUNK_SIZE = 5000


def _fields(instance, names):
    return {name: getattr(instance, name) for name in names}


class _TransferZip(zipfile.ZipFile):
    """Account for expanded and compressed bytes as the snapshot is streamed."""

    def __init__(self, fileobj):
        super().__init__(fileobj, "w", zipfile.ZIP_DEFLATED)
        self.expanded = 0
        self.pdfs = 0

    def _write_chunks(self, name, chunks, *, pdf=False):
        self.pdfs += int(pdf)
        check_member_counts(len(self.infolist()) + 1 - self.pdfs, self.pdfs)
        info = zipfile.ZipInfo(name, time.localtime()[:6])
        info.compress_type = zipfile.ZIP_DEFLATED
        with self.open(info, "w") as member:
            for data in chunks:
                self.expanded += len(data)
                check_expanded_size(self.expanded)
                member.write(data)
                check_compressed_size(self.fp.tell(), exporting=True)
        check_member_ratio(info)

    def write_json(self, name, payload):
        data = json.dumps(payload, cls=DjangoJSONEncoder, indent=2, ensure_ascii=False).encode("utf-8")
        self._write_chunks(name, (data,))

    def write_pdf(self, name, source):
        self._write_chunks(name, iter(lambda: source.read(128 * 1024), b""), pdf=True)

    def write_csv(self, name, columns, rows):
        count = 0

        def chunks():
            nonlocal count
            for batch in batched(chain((columns,), rows), READING_CHUNK_SIZE):
                text = io.StringIO(newline="")
                csv.writer(text).writerows(batch)
                yield text.getvalue().encode("utf-8")
                count += len(batch)

        self._write_chunks(name, chunks())
        return count - 1  # exclude the header


def _reading_csv_name(meter_id):
    """A ZIP member name derived from a meter id, safe on every filesystem.

    ``meter_id`` is free text: real Swiss ids are alphanumeric, but nothing in
    the model stops a slash or a backslash, and either would make the extracted
    archive write outside ``readings/``.

    Sanitising alone is not enough: two distinct ids such as ``A/B`` and
    ``A_B`` sanitise to the same string, and writing a second ZIP member under
    the same name would silently drop the first meter's readings from the
    archive — the worst failure mode for a backup feature. Appending a short
    hash of the raw id makes the member name a lossless function of the id, so
    every meter always gets its own file. (Importers read ``meter_id`` from the
    CSV rows, never from the member name, so renaming is safe on round-trip.)
    """
    safe = "".join(char if char.isalnum() or char in "-_." else "_" for char in meter_id)
    digest = hashlib.sha1(meter_id.encode("utf-8")).hexdigest()[:8]
    return f"{READINGS_DIR}/{safe or 'meter'}-{digest}.csv"


def _quarantine_csv_name(meter_id):
    return _reading_csv_name(meter_id).replace(f"{READINGS_DIR}/", f"{QUARANTINE_DIR}/", 1)


def _supplementary_csv_name(meter_id):
    """The member of a source's readings: ``_reading_csv_name`` for the other directory."""
    safe = "".join(char if char.isalnum() or char in "-_." else "_" for char in meter_id)
    digest = hashlib.sha1(meter_id.encode("utf-8")).hexdigest()[:8]
    return f"{SUPPLEMENTARY_READINGS_DIR}/{safe or 'meter'}-{digest}.csv"


def pdf_member_name(invoice_number):
    """A ZIP member name derived from an invoice number, same construction as
    ``_reading_csv_name`` and for the same reason: ``invoice_prefix`` is free
    text, so two distinct numbers can sanitise to the same string, and a
    binary PDF has no internal field the importer could use to notice a
    collision the way a reading CSV's own rows do. The importer recomputes
    this from the same ``invoice_number`` rather than reading it from a
    manifest — deterministic on both sides, so nothing needs to be stored
    twice.
    """
    safe = "".join(char if char.isalnum() or char in "-_." else "_" for char in invoice_number)
    digest = hashlib.sha1(invoice_number.encode("utf-8")).hexdigest()[:8]
    return f"{INVOICE_PDFS_DIR}/{safe or 'invoice'}-{digest}.pdf"


def credit_pdf_member_name(credit_number):
    """The ``pdf_member_name`` of a credit note: its own prefix so a credit and
    an invoice sharing a number text cannot share a member."""
    safe = "".join(char if char.isalnum() or char in "-_." else "_" for char in credit_number)
    digest = hashlib.sha1(f"credit:{credit_number}".encode("utf-8")).hexdigest()[:8]
    return f"{INVOICE_PDFS_DIR}/credit-{safe or 'credit'}-{digest}.pdf"


def delivered_document_member_name(archive_id):
    """The ZIP member of a delivered document: named by its archive id, a UUID,
    so unlike ``pdf_member_name`` there is nothing to sanitise and two documents
    can never share a member. The importer recomputes it from the record's ``id``."""
    return f"{DELIVERED_DOCUMENTS_DIR}/{archive_id}.pdf"


def _export_zev(zev):
    return _fields(zev, ZEV_FIELDS)


def _export_parties(zev):
    return [
        {"id": str(party.id), **_fields(party, PARTY_FIELDS)}
        for party in Party.objects.filter(zev=zev).order_by("sort_name", "first_name", "id")
    ]


def _export_party_roles(zev):
    return [
        {
            "party_id": str(row.party_id),
            "building_id": str(row.building_id) if row.building_id else None,
            **_fields(row, PARTY_ROLE_FIELDS),
        }
        for row in ZevPartyRole.objects.filter(zev=zev).order_by("role", "valid_from", "id")
    ]


def _export_participants(zev):
    return [
        {"id": str(participant.id), "party_id": str(participant.party_id), **_fields(participant, PARTICIPANT_FIELDS)}
        for participant in Participant.objects.filter(zev=zev).order_by("party__sort_name", "party__first_name", "id")
    ]


def _export_buildings(zev):
    return [
        {"id": str(building.id), **_fields(building, BUILDING_FIELDS)}
        for building in Building.objects.filter(zev=zev).order_by("name", "id")
    ]


def _export_metering_points(zev):
    points = list(MeteringPoint.objects.filter(zev=zev).order_by("meter_id"))
    assignments_by_point = {}
    for assignment in (
        MeteringPointAssignment.objects.filter(metering_point__zev=zev)
        .order_by("metering_point_id", "valid_from")
    ):
        assignments_by_point.setdefault(assignment.metering_point_id, []).append(assignment)

    planes_by_point = {}
    for plane in PvPlane.objects.filter(metering_point__zev=zev).order_by("metering_point_id", "created_at", "id"):
        planes_by_point.setdefault(plane.metering_point_id, []).append(plane)

    return [
        {
            "id": str(point.id),
            "building_id": str(point.building_id),
            **_fields(point, METERING_POINT_FIELDS),
            "pv_planes": [_fields(plane, PV_PLANE_FIELDS) for plane in planes_by_point.get(point.id, [])],
            "assignments": [
                {
                    "id": str(assignment.id),
                    # The archive's own reference, remapped on import. Exporting
                    # the participant id rather than a name is what makes the
                    # link survive two participants who share one.
                    "participant_id": str(assignment.participant_id),
                    **_fields(assignment, ASSIGNMENT_FIELDS),
                }
                for assignment in assignments_by_point.get(point.id, [])
            ],
        }
        for point in points
    ]


def _export_tariffs(zev):
    # The Prefetch pins the period ordering, so ``periods.all()`` below serves
    # from the prefetch cache instead of re-querying per tariff (a plain
    # prefetch_related("periods") is defeated by the order_by).
    tariffs = Tariff.objects.filter(zev=zev).select_related("dynamic_source", "rmp_source").prefetch_related(
        Prefetch("periods", queryset=TariffPeriod.objects.order_by("period_type", "id"))
    ).order_by("name", "valid_from")
    return [
        {
            "id": str(tariff.id),
            **_fields(tariff, TARIFF_FIELDS),
            # By natural key, not by id: the source is shared across communities
            # and its surrogate id is meaningless on another instance.
            "dynamic_source": (
                _fields(tariff.dynamic_source, DYNAMIC_SOURCE_FIELDS)
                if tariff.dynamic_source_id else None
            ),
            "rmp_source": _fields(tariff.rmp_source, DYNAMIC_SOURCE_FIELDS) if tariff.rmp_source_id else None,
            "periods": [
                {"id": str(period.id), **_fields(period, TARIFF_PERIOD_FIELDS)}
                for period in tariff.periods.all()
            ],
        }
        for tariff in tariffs
    ]


def _export_charges(zev):
    charges = Charge.objects.filter(zev=zev).prefetch_related("participants").order_by("charge_date", "created_at", "id")
    return [
        {
            "id": str(charge.id),
            **_fields(charge, CHARGE_FIELDS),
            "participant_ids": sorted(str(participant.id) for participant in charge.participants.all()),
        }
        for charge in charges
    ]


def _export_invoices(zev):
    return [
        {
            "id": str(invoice.id),
            "participant_id": str(invoice.participant_id),
            **_fields(invoice, INVOICE_FIELDS),
            "items": [
                {"id": str(item.id), **_fields(item, INVOICE_ITEM_FIELDS)}
                for item in invoice.items.all()
            ],
            "payments": [
                {
                    "bank_transaction_id": str(payment.bank_transaction_id) if payment.bank_transaction_id else None,
                    **_fields(payment, PAYMENT_FIELDS),
                }
                for payment in invoice.payments.all()
            ],
            "credits": [_fields(credit, CREDIT_FIELDS) for credit in invoice.credits.all()],
            "credit_applications": [
                {"credit_number": application.credit.credit_number, **_fields(application, CREDIT_APPLICATION_FIELDS)}
                for application in invoice.credit_applications.all()
            ],
            "reading_impacts": [
                {"evidence": impact.evidence, "created_at": impact.created_at.isoformat(),
                 "resolved_at": impact.resolved_at.isoformat() if impact.resolved_at else None,
                 "resolution": impact.resolution}
                for impact in invoice.reading_impacts.all()
            ],
            "dynamic_evidence": [
                {
                    "dynamic_source": _fields(evidence.source, DYNAMIC_SOURCE_FIELDS),
                    "tariff_id_snapshot": str(evidence.tariff_id_snapshot),
                    "evidence_from": evidence.evidence_from.isoformat(),
                    "evidence_to": evidence.evidence_to.isoformat(),
                }
                for evidence in invoice.dynamic_evidence.all()
            ],
        }
        # Import assigns fresh timestamps in archive order. Preserve the
        # replacement sequence even when an invoice prefix has changed.
        for invoice in Invoice.objects.filter(zev=zev).prefetch_related(
            "items", "payments", "credits", "credit_applications__credit", "dynamic_evidence__source", "reading_impacts",
        ).order_by("period_start", "created_at", "id")
    ]


def _export_bank_transactions(zev):
    rows = BankTransaction.with_spending().filter(zev=zev).annotate(local_spent=Sum("payments__amount_chf"))
    local_keys = BankTransaction.objects.filter(zev=zev).values("dedupe_key")
    entries = ItemisedBankEntry.objects.filter(
        Q(zev=zev) | Q(entry_key__in=local_keys) | Q(detail_key__in=local_keys),
    )
    itemised = set(entries.values_list("entry_key", "detail_key"))
    covered = ItemisedBankEntry.covered().filter(entry_key__in=entries.values("entry_key"))
    references = zev.bank_payment_references.values_list("dedupe_key", "reference")
    transactions = []
    for row in rows.order_by("booked_on", "created_at", "id"):
        # Only local invoices travel. Preserve the amount already used outside this archive.
        row.transferred_total_chf = row.amount if row.reversed_copy else min(row.amount, row.shared_spending)
        row.transferred_local_chf = (row.local_spent or Decimal(0)).quantize(Decimal("0.01"))
        transactions.append({"id": str(row.id), **_fields(row, BANK_TRANSACTION_FIELDS)})
    return {
        "transactions": transactions,
        "itemised_entries": sorted(itemised),
        "covered_entries": sorted(set(covered.values_list("entry_key", flat=True))),
        "references": sorted(references),
    }


def _delivered_documents(zev):
    return DeliveredDocument.objects.filter(zev=zev).order_by("delivered_at", "id")


def _export_delivered_documents(zev):
    """One record per delivered document of the ZEV, superseded and withdrawn
    ones included: delivery is history, and a withdrawn document stays a fact.
    Withdrawn documents travel withdrawn."""
    return [
        {
            "id": str(document.id),
            "participant_id": str(document.participant_id) if document.participant_id else None,
            "invoice_number": document.invoice.invoice_number if document.invoice_id else None,
            "superseded_by_id": str(document.superseded_by_id) if document.superseded_by_id else None,
            **_fields(document, DELIVERED_DOCUMENT_FIELDS),
        }
        for document in _delivered_documents(zev).select_related("invoice")
    ]


def _write_delivered_documents(archive, zev):
    """Copy every delivered document's bytes into the archive: the stored file,
    or for a contract held by reference the issued PDF. Documents are immutable,
    so these are exactly the bytes the participant received."""
    documents = _delivered_documents(zev).select_related("contract_issue").only("id", "file", "contract_issue__pdf")
    for document in documents.iterator(chunk_size=10):
        with document.open_file() as source:
            archive.write_pdf(delivered_document_member_name(document.id), source)


def _write_readings(archive, zev):
    """Stream billable rows, including a header-only member for empty meters."""
    points = MeteringPoint.objects.filter(zev=zev).order_by("meter_id")
    return _write_observation_members(archive, points, MeterReading, _reading_csv_name)


def _write_quarantine(archive, zev):
    """Stream held rows only for meters with data; return the total row count."""
    held_point_ids = QuarantinedReading.objects.filter(metering_point__zev=zev).values("metering_point_id")
    points = MeteringPoint.objects.filter(zev=zev, pk__in=held_point_ids).order_by("meter_id")
    return _write_observation_members(archive, points, QuarantinedReading, _quarantine_csv_name)


def _observation_rows(model, point):
    queryset = (
        model.objects.filter(metering_point=point)
        .order_by("timestamp", "direction")
        .values_list(*READING_CSV_COLUMNS[1:])
    )
    for values in queryset.iterator(chunk_size=READING_CHUNK_SIZE):
        row = dict(zip(READING_CSV_COLUMNS[1:], values))
        row["timestamp"] = row["timestamp"].astimezone(timezone.utc).isoformat()
        creation = row["source_creation"]
        row["source_creation"] = creation.astimezone(timezone.utc).isoformat() if creation else ""
        yield [point.meter_id, *row.values()]


def _write_reconciliation(archive, zev):
    """Keep boundary evidence separate from the CSVs fed to ordinary meters."""
    meters = list(BoundaryMeter.objects.filter(zev=zev).order_by("meter_id").values("meter_id", "released"))
    profiles = list(
        ReconciliationProfile.objects.filter(metering_point__zev=zev).order_by("metering_point__meter_id")
        .values("valid_from", "valid_to", "signed", meter_id=F("metering_point__meter_id"))
    )
    archive.write_json(BOUNDARY_CONFIG_FILE, {"meters": meters, "profiles": profiles})
    readings = (
        BoundaryReading.objects.filter(meter__zev=zev).order_by("meter_id", "timestamp", "created_at", "pk")
        .values_list("meter__meter_id", *BOUNDARY_READING_CSV_COLUMNS[1:])
    )
    rows = (
        [value.isoformat() if isinstance(value, datetime) else value for value in row]
        for row in readings.iterator(chunk_size=READING_CHUNK_SIZE)
    )
    count = archive.write_csv(BOUNDARY_READINGS_FILE, BOUNDARY_READING_CSV_COLUMNS, rows)
    return {"boundary_meters": len(meters), "boundary_profiles": len(profiles), "boundary_readings": count}


def _write_observation_members(archive, points, model, member_name):
    return sum(
        archive.write_csv(member_name(point.meter_id), READING_CSV_COLUMNS, _observation_rows(model, point))
        for point in points
    )


def _export_supplementary_sources(zev):
    """The ZEV's energy data sources, by ``meter_id`` and archive ``participant_id`` (``null`` for the grid connection point and ZEV-held sources). No secret, no state."""
    return [
        {
            "id": str(source.id),
            "meter_id": source.metering_point.meter_id if source.metering_point_id else None,
            "participant_id": str(source.participant_id) if source.participant_id else None,
            **_fields(source, SUPPLEMENTARY_SOURCE_FIELDS),
        }
        for source in SupplementarySource.objects.filter(zev=zev)
        .select_related("metering_point")
        .order_by("metering_point__meter_id", "created_at", "id")
    ]


def _write_supplementary_readings(archive, zev):
    """Stream each meter's history, including intervals kept after stopping history."""
    readings = SupplementaryReading.objects.filter(metering_point__zev=zev)
    if readings.exclude(
        source__zev=zev, source__held_by=SourceHolder.PARTICIPANT, source__provider__in=SUPPLEMENTARY_READING_PROVIDERS,
        source__metering_point_id=F("metering_point_id"),
    ).exists():
        raise ValueError(UiNotice(
            "Some energy readings do not match their source. Check the sources before exporting own energy data.",
            "transfer_invalid_source",
        ))
    # A current history source still gets a header-only file when empty.
    history_points = SupplementarySource.objects.filter(zev=zev, provides_history=True)
    points = MeteringPoint.objects.filter(zev=zev).filter(
        Exists(history_points.filter(metering_point=OuterRef("pk")))
        | Exists(readings.filter(metering_point=OuterRef("pk")))
    ).order_by("meter_id")
    total = 0
    for point in points:
        meter_id = point.meter_id
        queryset = readings.filter(metering_point=point).order_by("timestamp").values_list(
            *SUPPLEMENTARY_READING_CSV_COLUMNS[1:]
        )
        rows = (
            [meter_id, timestamp.astimezone(timezone.utc).isoformat(), *values]
            for timestamp, *values in queryset.iterator(chunk_size=READING_CHUNK_SIZE)
        )
        total += archive.write_csv(_supplementary_csv_name(meter_id), SUPPLEMENTARY_READING_CSV_COLUMNS, rows)
    return total


def _with_pdf(model, zev):
    return model.objects.filter(zev=zev).exclude(pdf_file="").exclude(pdf_file__isnull=True)


def _write_invoice_pdfs(archive, zev):
    """Copy stored invoice and credit PDFs and return the manifest count."""
    written = 0
    for invoice in _with_pdf(Invoice, zev).order_by("invoice_number"):
        with invoice.pdf_file.open("rb") as source:
            archive.write_pdf(pdf_member_name(invoice.invoice_number), source)
        written += 1
    for credit in _with_pdf(Credit, zev).order_by("credit_number"):
        with credit.pdf_file.open("rb") as source:
            archive.write_pdf(credit_pdf_member_name(credit.credit_number), source)
        written += 1
    return written


def build_archive(zev, sections, fileobj, *, instance_name=""):
    """Write a transfer archive for ``zev`` into ``fileobj``.

    ``sections`` is validated first: an incomplete selection (readings without
    metering points, say) fails here rather than producing an archive that
    cannot be imported.
    """
    sections = normalise_sections(sections)
    if not sections:
        raise ValueError("Select at least one section to export.")
    check_dependencies(sections)

    # durable=True rejects application nesting and handles Django's TestCase
    # exception itself. Set isolation only when we open a new transaction.
    starts_transaction = not connection.in_atomic_block

    # One transaction so the whole archive is a snapshot: sections are read at
    # different moments (readings alone can stream for minutes on a large
    # community), and without a repeatable-read snapshot a concurrent edit can
    # leave an archive that never existed as a state, with manifest counts that
    # disagree with the CSV contents.
    with transaction.atomic(durable=True):
        if connection.vendor == "postgresql" and starts_transaction:
            # transaction.atomic() alone only buys READ COMMITTED on
            # PostgreSQL; the export needs every statement to see the same
            # committed state, so pin the transaction to REPEATABLE READ.
            # durable=True means this block must be the outermost transaction:
            # inside an outer atomic it fails loudly with a RuntimeError
            # instead of degrading to a savepoint where SET TRANSACTION
            # ISOLATION LEVEL would blow up as Postgres 25001.
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        return _write_archive(zev, sections, fileobj, instance_name=instance_name)


def _write_archive(zev, sections, fileobj, *, instance_name=""):
    """The actual writer, inside ``build_archive``'s transaction."""
    # Refuse before opening files or streaming readings.
    pdfs = 0
    if SECTION_INVOICE_PDFS in sections:
        pdfs += _with_pdf(Invoice, zev).count() + _with_pdf(Credit, zev).count()
    if SECTION_DELIVERED_DOCUMENTS in sections:
        pdfs += _delivered_documents(zev).count()
    check_member_counts(0, pdfs)
    counts = {}
    with _TransferZip(fileobj) as archive:
        if SECTION_ZEV in sections:
            archive.write_json(SECTION_FILES[SECTION_ZEV], _export_zev(zev))

        if SECTION_PARTICIPANTS in sections:
            parties, roles = _export_parties(zev), _export_party_roles(zev)
            counts["parties"], counts["party_roles"] = len(parties), len(roles)
            archive.write_json(PARTIES_FILE, parties)
            archive.write_json(PARTY_ROLES_FILE, roles)
            participants = _export_participants(zev)
            counts[SECTION_PARTICIPANTS] = len(participants)
            archive.write_json(SECTION_FILES[SECTION_PARTICIPANTS], participants)

        if SECTION_METERING_POINTS in sections:
            buildings = _export_buildings(zev)
            counts["buildings"] = len(buildings)
            archive.write_json(BUILDINGS_FILE, buildings)
            points = _export_metering_points(zev)
            counts[SECTION_METERING_POINTS] = len(points)
            counts["assignments"] = sum(len(p["assignments"]) for p in points)
            archive.write_json(SECTION_FILES[SECTION_METERING_POINTS], points)

        if SECTION_TARIFFS in sections:
            tariffs = _export_tariffs(zev)
            counts[SECTION_TARIFFS] = len(tariffs)
            archive.write_json(SECTION_FILES[SECTION_TARIFFS], tariffs)

        if SECTION_CHARGES in sections:
            charges = _export_charges(zev)
            counts[SECTION_CHARGES] = len(charges)
            archive.write_json(SECTION_FILES[SECTION_CHARGES], charges)

        if SECTION_READINGS in sections:
            counts[SECTION_READINGS] = _write_readings(archive, zev)
            counts["quarantined_readings"] = _write_quarantine(archive, zev)
            counts.update(_write_reconciliation(archive, zev))

        if SECTION_SUPPLEMENTARY in sections:
            sources = _export_supplementary_sources(zev)
            counts[SECTION_SUPPLEMENTARY] = len(sources)
            archive.write_json(SECTION_FILES[SECTION_SUPPLEMENTARY], sources)
            counts["supplementary_readings"] = _write_supplementary_readings(archive, zev)

        if SECTION_INVOICES in sections:
            invoices = _export_invoices(zev)
            counts[SECTION_INVOICES] = len(invoices)
            counts["credits"] = sum(len(invoice["credits"]) for invoice in invoices)
            counts["credit_applications"] = sum(len(invoice["credit_applications"]) for invoice in invoices)
            archive.write_json(SECTION_FILES[SECTION_INVOICES], invoices)
            bank_transactions = _export_bank_transactions(zev)
            counts["bank_transactions"] = len(bank_transactions["transactions"])
            archive.write_json(BANK_TRANSACTIONS_FILE, bank_transactions)

        if SECTION_INVOICE_PDFS in sections:
            counts[SECTION_INVOICE_PDFS] = _write_invoice_pdfs(archive, zev)

        if SECTION_DELIVERED_DOCUMENTS in sections:
            documents = _export_delivered_documents(zev)
            counts[SECTION_DELIVERED_DOCUMENTS] = len(documents)
            archive.write_json(SECTION_FILES[SECTION_DELIVERED_DOCUMENTS], documents)
            _write_delivered_documents(archive, zev)

        # Written last so its counts are the ones actually produced.
        manifest = {
            "format_version": FORMAT_VERSION,
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "source_instance": instance_name,
            "sections": list(sections),
            "counts": counts,
            # Kept so an in-place restore that preserves identity stays possible
            # as a later feature rather than a re-export. The importer never
            # reads the id — it always mints new ids — but falls back to the
            # name when the settings section does not travel.
            "source_zev": {"id": str(zev.id), "name": zev.name},
        }
        archive.write_json(MANIFEST_NAME, manifest)

    # Include the central directory in the upload size. ZipInfo retains the
    # final per-member sizes after close, so no second ZIP read is needed.
    check_compressed_size(fileobj.tell(), exporting=True)
    check_archive_members(archive)
    return manifest


def archive_filename(zev, *, today):
    slug = "".join(char if char.isalnum() else "-" for char in zev.name.lower()).strip("-")
    slug = "-".join(part for part in slug.split("-") if part) or "zev"
    return f"openzev-export-{slug}-{today.isoformat()}.zip"
