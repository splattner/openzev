"""Invoice provenance and source-row locks shared by billing and maintenance."""

from allocation.validity import period_window
from .models import DynamicTariffSource


def _ordered_sources(source_ids):
    return DynamicTariffSource.objects.filter(pk__in=source_ids).order_by("pk")


def lock_sources(source_ids):
    """Lock for maintenance or archive import inside the caller's transaction."""
    return list(_ordered_sources(source_ids).select_for_update())


def fetch_sources(source_ids, *, lock: bool = True):
    """Load sources for an invoice, skipping the lock for previews."""
    qs = _ordered_sources(source_ids)
    if lock:
        # Allow tariff foreign-key checks while excluding price maintenance.
        qs = qs.select_for_update(no_key=True)
    return list(qs)


def record_invoice_evidence(invoice, tariffs):
    from invoices.models import InvoiceDynamicSourceEvidence

    rows = []
    for tariff in tariffs:
        if not tariff.dynamic_source_id:
            continue
        start = max(invoice.period_start, tariff.valid_from)
        end = min(invoice.period_end, tariff.valid_to or invoice.period_end)
        if start <= end:
            evidence_from, evidence_to = period_window(start, end)
            for source_id in (tariff.dynamic_source_id, tariff.rmp_source_id):
                if source_id is not None:
                    rows.append(InvoiceDynamicSourceEvidence(
                        invoice=invoice, source_id=source_id,
                        tariff_id_snapshot=tariff.pk,
                        evidence_from=evidence_from, evidence_to=evidence_to,
                    ))
    InvoiceDynamicSourceEvidence.objects.bulk_create(rows)


def billed_ranges(source):
    from invoices.models import InvoiceStatus

    # Many participants retain the same window. Merge it once, so storage can
    # bisect disjoint ranges instead of scanning every invoice for every point.
    rows = (source.invoice_evidence.exclude(invoice__status=InvoiceStatus.CANCELLED)
            .order_by("evidence_from", "evidence_to")
            .values_list("evidence_from", "evidence_to").distinct())
    ranges = []
    for start, end in rows:
        if ranges and start <= ranges[-1][1]:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], end))
        else:
            ranges.append((start, end))
    return ranges
