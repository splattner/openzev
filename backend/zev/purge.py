"""Permanently delete a disabled ZEV. Only an admin can request a purge.

The view requires the exact ZEV name. Purging takes no automatic backup.
Export the community or run ``openzev_backup`` first if recovery is needed.

Delete protected relations explicitly before deleting the ZEV. Credit
applications reference credits, which in turn reference invoices. Export
jobs also protect their ZEV. Django cascades to dependent rows, including
delivered documents, but keeps audit events, contract issues and backup
jobs with their ZEV reference cleared (``SET_NULL``).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from django.core.files.storage import default_storage
from django.db import transaction

from exports.models import ExportJob
from inbox.models import DeliveredDocument
from invoices.bank_balances import preserve_shared_balances
from invoices.models import Credit, CreditApplication, Invoice

from .models import Zev


class ZevPurgeError(Exception):
    """The ZEV must be disabled before it can be purged."""


@dataclass
class PurgeResult:
    zev_id: str
    zev_name: str
    deleted_counts: dict[str, int] = field(default_factory=dict)
    media_files_deleted: int = 0


def purge_zev(zev: Zev) -> PurgeResult:
    """Delete a disabled ZEV or raise :class:`ZevPurgeError` if it is active."""
    if zev.disabled_at is None:
        raise ZevPurgeError("Only a disabled ZEV can be purged. Disable it first.")

    zev_id = str(zev.pk)
    zev_name = zev.name

    # Collect file names while their rows exist. Delay storage cleanup until
    # the database deletes succeed so a failure leaves the files intact.
    invoice_pdfs = [
        name for name in
        Invoice.objects.filter(zev=zev).exclude(pdf_file="").values_list("pdf_file", flat=True)
        if name
    ]
    credit_pdfs = [
        name for name in
        Credit.objects.filter(zev=zev).exclude(pdf_file="").values_list("pdf_file", flat=True)
        if name
    ]
    # One stored file can back several rows (a broadcast upload), hence the set.
    inbox_files = {
        name for name in
        DeliveredDocument.objects.filter(zev=zev).exclude(file="").exclude(file__isnull=True)
        .values_list("file", flat=True)
        if name
    }
    export_files = [
        name for name in
        ExportJob.objects.filter(zev=zev).exclude(result_file="").values_list("result_file", flat=True)
        if name
    ]

    counts = {
        "export_jobs": ExportJob.objects.filter(zev=zev).count(),
        "delivered_documents": DeliveredDocument.objects.filter(zev=zev).count(),
        "invoices": Invoice.objects.filter(zev=zev).count(),
        "credit_applications": CreditApplication.objects.filter(credit__zev=zev).count(),
        "credits": Credit.objects.filter(zev=zev).count(),
        "bank_transactions": zev.bank_transactions.count(),
        "participants": zev.participants.count(),
        "metering_points": zev.metering_points.count(),
        "tariffs": zev.tariffs.count(),
    }

    with transaction.atomic():
        Zev.objects.select_for_update().get(pk=zev.pk)
        preserve_shared_balances(zev)
        # Delete protected rows in dependency order.
        ExportJob.objects.filter(zev=zev).delete()
        CreditApplication.objects.filter(credit__zev=zev).delete()
        Credit.objects.filter(zev=zev).delete()
        Invoice.objects.filter(zev=zev).delete()
        zev.delete()

    media_files_deleted = 0
    for name in (*invoice_pdfs, *credit_pdfs, *sorted(inbox_files), *export_files):
        default_storage.delete(name)
        media_files_deleted += 1

    return PurgeResult(
        zev_id=zev_id, zev_name=zev_name,
        deleted_counts=counts, media_files_deleted=media_files_deleted,
    )
