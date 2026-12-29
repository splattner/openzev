"""The resource budget for both building and accepting a community archive."""

import re

from django.conf import settings

from config.ui_notices import UiNotice
from metering.importers.limits import MAX_UPLOAD_BYTES, exceeds_compression_ratio, reject_unsafe_member_path

from .schema import ArchiveError, DELIVERED_DOCUMENTS_DIR, INVOICE_PDFS_DIR, MEMBER_SECTIONS

MAX_TRANSFER_COMPRESSED_BYTES = MAX_UPLOAD_BYTES
MAX_TRANSFER_DECOMPRESSED_BYTES = settings.TRANSFER_MAX_DECOMPRESSED_MB * 1024 * 1024
MAX_TRANSFER_RATIO = 500
MAX_TRANSFER_MEMBERS = 500
# Monthly invoices for 20 households are 480 PDFs a year, counting inbox copies.
MAX_TRANSFER_PDFS = 2000
_PDF_MEMBER = re.compile(
    rf"(?:{DELIVERED_DOCUMENTS_DIR}/(?i:[0-9a-f]{{8}}-(?:[0-9a-f]{{4}}-){{3}}[0-9a-f]{{12}})"
    rf"|{INVOICE_PDFS_DIR}/[\w.-]+-[0-9a-f]{{8}})\.pdf"
)


def _limit(message, reason, limit):
    return ArchiveError(UiNotice.of("transfer_archive_limit", message, reason=reason, limit=limit))


def check_compressed_size(size, *, exporting=False):
    # The proxy limits the entire multipart body.
    if size > MAX_TRANSFER_COMPRESSED_BYTES - (64 * 1024 if exporting else 0):
        raise _limit("Archive too large. Upload limit: {limit} MiB.", "compressed_mb", MAX_TRANSFER_COMPRESSED_BYTES // 1024**2)


def check_expanded_size(size):
    if size > MAX_TRANSFER_DECOMPRESSED_BYTES:
        raise _limit(
            "Archive too large when decompressed. Limit: {limit} MiB.", "expanded_mb", MAX_TRANSFER_DECOMPRESSED_BYTES // 1024**2,
        )


def check_member_counts(other, pdfs):
    if other > MAX_TRANSFER_MEMBERS:
        raise _limit("Archive has too many members. Limit excluding PDFs: {limit}.", "members", MAX_TRANSFER_MEMBERS)
    if pdfs > MAX_TRANSFER_PDFS:
        raise _limit("Archive has too many PDF files. Limit: {limit}.", "pdfs", MAX_TRANSFER_PDFS)


def check_member_ratio(info):
    if exceeds_compression_ratio(info, MAX_TRANSFER_RATIO):
        section = MEMBER_SECTIONS.get(info.filename.rpartition("/")[0] or info.filename)
        raise ArchiveError(UiNotice.of(
            "transfer_archive_limit", "{member} has a suspicious compression ratio. Limit: {limit}:1.",
            reason="compression_ratio", limit=MAX_TRANSFER_RATIO, member=info.filename, section=section,
        ))


def check_archive_members(archive):
    infos = archive.infolist()
    if len(infos) > MAX_TRANSFER_MEMBERS + MAX_TRANSFER_PDFS:
        raise _limit("Archive has too many members. Limit: {limit}.", "total", MAX_TRANSFER_MEMBERS + MAX_TRANSFER_PDFS)
    check_expanded_size(sum(info.file_size for info in infos))
    pdfs = other = 0
    for info in infos:
        reject_unsafe_member_path(info.filename, error_cls=ArchiveError)
        check_member_ratio(info)
        # Legacy document IDs can be opaque. They can produce PDFs on import,
        # but only well-formed document names are exempt from the general cap.
        document = _PDF_MEMBER.fullmatch(info.filename)
        if not document:
            other += 1
        if document or (info.filename.startswith(f"{DELIVERED_DOCUMENTS_DIR}/") and info.filename.endswith(".pdf")):
            pdfs += 1
    check_member_counts(other, pdfs)
