"""Store one bank notification and resolve identities before any money is booked."""

import hashlib
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from zev import access
from zev.iban import normalize_iban
from zev.locks import lock_bank_accounts, lock_participant_links, lock_zev_key_share

from .camt054 import BankMovement, Camt054Error, parse_camt054
from .models import BankImport, BankPaymentReference, BankTransaction, Invoice, ItemisedBankEntry
from .payment_reference import reference_scheme

Reason = BankTransaction.Reason
Status = BankTransaction.Status


def store_bank_file(zev, file_name: str, content: bytes, user, accepted):
    notification = parse_camt054(content)
    with transaction.atomic():
        lock_zev_key_share(zev.pk)
        # Anonymisation takes the exclusive link lock before scrubbing payment data.
        lock_participant_links(zev.pk, shared=True)
        lock_bank_accounts({movement.account for movement in notification.movements})
        movements, foreign, copies = _movements_for(zev, notification.movements)
        if notification.movements and not movements and not foreign:
            raise Camt054Error(
                "camt_account_unknown", "The file is for a bank account this community does not use.",
                account=notification.movements[0].account,
            )

        other_zevs = _managed_zevs_of(foreign, user)
        skipped = notification.skipped + len(notification.movements) - len(movements) - sum(
            other["count"] for other in other_zevs
        )
        bank_import = BankImport.objects.create(
            zev=zev, file_name=file_name[:255], file_sha256=hashlib.sha256(content).hexdigest(),
            created_by=user,
            skipped_count=skipped,
        )
        kept = _reconcile_known(zev, movements, foreign, copies)
        possible_duplicates = _possible_duplicates(kept)
        BankTransaction.objects.bulk_create(
            [_transaction_row(zev, bank_import, m, m.dedupe_key in possible_duplicates) for m in kept],
            ignore_conflicts=True,
        )
        new = set(bank_import.transactions.values_list("dedupe_key", flat=True))
        bank_import.review_count = len(new)
        bank_import.duplicate_count = len(movements) - len(new)
        bank_import.save(update_fields=["review_count", "duplicate_count"])

        accepted(bank_import)

    known = {movement.dedupe_key for movement in movements} - new
    return bank_import, new, known, other_zevs


def _lock_copies(movements):
    """Lock the whole group before enriching, scrubbing or linking any of its rows."""
    keys = {m.dedupe_key for m in movements}
    keys.update(m.entry_key for m in movements if m.entry_key)
    keys.update(ItemisedBankEntry.objects.filter(detail_key__in=keys).values_list("entry_key", flat=True))
    rows = list(
        BankTransaction.objects.select_for_update().filter(dedupe_key__in=keys).order_by("pk").only(
            "zev_id", "dedupe_key", "status", "is_entry_total", "amount", "currency", "is_reversal", "reference",
        )
    )
    by_key = defaultdict(list)
    for row in rows:
        by_key[row.dedupe_key].append(row)

    # A single real detail can gain a transaction number. Move the original
    # row, including any human decision, without resetting its retention clock.
    numbered = defaultdict(set)
    for m in movements:
        if m.entry_key and m.single_detail and m.has_transaction_id:
            numbered[m.entry_key].add(m.dedupe_key)
    for entry, details in numbered.items():
        if len(details) != 1:
            continue
        key = next(iter(details))
        if by_key[key] and any(not row.is_entry_total for row in by_key[entry]):
            # Merging two existing identities could combine independent bookings.
            raise Camt054Error("camt_transaction_conflict", "Two existing payments share a bank number.")
        for row in by_key[entry]:
            if row.is_entry_total:
                continue
            row.dedupe_key, row.has_transaction_id = key, True
            row.save(update_fields=["dedupe_key", "has_transaction_id"])
            by_key[key].append(row)
            prior = BankPaymentReference.objects.filter(zev_id=row.zev_id, dedupe_key=entry)
            BankPaymentReference.objects.bulk_create([
                BankPaymentReference(zev_id=row.zev_id, dedupe_key=key, reference=ref)
                for ref in prior.values_list("reference", flat=True)
            ], ignore_conflicts=True)
    for m in movements:
        for row in by_key[m.dedupe_key]:
            if (row.amount != m.amount or row.currency != m.currency or row.is_reversal != m.is_reversal
                    or (row.reference and m.references and row.reference not in m.references)):
                raise Camt054Error("camt_transaction_conflict", "The bank reports conflicting payment details.")
    return rows


def _reconcile_known(zev, movements, foreign, known) -> list[BankMovement]:
    """Replace unused summaries and enrich known details without undoing decisions."""
    incoming = [*movements, *foreign]
    entries = {m.entry_key for m in incoming if m.entry_key}
    foreign_keys = {m.dedupe_key for m in foreign}
    keys = {m.dedupe_key for m in incoming}
    totals = entries | {row.dedupe_key for row in known}
    used = set(BankTransaction.used().filter(dedupe_key__in=totals | keys).values_list("dedupe_key", flat=True))
    details = {(m.entry_key, m.dedupe_key) for m in incoming if m.entry_key and m.entry_key != m.dedupe_key}
    if any(entry in used and detail in used for entry, detail in details):
        # Creating this link would leave a snapshot that cannot be restored.
        raise Camt054Error("camt_booking_conflict", "An entry and one of its payments have both been used.")
    ItemisedBankEntry.objects.bulk_create([
        ItemisedBankEntry(zev=zev, entry_key=entry, detail_key=detail) for entry, detail in sorted(details)
    ], ignore_conflicts=True)
    covered = set(ItemisedBankEntry.covered().filter(detail_key__in=keys).values_list("detail_key", flat=True))
    itemised = set(ItemisedBankEntry.objects.filter(entry_key__in=entries).values_list("entry_key", flat=True))
    # A single detail with no transaction number uses the entry key itself.
    # Replace a bare total, but never undo a decision on the detail itself.
    singles = {m.entry_key for m in movements if m.entry_key == m.dedupe_key and not m.is_entry_total}
    replaceable = itemised | foreign_keys
    superseded = [
        row.pk for row in known if row.zev_id == zev.pk and row.dedupe_key not in used
        and row.status in (Status.OPEN, Status.DISMISSED)
        and (row.dedupe_key in replaceable or (row.is_entry_total and row.dedupe_key in singles))
    ]
    BankTransaction.objects.filter(pk__in=superseded).delete()

    kept = [
        m for m in movements if m.dedupe_key not in covered and m.dedupe_key not in itemised
        and not (m.is_entry_total and m.entry_key in singles)
    ]
    fuller = {movement.dedupe_key: movement for movement in kept if movement.reference}
    days = settings.PRIVACY_BANK_PAYER_RETENTION_DAYS
    cutoff = timezone.now() - timedelta(days=days) if days > 0 else None
    for row in BankTransaction.objects.filter(zev=zev, dedupe_key__in=fuller, reference=""):
        movement = fuller[row.dedupe_key]
        row.reference = movement.reference
        if row.status == Status.OPEN and row.reason in (Reason.NO_REFERENCE, Reason.BATCH_WITHOUT_DETAILS):
            if cutoff is None or row.created_at >= cutoff:
                row.debtor_name = row.debtor_name or movement.debtor_name
                row.remittance = row.remittance or movement.remittance
            row.reason = ""
        row.save(update_fields=["reference", "debtor_name", "remittance", "reason"])
    return kept


def _owner(movement, accounts, owners, zev_id):
    """An exact account wins. A relocated local reference requires manual review."""
    account = movement.slip_iban or movement.account
    if movement.account != account and reference_scheme(account, scor_enabled=False) != "QRR":
        if not {account, movement.account} <= accounts:
            return None
        account = movement.account
    if account not in accounts and not any(account in owners[ref] for ref in movement.references):
        return None
    local = set()
    for ref in movement.references:
        invoices = owners[ref]
        if invoices.get(account) == zev_id:
            local.add(ref)
        elif account in invoices or (invoices and set(invoices.values()) != {zev_id}):
            return False, set()
    return account in accounts, local


def _movements_for(zev, movements):
    """Separate local movements from references belonging to other communities."""
    references = {ref for movement in movements for ref in movement.references}
    owners = defaultdict(dict)
    anonymised = set()
    for ref, iban, owner, erased_at in Invoice.objects.filter(payment_reference__in=references).values_list(
        "payment_reference", "payment_iban", "zev_id", "participant__anonymized_at",
    ):
        owners[ref][normalize_iban(iban)] = owner
        if owner == zev.pk and erased_at:
            anonymised.add(ref)

    accounts = {normalize_iban(zev.bank_iban or "")}
    invoice_accounts = Invoice.objects.filter(zev=zev).order_by().values_list("payment_iban", flat=True).distinct()
    accounts.update(normalize_iban(iban) for iban in invoice_accounts)
    accounts.discard("")
    scope = [(m, result) for m in movements if (result := _owner(m, accounts, owners, zev.pk)) is not None]
    movements = [m for m, _ in scope]
    copies = _lock_copies(movements)
    keys = {m.dedupe_key for m in movements}
    known = BankPaymentReference.objects.filter(dedupe_key__in=keys)
    # A previously unidentified credit can also be linked by a manual assignment.
    erased = set(BankTransaction.objects.filter(
        zev=zev, dedupe_key__in=keys,
        payments__invoice__participant__anonymized_at__isnull=False,
    ).values_list("dedupe_key", flat=True))
    erased.update(m.dedupe_key for m in movements if m.references & anonymised)
    archived = Invoice.objects.filter(zev=zev, participant__anonymized_at__isnull=False).exclude(payment_reference="")
    erased.update(known.filter(zev=zev, reference__in=archived.values("payment_reference")).values_list(
        "dedupe_key", flat=True,
    ))
    # A later, shorter advice cannot undo an ownership decision. Remember only
    # the payment key here when a reference belongs to another community.
    excluded = set(known.filter(zev=zev, reference="").values_list("dedupe_key", flat=True))
    claimed = set(known.exclude(zev=zev).exclude(reference="").values_list("dedupe_key", flat=True))
    decisions = set()
    kept, foreign = [], []
    for movement, (here, local) in scope:
        key = movement.dedupe_key
        if not here or (not local and (key in excluded or key in claimed)):
            decisions.add((zev.pk, key, ""))
            erased.add(key)
            foreign.append(movement)
            continue
        decisions.update((zev.pk, key, ref) for ref in local)
        if key in erased:
            movement = replace(movement, debtor_name="", remittance="")
        kept.append(movement)

    # A short advice in another community may already expose the payer.
    # Keep its accounting links but make the copy unavailable immediately.
    owned = {key for _, key, ref in decisions if ref}
    peers = [row for row in copies if row.zev_id != zev.pk and row.dedupe_key in owned]
    decisions.update((row.zev_id, row.dedupe_key, "") for row in peers)
    if peers:
        BankTransaction.objects.filter(pk__in=[row.pk for row in peers]).update(debtor_name="", remittance="")
    if erased:
        BankTransaction.objects.filter(zev=zev, dedupe_key__in=erased).update(debtor_name="", remittance="")
    BankPaymentReference.objects.bulk_create([
        BankPaymentReference(zev_id=owner, dedupe_key=key, reference=ref) for owner, key, ref in sorted(decisions)
    ], ignore_conflicts=True)
    return kept, foreign, copies


def _managed_zevs_of(foreign: list[BankMovement], user) -> list[dict]:
    """How many payments are for the user's other ZEVs. The rest is counted without a name."""
    invoices = Invoice.objects.filter(payment_reference__in={m.reference for m in foreign if m.reference})
    if not user.is_admin:
        invoices = invoices.filter(zev_id__in=access.managed_zev_ids(user))
    zevs = {
        (reference, normalize_iban(iban)): (zev_id, name)
        for reference, iban, zev_id, name in invoices.values_list("payment_reference", "payment_iban", "zev_id", "zev__name")
    }
    counts = Counter(
        zevs[key] for m in foreign if (key := (m.reference, m.slip_iban or m.account)) in zevs
    )
    return [
        {"id": str(zev_id), "name": name, "count": count}
        for (zev_id, name), count in sorted(counts.items(), key=lambda item: item[0][1])
    ]


def _possible_duplicates(movements: list[BankMovement]) -> set[str]:
    """A changed copy without a reliable transaction number needs a human decision."""
    previous = BankTransaction.objects.filter(
        account__in={m.account for m in movements}, booked_on__in={m.booked_on for m in movements},
        is_entry_total=False,
    ).order_by().values_list("account", "booked_on", "currency", "amount", "is_reversal", "reference", "has_transaction_id")
    seen = set(previous)
    uncertain = set()
    for m in movements:
        identity = (m.account, m.booked_on, m.currency, m.amount, m.is_reversal)
        for reference in {"", m.reference}:
            if ((*identity, reference, False) in seen
                    or (not m.has_transaction_id and (m.is_copy or (*identity, reference, True) in seen))):
                uncertain.add(m.dedupe_key)
    return uncertain


def _transaction_row(zev, bank_import, movement: BankMovement, possible_duplicate: bool) -> BankTransaction:
    reason = ""
    if movement.currency != "CHF":
        reason = Reason.FOREIGN_CURRENCY
    elif movement.is_entry_total:
        reason = Reason.BATCH_WITHOUT_DETAILS
    elif possible_duplicate:
        reason = Reason.POSSIBLE_DUPLICATE
    elif not movement.reference and not movement.is_reversal:
        reason = Reason.NO_REFERENCE
    return BankTransaction(
        zev=zev, bank_import=bank_import, dedupe_key=movement.dedupe_key,
        account=movement.account, is_entry_total=movement.is_entry_total, has_transaction_id=movement.has_transaction_id,
        amount=movement.amount, currency=movement.currency, is_reversal=movement.is_reversal,
        booked_on=movement.booked_on, value_date=movement.value_date, reference=movement.reference,
        debtor_name=movement.debtor_name, remittance=movement.remittance, reason=reason,
    )
