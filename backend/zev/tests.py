import tempfile
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from django.core.management import call_command
from django.contrib.auth.password_validation import validate_password
from django.test import TestCase
from django.core import mail
from django.core.exceptions import ValidationError
from django.test import override_settings
from rest_framework.test import APIClient

from accounts.models import FeatureFlag, User, UserRole, VatRate
from audit.models import AuditActionCategory, AuditEvent
from audit.services import record_audit_event
from zev.management.commands.seed_demo import (
	Command as SeedDemoCommand,
	DEMO_DYNAMIC_TARIFF_NAME,
	DEMO_ZEV_LEGACY_NAME,
	DEMO_ZEV_NAME,
	SECOND_DEMO_ZEV_NAME,
	previous_month,
	previous_quarter,
	quarter_start,
	years_before,
)
from inbox.models import DeliveredDocument
from invoices.models import ContractIssue, Credit, EmailLog, Invoice, InvoiceReadingImpact, InvoiceStatus
from invoices.readiness import compute_readiness_many
from metering.models import ImportLog, MeterReading, QuarantinedReading, ReadingDirection, ReadingResolution
from tariffs.dynamic.models import DynamicPricePoint, DynamicTariffSource
from tariffs.models import BillingMode, PeriodType, Tariff
from tariffs.series import active_version, find_gaps
from zev.models import (
	AllocationMode,
	BillingInterval,
	InvoiceLanguage,
	MeteringPoint,
	MeteringPointAssignment,
	MeteringPointType,
	Participant,
	VatMode,
	Zev,
	ZevAccessGrant,
	ZevAccessRole,
	ZevType,
)


from testing.helpers import authenticate as auth, clear_vat_rates, make_user, create_managed_zev, zev_manager
from testing.reauth import sensitive

ZURICH = ZoneInfo("Europe/Zurich")


def _seed_sparse_window_readings(*, start_date, end_date, meters, sample_days=(1, 15)):
	"""Insert a few hourly rows per sample day per meter.

	Helper-level tests that assert statuses, period sets or window hygiene —
	never consumption volume — use this in place of the seeder's dense window
	readings, which would dwarf the actual assertions with tens of thousands
	of rows.
	"""
	rows = []
	day = start_date
	while day <= end_date:
		if day.day in sample_days:
			for hour in range(24):
				timestamp = datetime.combine(day, time(hour), tzinfo=timezone.utc)
				for meter, direction, _profile in meters:
					rows.append(
						MeterReading(
							metering_point=meter,
							timestamp=timestamp,
							energy_kwh="0.5000",
							direction=direction,
							resolution=ReadingResolution.HOURLY,
						)
					)
		day += timedelta(days=1)
	MeterReading.objects.bulk_create(rows, batch_size=5000)


class ZevPaymentTermTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.admin = make_user("payterm_admin", UserRole.ADMIN)
		self.owner = make_user("payterm_owner", UserRole.USER)
		self.zev = create_managed_zev(name="PayTerm ZEV", owner=self.owner)

	def test_payment_term_days_defaults_to_30(self):
		self.assertEqual(self.zev.payment_term_days, 30)

	def test_payment_term_days_validators_reject_out_of_range(self):
		for invalid in (0, 366):
			self.zev.payment_term_days = invalid
			with self.assertRaises(ValidationError):
				self.zev.full_clean()
		self.zev.payment_term_days = 14
		self.zev.full_clean()  # in range - should not raise

	def test_api_patch_accepts_valid_payment_term(self):
		auth(self.client, self.admin)
		resp = self.client.patch(
			f"/api/v1/zev/zevs/{self.zev.id}/",
			{"payment_term_days": 14},
			format="json",
		)
		self.assertEqual(resp.status_code, 200)
		self.zev.refresh_from_db()
		self.assertEqual(self.zev.payment_term_days, 14)

	def test_api_patch_rejects_out_of_range_payment_term(self):
		auth(self.client, self.admin)
		for invalid in (0, 366):
			resp = self.client.patch(
				f"/api/v1/zev/zevs/{self.zev.id}/",
				{"payment_term_days": invalid},
				format="json",
			)
			self.assertEqual(resp.status_code, 400)
		self.zev.refresh_from_db()
		self.assertEqual(self.zev.payment_term_days, 30)


class ZevVatModeTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.admin = make_user("vatmode_admin", UserRole.ADMIN)
		self.owner = make_user("vatmode_owner", UserRole.USER)
		self.zev = create_managed_zev(name="VAT Mode ZEV", owner=self.owner)

	def test_defaults_to_not_registered(self):
		self.assertEqual(self.zev.vat_mode, VatMode.NOT_REGISTERED)

	def test_clean_requires_number_for_registered(self):
		self.zev.vat_mode = VatMode.REGISTERED
		with self.assertRaises(ValidationError):
			self.zev.full_clean()
		self.zev.vat_number = "CHE-123.456.789"
		self.zev.full_clean()  # ok

	def test_clean_rejects_number_without_registered_mode(self):
		self.zev.vat_mode = VatMode.INCLUSIVE
		self.zev.vat_number = "CHE-123.456.789"
		with self.assertRaises(ValidationError):
			self.zev.full_clean()

	def test_api_patch_to_inclusive_is_accepted(self):
		auth(self.client, self.admin)
		resp = self.client.patch(
			f"/api/v1/zev/zevs/{self.zev.id}/",
			{"vat_mode": VatMode.INCLUSIVE},
			format="json",
		)
		self.assertEqual(resp.status_code, 200, resp.content)
		self.zev.refresh_from_db()
		self.assertEqual(self.zev.vat_mode, VatMode.INCLUSIVE)

	def test_api_patch_to_registered_without_number_is_rejected(self):
		auth(self.client, self.admin)
		resp = self.client.patch(
			f"/api/v1/zev/zevs/{self.zev.id}/",
			{"vat_mode": VatMode.REGISTERED},
			format="json",
		)
		self.assertEqual(resp.status_code, 400)
		self.zev.refresh_from_db()
		self.assertEqual(self.zev.vat_mode, VatMode.NOT_REGISTERED)


class ParticipantEndpointRestrictionTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("zev_owner_case", UserRole.USER)
		self.participant_user = make_user("participant_case", UserRole.USER)

		self.zev = create_managed_zev(
			name="Owner ZEV",
			owner=self.owner,
			zev_type="vzev",
			invoice_prefix="Z",
		)
		self.participant = Participant.objects.create(
			zev=self.zev,
			user=self.participant_user,
			first_name="Alice",
			last_name="Tenant",
			email="alice@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.metering_point = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="MP-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		self.assignment = MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=self.participant,
			valid_from=date(2026, 1, 1),
		)
		auth(self.client, self.participant_user)

	def test_participant_cannot_access_zev_app(self):
		resp = self.client.get("/api/v1/zev/zevs/")
		self.assertEqual(resp.status_code, 403)

	def test_participant_cannot_access_participant_app(self):
		resp = self.client.get("/api/v1/zev/participants/")
		self.assertEqual(resp.status_code, 403)

	def test_participant_can_list_own_metering_points(self):
		resp = self.client.get("/api/v1/zev/metering-points/")
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(len(resp.data["results"]), 1)
		self.assertEqual(str(resp.data["results"][0]["id"]), str(self.metering_point.id))

	def test_participant_cannot_create_metering_point(self):
		resp = self.client.post(
			"/api/v1/zev/metering-points/",
			{
				"zev": str(self.zev.id),
				"meter_id": "MP-2",
				"meter_type": MeteringPointType.CONSUMPTION,
				"is_active": True,
			},
			format="json",
		)
		self.assertEqual(resp.status_code, 403)

	def test_participant_cannot_update_metering_point(self):
		resp = self.client.patch(
			f"/api/v1/zev/metering-points/{self.metering_point.id}/",
			{"meter_id": "MP-1A"},
			format="json",
		)
		self.assertEqual(resp.status_code, 403)

	def test_participant_cannot_delete_metering_point(self):
		resp = self.client.delete(f"/api/v1/zev/metering-points/{self.metering_point.id}/")
		self.assertEqual(resp.status_code, 403)

	def test_participant_cannot_access_assignment_endpoint(self):
		resp = self.client.get("/api/v1/zev/metering-point-assignments/")
		self.assertEqual(resp.status_code, 403)


class ZevCreationWizardTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.admin = make_user("admin_creator", UserRole.ADMIN)
		self.owner = make_user("owner_creator", UserRole.USER)

	def test_non_admin_cannot_create_zev(self):
		auth(self.client, self.owner)
		resp = self.client.post(
			"/api/v1/zev/zevs/",
			{
				"name": "Blocked Create",
				"start_date": "2026-01-01",
				"zev_type": "vzev",
				"billing_interval": "monthly",
			},
			format="json",
		)
		self.assertEqual(resp.status_code, 403)

	def test_admin_wizard_rejects_invalid_iban(self):
		auth(self.client, self.admin)
		resp = self.client.post(
			"/api/v1/zev/zevs/create-with-owner/",
			{
				"name": "Invalid IBAN ZEV",
				"start_date": "2026-03-01",
				"zev_type": "vzev",
				"billing_interval": "monthly",
				"bank_iban": "not-an-iban",
				"owner": {"first_name": "Iris", "last_name": "Invalid", "email": "iris.invalid@example.com"},
				"metering_points": [{"meter_id": "METER-INVALID", "meter_type": "consumption"}],
			},
			format="json",
		)
		self.assertEqual(resp.status_code, 400)
		self.assertIn("bank_iban", resp.data)

	def test_admin_wizard_rejects_iban_without_owner_address(self):
		auth(self.client, self.admin)
		resp = self.client.post(
			"/api/v1/zev/zevs/create-with-owner/",
			{
				"name": "Incomplete IBAN ZEV",
				"start_date": "2026-03-01",
				"zev_type": "vzev",
				"billing_interval": "monthly",
				"bank_iban": "CH93 0076 2011 6238 5295 7",
				"owner": {
					"first_name": "Iris",
					"last_name": "Incomplete",
					"email": "iris.incomplete@example.com",
				},
				"metering_points": [
					{"meter_id": "METER-INCOMPLETE", "meter_type": "consumption"},
				],
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 400, resp.data)
		self.assertIn("owner", resp.data)
		self.assertFalse(Zev.objects.filter(name="Incomplete IBAN ZEV").exists())

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_admin_can_create_zev_with_owner_and_metering_points(self, mock_geocode_delay):
		auth(self.client, self.admin)
		resp = sensitive(
			self.client, "/api/v1/zev/zevs/create-with-owner/",
			{
				"name": "Wizard ZEV",
				"start_date": "2026-03-01",
				"zev_type": "vzev",
				"billing_interval": "monthly",

				"grid_operator": "EWZ",
				"owner": {
					"title": "mr",
					"first_name": "Oscar",
					"last_name": "Owner",
					"email": "oscar.owner@example.com",
					"phone": "+41 79 555 55 55",
					"address_line1": "Owner Street 1",
					"postal_code": "8000",
					"city": "Zurich",
				},
				"metering_points": [
					{
						"meter_id": "CH0000000000000000000000000000001",
						"meter_type": "consumption",
					},
					{
						"meter_id": "CH0000000000000000000000000000002",
						"meter_type": "production",
					},
				],
			},
		)

		self.assertEqual(resp.status_code, 201)
		self.assertIn("owner", resp.data)
		self.assertTrue(resp.data["owner"]["temporary_password"])

		created_zev = Zev.objects.get(name="Wizard ZEV")
		owner = zev_manager(created_zev)
		password = resp.data["owner"]["temporary_password"]
		self.assertEqual(owner.role, UserRole.USER)
		self.assertTrue(owner.check_password(password))
		self.assertTrue(owner.must_change_password)
		self.assertIsNotNone(owner.temporary_password_expires_at)
		self.assertEqual(len(password), 20)
		validate_password(password, user=User(
			username=owner.username, email=owner.email, first_name=owner.first_name, last_name=owner.last_name,
		))
		with self.assertRaises(ValidationError) as rejected:
			validate_password(password, user=owner)
		self.assertEqual(rejected.exception.error_list[0].code, "initial_password_reused")

		owner_participant = Participant.objects.get(zev=created_zev, user=zev_manager(created_zev))
		self.assertEqual(owner_participant.first_name, "Oscar")
		self.assertEqual(owner_participant.valid_from, date(2026, 3, 1))

		metering_points = MeteringPoint.objects.filter(zev=created_zev).order_by("meter_id")
		self.assertEqual(metering_points.count(), 2)

		assignments = MeteringPointAssignment.objects.filter(participant=owner_participant)
		self.assertEqual(assignments.count(), 2)

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_the_zevs_own_postal_code_is_kept_apart_from_the_owners(self, mock_geocode_delay):
		"""The grid connection's postal code (top-level) and the owner's own
		address (nested under owner) travel through the same request without
		being confused for one another — different meaning, different field."""
		auth(self.client, self.admin)
		resp = sensitive(
			self.client, "/api/v1/zev/zevs/create-with-owner/",
			{
				"name": "Postal Code Wizard ZEV",
				"start_date": "2026-03-01",
				"zev_type": "vzev",
				"billing_interval": "monthly",
				"postal_code": "3110",
				"owner": {
					"first_name": "Oscar",
					"last_name": "Owner",
					"email": "oscar.postalcode@example.com",
					"postal_code": "8000",
				},
				"metering_points": [
					{"meter_id": "CH0000000000000000000000000000003", "meter_type": "consumption"},
				],
			},
		)

		self.assertEqual(resp.status_code, 201, resp.data)
		created_zev = Zev.objects.get(name="Postal Code Wizard ZEV")
		self.assertEqual(created_zev.postal_code, "3110")
		owner_participant = Participant.objects.get(zev=created_zev, user=zev_manager(created_zev))
		self.assertEqual(owner_participant.postal_code, "8000")

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_admin_wizard_persists_bank_iban_and_bank_name(self, mock_geocode_delay):
		auth(self.client, self.admin)
		resp = sensitive(
			self.client, "/api/v1/zev/zevs/create-with-owner/",
			{
				"name": "IBAN Wizard ZEV",
				"start_date": "2026-03-01",
				"zev_type": "vzev",
				"billing_interval": "monthly",
				"bank_iban": "CH93 0076 2011 6238 5295 7",
				"bank_name": "Demo Bank",
				"owner": {
					"first_name": "Iris",
					"last_name": "Iban",
					"email": "iris.iban@example.com",
					"address_line1": "Example 1",
					"postal_code": "8000",
					"city": "Zurich",
				},
				"metering_points": [
					{
						"meter_id": "CH0000000000000000000000000000009",
						"meter_type": "consumption",
					},
				],
			},
		)

		self.assertEqual(resp.status_code, 201, resp.data)
		created_zev = Zev.objects.get(name="IBAN Wizard ZEV")
		self.assertEqual(created_zev.bank_iban, "CH9300762011623852957")
		self.assertEqual(created_zev.bank_name, "Demo Bank")
		self.assertTrue(created_zev.scor_enabled)


class ZevSelfSetupTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("self_setup_owner", UserRole.USER, may_create_zev=True)

	def test_self_setup_persists_bank_iban_and_bank_name(self):
		auth(self.client, self.owner)
		resp = self.client.post(
			"/api/v1/zev/zevs/self-setup/",
			{
				"name": "Self Setup ZEV",
				"start_date": "2026-04-01",
				"zev_type": "zev",
				"billing_interval": "annual",
				"bank_iban": "CH93 0076 2011 6238 5295 7",
				"bank_name": "Demo Bank",
				"owner_address_line1": "Example 1",
				"owner_postal_code": "8000",
				"owner_city": "Zurich",
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 201, resp.data)
		created_zev = Zev.objects.get(name="Self Setup ZEV")
		self.assertEqual(zev_manager(created_zev), self.owner)
		self.assertEqual(created_zev.bank_iban, "CH9300762011623852957")
		self.assertEqual(created_zev.bank_name, "Demo Bank")
		self.assertTrue(created_zev.scor_enabled)
		owner_participant = Participant.objects.get(zev=created_zev, user=self.owner)
		self.assertEqual(owner_participant.city, "Zurich")

	def test_self_setup_rejects_iban_without_owner_address(self):
		auth(self.client, self.owner)
		resp = self.client.post(
			"/api/v1/zev/zevs/self-setup/",
			{
				"name": "Incomplete Self Setup ZEV",
				"start_date": "2026-04-01",
				"zev_type": "zev",
				"billing_interval": "annual",
				"bank_iban": "CH93 0076 2011 6238 5295 7",
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 400, resp.data)
		self.assertIn("owner_address", resp.data)
		self.assertFalse(Zev.objects.filter(name="Incomplete Self Setup ZEV").exists())

	def test_self_setup_preserves_falsy_address_values_for_validation(self):
		auth(self.client, self.owner)
		resp = self.client.post(
			"/api/v1/zev/zevs/self-setup/",
			{
				"name": "Numeric Postal Code ZEV",
				"start_date": "2026-04-01",
				"zev_type": "zev",
				"billing_interval": "annual",
				"bank_iban": "CH93 0076 2011 6238 5295 7",
				"owner_address_line1": "Example 1",
				"owner_postal_code": 0,
				"owner_city": "Zurich",
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 201, resp.data)
		created_zev = Zev.objects.get(name="Numeric Postal Code ZEV")
		owner_participant = Participant.objects.get(zev=created_zev, user=self.owner)
		self.assertEqual(owner_participant.postal_code, "0")


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class ParticipantAccountLifecycleTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("participant_owner", UserRole.USER)
		self.zev = create_managed_zev(
			name="Lifecycle ZEV",
			owner=self.owner,
			zev_type="vzev",
			invoice_prefix="L",
		)
		auth(self.client, self.owner)

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_create_participant_creates_a_passwordless_account(self, mock_geocode_delay):
		resp = self.client.post(
			"/api/v1/zev/participants/",
			{
				"zev": str(self.zev.id),
				"title": "ms",
				"first_name": "Paula",
				"last_name": "Person",
				"email": "paula@example.com",
				"phone": "+41 79 000 00 00",
				"address_line1": "Main Street 1",
				"postal_code": "8000",
				"city": "Zurich",
				"valid_from": "2026-01-01",
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 201)
		participant = Participant.objects.get(pk=resp.data["id"])
		self.assertIsNotNone(participant.user)
		self.assertEqual(participant.user.role, UserRole.USER)
		self.assertEqual(resp.data["account_username"], participant.user.username)
		self.assertNotIn("initial_password", resp.data)
		self.assertFalse(participant.user.has_usable_password())
		self.assertFalse(participant.user.must_change_password)
		self.assertEqual(resp.data["onboarding_status"], "not_sent")
		self.assertEqual(resp.data["title"], "ms")

	def test_participant_date_order_is_checked_by_the_model_and_api(self):
		member = Participant(zev=self.zev, valid_from=date(2026, 6, 10), valid_to=date(2026, 6, 1))
		with self.assertRaises(ValidationError) as error:
			member.clean()
		self.assertIn("valid_to", error.exception.message_dict)

		resp = self.client.post("/api/v1/zev/participants/", {
			"zev": str(self.zev.pk), "first_name": "Anna", "last_name": "Muster",
			"email": "anna@example.com", "valid_from": "2026-06-10", "valid_to": "2026-06-01",
		}, format="json")
		self.assertEqual(resp.status_code, 400)
		self.assertIn("valid_to", resp.data)

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_participant_date_patch_uses_the_stored_bound(self, mock_geocode_delay):
		member = Participant.objects.create(
			zev=self.zev, first_name="Anna", last_name="Muster", email="anna@example.com",
			valid_from=date(2026, 6, 1), valid_to=date(2026, 6, 10),
		)
		url = f"/api/v1/zev/participants/{member.pk}/"
		for patch in ({"valid_from": "2026-06-11"}, {"valid_to": "2026-05-31"}):
			with self.subTest(patch=patch):
				resp = self.client.patch(url, patch, format="json")
				self.assertEqual(resp.status_code, 400)
				self.assertIn("valid_to", resp.data)
		for end in ("2026-06-01", None):
			resp = self.client.patch(url, {"valid_to": end}, format="json")
			self.assertEqual(resp.status_code, 200)
			self.assertEqual(resp.data["valid_to"], end)

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_update_participant_saves_contact_details(self, mock_geocode_delay):
		participant = Participant.objects.create(
			zev=self.zev,
			first_name="Nina",
			last_name="Tenant",
			email="nina@example.com",
			valid_from=date(2026, 1, 1),
		)
		from .services import ensure_participant_account
		ensure_participant_account(participant)

		resp = self.client.patch(
			f"/api/v1/zev/participants/{participant.id}/",
			{
				"phone": "+41 79 111 11 11",
				"address_line1": "Updated 2",
				"postal_code": "3000",
				"city": "Bern",
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		participant.refresh_from_db()
		self.assertEqual(participant.phone, "+41 79 111 11 11")
		self.assertEqual(participant.address_line1, "Updated 2")
		self.assertEqual(participant.city, "Bern")
		self.assertEqual(participant.user.role, UserRole.USER)

	def test_send_onboarding_link_emails_a_link_and_stays_passwordless(self):
		resp_create = self.client.post(
			"/api/v1/zev/participants/",
			{
				"zev": str(self.zev.id),
				"first_name": "Ivy",
				"last_name": "Invitee",
				"email": "ivy@example.com",
				"valid_from": "2026-01-01",
			},
			format="json",
		)
		self.assertEqual(resp_create.status_code, 201)
		created_id = resp_create.data["id"]

		resp = self.client.post(f"/api/v1/zev/participants/{created_id}/send-onboarding-link/")

		self.assertEqual(resp.status_code, 200)
		created = Participant.objects.get(pk=created_id)
		self.assertFalse(created.user.has_usable_password())
		self.assertIn("onboarding_url", resp.data)
		self.assertIn(resp.data["onboarding_url"], mail.outbox[-1].body)
		self.assertEqual(len(mail.outbox), 1)
		self.assertFalse(created.user.must_change_password)


class AdminCanEditOwnerParticipantTests(TestCase):
	"""The owner's own participant record (linked to a zev_owner-role account,
	not a participant-role one) is invoice-critical — it's the creditor
	address on generated PDFs — so an admin must be able to edit it, even
	though a regular participant edit is normally blocked for non-participant
	accounts."""

	def setUp(self):
		self.client = APIClient()
		self.owner = make_user("owner_for_edit_test", UserRole.USER)
		self.zev = create_managed_zev(
			name="Owner Edit ZEV",
			owner=self.owner,
			zev_type="vzev",
			invoice_prefix="O",
		)
		self.owner_participant = Participant.objects.create(
			zev=self.zev,
			user=self.owner,
			first_name="Olivia",
			last_name="Owner",
			email="olivia.owner@example.com",
			address_line1="Old Street 1",
			postal_code="8000",
			city="Zurich",
			valid_from=date(2026, 1, 1),
		)

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_admin_can_edit_the_owner_participant_address(self, mock_geocode_delay):
		admin = make_user("admin_edit_owner", UserRole.ADMIN)
		auth(self.client, admin)

		resp = self.client.patch(
			f"/api/v1/zev/participants/{self.owner_participant.id}/",
			{"address_line1": "New Street 5", "postal_code": "3000", "city": "Bern"},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.owner_participant.refresh_from_db()
		self.assertEqual(self.owner_participant.address_line1, "New Street 5")
		self.assertEqual(self.owner_participant.city, "Bern")
		self.owner.refresh_from_db()
		self.assertEqual(self.owner.role, UserRole.USER)
		auth(self.client, self.owner)
		self.assertEqual(self.client.get(f"/api/v1/zev/zevs/{self.zev.id}/").status_code, 200)

	@mock.patch("zev.tasks.warm_building_geocode_cache_task.delay")
	def test_editing_the_participant_leaves_a_privileged_login_alone(self, mock_geocode_delay):
		# The login's email is how it signs in, so the participant record does
		# not rewrite it; the account changes its own address.
		admin = make_user("admin_edit_privileged", UserRole.ADMIN)
		for role in (UserRole.ADMIN, UserRole.USER):
			with self.subTest(role=role):
				self.owner.role = role
				self.owner.save(update_fields=["role"])
				auth(self.client, admin)
				resp = self.client.patch(
					f"/api/v1/zev/participants/{self.owner_participant.id}/",
					{"first_name": "Updated", "last_name": "Owner", "email": "updated.owner@example.com"},
					format="json",
				)
				self.assertEqual(resp.status_code, 200)
				self.owner_participant.refresh_from_db()
				self.assertEqual(self.owner_participant.email, "updated.owner@example.com")
				self.owner.refresh_from_db()
				self.assertEqual(self.owner.role, role)
				self.assertEqual(
					(self.owner.first_name, self.owner.last_name, self.owner.email),
					("", "", "owner_for_edit_test@example.com"),
				)
				auth(self.client, self.owner)
				self.assertEqual(self.client.get(f"/api/v1/zev/zevs/{self.zev.id}/").status_code, 200)

	def test_onboarding_link_leaves_roles_alone_and_keeps_privileged_logins(self):
		admin = make_user("admin_invite_privileged", UserRole.ADMIN)
		auth(self.client, admin)
		other_zev = create_managed_zev(name="Managed elsewhere", owner=self.owner, zev_type="vzev", invoice_prefix="M")
		for kind, role, has_own_login in (
			("plain", UserRole.USER, False),
			("admin", UserRole.ADMIN, True),
			("self_registered", UserRole.USER, True),
			("manager", UserRole.USER, True),
		):
			with self.subTest(kind=kind):
				account = make_user(f"invite_{kind}", role, may_create_zev=kind == "self_registered")
				if kind == "manager":
					ZevAccessGrant.objects.create(
						zev=other_zev, user=account, role=ZevAccessRole.MANAGER, valid_from=date(2026, 1, 1),
					)
				participant = Participant.objects.create(
					zev=self.zev, user=account, first_name="Invited", last_name="Person",
					email=account.email, valid_from=date(2026, 1, 1),
				)
				sent_before = len(mail.outbox)
				resp = self.client.post(f"/api/v1/zev/participants/{participant.id}/send-onboarding-link/")
				account.refresh_from_db()
				# The role is no longer rewritten (#761): what an account may
				# do comes from its grants and participant rows.
				self.assertEqual(account.role, role)
				self.assertTrue(account.check_password("pass1234"))
				if has_own_login:
					# It signs in with that login; a link would hand it to
					# whoever holds the link — even when an admin asks.
					self.assertEqual(resp.status_code, 400)
					self.assertEqual(len(mail.outbox), sent_before)
				else:
					self.assertEqual(resp.status_code, 200)
					self.assertEqual(mail.outbox[-1].to, [participant.email])
					self.assertIn(resp.data["onboarding_url"], mail.outbox[-1].body)

	def test_zev_owner_cannot_edit_their_own_owner_participant_record(self):
		auth(self.client, self.owner)

		resp = self.client.patch(
			f"/api/v1/zev/participants/{self.owner_participant.id}/",
			{"address_line1": "New Street 5", "postal_code": "3000", "city": "Bern"},
			format="json",
		)

		self.assertEqual(resp.status_code, 400)
		self.assertIn("user", resp.data)
		self.owner_participant.refresh_from_db()
		self.assertEqual(self.owner_participant.address_line1, "Old Street 1")


class ParticipantAccountLinkingTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.admin = make_user("admin_linker", UserRole.ADMIN)
		self.zev_owner = make_user("owner_linker", UserRole.USER)
		self.zev = create_managed_zev(
			name="Linking ZEV",
			owner=self.zev_owner,
			zev_type="vzev",
			invoice_prefix="A",
		)
		self.participant_no_account = Participant.objects.create(
			zev=self.zev,
			first_name="No",
			last_name="Account",
			email="no.account@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.participant_with_account = Participant.objects.create(
			zev=self.zev,
			first_name="With",
			last_name="Account",
			email="with.account@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.linkable_account = make_user("linkable.participant", UserRole.USER)
		self.linked_account = make_user("already.linked", UserRole.USER)
		self.participant_with_account.user = self.linked_account
		self.participant_with_account.save(update_fields=["user", "updated_at"])
		auth(self.client, self.admin)

	def test_admin_can_link_existing_participant_account(self):
		resp = self.client.post(
			f"/api/v1/zev/participants/{self.participant_no_account.id}/link-account/",
			{"user_id": self.linkable_account.id},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.participant_no_account.refresh_from_db()
		self.assertEqual(self.participant_no_account.user_id, self.linkable_account.id)

	def test_an_account_may_hold_several_participant_rows(self):
		# One account per person, however many rows it holds (#761).
		resp = self.client.post(
			f"/api/v1/zev/participants/{self.participant_no_account.id}/link-account/",
			{"user_id": self.linked_account.id},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(Participant.objects.filter(user=self.linked_account).count(), 2)

	def test_linking_refuses_an_admin_account(self):
		resp = self.client.post(
			f"/api/v1/zev/participants/{self.participant_no_account.id}/link-account/",
			{"user_id": self.admin.id},
			format="json",
		)

		self.assertEqual(resp.status_code, 400)

	def test_admin_can_unlink_non_owner_account(self):
		resp = self.client.post(
			f"/api/v1/zev/participants/{self.participant_with_account.id}/unlink-account/",
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.participant_with_account.refresh_from_db()
		self.linked_account.refresh_from_db()
		self.assertIsNone(self.participant_with_account.user_id)
		# The account is left as it is; it is no longer demoted to guest (#761).
		self.assertEqual(self.linked_account.role, UserRole.USER)

	def test_admin_can_create_and_link_a_passwordless_account_via_onboarding_link(self):
		resp = self.client.post(
			f"/api/v1/zev/participants/{self.participant_no_account.id}/onboarding-link/",
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.assertIn("onboarding_url", resp.data)
		self.assertNotIn("temporary_password", resp.data)
		self.participant_no_account.refresh_from_db()
		self.assertIsNotNone(self.participant_no_account.user)
		self.assertFalse(self.participant_no_account.user.has_usable_password())

	def test_onboarding_link_requires_no_email(self):
		"""Unlike send-onboarding-link, this never emails anything, so it
		must work for a participant with no address on file — replacing the
		one thing the old admin-only create-account action could do that
		the invitation flow could not."""
		self.participant_no_account.email = ""
		self.participant_no_account.save(update_fields=["email"])

		resp = self.client.post(
			f"/api/v1/zev/participants/{self.participant_no_account.id}/onboarding-link/",
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.assertIn("onboarding_url", resp.data)

	def test_owner_can_get_an_onboarding_link_for_their_own_participant(self):
		"""onboarding-link is not admin-gated: creating a harmless,
		passwordless link is not the sensitive operation link-account is."""
		owner_client = APIClient()
		auth(owner_client, self.zev_owner)

		resp = owner_client.post(
			f"/api/v1/zev/participants/{self.participant_no_account.id}/onboarding-link/",
			format="json",
		)

		self.assertEqual(resp.status_code, 200)

	def test_non_admin_cannot_link_accounts(self):
		owner_client = APIClient()
		auth(owner_client, self.zev_owner)

		link_resp = owner_client.post(
			f"/api/v1/zev/participants/{self.participant_no_account.id}/link-account/",
			{"user_id": self.linkable_account.id},
			format="json",
		)

		self.assertEqual(link_resp.status_code, 403)
class ZevOwnerRoleSyncTests(TestCase):
	def setUp(self):
		self.client = APIClient()
		self.admin = make_user("admin_role_sync", UserRole.ADMIN)
		self.owner = make_user("owner_role_sync", UserRole.USER)
		self.participant_user = make_user("participant_role_sync", UserRole.USER)
		self.zev = create_managed_zev(
			name="Role Sync ZEV",
			owner=self.owner,
			zev_type="vzev",
			invoice_prefix="R",
		)
		Participant.objects.create(
			zev=self.zev,
			user=self.participant_user,
			first_name="Role",
			last_name="Candidate",
			email="candidate@example.com",
			valid_from=date(2026, 1, 1),
		)
		auth(self.client, self.admin)

	def test_owner_change_promotes_new_owner_and_demotes_previous_owner(self):
		resp = self.client.patch(
			f"/api/v1/zev/zevs/{self.zev.id}/",
			{"owner": self.participant_user.id},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.participant_user.refresh_from_db()
		self.owner.refresh_from_db()
		self.assertEqual(self.participant_user.role, UserRole.USER)
		self.assertEqual(self.owner.role, UserRole.USER)


class MeteringPointAssignmentValidationTests(TestCase):
	"""Tests for metering point assignment validation rules."""

	def setUp(self):
		self.client = APIClient()
		self.admin = make_user("admin_assign_val", UserRole.ADMIN)
		self.zev = create_managed_zev(
			name="Validation ZEV",
			owner=self.admin,
			zev_type="vzev",
			invoice_prefix="V",
		)
		# Participant valid 2026-03-01 → 2026-12-31
		self.participant = Participant.objects.create(
			zev=self.zev,
			first_name="Val",
			last_name="Participant",
			email="val@example.com",
			valid_from=date(2026, 3, 1),
			valid_to=date(2026, 12, 31),
		)
		# Second participant for duplicate-assignment test
		self.participant2 = Participant.objects.create(
			zev=self.zev,
			first_name="Second",
			last_name="Participant",
			email="second@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="VAL-MP-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		auth(self.client, self.admin)

	def _post_assignment(self, payload):
		return self.client.post(
			"/api/v1/zev/metering-point-assignments/",
			payload,
			format="json",
		)

	# ------------------------------------------------------------------ #
	# Rule 1: only one active assignment per metering point                #
	# ------------------------------------------------------------------ #

	def test_first_assignment_is_accepted(self):
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant.id),
			"valid_from": "2026-03-01",
		})
		self.assertEqual(resp.status_code, 201)

	def test_second_overlapping_assignment_to_same_metering_point_is_rejected(self):
		MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
		)
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant2.id),
			"valid_from": "2026-06-01",
		})
		self.assertEqual(resp.status_code, 400)
		self.assertIn("one active assignment", str(resp.data).lower())

	# ------------------------------------------------------------------ #
	# Rule 2: historical non-overlapping assignments are allowed           #
	# ------------------------------------------------------------------ #

	def test_non_overlapping_historical_assignment_is_accepted(self):
		MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
			valid_to=date(2026, 5, 31),
		)
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant2.id),
			"valid_from": "2026-06-01",
			"valid_to": "2026-10-31",
		})
		self.assertEqual(resp.status_code, 201)

	def test_open_assignment_blocks_future_overlapping_assignment(self):
		MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
		)
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant2.id),
			"valid_from": "2026-08-01",
		})
		self.assertEqual(resp.status_code, 400)
		self.assertIn("one active assignment", str(resp.data).lower())

	# ------------------------------------------------------------------ #
	# Rule 4 & 5: assignment dates within participant validity             #
	# ------------------------------------------------------------------ #

	def test_assignment_valid_from_before_participant_valid_from_is_rejected(self):
		# participant starts 2026-03-01
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant.id),
			"valid_from": "2026-02-15",
		})
		self.assertEqual(resp.status_code, 400)
		self.assertIn("valid_from", resp.data)

	def test_assignment_valid_from_equal_to_participant_valid_from_is_accepted(self):
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant.id),
			"valid_from": "2026-03-01",  # exactly participant.valid_from
		})
		self.assertEqual(resp.status_code, 201)

	def test_assignment_valid_to_after_participant_valid_to_is_rejected(self):
		# participant ends 2026-12-31
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant.id),
			"valid_from": "2026-03-01",
			"valid_to": "2027-01-31",
		})
		self.assertEqual(resp.status_code, 400)
		self.assertIn("valid_to", resp.data)

	def test_assignment_valid_to_equal_to_participant_valid_to_is_accepted(self):
		resp = self._post_assignment({
			"metering_point": str(self.mp.id),
			"participant": str(self.participant.id),
			"valid_from": "2026-03-01",
			"valid_to": "2026-12-31",
		})
		self.assertEqual(resp.status_code, 201)

	def test_update_assignment_does_not_conflict_with_itself(self):
		assignment = MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
		)
		resp = self.client.patch(
			f"/api/v1/zev/metering-point-assignments/{assignment.id}/",
			{"valid_to": "2026-09-30"},
			format="json",
		)
		self.assertEqual(resp.status_code, 200)


class AssignmentSaveOverlapGuardTests(TestCase):
	"""Single-object saves guard date order and meter overlaps (ADR 0013)."""

	def setUp(self):
		self.owner = make_user("ovguard_owner", UserRole.USER)
		self.zev = create_managed_zev(name="OV ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="OV")
		self.participant = Participant.objects.create(
			zev=self.zev,
			user=make_user("ovguard_p1", UserRole.USER),
			first_name="Anna",
			last_name="One",
			email="anna@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.participant2 = Participant.objects.create(
			zev=self.zev,
			user=make_user("ovguard_p2", UserRole.USER),
			first_name="Beat",
			last_name="Two",
			email="beat@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-OV-001",
			meter_type=MeteringPointType.CONSUMPTION,
		)

	def test_save_rejects_overlapping_assignment(self):
		MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
		)
		with self.assertRaises(ValidationError):
			MeteringPointAssignment.objects.create(
				metering_point=self.mp,
				participant=self.participant2,
				valid_from=date(2026, 6, 1),
			)

	def test_save_allows_adjacent_windows(self):
		MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
			valid_to=date(2026, 5, 31),
		)
		second = MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant2,
			valid_from=date(2026, 6, 1),
			valid_to=date(2026, 10, 31),
		)
		self.assertIsNotNone(second.pk)

	def test_save_rejects_reversed_dates(self):
		with self.assertRaisesMessage(ValidationError, "valid_to must be on or after valid_from."):
			MeteringPointAssignment.objects.create(
				metering_point=self.mp,
				participant=self.participant,
				valid_from=date(2026, 6, 2),
				valid_to=date(2026, 6, 1),
			)

	def test_save_compares_iso_strings_as_dates(self):
		assignment = MeteringPointAssignment.objects.create(
			metering_point=self.mp, participant=self.participant,
			valid_from="2026-06-01", valid_to=date(2026, 6, 10),
		)
		assignment.refresh_from_db()
		assignment.valid_to = "2026-05-31"
		with self.assertRaisesMessage(ValidationError, "valid_to must be on or after valid_from."):
			assignment.save()

	def test_partial_save_checks_the_stored_end_and_ignores_unsaved_dates(self):
		assignment = MeteringPointAssignment.objects.create(
			metering_point=self.mp, participant=self.participant,
			valid_from=date(2026, 6, 1), valid_to=date(2026, 6, 10),
		)
		assignment.valid_from = date(2026, 6, 20)
		assignment.valid_to = date(2026, 6, 25)
		with self.assertRaisesMessage(ValidationError, "valid_to must be on or after valid_from."):
			assignment.save(update_fields=["valid_from"])

		# The unsaved start must also be ignored when it would block a valid update.
		assignment.valid_to = date(2026, 6, 5)
		assignment.save(update_fields=["valid_to"])
		assignment.refresh_from_db()
		self.assertEqual((assignment.valid_from, assignment.valid_to), (date(2026, 6, 1), date(2026, 6, 5)))

	def test_partial_save_checks_overlap_on_the_stored_meter(self):
		first = MeteringPointAssignment.objects.create(
			metering_point=self.mp, participant=self.participant,
			valid_from=date(2026, 6, 1), valid_to=date(2026, 6, 10),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.mp, participant=self.participant2, valid_from=date(2026, 6, 15),
		)
		first.metering_point = MeteringPoint.objects.create(
			zev=self.zev, meter_id="CH-OV-002", meter_type=MeteringPointType.CONSUMPTION,
		)
		first.valid_to = date(2026, 6, 15)
		with self.assertRaisesMessage(ValidationError, "only have one active assignment"):
			first.save(update_fields=["valid_to"])

	def test_save_allows_updating_own_window(self):
		assignment = MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
		)
		assignment.valid_to = date(2026, 12, 31)
		assignment.save()  # must not flag itself
		assignment.refresh_from_db()
		self.assertEqual(assignment.valid_to, date(2026, 12, 31))

	def test_save_rejects_update_that_creates_an_overlap(self):
		first = MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant,
			valid_from=date(2026, 3, 1),
			valid_to=date(2026, 5, 31),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.mp,
			participant=self.participant2,
			valid_from=date(2026, 6, 1),
			valid_to=date(2026, 10, 31),
		)
		first.valid_to = date(2026, 12, 31)  # now overlaps the second window
		with self.assertRaises(ValidationError):
			first.save()

	def test_validate_assignment_window_tolerates_a_half_built_instance(self):
		with self.assertNumQueries(0):
			MeteringPointAssignment()._validate_assignment_window()


class SeedDemoAssignmentReseedTests(TestCase):
	"""Running ``seed_demo`` again must not trip the assignment non-overlap
	guard: the seed window moves every quarter, and ``_ensure_assignment``
	drops the prior open-ended window before creating the next one."""

	def setUp(self):
		self.owner = make_user("seed_assign_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Seed Assign ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="SA")
		self.participant = Participant.objects.create(
			zev=self.zev,
			user=make_user("seed_assign_p1", UserRole.USER),
			first_name="Cara",
			last_name="Three",
			email="cara@example.com",
			valid_from=date(2026, 1, 1),
		)
		self.mp = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="CH-SA-001",
			meter_type=MeteringPointType.CONSUMPTION,
		)

	def test_reseed_moves_the_window_without_overlapping(self):
		command = SeedDemoCommand()
		command._ensure_assignment(self.mp, self.participant, date(2026, 4, 1))
		command._ensure_assignment(self.mp, self.participant, date(2026, 7, 1))
		windows = list(MeteringPointAssignment.objects.filter(metering_point=self.mp))
		self.assertEqual(len(windows), 1)
		self.assertEqual(windows[0].valid_from, date(2026, 7, 1))
		self.assertIsNone(windows[0].valid_to)


class SeedDemoSecondCommunityTests(TestCase):
	"""The second demo community exists so one owner can exercise the community
	switcher. Seeding it must be idempotent and migrate databases that still
	carry a legacy name: the two demo communities must never duplicate or
	collide on re-runs."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_second_zev_owner", UserRole.USER)

	def _upsert_demo_zevs(self):
		self.command._upsert_zev(
			owner=self.owner,
			name=DEMO_ZEV_NAME,
			zev_type=ZevType.ZEV,
			start_date=date(2026, 1, 1),
			grid_operator="Stadtwerk Demo AG",
			grid_connection_point="CH-DEMO-GRID-0001",
			billing_interval=BillingInterval.QUARTERLY,
			invoice_prefix="OZV",
			invoice_language=InvoiceLanguage.DE,
			bank_iban="CH9300762011623852957",
			bank_name="Demo Energy Bank",
			vat_mode=VatMode.INCLUSIVE,
			vat_number="",
		)
		self.command._upsert_zev(
			owner=self.owner,
			name=SECOND_DEMO_ZEV_NAME,
			zev_type=ZevType.VZEV,
			start_date=date(2026, 1, 1),
			grid_operator="Stadtwerk Demo AG",
			grid_connection_point="CH-DEMO-GRID-0002",
			billing_interval=BillingInterval.MONTHLY,
			invoice_prefix="OZ2",
			invoice_language=InvoiceLanguage.EN,
			bank_iban="CH4431999123000889012",
			bank_name="Demo Energy Bank",
			vat_mode=VatMode.REGISTERED,
			vat_number="CHE-987.654.321",
		)

	def test_upsert_zev_is_idempotent_and_refreshes_config_drift(self):
		self._upsert_demo_zevs()
		# A second run must not duplicate the ZEV, and must pull a row back
		# onto the canonical config (here: a start date that moved on).
		self.command._upsert_zev(
			owner=self.owner,
			name=SECOND_DEMO_ZEV_NAME,
			zev_type=ZevType.VZEV,
			start_date=date(2026, 4, 1),
			grid_operator="Stadtwerk Demo AG",
			grid_connection_point="CH-DEMO-GRID-0002",
			billing_interval="monthly",
			invoice_prefix="OZ2",
			invoice_language="en",
			bank_iban="CH4431999123000889012",
			bank_name="Demo Energy Bank",
			vat_mode=VatMode.REGISTERED,
			vat_number="CHE-987.654.321",
		)
		self.assertEqual(Zev.objects.filter(name=SECOND_DEMO_ZEV_NAME).count(), 1)
		second = Zev.objects.get(name=SECOND_DEMO_ZEV_NAME)
		self.assertEqual(zev_manager(second), self.owner)
		self.assertEqual(second.start_date, date(2026, 4, 1))
		self.assertEqual(second.billing_interval, "monthly")
		self.assertEqual(second.invoice_language, "en")
		self.assertEqual(second.invoice_prefix, "OZ2")
		self.assertEqual(second.vat_mode, VatMode.REGISTERED)
		self.assertEqual(second.vat_number, "CHE-987.654.321")

	def test_legacy_flagship_name_is_renamed_not_duplicated(self):
		# A database seeded under the name the base branch shipped.
		create_managed_zev(
			name=DEMO_ZEV_LEGACY_NAME,
			owner=self.owner,
			start_date=date(2026, 1, 1),
			zev_type="vzev",
			invoice_prefix="OZV",
		)
		self.command._migrate_legacy_demo_zev_names(owner=self.owner)
		self._upsert_demo_zevs()
		self.assertFalse(Zev.objects.filter(name=DEMO_ZEV_LEGACY_NAME).exists())
		# The legacy row was refreshed in place, not shadowed by a new one.
		self.assertEqual(Zev.objects.filter(name=DEMO_ZEV_NAME).count(), 1)
		self.assertEqual(SeedDemoCommand._owned_zevs(self.owner).count(), 2)

	def test_legacy_name_of_another_owner_is_untouched(self):
		# Identification is scoped to the demo owner: a tenant community that
		# happens to share the display name must never be renamed or deleted.
		stranger = make_user("seed_legacy_stranger", UserRole.USER)
		tenant = create_managed_zev(
			name=DEMO_ZEV_LEGACY_NAME,
			owner=stranger,
			start_date=date(2026, 1, 1),
			zev_type="vzev",
			invoice_prefix="TEN",
		)
		self.command._migrate_legacy_demo_zev_names(owner=self.owner)
		self._upsert_demo_zevs()
		self.assertTrue(Zev.objects.filter(pk=tenant.pk).exists())
		self.assertEqual(Zev.objects.get(pk=tenant.pk).name, DEMO_ZEV_LEGACY_NAME)

	def test_each_community_carries_the_config_its_name_implies(self):
		self._upsert_demo_zevs()
		stweg = Zev.objects.get(name=DEMO_ZEV_NAME)
		self.assertEqual(stweg.zev_type, ZevType.ZEV)
		self.assertEqual(stweg.billing_interval, "quarterly")
		self.assertEqual(stweg.invoice_language, InvoiceLanguage.DE)
		self.assertEqual(stweg.vat_mode, VatMode.INCLUSIVE)
		self.assertEqual(stweg.vat_number, "")
		company = Zev.objects.get(name=SECOND_DEMO_ZEV_NAME)
		self.assertEqual(company.zev_type, ZevType.VZEV)
		self.assertEqual(company.billing_interval, "monthly")
		self.assertEqual(company.invoice_language, InvoiceLanguage.EN)
		self.assertEqual(company.vat_mode, VatMode.REGISTERED)
		self.assertEqual(company.vat_number, "CHE-987.654.321")

	def test_previous_month_returns_the_complete_prior_month(self):
		self.assertEqual(previous_month(date(2026, 9, 6)), (date(2026, 8, 1), date(2026, 8, 31)))
		self.assertEqual(previous_month(date(2026, 3, 1)), (date(2026, 2, 1), date(2026, 2, 28)))


class SeedDemoSecondCommunitySeedTests(TestCase):
	"""``_seed_second_community`` must produce a closed (paid/cancelled) month
	and an open draft/approved/sent month, and re-seeding must reproduce that
	exactly instead of piling invoices up."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_second_seed_owner", UserRole.USER)
		self.clara_user = make_user("seed_second_clara", UserRole.USER)
		self.zev = self.command._upsert_zev(
			owner=self.owner,
			name="Seeded Second ZEV",
			zev_type=ZevType.VZEV,
			start_date=date(2026, 7, 1),
			grid_operator="Stadtwerk Demo AG",
			grid_connection_point="CH-DEMO-GRID-0002",
			billing_interval=BillingInterval.MONTHLY,
			invoice_prefix="OZ2",
			invoice_language=InvoiceLanguage.EN,
			bank_iban="CH4431999123000889012",
			bank_name="Demo Energy Bank",
			vat_mode=VatMode.REGISTERED,
			vat_number="CHE-987.654.321",
		)
		self.command._upsert_vat_rates()

	def _seed(self):
		# Only statuses and counts are under test, never consumption volume:
		# swap the dense window readings for a few hourly days per month so
		# the fixture stays small (see ``_seed_sparse_window_readings``).
		with mock.patch.object(
			self.command,
			"_seed_meter_readings",
			side_effect=_seed_sparse_window_readings,
		):
			return self.command._seed_second_community(
				owner=self.owner,
				clara_user=self.clara_user,
				zev=self.zev,
				start_date=date(2026, 7, 1),
				end_date=date(2026, 9, 6),
			)

	def test_seeds_a_closed_and_an_open_month(self):
		invoices, open_start, open_end, closed_invoices, closed_start, closed_end = self._seed()
		self.assertEqual((closed_start, closed_end), (date(2026, 7, 1), date(2026, 7, 31)))
		self.assertEqual((open_start, open_end), (date(2026, 8, 1), date(2026, 8, 31)))
		self.assertTrue(invoices)
		self.assertTrue(closed_invoices)
		# Open month: the normal draft/approved/sent progression only.
		self.assertFalse(
			Invoice.objects.filter(
				zev=self.zev,
				period_start=open_start,
				status__in=[InvoiceStatus.PAID, InvoiceStatus.CANCELLED],
			).exists()
		)
		# Closed month: everything settled, at most one invoice cancelled in error
		# and one reversed by a credit note (whose replacement is a draft).
		closed_statuses = set(
			Invoice.objects.filter(zev=self.zev, period_start=closed_start).values_list("status", flat=True)
		)
		self.assertTrue(closed_statuses.issubset({InvoiceStatus.PAID, InvoiceStatus.CANCELLED, InvoiceStatus.DRAFT}))
		self.assertLessEqual(
			Invoice.objects.filter(zev=self.zev, period_start=closed_start, status=InvoiceStatus.CANCELLED).count(),
			2,
		)
		self.assertEqual(
			sorted(Credit.objects.filter(zev=self.zev).values_list("kind", flat=True)),
			["adjustment", "reversal"],
		)
		# The credit notes do not stay open: the reversal's replacement draft and
		# the next month's invoice each use the one their participant holds.
		reversal = Credit.objects.get(zev=self.zev, kind="reversal")
		adjustment = Credit.objects.get(zev=self.zev, kind="adjustment")
		self.assertEqual(
			reversal.applications.get().invoice.period_start, closed_start,
		)
		applied = adjustment.applications.get()
		self.assertEqual(applied.invoice.period_start, open_start)
		self.assertEqual(applied.invoice.participant_id, adjustment.participant_id)
		self.assertEqual(applied.invoice.credit_applied_chf, applied.amount_chf)

	def test_re_seeding_the_second_community_is_idempotent(self):
		first = self._seed()
		second = self._seed()
		self.assertEqual(len(first[0]), len(second[0]))
		self.assertEqual(len(first[3]), len(second[3]))
		self.assertEqual(
			set(Invoice.objects.filter(zev=self.zev).values_list("period_start", flat=True)),
			{date(2026, 7, 1), date(2026, 8, 1)},
		)


class SeedDemoQualityGapTests(TestCase):
	"""The intentional reading gap must delete exactly its window — and must be
	skipped while the current period is still too young to hold one."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_gap_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Gap ZEV", owner=self.owner)
		self.meter = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="GAP-CONS-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		first_day = date(2026, 8, 1)
		for offset in range(36):  # 2026-08-01 .. 2026-09-05
			MeterReading.objects.create(
				metering_point=self.meter,
				timestamp=datetime.combine(
					first_day + timedelta(days=offset), time(12, 0), tzinfo=timezone.utc
				),
				energy_kwh="0.5000",
				direction=ReadingDirection.IN,
			)

	def test_punch_quality_gap_deletes_only_the_recent_window(self):
		gap_start, gap_end = self.command._punch_quality_gap(
			meter=self.meter,
			after=date(2026, 8, 24),
			end_date=date(2026, 9, 6),
		)
		self.assertEqual((gap_start, gap_end), (date(2026, 8, 25), date(2026, 9, 5)))
		remaining = MeterReading.objects.filter(metering_point=self.meter).count()
		self.assertEqual(remaining, 24)
		# The hole never reaches back past the billed period end.
		self.assertTrue(
			MeterReading.objects.filter(
				metering_point=self.meter,
				timestamp__lt=datetime.combine(gap_start, time.min, tzinfo=timezone.utc),
			).exists()
		)

	def test_punch_quality_gap_is_skipped_when_the_period_is_too_young(self):
		gap_start, gap_end = self.command._punch_quality_gap(
			meter=self.meter,
			after=date(2026, 8, 31),
			end_date=date(2026, 9, 6),
		)
		self.assertEqual((gap_start, gap_end), (None, None))
		self.assertEqual(MeterReading.objects.filter(metering_point=self.meter).count(), 36)


class SeedDemoVatRateTests(TestCase):
	"""The demo bills real VAT figures only when VatRate rows exist; the seed
	must install the standard Swiss history. Its contract is "install missing
	defaults": rates an admin added or edited in a shared development database
 are left alone, because deleting and recreating the canonical rows on top
 of a preserved custom open-ended rate could collide with it."""

	def setUp(self):
		self.command = SeedDemoCommand()
		# The tests below exercise the demo helper itself (except the
		# migration-seeded no-op test — see test_upsert_vat_rates_is_noop_on_migrated_rows).
		clear_vat_rates()

	def test_upsert_vat_rates_installs_the_swiss_history(self):
		self.command._upsert_vat_rates()
		rates = list(VatRate.objects.order_by("valid_from"))
		self.assertEqual([str(rate.rate) for rate in rates], ["0.0770", "0.0810"])
		self.assertEqual(rates[0].valid_to, date(2023, 12, 31))
		self.assertIsNone(rates[1].valid_to)

	def test_upsert_vat_rates_is_idempotent(self):
		self.command._upsert_vat_rates()
		self.command._upsert_vat_rates()
		self.assertEqual(VatRate.objects.count(), 2)

	def test_upsert_vat_rates_leaves_foreign_rates_alone(self):
		# A dev database may carry VAT rates an admin added on top of the
		# standard Swiss history; the seed installs only the missing defaults.
		self.command._upsert_vat_rates()
		foreign = VatRate.objects.create(
			rate="0.0260",
			valid_from=date(2017, 1, 1),
			valid_to=date(2017, 12, 31),
		)
		self.command._upsert_vat_rates()
		self.assertTrue(VatRate.objects.filter(pk=foreign.pk).exists())
		self.assertEqual(VatRate.objects.filter(valid_from=date(2018, 1, 1)).count(), 1)
		self.assertEqual(VatRate.objects.filter(valid_from=date(2024, 1, 1)).count(), 1)

	def test_upsert_vat_rates_keeps_an_admin_edited_canonical_row(self):
		# An admin who corrected the canonical 2024 rate in place keeps their
		# edit; the seed adds only what is missing (no canonical row exists
		# yet here, so it installs the other one and leaves the edit alone).
		VatRate.objects.create(
			rate="0.0850",
			valid_from=date(2024, 1, 1),
			valid_to=None,
		)
		self.command._upsert_vat_rates()
		self.assertEqual(
			str(VatRate.objects.get(valid_from=date(2024, 1, 1)).rate),
			"0.0850",
		)
		self.assertEqual(VatRate.objects.filter(valid_from=date(2018, 1, 1)).count(), 1)

	def test_upsert_vat_rates_preserves_overlapping_custom_dates(self):
		custom = VatRate.objects.create(rate="0.0850", valid_from=date(2025, 1, 1))
		self.command._upsert_vat_rates()
		self.command._upsert_vat_rates()
		custom.refresh_from_db()
		self.assertEqual(custom.rate, Decimal("0.0850"))
		self.assertEqual(VatRate.objects.count(), 2)
		self.assertFalse(VatRate.objects.filter(valid_from=date(2024, 1, 1)).exists())

	def test_upsert_vat_rates_is_noop_on_migrated_rows(self):
		# The demo helper must leave migration-installed defaults alone:
		# install them through the real migration function, then run the
		# helper and assert nothing changed (values, IDs, timestamps).
		import importlib
		from types import SimpleNamespace

		from django.db import connection
		from django.db.migrations.executor import MigrationExecutor

		migration = importlib.import_module("accounts.migrations.0015_seed_vat_rates")
		apps = MigrationExecutor(connection).loader.project_state(
			[("accounts", "0014_user_preferred_zev")]
		).apps
		migration.seed_vat_rates(apps, SimpleNamespace(connection=connection))
		before = list(
			VatRate.objects.order_by("id").values("id", "rate", "valid_from", "valid_to", "created_at", "updated_at")
		)
		self.assertEqual(len(before), 2)

		self.command._upsert_vat_rates()

		self.assertEqual(
			list(
				VatRate.objects.order_by("id").values(
					"id", "rate", "valid_from", "valid_to", "created_at", "updated_at"
				)
			),
			before,
		)


class SeedDemoFeatureFlagTests(TestCase):
	"""The demo enables features that ship off by default (see #691's
	successor issue), so a fresh install is immediately playable instead of
	looking like the feature doesn't exist. Unlike VatRate, this is not
	"install if missing" — an admin who turned it off during a previous demo
	session should have it turned back on by the next re-seed."""

	def setUp(self):
		self.command = SeedDemoCommand()

	def test_enables_the_feasibility_calculator_flag(self):
		self.command._enable_demo_feature_flags()
		flag = FeatureFlag.objects.get(name=FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED)
		self.assertTrue(flag.enabled)

	def test_re_enables_a_flag_an_admin_turned_off(self):
		self.command._enable_demo_feature_flags()
		flag = FeatureFlag.objects.get(name=FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED)
		flag.enabled = False
		flag.save(update_fields=["enabled"])

		self.command._enable_demo_feature_flags()

		flag.refresh_from_db()
		self.assertTrue(flag.enabled)

	def test_is_idempotent(self):
		self.command._enable_demo_feature_flags()
		self.command._enable_demo_feature_flags()
		self.assertEqual(
			FeatureFlag.objects.filter(name=FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED).count(), 1
		)


class SeedDemoCounterRefreshTests(TestCase):
	"""Re-seeding must pull leftover rows back onto the canonical config —
	including the invoice counter, which would otherwise climb (and skip
	numbers) across re-seeds because the seed deletes the invoices it
	generated last time. The contract counter is the exception: issued
	contract snapshots survive a re-seed, so resetting it could mint
	duplicate CTR-YYYY-NNNN document numbers."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_counter_owner", UserRole.USER)

	def _upsert(self):
		return self.command._upsert_zev(
			owner=self.owner,
			name=DEMO_ZEV_NAME,
			zev_type=ZevType.ZEV,
			start_date=date(2026, 1, 1),
			grid_operator="Stadtwerk Demo AG",
			grid_connection_point="CH-DEMO-GRID-0001",
			billing_interval=BillingInterval.QUARTERLY,
			invoice_prefix="OZV",
			invoice_language=InvoiceLanguage.DE,
			bank_iban="CH9300762011623852957",
			bank_name="Demo Energy Bank",
			vat_mode=VatMode.INCLUSIVE,
			vat_number="",
		)

	def test_reseed_resets_the_invoice_counter(self):
		zev = self._upsert()
		Zev.objects.filter(pk=zev.pk).update(invoice_counter=9)
		self._upsert()
		zev.refresh_from_db()
		self.assertEqual(zev.invoice_counter, 1)

	def test_reseed_keeps_the_contract_counter(self):
		zev = self._upsert()
		Zev.objects.filter(pk=zev.pk).update(contract_counter=3)
		self._upsert()
		zev.refresh_from_db()
		self.assertEqual(zev.contract_counter, 3)


class SeedDemoHourlyHistoryTests(TestCase):
	"""The hourly history year gives the reports pages a complete year. It
	must be hourly, stop exactly where the 15-minute window takes over, and
	keep volumes consistent with the profile: one row sums the four
	quarter-hour samples it replaces."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_history_owner", UserRole.USER)
		self.zev = create_managed_zev(
			name="History ZEV",
			owner=self.owner,
			zev_type="vzev",
			start_date=date(2026, 1, 1),
			invoice_prefix="HIS",
		)
		self.meter = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="HIST-METER-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)

	def _seed(self, history_start, stop_date):
		self.command._seed_history_readings(
			history_start=history_start,
			stop_date=stop_date,
			meters=[(self.meter, ReadingDirection.IN, self.command._consumer_one_kwh)],
		)

	def test_history_fills_the_range_hourly_and_stops_before_the_window(self):
		self._seed(date(2025, 1, 1), date(2025, 1, 3))
		readings = MeterReading.objects.filter(metering_point=self.meter).order_by("timestamp")
		self.assertEqual(readings.count(), 2 * 24)
		self.assertEqual(
			readings.filter(resolution=ReadingResolution.HOURLY).count(),
			readings.count(),
		)
		self.assertEqual(readings.first().timestamp, datetime(2025, 1, 1, 0, 0, tzinfo=ZURICH))
		self.assertEqual(readings.last().timestamp, datetime(2025, 1, 2, 23, 0, tzinfo=ZURICH))

	def test_an_hourly_row_sums_the_four_quarter_samples_it_replaces(self):
		self._seed(date(2025, 1, 1), date(2025, 1, 2))
		row = MeterReading.objects.get(
			metering_point=self.meter,
			timestamp=datetime(2025, 1, 1, 13, 0, tzinfo=ZURICH),
		)
		total = sum(
			float(self.command._consumer_one_kwh(datetime(2025, 1, 1, 13, minute, tzinfo=ZURICH), 0))
			for minute in (0, 15, 30, 45)
		)
		self.assertEqual(row.energy_kwh, Decimal(str(round(total, 4))))

	def test_history_is_skipped_when_the_window_precedes_it(self):
		self._seed(date(2025, 6, 1), date(2025, 1, 1))
		self.assertEqual(MeterReading.objects.filter(metering_point=self.meter).count(), 0)


class SeedDemoReadingResolutionTests(TestCase):
	"""The seed window keeps 15-minute rows only for the recent tail; everything
	older is hourly, each hour summing the four quarter samples it replaces, so
	volumes stay consistent across the boundary and the dataset stays small
	enough to re-seed quickly. The boundary is derived from the end date once
	and shared by every meter."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_resolution_owner", UserRole.USER)
		self.zev = create_managed_zev(
			name="Resolution ZEV",
			owner=self.owner,
			zev_type="vzev",
			start_date=date(2026, 1, 1),
			invoice_prefix="RES",
		)
		self.meter = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="RES-METER-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)

	def _seed_window(self, start_date, end_date):
		return self.command._seed_meter_readings(
			start_date=start_date,
			end_date=end_date,
			meters=[(self.meter, ReadingDirection.IN, self.command._consumer_one_kwh)],
		)

	def test_window_is_hourly_until_the_fine_tail_then_15_minute(self):
		fine_from = self._seed_window(date(2026, 1, 1), date(2026, 1, 20))
		self.assertEqual(fine_from, date(2026, 1, 7))
		readings = MeterReading.objects.filter(metering_point=self.meter)
		# Jan 1-6 hourly (6 days x 24h), Jan 7-20 at 15-minute resolution (14 days x 96).
		self.assertEqual(readings.filter(resolution=ReadingResolution.HOURLY).count(), 6 * 24)
		self.assertEqual(readings.filter(resolution=ReadingResolution.FIFTEEN_MIN).count(), 14 * 96)
		self.assertTrue(
			readings.filter(
				timestamp=datetime(2026, 1, 6, 23, 0, tzinfo=ZURICH),
				resolution=ReadingResolution.HOURLY,
			).exists()
		)
		self.assertTrue(
			readings.filter(
				timestamp=datetime(2026, 1, 7, 0, 0, tzinfo=ZURICH),
				resolution=ReadingResolution.FIFTEEN_MIN,
			).exists()
		)

	def test_the_last_hourly_row_sums_its_four_quarter_samples(self):
		self._seed_window(date(2026, 1, 1), date(2026, 1, 20))
		row = MeterReading.objects.get(
			metering_point=self.meter,
			timestamp=datetime(2026, 1, 6, 23, 0, tzinfo=ZURICH),
		)
		total = sum(
			float(
				self.command._consumer_one_kwh(
					datetime(2026, 1, 6, 23, minute, tzinfo=ZURICH), 5
				)
			)
			for minute in (0, 15, 30, 45)
		)
		self.assertEqual(row.energy_kwh, Decimal(str(round(total, 4))))

	def test_short_windows_stay_entirely_15_minute(self):
		fine_from = self._seed_window(date(2026, 2, 1), date(2026, 2, 10))
		self.assertEqual(fine_from, date(2026, 2, 1))
		self.assertEqual(MeterReading.objects.filter(metering_point=self.meter).count(), 10 * 96)
		self.assertFalse(
			MeterReading.objects.filter(
				metering_point=self.meter, resolution=ReadingResolution.HOURLY
			).exists()
		)


class SeedDemoInvoiceSettlementTests(TestCase):
	"""The closed-period run settles every invoice (paid, the last one
	cancelled as if issued in error) — the counterpart for the UI's
	paid/cancelled badges, filters and period totals. Re-seeding must
	reproduce it exactly instead of piling invoices up."""

	PERIOD_START = date(2026, 7, 1)
	PERIOD_END = date(2026, 7, 31)

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_settle_owner", UserRole.USER)
		self.zev = create_managed_zev(
			name="Settlement ZEV",
			owner=self.owner,
			zev_type="vzev",
			start_date=self.PERIOD_START,
			invoice_prefix="SET",
		)
		for name, meter_id in (("Alice", "SET-CONS-1"), ("Bob", "SET-CONS-2")):
			participant = self.command._upsert_participant(
				zev=self.zev,
				user=None,
				title=Participant.Title.MS,
				first_name=name,
				last_name="Household",
				email=f"{name.lower()}@settlement.local",
				phone="+41 31 555 00 00",
				address_line1="Testgasse 1",
				postal_code="3000",
				city="Bern",
				valid_from=self.PERIOD_START,
			)
			meter = self.command._upsert_metering_point(
				zev=self.zev,
				meter_id=meter_id,
				meter_type=MeteringPointType.CONSUMPTION,
				location_description=f"{name}'s consumption meter",
			)
			self.command._ensure_assignment(meter, participant, self.PERIOD_START)
		self.command._seed_tariffs(self.zev, self.PERIOD_START)
		# The status transitions are what these tests assert, never the billed
		# consumption volume, so a couple of hourly days of readings suffice.
		_seed_sparse_window_readings(
			start_date=self.PERIOD_START,
			end_date=self.PERIOD_END,
			meters=[
				(
					MeteringPoint.objects.get(zev=self.zev, meter_id="SET-CONS-1"),
					ReadingDirection.IN,
					self.command._consumer_one_kwh,
				),
				(
					MeteringPoint.objects.get(zev=self.zev, meter_id="SET-CONS-2"),
					ReadingDirection.IN,
					self.command._consumer_two_kwh,
				),
			],
		)

	def test_closed_run_marks_every_invoice_paid_and_the_last_cancelled(self):
		invoices = self.command._seed_invoices(
			self.zev, self.PERIOD_START, self.PERIOD_END, closed=True,
		)
		self.assertEqual(len(invoices), 2)
		cancelled = [invoice for invoice in invoices if invoice.status == InvoiceStatus.CANCELLED]
		paid = [invoice for invoice in invoices if invoice.status == InvoiceStatus.PAID]
		self.assertEqual(len(cancelled), 1)
		self.assertEqual(len(paid), 1)
		# The cancelled one is the highest invoice number — the one issued last.
		self.assertEqual(cancelled[0].invoice_number, max(invoice.invoice_number for invoice in invoices))
		# Settled invoices carry a sent date, like really-sent mail would, and their payment
		# term counts from the printed invoice date.
		for invoice in invoices:
			self.assertIsNotNone(invoice.sent_at)
			self.assertEqual(invoice.invoice_date, self.PERIOD_END)
			self.assertEqual(invoice.due_date, self.PERIOD_END + timedelta(days=self.zev.payment_term_days))

	def test_open_run_is_billed_today(self):
		draft, approved = self.command._seed_invoices(self.zev, self.PERIOD_START, self.PERIOD_END)
		self.assertEqual((draft.status, approved.status), (InvoiceStatus.DRAFT, InvoiceStatus.APPROVED))
		self.assertIsNone(approved.sent_at)
		self.assertEqual(approved.due_date, approved.invoice_date + timedelta(days=self.zev.payment_term_days))
		self.assertGreater(approved.due_date, approved.period_end)

	def test_closed_run_survives_a_reseed(self):
		self.command._seed_invoices(self.zev, self.PERIOD_START, self.PERIOD_END, closed=True)
		# ``_seed_invoices`` never deletes: its callers wipe the ZEV's earlier
		# invoices first (the engine refuses to regenerate past draft).
		Invoice.objects.filter(zev=self.zev).delete()
		self.command._seed_invoices(self.zev, self.PERIOD_START, self.PERIOD_END, closed=True)
		self.assertEqual(Invoice.objects.filter(zev=self.zev).count(), 2)
		self.assertEqual(
			set(Invoice.objects.filter(zev=self.zev).values_list("status", flat=True)),
			{InvoiceStatus.PAID, InvoiceStatus.CANCELLED},
		)


class MeteringPointReadingsDeletionTests(TestCase):
	def setUp(self):
		self.admin_client = APIClient()
		self.owner_client = APIClient()

		self.admin = make_user("admin_delete_readings", UserRole.ADMIN)
		self.owner = make_user("owner_delete_readings", UserRole.USER)

		self.zev = create_managed_zev(
			name="Delete Readings ZEV",
			owner=self.owner,
			zev_type="vzev",
			invoice_prefix="DR",
		)
		self.metering_point = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="MP-DELETE-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)

		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 10, 10, 0, tzinfo=timezone.utc),
			energy_kwh="1.0000",
			direction="in",
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 20, 10, 0, tzinfo=timezone.utc),
			energy_kwh="2.0000",
			direction="in",
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 2, 1, 10, 0, tzinfo=timezone.utc),
			energy_kwh="3.0000",
			direction="in",
		)

		auth(self.admin_client, self.admin)
		auth(self.owner_client, self.owner)

	def test_admin_can_delete_all_readings_for_metering_point(self):
		resp = self.admin_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/",
			{"delete_all": True},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["deleted_count"], 3)
		self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 0)

	def test_admin_can_delete_readings_in_date_range(self):
		resp = self.admin_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/",
			{
				"delete_all": False,
				"date_from": "2026-01-15",
				"date_to": "2026-01-31",
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["deleted_count"], 1)
		remaining = MeterReading.objects.filter(metering_point=self.metering_point).order_by("timestamp")
		self.assertEqual(remaining.count(), 2)
		self.assertEqual(remaining[0].timestamp.date().isoformat(), "2026-01-10")
		self.assertEqual(remaining[1].timestamp.date().isoformat(), "2026-02-01")

	def test_delete_range_requires_dates_when_delete_all_false(self):
		resp = self.admin_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/",
			{"delete_all": False},
			format="json",
		)

		self.assertEqual(resp.status_code, 400)
		self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 3)

	def test_string_false_uses_bounded_deletion(self):
		resp = self.admin_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/",
			{
				"delete_all": "false",
				"date_from": "2026-01-15",
				"date_to": "2026-01-31",
			},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["deleted_count"], 1)
		self.assertEqual(
			list(
				MeterReading.objects.filter(metering_point=self.metering_point)
				.order_by("timestamp")
				.values_list("energy_kwh", flat=True)
			),
			[Decimal("1.0000"), Decimal("3.0000")],
		)

	def test_other_false_inputs_and_omission_never_delete_all(self):
		url = f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/"
		for delete_all in ("0", "off", None):
			with self.subTest(delete_all=delete_all):
				payload = {"date_from": "2026-03-01", "date_to": "2026-03-01"}
				if delete_all is not None:
					payload["delete_all"] = delete_all
				resp = self.admin_client.post(url, payload)
				self.assertEqual(resp.status_code, 200)
				self.assertEqual(resp.data["deleted_count"], 0)
				self.assertEqual(
					MeterReading.objects.filter(metering_point=self.metering_point).count(), 3
				)

	def test_invalid_delete_all_values_are_rejected_without_writes(self):
		url = f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/"
		for invalid in ("definitely", 2, [], {}):
			with self.subTest(invalid=invalid):
				resp = self.admin_client.post(
					url,
					{"delete_all": invalid, "date_from": "2026-01-01", "date_to": "2026-01-31"},
					format="json",
				)
				self.assertEqual(resp.status_code, 400)
				self.assertIn("delete_all", resp.data)
				self.assertEqual(
					MeterReading.objects.filter(metering_point=self.metering_point).count(), 3
				)

	def test_invalid_or_incomplete_ranges_are_rejected_without_writes(self):
		url = f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/"
		for payload, error_field in (
			({"delete_all": False, "date_from": "invalid", "date_to": "2026-01-31"}, "date_from"),
			({"delete_all": False, "date_from": "2026-01-01", "date_to": "invalid"}, "date_to"),
			({"delete_all": False, "date_from": "2026-02-01", "date_to": "2026-01-01"}, "date_to"),
			({"delete_all": False, "date_from": "2026-01-01"}, "date_to"),
			({"delete_all": False, "date_to": "2026-01-31"}, "date_from"),
		):
			with self.subTest(payload=payload):
				resp = self.admin_client.post(url, payload, format="json")
				self.assertEqual(resp.status_code, 400)
				self.assertIn(error_field, resp.data)
				self.assertEqual(
					MeterReading.objects.filter(metering_point=self.metering_point).count(), 3
				)

	def test_non_admin_cannot_delete_readings(self):
		resp = self.owner_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/",
			{"delete_all": True},
			format="json",
		)

		self.assertEqual(resp.status_code, 403)

	def test_delete_readings_removes_held_rows_and_flags_invoices(self):
		participant = Participant.objects.create(
			zev=self.zev,
			first_name="Delete",
			last_name="Impact",
			email="delete.impact@example.com",
			valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=participant,
			valid_from=date(2026, 1, 1),
		)
		invoice = Invoice.objects.create(
			invoice_number="DR-DELETE-1",
			zev=self.zev,
			participant=participant,
			period_start=date(2026, 1, 1),
			period_end=date(2026, 1, 31),
			status=InvoiceStatus.DRAFT,
			total_chf=Decimal("42.00"),
		)
		QuarantinedReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 10, 10, 0, tzinfo=timezone.utc),
			energy_kwh=Decimal("1.0000"),
			direction=ReadingDirection.IN,
		)

		resp = self.admin_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.id}/delete-readings/",
			{"delete_all": True},
			format="json",
		)

		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["deleted_count"], 3)
		self.assertEqual(
			QuarantinedReading.objects.filter(metering_point=self.metering_point).count(), 0
		)
		self.assertTrue(
			InvoiceReadingImpact.objects.filter(invoice=invoice, resolved_at__isnull=True).exists()
		)


	def test_held_only_deletion_reports_both_streams_in_response_and_audit(self):
		from metering.models import QuarantinedReading
		MeterReading.objects.filter(metering_point=self.metering_point).delete()
		QuarantinedReading.objects.create(
			metering_point=self.metering_point, timestamp=datetime(2026, 1, 10, tzinfo=timezone.utc),
			energy_kwh="1", direction="in", business_reason="C38",
		)
		resp = self.admin_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.pk}/delete-readings/",
			{"delete_all": True}, format="json",
		)
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data, {"deleted_count": 0, "deleted_readings": 0, "deleted_quarantined_readings": 1})
		self.assertFalse(QuarantinedReading.objects.filter(metering_point=self.metering_point).exists())
		event = AuditEvent.objects.get(action_type="metering_point.delete_readings", target_id=str(self.metering_point.pk))
		self.assertEqual(event.metadata_json["deleted_readings"], 0)
		self.assertEqual(event.metadata_json["deleted_quarantined_readings"], 1)
		self.assertIn("1 held", event.summary)
		self.assertFalse(InvoiceReadingImpact.objects.exists())

	def test_range_deletion_counts_both_streams_and_preserves_outside_values(self):
		from metering.models import QuarantinedReading
		for month, day in [(1, 10), (1, 20), (2, 1)]:
			QuarantinedReading.objects.create(
				metering_point=self.metering_point, timestamp=datetime(2026, month, day, 10, tzinfo=timezone.utc),
				energy_kwh="1", direction="in",
			)
		resp = self.admin_client.post(
			f"/api/v1/zev/metering-points/{self.metering_point.pk}/delete-readings/",
			{"delete_all": False, "date_from": "2026-01-15", "date_to": "2026-01-31"}, format="json",
		)
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data, {"deleted_count": 1, "deleted_readings": 1, "deleted_quarantined_readings": 1})
		self.assertEqual(QuarantinedReading.objects.filter(metering_point=self.metering_point).count(), 2)
		self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 2)
		event = AuditEvent.objects.get(action_type="metering_point.delete_readings", target_id=str(self.metering_point.pk))
		self.assertEqual(event.metadata_json["deleted_readings"], 1)
		self.assertEqual(event.metadata_json["deleted_quarantined_readings"], 1)


class MeteringPointCascadeInfoTests(TestCase):
	"""``reading_count``/``assignment_count``/first/last reading timestamps
	describe the cascade a delete would take with it (metering_point.py#L27
	CASCADEs both MeterReading and MeteringPointAssignment), so the frontend
	can show it in the delete confirmation instead of a bare warning."""

	def setUp(self):
		self.admin_client = APIClient()
		self.admin = make_user("admin_cascade_info", UserRole.ADMIN)

		self.zev = create_managed_zev(
			name="Cascade Info ZEV",
			owner=make_user("owner_cascade_info", UserRole.USER),
			zev_type="vzev",
			invoice_prefix="CI",
		)
		self.metering_point = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="MP-CASCADE-1",
			meter_type=MeteringPointType.CONSUMPTION,
		)
		self.empty_metering_point = MeteringPoint.objects.create(
			zev=self.zev,
			meter_id="MP-CASCADE-2",
			meter_type=MeteringPointType.CONSUMPTION,
		)

		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 1, 10, 10, 0, tzinfo=timezone.utc),
			energy_kwh="1.0000",
			direction="in",
		)
		MeterReading.objects.create(
			metering_point=self.metering_point,
			timestamp=datetime(2026, 3, 20, 10, 0, tzinfo=timezone.utc),
			energy_kwh="2.0000",
			direction="in",
		)

		participant = Participant.objects.create(
			zev=self.zev,
			first_name="Anna",
			last_name="Consumer",
			valid_from=date(2026, 1, 1),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=participant,
			valid_from=date(2026, 1, 1),
		)

		auth(self.admin_client, self.admin)

	def test_list_reports_cascade_counts_and_reading_span(self):
		resp = self.admin_client.get("/api/v1/zev/metering-points/")
		self.assertEqual(resp.status_code, 200)

		by_id = {row["id"]: row for row in resp.data["results"]}
		row = by_id[str(self.metering_point.id)]
		self.assertEqual(row["reading_count"], 2)
		self.assertEqual(row["assignment_count"], 1)
		self.assertEqual(row["first_reading_at"].date().isoformat(), "2026-01-10")
		self.assertEqual(row["last_reading_at"].date().isoformat(), "2026-03-20")

		empty_row = by_id[str(self.empty_metering_point.id)]
		self.assertEqual(empty_row["reading_count"], 0)
		self.assertEqual(empty_row["assignment_count"], 0)
		self.assertIsNone(empty_row["first_reading_at"])
		self.assertIsNone(empty_row["last_reading_at"])

		# `resp.data` is the pre-render representation (raw datetime objects);
		# confirm the actual JSON body — what the frontend receives — encodes
		# the timestamp as an ISO 8601 string rather than failing to serialize.
		json_row = {r["id"]: r for r in resp.json()["results"]}[str(self.metering_point.id)]
		self.assertEqual(json_row["first_reading_at"][:10], "2026-01-10")

	def test_list_counts_are_not_inflated_by_crossed_relations(self):
		"""Readings and assignments are independent reverse relations; a join
		over both yields readings × assignments rows. Each count must still
		describe only its own relation, and the reading span must stay put."""
		second_participant = Participant.objects.create(
			zev=self.zev,
			first_name="Beat",
			last_name="Consumer",
			valid_from=date(2025, 1, 1),
			valid_to=date(2025, 12, 31),
		)
		MeteringPointAssignment.objects.create(
			metering_point=self.metering_point,
			participant=second_participant,
			valid_from=date(2025, 1, 1),
			valid_to=date(2025, 12, 31),
		)

		resp = self.admin_client.get("/api/v1/zev/metering-points/")
		self.assertEqual(resp.status_code, 200)

		row = {r["id"]: r for r in resp.data["results"]}[str(self.metering_point.id)]
		self.assertEqual(row["reading_count"], 2)
		self.assertEqual(row["assignment_count"], 2)
		self.assertEqual(row["first_reading_at"].date().isoformat(), "2026-01-10")
		self.assertEqual(row["last_reading_at"].date().isoformat(), "2026-03-20")

	def test_retrieve_reports_cascade_counts(self):
		resp = self.admin_client.get(f"/api/v1/zev/metering-points/{self.metering_point.id}/")
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["reading_count"], 2)
		self.assertEqual(resp.data["assignment_count"], 1)

	def test_create_response_reports_zero_counts_for_a_new_metering_point(self):
		"""The instance create() returns isn't fetched through the annotated
		queryset, so the serializer's SerializerMethodField fallback (a live
		count) must kick in rather than raising or omitting the field."""
		resp = self.admin_client.post(
			"/api/v1/zev/metering-points/",
			{
				"zev": str(self.zev.id),
				"meter_id": "MP-CASCADE-NEW",
				"meter_type": MeteringPointType.CONSUMPTION,
				"is_active": True,
			},
			format="json",
		)
		self.assertEqual(resp.status_code, 201)
		self.assertEqual(resp.data["reading_count"], 0)
		self.assertEqual(resp.data["assignment_count"], 0)


class MeteringPointBehindMeterGenerationTests(TestCase):
	"""SPEC-2026-behind-the-meter-generation §4.1: the flag is only allowed on
	a bidirectional or production metering point, checked against the
	effective ``meter_type`` (incoming value or the instance's, on a partial
	update)."""

	def setUp(self):
		self.admin_client = APIClient()
		self.admin = make_user("admin_behind_meter", UserRole.ADMIN)
		self.zev = create_managed_zev(
			name="Behind Meter ZEV",
			owner=make_user("owner_behind_meter", UserRole.USER),
			zev_type="vzev",
			invoice_prefix="BM",
		)
		auth(self.admin_client, self.admin)

	def test_behind_meter_generation_defaults_false(self):
		mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="BM-1", meter_type=MeteringPointType.CONSUMPTION,
		)
		self.assertFalse(mp.has_behind_meter_generation)

	def test_behind_meter_generation_allowed_for_bidirectional_and_production(self):
		for meter_id, meter_type in (
			("BM-BIDI-1", MeteringPointType.BIDIRECTIONAL),
			("BM-PROD-1", MeteringPointType.PRODUCTION),
		):
			resp = self.admin_client.post(
				"/api/v1/zev/metering-points/",
				{
					"zev": str(self.zev.id),
					"meter_id": meter_id,
					"meter_type": meter_type,
					"has_behind_meter_generation": True,
				},
				format="json",
			)
			self.assertEqual(resp.status_code, 201, resp.data)
			self.assertTrue(resp.data["has_behind_meter_generation"])

	def test_behind_meter_generation_rejected_for_consumption(self):
		resp = self.admin_client.post(
			"/api/v1/zev/metering-points/",
			{
				"zev": str(self.zev.id),
				"meter_id": "BM-CONS-1",
				"meter_type": MeteringPointType.CONSUMPTION,
				"has_behind_meter_generation": True,
			},
			format="json",
		)
		self.assertEqual(resp.status_code, 400)
		self.assertIn("has_behind_meter_generation", resp.data)

	def test_partial_update_to_consumption_with_flag_set_is_rejected(self):
		mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="BM-BIDI-2", meter_type=MeteringPointType.BIDIRECTIONAL,
			has_behind_meter_generation=True,
		)
		resp = self.admin_client.patch(
			f"/api/v1/zev/metering-points/{mp.id}/",
			{"meter_type": MeteringPointType.CONSUMPTION},
			format="json",
		)
		self.assertEqual(resp.status_code, 400)
		self.assertIn("has_behind_meter_generation", resp.data)


class NextInvoiceNumberTests(TestCase):
	"""Guards the F()-expression counter increment used during invoice generation."""

	def setUp(self):
		self.owner = make_user("inv_num_owner", UserRole.USER)
		self.zev = create_managed_zev(
			name="Counter ZEV",
			owner=self.owner,
			zev_type="vzev",
			invoice_prefix="C",
			invoice_counter=1,
		)

	def test_format_uses_prefix_and_zero_padded_counter(self):
		self.assertEqual(self.zev.next_invoice_number(), "C-00001")

	def test_counter_increments_without_gaps_or_repeats(self):
		numbers = [self.zev.next_invoice_number() for _ in range(5)]

		self.assertEqual(numbers, ["C-00001", "C-00002", "C-00003", "C-00004", "C-00005"])
		# All numbers are unique (no repeats) and strictly monotonic.
		self.assertEqual(len(set(numbers)), len(numbers))
		self.zev.refresh_from_db()
		self.assertEqual(self.zev.invoice_counter, 6)

	def test_counter_persists_across_instances(self):
		first = self.zev.next_invoice_number()
		# A freshly-loaded instance must continue from the persisted counter.
		reloaded = Zev.objects.get(pk=self.zev.pk)
		second = reloaded.next_invoice_number()

		self.assertEqual(first, "C-00001")
		self.assertEqual(second, "C-00002")


class SeedDemoPeriodHelpersTests(TestCase):
	"""``seed_demo`` derives its window from today, so the quarter maths must
	hold across year boundaries — a fixed window silently goes stale and leaves
	the dashboard, charts and invoice pages empty."""

	def test_quarter_start_snaps_to_the_containing_quarter(self):
		self.assertEqual(quarter_start(date(2026, 7, 9)), date(2026, 7, 1))
		self.assertEqual(quarter_start(date(2026, 4, 1)), date(2026, 4, 1))
		self.assertEqual(quarter_start(date(2026, 3, 31)), date(2026, 1, 1))
		self.assertEqual(quarter_start(date(2026, 12, 31)), date(2026, 10, 1))

	def test_previous_quarter_is_the_last_complete_quarter(self):
		self.assertEqual(previous_quarter(date(2026, 7, 9)), (date(2026, 4, 1), date(2026, 6, 30)))
		self.assertEqual(previous_quarter(date(2026, 4, 1)), (date(2026, 1, 1), date(2026, 3, 31)))

	def test_previous_quarter_crosses_the_year_boundary(self):
		self.assertEqual(previous_quarter(date(2026, 1, 5)), (date(2025, 10, 1), date(2025, 12, 31)))

	def test_previous_quarter_handles_a_leap_day(self):
		self.assertEqual(previous_quarter(date(2024, 2, 29)), (date(2023, 10, 1), date(2023, 12, 31)))

	def test_years_before_steps_back_whole_years(self):
		self.assertEqual(years_before(date(2026, 4, 1), 1), date(2025, 4, 1))
		self.assertEqual(years_before(date(2026, 4, 1), 2), date(2024, 4, 1))
		self.assertEqual(years_before(date(2026, 1, 1), 0), date(2026, 1, 1))

	def test_years_before_clamps_a_leap_day_onto_a_common_year(self):
		"""Reachable only via --start-date; date.replace would raise instead."""
		self.assertEqual(years_before(date(2024, 2, 29), 1), date(2023, 2, 28))


class SeedDemoTariffVersionTests(TestCase):
	"""The demo ZEV carries versioned tariffs, so the Tariffs page shows the
	version history and the price chart at all — both need more than one version
	to appear, and the previous seed produced exactly one per name."""

	def setUp(self):
		self.owner = make_user("seed_tariffs_owner", UserRole.USER)
		self.zev = create_managed_zev(name="Seed Tariffs ZEV", owner=self.owner)
		self.valid_from = date(2026, 4, 1)

	def _seed(self, valid_from=None):
		SeedDemoCommand()._seed_tariffs(self.zev, valid_from or self.valid_from)

	def _versions(self, name):
		return list(Tariff.objects.filter(zev=self.zev, name=name).order_by("valid_from"))

	def test_seeds_several_versions_of_a_tariff(self):
		self._seed()
		self.assertEqual(len(self._versions("Grid Energy HT/NT")), 3)
		self.assertEqual(len(self._versions("Local Solar Energy")), 3)
		self.assertEqual(len(self._versions("Levies on Grid Energy")), 3)

	def test_leaves_a_single_version_tariff_for_contrast(self):
		self._seed()
		self.assertEqual(len(self._versions("Feed-in Credit")), 1)
		self.assertEqual(len(self._versions("Metering Service Fee")), 1)

	def test_all_tariffs_cover_the_paid_history_year(self):
		history_start = date(2025, 1, 1)
		SeedDemoCommand()._seed_tariffs(self.zev, self.valid_from, history_start=history_start)
		for name in Tariff.objects.filter(zev=self.zev).values_list("name", flat=True).distinct():
			with self.subTest(name=name):
				self.assertIsNotNone(active_version(self._versions(name), history_start))
				self.assertIsNotNone(active_version(self._versions(name), date(2025, 12, 31)))

	def test_the_version_timeline_is_continuous(self):
		"""A gap bills the energy inside it at nothing, so demo data must not
		ship one — the point of the versioning UI is to prevent them."""
		self._seed()
		for name in ("Local Solar Energy", "Grid Energy HT/NT", "Levies on Grid Energy"):
			with self.subTest(name=name):
				self.assertEqual(find_gaps(self._versions(name)), [])

	def test_only_the_newest_version_is_open_ended(self):
		self._seed()
		versions = self._versions("Grid Energy HT/NT")
		self.assertEqual([version.valid_from for version in versions], [
			date(2024, 4, 1), date(2025, 4, 1), date(2026, 4, 1),
		])
		self.assertEqual([version.valid_to for version in versions], [
			date(2025, 3, 31), date(2026, 3, 31), None,
		])

	def test_a_scheduled_change_follows_the_version_in_force(self):
		"""Only a tariff whose spec carries upcoming prices gets one, and only
		when the caller says when it starts."""
		starts = date(2026, 12, 22)
		SeedDemoCommand()._seed_tariffs(self.zev, self.valid_from, upcoming_from=starts)
		versions = self._versions("Grid Energy HT/NT")
		self.assertEqual([version.valid_from for version in versions][-2:], [date(2026, 4, 1), starts])
		self.assertEqual(versions[-2].valid_to, date(2026, 12, 21))
		self.assertIsNone(versions[-1].valid_to)
		self.assertEqual(find_gaps(versions), [])
		prices = {period.period_type: period.price_chf_per_kwh for period in versions[-1].periods.all()}
		self.assertEqual(prices, {PeriodType.HIGH: Decimal("0.30975"), PeriodType.LOW: Decimal("0.23625")})
		self.assertEqual(len(self._versions("Local Solar Energy")), 3)

	def test_the_active_version_carries_the_current_prices(self):
		"""History is added behind the billed window, so invoices generated from
		the seed bill exactly what they billed before it existed."""
		self._seed()
		active = self._versions("Grid Energy HT/NT")[-1]
		prices = {period.period_type: period.price_chf_per_kwh for period in active.periods.all()}
		self.assertEqual(prices[PeriodType.HIGH], Decimal("0.29500"))
		self.assertEqual(prices[PeriodType.LOW], Decimal("0.22500"))

	def test_historical_versions_reuse_the_band_structure_at_older_prices(self):
		self._seed()
		oldest = self._versions("Grid Energy HT/NT")[0]
		bands = {period.period_type: period for period in oldest.periods.all()}
		self.assertEqual(bands[PeriodType.HIGH].price_chf_per_kwh, Decimal("0.24500"))
		self.assertEqual(bands[PeriodType.LOW].price_chf_per_kwh, Decimal("0.19500"))
		# The HT window itself does not change when its price does.
		self.assertEqual(bands[PeriodType.HIGH].weekdays, "0,1,2,3,4")
		self.assertEqual(bands[PeriodType.HIGH].time_from, time(7, 0))

	def test_a_percentage_tariff_versions_its_percentage(self):
		self._seed()
		versions = self._versions("Levies on Grid Energy")
		self.assertEqual(versions[0].billing_mode, BillingMode.PERCENTAGE_OF_ENERGY)
		self.assertEqual(
			[version.periods.get().percentage for version in versions],
			[Decimal("15.00"), Decimal("16.50"), Decimal("18.00")],
		)

	def test_re_seeding_the_same_window_is_idempotent(self):
		self._seed()
		self._seed()
		self.assertEqual(len(self._versions("Grid Energy HT/NT")), 3)
		self.assertEqual(active_version(self._versions("Grid Energy HT/NT"), date(2026, 5, 1)).valid_to, None)

	def test_re_seeding_after_the_window_moves_does_not_collide(self):
		"""The seed window advances a quarter at a time and the history is
		anchored to it, so the second run's windows overlap the first run's. The
		overlap guard raises on save, so the old versions have to go first."""
		self._seed(date(2026, 1, 1))
		self._seed(date(2026, 4, 1))
		versions = self._versions("Grid Energy HT/NT")
		self.assertEqual([version.valid_from for version in versions], [
			date(2024, 4, 1), date(2025, 4, 1), date(2026, 4, 1),
		])

	def test_re_seeding_leaves_a_hand_added_tariff_alone(self):
		self._seed()
		Tariff.objects.create(
			zev=self.zev, name="Hand Added Levy", category="levies",
			billing_mode=BillingMode.MONTHLY_FEE, fixed_price_chf=Decimal("3.00"),
			valid_from=date(2026, 4, 1),
		)
		self._seed()
		self.assertTrue(Tariff.objects.filter(zev=self.zev, name="Hand Added Levy").exists())


class AllocationModelAndApiTests(TestCase):
	"""Model defaults and API round-trip for allocation_mode / allocation_weight
	(shared metering points, docs/specs/2026-08-shared-metering-points.md)."""

	def setUp(self):
		self.client = APIClient()
		self.admin = make_user("alloc_admin", UserRole.ADMIN)
		self.zev = create_managed_zev(
			name="Alloc ZEV", owner=self.admin, zev_type="vzev", invoice_prefix="A",
		)
		self.participant = Participant.objects.create(
			zev=self.zev, first_name="Alloc", last_name="Participant",
			email="alloc@example.com", valid_from=date(2026, 1, 1),
		)
		self.mp = MeteringPoint.objects.create(
			zev=self.zev, meter_id="ALLOC-MP-1", meter_type=MeteringPointType.CONSUMPTION,
		)
		auth(self.client, self.admin)

	def test_assignment_allocation_mode_defaults_to_personal(self):
		assignment = MeteringPointAssignment.objects.create(
			metering_point=self.mp, participant=self.participant, valid_from=date(2026, 1, 1),
		)
		self.assertEqual(assignment.allocation_mode, AllocationMode.PERSONAL)

	def test_assignment_accepts_community_allocation_mode_via_api(self):
		resp = self.client.post(
			"/api/v1/zev/metering-point-assignments/",
			{
				"metering_point": str(self.mp.id),
				"participant": str(self.participant.id),
				"valid_from": "2026-01-01",
				"allocation_mode": "community",
			},
			format="json",
		)
		self.assertEqual(resp.status_code, 201, resp.content)
		self.assertEqual(resp.data["allocation_mode"], "community")

	def test_participant_allocation_weight_defaults_to_one(self):
		self.assertEqual(self.participant.allocation_weight, Decimal("1"))

	def test_zero_and_negative_allocation_weight_rejected(self):
		for bad_weight in ("0", "-1"):
			with self.subTest(bad_weight=bad_weight):
				resp = self.client.patch(
					f"/api/v1/zev/participants/{self.participant.id}/",
					{"allocation_weight": bad_weight},
					format="json",
				)
				self.assertEqual(resp.status_code, 400)
				self.assertIn("allocation_weight", resp.data)

	def test_allocation_mode_exposed_in_assignment_serializer(self):
		assignment = MeteringPointAssignment.objects.create(
			metering_point=self.mp, participant=self.participant, valid_from=date(2026, 1, 1),
			allocation_mode=AllocationMode.COMMUNITY,
		)
		resp = self.client.get(f"/api/v1/zev/metering-point-assignments/{assignment.id}/")
		self.assertEqual(resp.status_code, 200)
		self.assertEqual(resp.data["allocation_mode"], "community")

	def test_allocation_weight_exposed_and_writable_in_participant_serializer(self):
		get_resp = self.client.get(f"/api/v1/zev/participants/{self.participant.id}/")
		self.assertEqual(get_resp.data["allocation_weight"], "1.0000")

		patch_resp = self.client.patch(
			f"/api/v1/zev/participants/{self.participant.id}/",
			{"allocation_weight": "2.5000"},
			format="json",
		)
		self.assertEqual(patch_resp.status_code, 200, patch_resp.content)
		self.participant.refresh_from_db()
		self.assertEqual(self.participant.allocation_weight, Decimal("2.5000"))


class SeedDemoLegacyNameCollisionTests(TestCase):
	"""Legacy-name migration must deduplicate the demo owner's rows that would
	collide on the current flagship name: ``Zev.name`` carries no unique
	constraint, so two rows renamed onto one name would make the later upsert
	raise ``MultipleObjectsReturned`` and roll the whole seed back. Only the
	demo owner's rows are ever candidates — identification by display name
	alone must never touch another tenant's community."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_legacy_collision_owner", UserRole.USER)
		self.stranger = make_user("seed_legacy_collision_stranger", UserRole.USER)

	def _create(self, name, owner=None):
		return create_managed_zev(
			name=name, owner=owner or self.owner, start_date=date(2026, 1, 1),
			zev_type="vzev", invoice_prefix="OZV",
		)

	def _flagship_upsert(self):
		return self.command._upsert_zev(
			owner=self.owner,
			name=DEMO_ZEV_NAME,
			zev_type=ZevType.ZEV,
			start_date=date(2026, 1, 1),
			grid_operator="Stadtwerk Demo AG",
			grid_connection_point="CH-DEMO-GRID-0001",
			billing_interval="quarterly",
			invoice_prefix="OZV",
			invoice_language="de",
			bank_iban="CH9300762011623852957",
			bank_name="Demo Energy Bank",
			vat_mode="inclusive",
			vat_number="",
		)

	def test_legacy_row_next_to_an_already_migrated_row_is_dropped(self):
		self._create(DEMO_ZEV_NAME)
		self._create(DEMO_ZEV_LEGACY_NAME)
		self.command._migrate_legacy_demo_zev_names(owner=self.owner)
		self._flagship_upsert()
		self.assertEqual(SeedDemoCommand._owned_zevs(self.owner).filter(name=DEMO_ZEV_NAME).count(), 1)
		self.assertFalse(Zev.objects.filter(name=DEMO_ZEV_LEGACY_NAME).exists())

	def test_duplicate_legacy_rows_keep_the_newest_one(self):
		self._create(DEMO_ZEV_LEGACY_NAME)
		newer = self._create(DEMO_ZEV_LEGACY_NAME)
		self.command._migrate_legacy_demo_zev_names(owner=self.owner)
		self._flagship_upsert()
		rows = list(SeedDemoCommand._owned_zevs(self.owner).filter(name=DEMO_ZEV_NAME))
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].pk, newer.pk)
		self.assertFalse(Zev.objects.filter(name=DEMO_ZEV_LEGACY_NAME).exists())

	def test_duplicate_legacy_row_with_invoices_is_cleared(self):
		# A legacy duplicate can carry invoices from an older seed run, and
		# Invoice.zev is PROTECT — the cleanup must clear them before deleting
		# the superseded community instead of raising ProtectedError.
		from invoices.models import Invoice, InvoiceStatus
		from invoices.test_helpers import make_invoice, make_participant

		self._create(DEMO_ZEV_NAME)
		legacy = self._create(DEMO_ZEV_LEGACY_NAME)
		participant = make_participant(legacy)
		make_invoice(legacy, participant, inv_status=InvoiceStatus.SENT)
		self.command._migrate_legacy_demo_zev_names(owner=self.owner)
		self._flagship_upsert()
		self.assertFalse(Zev.objects.filter(name=DEMO_ZEV_LEGACY_NAME).exists())
		self.assertEqual(Invoice.objects.filter(zev=legacy).count(), 0)
		self.assertEqual(
			SeedDemoCommand._owned_zevs(self.owner).filter(name=DEMO_ZEV_NAME).count(), 1
		)

	def test_current_name_upsert_does_not_take_over_another_owners_community(self):
		tenant = self._create(DEMO_ZEV_NAME, owner=self.stranger)
		self._flagship_upsert()
		self._flagship_upsert()
		tenant.refresh_from_db()
		self.assertEqual(zev_manager(tenant), self.stranger)
		self.assertEqual(Zev.objects.filter(name=DEMO_ZEV_NAME).count(), 2)

	def test_only_the_demo_owner_is_affected(self):
		# A tenant sharing the legacy display name keeps their row untouched
		# even when the demo owner's own rows collide on the current name.
		tenant = self._create(DEMO_ZEV_LEGACY_NAME, owner=self.stranger)
		self._create(DEMO_ZEV_LEGACY_NAME)
		self._create(DEMO_ZEV_NAME)
		self.command._migrate_legacy_demo_zev_names(owner=self.owner)
		self.assertFalse(SeedDemoCommand._owned_zevs(self.owner).filter(name=DEMO_ZEV_LEGACY_NAME).exists())
		self.assertTrue(Zev.objects.filter(pk=tenant.pk, name=DEMO_ZEV_LEGACY_NAME).exists())


class SeedDemoWindowShiftTests(TestCase):
	"""A re-seed with a moved window must not leave stale readings behind: the
	flagship wipes all of its meters' readings each run, and the second
	community has to do the same — wiping only the window used to leave the
	previous run's rows on disk once the window moved on."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_window_owner", UserRole.USER)
		self.clara_user = make_user("seed_window_clara", UserRole.USER)
		self.zev = self.command._upsert_zev(
			owner=self.owner,
			name="Seeded Second ZEV",
			zev_type=ZevType.VZEV,
			start_date=date(2026, 7, 1),
			grid_operator="Stadtwerk Demo AG",
			grid_connection_point="CH-DEMO-GRID-0002",
			billing_interval="monthly",
			invoice_prefix="OZ2",
			invoice_language="en",
			bank_iban="CH4431999123000889012",
			bank_name="Demo Energy Bank",
			vat_mode="registered",
			vat_number="CHE-987.654.321",
		)
		self.command._upsert_vat_rates()

	def _seed(self, start_date, end_date):
		# Window hygiene, not consumption volume, is under test here: keep the
		# fixture small with a few hourly days per month.
		with mock.patch.object(
			self.command,
			"_seed_meter_readings",
			side_effect=_seed_sparse_window_readings,
		):
			return self.command._seed_second_community(
				owner=self.owner,
				clara_user=self.clara_user,
				zev=self.zev,
				start_date=start_date,
				end_date=end_date,
			)

	def test_shifted_window_leaves_no_readings_outside_it(self):
		self._seed(date(2026, 7, 1), date(2026, 9, 6))
		self._seed(date(2026, 8, 1), date(2026, 10, 6))

		all_readings = MeterReading.objects.filter(metering_point__zev=self.zev)
		self.assertTrue(all_readings.exists())
		# July rows from the first window fall outside the second window and
		# must be gone, not just the rows inside the new window replaced.
		self.assertFalse(
			all_readings.filter(
				timestamp__lt=datetime.combine(date(2026, 8, 1), time.min, tzinfo=timezone.utc)
			).exists()
		)


class SeedDemoAuditResetTests(TestCase):
	"""The demo audit reset is scoped: it clears the two demo ZEVs' events and
	the demo actors' events without a ZEV, but must not delete those actors'
	events on *other* communities in a shared dev database."""

	def setUp(self):
		self.command = SeedDemoCommand()
		self.owner = make_user("seed_audit_owner", UserRole.USER)
		self.admin = make_user("seed_audit_admin", UserRole.ADMIN)
		self.anna_user = make_user("seed_audit_anna", UserRole.USER)
		self.stranger = make_user("seed_audit_stranger", UserRole.USER)
		self.demo_one = create_managed_zev(name="Demo One", owner=self.owner)
		self.demo_two = create_managed_zev(name="Demo Two", owner=self.owner)
		self.other_zev = create_managed_zev(name="Other Community", owner=self.owner)

	def _event(self, user, zev=None):
		return record_audit_event(
			user=user,
			zev=zev,
			action_category=AuditActionCategory.GOVERNANCE,
			action_type="demo.seed.test",
			target_type="zev.Zev",
			summary="Demo audit test event.",
		)

	def _reset(self):
		self.command._reset_demo_audit_trail(
			owner=self.owner,
			admin=self.admin,
			anna_user=self.anna_user,
			zev=self.demo_one,
			second_zev=self.demo_two,
		)

	def test_reset_clears_demo_trails_but_keeps_other_communities(self):
		removed = [
			self._event(self.owner, zev=self.demo_one),
			self._event(self.anna_user, zev=self.demo_two),
			self._event(self.stranger, zev=self.demo_one),  # actor irrelevant on a demo ZEV
			self._event(self.owner),  # demo actor without a ZEV (e.g. vat_rate.create)
			self._event(self.admin),
			self._event(self.anna_user),
		]
		survivors = [
			self._event(self.owner, zev=self.other_zev),
			self._event(self.stranger, zev=self.other_zev),
			self._event(self.stranger),  # non-demo actor, no ZEV
		]

		self._reset()

		for event in removed:
			with self.subTest(pk=event.pk):
				self.assertFalse(AuditEvent.objects.filter(pk=event.pk).exists())
		for event in survivors:
			with self.subTest(pk=event.pk):
				self.assertTrue(AuditEvent.objects.filter(pk=event.pk).exists())


class SeedDemoWindow:
	"""The pinned seed window and the helper that runs ``seed_demo`` on it."""

	# Pinned, so the seed's dates relative to --end-date ("last year") are
	# fixed: the expectations below derive from END, not from today.
	END = date(2026, 1, 15)
	LAST_YEAR = END.year - 1
	WINDOW = ["--start-date=2025-11-01", f"--end-date={END.isoformat()}"]

	@classmethod
	def _run(cls, window=None):
		buf = StringIO()
		with mock.patch(
			"zev.management.commands.seed_demo.issue_contract_pdf",
			return_value=(None, False),
		), mock.patch(
			"zev.management.commands.seed_demo.save_invoice_pdf",
		) as save_pdf, cls.captureOnCommitCallbacks(execute=True):
			call_command("seed_demo", *(window or cls.WINDOW), stdout=buf, stderr=buf)
		return save_pdf


@override_settings(DEBUG=True)
class SeedDemoReseedTests(SeedDemoWindow, TestCase):
	"""Run the seed twice to check idempotence and share the result across subtests.

	Separate tests would repeat the expensive seed on each work-stealing worker.
	Cases needing their own date range live in ``SeedDemoEndToEndTests``.
	"""

	@classmethod
	def setUpTestData(cls):
		mails_before = len(mail.outbox)
		cls._run()
		cls.first = cls._snapshot()
		save_pdf = cls._run()
		cls.second = cls._snapshot()
		cls.rendered = [call.args[0].pk for call in save_pdf.call_args_list]
		cls.mails_sent = len(mail.outbox) - mails_before

	@classmethod
	def _snapshot(cls):
		return {
			"readings": MeterReading.objects.count(),
			"invoices": Invoice.objects.count(),
			"invoice_numbers": set(Invoice.objects.values_list("invoice_number", flat=True)),
			"invoice_totals": set(Invoice.objects.values_list("invoice_number", "total_chf")),
			"dynamic_sources": DynamicTariffSource.objects.count(),
			"dynamic_points": DynamicPricePoint.objects.count(),
			"email_logs": EmailLog.objects.count(),
			"import_logs": ImportLog.objects.count(),
			"reading_impacts": InvoiceReadingImpact.objects.count(),
			"audit_events": AuditEvent.objects.count(),
			"contracts": ContractIssue.objects.count(),
			"zevs": Zev.objects.count(),
		}

	def test_the_seeded_and_re_seeded_database(self):
		for check in (
			self._check_the_seed_renders_only_annas_sent_and_paid_invoices,
			self._check_seed_runs_end_to_end_and_re_seeding_is_identical,
			self._check_the_flagship_has_a_representative_and_a_contact,
			self._check_the_access_personas_survive_a_reseed,
		):
			with self.subTest(check.__name__.removeprefix("_check_")):
				check()

	def _check_the_seed_renders_only_annas_sent_and_paid_invoices(self):
		annas = set(
			Invoice.objects.filter(
				zev__name=DEMO_ZEV_NAME,
				participant__user__email="anna@openzev.local",
				status__in=[InvoiceStatus.SENT, InvoiceStatus.PAID],
			).values_list("pk", flat=True)
		)
		self.assertTrue(annas)
		self.assertCountEqual(self.rendered, annas)

	def _check_seed_runs_end_to_end_and_re_seeding_is_identical(self):
		flagship = Zev.objects.get(name=DEMO_ZEV_NAME)
		self.assertEqual(Zev.objects.count(), 2)
		self.assertTrue(FeatureFlag.is_enabled(FeatureFlag.FEASIBILITY_CALCULATOR_ENABLED))
		# The settled previous year feeds the reports page, which defaults to
		# the prior calendar year and reads paid invoices only.
		self.assertTrue(
			Invoice.objects.filter(
				zev=flagship,
				status=InvoiceStatus.PAID,
				period_end__year=2025,
			).exists()
		)

		first, second = self.first, self.second
		dynamic_tariff = flagship.tariffs.get(name=DEMO_DYNAMIC_TARIFF_NAME)
		self.assertFalse(Invoice.objects.filter(zev=flagship, period_end__gte=dynamic_tariff.valid_from).exists())
		self.assertFalse(dynamic_tariff.dynamic_source.enabled)
		self.assertEqual(first["dynamic_sources"], 1)
		self.assertGreater(first["dynamic_points"], 0)
		self.assertEqual(first["zevs"], 2)
		self.assertGreater(first["readings"], 0)
		self.assertGreater(first["invoices"], 0)
		self.assertGreater(first["email_logs"], 0)
		self.assertEqual(first["import_logs"], 3)
		self.assertEqual(first["reading_impacts"], 6)
		impact = InvoiceReadingImpact.objects.get(invoice__participant__user__email="anna@openzev.local")
		self.assertIsNone(impact.resolved_at)
		self.assertEqual(impact.invoice.participant.user.email, "anna@openzev.local")
		self.assertEqual(impact.import_log.result_status, "accepted")
		self.assertEqual(impact.evidence["delivery_id"], impact.import_log.source_delivery["delivery_id"])
		for change in impact.import_log.reading_changes:
			reading = MeterReading.objects.get(metering_point_id=change["metering_point"], timestamp=change["timestamp"], direction=change["direction"])
			self.assertEqual(reading.energy_kwh, Decimal(change["new_energy"]))
			self.assertNotEqual(change["old_energy"], change["new_energy"])
		self.assertGreater(first["audit_events"], 0)
		self.assertEqual(first["contracts"], 0)  # PDF issuance is mocked

		# Every invoice status the UI renders badges for is present.
		have_statuses = set(Invoice.objects.values_list("status", flat=True))
		self.assertTrue({"draft", "approved", "sent", "paid", "cancelled"} <= have_statuses)

		self.assertEqual(second["readings"], first["readings"])
		self.assertEqual(second["invoices"], first["invoices"])
		self.assertEqual(second["invoice_numbers"], first["invoice_numbers"])
		self.assertEqual(second["invoice_totals"], first["invoice_totals"])
		self.assertEqual(second["dynamic_sources"], first["dynamic_sources"])
		self.assertEqual(second["dynamic_points"], first["dynamic_points"])
		self.assertEqual(second["email_logs"], first["email_logs"])
		self.assertEqual(second["import_logs"], first["import_logs"])
		self.assertEqual(second["reading_impacts"], first["reading_impacts"])
		self.assertEqual(second["audit_events"], first["audit_events"])
		self.assertEqual(second["contracts"], first["contracts"])
		self.assertEqual(second["zevs"], 2)

	def _check_the_flagship_has_a_representative_and_a_contact(self):
		"""The Verwaltung represents the flagship and manages it through that
		role, not a grant; the caretaker is a contact without a role (#761).
		A re-seed keeps one of each."""
		from zev import access
		from zev.models import Party, ZevPartyRole

		flagship = Zev.objects.get(name=DEMO_ZEV_NAME)
		representative = ZevPartyRole.objects.get(zev=flagship, role="representative")
		self.assertEqual(representative.party.organisation_name, "Verwaltung Muster AG")
		account = representative.party.user
		self.assertEqual(account.email, "manager@openzev.local")
		self.assertFalse(ZevAccessGrant.objects.filter(zev=flagship, user=account).exists())
		access.invalidate(account)
		self.assertTrue(access.can_manage(account, flagship))
		# The issuer manages both ZEVs through its role, without a grant on top.
		owner = flagship.participants.get(party__last_name="Producer").user
		for zev in Zev.objects.all():
			self.assertFalse(ZevAccessGrant.objects.filter(zev=zev, user=owner).exists(), zev.name)
			access.invalidate(owner)
			self.assertTrue(access.can_manage(owner, zev), zev.name)
		contact = Party.objects.get(zev=flagship, last_name="Hauswart")
		self.assertFalse(contact.roles.exists())
		self.assertFalse(contact.participations.exists())

	def _check_the_access_personas_survive_a_reseed(self):
		"""Re-seeding keeps the #761 personas as the Getting Started guide describes them."""
		from accounts.models import User
		from zev import access
		from zev.models import MeteringPointAssignment, Participant, PartyKind, ZevPartyRole
		from zev.services import is_pending_invitation

		flagship = Zev.objects.get(name=DEMO_ZEV_NAME)
		second_zev = Zev.objects.get(name=SECOND_DEMO_ZEV_NAME)
		year = self.LAST_YEAR

		with self.subTest("invoices name the issuer of their period end"):
			invoices = Invoice.objects.filter(zev=flagship, period_end__year=year)
			self.assertEqual(len({invoice.period_end for invoice in invoices}), 4)
			for invoice in invoices:
				expected = "Otto Vorbesitzer" if invoice.period_end < date(year, 7, 1) else "Paula Producer"
				self.assertIn(expected, invoice.issuer["name"], invoice.period_end)
			self.assertEqual(ZevPartyRole.objects.filter(zev=flagship, role="issuer").count(), 2)

		maria = User.objects.get(email="former@openzev.local")
		maria_participation = Participant.objects.get(user=maria)
		maria_invoice = Invoice.objects.get(participant=maria_participation)
		with self.subTest("flat 3 changes tenants on one meter"):
			robin = Participant.objects.get(user__email="household@openzev.local")
			self.assertEqual(maria_participation.valid_to, date(year, 3, 31))
			self.assertEqual(robin.valid_from, date(year, 4, 1))
			self.assertEqual(robin.name_addition, "und Dominique Muster-Keller")
			windows = list(
				MeteringPointAssignment.objects.filter(metering_point__meter_id="CH-DEMO-CONS-0004")
				.order_by("valid_from")
				.values_list("participant", "valid_to")
			)
			self.assertEqual(windows, [(maria_participation.pk, date(year, 3, 31)), (robin.pk, None)])

		with self.subTest("the workshop keeps 20 earlier rentals and Anna's current assignment"):
			workshop = MeteringPoint.objects.get(zev=flagship, meter_id="CH-DEMO-CONS-0006")
			rentals = list(workshop.assignments.order_by("valid_from").select_related("participant__user"))
			self.assertEqual(len(rentals), 21)
			self.assertEqual(rentals[-1].participant.user.email, "anna@openzev.local")
			self.assertEqual(rentals[-1].valid_from, self.END.replace(day=1))
			self.assertIsNone(rentals[-1].valid_to)
			for earlier, later in zip(rentals, rentals[1:]):
				self.assertGreaterEqual(earlier.valid_from, earlier.participant.valid_from)
				self.assertEqual(earlier.valid_to, later.valid_from - timedelta(days=1))
				self.assertNotEqual(earlier.participant, later.participant)

		with self.subTest("readings and assignments cover each other throughout the settled year"):
			for period in compute_readiness_many(flagship, [date(year, month, 1) for month in (1, 4, 7, 10)]):
				steps = {step["key"]: step for step in period["steps"]}
				self.assertEqual(steps["metering"]["status"], "ok", steps["metering"])
				self.assertEqual(steps["assignments"]["status"], "ok", steps["assignments"])

		with self.subTest("Maria reads her own invoice from the inbox and nothing else"):
			client = APIClient()
			client.force_authenticate(maria)
			listing = client.get("/api/v1/invoices/invoices/").json()
			self.assertEqual(listing["results"], [])
			self.assertEqual(client.get(f"/api/v1/invoices/invoices/{maria_invoice.pk}/").status_code, 404)
			# What she was sent is in her inbox and only hers (the PDFs are mocked in this class,
			# so which documents exist is tested in ``inbox``).
			inbox = client.get("/api/v1/inbox/documents/").json()["results"]
			self.assertTrue(all(row["participant"] == str(maria_participation.pk) for row in inbox))
			other = Invoice.objects.filter(zev=flagship).exclude(participant=maria_participation).first()
			self.assertEqual(client.get(f"/api/v1/invoices/invoices/{other.pk}/").status_code, 404)
			access.invalidate(maria)
			self.assertFalse(access.can_view(maria, flagship))

		with self.subTest("her invoice keeps the address it was issued to"):
			self.assertEqual(maria_invoice.recipient["address_line1"], "Aarestrasse 16")
			self.assertEqual(maria_invoice.recipient["city"], "Bern")
			self.assertEqual(maria_participation.address_line1, "Alte Sonnenbergstrasse 123, Haus C, Appartement 42")
			self.assertEqual(maria_participation.city, "Zürich")

		with self.subTest("Ben's flat and parking space share one party"):
			ben_rows = Participant.objects.filter(user__email="ben@openzev.local")
			self.assertEqual(ben_rows.count(), 2)
			self.assertEqual(len({row.party_id for row in ben_rows}), 1)
			self.assertTrue(all(row.last_name == "Consumer" for row in ben_rows))
			meters = set(
				MeteringPointAssignment.objects.filter(participant__in=ben_rows)
				.values_list("metering_point__meter_id", flat=True)
			)
			self.assertEqual(meters, {"CH-DEMO-CONS-0002", "CH-DEMO-EV-0001"})

		with self.subTest("the studio is billed to an organisation"):
			studio = Participant.objects.get(user__email="organisation@openzev.local")
			self.assertEqual(studio.kind, PartyKind.ORGANISATION)
			self.assertTrue(studio.organisation_name.startswith("Atelier"))
			self.assertEqual(studio.address_line2, "Atelier im Erdgeschoss")

		with self.subTest("Sam manages ZEV 1 by grant and participates in ZEV 2"):
			sam = User.objects.get(email="mixed@openzev.local")
			access.invalidate(sam)
			self.assertTrue(access.can_manage(sam, flagship))
			self.assertFalse(access.can_manage(sam, second_zev))
			self.assertTrue(Participant.objects.filter(user=sam, zev=second_zev).exists())

		with self.subTest("each house of ZEV 2 has its landowner"):
			pairs = set(
				ZevPartyRole.objects.filter(zev=second_zev, role="landowner")
				.values_list("party__last_name", "building__name")
			)
			self.assertEqual(pairs, {
				("Producer", "Solarweg 1"),
				("Müller", "Kirchenfeldstrasse 42"),
				("Schneider", "Monbijoustrasse 88"),
			})

		with self.subTest("dated grant, self-setup and pending invitation"):
			auditor_grant = ZevAccessGrant.objects.get(user__email="treuhand@openzev.local")
			self.assertEqual(auditor_grant.role, "viewer")
			# Grants follow the real date, not the pinned window.
			self.assertEqual(auditor_grant.valid_to, date(date.today().year + 1, 3, 31))
			newcomer = User.objects.get(email="newcomer@openzev.local")
			self.assertTrue(newcomer.may_create_zev)
			access.invalidate(newcomer)
			self.assertFalse(any(access.can_view(newcomer, zev) for zev in Zev.objects.all()))
			invitee = User.objects.get(email="invitee@openzev.local")
			self.assertTrue(is_pending_invitation(invitee))
			self.assertFalse(invitee.is_active)
			self.assertFalse(invitee.has_usable_password())
			self.assertEqual(invitee.email_verification_tokens.filter(consumed_at__isnull=True).count(), 1)
			self.assertEqual(self.mails_sent, 0)


@override_settings(DEBUG=True)
class SeedDemoEndToEndTests(SeedDemoWindow, TestCase):
	"""``seed_demo`` runs that cannot share a seeded database: real storage,
	a failure part-way, or a different window. Each seeds on its own."""

	def test_a_reseed_keeps_the_current_pdfs_and_removes_the_previous_ones(self):
		# Real storage, mocked rendering: only the file lifecycle is under test.
		with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media), mock.patch(
			"zev.management.commands.seed_demo.issue_contract_pdf",
			return_value=(None, False),
		), mock.patch("invoices.pdf.generate_pdf", return_value=b"%PDF-1.7 demo"):
			for _ in range(2):
				with self.captureOnCommitCallbacks(execute=True):
					call_command("seed_demo", *self.WINDOW, stdout=StringIO(), stderr=StringIO())
			stored = {path.relative_to(media).as_posix() for path in Path(media).rglob("*") if path.is_file()}
		referenced = set(Invoice.objects.exclude(pdf_file="").values_list("pdf_file", flat=True))
		annas = Invoice.objects.filter(
			zev__name=DEMO_ZEV_NAME,
			participant__user__email="anna@openzev.local",
			status__in=[InvoiceStatus.SENT, InvoiceStatus.PAID],
		)
		self.assertEqual(len(referenced), annas.count())
		# Invoice PDFs and the inbox's copies are separate files with their own lifecycle: a re-seed
		# keeps exactly the current ones of each and leaves no stale inbox copy behind.
		self.assertEqual({name for name in stored if not name.startswith("inbox/")}, referenced)
		inbox_referenced = set(DeliveredDocument.objects.exclude(file="").values_list("file", flat=True))
		self.assertTrue(inbox_referenced)
		self.assertEqual({name for name in stored if name.startswith("inbox/")}, inbox_referenced)

	def test_a_failed_reseed_preserves_invoice_rows_and_files(self):
		with tempfile.TemporaryDirectory() as media, override_settings(MEDIA_ROOT=media), mock.patch(
			"zev.management.commands.seed_demo.issue_contract_pdf",
			return_value=(None, False),
		), mock.patch("invoices.pdf.generate_pdf", return_value=b"%PDF-1.7 demo") as render:
			with self.captureOnCommitCallbacks(execute=True):
				call_command("seed_demo", *self.WINDOW, stdout=StringIO(), stderr=StringIO())
			original = set(Invoice.objects.values_list("pk", "pdf_file"))
			original_files = {
				path.relative_to(media).as_posix(): path.read_bytes()
				for path in Path(media).rglob("*") if path.is_file()
			}
			self.assertTrue(original_files)
			render.reset_mock()
			with mock.patch.object(SeedDemoCommand, "_reset_demo_audit_trail", side_effect=RuntimeError("late failure")):
				with self.captureOnCommitCallbacks(execute=True), self.assertRaisesRegex(RuntimeError, "late failure"):
					call_command("seed_demo", *self.WINDOW, stdout=StringIO(), stderr=StringIO())
			self.assertEqual(set(Invoice.objects.values_list("pk", "pdf_file")), original)
			self.assertEqual({
				path.relative_to(media).as_posix(): path.read_bytes()
				for path in Path(media).rglob("*") if path.is_file()
			}, original_files)
			render.assert_not_called()

	def test_pdf_cleanup_preserves_a_referenced_filename(self):
		from testing.factories import InvoiceFactory

		InvoiceFactory(pdf_file="invoices/pdf/a.pdf")
		with mock.patch.object(Invoice._meta.get_field("pdf_file").storage, "delete") as delete:
			SeedDemoCommand(stdout=StringIO())._delete_stale_pdfs({"invoices/pdf/a.pdf", "invoices/pdf/b.pdf"})
		delete.assert_called_once_with("invoices/pdf/b.pdf")

	def test_a_database_error_rendering_one_pdf_does_not_stop_the_others(self):
		from django.db import connection
		from testing.factories import InvoiceFactory

		invoices = InvoiceFactory.create_batch(2)
		command = SeedDemoCommand(stdout=StringIO())

		def render(invoice):
			if invoice.pk == invoices[0].pk:
				with connection.cursor() as cursor:
					cursor.execute("SELECT * FROM seed_demo_missing_table")
			else:
				Invoice.objects.filter(pk=invoice.pk).update(pdf_file="invoices/pdf/saved.pdf")

		with mock.patch("zev.management.commands.seed_demo.save_invoice_pdf", side_effect=render) as save:
			command._seed_invoice_pdfs([invoice.pk for invoice in invoices])
		self.assertCountEqual([call.args[0].pk for call in save.call_args_list], [invoice.pk for invoice in invoices])
		invoices[1].refresh_from_db()
		self.assertEqual(invoices[1].pdf_file.name, "invoices/pdf/saved.pdf")
		self.assertIn("Invoice PDFs: 1", command.stdout.getvalue())

	def test_an_unexpected_cleanup_error_does_not_stop_pdf_rendering(self):
		from testing.factories import InvoiceFactory

		old = InvoiceFactory(pdf_file="invoices/pdf/old.pdf")
		with mock.patch.object(SeedDemoCommand, "_delete_stale_pdfs", side_effect=RuntimeError("storage unavailable")), mock.patch(
			"zev.management.commands.seed_demo.issue_contract_pdf", return_value=(None, False),
		), mock.patch("zev.management.commands.seed_demo.save_invoice_pdf") as save:
			with self.assertLogs("django.test", level="ERROR"), self.captureOnCommitCallbacks(execute=True):
				SeedDemoCommand(stdout=StringIO())._delete_invoices(Invoice.objects.filter(pk=old.pk))
				call_command("seed_demo", *self.WINDOW, stdout=StringIO(), stderr=StringIO())
		self.assertCountEqual(
			[call.args[0].pk for call in save.call_args_list],
			Invoice.objects.filter(
				zev__name=DEMO_ZEV_NAME, participant__user__email="anna@openzev.local",
				status__in=[InvoiceStatus.SENT, InvoiceStatus.PAID],
			).values_list("pk", flat=True),
		)
		self.assertGreater(save.call_count, 0)

	def test_a_failed_pdf_cleanup_still_removes_the_others(self):
		command = SeedDemoCommand(stdout=StringIO())
		with mock.patch.object(
			Invoice._meta.get_field("pdf_file").storage, "delete", side_effect=[OSError("busy"), None],
		) as delete:
			command._delete_stale_pdfs({"invoices/pdf/a.pdf", "invoices/pdf/b.pdf"})
		self.assertEqual(delete.call_count, 2)
		self.assertIn("invoices/pdf/a.pdf not removed", command.stdout.getvalue())

	def test_a_next_quarter_re_seed_bills_none_of_the_dynamic_tariff(self):
		"""The dynamic tariff is replaced before invoices are rebuilt. Otherwise
		the previous run's tariff would still cover the new invoice quarter."""
		self._run()
		points = set(DynamicPricePoint.objects.values_list("pk", "price_chf_per_kwh"))
		self._run(["--start-date=2026-02-01", "--end-date=2026-04-15"])

		flagship = Zev.objects.get(name=DEMO_ZEV_NAME)
		dynamic_tariff = flagship.tariffs.get(name=DEMO_DYNAMIC_TARIFF_NAME)
		self.assertEqual((dynamic_tariff.valid_from, dynamic_tariff.valid_to), (date(2026, 4, 1), None))
		self.assertTrue(Invoice.objects.filter(zev=flagship, period_end=date(2026, 3, 31)).exists())
		self.assertFalse(Invoice.objects.filter(zev=flagship, period_end__gte=dynamic_tariff.valid_from).exists())
		self.assertFalse(Invoice.objects.filter(dynamic_evidence__isnull=False).exists())
		self.assertLessEqual(points, set(DynamicPricePoint.objects.values_list("pk", "price_chf_per_kwh")))
