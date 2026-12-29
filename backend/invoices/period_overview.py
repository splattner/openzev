"""
Pure query logic for the invoice period overview.

Extracted from InvoiceViewSet.period_overview so the data-assembly
logic can be tested and reasoned about independently of the DRF
request/response layer.
"""

from datetime import date as date_type
from uuid import UUID

from django.db.models import Count, OuterRef, Prefetch, Subquery

from allocation.validity import active_during, is_active_during
from metering.coverage import reading_days
from zev.models import MeteringPointAssignment
from .models import Credit, EmailLog, Invoice, InvoiceReadingImpact, InvoiceStatus, period_invoice_order
from .overlap import InvoiceOverlap, covering_invoice, first_replacement_blocker, load_overlaps
from .readiness import meter_coverage
from .serializers import InvoiceSerializer
from .workflow import market_evidence

READING_IMPACT_PREVIEW_LIMIT = 20


def period_invoices_by_participant(invoices, *, include_history=False) -> dict[UUID, Invoice]:
    """Pick the same row for the overview and ZIP, even when it has no PDF yet."""
    current_by_participant: dict[UUID, Invoice] = {}
    for invoice in invoices.order_by(*period_invoice_order()):
        current = current_by_participant.setdefault(invoice.participant_id, invoice)
        if not include_history:
            continue
        # Older rows feed the overview's "replaces" without a query per row.
        current.__dict__.setdefault("_same_period_invoices", [])
        if current is not invoice:
            current._same_period_invoices.append(invoice)
    return current_by_participant


def compute_period_overview(*, zev, period_start: date_type, period_end: date_type, request) -> list[dict]:
    """Return one row per participant for *zev* over the billing period.

    Each row contains:
    - participant identity fields
    - the participant's invoice for the period (or None)
    - metering completeness flags and gap details

    Include every member of the generation batch. An exact-period invoice
    keeps its row even if participation dates have since changed.
    """
    # Match readiness by preferring the newest live invoice for each participant.
    invoice_rows = Invoice.objects.filter(
        zev=zev,
        period_start=period_start,
        period_end=period_end,
    ).select_related("participant__party", "zev")
    invoice_rows = invoice_rows.prefetch_related(
        Prefetch("credits", queryset=Credit.objects.select_related("zev")),
        "items", "email_logs", "payments", "credits__applications__invoice", "credit_applications__credit__source_invoice",
        Prefetch(
            "reading_impacts", to_attr="open_reading_impacts",
            queryset=InvoiceReadingImpact.objects.filter(
                resolved_at__isnull=True
            ).order_by("-created_at", "id")[:READING_IMPACT_PREVIEW_LIMIT],
        ),
    ).annotate(
        has_market_evidence=market_evidence(),
        open_data_impact_count=Subquery(
            InvoiceReadingImpact.objects.filter(invoice=OuterRef("pk"), resolved_at__isnull=True)
            .order_by().values("invoice").annotate(total=Count("id")).values("total")
        ),
        **EmailLog.latest_invoice_annotations(),
    )
    invoice_map = period_invoices_by_participant(invoice_rows, include_history=True)

    # Exact-period invoices are the row's own invoice; only other overlapping periods count here.
    overlap_by_pid: dict[UUID, list[InvoiceOverlap]] = {}
    for overlap in load_overlaps(
        Invoice.objects.filter(zev=zev)
        .exclude(period_start=period_start, period_end=period_end)
        .order_by("participant_id", "period_start", "period_end", "id"),
        period_start, period_end,
    ):
        overlap_by_pid.setdefault(overlap.participant_id, []).append(overlap)

    participants = list(
        zev.participants.for_billing_period(period_start, period_end)
        | zev.participants.filter(pk__in=invoice_map)
    )

    rows = []
    assignments_by_participant: dict = {p.id: [] for p in participants}
    for assignment in active_during(
        MeteringPointAssignment.objects.filter(
            participant_id__in=assignments_by_participant.keys()
        ),
        period_start,
        period_end,
    ).select_related("metering_point"):
        assignments_by_participant[assignment.participant_id].append(assignment)

    meter_id_by_mp = {
        a.metering_point_id: a.metering_point.meter_id
        for assignments in assignments_by_participant.values()
        for a in assignments
    }
    readings_by_metering_point = reading_days(meter_id_by_mp.keys(), period_start, period_end)
    # One serializer for every row's invoice: building its fields once, not per row.
    serialized = InvoiceSerializer(list(invoice_map.values()), many=True, context={"request": request}).data
    serialized_invoices = dict(zip(invoice_map, serialized))

    for participant in participants:
        assignments = assignments_by_participant[participant.id]
        invoice = invoice_map.get(participant.id)

        eligibility = None
        if participant.anonymized_at is None and is_active_during(participant, period_start, period_end) and (
            invoice is None or invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)
        ):
            overlaps = overlap_by_pid.get(participant.id, ())
            destination = covering_invoice(overlaps, period_start, period_end)
            if destination is not None:
                state = "covered"
            else:
                blocker = first_replacement_blocker(overlaps, period_start, period_end)
                state = "blocked" if blocker else "eligible"
                destination = blocker[0] if blocker else None
            eligibility = {
                "state": state,
                "invoice_id": str(destination.id) if destination else None,
                "invoice_number": destination.invoice_number if destination else None,
            }

        coverage = meter_coverage(
            ((a.metering_point_id, a.valid_from, a.valid_to) for a in assignments),
            readings_by_metering_point, period_start, period_end,
        )
        missing_meter_details = [
            {"meter_id": meter_id_by_mp[mp_id], "missing_days": gap.missing_days, "partial_days": gap.partial_days}
            for mp_id, gap in coverage.items() if gap
        ]
        missing_meter_ids = [detail["meter_id"] for detail in missing_meter_details]
        total_metering_points = len(coverage)
        metering_points_with_data = total_metering_points - len(missing_meter_ids)
        metering_data_complete = total_metering_points > 0 and metering_points_with_data == total_metering_points

        rows.append(
            {
                "participant_id": str(participant.id),
                "participant_name": participant.full_name,
                "participant_email": participant.email,
                # Who the row bills (#761): an organisation or a person, a
                # second name line for a joint household, and the
                # participation's dates for a move in or out mid-period.
                "participant_kind": participant.kind,
                "participant_name_addition": participant.name_addition.strip(),
                "participant_valid_from": participant.valid_from.isoformat(),
                "participant_valid_to": participant.valid_to.isoformat() if participant.valid_to else None,
                # One party can hold several participations (a flat and a
                # parking space); their meters' locations tell the rows apart.
                "party_id": str(participant.party_id),
                "metering_point_labels": sorted({
                    assignment.metering_point.location_description.strip()
                    or assignment.metering_point.meter_id
                    for assignment in assignments
                }),
                "invoice": serialized_invoices.get(participant.id),
                "generation_eligibility": eligibility,
                "metering_data_complete": metering_data_complete,
                "metering_points_total": total_metering_points,
                "metering_points_with_data": metering_points_with_data,
                "missing_meter_ids": missing_meter_ids,
                "missing_meter_details": missing_meter_details,
            }
        )

    return rows
