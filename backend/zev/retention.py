"""Rules for removing a mistaken entry or anonymising one ended membership."""

from datetime import date

from django.db.models import Case, CharField, Exists, F, OuterRef, Q, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from inbox.models import DeliveredDocument
from invoices.charges import CHARGE_SORT_ORDER
from invoices.models import Charge, ChargeAllocation, ContractIssue, Credit, Invoice, InvoiceAccessToken, InvoiceStatus
from metering.models import SupplementarySource

from . import onboarding
from .models import MANAGING_ROLES, PARTY_FACADE_FIELDS, MeteringPointAssignment, Participant, Party, PartyKind, ZevPartyRole


REFUSALS = {
    "accounting_history": "Invoices, payments and credits must be retained. End the membership instead.",
    "participant_history": "This participant has assignments, charges, energy sources or documents. End the membership instead.",
    "already_anonymized": "This participant has already been anonymised.",
    "not_ended": "Anonymisation requires an ended membership. The last day is inclusive.",
    "open_assignments": "Close all meter assignments within the membership dates first.",
    "open_invoices": "Resolve all draft, approved and sent invoices before anonymising this participant.",
    "unbilled_charges": "Settle the participant's one-off charges or correct their allocation first.",
    "managing_role": "This account manages the community through this membership. Arrange the role handover first.",
    "confirmation_mismatch": "Type the participant's current full name to confirm anonymisation.",
}

RETENTION_NOTICE = (
    "Accounting records, payments, meter assignments and readings are retained for billing history. "
    "Invoice and credit snapshots, PDFs, contracts, delivered documents and operator titles can still contain names. "
    "Existing audit and delivery records, accounts and contacts used elsewhere are unchanged."
)


def with_retention(queryset):
    """The list and the locked writes use the same predicates, without per-row queries."""
    participant = OuterRef("pk")
    today = timezone.localdate()
    invoices = Invoice.objects.filter(participant_id=participant)
    assignments = MeteringPointAssignment.objects.filter(participant_id=participant)
    # A cancelled invoice or a draft generated before the charge changed
    # cannot establish settlement. Charge lines are frozen at generation.
    settled = Invoice.objects.filter(
        participant_id=OuterRef(OuterRef("pk")), status=InvoiceStatus.PAID,
        period_start__lte=OuterRef("charge_date"), period_end__gte=OuterRef("charge_date"),
        created_at__gte=OuterRef("updated_at"), items__sort_order=CHARGE_SORT_ORDER,
    )
    # All-participant charges have no explicit participant links. Removing a
    # bearer would quietly redistribute their share to the others.
    during_membership = Charge.objects.filter(
        zev_id=OuterRef("zev_id"), charge_date__gte=OuterRef("valid_from"),
        charge_date__lte=Coalesce(OuterRef("valid_to"), date.max),
    )
    everyone = Q(allocation=ChargeAllocation.ALL_PARTICIPANTS)
    unbilled = during_membership.filter(everyone | Q(participants=participant)).filter(~Exists(settled))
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
            When(Exists(invoices) | Exists(Credit.objects.filter(participant_id=participant)),
                 then=Value("accounting_history")),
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
        anonymization_blocker=Case(
            When(anonymized_at__isnull=False, then=Value("already_anonymized")),
            When(Q(valid_to__isnull=True) | Q(valid_to__gte=today) | Q(valid_to__lt=F("valid_from")),
                 then=Value("not_ended")),
            When(Exists(assignments.filter(
                Q(valid_to__isnull=True) | Q(valid_to__gt=OuterRef("valid_to")) | Q(valid_from__lt=OuterRef("valid_from"))
            )), then=Value("open_assignments")),
            When(Exists(invoices.exclude(status__in=[InvoiceStatus.PAID, InvoiceStatus.CANCELLED])),
                 then=Value("open_invoices")),
            When(Exists(unbilled), then=Value("unbilled_charges")),
            When(
                Q(user__isnull=False) & ~Q(party__user=F("user")) & Exists(managing_role) & ~Exists(other_link),
                then=Value("managing_role"),
            ),
            output_field=CharField(),
        ),
    )


def anonymize_locked(participant):
    """Called only after the view locks, rechecks scope and confirms the current name."""
    now = timezone.now()
    party = participant.party
    shared = bool(party.user_id or party.roles.exists() or party.participations.exclude(pk=participant.pk).exists())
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
    return {
        "id": str(participant.pk),
        "anonymized_at": now.isoformat(),
        "shared_party_preserved": shared,
        "account_unlinked": unlinked,
        "onboarding_links_revoked": links,
        "invoice_links_revoked": invoice_links,
        "sources_disconnected": len(sources),
        "retained": RETENTION_NOTICE,
    }
