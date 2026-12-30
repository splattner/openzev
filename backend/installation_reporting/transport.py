"""One pinned HTTPS request to the collector (spec §5.6, ADR 0055).

Returns a status and body code, never raises for anything the network does, and
never logs or returns what was sent or received.
"""

import http.client
import json
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass

from config.net import ProxyRequiredError, PublicHostError, build_pinned_opener, resolve_destination

TIMEOUT_S = 5
MAX_RESPONSE_BYTES = 1024
USER_AGENT = "openzev-installation-reporting/1"


@dataclass(frozen=True)
class Result:
    status: int | None = None
    code: str | None = None
    error: str = ""  # Set only when no usable HTTP response arrived.
    retry_after: int | None = None


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)


def _body_code(response) -> str | None:
    raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        return None
    try:
        body = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if isinstance(body, dict) and set(body) == {"code"} and isinstance(body["code"], str):
        return body["code"]
    return None


def _retry_after(headers) -> int | None:
    value = (headers.get("Retry-After") or "").strip()
    return int(value) if value.isascii() and value.isdigit() and len(value) < 10 else None


def send(method: str, url: str, credential: str, body: bytes | None = None) -> Result:
    headers = {"Authorization": f"Bearer {credential}", "User-Agent": USER_AGENT}
    if body is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        request.destination = resolve_destination(url, allowed_schemes=frozenset({"https"}))
        with build_pinned_opener(_NoRedirects).open(request, timeout=TIMEOUT_S) as response:
            return Result(status=response.status, code=_body_code(response))
    except urllib.error.HTTPError as exc:
        with exc:
            if 300 <= exc.code < 400:
                return Result(error="redirect")
            try:
                code = _body_code(exc)
            except (OSError, http.client.HTTPException):
                code = None
            return Result(status=exc.code, code=code, retry_after=_retry_after(exc.headers))
    except PublicHostError:
        return Result(error="network")
    except ProxyRequiredError:
        return Result(error="proxy_required")
    except (OSError, http.client.HTTPException) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError):
            return Result(error="timeout")
        if isinstance(reason, ssl.SSLError):
            return Result(error="tls")
        return Result(error="network")
