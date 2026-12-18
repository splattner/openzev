"""Network safety helpers for admin/user-configured outbound URLs."""
from __future__ import annotations

import ipaddress
import socket
import urllib.error
import urllib.parse
import urllib.request
from contextlib import ExitStack
from dataclasses import dataclass
from time import monotonic


class PublicHostError(ValueError):
    def __init__(self, message: str, *, reason: str = "not_public"):
        super().__init__(message)
        # "invalid_url" | "unresolved" | "not_public" — callers branch on this, not on the text.
        self.reason = reason


class ProxyRequiredError(urllib.error.URLError):
    """The configured proxy policy does not permit a direct connection."""


@dataclass(frozen=True)
class ResolvedHost:
    host: str
    port: int
    addresses: tuple[tuple[int, int, int, str, tuple], ...]

    def connect(self, address, timeout, source_address=None) -> socket.socket:
        """Share a TCP connect budget across the checked addresses in resolver order."""
        host, port = address
        if host.lower() != self.host.lower() or port != self.port:
            raise OSError("HTTP destination differs from the validated URL.")
        if type(timeout) not in (int, float) or not 0 < timeout < float("inf"):
            raise OSError("A finite positive timeout is required.")

        deadline = monotonic() + timeout
        last_error = OSError("No checked addresses available.")
        for index, (family, socktype, proto, _, sockaddr) in enumerate(self.addresses):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError("Connection timed out.")
            try:
                with ExitStack() as cleanup:
                    sock = socket.socket(family, socktype, proto)
                    cleanup.callback(sock.close)
                    # Reserve time for fallback, carrying unused time to the next attempt.
                    sock.settimeout(remaining / (len(self.addresses) - index))
                    if source_address:
                        sock.bind(source_address)
                    sock.connect(sockaddr)
                    sock.settimeout(timeout)  # TLS and reads retain the caller's timeout.
                    cleanup.pop_all()
                    return sock
            except OSError as exc:
                last_error = exc
        raise last_error


def resolve_destination(
    url: str, *, allowed_schemes=frozenset({"http", "https"}), allow_private: bool = False
) -> ResolvedHost:
    """Resolve once and require every address to be public unless explicitly allowed."""
    # urlsplit's hostname/port properties can themselves raise for malformed URLs.
    try:
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname
        port = parsed.port
    except ValueError as exc:
        raise PublicHostError("The URL is invalid.", reason="invalid_url") from exc
    if parsed.scheme not in allowed_schemes:
        raise PublicHostError(f"Unsupported URL scheme: {parsed.scheme or '(missing)'}", reason="invalid_url")
    if not host:
        raise PublicHostError("The URL has no host name.", reason="invalid_url")
    if port is None:
        port = 443 if parsed.scheme == "https" else 80
    try:
        addresses = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except UnicodeError as exc:  # e.g. a DNS label over 63 characters
        raise PublicHostError("The URL has an invalid host name.", reason="invalid_url") from exc
    except socket.gaierror as exc:
        raise PublicHostError(f"Host could not be resolved: {host}", reason="unresolved") from exc
    if not addresses:
        raise PublicHostError(f"Host could not be resolved: {host}", reason="unresolved")
    if not allow_private:
        for _family, _type, _proto, _canonname, sockaddr in addresses:
            address = ipaddress.ip_address(sockaddr[0])
            # Some multicast scopes count as global, so refuse them explicitly.
            if not address.is_global or address.is_multicast:
                raise PublicHostError("Host does not resolve to a public address.")
    return ResolvedHost(host, port, tuple(addresses))


class _PinnedHandler(urllib.request.HTTPSHandler, urllib.request.HTTPHandler):
    """Keep urllib's Host header and HTTPSConnection's verified TLS hostname."""

    def do_open(self, http_class, req, **kwargs):
        destination = getattr(req, "destination", None)
        if not isinstance(destination, ResolvedHost):
            raise urllib.error.URLError("Missing checked HTTP destination.")

        # A proxy can resolve the hostname independently. Require an explicit bypass for this hop.
        proxies = urllib.request.getproxies()
        proxy = proxies.get(req.type) or proxies.get("all")
        if proxy and not urllib.request.proxy_bypass_environment(req.host, proxies):
            raise ProxyRequiredError("This request requires a direct connection. Check NO_PROXY.")

        def connection(host, **options):
            conn = http_class(host, **options)
            # http.client provides a per-instance socket factory. Fail closed
            # if that hook disappears rather than falling back to a DNS lookup.
            if not hasattr(conn, "_create_connection"):
                raise urllib.error.URLError("HTTP connection pinning is unavailable.")
            conn._create_connection = destination.connect
            return conn

        return super().do_open(connection, req, **kwargs)


def build_pinned_opener(redirect_handler):
    """Each hop requires a checked destination and an explicit positive timeout."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _PinnedHandler(), redirect_handler)
