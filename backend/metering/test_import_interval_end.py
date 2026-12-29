"""Standard CSV files whose timestamps mark the end of each interval.

Spec: docs/specs/2026-03-metering-import-and-quality.md §4.1.3.
"""

import io
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import patch
from zoneinfo import ZoneInfo

import openpyxl
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from audit.models import AuditEvent
from metering.models import ImportLog, ImportSource, MeterReading, ReadingResolution
from metering.testing import detect_csv, preview_csv, upload_csv
from testing.helpers import authenticate as auth, make_user, create_managed_zev
from zev.models import MeteringPoint, MeteringPointType

ZURICH = ZoneInfo("Europe/Zurich")
UTC = timezone.utc
METER = "CH-END-1"
ORDINARY_DAY = date(2026, 1, 31)
SPRING_DAY = date(2026, 3, 29)
AUTUMN_DAY = date(2026, 10, 25)


def _utc(*args):
    return datetime(*args, tzinfo=UTC)


def _starts(day, minutes=15):
    """The day's interval starts as UTC instants."""
    start = datetime(day.year, day.month, day.day, tzinfo=ZURICH).astimezone(UTC)
    following = day + timedelta(days=1)
    end = datetime(following.year, following.month, following.day, tzinfo=ZURICH).astimezone(UTC)
    step = timedelta(minutes=minutes)
    return [start + step * slot for slot in range((end - start) // step)]


def _clock_ends(day, minutes=15):
    """What a Swiss clock shows when each interval ends."""
    step = timedelta(minutes=minutes)
    return [(start + step).astimezone(ZURICH).replace(tzinfo=None) for start in _starts(day, minutes)]


def _rows(labels, energies=None, fmt="%Y-%m-%d %H:%M"):
    energies = range(1, len(labels) + 1) if energies is None else energies
    return [
        f"{METER},{label if isinstance(label, str) else label.strftime(fmt)},{energy}"
        for label, energy in zip(labels, energies, strict=True)
    ]


class IntervalEndImportTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        owner = make_user("interval_end_owner", UserRole.USER)
        self.zev = create_managed_zev(name="End ZEV", owner=owner, zev_type="vzev", invoice_prefix="E")
        auth(self.client, owner)
        self.meter = MeteringPoint.objects.create(
            zev=self.zev, meter_id=METER, meter_type=MeteringPointType.CONSUMPTION,
        )

    def _fields(self, fields):
        return {"zev_id": str(self.zev.id), "timestamp_position": "end", **fields}

    def _content(self, rows, header="meter_id,timestamp,energy_kwh"):
        return "\n".join([header, *rows, ""]).encode()

    def _preview(self, rows, **fields):
        resp = preview_csv(self.client, "end.csv", self._content(rows), **self._fields(fields))
        self.assertEqual(resp.status_code, 200, resp.data)
        return resp.data

    def _upload(self, rows, **fields):
        resp = upload_csv(self.client, "end.csv", self._content(rows), **self._fields(fields))
        self.assertEqual(resp.status_code, 201, resp.data)
        return resp.data

    def _stored(self):
        return list(MeterReading.objects.order_by("timestamp").values_list("timestamp", "energy_kwh"))

    def _timestamps(self):
        return [timestamp for timestamp, _ in self._stored()]

    def _import_day(self, rows, day, minutes=15, **fields):
        """Preview and import a file whose energies count up from 1 through the day."""
        MeterReading.objects.all().delete()
        preview = self._preview(rows, **fields)
        self.assertEqual(preview["errors"], [])
        self.assertEqual(preview["interval_minutes"], minutes)
        result = self._upload(rows, confirmation=preview["confirmation"], **fields)
        self.assertEqual(result["errors"], [])
        starts = _starts(day, minutes)
        self.assertEqual(self._stored(), [(start, Decimal(i)) for i, start in enumerate(starts, start=1)])
        return preview, result

    # ── The reported problem ────────────────────────────────────────────────

    def test_a_day_of_end_labels_lands_on_its_own_quarter_hours(self):
        preview, _ = self._import_day(_rows(_clock_ends(ORDINARY_DAY)), ORDINARY_DAY)

        self.assertEqual(
            [datetime.fromisoformat(row["interval_start"]) for row in preview["preview_rows"]],
            _starts(ORDINARY_DAY)[:30],
        )
        self.assertEqual(preview["preview_rows"][0]["timestamp"], "2026-01-31 00:15")
        self.assertEqual(ImportLog.objects.get().timestamp_position, "end")
        for action in ("import.preview_csv", "import.upload"):
            self.assertEqual(AuditEvent.objects.get(action_type=action).metadata_json["timestamp_position"], "end")
        self.assertEqual(self.client.get("/api/v1/metering/import-logs/").data["results"][0]["timestamp_position"], "end")

    def test_start_stays_the_default(self):
        rows = _rows(_clock_ends(ORDINARY_DAY))
        for fields in ({}, {"timestamp_position": ""}, {"timestamp_position": "  "}, {"timestamp_position": "start"}):
            with self.subTest(fields=fields):
                MeterReading.objects.all().delete()
                ImportLog.objects.all().delete()
                content = self._content(rows)
                response = preview_csv(self.client, "start.csv", content, zev_id=str(self.zev.id), **fields)
                self.assertEqual(response.status_code, 200, response.data)
                preview = response.data
                upload = upload_csv(self.client, "start.csv", content, zev_id=str(self.zev.id), **fields)
                self.assertEqual(upload.status_code, 201, upload.data)
                self.assertEqual(self._timestamps()[0], _utc(2026, 1, 30, 23, 15))
                self.assertEqual(self._timestamps()[-1], _utc(2026, 1, 31, 23))
                self.assertEqual(preview["preview_rows"][0]["interval_start"], "2026-01-30T23:15:00+00:00")
                self.assertEqual(ImportLog.objects.get().timestamp_position, "start")

    def test_the_reading_ending_at_midnight_belongs_to_the_previous_month_and_year(self):
        self._upload(_rows(["2026-12-31 23:45", "2027-01-01 00:00", "2027-01-01 00:15"]))

        self.assertEqual(
            [timestamp.astimezone(ZURICH).strftime("%Y-%m-%d %H:%M") for timestamp in self._timestamps()],
            ["2026-12-31 23:30", "2026-12-31 23:45", "2027-01-01 00:00"],
        )

    # ── Clock changes ───────────────────────────────────────────────────────

    def test_clock_change_days_keep_every_interval(self):
        for day, counts in ((AUTUMN_DAY, {15: 100, 30: 50, 60: 25}), (SPRING_DAY, {15: 92, 30: 46, 60: 23})):
            for minutes, count in counts.items():
                with self.subTest(day=day, minutes=minutes):
                    labels = _clock_ends(day, minutes)
                    self.assertEqual(len(labels), count)
                    self._import_day(_rows(labels), day, minutes)

    def test_autumn_day_newest_first_keeps_100_quarter_hours(self):
        """As with start labels, file order decides which repeated label is summer time."""
        result = self._upload(_rows(_clock_ends(AUTUMN_DAY)[::-1]))
        self.assertEqual(result["errors"], [])
        self.assertEqual(self._timestamps(), _starts(AUTUMN_DAY))

    def test_descending_offset_labels_preserve_each_autumn_energy(self):
        labels = [(ts + timedelta(minutes=15)).astimezone(ZURICH).isoformat() for ts in _starts(AUTUMN_DAY)]
        self._import_day(_rows(labels)[::-1], AUTUMN_DAY)

    def _merged_autumn_rows(self):
        """A portal export that merges both passes: 96 labels each for consumption and feed-in."""
        self.meter.meter_type = MeteringPointType.BIDIRECTIONAL
        self.meter.save(update_fields=["meter_type"])
        labels = list(dict.fromkeys(_clock_ends(AUTUMN_DAY)))
        self.assertEqual(len(labels), 96)
        return [f"{row},{direction}" for row in _rows(labels) for direction in ("in", "out")]

    def _send_directions(self, send, rows, **fields):
        content = self._content(rows, "meter_id,timestamp,energy_kwh,direction")
        return send(self.client, "merged.csv", content, **self._fields(fields)).data

    def test_autumn_hour_listed_once_leaves_four_quarter_hours_absent(self):
        rows = self._merged_autumn_rows()
        for send in (preview_csv, upload_csv):
            errors = self._send_directions(send, rows)["errors"]
            self.assertEqual([error["code"] for error in errors], ["standard_interval_required"])
        self.assertFalse(MeterReading.objects.exists())

        preview = self._send_directions(preview_csv, rows, standard_interval_minutes=15)
        self.assertEqual(preview["errors"], [])
        self.assertEqual(self._send_directions(upload_csv, rows, standard_interval_minutes=15)["errors"], [])
        absent = [_utc(2026, 10, 25, 0, 45), _utc(2026, 10, 25, 1), _utc(2026, 10, 25, 1, 15), _utc(2026, 10, 25, 1, 30)]
        expected = [start for start in _starts(AUTUMN_DAY) if start not in absent]
        for direction in ("in", "out"):
            stored = MeterReading.objects.filter(direction=direction).order_by("timestamp")
            self.assertEqual(
                list(stored.values_list("timestamp", "energy_kwh")),
                [(start, Decimal(i)) for i, start in enumerate(expected, start=1)],
            )

    def test_a_repeated_three_oclock_row_is_a_duplicate(self):
        rows = self._merged_autumn_rows()
        position = next(i for i, row in enumerate(rows) if "03:00" in row)
        rows.insert(position + 2, rows[position])
        result = self._send_directions(upload_csv, rows, standard_interval_minutes=15)

        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("Duplicate reading", result["errors"][0]["error"])
        self.assertEqual(MeterReading.objects.count(), 192)
        self.assertEqual(MeterReading.objects.filter(timestamp=_utc(2026, 10, 25, 1, 45)).count(), 2)

    def test_spring_grid_with_zero_rows_for_the_missing_hour(self):
        grid = [datetime(2026, 3, 29) + timedelta(minutes=15 * slot) for slot in range(1, 97)]
        preview, result = self._import_day(_rows(grid, [*range(1, 8), 0, 0, 0, 0, *range(8, 93)]), SPRING_DAY)
        self.assertEqual(preview["rows_skipped_dst_gap"], 4)
        self.assertEqual(result["rows_skipped"], 4)

    # ── Timestamp formats ───────────────────────────────────────────────────

    def test_offsets_and_utc_are_shifted_too(self):
        expected = [_utc(2026, 10, 25, 0, 45), _utc(2026, 10, 25, 1)]
        for labels, zone in (
            (["2026-10-25T03:00+02:00", "2026-10-25T02:15+01:00"], "Europe/Zurich"),
            (["2026-10-25T01:00Z", "2026-10-25T01:15Z"], "Europe/Zurich"),
            (["2026-10-25 01:00", "2026-10-25 01:15"], "UTC"),
        ):
            with self.subTest(labels=labels):
                MeterReading.objects.all().delete()
                self._upload(_rows(labels), timestamp_timezone=zone)
                self.assertEqual(self._timestamps(), expected)

    def test_2400_ends_the_named_day(self):
        labels = [label.strftime("%d.%m.%Y %H:%M") for label in _clock_ends(ORDINARY_DAY)[:-1]] + ["31.01.2026 24:00"]
        rows = _rows(labels)
        for timestamp_format in ("%d.%m.%Y %H:%M", ""):
            with self.subTest(timestamp_format=timestamp_format):
                self._import_day(rows, ORDINARY_DAY, timestamp_format=timestamp_format)

        detected = detect_csv(self.client, "end.csv", self._content(rows[-3:])).data
        self.assertEqual(detected["settings"]["timestamp_format"], "%d.%m.%Y %H:%M")
        self.assertEqual(detected["undetected"], [])

        for label in ("31.01.2026 24:00", "2026-01-31 24:00", "2026-01-31T24:00:00"):
            start = self._preview(_rows([label]), timestamp_position="start", standard_interval_minutes=15)
            self.assertEqual(
                start["errors"][0]["error"],
                f"Invalid timestamp value '{label}'. A time of 24:00 marks the end of an interval.",
            )

    def test_midnight_normalization_preserves_dates_and_offsets(self):
        for label, fmt, expected in (
            ("31.01.24:00:00", "%d.%m.%y:%H:%M", _utc(2024, 1, 30, 22, 45)),
            ("2026-01-31T24:00+01:00", "", _utc(2026, 1, 31, 22, 45)),
            ("2026-01-31 24:00", "%Y-%m-%d %M:%H", _utc(2026, 1, 30, 23, 9)),
            ("20260131T2400", "", _utc(2026, 1, 31, 22, 45)),
            ("2026-03-29 24:00", "", _utc(2026, 3, 29, 21, 45)),
            ("2026-10-25 24:00", "", _utc(2026, 10, 25, 22, 45)),
        ):
            with self.subTest(label=label):
                MeterReading.objects.all().delete()
                rows = _rows([label])
                fields = {"standard_interval_minutes": 15, "timestamp_format": fmt}
                preview = self._preview(rows, **fields)
                self.assertEqual(preview["preview_rows"][0]["interval_start"], expected.isoformat())
                self.assertEqual(self._upload(rows, **fields)["errors"], [])
                self.assertEqual(self._timestamps(), [expected])
                for send in (self._preview, self._upload):
                    result = send(rows, timestamp_position="start", **fields)
                    if fmt:
                        self.assertEqual(result["errors"], [])
                    else:
                        self.assertEqual(result["errors"][0]["code"], "timestamp_requires_end")

    def test_invalid_midnight_labels_cannot_create_readings(self):
        for label in (
            "24:00", "2026-01-31T12:15+24:00", "2026-01-31T24:00:00.5", "2026-01-31 24:00:01",
            "2026-01-31 24:00:001", "2026-01-31 24:00 PM", "2026-03-29 02:00",
        ):
            for position in ("start", "end"):
                with self.subTest(label=label, position=position):
                    for send in (self._preview, self._upload):
                        result = send(_rows([label]), timestamp_position=position, standard_interval_minutes=15)
                        self.assertEqual(result["errors"][0]["row"], 2)
        self.assertFalse(MeterReading.objects.exists())

    def test_excel_datetimes_are_shifted(self):
        workbook = openpyxl.Workbook()
        workbook.active.append(["meter_id", "timestamp", "energy_kwh"])
        for label in (datetime(2026, 1, 31, 23, 45), datetime(2026, 2, 1)):
            workbook.active.append([METER, label, 1])
        buffer = io.BytesIO()
        workbook.save(buffer)
        response = upload_csv(self.client, "end.xlsx", buffer.getvalue(), **self._fields({}))
        self.assertEqual(response.status_code, 201, response.data)

        self.assertEqual(self._timestamps(), [_utc(2026, 1, 31, 22, 30), _utc(2026, 1, 31, 22, 45)])

    # ── Interval length ─────────────────────────────────────────────────────

    def test_gaps_need_a_selected_interval_before_anything_can_be_shifted(self):
        rows = _rows(["2026-01-31 01:00", "2026-01-31 02:00", "2026-01-31 05:00"])
        preview = self._preview(rows)
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_required")
        self.assertEqual({row["interval_start"] for row in preview["preview_rows"]}, {None})
        self.assertEqual(preview["preview_rows"][0]["directions"], ["in"])
        self.assertEqual(self._upload(rows)["rows_imported"], 0)

        self._upload(rows, standard_interval_minutes=60)
        self.assertEqual(self._timestamps(), [_utc(2026, 1, 30, 23), _utc(2026, 1, 31), _utc(2026, 1, 31, 3)])
        self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {ReadingResolution.HOURLY})

    def test_daily_steps_stay_unsupported_in_the_standard_profile(self):
        preview = self._preview(_rows(["2026-01-31 00:00", "2026-02-01 00:00"]))
        self.assertEqual(preview["errors"][0]["code"], "standard_interval_unsupported")

    # ── Stored readings ─────────────────────────────────────────────────────

    def _store(self, timestamp, energy="9", resolution=ReadingResolution.FIFTEEN_MIN):
        MeterReading.objects.create(
            metering_point=self.meter, timestamp=timestamp, direction="in", energy_kwh=Decimal(energy),
            resolution=resolution, import_source=ImportSource.CSV,
        )

    def test_duplicates_overwrite_and_change_records_use_the_interval_start(self):
        rows = _rows(["2026-02-01 00:00", "2026-02-01 00:15"])
        self._store(_utc(2026, 1, 31, 22, 45))

        preview = self._preview(rows)
        self.assertEqual([row["existing_data"] for row in preview["preview_rows"]], [True, False])
        self.assertEqual(preview["summary"]["readings_existing"], 1)
        skipped = self._upload(rows)
        self.assertEqual((skipped["rows_imported"], skipped["rows_skipped"]), (1, 1))
        self.assertIn("Duplicate reading", skipped["errors"][0]["error"])

        overwritten = self._upload(rows, overwrite_existing="true")
        self.assertEqual(overwritten["rows_overwritten"], 1)
        self.assertEqual(
            [(change["timestamp"], change["old_energy"], change["new_energy"]) for change in overwritten["reading_changes"]],
            [("2026-01-31T22:45:00+00:00", "9.0000", "1.0000")],
        )

    def test_overlap_uses_the_start_of_an_end_labelled_hour(self):
        # 10:00–11:00 Swiss time. The file's 11:30 label stands for 10:30–11:30.
        start = _utc(2026, 1, 31, 9)
        self._store(start, resolution=ReadingResolution.HOURLY)
        fields = {"standard_interval_minutes": 60, "overwrite_existing": "true"}
        for send in (self._preview, self._upload):
            result = send(_rows(["2026-01-31 11:30"]), **fields)
            self.assertEqual(result["errors"][0]["code"], "standard_interval_collision")
        self.assertEqual(self._stored(), [(start, Decimal(9))])

        result = self._upload(_rows(["2026-01-31 12:00"]), **fields)
        self.assertEqual(result["errors"], [])
        self.assertEqual(self._timestamps(), [start, start + timedelta(hours=1)])

    def test_a_different_stored_interval_is_checked_on_the_day_of_the_interval_start(self):
        self._store(_utc(2026, 1, 31, 10), resolution=ReadingResolution.HOURLY)
        rows = _rows(["2026-02-01 00:00"])
        rows.append("unknown,2026-02-01 00:00,1")
        preview = self._preview(rows, standard_interval_minutes=15)
        self.assertIsNone(preview["interval_minutes"])
        self.assertEqual([row["interval_start"] for row in preview["preview_rows"]], [None, None])
        error = self._upload(rows[:1], standard_interval_minutes=15)["errors"][0]
        self.assertEqual((error["code"], error["day"]), ("standard_interval_unmatched", "2026-01-31"))

        MeterReading.objects.all().delete()
        self._store(_utc(2026, 2, 1, 10), resolution=ReadingResolution.HOURLY)
        self.assertEqual(self._upload(_rows(["2026-02-01 00:00"]), standard_interval_minutes=15)["errors"], [])

    # ── A likely wrong choice ───────────────────────────────────────────────

    def test_preview_suggests_the_end_when_starts_would_not_fill_whole_days(self):
        ends = _clock_ends(ORDINARY_DAY) + _clock_ends(date(2026, 2, 1))
        starts = [label - timedelta(minutes=15) for label in ends]
        for labels, position, suggested in (
            (ends, "start", "end"),
            (ends, "end", None),
            (starts, "start", None),
            (starts, "end", None),
            (ends[4:], "start", None),
            (ends[:-1], "start", None),
        ):
            with self.subTest(first=labels[0], last=labels[-1], position=position):
                preview = self._preview(_rows(labels), timestamp_position=position)
                self.assertEqual(preview["errors"], [])
                self.assertEqual(preview.get("suggested_timestamp_position"), suggested)
                self.assertEqual(preview["timestamp_position"], position)

    def test_hint_requires_complete_days_in_the_selected_zone(self):
        for day in (SPRING_DAY, AUTUMN_DAY):
            preview = self._preview(_rows(_clock_ends(day)), timestamp_position="start")
            self.assertEqual(preview["suggested_timestamp_position"], "end")
        labels = _clock_ends(ORDINARY_DAY)
        for series, expected in ((labels, "end"), (labels[:2] + labels[-1:], None)):
            preview = self._preview(
                _rows(series), timestamp_position="start", timestamp_timezone="UTC", standard_interval_minutes=15,
            )
            self.assertEqual(preview["errors"], [])
            self.assertEqual(preview.get("suggested_timestamp_position"), expected)

    def test_offsets_prevent_the_suggestion(self):
        """A UTC day of start labels runs from 01:00 to 00:00 Swiss winter time."""
        rows = _rows([f"2026-01-31T{hour:02}:00Z" for hour in range(24)])
        preview = self._preview(rows, timestamp_position="start")
        self.assertEqual((preview["errors"], preview["interval_minutes"]), ([], 60))
        self.assertNotIn("suggested_timestamp_position", preview)

    def test_one_series_that_starts_at_midnight_prevents_the_suggestion(self):
        MeteringPoint.objects.create(zev=self.zev, meter_id="CH-END-2", meter_type=MeteringPointType.CONSUMPTION)
        ends = _clock_ends(ORDINARY_DAY)
        rows = _rows(ends) + [row.replace(METER, "CH-END-2") for row in _rows([ends[0] - timedelta(minutes=15), *ends])]
        self.assertIsNone(self._preview(rows, timestamp_position="start").get("suggested_timestamp_position"))

    # ── Configuration ───────────────────────────────────────────────────────

    def test_an_unknown_position_is_rejected(self):
        for request in (preview_csv, upload_csv):
            resp = request(
                self.client, "end.csv", self._content(_rows(["2026-01-31 00:15"])),
                **self._fields({"timestamp_position": "middle"}),
            )
            self.assertEqual(resp.status_code, 400)
            self.assertEqual(resp.data["error"], "timestamp_position must be one of start, end.")
        self.assertFalse(ImportLog.objects.exists())

    def test_the_daily_profile_ignores_the_position(self):
        """Its values map by position within the civil day, also under end headings."""
        for last in ("00:00", "24:00"):
            with self.subTest(last=last):
                MeterReading.objects.all().delete()
                ImportLog.objects.all().delete()
                headings = [label.strftime("%H:%M") for label in _clock_ends(ORDINARY_DAY)[:-1]] + [last]
                content = self._content(
                    [f"{METER},2026-01-31," + ",".join(str(i) for i in range(1, 97))],
                    "meter_id,date," + ",".join(headings),
                )
                detected = detect_csv(self.client, "daily.csv", content).data
                self.assertEqual(detected["undetected"], [])
                self.assertEqual(detected["settings"]["values_count"], 96)
                self.assertEqual(detected["settings"]["column_map"]["energy_start"], "00:15")
                resp = upload_csv(self.client, "daily.csv", content, **self._fields({
                    "format_profile": "daily_15min", "col_timestamp": "date", "col_energy_start": "00:15",
                }))
                self.assertEqual(resp.data["errors"], [])
                self.assertEqual(
                    self._stored(), [(start, Decimal(i)) for i, start in enumerate(_starts(ORDINARY_DAY), start=1)],
                )
                self.assertEqual(ImportLog.objects.get().timestamp_position, "")

    def test_a_failed_attempt_records_the_position(self):
        with patch("metering.importers.csv_importer._import_table_rows", side_effect=RuntimeError("boom")):
            resp = upload_csv(
                self.client, "end.csv", self._content(_rows(["2026-01-31 00:15"])), **self._fields({"standard_interval_minutes": 15}),
            )
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(ImportLog.objects.get().timestamp_position, "end")
