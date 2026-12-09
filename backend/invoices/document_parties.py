"""Who an invoice is from and to, copied onto the invoice (#761).

Amounts, prices and the VAT rate have always been copied onto ``Invoice`` /
``InvoiceItem`` when an invoice is generated. The issuer (name, address, IBAN,
VAT number) and the recipient's address were not: the PDF read them live, so
re-rendering a sent invoice showed whoever owned the ZEV *now*, their IBAN and
the participant's *current* address.

``Invoice.issuer`` and ``Invoice.recipient`` hold that copy. It is written when
the invoice is generated, refreshed on every render while the invoice is a
draft, written a last time on approval, and never touched again — so an
approved, sent, paid or cancelled invoice always renders the same document.
The PDF reads only the copy (``invoices.pdf``). The issuer is whoever held the
issuer role on the invoice's ``period_end`` (``zev.parties.issuer_on``).

Schema (both plain JSON objects, every value a string unless noted):

``issuer``
    ``party`` (UUID or ``""``), ``kind``, ``organisation_name``,
    ``name_addition``, ``name``, ``name_lines`` (list of strings),
    ``address_line1``, ``address_line2``, ``postal_code``, ``city``, ``email``,
    ``phone``, ``iban``, ``bank_name``, ``vat_number``, ``zev_name``, and
    ``from_participant`` (bool: whether the issuer is a party on record,
    rather than the ZEV name alone).
``recipient``
    ``party``, ``kind``, ``organisation_name``, ``name_addition``, ``name``,
    ``name_lines``, ``title``, ``first_name``, ``last_name``,
    ``address_line1``, ``address_line2``, ``postal_code``, ``city``, ``email``.

A copy written before parties existed lacks the party keys; they read as empty.
"""

from __future__ import annotations

from datetime import date

from django.db.models import Q

from .models import Invoice, InvoiceStatus
from .payment_reference import reference_scheme


def _text(value) -> str:
    return (value or "").strip() if isinstance(value, str) else ("" if value is None else str(value))


def issuer_party(zev, day: date):
    """The party the issuer block is taken from: the issuer on ``day``."""
    from zev.parties import issuer_on

    return issuer_on(zev, day)


def _party_keys(party) -> dict:
    return {
        "party": str(party.pk) if party is not None else "",
        "kind": _text(getattr(party, "kind", "")),
        "organisation_name": _text(getattr(party, "organisation_name", "")),
        "name_addition": _text(getattr(party, "name_addition", "")),
    }


def party_block(party) -> dict:
    """Name, contact and address of ``party`` — the keys an issuer and a
    representative share."""
    return {
        **_party_keys(party),
        "name": _text(party.display_name),
        "name_lines": [_text(line) for line in party.name_lines],
        "address_line1": _text(party.address_line1),
        "address_line2": _text(party.address_line2),
        "postal_code": _text(party.postal_code),
        "city": _text(party.city),
        "email": _text(party.email),
        "phone": _text(party.phone),
    }


def build_issuer(zev, day: date) -> dict:
    """The issuer block for a document of ``zev`` dated ``day``, from today's
    data. Without an issuer on that day, the ZEV's name alone."""
    party = issuer_party(zev, day)
    if party is not None:
        block = party_block(party)
    else:
        name = _text(zev.name)
        block = {
            **_party_keys(None), "name": name, "name_lines": [name],
            **dict.fromkeys(("address_line1", "address_line2", "postal_code", "city", "email", "phone"), ""),
        }
    return {
        **block,
        "iban": _text(zev.bank_iban),
        "bank_name": _text(zev.bank_name),
        "vat_number": _text(zev.vat_number),
        "zev_name": _text(zev.name),
        "from_participant": party is not None,
    }


def build_representative(zev, day: date) -> dict | None:
    """The representative toward the grid operator on ``day``, or ``None``."""
    from zev.parties import representative_on

    party = representative_on(zev, day)
    return party_block(party) if party is not None else None


def build_recipient(participant) -> dict:
    """The recipient block for an invoice billed to ``participant``."""
    party = participant.party
    return {
        **_party_keys(party),
        "name": _text(party.display_name),
        "name_lines": [_text(line) for line in party.name_lines],
        "title": _text(participant.title),
        "first_name": _text(participant.first_name),
        "last_name": _text(participant.last_name),
        "address_line1": _text(participant.address_line1),
        "address_line2": _text(participant.address_line2),
        "postal_code": _text(participant.postal_code),
        "city": _text(participant.city),
        "email": _text(participant.email),
    }


def kept_account(invoice, live_iban: str) -> str | None:
    """Return the original account when a draft cannot switch to the current IBAN."""
    if invoice.reference_type != "NON":
        return invoice.payment_iban
    previous = (invoice.issuer or {}).get("iban") or ""
    if reference_scheme(live_iban, False) == "QRR" and reference_scheme(previous, True) == "SCOR":
        return previous
    return None


def build_copy(invoice) -> dict:
    """Refresh the parties while preserving the bank account bound to a structured reference."""
    issuer = build_issuer(invoice.zev, invoice.period_end)
    kept = kept_account(invoice, issuer["iban"])
    if kept is not None:
        issuer["iban"] = kept
        issuer["bank_name"] = (invoice.issuer or {}).get("bank_name", "")
    return {
        "issuer": issuer,
        "recipient": build_recipient(invoice.participant),
    }


def copy_for_render(invoice) -> tuple[dict, dict]:
    """The issuer and recipient to render ``invoice`` with.

    A draft gets a fresh copy, stored with a conditional ``UPDATE`` that only
    matches while the row is still a draft: an approval that lands while this
    render runs keeps its own copy, which is then read back. Any other status
    renders its stored copy as is; one that has none (an invoice from before
    the copy existed, or created without it) gets one built now and stored, the
    best that is still available.
    """
    stored_issuer, stored_recipient = invoice.issuer or {}, invoice.recipient or {}
    if invoice.status != InvoiceStatus.DRAFT and stored_issuer and stored_recipient:
        return stored_issuer, stored_recipient

    fresh = build_copy(invoice)
    if invoice.pk is None:
        invoice.issuer, invoice.recipient = fresh["issuer"], fresh["recipient"]
        return invoice.issuer, invoice.recipient

    rows = Invoice.objects.filter(pk=invoice.pk)
    if invoice.status == InvoiceStatus.DRAFT:
        updated = rows.filter(status=InvoiceStatus.DRAFT).update(**fresh)
    else:
        updated = rows.filter(Q(issuer={}) | Q(recipient={})).update(**fresh)
    if updated:
        invoice.issuer, invoice.recipient = fresh["issuer"], fresh["recipient"]
    else:
        current = rows.values("issuer", "recipient").first()
        if current and current["issuer"] and current["recipient"]:
            invoice.issuer, invoice.recipient = current["issuer"], current["recipient"]
        else:
            invoice.issuer, invoice.recipient = fresh["issuer"], fresh["recipient"]
    return invoice.issuer, invoice.recipient


class FrozenView:
    """A live object with some attributes answered from the copy instead.

    Templates written against the live models (``participant.address_line1``,
    ``zev.vat_number``, operators' custom PDF templates among them) keep
    working, but the fields the copy holds come from the copy. Anything else —
    a method, a related object — falls through to the live object.
    """

    def __init__(self, live, values: dict):
        self._live = live
        self._values = values

    def __getattr__(self, name):
        values = self.__dict__.get("_values", {})
        if name in values:
            return values[name]
        return getattr(self.__dict__["_live"], name)

    def __str__(self):
        return str(self._live)


class IssuerView:
    """The issuer copy shaped like the participant row it used to be read from,
    so ``owner_participant.full_name`` / ``.address_line1`` keep rendering."""

    def __init__(self, issuer: dict):
        self._issuer = issuer

    def __getattr__(self, name):
        issuer = self.__dict__["_issuer"]
        if name == "full_name":
            return issuer.get("name", "")
        if name in issuer:
            return issuer[name]
        raise AttributeError(name)

    def __str__(self):
        return self._issuer.get("name", "")


class OwnerAlias:
    """What ``zev.owner`` resolves to in templates now that a ZEV has no owner
    account (#761): the issuer. ``get_full_name`` and ``email`` are the
    issuer's, ``username`` is empty."""

    username = ""

    def __init__(self, issuer: dict):
        self._issuer = issuer

    def get_full_name(self):
        return self._issuer.get("name", "")

    @property
    def email(self):
        return self._issuer.get("email", "")

    def __str__(self):
        return self.get_full_name()


def template_parties(invoice, issuer: dict, recipient: dict) -> dict:
    """The template variables that come from the copy.

    ``issuer`` / ``recipient`` are the new names. ``owner_participant``,
    ``participant`` and ``zev`` keep their old meaning for existing templates,
    answered from the copy where it has the field.
    """
    return {
        "issuer": issuer,
        "recipient": recipient,
        "representative": build_representative(invoice.zev, invoice.period_end),
        "owner_participant": IssuerView(issuer) if issuer.get("from_participant") else None,
        "participant": FrozenView(invoice.participant, {
            "full_name": recipient.get("name", ""),
            "display_name": recipient.get("name", ""),
            **{key: recipient[key] for key in (
                "title", "first_name", "last_name", "address_line1", "address_line2",
                "postal_code", "city", "email", "kind", "organisation_name", "name_addition",
                "name_lines",
            ) if key in recipient},
        }),
        "zev": FrozenView(invoice.zev, {
            "name": issuer.get("zev_name", ""),
            "vat_number": issuer.get("vat_number", ""),
            "bank_iban": issuer.get("iban", ""),
            "bank_name": issuer.get("bank_name", ""),
            "owner": OwnerAlias(issuer),
        }),
    }


def issuer_context(zev, day: date) -> dict:
    """``issuer``, ``representative``, ``zev`` and the deprecated
    ``owner_participant`` for a live-rendered document of ``zev`` dated ``day``
    (contract, annual statement). ``zev`` is the live ZEV, except that the
    deprecated ``zev.owner`` answers with the issuer."""
    issuer = build_issuer(zev, day)
    return {
        "zev": FrozenView(zev, {"owner": OwnerAlias(issuer)}),
        "issuer": issuer,
        "representative": build_representative(zev, day),
        "owner_participant": IssuerView(issuer) if issuer["from_participant"] else None,
    }
