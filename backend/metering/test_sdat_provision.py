import json
from datetime import UTC, datetime
from io import BytesIO, StringIO
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction

from audit.models import AuditEvent
from metering.reception import intake, jobs
from metering.reception.models import SdatMandate, SdatReceiptProof, SdatRoute
from testing.factories import MeteringPointFactory, ZevFactory
from testing.sdat import CONS_ID, build_e66, quarter_block

POINT = "CH123456" + "0" * 25


@pytest.fixture
def spec(zev):
    window = dict(valid_from="2026-03-24T00:00:00Z", valid_to="2028-01-01T00:00:00Z")
    return dict(
        endpoint="central", web_enabled=True, sender="12X-PARTY-A-000K", receiver="12X-PARTY-B-000E",
        sender_role="MDR", receiver_role="CEM", process="E88", document_type="E66", profile="1p6",
        mandates=[dict(
            zev_id=str(zev.pk), source=POINT, direction="consumption", reference="private-ref",
            supply_from="2026-04-01", supply_to="2026-12-31", **window,
        )], **window,
    )


def run(action, payload):
    out = StringIO()
    with patch("sys.stdin", StringIO(json.dumps(payload))):
        call_command("sdat_route", action, stdout=out)
    assert "private" not in out.getvalue() and POINT not in out.getvalue()
    return json.loads(out.getvalue())


def test_provision_unknown_source_and_revoke_idempotently(spec, zev):
    result = run("provision", spec)
    grant = SdatMandate.objects.get(pk=result["mandate_ids"][0])
    assert grant.zev == zev and grant.source == POINT and not grant.allow_partition
    assert not zev.metering_points.exists()
    with pytest.raises(CommandError):
        run("provision", spec)
    for _ in range(2):
        run("revoke-mandate", {"id": str(grant.pk)})
        run("revoke-route", {"id": result["route_id"]})
    grant.refresh_from_db()
    assert grant.revoked_at and grant.route.revoked_at
    events = AuditEvent.objects.filter(action_type__startswith="sdat.", source="management_command")
    assert events.filter(zev=None).count() == events.filter(zev=zev).count() == 2
    assert "private-ref" not in str(list(events.values()))


@pytest.mark.parametrize("invalid", [
    {"password": "private"}, {"receiver": "private"}, {"sender_role": "DEA"}, {"process": "ERR"},
    {"receiver_role": "MDR"}, {"process": "C40"}, {"endpoint": "unbound", "web_enabled": False},
    {"document_type": "E31"}, {"profile": "1p3"}, {"web_enabled": "true"},
    {"valid_from": "2026-01-01T00:00:00"}, {"valid_to": "2026-12-01T00:00:00Z"},
])
def test_invalid_route_names_the_field_only(spec, invalid):
    with pytest.raises(CommandError) as error:
        run("provision", spec | invalid)
    field, message = next(iter(invalid)), str(error.value)
    assert "private" not in message
    assert {"password": "unknown field", "sender_role": "roles", "receiver_role": "roles",
            "valid_to": "mandates[0].valid_to"}.get(field, field) in message
    assert not SdatRoute.objects.exists()


def test_multiple_tenants_need_consent_from_each_and_unambiguous_grants(spec):
    first = spec["mandates"][0]
    other = first | {"zev_id": str(ZevFactory().pk), "allow_partition": True}
    spec["mandates"].append(other)
    first["allow_partition"] = True
    with pytest.raises(CommandError, match=r"mandates\[1\]\.source\.$"):
        run("provision", spec)
    other["source"] = "CH" + "1" * 31
    first["allow_partition"] = False
    with pytest.raises(CommandError):
        run("provision", spec)
    assert not SdatRoute.objects.exists()
    assert not AuditEvent.objects.filter(action_type__startswith="sdat.").exists()
    first["allow_partition"] = True
    assert len(run("provision", spec)["mandate_ids"]) == 2


def test_known_foreign_meter_refused(spec):
    MeteringPointFactory(meter_id=POINT)
    with pytest.raises(CommandError):
        run("provision", spec)


def test_add_mandate_preserves_existing_authority(spec):
    with patch("django.utils.timezone.now", return_value=datetime(2026, 7, 1, tzinfo=UTC)):
        result = run("provision", spec)
        route_id = result["route_id"]
        original = spec["mandates"][0]
        other = original | {"source": CONS_ID, "zev_id": str(ZevFactory().pk), "allow_partition": True}
        for invalid in [original, other, original | {"unexpected": True}]:
            with pytest.raises(CommandError):
                run("add-mandate", {"route_id": route_id, "mandate": invalid})
        run("revoke-route", {"id": route_id})
        with pytest.raises(CommandError):
            run("add-mandate", {"route_id": route_id, "mandate": original | {"source": CONS_ID}})
    assert str(SdatMandate.objects.get().pk) == result["mandate_ids"][0]
    assert AuditEvent.objects.filter(action_type="sdat.mandate_created").count() == 1


def test_revoked_mandate_can_be_replaced(spec):
    with patch("django.utils.timezone.now", return_value=datetime(2026, 7, 1, tzinfo=UTC)):
        result = run("provision", spec)
        run("revoke-mandate", {"id": result["mandate_ids"][0]})
        # The withdrawn grant refused splitting. Only current ones count.
        shared = spec["mandates"][0] | {"allow_partition": True}
        other = shared | {"source": CONS_ID, "zev_id": str(ZevFactory().pk)}
        for mandate in (shared, other):
            run("add-mandate", {"route_id": result["route_id"], "mandate": mandate})
    assert SdatMandate.objects.filter(revoked_at=None).count() == 2


@pytest.fixture
def quarantine(spec, zev):
    spec.update(receiver="12X-PARTY-C-0008", receiver_role="DEC")
    MeteringPointFactory(zev=zev, meter_id=CONS_ID)
    now = datetime(2026, 7, 1, tzinfo=UTC)
    with patch("django.utils.timezone.now", return_value=now):
        route = SdatRoute.objects.get(pk=run("provision", spec)["route_id"])
        raw = build_e66([quarter_block(CONS_ID, "2026-06-02T22:00:00Z", 1)])
        item = intake.receive(route, "ftpes", BytesIO(raw), transport_id="test", received_at=now)
        jobs.process(item.pk, item.revision)
        grant = run("add-mandate", {
            "route_id": str(route.pk), "mandate": spec["mandates"][0] | {"source": CONS_ID},
        })
        item.refresh_from_db()
        assert item.state == "quarantined" and not item.deliveries.exists()
        yield item, grant["mandate_id"]


@pytest.mark.parametrize("revoke", [False, True])
def test_operator_reinspects_quarantine_after_missing_mandate(quarantine, revoke):
    item, mandate_id = quarantine
    run("retry-receipt", {"id": str(item.pk)})
    if revoke:
        run("revoke-mandate", {"id": mandate_id})
    item.refresh_from_db()
    assert item.state == "queued" and item.attempt == 0
    jobs.process(item.pk, item.revision)
    item.refresh_from_db()
    if revoke:
        assert item.state == "quarantined" and not item.deliveries.exists()
    else:
        assert item.state == "stored" and item.deliveries.exists()


@pytest.mark.parametrize("change", ["expired", "purged"])
def test_retry_requires_retained_original(quarantine, change):
    item, _ = quarantine
    if change == "expired":
        item.expires_at = item.received_at
        item.save()
    else:
        intake.purge(item)
        item.save()
    with pytest.raises(CommandError):
        run("retry-receipt", {"id": str(item.pk)})


def test_database_enforces_proof_reference_per_route(spec, zev):
    first = run("provision", spec)["route_id"]
    second = run("provision", spec | {"endpoint": "second"})["route_id"]
    proof = dict(
        zev=zev, reference="same-reference", transmitted_at=datetime(2026, 6, 12, 9, tzinfo=UTC),
        received_at=datetime(2026, 6, 12, 10, tzinfo=UTC),
    )
    SdatReceiptProof.objects.create(route_id=first, sha256="a" * 64, **proof)
    with pytest.raises(IntegrityError), transaction.atomic():
        SdatReceiptProof.objects.create(route_id=first, sha256="b" * 64, **proof)
    SdatReceiptProof.objects.create(route_id=second, sha256="b" * 64, **proof)


def test_proof_bound_to_web_route_and_live_mandate(spec, zev):
    result = run("provision", spec)
    proof = dict(
        route_id=result["route_id"], zev_id=str(zev.pk), sha256="a" * 64, reference="private-proof",
        transmitted_at="2026-06-12T09:00:00Z", received_at="2026-06-12T10:00:00Z",
    )
    foreign = ZevFactory()
    with patch("django.utils.timezone.now", return_value=datetime(2026, 7, 1, tzinfo=UTC)):
        for invalid in [{"zev_id": str(foreign.pk)}, {"sha256": "bad"}, {"received_at": "2026-06-01T00:00:00Z"}]:
            with pytest.raises(CommandError):
                run("proof", proof | invalid)
        ref = run("proof", proof)["receipt_ref"]
        assert SdatReceiptProof.objects.get(pk=ref).zev == zev
        with pytest.raises(CommandError):
            run("proof", proof)
        run("revoke-mandate", {"id": result["mandate_ids"][0]})
        with pytest.raises(CommandError):
            run("proof", proof | {"reference": "another"})
    assert SdatReceiptProof.objects.count() == 1
