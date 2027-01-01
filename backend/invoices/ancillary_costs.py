"""Billed electricity costs. Every sheet derives from the same signed documents."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from django.db import connection, transaction
from django.db.models import F, Prefetch, Q

from allocation.validity import DateWindow, civil_date, period_window
from tariffs.models import TariffCategory
from zev.models import AllocationMode, MeteringPointAssignment, MeteringPointType

from .models import Credit, CreditKind, Invoice, InvoiceItem, InvoiceStatus, billed_invoices, credit_status, issued


@dataclass(frozen=True)
class Occupancy:
    participant: UUID
    start: date | None = None
    end: date | None = None
    point: UUID | None = None
    meter: str = ""
    building: str = ""
    location: str = ""
    production: bool = False
    reason: str = ""
    candidates: str = ""


@dataclass
class Document:
    number: str
    identifier: UUID
    participant: UUID
    kind: str
    day: date | None
    name: str
    face: Decimal
    period: tuple[date, date] | None = None
    occupancy: Occupancy | None = None
    source: str = ""
    exclusion: str = ""
    warnings: tuple[str, ...] = ()
    amounts: Counter | None = None
    applied: Decimal | None = None
    paid: Decimal | None = None
    refunded: Decimal | None = None
    credit_status: str = ""
    remaining: Decimal | None = None

    @property
    def is_invoice(self):
        return self.kind in InvoiceStatus.values


class Occupancies:
    """A point is a proxy for a unit. Assignment dates and labels can be edited."""

    def __init__(self, zev, start, end):
        self.by_member = defaultdict(list)
        self.conflicts = defaultdict(list)
        rows = MeteringPointAssignment.objects.filter(
            metering_point__zev=zev, participant__zev=zev, metering_point__building__zev=zev,
        ).active_during(start, end).select_related(
            "metering_point__building", "participant",
        ).order_by("metering_point_id", "valid_from", "id")
        previous = None
        for row in rows:
            point = row.metering_point
            first = max(row.valid_from, start)
            last = min(row.valid_to or end, end)
            # Include community windows when detecting corrupt overlaps, even
            # though the holder of a shared point is not its sole payer.
            if previous and previous[0] == point.pk and previous[1] >= first:
                self.conflicts[point.pk].append(DateWindow(first, min(previous[1], last)))
                last_seen = max(previous[1], last)
            else:
                last_seen = last
            previous = point.pk, last_seen
            if row.allocation_mode != AllocationMode.PERSONAL:
                continue
            first = max(first, row.participant.valid_from)
            last = min(last, row.participant.valid_to or end)
            if first > last:
                continue
            windows = self.by_member[row.participant_id]
            if windows and windows[-1].point == point.pk and (first - windows[-1].end).days == 1:
                first = windows.pop().start
            windows.append(Occupancy(
                row.participant_id, first, last, point.pk, point.meter_id,
                point.building.name, point.location_description,
                point.meter_type == MeteringPointType.PRODUCTION,
            ))

    def resolve(self, invoice):
        member = invoice.participant
        start = max(invoice.period_start, member.valid_from)
        end = min(invoice.period_end, member.valid_to or invoice.period_end)
        window = DateWindow(start, end)
        candidates = [
            row for row in self.by_member[member.pk]
            if window.overlaps(DateWindow(row.start, row.end))
        ]
        # A production meter is no second unit: the member's one bill already nets its revenue.
        units = [row for row in candidates if not row.production] or candidates
        if not units:
            reason = "no_point"
        elif len({row.point for row in units}) > 1:
            reason = "multiple"
        elif any(window.overlaps(conflict) for row in candidates for conflict in self.conflicts[row.point]):
            reason = "conflict"
        elif len(units) > 1 or units[0].start > start or units[0].end < end:
            reason = "gap"
        else:
            return units[0]
        # Keep the evidence for manual matching, without assigning the invoice to any one point.
        points = {row.point: " · ".join(filter(None, (row.meter, row.building, row.location))) for row in candidates}
        return Occupancy(member.pk, reason=reason, candidates=" / ".join(sorted(points.values())))


def _invoice_amounts(invoice):
    amounts = Counter(
        local_kwh=invoice.total_local_kwh, grid_kwh=invoice.total_grid_kwh,
        vat=invoice.vat_chf, rounding=invoice.rounding_chf, total=invoice.total_chf,
    )
    if invoice.embedded_vat_chf is not None:
        amounts["embedded"] = invoice.embedded_vat_chf
    amounts["unclassified"] = invoice.subtotal_chf
    warnings = []
    for item in invoice.items.all():
        kind = item.item_type
        if kind == InvoiceItem.ItemType.LOCAL_ENERGY:
            if item.is_local_sale is None and "legacy" not in warnings:
                warnings.append("legacy")
            key = "sales" if item.sold else "local"
        elif kind in (InvoiceItem.ItemType.GRID_ENERGY, InvoiceItem.ItemType.DEMAND):
            key = "grid"
        elif kind == InvoiceItem.ItemType.FEED_IN:
            key = "feed_in"
        elif kind == InvoiceItem.ItemType.FEE and item.tariff_category == TariffCategory.OTHER and item.unit == "flat":
            key = "additional"
        elif kind in (InvoiceItem.ItemType.FEE, InvoiceItem.ItemType.CREDIT):
            key = "fixed"
        else:
            warnings.append("unknown_item")
            continue
        amounts[key] += item.total_chf
        amounts["unclassified"] -= item.total_chf
    if amounts["unclassified"]:
        warnings.append("missing_lines")
    if invoice.subtotal_chf + invoice.vat_chf + invoice.rounding_chf != invoice.total_chf:
        warnings.append("mismatch")
    return amounts, tuple(warnings)


def _adjustment_amounts(credit):
    amounts = Counter(
        correction=credit.vat_chf + credit.rounding_chf - credit.amount_chf,
        vat=-credit.vat_chf, rounding=-credit.rounding_chf, total=-credit.amount_chf,
    )
    if credit.embedded_vat_chf is not None:
        amounts["embedded"] = -credit.embedded_vat_chf
    return amounts


def _recipient_name(snapshot) -> str:
    # Imported JSON may lack a usable name. Never substitute today's participant.
    name = snapshot.get("name") if isinstance(snapshot, dict) else None
    return name if isinstance(name, str) else ""


def _documents(zev, start, end):
    occupancies = Occupancies(zev, start, end)
    credits = Credit.objects.filter(
        Q(source_invoice=None) | Q(source_invoice__zev=zev, participant_id=F("source_invoice__participant_id")),
        zev=zev, participant__zev=zev,
    ).with_balance().order_by("created_at", "id")
    invoices = Invoice.objects.filter(
        issued() | Q(status=InvoiceStatus.DRAFT), zev=zev, participant__zev=zev,
        period_start__lte=end, period_end__gte=start,
    ).annotate(
        billed=Q(pk__in=billed_invoices(zev, start, end)),
    ).select_related("participant").prefetch_related(
        "items", "payments", Prefetch("credits", queryset=credits),
    ).order_by("participant_id", "period_start", "period_end", "created_at", "id")

    latest = {}
    for invoice in invoices:
        member = invoice.participant_id
        period = invoice.period_start, invoice.period_end
        doc = Document(
            invoice.invoice_number, invoice.pk, member, invoice.status,
            invoice.invoice_date or civil_date(invoice.created_at),
            _recipient_name(invoice.recipient), invoice.total_chf, period,
            applied=invoice.credit_applied_chf,
            paid=sum((p.amount_chf for p in invoice.payments.all()), Decimal(0)),
        )
        if invoice.status == InvoiceStatus.CANCELLED:
            doc.exclusion = "cancelled"
        elif invoice.status == InvoiceStatus.DRAFT:
            doc.exclusion = "draft"
        elif not invoice.billed:
            doc.exclusion = "crossing"
        else:
            doc.occupancy = occupancies.resolve(invoice)
            doc.amounts, doc.warnings = _invoice_amounts(invoice)
            # Mark both sides, including when a longer bill contains several shorter ones.
            previous = latest.get(member)
            if previous and previous.period[1] >= invoice.period_start:
                if "overlap" not in previous.warnings:
                    previous.warnings += ("overlap",)
                doc.warnings += ("overlap",)
            if not previous or previous.period[1] < invoice.period_end:
                latest[member] = doc
        yield doc

        # A reversal cancels the entire bill, even when only part was paid.
        # All notes on that source then have zero effect, including earlier adjustments.
        for credit in invoice.credits.all():
            note = _credit_document(credit, invoice)
            note.occupancy = doc.occupancy
            if doc.exclusion or credit.kind != CreditKind.ADJUSTMENT:
                note.exclusion = doc.exclusion or "reversal"
            else:
                note.amounts = _adjustment_amounts(credit)
                note.warnings = ("unsplit",)
            yield note

    # Show corrections issued during this range even if their bill belongs to a
    # different period. The source period alone carries the financial effect.
    lower, upper = period_window(start, end)
    for credit in credits.filter(
        Q(source_invoice=None) | Q(source_invoice__period_end__lt=start) | Q(source_invoice__period_start__gt=end),
        created_at__gte=lower, created_at__lt=upper,
    ).select_related("source_invoice"):
        note = _credit_document(credit, credit.source_invoice)
        note.exclusion = "outside" if credit.source_invoice_id else "no_source"
        yield note


def _credit_document(credit, source):
    return Document(
        credit.credit_number, credit.pk, credit.participant_id, credit.kind, civil_date(credit.created_at),
        _recipient_name(credit.recipient), credit.amount_chf, refunded=credit.refunded_chf,
        source=source.invoice_number if source else "",
        period=(source.period_start, source.period_end) if source else None,
        remaining=credit.remaining_chf, credit_status=credit_status(credit.remaining_chf, credit.refunded_chf),
    )


def load_documents(zev, start, end):
    """Read related tables at one point in time, then render outside the transaction."""
    outermost = not connection.in_atomic_block
    with transaction.atomic():
        if outermost and connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        return list(_documents(zev, start, end))
