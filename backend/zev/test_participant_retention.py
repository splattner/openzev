"""Participant deletion and the separate, irreversible departure workflow (#793)."""

import io
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone
from rest_framework.exceptions import ValidationError as ApiValidationError
from rest_framework.test import APIClient

from accounts.models import UserRole
from audit.models import AuditEvent
from inbox.issuing import current_participants
from inbox.models import DocumentKind
from inbox.services import deliver, supersede
from inbox.test_helpers import PDF, deliver_operator_document, make_contract_issue
from invoices import access_tokens
from invoices.contract_pdf import issue_contract_pdf
from invoices.engine import generate_invoice, generate_invoices_for_zev
from invoices.models import BankTransaction, Charge, ChargeAllocation, Credit, CreditApplication, Invoice, InvoiceItem, InvoiceStatus, Payment
from invoices.readiness import compute_readiness
from invoices.tasks import send_invoice_email_task
from invoices.test_helpers import make_invoice
from invoices.workflow import correct_invoice, refund_credit
from metering.models import MeterReading, SupplementarySource
from metering.supplementary.testing import SOURCES_URL, enable_feature
from tariffs.models import BillingMode, Tariff
from testing.helpers import authenticate, create_managed_zev, make_user

from . import access, onboarding
from .models import (
    PARTY_FACADE_FIELDS, AllocationMode, MeteringPoint, MeteringPointAssignment, Participant, Party, PartyRole, ZevAccessGrant,
)
from .parties import assign_role
from .test_transfer import export_to_bytes
from .transfer import import_archive


PARTICIPANTS = "/api/v1/zev/participants/"
ASSIGNMENTS = "/api/v1/zev/metering-point-assignments/"
DOCUMENTS = "/api/v1/inbox/documents/"
CHARGES = "/api/v1/invoices/charges/"
START, END = date(2025, 1, 1), date(2025, 1, 31)


class RetentionFixture(TestCase):
    def setUp(self):
        self.manager = make_user("retention_manager")
        self.account = make_user("retention_member")
        self.admin = make_user("retention_admin", UserRole.ADMIN)
        self.zev = create_managed_zev(name="Retention", owner=self.manager, start_date=START, participant_invoice_access=True)
        self.member = Participant.objects.create(
            zev=self.zev, user=self.account, valid_from=START, valid_to=END,
            first_name="Mila", last_name="Roth", title="dr", email=self.account.email,
            phone="12345", address_line1="Street", address_line2="Flat", postal_code="8000", city="Zurich",
            notes="member note", name_addition="c/o someone", allocation_weight=2,
        )
        self.member.party.notes = "private party note"
        self.member.party.save()
        self.url = f"{PARTICIPANTS}{self.member.pk}/"
        self.client = APIClient()
        authenticate(self.client, self.manager)

    def anonymize(self):
        return self.client.post(self.url + "anonymize/", {"confirm_name": self.member.full_name}, format="json")

    def invoice(self, status=InvoiceStatus.PAID):
        return make_invoice(self.zev, self.member, status, (START, END))

    def assignment(self, end=END):
        point = MeteringPoint.objects.create(zev=self.zev, meter_id="HISTORY", meter_type="bidirectional")
        return MeteringPointAssignment.objects.create(
            participant=self.member, metering_point=point, valid_from=START, valid_to=end,
        )

    def refused(self, response, code):
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["code"], code)
        self.assertTrue(response.json()["detail"])

    def assert_anonymization_blocker(self, expected):
        rows = self.client.get(PARTICIPANTS).json()["results"]
        listed = next(row for row in rows if row["id"] == str(self.member.pk))
        self.assertEqual(listed["anonymization_blocker"], expected)
        self.assertEqual(self.client.get(self.url).json()["anonymization_blocker"], expected)


class ParticipantDeletionTests(RetentionFixture):
    def test_all_invoice_states_protect_instance_queryset_and_api_deletion(self):
        invoice = self.invoice()
        item = InvoiceItem.objects.create(invoice=invoice, description="Energy", item_type="grid_energy", total_chf=42)
        payment = Payment.objects.create(invoice=invoice, amount_chf=42, paid_on=END)
        for state in InvoiceStatus.values:
            with self.subTest(state=state):
                Invoice.objects.filter(pk=invoice.pk).update(status=state)
                with self.assertRaises(ProtectedError), transaction.atomic():
                    self.member.delete()
                with self.assertRaises(ProtectedError), transaction.atomic():
                    Participant.objects.filter(pk=self.member.pk).delete()
                self.refused(self.client.delete(self.url), "accounting_history")
                self.assertEqual(self.client.get(self.url).json()["deletion_blocker"], "accounting_history")
                self.assertEqual(Invoice.objects.get(pk=invoice.pk).status, state)
                self.assertEqual(InvoiceItem.objects.get(pk=item.pk).invoice_id, invoice.pk)
                self.assertEqual(Payment.objects.get(pk=payment.pk).amount_chf, 42)
        authenticate(self.client, self.admin)
        self.refused(self.client.delete(self.url), "accounting_history")
        self.assertFalse(AuditEvent.objects.filter(action_type="participant.delete").exists())

    def test_credit_without_invoice_is_protected(self):
        Credit.objects.create(
            zev=self.zev, participant=self.member, credit_number="C-1", kind="adjustment",
            reason="Overcharged", amount_chf=10, vat_mode="not_registered",
        )
        with self.assertRaises(ProtectedError):
            self.member.delete()
        self.refused(self.client.delete(self.url), "accounting_history")

    def test_mistaken_entry_can_be_deleted(self):
        Charge.objects.create(zev=self.zev, description="Later", amount_chf=100, charge_date=END + timedelta(days=1))
        self.assertIsNone(self.client.get(self.url).json()["deletion_blocker"])
        self.assertEqual(self.client.delete(self.url).status_code, 204)
        self.assertFalse(Participant.objects.filter(pk=self.member.pk).exists())
        self.assertTrue(AuditEvent.objects.filter(action_type="participant.delete").exists())

    def test_assignments_and_documents_prevent_deletion(self):
        assignment = self.assignment()
        self.refused(self.client.delete(self.url), "participant_history")
        assignment.delete()
        deliver_operator_document(self.member)
        self.refused(self.client.delete(self.url), "participant_history")

    def test_meter_without_readings_cannot_cascade_into_an_archived_assignment(self):
        assignment = self.assignment()
        meter = assignment.metering_point
        self.invoice()
        self.assertEqual(self.anonymize().status_code, 200)
        self.assertEqual(self.client.delete(f"/api/v1/zev/metering-points/{meter.pk}/").status_code, 400)
        with self.assertRaises(ValidationError), transaction.atomic():
            MeteringPoint.objects.filter(pk=meter.pk).delete()
        self.assertTrue(MeteringPointAssignment.objects.filter(pk=assignment.pk).exists())


class ParticipantSettlementTests(RetentionFixture):
    def test_must_end_membership_and_assignments_before_anonymizing(self):
        for end in (None, timezone.localdate(), timezone.localdate() + timedelta(days=1)):
            Participant.objects.filter(pk=self.member.pk).update(valid_to=end)
            self.refused(self.anonymize(), "not_ended")
        Participant.objects.filter(pk=self.member.pk).update(valid_to=END)
        assignment = self.assignment(end=None)
        self.refused(self.anonymize(), "open_assignments")
        assignment.valid_to = END + timedelta(days=1)
        assignment.save()
        self.refused(self.anonymize(), "open_assignments")
        self.member.refresh_from_db()
        self.assertEqual(self.member.user, self.account)
        self.assertIsNone(self.member.anonymized_at)

    def test_must_resolve_open_invoices(self):
        invoice = self.invoice(InvoiceStatus.DRAFT)
        for state in (InvoiceStatus.DRAFT, InvoiceStatus.APPROVED, InvoiceStatus.SENT):
            Invoice.objects.filter(pk=invoice.pk).update(status=state)
            self.refused(self.anonymize(), "open_invoices")
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.CANCELLED)
        self.assertEqual(self.anonymize().status_code, 200)
        self.assertTrue(Invoice.objects.filter(pk=invoice.pk).exists())

    def test_paid_invoice_adjustment_blocks_removal_until_refunded(self):
        invoice = self.invoice()
        Payment.objects.create(invoice=invoice, amount_chf=invoice.total_chf, paid_on=END)
        self.assert_anonymization_blocker(None)
        credit = correct_invoice(invoice, kind="adjustment", reason="Overcharged", amount_chf=Decimal("30"))["credit"]
        self.refused(self.anonymize(), "open_credits")
        self.assert_anonymization_blocker("open_credits")
        self.member.refresh_from_db()
        self.assertEqual(self.member.email, self.account.email)
        self.assertIsNone(self.member.anonymized_at)
        refund_credit(credit, expected_remaining_chf=Decimal("30.00"), expected_refunded_chf=Decimal("0"), refunded_on=timezone.localdate())
        self.assert_anonymization_blocker(None)
        self.assertEqual(self.anonymize().status_code, 200)
        self.assertEqual(Credit.objects.get(pk=credit.pk).refunded_chf, 30)

    def test_partly_used_credit_refunded_to_the_centime_is_settled(self):
        credit = Credit.objects.create(
            zev=self.zev, participant=self.member, credit_number="C-1", kind="adjustment",
            reason="Overcharged", amount_chf="0.80", vat_mode="not_registered",
        )
        CreditApplication.objects.create(credit=credit, invoice=self.invoice(), amount_chf="0.70")
        self.assert_anonymization_blocker("open_credits")
        credit.refresh_from_db()
        refund_credit(credit, expected_remaining_chf=Decimal("0.10"), expected_refunded_chf=Decimal("0"), refunded_on=timezone.localdate())
        self.assertEqual(credit.refunded_chf, Decimal("0.10"))
        self.assert_anonymization_blocker(None)
        self.assertEqual(self.anonymize().status_code, 200)

    def test_credit_without_source_must_be_fully_used_and_stays_protected(self):
        credit = Credit.objects.create(
            zev=self.zev, participant=self.member, credit_number="C-1", kind="adjustment",
            reason="Overcharged", amount_chf=10, vat_mode="not_registered",
        )
        self.refused(self.anonymize(), "open_credits")
        invoice = self.invoice(InvoiceStatus.DRAFT)
        self.assert_anonymization_blocker("open_invoices")
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.PAID)
        CreditApplication.objects.create(credit=credit, invoice=invoice, amount_chf=6)
        self.assert_anonymization_blocker("open_credits")
        self.refused(self.anonymize(), "open_credits")
        CreditApplication.objects.create(credit=credit, invoice=invoice, amount_chf=4)
        self.assert_anonymization_blocker(None)
        self.refused(self.client.delete(self.url), "accounting_history")
        self.assertEqual(self.anonymize().status_code, 200)

    def test_missing_cancelled_and_partly_billed_meter_windows_block_departure(self):
        self.assignment()
        self.assert_anonymization_blocker("unbilled_periods")
        self.refused(self.anonymize(), "unbilled_periods")
        self.invoice(InvoiceStatus.CANCELLED)
        self.refused(self.anonymize(), "unbilled_periods")
        make_invoice(self.zev, self.member, InvoiceStatus.PAID, (START, END - timedelta(days=1)))
        self.assert_anonymization_blocker("unbilled_periods")
        self.refused(self.anonymize(), "unbilled_periods")
        final = make_invoice(self.zev, self.member, InvoiceStatus.PAID, (END, END))
        Invoice.objects.filter(pk=final.pk).update(total_chf=0)
        self.assert_anonymization_blocker(None)
        self.assertEqual(self.anonymize().status_code, 200)

    def test_shared_meter_held_by_another_member_still_needs_coverage(self):
        holder = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Other")
        point = MeteringPoint.objects.create(zev=self.zev, meter_id="COMMUNITY", meter_type="bidirectional")
        MeteringPointAssignment.objects.create(
            metering_point=point, participant=holder, valid_from=END, allocation_mode=AllocationMode.COMMUNITY,
        )
        self.refused(self.anonymize(), "unbilled_periods")
        make_invoice(self.zev, self.member, InvoiceStatus.PAID, (END, END))
        self.assertEqual(self.anonymize().status_code, 200)

    def test_recurring_fee_without_personal_meter_needs_coverage(self):
        Tariff.objects.create(zev=self.zev, name="Fee", fixed_price_chf=5,
                              billing_mode=BillingMode.MONTHLY_FEE, valid_from=START)
        self.assert_anonymization_blocker("unbilled_periods")
        self.refused(self.anonymize(), "unbilled_periods")
        self.invoice()
        self.assertEqual(self.anonymize().status_code, 200)

    def test_archived_cancelled_invoice_cannot_be_previewed_or_replaced(self):
        invoice = self.invoice(InvoiceStatus.CANCELLED)
        self.assertEqual(self.anonymize().status_code, 200)
        for action in ("calculation-preview", "replace"):
            response = self.client.post(f"/api/v1/invoices/invoices/{invoice.pk}/{action}/")
            self.assertEqual(response.status_code, 409, response.content)
            self.assertEqual(response.json()["code"], "already_anonymized")
        self.assertEqual(self.member.invoices.get().status, InvoiceStatus.CANCELLED)

    def test_archived_invoice_stays_visible_without_creating_missing_billing_work(self):
        invoice = self.invoice(InvoiceStatus.CANCELLED)
        self.assertEqual(self.anonymize().status_code, 200)
        response = self.client.get("/api/v1/invoices/invoices/period-overview/", {
            "zev_id": self.zev.pk, "period_start": START, "period_end": END,
        })
        self.assertEqual(response.status_code, 200, response.content)
        row, = response.json()["rows"]
        self.assertEqual(row["invoice"]["id"], str(invoice.pk))
        self.assertIsNone(row["generation_eligibility"])
        steps = compute_readiness(self.zev, START, END)["steps"]
        self.assertEqual(next(step for step in steps if step["key"] == "generated")["total"], 0)

    def test_single_and_batch_billing_keep_the_archived_share_of_a_shared_fee(self):
        other = Participant.objects.create(zev=self.zev, last_name="Meier", valid_from=START, allocation_weight=1)
        Tariff.objects.create(zev=self.zev, name="Fee", fixed_price_chf=30, split_key="weight",
                              billing_mode=BillingMode.SHARED_MONTHLY_FEE, valid_from=START)
        self.invoice()
        self.assertEqual(self.anonymize().status_code, 200)
        self.assertEqual(generate_invoice(other, START, END).items.get().total_chf, 10)
        invoices, failures = generate_invoices_for_zev(self.zev, START, END)
        self.assertEqual(failures, [])
        self.assertEqual([invoice.participant_id for invoice in invoices], [other.pk])
        self.assertEqual(invoices[0].items.get().total_chf, 10)

    def test_all_and_selected_shares_require_settlement_and_keep_the_historical_split(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Meier")
        charge = Charge.objects.create(zev=self.zev, description="Repair", amount_chf=100, charge_date=END)
        self.refused(self.client.delete(self.url), "participant_history")
        self.refused(self.client.delete(f"{PARTICIPANTS}{other.pk}/"), "participant_history")
        self.assert_anonymization_blocker("unbilled_charges")
        self.refused(self.anonymize(), "unbilled_charges")
        charge.allocation = ChargeAllocation.SELECTED_PARTICIPANTS
        charge.save()
        charge.participants.set([self.member, other])
        self.refused(self.anonymize(), "unbilled_charges")
        invoice = generate_invoice(self.member, START, END)
        self.assertEqual(invoice.items.get().total_chf, 50)
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.CANCELLED)
        self.refused(self.anonymize(), "unbilled_charges")
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.PAID)
        self.assertEqual(self.anonymize().status_code, 200)
        self.assertEqual(generate_invoice(other, START, END).items.get().total_chf, 50)

    def test_archived_zero_share_still_counts_in_the_split(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Meier")
        Participant.objects.create(zev=self.zev, valid_from=END, last_name="Müller")
        charge = Charge.objects.create(zev=self.zev, description="Postage", amount_chf="0.01", charge_date=END)
        self.refused(self.client.delete(self.url), "participant_history")
        self.assert_anonymization_blocker(None)
        self.assertEqual(self.anonymize().status_code, 200)
        # No issued invoice locks the date, but the split still includes an archived member.
        url = f"{CHARGES}{charge.pk}/"
        self.assertFalse(self.client.get(url).json()["is_locked"])
        self.assertEqual(self.client.patch(url, {"amount_chf": "3.00"}).status_code, 400)
        # Omitting the archived third bearer would round half a centime up to one.
        self.assertFalse(generate_invoice(other, START, END).items.exists())

    def test_zero_weighted_share_does_not_hide_required_role_handover(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Meier", allocation_weight=3)
        charge = Charge.objects.create(
            zev=self.zev, description="Postage", amount_chf="0.01", charge_date=END,
            allocation=ChargeAllocation.SELECTED_PARTICIPANTS, split_key="weight",
        )
        charge.participants.set([self.member, other])
        self.assert_anonymization_blocker(None)
        assign_role(self.zev, self.member.party, PartyRole.ISSUER, START)
        self.assert_anonymization_blocker("managing_role")
        self.refused(self.anonymize(), "managing_role")

    def test_other_members_dates_change_whether_a_charge_needs_evidence(self):
        Participant.objects.create(zev=self.zev, valid_from=START, last_name="Meier")
        third = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Müller")
        Charge.objects.create(zev=self.zev, description="Postage", amount_chf="0.01", charge_date=END)
        self.invoice()
        assign_role(self.zev, self.member.party, PartyRole.ISSUER, START)
        self.assert_anonymization_blocker("managing_role")

        # With two bearers half a centime rounds up. The paid period has no line.
        Participant.objects.filter(pk=third.pk).update(valid_to=END - timedelta(days=1))
        self.assert_anonymization_blocker("unverified_charges")
        self.refused(self.anonymize(), "unverified_charges")
        Participant.objects.filter(pk=third.pk).update(valid_to=END)
        self.assert_anonymization_blocker("managing_role")
        self.refused(self.anonymize(), "managing_role")

    def test_each_positive_share_requires_a_distinct_matching_paid_line(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Meier")
        Participant.objects.create(zev=self.zev, valid_from=START, last_name="Müller")
        # The all-member share rounds to zero. Both selected shares round up.
        Charge.objects.create(zev=self.zev, description="Postage", amount_chf="0.01", charge_date=END)
        for day in (START, END):
            charge = Charge.objects.create(
                zev=self.zev, description="Postage", amount_chf="0.01", charge_date=day,
                allocation=ChargeAllocation.SELECTED_PARTICIPANTS,
            )
            charge.participants.set([self.member, other])
        self.assert_anonymization_blocker("unbilled_charges")
        invoice = generate_invoice(self.member, START, END)
        self.assertEqual(list(invoice.items.values_list("total_chf", flat=True)), [Decimal("0.01")] * 2)
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.PAID)
        self.zev.invoice_language = "fr"
        self.zev.save(update_fields=["invoice_language"])
        self.assert_anonymization_blocker(None)

        first, second = invoice.items.all()
        self.assertNotEqual(first.charge_revision, second.charge_revision)
        InvoiceItem.objects.filter(pk=first.pk).update(description="Translated after issue")
        self.assert_anonymization_blocker(None)
        InvoiceItem.objects.filter(pk=first.pk).update(charge_revision=second.charge_revision)
        self.assert_anonymization_blocker("unverified_charges")
        self.refused(self.anonymize(), "unverified_charges")

        # One narrow invoice covers the first charge, the overlapping broad one only the second.
        day = Charge.objects.get(billing_revision=first.charge_revision).charge_date
        narrow = make_invoice(self.zev, self.member, InvoiceStatus.PAID, (day, day))
        InvoiceItem.objects.filter(pk=first.pk).update(invoice=narrow, charge_revision=first.charge_revision)
        self.assert_anonymization_blocker(None)
        self.assertEqual(self.anonymize().status_code, 200)

    def test_paid_revision_survives_changed_weights_dates_and_transfer(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Other")
        charge = Charge.objects.create(zev=self.zev, description="Repair", amount_chf=30,
                                       charge_date=END, split_key="weight")
        invoice = generate_invoice(self.member, START, END)
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.PAID)
        line = invoice.items.get()
        self.assertEqual(line.charge_revision, charge.billing_revision)
        self.assertEqual(line.total_chf, 20)
        Participant.objects.filter(pk=other.pk).update(allocation_weight=9)
        self.assert_anonymization_blocker(None)
        Participant.objects.filter(pk=other.pk).update(valid_to=END - timedelta(days=1))
        # The current share is CHF 30. The paid CHF 20 line still settles this revision.
        self.assert_anonymization_blocker(None)
        raw = export_to_bytes(self.zev, sections=["zev", "participants", "charges", "invoices"])
        result = import_archive(io.BytesIO(raw), owner=self.admin)
        imported = Invoice.objects.get(zev_id=result["zev_id"])
        self.assertEqual(imported.items.get().charge_revision, Charge.objects.get(zev_id=result["zev_id"]).billing_revision)
        authenticate(self.client, self.admin)
        self.assertIsNone(self.client.get(f"{PARTICIPANTS}{imported.participant_id}/").json()["anonymization_blocker"])

    def test_charge_edit_invalidates_the_old_draft_but_a_relabel_does_not(self):
        charge = Charge.objects.create(zev=self.zev, description="Repair", amount_chf=30, charge_date=END)
        invoice = generate_invoice(self.member, START, END)
        url = f"{CHARGES}{charge.pk}/"
        self.assertEqual(self.client.patch(url, {"description": "Maintenance"}).status_code, 200)
        charge.refresh_from_db()
        self.assertEqual(invoice.items.get().charge_revision, charge.billing_revision)
        self.assertEqual(self.client.patch(url, {"amount_chf": "31.00"}).status_code, 200)
        charge.refresh_from_db()
        self.assertNotEqual(invoice.items.get().charge_revision, charge.billing_revision)
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.PAID)
        self.refused(self.anonymize(), "unverified_charges")

    def test_changed_bearers_invalidate_draft_evidence_even_if_the_amount_is_unchanged(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Other")
        third = Participant.objects.create(zev=self.zev, valid_from=START, last_name="Third")
        charge = Charge.objects.create(
            zev=self.zev, description="Repair", amount_chf=30, charge_date=END,
            allocation=ChargeAllocation.SELECTED_PARTICIPANTS,
        )
        charge.participants.set([self.member, other])
        invoice = generate_invoice(self.member, START, END)
        url = f"{CHARGES}{charge.pk}/"
        for bearer in (other, third):
            response = self.client.patch(url, {"participants": [bearer.pk, self.member.pk]}, format="json")
            self.assertEqual(response.status_code, 200, response.content)
            charge.refresh_from_db()
            self.assertEqual(invoice.items.get().charge_revision == charge.billing_revision, bearer == other)
        Invoice.objects.filter(pk=invoice.pk).update(status=InvoiceStatus.PAID)
        self.refused(self.anonymize(), "unverified_charges")

    def test_paid_evidence_is_specific_to_each_bearer(self):
        other = Participant.objects.create(zev=self.zev, valid_from=START, valid_to=END, last_name="Other")
        Charge.objects.create(zev=self.zev, description="Repair", amount_chf=30, charge_date=END)
        invoice = generate_invoice(self.member, START, END)
        verified = generate_invoice(other, START, END)
        Invoice.objects.filter(pk__in=[invoice.pk, verified.pk]).update(status=InvoiceStatus.PAID)
        with patch("zev.retention.lines_for_charge") as split:
            self.assert_anonymization_blocker(None)
            split.assert_not_called()
        invoice.items.update(total_chf=0)
        self.assert_anonymization_blocker("unverified_charges")
        invoice.items.update(total_chf=15, charge_revision=None)  # Legacy paid line without provenance.
        rows = self.client.get(PARTICIPANTS).json()["results"]
        blockers = {row["id"]: row["anonymization_blocker"] for row in rows}
        self.assertIsNone(blockers[str(other.pk)])
        self.assertEqual(blockers[str(self.member.pk)], "unverified_charges")
        self.refused(self.anonymize(), "unverified_charges")

    def test_new_charges_cannot_allocate_to_an_archived_member(self):
        self.assertEqual(self.anonymize().status_code, 200)
        payload = {"zev": self.zev.pk, "description": "Repair", "amount_chf": "100.00", "charge_date": END}
        for selection in ({}, {"allocation": "selected_participants", "participants": [self.member.pk]}):
            for url in (CHARGES, CHARGES + "preview/"):
                response = self.client.post(url, {**payload, **selection}, format="json")
                self.assertEqual(response.status_code, 400, response.content)
                self.assertIn("participants", response.json())
        later = self.client.post(CHARGES, {**payload, "charge_date": END + timedelta(days=1)}, format="json")
        self.assertEqual(later.status_code, 201, later.content)
        self.assertEqual(self.client.patch(f"{CHARGES}{later.data['id']}/", {"charge_date": END}).status_code, 400)


class ParticipantRetentionTests(RetentionFixture):
    def test_confirmation_required_and_repeat_or_reactivation_refused(self):
        for payload in ({}, {"confirm_name": True}, {"confirm_name": "Someone else"}):
            self.refused(self.client.post(self.url + "anonymize/", payload, format="json"), "confirmation_mismatch")
        self.assertEqual(self.anonymize().status_code, 200)
        self.refused(self.anonymize(), "already_anonymized")
        self.refused(self.client.delete(self.url), "already_anonymized")
        self.assertEqual(self.client.patch(self.url, {"email": self.account.email}).status_code, 400)
        self.assertEqual(self.client.post(self.url + "onboarding-link/").status_code, 400)
        self.assertEqual(self.client.post(self.url + "send-onboarding-link/").status_code, 400)
        self.assertEqual(self.client.post(self.url + "contract-pdf/").status_code, 400)
        authenticate(self.client, self.admin)
        self.assertEqual(self.client.post(self.url + "link-account/", {"user_id": self.account.pk}).status_code, 400)
        self.assertEqual(self.client.patch(f"/api/v1/zev/parties/{self.member.party_id}/", {"last_name": "Old"}).status_code, 404)
        self.assertEqual(self.client.post(PARTICIPANTS, {
            "zev": self.zev.pk, "party": self.member.party_id, "email": self.account.email, "valid_from": START,
        }).status_code, 400)
        with self.assertRaises(ValidationError):
            self.member.save()
        with self.assertRaises(ValidationError):
            self.member.save(update_fields=["email"])
        with self.assertRaises(ValidationError):
            self.member.save(update_fields=["notes"])
        self.member.refresh_from_db()
        self.assertIsNone(self.member.user_id)
        self.assertEqual(self.member.notes, "")

    def test_preserves_billing_meter_and_document_evidence(self):
        member = self.member
        member.kind = "organisation"
        member.organisation_name = "Mila Roth AG"
        member.save()
        issue = make_contract_issue(member, self.manager)
        document = deliver_operator_document(member, "Letter for Mila")
        invoice = self.invoice()
        invoice.recipient = {"name": member.full_name}
        invoice.pdf_file.save("invoice.pdf", ContentFile(PDF))
        payment = Payment.objects.create(invoice=invoice, paid_on=END, amount_chf=42)
        item = InvoiceItem.objects.create(invoice=invoice, item_type="fee", description="Fee", total_chf=42)
        assignment = self.assignment()
        reading = MeterReading.objects.create(
            metering_point=assignment.metering_point, timestamp="2025-01-02T12:00:00Z", energy_kwh="1.50",
        )
        self.assertEqual(self.anonymize().status_code, 200)
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).recipient, {"name": "Mila Roth AG"})
        self.assertEqual(Invoice.objects.get(pk=invoice.pk).pdf_file.read(), PDF)
        self.assertEqual(member.invoices.get().payments.get().pk, payment.pk)
        self.assertEqual(member.invoices.get().items.get().pk, item.pk)
        self.assertEqual(member.metering_point_assignments.get().pk, assignment.pk)
        self.assertTrue(MeterReading.objects.filter(pk=reading.pk).exists())
        self.assertEqual(bytes(member.contract_issues.get().pdf), bytes(issue.pdf))
        document.refresh_from_db()
        self.assertEqual(document.title, "Letter for Mila")
        self.assertEqual(document.participant, member)
        self.assertEqual(document.file.read(), PDF)

    def test_revokes_access_and_disconnects_sources(self):
        member = self.member
        assignment = self.assignment()
        document = deliver_operator_document(member)
        invoice = self.invoice()
        source = SupplementarySource.objects.create(
            participant=member, metering_point=assignment.metering_point, provider="push", label="Mila",
        )
        source.issue_push_token()
        source.save()
        invitation = onboarding.get_or_create_for_participant(member)
        qr = access_tokens.get_or_create_for_invoice(invoice)
        participant_client = APIClient()
        authenticate(participant_client, self.account)
        file_url = f"{DOCUMENTS}{document.pk}/file/"
        self.assertEqual(participant_client.get(file_url).status_code, 200)

        self.assertEqual(self.anonymize().status_code, 200)
        member.refresh_from_db()
        self.assertIsNone(onboarding.resolve(invitation.prefix, invitation.secret))
        self.assertIsNone(access_tokens.resolve(qr.prefix, qr.secret))
        with self.assertRaisesRegex(ValueError, "anonymised"):
            access_tokens.get_or_create_for_invoice(invoice)  # instance predates the action
        with self.assertRaises(ValidationError):
            onboarding.get_or_create_for_participant(member)
        self.assertEqual(participant_client.get(file_url).status_code, 404)
        source.refresh_from_db()
        self.assertFalse(source.enabled or source.push_token_hash or source.label)

    def test_replaces_the_private_contact_and_clears_notes(self):
        member = self.member
        member.kind = "organisation"
        member.organisation_name = "Mila Roth AG"
        member.save()
        self.assertEqual(self.anonymize().status_code, 200)
        member.refresh_from_db()
        self.assertIsNotNone(member.anonymized_at)
        self.assertIsNone(member.user_id)
        self.assertEqual((member.valid_from, member.valid_to, member.allocation_weight), (START, END, 2))
        self.assertEqual(member.kind, "person")
        self.assertEqual(member.last_name, f"#{member.pk.hex[:8]}")
        self.assertEqual(member.party.sort_name, member.last_name)
        for field in set(PARTY_FACADE_FIELDS) - {"kind", "last_name"}:
            self.assertEqual(getattr(member, field), "", field)
        self.assertFalse(member.notes or member.party.notes)

    def test_the_payers_name_and_text_go_but_the_booking_stays(self):
        invoice = self.invoice()
        row = BankTransaction.objects.create(
            zev=self.zev, dedupe_key="a" * 64, amount="42.00", currency="CHF", booked_on=date(2025, 2, 10),
            reference="RF18539007547034", debtor_name="Mila Roth", remittance="Strom Januar", status="booked",
        )
        Payment.objects.create(invoice=invoice, amount_chf="42.00", paid_on=date(2025, 2, 10), bank_transaction=row)
        self.assertEqual(self.anonymize().status_code, 200)
        row.refresh_from_db()
        self.assertEqual((row.debtor_name, row.remittance), ("", ""))
        self.assertEqual((row.reference, row.amount), ("RF18539007547034", Decimal("42.00")))

    def test_the_payer_of_a_reversed_payment_goes_too(self):
        # No invoice holds the payment any more, so only its reference leads to it.
        invoice = self.invoice()
        Invoice.objects.filter(pk=invoice.pk).update(payment_reference="RF18539007547034", reference_type="SCOR")
        row, unrelated = (
            BankTransaction.objects.create(
                zev=self.zev, dedupe_key=key * 64, amount="42.00", currency="CHF", booked_on=date(2025, 2, 10),
                reference=reference, debtor_name="Mila Roth", remittance="Strom Januar", status="reversed",
            )
            for key, reference in (("a", "RF18539007547034"), ("b", ""))
        )
        self.assertEqual(self.anonymize().status_code, 200)
        row.refresh_from_db()
        unrelated.refresh_from_db()
        self.assertEqual((row.debtor_name, row.remittance), ("", ""))
        self.assertEqual(unrelated.debtor_name, "Mila Roth")

    def test_audit_discloses_retained_documents_without_repeating_identity(self):
        member = self.member
        access_tokens.get_or_create_for_invoice(self.invoice())
        response = self.anonymize()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertIn("PDF", response.json()["retained"])
        event = AuditEvent.objects.get(action_type="participant.anonymize")
        self.assertEqual((event.actor_user, event.zev, event.target_id), (self.manager, self.zev, str(member.pk)))
        self.assertEqual(event.metadata_json["invoice_links_revoked"], 1)
        self.assertNotIn("Mila", str((event.summary, event.metadata_json, event.target_display, response.json())))

    def test_audit_failure_rolls_back_contact_and_access(self):
        token = onboarding.get_or_create_for_participant(self.member)
        with patch("zev.views.record_audit_event", side_effect=RuntimeError("audit down")), self.assertRaises(RuntimeError):
            self.anonymize()
        self.member.refresh_from_db()
        self.assertIsNone(self.member.anonymized_at)
        self.assertEqual(self.member.user, self.account)
        self.assertEqual(self.member.party.notes, "private party note")
        self.assertIsNotNone(onboarding.resolve(token.prefix, token.secret))

    def test_shared_party_account_role_and_other_memberships_survive(self):
        original = self.member.party
        other = Participant.objects.create(zev=self.zev, party=original, user=self.account, valid_from=END)
        another = create_managed_zev(name="Other", owner=self.account)
        role = assign_role(self.zev, original, PartyRole.LANDOWNER, START)
        other_link = onboarding.get_or_create_for_participant(other)
        response = self.anonymize()
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["shared_party_preserved"])
        self.member.refresh_from_db()
        other.refresh_from_db()
        self.account.refresh_from_db()
        self.assertNotEqual(self.member.party_id, original.pk)
        self.assertEqual(self.member.last_name, f"#{self.member.pk.hex[:8]}")
        self.assertEqual(other.full_name, original.display_name)
        self.assertEqual(other.user, self.account)
        self.assertEqual(other.party.notes, "private party note")
        self.assertTrue(original.roles.filter(pk=role.pk).exists())
        self.assertTrue(access.can_manage(self.account, another))
        self.assertIsNotNone(onboarding.resolve(other_link.prefix, other_link.secret))

    def test_an_account_managing_through_this_membership_needs_a_handover(self):
        assign_role(self.zev, self.member.party, PartyRole.ISSUER, START)
        self.refused(self.anonymize(), "managing_role")
        self.assertTrue(access.can_manage(self.account, self.zev))

    def test_only_managers_in_scope_or_admins_can_anonymize(self):
        viewer = make_user("retention_viewer")
        ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role="viewer")
        outsider = make_user("elsewhere")
        create_managed_zev(name="Elsewhere", owner=outsider)
        for actor in (self.account, viewer, outsider):
            authenticate(self.client, actor)
            self.assertIn(self.anonymize().status_code, (403, 404))
        self.zev.disabled_at = timezone.now()
        self.zev.save()
        authenticate(self.client, self.manager)
        self.assertEqual(self.anonymize().status_code, 403)
        authenticate(self.client, self.admin)
        self.assertEqual(self.anonymize().status_code, 200)

    def test_archived_members_are_excluded_from_drafts_assignments_and_delivery(self):
        invoice = self.invoice()
        issue = make_contract_issue(self.member, self.manager)
        assignment = self.assignment()
        self.assertEqual(self.anonymize().status_code, 200)
        with self.assertRaisesRegex(ValueError, "anonymised"):
            generate_invoice(self.member, START, END)
        self.assertEqual(generate_invoices_for_zev(self.zev, START, END), ([], []))
        self.assertEqual(self.client.post("/api/v1/invoices/invoices/generate/", {
            "participant_id": self.member.pk, "period_start": START, "period_end": END,
        }).status_code, 409)
        self.assertEqual(self.client.patch(f"{ASSIGNMENTS}{assignment.pk}/", {"valid_to": END}).status_code, 400)
        self.assertEqual(self.client.delete(f"{ASSIGNMENTS}{assignment.pk}/").status_code, 400)
        self.assertFalse(current_participants(self.zev).exists())
        self.assertEqual(self.client.post(DOCUMENTS + "deliver-contract/", {"contract_issue": issue.pk}).status_code, 400)
        self.assertEqual(self.client.post(DOCUMENTS, {
            "zev": self.zev.pk, "file": SimpleUploadedFile("test.pdf", PDF), "title": "Letter",
            "audience": "selected", "participant_ids": [self.member.pk],
        }, format="multipart").status_code, 400)
        with patch("invoices.tasks.EmailMessage") as message:
            send_invoice_email_task(str(invoice.pk), self.account.email)
            message.assert_not_called()

    def test_previously_loaded_recipient_cannot_receive_a_contract_or_supersede_a_report(self):
        report = dict(participant=self.member, kind=DocumentKind.TARIFF_OVERVIEW, title="Tariffs", body=PDF)
        original, _ = deliver(**report)
        letter = deliver_operator_document(self.member)
        self.assertEqual(self.anonymize().status_code, 200)
        # All three callers loaded the recipient before the departure.
        with self.assertRaises(ValidationError):
            issue_contract_pdf(self.member, issued_by=self.manager)
        with self.assertRaises(ApiValidationError):
            deliver(**report)
        with self.assertRaises(ApiValidationError):
            supersede(original, letter)
        with self.assertRaises(ApiValidationError):
            deliver_operator_document(self.member)
        original.refresh_from_db()
        self.assertIsNone(original.superseded_at)
        self.assertEqual(original.file.read(), PDF)
        self.assertFalse(self.member.contract_issues.exists())

    def test_archived_source_cannot_be_reenabled_edited_or_issued_a_new_token(self):
        enable_feature()
        self.invoice()
        source = SupplementarySource.objects.create(
            metering_point=self.assignment().metering_point, participant=self.member, provider="push", label="Mila",
        )
        source.issue_push_token()
        source.save()
        self.assertEqual(self.anonymize().status_code, 200)
        url = f"{SOURCES_URL}{source.pk}/"
        self.assertTrue(self.client.get(url).json()["participant_anonymized_at"])
        self.assertEqual(self.client.patch(url, {"enabled": True}, format="json").status_code, 400)
        authenticate(self.client, self.admin)
        self.assertEqual(self.client.patch(url, {"label": "Mila"}).status_code, 400)
        self.assertEqual(self.client.post(url + "rotate-push-token/").status_code, 400)
        source.refresh_from_db()
        self.assertFalse(source.enabled or source.push_token_hash or source.label)

    def test_disconnected_solar_manager_source_is_valid_without_its_installation_id(self):
        self.invoice()
        point = self.assignment().metering_point
        point.has_behind_meter_generation = True
        point.save()
        source = SupplementarySource.objects.create(
            metering_point=point, participant=self.member, provider="solar_manager",
            external_id="ABC123", label="Mila", created_by=self.account,
        )
        self.assertEqual(self.anonymize().status_code, 200)
        source.refresh_from_db()
        self.assertFalse(source.enabled or source.external_id or source.label or source.created_by_id)
        source.full_clean()  # the transfer importer validates disconnected sources

    def test_transfer_preserves_read_only_marker(self):
        self.assertEqual(self.anonymize().status_code, 200)
        raw = export_to_bytes(self.zev, sections=["zev", "participants"])
        result = import_archive(io.BytesIO(raw), owner=self.admin)
        imported = Participant.objects.get(zev_id=result["zev_id"])
        self.assertIsNotNone(imported.anonymized_at)
        self.assertFalse(Party.available().filter(pk=imported.party_id).exists())
