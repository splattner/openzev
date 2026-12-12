"""Recognise locally rendered billing files without inspecting PDF content."""

from hashlib import sha256
from pathlib import PurePosixPath


def rendered_pdf_name(pk, body):
    # Only the local renderers write this prefix. Transfers assign invoice_
    # or credit_ names, and a refreshed snapshot cannot relabel old bytes.
    digest = sha256(pk.bytes)
    digest.update(body)
    return f"local_{digest.hexdigest()}.pdf"


def is_local_render(pk, name, body):
    # Storage may append a collision suffix when regenerating identical bytes.
    expected = rendered_pdf_name(pk, body)[:-4]
    path = PurePosixPath(name or "")
    return path.suffix == ".pdf" and (path.stem == expected or path.stem.startswith(expected + "_"))
