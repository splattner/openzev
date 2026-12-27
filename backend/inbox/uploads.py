"""Validate one operator upload before writing anything to inbox storage."""

from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic

from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError


class ValidationUnavailable(APIException):
    status_code = 503
    default_detail = {
        "code": "inbox_check_unavailable",
        "detail": "The document could not be checked. Try again later.",
    }


def _reject(code, detail):
    # Keep the original DRF field list for clients that predate coded errors.
    raise ValidationError({"file": [detail], "code": code, "detail": detail})


def _check_structure(body):
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", Path(__file__).with_name("pdf_check.py")],
            input=body, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={}, timeout=6,
        )
    except subprocess.TimeoutExpired:
        _reject("inbox_pdf_invalid", "Export a simpler, static PDF and try again.")
    except OSError:
        raise ValidationUnavailable() from None
    if result.returncode == 3 or result.returncode < 0:
        _reject("inbox_pdf_invalid", "Export a static PDF without encryption, forms or attachments.")
    if result.returncode != 0:
        raise ValidationUnavailable()


def _scan(body, path):
    """ClamD INSTREAM over a trusted local socket. Accept only one clean reply."""
    if not Path(path).is_absolute():
        raise ValidationUnavailable()
    deadline = monotonic() + 5
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as scanner:
            scanner.settimeout(5)
            scanner.connect(path)
            for part in (b"zINSTREAM\0" + len(body).to_bytes(4, "big"), body, bytes(4)):
                scanner.settimeout(max(0, deadline - monotonic()))
                scanner.sendall(part)
            reply = bytearray()
            while len(reply) < 1024:
                scanner.settimeout(max(0, deadline - monotonic()))
                chunk = scanner.recv(1024 - len(reply))
                if not chunk:
                    break
                reply.extend(chunk)
    except (OSError, ValueError):
        raise ValidationUnavailable() from None
    if reply.startswith(b"stream: ") and reply.endswith(b" FOUND\0"):
        _reject("inbox_pdf_blocked", "The security scan blocked this file. Choose another PDF.")
    if reply != b"stream: OK\0":
        raise ValidationUnavailable()


def validated_upload(upload) -> bytes:
    """Read once. The same bytes go to the checker, optional scanner and storage."""
    limit = settings.INBOX_MAX_UPLOAD_BYTES
    if upload.size > limit:
        _reject("inbox_pdf_too_large", "The file exceeds the server's upload limit.")
    if Path(upload.name).suffix.lower() != ".pdf":
        _reject("inbox_pdf_invalid", "Choose a file with the .pdf extension.")
    body = upload.read(limit + 1)
    if len(body) > limit:
        _reject("inbox_pdf_too_large", "The file exceeds the server's upload limit.")
    if not body or len(body) != upload.size or not body.startswith(b"%PDF-"):
        _reject("inbox_pdf_invalid", "Choose a valid, non-empty PDF.")
    _check_structure(body)
    if settings.INBOX_CLAMD_SOCKET:
        _scan(body, settings.INBOX_CLAMD_SOCKET)
    return body
