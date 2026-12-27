from datetime import date
from decimal import Decimal
from unittest import mock
from uuid import uuid4

import pytest

from audit.models import AuditEvent, AuditEventStatus
from testing import camt, factories
from testing.helpers import make_user, zev_manager
from zev.models import ZevAccessGrant, ZevAccessRole

from ..bank_reconciliation import assign_transaction
from ..models import BankImport, Payment
from ..test_helpers import issued_invoice, payable_participant, payable_zev
from ..workflow import delete_payment, record_payment
from .helpers import IMPORTS, Status, TRANSACTIONS, bank_file, returned, transaction_of, upload

pytestmark = pytest.mark.django_db


def test_the_import_reports_what_happened_and_is_audited(client, owner, zev, invoice):
    response = upload(client, zev, camt.notification(
        camt.entry("100.00", camt.detail("100.00", reference=invoice.payment_reference, debtor="Anna Muster")),
        camt.entry("5.00", camt.detail("5.00")),
        camt.entry("7.00", camt.detail("7.00", direction="DBIT"), direction="DBIT"),
    ), name="camt054_2026-03-10.xml")

    assert response.status_code == 201, response.content
    data = response.json()
    assert (data["booked_count"], data["review_count"], data["skipped_count"]) == (1, 1, 1)
    assert (data["file_name"], data["other_zevs"]) == ("camt054_2026-03-10.xml", [])
    assert "schema_version" not in data and "message_id" not in data

    paid = AuditEvent.objects.get(action_type="invoice.payment_record")
    assert (paid.target_id, paid.zev_id, paid.actor_user) == (str(invoice.pk), zev.pk, owner)
    assert paid.metadata_json["amount_chf"] == "100.00"
    imported = AuditEvent.objects.get(action_type="bank_import.create")
    assert (imported.metadata_json["booked"], imported.metadata_json["review"]) == (1, 1)
    # Payer names stay out of the audit log.
    assert "Muster" not in str(list(AuditEvent.objects.values_list("metadata_json", "summary")))

    listed = client.get(IMPORTS, {"zev_id": str(zev.pk)}).json()["results"]
    assert [row["id"] for row in listed] == [data["id"]]
    assert "file_sha256" not in listed[0]


@pytest.mark.parametrize("fail_on", ["invoice.payment_record", "bank_import.create"])
def test_committed_import_has_a_durable_event_even_if_a_later_write_fails(client, zev, invoice, fail_on):
    from audit.services import record_audit_event

    recorded = 0

    def record(**kwargs):
        nonlocal recorded
        if kwargs["action_type"] == "invoice.payment_record":
            recorded += 1
        if kwargs["action_type"] == fail_on and recorded == 2:
            raise RuntimeError("interrupted")
        return record_audit_event(**kwargs)

    content = camt.notification(*(camt.entry("50", camt.detail("50", reference=invoice.payment_reference, number=n))
                                  for n in ("T1", "T2")))
    with mock.patch("invoices.views_bank.record_audit_event", side_effect=record), pytest.raises(RuntimeError):
        upload(client, zev, content)
    event = AuditEvent.objects.get(action_type="bank_import.accept")
    assert event.target_id == str(BankImport.objects.get().pk)
    assert invoice.payments.count() == (1 if fail_on == "invoice.payment_record" else 2)
    assert AuditEvent.objects.filter(action_type="invoice.payment_record").count() == invoice.payments.count()


def test_a_payment_and_its_audit_event_are_stored_together(client, zev, invoice):
    content = camt.payment("100.00", reference=invoice.payment_reference)
    with mock.patch("invoices.views_bank.record_audit_event", side_effect=RuntimeError("audit down")), \
            pytest.raises(RuntimeError):
        upload(client, zev, content)
    assert not Payment.objects.exists()

    # The same file again finishes the work, with its event.
    assert upload(client, zev, content).json()["booked_count"] == 1
    assert AuditEvent.objects.filter(action_type="invoice.payment_record").count() == 1


@pytest.mark.parametrize("action", ["assign", "dismiss"])
def test_a_failed_audit_rolls_back_a_manual_decision(client, zev, invoice, action):
    upload(client, zev, camt.payment("100.00"))
    row = transaction_of(zev)
    with mock.patch("invoices.views_bank.record_audit_event", side_effect=RuntimeError("audit down")), \
            pytest.raises(RuntimeError, match="audit down"):
        client.post(f"{TRANSACTIONS}{row.pk}/{action}/", {"invoice": str(invoice.pk), "expected_remaining": "100.00"})
    row.refresh_from_db()
    assert row.status == Status.OPEN
    assert not row.payments.exists()


def test_a_payment_the_bank_took_back_is_audited(client, zev, invoice):
    upload(client, zev, camt.payment("100.00", reference=invoice.payment_reference))
    upload(client, zev, returned("100.00", reference=invoice.payment_reference))
    event = AuditEvent.objects.get(action_type="invoice.payment_delete")
    assert (event.target_id, event.metadata_json["amount_chf"]) == (str(invoice.pk), "100.00")


def test_a_refused_file_answers_with_a_code_and_is_audited(client, zev):
    response = upload(client, zev, b"no xml")
    assert response.status_code == 400
    assert response.json()["code"] == "camt_invalid_xml"
    event = AuditEvent.objects.get(action_type="bank_import.create")
    assert (event.status, event.metadata_json, event.zev_id) == (
        AuditEventStatus.FAILED, {"code": "camt_invalid_xml"}, zev.pk,
    )


def test_the_params_of_an_error_reach_the_client(client, zev):
    response = upload(client, zev, camt.payment("1.00").replace(b"camt.054.001.08", b"camt.053.001.08"))
    assert response.json()["params"] == {"found": "camt.053"}


def test_only_managers_of_the_zev_import_and_decide(client, api_client, zev, invoice):
    from testing.helpers import authenticate
    upload(client, zev, camt.payment("100.00", text="Strom"))
    row = transaction_of(zev)
    stranger = zev_manager(payable_zev(factories.OwnerFactory()))
    viewer = make_user("bank_viewer")
    ZevAccessGrant.objects.create(zev=zev, user=viewer, role=ZevAccessRole.VIEWER)
    member = make_user("bank_member")
    invoice.participant.user = member
    invoice.participant.save()

    authenticate(api_client, stranger)
    assert upload(api_client, zev, camt.payment("1.00")).status_code == 400
    assert api_client.get(TRANSACTIONS, {"zev_id": str(zev.pk)}).json()["results"] == []
    assert api_client.post(f"{TRANSACTIONS}{row.pk}/dismiss/").status_code == 404

    authenticate(api_client, viewer)
    assert upload(api_client, zev, camt.payment("1.00")).status_code == 403
    assert len(api_client.get(TRANSACTIONS, {"zev_id": str(zev.pk)}).json()["results"]) == 1
    assert api_client.post(f"{TRANSACTIONS}{row.pk}/dismiss/").status_code == 403

    authenticate(api_client, member)
    assert api_client.get(TRANSACTIONS).status_code == 403
    assert api_client.get(IMPORTS).status_code == 403
    assert transaction_of(zev).status == Status.OPEN


def test_the_queue_lists_open_payments_with_the_referenced_invoice(client, zev, invoice):
    upload(client, zev, camt.payment("130.00", reference=invoice.payment_reference, debtor="Anna Muster"))
    assert client.get(TRANSACTIONS, {"status": "booked"}).json()["results"] == []
    row = client.get(TRANSACTIONS, {"zev_id": str(zev.pk), "status": "open"}).json()["results"][0]
    assert (row["reason"], row["amount"], row["remaining"]) == ("overpaid", "130.00", "30.00")
    assert row["invoice_number"] == invoice.invoice_number
    assert "suggestions" not in row and "value_date" not in row and "resolved_at" not in row
    assert row["payments"] == [
        {"invoice_id": str(invoice.pk), "invoice_number": invoice.invoice_number, "amount_chf": "100.00"},
    ]
    assert client.get(TRANSACTIONS, {"status": "nonsense"}).status_code == 400


def test_assignment_rejects_a_stale_amount_but_defaults_to_the_outstanding_balance(client, zev, invoice):
    upload(client, zev, camt.payment("100.00"))
    row = transaction_of(zev)
    url = f"{TRANSACTIONS}{row.pk}/assign/"
    record_payment(invoice, amount_chf=Decimal("50.00"), paid_on=date(2026, 3, 1))
    response = client.post(url, {"invoice": str(invoice.pk), "amount_chf": "100.00"})
    assert (response.status_code, response.json()["code"]) == (409, "invoice_takes_no_payment")
    assert not row.payments.exists()
    assert not AuditEvent.objects.filter(action_type="invoice.payment_record").exists()

    response = client.post(url, {"invoice": str(invoice.pk)})
    assert (response.status_code, response.json()["remaining"]) == (200, "50.00")
    assert row.payments.get().amount_chf == Decimal("50.00")


def test_retrying_a_partial_assignment_after_losing_the_response_cannot_book_twice(client, zev, invoice):
    upload(client, zev, camt.payment("100.00"))
    url = f"{TRANSACTIONS}{transaction_of(zev).pk}/assign/"
    payload = {"invoice": str(invoice.pk), "amount_chf": "40.00", "expected_remaining": "100.00"}
    assert client.post(url, payload).status_code == 200
    retry = client.post(url, payload)
    assert (retry.status_code, retry.json()["code"]) == (409, "bank_transaction_changed")
    assert invoice.payments.get().amount_chf == Decimal("40.00")
    assert client.post(url, {**payload, "expected_remaining": "60.00"}).status_code == 200
    assert invoice.payments.count() == 2


def test_assign_and_dismiss_over_the_api(client, owner, zev, invoice):
    upload(client, zev, camt.notification(
        camt.entry("100.00", camt.detail("100.00")), camt.entry("8.00", camt.detail("8.00", debtor="Fremd")),
    ))
    row, other = transaction_of(zev, amount="100.00"), transaction_of(zev, amount="8.00")

    response = client.post(f"{TRANSACTIONS}{row.pk}/assign/", {"invoice": str(invoice.pk), "amount_chf": "60.00"})
    assert response.status_code == 200, response.content
    assert (response.json()["status"], response.json()["remaining"]) == ("open", "40.00")
    assert AuditEvent.objects.filter(action_type="invoice.payment_record", target_id=str(invoice.pk)).count() == 1

    url = f"{TRANSACTIONS}{other.pk}/dismiss/"
    assert client.post(url, {"note": "Irrläufer"}).status_code == 400
    response = client.post(url, {"note": "Irrläufer", "expected_remaining": "8.00"})
    assert (response.json()["status"], response.json()["resolved_by_name"]) == (
        "dismissed", owner.get_full_name() or owner.email,
    )
    assert client.post(url, {"expected_remaining": "8.00"}).json()["code"] == "bank_transaction_closed"
    closed = AuditEvent.objects.get(action_type="bank_transaction.dismiss", status=AuditEventStatus.SUCCESS)
    assert "Irrläufer" not in str(closed.metadata_json)
    denied = AuditEvent.objects.get(action_type="bank_transaction.dismiss", status=AuditEventStatus.DENIED)
    assert denied.metadata_json["code"] == "bank_transaction_closed"


def test_an_invoice_of_another_zev_cannot_be_named(client, owner, zev):
    foreign = issued_invoice(payable_participant(payable_zev(owner, name="Nachbar")))
    upload(client, zev, camt.payment("100.00"))
    response = client.post(f"{TRANSACTIONS}{transaction_of(zev).pk}/assign/", {"invoice": str(foreign.pk)})
    assert response.status_code == 404


def test_a_disabled_zev_takes_no_bank_file(client, zev):
    zev.disabled_at = "2026-03-01T00:00:00Z"
    zev.save(update_fields=["disabled_at"])
    assert upload(client, zev, camt.payment("1.00")).status_code == 400
    assert not BankImport.objects.exists()


def test_dismissal_refuses_a_changed_balance(client, zev, invoice, owner):
    bank_file(zev, camt.payment("130.00", debtor="Anna Muster"))
    row = transaction_of(zev)
    assign_transaction(row, invoice, user=owner)
    response = client.post(f"{TRANSACTIONS}{row.pk}/dismiss/", {"note": "OK", "expected_remaining": "130.00"})
    assert response.status_code == 409
    assert response.json()["code"] == "bank_transaction_changed"
    row.refresh_from_db()
    assert (row.status, row.debtor_name) == (Status.OPEN, "Anna Muster")


def test_an_unavailable_invoice_is_indistinguishable_from_an_unknown_one(client, zev, foreign_invoice):
    bank_file(zev, camt.payment("100.00"))
    url = f"{TRANSACTIONS}{transaction_of(zev).pk}/assign/"
    assert client.post(url, {"invoice": str(foreign_invoice.pk)}).status_code == 404
    assert client.post(url, {"invoice": str(uuid4())}).status_code == 404


def test_assignment_to_an_anonymised_participant_erases_payer_details(zev, invoice, client):
    member = invoice.participant
    member.valid_from = date(2026, 1, 1)
    member.valid_to = date(2026, 1, 31)
    member.save(update_fields=["valid_from", "valid_to"])
    record_payment(invoice, amount_chf=Decimal("100.00"), paid_on=date(2026, 3, 10))
    response = client.post(f"/api/v1/zev/participants/{member.pk}/anonymize/",
                           {"confirm_name": member.full_name}, format="json")
    assert response.status_code == 200, response.content
    delete_payment(invoice.payments.get())
    bank_file(zev, camt.payment("100.00", debtor="Anna Muster", text="Private"))
    response = client.post(f"{TRANSACTIONS}{transaction_of(zev).pk}/assign/", {"invoice": str(invoice.pk)})
    assert response.status_code == 200, response.content
    row = transaction_of(zev)
    assert (row.debtor_name, row.remittance) == ("", "")


def test_payment_order_applies_before_pagination_and_signs_reversals(client, zev):
    bank_file(zev, camt.notification(*(
        camt.entry(str(i), camt.detail(str(i), debtor=f"Payer {i:02d}", number=f"T{i}")) for i in range(1, 51)
    )))
    bank_file(zev, returned("10", debtor="Zed"))
    query = {"zev_id": zev.pk, "status": "open"}
    result = client.get(TRANSACTIONS, {**query, "ordering": "amount"}).json()
    assert result["count"] == 51 and len(result["results"]) == 50
    assert result["results"][0]["is_reversal"]
    last = client.get(TRANSACTIONS, {**query, "ordering": "payer", "page": 2}).json()
    assert [r["debtor_name"] for r in last["results"]] == ["Zed"]
    assert client.get(TRANSACTIONS, {**query, "ordering": "invalid"}).status_code == 400
