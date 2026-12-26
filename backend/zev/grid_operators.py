"""Suggest Swiss grid operators and tariff URLs from ElCom data.

``manage.py fetch_grid_operators`` refreshes the checked-in LINDAS fixture
each tariff year (TermsOfUse/Provide-the-Source). The setup wizard can use it even
when the SPARQL service is unavailable.

A postal code can suggest an operator, but the list can miss small or merged
utilities. Keep ``Zev.grid_operator`` editable and ``grid_operator_elcom_id``
nullable. ElCom's ``urltr`` values are supplied by operators and can go stale
(#691). Fetch and verify a suggested tariff URL before saving it.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent / "data" / "grid_operators.json"


@lru_cache(maxsize=1)
def load_grid_operators() -> dict:
    """The fixture as written by ``fetch_grid_operators``.

    Cached: the file is static for the life of the process, and this is read on
    every request that renders the operator picker.
    """
    with DATA_FILE.open(encoding="utf-8") as handle:
        return json.load(handle)


def grid_operator_ids() -> set[int]:
    """Every known ElCom operator id, for validating what a client sends."""
    return {operator["id"] for operator in load_grid_operators()["operators"]}


def grid_operators_for_postal_code(postal_code: str) -> list[dict]:
    """Operator suggestions for a postal code: empty, one, or a short list.

    Looked up against the checked-in fixture, not LINDAS — same reasoning as
    ``load_grid_operators``. An unrecognised or foreign postal code simply
    has no entry in the map and returns ``[]``, which is the correct outcome:
    the caller falls back to the full picker rather than treating it as an
    error.
    """
    postal_code = postal_code.strip()
    if not postal_code:
        return []
    data = load_grid_operators()
    ids = data.get("postal_codes", {}).get(postal_code, [])
    if not ids:
        return []
    by_id = {operator["id"]: operator for operator in data["operators"]}
    return [by_id[operator_id] for operator_id in ids if operator_id in by_id]
