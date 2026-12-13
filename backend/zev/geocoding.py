"""Look up building footprints by normalised address with Nominatim.

Background lookups require ``PARTICIPANT_GEOCODING_ENABLED`` (#796).
Check it before populating the cache so disabling the feature cannot
cache a false miss. Cached footprints stay readable until expiry.
The building form can request an explicit lookup to suggest coordinates.
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.core.cache import cache

from accounts.models import FeatureFlag

logger = logging.getLogger(__name__)

NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
USER_AGENT = f"OpenZEV/1.0 (+{settings.FRONTEND_URL})"
REQUEST_TIMEOUT_SECONDS = 10

# Require a polygon and either a building tag or a building-sized bounding
# box. An incomplete address may resolve to an entire street or town.
_BUILDING_ADDRESS_TYPES = {"building", "house"}
_BUILDING_GEOMETRY_TYPES = {"Polygon", "MultiPolygon"}
MAX_BUILDING_DIAGONAL_METERS = 150

CACHE_KEY_PREFIX = "geocode:building:"
POSITIVE_CACHE_TIMEOUT_SECONDS = 180 * 24 * 60 * 60  # ~180 days
NEGATIVE_CACHE_TIMEOUT_SECONDS = 7 * 24 * 60 * 60

# Cache failed lookups separately so they expire sooner than successful ones.
_NOT_FOUND = "not_found"


def _cache_key(address_line1: str, postal_code: str, city: str) -> str:
    normalized = "|".join(part.strip().casefold() for part in (address_line1, postal_code, city))
    digest = hashlib.sha1(normalized.encode("utf-8")).hexdigest()
    return f"{CACHE_KEY_PREFIX}{digest}"


def _haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    earth_radius_m = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    return 2 * earth_radius_m * math.asin(math.sqrt(a))


def _is_building_scale(result: dict) -> bool:
    address_type = result.get("addresstype") or result.get("type") or ""
    if address_type in _BUILDING_ADDRESS_TYPES:
        return True

    south, north, west, east = (float(v) for v in result["boundingbox"])
    diagonal = _haversine_meters(south, west, north, east)
    return diagonal <= MAX_BUILDING_DIAGONAL_METERS


def geocode_building_footprint(address_line1: str, postal_code: str, city: str) -> dict | None:
    """Return a Nominatim GeoJSON Polygon or MultiPolygon in [longitude, latitude] order.

    Return ``None`` for failed lookups and imprecise matches.
    """
    if not (address_line1.strip() and city.strip()):
        return None

    params = {
        "street": address_line1,
        "postalcode": postal_code,
        "city": city,
        "country": "Switzerland",
        "format": "jsonv2",
        "polygon_geojson": "1",
        "limit": "1",
    }
    url = f"{NOMINATIM_SEARCH_URL}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})

    try:
        with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            results = json.loads(response.read())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        logger.warning("Nominatim lookup failed for %s, %s %s: %s", address_line1, postal_code, city, exc)
        return None

    if not results:
        return None

    result = results[0]
    try:
        geometry = result.get("geojson")
        if not geometry or geometry.get("type") not in _BUILDING_GEOMETRY_TYPES:
            return None
        if not _is_building_scale(result):
            return None
    except (KeyError, ValueError, TypeError) as exc:
        logger.warning("Unexpected Nominatim response shape for %s, %s %s: %s", address_line1, postal_code, city, exc)
        return None

    return geometry


def footprint_centroid(geometry: dict) -> tuple[float, float] | None:
    """``(latitude, longitude)`` of a footprint's first outer ring (the mean of its corners), or ``None``.

    A building is small, so the mean of the corners of its outline is within metres of the true centroid, and a
    forecast only uses two decimals of it anyway.
    """
    try:
        rings = geometry["coordinates"]
        ring = rings[0] if geometry.get("type") == "Polygon" else rings[0][0]
        corners = ring[:-1] if len(ring) > 1 and ring[0] == ring[-1] else ring
        longitude = sum(float(c[0]) for c in corners) / len(corners)
        latitude = sum(float(c[1]) for c in corners) / len(corners)
    except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError):
        return None
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        return None
    return round(latitude, 5), round(longitude, 5)


def warm_geocode_cache(address_line1: str, postal_code: str, city: str) -> None:
    """Cache a footprint or a negative result only for uncached addresses when enabled."""
    if not FeatureFlag.is_enabled(FeatureFlag.PARTICIPANT_GEOCODING_ENABLED):
        return

    key = _cache_key(address_line1, postal_code, city)
    if cache.get(key) is not None:
        return

    footprint = geocode_building_footprint(address_line1, postal_code, city)
    if footprint is None:
        cache.set(key, _NOT_FOUND, timeout=NEGATIVE_CACHE_TIMEOUT_SECONDS)
    else:
        cache.set(key, footprint, timeout=POSITIVE_CACHE_TIMEOUT_SECONDS)


def get_cached_building_footprint(address_line1: str, postal_code: str, city: str) -> dict | None:
    """Read-only lookup used at API serialization time — never calls Nominatim."""
    if not (address_line1 or "").strip():
        return None

    try:
        cached = cache.get(_cache_key(address_line1, postal_code, city))
    except Exception:
        logger.warning("Cache read failed for %s, %s %s", address_line1, postal_code, city, exc_info=True)
        return None
    if cached is None or cached == _NOT_FOUND:
        return None
    return cached
