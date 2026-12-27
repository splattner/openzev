import pytest
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.test import override_settings

from config.http import content_disposition, private_response_cache, sanitize_filename


@pytest.mark.parametrize("path", ["/api/v1/public/file/", "/admin/report/", "/media/document.pdf"])
def test_private_headers_leave_stream_unread(rf, path):
    started = False

    def chunks():
        nonlocal started
        started = True
        yield b"data"

    response = StreamingHttpResponse(chunks(), headers={
        "Cache-Control": "public, max-age=86400, s-maxage=3600, immutable, must-understand",
        "Expires": "Fri, 01 Jan 2100 00:00:00 GMT",
        "CDN-Cache-Control": "max-age=3600",
        "Surrogate-Control": "max-age=3600",
        "X-Accel-Expires": "3600",
        "Vary": "Cookie, Origin",
    })
    request = rf.get(path, SCRIPT_NAME="/mounted")
    result = private_response_cache(lambda _: response)(request)

    assert result is response
    assert not started
    assert result["Cache-Control"] == "private, no-store"
    assert not {"Expires", "CDN-Cache-Control", "Surrogate-Control", "X-Accel-Expires"}.intersection(result.headers)
    assert result["Vary"] == "Cookie, Origin"
    assert b"".join(result.streaming_content) == b"data"


@pytest.mark.parametrize("path", ["/assets/index-12345678.js", "/api-docs/index.html"])
def test_unrelated_cache_policy_is_unchanged(rf, path):
    policy = "public, max-age=31536000, immutable"
    response = HttpResponse(headers={"Cache-Control": policy})
    result = private_response_cache(lambda _: response)(rf.get(path))
    assert result["Cache-Control"] == policy


@pytest.mark.parametrize("path", ["/api/v1/auth/token/", "/api", "/admin", "/media"])
@override_settings(SECURE_SSL_REDIRECT=True)
def test_private_policy_covers_redirects_before_dispatch(client, path):
    redirect = client.get(path)
    assert redirect.status_code == 301
    assert redirect["Cache-Control"] == "private, no-store"


def test_private_policy_covers_unmatched_routes(client):
    missing = client.get("/api/missing/", secure=True)
    assert missing.status_code == 404
    assert missing["Cache-Control"] == "private, no-store"


class TestContentDisposition:
    def test_attachment_ascii(self):
        assert content_disposition("attachment", "invoices-2026-01-01.zip") == (
            'attachment; filename="invoices-2026-01-01.zip"'
        )

    def test_quote_in_filename_is_escaped(self):
        header = content_disposition("attachment", 'contract_"Muster".pdf')
        assert header == 'attachment; filename="contract_\\"Muster\\".pdf"'

    def test_non_ascii_gets_rfc5987_fallback(self):
        header = content_disposition("attachment", "Verträge-Müller.pdf")
        assert "filename*=" in header
        assert "filename*=utf-8''Vertr%C3%A4ge-M%C3%BCller.pdf" in header

    def test_unknown_disposition_raises(self):
        with pytest.raises(ValueError):
            content_disposition("Attachment", "x.pdf")

    @pytest.mark.parametrize("filename", ['contract_Mu\r\nller.pdf', 'INV\x00\t\x7f-2026.pdf'])
    def test_control_characters_do_not_break_download_headers(self, filename):
        response = HttpResponse()
        response["Content-Disposition"] = content_disposition("attachment", filename)
        assert all(ord(char) >= 32 and ord(char) != 127 for char in response["Content-Disposition"])

    def test_file_response_sanitizes_before_constructing_its_automatic_header(self):
        import io

        file = io.BytesIO(b"%PDF")
        file.name = "legacy\r\nname.pdf"
        response = FileResponse(file, filename=sanitize_filename(file.name))
        assert response["Content-Disposition"] == 'inline; filename="legacyname.pdf"'

    def test_filename_made_only_of_controls_has_a_usable_fallback(self):
        assert sanitize_filename("\r\n\x00") == "download"

    def test_path_separators_cannot_escape_an_archive_entry_or_download_name(self):
        assert sanitize_filename("../INV\\x-1.pdf") == ".._INV_x-1.pdf"
