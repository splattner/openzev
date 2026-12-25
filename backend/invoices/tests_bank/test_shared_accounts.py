from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from django.db import connection, transaction
from django.utils import timezone

from testing import camt
from testing.postgres import blocked_call
from zev.purge import purge_zev
from zev.retention import anonymize_locked

from ..bank_balances import BankSnapshot
from ..bank_reconciliation import BankTransactionError, assign_transaction, dismiss_transaction
from ..camt054 import Camt054Error
from ..models import BankImport, BankTransaction, Invoice, InvoiceStatus, ItemisedBankEntry
from ..test_helpers import issued_invoice, payable_participant, payable_zev
from ..workflow import InvoiceWorkflowError, delete_payment
from .helpers import (
    Reason,
    Status,
    TRANSACTIONS,
    _entry_of_the_day,
    _single_payment_without_a_transaction_number,
    bank_file,
    returned,
    transaction_of,
)

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("slip", ["", camt.IBAN])
def test_payment_after_an_account_change_stays_available_for_review(zev, invoice, slip):
    zev.bank_iban = "CH5604835012345678009"
    zev.save(update_fields=["bank_iban"])
    bank_file(zev, camt.payment("100", number="T", account=zev.bank_iban))
    detail = camt.detail(reference=invoice.payment_reference, number="T")
    bank_file(zev, camt.notification(camt.entry("100", detail, slip_iban=slip), account=zev.bank_iban))
    assert transaction_of(zev).reason == Reason.UNKNOWN_REFERENCE
    assert not invoice.payments.exists()


def test_a_foreign_claim_hides_and_scrubs_existing_short_copies(client, zev, foreign_invoice):
    short = camt.payment("80", number="T", debtor="Private", text="Statement")
    bank_file(zev, short)
    bank_file(foreign_invoice.zev, camt.payment("80", number="T", reference=foreign_invoice.payment_reference))
    row = transaction_of(zev)
    assert not row.debtor_name and not row.remittance and row.remaining() == 0
    assert client.get(TRANSACTIONS, {"zev_id": zev.pk}).json()["count"] == 0
    bank_file(zev, short)
    assert client.get(TRANSACTIONS, {"zev_id": zev.pk}).json()["count"] == 0


def test_a_file_for_a_foreign_account_is_refused(zev, invoice):
    with pytest.raises(Camt054Error) as caught:
        bank_file(zev, camt.payment("100.00", account="CH5604835012345678009"))
    assert (caught.value.code, caught.value.params) == ("camt_account_unknown", {"account": "CH5604835012345678009"})
    assert not BankImport.objects.exists()


def test_an_invoice_reference_cannot_authorise_an_unknown_account(owner):
    zev = payable_zev(owner, iban=camt.QR_IBAN)
    invoice = issued_invoice(payable_participant(zev))
    with pytest.raises(Camt054Error, match="account"):
        bank_file(zev, camt.notification(
            camt.entry("100.00", camt.detail(reference=invoice.payment_reference)),
            camt.entry("5.00", camt.detail("5.00", debtor="Private")),
        ))
    assert not zev.bank_transactions.exists()
    bank_file(zev, camt.notification(
        camt.entry("100.00", camt.detail(reference=invoice.payment_reference), slip_iban=camt.QR_IBAN),
        camt.entry("5.00", camt.detail("5.00", debtor="Private")),
    ))
    assert invoice.payments.count() == 1
    assert transaction_of(zev).amount == Decimal("100.00")
    with pytest.raises(Camt054Error, match="account"):
        bank_file(zev, camt.payment("6.00"))


def test_payments_for_other_managed_zevs_are_counted_and_not_stored(owner, zev, invoice):
    neighbour = payable_zev(owner, name="Nachbar")
    other = issued_invoice(payable_participant(neighbour), "80.00")
    outcome = bank_file(zev, camt.notification(
        camt.entry("100.00", camt.detail("100.00", reference=invoice.payment_reference)),
        camt.entry("80.00", camt.detail("80.00", reference=other.payment_reference)),
    ))
    assert outcome.other_zevs == [{"id": str(neighbour.pk), "name": "Nachbar", "count": 1}]
    # The other one is reported by its community, not as ignored.
    assert (outcome.bank_import.booked_count, outcome.bank_import.skipped_count) == (1, 0)
    assert not BankTransaction.objects.filter(zev=neighbour).exists()
    other.refresh_from_db()
    assert other.status == InvoiceStatus.SENT


@pytest.mark.parametrize("suffix", ["", "/123456"])
def test_the_account_is_known_by_the_qr_iban_of_the_slips(owner, suffix):
    zev = payable_zev(owner, iban=camt.QR_IBAN)
    bank_file(zev, camt.notification(
        camt.entry("5.00", camt.detail("5.00", text="ohne Referenz"), slip_iban=camt.QR_IBAN + suffix), account=camt.IBAN,
    ))
    assert transaction_of(zev).account == camt.IBAN


def test_shared_balance_in_the_queue_matches_what_can_be_assigned(client, owner, zev, invoice):
    neighbour = payable_zev(owner, name="Nachbar")
    content = camt.payment("100.00", number="TX-1")
    bank_file(zev, content)
    bank_file(neighbour, content)
    assign_transaction(transaction_of(zev), invoice, amount=Decimal("60.00"), user=owner)
    result = client.get(TRANSACTIONS, {"zev_id": neighbour.pk}).json()["results"][0]
    assert (result["remaining"], result["payments"]) == ("40.00", [])

    assign_transaction(transaction_of(zev), invoice, user=owner)
    result = client.get(TRANSACTIONS, {"zev_id": neighbour.pk}).json()["results"][0]
    assert (result["remaining"], result["reason"]) == ("0.00", "used_elsewhere")


def test_a_payment_on_a_shared_account_is_booked_in_one_zev_only(owner, zev, invoice):
    neighbour = payable_zev(owner, name="Nachbar")
    other = issued_invoice(payable_participant(neighbour), "100.00")
    content = camt.payment("100.00", text="Strom", number="TX-1")
    bank_file(zev, content)
    bank_file(neighbour, content)
    assign_transaction(transaction_of(zev), invoice, user=owner)

    with pytest.raises(BankTransactionError) as caught:
        assign_transaction(transaction_of(neighbour), other, user=owner)
    assert caught.value.code == "bank_transaction_used_elsewhere"
    assert not other.payments.exists()

    # The same payment with its reference is not booked a second time either.
    bank_file(neighbour, camt.payment("100.00", number="TX-1", reference=other.payment_reference))
    assert transaction_of(neighbour).reason == Reason.USED_ELSEWHERE


def test_multiple_foreign_references_remain_private_even_with_a_short_advice(zev, foreign_invoice, invoice):
    Invoice.objects.filter(pk=invoice.pk).update(payment_reference="", payment_iban="")
    second = issued_invoice(payable_participant(foreign_invoice.zev, first="Beat"))
    detail = camt.detail("180.00", reference=foreign_invoice.payment_reference, number="TX-1").replace(
        "</RmtInf>", f"<Strd><CdtrRefInf><Ref>{second.payment_reference}</Ref></CdtrRefInf></Strd></RmtInf>",
    )
    content = camt.notification(
        camt.entry("180.00", camt.detail("180.00", number="TX-1", debtor="Private")),
        camt.entry("180.00", detail),
    )
    outcome = bank_file(zev, content)
    assert (outcome.other_zevs, outcome.bank_import.skipped_count) == ([], 2)
    assert not zev.bank_transactions.exists()
    bank_file(foreign_invoice.zev, content)
    assert transaction_of(foreign_invoice.zev).reason == Reason.NO_REFERENCE


def test_a_payment_for_another_managers_zev_is_neither_stored_nor_named(zev, foreign_invoice):
    outcome = bank_file(zev, camt.notification(
        camt.entry("80.00", camt.detail("80.00", reference=foreign_invoice.payment_reference, debtor="Fremde Person")),
        camt.entry("5.00", camt.detail("5.00", text="Strom")),
    ))
    assert outcome.other_zevs == []
    assert outcome.bank_import.skipped_count == 1
    assert transaction_of(zev).amount == Decimal("5.00")


@pytest.mark.parametrize("include_short_advice", [False, True])
def test_a_file_with_nothing_but_payments_for_other_zevs_is_accepted(zev, foreign_invoice, include_short_advice):
    entries = [camt.entry("80.00", camt.detail("80.00", number="TX-1", reference=foreign_invoice.payment_reference))]
    if include_short_advice:
        entries.insert(0, camt.entry("80.00", camt.detail("80.00", number="TX-1", debtor="Fremde Person")))
    outcome = bank_file(zev, camt.notification(*entries))
    assert (outcome.bank_import.skipped_count, outcome.bank_import.review_count) == (len(entries), 0)
    assert not BankTransaction.objects.exists()


@pytest.mark.parametrize("at_owner", [False, True])
def test_a_short_advice_cannot_reintroduce_a_known_foreign_payer(zev, foreign_invoice, at_owner):
    full = camt.payment("80.00", number="TX-1", reference=foreign_invoice.payment_reference)
    bank_file(foreign_invoice.zev if at_owner else zev, full)
    result = bank_file(zev, camt.payment("80.00", number="TX-1", debtor="Private", text="Private"))
    assert not zev.bank_transactions.exists()
    assert result.other_zevs == []
    assert result.bank_import.skipped_count == 1


def test_anonymisation_clears_unassigned_payments_with_several_possible_references(zev, invoice):
    other = issued_invoice(payable_participant(zev, first="Beat"))
    detail = camt.detail(reference=invoice.payment_reference, debtor="Private", number="TX-1").replace(
        "</RmtInf>", f"<Strd><CdtrRefInf><Ref>{other.payment_reference}</Ref></CdtrRefInf></Strd></RmtInf>",
    )
    content = camt.notification(camt.entry("100.00", detail))
    bank_file(zev, content)
    assert transaction_of(zev).reason == Reason.NO_REFERENCE
    assert transaction_of(zev).debtor_name == "Private"
    anonymize_locked(other.participant)
    bank_file(zev, content)
    row = transaction_of(zev)
    assert (row.reference, row.debtor_name, row.remittance) == ("", "", "")
    bank_file(zev, camt.payment("100.00", number="TX-1", reference=invoice.payment_reference, debtor="Private"))
    row.refresh_from_db()
    assert not row.debtor_name


def test_a_known_payment_goes_once_a_fuller_message_names_another_zev(zev, foreign_invoice):
    detail = camt.detail("80.00", number="TX-1", reference=foreign_invoice.payment_reference)
    bank_file(zev, camt.payment("80.00", number="TX-1", debtor="Fremde Person"))
    bank_file(zev, camt.notification(camt.entry("80.00", number="E-2", batch=1)))
    assert BankTransaction.objects.count() == 2

    bank_file(zev, camt.notification(camt.entry("80.00", detail), camt.entry(
        "80.00", camt.detail("80.00", number="TX-2", reference=foreign_invoice.payment_reference), number="E-2", batch=1,
    )))
    assert not BankTransaction.objects.exists()


def test_a_familiar_reference_does_not_allow_a_different_ordinary_iban(zev, invoice):
    with pytest.raises(Camt054Error, match="account"):
        bank_file(zev, camt.notification(
            camt.entry("100.00", camt.detail(reference=invoice.payment_reference), slip_iban=camt.IBAN),
            camt.entry("90.00", camt.detail("90.00", debtor="Unrelated")),
            account="CH5604835012345678009",
        ))
    assert not invoice.payments.exists()
    assert not zev.bank_transactions.exists()


def test_purging_a_community_does_not_release_its_reversed_credit(zev, invoice, owner):
    other = payable_zev(owner, name="Neighbour")
    bank_file(other, camt.payment("100.00", number="TX-1"))
    bank_file(zev, camt.payment("100.00", number="TX-1", reference=invoice.payment_reference))
    bank_file(zev, returned("100.00", reference=invoice.payment_reference))
    assert transaction_of(other).remaining() == 0
    zev.disabled_at = timezone.now()
    zev.save(update_fields=["disabled_at"])
    purge_zev(zev)
    assert transaction_of(other).remaining() == 0
    second = issued_invoice(payable_participant(other))
    with pytest.raises(BankTransactionError):
        assign_transaction(transaction_of(other), second, user=owner)


def test_purge_preserves_coverage_when_only_the_removed_community_had_the_breakdown(zev, invoice, owner):
    other = payable_zev(owner, name="Neighbour")
    bank_file(other, camt.payment("100.00", number="TX-1"))
    bank_file(zev, _single_payment_without_a_transaction_number())
    assign_transaction(transaction_of(zev), invoice, user=owner)
    bank_file(zev, _entry_of_the_day(camt.detail(number="TX-1"), camt.detail("50.00", number="TX-2")))
    assert transaction_of(other).remaining() == 0
    zev.disabled_at = timezone.now()
    zev.save(update_fields=["disabled_at"])
    purge_zev(zev)
    assert transaction_of(other).remaining() == 0


def test_purge_preserves_only_the_spent_share_of_a_payment(zev, invoice, owner):
    other = payable_zev(owner, name="Neighbour")
    content = camt.payment("100.00", number="TX-1")
    bank_file(other, content)
    bank_file(zev, content)
    assign_transaction(transaction_of(zev), invoice, amount=Decimal("35.00"), user=owner)
    zev.disabled_at = timezone.now()
    zev.save(update_fields=["disabled_at"])
    purge_zev(zev)
    assert transaction_of(other).remaining() == Decimal("65.00")


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL transaction locks")
def test_delete_concurrently_with_a_later_close(zev, invoice, owner):
    bank_file(zev, camt.payment("100.00", reference=invoice.payment_reference))
    stale = invoice.payments.get()
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            delete_payment(invoice.payments.get())
            pending = blocked_call(pool, lambda: delete_payment(stale), "invoices_banktransaction")
            dismiss_transaction(transaction_of(zev), note="Decision", user=owner)
        with pytest.raises(InvoiceWorkflowError, match="already been removed"):
            pending.result(timeout=10)
    row = transaction_of(zev)
    assert (row.status, row.note) == (Status.DISMISSED, "Decision")


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL transaction locks")
def test_fuller_import_waits_for_assignment_and_reversal_still_works(zev, invoice, owner):
    ref = invoice.payment_reference
    bank_file(zev, camt.payment("100.00", number="TX-1"))
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            assign_transaction(transaction_of(zev), invoice, user=owner)
            pending = blocked_call(pool, lambda: bank_file(zev, camt.payment(
                "100.00", number="TX-1", reference=ref), user=owner), "invoices_banktransaction")
        pending.result(timeout=10)
    assert invoice.payments.count() == 1
    bank_file(zev, returned("100.00", reference=ref))
    assert not invoice.payments.exists()


@pytest.mark.parametrize("difference", [
    {"amount": "99.00"}, {"currency": "EUR"}, {"account": camt.QR_IBAN}, {"is_reversal": True},
])
def test_a_snapshot_must_agree_with_every_copy(zev, owner, difference):
    peer = payable_zev(owner, name="Neighbour")
    for community in (zev, peer):
        bank_file(community, camt.payment("100", number="T"))
    snapshot = BankSnapshot.from_zev(zev)
    next(iter(snapshot.rows.values())).update(difference)
    assert snapshot.conflicts(zev.pk)
    assert snapshot.conflicts(zev.pk, lock=True)


def test_an_empty_snapshot_cannot_free_a_shared_reservation(zev, owner):
    peer = payable_zev(owner, name="Neighbour")
    for community in (zev, peer):
        bank_file(community, camt.payment("100", number="T"))
    zev.bank_transactions.update(transferred_total_chf="60.00")
    assert transaction_of(peer).remaining() == 40
    assert BankSnapshot().conflicts(zev.pk)


def test_an_empty_snapshot_cannot_release_a_detail_when_the_peer_keeps_the_link(zev, owner):
    peer = payable_zev(owner, name="Neighbour")
    bank_file(zev, _single_payment_without_a_transaction_number())
    total = transaction_of(zev)
    invoice = issued_invoice(payable_participant(zev), "150.00")
    assign_transaction(total, invoice, user=owner)
    bank_file(peer, camt.payment("100", number="T"))
    detail = transaction_of(peer)
    ItemisedBankEntry.objects.create(zev=peer, entry_key=total.dedupe_key, detail_key=detail.dedupe_key)
    assert detail.remaining() == 0
    assert BankSnapshot().conflicts(zev.pk)
    assert not BankSnapshot.from_zev(zev).conflicts(zev.pk)
