"""IDs that SDAT imports skip, such as a vZEV's virtual metering point."""

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from audit.models import AuditEvent
from metering.importers import sdatch_importer
from metering.models import BoundaryMeter, ImportLog, MeterReading
from testing.factories import MeteringPointFactory, UserFactory, ZevFactory
from testing.helpers import authenticate
from testing.sdat import CONS_ID, PROD_ID, build_block, build_e66, observation, quarter_block
from zev.models import MeteringPoint, NonImportedMeterId, ZevAccessGrant

URL = "/api/v1/zev/non-imported-meter-ids/"
VIRTUAL_IN = "CH9999901234500000000000000000091"
VIRTUAL_OUT = "CH9999901234500000000000000000092"
START = "2025-06-02T22:00:00Z"
pytestmark = pytest.mark.django_db


def record(client, zev, meter_id):
    return client.post(URL, {"zev": str(zev.pk), "meter_id": meter_id}, format="json")


def deliver(client, zev, *blocks):
    response = client.post("/api/v1/metering/import/sdatch/", {
        "file": SimpleUploadedFile("delivery.xml", build_e66(blocks), content_type="application/xml"),
        "zev_id": str(zev.pk),
    }, format="multipart")
    assert response.status_code == 201
    return response.json()


def codes(log):
    return [issue["code"] for issue in log["issues"]]


# ── Recording ────────────────────────────────────────────────────────────────

def test_manager_records_several_ids_and_removes_one(zev, owner_client):
    first, second = (record(owner_client, zev, f" {value} ") for value in (VIRTUAL_IN, VIRTUAL_OUT))
    assert (first.status_code, second.status_code) == (201, 201)
    assert first.json()["meter_id"] == VIRTUAL_IN
    listed = owner_client.get(URL, {"zev_id": str(zev.pk)}).json()["results"]
    assert [row["meter_id"] for row in listed] == [VIRTUAL_IN, VIRTUAL_OUT]
    assert owner_client.delete(f"{URL}{first.json()['id']}/").status_code == 204
    assert list(zev.non_imported_meter_ids.values_list("meter_id", flat=True)) == [VIRTUAL_OUT]
    actions = AuditEvent.objects.filter(target_type="zev.NonImportedMeterId").values_list("action_type", flat=True)
    assert sorted(actions) == ["non_imported_meter_id.create", "non_imported_meter_id.create", "non_imported_meter_id.delete"]


@pytest.mark.parametrize("value", ["", VIRTUAL_IN[:-1], VIRTUAL_IN + "0", VIRTUAL_IN[:-2] + " 1"])
def test_only_a_complete_id_can_match_a_delivery(zev, owner_client, value):
    response = record(owner_client, zev, value)
    assert response.status_code == 400 and "meter_id" in response.json()


def test_communities_record_independently_but_only_once_each(zev, owner_client):
    NonImportedMeterId.objects.create(zev=ZevFactory(), meter_id=VIRTUAL_IN)
    assert record(owner_client, zev, VIRTUAL_IN).status_code == 201
    assert record(owner_client, zev, VIRTUAL_IN).status_code == 400
    with pytest.raises(ValidationError):  # A concurrent request passed the serializer check as well.
        NonImportedMeterId.objects.create(zev=zev, meter_id=VIRTUAL_IN)


def test_access_follows_the_community(zev, owner_client, api_client):
    entry = record(owner_client, zev, VIRTUAL_IN).json()
    viewer = UserFactory()
    ZevAccessGrant.objects.create(zev=zev, user=viewer, role="viewer")
    authenticate(api_client, viewer)
    assert api_client.get(URL).json()["count"] == 1
    assert record(api_client, zev, VIRTUAL_OUT).status_code == 403
    assert api_client.delete(f"{URL}{entry['id']}/").status_code == 403
    assert owner_client.patch(f"{URL}{entry['id']}/", {"meter_id": VIRTUAL_OUT}, format="json").status_code == 405
    foreign = ZevFactory()
    assert record(owner_client, foreign, VIRTUAL_OUT).status_code in (400, 403)
    hidden = NonImportedMeterId.objects.create(zev=foreign, meter_id=VIRTUAL_OUT)
    assert owner_client.get(f"{URL}{hidden.pk}/").status_code == 404
    assert owner_client.delete(f"{URL}{hidden.pk}/").status_code == 404


@pytest.mark.parametrize("field", ["meter_id", "secondary_meter_id"])
@pytest.mark.parametrize("same_community", [True, False])
def test_an_id_is_either_a_metering_point_or_not_imported(zev, owner_client, field, same_community):
    owner_of_point = zev if same_community else ZevFactory()
    MeteringPointFactory(zev=owner_of_point, **{"meter_id": CONS_ID, field: VIRTUAL_IN})
    response = record(owner_client, zev, VIRTUAL_IN)
    assert response.status_code == 400 and "meter_id" in response.json()

    NonImportedMeterId.objects.create(zev=owner_of_point, meter_id=VIRTUAL_OUT)
    response = owner_client.post("/api/v1/zev/metering-points/", {
        "zev": str(zev.pk), "meter_type": "consumption", "is_active": True, "meter_id": PROD_ID, field: VIRTUAL_OUT,
    }, format="json")
    assert response.status_code == 400 and field in response.json()
    point = MeteringPointFactory(zev=zev, meter_id=PROD_ID)
    setattr(point, field, VIRTUAL_OUT)
    with pytest.raises(ValidationError):
        point.save(update_fields=[field])


def test_the_grid_meter_of_a_physical_zev_can_be_skipped(zev, owner_client):
    zev.zev_type = "zev"
    zev.save()
    assert record(owner_client, zev, VIRTUAL_IN).status_code == 201
    BoundaryMeter.objects.create(zev=zev, meter_id=VIRTUAL_IN)
    BoundaryMeter.objects.create(zev=zev, meter_id=VIRTUAL_OUT)
    assert record(owner_client, zev, VIRTUAL_OUT).status_code == 201


# ── New Import ───────────────────────────────────────────────────────────────

def test_recorded_ids_are_skipped_beside_the_physical_readings(zev, owner_client):
    MeteringPointFactory(zev=zev, meter_id=CONS_ID)
    blocks = [
        quarter_block(CONS_ID, START, 4, doc="physical"),
        quarter_block(VIRTUAL_IN, START, 4, doc="virtual-in"),
        quarter_block(VIRTUAL_OUT, START, 4, doc="virtual-out", point="ProductionMeteringPoint"),
    ]
    assert deliver(owner_client, zev, *blocks)["result_status"] == "rejected"
    for meter_id in (VIRTUAL_IN, VIRTUAL_OUT):
        record(owner_client, zev, meter_id)

    log = deliver(owner_client, zev, *blocks)

    assert log["result_status"] == "accepted"
    assert (log["rows_total"], log["rows_imported"], log["result_counts"]["excluded"]) == (12, 4, 8)
    notes = [issue for issue in log["issues"] if issue["code"] == "non_imported_excluded"]
    assert [(note["meter_id"], note["block_id"], note["severity"]) for note in notes] == [
        (VIRTUAL_IN, "virtual-in", "info"), (VIRTUAL_OUT, "virtual-out", "info"),
    ]
    assert len(log["warnings"]) == 2 and not log["errors"]
    assert set(MeterReading.objects.values_list("metering_point__meter_id", flat=True)) == {CONS_ID}
    assert MeteringPoint.objects.filter(zev=zev).count() == 1


@pytest.mark.parametrize("old,new", [
    ("<rsm:Volume>1</rsm:Volume>", "<rsm:Volume>-1</rsm:Volume>"),
    ("8716867000030", "8716867000023"),
    ("22:15:00Z", "22:14:00Z"),
], ids=["value", "product", "interval"])
def test_a_flaw_in_a_skipped_block_does_not_stop_the_physical_readings(zev, owner_client, old, new):
    MeteringPointFactory(zev=zev, meter_id=CONS_ID)
    physical = quarter_block(CONS_ID, START, 1, doc="physical")
    end = "2025-06-02T22:15:00Z"
    virtual = build_block(VIRTUAL_IN, observation(1, "1"), doc="virtual", start=START, end=end)
    assert old in virtual
    record(owner_client, zev, VIRTUAL_IN)
    assert deliver(owner_client, zev, physical, virtual.replace(old, new))["result_status"] == "accepted"
    # The same flaw in a physical block still rejects the file.
    flawed = virtual.replace(old, new).replace(VIRTUAL_IN, CONS_ID)
    assert deliver(owner_client, zev, flawed)["result_status"] == "rejected"


@pytest.mark.parametrize("old,new,code", [
    ("KWH", "not-a-unit", "schema_invalid"),
    ("virtual", "v" * 36, "schema_invalid"),
])
def test_schema_and_block_id_checks_still_cover_skipped_blocks(zev, owner_client, old, new, code):
    record(owner_client, zev, VIRTUAL_IN)
    log = deliver(owner_client, zev, quarter_block(VIRTUAL_IN, START, 1, doc="virtual").replace(old, new))
    assert log["result_status"] == "rejected" and code in codes(log)


def test_a_file_with_only_skipped_blocks_is_unchanged(zev, owner_client):
    record(owner_client, zev, VIRTUAL_IN)
    log = deliver(owner_client, zev, quarter_block(VIRTUAL_IN, START, 4))
    assert (log["result_status"], codes(log)) == ("unchanged", ["non_imported_excluded"])
    assert not MeterReading.objects.exists()


def test_another_communitys_entry_does_not_apply(zev, owner_client):
    NonImportedMeterId.objects.create(zev=ZevFactory(), meter_id=VIRTUAL_IN)
    log = deliver(owner_client, zev, quarter_block(VIRTUAL_IN, START, 1))
    assert (log["result_status"], codes(log)) == ("rejected", ["unknown_meter"])


def test_an_id_removed_while_parsing_rejects_the_file(zev, owner_user):
    MeteringPointFactory(zev=zev, meter_id=CONS_ID)
    entry = NonImportedMeterId.objects.create(zev=zev, meter_id=VIRTUAL_IN)
    raw = build_e66([quarter_block(CONS_ID, START, 1, doc="a"), quarter_block(VIRTUAL_IN, START, 1, doc="b")])
    prepared = sdatch_importer.prepare_sdatch(SimpleUploadedFile("race.xml", raw), zev, owner_user)
    entry.delete()
    log = prepared.commit()
    assert log.result_status == "rejected"
    assert [issue["meter_id"] for issue in log.issues if issue["code"] == "unknown_meter"] == [VIRTUAL_IN]
    assert not MeterReading.objects.exists() and ImportLog.objects.count() == 1
