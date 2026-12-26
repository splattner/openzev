"""Pin CSV and Excel import behavior for daily quarter-hour profiles.

Keep separate cases for trailing and internal blank rows, row numbers
across blanks, and missing versus empty cells.
"""

import io
from datetime import datetime, timezone
from decimal import Decimal
from itertools import product
from uuid import uuid4
from zoneinfo import ZoneInfo

import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import User, UserRole
from metering.models import MeterReading
from metering.testing import preview_csv, upload_csv
from testing.helpers import authenticate as auth, create_managed_zev
from zev.models import MeteringPoint, MeteringPointType

ZURICH = ZoneInfo("Europe/Zurich")

XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class CsvImportCharacterizationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = User.objects.create_user(
            username="charact_owner", password="pass1234", role=UserRole.USER
        )
        self.zev = create_managed_zev(
            name="Characterization ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="X"
        )
        auth(self.client, self.owner)
        self.metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_id="CH-IMPORT-1", meter_type=MeteringPointType.CONSUMPTION
        )
        # A purely numeric meter id, to pin pandas' dtype inference.
        self.numeric_metering_point = MeteringPoint.objects.create(
            zev=self.zev, meter_id="1234", meter_type=MeteringPointType.CONSUMPTION
        )

    # ── helpers ──────────────────────────────────────────────────────────────

    def _upload_quarters(self, name, data, **fields):
        return upload_csv(self.client, name, data, zev_id=str(self.zev.id), standard_interval_minutes=15, **fields)

    @staticmethod
    def _xlsx_bytes(rows, *, extra_sheet_rows=None, active_index=0):
        """Build a workbook in memory. Data goes on the FIRST sheet."""
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "First"
        for row in rows:
            ws.append(row)
        if extra_sheet_rows is not None:
            second = wb.create_sheet("Second")
            for row in extra_sheet_rows:
                second.append(row)
        wb.active = active_index
        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def _upload_xlsx(self, name, rows, *, extra_sheet_rows=None, active_index=0, **fields):
        fields.setdefault("zev_id", str(self.zev.id))
        upload = SimpleUploadedFile(
            name,
            self._xlsx_bytes(rows, extra_sheet_rows=extra_sheet_rows, active_index=active_index),
            content_type=XLSX_CONTENT_TYPE,
        )
        return self.client.post(
            "/api/v1/metering/import/csv/", {"file": upload, **fields}, format="multipart"
        )

    def _preview_xlsx(self, name, rows, **fields):
        fields.setdefault("zev_id", str(self.zev.id))
        upload = SimpleUploadedFile(name, self._xlsx_bytes(rows), content_type=XLSX_CONTENT_TYPE)
        return self.client.post(
            "/api/v1/metering/import/preview-csv/", {"file": upload, **fields}, format="multipart"
        )

    def _timestamps(self, metering_point=None):
        qs = MeterReading.objects.filter(metering_point=metering_point or self.metering_point)
        return list(qs.order_by("timestamp").values_list("timestamp", flat=True))

    def test_direction_must_fit_the_meter_in_both_profiles(self):
        MeteringPoint.objects.create(zev=self.zev, meter_id="PV", meter_type=MeteringPointType.PRODUCTION)
        MeteringPoint.objects.create(zev=self.zev, meter_id="BOTH", meter_type=MeteringPointType.BIDIRECTIONAL)
        for profile, extension in product(("standard", "daily_15min"), ("csv", "xlsx")):
            with self.subTest(profile=profile, extension=extension):
                day = "2026-01-01" if extension == "csv" else "2026-01-02"
                daily = profile == "daily_15min"
                timestamp = day if daily else f"{day} 12:00"
                # Standard reads energy_kwh only. Daily must also reject the leading zero.
                rows = [
                    ["meter_id", "timestamp", "direction", "first", "energy_kwh"],
                    ["CH-IMPORT-1", timestamp, "out", 0, -6],
                    ["PV", timestamp, "1.29.0", 0, 6],
                    ["CH-IMPORT-1", timestamp, "out", 0, 0],
                    ["PV", timestamp, "in", 0, 0],
                    ["BOTH", timestamp, "in", 0, 10],
                    ["BOTH", timestamp, "2.29.0", 0, 4],
                    ["CH-IMPORT-1", timestamp, "in", 0, 3],
                ]
                fields = (dict(format_profile=profile, col_energy_start="first", values_count=2)
                          if daily else dict(standard_interval_minutes=15))
                if extension == "xlsx":
                    preview = self._preview_xlsx("flow.xlsx", rows, **fields)
                    upload = self._upload_xlsx("flow.xlsx", rows, **fields)
                else:
                    data = "\n".join(",".join(map(str, row)) for row in rows).encode()
                    preview = preview_csv(self.client, "flow.csv", data, zev_id=str(self.zev.id), **fields)
                    upload = upload_csv(self.client, "flow.csv", data, zev_id=str(self.zev.id), **fields)

                errors = preview.data["errors"]
                self.assertEqual(upload.data["errors"], errors)
                self.assertEqual([(e["row"], e["meter_id"]) for e in errors], [(2, "CH-IMPORT-1"), (3, "PV")])
                for error in errors:
                    self.assertIn("direction column", error["error"])
                    self.assertIn("meter type", error["error"])
                self.assertEqual(upload.data["rows_skipped"], 4)
                readings = MeterReading.objects.filter(import_batch=upload.data["batch_id"])
                expected = [("BOTH", "in", 10), ("BOTH", "out", 4), ("CH-IMPORT-1", "in", 3)]
                if daily:
                    expected += [(meter, direction, 0) for meter, direction, _ in expected]
                self.assertEqual(upload.data["rows_imported"], len(expected))
                self.assertCountEqual(
                    readings.values_list("metering_point__meter_id", "direction", "energy_kwh"), expected,
                )

    def test_only_exact_zero_is_silent_and_mismatches_never_overwrite(self):
        batch = uuid4()
        legacy = MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=datetime(2026, 1, 1, tzinfo=ZURICH),
            direction="out", energy_kwh=5, import_batch=batch,
        )
        data = (
            b"meter_id,timestamp,direction,energy_kwh\n"
            b"CH-IMPORT-1,2026-01-01,out,0\n"
            b"CH-IMPORT-1,2026-01-01,out,0.00004\n"
            b"CH-IMPORT-1,2026-01-01,out,-0.00004\n"
        )
        for fields in (
            dict(standard_interval_minutes=15),
            dict(format_profile="daily_15min", col_energy_start="energy_kwh", values_count=1),
        ):
            with self.subTest(fields=fields):
                options = dict(zev_id=str(self.zev.id), overwrite_existing="true", **fields)
                preview = preview_csv(self.client, "legacy.csv", data, **options)
                upload = upload_csv(self.client, "legacy.csv", data, **options)
                self.assertEqual(preview.data["summary"]["readings_existing"], 0)
                self.assertEqual(upload.data["rows_skipped"], 3)
                legacy.refresh_from_db()
                self.assertEqual((legacy.energy_kwh, legacy.import_batch), (5, batch))
                self.assertEqual(upload.data["errors"], preview.data["errors"])
                self.assertEqual([e["row"] for e in upload.data["errors"]], [3, 4])

    # ── A. Excel ─────────────────────────────────────────────────────────────

    def test_xlsx_reads_first_sheet_not_the_active_sheet(self):
        """pandas uses sheet_name=0. openpyxl's wb.active is whatever tab was
        selected on save, so a reimplementation must use worksheets[0]."""
        resp = self._upload_xlsx(
            "sheets.xlsx",
            [
                ["meter_id", "timestamp", "energy_kwh"],
                ["CH-IMPORT-1", "2026-02-01T00:00:00Z", "1.5"],
            ],
            extra_sheet_rows=[["meter_id", "timestamp", "energy_kwh"], ["CH-IMPORT-1", "bogus", "9"]],
            active_index=1, standard_interval_minutes=15,
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 2, 1, 0, 0, tzinfo=timezone.utc)]
        )

    def test_xlsx_native_datetime_cell_is_read_as_swiss_time(self):
        resp = self._upload_xlsx(
            "dt.xlsx",
            [
                ["meter_id", "timestamp", "energy_kwh"],
                ["CH-IMPORT-1", datetime(2026, 2, 2, 5, 30), "2.5"],
            ],
            standard_interval_minutes=15,
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 2, 2, 5, 30, tzinfo=ZURICH)]
        )

    def test_xlsx_trailing_empty_rows_are_excluded_from_rows_total(self):
        resp = self._preview_xlsx(
            "trailing.xlsx",
            [
                ["meter_id", "timestamp", "energy_kwh"],
                ["CH-IMPORT-1", "2026-02-03T00:00:00Z", "1.0"],
                [None, None, None],
                [None, None, None],
            ],
        )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["rows_total"], 1)

    def test_xlsx_mid_file_empty_row_is_counted_and_skipped(self):
        """pandas trims trailing blank rows but keeps mid-file ones."""
        resp = self._upload_xlsx(
            "midblank.xlsx",
            [
                ["meter_id", "timestamp", "energy_kwh"],
                ["CH-IMPORT-1", "2026-02-04T00:00:00Z", "1.0"],
                [None, None, None],
                ["CH-IMPORT-1", "2026-02-04T00:15:00Z", "2.0"],
            ],
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 2)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Missing meter_id" in err["error"] for err in resp.data["errors"]))

    def test_xlsx_blank_interval_cell_is_skipped_not_zero(self):
        resp = self._upload_xlsx(
            "daily.xlsx",
            [
                ["meter_id", "date", "v1", "v2"],
                ["CH-IMPORT-1", "2026-02-06", 1.0, None],
            ],
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="2",
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 2, 6, 0, 0, tzinfo=ZURICH)]
        )

    def test_daily_preview_counts_only_fitted_slots_on_dst_start(self):
        self.metering_point.meter_type = MeteringPointType.BIDIRECTIONAL
        self.metering_point.save(update_fields=["meter_type"])
        after_gap = datetime(2026, 3, 29, 1, tzinfo=timezone.utc)  # 03:00 in Zurich
        MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=after_gap, energy_kwh=Decimal("5"), direction="in",
        )
        # Zero placeholders imply IN for the day hint. Every fitted slot is OUT.
        values = [-1] * 8 + [0] * 4 + [-2] * 84
        rows = [["CH-IMPORT-1", datetime(2026, 3, 29), *values]]
        fields = dict(
            format_profile="daily_15min", has_header="false",
            col_meter_id="0", col_timestamp="1", col_energy_start="2",
        )

        preview = self._preview_xlsx("spring.xlsx", rows, **fields)
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data["errors"], [])
        self.assertEqual(preview.data["preview_rows"][0]["directions"], ["in", "out"])
        self.assertTrue(preview.data["preview_rows"][0]["existing_data"])
        self.assertEqual(preview.data["summary"]["readings_existing"], 0)

        upload = self._upload_xlsx("spring.xlsx", rows, **fields)
        self.assertEqual(upload.status_code, 201)
        self.assertEqual(upload.data["errors"], [])
        self.assertEqual(upload.data["rows_imported"], 92)
        self.assertEqual(MeterReading.objects.filter(direction="out").count(), 92)
        self.assertEqual(MeterReading.objects.get(timestamp=after_gap, direction="out").energy_kwh, Decimal("2"))
        replay = self._preview_xlsx("spring.xlsx", rows, **fields)
        self.assertEqual(replay.data["summary"]["readings_existing"], 92)
        self.assertEqual(replay.data["summary"]["rows_skipped_existing"], 1)

    def test_xlsx_text_date_cell_with_timestamp_format(self):
        resp = self._upload_xlsx(
            "textdate.xlsx",
            [
                ["meter_id", "date", "v1"],
                ["CH-IMPORT-1", "07.02.2026", 1.0],
            ],
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1",
            timestamp_format="%d.%m.%Y",
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 2, 7, 0, 0, tzinfo=ZURICH)]
        )

    # ── B. timestamp_format: the actual production path ──────────────────────

    def test_daily_profile_with_frontend_default_settings(self):
        """The highest-value test here: this is what the UI actually sends.

        Defaults from ImportsPage.tsx — headerless, semicolon-delimited,
        daily_15min, '%d.%m.%Y', meter_id at 0, date at 3, values from 4.
        """
        csv_bytes = b"CH-IMPORT-1;meta;meta;07.03.2026;1,0;2,0;3,0;4,0\n"

        resp = upload_csv(self.client,
            "production.csv",
            csv_bytes,
            has_header="false",
            delimiter=";",
            format_profile="daily_15min",
            timestamp_format="%d.%m.%Y",
            col_meter_id="0",
            col_timestamp="3",
            col_energy_start="4",
            values_count="4", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 4)
        self.assertEqual(
            self._timestamps(),
            [
                datetime(2026, 3, 7, 0, 0, tzinfo=ZURICH),
                datetime(2026, 3, 7, 0, 15, tzinfo=ZURICH),
                datetime(2026, 3, 7, 0, 30, tzinfo=ZURICH),
                datetime(2026, 3, 7, 0, 45, tzinfo=ZURICH),
            ],
        )
        energies = list(
            MeterReading.objects.filter(metering_point=self.metering_point)
            .order_by("timestamp")
            .values_list("energy_kwh", flat=True)
        )
        self.assertEqual(
            energies,
            [Decimal("1.0000"), Decimal("2.0000"), Decimal("3.0000"), Decimal("4.0000")],
        )

    def test_standard_profile_with_timestamp_format_reads_swiss_time(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,08.03.2026 13:45,1.5000\n"
        )

        resp = self._upload_quarters("fmt.csv", csv_bytes, timestamp_format="%d.%m.%Y %H:%M")

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 3, 8, 13, 45, tzinfo=ZURICH)]
        )

    def test_timestamp_format_mismatch_is_skipped_not_a_server_error(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-03-09T00:00:00Z,1.5000\n"
        )

        resp = upload_csv(self.client, "mismatch.csv", csv_bytes, timestamp_format="%d.%m.%Y", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertEqual(MeterReading.objects.count(), 0)

    # ── C. Date parsing without an explicit format ───────────────────────────

    def _daily_date_upload(self, name, raw_date):
        return upload_csv(self.client,
            name,
            b"meter_id,date,v1\nCH-IMPORT-1," + raw_date + b",1.0000\n",
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="1", zev_id=str(self.zev.id))

    def test_daily_profile_parses_dotted_date_day_first(self):
        resp = self._daily_date_upload("dotted.csv", b"07.04.2026")

        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 4, 7, 0, 0, tzinfo=ZURICH)]
        )

    def test_daily_profile_parses_slashed_date_day_first(self):
        resp = self._daily_date_upload("slashed.csv", b"07/04/2026")

        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 4, 7, 0, 0, tzinfo=ZURICH)]
        )

    def test_preview_daily_profile_falls_back_to_raw_string_for_unparsable_date(self):
        resp = preview_csv(self.client,
            "unparsable.csv",
            b"meter_id,date,v1\nCH-IMPORT-1,not-a-date,1.0000\n",
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["preview_rows"][0]["timestamp"], "not-a-date")

    # ── D. Standard timestamps ───────────────────────────────────────────────

    def test_naive_timestamp_is_read_as_swiss_time(self):
        resp = self._upload_quarters(
            "naive.csv",
            b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-05-01 05:00:00,1.0000\n")

        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 5, 1, 5, 0, tzinfo=ZURICH)]
        )

    def test_date_only_timestamp_becomes_swiss_midnight(self):
        resp = self._upload_quarters(
            "dateonly.csv",
            b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-05-02,1.0000\n")

        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 5, 2, 0, 0, tzinfo=ZURICH)]
        )

    def test_unparsable_timestamp_is_skipped_and_reported(self):
        resp = upload_csv(self.client,
            "badts.csv",
            b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,definitely-not-a-date,1.0000\n", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertEqual(MeterReading.objects.count(), 0)

    # ── E. Table shape ──────────────────────────────────────────────────────

    def test_blank_line_is_skipped_and_row_numbers_compact_over_it(self):
        """pandas' skip_blank_lines also compacts the index, so the row *after*
        a blank line is numbered as if the blank had never existed. A rewrite
        must not "fix" this numbering or the reported rows drift."""
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-06-01T00:00:00Z,1.0000\n"
            b"\n"
            b"CH-UNKNOWN,2026-06-02T00:00:00Z,2.0000\n"
        )

        resp = self._upload_quarters("blankline.csv", csv_bytes)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_total"], 2)
        self.assertEqual(resp.data["rows_imported"], 1)
        not_found = [err for err in resp.data["errors"] if "not found" in err["error"]]
        self.assertEqual(len(not_found), 1)
        self.assertEqual(not_found[0]["row"], 3)

    def test_short_row_is_padded_to_header_width(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-06-03T00:00:00Z\n"
        )

        resp = upload_csv(self.client, "short.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertTrue(any("Missing numeric value" in err["error"] for err in resp.data["errors"]))

    def test_bom_prefixed_header_still_resolves_by_name(self):
        csv_bytes = (
            b"\xef\xbb\xbfmeter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-06-04T00:00:00Z,1.0000\n"
        )

        resp = self._upload_quarters("bom.csv", csv_bytes)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)

    def test_quoted_field_containing_the_delimiter_is_not_split(self):
        csv_bytes = (
            b'meter_id,timestamp,energy_kwh,note\n'
            b'CH-IMPORT-1,2026-06-05T00:00:00Z,1.0000,"a,b"\n'
        )

        resp = self._upload_quarters("quoted.csv", csv_bytes)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)

    def test_column_index_out_of_range_reports_the_range(self):
        resp = upload_csv(self.client,
            "oor.csv",
            b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-06-06T00:00:00Z,1.0000\n",
            col_meter_id="99", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(
            any(
                "Column index 99 is out of range (0..2)." in err["error"]
                for err in resp.data["errors"]
            ),
            resp.data["errors"],
        )

    def test_unknown_column_name_is_reported_by_name(self):
        resp = upload_csv(self.client,
            "unknown.csv",
            b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-06-07T00:00:00Z,1.0000\n",
            col_meter_id="nope", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(
            any("Column 'nope' not found." in err["error"] for err in resp.data["errors"]),
            resp.data["errors"],
        )

    def test_daily_profile_truncated_row_reports_one_error_and_one_skip(self):
        # A truncated daily row writes nothing: one error, one skip, no
        # partial day of readings.
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-06-08,1.0000,2.0000\n"

        resp = upload_csv(self.client,
            "shortslots.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="4", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        missing_slots = [
            err for err in resp.data["errors"] if "Missing interval column" in err["error"]
        ]
        self.assertEqual(len(missing_slots), 1)
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_daily_profile_invalid_slot_writes_nothing(self):
        csv_bytes = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-06-09,1.0000,not-a-number\n"

        resp = upload_csv(self.client,
            "badslot.csv",
            csv_bytes,
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="2", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_daily_row_errors_preserve_preview_hints_and_import_validation_order(self):
        self.metering_point.meter_type = MeteringPointType.BIDIRECTIONAL
        self.metering_point.save(update_fields=["meter_type"])
        MeterReading.objects.create(
            metering_point=self.metering_point, timestamp=datetime(2026, 6, 9, 0, 15, tzinfo=ZURICH),
            energy_kwh=Decimal("3"), direction="out",
        )
        contents = (
            b"meter_id,date,direction,v1,v2\n"
            b"CH-IMPORT-1,2026-06-09,,bad,-3\n"
            b"CH-IMPORT-1,2026-06-09,invalid,bad,-3\n"
            b"CH-IMPORT-1,2026-06-09,invalid,,\n"
            b"UNKNOWN,2026-06-09,,bad,-3\n"
        )
        fields = dict(
            format_profile="daily_15min", col_timestamp="date", col_energy_start="v1",
            values_count="2", overwrite_existing="true", zev_id=str(self.zev.id),
        )
        preview = preview_csv(self.client, "errors.csv", contents, **fields)
        upload = upload_csv(self.client, "errors.csv", contents, **fields)

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(upload.status_code, 201)
        known_errors = [
            {"row": 2, "meter_id": "CH-IMPORT-1", "error": "Invalid numeric value 'bad'"},
            {"row": 3, "meter_id": "CH-IMPORT-1", "error": "Invalid numeric value 'bad'"},
            {"row": 4, "meter_id": "CH-IMPORT-1", "error": "Row contains no interval values."},
        ]
        self.assertEqual(preview.data["errors"], [
            *known_errors, {"row": 5, "meter_id": "UNKNOWN", "error": "Invalid numeric value 'bad'"},
        ])
        self.assertEqual(upload.data["errors"], [
            *known_errors,
            {"row": 5, "meter_id": "UNKNOWN", "error": "Metering point 'UNKNOWN' not found or not accessible."},
        ])
        self.assertEqual(
            [(row["directions"], row["existing_data"]) for row in preview.data["preview_rows"]],
            [(["out"], True), ([], False), ([], False), (["in"], False)],
        )
        self.assertEqual(preview.data["summary"]["readings_existing"], 0)
        self.assertEqual(upload.data["rows_skipped"], 4)
        self.assertEqual(upload.data["rows_imported"], 0)
        self.assertEqual(upload.data["reading_changes"], [])

    def test_daily_date_window_overflow_skips_only_invalid_rows(self):
        contents = (
            b"meter_id,date,v1\n"
            b"CH-IMPORT-1,2026-06-09,1\n"
            b"CH-IMPORT-1,0001-01-01,2\n"
            b"CH-IMPORT-1,9999-12-31,3\n"
        )
        fields = dict(
            format_profile="daily_15min", col_timestamp="date", col_energy_start="v1",
            values_count="1", zev_id=str(self.zev.id),
        )
        preview = preview_csv(self.client, "dates.csv", contents, **fields)
        upload = upload_csv(self.client, "dates.csv", contents, **fields)

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(upload.status_code, 201)
        self.assertEqual(preview.data["errors"], [
            {"row": 3, "meter_id": "CH-IMPORT-1", "error": "Date '0001-01-01' is out of range for a daily profile."},
            {"row": 4, "meter_id": "CH-IMPORT-1", "error": "Date '9999-12-31' is out of range for a daily profile."},
        ])
        self.assertEqual(upload.data["errors"], preview.data["errors"])
        self.assertEqual(upload.data["rows_skipped"], 2)
        self.assertEqual(upload.data["rows_imported"], 1)
        self.assertEqual(self._timestamps(), [datetime(2026, 6, 9, tzinfo=ZURICH)])

    def test_daily_slot_overflow_skips_only_invalid_rows(self):
        blanks = b"," * 199
        contents = (
            b"meter_id,date," + b",".join(b"v%d" % i for i in range(1, 201)) + b"\n"
            b"CH-IMPORT-1,2026-06-09,1" + blanks + b"\n"
            b"CH-IMPORT-1,9999-12-30" + blanks + b",2\n"
        )
        fields = dict(
            format_profile="daily_15min", col_timestamp="date", col_energy_start="v1",
            values_count="200", timestamp_timezone="UTC", zev_id=str(self.zev.id),
        )
        preview = preview_csv(self.client, "slots.csv", contents, **fields)
        upload = upload_csv(self.client, "slots.csv", contents, **fields)

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(upload.status_code, 201)
        self.assertEqual(preview.data["errors"], [
            {"row": 3, "meter_id": "CH-IMPORT-1", "error": "Date '9999-12-30' is out of range for a daily profile."},
        ])
        self.assertEqual(upload.data["errors"], preview.data["errors"])
        self.assertEqual(upload.data["rows_skipped"], 1)
        self.assertEqual(upload.data["rows_imported"], 1)

    def test_daily_profile_duplicate_slot_writes_nothing(self):
        first = b"meter_id,date,v1,v2\nCH-IMPORT-1,2026-06-10,1.0000,2.0000\n"
        fields = dict(
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2",
            values_count="2",
            zev_id=str(self.zev.id),
        )
        resp = upload_csv(self.client, "daily-first.csv", first, **fields)
        self.assertEqual(resp.data["rows_imported"], 2)

        resp = upload_csv(self.client, "daily-dupe.csv", first, **fields)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Duplicate reading" in err["error"] for err in resp.data["errors"]))
        self.assertEqual(MeterReading.objects.count(), 2)

    def test_xlsx_native_datetime_cell_with_timestamp_format(self):
        resp = self._upload_xlsx(
            "dt-format.xlsx",
            [
                ["meter_id", "timestamp", "energy_kwh"],
                ["CH-IMPORT-1", datetime(2026, 2, 2, 5, 30), "2.5"],
            ],
            standard_interval_minutes=15,
            timestamp_format="%d.%m.%Y",
        )

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            self._timestamps(), [datetime(2026, 2, 2, 5, 30, tzinfo=ZURICH)]
        )

    def test_xlsx_native_date_cell_with_timestamp_format_for_daily_profile(self):
        rows = [
            ["meter_id", "date", "v1", "v2", "v3"],
            ["CH-IMPORT-1", datetime(2026, 2, 7, 14, 0), 1.0, None, 2.5],
        ]
        fields = dict(
            format_profile="daily_15min", col_timestamp="date", col_energy_start="2",
            interval_minutes="60", values_count="3", timestamp_format="%d.%m.%Y",
        )
        preview = self._preview_xlsx("daily-dt.xlsx", rows, **fields)
        self.assertEqual(preview.data["errors"], [])
        self.assertEqual(preview.data["preview_rows"][0]["timestamp"], "2026-02-07")

        upload = self._upload_xlsx("daily-dt.xlsx", rows, **fields)
        self.assertEqual(upload.status_code, 201)
        self.assertEqual(upload.data["errors"], [])
        self.assertEqual(
            self._timestamps(),
            [
                datetime(2026, 2, 7, 0, 0, tzinfo=ZURICH),
                datetime(2026, 2, 7, 2, 0, tzinfo=ZURICH),
            ],
        )
        self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {"hourly"})

    def test_daily_upload_uses_current_meter_type_after_preview(self):
        contents = b"meter_id,date,v1\nCH-IMPORT-1,2026-02-07,1\n"
        fields = dict(
            format_profile="daily_15min", col_timestamp="date", col_energy_start="v1",
            values_count="1", zev_id=str(self.zev.id),
        )
        preview = preview_csv(self.client, "meter-type.csv", contents, **fields)
        self.assertEqual(preview.data["preview_rows"][0]["directions"], ["in"])

        self.metering_point.meter_type = MeteringPointType.PRODUCTION
        self.metering_point.save(update_fields=["meter_type"])
        upload = upload_csv(self.client, "meter-type.csv", contents, **fields)

        self.assertEqual(upload.status_code, 201)
        self.assertEqual(MeterReading.objects.get().direction, "out")

    def test_overwrite_repeated_slots_compare_against_current_values(self):
        cases = (
            ("timestamp,energy_kwh", "2026-02-07T00:00:00Z", datetime(2026, 2, 7, tzinfo=timezone.utc), {"standard_interval_minutes": 15}),
            ("date,v1", "2026-02-08", datetime(2026, 2, 8, tzinfo=timezone.utc), {
                "format_profile": "daily_15min", "col_timestamp": "date",
                "col_energy_start": "v1", "values_count": "1",
            }),
        )
        for columns, timestamp, slot, options in cases:
            with self.subTest(columns=columns):
                header = f"meter_id,{columns}\n"
                first = f"CH-IMPORT-1,{timestamp},1\n"
                payload = (header + first + "".join(
                    f"CH-IMPORT-1,{timestamp},{value}\n" for value in (2, 2, 3)
                )).encode()
                fields = dict(zev_id=str(self.zev.id), timestamp_timezone="UTC", **options)
                preview = preview_csv(self.client, "repeat.csv", payload, overwrite_existing="true", **fields)
                self.assertEqual(preview.status_code, 200, preview.data)
                self.assertEqual(preview.data["summary"]["readings_existing"], 3)
                self.assertEqual(preview.data["summary"]["rows_skipped_existing"], 0)
                self.assertEqual([row["existing_data"] for row in preview.data["preview_rows"]],
                                 [False, True, True, True])

                seeded = upload_csv(self.client, "seed.csv", (header + first).encode(), **fields)
                self.assertEqual(seeded.status_code, 201, seeded.data)
                result = upload_csv(self.client, "repeat.csv", payload, overwrite_existing="true", **fields)

                self.assertEqual(result.status_code, 201, result.data)
                self.assertEqual(result.data["rows_imported"], 2)
                self.assertEqual(result.data["rows_overwritten"], 2)
                self.assertEqual(result.data["rows_skipped"], 2)
                self.assertEqual(result.data["errors"], [])
                self.assertEqual([
                    (change["kind"], change["old_energy"], change["new_energy"])
                    for change in result.data["reading_changes"]
                ], [("value", "1.0000", "2.0000"), ("value", "2.0000", "3.0000")])
                reading = MeterReading.objects.get(
                    metering_point__meter_id="CH-IMPORT-1", timestamp=slot, direction="in",
                )
                self.assertEqual(reading.energy_kwh, Decimal("3"))

    def test_csv_errors_carry_meter_id(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-MISSING,2026-07-10T00:00:00Z,1.0000\n"
            b"CH-IMPORT-1,2026-07-10T00:00:00Z,not-a-number\n"
        )

        resp = upload_csv(self.client, "meter-id.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        by_row = {err["row"]: err for err in resp.data["errors"]}
        self.assertEqual(by_row[2].get("meter_id"), "CH-MISSING")
        self.assertEqual(by_row[3].get("meter_id"), "CH-IMPORT-1")

    # ── F. Value coercion — where the latent bugs live ───────────────────────

    def test_numeric_meter_id_column_matches_the_metering_point(self):
        """An all-numeric column infers int64, whose str() is '1234'."""
        csv_bytes = b"meter_id,timestamp,energy_kwh\n1234,2026-07-01T00:00:00Z,1.0000\n"

        resp = self._upload_quarters("numeric.csv", csv_bytes)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            MeterReading.objects.filter(metering_point=self.numeric_metering_point).count(), 1
        )

    def test_numeric_meter_id_column_with_a_blank_row_still_matches(self):
        """Regression test for a bug pandas caused.

        Under pandas a single empty cell forced the column to float64, so the
        valid meter id 1234 stringified to '1234.0' and lookup failed with a
        misleading "not found" — silently dropping a good row. Reading cells as
        text keeps the id intact.
        """
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"1234,2026-07-02T00:00:00Z,1.0000\n"
            b",2026-07-02T00:15:00Z,2.0000\n"
        )

        resp = self._upload_quarters("numeric-blank.csv", csv_bytes)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(
            MeterReading.objects.filter(metering_point=self.numeric_metering_point).count(), 1
        )

    def test_literal_nan_energy_value_is_rejected(self):
        """Asserts the outcome, not the message: pandas coerces the text 'nan'
        to a real NaN today, but Decimal('nan') is a *valid* Decimal, so a
        pandas-free implementation must reject non-finite values explicitly or
        NaN reaches the database."""
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-07-03T00:00:00Z,nan\n"

        resp = upload_csv(self.client, "nan.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_literal_infinite_energy_value_is_rejected(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-07-04T00:00:00Z,inf\n"

        resp = upload_csv(self.client, "inf.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_four_decimal_energy_is_preserved_exactly(self):
        csv_bytes = b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-07-05T00:00:00Z,1.2345\n"

        resp = self._upload_quarters("decimals.csv", csv_bytes)

        self.assertEqual(resp.data["rows_imported"], 1)
        reading = MeterReading.objects.get(metering_point=self.metering_point)
        self.assertEqual(reading.energy_kwh, Decimal("1.2345"))

    def test_comma_decimal_energy_is_accepted_on_the_headered_path(self):
        csv_bytes = (
            b"meter_id;timestamp;energy_kwh\n"
            b"CH-IMPORT-1;2026-07-06T00:00:00Z;6,2500\n"
        )

        resp = self._upload_quarters("commadec.csv", csv_bytes, delimiter=";")

        self.assertEqual(resp.data["rows_imported"], 1)
        reading = MeterReading.objects.get(metering_point=self.metering_point)
        self.assertEqual(reading.energy_kwh, Decimal("6.2500"))

    def test_whitespace_only_meter_id_reports_empty_rather_than_missing(self):
        """Empty and whitespace-only cells take *different* branches: pandas
        NaNs an empty field but keeps '   ' as a string. Both messages must
        survive a rewrite, which is why the missing-value check must not strip.
        """
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b'"   ",2026-07-07T00:00:00Z,1.0000\n'
        )

        resp = upload_csv(self.client, "wsmeter.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(
            any("Empty meter_id value." in err["error"] for err in resp.data["errors"]),
            resp.data["errors"],
        )

    def test_blank_meter_id_reports_missing(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b",2026-07-08T00:00:00Z,1.0000\n"
        )

        resp = upload_csv(self.client, "blankmeter.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertTrue(
            any("Missing meter_id value." in err["error"] for err in resp.data["errors"]),
            resp.data["errors"],
        )

    def test_direction_mapped_to_an_unknown_column_is_reported(self):
        """A direction column the caller chose must not be swallowed.

        Falling back to meter-type inference would send a feed-in file to
        ``in``, where it collides with the consumption file for the same
        metering point — the failure is silent and the data is wrong, so a
        typo'd reference is a configuration error like any other.
        """
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-07-09T00:00:00Z,1.0000\n"
        )

        resp = upload_csv(self.client, "nodirection.csv", csv_bytes, col_direction="does_not_exist", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 0)
        self.assertTrue(
            any("does_not_exist" in err["error"] for err in resp.data["errors"]),
            resp.data["errors"],
        )
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_default_direction_mapping_stays_lenient_when_absent(self):
        """The *default* reference is a different case: most files have no
        direction column at all, and inferring from the meter type is the
        documented behaviour there."""
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-07-10T00:00:00Z,1.0000\n"
        )

        resp = self._upload_quarters("defaultdirection.csv", csv_bytes)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        self.assertEqual(MeterReading.objects.get().direction, "in")

    # ── G. Preview ──────────────────────────────────────────────────────────

    def test_preview_caps_rows_at_max_rows_but_reports_the_full_total(self):
        rows = b"".join(
            b"CH-IMPORT-1,2026-08-01T%02d:00:00Z,1.0000\n" % hour for hour in range(24)
        ) + b"".join(
            b"CH-IMPORT-1,2026-08-02T%02d:00:00Z,1.0000\n" % hour for hour in range(11)
        )
        csv_bytes = b"meter_id,timestamp,energy_kwh\n" + rows

        resp = preview_csv(self.client, "many.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["rows_total"], 35)
        self.assertEqual(resp.data["summary"]["rows_previewed"], 30)
        self.assertEqual(resp.data["summary"]["existing_metering_points"], 1)
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 0)
        self.assertEqual(resp.data["missing_meter_ids"], [])
        self.assertEqual(resp.data["preview_rows"][0]["row"], 2)
        self.assertEqual(resp.data["preview_rows"][-1]["row"], 31)

    def test_preview_daily_profile_flags_rows_that_already_have_data(self):
        MeterReading.objects.create(
            metering_point=self.metering_point,
            timestamp=datetime(2026, 8, 3, 6, 0, tzinfo=timezone.utc),
            energy_kwh=Decimal("1.0000"),
            direction="in",
            resolution="hourly",
            import_source="manual",
        )

        resp = preview_csv(self.client,
            "existing.csv",
            b"meter_id,date,v1\nCH-IMPORT-1,2026-08-03,1.0000\n",
            format_profile="daily_15min",
            col_timestamp="date",
            col_energy_start="2", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["preview_rows"][0]["existing_data"])
        self.assertEqual(resp.data["preview_rows"][0]["timestamp"], "2026-08-03")

    def test_preview_column_error_returns_total_with_no_preview_rows(self):
        resp = preview_csv(self.client,
            "colerr.csv",
            b"meter_id,timestamp,energy_kwh\nCH-IMPORT-1,2026-08-04T00:00:00Z,1.0000\n",
            col_timestamp="missing_column", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data["rows_total"], 1)
        self.assertEqual(resp.data["preview_rows"], [])
        self.assertEqual(resp.data["summary"]["rows_previewed"], 0)
        self.assertEqual(len(resp.data["errors"]), 1)
        self.assertIsNone(resp.data["errors"][0]["row"])

    # ── H. Unreadable files are rejected with 400, not a 500 ─────────────────

    def test_legacy_xls_is_rejected_with_a_helpful_message(self):
        """`.xls` was advertised by the file picker but never worked (xlrd is not
        installed), so it surfaced as an opaque 500."""
        upload = SimpleUploadedFile(
            "legacy.xls", b"\xd0\xcf\x11\xe0\x00\x00\x00\x00", content_type="application/vnd.ms-excel"
        )

        resp = self.client.post(
            "/api/v1/metering/import/csv/", {"file": upload, "zev_id": str(self.zev.id)}, format="multipart"
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn(".xlsx", resp.data["error"])
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_multi_character_delimiter_is_rejected_with_a_helpful_message(self):
        resp = upload_csv(self.client,
            "multidelim.csv",
            b"meter_id;;timestamp;;energy_kwh\nCH-IMPORT-1;;2026-09-01T00:00:00Z;;1.0000\n",
            delimiter=";;", zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 400)
        self.assertIn("single character", resp.data["error"])

    def test_tab_delimiter_can_be_requested_as_a_backslash_escape(self):
        resp = self._upload_quarters(
            "tabs.csv",
            b"meter_id\ttimestamp\tenergy_kwh\nCH-IMPORT-1\t2026-09-02T00:00:00Z\t1.0000\n",
            delimiter="\\t")

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)

    def test_non_utf8_file_is_rejected_with_a_helpful_message(self):
        resp = upload_csv(self.client,
            "latin1.csv",
            "meter_id,timestamp,energy_kwh,note\nCH-IMPORT-1,2026-09-03T00:00:00Z,1.0,Zürich\n".encode(
                "latin-1"
            ), zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 400)
        self.assertIn("UTF-8", resp.data["error"])

    def test_preview_of_an_unreadable_file_is_rejected_with_400(self):
        upload = SimpleUploadedFile(
            "legacy.xls", b"\xd0\xcf\x11\xe0\x00\x00\x00\x00", content_type="application/vnd.ms-excel"
        )

        resp = self.client.post(
            "/api/v1/metering/import/preview-csv/", {"file": upload, "zev_id": str(self.zev.id)}, format="multipart"
        )

        self.assertEqual(resp.status_code, 400)

    # ── I. Ragged rows (previously a 500, or silent column misalignment) ──────

    def test_row_with_extra_trailing_field_is_imported_without_misalignment(self):
        """A trailing-comma export used to make pandas promote meter_id to the
        index and shift every column left, then crash on the row numbering."""
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-09-04T00:00:00Z,1.5000,EXTRA\n"
        )

        resp = self._upload_quarters("extrafield.csv", csv_bytes)

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 1)
        reading = MeterReading.objects.get(metering_point=self.metering_point)
        self.assertEqual(reading.energy_kwh, Decimal("1.5000"))
        self.assertEqual(reading.timestamp, datetime(2026, 9, 4, 0, 0, tzinfo=timezone.utc))

    def test_rows_of_differing_widths_are_handled_row_by_row(self):
        csv_bytes = (
            b"meter_id,timestamp,energy_kwh\n"
            b"CH-IMPORT-1,2026-09-05T00:00:00Z,1.0000\n"
            b"CH-IMPORT-1,2026-09-05T00:15:00Z,2.0000,EXTRA\n"
            b"CH-IMPORT-1,2026-09-07T00:00:00Z\n"
        )

        resp = upload_csv(self.client, "ragged.csv", csv_bytes, zev_id=str(self.zev.id))

        self.assertEqual(resp.status_code, 201)
        self.assertEqual(resp.data["rows_imported"], 2)
        self.assertEqual(resp.data["rows_skipped"], 1)
        self.assertTrue(any("Missing numeric value" in err["error"] for err in resp.data["errors"]))
