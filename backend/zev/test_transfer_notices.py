"""Known archive failures and normal warnings have optional UI metadata."""

import csv
import zipfile
import zlib
from unittest.mock import Mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from drf_spectacular.generators import SchemaGenerator

from zev.transfer.importer import _Collector, _import_row_members, _import_supplementary_readings
from zev.transfer.schema import FORMAT_VERSION, READINGS_DIR, SUPPLEMENTARY_READINGS_DIR


@pytest.mark.django_db
def test_openapi_documents_archive_download_errors_and_source_reconnection():
    schema = SchemaGenerator().get_schema(public=True)

    def response_schema(responses, status):
        ref = responses[status]["content"]["application/json"]["schema"]["$ref"]
        return schema["components"]["schemas"][ref.split("/")[-1]]

    paths = schema["paths"]
    responses = paths["/api/v1/zev/zevs/{id}/export/"]["get"]["responses"]
    assert responses["200"]["content"]["application/zip"]["schema"]["format"] == "binary"
    error = response_schema(responses, "400")
    assert error["required"] == ["detail"]
    assert set(error["properties"]) == {"detail", "code", "params"}

    sources = "/api/v1/metering/supplementary/sources/"
    for suffix, method in [("", "post"), ("{id}/", "patch"), ("{id}/rotate-push-token/", "post")]:
        responses = paths[sources + suffix][method]["responses"]
        assert {"detail", "code", "metering_point"} <= response_schema(responses, "400")["properties"].keys()
    created = response_schema(paths[sources]["post"]["responses"], "201")
    assert "push_token" in created["properties"]
    assert "push_token" not in created.get("required", [])


@pytest.mark.django_db
def test_invalid_archive_has_a_code_without_requiring_a_language_header(admin_client):
    response = admin_client.post("/api/v1/zev/zevs/inspect-archive/", {
        "file": SimpleUploadedFile("invalid.zip", b"invalid", content_type="application/zip"),
    }, format="multipart")
    assert response.status_code == 400
    assert response.json() == {
        "detail": "The uploaded file is not a valid ZIP archive.",
        "diagnostic": {"code": "archive_invalid_zip", "params": {}},
    }


@pytest.mark.parametrize("supplementary", [False, True])
@pytest.mark.parametrize("error,code", [
    (zipfile.BadZipFile("Bad CRC"), "archive_corrupt"),
    (zlib.error("Bad deflate block"), "archive_corrupt"),
    (EOFError("Short read"), "archive_corrupt"),
    (UnicodeDecodeError("utf-8", b"\xff", 0, 1, "invalid"), "archive_csv_invalid"),
    (csv.Error("bad CSV"), "archive_csv_invalid"),
])
def test_archive_corruption_and_csv_failures_remain_distinct(error, code, supplementary):
    archive = Mock()
    directory = SUPPLEMENTARY_READINGS_DIR if supplementary else READINGS_DIR
    member = f"{directory}/meter.csv"
    archive.namelist.return_value = [member]
    archive.open.side_effect = error
    collector = _Collector()
    if supplementary:
        _import_supplementary_readings(archive, {}, collector, format_version=FORMAT_VERSION)
    else:
        _import_row_members(archive, directory, None, {}, collector, batch_id=None, format_version=11)
    failure = collector.errors[0]
    assert failure["diagnostics"] == {"__all__": [{"code": code, "params": {"member": member}}]}
    assert str(error) in failure["errors"]["__all__"][0]
