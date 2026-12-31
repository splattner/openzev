from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from functools import partial
from unittest.mock import patch
from zoneinfo import ZoneInfo
from uuid import UUID

from django.db import connection
from django.db.models.functions import TruncDay, TruncHour, TruncMonth, TruncWeek
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils.timezone import override as override_timezone
from rest_framework.test import APIClient

from accounts.models import UserRole
from allocation.validity import business_tz
from metering.analytics import _bucket_bounds
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from zev.models import AllocationMode, Participant, MeteringPoint, MeteringPointAssignment, MeteringPointType
from zev.models import PartyKind, ZevAccessGrant, ZevAccessRole


from testing.helpers import authenticate as auth, make_user, create_managed_zev

ZURICH = ZoneInfo("Europe/Zurich")


class DashboardSummaryAlignmentTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("dash_owner", UserRole.USER)
		self.participant_user = make_user("dash_participant", UserRole.USER)

		self.zev = create_managed_zev(name="Dash ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="D")
		self.participant = Participant.objects.create(
			zev=self.zev,
			user=self.participant_user,
			first_name="Alice",
			last_name="Example",
			email="alice@example.com",
			valid_from=date(2026, 1, 1),
		)

		self.consumption_mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-CONS-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		self.production_mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-PROD-1",
			meter_type=MeteringPointType.PRODUCTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.consumption_mp,
			participant=self.participant,
			valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.production_mp,
			participant=self.participant,
			valid_from=date(2026, 1, 1),
		)

		MeterReading.objects.create(
			metering_point=self.consumption_mp,
			timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0000"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		MeterReading.objects.create(
			metering_point=self.production_mp,
			timestamp=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0000"),
			direction=ReadingDirection.OUT,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def test_dashboard_endpoints_reject_malformed_query_parameters(self):
		admin = make_user("dash_admin", UserRole.ADMIN)
		for user in (self.participant_user, self.owner, admin):
			auth(self.client, user)
			for endpoint in ("dashboard-summary", "hourly-profile"):
				for field in ("zev_id", "participant_id", "date_from", "date_to"):
					with self.subTest(user=user.email, endpoint=endpoint, field=field):
						response = self.client.get(
							f"/api/v1/metering/readings/{endpoint}/",
							{
								"zev_id": str(self.zev.id), "date_from": "2026-01-01",
								"date_to": "2026-01-01", field: "malformed",
							},
						)
						self.assertEqual(response.status_code, 400)
						self.assertIn(field, response.data)

	def test_participant_dashboard_uses_timestamp_level_local_grid_split(self):
		auth(self.client, self.participant_user)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"date_from": "2026-01-01",
				"date_to": "2026-01-01",
				"bucket": "day",
			},
		)

		self.assertEqual(resp.status_code, 200)
		totals = resp.data["totals"]
		self.assertAlmostEqual(float(totals["total_consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(totals["consumed_from_zev_kwh"]), 0.0, places=6)
		self.assertAlmostEqual(float(totals["imported_from_grid_kwh"]), 10.0, places=6)

		timeline = resp.data["timeline"]
		self.assertEqual(len(timeline), 1)
		self.assertAlmostEqual(float(timeline[0]["total_consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(timeline[0]["consumed_from_zev_kwh"]), 0.0, places=6)
		self.assertAlmostEqual(float(timeline[0]["imported_from_grid_kwh"]), 10.0, places=6)

	def test_owner_can_filter_to_single_participant_with_production_visible(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id),
				"participant_id": str(self.participant.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-01",
				"bucket": "day",
			},
		)

		self.assertEqual(resp.status_code, 200)
		totals = resp.data["totals"]
		self.assertAlmostEqual(float(totals["consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(totals["produced_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(totals["imported_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(totals["exported_kwh"]), 10.0, places=6)

		stats = resp.data["participant_stats"]
		self.assertEqual(len(stats), 1)
		self.assertNotIn("meters", stats[0])
		self.assertAlmostEqual(float(stats[0]["total_consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(stats[0]["total_produced_kwh"]), 10.0, places=6)

	def test_only_management_gets_personal_meter_hints_for_repeated_names(self):
		second = Participant.objects.create(
			zev=self.zev, party=self.participant.party, user=self.participant_user, valid_from=date(2026, 1, 1),
		)
		for meter_id, mode, start in (
			("CH-GARAGE", AllocationMode.PERSONAL, date(2026, 1, 1)),
			("CH-SHARED", AllocationMode.COMMUNITY, date(2026, 1, 1)),
			("CH-FUTURE", AllocationMode.PERSONAL, date(2026, 1, 2)),
		):
			meter = MeteringPoint.objects.create(
				zev=self.zev, meter_id=meter_id, location_description=" Garage ", meter_type=MeteringPointType.CONSUMPTION,
			)
			MeteringPointAssignment.objects.create(
				metering_point=meter, participant=second, valid_from=start, allocation_mode=mode,
			)
			MeterReading.objects.create(
				metering_point=meter, timestamp=datetime(2026, 1, 1, 6, tzinfo=timezone.utc), energy_kwh=Decimal("1"),
				direction=ReadingDirection.IN, resolution=ReadingResolution.FIFTEEN_MIN,
			)

		viewer = make_user("dash_viewer", UserRole.USER)
		ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)
		url = "/api/v1/metering/readings/dashboard-summary/"
		params = {"zev_id": str(self.zev.id), "date_from": "2026-01-01", "date_to": "2026-01-01"}
		for user in (self.owner, viewer):
			auth(self.client, user)
			response = self.client.get(url, {**params, "participant_id": str(second.pk)})
			self.assertEqual(response.status_code, 200)
			stats = {row["participant_id"]: row for row in response.data["participant_stats"]}
			self.assertEqual(stats[str(second.pk)]["valid_from"], "2026-01-01")
			self.assertEqual(stats[str(second.pk)]["meters"], [{"meter_id": "CH-GARAGE", "location": "Garage"}])
			self.assertEqual([m["meter_id"] for m in stats[str(self.participant.pk)]["meters"]], ["CH-CONS-1", "CH-PROD-1"])
			self.assertEqual(response.data["selected_participant_name"], "Alice Example")
		auth(self.client, self.participant_user)
		personal = self.client.get(url, params)
		self.assertEqual(personal.status_code, 200)
		self.assertEqual(len(personal.data["zev_participant_stats"]), 2)
		for row in personal.data["zev_participant_stats"]:
			self.assertNotIn("meters", row)
			self.assertNotIn("valid_from", row)

		Participant.objects.filter(pk=second.pk).update(user=None, anonymized_at=datetime.now(timezone.utc))
		auth(self.client, self.owner)
		stats = self.client.get(url, params).data["participant_stats"]
		archived = next(row for row in stats if row["participant_id"] == str(second.pk))
		self.assertNotIn("meters", archived)
		self.assertNotIn("valid_from", archived)

	def test_owner_participant_filter_excludes_other_participants(self):
		second_participant_user = make_user("dash_participant_2", UserRole.USER)
		second_participant = Participant.objects.create(
			zev=self.zev,
			user=second_participant_user,
			first_name="Bob",
			last_name="Second",
			email="bob.second@example.com",
			valid_from=date(2026, 1, 1),
		)
		second_consumption_mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-CONS-2",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=second_consumption_mp,
			participant=second_participant,
			valid_from=date(2026, 1, 1),
		)

		MeterReading.objects.create(
			metering_point=second_consumption_mp,
			timestamp=datetime(2026, 1, 1, 6, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("30.0000"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id),
				"participant_id": str(self.participant.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-01",
				"bucket": "day",
			},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["selected_participant_id"], str(self.participant.id))
		self.assertAlmostEqual(float(resp.data["totals"]["consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(resp.data["totals"]["produced_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(resp.data["totals"]["imported_kwh"]), 10.0, places=6)

		unfiltered = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-01",
				"bucket": "day",
			},
		)
		self.assertEqual(unfiltered.status_code, 200)
		self.assertAlmostEqual(float(unfiltered.data["totals"]["consumed_kwh"]), 40.0, places=6)


class DashboardCivilDayBucketingTests(TestCase):
	"""Day buckets are Swiss civil days, like the period bounds (ADR 0026)."""

	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("bucket_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Bucket ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="B")
		self.mp = MeteringPoint.objects.create(zev=self.zev, meter_id="CH-B-1", meter_type=MeteringPointType.CONSUMPTION)
		# 23:45 Swiss time is still the last period day; 00:00 is the next one.
		for ts in (
			datetime(2026, 8, 31, 12, 0, tzinfo=ZURICH),
			datetime(2026, 8, 31, 23, 45, tzinfo=ZURICH),
			datetime(2026, 9, 1, 0, 0, tzinfo=ZURICH),
		):
			MeterReading.objects.create(
				metering_point=self.mp,
				timestamp=ts,
				energy_kwh=Decimal("1.0000"),
				direction=ReadingDirection.IN,
				resolution=ReadingResolution.FIFTEEN_MIN,
			)

	def test_late_evening_reading_stays_in_its_civil_day_bucket(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"zev_id": str(self.zev.id), "date_from": "2026-08-31", "date_to": "2026-08-31", "bucket": "day"},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data["timeline"]), 1)
		bucket = resp.data["timeline"][0]
		self.assertEqual(bucket["bucket"], "2026-08-31T00:00:00+02:00")
		self.assertAlmostEqual(bucket["consumed_kwh"], 2.0, places=6)


class DashboardBucketParityTests(TestCase):
	"""The Python bucket key matches the ORM truncation for every bucket."""

	def setUp(self):
		self.owner = make_user("parity_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Parity ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="P")
		self.mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-PARITY-1", meter_type=MeteringPointType.CONSUMPTION,
		)

	def test_bucket_key_matches_orm_across_month_and_dst_boundaries(self):
		timestamps = (
			datetime(2026, 1, 31, 23, 45, tzinfo=ZURICH),
			datetime(2026, 3, 29, 0, 30, tzinfo=timezone.utc),
			datetime(2026, 3, 29, 1, 30, tzinfo=timezone.utc),
			datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc),
			datetime(2026, 10, 25, 1, 30, tzinfo=timezone.utc),
		)
		truncations = (
			("day", partial(TruncDay, tzinfo=business_tz())),
			("month", partial(TruncMonth, tzinfo=business_tz())),
			("hour", partial(TruncHour, tzinfo=timezone.utc)),
		)
		for name, trunc in truncations:
			for ts in timestamps:
				with self.subTest(bucket=name, timestamp=ts.isoformat()):
					reading = MeterReading.objects.create(
						metering_point=self.mp, timestamp=ts,
						energy_kwh=Decimal("1.0000"), direction=ReadingDirection.IN,
						resolution=ReadingResolution.FIFTEEN_MIN,
					)
					expected = (
						MeterReading.objects.filter(pk=reading.pk)
						.annotate(bucket=trunc("timestamp"))
						.values_list("bucket", flat=True)
						.get()
					)
					actual, next_start = _bucket_bounds(ts, trunc)
					self.assertEqual(actual, expected.isoformat())
					self.assertGreater(next_start, ts)
					reading.delete()

	def test_bare_truncations_use_the_current_django_timezone(self):
		ts = datetime(2026, 2, 1, 0, 30, tzinfo=ZURICH)
		reading = MeterReading.objects.create(
			metering_point=self.mp, timestamp=ts, energy_kwh=Decimal("1"),
		)
		with override_timezone(timezone.utc):
			for trunc in (TruncDay, TruncMonth, TruncHour):
				with self.subTest(truncation=trunc.__name__):
					expected = (
						MeterReading.objects.filter(pk=reading.pk)
						.annotate(bucket=trunc("timestamp"))
						.values_list("bucket", flat=True).get()
					)
					self.assertEqual(_bucket_bounds(ts, trunc)[0], expected.isoformat())

	def test_unsupported_truncations_and_local_hours_are_rejected(self):
		ts = datetime(2026, 10, 25, 1, 30, tzinfo=timezone.utc)
		for trunc in (TruncWeek, partial(TruncHour, tzinfo=ZURICH)):
			with self.subTest(truncation=trunc), self.assertRaises(ValueError):
				_bucket_bounds(ts, trunc)

	def test_dashboard_hour_cache_keeps_both_autumn_instants(self):
		participant = Participant.objects.create(
			zev=self.zev, first_name="Alice", last_name="Fold", valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.mp, participant=participant, valid_from=date(2026, 1, 1),
		)
		for hour, energy in ((0, "2"), (1, "3")):
			MeterReading.objects.create(
				metering_point=self.mp, timestamp=datetime(2026, 10, 25, hour, 15, tzinfo=timezone.utc),
				energy_kwh=Decimal(energy),
			)
		client = APIClient()
		auth(client, self.owner)
		response = client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"zev_id": str(self.zev.pk), "date_from": "2026-10-25", "date_to": "2026-10-25", "bucket": "hour"},
		)
		self.assertEqual(response.status_code, 200)
		self.assertEqual(
			[(row["bucket"], row["consumed_kwh"]) for row in response.data["timeline"]],
			[("2026-10-25T00:00:00+00:00", 2.0), ("2026-10-25T01:00:00+00:00", 3.0)],
		)


class DashboardAggregationRegressionTests(TestCase):
	"""Per-direction presence, zero readings and short buckets survive the
	SQL-grouped dashboard path."""

	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("agg_owner", UserRole.USER)
		self.alice_user = make_user("agg_alice", UserRole.USER)
		self.bob_user = make_user("agg_bob", UserRole.USER)
		self.zev = create_managed_zev(name="Aggregation ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="A")
		self.alice = Participant.objects.create(
			zev=self.zev, user=self.alice_user, first_name="Alice", last_name="A",
			email="agg.alice@example.com", valid_from=date(2026, 1, 1),
		)
		self.bob = Participant.objects.create(
			zev=self.zev, user=self.bob_user, first_name="Bob", last_name="B",
			email="agg.bob@example.com", valid_from=date(2026, 1, 1),
		)
		self.alice_cons = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-AGG-AC", meter_type=MeteringPointType.CONSUMPTION,
		)
		self.bob_cons = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-AGG-BC", meter_type=MeteringPointType.CONSUMPTION,
		)
		self.alice_prod = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-AGG-AP", meter_type=MeteringPointType.PRODUCTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.alice_cons, participant=self.alice, valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.bob_cons, participant=self.bob, valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.alice_prod, participant=self.alice, valid_from=date(2026, 1, 1),
		)

		# Pool at 00:00: 8 consumed, 4 produced -> 4 imported.
		self._read(self.alice_cons, datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc), "3", ReadingDirection.IN)
		self._read(self.bob_cons, datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc), "5", ReadingDirection.IN)
		self._read(self.alice_prod, datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc), "4", ReadingDirection.OUT)
		# Pool at 00:15: no consumption, 2 produced -> 2 exported.
		self._read(self.alice_cons, datetime(2026, 1, 1, 0, 15, tzinfo=timezone.utc), "0", ReadingDirection.IN)
		self._read(self.alice_prod, datetime(2026, 1, 1, 0, 15, tzinfo=timezone.utc), "2", ReadingDirection.OUT)
		# Production-only day: must not create a zero consumption bucket on
		# Alice's participant timeline.
		self._read(self.alice_prod, datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc), "6", ReadingDirection.OUT)
		# Explicit zero on another day: must create a zero timeline bucket.
		self._read(self.alice_cons, datetime(2026, 1, 3, 0, 0, tzinfo=timezone.utc), "0", ReadingDirection.IN)

	def _read(self, mp, ts, kwh, direction):
		MeterReading.objects.create(
			metering_point=mp, timestamp=ts, energy_kwh=Decimal(kwh),
			direction=direction, resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def _get(self, user):
		auth(self.client, user)
		return self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-03",
				"bucket": "day",
			},
		)

	def test_owner_timeline_sums_both_directions_per_timestamp(self):
		resp = self._get(self.owner)
		self.assertEqual(resp.status_code, 200)
		timeline = {row["bucket"]: row for row in resp.data["timeline"]}
		jan1 = timeline["2026-01-01T00:00:00+01:00"]
		self.assertAlmostEqual(jan1["consumed_kwh"], 8.0, places=6)
		self.assertAlmostEqual(jan1["produced_kwh"], 6.0, places=6)
		self.assertAlmostEqual(jan1["imported_kwh"], 4.0, places=6)
		self.assertAlmostEqual(jan1["exported_kwh"], 2.0, places=6)
		jan2 = timeline["2026-01-02T00:00:00+01:00"]
		self.assertAlmostEqual(jan2["consumed_kwh"], 0.0, places=6)
		self.assertAlmostEqual(jan2["produced_kwh"], 6.0, places=6)
		self.assertAlmostEqual(jan2["exported_kwh"], 6.0, places=6)
		jan3 = timeline["2026-01-03T00:00:00+01:00"]
		self.assertAlmostEqual(jan3["consumed_kwh"], 0.0, places=6)
		self.assertAlmostEqual(jan3["produced_kwh"], 0.0, places=6)

		stats = {row["participant_id"]: row for row in resp.data["participant_stats"]}
		self.assertAlmostEqual(stats[str(self.alice.id)]["total_consumed_kwh"], 3.0, places=6)
		self.assertAlmostEqual(stats[str(self.alice.id)]["from_zev_kwh"], 1.5, places=6)
		self.assertAlmostEqual(stats[str(self.alice.id)]["from_grid_kwh"], 1.5, places=6)
		self.assertAlmostEqual(stats[str(self.alice.id)]["total_produced_kwh"], 12.0, places=6)
		self.assertAlmostEqual(stats[str(self.bob.id)]["total_consumed_kwh"], 5.0, places=6)
		self.assertAlmostEqual(stats[str(self.bob.id)]["from_zev_kwh"], 2.5, places=6)
		self.assertAlmostEqual(stats[str(self.bob.id)]["from_grid_kwh"], 2.5, places=6)

	def test_owner_participant_ties_are_sorted_by_id(self):
		pairs = []
		for n in (1, 2):
			participant = Participant.objects.create(
				id=UUID(int=n), zev=self.zev, first_name=f"Tie {n}",
				last_name="Example", valid_from=date(2026, 1, 1),
			)
			meter = MeteringPoint.objects.create(
				id=UUID(int=n), zev=self.zev, meter_id=f"CH-TIE-{n}",
				meter_type=MeteringPointType.BIDIRECTIONAL,
			)
			MeteringPointAssignment.objects.create(
				metering_point=meter, participant=participant, valid_from=date(2026, 1, 1),
			)
			pairs.append((meter, participant))
		for direction in (ReadingDirection.IN, ReadingDirection.OUT):
			with self.subTest(direction=direction):
				MeterReading.objects.all().delete()
				# The larger ID appears first in timestamp order, for both
				# equal consumers and production-only rows with zero consumption.
				for (meter, _), day in zip(pairs, (2, 1)):
					self._read(meter, datetime(2026, 1, day, 12, tzinfo=ZURICH), "1", direction)
				response = self._get(self.owner)
				self.assertEqual(response.status_code, 200)
				self.assertEqual(
					[row["participant_id"] for row in response.data["participant_stats"]],
					[str(participant.pk) for _, participant in pairs],
				)

	def test_owner_selection_keeps_exports_zero_buckets_and_global_totals(self):
		auth(self.client, self.owner)
		params = {
			"zev_id": str(self.zev.pk), "date_from": "2026-01-01",
			"date_to": "2026-01-03", "bucket": "day",
		}
		url = "/api/v1/metering/readings/dashboard-summary/"
		global_summary = self.client.get(url, params).data
		for participant, consumed, produced, imported, exported in (
			(self.alice, 3.0, 12.0, 1.5, 8.0),
			(self.bob, 5.0, 0.0, 2.5, 0.0),
		):
			with self.subTest(participant=participant.pk):
				response = self.client.get(url, {**params, "participant_id": str(participant.pk)})
				self.assertEqual(response.status_code, 200)
				summary = response.data
				self.assertEqual(summary["participant_stats"], global_summary["participant_stats"])
				self.assertEqual(summary["zev_totals"], global_summary["totals"])
				self.assertEqual(summary["totals"], {
					"consumed_kwh": consumed, "produced_kwh": produced,
					"imported_kwh": imported, "exported_kwh": exported,
				})
				for key, total in summary["totals"].items():
					self.assertEqual(sum(row[key] for row in summary["timeline"]), total)
				if participant == self.alice:
					self.assertEqual(len(summary["timeline"]), 3)
					self.assertEqual(summary["timeline"][1]["exported_kwh"], 6.0)
					self.assertEqual(summary["timeline"][2]["consumed_kwh"], 0.0)

	def test_participant_timeline_keeps_zero_readings_but_drops_production_only_days(self):
		resp = self._get(self.alice_user)
		self.assertEqual(resp.status_code, 200)
		self.assertAlmostEqual(resp.data["totals"]["total_consumed_kwh"], 3.0, places=6)
		self.assertAlmostEqual(resp.data["totals"]["consumed_from_zev_kwh"], 1.5, places=6)
		self.assertAlmostEqual(resp.data["totals"]["imported_from_grid_kwh"], 1.5, places=6)
		buckets = {row["bucket"]: row for row in resp.data["timeline"]}
		self.assertEqual(
			set(buckets),
			{"2026-01-01T00:00:00+01:00", "2026-01-03T00:00:00+01:00"},
		)
		self.assertAlmostEqual(buckets["2026-01-01T00:00:00+01:00"]["total_consumed_kwh"], 3.0, places=6)
		self.assertAlmostEqual(buckets["2026-01-03T00:00:00+01:00"]["total_consumed_kwh"], 0.0, places=6)


class DashboardMidPeriodTransferTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("transfer_owner", UserRole.USER)
		self.alice_user = make_user("transfer_alice", UserRole.USER)
		self.bob_user = make_user("transfer_bob", UserRole.USER)

		self.zev = create_managed_zev(name="Transfer ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="T")
		self.alice = Participant.objects.create(
			zev=self.zev, user=self.alice_user, first_name="Alice", last_name="A",
			email="alice.t@example.com", valid_from=date(2026, 1, 1),
		)
		self.bob = Participant.objects.create(
			zev=self.zev, user=self.bob_user, first_name="Bob", last_name="B",
			email="bob.t@example.com", valid_from=date(2026, 1, 1),
		)

		self.consumption_mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-TCONS-1", meter_type=MeteringPointType.CONSUMPTION,
		)
		self.production_mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-TPROD-1", meter_type=MeteringPointType.PRODUCTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.consumption_mp, participant=self.alice,
			valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 15),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.consumption_mp, participant=self.bob,
			valid_from=date(2026, 1, 16),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.production_mp, participant=self.alice,
			valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 15),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.production_mp, participant=self.bob,
			valid_from=date(2026, 1, 16),
		)

		# Alice: 10 kWh consumed + 10 kWh produced on Jan 10
		MeterReading.objects.create(
			metering_point=self.consumption_mp,
			timestamp=datetime(2026, 1, 10, 0, 0, tzinfo=ZURICH),
			energy_kwh=Decimal("10.0000"), direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		MeterReading.objects.create(
			metering_point=self.production_mp,
			timestamp=datetime(2026, 1, 10, 0, 0, tzinfo=ZURICH),
			energy_kwh=Decimal("10.0000"), direction=ReadingDirection.OUT,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		# Bob: 20 kWh consumed on Jan 20 (production stays 0)
		MeterReading.objects.create(
			metering_point=self.consumption_mp,
			timestamp=datetime(2026, 1, 20, 0, 0, tzinfo=ZURICH),
			energy_kwh=Decimal("20.0000"), direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def test_owner_dashboard_attributes_readings_per_assignment_window(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-31",
				"bucket": "day",
			},
		)

		self.assertEqual(resp.status_code, 200)
		stats = {s["participant_id"]: s for s in resp.data["participant_stats"]}
		self.assertAlmostEqual(float(stats[str(self.alice.id)]["total_consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.alice.id)]["total_produced_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["total_consumed_kwh"]), 20.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["total_produced_kwh"]), 0.0, places=6)
		# Alice's 10 kWh self-consume fully from ZEV on Jan 10; Bob imports all 20 kWh.
		self.assertAlmostEqual(float(stats[str(self.alice.id)]["from_zev_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.alice.id)]["from_grid_kwh"]), 0.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["from_zev_kwh"]), 0.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["from_grid_kwh"]), 20.0, places=6)

	def test_participant_dashboard_ignores_pre_assignment_and_post_transfer_readings(self):
		auth(self.client, self.alice_user)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-31",
				"bucket": "day",
			},
		)

		self.assertEqual(resp.status_code, 200)
		totals = resp.data["totals"]
		self.assertAlmostEqual(float(totals["total_consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(totals["consumed_from_zev_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(totals["imported_from_grid_kwh"]), 0.0, places=6)
		# Bob's 20 kWh must not leak into Alice's totals.
		self.assertEqual(len(resp.data["timeline"]), 1)
		self.assertAlmostEqual(float(resp.data["timeline"][0]["total_consumed_kwh"]), 10.0, places=6)

	def test_participant_dashboard_zev_wide_stats_split_per_timestamp(self):
		auth(self.client, self.bob_user)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-31",
				"bucket": "day",
			},
		)

		self.assertEqual(resp.status_code, 200)
		stats = {s["participant_id"]: s for s in resp.data["zev_participant_stats"]}
		self.assertAlmostEqual(float(stats[str(self.alice.id)]["total_consumed_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.alice.id)]["from_zev_kwh"]), 10.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.alice.id)]["from_grid_kwh"]), 0.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["total_consumed_kwh"]), 20.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["from_zev_kwh"]), 0.0, places=6)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["from_grid_kwh"]), 20.0, places=6)

	def test_hourly_profile_only_counts_readings_within_assignment(self):
		auth(self.client, self.alice_user)
		resp = self.client.get(
			"/api/v1/metering/readings/hourly-profile/",
			{
				"zev_id": str(self.zev.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-31",
			},
		)

		self.assertEqual(resp.status_code, 200)
		profile = resp.data["hourly_profile"]
		self.assertEqual(len(profile), 24)
		# Only Alice's Jan 10 00:00 reading (10 kWh) shapes the profile;
		# Bob's post-transfer Jan 20 reading must be excluded. 31 days avg.
		self.assertAlmostEqual(float(profile[0]["from_zev_kwh"]), round(10.0 / 31, 4), places=4)
		self.assertAlmostEqual(float(profile[0]["from_grid_kwh"]), 0.0, places=4)
		for h in range(1, 24):
			self.assertEqual(float(profile[h]["from_zev_kwh"]), 0.0)
			self.assertEqual(float(profile[h]["from_grid_kwh"]), 0.0)


class DashboardCivilBoundsTests(TestCase):
	"""A reading just after local midnight belongs to the civil day it falls on.

	Assignment validity is date-granular in civil time, so the window a
	dashboard derives from its readings must be civil dates as well: a UTC-based
	bound is one day early for every reading after local 22:00/23:00, which
	drops the holder of that reading from the attribution (ADR 0026).
	"""

	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("bounds_owner", UserRole.USER)
		self.alice_user = make_user("bounds_alice", UserRole.USER)
		self.bob_user = make_user("bounds_bob", UserRole.USER)

		self.zev = create_managed_zev(name="Bounds ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="BB")
		self.alice = Participant.objects.create(
			zev=self.zev, user=self.alice_user, first_name="Alice", last_name="A",
			email="alice.b@example.com", valid_from=date(2026, 1, 1),
		)
		self.bob = Participant.objects.create(
			zev=self.zev, user=self.bob_user, first_name="Bob", last_name="B",
			email="bob.b@example.com", valid_from=date(2026, 2, 1),
		)

		self.metering_point = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-BB-1", meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point, participant=self.alice,
			valid_from=date(2026, 1, 1), valid_to=date(2026, 1, 31),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point, participant=self.bob,
			valid_from=date(2026, 2, 1),
		)

		# 00:30 Swiss time on 1 February is 23:30 UTC on 31 January, so the
		# UTC date of the only reading is the day before its civil date.
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 2, 1, 0, 30, tzinfo=ZURICH),
			energy_kwh=Decimal("5.0000"), direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def test_reading_after_local_midnight_is_attributed_to_the_new_holder(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"zev_id": str(self.zev.id), "bucket": "day"},
		)

		self.assertEqual(resp.status_code, 200)
		stats = {s["participant_id"]: s for s in resp.data["participant_stats"]}
		self.assertNotIn(str(self.alice.id), stats)
		self.assertIn(str(self.bob.id), stats)
		self.assertAlmostEqual(float(stats[str(self.bob.id)]["total_consumed_kwh"]), 5.0, places=6)
		self.assertAlmostEqual(float(resp.data["totals"]["consumed_kwh"]), 5.0, places=6)


class ParticipantImportRestrictionTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.participant_user = make_user("import_participant", UserRole.USER)
		auth(self.client, self.participant_user)

	def test_participant_cannot_list_import_logs(self):
		resp = self.client.get("/api/v1/metering/import-logs/")
		self.assertEqual(resp.status_code, 403)

	def test_participant_cannot_preview_csv_import(self):
		resp = self.client.post("/api/v1/metering/import/preview-csv/")
		self.assertEqual(resp.status_code, 403)

	def test_participant_cannot_upload_csv_import(self):
		resp = self.client.post("/api/v1/metering/import/csv/")
		self.assertEqual(resp.status_code, 403)


class MeteringRawDataEndpointTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("rawdata_owner", UserRole.USER)
		self.participant_user = make_user("rawdata_participant", UserRole.USER)

		self.zev = create_managed_zev(name="RawData ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="R")
		self.participant = Participant.objects.create(
			zev=self.zev,
			user=self.participant_user,
			first_name="Raw",
			last_name="Data",
			email="raw.data@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.metering_point = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-RAW-1",
			meter_type=MeteringPointType.BIDIRECTIONAL,
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=self.participant,
			valid_from=date(2026, 1, 1),
		)

		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("1.2500"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("0.7500"),
			direction=ReadingDirection.OUT,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 0, 15, tzinfo=timezone.utc),
			energy_kwh=Decimal("2.0000"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def _csv(self, *, accept="*/*", **overrides):
		return self.client.get("/api/v1/metering/readings/raw-data-csv/", {
			"metering_point": str(self.metering_point.id),
			"date_from": "2026-01-01",
			"date_to": "2026-01-02",
			**overrides,
		}, HTTP_ACCEPT=accept)

	def _csv_lines(self, **overrides):
		response = self._csv(**overrides)
		self.assertEqual(response.status_code, 200)
		self.assertTrue(response["Content-Type"].startswith("text/csv"))
		self.assertEqual(response["Content-Disposition"], 'attachment; filename="readings.csv"')
		self.assertEqual(response["Cache-Control"], "private, no-store")
		return b"".join(response.streaming_content).decode().splitlines()

	def test_csv_exports_only_the_selected_meter_in_timestamp_and_direction_order(self):
		auth(self.client, self.owner)
		other = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-RAW-2", meter_type=MeteringPointType.BIDIRECTIONAL,
		)
		instant = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
		MeterReading.objects.create(metering_point=other, timestamp=instant, energy_kwh=10)
		MeterReading.objects.create(
			metering_point=self.metering_point, timestamp=instant, energy_kwh=Decimal("0.1234"),
			resolution=ReadingResolution.HOURLY, import_source="sdatch", condition="56",
			source_document_id="private",
		)
		self.assertEqual(self._csv_lines(accept="text/csv"), [
			"timestamp,direction,energy_kwh,resolution,import_source,condition",
			"2026-01-01T01:00:00+01:00,in,1.2500,15min,csv,",
			"2026-01-01T13:00:00+01:00,in,0.1234,hourly,sdatch,56",
			"2026-01-01T13:00:00+01:00,out,0.7500,15min,csv,",
			"2026-01-02T01:15:00+01:00,in,2.0000,15min,csv,",
		])

	def test_csv_viewer_sees_both_repeated_hours_within_swiss_day(self):
		viewer = make_user("rawdata_viewer", UserRole.USER)
		ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)
		auth(self.client, viewer)
		midnight = datetime(2026, 10, 25, tzinfo=timezone.utc)
		for hour in (-3, -2, 0, 1, 22, 23):
			MeterReading.objects.create(
				metering_point=self.metering_point, timestamp=midnight + timedelta(hours=hour), energy_kwh=1,
			)
		lines = self._csv_lines(date_from="2026-10-25", date_to="2026-10-25")
		self.assertEqual([line.split(",")[0] for line in lines[1:]], [
			"2026-10-25T00:00:00+02:00", "2026-10-25T02:00:00+02:00",
			"2026-10-25T02:00:00+01:00", "2026-10-25T23:00:00+01:00",
		])

	def test_csv_respects_assignment_and_community_access(self):
		MeteringPointAssignment.objects.filter(metering_point=self.metering_point).update(valid_to=date(2026, 1, 1))
		auth(self.client, self.participant_user)
		header = "timestamp,direction,energy_kwh,resolution,import_source,condition"
		self.assertEqual(self._csv_lines(), [
			header,
			"2026-01-01T01:00:00+01:00,in,1.2500,15min,csv,",
			"2026-01-01T13:00:00+01:00,out,0.7500,15min,csv,",
		])
		self.assertEqual(self._csv_lines(date_from="2026-01-02"), [header])
		auth(self.client, make_user("rawdata_unrelated", UserRole.USER))
		self.assertEqual(self._csv_lines(), [header])

	def test_csv_excludes_another_participants_meter_and_other_communities(self):
		other = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-RAW-OTHER", meter_type=MeteringPointType.CONSUMPTION,
		)
		participant = Participant.objects.create(
			zev=self.zev, first_name="Other", last_name="Holder", email="other@example.com", valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(metering_point=other, participant=participant, valid_from=date(2026, 1, 1))
		MeterReading.objects.create(metering_point=other, timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc), energy_kwh=5)
		auth(self.client, self.participant_user)
		self.assertEqual(self._csv_lines(metering_point=str(other.id))[1:], [])

		viewer = make_user("rawdata_foreign_viewer", UserRole.USER)
		foreign = create_managed_zev(name="Other ZEV", zev_type="vzev", invoice_prefix="F")
		ZevAccessGrant.objects.create(zev=foreign, user=viewer, role=ZevAccessRole.VIEWER)
		auth(self.client, viewer)
		self.assertEqual(self._csv_lines()[1:], [])

	def test_csv_limit_counts_both_dates_and_returns_json_errors_for_csv_clients(self):
		auth(self.client, self.owner)
		last_day = date(2026, 1, 1) + timedelta(days=3659)
		self.assertEqual(len(self._csv_lines(date_to=last_day.isoformat())), 4)
		response = self._csv(accept="text/csv", date_to=(last_day + timedelta(days=1)).isoformat())
		self.assertEqual(response.status_code, 400)
		self.assertIn("3660", response.json()["date_to"][0])
		self.assertEqual(self._csv(accept="application/pdf").status_code, 406)

	def test_csv_requires_authentication_meter_and_valid_range(self):
		self.assertEqual(self._csv().status_code, 401)
		auth(self.client, self.owner)
		for params in (
			{"metering_point": ""}, {"metering_point": "__zev_total__"}, {"date_from": ""},
			{"date_to": "bad"}, {"date_from": "2026-01-03"}, {"date_from": "9999-12-31", "date_to": "9999-12-31"},
		):
			with self.subTest(params=params):
				self.assertEqual(self._csv(**params).status_code, 400)

	def test_csv_escapes_unexpected_formula_codes_but_preserves_negative_energy(self):
		auth(self.client, self.owner)
		for code in ("=1+2", "\t+1", "＝1+2"):
			with self.subTest(code=code):
				MeterReading.objects.filter(direction="out").update(condition=code, energy_kwh=Decimal("-1.2345"))
				self.assertIn(f"2026-01-01T13:00:00+01:00,out,-1.2345,15min,csv,'{code}", self._csv_lines())

	def test_owner_gets_daily_grouped_raw_rows(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/raw-data/",
			{
				"metering_point": str(self.metering_point.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-02",
			},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data), 2)

		first_day = resp.data[0]
		self.assertEqual(first_day["date"], "2026-01-01")
		self.assertEqual(first_day["readings_count"], 2)
		self.assertAlmostEqual(float(first_day["in_kwh"]), 1.25, places=6)
		self.assertAlmostEqual(float(first_day["out_kwh"]), 0.75, places=6)
		# Summary mode omits the per-reading payload to keep it small.
		self.assertNotIn("readings", first_day)

		second_day = resp.data[1]
		self.assertEqual(second_day["date"], "2026-01-02")
		self.assertEqual(second_day["readings_count"], 1)
		self.assertAlmostEqual(float(second_day["in_kwh"]), 2.0, places=6)
		self.assertAlmostEqual(float(second_day["out_kwh"]), 0.0, places=6)

	def test_detail_mode_returns_single_day_readings(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/raw-data/",
			{
				"metering_point": str(self.metering_point.id),
				"date": "2026-01-01",
			},
		)

		self.assertEqual(resp.status_code, 200)
		# Only 2026-01-01's readings, ordered by timestamp — the 2026-01-02 reading is excluded.
		self.assertEqual(len(resp.data), 2)
		self.assertEqual(resp.data[0]["direction"], "in")
		self.assertAlmostEqual(float(resp.data[0]["energy_kwh"]), 1.25, places=6)
		self.assertEqual(resp.data[1]["direction"], "out")
		self.assertAlmostEqual(float(resp.data[1]["energy_kwh"]), 0.75, places=6)

	def test_participant_can_read_own_metering_point_raw_rows(self):
		auth(self.client, self.participant_user)
		resp = self.client.get(
			"/api/v1/metering/readings/raw-data/",
			{
				"metering_point": str(self.metering_point.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-02",
			},
		)
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data), 2)

	def test_rejects_invalid_metering_point(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/raw-data/",
			{"metering_point": "__zev_total__"},
		)
		self.assertEqual(resp.status_code, 400)

	def test_rejects_invalid_date_from(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/raw-data/",
			{"metering_point": str(self.metering_point.id), "date_from": "not-a-date"},
		)
		self.assertEqual(resp.status_code, 400)

	def test_rejects_invalid_detail_date(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/raw-data/",
			{"metering_point": str(self.metering_point.id), "date": "not-a-date"},
		)
		self.assertEqual(resp.status_code, 400)

class DataQualityStatusTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("dq_owner", UserRole.USER)
		self.participant_user = make_user("dq_participant", UserRole.USER)

		self.zev = create_managed_zev(name="DQ ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="DQ")
		self.participant = Participant.objects.create(
			zev=self.zev,
			user=self.participant_user,
			first_name="Bob",
			last_name="Monitor",
			email="bob@example.com",
			valid_from=date(2026, 1, 1),
		)

		self.metering_point = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-DQ-001",
			meter_type=MeteringPointType.CONSUMPTION,
		)

		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=self.participant,
			valid_from=date(2026, 1, 1),
		)

	def test_owner_can_check_data_quality_status(self):
		"""ZEV owner can view data quality status for their ZEV."""
		auth(self.client, self.owner)

		# Add readings on days 2 and 5 (gap on days 3-4)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.5"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("15.2"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		# Query for Jan 1-7
		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data["metering_points"]), 1)
		
		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["meter_id"], "CH-DQ-001")
		self.assertEqual(mp_status["data_completeness"], 28)  # 2 of 7 days
		self.assertEqual(mp_status["severity"], "red")
		self.assertEqual(len(mp_status["gaps"]), 3)  # 3 gaps: [1], [3-4], [6-7]
		self.assertIn(date(2026, 1, 3), [date.fromisoformat(g["start_date"]) for g in mp_status["gaps"]])

	def test_participant_can_check_own_metering_point_quality(self):
		"""Participant can view data quality for own readings."""
		auth(self.client, self.participant_user)

		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("20.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-05"},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertGreater(len(resp.data["metering_points"]), 0)

	def test_default_date_range_is_30_complete_days(self):
		"""Without date parameters, defaults to the 30 days ending yesterday."""
		auth(self.client, self.owner)

		today = date.today()
		resp = self.client.get("/api/v1/metering/readings/data-quality-status/")
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["date_from"], (today - timedelta(days=30)).isoformat())
		self.assertEqual(resp.data["date_to"], (today - timedelta(days=1)).isoformat())
		self.assertEqual(resp.data["metering_points"][0]["total_days"], 30)

	def test_default_date_to_never_precedes_date_from(self):
		"""A lone date_from of today still yields a one-day window."""
		auth(self.client, self.owner)

		today = date.today().isoformat()
		resp = self.client.get("/api/v1/metering/readings/data-quality-status/", {"date_from": today})
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["date_to"], today)
		self.assertEqual(resp.data["metering_points"][0]["total_days"], 1)

	def test_fully_assigned_readings_report_no_unassigned(self):
		"""Readings covered by an active assignment are not flagged."""
		auth(self.client, self.owner)

		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["unassigned_readings"], 0)
		self.assertEqual(mp_status["unassigned_days"], 0)

	def test_community_meter_does_not_look_unassigned_in_data_quality(self):
		"""A community-allocated assignment is still a real assignment: the
		holder-less flag (participant_on, kept literal for shared metering
		points — docs/specs/2026-08-shared-metering-points.md §5.4) must not
		mistake it for a gap."""
		auth(self.client, self.owner)

		MeteringPointAssignment.objects.filter(
			metering_point=self.metering_point, participant=self.participant,
		).update(allocation_mode=AllocationMode.COMMUNITY)

		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["unassigned_readings"], 0)
		self.assertEqual(mp_status["unassigned_days"], 0)

	def test_holderless_meter_flags_every_reading(self):
		"""A metering point with no assignment flags all of its readings (ADR 0013)."""
		auth(self.client, self.owner)

		holderless = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-DQ-002",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)
		for day in (2, 3):
			MeterReading.objects.create(
				metering_point=holderless,
				timestamp=datetime(2026, 1, day, 12, 0, tzinfo=timezone.utc),
				energy_kwh=Decimal("5.0"),
				direction=ReadingDirection.IN,
				resolution=ReadingResolution.DAILY,
			)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		by_meter = {mp["meter_id"]: mp for mp in resp.data["metering_points"]}
		self.assertEqual(by_meter["CH-DQ-002"]["unassigned_readings"], 2)
		self.assertEqual(by_meter["CH-DQ-002"]["unassigned_days"], 2)
		self.assertEqual(by_meter["CH-DQ-001"]["unassigned_readings"], 0)

	def test_assignment_gap_readings_are_flagged_unassigned(self):
		"""Readings after an assignment ends have no holder and are flagged."""
		auth(self.client, self.owner)

		assignment = MeteringPointAssignment.objects.get(metering_point=self.metering_point)
		assignment.valid_to = date(2026, 1, 3)
		assignment.save()

		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 5, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("12.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["unassigned_readings"], 1)
		self.assertEqual(mp_status["unassigned_days"], 1)

	def test_overlapping_windows_flag_only_the_corrupt_meter(self):
		"""One corrupt meter degrades to one flagged row; the rest still report.

		Inserted via ``bulk_create`` so it bypasses the model's ``save()``
		non-overlap guard, mirroring a direct-DB corrupt write.
		"""
		auth(self.client, self.owner)

		MeteringPointAssignment.objects.bulk_create([
			MeteringPointAssignment(
				metering_point=self.metering_point,
				participant=self.participant,
				valid_from=date(2026, 1, 3),
			)
		])

		healthy = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-DQ-003",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=healthy,
			participant=self.participant,
			valid_from=date(2026, 1, 1),
		)
		for mp in (self.metering_point, healthy):
			for day in (2, 5):
				MeterReading.objects.create(
					metering_point=mp,
					timestamp=datetime(2026, 1, day, 12, 0, tzinfo=timezone.utc),
					energy_kwh=Decimal("10.0"),
					direction=ReadingDirection.IN,
					resolution=ReadingResolution.DAILY,
				)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		by_meter = {mp["meter_id"]: mp for mp in resp.data["metering_points"]}
		corrupt = by_meter["CH-DQ-001"]
		self.assertTrue(corrupt["assignment_overlap"])
		self.assertEqual(corrupt["unassigned_readings"], 0)
		self.assertEqual(corrupt["unassigned_days"], 0)
		self.assertEqual(corrupt["data_completeness"], 28)
		self.assertEqual(len(corrupt["gaps"]), 3)
		healthy_status = by_meter["CH-DQ-003"]
		self.assertFalse(healthy_status["assignment_overlap"])
		self.assertEqual(healthy_status["unassigned_readings"], 0)
		self.assertEqual(healthy_status["data_completeness"], 28)

	def test_metering_point_filter_narrows_to_one_meter(self):
		"""``metering_point`` query param narrows the result to a single meter (#633)."""
		auth(self.client, self.owner)

		other = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-DQ-OTHER",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)
		MeterReading.objects.create(
			metering_point=other,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("5.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{
				"date_from": "2026-01-01",
				"date_to": "2026-01-07",
				"metering_point": str(other.id),
			},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data["metering_points"]), 1)
		self.assertEqual(resp.data["metering_points"][0]["meter_id"], "CH-DQ-OTHER")

	def test_meter_with_no_readings_still_reported_as_red(self):
		"""A metering point with zero readings is the worst case, not an
		invisible one (#634): it must still appear, at 0% complete."""
		auth(self.client, self.owner)

		MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-DQ-UNTOUCHED",
			meter_type=MeteringPointType.CONSUMPTION,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		by_meter = {mp["meter_id"]: mp for mp in resp.data["metering_points"]}
		self.assertIn("CH-DQ-UNTOUCHED", by_meter)
		untouched_status = by_meter["CH-DQ-UNTOUCHED"]
		self.assertEqual(untouched_status["data_completeness"], 0)
		self.assertEqual(untouched_status["severity"], "red")

	def test_meter_with_no_readings_visible_to_participant_only_if_assigned(self):
		"""A participant only sees an unread meter once they hold it — no
		leakage of other holders' empty meters via the zero-reading fix."""
		auth(self.client, self.participant_user)

		MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-DQ-UNRELATED",
			meter_type=MeteringPointType.CONSUMPTION,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		meter_ids = {mp["meter_id"] for mp in resp.data["metering_points"]}
		self.assertIn("CH-DQ-001", meter_ids)
		self.assertNotIn("CH-DQ-UNRELATED", meter_ids)

	def test_invalid_zev_id_returns_400(self):
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"zev_id": "not-a-uuid"},
		)

		self.assertEqual(resp.status_code, 400)

	def test_invalid_metering_point_returns_400(self):
		"""A stray non-UUID value (e.g. the chart tab's whole-ZEV-total
		sentinel leaking through, #671) must 400, not 500."""
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"metering_point": "__zev_total__"},
		)

		self.assertEqual(resp.status_code, 400)

	def test_invalid_date_from_returns_400(self):
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "not-a-date"},
		)

		self.assertEqual(resp.status_code, 400)

	def test_participant_name_reflects_period_holder_not_todays_holder(self):
		"""Reviewing a past period shows who held the meter *then*, not
		whoever has since moved in (#639)."""
		auth(self.client, self.owner)

		assignment = MeteringPointAssignment.objects.get(metering_point=self.metering_point)
		assignment.valid_to = date(2026, 1, 15)
		assignment.save()

		successor = Participant.objects.create(
			zev=self.zev,
			first_name="Carol",
			last_name="Successor",
			email="carol@example.com",
			valid_from=date(2026, 1, 16),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=successor,
			valid_from=date(2026, 1, 16),
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-15"},
		)

		self.assertEqual(resp.status_code, 200)
		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["participant_name"], "Bob Monitor")

	def test_participant_name_uses_most_recent_holder_within_a_mixed_period(self):
		"""When the meter changed hands mid-period, the more recent of the
		two in-period holders is shown."""
		auth(self.client, self.owner)

		assignment = MeteringPointAssignment.objects.get(metering_point=self.metering_point)
		assignment.valid_to = date(2026, 1, 15)
		assignment.save()

		successor = Participant.objects.create(
			zev=self.zev,
			first_name="Carol",
			last_name="Successor",
			email="carol2@example.com",
			valid_from=date(2026, 1, 16),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=successor,
			valid_from=date(2026, 1, 16),
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-20"},
		)

		self.assertEqual(resp.status_code, 200)
		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["participant_name"], "Carol Successor")
		self.assertTrue(mp_status["has_period_assignment"])

	def test_participant_name_unassigned_when_no_assignment_overlaps_period(self):
		auth(self.client, self.owner)

		MeteringPointAssignment.objects.filter(metering_point=self.metering_point).delete()
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("10.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.DAILY,
		)

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		self.assertEqual(resp.status_code, 200)
		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["participant_name"], "Unassigned")
		self.assertFalse(mp_status["has_period_assignment"])

	def _reading(self, metering_point, ts):
		MeterReading.objects.create(
			metering_point=metering_point,
			timestamp=ts,
			energy_kwh=Decimal("1.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def test_readings_are_bucketed_by_swiss_civil_day(self):
		"""23:30 UTC on Jan 1 is 00:30 on Jan 2 in Zurich, so it counts for Jan 2."""
		auth(self.client, self.owner)
		self._reading(self.metering_point, datetime(2026, 1, 1, 23, 30, tzinfo=timezone.utc))

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-03"},
		)

		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["days_with_data"], 1)
		self.assertEqual(
			[(g["start_date"], g["end_date"], g["kind"]) for g in mp_status["gaps"]],
			[("2026-01-01", "2026-01-01", "missing"), ("2026-01-02", "2026-01-02", "partial"),
			 ("2026-01-03", "2026-01-03", "missing")],
		)

	def test_unassigned_readings_count_every_reading_of_a_day(self):
		auth(self.client, self.owner)
		MeteringPointAssignment.objects.filter(metering_point=self.metering_point).delete()
		for hour in (10, 11, 12):
			self._reading(self.metering_point, datetime(2026, 1, 2, hour, 0, tzinfo=timezone.utc))

		resp = self.client.get(
			"/api/v1/metering/readings/data-quality-status/",
			{"date_from": "2026-01-01", "date_to": "2026-01-07"},
		)

		mp_status = resp.data["metering_points"][0]
		self.assertEqual(mp_status["unassigned_days"], 1)
		self.assertEqual(mp_status["unassigned_readings"], 3)

	def test_readings_are_read_in_one_query_regardless_of_meter_count(self):
		auth(self.client, self.owner)

		def reading_queries(extra_meters):
			for i in range(extra_meters):
				mp = MeteringPoint.objects.create(
					zev=self.zev,
					meter_id=f"CH-DQ-EXTRA-{extra_meters}-{i}",
					meter_type=MeteringPointType.CONSUMPTION,
				)
				self._reading(mp, datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc))
			with CaptureQueriesContext(connection) as ctx:
				resp = self.client.get(
					"/api/v1/metering/readings/data-quality-status/",
					{"date_from": "2026-01-01", "date_to": "2026-01-07"},
				)
			self.assertEqual(resp.status_code, 200)
			return sum('"metering_meterreading"' in q["sql"] for q in ctx.captured_queries)

		self.assertEqual(reading_queries(0), 1)
		self.assertEqual(reading_queries(4), 1)


class ChartDataEndpointTests(TestCase):
	"""Regression cover for /metering/readings/chart-data/.

	Guards both aggregation availability and UTC bucket semantics at civil-date,
	month, and DST boundaries.
	"""

	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("chart_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Chart ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="C")
		self.mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-CHART-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		for hour, kwh in ((0, "1.5"), (1, "2.5")):
			MeterReading.objects.create(
				metering_point=self.mp,
				timestamp=datetime(2026, 4, 1, hour, 0, tzinfo=timezone.utc),
				energy_kwh=Decimal(kwh),
				direction=ReadingDirection.IN,
				resolution=ReadingResolution.FIFTEEN_MIN,
			)

	def test_chart_data_aggregates_readings_into_buckets(self):
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"metering_point": str(self.mp.id), "date_from": "2026-04-01", "date_to": "2026-04-01"},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data), 1)
		# Both readings fall in the same day bucket and must be summed.
		self.assertAlmostEqual(resp.data[0]["in_kwh"], 4.0)
		self.assertAlmostEqual(resp.data[0]["out_kwh"], 0.0)

	def test_daily_bucket_uses_the_same_civil_day_as_raw_data(self):
		MeterReading.objects.create(
			metering_point=self.mp,
			timestamp=datetime(2026, 1, 1, 23, 30, tzinfo=ZURICH),
			energy_kwh=Decimal("1.0000"),
			direction=ReadingDirection.IN,
		)
		auth(self.client, self.owner)

		params = {
			"metering_point": str(self.mp.id),
			"date_from": "2026-01-01",
			"date_to": "2026-01-01",
		}
		chart_resp = self.client.get("/api/v1/metering/readings/chart-data/", params)
		raw_resp = self.client.get("/api/v1/metering/readings/raw-data/", params)

		self.assertEqual(chart_resp.status_code, 200)
		self.assertEqual(raw_resp.status_code, 200)
		self.assertEqual(chart_resp.data, [{
			"bucket": "2026-01-01T00:00:00+01:00",
			"in_kwh": 1.0,
			"out_kwh": 0.0,
		}])
		self.assertEqual(raw_resp.data[0]["date"], "2026-01-01")
		self.assertEqual(chart_resp.data[0]["in_kwh"], raw_resp.data[0]["in_kwh"])

	def test_month_bucket_does_not_cross_the_civil_month_boundary(self):
		MeterReading.objects.create(
			metering_point=self.mp,
			timestamp=datetime(2026, 1, 31, 23, 30, tzinfo=ZURICH),
			energy_kwh=Decimal("1.0000"),
			direction=ReadingDirection.IN,
		)
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{
				"metering_point": str(self.mp.id),
				"date_from": "2026-01-01",
				"date_to": "2026-01-31",
				"bucket": "month",
			},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data, [{
			"bucket": "2026-01-01T00:00:00+01:00",
			"in_kwh": 1.0,
			"out_kwh": 0.0,
		}])

	def test_hour_buckets_remain_distinct_across_dst_transitions(self):
		auth(self.client, self.owner)
		for day, timestamps in (
			("2026-03-29", ((0, 30), (1, 30))),
			("2026-10-25", ((0, 30), (1, 30))),
		):
			with self.subTest(day=day):
				month, day_of_month = map(int, day[5:].split("-"))
				for hour, minute in timestamps:
					MeterReading.objects.create(
						metering_point=self.mp,
						timestamp=datetime(2026, month, day_of_month, hour, minute, tzinfo=timezone.utc),
						energy_kwh=Decimal("1.0000"),
						direction=ReadingDirection.IN,
					)

				resp = self.client.get(
					"/api/v1/metering/readings/chart-data/",
					{
						"metering_point": str(self.mp.id),
						"date_from": day,
						"date_to": day,
						"bucket": "hour",
					},
				)

				self.assertEqual(resp.status_code, 200)
				self.assertEqual(
					[row["bucket"] for row in resp.data],
					[
						f"{day}T00:00:00+00:00",
						f"{day}T01:00:00+00:00",
					],
				)
				self.assertEqual([row["in_kwh"] for row in resp.data], [1.0, 1.0])

	def test_chart_data_requires_metering_point(self):
		auth(self.client, self.owner)

		resp = self.client.get("/api/v1/metering/readings/chart-data/")

		self.assertEqual(resp.status_code, 400)

	def test_chart_data_zev_id_aggregates_across_metering_points(self):
		"""zev_id sums every metering point in the ZEV into one series (#650)."""
		second_mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-CHART-2",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		MeterReading.objects.create(
			metering_point=second_mp,
			timestamp=datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("3.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"zev_id": str(self.zev.id), "date_from": "2026-04-01", "date_to": "2026-04-01"},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data), 1)
		# self.mp's 1.5 + 2.5 (from setUp) plus second_mp's 3.0.
		self.assertAlmostEqual(resp.data[0]["in_kwh"], 7.0)

	def test_chart_data_zev_id_excludes_other_zevs(self):
		other_owner = make_user("chart_other_owner", UserRole.USER)
		other_zev = create_managed_zev(name="Other ZEV", owner=other_owner, zev_type="vzev", invoice_prefix="O")
		other_mp = MeteringPoint.objects.create(
			zev=other_zev,
			meter_id="CH-CHART-OTHER",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		MeterReading.objects.create(
			metering_point=other_mp,
			timestamp=datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("99.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"zev_id": str(self.zev.id), "date_from": "2026-04-01", "date_to": "2026-04-01"},
		)

		self.assertEqual(resp.status_code, 200)
		# Only self.mp's own 1.5 + 2.5 — the other ZEV's 99.0 must not appear.
		self.assertAlmostEqual(resp.data[0]["in_kwh"], 4.0)

	def test_chart_data_zev_id_respects_participant_scoping(self):
		"""A participant querying zev_id still only sees their own assigned
		meters summed in, not every meter in the ZEV."""
		participant_user = make_user("chart_participant", UserRole.USER)
		participant = Participant.objects.create(
			zev=self.zev,
			user=participant_user,
			first_name="Anna",
			last_name="Participant",
			email="anna.chart@example.com",
			valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=participant,
			valid_from=date(2026, 1, 1),
		)
		# A second, unassigned-to-this-participant metering point in the same ZEV.
		unowned_mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-CHART-UNOWNED",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		MeterReading.objects.create(
			metering_point=unowned_mp,
			timestamp=datetime(2026, 4, 1, 0, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("50.0"),
			direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		auth(self.client, participant_user)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"zev_id": str(self.zev.id), "date_from": "2026-04-01", "date_to": "2026-04-01"},
		)

		self.assertEqual(resp.status_code, 200)
		# Only the participant's own assigned meter (1.5 + 2.5) — not the other meter's 50.0.
		self.assertAlmostEqual(resp.data[0]["in_kwh"], 4.0)

	def test_chart_data_metering_point_and_zev_id_combine_as_a_narrowing_filter(self):
		"""metering_point + zev_id together mean "this meter, but only if it's
		in this ZEV" — a defensive combination, not aggregate mode; matches
		zev_id's existing behavior on every other endpoint via
		ZevScopedQuerySetMixin (see test_reading_visibility.py)."""
		auth(self.client, self.owner)

		matching = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"metering_point": str(self.mp.id), "zev_id": str(self.zev.id), "date_from": "2026-04-01", "date_to": "2026-04-01"},
		)
		self.assertEqual(matching.status_code, 200)
		self.assertAlmostEqual(matching.data[0]["in_kwh"], 4.0)

		other_zev = create_managed_zev(name="Unrelated ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="U")
		mismatched = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"metering_point": str(self.mp.id), "zev_id": str(other_zev.id), "date_from": "2026-04-01", "date_to": "2026-04-01"},
		)
		self.assertEqual(mismatched.status_code, 200)
		self.assertEqual(mismatched.data, [])

	def test_chart_data_zev_id_totals_every_reading_for_a_viewer_and_none_for_an_outsider(self):
		"""A viewer grant shows the whole ZEV, even a disabled one and even when
		the viewer also participates in it holding no meter; a caller without
		access to the ZEV gets no readings."""
		viewer = make_user("chart_viewer", UserRole.USER)
		ZevAccessGrant.objects.create(zev=self.zev, user=viewer, role=ZevAccessRole.VIEWER)
		Participant.objects.create(
			zev=self.zev, user=viewer, first_name="Vera", last_name="Viewer",
			email="vera.chart@example.com", valid_from=date(2026, 1, 1),
		)
		self.zev.disabled_at = datetime(2026, 5, 1, tzinfo=timezone.utc)
		self.zev.save(update_fields=["disabled_at"])
		params = {"zev_id": str(self.zev.id), "date_from": "2026-04-01", "date_to": "2026-04-01"}

		auth(self.client, viewer)
		resp = self.client.get("/api/v1/metering/readings/chart-data/", params)
		self.assertEqual(resp.status_code, 200)
		self.assertAlmostEqual(resp.data[0]["in_kwh"], 4.0)

		auth(self.client, make_user("chart_outsider", UserRole.USER))
		resp = self.client.get("/api/v1/metering/readings/chart-data/", params)
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data, [])

	def test_chart_data_rejects_invalid_zev_id(self):
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"zev_id": "not-a-uuid"},
		)

		self.assertEqual(resp.status_code, 400)

	def test_chart_data_rejects_invalid_metering_point(self):
		"""A stray non-UUID value (e.g. the chart tab's whole-ZEV-total
		sentinel leaking through, #671) must 400, not 500."""
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"metering_point": "__zev_total__"},
		)

		self.assertEqual(resp.status_code, 400)

	def test_chart_data_rejects_invalid_date_from(self):
		auth(self.client, self.owner)

		resp = self.client.get(
			"/api/v1/metering/readings/chart-data/",
			{"metering_point": str(self.mp.id), "date_from": "not-a-date"},
		)

		self.assertEqual(resp.status_code, 400)


class SharedMeteringDashboardTests(TestCase):
	"""A community-allocated meter distributes its energy across every eligible
	participant by weight in the dashboards and hourly profile, instead of
	being attributed wholly to its holder of record (shared metering points,
	docs/specs/2026-08-shared-metering-points.md §7.7)."""

	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("sm_dash_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Shared Dash ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="SD")

		self.alice_user = make_user("sm_dash_alice", UserRole.USER)
		self.alice = Participant.objects.create(
			zev=self.zev, user=self.alice_user, first_name="Alice", last_name="Muster",
			email="sm.alice@example.com", valid_from=date(2026, 1, 1), allocation_weight=Decimal("3"),
		)
		self.bob = Participant.objects.create(
			zev=self.zev, first_name="Bob", last_name="Beispiel",
			email="sm.bob@example.com", valid_from=date(2026, 1, 1), allocation_weight=Decimal("1"),
		)

		self.community_mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-SD-COMMUNITY-1", meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.community_mp, participant=self.alice,
			valid_from=date(2026, 1, 1), allocation_mode=AllocationMode.COMMUNITY,
		)
		MeterReading.objects.create(
			metering_point=self.community_mp,
			timestamp=datetime(2026, 1, 1, 12, 0, tzinfo=ZURICH),
			energy_kwh=Decimal("8.0000"), direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def test_owner_dashboard_distributes_community_energy_by_weight(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"zev_id": str(self.zev.id), "date_from": "2026-01-01", "date_to": "2026-01-01", "bucket": "day"},
		)

		self.assertEqual(resp.status_code, 200)
		by_id = {s["participant_id"]: s for s in resp.data["participant_stats"]}
		self.assertEqual(set(by_id), {str(self.alice.id), str(self.bob.id)})
		# Alice weight 3, Bob weight 1 of 4 total: 8 kWh split 6 / 2 — the holder
		# (Alice) gets her weighted share, not the whole reading.
		self.assertAlmostEqual(by_id[str(self.alice.id)]["total_consumed_kwh"], 6.0)
		self.assertAlmostEqual(by_id[str(self.bob.id)]["total_consumed_kwh"], 2.0)
		self.assertEqual(by_id[str(self.bob.id)]["participant_name"], "Bob Beispiel")

	def test_dashboards_name_an_organisation_not_its_contact(self):
		bob_user = make_user("sm_dash_org", UserRole.USER)
		self.bob.user = bob_user
		self.bob.kind = PartyKind.ORGANISATION
		self.bob.organisation_name = "Soleil SA"
		self.bob.save()
		period = {"date_from": "2026-01-01", "date_to": "2026-01-01", "bucket": "day"}

		for user, params, key in (
			(self.owner, {"zev_id": str(self.zev.id)}, "participant_stats"),
			(bob_user, {}, "zev_participant_stats"),
		):
			with self.subTest(key):
				auth(self.client, user)
				resp = self.client.get("/api/v1/metering/readings/dashboard-summary/", {**params, **period})
				names = {s["participant_id"]: s["participant_name"] for s in resp.data[key]}
				self.assertEqual(names[str(self.bob.id)], "Soleil SA")

	def test_participant_dashboard_zev_wide_stats_show_a_community_only_participant(self):
		"""A member without a personal meter still consumes their community share."""
		bob_user = make_user("sm_dash_bob", UserRole.USER)
		self.bob.user = bob_user
		self.bob.save(update_fields=["user"])
		auth(self.client, bob_user)

		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"date_from": "2026-01-01", "date_to": "2026-01-01", "bucket": "day"},
		)

		self.assertEqual(resp.status_code, 200)
		self.assertAlmostEqual(resp.data["totals"]["total_consumed_kwh"], 2.0)
		self.assertAlmostEqual(resp.data["totals"]["imported_from_grid_kwh"], 2.0)
		self.assertAlmostEqual(resp.data["timeline"][0]["total_consumed_kwh"], 2.0)
		by_id = {s["participant_id"]: s for s in resp.data["zev_participant_stats"]}
		self.assertEqual(set(by_id), {str(self.alice.id), str(self.bob.id)})
		self.assertAlmostEqual(by_id[str(self.alice.id)]["total_consumed_kwh"], 6.0)
		self.assertAlmostEqual(by_id[str(self.bob.id)]["total_consumed_kwh"], 2.0)
		self.assertEqual(by_id[str(self.bob.id)]["participant_name"], "Bob Beispiel")
		self._assert_participant_totals_match_flow(resp.data)

	def _summary(self, user, **params):
		auth(self.client, user)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{
				"zev_id": str(self.zev.id), "date_from": "2026-01-01",
				"date_to": "2026-01-01", "bucket": "day", **params,
			},
		)
		self.assertEqual(resp.status_code, 200)
		return resp.data

	def _assert_participant_totals_match_flow(self, summary, participant_ids=None):
		participant_ids = (
			{str(pid) for pid in participant_ids}
			if participant_ids is not None else {summary["current_participant_id"]}
		)
		own_rows = [
			row for row in summary["zev_participant_stats"]
			if row["participant_id"] in participant_ids
		]
		self.assertEqual({row["participant_id"] for row in own_rows}, participant_ids)
		for total_key, flow_key in (
			("total_consumed_kwh", "total_consumed_kwh"),
			("consumed_from_zev_kwh", "from_zev_kwh"),
			("imported_from_grid_kwh", "from_grid_kwh"),
		):
			expected = sum(row[flow_key] for row in own_rows)
			self.assertAlmostEqual(summary["totals"][total_key], expected)
			self.assertAlmostEqual(
				sum(row[total_key] for row in summary["timeline"]), expected,
			)

	def _read(self, meter, ts, energy, direction=ReadingDirection.IN):
		MeterReading.objects.create(
			metering_point=meter, timestamp=ts, energy_kwh=Decimal(energy),
			direction=direction, resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def test_disabled_zev_is_excluded_from_participant_cards_timeline_and_flow(self):
		self.zev.disabled_at = datetime(2026, 1, 2, tzinfo=ZURICH)
		self.zev.save(update_fields=["disabled_at"])
		for params in ({}, {"zev_id": str(self.zev.id)}):
			with self.subTest(params=params):
				auth(self.client, self.alice_user)
				response = self.client.get(
					"/api/v1/metering/readings/dashboard-summary/",
					{"date_from": "2026-01-01", "date_to": "2026-01-01", **params},
				)
				self.assertEqual(response.status_code, 200)
				summary = response.data
				self.assertTrue(all(value == 0 for value in summary["totals"].values()))
				self.assertTrue(all(value == 0 for value in summary["zev_totals"].values()))
				self.assertEqual(summary["timeline"], [])
				self.assertEqual(summary["zev_participant_stats"], [])
				self.assertIsNone(summary["current_participant_id"])
				self.assertFalse(summary["has_behind_meter_generation"])
				self.assertFalse(summary["zev_has_behind_meter_generation"])

	def test_disabled_zev_is_excluded_from_participant_hourly_profile(self):
		self.zev.disabled_at = datetime(2026, 1, 2, tzinfo=ZURICH)
		self.zev.save(update_fields=["disabled_at"])
		auth(self.client, self.alice_user)
		for params in ({}, {"zev_id": str(self.zev.id)}):
			with self.subTest(params=params):
				response = self.client.get(
					"/api/v1/metering/readings/hourly-profile/",
					{"date_from": "2026-01-01", "date_to": "2026-01-01", **params},
				)
				self.assertEqual(response.status_code, 200)
				self.assertIsNone(response.data["hourly_profile"])

	def test_disabled_membership_does_not_hide_active_zev_consumption(self):
		self.zev.disabled_at = datetime(2026, 1, 2, tzinfo=ZURICH)
		self.zev.save(update_fields=["disabled_at"])
		active_zev = create_managed_zev(name="Active Dash ZEV", owner=self.owner, invoice_prefix="AD")
		participant = Participant.objects.create(
			zev=active_zev, user=self.alice_user, first_name="Alice", last_name="Active",
			email="sm.active@example.com", valid_from=date(2026, 1, 1),
		)
		meter = MeteringPoint.objects.create(
			zev=active_zev, meter_id="CH-SD-ACTIVE", meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=meter, participant=participant, valid_from=date(2026, 1, 1),
		)
		self._read(meter, datetime(2026, 1, 1, 12, tzinfo=ZURICH), "4")
		auth(self.client, self.alice_user)
		response = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"date_from": "2026-01-01", "date_to": "2026-01-01"},
		)
		self.assertEqual(response.status_code, 200)
		summary = response.data
		self.assertEqual(summary["totals"]["total_consumed_kwh"], 4.0)
		self.assertEqual(summary["zev_totals"]["consumed_kwh"], 4.0)
		self.assertEqual(summary["current_participant_id"], str(participant.id))
		self.assertEqual(len(summary["zev_participant_stats"]), 1)
		self._assert_participant_totals_match_flow(summary)
		profile_response = self.client.get(
			"/api/v1/metering/readings/hourly-profile/",
			{"date_from": "2026-01-01", "date_to": "2026-01-01"},
		)
		self.assertEqual(profile_response.status_code, 200)
		hour = next(row for row in profile_response.data["hourly_profile"] if row["hour"] == 12)
		self.assertEqual(hour["from_zev_kwh"], 0.0)
		self.assertEqual(hour["from_grid_kwh"], 4.0)

	def test_enabled_zevs_have_separate_energy_pools(self):
		MeterReading.objects.all().delete()
		MeteringPointAssignment.objects.filter(metering_point=self.community_mp).update(allocation_mode=AllocationMode.PERSONAL)
		other_zev = create_managed_zev(name="Other Dash ZEV", owner=self.owner, invoice_prefix="OD")
		producer = Participant.objects.create(
			zev=other_zev, user=self.alice_user, first_name="Alice", last_name="Producer",
			email="sm.producer@example.com", valid_from=date(2026, 1, 1),
		)
		production = MeteringPoint.objects.create(
			zev=other_zev, meter_id="CH-SD-OTHER-PV", meter_type=MeteringPointType.PRODUCTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=production, participant=producer, valid_from=date(2026, 1, 1),
		)
		ts = datetime(2026, 1, 1, 12, tzinfo=ZURICH)
		self._read(self.community_mp, ts, "10")
		self._read(production, ts, "10", ReadingDirection.OUT)
		auth(self.client, self.alice_user)
		for params, expected_consumption, expected_export, expected_ids in (
			({}, 10.0, 10.0, {self.alice.id, producer.id}),
			({"zev_id": str(self.zev.id)}, 10.0, 0.0, {self.alice.id}),
			({"zev_id": str(other_zev.id)}, 0.0, 10.0, {producer.id}),
		):
			with self.subTest(params=params):
				response = self.client.get(
					"/api/v1/metering/readings/dashboard-summary/",
					{"date_from": "2026-01-01", "date_to": "2026-01-01", **params},
				)
				self.assertEqual(response.status_code, 200)
				summary = response.data
				self.assertEqual(summary["totals"]["total_consumed_kwh"], expected_consumption)
				self.assertEqual(summary["totals"]["consumed_from_zev_kwh"], 0.0)
				self.assertEqual(summary["totals"]["imported_from_grid_kwh"], expected_consumption)
				self.assertEqual(summary["zev_totals"]["consumed_kwh"], expected_consumption)
				self.assertEqual(summary["zev_totals"]["produced_kwh"], expected_export)
				self.assertEqual(summary["zev_totals"]["imported_kwh"], expected_consumption)
				self.assertEqual(summary["zev_totals"]["exported_kwh"], expected_export)
				self._assert_participant_totals_match_flow(summary, expected_ids)

	def test_personal_and_community_consumption_reconciles_for_participants_and_manager(self):
		"""Cards, timeline and flow all include personal energy plus weighted shares."""
		bob_user = make_user("sm_dash_bob", UserRole.USER)
		self.bob.user = bob_user
		self.bob.save(update_fields=["user"])
		ts = datetime(2026, 1, 1, 12, tzinfo=ZURICH)
		for participant, energy in ((self.alice, "4"), (self.bob, "12")):
			meter = MeteringPoint.objects.create(
				zev=self.zev, meter_id=f"CH-SD-{participant.first_name}",
				meter_type=MeteringPointType.CONSUMPTION,
			)
			MeteringPointAssignment.objects.create(
				metering_point=meter, participant=participant, valid_from=date(2026, 1, 1),
			)
			self._read(meter, ts, energy)
		production = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-SD-PV", meter_type=MeteringPointType.PRODUCTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=production, participant=self.alice, valid_from=date(2026, 1, 1),
		)
		self._read(production, ts, "12", ReadingDirection.OUT)

		manager = self._summary(self.owner)
		self.assertAlmostEqual(manager["totals"]["consumed_kwh"], 24.0)
		self.assertAlmostEqual(manager["totals"]["produced_kwh"], 12.0)
		self.assertAlmostEqual(manager["totals"]["exported_kwh"], 0.0)
		for total_key, flow_key in (
			("consumed_kwh", "total_consumed_kwh"),
			("produced_kwh", "total_produced_kwh"),
			("imported_kwh", "from_grid_kwh"),
		):
			self.assertAlmostEqual(
				manager["totals"][total_key],
				sum(row[flow_key] for row in manager["participant_stats"]),
			)
		self.assertAlmostEqual(sum(row["from_zev_kwh"] for row in manager["participant_stats"]), 12.0)

		for participant, user, expected in (
			(self.alice, self.alice_user, 10.0), (self.bob, bob_user, 14.0),
		):
			with self.subTest(participant=participant.first_name):
				summary = self._summary(user)
				self.assertAlmostEqual(summary["totals"]["total_consumed_kwh"], expected)
				self.assertAlmostEqual(summary["totals"]["consumed_from_zev_kwh"], expected / 2)
				self.assertAlmostEqual(summary["totals"]["imported_from_grid_kwh"], expected / 2)
				self._assert_participant_totals_match_flow(summary)
				selected = self._summary(self.owner, participant_id=str(participant.id))
				self.assertAlmostEqual(selected["totals"]["consumed_kwh"], expected)
				self.assertAlmostEqual(selected["totals"]["imported_kwh"], expected / 2)
				self.assertEqual(selected["zev_totals"], manager["totals"])

	def test_community_share_uses_membership_on_each_reading_day(self):
		Participant.objects.create(
			zev=self.zev, first_name="Carol", last_name="Joiner", email="sm.carol@example.com",
			valid_from=date(2026, 1, 2), allocation_weight=Decimal("4"),
		)
		self._read(self.community_mp, datetime(2026, 1, 2, 12, tzinfo=ZURICH), "8")
		summary = self._summary(self.alice_user, date_to="2026-01-02")
		self.assertAlmostEqual(summary["totals"]["total_consumed_kwh"], 9.0)
		self.assertEqual([row["total_consumed_kwh"] for row in summary["timeline"]], [6.0, 3.0])
		self._assert_participant_totals_match_flow(summary)

	def test_personal_totals_sum_all_current_records_for_the_account(self):
		parking = Participant.objects.create(
			zev=self.zev, user=self.alice_user, party=self.alice.party,
			valid_from=date(2026, 1, 1), allocation_weight=Decimal("4"),
		)
		meter = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-SD-PARKING", meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=meter, participant=parking, valid_from=date(2026, 1, 1),
		)
		self._read(meter, datetime(2026, 1, 1, 12, tzinfo=ZURICH), "12")
		production = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-SD-ACCOUNT-PV", meter_type=MeteringPointType.PRODUCTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=production, participant=self.alice, valid_from=date(2026, 1, 1),
		)
		self._read(production, datetime(2026, 1, 1, 12, tzinfo=ZURICH), "10", ReadingDirection.OUT)
		self._read(self.community_mp, datetime(2026, 1, 2, 12, tzinfo=ZURICH), "8")
		self._read(production, datetime(2026, 1, 2, 12, tzinfo=ZURICH), "2", ReadingDirection.OUT)
		summary = self._summary(self.alice_user, date_to="2026-01-02")
		self.assertAlmostEqual(summary["totals"]["total_consumed_kwh"], 26.0)
		self.assertAlmostEqual(summary["totals"]["consumed_from_zev_kwh"], 11.25)
		self.assertAlmostEqual(summary["totals"]["imported_from_grid_kwh"], 14.75)
		self.assertEqual([row["total_consumed_kwh"] for row in summary["timeline"]], [19.0, 7.0])
		self.assertEqual(summary["current_participant_id"], str(min(self.alice.id, parking.id)))
		self._assert_participant_totals_match_flow(summary, {self.alice.id, parking.id})

	def test_community_assignment_gap_and_personal_transfer_are_not_double_counted(self):
		assignment = MeteringPointAssignment.objects.get(metering_point=self.community_mp)
		assignment.valid_to = date(2026, 1, 1)
		assignment.save(update_fields=["valid_to"])
		MeteringPointAssignment.objects.create(
			metering_point=self.community_mp, participant=self.bob, valid_from=date(2026, 1, 3),
		)
		for day in (2, 3):
			self._read(self.community_mp, datetime(2026, 1, day, 12, tzinfo=ZURICH), "8")
		summary = self._summary(self.alice_user, date_to="2026-01-03")
		self.assertAlmostEqual(summary["totals"]["total_consumed_kwh"], 6.0)
		self.assertAlmostEqual(summary["zev_totals"]["consumed_kwh"], 24.0)
		self.assertEqual(len(summary["timeline"]), 1)
		self._assert_participant_totals_match_flow(summary)
		manager = self._summary(self.owner, date_to="2026-01-03")
		by_id = {row["participant_id"]: row for row in manager["participant_stats"]}
		self.assertAlmostEqual(by_id[str(self.bob.id)]["total_consumed_kwh"], 10.0)

	def test_ended_participant_record_does_not_widen_personal_totals(self):
		"""A current membership does not restore access through an ended record."""
		former = Participant.objects.create(
			zev=self.zev, user=self.alice_user, first_name="Alice", last_name="Former",
			email="sm.former@example.com", valid_from=date(2026, 1, 1),
			valid_to=date(2026, 1, 31), allocation_weight=Decimal("4"),
		)
		meter = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-SD-FORMER", meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=meter, participant=former, valid_from=date(2026, 1, 1),
			valid_to=date(2026, 1, 31),
		)
		self._read(meter, datetime(2026, 1, 1, 12, tzinfo=ZURICH), "40")
		with patch("zev.access._today", return_value=date(2026, 2, 1)):
			summary = self._summary(self.alice_user)
		self.assertEqual(summary["current_participant_id"], str(self.alice.id))
		# The former record still participates in the historical community split.
		self.assertAlmostEqual(summary["totals"]["total_consumed_kwh"], 3.0)
		self._assert_participant_totals_match_flow(summary)

	def test_community_share_at_swiss_midnight_uses_the_civil_assignment_day(self):
		MeterReading.objects.all().delete()
		self._read(self.community_mp, datetime(2026, 1, 1, 0, tzinfo=ZURICH), "8")
		summary = self._summary(self.alice_user)
		self.assertAlmostEqual(summary["totals"]["total_consumed_kwh"], 6.0)
		self.assertTrue(summary["timeline"][0]["bucket"].startswith("2026-01-01"))
		self._assert_participant_totals_match_flow(summary)
		manager = self._summary(self.owner)
		self.assertAlmostEqual(manager["participant_stats"][0]["total_consumed_kwh"], 6.0)

	def test_community_consumption_respects_inclusive_swiss_period_end(self):
		self._read(self.community_mp, datetime(2026, 1, 1, 23, 45, tzinfo=ZURICH), "4")
		self._read(self.community_mp, datetime(2026, 1, 2, 0, tzinfo=ZURICH), "400")
		summary = self._summary(self.alice_user)
		self.assertAlmostEqual(summary["totals"]["total_consumed_kwh"], 9.0)
		self.assertAlmostEqual(summary["zev_totals"]["consumed_kwh"], 12.0)
		self._assert_participant_totals_match_flow(summary)

	def test_hourly_profile_distributes_community_energy_by_weight(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/hourly-profile/",
			{
				"zev_id": str(self.zev.id), "participant_id": str(self.bob.id),
				"date_from": "2026-01-01", "date_to": "2026-01-01",
			},
		)

		self.assertEqual(resp.status_code, 200)
		profile = resp.data["hourly_profile"]
		self.assertIsNotNone(profile)
		hour_12 = next(h for h in profile if h["hour"] == 12)
		# Bob's 1/4 share of the 8 kWh reading, all local (no production meter,
		# so the whole community pool draws from the grid... but the pool total
		# equals the meter's own consumption here, making it fully local).
		self.assertAlmostEqual(hour_12["from_zev_kwh"] + hour_12["from_grid_kwh"], 2.0)


class BehindMeterGenerationDashboardTests(TestCase):
	"""SPEC-2026-behind-the-meter-generation §4.2/§5.2/§5.3: a participant who
	personally holds a flagged (net/surplus-metered) metering point for at
	least one reading in the window is marked, and their per-participant
	self-sufficiency rate is meant to be suppressed by callers of the flag."""

	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("bm_dash_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Behind Meter Dash ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="BMD")

		self.producer_user = make_user("bm_dash_producer", UserRole.USER)
		self.producer = Participant.objects.create(
			zev=self.zev, user=self.producer_user, first_name="Producer", last_name="Example",
			email="bm.producer@example.com", valid_from=date(2026, 1, 1),
		)
		self.consumer = Participant.objects.create(
			zev=self.zev, first_name="Consumer", last_name="Example",
			email="bm.consumer@example.com", valid_from=date(2026, 1, 1),
		)

		self.flagged_mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="BMD-BIDI-1", meter_type=MeteringPointType.BIDIRECTIONAL,
			has_behind_meter_generation=True,
		)
		self.consumption_mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="BMD-CONS-1", meter_type=MeteringPointType.CONSUMPTION,
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.flagged_mp, participant=self.producer, valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.consumption_mp, participant=self.consumer, valid_from=date(2026, 1, 1),
		)
		MeterReading.objects.create(
			metering_point=self.flagged_mp,
			timestamp=datetime(2026, 1, 1, 6, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("3.0000"), direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)
		MeterReading.objects.create(
			metering_point=self.consumption_mp,
			timestamp=datetime(2026, 1, 1, 6, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("5.0000"), direction=ReadingDirection.IN,
			resolution=ReadingResolution.FIFTEEN_MIN,
		)

	def test_owner_dashboard_marks_net_metered_participant(self):
		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"zev_id": str(self.zev.id), "date_from": "2026-01-01", "date_to": "2026-01-01", "bucket": "day"},
		)
		self.assertEqual(resp.status_code, 200)
		self.assertTrue(resp.data["zev_has_behind_meter_generation"])
		by_id = {s["participant_id"]: s for s in resp.data["participant_stats"]}
		self.assertTrue(by_id[str(self.producer.id)]["has_behind_meter_generation"])
		self.assertFalse(by_id[str(self.consumer.id)]["has_behind_meter_generation"])

	def test_owner_dashboard_without_flag_is_unchanged(self):
		self.flagged_mp.has_behind_meter_generation = False
		self.flagged_mp.save(update_fields=["has_behind_meter_generation"])

		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"zev_id": str(self.zev.id), "date_from": "2026-01-01", "date_to": "2026-01-01", "bucket": "day"},
		)
		self.assertEqual(resp.status_code, 200)
		self.assertFalse(resp.data["zev_has_behind_meter_generation"])
		for stat in resp.data["participant_stats"]:
			self.assertFalse(stat["has_behind_meter_generation"])
		self.assertAlmostEqual(float(resp.data["zev_totals"]["consumed_kwh"]), 8.0, places=6)

	def test_community_assignment_on_flagged_meter_marks_nobody(self):
		self.flagged_mp.assignments.all().delete()
		MeteringPointAssignment.objects.create(
			metering_point=self.flagged_mp, participant=self.producer, valid_from=date(2026, 1, 1),
			allocation_mode=AllocationMode.COMMUNITY,
		)

		auth(self.client, self.owner)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"zev_id": str(self.zev.id), "date_from": "2026-01-01", "date_to": "2026-01-01", "bucket": "day"},
		)
		self.assertEqual(resp.status_code, 200)
		self.assertTrue(resp.data["zev_has_behind_meter_generation"])
		for stat in resp.data["participant_stats"]:
			self.assertFalse(stat["has_behind_meter_generation"])

	def test_participant_dashboard_marks_own_net_metering(self):
		auth(self.client, self.producer_user)
		resp = self.client.get(
			"/api/v1/metering/readings/dashboard-summary/",
			{"date_from": "2026-01-01", "date_to": "2026-01-01", "bucket": "day"},
		)
		self.assertEqual(resp.status_code, 200)
		self.assertTrue(resp.data["has_behind_meter_generation"])
		self.assertTrue(resp.data["zev_has_behind_meter_generation"])
		by_id = {s["participant_id"]: s for s in resp.data["zev_participant_stats"]}
		self.assertTrue(by_id[str(self.producer.id)]["has_behind_meter_generation"])
		self.assertFalse(by_id[str(self.consumer.id)]["has_behind_meter_generation"])
