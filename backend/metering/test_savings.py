"""Participant energy replay, tariff parity and scope."""

from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4

from django.utils import timezone

from accounts.models import VatRate
from allocation.validity import period_start_dt
from invoices.engine import generate_invoice
from invoices.test_dynamic_pricing import dynamic_tariff, make_source, store
from invoices.test_engine_pricing import _ht_nt_tariff
from metering.models import MeterReading, SupplementaryReading, SupplementarySource
from metering.supplementary.testing import SupplementaryApiTestCase, client_for, enable_feature
from testing import factories
from testing.helpers import clear_vat_rates
from zev.models import AllocationMode, MeteringPointType, Participant, VatMode, ZevAccessGrant, ZevAccessRole

URL = "/api/v1/metering/readings/savings/"
OPTIONS = "/api/v1/metering/readings/savings-options/"
MANAGED = "/api/v1/metering/readings/managed-savings/"
START = date(2026, 1, 1)
END = date(2026, 1, 31)
MIDNIGHT = period_start_dt(START)
QUARTER = timedelta(minutes=15)


class SavingsTests(SupplementaryApiTestCase):
    def setUp(self):
        super().setUp()
        self.params = {
            "zev_id": self.zev.pk, "participant_id": self.holder.pk,
            "date_from": START, "date_to": END, "grid_chf_per_kwh": "0.40",
        }
        self.client = client_for(self.holder_user)
        self.point.has_behind_meter_generation = False
        self.point.save()
        self.grid = factories.flat_tariff(self.zev, energy_type="grid", price="0.30")
        self.local = factories.flat_tariff(self.zev, energy_type="local", price="0.10")

    def get(self, **params):
        response = self.client.get(URL, {**self.params, **params})
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        return response.json()

    def draw(self, kwh, ts=MIDNIGHT, *, point=None, **kwargs):
        return MeterReading.objects.create(metering_point=point or self.point, timestamp=ts, energy_kwh=kwh, **kwargs)

    def test_only_the_current_link_in_the_selected_community(self):
        self.draw(12)
        self.assertEqual(client_for(None).get(URL, self.params).status_code, 401)
        for account in (self.manager, self.viewer, self.admin, self.other_user, self.stranger):
            self.assertEqual(client_for(account).get(URL, self.params).status_code, 404)
        for foreign in ({"participant_id": self.other.pk}, {"zev_id": uuid4()}):
            self.assertEqual(self.client.get(URL, {**self.params, **foreign}).status_code, 404)
        self.zev.disabled_at = timezone.now()
        self.zev.save()
        self.assertEqual(self.client.get(URL, self.params).status_code, 404)
        self.zev.disabled_at = None
        self.zev.save()
        self.holder.valid_to = timezone.localdate() - timedelta(days=1)
        self.holder.save()
        self.assertEqual(self.client.get(URL, self.params).status_code, 404)

    def test_management_grant_never_extends_personal_access(self):
        self.draw(12)
        ZevAccessGrant.objects.create(zev=self.zev, user=self.holder_user, role=ZevAccessRole.VIEWER)
        self.client = client_for(self.holder_user)  # The grant invalidates existing sessions.
        self.assertEqual(self.get()["totals"]["baseline"]["grid_kwh"], 12)
        peer = {**self.params, "participant_id": self.other.pk}
        self.assertEqual(self.client.get(URL, peer).status_code, 404)

    def test_rejects_invalid_assumptions_and_unbounded_periods(self):
        for invalid in (
            {"date_from": "0001-01-01", "date_to": "0001-01-01"},
            {"date_from": "9999-12-01", "date_to": "9999-12-31"},
            {"date_from": "2026-02-01"}, {"date_to": "2027-01-02"}, {"date_to": "bad"},
            {"extra_local_pct": -1}, {"extra_local_pct": 101}, {"extra_local_pct": "1.5"},
            {"grid_chf_per_kwh": ""}, {"grid_chf_per_kwh": "-1"}, {"grid_chf_per_kwh": "NaN"},
        ):
            self.assertEqual(self.client.get(URL, {**self.params, **invalid}).status_code, 400, invalid)

    def test_physical_pool_and_capped_extra_share(self):
        self.draw(10)
        self.draw(10, point=factories.assignment_for(self.other).metering_point)
        production = factories.MeteringPointFactory(zev=self.zev, meter_type=MeteringPointType.PRODUCTION)
        self.draw(8, point=production, direction="out")
        result = self.get()
        totals = result["totals"]
        self.assertEqual(totals["baseline"], {
            "total_chf": 2.2, "grid_kwh": 6, "local_kwh": 4, "delta_chf": 0, "delta_grid_kwh": 0,
        })
        self.assertEqual(totals["without_zev"]["total_chf"], 4)
        self.assertEqual(totals["without_zev"]["delta_chf"], 1.8)
        self.assertEqual(totals["more_local"]["delta_chf"], -0.4)
        self.assertEqual(totals["more_local"]["delta_grid_kwh"], -2)
        self.assertEqual(self.get(extra_local_pct=100)["totals"]["more_local"]["grid_kwh"], 0)
        self.assertEqual(self.get(extra_local_pct=0)["totals"]["more_local"], totals["baseline"])
        self.assertFalse(result["behind_meter"])
        self.assertIsNone(result["solar"])

    def test_personal_transfer_and_weighted_community_meter(self):
        self.assignment.valid_to = START
        self.assignment.save()
        factories.MeteringPointAssignmentFactory(
            metering_point=self.point, participant=self.other, valid_from=START + timedelta(days=1),
        )
        self.draw(1)
        self.draw(99, MIDNIGHT + timedelta(days=1))
        self.draw(2, point=factories.assignment_for(self.holder).metering_point)
        self.other.allocation_weight = Decimal("3")
        self.other.save()
        shared = factories.assignment_for(self.other)
        shared.allocation_mode = AllocationMode.COMMUNITY
        shared.save()
        self.draw(8, point=shared.metering_point)
        result = self.get()
        self.assertTrue(result["includes_shared"])
        self.assertEqual(result["totals"]["baseline"]["grid_kwh"], 5)
        self.assertEqual(result["totals"]["more_local"]["grid_kwh"], 4)
        self.assertEqual(result["totals"]["without_zev"]["total_chf"], 2)

    def test_swiss_months_tariff_versions_and_missing_month(self):
        self.grid.valid_to = END
        self.grid.save()
        factories.flat_tariff(self.zev, energy_type="grid", price="0.50", valid_from=date(2026, 2, 1))
        feb = period_start_dt(date(2026, 2, 1))
        self.draw(100, MIDNIGHT - QUARTER)
        self.draw(1, feb - QUARTER)
        self.draw(1, feb)
        result = self.get(date_to="2026-03-31")
        jan, february, march = result["months"]
        self.assertEqual(jan["scenarios"]["baseline"]["total_chf"], 0.3)
        self.assertEqual(february["scenarios"]["baseline"]["total_chf"], 0.5)
        self.assertIsNone(march["scenarios"])
        self.assertTrue(all(m["incomplete"] for m in result["months"]))
        self.assertEqual(result["totals"]["baseline"]["total_chf"], 0.8)

    def test_partial_month_counts_missing_meters_and_swiss_hours(self):
        for day, hours in ((date(2026, 3, 29), 23), (date(2026, 10, 25), 25)):
            for index in range(hours):
                self.draw(1, period_start_dt(day) + timedelta(hours=index), resolution="hourly")
            result = self.get(date_from=day, date_to=day)
            self.assertFalse(result["months"][0]["incomplete"])
        factories.assignment_for(self.holder)
        sparse = self.get(date_from=day, date_to=day)
        self.assertTrue(sparse["months"][0]["incomplete"])
        self.assertEqual(sparse["totals"]["without_zev"]["grid_kwh"], 25)

    def test_band_percentage_and_vat_match_invoice_preview(self):
        self.zev.vat_mode = VatMode.INCLUSIVE
        self.zev.save()
        self.grid.delete()
        self.local.delete()
        _ht_nt_tariff(self.zev)
        factories.percentage_tariff(self.zev, percentage="50")
        self.draw(2, MIDNIGHT + timedelta(hours=6))
        self.draw(2, MIDNIGHT + timedelta(hours=22))
        self.draw(1, MIDNIGHT + timedelta(hours=6), direction="out",
                  point=factories.MeteringPointFactory(zev=self.zev, meter_type=MeteringPointType.PRODUCTION))
        preview = generate_invoice(self.holder, START, END, preview=True)
        totals = self.get()["totals"]
        self.assertEqual(totals["baseline"]["total_chf"], float(preview.total_chf))
        self.assertEqual(totals["baseline"]["local_kwh"], 1)
        self.assertLess(totals["more_local"]["total_chf"], totals["baseline"]["total_chf"])

    def test_registered_vat_matches_monthly_invoices_across_a_rate_change(self):
        clear_vat_rates()
        VatRate.objects.create(valid_from=START, valid_to=END, rate="0.05")
        feb = date(2026, 2, 1)
        VatRate.objects.create(valid_from=feb, rate="0.10")
        self.zev.vat_mode = VatMode.REGISTERED
        self.zev.vat_number = "CHE-123.456.789 MWST"
        self.zev.save()
        self.draw(10)
        self.draw(10, period_start_dt(feb))
        result = self.get(date_to=feb)
        for month, first, last in zip(result["months"], [START, feb], [END, feb], strict=True):
            preview = generate_invoice(self.holder, first, last, preview=True)
            self.assertEqual(month["scenarios"]["baseline"]["total_chf"], float(preview.total_chf))
        self.assertEqual(result["totals"]["baseline"]["total_chf"], 6.45)
        self.assertEqual(generate_invoice(self.holder, START, feb, preview=True).total_chf, Decimal("6.60"))

    def test_dynamic_prices_and_missing_price(self):
        self.grid.delete()
        source = make_source()
        dynamic_tariff(self.zev, source)
        self.draw(1)
        self.draw(3, MIDNIGHT + QUARTER)
        store(source, MIDNIGHT, "0.30")
        self.assertEqual(self.get(), {"unavailable": "tariff", "missing_month": "2026-01-01"})
        store(source, MIDNIGHT + QUARTER, "0.50")
        self.assertEqual(self.get()["totals"]["baseline"]["total_chf"], 1.8)

    def test_repeated_swiss_hour_uses_both_dynamic_prices(self):
        self.grid.delete()
        source = make_source()
        dynamic_tariff(self.zev, source)
        day = date(2026, 10, 25)
        for offset, price in ((2, "0.20"), (3, "0.45")):
            instant = period_start_dt(day) + timedelta(hours=offset)
            self.draw(1, instant)
            store(source, instant, price)
        totals = self.get(date_from=day, date_to=day)["totals"]
        self.assertEqual(totals["baseline"]["total_chf"], 0.65)
        self.assertEqual(totals["without_zev"]["grid_kwh"], 2)

    def test_personal_history_does_not_follow_a_meter_to_a_new_holder(self):
        self.point.has_behind_meter_generation = True
        self.point.save()
        self.assignment.valid_to = START
        self.assignment.save()
        factories.MeteringPointAssignmentFactory(
            metering_point=self.point, participant=self.other, valid_from=START + timedelta(days=1),
        )
        source = SupplementarySource.objects.create(
            metering_point=self.point, participant=self.holder, provider="push",
            covers_from=MIDNIGHT, synced_through=MIDNIGHT + QUARTER,
        )
        SupplementaryReading.objects.create(
            source=source, metering_point=self.point, timestamp=MIDNIGHT,
            consumption_kwh=99, production_kwh=99, import_kwh=0, export_kwh=0,
        )
        self.draw(1, MIDNIGHT + timedelta(days=1))
        self.client = client_for(self.other_user)
        result = self.get(participant_id=self.other.pk)
        self.assertEqual(result["totals"]["baseline"]["grid_kwh"], 1)
        self.assertIsNone(result["solar"])
        self.assertEqual(result["months"][0]["solar"]["reason"], "no_data")

    def test_empty_mixed_and_unpriced_local_scenarios(self):
        self.assertEqual(self.get(), {"unavailable": "no_readings"})
        self.local.periods.all().delete()
        self.draw(1)
        self.assertIsNone(self.get()["totals"]["more_local"])
        self.local.delete()
        self.assertIsNone(self.get()["totals"]["more_local"])
        factories.percentage_tariff(self.zev, percentage="0")
        self.assertEqual(self.get(extra_local_pct=100)["totals"]["more_local"]["total_chf"], 0)
        self.draw(2, MIDNIGHT + timedelta(hours=1), resolution="hourly")
        self.assertEqual(self.get(), {"unavailable": "allocation"})

    def test_percentage_without_a_grid_base_is_unpriced(self):
        self.grid.delete()
        self.local.delete()
        factories.percentage_tariff(self.zev, percentage="50")
        self.draw(2)
        self.draw(2, direction="out", point=factories.MeteringPointFactory(
            zev=self.zev, meter_type=MeteringPointType.PRODUCTION,
        ))
        self.assertEqual(self.get()["unavailable"], "tariff")

    def test_disjoint_solar_and_purchase_windows_are_valued_separately(self):
        self.point.has_behind_meter_generation = True
        self.point.save()
        self.draw(4, MIDNIGHT + timedelta(days=2))
        source = SupplementarySource.objects.create(
            metering_point=self.point, participant=self.holder, provider="push",
            covers_from=MIDNIGHT, synced_through=MIDNIGHT + QUARTER,
        )
        SupplementaryReading.objects.create(
            source=source, metering_point=self.point, timestamp=MIDNIGHT,
            consumption_kwh=2, production_kwh=2, import_kwh=0, export_kwh=0,
        )
        result = self.get()
        self.assertEqual(result["solar"], {"self_kwh": 2, "value_chf": 0.8})
        self.assertEqual(result["months"][0]["solar"]["end"], "2026-01-01")
        self.assertEqual(result["totals"]["without_zev"]["grid_kwh"], 4)
        self.assertNotIn("without_pv", result["totals"])

    def test_solar_total_does_not_bridge_unassigned_months(self):
        self.point.has_behind_meter_generation = True
        self.point.save()
        self.assignment.valid_to = END
        self.assignment.save()
        march = date(2026, 3, 1)
        factories.MeteringPointAssignmentFactory(metering_point=self.point, participant=self.holder, valid_from=march)
        jan_slot = period_start_dt(END + timedelta(days=1)) - QUARTER
        mar_slot = period_start_dt(march)
        self.draw(3, jan_slot)
        source = SupplementarySource.objects.create(
            metering_point=self.point, participant=self.holder, provider="push",
            covers_from=jan_slot, synced_through=mar_slot + QUARTER,
        )
        for ts in (jan_slot, mar_slot):
            SupplementaryReading.objects.create(
                source=source, metering_point=self.point, timestamp=ts, consumption_kwh=1,
                production_kwh=1, import_kwh=0, export_kwh=0,
            )
        result = self.get(date_to=march)
        self.assertEqual(result["solar"], {"self_kwh": 2, "value_chf": 0.8})
        jan, feb, mar = result["months"]
        self.assertEqual(jan["solar"]["end"], "2026-01-31")
        self.assertIsNone(feb["solar"])
        self.assertEqual(mar["solar"]["start"], "2026-03-01")

    def test_only_own_personal_history_at_the_coverage_threshold(self):
        self.point.has_behind_meter_generation = True
        self.point.save()
        self.draw(5)
        self.assertEqual(self.get()["months"][0]["solar"]["reason"], "no_data")
        source = SupplementarySource.objects.create(
            metering_point=self.point, participant=self.holder, provider="push",
            covers_from=MIDNIGHT, synced_through=MIDNIGHT + QUARTER * 20,
        )
        for i in range(19):
            SupplementaryReading.objects.create(
                source=source, metering_point=self.point, timestamp=MIDNIGHT + i * QUARTER,
                consumption_kwh=1, production_kwh=2, import_kwh=0, export_kwh=0,
            )
        result = self.get()
        self.assertEqual(result["months"][0]["solar"]["coverage_pct"], 95)
        self.assertEqual(result["solar"]["self_kwh"], 19)
        self.assertEqual(result["solar"]["value_chf"], 7.6)
        self.assertEqual(result["totals"]["without_zev"]["total_chf"], 2)
        self.draw(2, period_start_dt(date(2026, 2, 1)))
        combined = self.get(date_to="2026-02-28")
        self.assertIsNone(combined["solar"])
        self.assertEqual(combined["totals"]["without_zev"]["grid_kwh"], 7)
        self.assertEqual(combined["months"][0]["solar"]["self_kwh"], 19)
        source.readings.first().delete()
        low = self.get()
        self.assertIsNone(low["solar"])
        self.assertEqual(low["months"][0]["solar"]["reason"], "low_coverage")
        self.assertIsNone(low["months"][0]["solar"]["self_kwh"])
        enable_feature(False)
        self.assertEqual(self.get()["months"][0]["solar"]["reason"], "no_data")

    def test_managed_comparison_never_consults_personal_history(self):
        self.point.has_behind_meter_generation = True
        self.point.save()
        self.draw(10)
        with patch("metering.savings.feature_enabled") as enabled, patch("metering.savings.gross_energy") as gross:
            for user in (self.manager, self.admin):
                client = client_for(user)
                options = client.get(OPTIONS, self.params)
                self.assertEqual(options["Cache-Control"], "private, no-store")
                self.assertEqual({p["id"] for p in options.json()["participants"]},
                                 {str(self.holder.pk), str(self.other.pk)})
                result = client.get(MANAGED, self.params).json()
                self.assertEqual(result["totals"]["baseline"]["grid_kwh"], 10)
                self.assertFalse(result["behind_meter"])
                self.assertIsNone(result["solar"])
                self.assertIsNone(result["months"][0]["solar"])
                self.assertEqual(client.get(URL, {**self.params, "managed": True}).status_code, 404)
            enabled.assert_not_called()
            gross.assert_not_called()

    def test_options_distinguish_own_units_with_matching_dates_and_exclude_other_meters(self):
        self.point.location_description = "Flat 2"
        self.point.save()
        parking = Participant.objects.create(
            zev=self.zev, party=self.holder.party, user=self.holder_user, valid_from=self.holder.valid_from,
            notes="Internal note",
        )
        charger = factories.assignment_for(parking).metering_point
        charger.location_description = "Parking 4"
        charger.save()
        factories.assignment_for(self.other)
        factories.assignment_for(parking, valid_from=END + timedelta(days=1))
        factories.assignment_for(parking, meter_type=MeteringPointType.PRODUCTION)
        shared = factories.assignment_for(parking)
        shared.allocation_mode = AllocationMode.COMMUNITY
        shared.save()
        response = self.client.get(OPTIONS, self.params)
        self.assertNotContains(response, "Internal note")
        own = {p["id"]: p["meters"] for p in response.json()["participants"]}
        self.assertEqual(own, {
            str(self.holder.pk): [{"meter_id": self.point.meter_id, "location": "Flat 2"}],
            str(parking.pk): [{"meter_id": charger.meter_id, "location": "Parking 4"}],
        })
        managed = client_for(self.manager).get(OPTIONS, self.params).json()["participants"]
        self.assertEqual({p["id"]: p["meters"] for p in managed if p["id"] in own}, own)

    def test_management_selection_requires_matching_enabled_community_and_live_participant(self):
        self.assertEqual([p["id"] for p in self.client.get(OPTIONS, self.params).json()["participants"]],
                         [str(self.holder.pk)])
        for user in (self.viewer, self.stranger):
            self.assertEqual(client_for(user).get(OPTIONS, self.params).status_code, 404)
        for user in (self.viewer, self.stranger, self.holder_user, self.other_user):
            self.assertEqual(client_for(user).get(MANAGED, self.params).status_code, 404)
        other_zev = factories.ZevFactory(owner=self.stranger)
        other = factories.ParticipantFactory(zev=other_zev)
        foreign = {**self.params, "participant_id": other.pk}
        for user in (self.manager, self.admin):
            self.assertEqual(client_for(user).get(MANAGED, foreign).status_code, 404)
        client = client_for(self.manager)
        self.assertEqual(client.get(MANAGED, {**foreign, "zev_id": other_zev.pk}).status_code, 404)
        self.holder.valid_to = timezone.localdate() - timedelta(days=1)
        self.holder.save()
        self.assertEqual(client.get(MANAGED, self.params).status_code, 404)
        self.assertEqual([p["id"] for p in client.get(OPTIONS, self.params).json()["participants"]], [str(self.other.pk)])
        self.zev.disabled_at = timezone.now()
        self.zev.save()
        for path in (OPTIONS, MANAGED):
            self.assertEqual(client_for(self.admin).get(path, {**self.params, "participant_id": self.other.pk}).status_code, 404)

    def set_site(self):
        self.zev.grid_operator_elcom_id = 625
        self.zev.postal_code = "3110"
        self.zev.save()
        clear_vat_rates()
        VatRate.objects.create(valid_from=START, rate=Decimal("0.081"))

    def test_profile_prices_by_year_and_manual_override(self):
        self.set_site()
        self.draw(10, period_start_dt(date(2026, 12, 31)))
        self.draw(10, period_start_dt(date(2027, 1, 1)))
        params = {**self.params, "date_from": "2026-12-01", "date_to": "2027-01-31"}
        del params["grid_chf_per_kwh"]
        references = self.client.get(OPTIONS, params).json()["references"]
        self.assertTrue({"H1", "H3", "H4", "H8", "C1"} <= {ref["source"] for ref in references})
        self.assertNotIn("operator", {ref["source"] for ref in references})
        ref = next(r for r in references if r["source"] == "H4")
        self.assertEqual({p["year"]: Decimal(p["chf_per_kwh"]) for p in ref["prices"]}, {
            2026: Decimal("0.30840209332973"), 2027: Decimal("0.28917110332973"),
        })
        result = self.client.get(URL, {**params, "reference": "H4"}).json()
        self.assertEqual(result["reference"], ref)
        self.assertEqual(result["totals"]["without_zev"]["total_chf"], 5.97)
        self.assertEqual(self.get(**params)["totals"]["without_zev"]["total_chf"], 8)
        self.assertEqual(self.client.get(URL, {**self.params, "reference": "H4"}).status_code, 400)
        for ref in ("operator", "C7", "bad"):
            self.assertEqual(self.client.get(URL, {**params, "reference": ref}).status_code, 400)
        self.assertEqual(self.client.get(OPTIONS, {**params, "date_from": "2025-12-01",
                                                  "date_to": "2026-01-31"}).json()["references"], [])
        clear_vat_rates()
        self.assertEqual(self.client.get(OPTIONS, params).json()["references"], [])

    def test_industrial_cost_uses_the_full_rate_before_rounding(self):
        self.set_site()
        self.zev.grid_operator_elcom_id = 511
        self.zev.postal_code = "3645"
        self.zev.save()
        day = date(2027, 1, 1)
        self.draw(7500000, period_start_dt(day))
        params = {**self.params, "date_from": day, "date_to": day, "reference": "C7"}
        del params["grid_chf_per_kwh"]
        result = self.client.get(URL, params).json()
        # (19.741 - 0.007) Rp × 7.5 million kWh, less CHF 86,064 capacity, plus VAT.
        self.assertEqual(result["totals"]["without_zev"]["total_chf"], 1506898.87)
