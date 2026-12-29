from django.core.files.uploadedfile import SimpleUploadedFile

from testing import camt
from testing.helpers import zev_manager

from ..bank_reconciliation import import_bank_file
from ..models import BankTransaction

IMPORTS = "/api/v1/invoices/bank-imports/"
TRANSACTIONS = "/api/v1/invoices/bank-transactions/"
Reason = BankTransaction.Reason
Status = BankTransaction.Status


def bank_file(zev, content, user=None, **kwargs):
    return import_bank_file(zev=zev, file_name="camt.xml", content=content, user=user or zev_manager(zev), **kwargs)


def transaction_of(zev, **filters):
    return BankTransaction.objects.get(zev=zev, **filters)


def returned(amount, *, booked="2026-03-12", **fields):
    """A file in which the bank takes a payment back."""
    return camt.notification(camt.entry(
        amount, camt.detail(amount, direction="DBIT", **fields), direction="DBIT", reversal=True, booked=booked,
    ))


def _single_payment_without_a_transaction_number():
    return camt.notification(camt.entry("150.00", camt.detail("150.00"), number="E-1"))


def _entry_of_the_day(*details):
    return camt.notification(camt.entry("150.00", *details, number="E-1", batch=2))


def upload(client, zev, content, name="camt.xml"):
    return client.post(IMPORTS, {"zev": str(zev.pk), "file": SimpleUploadedFile(name, content)}, format="multipart")
