"""Structured Swiss QR-bill references, allocated inside the billing transaction."""

import re
import secrets
import sqlite3

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from stdnum import iban, iso11649
from stdnum.ch import esr
from stdnum.iso7064 import mod_97_10

from zev.iban import normalize_iban


def payment_address_error(name: str, street: str, postal_code: str, city: str) -> tuple[str, int | None] | None:
    """Return the first missing field or its exceeded QR-bill limit."""
    for field, value, limit in (("name", name, 70), ("street", street, 70),
                                ("postal_code", postal_code, 16), ("city", city, 35)):
        if not value.strip():
            return field, None
        if len(value.strip()) > limit:
            return field, limit
    return None


def reference_scheme(account: str, scor_enabled: bool) -> str:
    account = normalize_iban(account) if isinstance(account, str) else ""
    if not re.fullmatch(r"(CH|LI)[0-9]{7}[A-Z0-9]{12}", account) or not iban.is_valid(account):
        return "NON"
    if 30000 <= int(account[4:9]) <= 31999:
        return "QRR"
    return "SCOR" if scor_enabled else "NON"


_REFERENCE_CONSTRAINTS = {"unique_payment_reference_per_zev", "unique_reference_per_creditor_account"}
_MAX_REFERENCE_ATTEMPTS = 10


def _reference_collision(error: IntegrityError) -> bool:
    cause = error.__cause__
    if isinstance(cause, sqlite3.IntegrityError):
        from .models import Invoice

        # SQLite names the constraint's columns, not the constraint itself.
        meta = Invoice._meta
        expected = {
            "UNIQUE constraint failed: "
            + ", ".join(f"{meta.db_table}.{meta.get_field(name).column}" for name in constraint.fields)
            for constraint in meta.constraints if constraint.name in _REFERENCE_CONSTRAINTS
        }
        return cause.sqlite_errorname == "SQLITE_CONSTRAINT_UNIQUE" and str(cause) in expected
    return getattr(getattr(cause, "diag", None), "constraint_name", None) in _REFERENCE_CONSTRAINTS


def create_invoice_with_reference(*, zev, issuer, **fields):
    """Create an invoice with a reference unique on its creditor account."""
    from .models import Invoice

    account = normalize_iban(issuer["iban"])
    scheme = reference_scheme(account, zev.scor_enabled)
    if scheme == "NON":
        return Invoice.objects.create(zev=zev, issuer=issuer, **fields)

    issuer = {**issuer, "iban": account}
    for attempt in range(1, _MAX_REFERENCE_ATTEMPTS + 1):
        # An all-zero QRR body and checksum is not a valid ESR reference.
        body = f"{secrets.randbelow(10**20 - 1) + 1:020d}"
        if scheme == "QRR":
            body = (zev.qr_creditor_number or "000000") + body
            reference = body + esr.calc_check_digit(body)
        else:
            reference = "RF" + mod_97_10.calc_check_digits(body + "RF") + body
        try:
            with transaction.atomic():
                return Invoice.objects.create(
                    zev=zev, issuer=issuer, payment_iban=account,
                    reference_type=scheme, payment_reference=reference, **fields,
                )
        except IntegrityError as exc:
            if attempt == _MAX_REFERENCE_ATTEMPTS or not _reference_collision(exc):
                raise


def validate_reference(scheme: str, reference: str, account: str) -> None:
    if scheme == "NON" and not reference and not account:
        return
    if account == normalize_iban(account) and scheme == reference_scheme(account, True):
        if scheme == "QRR" and re.fullmatch(r"[0-9]{27}", reference) and esr.is_valid(reference):
            return
        if scheme == "SCOR" and re.fullmatch(r"RF[0-9]{2}[A-Z0-9]{1,21}", reference) and iso11649.is_valid(reference):
            return
    raise ValidationError({"payment_reference": "Invalid payment reference for this creditor account."})
