"""API-level tests for the ZEV -> feasibility prefill endpoint."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from rest_framework.test import APIClient

from accounts.models import FeatureFlag
from allocation.validity import period_start_dt
from metering.models import MeterReading
from tariffs.models import EnergyType, TariffCategory
from testing import factories
from testing.feed_in import make_source
from testing.helpers import authenticate
from zev.models import MeteringPointType

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _feasibility_calculator_enabled():
    """See the identical fixture in ``test_views.py``: this module tests
    prefill *behaviour*, not the feature gate, and the gate defaults off."""
    FeatureFlag.objects.update_or_create(
        name=FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED, defaults={"enabled": True}
    )


def _url(zev_id) -> str:
    return f"/api/v1/feasibility/prefill/{zev_id}/"


class TestFeasibilityPrefillAuth:
    def test_requires_authentication(self, api_client):
        zev = factories.ZevFactory()
        response = api_client.get(_url(zev.id))
        assert response.status_code == 401

    def test_participant_cannot_prefill(self, participant_client):
        zev = factories.ZevFactory()
        response = participant_client.get(_url(zev.id))
        assert response.status_code == 403

    def test_owner_of_a_different_zev_gets_not_found(self, zev, owner_client):
        other_owner = factories.OwnerFactory()
        other_zev = factories.ZevFactory(owner=other_owner)
        response = owner_client.get(_url(other_zev.id))
        assert response.status_code == 404

    def test_unknown_zev_returns_not_found(self, zev, owner_client):
        response = owner_client.get(_url("00000000-0000-0000-0000-000000000000"))
        assert response.status_code == 404

    def test_admin_can_prefill_any_zev(self, admin_client):
        other_owner = factories.OwnerFactory()
        zev = factories.ZevFactory(owner=other_owner)
        response = admin_client.get(_url(zev.id))
        assert response.status_code == 200


class TestFeasibilityPrefillHappyPath:
    @pytest.mark.parametrize(("output", "consumption"), [("hourly", "15min"), ("daily", "daily")])
    def test_keep_estimates_without_claiming_a_measured_rate(self, owner_client, zev, output, consumption):
        meter = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.BIDIRECTIONAL)
        factories.MeteringPointAssignmentFactory(metering_point=meter, participant=factories.ParticipantFactory(zev=zev))
        start = period_start_dt(date.today())
        MeterReading.objects.create(metering_point=meter, timestamp=start, direction="out", resolution=output, energy_kwh=4)
        MeterReading.objects.create(metering_point=meter, timestamp=start, direction="in", resolution=consumption, energy_kwh=1)

        response = owner_client.get(_url(zev.id))
        assert response.status_code == 200
        assert response.data["self_consumption_rate"] is None
        assert response.data["participants"][0]["annual_production_kwh"] == "1460.0000"

    def test_negative_reading_omits_rate_but_keeps_tariff_and_participant(self, owner_client, zev):
        meter = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.BIDIRECTIONAL)
        factories.MeteringPointAssignmentFactory(metering_point=meter, participant=factories.ParticipantFactory(zev=zev))
        factories.flat_tariff(zev, category=TariffCategory.ENERGY, energy_type=EnergyType.GRID, price="0.30")
        start = period_start_dt(date.today())
        MeterReading.objects.create(metering_point=meter, timestamp=start, direction="out", energy_kwh=2)
        MeterReading.objects.create(metering_point=meter, timestamp=start, energy_kwh=-1)
        other = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.CONSUMPTION)
        MeterReading.objects.create(metering_point=other, timestamp=start, energy_kwh=3)

        response = owner_client.get(_url(zev.id))

        assert response.status_code == 200
        assert response.data["self_consumption_rate"] is None
        assert response.data["retail_price_chf_per_kwh"] == "0.30000"
        assert response.data["participants"][0]["annual_consumption_kwh"] == "0.0000"

    def test_rate_includes_both_sides_of_a_community_interval_change(self, owner_client, zev):
        meter = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.BIDIRECTIONAL)
        midnight = period_start_dt(date(2026, 10, 26))
        for ts, resolution in [(midnight - timedelta(hours=1), "hourly"), (midnight, "15min")]:
            MeterReading.objects.create(metering_point=meter, timestamp=ts, direction="out", resolution=resolution, energy_kwh=4)
            MeterReading.objects.create(metering_point=meter, timestamp=ts, resolution=resolution, energy_kwh=1)

        assert owner_client.get(_url(zev.id)).data["self_consumption_rate"] == "0.2500"

    @pytest.mark.parametrize(("price", "retail"), [("999.98999", "999.99999"), ("999.99000", None)])
    def test_out_of_range_price_is_omitted_independently(self, owner_client, zev, price, retail):
        source = make_source(url="https://example.invalid/prices", tariff_type="electricity")
        factories.TariffFactory(zev=zev, energy_type=EnergyType.GRID, dynamic_source=source)
        start = period_start_dt(date.today())
        source.points.create(valid_from=start, valid_to=start + timedelta(hours=1), price_chf_per_kwh=Decimal(price))
        factories.flat_tariff(zev, category=TariffCategory.GRID_FEES, energy_type=EnergyType.GRID, price="0.01")
        factories.percentage_tariff(zev, category=TariffCategory.ENERGY, percentage="50")

        response = owner_client.get(_url(zev.id))

        assert response.status_code == 200
        assert response.data["retail_price_chf_per_kwh"] == retail
        assert response.data["internal_energy_price_chf_per_kwh"] == "500.00000"

    def test_owner_prefills_their_own_zev(self):
        owner = factories.OwnerFactory()
        zev = factories.ZevFactory(owner=owner)
        participant = factories.ParticipantFactory(zev=zev)
        mp = factories.MeteringPointFactory(zev=zev, meter_type=MeteringPointType.CONSUMPTION)
        factories.MeteringPointAssignmentFactory(metering_point=mp, participant=participant)

        tariff = factories.TariffFactory(zev=zev, category=TariffCategory.ENERGY, energy_type=EnergyType.GRID)
        factories.TariffPeriodFactory(tariff=tariff, price_chf_per_kwh=Decimal("0.30000"))

        client = APIClient()
        authenticate(client, owner)
        response = client.get(_url(zev.id))

        assert response.status_code == 200
        body = response.json()
        assert len(body["participants"]) == 1
        assert body["participants"][0]["name"] == participant.full_name
        assert body["participants"][0]["has_metering_data"] is False
        assert body["retail_price_chf_per_kwh"] == "0.30000"
        assert body["feed_in_price_chf_per_kwh"] is None
        # No readings in this ZEV yet -> self-consumption rate cannot be measured.
        assert body["self_consumption_rate"] is None


class TestFeasibilityPrefillGate:
    def test_blocked_when_the_calculator_is_disabled(self, owner_client, zev):
        FeatureFlag.objects.filter(name=FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED).update(enabled=False)
        response = owner_client.get(_url(zev.id))
        assert response.status_code == 403

    def test_disabled_check_runs_before_the_zev_lookup(self, owner_client):
        # A disabled calculator must not distinguish an accessible ZEV from a
        # nonexistent one — both are 403, not a 403/404 split that would leak
        # which ids exist to a caller who cannot use the feature at all.
        FeatureFlag.objects.filter(name=FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED).update(enabled=False)
        response = owner_client.get(_url("00000000-0000-0000-0000-000000000000"))
        assert response.status_code == 403
