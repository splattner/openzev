"""Shared request helpers for the metering import tests.

The CSV upload and preview endpoints were duplicated verbatim across
``test_import_csv`` and ``test_import_csv_characterization`` before being
consolidated here.
"""

from django.core.files.uploadedfile import SimpleUploadedFile


def upload_csv(client, name, content, **fields):
    """Exercise the normal kWh workflow unless the caller supplies its own confirmation."""
    fields.setdefault("source_unit", "interval_kwh")
    if "confirmation" not in fields:
        preview = preview_csv(client, name, content, **fields)
        if preview.status_code == 200 and "confirmation" in preview.data:
            fields["confirmation"] = preview.data["confirmation"]
    upload = SimpleUploadedFile(name, content, content_type="text/csv")
    return client.post(
        "/api/v1/metering/import/csv/", {"file": upload, **fields}, format="multipart"
    )


def preview_csv(client, name, content, **fields):
    """POST a CSV file to the preview endpoint, returning the response."""
    fields.setdefault("source_unit", "interval_kwh")
    upload = SimpleUploadedFile(name, content, content_type="text/csv")
    return client.post(
        "/api/v1/metering/import/preview-csv/", {"file": upload, **fields}, format="multipart"
    )


def detect_csv(client, name, content):
    """POST a file to the settings-detection endpoint, returning the response."""
    upload = SimpleUploadedFile(name, content, content_type="text/csv")
    return client.post("/api/v1/metering/import/detect-csv/", {"file": upload}, format="multipart")


def confirmed_import(file, user, **options):
    from .importers.csv_importer import import_csv, preview_csv

    options.setdefault("source_unit", "interval_kwh")
    preview = preview_csv(file, user, **options)
    return import_csv(file, user, confirmation=preview["confirmation"], **options).log
