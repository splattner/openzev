from datetime import date
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile
from django.db import IntegrityError
from rest_framework.test import APIClient
from django.template.loader import render_to_string
from stdnum import iso11649
from stdnum.ch import esr

from testing.factories import AdminFactory, ParticipantFactory, ZevFactory
from zev.parties import ensure_initial_roles
from zev.serializers import ZevSerializer
from .document_parties import copy_for_render
from .engine import generate_invoice
from .models import Invoice
from .pdf import TEMPLATE_NAME, _build_template_context, _build_qr_svg, generate_pdf
from .payment_reference import create_invoice_with_reference, reference_scheme
from .readiness import compute_readiness
from .serializers import InvoiceSerializer
from .tasks import _render_pdfs, send_invoice_email_task
from .workflow import InvoicePaymentError, InvoiceWorkflowError, approve_invoice

pytestmark = pytest.mark.django_db
ORDINARY = "CH9300762011623852957"
QR = "CH4431999123000889012"
START, END = date(2026, 1, 1), date(2026, 1, 31)


def participant_for(account, **settings):
    zev = ZevFactory(bank_iban=account, **settings)
    participant = ParticipantFactory(zev=zev, address_line1="Postweg 5", city="Bern", postal_code="3000")
    ensure_initial_roles(zev, participant.party, START)
    return participant


def payable_draft(participant):
    invoice = generate_invoice(participant, START, END)
    invoice.total_chf = Decimal("10.00")
    invoice.save(update_fields=["total_chf"])
    return invoice


def approval_detail(zev):
    steps = compute_readiness(zev, START, END)["steps"]
    return next(step for step in steps if step["key"] == "approved").get("detail_data", {})


@pytest.mark.parametrize("account,opt_in,scheme", [
    (ORDINARY, False, "NON"), ("", True, "NON"), (ORDINARY, True, "SCOR"), (QR, False, "QRR"),
])
def test_generation_and_preview(account, opt_in, scheme):
    participant = participant_for(account, scor_enabled=opt_in)
    preview = generate_invoice(participant, START, END, preview=True)
    assert not preview.payment_reference
    participant.zev.refresh_from_db()
    assert participant.zev.invoice_counter == 1
    invoice = generate_invoice(participant, START, END)
    invoice.refresh_from_db()
    assert invoice.reference_type == scheme
    if scheme == "NON":
        assert invoice.payment_reference == ""
    elif scheme == "SCOR":
        assert iso11649.is_valid(invoice.payment_reference)
    else:
        assert invoice.payment_reference.startswith("000000")
        assert esr.is_valid(invoice.payment_reference)


@pytest.mark.parametrize("account,scheme", [(QR, "QRR"), (ORDINARY, "SCOR")])
def test_reference_is_unique_when_two_communities_share_the_bank_and_counter(account, scheme):
    participants = [participant_for(account, scor_enabled=True, qr_creditor_number="001234") for _ in range(2)]
    invoices = [generate_invoice(p, START, END) for p in participants]
    assert invoices[0].invoice_number == invoices[1].invoice_number
    assert invoices[0].payment_reference != invoices[1].payment_reference
    if scheme == "QRR":
        assert all(i.payment_reference.startswith("001234") for i in invoices)


@pytest.mark.parametrize("account", [QR, ORDINARY])
def test_reference_and_account_survive_bank_edit_and_approval(account):
    participant = participant_for(account, scor_enabled=True)
    invoice = payable_draft(participant)
    reference = invoice.payment_reference
    zev = participant.zev
    zev.bank_iban = ORDINARY if account == QR else QR
    zev.save(update_fields=["bank_iban"])
    invoice.refresh_from_db()
    assert copy_for_render(invoice)[0]["iban"] == account
    approve_invoice(invoice)
    invoice.refresh_from_db()
    assert invoice.payment_reference == reference
    assert invoice.issuer["iban"] == account


@pytest.mark.parametrize("account", [QR, ORDINARY])
def test_real_qr_payload_and_printed_reference(account, monkeypatch):
    import qrcode

    invoice = generate_invoice(participant_for(account, scor_enabled=True), START, END)
    invoice.total_chf = Decimal("12.50")
    reference = invoice.payment_reference
    payloads = []
    encode = qrcode.make

    def capture_payload(data, **kwargs):
        payloads.append(data.splitlines())
        return encode(data, **kwargs)

    monkeypatch.setattr(qrcode, "make", capture_payload)
    for lang in ("de", "en", "fr", "it"):
        invoice.zev.invoice_language = lang
        context = _build_template_context(invoice)
        display = esr.format(reference) if invoice.reference_type == "QRR" else iso11649.format(reference)
        slip = context["qr_svg"]
        assert display in slip
        payload = payloads.pop()
        assert payload[3] == account
        assert payload[27:29] == [invoice.reference_type, reference]
        for inline in (True, False):
            html = render_to_string(TEMPLATE_NAME, {**context, "inline_qr_payment": inline})
            assert html.count(slip) == 1
            invoice_body = html.replace(slip, "")
            assert display not in invoice_body
            assert reference not in invoice_body


def test_invalid_reference_fails_even_with_incomplete_address():
    invoice = generate_invoice(participant_for(QR), START, END)
    invoice.total_chf = Decimal("1.00")
    invoice.payment_reference = invoice.payment_reference[:-1] + str((int(invoice.payment_reference[-1]) + 1) % 10)
    with pytest.raises(InvoicePaymentError, match="Invalid payment reference"):
        _build_qr_svg(invoice, invoice.issuer, {})


def test_creditor_number_rejects_short_and_non_numeric_prefixes():
    for invalid in ("12345", "00123A"):
        serializer = ZevSerializer(ZevFactory(), data={"qr_creditor_number": invalid}, partial=True)
        assert not serializer.is_valid()
        assert "qr_creditor_number" in serializer.errors


def test_legacy_invoice_keeps_non_after_scor_is_enabled():
    participant = participant_for(ORDINARY, scor_enabled=True)
    legacy = Invoice.objects.create(
        invoice_number="LEGACY", zev=participant.zev, participant=participant,
        period_start=START, period_end=END, total_chf=10,
    )
    assert "LEGACY" in _build_qr_svg(legacy)
    legacy.refresh_from_db()
    assert (legacy.reference_type, legacy.payment_reference) == ("NON", "")


@pytest.mark.parametrize("iid,expected", [(29999, "SCOR"), (30000, "QRR"), (31999, "QRR"), (32000, "SCOR")])
def test_qr_iid_boundaries_for_liechtenstein(iid, expected):
    from stdnum.iso7064 import mod_97_10

    body = f"{iid}123456789012"
    account = "LI" + mod_97_10.calc_check_digits(body + "LI") + body
    assert reference_scheme(account, True) == expected


def test_allocator_retries_a_collision_on_a_shared_account(monkeypatch):
    candidates = iter([123, 123, 456])
    monkeypatch.setattr("invoices.payment_reference.secrets.randbelow", lambda _: next(candidates))
    first = generate_invoice(participant_for(QR), START, END)
    second = generate_invoice(participant_for(QR), START, END)
    assert first.invoice_number == second.invoice_number
    assert first.payment_reference != second.payment_reference
    assert esr.is_valid(second.payment_reference)


def test_payable_non_draft_keeps_working_slip_after_account_switch():
    participant = participant_for(ORDINARY, scor_enabled=False)
    invoice = payable_draft(participant)
    assert _build_qr_svg(invoice)
    participant.zev.bank_iban = QR
    participant.zev.save(update_fields=["bank_iban"])
    invoice.refresh_from_db()
    assert _build_qr_svg(invoice)
    approve_invoice(invoice)
    invoice.refresh_from_db()
    assert (invoice.reference_type, invoice.payment_reference, invoice.issuer["iban"]) == ("NON", "", ORDINARY)
    assert _build_qr_svg(invoice)


def test_new_zev_uses_scor_until_opted_out():
    participant = participant_for(ORDINARY)
    zev = participant.zev
    invoice = generate_invoice(participant, START, END)
    assert invoice.reference_type == "SCOR"
    assert iso11649.is_valid(invoice.payment_reference)

    settings = ZevSerializer(zev, data={"scor_enabled": False}, partial=True)
    assert settings.is_valid(), settings.errors
    settings.save()
    next_invoice = generate_invoice(participant, date(2026, 2, 1), date(2026, 2, 28))
    assert next_invoice.reference_type == "NON"
    assert not next_invoice.payment_reference
    invoice.refresh_from_db()
    assert invoice.reference_type == "SCOR"


def test_readiness_flags_incomplete_live_addresses_before_approval():
    issuer = participant_for(ORDINARY)
    recipient = ParticipantFactory(zev=issuer.zev, address_line1="Postweg 7", postal_code="3000", city="")
    payable_draft(recipient)
    assert approval_detail(issuer.zev) == {
        "missing_payment_addresses": 1, "missing_recipient_addresses": [recipient.party.display_name],
    }
    issuer.party.city = ""
    issuer.party.save(update_fields=["city"])
    assert approval_detail(issuer.zev) == {
        "missing_payment_addresses": 1, "missing_issuer_address": issuer.party.display_name,
        "missing_recipient_addresses": [recipient.party.display_name],
    }
    recipient.party.city = "Bern"
    recipient.party.save(update_fields=["city"])
    assert approval_detail(issuer.zev)["missing_recipient_addresses"] == []
    issuer.party.city = "Bern"
    issuer.party.save(update_fields=["city"])
    assert approval_detail(issuer.zev) == {}


@pytest.mark.parametrize("field,limit", [("address_line1", 70), ("city", 35)])
def test_approval_rejects_overlong_address_until_corrected(field, limit):
    participant = participant_for(ORDINARY)
    invoice = payable_draft(participant)
    party = participant.party
    setattr(party, field, "A" * (limit + 1))
    party.save(update_fields=[field])
    assert approval_detail(participant.zev)["missing_payment_addresses"] == 1
    with pytest.raises(InvoicePaymentError, match=str(limit)):
        approve_invoice(invoice)
    invoice.refresh_from_db()
    assert invoice.status == "draft" and invoice.approved_at is None
    setattr(party, field, "A" * limit)
    party.save(update_fields=[field])
    approve_invoice(invoice)
    assert invoice.status == "approved" and _build_qr_svg(invoice)


def test_batch_approval_reports_only_blocked_invoices():
    issuer = participant_for(QR)
    good = payable_draft(issuer)
    broken = payable_draft(ParticipantFactory(zev=issuer.zev, address_line1="A" * 71, city="Bern", postal_code="3000"))
    client = APIClient()
    client.force_authenticate(AdminFactory())
    response = client.post("/api/v1/invoices/invoices/approve-all/", {
        "zev_id": str(issuer.zev_id), "period_start": str(START), "period_end": str(END),
    }, format="json")
    assert response.status_code == 200 and response.data["approved"] == 1
    failure, = response.data["blocked"]
    assert failure["invoice_number"] == broken.invoice_number
    assert "debtor" in failure["reason"] and "70" in failure["reason"]
    good.refresh_from_db()
    broken.refresh_from_db()
    assert good.status == "approved" and broken.status == "draft"


def test_readiness_limits_recipient_names():
    zev = participant_for(QR).zev
    names = []
    for _ in range(4):
        recipient = ParticipantFactory(zev=zev, city="")
        payable_draft(recipient)
        names.append(recipient.party.display_name)
    detail = approval_detail(zev)
    assert detail["missing_recipient_addresses"] == sorted(names)[:3]
    assert detail["more_recipient_addresses"] == 1 and detail["missing_payment_addresses"] == 4


def test_non_draft_without_ordinary_account_requires_regeneration():
    invoice = payable_draft(participant_for(""))
    invoice.zev.bank_iban = QR
    invoice.zev.save(update_fields=["bank_iban"])
    with pytest.raises(InvoicePaymentError, match="Regenerate"):
        generate_pdf(invoice)
    with pytest.raises(InvoiceWorkflowError, match="Regenerate"):
        approve_invoice(invoice)
    invoice.refresh_from_db()
    assert invoice.status == "draft" and not invoice.payment_reference


@pytest.mark.parametrize("status", ["approved", "sent"])
def test_issued_non_invoice_on_a_qr_iban_renders_and_sends_without_a_slip(status, settings, tmp_path, mailoutbox):
    # Issued before structured references while the ZEV already had a QR-IBAN.
    settings.MEDIA_ROOT = tmp_path
    invoice = payable_draft(participant_for(ORDINARY, scor_enabled=False))
    approve_invoice(invoice)
    Invoice.objects.filter(pk=invoice.pk).update(status=status, issuer={**invoice.issuer, "iban": QR})
    invoice.refresh_from_db()
    assert invoice.reference_type == "NON" and not invoice.pdf_file
    assert _build_qr_svg(invoice) is None
    send_invoice_email_task.run(str(invoice.pk), "participant@example.test")
    invoice.refresh_from_db()
    assert (invoice.status, invoice.pdf_status) == ("sent", "ready")
    assert invoice.email_logs.get().status == "sent"
    assert len(mailoutbox) == 1


def test_readiness_flags_drafts_left_on_a_previous_account():
    structured = participant_for(ORDINARY, scor_enabled=True)
    zev = structured.zev
    unstructured = ParticipantFactory(zev=zev, address_line1="Postweg 7", postal_code="3000", city="Bern")

    assert payable_draft(structured).reference_type == "SCOR"
    zev.scor_enabled = False
    zev.save(update_fields=["scor_enabled"])
    assert payable_draft(unstructured).reference_type == "NON"
    assert approval_detail(zev) == {}

    zev.bank_iban = QR
    zev.save(update_fields=["bank_iban"])
    assert approval_detail(zev) == {"drafts_on_previous_account": 2}

    for participant in (structured, unstructured):
        assert payable_draft(participant).payment_iban == QR
    assert approval_detail(zev) == {}


@pytest.mark.parametrize("role,block", [("creditor", "issuer"), ("debtor", "recipient")])
def test_incomplete_structured_slip_blocks_only_affected_delivery(role, block, settings, tmp_path, mailoutbox):
    settings.MEDIA_ROOT = tmp_path
    broken = payable_draft(participant_for(QR))
    other = ParticipantFactory(zev=broken.zev, address_line1="Postweg 7", postal_code="3000", city="Bern")
    good = payable_draft(other)
    for invoice in (broken, good):
        approve_invoice(invoice)
    # An already approved invoice carries frozen party data, including older incomplete copies.
    setattr(broken, block, {**getattr(broken, block), "city": ""})
    broken.save(update_fields=[block])
    with pytest.raises(InvoicePaymentError, match=role + ".*city"):
        generate_pdf(broken)
    assert _render_pdfs([broken, good]) == 1
    for invoice in (broken, good):
        send_invoice_email_task.run(str(invoice.pk), "participant@example.test")
        invoice.refresh_from_db()
    assert broken.status == "approved" and broken.pdf_status == "failed"
    log = broken.email_logs.get()
    assert log.status == "failed" and role in log.error_message and "city" in log.error_message
    assert good.status == "sent" and good.pdf_status == "ready"
    assert len(mailoutbox) == 1


def test_cached_pdf_cannot_bypass_checked_payment_address(settings, tmp_path, mailoutbox):
    settings.MEDIA_ROOT = tmp_path
    invoice = payable_draft(participant_for(QR))
    approve_invoice(invoice)
    invoice.pdf_file.save("issued.pdf", ContentFile(generate_pdf(invoice)))
    invoice.recipient = {**invoice.recipient, "city": ""}
    invoice.save(update_fields=["recipient"])
    send_invoice_email_task.run(str(invoice.pk), "participant@example.test")
    invoice.refresh_from_db()
    assert invoice.status == "approved" and invoice.pdf_status == "failed"
    assert "debtor" in invoice.email_logs.get().error_message
    assert not mailoutbox


def test_zero_due_skips_structured_slip_even_without_addresses():
    invoice = generate_invoice(participant_for(QR), START, END)
    invoice.total_chf = 0
    assert _build_qr_svg(invoice, {}, {}) is None


def test_invoice_detail_returns_read_only_payment_fields():
    invoice = generate_invoice(participant_for(QR), START, END)
    client = APIClient()
    client.force_authenticate(AdminFactory())
    response = client.get(f"/api/v1/invoices/invoices/{invoice.pk}/")
    assert response.status_code == 200
    for field in ("reference_type", "payment_reference", "payment_iban"):
        assert response.json()[field] == getattr(invoice, field)
        assert InvoiceSerializer().fields[field].read_only


def test_repeated_reference_collisions_are_bounded(monkeypatch):
    from unittest.mock import Mock

    draw = Mock(return_value=123)
    monkeypatch.setattr("invoices.payment_reference.secrets.randbelow", draw)
    generate_invoice(participant_for(QR), START, END)
    with pytest.raises(IntegrityError):
        generate_invoice(participant_for(QR), START, END)
    assert draw.call_count == 11
    assert Invoice.objects.count() == 1


def test_unrelated_unique_constraint_propagates_without_retry(monkeypatch):
    from unittest.mock import Mock

    invoice = generate_invoice(participant_for(QR), START, END)
    draw = Mock(return_value=456)
    monkeypatch.setattr("invoices.payment_reference.secrets.randbelow", draw)
    with pytest.raises(IntegrityError):
        create_invoice_with_reference(
            zev=invoice.zev, issuer=invoice.issuer, participant=invoice.participant,
            invoice_number=invoice.invoice_number, period_start=START, period_end=END,
        )
    draw.assert_called_once()


def test_collision_detection_names_existing_constraints():
    # A renamed constraint must fail here, not turn collisions into hard failures.
    from .payment_reference import _REFERENCE_CONSTRAINTS

    assert _REFERENCE_CONSTRAINTS <= {constraint.name for constraint in Invoice._meta.constraints}
