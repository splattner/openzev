"""Warm the building footprint cache for existing addresses (#890, ADR 0012).

The command keeps its original name for cron compatibility. Check the
feature flag up front so a disabled lookup cannot report success. Query
Nominatim sequentially to respect its usage policy.
"""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError

from accounts.models import FeatureFlag
from zev.geocoding import warm_geocode_cache
from zev.models import Building


class Command(BaseCommand):
    help = "Warm the geocoding cache for buildings with an address that hasn't been geocoded yet."

    def handle(self, *args, **options):
        if not FeatureFlag.is_enabled(FeatureFlag.PARTICIPANT_GEOCODING_ENABLED):
            raise CommandError(
                "Map geocoding is disabled "
                f"(FeatureFlag '{FeatureFlag.PARTICIPANT_GEOCODING_ENABLED}' is off). "
                "Enable it in Platform → Settings → Functions before running this command."
            )

        buildings = Building.objects.exclude(address_line1="").exclude(city="")

        geocoded = 0
        for building in buildings:
            try:
                warm_geocode_cache(building.address_line1, building.postal_code, building.city)
            except Exception as exc:
                error_class = type(exc).__name__
            else:
                geocoded += 1
                continue
            # Keep the address-bearing exception out of CommandError.__context__.
            raise CommandError(f"Geocoding cache warm-up failed ({error_class})")

        self.stdout.write(self.style.SUCCESS(f"Warmed geocoding cache for {geocoded} building address(es)."))
