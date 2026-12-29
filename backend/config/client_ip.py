"""Resolve proxy trust once, before Django security, audit and DRF run."""

from ipaddress import ip_address, ip_network
import logging
from threading import Lock
from time import monotonic

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

from config.logging import Event

logger = logging.getLogger(__name__)


def trusted_proxy_networks(value: str, hops: int):
    """Accept only explicit proxy IPs and strict networks, never a catch-all."""
    if not value.strip(" \t") and hops == 0:
        return ()
    try:
        networks = tuple(ip_network(entry.strip(" \t")) for entry in value.split(","))
    except ValueError:
        networks = ()
    # Peers in the IPv4-mapped range are always compared as plain IPv4.
    if not networks or "%" in value or any(
        network.prefixlen == 0 or (network.version == 6 and network.network_address.ipv4_mapped)
        for network in networks
    ):
        raise ImproperlyConfigured(
            "Set TRUSTED_PROXY_CIDRS to comma-separated IPs or CIDRs when NUM_PROXIES > 0. "
            "Use plain IPv4 for mapped addresses and exclude zones and /0."
        )
    return networks


def _address(value):
    # Scoped IPv6 is unsuitable for both PostgreSQL inet and throttle keys.
    if not value or "%" in value:
        return None
    try:
        addr = ip_address(value.strip(" \t"))
    except ValueError:
        return None
    if addr.version == 6 and addr.ipv4_mapped:
        return addr.ipv4_mapped
    return addr


def _resolve(meta):
    """Return the last verified address and any failure (reason, one-based hop)."""
    peer = _address(meta.get("REMOTE_ADDR"))
    hops = settings.NUM_PROXIES
    if not hops:
        return peer, None
    if peer is None:
        return None, ("proxy_address_invalid", 1)
    forwarded = meta.get("HTTP_X_FORWARDED_FOR")
    if not forwarded:
        return peer, ("proxy_chain_short", 1)

    # Each proxy vouches only for the address immediately to its left.
    # Ignore any prefix beyond the configured edge, even if it looks valid.
    entries = forwarded.rsplit(",", min(hops, len(forwarded)))
    for index in range(1, hops + 1):
        if not any(peer in network for network in settings.TRUSTED_PROXY_CIDRS):
            return peer, ("proxy_untrusted", index)
        if index > len(entries):
            return peer, ("proxy_chain_short", index)
        candidate = _address(entries[-index])
        if candidate is None:
            return peer, ("proxy_address_invalid", index)
        peer = candidate
    return peer, None


def client_ip(request) -> str | None:
    """Read the canonical peer after TrustedProxyMiddleware has run."""
    return request.META.get("REMOTE_ADDR")


class TrustedProxyMiddleware:
    """Expose one validated REMOTE_ADDR and a non-HTTP scheme marker."""

    def __init__(self, get_response):
        self.get_response = get_response
        self._warning_lock = Lock()
        self._next_warning = 0

    def _warn(self, reason, hop):
        # A malformed request must not generate unbounded diagnostics.
        with self._warning_lock:
            now = monotonic()
            if now < self._next_warning:
                return
            self._next_warning = now + 60
        logger.warning(Event.PROXY_CHAIN_REJECTED, extra={"error_code": reason, "proxy_hop": hop})

    def __call__(self, request):
        meta = request.META
        address, failure = _resolve(meta)
        if address is None:
            meta.pop("REMOTE_ADDR", None)
        else:
            meta["REMOTE_ADDR"] = str(address)
        meta.pop("HTTP_X_FORWARDED_FOR", None)
        meta.pop("HTTP_X_REAL_IP", None)
        meta.pop("HTTP_FORWARDED", None)
        proto = meta.pop("HTTP_X_FORWARDED_PROTO", None)
        meta.pop("openzev.forwarded_proto", None)
        if failure:
            self._warn(*failure)
        elif settings.NUM_PROXIES and proto == "https":
            meta["openzev.forwarded_proto"] = "https"
        elif settings.NUM_PROXIES and proto != "http" and settings.SECURE_SSL_REDIRECT:
            self._warn("proxy_scheme_invalid", settings.NUM_PROXIES)
        return self.get_response(request)
