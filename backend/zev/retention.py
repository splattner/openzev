"""Rules for removing a mistaken entry or anonymising one ended membership."""

from collections import defaultdict
from datetime import date

from django.db.models import Case, CharField, Exists, F, FilteredRelation, OuterRef, Prefetch, Q, UUIDField, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from allocation.validity import active_during, active_on
from exports.tasks import revoke_participant_exports
from inbox.models import DeliveredDocument
from invoices.charges import lines_for_charge
from invoices.models import (
    BankPaymentReference, BankTransaction, Charge, ChargeAllocation, ContractIssue, Credit, CreditStatus, Invoice,
    InvoiceAccessToken, InvoiceStatus,
)
from invoices.overlap import spans_cover
from metering.models import SupplementarySource
from tariffs.models import BillingMode, Tariff

from . import onboarding
from .models import (
    MANAGING_ROLES, PARTY_FACADE_FIELDS, AllocationMode, MeteringPointAssignment, Participant, Party, PartyKind, ZevPartyRole,
)


REFUSALS = {
    "accounting_history": "Invoices, payments and credits must be retained. End the membership instead.",
    "participant_history": "This participant has assignments, charges, energy sources or documents. End the membership instead.",
    "already_anonymized": "This membership is already archived.",
    "not_ended": "Available from the day after the membership ends.",
    "open_assignments": "Close all meter assignments within the membership dates first.",
    "open_invoices": "Finish outstanding billing first.",
    "open_credits": "Apply or refund outstanding credit balances first.",
    "unbilled_periods": "Paid invoices must cover all meter assignments and recurring fees.",
    "unverified_charges": "Cannot verify a paid line for this charge. Keep the membership for review.",
    "unbilled_charges": "Settle the participant's one-off charges or correct their allocation first.",
    "managing_role": "Transfer the issuer or representative role first.",
    "confirmation_mismatch": "Enter the participant's full name.",
}

RETENTION_NOTICE = (
    "Billing records, meter assignments and readings remain. PDFs, contracts, invoices, credits, "
    "inbox files, operator titles and logs may still identify the participant. Separate accounts and contacts remain."
)


def with_retention(queryset):
    """Annotate the database checks. Resolve rounded shares on the requested rows only."""
    participant = OuterRef("pk")
    today = timezone.localdate()
    invoices = Invoice.objects.filter(participant_id=participant)
    credits = Credit.objects.filter(participant_id=participant)
    assignments = MeteringPointAssignment.objects.filter(participant_id=participant)
    # All-participant charges have no explicit participant links. Removing a
    # bearer would quietly redistribute their share to the others.
    during_membership = Charge.objects.filter(
        zev_id=OuterRef("zev_id"), charge_date__gte=OuterRef("valid_from"),
        charge_date__lte=Coalesce(OuterRef("valid_to"), date.max),
    )
    everyone = Q(allocation=ChargeAllocation.ALL_PARTICIPANTS)
    managing_role = ZevPartyRole.objects.filter(
        party_id=OuterRef("party_id"), role__in=MANAGING_ROLES,
    ).exclude(valid_to__lt=today)
    other_link = Participant.objects.filter(
        party_id=OuterRef("party_id"), user_id=OuterRef("user_id"),
    ).exclude(pk=participant)
    return queryset.annotate(
        has_issued_contract=Exists(ContractIssue.objects.filter(participant_id=participant)),
        deletion_blocker=Case(
            When(anonymized_at__isnull=False, then=Value("already_anonymized")),
            When(Exists(invoices) | Exists(credits), then=Value("accounting_history")),
            When(
                Exists(assignments) | Exists(Charge.participants.through.objects.filter(participant_id=participant))
                | Exists(during_membership.filter(everyone))
                | Exists(SupplementarySource.objects.filter(participant_id=participant))
                | Q(has_issued_contract=True)
                | Exists(DeliveredDocument.objects.filter(participant_id=participant)),
                then=Value("participant_history"),
            ),
            output_field=CharField(),
        ),
        has_charges=Exists(during_membership.filter(everyone | Q(participants=participant))),
        base_anonymization_blocker=Case(
            When(anonymized_at__isnull=False, then=Value("already_anonymized")),
            When(Q(valid_to__isnull=True) | Q(valid_to__gte=today) | Q(valid_to__lt=F("valid_from")),
                 then=Value("not_ended")),
            When(Exists(assignments.filter(
                Q(valid_to__isnull=True) | Q(valid_to__gt=OuterRef("valid_to")) | Q(valid_from__lt=OuterRef("valid_from"))
            )), then=Value("open_assignments")),
            When(Exists(invoices.exclude(status__in=[InvoiceStatus.PAID, InvoiceStatus.CANCELLED])),
                 then=Value("open_invoices")),
            When(Exists(credits.with_status(CreditStatus.OPEN)), then=Value("open_credits")),
            When(
                Q(user__isnull=False) & ~Q(party__user=F("user")) & Exists(managing_role) & ~Exists(other_link),
                then=Value("managing_role"),
            ),
            output_field=CharField(),
        ),
    )


def _check_periods(candidates, paid, zevs, start, end):
    """Cover actual billing windows, even when the billing interval changed."""
    personal = defaultdict(list)
    shared = defaultdict(list)
    assignments = MeteringPointAssignment.objects.filter(
        Q(participant_id__in=candidates) | Q(allocation_mode=AllocationMode.COMMUNITY, participant__zev_id__in=zevs)
    )
    for pid, zev, mode, first, last in active_during(assignments, start, end).order_by().values_list(
        "participant_id", "participant__zev_id", "allocation_mode", "valid_from", "valid_to",
    ):
        windows = shared[zev] if mode == AllocationMode.COMMUNITY else personal[pid]
        windows.append((first, last))

    # Per-meter fees already fall within the assignment windows above.
    fees = Tariff.objects.filter(
        zev_id__in=zevs, fixed_price_chf__gt=0,
        billing_mode__in=(BillingMode.MONTHLY_FEE, BillingMode.YEARLY_FEE,
                          BillingMode.SHARED_MONTHLY_FEE, BillingMode.SHARED_YEARLY_FEE),
    )
    for zev, first, last in active_during(fees, start, end).order_by().values_list("zev_id", "valid_from", "valid_to"):
        shared[zev].append((first, last))

    for pid, member in candidates.items():
        for first, last in personal[pid] + shared[member.zev_id]:
            first = max(first, member.valid_from)
            last = min(last or member.valid_to, member.valid_to)
            if first <= last and not spans_cover(paid[pid], first, last):
                member.anonymization_blocker = "unbilled_periods"
                break


def _check_charges(candidates, paid, paid_lines):
    """Use today's split to require a line, never to reprice a paid revision."""
    zevs = {p.zev_id for p in candidates.values()}
    members = Participant.objects.select_related(None).order_by()
    # Departures on a page can be years apart. Skip charges in the gaps.
    active = active_on(members.filter(pk__in=candidates, zev_id=OuterRef("zev_id")), OuterRef("charge_date"))
    charges = list(Charge.objects.filter(
        Exists(active), zev_id__in=zevs,
        charge_date__gte=min(p.valid_from for p in candidates.values()),
        charge_date__lte=max(p.valid_to for p in candidates.values()),
    ).order_by().prefetch_related(Prefetch("participants", queryset=members.only("id"))))
    if not charges:
        return
    start = min(c.charge_date for c in charges)
    end = max(c.charge_date for c in charges)
    by_zev = defaultdict(list)
    for member in active_during(members.filter(zev_id__in=zevs), start, end).only(
        "id", "zev_id", "valid_from", "valid_to", "allocation_weight",
    ):
        by_zev[member.zev_id].append(member)
    for charge in charges:
        day = charge.charge_date
        missing = candidates.keys() - {
            pid for pid, first, last in paid_lines[charge.billing_revision] if first <= day <= last
        }
        if not missing:
            continue
        for pid, _line in lines_for_charge(charge, by_zev[charge.zev_id]):
            if pid not in missing:
                continue
            if not spans_cover(paid[pid], day, day):
                candidates[pid].anonymization_blocker = "unbilled_charges"
            elif candidates[pid].anonymization_blocker != "unbilled_charges":
                candidates[pid].anonymization_blocker = "unverified_charges"


def resolve_anonymization_blockers(participants):
    """Apply the same billing checks to a page, a detail response or a locked write."""
    candidates = {}
    for member in participants:
        member.anonymization_blocker = member.base_anonymization_blocker
        # A billing refusal takes precedence over a role handover.
        if member.anonymization_blocker in (None, "managing_role"):
            candidates[member.pk] = member
    if not candidates:
        return

    start = min(p.valid_from for p in candidates.values())
    end = max(p.valid_to for p in candidates.values())
    zevs = {p.zev_id for p in candidates.values()}
    paid = defaultdict(set)
    paid_lines = defaultdict(list)
    invoices = Invoice.objects.filter(
        participant_id__in=candidates, status=InvoiceStatus.PAID, period_start__lte=end, period_end__gte=start,
    ).order_by()
    revision = Value(None, output_field=UUIDField())
    if any(p.has_charges for p in candidates.values()):
        # A left join keeps periods without a charge line. Legacy descriptions
        # and amounts cannot establish charge identity.
        invoices = invoices.alias(line=FilteredRelation(
            "items", condition=Q(items__charge_revision__isnull=False, items__total_chf__gt=0),
        ))
        revision = F("line__charge_revision")
    for pid, first, last, rev in invoices.values_list("participant_id", "period_start", "period_end", revision):
        paid[pid].add((first, last))
        if rev is not None:
            paid_lines[rev].append((pid, first, last))
    _check_periods(candidates, paid, zevs, start, end)
    charged = {pk: p for pk, p in candidates.items() if p.has_charges and p.anonymization_blocker != "unbilled_periods"}
    if charged:
        _check_charges(charged, paid, paid_lines)


def anonymize_locked(participant):
    """Called only after the view locks, rechecks scope and confirms the current name."""
    now = timezone.now()
    party = participant.party
    shared = bool(party.team_id or party.user_id or party.roles.exists() or party.participations.exclude(pk=participant.pk).exists())
    if shared:
        party = Party(zev_id=participant.zev_id)
    else:
        for field in PARTY_FACADE_FIELDS:
            setattr(party, field, "")
        party.notes = ""
    party.kind = PartyKind.PERSON
    party.last_name = f"#{participant.pk.hex[:8]}"
    party.save()  # also replaces sort_name

    unlinked = participant.user_id is not None
    links = onboarding.revoke_active_for_participant(participant)
    invoice_links = InvoiceAccessToken.objects.filter(
        invoice__participant=participant, revoked_at__isnull=True,
    ).update(revoked_at=now)
    sources = list(participant.supplementary_sources.select_for_update())
    for source in sources:
        source.disconnect()
        source.label = source.external_id = source.last_error = ""
        if source.created_by_id == participant.user_id:
            source.created_by = None
        source.save()

    participant.user = None
    participant.party = party
    participant.notes = ""
    participant.anonymized_at = now
    participant.save(update_fields=["party", "user", "notes", "anonymized_at", "updated_at"])
    # The payer's own words, also on a payment the bank reversed, which no invoice holds any
    # more. The amounts and references stay with the accounting records.
    references = Invoice.objects.filter(participant=participant).exclude(payment_reference="").values("payment_reference")
    candidates = BankPaymentReference.objects.filter(zev_id=participant.zev_id, reference__in=references)
    BankTransaction.objects.filter(zev_id=participant.zev_id).filter(
        Q(payments__invoice__participant=participant) | Q(reference__in=references)
        | Q(dedupe_key__in=candidates.values("dedupe_key")),
    ).update(debtor_name="", remittance="")
    exports_revoked = revoke_participant_exports(participant, now)
    return {
        "id": str(participant.pk),
        "anonymized_at": now.isoformat(),
        "shared_party_preserved": shared,
        "account_unlinked": unlinked,
        "onboarding_links_revoked": links,
        "invoice_links_revoked": invoice_links,
        "participant_exports_revoked": exports_revoked,
        "sources_disconnected": len(sources),
        "retained": RETENTION_NOTICE,
    }
