"""Invoice period overview readiness tests."""

from datetime import date, datetime, timezone
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from invoices.models import InvoiceStatus
from invoices.readiness import compute_readiness
from invoices.test_helpers import make_invoice, make_participant, make_user, make_zev
from metering.models import MeterReading, ReadingDirection, ReadingResolution
from testing.helpers import authenticate as auth
from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType, PartyKind


class InvoicePeriodOverviewTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("overview_owner", UserRole.USER)
        self.other_owner = make_user("overview_other_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Overview ZEV")

        self.p_with_data = make_participant(self.zev, first="With", last="Data")
        self.p_missing_data = make_participant(self.zev, first="Missing", last="Data")

        self.mp_with_data = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH-OVERVIEW-1",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        self.mp_missing_data = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH-OVERVIEW-2",
            meter_type=MeteringPointType.CONSUMPTION,
        )

        # Assignments define whose meter requires readings on which days.
        MeteringPointAssignment.objects.create(
            metering_point=self.mp_with_data,
            participant=self.p_with_data,
            valid_from=date(2026, 1, 1),
        )
        MeteringPointAssignment.objects.create(
            metering_point=self.mp_missing_data,
            participant=self.p_missing_data,
            valid_from=date(2026, 1, 1),
        )

        for day in range(1, 32):
            MeterReading.objects.create(
                metering_point=self.mp_with_data,
                timestamp=datetime(2026, 1, day, 0, 0, tzinfo=timezone.utc),
                energy_kwh=Decimal("3.0000"),
                direction=ReadingDirection.IN,
                resolution=ReadingResolution.FIFTEEN_MIN,
            )

        self.invoice = make_invoice(self.zev, self.p_with_data, InvoiceStatus.DRAFT)

    def test_required_zev_id_errors_and_date_precedence(self):
        auth(self.client, self.owner)
        period = {"period_start": "2026-01-01", "period_end": "2026-01-31"}
        required = {"error": "zev_id, period_start and period_end are required query parameters."}
        cases = (
            ({}, 400, required),
            ({"zev_id": ""}, 400, required),
            ({"zev_id": "abc"}, 400, {"zev_id": ["Must be a valid UUID."]}),
            ({"zev_id": "00000000-0000-0000-0000-000000000000"}, 404, {"error": "ZEV not found."}),
            ({"zev_id": "abc", "period_start": "bad"}, 400, {"error": "period_start/period_end must be YYYY-MM-DD."}),
        )
        for params, status, body in cases:
            with self.subTest(params=params):
                response = self.client.get("/api/v1/invoices/invoices/period-overview/", period | params)
                self.assertEqual(response.status_code, status, response.content)
                self.assertEqual(response.json(), body)

    def test_owner_gets_participant_rows_with_invoice_and_metering_readiness(self):
        auth(self.client, self.owner)

        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {
                "zev_id": str(self.zev.id),
                "period_start": "2026-01-01",
                "period_end": "2026-01-31",
            },
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["billing_interval"], self.zev.billing_interval)
        self.assertEqual(len(resp.data["rows"]), 2)

        rows_by_participant = {row["participant_name"]: row for row in resp.data["rows"]}

        with_data_row = rows_by_participant[self.p_with_data.full_name]
        self.assertTrue(with_data_row["metering_data_complete"])
        self.assertIsNotNone(with_data_row["invoice"])
        self.assertEqual(with_data_row["invoice"]["id"], str(self.invoice.id))

        missing_data_row = rows_by_participant[self.p_missing_data.full_name]
        self.assertFalse(missing_data_row["metering_data_complete"])
        self.assertEqual(missing_data_row["missing_meter_ids"], ["CH-OVERVIEW-2"])
        self.assertEqual(missing_data_row["missing_meter_details"], [{"meter_id": "CH-OVERVIEW-2", "missing_days": 31}])
        self.assertIsNone(missing_data_row["invoice"])

    def test_owner_cannot_view_other_owners_zev_overview(self):
        auth(self.client, self.other_owner)

        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {
                "zev_id": str(self.zev.id),
                "period_start": "2026-01-01",
                "period_end": "2026-01-31",
            },
        )

        self.assertEqual(resp.status_code, 403)

    def test_partial_daily_coverage_marks_metering_incomplete(self):
        MeterReading.objects.filter(
            metering_point=self.mp_with_data,
            timestamp__date=date(2026, 1, 31),
        ).delete()

        auth(self.client, self.owner)

        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {
                "zev_id": str(self.zev.id),
                "period_start": "2026-01-01",
                "period_end": "2026-01-31",
            },
        )

        self.assertEqual(resp.status_code, 200)
        rows_by_participant = {row["participant_name"]: row for row in resp.data["rows"]}

        with_data_row = rows_by_participant[self.p_with_data.full_name]
        self.assertFalse(with_data_row["metering_data_complete"])
        self.assertEqual(with_data_row["missing_meter_ids"], ["CH-OVERVIEW-1"])
        self.assertEqual(with_data_row["missing_meter_details"], [{"meter_id": "CH-OVERVIEW-1", "missing_days": 1}])

    def test_partial_period_assignment_only_requires_data_for_assigned_days(self):
        """If an assignment covers only part of the period, only those days require readings."""
        # Remove the full-period assignment for p_with_data and replace with a mid-month one.
        MeteringPointAssignment.objects.filter(metering_point=self.mp_with_data).delete()
        MeteringPointAssignment.objects.create(
            metering_point=self.mp_with_data,
            participant=self.p_with_data,
            valid_from=date(2026, 1, 11),
            valid_to=date(2026, 1, 20),
        )
        # Jan 1–31 readings exist; only Jan 11–20 (10 days) should be checked.
        # All 10 assigned days have readings → complete.
        auth(self.client, self.owner)
        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {"zev_id": str(self.zev.id), "period_start": "2026-01-01", "period_end": "2026-01-31"},
        )
        self.assertEqual(resp.status_code, 200)
        rows_by_participant = {row["participant_name"]: row for row in resp.data["rows"]}
        with_data_row = rows_by_participant[self.p_with_data.full_name]
        self.assertTrue(with_data_row["metering_data_complete"])

    def test_no_assignment_means_participant_excluded_from_overview(self):
        """A participant with no assignment in the period is excluded from the
        overview unless they hold an invoice for it — an invoice keeps its row
        so attention links (retry / mark paid) never land on an empty table."""
        # Remove the assignment for p_with_data so they have no assignment this period.
        MeteringPointAssignment.objects.filter(metering_point=self.mp_with_data).delete()

        auth(self.client, self.owner)
        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {"zev_id": str(self.zev.id), "period_start": "2026-01-01", "period_end": "2026-01-31"},
        )
        self.assertEqual(resp.status_code, 200)
        rows_by_participant = {row["participant_name"]: row for row in resp.data["rows"]}
        # p_with_data still holds an invoice for the period → the row stays,
        # but with no metering data behind it.
        row = rows_by_participant[self.p_with_data.full_name]
        self.assertIsNotNone(row["invoice"])
        self.assertFalse(row["metering_data_complete"])
        # p_missing_data still has an assignment → included
        self.assertIn(self.p_missing_data.full_name, rows_by_participant)
        # Drop the invoice too: with neither assignment nor invoice the
        # participant is excluded from the overview entirely.
        self.invoice.delete()
        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {"zev_id": str(self.zev.id), "period_start": "2026-01-01", "period_end": "2026-01-31"},
        )
        participant_names = [row["participant_name"] for row in resp.data["rows"]]
        self.assertNotIn(self.p_with_data.full_name, participant_names)

    def test_row_names_who_it_bills(self):
        """An organisation, a household's second name line and a move-out
        reach the row, so the billing table can say whom it bills (#761)."""
        self.p_missing_data.kind = PartyKind.ORGANISATION
        self.p_missing_data.organisation_name = "Missing Data AG"
        self.p_missing_data.name_addition = "c/o Buchhaltung"
        self.p_missing_data.valid_to = date(2026, 1, 20)
        self.p_missing_data.save()
        auth(self.client, self.owner)
        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {"zev_id": str(self.zev.id), "period_start": "2026-01-01", "period_end": "2026-01-31"},
        )
        rows = {row["participant_id"]: row for row in resp.data["rows"]}
        organisation = rows[str(self.p_missing_data.id)]
        self.assertEqual(organisation["participant_name"], "Missing Data AG")
        self.assertEqual(organisation["participant_kind"], "organisation")
        self.assertEqual(organisation["participant_name_addition"], "c/o Buchhaltung")
        self.assertEqual(organisation["participant_valid_from"], "2026-01-01")
        self.assertEqual(organisation["participant_valid_to"], "2026-01-20")
        person = rows[str(self.p_with_data.id)]
        self.assertEqual(person["participant_kind"], "person")
        self.assertEqual(person["participant_name_addition"], "")
        self.assertIsNone(person["participant_valid_to"])
        self.assertEqual(person["party_id"], str(self.p_with_data.party_id))

    def test_meter_labels_use_location_or_meter_id(self):
        auth(self.client, self.owner)
        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {"zev_id": str(self.zev.id), "period_start": "2026-01-01", "period_end": "2026-01-31"},
        )
        rows = {row["participant_id"]: row for row in resp.data["rows"]}
        person = rows[str(self.p_with_data.id)]
        # A meter's location names it; one without falls back to its ID.
        self.assertEqual(person["metering_point_labels"], ["CH-OVERVIEW-1"])
        self.mp_with_data.location_description = "Flat 2"
        self.mp_with_data.save()
        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {"zev_id": str(self.zev.id), "period_start": "2026-01-01", "period_end": "2026-01-31"},
        )
        rows = {row["participant_id"]: row for row in resp.data["rows"]}
        self.assertEqual(rows[str(self.p_with_data.id)]["metering_point_labels"], ["Flat 2"])


class GenerationEligibilityTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("eligibility_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Eligibility ZEV")
        self.zev.billing_interval = "quarterly"
        self.zev.save()
        self.participant = make_participant(self.zev, first="Eligible")
        self.mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH-ELIG", meter_type=MeteringPointType.CONSUMPTION
        )
        MeteringPointAssignment.objects.create(
            metering_point=self.mp, participant=self.participant,
            valid_from=date(2026, 1, 1),
        )

    def _rows(self, start="2026-01-01", end="2026-03-31"):
        auth(self.client, self.owner)
        resp = self.client.get(
            "/api/v1/invoices/invoices/period-overview/",
            {"zev_id": str(self.zev.id), "period_start": start, "period_end": end},
        )
        self.assertEqual(resp.status_code, 200)
        return {row["participant_name"]: row for row in resp.data["rows"]}

    def test_row_without_invoice_is_eligible(self):
        row = self._rows()[self.participant.full_name]
        self.assertIsNone(row["invoice"])
        self.assertEqual(
            row["generation_eligibility"],
            {"state": "eligible", "invoice_id": None, "invoice_number": None},
        )

    def test_draft_exact_row_is_eligible_for_regeneration(self):
        make_invoice(
            self.zev, self.participant, InvoiceStatus.DRAFT,
            period=(date(2026, 1, 1), date(2026, 3, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertIsNotNone(row["invoice"])
        self.assertEqual(
            row["generation_eligibility"],
            {"state": "eligible", "invoice_id": None, "invoice_number": None},
        )

    def test_draft_exact_row_is_blocked_by_overlapping_paid_invoice(self):
        make_invoice(
            self.zev, self.participant, InvoiceStatus.DRAFT,
            period=(date(2026, 1, 1), date(2026, 3, 31)),
        )
        paid = make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 1, 1), date(2026, 1, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertEqual(
            row["generation_eligibility"],
            {
                "state": "blocked",
                "invoice_id": str(paid.id),
                "invoice_number": paid.invoice_number,
            },
        )
        # Readiness asks whether an invoice exists, not whether it can be
        # regenerated: the draft counts as generated and is no conflict.
        steps = {
            step["key"]: step
            for step in compute_readiness(self.zev, date(2026, 1, 1), date(2026, 3, 31))["steps"]
        }
        self.assertEqual(steps["generated"]["status"], "done")
        self.assertEqual(steps["generation_conflicts"]["status"], "ok")

    def test_issued_exact_row_has_no_eligibility(self):
        make_invoice(
            self.zev, self.participant, InvoiceStatus.APPROVED,
            period=(date(2026, 1, 1), date(2026, 3, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertIsNone(row["generation_eligibility"])

    def test_partially_locked_row_is_blocked_with_destination(self):
        paid = make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 1, 1), date(2026, 1, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertEqual(
            row["generation_eligibility"],
            {
                "state": "blocked",
                "invoice_id": str(paid.id),
                "invoice_number": paid.invoice_number,
            },
        )

    def test_blocked_row_names_an_issued_blocker_before_a_partial_draft(self):
        make_invoice(
            self.zev, self.participant, InvoiceStatus.DRAFT,
            period=(date(2025, 12, 1), date(2026, 1, 31)),
        )
        paid = make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 2, 1), date(2026, 2, 28)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertIsNone(row["invoice"])
        self.assertEqual(
            row["generation_eligibility"],
            {
                "state": "blocked",
                "invoice_id": str(paid.id),
                "invoice_number": paid.invoice_number,
            },
        )

    def test_fully_settled_row_is_covered_with_first_covering_invoice(self):
        first = make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 1, 1), date(2026, 1, 31)),
        )
        make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 2, 1), date(2026, 2, 28)),
        )
        make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 3, 1), date(2026, 3, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertEqual(
            row["generation_eligibility"],
            {
                "state": "covered",
                "invoice_id": str(first.id),
                "invoice_number": first.invoice_number,
            },
        )

    def test_draft_exact_row_fully_settled_elsewhere_is_covered(self):
        make_invoice(
            self.zev, self.participant, InvoiceStatus.DRAFT,
            period=(date(2026, 1, 1), date(2026, 3, 31)),
        )
        first = make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 1, 1), date(2026, 2, 28)),
        )
        make_invoice(
            self.zev, self.participant, InvoiceStatus.SENT,
            period=(date(2026, 3, 1), date(2026, 3, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertEqual(row["invoice"]["status"], InvoiceStatus.DRAFT)
        self.assertEqual(
            row["generation_eligibility"],
            {
                "state": "covered",
                "invoice_id": str(first.id),
                "invoice_number": first.invoice_number,
            },
        )

    def test_draft_overlap_stays_eligible_and_cancelled_exact_is_blocked(self):
        make_invoice(
            self.zev, self.participant, InvoiceStatus.DRAFT,
            period=(date(2026, 1, 1), date(2026, 1, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertEqual(row["generation_eligibility"]["state"], "eligible")
        paid = make_invoice(
            self.zev, self.participant, InvoiceStatus.PAID,
            period=(date(2026, 2, 1), date(2026, 2, 28)),
        )
        cancelled = make_invoice(
            self.zev, self.participant, InvoiceStatus.CANCELLED,
            period=(date(2026, 1, 1), date(2026, 3, 31)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertIsNotNone(row["invoice"])
        self.assertEqual(row["invoice"]["id"], str(cancelled.id))
        self.assertEqual(row["generation_eligibility"]["state"], "blocked")
        self.assertEqual(
            row["generation_eligibility"]["invoice_id"], str(paid.id)
        )

    def test_draft_reaching_past_the_period_blocks_the_row(self):
        draft = make_invoice(
            self.zev, self.participant, InvoiceStatus.DRAFT,
            period=(date(2026, 3, 1), date(2026, 4, 30)),
        )
        row = self._rows()[self.participant.full_name]
        self.assertIsNone(row["invoice"])
        self.assertEqual(
            row["generation_eligibility"],
            {"state": "blocked", "invoice_id": str(draft.id), "invoice_number": draft.invoice_number},
        )

    def test_every_blocked_row_is_protected_past_the_cockpit_truncation(self):
        """Row eligibility is complete per row: with four locked participants
        every row is blocked with a destination, even though the cockpit's
        display summary carries only three."""
        from zev.models import Participant

        participants = [self.participant]
        for index in range(3):
            other = Participant.objects.create(
                zev=self.zev, first_name=f"Extra{index}", last_name="Blocked",
                email=f"extra{index}@example.com", valid_from=date(2026, 1, 1),
            )
            MeteringPoint.objects.create(
                zev=self.zev, meter_id=f"CH-ELIG-{index}",
                meter_type=MeteringPointType.CONSUMPTION,
            )
            MeteringPointAssignment.objects.create(
                metering_point=MeteringPoint.objects.get(
                    zev=self.zev, meter_id=f"CH-ELIG-{index}"
                ),
                participant=other, valid_from=date(2026, 1, 1),
            )
            participants.append(other)
        for participant in participants:
            make_invoice(
                self.zev, participant, InvoiceStatus.PAID,
                period=(date(2026, 1, 1), date(2026, 1, 31)),
            )
        rows = self._rows()
        self.assertEqual(len(rows), 4)
        for row in rows.values():
            self.assertEqual(row["generation_eligibility"]["state"], "blocked")
            self.assertIsNotNone(row["generation_eligibility"]["invoice_id"])
