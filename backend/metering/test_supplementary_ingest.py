"""Push endpoint and CSV upload of SPEC-2026-supplementary-energy-data §5."""

from datetime import datetime, timedelta, timezone as dt_timezone
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from drf_spectacular.generators import SchemaGenerator
from rest_framework.test import APIClient

from audit.models import AuditEvent
from metering.models import SupplementaryReading, SupplementarySource
from metering.supplementary import ingest, views
from metering.supplementary.authentication import SupplementaryPushThrottle
from metering.supplementary.testing import (
    INGEST_URL,
    SOURCES_URL,
    SupplementaryApiTestCase,
    client_for,
    enable_feature,
    quarter_hours,
    reading_payload,
)


class IngestTestCase(SupplementaryApiTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()
        created = self.create_push_source().json()
        self.token = created["push_token"]
        self.source = SupplementarySource.objects.get(pk=created["id"])

    def push(self, readings, token=None):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token or self.token}")
        return client.post(INGEST_URL, {"readings": readings}, format="json")


class PushIngestTests(IngestTestCase):
    def test_a_valid_batch_is_stored_and_advances_the_coverage(self):
        stamps = quarter_hours(8)
        response = self.push([reading_payload(ts) for ts in stamps])
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json(), {"accepted": 8, "updated": 0, "rejected": [], "dropped_outside_assignment": 0})
        self.assertEqual(SupplementaryReading.objects.count(), 8)

        self.source.refresh_from_db()
        self.assertEqual(self.source.status, "ok")
        self.assertEqual(self.source.covers_from, stamps[0])
        self.assertEqual(self.source.synced_through, stamps[-1] + timedelta(minutes=15))
        self.assertIsNotNone(self.source.last_success_at)
        row = SupplementaryReading.objects.get(timestamp=stamps[0])
        self.assertEqual(
            (row.consumption_kwh, row.production_kwh, row.import_kwh, row.export_kwh),
            (Decimal("0.4"), Decimal("1.2"), Decimal("0.1"), Decimal("0.9")),
        )
        self.assertEqual(row.source_id, self.source.pk)
        self.assertEqual(row.metering_point_id, self.point.pk)

    def test_redelivery_updates_instead_of_duplicating(self):
        stamps = quarter_hours(4)
        self.push([reading_payload(ts) for ts in stamps])
        response = self.push([reading_payload(ts, consumption_kwh="9.5") for ts in stamps[:2]] + [reading_payload(stamps[-1] + timedelta(minutes=15))])
        self.assertEqual(response.json()["accepted"], 3)
        self.assertEqual(response.json()["updated"], 2)
        self.assertEqual(SupplementaryReading.objects.count(), 5)
        self.assertEqual(SupplementaryReading.objects.get(timestamp=stamps[0]).consumption_kwh, Decimal("9.5"))

    def test_coverage_never_shrinks_when_older_data_arrives_later(self):
        late, early = quarter_hours(4)[2:], quarter_hours(4)[:2]
        self.push([reading_payload(ts) for ts in late])
        self.push([reading_payload(ts) for ts in early])
        self.source.refresh_from_db()
        self.assertEqual(self.source.covers_from, early[0])
        self.assertEqual(self.source.synced_through, late[-1] + timedelta(minutes=15))

    def test_values_are_rounded_to_four_decimals(self):
        ts = quarter_hours(1)[0]
        self.push([reading_payload(ts, consumption_kwh="0.0933500001", production_kwh=1.23456, import_kwh="0,5")])
        row = SupplementaryReading.objects.get()
        self.assertEqual(row.consumption_kwh, Decimal("0.0934"))
        self.assertEqual(row.production_kwh, Decimal("1.2346"))
        self.assertEqual(row.import_kwh, Decimal("0.5000"))

    def test_offsets_are_normalised_to_utc(self):
        ts = quarter_hours(1)[0]
        local = ts.astimezone(ZoneInfo("Europe/Zurich")).isoformat()
        self.push([reading_payload(ts, timestamp=local)])
        self.assertEqual(SupplementaryReading.objects.get().timestamp, ts)

    def test_bad_rows_are_rejected_individually_and_the_good_ones_kept(self):
        good = quarter_hours(1)[0]
        now = datetime.now(dt_timezone.utc).replace(minute=0, second=0, microsecond=0)
        rows = [
            reading_payload(good),
            reading_payload(good + timedelta(minutes=15), timestamp="2026-07-01T10:00:00"),  # naive
            reading_payload(good + timedelta(minutes=30), timestamp=(good + timedelta(minutes=37)).isoformat()),  # unaligned
            reading_payload(now + timedelta(days=1), timestamp=(now + timedelta(days=1)).isoformat()),  # future
            reading_payload(now - timedelta(days=800), timestamp=(now - timedelta(days=800)).isoformat()),  # too old
            reading_payload(good - timedelta(minutes=15), consumption_kwh="-1"),
            reading_payload(good - timedelta(minutes=30), production_kwh="abc"),
            reading_payload(good - timedelta(minutes=45), import_kwh="NaN"),
            reading_payload(good - timedelta(minutes=60), export_kwh="1e12"),
            {"timestamp": (good - timedelta(minutes=75)).isoformat(), "consumption_kwh": "1"},  # missing fields
            "not an object",
            reading_payload(good),  # duplicate of row 0
        ]
        response = self.push(rows)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["accepted"], 1)
        reasons = {item["index"]: item["reason"] for item in body["rejected"]}
        self.assertEqual(sorted(reasons), list(range(1, 12)))
        self.assertIn("UTC offset", reasons[1])
        self.assertIn("15 minutes", reasons[2])
        self.assertIn("future", reasons[3])
        self.assertIn("backfill", reasons[4])
        self.assertIn("negative", reasons[5])
        self.assertIn("not a number", reasons[6])
        self.assertIn("not a number", reasons[7])
        self.assertIn("too large", reasons[8])
        self.assertIn("required", reasons[9])
        self.assertIn("not an object", reasons[10])
        self.assertIn("duplicate", reasons[11])
        self.assertEqual(SupplementaryReading.objects.count(), 1)

    def test_more_rows_than_the_limit_is_a_400(self):
        with override_settings(SUPPLEMENTARY_INGEST_MAX_ROWS=3):
            response = self.push([reading_payload(ts) for ts in quarter_hours(4)])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(SupplementaryReading.objects.count(), 0)

    def test_an_empty_or_malformed_body_is_a_400(self):
        self.assertEqual(self.push([]).status_code, 400)
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.token}")
        self.assertEqual(client.post(INGEST_URL, {"nope": 1}, format="json").status_code, 400)

    def test_intervals_outside_the_participants_tenancy_are_dropped_and_counted(self):
        today = timezone.localdate()
        self.assignment.valid_from = today - timedelta(days=100)
        self.assignment.save()
        recent = quarter_hours(2)
        old = datetime.now(dt_timezone.utc).replace(minute=0, second=0, microsecond=0) - timedelta(days=150)
        response = self.push([reading_payload(ts) for ts in recent] + [reading_payload(old)])
        self.assertEqual(response.json()["accepted"], 2)
        self.assertEqual(response.json()["dropped_outside_assignment"], 1)
        self.assertEqual(response.json()["rejected"], [])
        self.assertEqual(SupplementaryReading.objects.count(), 2)

    def test_a_community_assignment_drops_everything(self):
        from zev.models import AllocationMode

        self.assignment.allocation_mode = AllocationMode.COMMUNITY
        self.assignment.save()
        response = self.push([reading_payload(ts) for ts in quarter_hours(3)])
        self.assertEqual(response.json()["accepted"], 0)
        self.assertEqual(response.json()["dropped_outside_assignment"], 3)

    def test_pushed_data_never_touches_meter_readings(self):
        from metering.models import MeterReading

        self.push([reading_payload(ts) for ts in quarter_hours(3)])
        self.assertEqual(MeterReading.objects.count(), 0)

    def test_pushes_are_not_audited_one_by_one(self):
        self.push([reading_payload(ts) for ts in quarter_hours(3)])
        self.assertFalse(AuditEvent.objects.filter(action_type__contains="ingest").exists())


class PushAuthenticationTests(IngestTestCase):
    def test_no_token_is_401(self):
        response = APIClient().post(INGEST_URL, {"readings": [reading_payload(quarter_hours(1)[0])]}, format="json")
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response["WWW-Authenticate"], "Bearer")

    def test_a_wrong_secret_a_wrong_prefix_and_garbage_are_all_the_same_401(self):
        prefix = self.source.push_token_prefix
        for token in (f"ozs_{prefix}_not-the-secret", "ozs_ffffffffffff_x", "ozv_{prefix}_x", "garbage", "ozs__"):
            response = self.push([reading_payload(quarter_hours(1)[0])], token=token)
            self.assertEqual(response.status_code, 401, token)
            self.assertEqual(response.json()["detail"], "Invalid or revoked push token.")

    def test_a_rotated_token_stops_working_at_once(self):
        old = self.token
        rotated = client_for(self.holder_user).post(f"{SOURCES_URL}{self.source.pk}/rotate-push-token/").json()
        self.assertEqual(self.push([reading_payload(quarter_hours(1)[0])], token=old).status_code, 401)
        self.assertEqual(self.push([reading_payload(quarter_hours(1)[0])], token=rotated["push_token"]).status_code, 200)

    def test_first_use_is_recorded_and_not_rewritten_within_the_window(self):
        self.assertIsNone(SupplementarySource.objects.get(pk=self.source.pk).push_token_last_used_at)
        self.push([reading_payload(quarter_hours(1)[0])])
        first = SupplementarySource.objects.get(pk=self.source.pk).push_token_last_used_at
        self.assertIsNotNone(first)
        self.push([reading_payload(quarter_hours(1)[0])])
        self.assertEqual(SupplementarySource.objects.get(pk=self.source.pk).push_token_last_used_at, first)

    def test_a_disabled_source_answers_403(self):
        client_for(self.manager).patch(f"{SOURCES_URL}{self.source.pk}/", {"enabled": False}, format="json")
        response = self.push([reading_payload(quarter_hours(1)[0])])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "Source is disabled.")
        self.assertEqual(SupplementaryReading.objects.count(), 0)

    def test_a_disabled_zev_accepts_nothing(self):
        from django.utils import timezone

        self.zev.disabled_at = timezone.now()
        self.zev.save()
        response = self.push([reading_payload(quarter_hours(1)[0])])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], "This ZEV is disabled.")
        self.assertEqual(SupplementaryReading.objects.count(), 0)

    def test_a_disconnected_source_no_longer_accepts_its_token(self):
        client_for(self.holder_user).post(f"{SOURCES_URL}{self.source.pk}/disconnect/")
        self.assertEqual(self.push([reading_payload(quarter_hours(1)[0])]).status_code, 401)

    def test_a_user_session_cannot_use_the_ingest_endpoint(self):
        response = client_for(self.holder_user).post(
            INGEST_URL, {"readings": [reading_payload(quarter_hours(1)[0])]}, format="json"
        )
        self.assertEqual(response.status_code, 401)

    def test_a_push_token_cannot_reach_any_other_endpoint(self):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {self.token}")
        for url in (SOURCES_URL, f"{SOURCES_URL}{self.source.pk}/", "/api/v1/auth/me/", "/api/v1/zev/zevs/"):
            self.assertIn(client.get(url).status_code, (401, 403, 404), url)

    def test_the_flag_off_is_404(self):
        enable_feature(False)
        self.assertEqual(self.push([reading_payload(quarter_hours(1)[0])]).status_code, 404)

    def test_the_throttle_is_per_token(self):
        with mock.patch.object(SupplementaryPushThrottle, "THROTTLE_RATES", {"supplementary_push": "2/hour"}):
            row = [reading_payload(quarter_hours(1)[0])]
            self.assertEqual(self.push(row).status_code, 200)
            self.assertEqual(self.push(row).status_code, 200)
            self.assertEqual(self.push(row).status_code, 429)


def csv_upload(rows, header="timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh", sep=","):
    lines = [header.replace(",", sep)] + [sep.join(str(cell) for cell in row) for row in rows]
    return SimpleUploadedFile("energy.csv", "\n".join(lines).encode("utf-8"), content_type="text/csv")


class CsvTestCase(IngestTestCase):
    def url(self, dry_run=False):
        return f"{SOURCES_URL}{self.source.pk}/import-csv/" + ("?dry_run=true" if dry_run else "")

    def rows(self, count=4):
        return [(ts.isoformat(), "0.4", "1.2", "0.1", "0.9") for ts in quarter_hours(count)]


class CsvImportTests(CsvTestCase):
    def test_a_valid_file_is_imported_and_audited(self):
        response = client_for(self.holder_user).post(self.url(), {"file": csv_upload(self.rows())}, format="multipart")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["accepted"], 4)
        self.assertEqual(SupplementaryReading.objects.count(), 4)
        event = AuditEvent.objects.get(action_type="supplementary_source.import_csv")
        self.assertEqual(event.metadata_json["accepted"], 4)

    def test_a_semicolon_file_with_a_bom_and_decimal_commas(self):
        rows = [(ts.isoformat(), "0,4", "1,2", "0,1", "0,9") for ts in quarter_hours(2)]
        upload = csv_upload(rows, sep=";")
        upload = SimpleUploadedFile("e.csv", b"\xef\xbb\xbf" + upload.read(), content_type="text/csv")
        response = client_for(self.holder_user).post(self.url(), {"file": upload}, format="multipart")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(SupplementaryReading.objects.first().consumption_kwh, Decimal("0.4"))

    def test_dry_run_validates_without_writing(self):
        response = client_for(self.holder_user).post(
            self.url(dry_run=True), {"file": csv_upload(self.rows())}, format="multipart"
        )
        self.assertEqual(response.json()["accepted"], 4)
        self.assertEqual(SupplementaryReading.objects.count(), 0)
        self.assertFalse(AuditEvent.objects.filter(action_type="supplementary_source.import_csv").exists())

    def test_one_bad_row_rejects_the_whole_file(self):
        rows = self.rows()
        rows[2] = (rows[2][0], "-1", "1", "1", "1")
        rows.insert(1, ())
        response = client_for(self.holder_user).post(self.url(), {"file": csv_upload(rows)}, format="multipart")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["rejected"][0]["index"], 2)
        self.assertEqual(response.json()["rejected"][0]["line"], 5)
        self.assertEqual(response.json()["accepted"], 0)
        self.assertEqual(SupplementaryReading.objects.count(), 0)

    def test_empty_and_oversized_files(self):
        client = client_for(self.holder_user)
        self.assertEqual(client.post(self.url(), {"file": csv_upload([])}, format="multipart").status_code, 400)
        with override_settings(SUPPLEMENTARY_CSV_MAX_ROWS=2):
            too_many = client.post(self.url(), {"file": csv_upload(self.rows(3))}, format="multipart")
        self.assertEqual(too_many.status_code, 400)

    def test_not_utf8_is_refused(self):
        upload = SimpleUploadedFile("e.csv", b"\xff\xfe\x00bad", content_type="text/csv")
        response = client_for(self.holder_user).post(self.url(), {"file": upload}, format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_only_the_owner_or_an_admin_may_import(self):
        for user, expected in ((self.manager, 403), (self.viewer, 403), (self.admin, 200)):
            response = client_for(user).post(self.url(), {"file": csv_upload(self.rows())}, format="multipart")
            self.assertEqual(response.status_code, expected, user.username)
        self.assertEqual(
            client_for(self.other_user).post(self.url(), {"file": csv_upload(self.rows())}, format="multipart").status_code,
            404,
        )

    def test_a_disabled_source_refuses_files(self):
        client_for(self.manager).patch(f"{SOURCES_URL}{self.source.pk}/", {"enabled": False}, format="json")
        response = client_for(self.holder_user).post(self.url(), {"file": csv_upload(self.rows())}, format="multipart")
        self.assertEqual(response.status_code, 403)


class CsvIntegrityTests(CsvTestCase):
    def test_quoted_commas_and_normalized_reordered_headers_keep_their_values(self):
        header = " Production_KWH ,timestamp,consumption_kwh,export_kwh,import_kwh,comment"
        rows = [('"0,10"', self.rows(1)[0][0], '"0,25"', "0.00", "0.05", '"first, second"')]
        for dry_run in (True, False):
            response = client_for(self.holder_user).post(
                self.url(dry_run), {"file": csv_upload(rows, header)}, format="multipart",
            )
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()["accepted"], 1)
        reading = SupplementaryReading.objects.get()
        self.assertEqual(
            (reading.consumption_kwh, reading.production_kwh, reading.import_kwh, reading.export_kwh),
            (Decimal("0.25"), Decimal("0.10"), Decimal("0.05"), Decimal("0.00")),
        )

    def test_quoted_multiline_heading_does_not_change_the_semicolon_separator(self):
        header = 'timestamp;consumption_kwh;production_kwh;import_kwh;export_kwh;"Notes, A, B, C, D, E\ncontinued"'
        stamp = self.rows(1)[0][0]
        for dry_run in (True, False):
            for suffix in (";0,00;note", ";0,00", ""):
                content = f"{header}\r\n{stamp};0,25;0,10;0,05{suffix}"
                response = client_for(self.holder_user).post(self.url(dry_run), {
                    "file": SimpleUploadedFile("energy.csv", content.encode()),
                }, format="multipart")
                if suffix:
                    self.assertEqual(response.status_code, 200, response.content)
                else:
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json()["params"]["line"], "3")
        self.assertEqual(SupplementaryReading.objects.get().consumption_kwh, Decimal("0.25"))

    def test_malformed_records_cannot_overwrite_a_reading_or_store_a_valid_prefix(self):
        client = client_for(self.holder_user)
        first, last = self.rows(2)
        seeded = client.post(self.url(), {"file": csv_upload([last])}, format="multipart")
        self.assertEqual(seeded.status_code, 200)
        for cells, reason in (
            (("0,25", "0.10", "0.05", "0.00"), "width"),
            (("0.25", "0.10", "0.05"), "width"),
            (("0.25", "0.10", "0.05", "0.00", ""), "width"),
            (('"0,25', "0.10", "0.05", "0.00"), "syntax"),
        ):
            for dry_run in (True, False):
                with self.subTest(cells=cells, dry_run=dry_run):
                    upload = csv_upload([first, ("   ",), (last[0], *cells)])
                    response = client.post(self.url(dry_run), {"file": upload}, format="multipart")
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json()["code"], f"supplementary_csv_{reason}")
                    params = response.json()["params"]
                    self.assertEqual(params["line"], "4")
                    if reason == "width":
                        self.assertEqual(params["expected"], "5")
                        self.assertEqual(params["actual"], "4" if len(cells) == 3 else "6")
                    self.assertEqual(SupplementaryReading.objects.get().consumption_kwh, Decimal("0.4"))
        self.assertEqual(AuditEvent.objects.filter(action_type="supplementary_source.import_csv").count(), 1)

    def test_ambiguous_headers_are_rejected_before_mapping(self):
        base = "timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh"
        both_separators = "comment;" + base.replace(",", ";")
        for extra in ("timestamp", " CONSUMPTION_KWH ", ",comment", "comment,Comment", both_separators):
            for dry_run in (True, False):
                with self.subTest(extra=extra, dry_run=dry_run):
                    upload = csv_upload(self.rows(), header=f"{base},{extra}")
                    response = client_for(self.holder_user).post(self.url(dry_run), {"file": upload}, format="multipart")
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json()["code"], "supplementary_csv_header")
                    self.assertEqual(response.json()["params"]["line"], "1")
        self.assertFalse(SupplementaryReading.objects.exists())

    def test_only_empty_spreadsheet_spares_are_ignored(self):
        header = "timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh,"
        first, last = self.rows(2)
        for dry_run in (True, False):
            for value, status in (("", 200), ("unexpected", 400)):
                upload = csv_upload([first, (*last, value)], header)
                response = client_for(self.holder_user).post(self.url(dry_run), {"file": upload}, format="multipart")
                self.assertEqual(response.status_code, status, response.content)
                if status == 400:
                    self.assertEqual(response.json()["code"], "supplementary_csv_header")
                    self.assertEqual(response.json()["params"]["line"], "3")

    def test_header_diagnostics_distinguish_bad_quotes_and_missing_columns(self):
        for dry_run in (True, False):
            for header, reason in (
                ('timestamp,consumption_kwh,production_kwh,import_kwh,export_kwh,"note', "syntax"),
                ('"timestamp","consumption_kwh"', "header"),
            ):
                response = client_for(self.holder_user).post(
                    self.url(dry_run), {"file": csv_upload(self.rows(), header)}, format="multipart",
                )
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["code"], f"supplementary_csv_{reason}")
                self.assertEqual(response.json()["params"]["line"], "1")
                if reason == "header":
                    self.assertEqual(response.json()["params"]["columns"], "export_kwh, import_kwh, production_kwh")

    def test_rounded_values_must_fit_the_storage_column_even_on_dry_run(self):
        timestamp = self.rows(1)[0][0]
        for dry_run in (True, False):
            for value in ("99999999.99995", "100000000", "99999999.99994"):
                upload = csv_upload([(timestamp, value, "0", "0", "0")])
                response = client_for(self.holder_user).post(self.url(dry_run), {"file": upload}, format="multipart")
                if value == "99999999.99994":
                    self.assertEqual(response.status_code, 200, response.content)
                else:
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.json()["rejected"][0]["line"], 2)
                    self.assertFalse(SupplementaryReading.objects.exists())
        self.assertEqual(SupplementaryReading.objects.get().consumption_kwh, Decimal("99999999.9999"))

    def test_a_source_disabled_during_parsing_cannot_receive_data(self):
        parse = views.parse_csv

        def disable(upload):
            SupplementarySource.objects.filter(pk=self.source.pk).update(enabled=False)
            return parse(upload)

        with mock.patch.object(views, "parse_csv", side_effect=disable):
            response = client_for(self.holder_user).post(self.url(), {"file": csv_upload(self.rows())}, format="multipart")
        self.assertEqual(response.status_code, 403)
        self.assertFalse(SupplementaryReading.objects.exists())

    def test_a_stale_writer_cannot_shrink_csv_coverage(self):
        rows = self.rows()
        response = client_for(self.holder_user).post(self.url(), {"file": csv_upload(rows)}, format="multipart")
        self.assertEqual(response.status_code, 200)
        bounds = SupplementarySource.objects.values_list("covers_from", "synced_through").get(pk=self.source.pk)
        ingest.ingest(self.source, [reading_payload(datetime.fromisoformat(rows[1][0]))])
        self.assertEqual((self.source.covers_from, self.source.synced_through), bounds)

    def test_csv_schema_requires_a_binary_file_and_documents_dry_run(self):
        schema = SchemaGenerator().get_schema(public=True)
        action = next(item["post"] for path, item in schema["paths"].items()
                      if path.startswith(SOURCES_URL) and path.endswith("/import-csv/"))
        self.assertTrue(action["requestBody"]["required"])
        ref = action["requestBody"]["content"]["multipart/form-data"]["schema"]["$ref"]
        body = schema["components"]["schemas"][ref.split("/")[-1]]
        self.assertEqual(body["required"], ["file"])
        self.assertEqual(body["properties"]["file"], {"type": "string", "format": "binary"})
        dry_run = next(param for param in action["parameters"] if param["name"] == "dry_run")
        self.assertEqual(dry_run["in"], "query")
        self.assertIs(dry_run["schema"]["default"], False)

    def test_audit_failure_rolls_back_csv_readings_and_coverage(self):
        client = client_for(self.holder_user)
        with mock.patch("metering.supplementary.views._audit", side_effect=RuntimeError("audit failed")):
            with self.assertRaisesRegex(RuntimeError, "audit failed"):
                client.post(self.url(), {"file": csv_upload(self.rows())}, format="multipart")
        self.assertFalse(SupplementaryReading.objects.exists())
        self.source.refresh_from_db()
        self.assertIsNone(self.source.covers_from)
        self.assertIsNone(self.source.synced_through)
