"""Invoice overlap facts shared by generation and its read-only projections."""

from collections.abc import Iterable, Iterator
from datetime import date, datetime, timedelta
from typing import NamedTuple
from uuid import UUID

from .models import InvoiceStatus


class InvoiceOverlap(NamedTuple):
    id: UUID
    participant_id: UUID
    period_start: date
    period_end: date
    status: str
    invoice_number: str
    approved_at: datetime | None


def load_overlaps(invoices, period_start: date, period_end: date) -> list[InvoiceOverlap]:
    """Load inclusive overlaps in the caller's queryset order, honoring its locks."""
    return [
        InvoiceOverlap(*row)
        for row in invoices.filter(
            period_start__lte=period_end, period_end__gte=period_start,
        ).values_list(*InvoiceOverlap._fields)
    ]


def spans_cover(periods: Iterable[tuple[date, date]], start: date, end: date) -> bool:
    """True when the day-union of ``periods`` fully covers [start, end]."""
    cursor = start
    for period_start, period_end in sorted(periods):
        if period_start > cursor:
            break
        if period_end >= cursor:
            cursor = period_end + timedelta(days=1)
        if cursor > end:
            return True
    return cursor > end


def covering_invoice(overlaps: Iterable[InvoiceOverlap], period_start: date, period_end: date) -> InvoiceOverlap | None:
    """Return the first sent/paid overlap, in the supplied order, if together they cover every day."""
    settled = [invoice for invoice in overlaps if invoice.status in (InvoiceStatus.SENT, InvoiceStatus.PAID)]
    if settled and spans_cover(((invoice.period_start, invoice.period_end) for invoice in settled), period_start, period_end):
        return settled[0]
    return None


def replacement_blocker(invoice: InvoiceOverlap, period_start: date, period_end: date) -> str | None:
    """Return the reason an overlapping invoice blocks regeneration, or None.

    ``"issued"``: approved, sent or paid. ``"partial_overlap"``: never approved
    (regeneration would delete it) but not fully inside the requested period.
    The invoice must already overlap the period."""
    if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
        return "issued"
    if invoice.approved_at is None and not (period_start <= invoice.period_start and period_end >= invoice.period_end):
        return "partial_overlap"
    return None


def replacement_blockers(
    overlaps: Iterable[InvoiceOverlap], period_start: date, period_end: date,
) -> Iterator[tuple[InvoiceOverlap, str]]:
    """Yield (invoice, reason) for every blocker in the supplied order."""
    for invoice in overlaps:
        reason = replacement_blocker(invoice, period_start, period_end)
        if reason is not None:
            yield invoice, reason


def first_replacement_blocker(
    overlaps: Iterable[InvoiceOverlap], period_start: date, period_end: date,
) -> tuple[InvoiceOverlap, str] | None:
    """Prefer an issued blocker, preserving the supplied order within each reason."""
    return min(
        replacement_blockers(overlaps, period_start, period_end),
        key=lambda blocker: blocker[1] != "issued",
        default=None,
    )
