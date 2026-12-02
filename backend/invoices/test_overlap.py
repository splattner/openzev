from datetime import date, datetime, timezone
from uuid import UUID

import pytest

from invoices.models import InvoiceStatus
from invoices.overlap import InvoiceOverlap, covering_invoice, first_replacement_blocker, spans_cover

Q1 = (date(2026, 1, 1), date(2026, 3, 31))


def overlap(n, status, start, end, approved=False):
    return InvoiceOverlap(
        UUID(int=n), UUID(int=99), start, end, status, f"T-{n}",
        datetime(2026, 1, 1, tzinfo=timezone.utc) if approved else None,
    )


@pytest.mark.parametrize("periods, covered", [
    ([(date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 2, 1), date(2026, 3, 31))], True),
    ([(date(2026, 2, 1), date(2026, 3, 31)), (date(2025, 12, 1), date(2026, 1, 31))], True),
    ([(date(2026, 1, 1), date(2026, 1, 31)), (date(2026, 2, 2), date(2026, 3, 31))], False),
    ([(date(2026, 1, 2), date(2026, 3, 31))], False),
    ([(date(2026, 1, 1), date(2026, 3, 30))], False),
    ([], False),
])
def test_spans_cover_needs_every_day(periods, covered):
    assert spans_cover(periods, *Q1) is covered


def test_covering_invoice_ignores_unsettled_and_returns_first_settled():
    paid = overlap(1, InvoiceStatus.PAID, date(2026, 1, 1), date(2026, 1, 31))
    approved = overlap(2, InvoiceStatus.APPROVED, date(2026, 2, 1), date(2026, 3, 31), approved=True)
    sent = overlap(3, InvoiceStatus.SENT, date(2026, 2, 1), date(2026, 3, 31))
    assert covering_invoice([paid, approved], *Q1) is None
    assert covering_invoice([paid, approved, sent], *Q1) == paid


def test_first_replacement_blocker_prefers_issued_then_supplied_order():
    partial = overlap(1, InvoiceStatus.DRAFT, date(2025, 12, 1), date(2026, 1, 31))
    inside = overlap(2, InvoiceStatus.DRAFT, date(2026, 2, 1), date(2026, 2, 28))
    approved = overlap(3, InvoiceStatus.APPROVED, date(2026, 3, 1), date(2026, 3, 31), approved=True)
    sent = overlap(4, InvoiceStatus.SENT, date(2026, 1, 1), date(2026, 1, 31))
    assert first_replacement_blocker([partial, inside, approved, sent], *Q1) == (approved, "issued")
    assert first_replacement_blocker([partial, inside], *Q1) == (partial, "partial_overlap")
    assert first_replacement_blocker([inside], *Q1) is None
