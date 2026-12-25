"""Single-membership disclosure, independent of account and transfer serializers."""

import re
import zipfile
from collections import Counter
from datetime import date, timedelta
from tempfile import SpooledTemporaryFile

from django.db import connection, transaction
from django.db.models import BinaryField, Case, Exists, F, OuterRef, Q, TextField, When
from django.db.models.functions import Cast, Coalesce, Greatest, Least, Length
from django.utils import timezone

from allocation.validity import active_during, civil_date, period_end_exclusive_dt, period_start_dt
from audit.models import AuditEvent, AuditEventStatus
from inbox.models import DeliveredDocument, DocumentKind
from invoices.camt054 import references_in_text
from invoices.models import (
    BankPaymentReference, BankTransaction, ContractIssue, Credit, CreditApplication, EmailLog, Invoice, InvoiceAccessToken, InvoiceItem,
    Payment,
)
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from zev.models import AllocationMode, MeteringPointAssignment, PartyKind

from .exporters import ExportNotPossibleError, ExportResult
from .participant_archive import MAX_DOCUMENTS, MAX_PDF_BYTES, ParticipantArchive, size_limit
from .scope import exportable_participants

MAX_ASSIGNMENTS = 500
_CONTACT = (
    "kind", "title", "first_name", "last_name", "organisation_name", "name_addition",
    "email", "address_line1", "address_line2", "postal_code", "city",
)
_INVOICE = (
    "id", "invoice_number", "period_start", "period_end", "status", "total_local_kwh",
    "total_grid_kwh", "total_feed_in_kwh", "total_local_sold_kwh", "local_sale_chf",
    "local_sale_feed_in_chf", "subtotal_chf", "vat_rate", "vat_base_chf", "pass_through_chf",
    "vat_chf", "embedded_vat_chf", "rounding_chf", "due_rounding_chf", "total_chf",
    "credit_applied_chf", "amount_due_chf", "pdf_status", "sent_at", "approved_at",
    "invoice_date", "due_date", "created_at", "updated_at",
)
_CREDIT = (
    "id", "credit_number", "kind", "source_invoice_id", "amount_chf", "rounding_chf",
    "vat_mode", "vat_rate", "vat_chf", "embedded_vat_chf", "refunded_chf", "refunded_on",
    "pdf_status", "created_at",
)
_READINGS = ("assignment_id", "id", "metering_point_id", "timestamp", "energy_kwh", "direction", "resolution")
# Do not copy a pasted invitation, invoice link or credential from a plain text
# field. Arbitrary JSON, party notes and mail templates/errors are excluded.
_CREDENTIAL = re.compile(
    r"https?://|/(?:join|i)/|[?&](?:s|token)=|\boz[a-z]_[\w-]+|\bbearer\s+\S+"
    r"|(?:password|passwort|mot de passe|secret|token|api[_ -]?key|authorization)\s*[:=]",
    re.I,
)


def _safe(out, section, pk, field, value):
    if isinstance(value, str) and _CREDENTIAL.search(value):
        out.redact(section, pk, field, "possible_link_or_credential")
        return None
    return value


def _fields(out, section, obj, names):
    return {key: _safe(out, section, obj.pk, key, getattr(obj, key)) for key in names}


def _check_recipient_size(records):
    if records.alias(size=Length(Cast("recipient", TextField()))).filter(size__gt=16_384).exists():
        raise size_limit()


def _billing_pdf_reason(record, participant):
    snapshot = record.recipient
    if not isinstance(snapshot, dict) or snapshot.get("party") not in (None, "", str(participant.party_id)):
        return "unverified_recipient"
    if getattr(record, "has_link", False):
        return "access_link"
    if not snapshot.get("party"):
        return "unverified_origin"
    if any(isinstance(value, str) and _CREDENTIAL.search(value) for value in snapshot.values()):
        return "possible_access_link"
    return None


def _recipient(out, invoice, reason):
    if reason == "unverified_recipient":
        out.redact("invoices", invoice.pk, "recipient", reason)
        return {}
    recipient = {}
    for key in (*_CONTACT, "name"):
        value = invoice.recipient.get(key)
        if value is None:
            continue
        if not isinstance(value, str) or len(value) > 254:
            out.redact("invoices", invoice.pk, f"recipient.{key}", "invalid_value")
            continue
        recipient[key] = _safe(out, "invoices", invoice.pk, f"recipient.{key}", value)
    return recipient


def _reading_rows(assignments, participant):
    durations = {
        ReadingResolution.FIFTEEN_MIN: timedelta(minutes=15),
        ReadingResolution.HOURLY: timedelta(hours=1),
    }
    for assignment in assignments:
        if assignment.allocation_mode != AllocationMode.PERSONAL:
            continue
        start = max(assignment.valid_from, participant.valid_from)
        end = min(assignment.valid_to or date.max, participant.valid_to or date.max)
        if start > end:
            continue
        if assignment.overlaps:
            raise ExportNotPossibleError("Resolve overlapping meter assignments before exporting.", code="overlap")

        readings = MeterReading.objects.filter(
            metering_point_id=assignment.metering_point_id, timestamp__gte=period_start_dt(start),
        )
        until = None if end == date.max else period_end_exclusive_dt(end)
        if until:
            readings = readings.filter(timestamp__lt=until)
        for row in readings.order_by("timestamp", "id").values(*_READINGS[1:]).iterator():
            # A malformed interval that straddles a move must not disclose
            # consumption from the next assignment.
            ts = row["timestamp"]
            resolution = row["resolution"]
            if resolution == ReadingResolution.DAILY:
                if ts != period_start_dt(civil_date(ts)):
                    raise ExportNotPossibleError("Check daily reading start times before exporting.", code="invalid_reading")
            elif resolution not in durations or (until and ts + durations[resolution] > until):
                raise ExportNotPossibleError("Check reading intervals before exporting.", code="invalid_reading")
            if row["direction"] not in ReadingDirection.values:
                raise ExportNotPossibleError("Check reading directions before exporting.", code="invalid_reading")
            row["timestamp"] = ts.isoformat()
            yield (assignment.pk, *(row[key] for key in _READINGS[1:]))


def _meter_history(out, participant):
    others = MeteringPointAssignment.objects.filter(
        metering_point_id=OuterRef("metering_point_id"),
    ).exclude(pk=OuterRef("pk"))
    assignments = list(MeteringPointAssignment.objects.filter(
        participant=participant, metering_point__zev_id=participant.zev_id,
    ).alias(
        window_start=Greatest("valid_from", participant.valid_from),
        window_end=Least(Coalesce("valid_to", date.max), participant.valid_to or date.max),
    ).annotate(
        overlaps=Exists(active_during(others, OuterRef("window_start"), OuterRef("window_end"))),
    ).select_related("metering_point").order_by("valid_from", "id")[:MAX_ASSIGNMENTS + 1])
    if len(assignments) > MAX_ASSIGNMENTS:
        raise size_limit()
    out.table("assignments", (
        _fields(out, "assignments", row, (
            "id", "metering_point_id", "valid_from", "valid_to", "allocation_mode", "created_at", "updated_at",
        ))
        for row in assignments
    ))
    meters = {row.metering_point_id: row.metering_point for row in assignments}
    out.table("metering_points", (
        _fields(out, "metering_points", row, (
            "id", "meter_id", "secondary_meter_id", "meter_type", "is_active", "has_behind_meter_generation",
        ))
        for row in meters.values()
    ))
    out.readings(_READINGS, _reading_rows(assignments, participant))


def _email_logs(invoices, addresses):
    logs = EmailLog.objects.filter(invoice__in=invoices).order_by("created_at", "id").values(
        "id", "invoice_id", "recipient", "status", "sent_at", "created_at",
    )
    for log in logs.iterator():
        recipient = log["recipient"].strip().casefold()
        if recipient and recipient in addresses[log["invoice_id"]]:
            yield log


def _billing(out, participant, email):
    invoices = Invoice.objects.filter(participant=participant, zev_id=participant.zev_id)
    _check_recipient_size(invoices)
    tokens = InvoiceAccessToken.objects.filter(invoice_id=OuterRef("pk"))
    invoice_rows = []
    addresses = {}
    protected = {}
    current_email = (email or "").strip().casefold()
    rows = invoices.annotate(has_link=Exists(tokens)).defer("issuer", "notes").order_by("period_start", "id")
    for invoice in rows.iterator(chunk_size=50):
        reason = _billing_pdf_reason(invoice, participant)
        recipient = _recipient(out, invoice, reason)
        if reason:
            protected[invoice.pk] = "possible_access_link" if invoice.has_link else reason
        addresses[invoice.pk] = {current_email, (recipient.get("email") or "").strip().casefold()}
        invoice_rows.append({
            **_fields(out, "invoices", invoice, _INVOICE),
            "recipient": recipient,
            "pdf": out.pdf("invoices", invoice.pk, file=invoice.pdf_file,
                           withhold=reason if invoice.pdf_file else None),
        })
    out.table("invoices", invoice_rows)
    items = InvoiceItem.objects.filter(invoice__in=invoices).order_by("invoice_id", "sort_order", "id")
    out.table("invoice_items", (
        _fields(out, "invoice_items", item, (
            "id", "invoice_id", "item_type", "tariff_category", "description", "quantity_kwh",
            "unit", "unit_price_chf", "total_chf", "sort_order",
        ))
        for item in items.iterator()
    ))
    out.table("email_logs", _email_logs(invoices, addresses))
    out.table("payments", Payment.objects.filter(invoice__in=invoices).values(
        "id", "invoice_id", "amount_chf", "paid_on", "source", "created_at",
    ).iterator())
    out.table("bank_payments", _bank_payments(out, participant, invoices))
    protected_credits = _credits(out, participant, invoices)
    return set(addresses), protected, protected_credits


def _name_words(name: str) -> Counter[str]:
    """A name as a bank may write it: any order, any capitals."""
    return Counter(re.findall(r"\w+", name.casefold()))


def _bank_payments(out, participant, invoices):
    """What bank files said about payments for the participant's invoices, reversed ones included.

    Somebody else can have paid. Their name and text are not the participant's to receive, so
    these are left out unless the payer has exactly the participant's name: "Anna Muster und
    Beat Muster" or "Anna Muster AG" is not Anna Muster alone.
    """
    party = participant.party
    names = [_name_words(party.display_name)]
    if party.kind == PartyKind.PERSON and party.title:
        names.append(_name_words(f"{party.first_name} {party.last_name}"))
    references = set(invoices.exclude(payment_reference="").values_list("payment_reference", flat=True))
    other_refs = BankPaymentReference.objects.filter(
        zev_id=participant.zev_id, dedupe_key=OuterRef("dedupe_key"),
    ).exclude(reference__in=references)
    rows = BankTransaction.objects.annotate(other_refs=Exists(other_refs)).filter(zev_id=participant.zev_id).filter(
        Q(payments__invoice__in=invoices) | Q(reference__in=references),
    ).distinct().order_by("booked_on", "id")
    for row in rows.iterator():
        fields = _fields(out, "bank_payments", row, (
            "id", "booked_on", "value_date", "amount", "currency", "is_reversal", "reference", "status", "created_at",
        ))
        if row.reference and row.reference not in references:
            out.redact("bank_payments", row.pk, "reference", "possible_third_party")
            fields["reference"] = None
        payer = _name_words(row.debtor_name)
        if (payer and payer in names and not row.other_refs and fields["reference"] is not None
                and references_in_text(row.remittance) <= references):
            yield {**fields, **_fields(out, "bank_payments", row, ("debtor_name", "remittance"))}
            continue
        for name in ("debtor_name", "remittance"):
            if getattr(row, name):
                out.redact("bank_payments", row.pk, name, "possible_third_party")
        yield {**fields, "debtor_name": None, "remittance": None}


def _credits(out, participant, invoices):
    credits = Credit.objects.filter(participant=participant, zev_id=participant.zev_id).filter(
        Q(source_invoice__isnull=True) | Q(source_invoice__in=invoices)
    )
    _check_recipient_size(credits)
    protected = {}
    credit_rows = []
    for credit in credits.defer("issuer", "reason", "refund_note").iterator(chunk_size=50):
        reason = _billing_pdf_reason(credit, participant)
        protected[credit.credit_number] = reason
        credit_rows.append({
            **_fields(out, "credits", credit, _CREDIT),
            "pdf": out.pdf("credits", credit.pk, file=credit.pdf_file,
                           withhold=reason if credit.pdf_file else None),
        })
    out.table("credits", credit_rows)
    out.table("credit_applications", CreditApplication.objects.filter(
        invoice__in=invoices, credit__in=credits,
    ).values("id", "credit_id", "invoice_id", "amount_chf", "released_at", "created_at").iterator())
    return protected


def _contracts(out, participant):
    contracts = ContractIssue.objects.filter(participant=participant, zev_id=participant.zev_id)
    # Do not fetch an oversized binary column into the worker.
    contracts = contracts.defer("pdf").alias(size=Length("pdf")).annotate(
        body=Case(When(size__lte=MAX_PDF_BYTES, then=F("pdf")), output_field=BinaryField()),
    )
    rows = []
    files = {}
    for issue in contracts.order_by("version").iterator(chunk_size=1):
        files[issue.pk] = out.pdf(
            "contracts", issue.pk, body=bytes(issue.body) if issue.body is not None else None,
            withhold="too_large" if issue.body is None else None,
        )
        rows.append({
            **_fields(out, "contracts", issue, ("id", "version", "document_number", "language", "rendered_on", "issued_at")),
            "pdf": files[issue.pk],
        })
    out.table("contracts", rows)
    return files


def _documents(out, participant, own_invoice_ids, protected, protected_credits, contracts):
    foreign_credits = Credit.objects.filter(zev_id=participant.zev_id).exclude(
        Q(source_invoice__isnull=True) | Q(source_invoice_id__in=own_invoice_ids), participant=participant,
    )
    documents = list(DeliveredDocument.objects.filter(participant=participant, zev_id=participant.zev_id).exclude(
        kind=DocumentKind.CREDIT_NOTE, document_number__in=foreign_credits.values("credit_number"),
    )[:MAX_DOCUMENTS + 1])
    if len(documents) > MAX_DOCUMENTS:
        raise size_limit()
    # Transfers restore arbitrary PDF bytes but never create a local delivery
    # event. Require a local receipt for this exact copy and membership.
    events = AuditEvent.objects.filter(
        zev_id=participant.zev_id, target_type="inbox.DeliveredDocument",
        target_id__in=[str(doc.pk) for doc in documents], action_type="inbox.document.delivered",
        status=AuditEventStatus.SUCCESS, metadata_json__participant_id=str(participant.pk),
    ).values_list("target_id", "metadata_json__sha256", "metadata_json__local_billing_pdf")
    receipts = {target: (digest, local) for target, digest, local in events}
    rows = []
    for document in documents:
        if document.invoice_id and document.invoice_id not in own_invoice_ids:
            continue
        if document.contract_issue_id and document.contract_issue_id not in contracts:
            continue
        if document.withdrawn_at:
            path = out.pdf("documents", document.pk, withhold="withdrawn")
        elif document.contract_issue_id:
            path = contracts[document.contract_issue_id]
        else:
            reason = protected.get(document.invoice_id)
            if document.kind == DocumentKind.INVOICE and not document.invoice_id:
                reason = "possible_access_link"
            elif document.kind == DocumentKind.CREDIT_NOTE:
                reason = protected_credits.get(document.document_number, "unverified_origin")
            digest, local = receipts.get(str(document.pk), (None, False))
            billing = document.kind in (DocumentKind.INVOICE, DocumentKind.CREDIT_NOTE)
            if not reason and (
                document.kind == DocumentKind.OPERATOR or not digest or digest != document.sha256
                or (billing and local is not True)
            ):
                reason = "unverified_origin"
            path = out.pdf("documents", document.pk, file=document.file, digest=document.sha256, withhold=reason)
        rows.append({
            **_fields(out, "documents", document, (
                "id", "kind", "document_number", "period_start", "period_end", "invoice_id",
                "contract_issue_id", "delivered_at", "superseded_at", "withdrawn_at",
            )),
            "pdf": path,
        })
    out.table("documents", rows)


def _write(out, job):
    # Anonymisation may have committed between the worker check and this snapshot.
    participants = exportable_participants(job.zev_id).filter(pk=job.participant_id)
    if participants.alias(size=Length("notes")).filter(size__gt=65_536).exists():
        raise size_limit()
    participant = participants.defer("party__notes").first()
    if participant is None:
        raise ExportNotPossibleError("Participant not found in this ZEV.", code="participant_unavailable")
    contact = {
        **_fields(out, "participant", participant, (
            "id", "zev_id", *_CONTACT, "phone", "valid_from", "valid_to",
            "allocation_weight", "notes", "created_at", "updated_at",
        )),
        "account_linked": participant.user_id is not None,
    }
    out.json("participant", contact)
    _meter_history(out, participant)
    own_invoice_ids, protected, protected_credits = _billing(out, participant, contact["email"])
    contracts = _contracts(out, participant)
    _documents(out, participant, own_invoice_ids, protected, protected_credits, contracts)
    out.table("audit_events", AuditEvent.objects.filter(
        zev_id=participant.zev_id, target_type="zev.Participant", target_id=str(participant.pk),
    ).order_by("created_at", "id").values(
        "id", "created_at", "action_category", "action_type", "status", "target_type", "target_id",
    ).iterator())
    out.json("manifest", {
        "format_version": 1, "exported_at": timezone.now(), "participant_id": participant.pk,
        "zev_id": participant.zev_id, "counts": out.counts, "omissions": out.omissions,
        "redactions": out.redactions,
        "readings": "Personal assignments only, within membership dates inclusive in Europe/Zurich. Timestamps are UTC.",
    })


def build_participant_archive(job):
    """Spool the completed ZIP, retaining one DB snapshot across all sections."""
    payload = SpooledTemporaryFile(max_size=4 * 1024 * 1024)
    try:
        # Require an outermost transaction in production. Django TestCase
        # provides its own wrapper, where isolation can no longer be set.
        starts_transaction = not connection.in_atomic_block
        with transaction.atomic(durable=True):
            if connection.vendor == "postgresql" and starts_transaction:
                with connection.cursor() as cursor:
                    cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
            with zipfile.ZipFile(payload, "w", zipfile.ZIP_DEFLATED) as archive:
                out = ParticipantArchive(archive, job.zev_id)
                _write(out, job)
        payload.seek(0)
        return ExportResult(
            payload, generated_count=1, omitted_ids=[], omitted_files=len(out.omissions),
            redacted_count=len(out.redactions),
        )
    except BaseException:
        payload.close()
        raise
