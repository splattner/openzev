"""Shared helpers for invoice tests.

These preserve the object shapes used by the legacy ``tests.py`` module while
newer tests gradually move to factories in ``testing.factories``.
"""

from datetime import date
from decimal import Decimal

from django.utils.html import strip_tags

from invoices.document_parties import build_issuer, build_recipient
from invoices.models import Invoice, InvoiceStatus
from invoices.payment_reference import create_invoice_with_reference
from testing import factories
from testing.camt import IBAN
from testing.helpers import make_user as make_user, create_managed_zev
from zev.models import Participant
from zev.parties import ensure_initial_roles


def pdf_text(markup):
    """Read rendered amounts across the currency and figure cells."""
    return " ".join(strip_tags(markup).split())


def make_zev(owner, name="Test ZEV"):
    return create_managed_zev(name=name, owner=owner, zev_type="vzev", invoice_prefix="T")


def make_participant(zev, user=None, first="Jane", last="Doe"):
    return Participant.objects.create(
        zev=zev,
        user=user,
        first_name=first,
        last_name=last,
        email=f"{first.lower()}@example.com",
        valid_from=date(2026, 1, 1),
    )


def make_invoice(zev, participant, inv_status=InvoiceStatus.DRAFT, period=None):
    # Numbers come from the ZEV sequence, never a hardcoded guess: regeneration
    # keeps the replaced draft until the new invoice commits, so a squatted
    # number would collide with the freshly issued one.
    return Invoice.objects.create(
        invoice_number=zev.next_invoice_number(),
        zev=zev,
        participant=participant,
        period_start=period[0] if period else date(2026, 1, 1),
        period_end=period[1] if period else date(2026, 1, 31),
        status=inv_status,
        total_chf=Decimal("42.00"),
    )


def payable_zev(owner=None, *, iban=IBAN, **settings):
    """A ZEV whose invoices carry payment references and a complete payment slip."""
    settings = {"name": "Sonnenhof", "bank_iban": iban, "scor_enabled": True, **settings}
    zev = factories.ZevFactory(owner=owner, **settings) if owner else factories.ZevFactory(**settings)
    issuer = factories.ParticipantFactory(
        zev=zev, first_name="Vera", last_name="Verwalter", address_line1="Hofweg 1", postal_code="3000", city="Bern",
    )
    ensure_initial_roles(zev, issuer.party, issuer.valid_from)
    return zev


def payable_participant(zev, first="Anna", last="Muster", **fields):
    fields = {"email": f"{first.lower()}@example.com", "address_line1": "Postweg 5", "postal_code": "3000",
              "city": "Bern", **fields}
    return factories.ParticipantFactory(zev=zev, first_name=first, last_name=last, **fields)


def issued_invoice(participant, total="100.00", *, status=InvoiceStatus.SENT, due_date=None, period=None):
    """An issued invoice with its party copies and payment reference, as billing leaves it."""
    zev = participant.zev
    start, end = period or (date(2026, 1, 1), date(2026, 1, 31))
    return create_invoice_with_reference(
        zev=zev, issuer=build_issuer(zev, end), recipient=build_recipient(participant), participant=participant,
        invoice_number=zev.next_invoice_number(), period_start=start, period_end=end, status=status,
        total_chf=Decimal(total), subtotal_chf=Decimal(total), due_date=due_date,
    )
