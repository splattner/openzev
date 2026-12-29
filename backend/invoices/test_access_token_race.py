"""Order real PostgreSQL transactions at the participant lock."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.db import connection, connections, transaction
from rest_framework.test import APIClient

from audit.models import AuditEvent
from testing.factories import InvoiceFactory, UserFactory
from testing.postgres import blocked_call
from zev import access

from . import access_tokens
from .models import CreditKind, InvoiceStatus
from .workflow import correct_invoice

pytestmark = [
    pytest.mark.django_db(transaction=True),
    pytest.mark.skipif(connection.vendor != "postgresql", reason="Requires PostgreSQL row locks"),
]


@pytest.fixture
def invoice():
    return InvoiceFactory(zev__participant_invoice_access=True)


def revoke(invoice, user):
    client = APIClient()
    client.force_authenticate(user)
    return client.post(f"/api/v1/invoices/invoices/{invoice.pk}/revoke-access/")


def view(printed):
    return APIClient().get(
        f"/api/v1/public/invoices/{printed.prefix}/",
        HTTP_AUTHORIZATION=f"Bearer {printed.secret}",
    )


def test_two_mints_return_the_same_printed_link(invoice):
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            first = access_tokens.get_or_create_for_invoice(invoice)
            pending = blocked_call(
                pool, lambda: access_tokens.get_or_create_for_invoice(invoice), 'FROM "zev_participant"',
            )
        second = pending.result(timeout=10)

    assert access_tokens.public_url(first) == access_tokens.public_url(second)
    assert invoice.access_tokens.get().pk == first.pk


def test_credit_can_commit_while_first_mint_holds_the_participant():
    invoice = InvoiceFactory(status=InvoiceStatus.PAID, total_chf=Decimal("20"))
    invoice.payments.create(amount_chf=invoice.total_chf, paid_on=invoice.period_end)

    def adjust():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SET lock_timeout = '5s'")
            return correct_invoice(
                invoice, kind=CreditKind.ADJUSTMENT, reason="Overcharge", amount_chf=Decimal("1"),
            )["credit"]
        finally:
            connections.close_all()

    # The credit locks the invoice and needs a participant FK check at commit.
    # Minting holds the participant and needs an invoice FK check at commit.
    with patch("invoices.tasks.generate_credit_pdf_task.delay"), ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            printed = access_tokens.get_or_create_for_invoice(invoice)
            credit = pool.submit(adjust).result(timeout=10)

    assert credit.source_invoice_id == invoice.pk
    assert invoice.access_tokens.get() == printed


def test_simultaneous_first_views_record_one_visit(invoice):
    printed = access_tokens.get_or_create_for_invoice(invoice)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            assert view(printed).status_code == 200
            pending = blocked_call(pool, lambda: view(printed), 'FROM "invoices_invoiceaccesstoken"')
        assert pending.result(timeout=10).status_code == 200

    assert AuditEvent.objects.filter(action_type="invoice_link.viewed").count() == 1


def test_revocation_can_finish_while_a_first_view_is_prepared(invoice, admin_user):
    printed = access_tokens.get_or_create_for_invoice(invoice)

    def revoke_in_parallel():
        try:
            return revoke(invoice, admin_user)
        finally:
            connections.close_all()

    def prepare_response(_invoice):
        assert pool.submit(revoke_in_parallel).result(timeout=10).status_code == 200
        return {}

    with ThreadPoolExecutor(max_workers=1) as pool, patch("invoices.views_public._serialize", prepare_response):
        assert view(printed).status_code == 404
    assert not AuditEvent.objects.filter(action_type="invoice_link.viewed").exists()


def test_view_waiting_to_stamp_a_revoked_link_is_refused(invoice, admin_user):
    printed = access_tokens.get_or_create_for_invoice(invoice)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            assert revoke(invoice, admin_user).status_code == 200
            pending = blocked_call(pool, lambda: view(printed), 'FROM "invoices_invoiceaccesstoken"')
        assert pending.result(timeout=10).status_code == 404

    printed.refresh_from_db()
    assert printed.last_used_at is None
    assert not AuditEvent.objects.filter(action_type="invoice_link.viewed").exists()


def test_revoke_waits_for_an_uncommitted_first_mint(invoice, admin_user):
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            printed = access_tokens.get_or_create_for_invoice(invoice)
            pending = blocked_call(pool, lambda: revoke(invoice, admin_user), 'FROM "zev_participant"')
        response = pending.result(timeout=10)

    assert response.status_code == 200
    assert response.data["access_link"] is None
    assert access_tokens.resolve(printed.prefix, printed.secret) is None
    event = AuditEvent.objects.get(action_type="invoice_link.revoked")
    assert event.metadata_json["token_prefix"] == printed.prefix


def test_mint_waits_for_revocation_and_replaces_the_old_link(invoice, admin_user):
    printed = access_tokens.get_or_create_for_invoice(invoice)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            assert revoke(invoice, admin_user).status_code == 200
            pending = blocked_call(
                pool, lambda: access_tokens.get_or_create_for_invoice(invoice), 'FROM "zev_participant"',
            )
        replacement = pending.result(timeout=10)

    assert access_tokens.resolve(printed.prefix, printed.secret) is None
    assert access_tokens.resolve(replacement.prefix, replacement.secret) == replacement
    assert invoice.access_tokens.filter(revoked_at__isnull=True).get() == replacement


def test_two_revocations_record_only_one_success(invoice, admin_user):
    access_tokens.get_or_create_for_invoice(invoice)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            assert revoke(invoice, admin_user).status_code == 200
            pending = blocked_call(pool, lambda: revoke(invoice, admin_user), 'FROM "zev_participant"')
        assert pending.result(timeout=10).status_code == 404

    assert AuditEvent.objects.filter(action_type="invoice_link.revoked").count() == 1


def test_revocation_waits_for_community_restore(admin_user):
    from backups.fixtures import build_world
    from backups.test_archive import build
    from backups.test_restore_zev import restore_from

    world = build_world()
    raw, _ = build("zev", world.alpha)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            restore_from(raw, world.alpha.pk)
            pending = blocked_call(pool, lambda: revoke(world.alpha_invoice, admin_user), 'FROM "zev_zev"')
        assert pending.result(timeout=10).status_code == 200

    assert not world.alpha_invoice.access_tokens.filter(revoked_at__isnull=True).exists()
    assert AuditEvent.objects.filter(action_type="invoice_link.revoked").count() == 1


def test_anonymisation_wins_before_revocation(admin_user):
    invoice = InvoiceFactory(status=InvoiceStatus.PAID, participant__valid_to=date(2026, 1, 31))
    access_tokens.get_or_create_for_invoice(invoice)
    client = APIClient()
    client.force_authenticate(admin_user)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            response = client.post(
                f"/api/v1/zev/participants/{invoice.participant_id}/anonymize/",
                {"confirm_name": invoice.participant.full_name}, format="json",
            )
            assert response.status_code == 200
            pending = blocked_call(pool, lambda: revoke(invoice, admin_user), 'FROM "zev_participant"')
        assert pending.result(timeout=10).status_code == 404

    assert not invoice.access_tokens.filter(revoked_at__isnull=True).exists()
    assert not AuditEvent.objects.filter(action_type="invoice_link.revoked").exists()
    with pytest.raises(ValueError, match="anonymised"):
        access_tokens.get_or_create_for_invoice(invoice)


@pytest.mark.parametrize("change", ["remove", "demote"])
def test_access_withdrawn_during_the_wait_refuses_the_revocation(invoice, admin_user, change):
    manager = UserFactory()
    grant = access.grant_manager(invoice.zev, manager)

    def withdraw_access():
        try:
            client = APIClient()
            client.force_authenticate(admin_user)
            url = f"/api/v1/zev/zevs/{invoice.zev_id}/access/{grant.pk}/"
            if change == "demote":
                return client.patch(url, {"role": "viewer"}, format="json").status_code
            return client.delete(url).status_code
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        with transaction.atomic():
            printed = access_tokens.get_or_create_for_invoice(invoice)
            pending = blocked_call(pool, lambda: revoke(invoice, manager), 'FROM "zev_participant"')
            assert pool.submit(withdraw_access).result(timeout=10) == (200 if change == "demote" else 204)
        response = pending.result(timeout=10)

    assert response.status_code == 404
    assert "invoice_number" not in response.data
    assert access_tokens.resolve(printed.prefix, printed.secret) == printed
    assert not AuditEvent.objects.filter(action_type="invoice_link.revoked").exists()
