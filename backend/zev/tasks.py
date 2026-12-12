import logging

from celery import shared_task
from django.db import transaction

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=2)
def warm_building_geocode_cache_task(self, building_id: str):
    """Look up the building’s current address and cache its footprint."""
    from .geocoding import warm_geocode_cache
    from .models import Building

    try:
        building = Building.objects.get(pk=building_id)
    except Building.DoesNotExist:
        logger.warning("Building %s not found for geocode task", building_id)
        return

    if not (building.address_line1 and building.city):
        return

    warm_geocode_cache(building.address_line1, building.postal_code, building.city)


def trigger_building_geocode_if_address_present(building) -> None:
    """Queue a lookup after commit if the building has a street and city.

    Check the flag here as well as in the worker to avoid queueing disabled
    lookups. The worker skips addresses with a cached result.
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
