"""Bounded, ordered updates for the original credential upgrade. Writers are stopped."""

import hashlib

from accounts.credential_v1 import encrypt, keyring


def protect_field(rows, field, *, digest=False):
    # Materialize a page before updating it, including on SQLite, where
    # changing a table during iteration can return the same row twice.
    rows = rows.order_by("pk")
    if digest:
        rows = rows.only(field)
    ring = None
    page = rows
    while batch := list(page[:500]):
        if not digest and ring is None:
            ring = keyring()
        for row in batch:
            value = getattr(row, field)
            protected = hashlib.sha256(value.encode()).hexdigest() if digest else encrypt(row, value, ring)
            setattr(row, field, protected)
        rows.bulk_update(batch, [field])
        page = rows.filter(pk__gt=batch[-1].pk)
