"""A populated instance for backup tests.

Not named ``test_*`` so pytest does not collect it. Builds on
``zev.test_transfer.build_populated_zev`` (one of everything the transfer
archive carries) and adds what a *backup* must carry and a transfer must not:
accounts, invoice PDFs, issued contracts, audit rows, and the rows that outlive
a deleted community.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone as dt_timezone
from decimal import Decimal

from cryptography.fernet import Fernet
from django.core.files.base import ContentFile
from django.test import override_settings
from django.utils import timezone

from accounts.models import FeatureFlag, OAuthProvider, UserRole, VatRate
from audit.models import AuditActionCategory, AuditEvent
from audit.services import record_audit_event
from invoices.models import (
    BankImport, BankTransaction, Charge, ChargeAllocation, ContractIssue, EmailLog, Invoice, InvoiceAccessToken,
)
from metering.models import ImportLog, SupplementaryReading, SupplementarySource
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource
from testing.helpers import make_user
from zev.models import MeteringPoint, Participant, ParticipantOnboardingToken
from zev.test_transfer import build_populated_zev

PDF_BYTES = b"%PDF-1.4 fake invoice pdf \x00\xff binary tail"
# What the fixture's Solar Manager source "holds"; tests assert it never appears in clear.
SUPPLEMENTARY_SECRET = "sm-refresh-token-not-in-clear"
SUPPLEMENTARY_KEY = Fernet.generate_key().decode()


@dataclass
class World:
    admin: object
    owner: object
    member: object
    alpha: object
    beta: object
    alpha_invoice: Invoice


def build_world() -> World:
    admin = make_user("bk_admin", UserRole.ADMIN)
    owner = make_user("bk_owner", UserRole.USER)
    member = make_user("bk_member", UserRole.USER)

    alpha = build_populated_zev(owner, name="Alpha", meter_prefix="ALPHA")
    beta = build_populated_zev(owner, name="Beta", meter_prefix="BETA")
    BankTransaction.objects.filter(zev=beta).update(dedupe_key="f" * 64)
    beta.itemised_bank_entries.update(entry_key="1" * 64, detail_key="f" * 64)
    alpha.bank_payment_references.create(dedupe_key="c" * 64)
    owner.preferred_zev = alpha
    owner.save()

    alice = Participant.objects.get(zev=alpha, party__first_name="Alice")
    alice.user = member
    alice.save()

    # Alice holds Alpha's production meter personally; mark it as having PV behind
    # it and give it an energy data source with a stored (encrypted) credential.
    point = MeteringPoint.objects.get(zev=alpha, meter_id="ALPHA-PROD-1")
    point.has_behind_meter_generation = True
    point.save()
    supplementary = SupplementarySource(
        metering_point=point, participant=alice, provider="solar_manager", external_id="ABC123",
        covers_from=datetime(2026, 1, 1, tzinfo=dt_timezone.utc),
        synced_through=datetime(2026, 1, 1, 0, 30, tzinfo=dt_timezone.utc),
    )
    with override_settings(INTEGRATION_ENCRYPTION_KEYS=[SUPPLEMENTARY_KEY]):
        supplementary.set_credential(SUPPLEMENTARY_SECRET)
    supplementary.save()
    for minutes in (0, 15):
        SupplementaryReading.objects.create(
            source=supplementary, metering_point=point,
            timestamp=datetime(2026, 1, 1, 0, minutes, tzinfo=dt_timezone.utc),
            consumption_kwh=Decimal("0.3000"), production_kwh=Decimal("0.0000"),
            import_kwh=Decimal("0.3000"), export_kwh=Decimal("0.0000"),
        )

    invoice = Invoice.objects.get(zev=alpha)
    invoice.pdf_file.save("alpha-invoice.pdf", ContentFile(PDF_BYTES), save=True)
    beta_invoice = Invoice.objects.get(zev=beta)
    beta_invoice.pdf_file.save("beta-invoice.pdf", ContentFile(PDF_BYTES + b"beta"), save=True)

    EmailLog.objects.create(invoice=invoice, recipient="alice@example.com", subject="Invoice", status="sent")
    InvoiceAccessToken.objects.create(invoice=invoice, prefix="acc-alpha", secret="s" * 32)
    ParticipantOnboardingToken.objects.create(
        participant=alice, prefix="onb-alpha", secret="o" * 32,
        expires_at=timezone.now() + timedelta(days=30),
    )
    charge = Charge.objects.create(
        zev=alpha, description="Postage", amount_chf=Decimal("30.00"), charge_date=date(2026, 1, 15),
        allocation=ChargeAllocation.SELECTED_PARTICIPANTS,
    )
    charge.participants.set([alice])
    ImportLog.objects.create(zev=alpha, imported_by=owner, source="csv", filename="alpha.csv", rows_total=3)
    bank_import = BankImport.objects.create(
        zev=alpha, file_name="camt.xml", file_sha256="c" * 64, created_by=owner,
    )
    BankTransaction.objects.filter(zev=alpha).update(bank_import=bank_import)
    # A reversal points at the credit it took back: a link within the table.
    returned, reversal = (
        BankTransaction.objects.create(
            zev=alpha, bank_import=bank_import, dedupe_key=key * 64, amount=Decimal("9.00"), currency="CHF",
            is_reversal=reverses, booked_on=date(2026, 3, 3), status=status, resolved_by=owner,
        )
        for key, reverses, status in (("d", False, "reversed"), ("e", True, "booked"))
    )
    BankTransaction.objects.filter(pk=reversal.pk).update(reverses=returned)
    ContractIssue.objects.create(
        zev=alpha, participant=alice, version=1, document_number="C-ALPHA-1", language="de",
        context_hash="a" * 64, pdf=b"%PDF-contract-bytes", issued_by=owner,
    )
    record_audit_event(
        action_category=AuditActionCategory.INVOICE, action_type="invoice.sent",
        target_type="invoices.Invoice", target=invoice, target_id=str(invoice.pk),
        summary="Alpha invoice sent.", user=owner, zev=alpha,
    )

    # Instance-wide rows.
    # Rates may not overlap and migrations seed the current one, so use a closed
    # range far in the past.
    VatRate.objects.create(rate=Decimal("0.0650"), valid_from=date(1999, 1, 1), valid_to=date(1999, 12, 31))
    FeatureFlag.objects.get_or_create(name="bk-flag", defaults={"description": "test", "enabled": True})
    OAuthProvider.objects.create(
        name="idp", display_name="IdP", client_id="cid", client_secret="plaintext-client-secret",
        authorization_url="https://idp.test/auth", token_url="https://idp.test/token",
        userinfo_url="https://idp.test/userinfo", redirect_url="https://app.test/cb",
    )
    source = DynamicTariffSource.objects.create(
        label="Grid", url="https://prices.test/v2", api_version="v1_0_5", tariff_type="grid", tariff_name="vario",
    )
    DynamicPricePoint.objects.create(
        source=source, valid_from="2026-01-01T00:00:00Z", valid_to="2026-01-01T00:15:00Z",
        price_chf_per_kwh=Decimal("0.21000"),
    )

    # Rows that outlive a deleted community: no ZEV, but they must survive a
    # restore of the instance.
    record_audit_event(
        action_category=AuditActionCategory.GOVERNANCE, action_type="settings.updated",
        target_type="accounts.AppSettings", summary="Instance-level change.", user=admin,
    )
    orphan = ContractIssue.objects.create(
        zev=beta, participant=Participant.objects.get(zev=beta, party__first_name="Alice"),
        version=1, document_number="C-ORPHAN-1", language="de", context_hash="b" * 64,
        pdf=b"%PDF-orphaned-contract", issued_by=admin,
    )
    ContractIssue.objects.filter(pk=orphan.pk).update(zev=None, participant=None)
    ImportLog.objects.create(zev=None, imported_by=admin, source="csv", filename="unscoped.csv")

    assert AuditEvent.objects.filter(zev__isnull=True).exists()
    return World(admin=admin, owner=owner, member=member, alpha=alpha, beta=beta, alpha_invoice=invoice)
