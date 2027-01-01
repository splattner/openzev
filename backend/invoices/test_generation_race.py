"""PostgreSQL regression tests for concurrent invoice generation."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Event
from unittest.mock import patch

import pytest
from django.db import connection, connections, transaction
from rest_framework.test import APIClient

from invoices import engine
from invoices.models import Invoice
from invoices.workflow import approve_invoice, cancel_invoice
from tariffs.models import BillingMode, Tariff, TariffCategory
from testing import factories
from testing.postgres import blocked_call
from zev.locks import BILLING_INPUT_LOCK_NAMESPACE
from zev.models import Participant, Zev

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL row locks"),
]

START, END = date(2026, 1, 1), date(2026, 1, 31)


def _generate(participant_id, start=START, end=END):
    return engine.generate_invoice(Participant.objects.get(pk=participant_id), start, end)


@pytest.mark.parametrize(
    ("second_start", "second_end", "refused"),
    [
        pytest.param(START, END, False, id="identical"),
        pytest.param(date(2025, 12, 15), date(2026, 2, 15), False, id="covering"),
        pytest.param(date(2026, 1, 15), date(2026, 2, 15), True, id="partial-overlap-refused"),
    ],
)
def test_overlapping_draft_is_checked_after_the_participant_lock(second_start, second_end, refused):
    participant = factories.ParticipantFactory()
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            first = _generate(participant.pk)
            pending = blocked_call(
                pool, lambda: _generate(participant.pk, second_start, second_end),
                'FROM "zev_participant"',
            )
        if refused:
            with pytest.raises(ValueError, match="whole period"):
                pending.result(timeout=10)
            assert set(Invoice.objects.filter(participant=participant).values_list("pk", flat=True)) == {first.pk}
            return
        second = pending.result(timeout=10)

    actual_ids = set(Invoice.objects.filter(participant=participant).values_list("pk", flat=True))
    assert actual_ids == {second.pk}
    assert second.pk != first.pk
    assert (second.period_start, second.period_end) == (second_start, second_end)


@pytest.mark.parametrize("bulk", [False, True], ids=["single", "bulk"])
def test_approved_overlap_is_refused_after_commit(bulk):
    participant = factories.ParticipantFactory()
    call = (
        (lambda: engine.generate_invoices_for_zev(participant.zev, START, END))
        if bulk else (lambda: _generate(participant.pk))
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            first = _generate(participant.pk)
            approve_invoice(first)
            pending = blocked_call(pool, call, 'FROM "zev_participant"')
        if bulk:
            outcome = pending.result(timeout=10)
            assert outcome.invoices == []
            assert len(outcome.failures) == 1
            assert outcome.failures[0]["participant_id"] == str(participant.pk)
            assert "cannot be regenerated" in outcome.failures[0]["error"]
        else:
            with pytest.raises(ValueError, match="cannot be regenerated"):
                pending.result(timeout=10)

    assert Invoice.objects.filter(participant=participant).get().pk == first.pk


def test_issued_cancellation_is_retained_after_commit():
    participant = factories.ParticipantFactory()
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            first = _generate(participant.pk)
            approve_invoice(first)
            cancel_invoice(first)
            pending = blocked_call(pool, lambda: _generate(participant.pk), 'FROM "zev_participant"')
        second = pending.result(timeout=10)

    first.refresh_from_db()
    assert first.approved_at is not None
    actual_ids = set(Invoice.objects.filter(participant=participant).values_list("pk", flat=True))
    assert actual_ids == {first.pk, second.pk}


def test_adjacent_periods_are_retained():
    participant = factories.ParticipantFactory()
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            first = _generate(participant.pk)
            approve_invoice(first)
            pending = blocked_call(
                pool, lambda: _generate(participant.pk, date(2026, 2, 1), date(2026, 2, 28)),
                'FROM "zev_participant"',
            )
        second = pending.result(timeout=10)

    actual_ids = set(Invoice.objects.filter(participant=participant).values_list("pk", flat=True))
    assert actual_ids == {first.pk, second.pk}


def test_rollback_releases_the_lock_and_reuses_the_invoice_number():
    participant = factories.ParticipantFactory()
    initial_counter = participant.zev.invoice_counter
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            first = _generate(participant.pk)
            pending = blocked_call(pool, lambda: _generate(participant.pk), 'FROM "zev_participant"')
            transaction.set_rollback(True)
        second = pending.result(timeout=10)

    assert second.invoice_number == first.invoice_number
    assert Invoice.objects.filter(participant=participant).get().pk == second.pk
    participant.zev.refresh_from_db()
    assert participant.zev.invoice_counter == initial_counter + 1


def test_participant_lock_does_not_lock_a_shared_party():
    first = factories.ParticipantFactory()
    second = factories.ParticipantFactory(zev=first.zev, party=first.party)
    participant_locked, release = Event(), Event()
    lock_inputs = engine.lock_billing_inputs

    def pause_first(zev_id):
        # Pause before the community lock; pricing itself is serialized.
        if not participant_locked.is_set():
            participant_locked.set()
            assert release.wait(10), "First generation was not released"
        lock_inputs(zev_id)

    def generate_first():
        try:
            return _generate(first.pk)
        finally:
            connections.close_all()

    with patch.object(engine, "lock_billing_inputs", side_effect=pause_first):
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(generate_first)
            try:
                assert participant_locked.wait(10), "First generation did not lock its participant"
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute("SET LOCAL lock_timeout = '5s'")
                    second_invoice = _generate(second.pk)
            finally:
                release.set()
            first_invoice = pending.result(timeout=10)

    actual_ids = set(Invoice.objects.values_list("pk", flat=True))
    assert actual_ids == {first_invoice.pk, second_invoice.pk}


def test_generation_waits_for_approval_before_checking_or_deleting_overlaps():
    participant = factories.ParticipantFactory()
    first = _generate(participant.pk)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            approve_invoice(first)
            # Approval now holds the billing inputs before it locks the invoice.
            pending = blocked_call(
                pool, lambda: _generate(participant.pk), "pg_advisory_xact_lock(",
                expected_namespace=BILLING_INPUT_LOCK_NAMESPACE,
            )
        with pytest.raises(ValueError, match="cannot be regenerated"):
            pending.result(timeout=10)

    assert Invoice.objects.filter(participant=participant).get().pk == first.pk
    first.refresh_from_db()
    assert first.approved_at is not None


def test_generation_waits_for_restore_before_locking_the_participant():
    participant = factories.ParticipantFactory()
    original_row = Participant.objects.values().get(pk=participant.pk)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            Zev.objects.select_for_update().get(pk=participant.zev_id)
            pending = blocked_call(pool, lambda: _generate(participant.pk), "FOR KEY SHARE")
            # Restore replaces participants while holding the exclusive ZEV lock.
            Participant.objects.filter(pk=participant.pk).delete()
            Participant.objects.create(**original_row)
        invoice = pending.result(timeout=10)

    assert Invoice.objects.filter(participant=participant).get().pk == invoice.pk


def test_generation_finishes_before_a_waiting_restore():
    participant = factories.ParticipantFactory()
    gather = engine._gather_period_readings
    pending = []

    def restore_lock():
        with transaction.atomic():
            return Zev.objects.select_for_update().only("pk").get(pk=participant.zev_id).pk

    with ThreadPoolExecutor(max_workers=1) as pool:
        def gather_while_restore_waits(*args, **kwargs):
            pending.append(blocked_call(pool, restore_lock, 'FROM "zev_zev"'))
            return gather(*args, **kwargs)

        with patch.object(engine, "_gather_period_readings", side_effect=gather_while_restore_waits):
            invoice = _generate(participant.pk)
        assert pending[0].result(timeout=10) == participant.zev_id

    assert Invoice.objects.get(pk=invoice.pk).participant_id == participant.pk


@pytest.mark.parametrize("action", ["link-account", "unlink-account"])
def test_account_change_waits_until_invoice_number_is_allocated(action):
    account = factories.UserFactory()
    participant = factories.ParticipantFactory(user=account if action == "unlink-account" else None)
    admin = factories.AdminFactory()

    def change_link():
        client = APIClient()
        client.force_authenticate(user=admin)
        url = f"/api/v1/zev/participants/{participant.pk}/{action}/"
        return client.post(url, {"user_id": account.pk} if action == "link-account" else {}, format="json")

    allocate = Zev.next_invoice_number
    with ThreadPoolExecutor(max_workers=1) as pool:
        def allocate_while_change_waits(zev):
            nonlocal pending
            pending = blocked_call(pool, change_link, "pg_advisory_xact_lock(")
            return allocate(zev)

        pending = None
        with patch.object(Zev, "next_invoice_number", allocate_while_change_waits):
            invoice = _generate(participant.pk)
        response = pending.result(timeout=10)

    assert response.status_code == 200, response.data
    participant.refresh_from_db()
    assert participant.user_id == (account.pk if action == "link-account" else None)
    assert Invoice.objects.get(pk=invoice.pk).invoice_number == invoice.invoice_number


@pytest.mark.parametrize("bulk", [False, True])
def test_approval_rechecks_demand_after_waiting_for_tariff_commit(bulk):
    manager = factories.OwnerFactory()
    participant = factories.ParticipantFactory(zev__owner=manager)
    invoice = _generate(participant.pk)

    def approve():
        client = APIClient()
        client.force_authenticate(manager)
        if bulk:
            return client.post("/api/v1/invoices/invoices/approve-all/", {
                "zev_id": str(participant.zev_id), "period_start": str(START), "period_end": str(END),
            }, format="json")
        return client.post(f"/api/v1/invoices/invoices/{invoice.pk}/approve/")

    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            Tariff.objects.create(
                zev=participant.zev, name="Connection", category=TariffCategory.GRID_FEES,
                billing_mode=BillingMode.DEMAND, price_chf_per_kw=7, valid_from=START,
            )
            pending = blocked_call(pool, approve, "pg_advisory_xact_lock(hashtextextended")
        response = pending.result(timeout=10)
    if bulk:
        assert response.status_code == 200 and response.data["approved"] == 0
        assert response.data["blocked"][0]["code"] == "demand_pending"
    else:
        assert response.status_code == 400 and response.data["code"] == "demand_pending"
    invoice.refresh_from_db()
    assert invoice.status == "draft" and invoice.approved_at is None
