"""Exercise file-bound unit decisions through the public multipart endpoints."""

import json
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_UP, Decimal, InvalidOperation, localcontext
from io import BytesIO
from unittest.mock import patch

import pytest
from openpyxl import Workbook

from audit.models import AuditEvent
from metering.coverage import reading_days
from metering.models import CsvConfirmation, ImportLog, MeterReading
from metering.testing import detect_csv, preview_csv, upload_csv
from testing import factories


@pytest.fixture
def meter(participant):
    return factories.assignment_for(participant, meter_type="bidirectional").metering_point


@pytest.fixture
def power(meter):
    return dict(zev_id=str(meter.zev_id), source_unit="average_kw", standard_interval_minutes=15, col_energy_kwh="2")


def table(name, rows):
    if name.endswith(".csv"):
        def cell(value):
            return str(value).replace(".", ",") if isinstance(value, float) else str(value)

        return "".join(";".join(map(cell, row)) + "\n" for row in rows).encode()
    workbook = Workbook()
    for row in rows:
        workbook.active.append(row)
    out = BytesIO()
    workbook.save(out)
    return out.getvalue()


@pytest.mark.parametrize("name", ["readings.csv", "readings.xlsx"])
@pytest.mark.parametrize("daily", [False, True])
@pytest.mark.parametrize(("minutes", "label", "unit", "expected"), [
    (15, "kW", "average_kw", ["1.0000", "1.0001"]),
    (30, "kW", "average_kw", ["2.0000", "2.0001"]),
    (60, "kW", "average_kw", ["4.0000", "4.0002"]),
    (15, "kWh", "interval_kwh", ["4.0000", "4.0002"]),
])
def test_decimal_preview_matches_stored_slots(owner_client, meter, name, daily, minutes, label, unit, expected):
    fields = dict(zev_id=str(meter.zev_id), source_unit=unit, delimiter=";", timestamp_timezone="UTC")
    if daily:
        clock = "01:00" if minutes == 60 else f"00:{minutes}"
        rows = [
            ["meter_id", "timestamp", f"00:00 [{label}]", f"{clock} [{label}]", "Total (kWh)"],
            [meter.meter_id, "2026-01-10", 4, -4.00021, 123],
        ]
        fields.update(format_profile="daily_15min", col_energy_start="2", interval_minutes=minutes, values_count=2)
    else:
        rows = [
            ["meter_id", "timestamp", f"Value [{label}]"],
            [meter.meter_id, "2026-01-10 00:00", 4],
            [meter.meter_id, "2026-01-10 02:00", -4.00021],
            [meter.meter_id, "2026-01-10 01:00" if minutes == 60 else f"2026-01-10 00:{minutes}", 0],
        ]
        fields.update(col_energy_kwh="2", standard_interval_minutes=minutes)
    data = table(name, rows)
    preview = preview_csv(owner_client, name, data, **fields).data
    assert not preview["errors"]
    assert preview["samples"][1]["source"] == "-4.00021"
    assert preview["total_kwh"] == preview["change_kwh"] == dict(zip(("in", "out"), expected))
    assert len(preview["series"]) == 1  # both signs belong to the same source
    log = upload_csv(owner_client, name, data, confirmation=preview["confirmation"], **fields).data
    assert log["csv_decision"]["series"] == preview["series"]
    assert log["rows_imported"] == len(preview["samples"])
    for sample in preview["samples"]:
        reading = MeterReading.objects.get(timestamp=sample["timestamp"], direction=sample["direction"])
        assert reading.energy_kwh == Decimal(sample["energy_kwh"])
        assert reading.resolution == {15: "15min", 30: "30min", 60: "hourly"}[minutes]


@pytest.mark.parametrize(("day", "hours"), [("2026-03-29", 23), ("2026-10-25", 25), ("2026-01-01", 24)])
@pytest.mark.parametrize("minutes", [15, 30])
def test_swiss_daily_duration_tracks_real_slots(owner_client, meter, day, hours, minutes):
    count = hours * 60 // minutes
    data = (f"{meter.meter_id},{day}" + ",4" * count + "\n").encode()
    fields = dict(
        zev_id=str(meter.zev_id), source_unit="average_kw", timestamp_timezone="Europe/Zurich",
        format_profile="daily_15min", interval_minutes=minutes, values_count=count, has_header="false",
        col_meter_id="0", col_timestamp="1", col_energy_start="2",
    )
    preview = preview_csv(owner_client, "dst.csv", data, **fields).data
    assert not preview["errors"]
    assert Decimal(preview["total_kwh"]["in"]) == 4 * hours
    log = upload_csv(owner_client, "dst.csv", data, confirmation=preview["confirmation"], **fields).data
    assert log["rows_imported"] == count
    civil_day = date.fromisoformat(day)
    assert not reading_days([meter.pk], civil_day, civil_day)[meter.pk].partial
    times = list(MeterReading.objects.order_by("timestamp").values_list("timestamp", flat=True))
    assert times[-1] - times[0] == timedelta(minutes=minutes * (count - 1))


@pytest.mark.parametrize(("header", "unit", "code"), [
    ("Average [kW]", "", "unit_required"), ("Value", "", "unit_required"),
    ("Average [kW]", "interval_kwh", "unit_conflict"), ("kWh", "average_kw", "unit_conflict"),
    ("kWh/kW", "average_kw", "unit_conflict"), ("instantaneous kW", "average_kw", "unit_unsupported"),
    ("Zaehlerstand [kWh]", "interval_kwh", "unit_unsupported"),
    ("Index [kWh]", "interval_kwh", "unit_unsupported"),
    ("Énergie réactive [kWh]", "interval_kwh", "unit_unsupported"),
    ("1.6.0 [kW]", "average_kw", "unit_unsupported"),
    ("kWh/30min", "interval_kwh", "unit_unsupported"),
    ("Zählerstand [kWh]", "interval_kwh", "unit_unsupported"), ("kW/h", "average_kw", "unit_unsupported"),
    ("MWh", "interval_kwh", "unit_unsupported"), ("1.8.0 kWh", "interval_kwh", "unit_unsupported"),
    ("Price [CHF/kWh]", "interval_kwh", "unit_unsupported"), ("kW/min", "average_kw", "unit_unsupported"),
    ("Peak demand [kW]", "average_kw", "unit_unsupported"), ("Index de compteur [kWh]", "interval_kwh", "unit_unsupported"),
    ("W", "average_kw", "unit_unsupported"), ("var", "interval_kwh", "unit_unsupported"),
    ("energyKWh", "average_kw", "unit_conflict"), ("averageKW", "interval_kwh", "unit_conflict"),
])
def test_headers_do_not_authorize_conversion(owner_client, meter, power, header, unit, code):
    data = f"meter_id,timestamp,{header}\n{meter.meter_id},2026-02-01,4\n".encode()
    power["source_unit"] = unit
    preview = preview_csv(owner_client, "u.csv", data, **power).data
    assert code in [e.get("code") for e in preview["errors"]]
    assert "confirmation" not in preview
    log = upload_csv(owner_client, "u.csv", data, confirmation="", **power).data
    assert log["csv_decision"]["rejected"] and not log["reading_changes"]
    assert not MeterReading.objects.exists()


@pytest.mark.parametrize("name", ["readings.csv", "readings.xlsx"])
@pytest.mark.parametrize("daily", [False, True])
def test_headerless_unit_metadata_applies_to_every_row(owner_client, meter, name, daily):
    fields = dict(zev_id=str(meter.zev_id), has_header=False, delimiter=";", col_meter_id="0",
                  col_direction="1", col_timestamp="3", source_unit="average_kw")
    if daily:
        fields.update(format_profile="daily_15min", col_energy_start="4", interval_minutes=15, values_count=2)
    else:
        fields.update(col_energy_kwh="4", standard_interval_minutes=15)

    def content(second_unit):
        rows = [[meter.meter_id, "1-1:1.29.0*255", unit, f"2026-01-01 00:{minute}", 4]
                for unit, minute in (("KWH", "00"), (second_unit, "15"))]
        if daily:
            rows[0][3:] = ["2026-01-01", 4, 4]
            rows[1][3:] = ["2026-01-02", 4, 4]
        return table(name, rows)

    data = content("KWH")
    preview = preview_csv(owner_client, name, data, **fields).data
    assert preview["errors"][0]["code"] == "unit_conflict"
    assert "confirmation" not in preview
    fields["source_unit"] = "interval_kwh"
    for other in ("KW", "", "MWh"):
        refused = upload_csv(owner_client, name, content(other), **fields).data
        assert refused["csv_decision"]["rejected"] and not MeterReading.objects.exists()
    result = upload_csv(owner_client, name, data, **fields).data
    assert result["rows_imported"] == (4 if daily else 2)
    assert set(MeterReading.objects.values_list("energy_kwh", flat=True)) == {Decimal(4)}


def test_headerless_trailing_unit_absent_from_first_row_blocks_conversion(owner_client, meter, power):
    data = (f"{meter.meter_id},2026-01-01 00:00,4\n"
            f"{meter.meter_id},2026-01-01 00:15,4,KWH\n").encode()
    fields = dict(power, has_header=False, col_meter_id="0", col_timestamp="1")
    preview = preview_csv(owner_client, "ragged.csv", data, **fields).data
    assert "confirmation" not in preview
    assert preview["errors"][0]["code"] == "unit_missing"
    assert preview["errors"][0]["row"] == 1


@pytest.mark.parametrize("label", [
    "Off-Peak interval energy [kWh]", "Consommation compteur [kWh]", "Aktueller Verbrauch [kWh]",
    "Spitze [kWh]", "kWh/15min", "Verbrauch (kWh/15min)",
])
def test_tariff_band_and_meter_labels_preserve_energy(owner_client, meter, power, label):
    data = f"meter_id,timestamp,{label}\n{meter.meter_id},2026-01-01,4\n".encode()
    power["source_unit"] = "interval_kwh"
    assert upload_csv(owner_client, "u.csv", data, **power).data["rows_imported"] == 1
    assert MeterReading.objects.get().energy_kwh == 4


@pytest.mark.parametrize("labels", ["W1,W2", "var1,var2", "00:00 Uhr,00:15 Uhr", "00:00-00:15,00:15-00:30", "00:00 -00:15,00:15 - 00:30"])
def test_daily_energy_headings(owner_client, meter, labels):
    data = f"meter_id,timestamp,{labels}\n{meter.meter_id},2026-01-01,4,4\n".encode()
    fields = dict(zev_id=str(meter.zev_id), source_unit="interval_kwh", format_profile="daily_15min",
                  col_energy_start="2", interval_minutes=15, values_count=2)
    assert upload_csv(owner_client, "u.csv", data, **fields).data["rows_imported"] == 2


@pytest.mark.parametrize("labels", ["00:00-00:30,00:15-00:30", "00:15-00:30,00:30-00:45"])
def test_interval_ranges_must_match_both_endpoints(owner_client, meter, labels):
    data = f"meter_id,timestamp,{labels}\n{meter.meter_id},2026-01-01,4,4\n".encode()
    fields = dict(zev_id=str(meter.zev_id), source_unit="average_kw", format_profile="daily_15min",
                  col_energy_start="2", interval_minutes=15, values_count=2)
    assert "confirmation" not in preview_csv(owner_client, "u.csv", data, **fields).data


def test_mixed_block_and_single_daily_average_rejected(owner_client, meter):
    fields = dict(zev_id=str(meter.zev_id), source_unit="average_kw", format_profile="daily_15min",
                  col_energy_start="2", interval_minutes=15, values_count=2)
    data = f"meter_id,timestamp,00:00 [kW],00:15 [kWh]\n{meter.meter_id},2026-01-01,4,4\n".encode()
    assert preview_csv(owner_client, "u.csv", data, **fields).data["errors"][0]["code"] == "unit_conflict"
    fields.update(interval_minutes=1440, values_count=1)
    data = f"meter_id,timestamp,Total [kW]\n{meter.meter_id},2026-01-01,4\n".encode()
    assert preview_csv(owner_client, "u.csv", data, **fields).data["errors"][0]["code"] == "unit_duration"


def test_unknown_named_unit_cannot_authorize_conversion(owner_client, meter, power):
    data = f"meter_id,timestamp,value,Unit\n{meter.meter_id},2026-01-01,4,J\n".encode()
    preview = preview_csv(owner_client, "u.csv", data, **power).data
    assert preview["errors"][0]["code"] == "unit_unsupported"
    assert "confirmation" not in preview


def test_row_evidence_beyond_detection_sample_blocks_whole_file(owner_client, meter, power):
    rows = ["meter_id,timestamp,Average [kW],Einheit"]
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for index in range(70):
        rows.append(f"{meter.meter_id},{start + timedelta(minutes=index * 15)},4,{'kW' if index < 69 else 'kWh'}")
    data = "\n".join(rows).encode()
    assert detect_csv(owner_client, "u.csv", data).data["unit_hint"] == "kw"
    preview = preview_csv(owner_client, "u.csv", data, **power).data
    assert preview["errors"][0]["code"] == "unit_conflict"
    assert not upload_csv(owner_client, "u.csv", data, confirmation="", **power).data["rows_imported"]
    assert not MeterReading.objects.exists()


def test_explicit_directions_allow_independent_units(owner_client, meter, power):
    data = (f"meter_id,timestamp,value,direction,unit\n{meter.meter_id},2026-01-02,4,in,kW\n"
            f"{meter.meter_id},2026-01-02,4,out,kWh\n").encode()
    power["col_direction"] = "3"
    preview = preview_csv(owner_client, "u.csv", data, **power).data
    assert "confirmation" not in preview
    key = next(s["key"] for s in preview["series"] if s["direction"] == "out")
    power["series_units"] = json.dumps({key: "interval_kwh"})
    preview = preview_csv(owner_client, "u.csv", data, **power).data
    assert preview["total_kwh"] == {"in": "1.0000", "out": "4.0000"}
    log = upload_csv(owner_client, "u.csv", data, confirmation=preview["confirmation"], **power).data
    assert log["rows_imported"] == 2
    event = AuditEvent.objects.get(action_type="import.upload")
    assert event.metadata_json["source_units"] == ["average_kw", "interval_kwh"]
    assert "confirmation" not in event.metadata_json


def test_power_needs_explicit_duration_even_when_regular(owner_client, meter, power):
    data = (f"meter_id,timestamp,kW\n{meter.meter_id},2026-02-01 00:00,4\n"
            f"{meter.meter_id},2026-02-01 00:15,4\n").encode()
    del power["standard_interval_minutes"]
    assert preview_csv(owner_client, "u.csv", data, **power).data["errors"][0]["code"] == "unit_duration"


def test_bound_confirmation_and_replay(owner_client, admin_client, meter, power):
    data = f"meter_id,timestamp,value,other\n{meter.meter_id},2026-02-01,4,3\n".encode()
    preview = preview_csv(owner_client, "u.csv", data, **power).data
    token = preview["confirmation"]

    def refused(client=owner_client, content=data, confirmation=token, **changes):
        before = ImportLog.objects.count()
        with patch("metering.views.notification_producers.notify_import_outcome") as notify:
            result = upload_csv(client, "u.csv", content, confirmation=confirmation, **{**power, **changes})
        assert result.status_code == (409 if confirmation else 400)
        assert result.data["code"] == "unit_confirmation"
        assert ImportLog.objects.count() == before
        notify.assert_not_called()

    refused(confirmation="")
    refused(confirmation=token + "x")
    refused(admin_client)
    refused(content=data.replace(b",4,", b",7,"))
    refused(source_unit="interval_kwh")
    refused(standard_interval_minutes=30)
    refused(col_energy_kwh="3")
    refused(overwrite_existing="true")
    refused(timestamp_timezone="UTC")
    with patch("metering.importers.csv_confirmation.CONFIRMATION_SECONDS", -1):
        refused()
    assert not MeterReading.objects.exists()
    log = upload_csv(owner_client, "u.csv", data, confirmation=token, **power).data
    retry = upload_csv(owner_client, "u.csv", data, confirmation=token, **power)
    assert retry.status_code == 200 and log["id"] == retry.data["id"]
    assert MeterReading.objects.get().energy_kwh == Decimal("1.0000")
    assert CsvConfirmation.objects.filter(log_id=log["id"]).count() == 1
    assert AuditEvent.objects.filter(action_type="import.upload", target_id=str(log["id"])).count() == 1
    assert owner_client.delete(f"/api/v1/metering/import-logs/{log['id']}/").status_code == 200
    refused()
    assert not MeterReading.objects.exists()


def test_changed_slot_invalidates_overwrite_and_preserves_provenance(owner_client, meter, power):
    data = f"meter_id,timestamp,kW\n{meter.meter_id},2026-02-01,4\n".encode()
    upload_csv(owner_client, "u.csv", data, **power)
    replacement = data.replace(b",4", b",8")
    skip = preview_csv(owner_client, "u.csv", replacement, **power).data
    assert skip["change_kwh"]["in"] == "0.0000"
    power["overwrite_existing"] = "true"
    preview = preview_csv(owner_client, "u.csv", replacement, **power).data
    assert preview["change_kwh"]["in"] == "1.0000"
    before = MeterReading.objects.get()
    MeterReading.objects.update(energy_kwh=3)
    rejected = upload_csv(owner_client, "u.csv", replacement, confirmation=preview["confirmation"], **power).data
    assert rejected["code"] == "unit_confirmation"
    after = MeterReading.objects.get()
    assert after.import_batch == before.import_batch and after.energy_kwh == 3


def test_signed_power_in_both_autumn_folds_and_spring_gap(owner_client, meter, power):
    data = ("meter_id,timestamp,kW\n" + "".join(
        f"{meter.meter_id},{stamp},{kw}\n" for stamp, kw in [
            ("2026-03-29 01:45", 4), ("2026-03-29 02:15", 0), ("2026-03-29 03:00", 4),
            ("2026-10-25 02:00", 4), ("2026-10-25 02:00", -4),
        ]
    )).encode()
    preview = preview_csv(owner_client, "swiss.csv", data, **power).data
    assert preview["rows_skipped_dst_gap"] == 1
    assert preview["total_kwh"] == {"in": "3.0000", "out": "1.0000"}
    result = upload_csv(owner_client, "swiss.csv", data, confirmation=preview["confirmation"], **power).data
    assert result["rows_imported"] == 4
    expected = [
        datetime(2026, 3, 29, 0, 45, tzinfo=timezone.utc),
        datetime(2026, 3, 29, 1, 0, tzinfo=timezone.utc),
        datetime(2026, 10, 25, 0, 0, tzinfo=timezone.utc),
        datetime(2026, 10, 25, 1, 0, tzinfo=timezone.utc),
    ]
    assert list(MeterReading.objects.order_by("timestamp").values_list("timestamp", flat=True)) == expected
    assert len(preview["samples"]) == 3
    assert all(datetime.fromisoformat(s["timestamp"]) in expected for s in preview["samples"])
    assert MeterReading.objects.get(direction="out").timestamp == datetime(2026, 10, 25, 1, tzinfo=timezone.utc)


def test_storage_bound_applies_after_conversion(owner_client, meter, power):
    data = f"meter_id,timestamp,kW\n{meter.meter_id},2026-02-01,399999999.9996\n".encode()
    log = upload_csv(owner_client, "u.csv", data, **power).data
    assert log["rows_imported"] == 1
    assert MeterReading.objects.get().energy_kwh == Decimal("99999999.9999")
    larger = data.replace(b"399999999.9996", b"400000000")
    preview = preview_csv(owner_client, "u.csv", larger, **power).data
    assert "maximum" in preview["errors"][0]["error"] and "confirmation" not in preview


def test_confirmation_cannot_move_to_another_community(admin_client, meter, power):
    data = f"meter_id,timestamp,kW\n{meter.meter_id},2026-02-01,4\n".encode()
    token = preview_csv(admin_client, "u.csv", data, **power).data["confirmation"]
    power["zev_id"] = str(factories.ZevFactory().pk)
    log = upload_csv(admin_client, "u.csv", data, confirmation=token, **power).data
    assert log["code"] == "unit_confirmation"
    assert not MeterReading.objects.exists()


def test_daily_utc_power_cannot_overwrite_beyond_previewed_day(owner_client, meter, power):
    data = f"meter_id,timestamp,kW\n{meter.meter_id},2026-02-02T00:00:00Z,18\n".encode()
    power["standard_interval_minutes"] = 30
    upload_csv(owner_client, "tomorrow.csv", data, **power)
    profile = (f"{meter.meter_id},2026-02-01" + ",4" * 49).encode()
    fields = dict(
        zev_id=str(meter.zev_id), source_unit="average_kw", timestamp_timezone="UTC",
        format_profile="daily_15min", interval_minutes=30, values_count=49, has_header="false",
        col_meter_id="0", col_timestamp="1", col_energy_start="2", overwrite_existing="true",
    )
    preview = preview_csv(owner_client, "too-wide.csv", profile, **fields).data
    assert "confirmation" not in preview and "past the end" in preview["errors"][0]["error"]
    refused = upload_csv(owner_client, "too-wide.csv", profile, confirmation="", **fields).data
    assert refused["csv_decision"]["rejected"] and not refused["reading_changes"]
    assert MeterReading.objects.get().energy_kwh == 9


@pytest.mark.parametrize("unit", ["kW·h", "kW h", "kW*h"])
def test_watt_hour_notation_cannot_be_mistaken_for_power(owner_client, meter, power, unit):
    data = f"meter_id,timestamp,Value [{unit}]\n{meter.meter_id},2026-01-01,4\n".encode()
    assert preview_csv(owner_client, "u.csv", data, **power).data["errors"][0]["code"] == "unit_conflict"
    power["source_unit"] = "interval_kwh"
    assert upload_csv(owner_client, "u.csv", data, **power).data["rows_imported"] == 1
    assert MeterReading.objects.get().energy_kwh == 4


@pytest.mark.parametrize(("prefix", "label"), [
    ("", "[kW]*"), ("", "(avg kW)"), ("", "unrecognized kW suffix"), ("P_", "[kW]"),
])
def test_clock_like_headings_cannot_bypass_duration_check(owner_client, meter, prefix, label):
    data = f"meter_id,timestamp,{prefix}00:00 {label},{prefix}00:30 {label}\n{meter.meter_id},2026-01-01,4,4\n".encode()
    fields = dict(zev_id=str(meter.zev_id), source_unit="average_kw", format_profile="daily_15min",
                  col_energy_start="2", interval_minutes=15, values_count=2)
    preview = preview_csv(owner_client, "u.csv", data, **fields).data
    assert "confirmation" not in preview and "clock headings" in preview["errors"][0]["error"]
    if not prefix and "unrecognized" not in label:
        fields["interval_minutes"] = 30
        assert preview_csv(owner_client, "u.csv", data, **fields).data["total_kwh"]["in"] == "4.0000"


@pytest.mark.parametrize("obis", ["1-1:1.8.0*255", "1.7.0", "1.6.0", "1-0:2.8.0"])
@pytest.mark.parametrize("daily", [True, False])
def test_direction_cannot_authorize_non_profile_obis(owner_client, meter, power, obis, daily):
    data = f"meter_id,timestamp,value,obis\n{meter.meter_id},2026-01-01,4,{obis}\n".encode()
    power["col_direction"] = "obis"
    if daily:
        power.update(format_profile="daily_15min", interval_minutes=15, col_energy_start="2", values_count=1)
    preview = preview_csv(owner_client, "bad.csv", data, **power).data
    assert preview["errors"][0]["code"] == "unit_unsupported"
    assert "confirmation" not in preview
    assert upload_csv(owner_client, "bad.csv", data, confirmation="", **power).data["csv_decision"]["rejected"]
    assert not MeterReading.objects.exists()


@pytest.mark.parametrize("direction", ["", "flow"])
def test_separate_register_column_blocks_interval_import(owner_client, meter, power, direction):
    data = f"meter_id,timestamp,value,flow,OBIS\n{meter.meter_id},2026-01-01,4,in,1-1:1.8.0*255\n".encode()
    preview = preview_csv(owner_client, "register.csv", data, col_direction=direction, **power).data
    assert preview["errors"][0]["code"] == "unit_unsupported"
    assert "confirmation" not in preview


@pytest.mark.parametrize(("heading", "unit", "code"), [
    ("Instantaneous power kW", "kW", "unit_unsupported"),
    ("Average kW", "", "unit_missing"),
])
def test_unit_diagnostics_preserve_strongest_evidence(owner_client, meter, power, heading, unit, code):
    data = f"meter_id,timestamp,{heading},Unit\n{meter.meter_id},2026-01-01,4,{unit}\n".encode()
    preview = preview_csv(owner_client, "units.csv", data, **power).data
    assert [(e["code"], e["row"]) for e in preview["errors"]] == [(code, 2)]
    assert "confirmation" not in preview


def test_partial_unlabelled_power_profile_warns_about_duration(owner_client, meter):
    data = (f"{meter.meter_id},2026-01-01" + ",4" * 24).encode()
    fields = dict(zev_id=meter.zev_id, has_header=False, col_meter_id="0", col_timestamp="1", col_energy_start="2",
                  values_count=24, source_unit="average_kw", format_profile="daily_15min")
    partial = preview_csv(owner_client, "day.csv", data, interval_minutes=15, **fields).data
    full = preview_csv(owner_client, "day.csv", data, interval_minutes=60, **fields).data
    assert partial["check_profile_width"] and partial["total_kwh"]["in"] == "24.0000"
    assert "check_profile_width" not in full and full["total_kwh"]["in"] == "96.0000"


def test_rounding_is_independent_of_caller_context():
    from metering.importers.csv_units import KW, to_kwh

    with localcontext() as ctx:
        ctx.rounding = ROUND_UP
        assert to_kwh(Decimal("0.0002"), KW, 15) == Decimal("0.0000")
        assert to_kwh(Decimal("100000000"), KW, 15) == Decimal("25000000.0000")
        with pytest.raises(InvalidOperation, match="maximum"):
            to_kwh(Decimal("399999999.9998"), KW, 15)


@pytest.mark.parametrize("apartment", ["Apt 3", "Whg 2.1"])
def test_apartment_column_does_not_override_units(owner_client, meter, power, apartment):
    data = f"meter_id,timestamp,kW,Unit\n{meter.meter_id},2026-01-01,4,{apartment}\n".encode()
    assert preview_csv(owner_client, "unit.csv", data, **power).data["confirmation"]


def test_energy_label_must_agree_with_inferred_interval(owner_client, meter, power):
    del power["standard_interval_minutes"]
    power["source_unit"] = "interval_kwh"
    data = (f"meter_id,timestamp,kWh/15min\n{meter.meter_id},2026-01-01 00:00,4\n"
            f"{meter.meter_id},2026-01-01 00:30,4\n").encode()
    preview = preview_csv(owner_client, "units.csv", data, **power).data
    assert preview["errors"][0]["code"] == "unit_unsupported"
    assert "confirmation" not in preview
