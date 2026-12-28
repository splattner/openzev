"""Validate one operator upload before writing anything to inbox storage."""

import logging
from pathlib import Path
import signal
import socket
import subprocess
import sys
from time import monotonic

from django.conf import settings
from rest_framework.exceptions import APIException, ValidationError

from config.logging import Event

logger = logging.getLogger(__name__)


class ValidationUnavailable(APIException):
    status_code = 503
    default_detail = {
        "code": "inbox_check_unavailable",
        "detail": "The document could not be checked. Try again later.",
    }


def _reject(code, detail):
    # Keep the original DRF field list for clients that predate coded errors.
    raise ValidationError({"file": [detail], "code": code, "detail": detail})


def _unavailable(zev_id, code, error=None):
    logger.error(Event.INBOX_CHECK_FAILED, extra={
        "zev_id": zev_id, "error_code": code, "exception_class": type(error) if error else None,
    })
    raise ValidationUnavailable() from None


def _check_structure(body, zev_id):
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", Path(__file__).with_name("pdf_check.py")],
            input=body, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={}, timeout=6,
        )
    except subprocess.TimeoutExpired as exc:
        _unavailable(zev_id, "pdf_checker_timeout", exc)
    except OSError as exc:
        _unavailable(zev_id, "pdf_checker_failed", exc)
    # Exit protocol of the isolated pdf_check.py script. Unexpected exits
    # (including SIGKILL) mean the check was unavailable.
    if result.returncode == 3:
        _reject("inbox_pdf_invalid", "Choose a readable PDF with the .pdf extension.")
    if result.returncode == 5:
        _reject("inbox_pdf_unsupported", "Export a static, unsigned PDF without encryption, forms or attachments.")
    if result.returncode in (4, -signal.SIGXCPU):
        _reject("inbox_pdf_limits", "Simplify the PDF or split it into files of at most 500 pages.")
    if result.returncode != 0:
        _unavailable(zev_id, "pdf_checker_failed")


def _scan(body, path, zev_id):
    """ClamD INSTREAM over a trusted local socket. Accept only one clean reply."""
    if not Path(path).is_absolute():
        _unavailable(zev_id, "pdf_scan_failed")
    deadline = monotonic() + 5

    def remaining():
        seconds = deadline - monotonic()
        if seconds <= 0:
            raise TimeoutError
        return seconds

    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as scanner:
            scanner.settimeout(remaining())
            scanner.connect(path)
            for part in (b"zINSTREAM\0" + len(body).to_bytes(4, "big"), body, bytes(4)):
                scanner.settimeout(remaining())
                scanner.sendall(part)
            reply = bytearray()
            while len(reply) < 1024:
                scanner.settimeout(remaining())
                chunk = scanner.recv(1024 - len(reply))
                if not chunk:
                    break
                reply.extend(chunk)
    except TimeoutError as exc:
        _unavailable(zev_id, "pdf_scan_timeout", exc)
    except (OSError, ValueError) as exc:
        _unavailable(zev_id, "pdf_scan_failed", exc)
    if reply.startswith(b"stream: ") and reply.endswith(b" FOUND\0"):
        logger.warning(Event.INBOX_SCAN_BLOCKED, extra={"zev_id": zev_id})
        _reject("inbox_pdf_blocked", "The security scan blocked this file. Choose another PDF.")
    if reply != b"stream: OK\0":
        _unavailable(zev_id, "pdf_scan_reply")


def validated_upload(upload, *, zev_id) -> bytes:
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
    _check_structure(body, zev_id)
    if settings.INBOX_CLAMD_SOCKET:
        _scan(body, settings.INBOX_CLAMD_SOCKET, zev_id)
    return body
