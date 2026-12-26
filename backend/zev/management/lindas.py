"""Shared LINDAS query for the offline ElCom fixture refresh commands."""

import json
import urllib.error
import urllib.parse
import urllib.request

from django.core.management.base import CommandError

SPARQL_ENDPOINT = "https://lindas.admin.ch/query"
CUBE = "https://energy.ld.admin.ch/elcom/electricityprice"
LICENCE = "https://ld.admin.ch/vocabulary/TermsOfUse/Provide-the-Source"
REQUEST_TIMEOUT_SECONDS = 120


def query_lindas(query: str) -> list[dict]:
    request = urllib.request.Request(
        SPARQL_ENDPOINT,
        data=urllib.parse.urlencode({"query": query}).encode("utf-8"),
        headers={
            "Accept": "application/sparql-results+json",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            payload = json.load(response)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise CommandError(f"Querying {SPARQL_ENDPOINT} failed: {exc}") from exc
    return payload["results"]["bindings"]
