"""One calendar year's invoice selection for the report and both annual PDFs."""
from datetime import date

from django.db.models import prefetch_related_objects

from .dates import format_date_value
from .models import Invoice, sent_to_participant, uncancelled_issued_invoices


def annual_invoices(zev, year: int, participant=None, *, sent_only=False) -> tuple[list[Invoice], list[Invoice]]:
    """Read included and crossing bills together, then fetch only the items that count."""
    start, end = date(year, 1, 1), date(year, 12, 31)
    invoices = uncancelled_issued_invoices(zev, participant).filter(period_start__lte=end, period_end__gte=start)
    if sent_only:
        invoices = invoices.filter(sent_to_participant())
    included, crossing = [], []
    for invoice in invoices.order_by("period_start", "period_end", "id"):
        if start <= invoice.period_start and invoice.period_end <= end:
            included.append(invoice)
        else:
            crossing.append(invoice)
    prefetch_related_objects(included, "items")
    return included, crossing


def cross_year_warning(invoices: list[Invoice], message: str, date_pattern: str) -> str:
    """List each excluded period once, without disclosing invoice numbers or amounts."""
    if not invoices:
        return ""
    periods = ", ".join(
        f"{format_date_value(start, date_pattern)} – {format_date_value(end, date_pattern)}"
        for start, end in dict.fromkeys((inv.period_start, inv.period_end) for inv in invoices)
    )
    return message.format(periods=periods)
