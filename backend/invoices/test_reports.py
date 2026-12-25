"""Check access and parameter validation for statements and financial summaries.

ZEV and participant IDs must agree. Participants receive issued documents
through the inbox. Whole-ZEV ZIP exports are covered in ``exports/tests.py``.
"""

import uuid
from datetime import date, datetime
from datetime import timezone as dt_timezone
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from testing.helpers import authenticate as auth, make_user
from zev.models import Participant, PartyKind

from .test_helpers import make_participant, make_zev
from zev.parties import ensure_initial_roles

ANNUAL_STATEMENT = "/api/v1/invoices/invoices/annual-statement/"
FINANCIAL_SUMMARY = "/api/v1/invoices/invoices/financial-summary/"


class ReportTestCase(TestCase):
    """Two ZEVs under different owners, so cross-tenant reads are testable."""

    def setUp(self):
        self.client = APIClient()
        self.admin = make_user("rpt_admin", UserRole.ADMIN)

        self.owner = make_user("rpt_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Report ZEV")
        self.puser = make_user("rpt_participant", UserRole.USER)
        self.participant = make_participant(self.zev, user=self.puser, first="Pia", last="Muster")

        self.other_owner = make_user("rpt_other_owner", UserRole.USER)
        self.other_zev = make_zev(self.other_owner, "Other ZEV")
        self.other_participant = make_participant(self.other_zev, first="Otto", last="Fremd")

    def _get(self, url, user, **params):
        auth(self.client, user)
        return self.client.get(url, params)


class AnnualStatementTests(ReportTestCase):
    def test_admin_can_read_any_zev(self):
        resp = self._get(ANNUAL_STATEMENT, self.admin, year=2026, zev_id=str(self.zev.pk),
                         participant_id=str(self.participant.pk))

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertIn("annual-statement-2026-Muster.pdf", resp["Content-Disposition"])
        self.assertTrue(resp["Content-Disposition"].startswith("inline"))

    def test_reports_of_an_organisation_carry_its_name(self):
        company = Participant.objects.create(
            zev=self.zev, kind=PartyKind.ORGANISATION, organisation_name="Soleil SA", valid_from=date(2026, 1, 1),
        )
        for url, name in ((ANNUAL_STATEMENT, "annual-statement"), (FINANCIAL_SUMMARY, "financial-summary")):
            with self.subTest(name):
                resp = self._get(url, self.admin, year=2026, zev_id=str(self.zev.pk), participant_id=str(company.pk))

                self.assertIn(f"{name}-2026-Soleil SA.pdf", resp["Content-Disposition"])

    def test_owner_can_read_own_zev(self):
        resp = self._get(ANNUAL_STATEMENT, self.owner, year=2026, zev_id=str(self.zev.pk),
                         participant_id=str(self.participant.pk))

        self.assertEqual(resp.status_code, 200)

    def test_owner_cannot_read_another_owners_zev(self):
        resp = self._get(ANNUAL_STATEMENT, self.owner, year=2026, zev_id=str(self.other_zev.pk),
                         participant_id=str(self.other_participant.pk))

        self.assertEqual(resp.status_code, 403)

    def test_participant_gets_nothing_here_their_statement_is_in_the_inbox(self):
        resp = self._get(ANNUAL_STATEMENT, self.puser, year=2026)

        self.assertEqual(resp.status_code, 404)
        self.assertEqual(resp.data["error"], "Participant not found.")

    def test_account_that_never_took_part_is_served_as_a_manager(self):
        """Without any participant row there is nothing to self-serve, so the
        request needs the ids a manager names (#761; a former participant gets
        a 404 instead, see ``zev.test_access_scoping``)."""
        resp = self._get(ANNUAL_STATEMENT, make_user("rpt_orphan", UserRole.USER), year=2026)

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["error"], "participant_id and zev_id are required.")

    def test_year_is_required_and_must_be_numeric(self):
        missing = self._get(ANNUAL_STATEMENT, self.admin, zev_id=str(self.zev.pk), participant_id=str(self.participant.pk))
        self.assertEqual(missing.status_code, 400)
        self.assertEqual(missing.data["error"], "year is required.")

        bad = self._get(ANNUAL_STATEMENT, self.admin, year="not-a-year", zev_id=str(self.zev.pk),
                        participant_id=str(self.participant.pk))
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(bad.data["error"], "year must be a number.")

    def test_owner_must_name_both_ids(self):
        resp = self._get(ANNUAL_STATEMENT, self.owner, year=2026, zev_id=str(self.zev.pk))

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["error"], "participant_id and zev_id are required.")

    def test_unknown_zev_is_404(self):
        resp = self._get(ANNUAL_STATEMENT, self.admin, year=2026, zev_id="00000000-0000-0000-0000-000000000000",
                         participant_id=str(self.participant.pk))

        self.assertEqual(resp.status_code, 404)

    def test_participant_from_another_zev_is_404(self):
        """The participant lookup is scoped to the resolved ZEV, so naming a
        valid participant of a different ZEV must not leak their statement."""
        resp = self._get(ANNUAL_STATEMENT, self.admin, year=2026, zev_id=str(self.zev.pk),
                         participant_id=str(self.other_participant.pk))

        self.assertEqual(resp.status_code, 404)

    def test_anonymous_is_rejected(self):
        self.client.credentials()

        self.assertEqual(self.client.get(ANNUAL_STATEMENT, {"year": 2026}).status_code, 401)

    def test_a_participant_in_two_communities_gets_nothing_in_either(self):
        """The statements are issued to the inbox of each membership (#862)."""
        puser = make_user("rpt_multi", UserRole.USER)
        Participant.objects.create(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            zev=self.other_zev,
            user=puser,
            first_name="Zed",
            last_name="Zulu",
            email="zed@example.com",
            valid_from=date(2026, 1, 1),
        )
        Participant.objects.create(
            id=uuid.UUID("ffffffff-ffff-ffff-ffff-ffffffffffff"),
            zev=self.zev,
            user=puser,
            first_name="Anna",
            last_name="Aar",
            email="anna@example.com",
            valid_from=date(2026, 1, 1),
        )

        auth(self.client, puser)
        self.assertEqual(self.client.get(ANNUAL_STATEMENT, {"year": 2026}).status_code, 404)
        self.assertEqual(
            self.client.get(ANNUAL_STATEMENT, {"year": 2026, "zev_id": str(self.zev.pk)}).status_code, 404
        )


class FinancialSummaryTests(ReportTestCase):
    def test_owner_cannot_read_another_owners_zev(self):
        resp = self._get(FINANCIAL_SUMMARY, self.owner, year=2026, zev_id=str(self.other_zev.pk))

        self.assertEqual(resp.status_code, 403)

    def test_zev_id_is_required_for_an_owner(self):
        resp = self._get(FINANCIAL_SUMMARY, self.owner, year=2026)

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["error"], "zev_id is required.")

    def test_without_participant_id_it_falls_back_to_the_zev_owner(self):
        """An admin naming only the ZEV gets the owner's record, since the
        admin has none of their own in it."""
        owner_participant = make_participant(self.zev, user=self.owner, first="Olga", last="Wirt")
        ensure_initial_roles(owner_participant.zev, owner_participant.party, owner_participant.valid_from)

        resp = self._get(FINANCIAL_SUMMARY, self.admin, year=2026, zev_id=str(self.zev.pk))

        self.assertEqual(resp.status_code, 200)
        self.assertIn(f"financial-summary-2026-{owner_participant.last_name}.pdf",
                      resp["Content-Disposition"])

    def test_without_any_default_participant_it_is_400(self):
        resp = self._get(FINANCIAL_SUMMARY, self.admin, year=2026, zev_id=str(self.zev.pk))

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["error"], "participant_id is required (no default participant found).")

    def test_participant_from_another_zev_is_404(self):
        resp = self._get(FINANCIAL_SUMMARY, self.admin, year=2026, zev_id=str(self.zev.pk),
                         participant_id=str(self.other_participant.pk))

        self.assertEqual(resp.status_code, 404)

    def test_participant_cannot_select_another_zev(self):
        resp = self._get(FINANCIAL_SUMMARY, self.puser, year=2026, zev_id=str(self.other_zev.pk),
                         participant_id=str(self.other_participant.pk))

        self.assertEqual(resp.status_code, 404)


class MalformedInputTests(ReportTestCase):
    """Malformed ids and out-of-range years used to raise uncaught exceptions.

    All of these are reachable by any authenticated user through a query
    parameter, so they were crashes on untrusted input rather than exotic edge
    cases: a malformed UUID raised ValidationError past the DoesNotExist
    handler, and an out-of-range year raised ValueError from date(year, 1, 1)
    deep inside PDF generation.
    """

    def test_malformed_zev_id_is_404(self):
        for url in (ANNUAL_STATEMENT, FINANCIAL_SUMMARY):
            with self.subTest(url=url):
                resp = self._get(url, self.admin, year=2026, zev_id="not-a-uuid",
                                 participant_id=str(self.participant.pk))
                self.assertEqual(resp.status_code, 404)

    def test_malformed_participant_id_is_404(self):
        for url in (ANNUAL_STATEMENT, FINANCIAL_SUMMARY):
            with self.subTest(url=url):
                resp = self._get(url, self.admin, year=2026, zev_id=str(self.zev.pk),
                                 participant_id="not-a-uuid")
                self.assertEqual(resp.status_code, 404)

    def test_year_is_validated_before_the_zev_is_authorised(self):
        """Ordering change from the crash fix: the range check lives with the
        year parse, which runs before the ZEV is fetched. A caller who is not
        entitled to the ZEV *and* passes a bad year now gets 400 rather than
        403 — which also stops the response confirming the ZEV exists."""
        auth(self.client, self.other_owner)

        resp = self.client.get(ANNUAL_STATEMENT, {
            "year": "999999", "zev_id": str(self.zev.pk), "participant_id": str(self.participant.pk),
        })

        self.assertEqual(resp.status_code, 400)

    def test_a_valid_year_still_yields_403_for_an_unauthorised_zev(self):
        auth(self.client, self.other_owner)

        resp = self.client.get(ANNUAL_STATEMENT, {
            "year": "2026", "zev_id": str(self.zev.pk), "participant_id": str(self.participant.pk),
        })

        self.assertEqual(resp.status_code, 403)

    def test_out_of_range_year_is_400(self):
        for year in ("999999", "-5", "0"):
            with self.subTest(year=year):
                resp = self._get(ANNUAL_STATEMENT, self.admin, year=year,
                                 zev_id=str(self.zev.pk), participant_id=str(self.participant.pk))
                self.assertEqual(resp.status_code, 400)


class AnnualStatementMonthlyDataTests(TestCase):
    """``_compute_monthly_data`` attributes readings per timestamp (ADR 0013):
    a mid-year assignment transfer must not leak readings across holders."""

    def setUp(self):
        self.owner = make_user("as_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Annual ZEV")
        self.participant = make_participant(self.zev, first="Pia", last="Muster")
        from invoices.annual_statement import ANNUAL_TRANSLATIONS
        self.tr = ANNUAL_TRANSLATIONS["de"]

    def test_readings_before_the_assignment_start_are_excluded(self):
        from invoices.annual_statement import _compute_monthly_data
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType

        # Assignment only from Feb 1 — the January readings belong to nobody
        # for this participant.
        mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000REP01",
            meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=mp, participant=self.participant,
            valid_from=date(2026, 2, 1), valid_to=None)
        for day in (date(2026, 1, 15), date(2026, 2, 15)):
            MeterReading.objects.create(
                metering_point=mp,
                timestamp=datetime(day.year, day.month, day.day, 12, 0, tzinfo=dt_timezone.utc),
                energy_kwh=Decimal("4"), direction=ReadingDirection.IN,
                resolution=ReadingResolution.DAILY,
            )
        # Community production so January's excluded reading would be local if
        # it leaked through.
        prod_mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000REP02",
            meter_type=MeteringPointType.PRODUCTION)
        MeteringPointAssignment.objects.create(
            metering_point=prod_mp, participant=self.participant,
            valid_from=date(2026, 2, 1), valid_to=None)
        for day in (date(2026, 1, 15), date(2026, 2, 15)):
            MeterReading.objects.create(
                metering_point=prod_mp,
                timestamp=datetime(day.year, day.month, day.day, 12, 0, tzinfo=dt_timezone.utc),
                energy_kwh=Decimal("10"), direction=ReadingDirection.OUT,
                resolution=ReadingResolution.DAILY,
            )

        monthly, _totals = _compute_monthly_data(
            self.participant, self.zev, 2026, self.tr)

        jan = monthly[0]
        feb = monthly[1]
        # January must be empty for this participant despite the readings.
        self.assertEqual(jan["consumed_kwh"], "0.00")
        self.assertEqual(jan["from_zev_kwh"], "0.00")
        # February shows the post-assignment reading, fully local.
        self.assertEqual(feb["consumed_kwh"], "4.00")
        self.assertEqual(feb["from_zev_kwh"], "4.00")

    def test_months_are_swiss_civil_months_not_utc_months(self):
        from invoices.annual_statement import _compute_monthly_data
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType

        mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000REP03",
            meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=mp, participant=self.participant,
            valid_from=date(2026, 1, 1), valid_to=None)
        # 2026-07-01 00:00 Zurich (CEST) is 2026-06-30 22:00 UTC.
        MeterReading.objects.create(
            metering_point=mp,
            timestamp=datetime(2026, 6, 30, 22, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("3"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.FIFTEEN_MIN,
        )

        monthly, _totals = _compute_monthly_data(
            self.participant, self.zev, 2026, self.tr)

        self.assertEqual(monthly[5]["consumed_kwh"], "0.00")
        self.assertEqual(monthly[6]["consumed_kwh"], "3.00")

    def test_community_meter_contributes_only_the_participants_weighted_share(self):
        """A community meter this participant does not literally hold must
        still reach their statement, at their weighted share — not zero
        (they're not the holder) and not the full reading (they'd be
        double-counted against the holder's own share).

        Shared metering points, docs/specs/2026-08-shared-metering-points.md
        §7.7: broadens the fetch beyond this participant's own assignments,
        and replaces the literal is_held_by gate with a mode-aware one.
        """
        from invoices.annual_statement import _compute_monthly_data
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType

        holder = make_participant(self.zev, first="Hans", last="Halter")
        self.participant.allocation_weight = Decimal("1")
        self.participant.save(update_fields=["allocation_weight"])
        holder.allocation_weight = Decimal("3")
        holder.save(update_fields=["allocation_weight"])

        community_mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000REP03",
            meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=community_mp, participant=holder,
            valid_from=date(2026, 1, 1), allocation_mode=AllocationMode.COMMUNITY,
        )
        MeterReading.objects.create(
            metering_point=community_mp,
            timestamp=datetime(2026, 1, 15, 12, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("8"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.DAILY,
        )

        monthly, _totals = _compute_monthly_data(self.participant, self.zev, 2026, self.tr)

        # Weight 1 of 4 total (1 + 3): this participant's share is 8 * 1/4 = 2.
        self.assertEqual(monthly[0]["consumed_kwh"], "2.00")

    def test_community_holder_is_not_double_billed_alongside_their_share(self):
        """The literal holder of a community meter must be billed only their
        own weighted share, not the full reading on top of it — the
        double-counting bug the original spec draft had (§7.3's fix, applied
        here via the mode-aware gate)."""
        from invoices.annual_statement import _compute_monthly_data
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, MeteringPointType

        other = make_participant(self.zev, first="Otto", last="Other")
        self.participant.allocation_weight = Decimal("3")
        self.participant.save(update_fields=["allocation_weight"])
        other.allocation_weight = Decimal("1")
        other.save(update_fields=["allocation_weight"])

        community_mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000REP04",
            meter_type=MeteringPointType.CONSUMPTION)
        MeteringPointAssignment.objects.create(
            metering_point=community_mp, participant=self.participant,
            valid_from=date(2026, 1, 1), allocation_mode=AllocationMode.COMMUNITY,
        )
        MeterReading.objects.create(
            metering_point=community_mp,
            timestamp=datetime(2026, 1, 15, 12, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("8"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.DAILY,
        )

        monthly, _totals = _compute_monthly_data(self.participant, self.zev, 2026, self.tr)

        # Weight 3 of 4 total: the holder's own share is 8 * 3/4 = 6, not 8.
        self.assertEqual(monthly[0]["consumed_kwh"], "6.00")


class AnnualStatementBehindMeterGenerationTests(TestCase):
    """SPEC-2026-behind-the-meter-generation §5.5: a net-metered participant's
    self-sufficiency rate is suppressed in both the monthly data and the
    rendered PDF's context, and a non-flagged participant is unaffected."""

    def setUp(self):
        self.owner = make_user("asbm_owner", UserRole.USER)
        self.zev = make_zev(self.owner, "Behind Meter Statement ZEV")
        self.participant = make_participant(self.zev, first="Pia", last="Muster")
        from invoices.annual_statement import ANNUAL_TRANSLATIONS
        self.tr = ANNUAL_TRANSLATIONS["de"]

    def _flagged_meter(self, meter_type):
        from zev.models import MeteringPoint, MeteringPointAssignment

        mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000REPBM",
            meter_type=meter_type, has_behind_meter_generation=True,
        )
        MeteringPointAssignment.objects.create(
            metering_point=mp, participant=self.participant,
            valid_from=date(2026, 1, 1), valid_to=None,
        )
        return mp

    def test_net_metered_participant_has_null_rates_and_flag(self):
        from invoices.annual_statement import _compute_monthly_data, generate_annual_statement_pdf
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPointType

        mp = self._flagged_meter(MeteringPointType.BIDIRECTIONAL)
        MeterReading.objects.create(
            metering_point=mp,
            timestamp=datetime(2026, 1, 15, 12, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("4"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.DAILY,
        )

        monthly, totals = _compute_monthly_data(self.participant, self.zev, 2026, self.tr)

        self.assertTrue(totals["has_behind_meter_generation"])
        self.assertIsNone(totals["self_sufficiency_pct"])
        self.assertIsNone(monthly[0]["self_sufficiency_pct"])
        self.assertEqual(monthly[0]["consumed_kwh"], "4.00")

        # The PDF must still render for a net-metered participant.
        pdf_bytes = generate_annual_statement_pdf(self.participant, self.zev, 2026)
        self.assertTrue(pdf_bytes.startswith(b"%PDF"))

    def test_non_flagged_participant_is_unchanged(self):
        from invoices.annual_statement import _compute_monthly_data
        from metering.models import MeterReading, ReadingDirection, ReadingResolution
        from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType

        mp = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH00000000000000000000000000REPBM2",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=mp, participant=self.participant,
            valid_from=date(2026, 1, 1), valid_to=None,
        )
        MeterReading.objects.create(
            metering_point=mp,
            timestamp=datetime(2026, 1, 15, 12, 0, tzinfo=dt_timezone.utc),
            energy_kwh=Decimal("4"), direction=ReadingDirection.IN,
            resolution=ReadingResolution.DAILY,
        )

        monthly, totals = _compute_monthly_data(self.participant, self.zev, 2026, self.tr)

        self.assertFalse(totals["has_behind_meter_generation"])
        self.assertIsNotNone(totals["self_sufficiency_pct"])
        self.assertIsNotNone(monthly[0]["self_sufficiency_pct"])
