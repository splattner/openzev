"""Celery tasks for the zev app."""
import logging

from celery import shared_task
from django.db import transaction

logger = logging.getLogger(__name__)


class GeocodeCacheWarmError(RuntimeError):
    """A cache warm-up failure safe for Celery to report without a traceback."""


@shared_task(throws=(GeocodeCacheWarmError,))
def warm_building_geocode_cache_task(building_id: str):
    """Geocode a building's address and cache its footprint."""
    from .geocoding import warm_geocode_cache
    from .models import Building

    try:
        building = Building.objects.get(pk=building_id)
    except Building.DoesNotExist:
        logger.warning("Building %s not found for geocode task", building_id)
        return

    if not (building.address_line1 and building.city):
        return

    try:
        warm_geocode_cache(building.address_line1, building.postal_code, building.city)
        return
    except Exception as exc:
        error_class = type(exc).__name__

    # Raise outside the handler so Celery cannot log or store the original exception chain.
    raise GeocodeCacheWarmError(f"Geocoding cache warm-up failed ({error_class})")


def trigger_building_geocode_if_address_present(building) -> None:
    """Enqueue a best-effort cache warm-up for a building's address (#890).

    Safe to call unconditionally on every create/update: the task itself is a
    no-op once the address is cached, so this never causes repeated Nominatim
    calls for an unchanged address. Also a no-op while
    ``FeatureFlag.PARTICIPANT_GEOCODING_ENABLED`` is off — checked here too
    (on top of the check inside ``warm_geocode_cache``) purely so a disabled
    instance doesn't churn the Celery queue with tasks that would just return
    immediately.
    """
    from accounts.models import FeatureFlag

    if not FeatureFlag.is_enabled(FeatureFlag.PARTICIPANT_GEOCODING_ENABLED):
        return

    if building.address_line1 and building.city:
        building_id = str(building.pk)
        transaction.on_commit(
            lambda: warm_building_geocode_cache_task.delay(building_id),
            robust=True,
        )
