"""Resolve proxy trust once, before Django security, audit and DRF run."""

from ipaddress import ip_address, ip_network

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured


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
    """Return the last verifiable address and whether the full path was trusted."""
    peer = _address(meta.get("REMOTE_ADDR"))
    hops = settings.NUM_PROXIES
    forwarded = meta.get("HTTP_X_FORWARDED_FOR")
    if not hops or not forwarded or peer is None:
        return peer, False

    # Each proxy vouches only for the address immediately to its left.
    # Ignore any prefix beyond the configured edge, even if it looks valid.
    entries = forwarded.rsplit(",", min(hops, len(forwarded)))
    for index in range(1, hops + 1):
        if index > len(entries) or not any(peer in network for network in settings.TRUSTED_PROXY_CIDRS):
            return peer, False
        candidate = _address(entries[-index])
        if candidate is None:
            return peer, False
        peer = candidate
    return peer, True


def client_ip(request) -> str | None:
    """Read the canonical peer after TrustedProxyMiddleware has run."""
    return request.META.get("REMOTE_ADDR")


class TrustedProxyMiddleware:
    """Expose one validated REMOTE_ADDR and a non-HTTP scheme marker."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        meta = request.META
        address, trusted = _resolve(meta)
        if address is None:
            meta.pop("REMOTE_ADDR", None)
        else:
            meta["REMOTE_ADDR"] = str(address)
        meta.pop("HTTP_X_FORWARDED_FOR", None)
        meta.pop("HTTP_X_REAL_IP", None)
        meta.pop("HTTP_FORWARDED", None)
        proto = meta.pop("HTTP_X_FORWARDED_PROTO", None)
        meta.pop("openzev.forwarded_proto", None)
        if trusted and proto == "https":
            meta["openzev.forwarded_proto"] = "https"
        return self.get_response(request)
