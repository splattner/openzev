"""One-off charges (#924): who bears a charge, what each share is, what is locked.

Kept apart from ``engine`` so the charge API can answer "who pays what" with
exactly the code the invoice engine bills with; the engine imports this module,
never the other way round.
"""
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from tariffs.models import SplitKey
from zev.models import Participant

from .models import Charge, ChargeAllocation, ChargeVatTreatment, Invoice, InvoiceStatus

# After every tariff line: CATEGORY_SORT_ORDER + energy rank + mode rank tops out
# below 500.
CHARGE_SORT_ORDER = 950

CENT = Decimal("0.01")

_SHARED_MARKER = {
    "de": "Anteil Gemeinschaftskosten",
    "fr": "quote-part des frais communs",
    "it": "quota dei costi comuni",
    "en": "share of community costs",
}


@dataclass(frozen=True)
class ChargeLine:
    """One participant's share of one charge, ready to become an invoice line."""

    charge: Charge
    total_chf: Decimal
    shared: bool  # more than one participant bears the charge

    def description(self, lang: str) -> str:
        if self.shared:
            return f"{self.charge.description} ({_SHARED_MARKER.get(lang, _SHARED_MARKER['de'])})"
        return self.charge.description

    @property
    def pass_through(self) -> bool:
        return self.charge.vat_treatment == ChargeVatTreatment.PASS_THROUGH


def bearers_among(participants, day: date, allocation: str, selected_ids=()) -> list[Participant]:
    """The members among ``participants`` who bear a charge dated ``day``.

    Membership is read on the charge date alone, never on an invoice period, so
    a single invoice and a batch run see the same bearers and the same shares.
    """
    chosen = set(selected_ids)
    return sorted(
        (
            p for p in participants
            if p.valid_from <= day
            and (p.valid_to is None or p.valid_to >= day)
            and (allocation == ChargeAllocation.ALL_PARTICIPANTS or p.pk in chosen)
        ),
        key=lambda p: p.pk,
    )


def bearers_for(zev, day: date, allocation: str, selected=()) -> list[Participant]:
    return bearers_among(zev.participants.all(), day, allocation, [p.pk for p in selected])


def charge_bearers(charge: Charge) -> list[Participant]:
    return bearers_for(charge.zev, charge.charge_date, charge.allocation, charge.participants.all())


def split_charge(amount: Decimal, split_key: str, bearers: list[Participant]) -> dict[UUID, Decimal]:
    """Each bearer's share, rounded half-up to the centime on its own.

    Like the shared fees, a share does not make up for the others' rounding, so
    CHF 10.00 over three people recovers CHF 9.99. A share that rounds to zero
    (a zero-weight member, a tiny amount) gets no entry, and nobody is charged
    when there is nobody to divide by.
    """
    if not bearers:
        return {}
    if len(bearers) == 1 or split_key != SplitKey.WEIGHT:
        raw = {p.pk: amount / len(bearers) for p in bearers}
    else:
        weight_sum = sum((p.allocation_weight for p in bearers), Decimal("0"))
        if not weight_sum:
            return {}
        raw = {p.pk: amount * p.allocation_weight / weight_sum for p in bearers}
    shares = {pk: value.quantize(CENT, rounding=ROUND_HALF_UP) for pk, value in raw.items()}
    return {pk: share for pk, share in shares.items() if share}


def lines_for_charge(charge: Charge, participants):
    """Yield only the shares that result in invoice lines."""
    bearers = bearers_among(
        participants, charge.charge_date, charge.allocation, [p.pk for p in charge.participants.all()],
    )
    for participant_id, share in split_charge(charge.amount_chf, charge.split_key, bearers).items():
        yield participant_id, ChargeLine(charge=charge, total_chf=share, shared=len(bearers) > 1)


def charge_lines_by_participant(zev, period_start: date, period_end: date) -> dict[UUID, list[ChargeLine]]:
    """Every charge dated in the period, as the lines each participant is billed.

    Built once per generation run: the batch path reuses it for every invoice.
    """
    charges = list(
        Charge.objects.filter(zev=zev, charge_date__gte=period_start, charge_date__lte=period_end)
        .prefetch_related("participants")
        .order_by("charge_date", "created_at", "id")
    )
    if not charges:
        return {}
    participants = list(zev.participants.all())
    lines: dict[UUID, list[ChargeLine]] = {}
    for charge in charges:
        for participant_id, line in lines_for_charge(charge, participants):
            lines.setdefault(participant_id, []).append(line)
    return lines


def locked_invoice_for(zev, day: date):
    """An issued invoice of the ZEV that already covers ``day``.

    The rule is the ZEV's, not the bearers': once any invoice covering the day
    is approved, sent or paid, the period takes no new charge and the charges
    dated in it stay as they were, so the period is billed from one set of
    charges.
    """
    return (
        Invoice.objects.filter(zev=zev, period_start__lte=day, period_end__gte=day)
        .exclude(status__in=[InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED])
        .order_by("period_start", "period_end", "id")
        .first()
    )


def charge_lock(charge: Charge):
    return locked_invoice_for(charge.zev, charge.charge_date)


def locked_charge_ids(charges) -> set[UUID]:
    """Which of ``charges`` are locked, in one query for the whole list."""
    charges = list(charges)
    if not charges:
        return set()
    issued = list(
        Invoice.objects.filter(
            zev_id__in={charge.zev_id for charge in charges},
            period_start__lte=max(charge.charge_date for charge in charges),
            period_end__gte=min(charge.charge_date for charge in charges),
        )
        .exclude(status__in=[InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED])
        .values_list("zev_id", "period_start", "period_end")
    )
    return {
        charge.pk for charge in charges
        if any(zev_id == charge.zev_id and start <= charge.charge_date <= end for zev_id, start, end in issued)
    }
