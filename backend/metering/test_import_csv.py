"""CSV/Excel metering import tests."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest import mock
from uuid import uuid4
from zoneinfo import ZoneInfo

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone as django_timezone
from rest_framework.test import APIClient

from accounts.models import UserRole
from audit.models import AuditEvent
from invoices.models import Invoice, InvoiceReadingImpact, InvoiceStatus
from metering.importers import csv_importer
from metering.importers.csv_importer import ImportFileError
from metering.models import ImportLog, MeterReading, ReadingDirection, ReadingResolution
from metering.testing import confirmed_import, preview_csv, upload_csv
from testing.helpers import authenticate as auth, make_user, create_managed_zev
from zev.models import MeteringPoint, MeteringPointAssignment, MeteringPointType, Participant

ZURICH = ZoneInfo("Europe/Zurich")


class CsvImportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("csv_import_owner", UserRole.USER)
        self.other_owner = make_user("csv_import_other_owner", UserRole.USER)

        self.zev = create_managed_zev(name="CSV Import ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="C")
        auth(self.client, self.owner)
        self.zev_id = str(self.zev.id)
        self.other_zev = create_managed_zev(name="Other CSV ZEV", owner=self.other_owner, zev_type="vzev", invoice_prefix="O")
        self.participant = Participant.objects.create(
            zev=self.zev,
            first_name="CSV",
            last_name="Participant",
            email="csv.participant@example.com",
            valid_from=date(2026, 1, 1),
        )
        self.metering_point = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH-IMPORT-1",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=self.metering_point,
            participant=self.participant,
            valid_from=date(2026, 1, 1),
        )
        self.other_metering_point = MeteringPoint.objects.create(
            zev=self.other_zev,
            meter_id="CH-IMPORT-OTHER",
            meter_type=MeteringPointType.CONSUMPTION,
        )

    def _use_bidirectional_meter(self):
        self.metering_point.meter_type = MeteringPointType.BIDIRECTIONAL
        self.metering_point.save(update_fields=["meter_type"])

    def _preview_and_upload_standard(self, rows, **fields):
        data = ("meter_id,timestamp,energy_kwh,direction\n" + "".join(
            f"{meter},{timestamp},1,{direction}\n" for meter, timestamp, direction in rows
        )).encode()
        preview = preview_csv(self.client, "standard.csv", data, zev_id=self.zev_id, **fields)
        upload = upload_csv(self.client, "standard.csv", data, zev_id=self.zev_id, **fields)
        self.assertEqual(preview.status_code, 200, preview.data)
        self.assertEqual(upload.status_code, 201, upload.data)
        self.assertEqual(preview.data["errors"], upload.data["errors"])
        return preview.data, upload.data

    def _interleaved_rows(self):
        MeteringPoint.objects.create(zev=self.zev, meter_id="M2", meter_type=MeteringPointType.BIDIRECTIONAL)
        return [
            (meter, f"2026-01-15 {hour:02}:{minute}", direction)
            for hour in reversed(range(24))
            for meter, minute, direction in (("CH-IMPORT-1", "00", "in"), ("M2", "15", "in"), ("M2", "30", "out"))
        ]

    def test_detect_checks_rows_beyond_preview(self):
        rows = self._interleaved_rows()
        preview, upload = self._preview_and_upload_standard(rows + [("M2", "2026-01-15 00:45", "out")])
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_mixed")
        self.assertEqual(upload["rows_skipped"], len(rows) + 1)
        self.assertFalse(MeterReading.objects.exists())

    def test_detect_groups_by_meter_and_direction(self):
        rows = self._interleaved_rows()
        # Legacy clients always sent the daily layout's default of 15.
        preview, upload = self._preview_and_upload_standard(rows, interval_minutes=15)
        self.assertEqual(preview["interval_minutes"], 60)
        self.assertEqual(upload["rows_imported"], len(rows))
        self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {"hourly"})

    def test_signed_series_uses_the_meter_interval_before_splitting_by_sign(self):
        self._use_bidirectional_meter()
        for day, step, negative in (
            (1, 15, {48, 50}), (2, 15, {48, 52}), (3, 15, {48, 56}),
            (4, 60, {10, 13}), (5, 15, set(range(40, 60))),
        ):
            with self.subTest(day=day):
                rows = [
                    f"CH-IMPORT-1,2026-01-{day:02} {i * step // 60:02}:{i * step % 60:02},{-1 if i in negative else 1}\n"
                    for i in range(1440 // step)
                ]
                data = ("meter_id,timestamp,energy_kwh\n" + "".join(rows)).encode()
                preview = preview_csv(self.client, "net.csv", data, zev_id=self.zev_id)
                self.assertEqual(preview.data["errors"], [])
                self.assertEqual(preview.data["interval_minutes"], step)
                upload = upload_csv(self.client, "net.csv", data, zev_id=self.zev_id)
                self.assertEqual(upload.data["rows_imported"], len(rows))
                readings = MeterReading.objects.filter(import_batch=upload.data["batch_id"])
                self.assertEqual(readings.filter(direction="out").count(), len(negative))
                self.assertEqual(set(readings.values_list("resolution", flat=True)), {"15min" if step == 15 else "hourly"})

    def test_alternating_signs_do_not_turn_half_hours_into_hours(self):
        self._use_bidirectional_meter()
        data = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-15 00:00,1,\nCH-IMPORT-1,2026-01-15 00:30,-1,\n"
            b"CH-IMPORT-1,2026-01-15 01:00,1,\nCH-IMPORT-1,2026-01-15 01:30,-1,\n"
        )
        for endpoint in (preview_csv, upload_csv):
            response = endpoint(self.client, "signed.csv", data, zev_id=self.zev_id)
            self.assertEqual(response.data["errors"], [])
        self.assertEqual(list(MeterReading.objects.values_list("resolution", flat=True)), ["30min"] * 4)

    def test_standard_ambiguous_and_unsupported_files_write_nothing(self):
        self._use_bidirectional_meter()
        meter = self.metering_point.meter_id
        first = (meter, "2026-01-15 00:00", "in")
        second = (meter, "2026-01-15 01:00", "in")
        singleton = (meter, "2026-01-15 00:15", "out")
        for rows, fields, reason in (
            ([first], {"interval_minutes": 15}, "required"),
            ([first, first], {}, "required"),
            ([first, singleton], {}, "required"),
            ([first, second, singleton], {}, "required"),
            ([first, (meter, "2026-01-15 00:20", "in"), second], {}, "unsupported"),
            ([first, (meter, "2026-01-15 00:05", "in")], {"standard_interval_minutes": 15}, "unsupported"),
            ([first, (meter, "2026-01-16 00:00", "in")], {}, "unsupported"),
        ):
            with self.subTest(rows=rows, fields=fields):
                preview, upload = self._preview_and_upload_standard(rows, **fields)
                error = preview["errors"][0]
                self.assertEqual(error["code"], f"standard_interval_{reason}")
                self.assertEqual(error["meter_id"], meter)
                self.assertEqual(upload["rows_skipped"], len(rows))
                self.assertFalse(MeterReading.objects.exists())

    def test_selecting_quarters_cannot_relabel_hourly_readings(self):
        rows = [("CH-IMPORT-1", f"2026-01-15 {hour:02}:00", "in") for hour in range(3)]
        preview, upload = self._preview_and_upload_standard(rows, standard_interval_minutes=15)
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_conflict")
        self.assertEqual(upload["rows_imported"], 0)
        self.assertFalse(MeterReading.objects.exists())

    def test_standard_interval_field_is_optional_and_validated(self):
        data = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-15 00:00,1\nCH-IMPORT-1,2026-01-15 01:00,1\n"
        for endpoint in (preview_csv, upload_csv):
            for invalid in ("20", "1440", "abc"):
                response = endpoint(self.client, "bad.csv", data, zev_id=self.zev_id, standard_interval_minutes=invalid)
                self.assertEqual(response.status_code, 400)
        self.assertFalse(ImportLog.objects.exists())
        for value in ("", "  ", " 60 "):
            response = preview_csv(self.client, "blank.csv", data, zev_id=self.zev_id, standard_interval_minutes=value)
            self.assertEqual(response.data["interval_minutes"], 60)
        daily = b"meter_id,date,00:00\nCH-IMPORT-1,2026-01-15,1\n"
        result = upload_csv(self.client, "daily.csv", daily, zev_id=self.zev_id, col_timestamp="date",
                            col_energy_start="00:00", format_profile="daily_15min", values_count=1,
                            standard_interval_minutes="bad")
        self.assertEqual(result.data["errors"], [])
        self.assertEqual(MeterReading.objects.get().resolution, "15min")

    def test_standard_gaps_require_confirmation_and_keep_missing_slots_empty(self):
        rows = [("CH-IMPORT-1", f"2026-01-15 {time}", "in") for time in ("01:15", "00:00", "00:15")]
        preview, upload = self._preview_and_upload_standard(rows)
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_required")
        self.assertEqual(upload["rows_imported"], 0)
        preview, upload = self._preview_and_upload_standard(rows, standard_interval_minutes=15)
        self.assertEqual(preview["interval_minutes"], 15)
        self.assertEqual(upload["rows_imported"], 3)
        self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {"15min"})

    def test_standard_hourly_swiss_clock_changes(self):
        for day, hours in (("03-29", [0, 1, 3, 4]), ("10-25", [0, 1, 2, 2, 3])):
            with self.subTest(day=day):
                rows = [("CH-IMPORT-1", f"2026-{day} {hour:02}:00", "in") for hour in hours]
                preview, upload = self._preview_and_upload_standard(rows)
                self.assertEqual(preview["interval_minutes"], 60)
                self.assertEqual(upload["rows_imported"], len(hours))
                self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {"hourly"})

    def test_standard_history_is_direction_specific_and_protects_unmatched_slots(self):
        self._use_bidirectional_meter()
        meter = self.metering_point.meter_id
        rows = [(meter, f"2026-01-15 {hour:02}:00", "in") for hour in range(2)]
        old = MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=datetime(2026, 1, 15, 0, 15, tzinfo=ZURICH),
            direction="in", energy_kwh=1,
        )
        later = [(meter, "2026-01-16 00:00", "in"), (meter, "2026-01-16 01:00", "in")]
        preview, upload = self._preview_and_upload_standard(later)
        self.assertEqual(preview["interval_warning"], {"meter_id": meter, "direction": "in"})
        self.assertEqual(upload["rows_imported"], 2)
        preview, upload = self._preview_and_upload_standard(rows, standard_interval_minutes=60, overwrite_existing=True)
        error = preview["errors"][0]
        self.assertEqual(error["code"], "standard_interval_unmatched")
        self.assertEqual((error["meter_id"], error["direction"], error["day"]), (meter, "in", "2026-01-15"))
        self.assertEqual(upload["rows_imported"], 0)
        old.refresh_from_db()
        self.assertEqual(old.resolution, "15min")
        preview, upload = self._preview_and_upload_standard([(meter, ts, "out") for _, ts, _ in rows])
        self.assertNotIn("interval_warning", preview)
        self.assertEqual(upload["rows_imported"], 2)

    def test_shifted_hourly_readings_cannot_increase_a_days_invoice(self):
        from invoices.engine import generate_invoice
        from tariffs.models import EnergyType
        from testing.factories import flat_tariff

        flat_tariff(self.zev, energy_type=EnergyType.GRID)
        flat_tariff(self.zev, energy_type=EnergyType.LOCAL)
        meter = self.metering_point.meter_id
        day = date(2026, 2, 1)
        original = [(meter, f"{day} {hour:02}:00", "in") for hour in range(24)]
        shifted = [(meter, f"{day} {hour}:30", "in") for hour in (10, 11)]
        _, uploaded = self._preview_and_upload_standard(original)
        self.assertEqual(uploaded["rows_imported"], 24)
        for options in ({}, {"overwrite_existing": True, "standard_interval_minutes": 60}):
            with self.subTest(options=options):
                preview, rejected = self._preview_and_upload_standard(shifted, **options)
                self.assertNotIn("confirmation", preview)
                self.assertEqual(preview["errors"][0]["code"], "standard_interval_collision")
                self.assertEqual(preview["errors"][0]["day"], str(day))
                self.assertEqual(rejected["rows_imported"], 0)
                self.assertEqual(rejected["reading_changes"], [])
        self.assertEqual(generate_invoice(self.participant, day, day, preview=True).total_grid_kwh, Decimal(24))

    def test_daily_profile_cannot_cover_a_shifted_standard_hour_even_after_confirmation(self):
        header = "meter_id,date," + ",".join(f"v{i}" for i in range(24))
        data = (header + "\nCH-IMPORT-1,2026-02-01" + ",1" * 24 + "\n").encode()
        options = dict(zev_id=self.zev_id, format_profile="daily_15min", col_timestamp="date",
                       col_energy_start="2", values_count="24", interval_minutes="60")
        preview = preview_csv(self.client, "daily.csv", data, **options)
        self._preview_and_upload_standard([("CH-IMPORT-1", "2026-02-01 10:30", "in")], standard_interval_minutes=60)
        stale = upload_csv(self.client, "daily.csv", data, confirmation=preview.data["confirmation"], **options)
        self.assertEqual(stale.status_code, 409)
        for overwrite in ("false", "true"):
            result = preview_csv(self.client, "daily.csv", data, overwrite_existing=overwrite, **options)
            self.assertNotIn("confirmation", result.data)
            self.assertEqual(result.data["errors"][0]["code"], "standard_interval_collision")
        self.assertEqual(MeterReading.objects.count(), 1)

    def test_daily_quarters_must_replace_an_hour_before_filling_its_next_slot(self):
        MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=datetime(2026, 2, 1, tzinfo=ZURICH),
            energy_kwh=2, resolution=ReadingResolution.HOURLY,
        )
        data = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-02-01,1,1\n"
        options = dict(zev_id=self.zev_id, format_profile="daily_15min", col_timestamp="date",
                       col_energy_start="2", values_count="2", interval_minutes="15")
        preview = preview_csv(self.client, "daily.csv", data, **options)
        self.assertEqual(preview.data["errors"][0]["code"], "standard_interval_collision")
        result = upload_csv(self.client, "daily.csv", data, overwrite_existing="true", **options)
        self.assertEqual(result.data["rows_overwritten"], 1)
        self.assertEqual(MeterReading.objects.filter(resolution=ReadingResolution.FIFTEEN_MIN).count(), 2)

    def test_daily_slots_respect_midnight_and_the_end_of_a_short_swiss_day(self):
        data = b"meter_id,date,v1\nCH-IMPORT-1,2026-03-30,1\n"
        options = dict(zev_id=self.zev_id, format_profile="daily_15min", col_timestamp="date",
                       col_energy_start="2", values_count="1", interval_minutes="60")
        reading = MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=datetime(2026, 3, 29, 23, 30, tzinfo=ZURICH),
            energy_kwh=2, resolution=ReadingResolution.HOURLY,
        )
        result = preview_csv(self.client, "daily.csv", data, **options)
        self.assertEqual(result.data["errors"][0]["code"], "standard_interval_collision")
        reading.timestamp = datetime(2026, 3, 29, tzinfo=ZURICH)
        reading.resolution = ReadingResolution.DAILY
        reading.save()
        self.assertEqual(upload_csv(self.client, "daily.csv", data, **options).data["rows_imported"], 1)

    def test_standard_rechecks_shifted_neighbour_after_confirmation(self):
        data = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-02-01 10:30,1\n"
        options = dict(zev_id=self.zev_id, standard_interval_minutes=60)
        preview = preview_csv(self.client, "shift.csv", data, **options)
        MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=datetime(2026, 2, 1, 11, tzinfo=ZURICH),
            energy_kwh=2, resolution=ReadingResolution.HOURLY,
        )
        response = upload_csv(self.client, "shift.csv", data, confirmation=preview.data["confirmation"], **options)
        self.assertEqual(response.status_code, 409)
        self.assertEqual(MeterReading.objects.get().energy_kwh, Decimal(2))
        self.assertFalse(ImportLog.objects.exists())

    def test_standard_overlap_across_swiss_midnight_in_either_order(self):
        meter = self.metering_point.meter_id
        before = (meter, "2026-03-29 23:30", "in")
        after = (meter, "2026-03-30 00:00", "in")
        for first, second in ((before, after), (after, before)):
            MeterReading.objects.all().delete()
            self._preview_and_upload_standard([first], standard_interval_minutes=60)
            preview, _ = self._preview_and_upload_standard([second], standard_interval_minutes=60)
            self.assertEqual(preview["errors"][0]["code"], "standard_interval_collision")
            self.assertEqual(MeterReading.objects.count(), 1)

    def test_standard_handles_adjacent_autumn_folds_and_opposite_directions(self):
        self._use_bidirectional_meter()
        meter = self.metering_point.meter_id
        for ts, direction in (("02:00+02:00", "in"), ("02:00+01:00", "in"), ("02:30+02:00", "out")):
            _, uploaded = self._preview_and_upload_standard(
                [(meter, f"2026-10-25T{ts}", direction)], standard_interval_minutes=60,
            )
            self.assertEqual(uploaded["rows_imported"], 1)
        preview, _ = self._preview_and_upload_standard(
            [(meter, "2026-10-25T02:30+02:00", "in")], standard_interval_minutes=60,
        )
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_collision")

    def test_utc_daily_total_overlaps_only_the_start_of_the_next_swiss_day(self):
        MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=datetime(2026, 3, 29, tzinfo=timezone.utc),
            energy_kwh=24, resolution=ReadingResolution.DAILY,
        )
        for hour, expected in ((1, 0), (2, 1)):
            _, result = self._preview_and_upload_standard(
                [("CH-IMPORT-1", f"2026-03-30 0{hour}:00", "in")], standard_interval_minutes=60,
            )
            self.assertEqual(result["rows_imported"], expected)

    def test_standard_overlap_batches_sparse_days(self):
        start = datetime(2026, 1, 1, 12, tzinfo=timezone.utc)
        days = {start + timedelta(days=2 * i) for i in range(205)}
        slots = {(self.metering_point, ReadingDirection.IN): days}
        with CaptureQueriesContext(connection) as queries:
            self.assertIsNone(csv_importer._standard_overlap(slots, ReadingResolution.HOURLY, allow_repair=False, existing={}))
        scans = [query for query in queries if "metering_meterreading" in query["sql"].lower()]
        self.assertEqual(len(scans), 3)

    def test_signed_and_explicit_series_cannot_overlap_the_same_destination(self):
        self._use_bidirectional_meter()
        rows = [("CH-IMPORT-1", f"2026-01-15 {hour}:{minute}", direction)
                for hour in (10, 11) for minute, direction in (("00", ""), ("30", "in"))]
        preview, uploaded = self._preview_and_upload_standard(rows)
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_collision")
        self.assertEqual(uploaded["rows_imported"], 0)

    def test_standard_rejects_an_unrepresentable_swiss_day(self):
        rows = [("CH-IMPORT-1", f"9999-12-31 {hour:02}:00", "in") for hour in (8, 9)]
        preview, upload = self._preview_and_upload_standard(rows, standard_interval_minutes=60)
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_date")
        self.assertEqual(upload["rows_imported"], 0)

    def test_malformed_csv_payload_is_reported_without_crash(self):
        resp = upload_csv(self.client, "bad.csv", b"wrong_col1,wrong_col2\nfoo,bar\n", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertGreaterEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(resp.data["errors"])
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_csv_timezone_offset_is_normalized_to_utc(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-01T02:00:00+02:00,1.5000,in\n"
        )

        resp = upload_csv(self.client, "tz.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        reading = MeterReading.objects.get(metering_point=self.metering_point)
        self.assertEqual(reading.timestamp, datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc))

    def test_offset_timestamp_format_is_converted_to_utc(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-01T02:00:00+0200,1.5000,in\n"
        )

        resp = upload_csv(
            self.client,
            "tz-format.csv",
            csv_bytes,
            timestamp_format="%Y-%m-%dT%H:%M:%S%z",
            standard_interval_minutes=15, zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        reading = MeterReading.objects.get(metering_point=self.metering_point)
        self.assertEqual(reading.timestamp, datetime(2026, 1, 1, 0, 0, tzinfo=timezone.utc))

    def test_direct_upload_without_preview_is_rejected(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-05T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "direct.csv", csv_bytes, confirmation="", standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["code"], "unit_confirmation")
        self.assertFalse(ImportLog.objects.exists())
        self.assertFalse(MeterReading.objects.exists())

    def test_daily_late_collision_rolls_back_every_slot(self):
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-01-20,1.0000,2.0000\n"
        MeterReading.objects.create(
            metering_point=self.metering_point, energy_kwh=Decimal("9"),
            timestamp=datetime(2026, 1, 20, tzinfo=ZURICH) + timedelta(minutes=15),
        )

        with mock.patch.object(csv_importer, "_prefetch_daily_existing", side_effect=lambda *args: {}):
            resp = upload_csv(
                self.client,
                "race.csv",
                csv_bytes,
                format_profile="daily_15min",
                col_timestamp="date",
                col_energy_start="2",
                values_count="2",
                interval_minutes="15",
                zev_id=self.zev_id,
            )

        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["code"], "unit_confirmation")
        self.assertFalse(ImportLog.objects.exists())
        self.assertEqual(MeterReading.objects.get().energy_kwh, Decimal("9"))

    def test_standard_late_collision_rolls_back_earlier_batches(self):
        MeterReading.objects.create(
            metering_point=self.metering_point, energy_kwh=Decimal("9"),
            timestamp=datetime(2026, 1, 20, 0, 15, tzinfo=timezone.utc),
        )
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-20T00:00:00Z,1.0000,in\n"
            b"CH-IMPORT-1,2026-01-20T00:15:00Z,2.0000,in\n"
            b"CH-IMPORT-1,2026-01-20T00:30:00Z,3.0000,in\n"
        )

        with (
            mock.patch.object(csv_importer, "_CREATE_BATCH", 1),
            mock.patch.object(csv_importer, "_standard_overlap", return_value=None),
        ):
            resp = upload_csv(self.client, "race.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["code"], "unit_confirmation")
        self.assertFalse(ImportLog.objects.exists())
        self.assertEqual(MeterReading.objects.get().energy_kwh, Decimal("9"))

    def test_preview_standard_existing_data_flags_overwrites(self):
        MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 20, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("1.0000"),
            direction="in",
        )
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-01-20T00:00:00Z,2.0000\n"
            b"CH-IMPORT-1,2026-01-20T00:15:00Z,3.0000\n"
        )

        resp = preview_csv(self.client, "std-preview.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        rows = resp.data["preview_rows"]
        self.assertTrue(rows[0]["existing_data"])
        self.assertFalse(rows[1]["existing_data"])
        self.assertEqual(resp.data["summary"]["readings_existing"], 1)
        self.assertEqual(resp.data["summary"]["rows_skipped_existing"], 1)

    def test_preview_standard_intra_file_duplicate_flags_existing(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-01-20T00:00:00Z,2.0000\n"
            b"CH-IMPORT-1,2026-01-20T00:00:00Z,2.0000\n"
        )

        resp = preview_csv(self.client, "std-dupe.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        rows = resp.data["preview_rows"]
        self.assertFalse(rows[0]["existing_data"])
        self.assertTrue(rows[1]["existing_data"])
        self.assertEqual(resp.data["summary"]["rows_skipped_existing"], 1)

    def test_preview_daily_existing_counts_readings_not_rows(self):
        # One daily row of 96 existing slots reports 96 existing readings
        # (not 1 row), matching the rows_overwritten an overwrite import
        # reports for the same file.
        day_start = datetime(2026, 1, 20, 0, 0, tzinfo=ZURICH)
        for slot in range(96):
            MeterReading.objects.create(
                metering_point=self.metering_point,
                timestamp=day_start + timedelta(minutes=15 * slot),
                energy_kwh=Decimal("1.0000"),
                direction="in",
            )
        values = ",".join(["2.0000"] * 96)
        csv_bytes = f"meter_id,date,{','.join(f'v{i}' for i in range(1, 97))}\nCH-IMPORT-1,2026-01-20,{values}\n".encode()

        resp = preview_csv(
            self.client,
            "daily-preview.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="96",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["preview_rows"][0]["existing_data"])
        self.assertEqual(resp.data["summary"]["readings_existing"], 96)

        uploaded = upload_csv(
            self.client,
            "daily-overwrite.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="96",
            overwrite_existing="true",
            zev_id=self.zev_id,
        )
        self.assertEqual(uploaded.status_code, 201)
        self.assertEqual(uploaded.data["rows_overwritten"], 96)

    def test_preview_and_upload_reject_energy_overflow(self):
        # 123456789012.3456 parses as a Decimal but exceeds
        # DecimalField(max_digits=12, decimal_places=4): both paths must
        # report an actionable error instead of a database DataError.
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-24T00:00:00Z,123456789012.3456\n"

        preview = preview_csv(self.client, "overflow.csv", csv_bytes, zev_id=self.zev_id)
        self.assertEqual(preview.status_code, 200)
        self.assertTrue(any("exceeds the maximum" in err["error"] for err in preview.data["errors"]))

        resp = upload_csv(self.client, "overflow.csv", csv_bytes, zev_id=self.zev_id)
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("exceeds the maximum" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_daily_row_without_values_is_skipped_with_error(self):
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-21,\n"

        resp = upload_csv(
            self.client,
            "empty-row.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("no interval values" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 0)

    def test_daily_import_batches_existence_checks(self):
        rows = b"".join(f"CH-IMPORT-1,2026-02-{day:02d},1.0000\n".encode() for day in range(1, 11))
        csv_bytes = b"meter_id,date,v1\n" + rows

        with CaptureQueriesContext(connection) as ctx:
            resp = upload_csv(
                self.client,
                "batched.csv",
                csv_bytes,
                format_profile="daily_15min",
                col_timestamp="date",
                col_energy_start="2",
                values_count="1",
                zev_id=self.zev_id,
            )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 10)
        selects = [
            q
            for q in ctx.captured_queries
            if "meterreading" in q["sql"].lower() and q["sql"].lstrip().lower().startswith("select")
        ]
        # One prefetch per request (preview and commit), plus the notification lookup.
        self.assertLessEqual(len(selects), 3)

    def test_the_existence_check_reads_only_the_keys_of_the_file(self):
        """Not what another meter of the file has at the same time."""
        other = MeteringPoint.objects.create(zev=self.metering_point.zev, meter_id="CH-IMPORT-SPARSE")
        start = datetime(2026, 3, 2, tzinfo=timezone.utc)
        timestamps = [start + timedelta(minutes=15 * slot) for slot in range(4)]
        for mp in (self.metering_point, other):
            for ts in timestamps:
                MeterReading.objects.create(metering_point=mp, timestamp=ts, energy_kwh=Decimal("1"))
        series = {(self.metering_point, "in"): timestamps[:2], (other, "in"): timestamps[2:]}

        existing = {}
        with CaptureQueriesContext(connection) as queries:
            error = csv_importer._standard_overlap(series, ReadingResolution.FIFTEEN_MIN, False, existing)
        self.assertIsNone(error)
        self.assertEqual(len(queries), 1)
        self.assertEqual(set(existing), {(mp.id, ts, direction) for (mp, direction), own in series.items() for ts in own})
        self.assertEqual(existing[self.metering_point.pk, start, "in"], (Decimal(1), ReadingResolution.FIFTEEN_MIN, None, False))

    def _reading_inserts(self, *args, **fields):
        with CaptureQueriesContext(connection) as ctx:
            resp = upload_csv(self.client, *args, zev_id=self.zev_id, **fields)
        self.assertEqual(resp.status_code, 201)
        inserts = [q for q in ctx.captured_queries if q["sql"].startswith('INSERT INTO "metering_meterreading"')]
        return resp, len(inserts)

    def test_new_readings_are_inserted_in_batches(self):
        start = datetime(2026, 3, 2, tzinfo=timezone.utc)
        rows = [f"CH-IMPORT-1,{(start + timedelta(minutes=15 * slot)).isoformat()},1.0" for slot in range(200)]
        # A repeated key and one already stored are reported on their own row.
        rows.insert(5, f"CH-IMPORT-1,{start.isoformat()},7.0")
        MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=start + timedelta(minutes=15 * 199), energy_kwh=Decimal("9"),
        )
        payload = ("meter_id,timestamp,energy_kwh\n" + "\n".join(rows)).encode()

        resp, inserts = self._reading_inserts("standard.csv", payload)

        self.assertEqual(inserts, 1)
        self.assertEqual((resp.data["rows_imported"], resp.data["rows_skipped"]), (199, 2))
        self.assertEqual([err["row"] for err in resp.data["errors"]], [7, 202])
        self.assertEqual(MeterReading.objects.get(timestamp=start).energy_kwh, Decimal("1"))

        header = ",".join(["meter_id", "date", *(f"v{slot}" for slot in range(96))])
        payload = f"{header}\nCH-IMPORT-1,2026-04-01{',1.0' * 96}\n".encode()
        resp, inserts = self._reading_inserts(
            "daily.csv", payload, format_profile="daily_15min", col_timestamp="date", col_energy_start="2",
        )
        self.assertEqual((inserts, resp.data["rows_imported"]), (1, 96))

    def test_duplicate_rows_are_skipped_and_reported(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-02T00:00:00Z,2.0000,in\n"
            b"CH-IMPORT-1,2026-01-02T00:00:00Z,2.0000,in\n"
        )

        resp = upload_csv(self.client, "dupe.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Duplicate reading" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 1)

    def test_csv_import_is_idempotent_for_repeated_payload(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-03T00:00:00Z,3.0000,in\n"
        )

        first_resp = upload_csv(self.client, "idempotent-first.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)
        self.assertEqual(first_resp.status_code, 201)
        self.assertEqual(first_resp.data["rows_imported"], 1)

        second_resp = upload_csv(self.client, "idempotent-second.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(second_resp.status_code, 201)
        self.assertEqual(second_resp.data["rows_imported"], 0)
        self.assertGreaterEqual(second_resp.data["rows_skipped"], 1)
        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 1)

    def test_csv_import_with_overwrite_existing_updates_value_without_new_row(self):
        initial_csv = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-04T00:00:00Z,1.0000,in\n"
        )
        updated_csv = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-04T00:00:00Z,4.5000,in\n"
        )

        first_resp = upload_csv(self.client, "overwrite-first.csv", initial_csv, standard_interval_minutes=15, zev_id=self.zev_id)
        self.assertEqual(first_resp.status_code, 201)
        self.assertEqual(first_resp.data["rows_imported"], 1)

        overwrite_resp = upload_csv(self.client, "overwrite-second.csv", updated_csv, overwrite_existing="true", standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(overwrite_resp.status_code, 201)
        self.assertEqual(overwrite_resp.data["rows_imported"], 1)
        self.assertEqual(overwrite_resp.data["errors"], [])
        self.assertTrue(any("Overwrote 1 existing readings." in entry.get("warning", "") for entry in overwrite_resp.data["warnings"]))
        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 1)

        reading = MeterReading.objects.get(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 4, 0, 0, tzinfo=timezone.utc),
            direction=ReadingDirection.IN,
        )
        self.assertEqual(reading.energy_kwh, Decimal("4.5000"))

    def test_preview_csv_reports_accessible_and_missing_meters_without_writing(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-05T00:00:00Z,1.0000,in\n"
            b"CH-MISSING,2026-01-05T00:15:00Z,2.0000,in\n"
        )

        resp = preview_csv(self.client, "preview.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["rows_total"], 2)
        self.assertEqual(resp.data["summary"]["existing_metering_points"], 1)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 1)
        self.assertEqual(len(resp.data["preview_rows"]), 2)
        self.assertEqual(MeterReading.objects.count(), 0)
        self.assertEqual(ImportLog.objects.count(), 0)

    def test_headerless_csv_uses_index_column_mapping(self):
        csv_bytes = b"CH-IMPORT-1;2026-01-06T00:00:00Z;6,2500;in\n"

        resp = upload_csv(self.client,
            "headerless.csv",
            csv_bytes,
            has_header="false",
            delimiter=";",
            col_meter_id="0",
            col_timestamp="1",
            col_energy_kwh="2",
            col_direction="3", standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        reading = MeterReading.objects.get(metering_point=self.metering_point)
        self.assertEqual(reading.energy_kwh, Decimal("6.2500"))

    def test_daily_15min_profile_imports_configured_slots(self):
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-01-07,1.0000,2.0000\n"

        resp = upload_csv(self.client,
            "daily.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="2", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 2)
        readings = list(MeterReading.objects.filter(metering_point=self.metering_point).order_by("timestamp"))
        self.assertEqual([reading.timestamp for reading in readings], [
            datetime(2026, 1, 7, 0, 0, tzinfo=ZURICH),
            datetime(2026, 1, 7, 0, 15, tzinfo=ZURICH),
        ])
        self.assertEqual([reading.energy_kwh for reading in readings], [Decimal("1.0000"), Decimal("2.0000")])

    def test_invalid_direction_is_skipped_and_reported(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-08T00:00:00Z,1.0000,sideways\n"
        )

        resp = upload_csv(self.client, "invalid-direction.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Invalid direction" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_missing_timestamp_and_energy_are_skipped_and_reported(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,,1.0000,in\n"
            b"CH-IMPORT-1,2026-01-09T00:00:00Z,,in\n"
        )

        resp = upload_csv(self.client, "missing-values.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 2)
        self.assertTrue(any("Missing timestamp value" in err["error"] for err in resp.data["errors"]))
        self.assertTrue(any("Missing numeric value" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_owner_cannot_import_meter_from_other_zev(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-OTHER,2026-01-10T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "other-zev.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("not found or not accessible" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_direction_is_inferred_for_production_and_bidirectional_meters(self):
        production_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH-PROD",
            meter_type=MeteringPointType.PRODUCTION,
        )
        bidirectional_mp = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH-BIDI",
            meter_type=MeteringPointType.BIDIRECTIONAL,
        )
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-PROD,2026-01-11T00:00:00Z,2.0000\n"
            b"CH-BIDI,2026-01-11T00:15:00Z,-3.0000\n"
            b"CH-BIDI,2026-01-11T00:30:00Z,4.0000\n"
        )

        resp = upload_csv(self.client, "inferred-direction.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 3)
        production_reading = MeterReading.objects.get(metering_point=production_mp)
        self.assertEqual(production_reading.direction, ReadingDirection.OUT)
        self.assertEqual(production_reading.energy_kwh, Decimal("2.0000"))

        bidirectional_readings = list(MeterReading.objects.filter(metering_point=bidirectional_mp).order_by("timestamp"))
        self.assertEqual([reading.direction for reading in bidirectional_readings], [ReadingDirection.OUT, ReadingDirection.IN])
        self.assertEqual([reading.energy_kwh for reading in bidirectional_readings], [Decimal("3.0000"), Decimal("4.0000")])

    def test_import_log_zev_is_the_requested_target(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-12T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "target-zev.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        log = ImportLog.objects.get(id=resp.data["id"])
        self.assertEqual(log.zev, self.zev)
        self.assertEqual(str(resp.data["zev"]), str(self.zev.id))

    def test_import_without_zev_id_is_rejected(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-13T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "no-zev.csv", csv_bytes)

        self.assertEqual(resp.status_code, 400)
        self.assertIn("zev_id", resp.data["error"])
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_import_with_invalid_zev_id_is_rejected(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-13T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "bad-zev.csv", csv_bytes, zev_id="not-a-uuid")

        self.assertEqual(resp.status_code, 400)
        self.assertIn("valid UUID", resp.data["error"])
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_import_with_unknown_zev_id_returns_404(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-13T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "unknown-zev.csv", csv_bytes, zev_id="00000000-0000-0000-0000-000000000000")

        self.assertEqual(resp.status_code, 404)
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_import_into_foreign_zev_is_forbidden(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-OTHER,2026-01-13T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "foreign-zev.csv", csv_bytes, zev_id=str(self.other_zev.id))

        self.assertEqual(resp.status_code, 403)
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_import_scopes_mixed_zev_file_to_target(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-14T00:00:00Z,1.0000,in\n"
            b"CH-IMPORT-OTHER,2026-01-14T00:00:00Z,2.0000,in\n"
        )

        resp = upload_csv(self.client, "mixed-zev.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 2)
        log = ImportLog.objects.get(id=resp.data["id"])
        self.assertEqual(log.zev, self.zev)
        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 0)
        self.assertEqual(MeterReading.objects.filter(metering_point=self.other_metering_point).count(), 0)

    def test_import_scopes_mixed_file_between_own_zevs(self):
        second_zev = create_managed_zev(name="Second CSV ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="S")
        second_meter = MeteringPoint.objects.create(
            zev=second_zev,
            meter_id="CH-IMPORT-SECOND",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-14T01:00:00Z,1.0000,in\n"
            b"CH-IMPORT-SECOND,2026-01-14T01:00:00Z,2.0000,in\n"
        )

        resp = upload_csv(self.client, "mixed-own-zevs.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 2)
        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 0)
        self.assertEqual(MeterReading.objects.filter(metering_point=second_meter).count(), 0)

    def test_preview_scopes_mixed_file_between_own_zevs(self):
        second_zev = create_managed_zev(name="Second Preview ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="P")
        MeteringPoint.objects.create(
            zev=second_zev,
            meter_id="CH-PREVIEW-SECOND",
            meter_type=MeteringPointType.CONSUMPTION,
        )
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-14T02:00:00Z,1.0000,in\n"
            b"CH-PREVIEW-SECOND,2026-01-14T02:00:00Z,2.0000,in\n"
        )

        resp = preview_csv(self.client, "mixed-own-zevs.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["summary"]["existing_metering_points"], 1)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 1)
        self.assertEqual(resp.data["missing_meter_ids"], ["CH-PREVIEW-SECOND"])

    def test_preview_column_error_returns_empty_preview_with_error(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-24T00:00:00Z,1.0000\n"

        resp = preview_csv(self.client, "bad-columns.csv", csv_bytes, col_meter_id="nope", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["preview_rows"], [])
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 0)
        self.assertEqual(len(resp.data["errors"]), 1)
        self.assertIsNone(resp.data["errors"][0]["row"])

    def test_whitespace_only_required_column_mapping_is_rejected(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-24T00:00:00Z,1.0\n"
        options = {"col_meter_id": " \t ", "zev_id": self.zev_id}
        expected_errors = [{"row": None, "error": "Missing required column mappings for: meter_id"}]

        preview = preview_csv(self.client, "blank-mapping.csv", csv_bytes, **options)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data["preview_rows"], [])
        self.assertEqual(preview.data["errors"], expected_errors)

        upload = upload_csv(self.client, "blank-mapping.csv", csv_bytes, **options)
        self.assertEqual(upload.status_code, 201)
        self.assertEqual(upload.data["rows_imported"], 0)
        self.assertEqual(upload.data["rows_skipped"], 1)
        self.assertEqual(upload.data["errors"], expected_errors)
        self.assertFalse(MeterReading.objects.exists())

    def test_preview_rejects_invalid_timestamp_format(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-24T00:00:00Z,1.0000\n"

        resp = preview_csv(self.client, "bad-format.csv", csv_bytes, timestamp_format="not-a-format", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["preview_rows"], [])
        self.assertTrue(any("Invalid timestamp format" in err["error"] for err in resp.data["errors"]))

    def test_import_rejects_invalid_timestamp_format(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-24T00:00:00Z,1.0000\n"

        resp = upload_csv(self.client, "bad-format.csv", csv_bytes, timestamp_format="not-a-format", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertTrue(any("Invalid timestamp format" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_invalid_format_profile_is_rejected_by_preview_and_upload(self):
        # Five columns satisfy the daily mapping and used to reach the wrong row parser.
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,a,b\n"
            b"CH-IMPORT-1,2026-01-24T00:00:00Z,1.0000,x,y\n"
            b"CH-IMPORT-1,2026-01-24T00:15:00Z,2.0000,x,y\n"
        )
        errors = [{"row": None, "error": "Invalid format profile. Expected 'standard' or 'daily_15min'."}]
        for profile in ("hourly", "", "invalid\x00profile"):
            with self.subTest(profile=profile):
                options = {"format_profile": profile, "zev_id": self.zev_id}
                preview = preview_csv(self.client, "bad-profile.csv", csv_bytes, **options)
                self.assertEqual(preview.status_code, 200)
                self.assertEqual(preview.data["preview_rows"], [])
                self.assertEqual(preview.data["errors"], errors)

                upload = upload_csv(self.client, "bad-profile.csv", csv_bytes, confirmation="", **options)
                self.assertEqual(upload.status_code, 201)
                self.assertEqual(upload.data["rows_imported"], 0)
                self.assertEqual(upload.data["rows_skipped"], 2)
                self.assertEqual(upload.data["errors"], errors)
                self.assertFalse(MeterReading.objects.exists())

        previews = AuditEvent.objects.filter(action_type="import.preview_csv")
        self.assertEqual(list(previews.values_list("metadata_json__format_profile", flat=True)), ["invalid"] * 3)

    def test_preview_reports_row_level_field_errors(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,not-a-date,1.0000,in\n"
            b"CH-IMPORT-1,2026-01-25T00:00:00Z,not-a-number,in\n"
            b"CH-IMPORT-1,2026-01-25T01:00:00Z,1.0000,sideways\n"
            b",2026-01-25T02:00:00Z,1.0000,in\n"
            b"CH-IMPORT-1,,1.0000,in\n"
            b"CH-IMPORT-1,2026-01-25T03:00:00Z,,in\n"
        )

        resp = preview_csv(self.client, "row-errors.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        messages = [err["error"] for err in resp.data["errors"]]
        self.assertTrue(any("not-a-date" in message or "date" in message.lower() for message in messages))
        self.assertTrue(any("Invalid numeric value" in message for message in messages))
        self.assertTrue(any("Invalid direction" in message for message in messages))
        self.assertTrue(any("meter_id" in message for message in messages))
        self.assertTrue(any("timestamp" in message.lower() for message in messages))

    def test_preview_reports_exactly_50_missing_without_overflow(self):
        rows = b"".join(
            f"CH-EXACT-{i:03d},2026-01-26T00:00:00Z,1.0000\n".encode() for i in range(50)
        )
        csv_bytes = b"meter_id,timestamp,energy_kwh\n" + rows

        resp = preview_csv(self.client, "exactly-50.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 50)
        self.assertEqual(len(resp.data["missing_meter_ids"]), 50)

    def test_foreign_zev_preview_and_import_record_audit_events(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-OTHER,2026-01-27T00:00:00Z,1.0000,in\n"
        )
        other_zev_id = str(self.other_zev.id)

        preview_resp = preview_csv(self.client, "audit-preview.csv", csv_bytes, zev_id=other_zev_id)
        import_resp = upload_csv(self.client, "audit-import.csv", csv_bytes, zev_id=other_zev_id)

        self.assertEqual(preview_resp.status_code, 403)
        self.assertEqual(import_resp.status_code, 403)
        preview_event = AuditEvent.objects.filter(action_type="import.preview_csv", status="denied").latest("created_at")
        import_event = AuditEvent.objects.filter(action_type="import.upload", status="denied").latest("created_at")
        # Denied attempts keep the resolved target for internal attribution.
        self.assertEqual(preview_event.target_id, other_zev_id)
        self.assertEqual(import_event.target_id, other_zev_id)
        self.assertEqual(str(preview_event.zev_id), other_zev_id)
        self.assertEqual(str(import_event.zev_id), other_zev_id)

    def test_admin_import_into_any_zev_sets_log_zev(self):
        admin_client = APIClient()
        auth(admin_client, make_user("csv_import_admin", UserRole.ADMIN))
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-OTHER,2026-01-15T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(admin_client, "admin-zev.csv", csv_bytes, standard_interval_minutes=15, zev_id=str(self.other_zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        log = ImportLog.objects.get(id=resp.data["id"])
        self.assertEqual(log.zev, self.other_zev)

    def test_owner_cannot_import_into_disabled_zev(self):
        self.zev.disabled_at = django_timezone.now()
        self.zev.save(update_fields=["disabled_at"])
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-15T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(self.client, "disabled-zev.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 400)
        self.assertIn("This ZEV is disabled", resp.data["error"])
        self.assertFalse(MeterReading.objects.exists())
        self.assertFalse(ImportLog.objects.exists())

    def test_admin_can_import_into_disabled_zev(self):
        self.other_zev.disabled_at = django_timezone.now()
        self.other_zev.save(update_fields=["disabled_at"])
        admin_client = APIClient()
        auth(admin_client, make_user("csv_disabled_zev_admin", UserRole.ADMIN))
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-OTHER,2026-01-15T00:00:00Z,1.0000,in\n"
        )

        resp = upload_csv(
            admin_client,
            "admin-disabled-zev.csv",
            csv_bytes,
            standard_interval_minutes=15, zev_id=str(self.other_zev.id),
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertTrue(MeterReading.objects.filter(metering_point=self.other_metering_point).exists())

    def test_owner_can_preview_for_disabled_zev(self):
        self.zev.disabled_at = django_timezone.now()
        self.zev.save(update_fields=["disabled_at"])
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-15T00:00:00Z,1.0000,in\n"
        )

        resp = preview_csv(self.client, "disabled-zev.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["summary"]["existing_metering_points"], 1)
        self.assertFalse(MeterReading.objects.exists())

    def test_preview_without_zev_id_is_rejected(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-16T00:00:00Z,1.0000,in\n"
        )

        resp = preview_csv(self.client, "preview-no-zev.csv", csv_bytes)

        self.assertEqual(resp.status_code, 400)
        self.assertIn("zev_id", resp.data["error"])

    def test_preview_with_invalid_zev_id_is_rejected(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-16T00:00:00Z,1.0000,in\n"
        )

        resp = preview_csv(self.client, "preview-bad-zev.csv", csv_bytes, zev_id="not-a-uuid")

        self.assertEqual(resp.status_code, 400)
        self.assertIn("valid UUID", resp.data["error"])

    def test_preview_with_unknown_zev_id_returns_404(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-16T00:00:00Z,1.0000,in\n"
        )

        resp = preview_csv(self.client, "preview-unknown-zev.csv", csv_bytes, zev_id="00000000-0000-0000-0000-000000000000")

        self.assertEqual(resp.status_code, 404)

    def test_preview_for_foreign_zev_is_forbidden(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-01-16T00:00:00Z,1.0000,in\n"
        )

        resp = preview_csv(self.client, "preview-foreign-zev.csv", csv_bytes, zev_id=str(self.other_zev.id))

        self.assertEqual(resp.status_code, 403)

    def test_preview_counts_unique_meters_over_whole_file(self):
        rows = b"".join(
            f"CH-IMPORT-1,2026-01-17T00:{i:02d}:00Z,1.0000,in\n".encode() for i in range(10)
        ) + b"CH-MISSING,2026-01-17T01:00:00Z,1.0000,in\n" * 30
        csv_bytes = b"meter_id,timestamp,energy_kwh,direction\n" + rows

        resp = preview_csv(self.client, "preview-unique.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["rows_total"], 40)
        self.assertEqual(resp.data["summary"]["existing_metering_points"], 1)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 1)
        self.assertEqual(resp.data["missing_meter_ids"], ["CH-MISSING"])
        self.assertLessEqual(len(resp.data["preview_rows"]), 30)

    def test_preview_reports_missing_meter_beyond_display_cap(self):
        rows = b"".join(
            f"CH-IMPORT-1,2026-01-18T00:{i:02d}:00Z,1.0000,in\n".encode() for i in range(30)
        ) + b"CH-LATE-MISSING,2026-01-18T01:00:00Z,1.0000,in\n"
        csv_bytes = b"meter_id,timestamp,energy_kwh,direction\n" + rows

        resp = preview_csv(self.client, "preview-late.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 1)
        self.assertEqual(resp.data["missing_meter_ids"], ["CH-LATE-MISSING"])

    def test_preview_validates_fields_on_missing_meter_rows(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-MISSING,2026-01-19T00:00:00Z,not-a-number\n"
        )

        resp = preview_csv(self.client, "missing-meter-fields.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 1)
        self.assertTrue(any("Invalid numeric value" in err["error"] for err in resp.data["errors"]))

    def test_preview_reports_invalid_timestamp_with_clean_message(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,definitely-not-a-date,1.0000\n"
        )

        resp = preview_csv(self.client, "bad-ts.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        row_errors = [err for err in resp.data["errors"] if err.get("row") == 2]
        self.assertTrue(row_errors)
        for err in row_errors:
            if "timestamp" in err["error"].lower() or "date" in err["error"].lower():
                self.assertIn("Invalid timestamp value", err["error"])
                self.assertNotIn("<class", err["error"])
                self.assertNotIn("ConversionSyntax", err["error"])
                self.assertNotIn("Unknown string format", err["error"])

    def test_preview_daily_existing_data_is_direction_aware(self):
        bidi = MeteringPoint.objects.create(
            zev=self.zev,
            meter_id="CH-BIDI-PREVIEW",
            meter_type=MeteringPointType.BIDIRECTIONAL,
        )
        # Only an "out" reading exists for the day.
        MeterReading.objects.create(
            metering_point=bidi,
            timestamp=datetime(2026, 1, 20, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("1.0000"),
            direction="out",
        )
        # Row imports a positive (=> "in") slot: no conflict on "in".
        csv_bytes = b"meter_id,date,v1\nCH-BIDI-PREVIEW,2026-01-20,1.0000\n"

        resp = preview_csv(
            self.client,
            "bidi-preview.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.data["preview_rows"][0]["existing_data"])

    def test_preview_daily_existing_data_flags_same_day_reading_without_exact_match(self):
        # An hourly 06:00 reading shares the day but no slot with the midnight slot.
        MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 20, 6, 0, tzinfo=ZURICH),
            energy_kwh=Decimal("1.0000"),
            direction="in",
        )
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-20,1.0000\n"

        resp = preview_csv(
            self.client,
            "same-day.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["preview_rows"][0]["existing_data"])
        self.assertEqual(resp.data["summary"]["readings_existing"], 0)
        self.assertEqual(resp.data["summary"]["rows_skipped_existing"], 0)

    def test_preview_rejects_yearless_timestamp_format(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-24T00:00:00Z,1.0000\n"

        resp = preview_csv(self.client, "yearless.csv", csv_bytes, timestamp_format="%d.%m", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(any("Invalid timestamp format" in err["error"] for err in resp.data["errors"]))

    def test_upload_rejects_yearless_timestamp_format(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-01-24T00:00:00Z,1.0000\n"

        resp = upload_csv(self.client, "yearless.csv", csv_bytes, timestamp_format="%d.%m", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertTrue(any("Invalid timestamp format" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_preview_daily_truncated_row_reports_one_error(self):
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-20,1.0000\n"

        resp = preview_csv(self.client,
            "preview-truncated.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="4", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            len([err for err in resp.data["errors"] if "Missing interval column" in err["error"]]),
            1,
        )

    def test_preview_daily_row_reports_one_error_per_row(self):
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-01-20,not-a-number,also-bad\n"

        resp = preview_csv(self.client,
            "preview-daily-errors.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="2", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        row_errors = [err for err in resp.data["errors"] if err["row"] == 2]
        self.assertEqual(len(row_errors), 1)

    def test_preview_stops_validating_past_the_error_cap(self):
        rows = b"".join(
            f"CH-IMPORT-1,2026-01-21T00:{i:02d}:00Z,not-a-number\n".encode() for i in range(60)
        )
        repeated = b"CH-IMPORT-1,2026-01-22T00:00:00Z,1\n" * 2
        csv_bytes = b"meter_id,timestamp,energy_kwh\n" + rows + repeated

        resp = preview_csv(self.client, "cap.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        errors = resp.data["errors"]
        self.assertEqual(len(errors), 51)
        self.assertIn("Too many errors", errors[-1]["error"])
        # Whole-file meter coverage survives the validation short-circuit.
        self.assertEqual(resp.data["summary"]["existing_metering_points"], 1)
        # Duplicates past the cap go uncounted.
        self.assertEqual(resp.data["summary"]["readings_existing"], 0)

    def test_preview_standard_parses_each_row_once(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-01-21T00:00:00Z,1.0000\n"
            b"CH-IMPORT-1,2026-01-21T00:00:00Z,1.0000\n"
            b"CH-IMPORT-1,2026-01-21T00:15:00Z,bad-energy\n"
            b"CH-MISSING,2026-01-21T00:30:00Z,2.0000\n"
        )

        with mock.patch.object(
            csv_importer, "_interpret_standard_row", wraps=csv_importer._interpret_standard_row,
        ) as interpret_mock:
            resp = preview_csv(self.client, "once.csv", csv_bytes, standard_interval_minutes=15, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(interpret_mock.call_count, 4)
        self.assertEqual(resp.data["summary"]["readings_existing"], 1)
        self.assertEqual(resp.data["summary"]["rows_skipped_existing"], 1)
        self.assertEqual(len(resp.data["errors"]), 1)

    def test_preview_caps_missing_meter_ids_at_50(self):
        rows = b"".join(
            f"CH-MISSING-{i:03d},2026-01-22T00:00:00Z,1.0000\n".encode() for i in range(51)
        )
        csv_bytes = b"meter_id,timestamp,energy_kwh\n" + rows

        resp = preview_csv(self.client, "many-missing.csv", csv_bytes, zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 51)
        self.assertEqual(len(resp.data["missing_meter_ids"]), 50)

    def test_import_daily_truncated_row_counts_one_skip(self):
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-23,1.0000\n"

        resp = upload_csv(self.client,
            "short-daily.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="4", zev_id=self.zev_id)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertEqual(
            len([err for err in resp.data["errors"] if "Missing interval column" in err["error"]]),
            1,
        )
        # A truncated daily row writes nothing — no partial day.
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_daily_partial_duplicate_gap_fills_missing_slots(self):
        # One existing reading plus one new reading in the same row imports
        # the missing slot instead of skipping the entire row.
        MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 7, 0, 0, tzinfo=ZURICH),
            energy_kwh=Decimal("9.0000"),
            direction="in",
        )
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-01-07,9.0000,2.0000\n"

        resp = upload_csv(
            self.client,
            "gap-fill.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="2",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(resp.data["rows_skipped"], 0)
        self.assertEqual(resp.data["errors"], [])
        readings = list(
            MeterReading.objects.filter(metering_point=self.metering_point).order_by("timestamp")
        )
        self.assertEqual(len(readings), 2)
        self.assertEqual(readings[1].energy_kwh, Decimal("2.0000"))

    def test_daily_fully_duplicate_row_is_skipped_with_error(self):
        MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 7, 0, 0, tzinfo=ZURICH),
            energy_kwh=Decimal("1.0000"),
            direction="in",
        )
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-07,1.0000\n"

        resp = upload_csv(
            self.client,
            "full-dupe.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Duplicate reading" in err["error"] for err in resp.data["errors"]))

    def test_daily_intra_file_duplicate_second_row_is_skipped(self):
        csv_bytes = (
            b"meter_id,date,v1\n"
            b"CH-IMPORT-1,2026-01-07,1.0000\n"
            b"CH-IMPORT-1,2026-01-07,1.0000\n"
        )

        resp = upload_csv(
            self.client,
            "intra-dupe.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Duplicate reading" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 1)

    def test_daily_empty_row_preview_and_import_agree(self):
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-21,\n"
        kwargs = {
            "format_profile": "daily_15min",
            "col_timestamp": "date",
            "col_energy_start": "2",
            "values_count": "1",
            "zev_id": self.zev_id,
        }

        preview_resp = preview_csv(self.client, "empty-preview.csv", csv_bytes, **kwargs)
        self.assertEqual(preview_resp.status_code, 200)
        self.assertTrue(
            any("no interval values" in err["error"] for err in preview_resp.data["errors"])
        )

        import_resp = upload_csv(self.client, "empty-import.csv", csv_bytes, **kwargs)
        self.assertEqual(import_resp.status_code, 201)
        self.assertEqual(import_resp.data["rows_skipped"], 1)
        self.assertTrue(
            any("no interval values" in err["error"] for err in import_resp.data["errors"])
        )

    def test_daily_preview_partial_duplicate_has_no_error_but_flags_existing(self):
        MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 7, 0, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("9.0000"),
            direction="in",
        )
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-01-07,9.0000,2.0000\n"

        resp = preview_csv(
            self.client,
            "partial-preview.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="2",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["errors"], [])
        self.assertTrue(resp.data["preview_rows"][0]["existing_data"])

    def test_daily_preview_merge_reimport_skips_existing_days_and_imports_new_days(self):
        kwargs = dict(format_profile="daily_15min", col_timestamp="date", col_energy_start="2", values_count="2", zev_id=self.zev_id)
        original = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-01-07,,1.0000\n"
        upload_csv(self.client, "first.csv", original, **kwargs)
        # Only the second slot is populated in the duplicate row. The notice
        # counts rows rather than reporting a misleading slot 1 position.
        combined = original + b"CH-IMPORT-1,2026-01-08,2.0000,3.0000\n"
        preview = preview_csv(self.client, "combined.csv", combined, **kwargs)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data["errors"], [])
        self.assertEqual(preview.data["summary"]["rows_skipped_existing"], 1)
        self.assertEqual(MeterReading.objects.count(), 1)
        result = upload_csv(self.client, "combined.csv", combined, **kwargs)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["rows_imported"], 2)
        self.assertEqual(result.data["rows_skipped"], 1)
        self.assertEqual(result.data["rows_overwritten"], 0)
        self.assertEqual(MeterReading.objects.count(), 3)

    def test_daily_preview_fully_duplicate_row_reports_skip_notice(self):
        MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 7, 0, 0, tzinfo=ZURICH),
            energy_kwh=Decimal("1.0000"),
            direction="in",
        )
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-07,1.0000\n"

        resp = preview_csv(
            self.client,
            "full-dupe-preview.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1",
            zev_id=self.zev_id,
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["summary"]["rows_skipped_existing"], 1)
        self.assertTrue(resp.data["preview_rows"][0]["existing_data"])

    def test_daily_overwrite_preview_allows_duplicates_without_writing(self):
        reading = MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 1, 7, tzinfo=ZURICH),
            energy_kwh=Decimal("1.0000"),
            direction="in",
        )
        csv_bytes = b"meter_id,date,v1\nCH-IMPORT-1,2026-01-07,2.0000\nCH-IMPORT-1,2026-01-07,3.0000\n"
        kwargs = dict(
            format_profile="daily_15min", col_timestamp="date",
            col_energy_start="2", values_count="1", zev_id=self.zev_id,
        )
        for overwrite in ("false", "true"):
            with self.subTest(overwrite=overwrite):
                response = preview_csv(self.client, "overwrite.csv", csv_bytes, overwrite_existing=overwrite, **kwargs)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.data["errors"], [])
                self.assertEqual(response.data["summary"]["rows_skipped_existing"], 2 if overwrite == "false" else 0)
                self.assertTrue(all(row["existing_data"] for row in response.data["preview_rows"]))
                reading.refresh_from_db()
                self.assertEqual(reading.energy_kwh, Decimal("1.0000"))
                self.assertFalse(ImportLog.objects.exists())
        invalid = preview_csv(self.client, "invalid.csv", csv_bytes.replace(b"2.0000", b"oops"), overwrite_existing="true", **kwargs)
        self.assertTrue(any("Invalid numeric" in error["error"] for error in invalid.data["errors"]))
        result = upload_csv(self.client, "overwrite.csv", csv_bytes, overwrite_existing="true", **kwargs)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.data["errors"], [])
        reading.refresh_from_db()
        self.assertEqual(reading.energy_kwh, Decimal("3.0000"))

    def test_daily_preview_sparse_dates_use_bounded_reads(self):
        csv_bytes = (
            b"meter_id,date,v1\n"
            b"CH-IMPORT-1,2024-01-01,1.0000\n"
            b"CH-IMPORT-1,2026-01-01,2.0000\n"
        )
        kwargs = {
            "format_profile": "daily_15min",
            "col_timestamp": "date",
            "col_energy_start": "2",
            "values_count": "1",
            "zev_id": self.zev_id,
        }

        with CaptureQueriesContext(connection) as ctx:
            resp = preview_csv(self.client, "sparse-preview.csv", csv_bytes, **kwargs)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["errors"], [])
        selects = [
            q
            for q in ctx.captured_queries
            if "meterreading" in q["sql"].lower() and q["sql"].lstrip().lower().startswith("select")
        ]
        # Two isolated days → two bounded day-window queries, never a
        # single two-year range scan.
        self.assertLessEqual(len(selects), 3)

    def test_obis_direction_column_splits_one_meter_into_both_directions(self):
        # A VNB profile export ships one file per OBIS code, both with
        # positive values and the same metering point ID: 1.29.0 is grid
        # import, 2.29.0 is feed-in. Without the direction column the second
        # file collides with the first on (point, timestamp, direction).
        self._use_bidirectional_meter()
        kwargs = {
            "format_profile": "daily_15min",
            "has_header": "false",
            "delimiter": ";",
            "col_meter_id": "0",
            "col_direction": "1",
            "col_timestamp": "3",
            "col_energy_start": "4",
            "values_count": "2",
            "timestamp_format": "%d.%m.%Y",
            "zev_id": self.zev_id,
        }
        consumption = b"CH-IMPORT-1;1-1:1.29.0*255;KWH;01.07.2026;0.097;0.098\n"
        production = b"CH-IMPORT-1;1-1:2.29.0*255;KWH;01.07.2026;1.500;2.250\n"

        first = upload_csv(self.client, "obis-in.csv", consumption, **kwargs)
        second = upload_csv(self.client, "obis-out.csv", production, **kwargs)

        self.assertEqual(first.data["rows_imported"], 2)
        self.assertEqual(second.data["rows_imported"], 2)
        self.assertEqual(second.data["rows_skipped"], 0)
        self.assertEqual(second.data["errors"], [])
        day = datetime(2026, 7, 1, tzinfo=ZURICH)
        self.assertEqual(
            MeterReading.objects.get(timestamp=day, direction=ReadingDirection.IN).energy_kwh,
            Decimal("0.0970"),
        )
        self.assertEqual(
            MeterReading.objects.get(timestamp=day, direction=ReadingDirection.OUT).energy_kwh,
            Decimal("1.5000"),
        )

    def test_wrong_direction_zero_does_not_require_a_standard_interval(self):
        # A single placeholder must not make a regular inbound series ambiguous.
        data = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPORT-1,2026-02-01 00:00,0,out\n"
            b"CH-IMPORT-1,2026-02-01 00:00,0,in\n"
            b"CH-IMPORT-1,2026-02-01 00:15,1,in\n"
        )
        preview = preview_csv(self.client, "zeros.csv", data, zev_id=self.zev_id)
        upload = upload_csv(self.client, "zeros.csv", data, zev_id=self.zev_id)

        self.assertEqual(preview.data["errors"], [])
        self.assertEqual(preview.data["interval_minutes"], 15)
        self.assertEqual(upload.data["errors"], [])
        self.assertEqual(upload.data["rows_skipped"], 1)
        self.assertCountEqual(MeterReading.objects.values_list("direction", "energy_kwh"), [("in", 0), ("in", 1)])

    def test_obis_direction_column_overrides_meter_type_inference(self):
        # A positive bidirectional value would be inferred as in without the OBIS code.
        self._use_bidirectional_meter()
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,obis\n"
            b"CH-IMPORT-1,2026-02-01T00:00:00Z,1.0000,1-0:2.29.0\n"
        )

        resp = upload_csv(
            self.client, "obis-standard.csv", csv_bytes, col_direction="obis", standard_interval_minutes=15, zev_id=self.zev_id
        )

        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(MeterReading.objects.get().direction, ReadingDirection.OUT)

    def test_non_active_energy_obis_code_is_rejected(self):
        # 3.29.0 is reactive energy: guessing a direction for it would put
        # the wrong quantity into billing, so the row is rejected instead.
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh,obis\n"
            b"CH-IMPORT-1,2026-02-02T00:00:00Z,1.0000,1-1:3.29.0*255\n"
        )

        resp = upload_csv(
            self.client, "obis-reactive.csv", csv_bytes, col_direction="obis", zev_id=self.zev_id
        )

        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Invalid direction" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_daily_invalid_direction_rejects_row_in_preview_and_import(self):
        csv_bytes = b"CH-IMPORT-1;KWH;01.07.2026;0.097;0.098\n"
        kwargs = {
            "format_profile": "daily_15min",
            "has_header": "false",
            "delimiter": ";",
            "col_meter_id": "0",
            "col_direction": "1",
            "col_timestamp": "2",
            "col_energy_start": "3",
            "values_count": "2",
            "timestamp_format": "%d.%m.%Y",
            "zev_id": self.zev_id,
        }

        preview = preview_csv(self.client, "daily-bad-direction.csv", csv_bytes, **kwargs)
        imported = upload_csv(self.client, "daily-bad-direction.csv", csv_bytes, **kwargs)

        self.assertTrue(any("Invalid direction" in err["error"] for err in preview.data["errors"]))
        self.assertTrue(any("Invalid direction" in err["error"] for err in imported.data["errors"]))
        self.assertEqual(imported.data["rows_imported"], 0)
        self.assertEqual(imported.data["rows_skipped"], 1)
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_preview_reports_row_directions(self):
        # The preview row states where the readings land, so a misconfigured
        # direction column is visible before anything is written.
        self._use_bidirectional_meter()
        daily = b"CH-IMPORT-1;1-1:2.29.0*255;KWH;01.07.2026;1.500;2.250\n"
        daily_preview = preview_csv(
            self.client,
            "daily-directions.csv",
            daily,
            format_profile="daily_15min",
            has_header="false",
            delimiter=";",
            col_meter_id="0",
            col_direction="1",
            col_timestamp="3",
            col_energy_start="4",
            values_count="2",
            timestamp_format="%d.%m.%Y",
            zev_id=self.zev_id,
        )
        standard = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-02-03T00:00:00Z,1.0000\n"
        standard_preview = preview_csv(
            self.client, "standard-directions.csv", standard, standard_interval_minutes=15, zev_id=self.zev_id
        )

        self.assertEqual(daily_preview.data["errors"], [])
        self.assertEqual(daily_preview.data["preview_rows"][0]["directions"], ["out"])
        self.assertEqual(standard_preview.data["errors"], [])
        self.assertEqual(standard_preview.data["preview_rows"][0]["directions"], ["in"])


class CsvOverwriteImpactTests(TestCase):
    """CSV overwrites flag billed periods like SDAT corrections (spec §4.1)."""

    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("csv_impact_owner", UserRole.USER)
        self.zev = create_managed_zev(name="CSV Impact ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="CI")
        auth(self.client, self.owner)
        self.zev_id = str(self.zev.id)
        self.alice = Participant.objects.create(
            zev=self.zev, first_name="Alice", last_name="Holder",
            email="alice@example.com", valid_from=date(2026, 1, 1),
        )
        self.metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH-IMPACT-1", meter_type=MeteringPointType.CONSUMPTION,
        )
        MeteringPointAssignment.objects.create(
            metering_point=self.metering_point, participant=self.alice,
            valid_from=date(2026, 1, 1),
        )

    def _upload_quarters(self, name, data, **fields):
        return upload_csv(self.client, name, data, zev_id=self.zev_id, standard_interval_minutes=15, **fields)

    def _base_row(self, energy="1.0000"):
        return (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPACT-1,2026-01-04T00:00:00Z," + energy.encode() + b",in\n"
        )

    def _invoice(self, participant, start, end):
        return Invoice.objects.create(
            invoice_number=f"CI-{uuid4().hex[:8]}", zev=self.zev, participant=participant,
            period_start=start, period_end=end, status=InvoiceStatus.DRAFT,
            total_chf=Decimal("42.00"),
        )

    def test_billed_slot_overwrite_flags_invoice_with_csv_evidence(self):
        first = self._upload_quarters("impact-base.csv", self._base_row())
        self.assertEqual(first.status_code, 201)
        invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        self.assertEqual(InvoiceReadingImpact.objects.count(), 0)

        overwrite = self._upload_quarters("impact-overwrite.csv", self._base_row("4.5000"), overwrite_existing="true")

        self.assertEqual(overwrite.status_code, 201)
        self.assertEqual(overwrite.data["rows_imported"], 1)
        self.assertEqual(overwrite.data["rows_overwritten"], 1)
        self.assertTrue(any("Overwrote 1 existing readings." in entry.get("warning", "") for entry in overwrite.data["warnings"]))
        changes = overwrite.data["reading_changes"]
        self.assertEqual(len(changes), 1)
        self.assertEqual(changes[0]["kind"], "value")
        self.assertEqual(changes[0]["old_energy"], "1.0000")
        self.assertEqual(changes[0]["new_energy"], "4.5000")
        impact = InvoiceReadingImpact.objects.get(invoice=invoice)
        self.assertEqual(impact.import_log.filename, "impact-overwrite.csv")
        self.assertEqual(impact.evidence["source"], "csv-import")
        self.assertEqual(impact.evidence["filename"], "impact-overwrite.csv")
        self.assertEqual(impact.evidence["change_count"], 1)
        self.assertEqual(impact.evidence["kinds"], ["value"])
        self.assertIsNone(impact.resolved_at)

    def test_overwrite_flags_past_holder_not_current_one(self):
        bob = Participant.objects.create(
            zev=self.zev, first_name="Bob", last_name="Later",
            email="bob@example.com", valid_from=date(2026, 2, 1),
        )
        assignment = MeteringPointAssignment.objects.get(
            metering_point=self.metering_point, participant=self.alice
        )
        assignment.valid_to = date(2026, 1, 31)
        assignment.save()
        MeteringPointAssignment.objects.create(
            metering_point=self.metering_point, participant=bob,
            valid_from=date(2026, 2, 1),
        )
        self._upload_quarters("reassign-base.csv", self._base_row())
        alice_invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        bob_invoice = self._invoice(bob, date(2026, 2, 1), date(2026, 2, 28))

        self._upload_quarters("reassign-overwrite.csv", self._base_row("4.5000"), overwrite_existing="true")

        self.assertTrue(
            InvoiceReadingImpact.objects.filter(invoice=alice_invoice, resolved_at__isnull=True).exists()
        )
        self.assertFalse(InvoiceReadingImpact.objects.filter(invoice=bob_invoice).exists())

    def test_skip_mode_duplicates_flag_nothing(self):
        self._upload_quarters("skip-base.csv", self._base_row())
        self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))

        second = self._upload_quarters("skip-dupe.csv", self._base_row())

        self.assertEqual(second.status_code, 201)
        self.assertEqual(second.data["rows_imported"], 0)
        self.assertGreaterEqual(second.data["rows_skipped"], 1)
        self.assertEqual(second.data["reading_changes"], [])
        self.assertEqual(InvoiceReadingImpact.objects.count(), 0)

    def test_identical_overwrite_reimport_flags_nothing(self):
        self._upload_quarters("same-base.csv", self._base_row())
        self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))

        same = self._upload_quarters("same-overwrite.csv", self._base_row(), overwrite_existing="true")

        self.assertEqual(same.status_code, 201)
        self.assertEqual(same.data["rows_overwritten"], 0)
        self.assertEqual(same.data["reading_changes"], [])
        self.assertEqual(InvoiceReadingImpact.objects.count(), 0)

    def test_hourly_reimport_repairs_legacy_resolution_and_flags_invoices(self):
        base = self._upload_quarters("legacy.csv", self._base_row())
        self.assertEqual(base.status_code, 201)
        reading = MeterReading.objects.get()
        original_batch = reading.import_batch
        self.assertEqual(reading.resolution, ReadingResolution.FIFTEEN_MIN)
        invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        payload = b"meter_id,date,00:00\nCH-IMPACT-1,2026-01-04,1.0000\n"
        settings = dict(
            zev_id=self.zev_id, format_profile="daily_15min", col_timestamp="date", col_energy_start="2",
            interval_minutes="60", values_count="1", timestamp_timezone="UTC",
        )

        fixed = upload_csv(self.client, "hourly.csv", payload, overwrite_existing="true", **settings)
        self.assertEqual(fixed.status_code, 201, fixed.data)
        self.assertEqual(fixed.data["rows_overwritten"], 1)
        self.assertEqual(fixed.data["rows_imported"], 1)
        change, = ImportLog.objects.get(id=fixed.data["id"]).reading_changes
        self.assertEqual(change["kind"], "value")
        self.assertEqual(change["old_energy"], change["new_energy"])
        self.assertEqual(change["old_resolution"], ReadingResolution.FIFTEEN_MIN)
        self.assertEqual(change["new_resolution"], ReadingResolution.HOURLY)
        reading.refresh_from_db()
        repaired_batch = reading.import_batch
        self.assertNotEqual(repaired_batch, original_batch)
        self.assertEqual(reading.resolution, ReadingResolution.HOURLY)
        impact = InvoiceReadingImpact.objects.get(invoice=invoice)
        self.assertEqual(impact.evidence["change_count"], 1)
        self.assertEqual(impact.import_log.batch_id, repaired_batch)

        replay = upload_csv(self.client, "replay.csv", payload, overwrite_existing="true", **settings)
        self.assertEqual(replay.data["rows_overwritten"], 0)
        self.assertEqual(replay.data["reading_changes"], [])
        reading.refresh_from_db()
        self.assertEqual(reading.import_batch, repaired_batch)
        self.assertEqual(InvoiceReadingImpact.objects.count(), 1)

    def test_standard_repair_requires_explicit_interval_and_overwrite(self):
        self._upload_quarters("base.csv", self._base_row())
        invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        data = self._base_row() + b"CH-IMPACT-1,2026-01-04T01:00:00Z,2.0000,in\n"
        for fields in ({"overwrite_existing": True}, {"standard_interval_minutes": 60}):
            preview = preview_csv(self.client, "repair.csv", data, zev_id=self.zev_id, **fields)
            upload = upload_csv(self.client, "repair.csv", data, zev_id=self.zev_id, **fields)
            self.assertEqual(preview.data["errors"][0]["code"], "standard_interval_overlap")
            self.assertEqual(preview.data["errors"], upload.data["errors"])
            self.assertEqual(MeterReading.objects.get().resolution, "15min")
            self.assertFalse(InvoiceReadingImpact.objects.exists())

        options = dict(zev_id=self.zev_id, standard_interval_minutes=60, overwrite_existing=True)
        shifted = data.replace(b":00:00Z", b":15:00Z")
        blocked = upload_csv(self.client, "shifted.csv", shifted, **options)
        self.assertEqual(blocked.data["errors"][0]["code"], "standard_interval_unmatched")
        self.assertEqual(blocked.data["reading_changes"], [])
        self.assertEqual(MeterReading.objects.get().resolution, "15min")
        self.assertFalse(InvoiceReadingImpact.objects.exists())

        preview = preview_csv(self.client, "repair.csv", data, **options)
        self.assertEqual(preview.data["errors"], [])
        self.assertEqual(preview.data["interval_minutes"], 60)
        result = upload_csv(self.client, "repair.csv", data, **options)
        self.assertEqual(result.data["rows_overwritten"], 1)
        self.assertEqual(result.data["rows_imported"], 2)
        self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {"hourly"})
        change = result.data["reading_changes"][0]
        self.assertEqual(change["old_energy"], change["new_energy"])
        self.assertEqual((change["old_resolution"], change["new_resolution"]), ("15min", "hourly"))
        self.assertTrue(InvoiceReadingImpact.objects.filter(invoice=invoice).exists())
        self.assertFalse(result.data["deletable"])

    def test_rolled_back_csv_import_flags_nothing(self):
        invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        payload = (
            b"meter_id,timestamp,energy_kwh,direction\n"
            b"CH-IMPACT-1,2026-01-10T00:00:00Z,1.0000,in\n"
            b"CH-IMPACT-1,2026-01-10T00:15:00Z,2.0000,in\n"
        )
        real_create_slots = csv_importer._create_slots

        def store_then_fail(*args, **kwargs):
            real_create_slots(*args, **kwargs)
            raise RuntimeError("boom")

        upload = SimpleUploadedFile("rollback.csv", payload, content_type="text/csv")
        with mock.patch.object(csv_importer, "_create_slots", side_effect=store_then_fail):
            with self.assertRaises(ImportFileError):
                confirmed_import(upload, self.owner, zev=self.zev)

        self.assertEqual(MeterReading.objects.filter(metering_point=self.metering_point).count(), 0)
        self.assertEqual(InvoiceReadingImpact.objects.count(), 0)
        failed = ImportLog.objects.get(filename="rollback.csv")
        self.assertEqual(failed.rows_imported, 0)
        self.assertEqual(failed.reading_changes, [])
        self.assertFalse(InvoiceReadingImpact.objects.filter(invoice=invoice).exists())

    def test_late_collision_records_no_change_or_impact(self):
        invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPACT-1,2026-01-04,1.0000,2.0000\n"
        MeterReading.objects.create(
            metering_point=self.metering_point, energy_kwh=Decimal("9"),
            timestamp=datetime(2026, 1, 4, tzinfo=ZURICH) + timedelta(minutes=15),
        )

        with mock.patch.object(csv_importer, "_prefetch_daily_existing", side_effect=lambda *args: {}):
            resp = upload_csv(
                self.client,
                "late-collision.csv",
                csv_bytes,
                format_profile="daily_15min",
                col_timestamp="date",
                col_energy_start="2",
                values_count="2",
                interval_minutes="15",
                zev_id=self.zev_id,
            )

        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.data["code"], "unit_confirmation")
        self.assertFalse(ImportLog.objects.exists())
        self.assertEqual(MeterReading.objects.get().energy_kwh, Decimal("9"))
        self.assertFalse(InvoiceReadingImpact.objects.filter(invoice=invoice).exists())

    def _month_boundary(self, *, first_only=False):
        # Consecutive Swiss quarter-hours on opposite sides of midnight.
        first = b"meter_id,timestamp,energy_kwh,direction\nCH-IMPACT-1,2026-01-31 23:45,1,in\n"
        return first if first_only else first + b"CH-IMPACT-1,2026-02-01 00:00,2,in\n"

    def test_unchanged_prefix_does_not_consume_evidence_cap(self):
        payload = self._month_boundary()
        upload_csv(self.client, "base.csv", self._month_boundary(first_only=True), standard_interval_minutes=15, zev_id=self.zev_id)
        january = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        invoice = self._invoice(self.alice, date(2026, 2, 1), date(2026, 2, 28))
        with mock.patch("metering.importers.csv_importer.READING_CHANGE_CAP", 1):
            response = upload_csv(self.client, "tail.csv", payload, overwrite_existing="true", zev_id=self.zev_id)
        self.assertEqual(response.status_code, 201)
        self.assertEqual([row["kind"] for row in response.data["reading_changes"]], ["availability"])
        impact = InvoiceReadingImpact.objects.get(invoice=invoice)
        self.assertEqual(impact.evidence["change_count"], 1)
        self.assertEqual(impact.evidence["kinds"], ["availability"])
        self.assertEqual(impact.evidence["source"], "csv-import")
        self.assertFalse(response.data["result_counts"].get("reading_changes_truncated", False))
        self.assertFalse(impact.evidence["changes_truncated"])
        self.assertFalse(InvoiceReadingImpact.objects.filter(invoice=january).exists())

    def test_evidence_cap_does_not_hide_later_invoice_scope(self):
        invoices = [self._invoice(self.alice, date(2026, month, 1), date(2026, month, 31 if month == 1 else 28)) for month in (1, 2)]
        payload = self._month_boundary()
        with mock.patch("metering.importers.csv_importer.READING_CHANGE_CAP", 1):
            response = upload_csv(self.client, "capped.csv", payload, zev_id=self.zev_id)
        self.assertEqual(len(response.data["reading_changes"]), 1)
        self.assertTrue(response.data["result_counts"]["reading_changes_truncated"])
        self.assertEqual(set(InvoiceReadingImpact.objects.values_list("invoice_id", flat=True)), {invoice.pk for invoice in invoices})

    def test_daily_overwrite_flags_quantity_changes_on_the_swiss_day(self):
        options = dict(format_profile="daily_15min", col_timestamp="date", col_energy_start="2",
                       values_count="3", zev_id=self.zev_id)
        original = b"meter_id,date,v1,v2,v3\nCH-IMPACT-1,2026-02-01,1.0000,2.0000,\n"
        upload_csv(self.client, "daily-base.csv", original, **options)
        january = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        february = self._invoice(self.alice, date(2026, 2, 1), date(2026, 2, 28))
        corrected = original.replace(b"2.0000,\n", b"4.0000,3.0000\n")

        response = upload_csv(self.client, "daily-correction.csv", corrected, overwrite_existing="true", **options)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["rows_imported"], 2)
        self.assertEqual(response.data["rows_overwritten"], 1)
        self.assertEqual([change["kind"] for change in response.data["reading_changes"]],
                         ["value", "availability"])
        self.assertEqual(MeterReading.objects.order_by("timestamp").first().timestamp,
                         datetime(2026, 1, 31, 23, tzinfo=timezone.utc))
        impact = InvoiceReadingImpact.objects.get(invoice=february)
        self.assertEqual(impact.evidence["change_count"], 2)
        self.assertEqual(impact.evidence["day_from"], "2026-02-01")
        self.assertEqual(impact.evidence["kinds"], ["availability", "value"])
        self.assertFalse(InvoiceReadingImpact.objects.filter(invoice=january).exists())

        replay = upload_csv(self.client, "daily-replay.csv", corrected, overwrite_existing="true", **options)
        self.assertEqual(replay.status_code, 201)
        self.assertEqual(replay.data["reading_changes"], [])
        self.assertEqual(InvoiceReadingImpact.objects.count(), 1)

    def test_failure_after_flag_creation_rolls_back_overwrite_and_flags(self):
        self._upload_quarters("base.csv", self._base_row())
        invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        original_batch = MeterReading.objects.get().import_batch
        real_save = ImportLog.save
        flags_before_failure = []

        def fail_final_save(log, *args, **kwargs):
            if log.reading_changes:
                flags_before_failure.append(InvoiceReadingImpact.objects.filter(invoice=invoice, import_log=log).exists())
                raise RuntimeError("failed to save import evidence")
            return real_save(log, *args, **kwargs)

        with mock.patch.object(ImportLog, "save", fail_final_save):
            response = self._upload_quarters("failed.csv", self._base_row("2.0000"), overwrite_existing="true")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(flags_before_failure, [True])
        reading = MeterReading.objects.get()
        self.assertEqual(reading.energy_kwh, Decimal("1.0000"))
        self.assertEqual(reading.import_batch, original_batch)
        self.assertFalse(InvoiceReadingImpact.objects.exists())
        failed = ImportLog.objects.get(filename="failed.csv")
        self.assertEqual(failed.rows_overwritten, 0)
        self.assertEqual(failed.reading_changes, [])

    def test_csv_overwrite_clears_previous_sdat_provenance(self):
        self._upload_quarters("base.csv", self._base_row())
        MeterReading.objects.update(import_source="sdatch", source_creation=datetime(2026, 1, 5, tzinfo=timezone.utc),
            source_document_id="BLOCK", source_delivery_id="DELIVERY", business_reason="E88", condition="56",
            source_product="8716867000030", source_unit="KWH", source_meter_id="OLD-ALIAS")
        response = self._upload_quarters("new.csv", self._base_row("2.0000"), overwrite_existing="true")
        self.assertEqual(response.status_code, 201)
        reading = MeterReading.objects.get()
        self.assertEqual(reading.import_source, "csv")
        self.assertIsNone(reading.source_creation)
        for name in ("source_document_id", "source_delivery_id", "business_reason", "condition", "source_product", "source_unit", "source_meter_id"):
            self.assertEqual(getattr(reading, name), "", name)

    def test_daily_overwrite_row_rollback_drops_its_evidence(self):
        invoice = self._invoice(self.alice, date(2026, 1, 1), date(2026, 1, 31))
        real = csv_importer._upsert_reading
        calls = 0

        def fail_second(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise ValueError("invalid slot")
            return real(*args, **kwargs)

        with mock.patch.object(csv_importer, "_upsert_reading", side_effect=fail_second):
            response = upload_csv(self.client, "daily.csv", b"meter_id,date,v1,v2\nCH-IMPACT-1,2026-01-04,1.0000,2.0000\n",
                format_profile="daily_15min", col_timestamp="date", col_energy_start="2", values_count="2",
                overwrite_existing="true", zev_id=self.zev_id)
        self.assertEqual(response.status_code, 400)
        self.assertIn("invalid slot", response.data["error"])
        self.assertEqual(ImportLog.objects.get().reading_changes, [])
        self.assertFalse(MeterReading.objects.exists())
        self.assertFalse(InvoiceReadingImpact.objects.filter(invoice=invoice).exists())


class CsvSdatProvenanceTests(TestCase):
    def test_identical_standard_and_daily_overwrites_preserve_entire_sdat_row(self):
        from testing.sdat import CONS_ID, build_e66, quarter_block
        from metering.importers.sdatch_importer import import_sdatch
        owner = make_user("same_csv_sdat", UserRole.USER)
        zev = create_managed_zev(name="Same CSV", owner=owner)
        point = MeteringPoint.objects.create(zev=zev, meter_id=CONS_ID, meter_type="consumption")
        client = APIClient()
        auth(client, owner)
        original = import_sdatch(SimpleUploadedFile("original.xml", build_e66([
            quarter_block(CONS_ID, "2025-06-02T22:00:00Z", 1),
        ])), zev, owner)
        self.assertEqual(original.result_status, "accepted")
        before = MeterReading.objects.values().get(metering_point=point)
        cases = (
            (f"meter_id,timestamp,energy_kwh,direction\n{CONS_ID},2025-06-02T22:00:00Z,101,in\n", {"standard_interval_minutes": 15}),
            (f"meter_id,date,v1\n{CONS_ID},2025-06-03,101\n", {
                "format_profile": "daily_15min", "col_timestamp": "date", "col_energy_start": "2", "values_count": "1"}),
        )
        for text, options in cases:
            with self.subTest(options=options):
                response = upload_csv(client, "identical.csv", text.encode(), zev_id=str(zev.pk), overwrite_existing="true", **options)
                self.assertEqual(response.status_code, 201, response.data)
                self.assertEqual(response.data["rows_imported"], 0)
                self.assertEqual(response.data["rows_overwritten"], 0)
                self.assertEqual(response.data["reading_changes"], [])
                self.assertTrue(response.data["deletable"])
                self.assertEqual(MeterReading.objects.values().get(metering_point=point), before)
        replacement = build_e66([quarter_block(CONS_ID, "2025-06-02T22:00:00Z", 1)], status="5", creation="2025-06-06T10:00:00Z")
        self.assertEqual(import_sdatch(SimpleUploadedFile("replacement.xml", replacement), zev, owner).result_status, "accepted")
