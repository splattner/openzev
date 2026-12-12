"""The participant and metering-point lists read their rows in a fixed number of queries
and give exactly what the per-row serialization (no prefetch, no annotation) gives."""

import json
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from rest_framework.renderers import JSONRenderer
from rest_framework.test import APIClient

from accounts.models import UserRole
from invoices.models import Charge
from metering.models import MeterReading
from testing.helpers import authenticate, create_managed_zev, make_user
from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType, Participant, ParticipantOnboardingToken
from zev.serializers import MeteringPointSerializer, ParticipantSerializer

JAN, FEB = date(2026, 1, 1), date(2026, 2, 1)
EXPIRY = datetime(2099, 1, 1, tzinfo=timezone.utc)


class ListPerfTests(TestCase):
    def setUp(self):
        self.admin = make_user("plp_admin", UserRole.ADMIN)
        self.zev = create_managed_zev(name="Perf ZEV", owner=make_user("plp_owner", UserRole.USER), invoice_prefix="PLP")
        self.client = APIClient()
        authenticate(self.client, self.admin)

    def _participant(self, name):
        participant = Participant.objects.create(
            zev=self.zev, first_name=name, last_name="Member", email=f"{name}@example.com", valid_from=JAN
        )
        for meter_id in (f"Z-{name}", f"A-{name}"):  # out of creation order: the list must sort them
            meter = MeteringPoint.objects.create(zev=self.zev, meter_id=meter_id, meter_type=MeteringPointType.CONSUMPTION)
            MeteringPointAssignment.objects.create(metering_point=meter, participant=participant, valid_from=JAN, valid_to=JAN.replace(day=31))
        # A second assignment of the same meter lists it once.
        MeteringPointAssignment.objects.create(metering_point=meter, participant=participant, valid_from=FEB)
        MeterReading.objects.create(metering_point=meter, timestamp=EXPIRY.replace(year=2026), energy_kwh="1.0", direction="in")
        older = ParticipantOnboardingToken.objects.create(participant=participant, prefix=f"o{name}", secret="s", expires_at=EXPIRY, revoked_at=EXPIRY)
        ParticipantOnboardingToken.objects.filter(pk=older.pk).update(created_at=older.created_at - timedelta(days=1))
        ParticipantOnboardingToken.objects.create(participant=participant, prefix=f"n{name}", secret="s", expires_at=EXPIRY)

    def _get(self, path, serializer, reference, key="results"):
        with CaptureQueriesContext(connection) as queries:
            rows = self.client.get(path).json()[key]
        plain = serializer(reference, many=True, context={"request": SimpleNamespace(user=self.admin)}).data
        self.assertEqual(rows, json.loads(JSONRenderer().render(plain)))
        return len(queries)

    def test_lists_match_the_per_row_serialization_in_a_fixed_number_of_queries(self):
        self._participant("Anna")
        few = self._get("/api/v1/zev/participants/", ParticipantSerializer, Participant.objects.all())
        for name in ("Ben", "Cleo"):
            self._participant(name)
        self.assertEqual(self._get("/api/v1/zev/participants/", ParticipantSerializer, Participant.objects.all()), few)
        self._get("/api/v1/zev/metering-points/", MeteringPointSerializer, MeteringPoint.objects.order_by("meter_id"))

    def test_community_detail_batches_nested_participants(self):
        path = f"/api/v1/zev/zevs/{self.zev.pk}/"
        self._participant("Anna")
        one = self._get(path, ParticipantSerializer, Participant.objects.all(), "participants")
        for name in ("Ben", "Cleo"):
            self._participant(name)
        self.assertEqual(self._get(path, ParticipantSerializer, Participant.objects.all(), "participants"), one)

    def test_charge_checks_are_batched_across_ended_memberships(self):
        Charge.objects.create(zev=self.zev, description="Repair", amount_chf=10, charge_date=JAN)
        path = "/api/v1/zev/participants/"
        Participant.objects.create(zev=self.zev, last_name="Anna", valid_from=JAN, valid_to=FEB)
        one = self._get(path, ParticipantSerializer, Participant.objects.all())
        detail = f"/api/v1/zev/zevs/{self.zev.pk}/"
        nested = self._get(detail, ParticipantSerializer, Participant.objects.all(), "participants")
        for name in ("Ben", "Cleo"):
            Participant.objects.create(zev=self.zev, last_name=name, valid_from=JAN, valid_to=FEB)
        self.assertEqual(self._get(path, ParticipantSerializer, Participant.objects.all()), one)
        self.assertEqual(self._get(detail, ParticipantSerializer, Participant.objects.all(), "participants"), nested)
