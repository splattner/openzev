"""Shared HTTP response policy and download helpers."""
from django.utils.http import content_disposition_header


def private_response_cache(get_response):
    """Protect the whole API, optional admin and development media, even before authentication."""

    def middleware(request):
        response = get_response(request)
        first_segment = request.path_info.lstrip("/").partition("/")[0]
        if first_segment in {"api", "admin", "media"}:
            # Merging could retain must-understand, which can override no-store.
            response["Cache-Control"] = "private, no-store"
            for header in ("Expires", "CDN-Cache-Control", "Surrogate-Control", "X-Accel-Expires"):
                del response[header]
        return response

    return middleware


def sanitize_filename(filename: str) -> str:
    """Strip control characters and path separators from a legacy or user-supplied file name."""
    cleaned = "".join("_" if char in "/\\" else char for char in filename if ord(char) >= 32 and ord(char) != 127)
    return cleaned or "download"


def content_disposition(disposition: str, filename: str) -> str:
    """Build an inline or attachment Content-Disposition header."""
    if disposition not in ("attachment", "inline"):
        raise ValueError(f"Unknown disposition {disposition!r}; expected 'attachment' or 'inline'.")
    filename = sanitize_filename(filename)
    return content_disposition_header(disposition == "attachment", filename)
