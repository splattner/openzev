"""Import-settings detection: what the wizard pre-fills from the file itself."""

import io
from datetime import datetime, timezone
from decimal import Decimal

import openpyxl
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from rest_framework.test import APIClient

from accounts.models import UserRole
from metering.importers.csv_importer import _read_table
from metering.models import MeterReading
from metering.testing import detect_csv, preview_csv, upload_csv
from testing.helpers import authenticate as auth, make_user, create_managed_zev
from zev.models import MeteringPoint, MeteringPointType


def _daily_rows(*, meter="M1", days=("01.02.2026", "02.02.2026"), slots=96, sep=";", decimal=",", prefix=()):
    value = f"0{decimal}25"
    return "\n".join(
        sep.join([meter, day, *prefix, *([value] * slots)]) for day in days
    )


class DetectCsvSettingsTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.owner = make_user("detect_owner", UserRole.USER)
        self.zev = create_managed_zev(name="Detect ZEV", owner=self.owner, zev_type="vzev", invoice_prefix="D")
        auth(self.client, self.owner)
        for meter_id in ("M1", "CH-DEMO-CONS-0001"):
            MeteringPoint.objects.create(zev=self.zev, meter_id=meter_id, meter_type=MeteringPointType.CONSUMPTION)

    def detect(self, content, name="data.csv"):
        resp = detect_csv(self.client, name, content.encode() if isinstance(content, str) else content)
        self.assertEqual(resp.status_code, 200, resp.data)
        return resp.data

    def import_fields(self, settings):
        columns = settings["column_map"]
        return {
            "zev_id": str(self.zev.id),
            **{key: settings[key] for key in (
                "has_header", "delimiter", "format_profile", "timestamp_format", "interval_minutes", "values_count",
            ) if settings[key] is not None},
            **{f"col_{key}": value for key, value in columns.items() if value},
        }

    def assert_preview_is_clean(self, content, settings):
        """The detected settings must actually parse the file they came from."""
        resp = preview_csv(self.client, "data.csv", content.encode(), **self.import_fields(settings))
        self.assertEqual(resp.status_code, 200, resp.data)
        self.assertEqual(resp.data["errors"], [])
        self.assertEqual(resp.data["summary"]["missing_metering_points"], 0)
        self.assertGreater(resp.data["summary"]["rows_previewed"], 0)

    def test_standard_headed_file_with_direction(self):
        content = (
            "meter_id,timestamp,energy_kwh,direction\n"
            "M1,01.02.2026 00:00,1.25,in\n"
            "M1,01.02.2026 00:15,0.875,in\n"
        )
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["format_profile"], "standard")
        self.assertIsNone(settings["interval_minutes"])
        self.assertTrue(settings["has_header"])
        self.assertEqual(settings["delimiter"], ",")
        self.assertEqual(settings["timestamp_format"], "%d.%m.%Y %H:%M")
        self.assertEqual(
            settings["column_map"],
            {"meter_id": "meter_id", "timestamp": "timestamp", "energy_kwh": "energy_kwh",
             "direction": "direction", "energy_start": None},
        )
        self.assert_preview_is_clean(content, settings)

    def test_headerless_semicolon_file_with_decimal_commas(self):
        content = "M1;01.02.2026 00:15;1,25\nM1;01.02.2026 00:30;0,5\n"
        result = self.detect(content)
        settings = result["settings"]
        self.assertTrue(result["detected"])
        self.assertFalse(settings["has_header"])
        self.assertEqual(settings["delimiter"], ";")
        self.assertEqual(settings["timestamp_format"], "%d.%m.%Y %H:%M")
        self.assertEqual(settings["column_map"]["meter_id"], "0")
        self.assertEqual(settings["column_map"]["timestamp"], "1")
        self.assertEqual(settings["column_map"]["energy_kwh"], "2")
        self.assert_preview_is_clean(content, settings)
        result = upload_csv(self.client, "quarters.csv", content.encode(), **self.import_fields(settings))
        self.assertEqual(result.data["rows_imported"], 2)
        self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {"15min"})

    def test_mixed_headerless_daily_file_requires_confirmation_for_the_fall_back_day(self):
        # A headerless export: 96 values a day, 100 on the 25-hour autumn day.
        def row(day, slots):
            return ";".join(["M1", "1-1:1.29.0*255", "KWH", day, *["0.25"] * slots])

        content = "\n".join(row(f"{day:02d}.10.2026", 100 if day == 25 else 96) for day in range(1, 31))
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["format_profile"], "daily_15min")
        self.assertEqual(settings["values_count"], 96)
        response = preview_csv(self.client, "data.csv", content.encode(), **self.import_fields(settings))
        self.assertEqual([error["row"] for error in response.data["errors"]], [25])
        self.assertIn("Set Intervals per row to the full count", response.data["errors"][0]["error"])

    def test_detector_does_not_guess_a_full_unlabelled_fall_back_count(self):
        content = _daily_rows(days=("25.10.2026", "25.10.2026"), slots=100, sep=",", decimal=".")
        settings = self.detect(content)["settings"]
        self.assertFalse(settings["has_header"])
        self.assertEqual(settings["values_count"], 96)
        self.assertEqual(settings["interval_minutes"], 15)

    def test_unfamiliar_mid_profile_heading_does_not_shift_the_detected_start(self):
        labels = [f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 15)]
        labels[8] = "02:00*"
        content = ",".join(["meter_id", "date", *labels]) + "\n" + _daily_rows(sep=",", decimal=".")
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["column_map"]["energy_start"], "00:00")
        self.assertEqual(settings["values_count"], 96)
        self.assertEqual(settings["interval_minutes"], 15)
        self.assert_preview_is_clean(content, settings)
        response = upload_csv(self.client, "data.csv", content.encode(), **self.import_fields(settings))
        self.assertEqual(response.data["errors"], [])
        self.assertEqual(response.data["rows_imported"], 192)

    def test_obis_direction_column_and_iso_timestamps(self):
        MeteringPoint.objects.filter(zev=self.zev, meter_id="M1").update(meter_type=MeteringPointType.BIDIRECTIONAL)
        content = (
            "mp;ts;obis;kwh\n"
            "M1;2026-01-01T00:00:00Z;1-1:1.29.0*255;1.2\n"
            "M1;2026-01-01T00:15:00Z;1-1:2.29.0*255;0.3\n"
            "M1;2026-01-01T01:00:00Z;1-1:1.29.0*255;1.5\n"
            "M1;2026-01-01T01:15:00Z;1-1:2.29.0*255;0.4\n"
        )
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["timestamp_format"], "")
        self.assertEqual(settings["column_map"]["direction"], "obis")
        self.assertEqual(settings["column_map"]["energy_kwh"], "kwh")
        self.assert_preview_is_clean(content, settings)

    def test_daily_profile_is_recognised_from_time_headers(self):
        header = "meter_id,date," + ",".join(f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, 15))
        content = header + "\n" + _daily_rows(sep=",", decimal=".")
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["format_profile"], "daily_15min")
        self.assertEqual(settings["values_count"], 96)
        self.assertEqual(settings["interval_minutes"], 15)
        self.assertEqual(settings["column_map"]["energy_start"], "00:00")
        self.assertEqual(settings["column_map"]["timestamp"], "date")
        self.assert_preview_is_clean(content, settings)

    def test_headerless_daily_profile_is_recognised_from_the_row_width(self):
        content = _daily_rows(prefix=("in",))
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["format_profile"], "daily_15min")
        self.assertFalse(settings["has_header"])
        self.assertEqual(settings["values_count"], 96)
        self.assertEqual(settings["interval_minutes"], 15)
        self.assertEqual(settings["column_map"]["direction"], "2")
        self.assertEqual(settings["column_map"]["energy_start"], "3")
        self.assert_preview_is_clean(content, settings)

    def test_hourly_profile_with_trailing_total_column(self):
        header = "Zählpunkt;Datum;" + ";".join(f"{h:02d}:00" for h in range(24)) + ";Summe"
        rows = "\n".join(f"M1;0{d}.02.2026;" + ";".join(["1"] * 24) + ";24" for d in (1, 2))
        content = f"{header}\n{rows}"
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["format_profile"], "daily_15min")
        self.assertEqual(settings["values_count"], 24)
        self.assertEqual(settings["interval_minutes"], 60)
        self.assertEqual(settings["column_map"]["meter_id"], "Zählpunkt")
        self.assert_preview_is_clean(content, settings)

    def test_hourly_fall_back_day_rejects_24_intervals_even_with_a_total(self):
        header = "Zählpunkt;Datum;" + ";".join(f"{h:02d}:00" for h in range(24)) + ";Summe"
        rows = "\n".join(";".join(["M1", day, *(["1"] * 24), "24"]) for day in ("24.10.2026", "25.10.2026"))
        content = f"{header}\n{rows}"
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["format_profile"], "daily_15min")
        self.assertEqual(settings["values_count"], 24)
        self.assertEqual(settings["interval_minutes"], 60)
        fields = self.import_fields(settings)

        preview = preview_csv(self.client, "data.csv", content.encode(), **fields)
        imported = upload_csv(self.client, "data.csv", content.encode(), **fields)
        expected_errors = [{
            "row": 3, "meter_id": "M1",
            "error": "2026-10-25 has 25 intervals in Swiss time (DST end), but the row has 24 interval columns.",
        }]
        with self.subTest("preview"):
            self.assertEqual(preview.status_code, 200, preview.data)
            self.assertEqual(preview.data["errors"], expected_errors)
        with self.subTest("import"):
            self.assertEqual(imported.status_code, 201, imported.data)
            self.assertEqual(imported.data["errors"], expected_errors)
            self.assertEqual(imported.data["rows_imported"], 0)
            self.assertFalse(MeterReading.objects.exists())

    def test_hourly_fall_back_day_imports_labelled_intervals_before_the_total(self):
        times = ["00:00", "01:00", "02:00 CEST", "02:00 CET", *(f"{hour:02d}:00" for hour in range(3, 24))]
        header = ";".join(["meter_id", "date", *times, "Summe"])
        row = ";".join(["M1", "25.10.2026", "1", "1", "2", "3", *(["1"] * 20), "27", "54"])
        content = f"{header}\n{row}"
        settings = self.detect(content)["settings"]
        self.assertEqual(settings["values_count"], 25)
        self.assertEqual(settings["interval_minutes"], 60)
        # Verified headers let a long day extend beyond the ordinary-day setting.
        settings["values_count"] = 24
        self.assert_preview_is_clean(content, settings)
        imported = upload_csv(self.client, "data.csv", content.encode(), **self.import_fields(settings))

        self.assertEqual(imported.data["errors"], [])
        self.assertEqual(imported.data["rows_imported"], 25)
        readings = list(MeterReading.objects.order_by("timestamp"))
        self.assertEqual([(r.timestamp, r.energy_kwh) for r in readings[2:4]], [
            (datetime(2026, 10, 25, 0, tzinfo=timezone.utc), Decimal("2")),
            (datetime(2026, 10, 25, 1, tzinfo=timezone.utc), Decimal("3")),
        ])
        # The last interval equals the sum of earlier intervals.
        self.assertEqual(readings[-1].energy_kwh, Decimal("27"))
        self.assertEqual(sum(r.energy_kwh for r in readings), Decimal("54"))

    def test_headerless_daily_profile_with_a_trailing_total_column(self):
        rows = "\n".join(f"M1;0{d}.02.2026;" + ";".join(["1"] * 96) + ";96" for d in (1, 2))
        settings = self.detect(rows)["settings"]
        self.assertEqual(settings["values_count"], 96)
        self.assertEqual(settings["interval_minutes"], 15)

    def test_half_hour_profile_detects_interval(self):
        rows = _daily_rows(slots=48)
        labels = ";".join(f"{minutes // 60:02d}:{minutes % 60:02d}" for minutes in range(0, 1440, 30))
        for content in (rows, f"meter_id;date;{labels}\n{rows}"):
            with self.subTest(has_header=content != rows):
                result = self.detect(content)
                self.assertTrue(result["detected"])
                self.assertEqual(result["undetected"], [])
                self.assertNotIn("unsupported_interval_minutes", result)
                self.assertEqual(result["settings"]["format_profile"], "daily_15min")
                self.assertEqual(result["settings"]["values_count"], 48)
                self.assertEqual(result["settings"]["interval_minutes"], 30)

    def test_spring_day_without_clock_headings_requires_an_interval(self):
        for slots in (23, 46, 92):
            row = _daily_rows(days=("29.03.2026",), slots=slots)
            header = "meter_id;date;" + ";".join(f"v{i}" for i in range(slots))
            for content in (row, f"{header}\n{row}"):
                with self.subTest(slots=slots, header=content != row):
                    result = self.detect(content)
                    self.assertTrue(result["detected"])
                    self.assertEqual(result["undetected"], ["interval_minutes"])
                    self.assertNotIn("unsupported_interval_minutes", result)
                    self.assertEqual(result["settings"]["values_count"], slots)
                    self.assertIsNone(result["settings"]["interval_minutes"])

        content = _daily_rows(days=("29.03.2026",), slots=23)
        settings = self.detect(content)["settings"]
        fields = self.import_fields({**settings, "interval_minutes": 60})
        response = upload_csv(self.client, "spring.csv", content.encode(), **fields)
        self.assertEqual(response.data["rows_imported"], 23)
        self.assertEqual(MeterReading.objects.filter(resolution="hourly").count(), 23)

    def test_shared_hourly_settings_cannot_truncate_a_second_file(self):
        def profile(step):
            headings = ";".join(f"{m // 60:02d}:{m % 60:02d}" for m in range(0, 1440, step))
            return f"meter_id;date;{headings}\n" + _daily_rows(slots=1440 // step)

        fields = self.import_fields(self.detect(profile(60))["settings"])
        for step in (15, 30):
            with self.subTest(step=step):
                self.assert_rejected_profile(profile(step), fields, "clock headings")

    def assert_rejected_profile(self, content, fields, reason):
        preview = preview_csv(self.client, "data.csv", content.encode(), **fields)
        upload = upload_csv(self.client, "data.csv", content.encode(), **fields)
        self.assertIn(reason, preview.data["errors"][0]["error"])
        self.assertEqual(upload.data["errors"], preview.data["errors"])
        self.assertEqual(upload.data["rows_imported"], 0)
        self.assertFalse(MeterReading.objects.exists())

    def test_headerless_second_file_cannot_discard_even_one_reading(self):
        fields = self.import_fields(self.detect(_daily_rows(slots=24))["settings"])
        row = _daily_rows(slots=24, days=("01.02.2026",))
        for count, suffix in ((13, ""), (24, ";0"), (24, ";" * 72 + "1"), (24, ";1" * 72)):
            with self.subTest(count=count, suffix=suffix):
                self.assert_rejected_profile(row + suffix, {**fields, "values_count": count}, "Extra interval columns")

    def test_ordinary_day_checks_each_clock_heading(self):
        hours = [f"{h:02d}:00" for h in range(24)]
        for case, labels in (
            ("duplicate", hours[:3] + ["02:00"] + hours[4:]),
            ("missing", hours[:3] + hours[4:]),
            ("swapped", hours[:3] + ["04:00", "03:00"] + hours[5:]),
        ):
            with self.subTest(case=case):
                content = "meter_id;date;" + ";".join(labels) + "\n" + _daily_rows(slots=len(labels))
                fields = self.import_fields(self.detect(content)["settings"])
                self.assert_rejected_profile(content, fields, "clock headings")

    def test_hourly_clock_headings_use_the_selected_zone_and_spring_layout(self):
        for zone, hours in (
            ("UTC", range(1, 25)),
            ("Europe/Zurich", [0, 1, *range(3, 24)]),
            ("Europe/Zurich", range(24)),
        ):
            with self.subTest(zone=zone, hours=hours):
                header = "meter_id;date;" + ";".join(f"{h:02d}:00" for h in hours)
                values = ["1"] * len(hours)
                if zone == "Europe/Zurich" and len(hours) == 24:
                    values[2] = values[-1] = ""
                content = header + "\nM1;29.03.2026;" + ";".join(values)
                fields = self.import_fields(self.detect(content)["settings"])
                fields["timestamp_timezone"] = zone
                result = upload_csv(self.client, "spring.csv", content.encode(), **fields)
                self.assertEqual(result.data["errors"], [])
                self.assertEqual(result.data["rows_imported"], values.count("1"))
                if zone == "Europe/Zurich":
                    self.assertTrue(MeterReading.objects.filter(timestamp=datetime(2026, 3, 29, 1, tzinfo=timezone.utc)).exists())
                MeterReading.objects.all().delete()

    def test_numeric_meter_ids_are_still_the_meter_column(self):
        settings = self.detect("meter;date;kwh\n12345;01.02.2026;1.5\n12345;02.02.2026;2.5\n")["settings"]
        self.assertEqual(settings["column_map"]["meter_id"], "meter")
        self.assertEqual(settings["column_map"]["energy_kwh"], "kwh")

    def test_unit_metadata_cannot_displace_long_numeric_meter_ids(self):
        for headings, expected in (("Zählpunkt;Datum;Wert;Einheit\n", "Zählpunkt"), ("", "0")):
            with self.subTest(headings=headings):
                result = self.detect(headings + "756123456789;01.02.2026;4.5;kWh\n")
                self.assertEqual(result["settings"]["column_map"]["meter_id"], expected)
        result = self.detect("Ort;Datum;Zählpunkt;Wert\nBern;01.02.2026;756123456789;4\n")
        self.assertEqual(result["settings"]["column_map"]["meter_id"], "Zählpunkt")

    def test_integer_measurement_cannot_claim_the_meter_heading(self):
        for label in ("Metered energy [kWh]", "Zählerstand [kWh]", "Meter reading"):
            with self.subTest(label=label):
                result = self.detect(f"ID;Datum;{label}\nM1;01.02.2026;4\n")
                columns = result["settings"]["column_map"]
                self.assertEqual(columns["meter_id"], "ID")
                self.assertEqual(columns["energy_kwh"], label)

    def test_calendar_week_is_not_a_power_hint(self):
        result = self.detect("Zaehlpunkt;Datum;KW;Verbrauch\nM1;01.02.2026;5;4\n")
        self.assertEqual(result["settings"]["column_map"]["energy_kwh"], "Verbrauch")
        self.assertIsNone(result["unit_hint"])

    def test_meter_hint_requires_a_complete_word(self):
        for name in ("Parameter", "Metered energy"):
            result = self.detect(f"{name};ID;Datum;Verbrauch\nNorth;M1;01.02.2026;4\n")
            self.assertEqual(result["settings"]["column_map"]["meter_id"], "ID")

    def test_floor_and_price_columns_are_not_energy_hints(self):
        for label in ("Stockwerk", "Price [CHF/kWh]", "Rate [kW/min]"):
            with self.subTest(label=label):
                result = self.detect(f"Zähler;{label};Zeitstempel;Wert\nM1;2;2026-01-01;4\n")
                self.assertEqual(result["settings"]["column_map"]["energy_kwh"], "Wert")

    def test_unrecognised_date_format_is_reported_and_left_to_auto_detect(self):
        result = self.detect("meter_id,timestamp,energy_kwh\nM1,2026.02.01,1.5\nM1,2026.02.02,2.5\n")
        self.assertIn("timestamp_format", result["undetected"])
        self.assertEqual(result["settings"]["timestamp_format"], "")

    def test_file_without_a_date_column_is_not_detected(self):
        result = self.detect("a,b,c\nx,y,z\nx,y,z\n")
        self.assertFalse(result["detected"])
        self.assertIn("timestamp", result["undetected"])

    def test_single_line_file_is_not_detected(self):
        result = self.detect("meter_id,timestamp,energy_kwh\n")
        self.assertFalse(result["detected"])
        self.assertEqual(result["undetected"], ["file"])

    def test_excel_file_uses_real_datetime_cells(self):
        workbook = openpyxl.Workbook()
        sheet = workbook.active
        sheet.append(["meter_id", "timestamp", "energy_kwh"])
        sheet.append(["M1", datetime(2026, 2, 1, 0, 15), 1.5])
        sheet.append(["M1", datetime(2026, 2, 1, 1, 15), 2.5])
        buffer = io.BytesIO()
        workbook.save(buffer)
        result = self.detect(buffer.getvalue(), name="data.xlsx")
        settings = result["settings"]
        self.assertTrue(result["detected"])
        self.assertEqual(settings["format_profile"], "standard")
        self.assertIsNone(settings["interval_minutes"])
        self.assertEqual(settings["timestamp_format"], "")
        self.assertEqual(settings["column_map"]["energy_kwh"], "energy_kwh")

        fields = self.import_fields(settings)
        preview = preview_csv(self.client, "data.xlsx", buffer.getvalue(), **fields)
        upload = upload_csv(self.client, "data.xlsx", buffer.getvalue(), **fields)
        self.assertEqual(preview.data["interval_minutes"], 60)
        self.assertEqual(upload.data["rows_imported"], 2)
        self.assertEqual(set(MeterReading.objects.values_list("resolution", flat=True)), {"hourly"})

    def test_only_a_bounded_sample_is_read(self):
        upload = SimpleUploadedFile("big.csv", ("a,b\n" + "1,2\n" * 500).encode())
        table = _read_table(upload, has_header=False, delimiter=",", limit=10)
        self.assertEqual(len(table.rows), 10)

    def test_requires_a_file(self):
        resp = self.client.post("/api/v1/metering/import/detect-csv/", {}, format="multipart")
        self.assertEqual(resp.status_code, 400)

    def test_legacy_excel_is_rejected(self):
        resp = detect_csv(self.client, "old.xls", b"x")
        self.assertEqual(resp.status_code, 400)

    def test_participants_cannot_use_detection(self):
        client = APIClient()
        auth(client, make_user("detect_participant", UserRole.USER))
        resp = detect_csv(client, "data.csv", b"a,b\n1,2\n")
        self.assertEqual(resp.status_code, 403)

    def test_anonymous_requests_are_rejected(self):
        resp = detect_csv(APIClient(), "data.csv", b"a,b\n1,2\n")
        self.assertIn(resp.status_code, (401, 403))
