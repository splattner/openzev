"""``geocode_participants`` and the ``participants/geocoding-enabled/`` endpoint
— gated by ``FeatureFlag.PARTICIPANT_GEOCODING_ENABLED`` (#796)."""

import io
import traceback
from unittest import mock

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from accounts.models import FeatureFlag, UserRole
from testing import factories
from zev.models import Building
from testing.helpers import make_user

pytestmark = pytest.mark.django_db

GEOCODING_ENABLED_URL = "/api/v1/zev/participants/geocoding-enabled/"


def run(*args, **kwargs):
    out, err = io.StringIO(), io.StringIO()
    call_command(*args, stdout=out, stderr=err, **kwargs)
    return out.getvalue(), err.getvalue()


class TestGeocodeBuildingsCommand:
    def test_refuses_to_run_while_the_flag_is_off(self):
        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED, defaults={"enabled": False}
        )
        with pytest.raises(CommandError, match="disabled"):
            run("geocode_participants")

    def test_warms_the_cache_for_every_addressed_building_when_enabled(self):
        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED, defaults={"enabled": True}
        )
        zev = factories.ZevFactory()
        Building.objects.create(zev=zev, name="A", address_line1="Main Street 1", postal_code="8000", city="Zurich")
        Building.objects.create(zev=zev, name="B")

        with mock.patch("zev.management.commands.geocode_participants.warm_geocode_cache") as warm:
            out, _err = run("geocode_participants")

        warm.assert_called_once_with("Main Street 1", "8000", "Zurich")
        assert "Warmed geocoding cache for 1 building address(es)." in out

    def test_warm_failure_aborts_without_printing_the_original_error(self, caplog):
        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED, defaults={"enabled": True}
        )
        building = Building.objects.create(
            zev=factories.ZevFactory(), name="A", address_line1="Private Lane 17", postal_code="ZIP-1234", city="Testdorf"
        )
        error = ConnectionError("private-cache-detail https://example.invalid/?street=Private+Lane+17")
        out, err = io.StringIO(), io.StringIO()
        with (
            mock.patch("zev.geocoding.cache") as backend,
            mock.patch("urllib.request.urlopen") as lookup,
            pytest.raises(CommandError) as failure,
        ):
            backend.get.side_effect = error
            call_command("geocode_participants", stdout=out, stderr=err)

        lookup.assert_not_called()
        assert str(failure.value) == "Geocoding cache warm-up failed (ConnectionError)"
        assert failure.value.__context__ is None
        assert failure.value.__cause__ is None
        assert out.getvalue() == ""
        diagnostics = err.getvalue() + caplog.text + "".join(traceback.format_exception(failure.value))
        for detail in (building.address_line1, building.postal_code, building.city, "https://", "private-cache-detail"):
            assert detail not in diagnostics


class TestParticipantGeocodingEnabledEndpoint:
    def test_reports_off_by_default(self):
        client = APIClient()
        client.force_authenticate(make_user("geocoding_flag_reader", UserRole.USER))

        response = client.get(GEOCODING_ENABLED_URL)

        assert response.status_code == 200
        assert response.data == {"enabled": False}

    def test_reflects_the_flag_once_enabled(self):
        FeatureFlag.objects.update_or_create(
            name=FeatureFlag.PARTICIPANT_GEOCODING_ENABLED, defaults={"enabled": True}
        )
        client = APIClient()
        client.force_authenticate(make_user("geocoding_flag_reader_on", UserRole.USER))

        response = client.get(GEOCODING_ENABLED_URL)

        assert response.status_code == 200
        assert response.data == {"enabled": True}

    def test_requires_authentication(self):
        client = APIClient()

        response = client.get(GEOCODING_ENABLED_URL)

        assert response.status_code == 401
