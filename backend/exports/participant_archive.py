"""Bounded ZIP writer for a single membership. All paths are constants or UUIDs."""

import csv
import hashlib
import io
import json
import zipfile
from contextlib import contextmanager
from pathlib import PurePosixPath

from django.core.serializers.json import DjangoJSONEncoder

from invoices.pdf_origin import is_local_render

from .exporters import ExportNotPossibleError

MAX_BYTES = 256 * 1024 * 1024  # Uncompressed, including all PDFs.
MAX_PDF_BYTES = 16 * 1024 * 1024
MAX_DOCUMENTS = 1_000
MAX_ROWS = 100_000


def size_limit():
    return ExportNotPossibleError("This export exceeds the size limit.", code="size_limit")


def _json(value):
    return json.dumps(value, cls=DjangoJSONEncoder, ensure_ascii=False).encode("utf-8")


class ParticipantArchive:
    def __init__(self, archive: zipfile.ZipFile, zev_id):
        self.archive = archive
        self.source_dirs = {
            "invoices": PurePosixPath("invoices/pdf"),
            "credits": PurePosixPath("invoices/credits"),
            "documents": PurePosixPath("inbox/documents") / str(zev_id),
        }
        self.remaining = MAX_BYTES
        self.counts = {}
        self.omissions = []
        self.redactions = []
        self.documents = 0

    def redact(self, section, pk, field, reason):
        if len(self.redactions) >= MAX_ROWS:
            raise size_limit()
        self.redactions.append({"section": section, "id": pk, "field": field, "reason": reason})

    @contextmanager
    def member(self, path):
        with self.archive.open(path, "w") as target:
            def write(data):
                self.remaining -= len(data)
                if self.remaining < 0:
                    raise size_limit()
                target.write(data)

            yield write

    def json(self, name, data):
        with self.member(f"{name}.json") as write:
            write(_json(data))

    def table(self, name, rows):
        count = 0
        with self.member(f"{name}.json") as write:
            write(b"[")
            for count, row in enumerate(rows, 1):
                if count > MAX_ROWS:
                    raise size_limit()
                if count > 1:
                    write(b",\n")
                write(_json(row))
            write(b"]")
        self.counts[name] = count

    def readings(self, columns, rows):
        # Only UUIDs, timestamps, numeric and coded measurement values here.
        # Never put free-text meter identifiers or customer names in a CSV.
        count = 0
        with self.member("readings.csv") as write:
            line = io.StringIO()
            writer = csv.writer(line)
            writer.writerow(columns)
            write(line.getvalue().encode())
            for count, row in enumerate(rows, 1):
                line.seek(0)
                line.truncate()
                writer.writerow(row)
                write(line.getvalue().encode())
        self.counts["readings"] = count

    def pdf(self, folder, pk, *, file=None, body=None, digest="", withhold=None):
        """Copy one original or return null and explain the absence in the manifest."""
        self.documents += 1
        if self.documents > MAX_DOCUMENTS:
            raise size_limit()
        path = f"{folder}/{pk}.pdf"
        reason = withhold
        if not reason and file:
            # Neither an unsafe imported storage name nor an unexpected file
            # location may turn the ZIP into a reader for unrelated media.
            source_path = PurePosixPath(file.name)
            if "\\" in file.name or ".." in source_path.parts or not source_path.is_relative_to(self.source_dirs[folder]):
                reason = "invalid"
            elif source_path.parent != self.source_dirs[folder]:
                reason = "unverified_origin"
            else:
                try:
                    with file.open("rb") as source:
                        body = source.read(MAX_PDF_BYTES + 1)
                except (OSError, ValueError):
                    reason = "unavailable"
        if not reason:
            if not body:
                reason = "missing"
            elif len(body) > MAX_PDF_BYTES:
                reason = "too_large"
            elif not body.startswith(b"%PDF-") or (digest and hashlib.sha256(body).hexdigest() != digest):
                reason = "invalid"
            elif folder in ("invoices", "credits") and not is_local_render(pk, file.name, body):
                reason = "unverified_origin"

        if reason:
            self.omissions.append({"file": path, "reason": reason})
            return None
        with self.member(path) as write:
            write(body)
        return path
