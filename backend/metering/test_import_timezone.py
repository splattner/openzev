"""Which zone offset-less import timestamps are read in, and the DST rules (ADR 0026).

Spec: docs/specs/2026-09-swiss-civil-time.md §6.1–6.2.
"""

import io
import os
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

import openpyxl
from django.test import SimpleTestCase, TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from metering.importers.sdatch_importer import _parse_ts_strict
from metering.models import ImportLog, MeterReading, ReadingResolution
from metering.testing import preview_csv, upload_csv
from testing.helpers import authenticate as auth, make_user, create_managed_zev
from zev.models import MeteringPoint, MeteringPointType

ZURICH = ZoneInfo("Europe/Zurich")
UTC = timezone.utc


def _utc(*args):
    return datetime(*args, tzinfo=UTC)


def _daily_row(day, values):
    return f"CH-TZ-1,{day},{','.join(values)}\n"


def _fall_back_headings(interval):
    times = [f"{minutes // 60:02}:{minutes % 60:02}" for minutes in range(0, 1440, interval)]
    first, end = 120 // interval, 180 // interval
    return times[:end] + times[first:]


class ImportTimezoneTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        owner = make_user("tz_import_owner", UserRole.USER)
        self.zev = create_managed_zev(name="TZ ZEV", owner=owner, zev_type="vzev", invoice_prefix="Z")
        auth(self.client, owner)
        self.meter = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH-TZ-1", meter_type=MeteringPointType.CONSUMPTION,
        )

    def _upload(self, csv_text, **fields):
        return upload_csv(self.client, "tz.csv", csv_text.encode(), zev_id=str(self.zev.id), **fields)

    def _timestamps(self):
        return list(MeterReading.objects.order_by("timestamp").values_list("timestamp", flat=True))

    def _daily(self, rows, values_count, *, labels=None, energy_start="2", **fields):
        labels = labels if labels is not None else (f"v{i}" for i in range(values_count))
        header = "meter_id,date," + ",".join(labels) + "\n"
        return self._upload(
            header + "".join(rows),
            format_profile="daily_15min", col_timestamp="date", col_energy_start=energy_start,
            values_count=str(values_count), **fields,
        )

    # ── Standard profile ────────────────────────────────────────────────────

    def test_csv_offsetless_default_is_zurich(self):
        resp = self._upload("meter_id,timestamp,energy_kwh\nCH-TZ-1,2026-01-15 14:00:00,1.0\n", standard_interval_minutes=15)

        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(self._timestamps(), [_utc(2026, 1, 15, 13)])
        self.assertEqual(ImportLog.objects.get().timestamp_timezone, "Europe/Zurich")

    def test_csv_utc_option_keeps_legacy_behaviour(self):
        resp = self._upload(
            "meter_id,timestamp,energy_kwh\nCH-TZ-1,2026-01-15 14:00:00,1.0\n", timestamp_timezone="UTC", standard_interval_minutes=15,
        )

        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(self._timestamps(), [_utc(2026, 1, 15, 14)])
        self.assertEqual(ImportLog.objects.get().timestamp_timezone, "UTC")

    def test_csv_offset_ignores_timezone_setting(self):
        for zone in ("Europe/Zurich", "UTC"):
            MeterReading.objects.all().delete()
            self._upload(
                "meter_id,timestamp,energy_kwh\nCH-TZ-1,2026-01-15T14:00:00+01:00,1.0\n", timestamp_timezone=zone, standard_interval_minutes=15,
            )
            self.assertEqual(self._timestamps(), [_utc(2026, 1, 15, 13)], zone)

    def test_csv_autumn_hour_imports_both_occurrences(self):
        rows = "".join(
            f"CH-TZ-1,2026-10-25 {hhmm},1.0\n"
            for hhmm in ("01:45", "02:00", "02:15", "02:00", "02:15", "03:00")
        )
        resp = self._upload("meter_id,timestamp,energy_kwh\n" + rows, standard_interval_minutes=15)

        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["rows_imported"], 6)
        self.assertEqual(self._timestamps(), [
            _utc(2026, 10, 24, 23, 45),
            _utc(2026, 10, 25, 0, 0),  # 02:00 CEST
            _utc(2026, 10, 25, 0, 15),
            _utc(2026, 10, 25, 1, 0),  # 02:00 CET
            _utc(2026, 10, 25, 1, 15),
            _utc(2026, 10, 25, 2, 0),  # 03:00 CET
        ])

    def test_signed_autumn_hour_can_change_direction_between_occurrences(self):
        self.meter.meter_type = MeteringPointType.BIDIRECTIONAL
        self.meter.save(update_fields=["meter_type"])
        resp = self._upload(
            "meter_id,timestamp,energy_kwh\nCH-TZ-1,2026-10-25 02:00,1\nCH-TZ-1,2026-10-25 02:00,-1\n"
        )
        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(self._timestamps(), [_utc(2026, 10, 25, 0), _utc(2026, 10, 25, 1)])
        self.assertEqual(list(MeterReading.objects.order_by("timestamp").values_list("direction", flat=True)), ["in", "out"])

    def test_csv_autumn_hour_is_per_direction(self):
        """An in and an out row at the same wall-clock time are one occurrence each."""
        self.meter.meter_type = MeteringPointType.BIDIRECTIONAL
        self.meter.save(update_fields=["meter_type"])
        rows = "".join(
            f"CH-TZ-1,2026-10-25 02:00,1.0,{direction}\n" for direction in ("in", "out", "in", "out")
        )
        resp = self._upload("meter_id,timestamp,energy_kwh,direction\n" + rows)

        self.assertEqual(resp.data["errors"], [])
        readings = MeterReading.objects.order_by("timestamp", "direction").values_list("timestamp", "direction")
        self.assertEqual(list(readings), [
            (_utc(2026, 10, 25, 0), "in"), (_utc(2026, 10, 25, 0), "out"),
            (_utc(2026, 10, 25, 1), "in"), (_utc(2026, 10, 25, 1), "out"),
        ])

    def test_preview_csv_autumn_hour_distinguishes_both_occurrences(self):
        two_rows = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-TZ-1,2026-10-25 02:00,1.0\n"
            b"CH-TZ-1,2026-10-25 02:00,2.0\n"
        )
        csv_bytes = two_rows + b"CH-TZ-1,2026-10-25 02:00,3.0\n"
        fresh = preview_csv(self.client, "autumn.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(fresh.status_code, 200)
        self.assertEqual(fresh.data["errors"], [])
        self.assertEqual([row["existing_data"] for row in fresh.data["preview_rows"]], [False, False, True])
        self.assertEqual(fresh.data["summary"]["readings_existing"], 1)
        self.assertEqual(fresh.data["summary"]["rows_skipped_existing"], 1)

        # Seeding only the winter (CET) instant must flag the second row, not the first.
        MeterReading.objects.create(
            metering_point=self.meter, timestamp=_utc(2026, 10, 25, 1), energy_kwh=Decimal("1.0"), direction="in",
            resolution=ReadingResolution.HOURLY,
        )
        with_winter = preview_csv(self.client, "autumn-winter.csv", two_rows, zev_id=str(self.zev.id))

        self.assertEqual(with_winter.status_code, 200)
        self.assertEqual(with_winter.data["errors"], [])
        self.assertEqual([row["existing_data"] for row in with_winter.data["preview_rows"]], [False, True])
        self.assertEqual(with_winter.data["summary"]["readings_existing"], 1)
        self.assertEqual(with_winter.data["summary"]["rows_skipped_existing"], 1)

    def test_csv_spring_hour_zero_rows_skipped_with_warning(self):
        resp = self._upload(
            "meter_id,timestamp,energy_kwh\n"
            "CH-TZ-1,2026-03-29 02:00,0\n"
            "CH-TZ-1,2026-03-29 02:15,0\n"
            "CH-TZ-1,2026-03-29 03:00,1.0\n", standard_interval_minutes=15,
        )

        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(resp.data["rows_skipped"], 2)
        self.assertEqual(self._timestamps(), [_utc(2026, 3, 29, 1)])
        self.assertIn(
            "Skipped 2 rows at 2026-03-29 02:00–02:59: that hour does not exist in Swiss time (DST start).",
            [warning["warning"] for warning in resp.data["warnings"]],
        )

    def test_csv_spring_hour_nonzero_row_errors(self):
        resp = self._upload("meter_id,timestamp,energy_kwh\nCH-TZ-1,2026-03-29 02:30,1.5\n")

        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(
            resp.data["errors"][0]["error"],
            "Timestamp 2026-03-29 02:30 does not exist in Swiss time (DST start).",
        )

    def test_preview_counts_spring_gap_rows_instead_of_reporting_errors(self):
        resp = preview_csv(
            self.client, "tz.csv",
            b"meter_id,timestamp,energy_kwh\nCH-TZ-1,2026-03-29 02:00,0\nCH-TZ-1,2026-03-29 03:00,1\n", standard_interval_minutes=15,
            zev_id=str(self.zev.id),
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["rows_skipped_dst_gap"], 1)
        self.assertEqual(resp.data["timestamp_timezone"], "Europe/Zurich")

    def test_invalid_timestamp_timezone_rejected(self):
        resp = self._upload(
            "meter_id,timestamp,energy_kwh\nCH-TZ-1,2026-01-15 14:00:00,1.0\n", timestamp_timezone="Mars/Olympus",
        )

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.data["error"], "timestamp_timezone must be one of Europe/Zurich, UTC.")

    # ── Daily profile ───────────────────────────────────────────────────────

    def test_daily_profile_starts_at_swiss_midnight(self):
        self._daily([_daily_row("2026-07-01", ["1", "2"])], 2)

        self.assertEqual(self._timestamps(), [_utc(2026, 6, 30, 22), _utc(2026, 6, 30, 22, 15)])

    def test_daily_profile_utc_option_starts_at_utc_midnight(self):
        self._daily([_daily_row("2026-07-01", ["1", "2"])], 2, timestamp_timezone="UTC")

        self.assertEqual(self._timestamps(), [_utc(2026, 7, 1), _utc(2026, 7, 1, 0, 15)])

    def test_daily_totals_use_the_declared_midnight_and_reject_extra_values(self):
        cases = (
            ("2026-07-01", "Europe/Zurich", _utc(2026, 6, 30, 22)),
            ("2026-03-29", "Europe/Zurich", _utc(2026, 3, 28, 23)),
            ("2026-10-25", "Europe/Zurich", _utc(2026, 10, 24, 22)),
            ("2026-03-29", "UTC", _utc(2026, 3, 29)),
        )
        for day, zone, midnight in cases:
            with self.subTest(day=day, zone=zone):
                fields = dict(
                    zev_id=str(self.zev.id), format_profile="daily_15min", col_timestamp="date",
                    col_energy_start="2", interval_minutes="1440", values_count="2", timestamp_timezone=zone,
                )
                for values in (["1", "0"], ["", "2"], ["1", ""]):
                    content = ("meter_id,date,total,extra\n" + _daily_row(day, values)).encode()
                    preview = preview_csv(self.client, "daily.csv", content, **fields)
                    upload = upload_csv(self.client, "daily.csv", content, **fields)
                    self.assertEqual(preview.status_code, 200)
                    self.assertEqual(upload.status_code, 201)
                    self.assertEqual(preview.data["errors"], upload.data["errors"])
                    if values[1]:
                        self.assertIn("first interval column", upload.data["errors"][0]["error"])
                        self.assertEqual(upload.data["rows_imported"], 0)
                        self.assertFalse(MeterReading.objects.exists())
                    else:
                        self.assertEqual(upload.data["errors"], [])
                        self.assertEqual(upload.data["rows_imported"], 1)
                        reading = MeterReading.objects.get()
                        self.assertEqual(reading.timestamp, midnight)
                        self.assertEqual(reading.resolution, ReadingResolution.DAILY)
                        reading.delete()

    def test_daily_profile_dst_start_accepts_92_of_96_with_empty_missing_hour(self):
        values = ["1"] * 96
        values[8:12] = ["", "", "", ""]  # 02:00–02:45, which does not exist that day
        resp = self._daily([_daily_row("2026-03-29", values)], 96)

        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["rows_imported"], 92)
        stamps = self._timestamps()
        self.assertEqual(stamps[0], _utc(2026, 3, 28, 23))
        self.assertEqual(stamps[8], _utc(2026, 3, 29, 1))  # 03:00 CEST follows 01:45 CET
        self.assertEqual(stamps[-1], _utc(2026, 3, 29, 21, 45))

    def test_daily_profile_dst_start_accepts_trailing_empty_columns(self):
        resp = self._daily([_daily_row("2026-03-29", ["1"] * 92 + [""] * 4)], 96)

        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["rows_imported"], 92)

    def test_daily_profile_dst_start_rejects_96_filled_values(self):
        resp = self._daily([_daily_row("2026-03-29", ["1"] * 96)], 96)

        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(
            resp.data["errors"][0]["error"],
            "2026-03-29 has 92 intervals in Swiss time (DST start), but the row has 96 values.",
        )

    def test_daily_profile_dst_end_requires_100(self):
        resp = self._daily([_daily_row("2026-10-25", ["1"] * 96)], 96)

        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(
            resp.data["errors"][0]["error"],
            "2026-10-25 has 100 intervals in Swiss time (DST end), but the row has 96 interval columns.",
        )

    def test_daily_profile_dst_end_imports_100_values(self):
        resp = self._daily([_daily_row("2026-10-25", ["1"] * 100)], 100)

        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["rows_imported"], 100)
        self.assertEqual(self._timestamps()[-1], _utc(2026, 10, 25, 22, 45))

    def test_daily_profile_dst_end_requires_explicit_count_for_an_october_only_export(self):
        rows = [
            _daily_row("2026-10-25", ["1"] * 100),
            _daily_row("2026-10-25", ["1"] * 96),
        ]
        response = self._daily(rows, 96)

        self.assertEqual(response.data["rows_imported"], 0)
        self.assertEqual([error["row"] for error in response.data["errors"]], [2, 3])
        self.assertIn("Set Intervals per row to the full count", response.data["errors"][0]["error"])

    def test_daily_profile_dst_end_short_row_still_fails_beside_a_long_one(self):
        # Padding must not turn a 96-slot row into a 100-slot row.
        labels = _fall_back_headings(15)
        rows = [
            _daily_row("2026-10-25", [str(i) for i in range(1, 101)] + ["comment"]),
            _daily_row("2026-10-25", ["1"] * 96),
        ]
        response = self._daily(rows, 96, labels=[*labels, "Bemerkung"])

        self.assertEqual(response.data["rows_imported"], 0)
        self.assertEqual([error["row"] for error in response.data["errors"]], [3])
        self.assertIn("Missing interval column", response.data["errors"][0]["error"])
        self.assertFalse(MeterReading.objects.exists())

    def test_headerless_fall_back_total_is_ambiguous_even_with_an_ordinary_row(self):
        content = (
            _daily_row("2026-10-24", ["1"] * 24)
            + _daily_row("2026-10-25", ["1"] * 24 + ["24"])
        )
        fields = dict(
            zev_id=str(self.zev.id), has_header=False, format_profile="daily_15min",
            col_meter_id="0", col_timestamp="1", col_energy_start="2", interval_minutes=60, values_count=24,
        )
        preview = preview_csv(self.client, "tz.csv", content.encode(), **fields)
        response = upload_csv(self.client, "tz.csv", content.encode(), **fields)

        self.assertEqual(response.data["errors"], preview.data["errors"])
        self.assertEqual(response.data["rows_imported"], 0)
        self.assertIn("Set Intervals per row to the full count", preview.data["errors"][0]["error"])
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_headerless_fall_back_accepts_an_explicit_full_count(self):
        response = self._upload(
            _daily_row("2026-10-25", ["1"] * 25), has_header=False, format_profile="daily_15min",
            col_meter_id="0", col_timestamp="1", col_energy_start="2", interval_minutes=60, values_count=25,
        )
        self.assertEqual(response.data["errors"], [])
        self.assertEqual(response.data["rows_imported"], 25)

    def test_fall_back_rejects_invalid_clock_sequences_with_either_count(self):
        hours = [f"{h:02}:00" for h in range(24)]
        wrong_orders = {
            "late duplicate": hours + ["23:00"],
            "reversed zones": hours[:2] + ["02:00 MEZ", "02:00 MESZ"] + hours[3:],
            "reversed offsets": hours[:2] + ["02:00+01:00", "02:00+02:00"] + hours[3:],
        }
        for case, labels in wrong_orders.items():
            for count in (24, 25):
                with self.subTest(case=case, count=count):
                    response = self._daily(
                        [_daily_row("2026-10-25", ["1"] * 25)], count, labels=labels, interval_minutes=60,
                    )
                    self.assertEqual(response.data["rows_imported"], 0)
                    self.assertIn("chronological order", response.data["errors"][0]["error"])

    def test_fall_back_accepts_interval_end_headings(self):
        labels = ["01:00", "02:00 MESZ", "02:00 MEZ", *(f"{h:02}:00" for h in range(3, 25))]
        response = self._daily(
            [_daily_row("2026-10-25", ["1"] * 25)], 24, labels=labels, interval_minutes=60,
        )
        self.assertEqual(response.data["errors"], [])
        self.assertEqual(response.data["rows_imported"], 25)

    def test_half_hour_ranges_follow_both_swiss_clock_changes(self):
        times = [f"{m // 60:02}:{m % 60:02}" for m in range(0, 1440, 30)]
        for day, starts in (("2026-03-29", times[:4] + times[6:]), ("2026-10-25", _fall_back_headings(30))):
            with self.subTest(day=day):
                labels = [f"{start}-{end} [kW]" for start, end in zip(starts, starts[1:] + ["24:00"])]
                response = self._daily(
                    [_daily_row(day, ["4"] * len(starts))], len(starts), labels=labels,
                    interval_minutes=30, source_unit="average_kw",
                )
                self.assertEqual(response.data["errors"], [])
                self.assertEqual(response.data["rows_imported"], len(starts))
                readings = MeterReading.objects.filter(import_batch=response.data["batch_id"])
                self.assertEqual(sum(row.energy_kwh for row in readings), 2 * len(starts))

    def test_fall_back_rejects_short_full_count_when_total_names_the_next_column(self):
        labels = [*(f"v{i}" for i in range(24)), "Tagestotal [kWh]"]
        response = self._daily(
            [_daily_row("2026-10-25", ["1"] * 24 + ["24"])], 25, labels=labels, interval_minutes=60,
        )
        self.assertEqual(response.data["rows_imported"], 0)
        self.assertIn("the row has 24 interval columns", response.data["errors"][0]["error"])

    def test_fall_back_requires_declared_total_field_to_keep_its_position(self):
        response = self._daily([
            _daily_row("2026-10-25", ["1"] * 24 + ["24"]),
            _daily_row("2026-10-25", ["1"] * 25 + [""]),
        ], 24, labels=[*_fall_back_headings(60), "Summe"], interval_minutes=60)
        self.assertEqual(response.data["rows_imported"], 0)
        self.assertEqual([error["row"] for error in response.data["errors"]], [2])
        self.assertIn("Missing trailing column", response.data["errors"][0]["error"])

    def test_ordinary_day_rejects_configured_block_overlapping_metadata(self):
        for label, fields in (("Total (kWh)", {}), ("flow", {"col_direction": "flow"})):
            with self.subTest(label=label):
                labels = ["00:00", label, "02:00"]
                response = self._daily([_daily_row("2026-10-24", ["1", "2", "3"])], 3, labels=labels,
                                       interval_minutes=60, **fields)
                self.assertEqual(response.data["rows_imported"], 0)
                self.assertIn("overlaps the configured interval columns", response.data["errors"][0]["error"])

    def test_fall_back_row_truncated_before_energy_reports_first_slot(self):
        response = self._daily(
            [_daily_row("2026-10-25", [""])], 24, labels=["unit", "note", "name", *_fall_back_headings(60)],
            interval_minutes=60, energy_start="5",
        )
        self.assertIn("(slot 1/25)", response.data["errors"][0]["error"])

    def test_xlsx_fall_back_requires_clock_headings_or_explicit_full_count(self):
        fields = dict(
            zev_id=str(self.zev.id), format_profile="daily_15min", col_timestamp="date", col_energy_start="2",
            values_count=96,
        )
        measurements = ["CH-TZ-1", date(2026, 10, 25), *([1] * 99), None, 99]

        for labels in ([f"v{i}" for i in range(100)], _fall_back_headings(15)):
            workbook = openpyxl.Workbook()
            workbook.active.append(["meter_id", "date", *labels, "Summe"])
            workbook.active.append(measurements)
            content = io.BytesIO()
            workbook.save(content)
            with self.subTest(first_label=labels[0]):
                preview = preview_csv(self.client, "tz.xlsx", content.getvalue(), **fields)
                if labels[0] == "v0":
                    self.assertIn("Set Intervals per row", preview.data["errors"][0]["error"])
                    response = upload_csv(self.client, "tz.xlsx", content.getvalue(), **{**fields, "values_count": 100})
                else:
                    self.assertEqual(preview.data["errors"], [])
                    response = upload_csv(self.client, "tz.xlsx", content.getvalue(), **fields)
                # A declared empty worksheet cell is a missing reading.
                self.assertEqual(response.data["errors"], [])
                self.assertEqual(response.data["rows_imported"], 99)
                self.assertEqual(self._timestamps()[-1], _utc(2026, 10, 25, 22, 30))
                MeterReading.objects.all().delete()

    def test_daily_profile_100_columns_on_an_ordinary_day_drops_trailing_empties(self):
        resp = self._daily([_daily_row("2026-06-01", ["1"] * 96 + [""] * 4)], 100)

        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["rows_imported"], 96)

    def test_daily_profile_existing_check_uses_the_civil_day(self):
        MeterReading.objects.create(
            metering_point=self.meter, timestamp=_utc(2026, 6, 30, 22), energy_kwh=Decimal("1"), direction="in",
        )
        resp = preview_csv(
            self.client, "tz.csv", b"meter_id,date,v0\nCH-TZ-1,2026-07-01,1\n",
            zev_id=str(self.zev.id), format_profile="daily_15min", col_timestamp="date",
            col_energy_start="2", values_count="1",
        )

        self.assertEqual(resp.data["summary"]["readings_existing"], 1)
        self.assertEqual(resp.data["preview_rows"][0]["timestamp"], "2026-07-01")


class SdatTimestampTests(SimpleTestCase):
    def test_sdat_offsetless_timestamp_is_rejected(self):
        # Offset-less timestamps are rejected, never reinterpreted as wall-clock time.
        previous = os.environ.get("TZ")
        os.environ["TZ"] = "America/New_York"
        time.tzset()
        try:
            with self.assertRaises(ValueError):
                _parse_ts_strict("2026-01-15T14:00:00")
        finally:
            if previous is None:
                os.environ.pop("TZ", None)
            else:
                os.environ["TZ"] = previous
            time.tzset()

    def test_sdat_offsets_are_kept(self):
        self.assertEqual(_parse_ts_strict("2026-07-01T00:00:00+02:00"), _utc(2026, 6, 30, 22))
        self.assertEqual(_parse_ts_strict("2026-07-01T00:00:00Z"), _utc(2026, 7, 1))
        self.assertEqual(date(2026, 7, 1), _parse_ts_strict("2026-07-01T00:00:00+02:00").astimezone(ZURICH).date())
