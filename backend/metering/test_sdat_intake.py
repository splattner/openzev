"""End-to-end reception boundaries. No external transport or broker is contacted."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from copy import copy
from datetime import UTC, date, datetime, timedelta
from hashlib import sha256
from io import BytesIO, StringIO
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from audit.models import AuditEvent
from config.logging import Event
from metering.importers import sdatch_importer
from metering.models import ImportLog, MeterReading, SdatDelivery, SdatIntake, SdatMandate, SdatReceiptProof, SdatRoute
from metering.reception import intake, jobs, routing, transport
from testing.factories import MeteringPointFactory, UserFactory, ZevFactory
from testing.helpers import authenticate
from testing.postgres import blocked_call
from testing.sdat import CONS_ID, PROD_ID, build_block, build_e66, observation
from zev import access
from zev.models import MeteringPoint, NonImportedMeterId, ZevAccessGrant

URL = "/api/v1/metering/sdat-intakes/"
WINDOW = dict(supply_from=date(2025, 1, 1), supply_to=date(2026, 12, 31))
pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def exchange_clock():
    # The 1p6 exchange window closes in April 2027.
    with patch("django.utils.timezone.now", return_value=datetime(2026, 12, 23, 12, tzinfo=UTC)):
        yield


def xml(*sources):
    return build_e66([
        build_block(source, observation(1, "1"), doc=f"block-{n}", end="2025-06-02T22:15:00Z")
        for n, source in enumerate(sources or [CONS_ID])
    ])


def grant(route, zev, source, *, allow_partition=True):
    return route.mandates.create(
        zev=zev, source=source, direction="consumption", reference="private-reference",
        allow_partition=allow_partition, valid_from=route.valid_from, valid_to=route.valid_to, **WINDOW,
    )


@pytest.fixture
def route(zev):
    route = SdatRoute.objects.create(
        endpoint="inbox", web_enabled=True, sender="12X-PARTY-A-000K", receiver="12X-PARTY-C-0008",
        sender_role="MDR", receiver_role="DEC", document_type="E66", process="E88", profile="1p6",
        valid_from=timezone.now() - timedelta(days=1000), valid_to=timezone.now() + timedelta(days=1000),
    )
    grant(route, zev, CONS_ID)
    MeteringPointFactory(zev=zev, meter_id=CONS_ID)
    return route


def start(client, route, zev, data, **params):
    return client.post(URL, {
        "route_id": str(route.pk), "zev_id": str(zev.pk), "period_start": "2025-06-03",
        "period_end": "2025-06-03", "length": len(data), "sha256": sha256(data).hexdigest(), **params,
    }, format="json")


def put(client, url, data, offset=0, total=None):
    return client.put(
        url + "chunks/", data, content_type="application/octet-stream",
        HTTP_CONTENT_RANGE=f"bytes {offset}-{offset + len(data) - 1}/{total or len(data)}",
        HTTP_X_CHUNK_SHA256=sha256(data).hexdigest(),
    )


def upload(client, route, zev, data, **params):
    created = start(client, route, zev, data, **params)
    assert created.status_code == 201, created.content
    url = f"{URL}{created.json()['id']}/"
    assert put(client, url, data).status_code == 200
    response = client.post(url + "complete/")
    assert response.status_code == 202 and response["Location"] == url
    return SdatIntake.objects.get(pk=created.json()["id"])


def run(item):
    jobs.process(item.pk, item.revision)
    item.refresh_from_db()


def pickup(route, data):
    return intake.receive(
        route, "ftpes", BytesIO(data), transport_id=str(uuid4()), received_at=timezone.now(),
    )


def test_chunk_replay_and_scoped_status(route, zev, owner_client, owner_user):
    data = xml()
    created = start(owner_client, route, zev, data).json()
    url = f"{URL}{created['id']}/"
    assert not created["processing"]
    for _ in range(2):
        assert put(owner_client, url, data[:30], 0, len(data)).json()["offset"] == 30
    assert put(owner_client, url, b"x" * 30, 0, len(data)).status_code == 409
    assert owner_client.post(url + "complete/").status_code == 409
    assert put(owner_client, url, data[30:], 30, len(data)).status_code == 200
    other = UserFactory()
    viewer = APIClient()
    authenticate(viewer, other)
    assert viewer.get(url).status_code == 403
    ZevAccessGrant.objects.create(zev=zev, user=other, role="viewer")
    authenticate(viewer, other)
    status = viewer.get(url).json()
    assert status["actions"] == [] and status["upload_sha256"] is None
    assert viewer.post(url + "complete/").status_code == 403
    assert owner_client.post(url + "complete/").status_code == 202
    item = SdatIntake.objects.get(pk=created["id"])
    run(item)
    assert item.state == "stored"
    assert b"".join(intake.original(item)) == data
    status = owner_client.get(url).json()
    assert status["processing"] and item.deliveries.exists()
    assert owner_client.post(url + "cancel/").status_code == 409
    assert SdatDelivery.objects.count() == 1


@pytest.mark.parametrize("data,params,error", [
    (xml(), {"sha256": "0" * 64}, "checksum"),
    (xml(), {"period_end": "2025-06-02", "period_start": "2025-06-01"}, "wrong_period"),
    (xml().replace(b"PARTY-A", b"PARTY-D"), {}, "wrong_route"),
    (xml().replace(b"2025-06-05T15:40:05Z", b"2027-01-01T00:00:00Z"), {}, "future_document"),
    (build_e66([build_block(CONS_ID, observation(1, "1"), point="ExchangeMeteringPoint", end="2025-06-02T22:15:00Z")]),
     {}, "exchange_point"),
    (xml(PROD_ID), {}, "routing"),
])
def test_rejection_names_what_the_uploader_can_correct(route, zev, owner_client, data, params, error):
    item = upload(owner_client, route, zev, data, **params)
    run(item)
    status = owner_client.get(f"{URL}{item.pk}/").json()
    assert (status["state"], status["error"]) == ("rejected", error)
    assert not item.chunks.exists()


def test_duplicate_across_channels_and_conflicting_document(route, zev, owner_client):
    item = pickup(route, xml())
    run(item)
    repeated = upload(owner_client, route, zev, xml())
    run(repeated)
    assert repeated.state == "duplicate" and repeated.duplicate_of == item
    assert repeated.received_at >= item.received_at and not repeated.chunks.exists()
    different = pickup(route, xml().replace(b">1</rsm:Volume>", b">2</rsm:Volume>"))
    run(different)
    assert different.state == "quarantined" and SdatDelivery.objects.count() == 1
    assert different.error == "document_conflict"
    # The uploader must not learn that another copy exists.
    probe = upload(owner_client, route, zev, xml().replace(b">1</rsm:Volume>", b">2</rsm:Volume>"))
    run(probe)
    assert (probe.state, probe.error) == ("rejected", "routing")


def test_duplicate_is_recognised_after_the_original_was_purged(route):
    item = pickup(route, xml())
    run(item)
    jobs.consume(item.deliveries.get().pk)
    assert not item.chunks.exists()
    repeated = pickup(route, xml())
    run(repeated)
    assert repeated.state == "duplicate" and repeated.duplicate_of == item
    assert ImportLog.objects.count() == 1


def test_central_split_is_all_or_nothing_and_opaque(route, owner_client, zev):
    other = ZevFactory()
    MeteringPointFactory(zev=other, meter_id=PROD_ID)
    data = xml(CONS_ID, PROD_ID)
    missing = pickup(route, data)
    run(missing)
    assert missing.state == "quarantined" and not missing.deliveries.exists()
    assert missing.chunks.exists()
    second = grant(route, other, PROD_ID, allow_partition=False)
    denied = pickup(route, data)
    run(denied)
    assert denied.state == "quarantined" and not denied.deliveries.exists()
    second.allow_partition = True
    second.save()
    allowed = pickup(route, data)
    run(allowed)
    assert allowed.state == "stored" and allowed.deliveries.count() == 2
    ours = allowed.deliveries.get(zev=zev)
    theirs = allowed.deliveries.get(zev=other)
    assert ours.sha256 != theirs.sha256
    listing = owner_client.get(URL, {"zev_id": zev.pk})
    assert listing.json()["items"][0]["id"] == str(ours.pk)
    for secret in (PROD_ID, str(theirs.pk), str(allowed.pk), allowed.sha256, str(other.pk)):
        assert secret.encode() not in listing.content
    assert owner_client.get(f"{URL}{theirs.pk}/").status_code == 404
    assert owner_client.get(f"{URL}{allowed.pk}/").status_code == 404


def test_foreign_last_block_rejects_even_for_joint_manager(route, zev, owner_user, owner_client):
    other = ZevFactory(owner=owner_user)
    grant(route, other, PROD_ID)
    authenticate(owner_client, owner_user)
    item = upload(owner_client, route, zev, xml(CONS_ID, PROD_ID))
    run(item)
    assert item.state == "rejected" and not item.chunks.exists() and not item.deliveries.exists()
    assert PROD_ID.encode() not in owner_client.get(f"{URL}{item.pk}/").content
    assert PROD_ID not in str(list(AuditEvent.objects.filter(action_type__startswith="sdat.").values()))


@pytest.mark.parametrize("reason", ["sender", "receiver", "process", "revoked", "disabled", "authority", "schema", "gzip"])
def test_revocation_and_rejection(route, zev, owner_client, reason):
    data = {
        "sender": xml().replace(b"PARTY-A", b"PARTY-D"),
        "receiver": xml().replace(b"PARTY-C", b"PARTY-D"),
        "process": xml().replace(b"ebIXCode>E88</rsm:ebIXCode", b"VSENationalCode>C38</rsm:VSENationalCode"),
        "schema": xml().replace(b">KWH<", b">secret-value<"),
        "gzip": b"\x1f\x8bcorrupt",
    }.get(reason, xml())
    item = upload(owner_client, route, zev, data)
    if reason == "revoked":
        route.mandates.update(revoked_at=timezone.now())
    if reason == "disabled":
        zev.disabled_at = timezone.now()
        zev.save()
    if reason == "authority":
        ZevAccessGrant.objects.filter(zev=zev).delete()
    run(item)
    assert item.state == "rejected" and not item.deliveries.exists()
    assert not item.chunks.exists()


def test_unknown_source_waits_for_confirmation(route, zev, owner_client):
    grant(route, zev, PROD_ID)
    item = upload(owner_client, route, zev, xml(PROD_ID))
    run(item)
    assert owner_client.get(f"{URL}{item.pk}/").json()["state"] == "needs_mapping"
    url = f"{URL}{item.pk}/mappings/"
    proposal = owner_client.get(url).json()[0]
    assert proposal["source"] == PROD_ID
    other = MeteringPointFactory()
    assert owner_client.post(url, {"proposal_id": proposal["id"], "point_id": str(other.pk)}, format="json").status_code == 403
    point = MeteringPoint.objects.get(meter_id=CONS_ID)
    count = MeteringPoint.objects.count()
    assert owner_client.post(url, {"proposal_id": proposal["id"], "point_id": str(point.pk)}, format="json").status_code == 202
    status = owner_client.get(f"{URL}{item.pk}/").json()
    assert status["state"] == "stored" and status["processing"] and not status["proposals"]
    assert item.deliveries.get().manifest[0]["point_id"] == str(point.pk)
    assert SdatIntake.objects.count() == 1 and MeteringPoint.objects.count() == count
    assert not zev.participants.exists()


def test_late_upload_requires_digest_bound_evidence(route, zev, owner_client):
    data = xml()
    received = timezone.now() - timedelta(days=7)
    proof = SdatReceiptProof.objects.create(
        route=route, zev=zev, received_at=received, transmitted_at=received - timedelta(minutes=1),
        reference="operator-proof", sha256=sha256(data).hexdigest(),
    )
    assert start(owner_client, route, zev, b"changed", receipt_ref=str(proof.pk)).status_code == 403
    item = upload(owner_client, route, zev, data, receipt_ref=str(proof.pk))
    run(item)
    assert item.state == "stored" and item.proof == "operator-proof"
    assert item.transmitted_at < item.received_at == received < item.created_at <= item.sealed_at


def test_worker_loss_and_cancel_fence_stale_publish(route, zev, owner_client):
    item = upload(owner_client, route, zev, xml())
    worker = jobs.claim(item.pk, item.revision)
    assert jobs.claim(item.pk, item.revision) is None
    header, blocks = routing.inspect(worker)
    SdatIntake.objects.filter(pk=item.pk).update(due_at=timezone.now() - timedelta(seconds=1))
    replacement = jobs.claim(item.pk, worker.revision)
    assert replacement.token != worker.token
    routing.adopt(item.pk, worker.token, header, blocks)
    assert not item.deliveries.exists()
    assert owner_client.post(f"{URL}{item.pk}/cancel/").status_code == 200
    routing.adopt(item.pk, replacement.token, header, blocks)
    assert not item.chunks.exists() and not item.deliveries.exists()


def test_recovery_after_broker_and_worker_failure(route, zev, owner_client, django_capture_on_commit_callbacks):
    with patch("metering.tasks.process_sdat_intake.delay", side_effect=OSError):
        with django_capture_on_commit_callbacks(execute=True):
            item = upload(owner_client, route, zev, xml())
    with patch.object(jobs, "inspect", side_effect=OSError):
        run(item)
    assert item.state == "queued" and item.error == "worker"
    SdatIntake.objects.filter(pk=item.pk).update(attempt=intake.MAX_ATTEMPTS, due_at=timezone.now())
    run(item)
    assert item.state == "failed"
    assert owner_client.post(f"{URL}{item.pk}/resume/").status_code == 202
    item.refresh_from_db()
    run(item)
    assert item.state == "stored"


def test_expiry_and_restore_invalidate_work(route, zev, owner_client):
    item = upload(owner_client, route, zev, xml())
    done = pickup(route, xml())
    run(done)
    assert done.document_key
    routing.invalidate_for_restore(zev.pk)
    jobs.process(item.pk, item.revision)
    assert not SdatIntake.objects.filter(pk=item.pk).exists() and not SdatDelivery.objects.exists()
    assert not SdatMandate.objects.filter(revoked_at=None).exists()
    # The restored readings may lack this document, so a renewed route accepts it again.
    grant(route, zev, CONS_ID)
    again = pickup(route, xml())
    run(again)
    assert again.state == "stored"
    staged = pickup(route, xml())
    SdatIntake.objects.filter(pk=staged.pk).update(expires_at=timezone.now())
    jobs.sweep()
    staged.refresh_from_db()
    assert staged.state == "expired" and not staged.chunks.exists()


def test_future_creation_and_edition_cutover(route):
    from dataclasses import replace

    item = pickup(route, xml())
    header, _ = routing.inspect(item)
    with pytest.raises(intake.Refused):
        routing.check_header(item, route, replace(header, created_at=item.received_at + timedelta(seconds=1)))
    item.received_at = datetime(2027, 4, 12, 22, tzinfo=UTC)  # midnight in Switzerland
    with pytest.raises(intake.Refused):
        routing.check_header(item, route, header)
    item.transmitted_at = item.received_at - timedelta(seconds=1)
    routing.check_header(item, route, header)


def test_partial_gateway_copy_can_restart_after_expiry(route):
    data = xml()
    evidence = dict(transport_id="stable", received_at=timezone.now())
    item = intake.reserve(
        route_id=route.pk, channel="ftpes_push", length=len(data), sha256=sha256(data).hexdigest(), **evidence,
    )
    intake.append(item.pk, 0, len(data), sha256(data[:16]).hexdigest(), data[:16])
    SdatIntake.objects.filter(pk=item.pk).update(expires_at=timezone.now())
    jobs.sweep()
    restarted = intake.receive(route, "ftpes_push", BytesIO(data), **evidence)
    assert restarted.pk == item.pk and restarted.state == "queued"
    assert b"".join(intake.original(restarted)) == data


def test_purged_central_delivery_is_inaccessible(route, owner_client):
    item = pickup(route, xml())
    run(item)
    url = f"{URL}{item.deliveries.get().pk}/"
    assert owner_client.get(url).status_code == 200
    SdatIntake.objects.filter(pk=item.pk).update(expires_at=timezone.now())
    jobs.sweep()
    assert owner_client.get(url).status_code == 404
    assert item.deliveries.get().consumer_error == "original_expired"


def test_rejected_readings_return_completed_import_protocol(route, zev, owner_client):
    # One observation for two intervals passes reception but fails readings validation.
    item = upload(owner_client, route, zev, xml().replace(b"22:15:00Z", b"22:30:00Z"))
    run(item)
    item.deliveries.update(consumer_due_at=timezone.now())
    jobs.consume(item.deliveries.get().pk)
    status = owner_client.get(f"{URL}{item.pk}/").json()
    assert status["consumed_at"] and status["consumer_error"] == "readings_rejected"
    assert not status["processing"] and "resume" not in status["actions"]
    assert ImportLog.objects.get(pk=status["result_id"]).result_status == "rejected"
    assert not MeterReading.objects.exists()


def test_consumer_exhaustion_manual_recovery_and_replay(route, zev, owner_client):
    item = upload(owner_client, route, zev, xml())
    run(item)
    delivery = item.deliveries.get()
    with patch("metering.reception.delivery.consume_readings", side_effect=OSError):
        for _ in range(intake.MAX_ATTEMPTS):
            item.deliveries.update(consumer_due_at=timezone.now())
            jobs.consume(delivery.pk)
    delivery.refresh_from_db()
    assert delivery.consumer_error == "consumer_failed"
    status = owner_client.get(f"{URL}{item.pk}/").json()
    assert not status["processing"] and "resume" in status["actions"]
    url = f"{URL}{item.pk}/resume/"
    assert owner_client.post(url).status_code == 202
    jobs.consume(delivery.pk)
    delivery.refresh_from_db()
    assert delivery.consumed_at and not delivery.consumer_error
    assert owner_client.post(url).status_code == 409


def test_poll_only_captures_completed_object_once(route, settings, tmp_path):
    settings.SDAT_TRANSPORTS = {"inbox": {"kind": "gateway", "directory": str(tmp_path), "protocol": "sftp"}}
    tmp_path.chmod(0o700)
    source = tmp_path / "ready.xml"
    source.write_bytes(xml())
    source.chmod(0o600)
    received = datetime(2026, 6, 1, tzinfo=UTC)
    stamp = received.timestamp()
    os.utime(source, (stamp, stamp))
    for _ in range(2):
        SdatRoute.objects.update(next_poll=timezone.now())
        jobs.collect(route.pk)
    item = SdatIntake.objects.get()
    route.refresh_from_db()
    assert route.poll_error == ""
    assert item.channel == "sftp_push" and item.state == "queued"
    assert item.received_at == received and source.exists()


def test_failing_file_reports_its_reason_and_lets_later_files_through(route, settings):
    settings.SDAT_TRANSPORTS = {"inbox": {"kind": "ftpes"}}
    cache.clear()
    calls = []

    def poll(config, receive, *, seen, failures):
        def download(obj, write):
            calls.append(obj.name)
            if obj.name == "a.xml":
                raise ConnectionResetError("private.xml")
            write(xml())

        objects = [transport._Object(name, len(xml()), "1", timezone.now()) for name in ("a.xml", "b.xml")]
        try:
            return transport._collect(config, objects, download, receive, seen, failures)
        except ConnectionResetError as exc:
            raise transport.TransportError(type(exc).__name__, type(exc)) from None

    with patch.object(jobs.transport, "poll", side_effect=poll), patch.object(jobs, "mark_job_failed") as alert:
        for expected in (0, 1):
            SdatRoute.objects.update(next_poll=timezone.now())
            jobs.collect(route.pk)
            assert SdatIntake.objects.count() == alert.call_count == expected
    route.refresh_from_db()
    assert route.poll_error == "ConnectionResetError"
    assert route.next_poll == timezone.now() + jobs.POLL_BACKOFF
    assert calls == ["a.xml", "b.xml", "a.xml"]
    event = AuditEvent.objects.get(action_type="sdat.poll")
    assert event.summary == "SDAT pickup failed." and event.metadata_json["error"] == "ConnectionResetError"


def test_split_gzip_magic_does_not_evade_size_limit(route, zev, owner_client):
    length = intake.GZIP_LIMIT + 1
    url = f"{URL}{start(owner_client, route, zev, b'x', length=length).json()['id']}/"
    assert put(owner_client, url, b"\x1f", 0, length).status_code == 413
    assert SdatIntake.objects.get().offset == 0


def test_central_recovery_requires_live_authority(route, django_capture_on_commit_callbacks):
    item = pickup(route, xml())

    def retry():
        with patch("sys.stdin", StringIO(json.dumps({"id": str(item.pk)}))):
            call_command("sdat_route", "retry-receipt", stdout=StringIO())

    with pytest.raises(CommandError):
        retry()
    SdatIntake.objects.filter(pk=item.pk).update(attempt=intake.MAX_ATTEMPTS)
    with patch.object(jobs.logger, "warning") as warning, django_capture_on_commit_callbacks(execute=True):
        run(item)
    assert item.state == "failed"
    warning.assert_called_once_with(Event.SDAT_REVIEW, extra={"job_id": item.pk})
    retry()
    item.refresh_from_db()
    assert item.state == "queued" and item.attempt == 0
    assert AuditEvent.objects.filter(action_type="sdat.queued", source="management_command", zev=None).exists()
    route.mandates.update(revoked_at=timezone.now())
    run(item)
    assert item.state == "quarantined" and not item.deliveries.exists()
    with pytest.raises(CommandError):
        retry()
    SdatIntake.objects.filter(pk=item.pk).update(state="failed")
    route.revoked_at = timezone.now()
    route.save()
    with pytest.raises(CommandError):
        retry()


def test_only_failures_an_operator_must_resolve_send_an_alert(route, zev, owner_client, settings):
    from metering.tasks import consume_sdat_readings, process_sdat_intake

    settings.JOB_FAILURE_ALERT_EMAIL = "operator@example.org"
    cache.clear()
    broken = xml().replace(b">KWH<", b">secret-value<")
    with patch("config.job_alerts.send_job_alert.apply_async") as send:
        rejected = upload(owner_client, route, zev, broken)
        process_sdat_intake.apply(args=[str(rejected.pk), rejected.revision])
        stored = upload(owner_client, route, zev, xml())
        process_sdat_intake.apply(args=[str(stored.pk), stored.revision])
        delivery = stored.deliveries.get()
        route.mandates.update(revoked_at=timezone.now())
        consume_sdat_readings.apply(args=[str(delivery.pk)])
        delivery.refresh_from_db()
        assert delivery.consumer_error == "not_authorised"
        send.assert_not_called()
        quarantined = pickup(route, broken)
        process_sdat_intake.apply(args=[str(quarantined.pk), quarantined.revision])
        SdatDelivery.objects.update(consumer_error="", consumer_attempt=intake.MAX_ATTEMPTS, consumer_due_at=timezone.now())
        consume_sdat_readings.apply(args=[str(delivery.pk)])
    assert [call.kwargs["args"][0] for call in send.call_args_list] == [process_sdat_intake.name, consume_sdat_readings.name]


def test_reserved_capacity_released_on_cancel(route, zev, owner_client):
    for _ in range(2):
        reservation = start(owner_client, route, zev, b"x", length=500_000_000)
        assert reservation.status_code == 201
    assert start(owner_client, route, zev, b"x").status_code == 429
    assert owner_client.post(f"{URL}{reservation.json()['id']}/cancel/").status_code == 200
    assert start(owner_client, route, zev, b"x").status_code == 201


def test_disabled_community_cannot_cancel(route, owner_client, zev):
    item = upload(owner_client, route, zev, xml())
    zev.disabled_at = timezone.now()
    zev.save()
    url = f"{URL}{item.pk}/"
    assert "cancel" not in owner_client.get(url).json()["actions"]
    assert owner_client.post(url + "cancel/").status_code == 403
    item.refresh_from_db()
    assert item.state == "queued" and item.chunks.exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="requires PostgreSQL row locks")
def test_cancel_rechecks_management_after_wait(route, zev, owner_client, owner_user):
    with patch("metering.reception.intake.dispatch"):
        item = upload(owner_client, route, zev, xml())
    assert access.can_manage(owner_user, zev)
    request = SimpleNamespace(user=owner_user)
    with ThreadPoolExecutor(max_workers=1) as pool:
        with transaction.atomic():
            access.lock_zevs(zev)
            pending = blocked_call(pool, lambda: intake.control(item, "cancel", request), "zev_zev")
            ZevAccessGrant.objects.filter(zev=zev, user=owner_user).delete()
        with pytest.raises(intake.Refused):
            pending.result(timeout=10)
    item.refresh_from_db()
    assert item.state == "queued" and item.chunks.exists()


@pytest.mark.parametrize("consume_first", [True, False])
def test_independent_pickup_recovers_unconsumed_web_delivery(route, zev, owner_client, owner_user, consume_first):
    web = upload(owner_client, route, zev, xml())
    run(web)
    stale = web.deliveries.get()
    if consume_first:
        owner_user.is_active = False
        owner_user.save()
        jobs.consume(stale.pk)
        stale.refresh_from_db()
        assert stale.consumer_error == "uploader_access"
    central = pickup(route, xml())
    run(central)
    web.refresh_from_db()
    assert web.state == "duplicate" and web.duplicate_of == central
    assert not web.chunks.exists() and not web.deliveries.exists()
    if not consume_first:
        owner_user.is_active = False
        owner_user.save()
    jobs.consume(stale.pk)
    jobs.consume(central.deliveries.get().pk)
    assert MeterReading.objects.count() == ImportLog.objects.count() == 1


def replace_route(route, *, expired=False):
    replacement = copy(route)
    replacement.pk = uuid4()
    if expired:
        route.valid_to = timezone.now()
        replacement.endpoint = "replacement"
    else:
        route.revoked_at = timezone.now()
    route.save()
    replacement.save(force_insert=True)
    return replacement


@pytest.mark.parametrize("expired", [True, False])
def test_fresh_pickup_rescues_pending_delivery_after_route_change(route, zev, expired):
    first = pickup(route, xml())
    run(first)
    stale = first.deliveries.get()
    replacement = replace_route(route, expired=expired)
    jobs.consume(stale.pk)
    stale.refresh_from_db()
    assert stale.consumer_error == "not_authorised"
    unauthorised = pickup(replacement, xml())
    run(unauthorised)
    assert unauthorised.state == "quarantined" and first.deliveries.filter(pk=stale.pk).exists()
    grant(replacement, zev, CONS_ID)
    fresh = pickup(replacement, xml())
    run(fresh)
    first.refresh_from_db()
    assert first.state == "duplicate" and first.duplicate_of == fresh
    assert not first.chunks.exists() and not first.deliveries.exists()
    assert fresh.state == "stored"
    jobs.consume(stale.pk)
    jobs.consume(fresh.deliveries.get().pk)
    assert MeterReading.objects.count() == ImportLog.objects.count() == 1


@pytest.mark.parametrize("changed_partition", [True, False])
def test_route_replacement_requires_same_partition_and_no_partial_result(route, zev, changed_partition):
    other = ZevFactory()
    if changed_partition:
        MeteringPoint.objects.filter(meter_id=CONS_ID).update(meter_id="unmatched")
    grant(route, other, PROD_ID)
    data = xml(CONS_ID, PROD_ID)
    first = pickup(route, data)
    run(first)
    if not changed_partition:
        jobs.consume(first.deliveries.get(zev=zev).pk)
    replacement = replace_route(route)
    grant(replacement, other if changed_partition else zev, CONS_ID)
    grant(replacement, zev if changed_partition else other, PROD_ID)
    fresh = pickup(replacement, data)
    run(fresh)
    assert fresh.state == "quarantined"
    assert fresh.error == ("document_conflict" if changed_partition else "document_pending")
    first.refresh_from_db()
    assert first.state == "stored" and first.deliveries.count() == 2
    assert MeterReading.objects.count() == ImportLog.objects.count() == (0 if changed_partition else 1)


def test_completed_web_result_survives_pickup_and_route_expiry(route, zev, owner_client):
    web = upload(owner_client, route, zev, xml())
    run(web)
    jobs.consume(web.deliveries.get().pk)
    central = pickup(route, xml())
    run(central)
    assert central.state == "duplicate" and central.duplicate_of == web
    route.revoked_at = timezone.now()
    route.save()
    status = owner_client.get(f"{URL}{web.pk}/").json()
    assert status["consumed_at"] and status["result_id"] == str(ImportLog.objects.get().pk)
    assert not status["processing"] and not status["actions"]


def test_single_poll_routes_both_processes_and_quarantines_unmatched(route, settings, zev):
    other = copy(route)
    other.pk, other.process = uuid4(), "C38"
    other.next_poll = timezone.now()
    SdatRoute.objects.update(next_poll=timezone.now())
    other.save(force_insert=True)
    grant(other, zev, CONS_ID)
    settings.SDAT_TRANSPORTS = {"inbox": {"kind": "ftpes"}}
    data = xml().replace(b'BusinessReasonType codeListAgency', b'BusinessReasonType codeListID="VSE" codeListAgency')
    files = [
        data,
        data.replace(b"<rsm:ebIXCode>E88</rsm:ebIXCode>", b"<rsm:VSENationalCode>C38</rsm:VSENationalCode>")
        .replace(b"DERIVED-DOC", b"DERIVED-INFO"),
        data.replace(b"PARTY-A", b"PARTY-D"),
        b"broken",
    ]

    def poll(config, receive, *, seen, failures):
        for i, raw in enumerate(files):
            if not seen(str(i)):
                receive(BytesIO(raw), transport_id=str(i), received_at=timezone.now())

    with patch.object(jobs.transport, "poll", side_effect=poll) as pickup_files:
        jobs.collect(route.pk)
        jobs.collect(other.pk)
        assert pickup_files.call_count == 1
        SdatRoute.objects.update(next_poll=timezone.now())
        jobs.collect(other.pk)
    assert SdatIntake.objects.count() == len(files)
    for entry in SdatIntake.objects.all():
        run(entry)
    assert set(SdatIntake.objects.filter(state="stored").values_list("route__process", flat=True)) == {"E88", "C38"}
    assert SdatIntake.objects.filter(state="quarantined").count() == 2


def test_mapping_precedes_fifty_newer_receipts(route, zev, owner_client):
    grant(route, zev, PROD_ID)
    item = upload(owner_client, route, zev, xml(PROD_ID))
    run(item)
    later = timezone.now() + timedelta(minutes=1)
    SdatIntake.objects.bulk_create([
        SdatIntake(route=route, zev=zev, channel="web", created_at=later,
                   transport_id=str(uuid4()), length=100, sha256="a"*64, state="cancelled",
                   purged_at=later, expires_at=later + timedelta(days=1))
        for _ in range(50)
    ])
    rows = owner_client.get(URL, {"zev_id": str(zev.pk)}).json()["items"]
    assert len(rows) == 50 and rows[0]["id"] == str(item.pk) and "map" in rows[0]["actions"]


@pytest.mark.django_db(transaction=True)
@pytest.mark.skipif(connection.vendor != "postgresql", reason="requires PostgreSQL row locks")
def test_only_one_worker_claims_a_due_delivery(route):
    with patch("metering.reception.intake.dispatch"):
        item = pickup(route, xml())
    run(item)
    pk = item.deliveries.get().pk
    with ThreadPoolExecutor(max_workers=1) as pool, patch("metering.reception.delivery.consume_readings") as consume:
        with transaction.atomic():
            SdatDelivery.objects.select_for_update().get(pk=pk)
            pending = blocked_call(pool, lambda: jobs.consume(pk), "metering_sdatdelivery")
            jobs.consume(pk)
        pending.result(timeout=10)
        consume.assert_called_once_with(pk, attempt=1)
        assert item.deliveries.get().consumer_attempt == 1


def test_expired_attempt_cannot_fail_its_successor(route):
    item = pickup(route, xml())
    run(item)
    pk = item.deliveries.get().pk

    def superseded(pk, *, attempt):
        item.deliveries.update(consumer_attempt=attempt + 1)
        raise intake.Refused()

    with patch("metering.reception.delivery.consume_readings", side_effect=superseded):
        jobs.consume(pk)
    assert item.deliveries.get().consumer_error == ""


def second_manager(zev):
    client = APIClient()
    user = UserFactory()
    ZevAccessGrant.objects.create(zev=zev, user=user, role="manager")
    authenticate(client, user)
    return client, user


@pytest.mark.parametrize("uploads,length", [(intake.WEB_SESSIONS, 1), (2, 500_000_000)])
def test_one_community_cannot_use_up_a_shared_route(route, zev, owner_client, uploads, length):
    other = ZevFactory()
    grant(route, other, PROD_ID)
    client, _ = second_manager(other)
    for _ in range(uploads):
        assert start(owner_client, route, zev, b"x", length=length).status_code == 201
    refused = start(owner_client, route, zev, b"x")
    assert (refused.status_code, refused.json()["code"]) == (429, "capacity")
    assert start(client, route, other, xml(PROD_ID)).status_code == 201
    assert pickup(route, xml()).state == "queued"


def test_web_uploads_together_leave_room_for_central_pickup(route, zev, owner_client):
    with patch.object(intake, "WEB_BYTES", 10):
        assert start(owner_client, route, zev, b"x" * 10).status_code == 201
        assert start(owner_client, route, zev, b"x").status_code == 429
        assert pickup(route, xml()).state == "queued"
    with patch.object(intake, "TOTAL_BYTES", 10), pytest.raises(intake.Refused, match="capacity"):
        pickup(route, xml())


def test_colleague_replaces_an_upload_whose_uploader_lost_access(route, zev, owner_client):
    client, uploader = second_manager(zev)
    item = upload(client, route, zev, xml())
    run(item)
    url = f"{URL}{item.pk}/"
    assert "cancel" not in owner_client.get(url).json()["actions"]
    ZevAccessGrant.objects.filter(user=uploader).delete()
    jobs.consume(item.deliveries.get().pk)
    status = owner_client.get(url).json()
    assert (status["consumer_error"], status["actions"]) == ("uploader_access", ["cancel"])
    cancelled = owner_client.post(url + "cancel/")
    assert cancelled.status_code == 200
    assert (cancelled.json()["state"], cancelled.json()["consumer_error"]) == ("cancelled", "")
    again = upload(owner_client, route, zev, xml())
    run(again)
    jobs.consume(again.deliveries.get().pk)
    assert MeterReading.objects.count() == 1


def test_rejection_during_inspection_names_the_lost_access(route, zev, owner_client):
    client, uploader = second_manager(zev)
    item = upload(client, route, zev, xml())
    ZevAccessGrant.objects.filter(user=uploader).delete()
    run(item)
    assert (item.state, item.error) == ("rejected", "uploader_access")


@pytest.mark.parametrize("central", [True, False])
def test_changed_point_can_be_assigned_again(route, zev, owner_client, central):
    item = pickup(route, xml()) if central else upload(owner_client, route, zev, xml())
    run(item)
    row = item.deliveries.get()
    url = f"{URL}{row.pk if central else item.pk}/"
    point = MeteringPoint.objects.get(meter_id=CONS_ID)
    point.meter_id = "replaced"
    point.save()
    jobs.consume(row.pk)
    status = owner_client.get(url).json()
    assert status["consumer_error"] == "mapping_changed" and "resume" in status["actions"]
    status = owner_client.post(url + "resume/").json()
    assert status["state"] == "needs_mapping" and "map" in status["actions"] and not status["processing"]
    jobs.consume(row.pk)  # Waits for the manager.
    assert not ImportLog.objects.exists()
    reply = owner_client.post(url + "mappings/", {
        "proposal_id": status["proposals"][0]["id"], "point_id": str(point.pk),
    }, format="json")
    assert reply.status_code == 202 and reply.json()["processing"]
    jobs.consume(row.pk)
    assert MeterReading.objects.get().metering_point == point


def test_changed_identity_needs_a_person_and_never_leaves_the_community(route, zev, owner_client):
    item = pickup(route, xml())
    run(item)
    row = item.deliveries.get()
    url = f"{URL}{row.pk}/"
    old = MeteringPoint.objects.get(meter_id=CONS_ID)
    old.meter_id = "replaced"
    old.save()
    foreign = MeteringPointFactory(meter_id=CONS_ID)
    jobs.consume(row.pk)
    refused = owner_client.post(url + "resume/")
    assert (refused.status_code, refused.json()["code"]) == (409, "mapping_changed")
    foreign.delete()
    new = MeteringPointFactory(zev=zev, meter_id=CONS_ID)
    SdatDelivery.objects.update(consumer_due_at=timezone.now())
    jobs.consume(row.pk)
    row.refresh_from_db()
    assert row.consumer_error == "mapping_changed" and not MeterReading.objects.exists()
    assert owner_client.post(url + "resume/").json()["processing"]
    jobs.consume(row.pk)
    assert MeterReading.objects.get().metering_point == new


@pytest.mark.parametrize("cause", ["restore", "revoke", "disable", "unmapped"])
def test_mapping_survives_whatever_happens_to_another_community(route, zev, owner_client, cause):
    point = MeteringPoint.objects.get(meter_id=CONS_ID)
    point.meter_id = "local-choice"
    point.save()
    other = ZevFactory()
    authority = grant(route, other, PROD_ID)
    item = pickup(route, xml(CONS_ID, PROD_ID))
    run(item)
    if cause == "restore":
        routing.invalidate_for_restore(other.pk)
    elif cause == "revoke":
        authority.revoked_at = timezone.now()
        authority.save()
    elif cause == "disable":
        other.disabled_at = timezone.now()
        other.save()
    row = item.deliveries.get(zev=zev)
    reply = owner_client.post(f"{URL}{row.pk}/mappings/", {
        "proposal_id": row.proposals[0]["id"], "point_id": str(point.pk),
    }, format="json")
    assert reply.status_code == 202, reply.content
    jobs.consume(row.pk)
    assert MeterReading.objects.get().metering_point == point
    held = item.deliveries.filter(zev=other)
    assert not held.exists() if cause == "restore" else held.get().consumer_error == "mapping"


@pytest.mark.parametrize("held", [True, False])
def test_expired_document_without_a_result_is_accepted_again(route, zev, owner_client, held):
    if held:
        MeteringPoint.objects.update(meter_id="unmatched")
    item = upload(owner_client, route, zev, xml())
    run(item)
    SdatIntake.objects.update(expires_at=timezone.now())
    jobs.sweep()
    status = owner_client.get(f"{URL}{item.pk}/").json()
    assert (status["consumer_error"], status["actions"], status["proposals"]) == ("original_expired", [], [])
    again = upload(owner_client, route, zev, xml())
    run(again)
    assert again.state == "stored"


def test_expired_document_with_one_result_stays_held(route, zev):
    other = ZevFactory()
    MeteringPointFactory(zev=other, meter_id=PROD_ID)
    grant(route, other, PROD_ID)
    item = pickup(route, xml(CONS_ID, PROD_ID))
    run(item)
    jobs.consume(item.deliveries.get(zev=zev).pk)
    SdatIntake.objects.update(expires_at=timezone.now())
    jobs.sweep()
    again = pickup(route, xml(CONS_ID, PROD_ID))
    run(again)
    assert (again.state, again.error) == ("quarantined", "document_pending")


def record(client, zev, meter_id):
    return client.post("/api/v1/zev/non-imported-meter-ids/", {"zev": str(zev.pk), "meter_id": meter_id}, format="json")


@pytest.mark.parametrize("central", [True, False])
def test_recording_an_id_releases_the_waiting_delivery(route, zev, owner_client, central):
    grant(route, zev, PROD_ID)
    item = pickup(route, xml(CONS_ID, PROD_ID)) if central else upload(owner_client, route, zev, xml(CONS_ID, PROD_ID))
    run(item)
    row = item.deliveries.get()
    url = f"{URL}{row.pk if central else item.pk}/"
    assert owner_client.get(url).json()["state"] == "needs_mapping"
    assert record(owner_client, zev, PROD_ID).status_code == 201
    status = owner_client.get(url).json()
    assert status["state"] == "stored" and status["processing"] and not status["proposals"]
    jobs.consume(row.pk)
    log = ImportLog.objects.get()
    assert log.result_status == "accepted" and log.result_counts["excluded"] == 1
    assert [issue["meter_id"] for issue in log.issues] == [PROD_ID]
    assert MeterReading.objects.get().metering_point.meter_id == CONS_ID
    item.refresh_from_db()
    assert item.purged_at  # Nothing is left to explain.


def test_recorded_id_needs_a_mandate_but_no_mapping(route, zev, owner_client):
    assert record(owner_client, zev, PROD_ID).status_code == 201
    refused = upload(owner_client, route, zev, xml(CONS_ID, PROD_ID))
    run(refused)
    assert (refused.state, refused.error) == ("rejected", "routing")
    grant(route, zev, PROD_ID)
    item = upload(owner_client, route, zev, xml(PROD_ID))
    run(item)
    row = item.deliveries.get()
    assert not row.consumer_error and row.manifest[0]["skip"] and "point_id" not in row.manifest[0]
    jobs.consume(row.pk)
    log = ImportLog.objects.get()
    assert (log.result_status, [issue["code"] for issue in log.issues]) == ("unchanged", ["non_imported_excluded"])
    assert not MeterReading.objects.exists()


def test_recorded_id_replaces_an_earlier_confirmation(route, zev, owner_client):
    for source in (PROD_ID, PROD_ID[:-1] + "3"):
        grant(route, zev, source)
    item = upload(owner_client, route, zev, xml(PROD_ID, PROD_ID[:-1] + "3"))
    run(item)
    row = item.deliveries.get()
    point = MeteringPoint.objects.get(meter_id=CONS_ID)
    first, second = row.proposals
    reply = owner_client.post(f"{URL}{item.pk}/mappings/", {"proposal_id": first["id"], "point_id": str(point.pk)}, format="json")
    assert [proposal["id"] for proposal in reply.json()["proposals"]] == [second["id"]]
    record(owner_client, zev, first["source"])
    row.refresh_from_db()
    # The other source still waits, under its own proposal only.
    assert row.consumer_error == "mapping" and [entry["source"] for entry in row.proposals] == [second["source"]]
    record(owner_client, zev, second["source"])
    jobs.consume(row.pk)
    assert ImportLog.objects.get().result_status == "unchanged" and not MeterReading.objects.exists()


def test_removing_an_id_asks_for_the_source_again(route, zev, owner_client):
    grant(route, zev, PROD_ID)
    entry = record(owner_client, zev, PROD_ID).json()
    item = upload(owner_client, route, zev, xml(PROD_ID))
    run(item)
    assert owner_client.delete(f"/api/v1/zev/non-imported-meter-ids/{entry['id']}/").status_code == 204
    status = owner_client.get(f"{URL}{item.pk}/").json()
    assert status["state"] == "needs_mapping" and status["proposals"][0]["source"] == PROD_ID


@pytest.mark.parametrize("change", ["remove", "record"])
def test_a_change_during_import_discards_the_result(route, zev, owner_client, change):
    grant(route, zev, PROD_ID)
    entry = record(owner_client, zev, PROD_ID).json() if change == "remove" else None
    item = upload(owner_client, route, zev, xml(CONS_ID, PROD_ID))
    run(item)
    row = item.deliveries.get()
    if change == "record":
        proposal = row.proposals[0]
        point = MeteringPointFactory(zev=zev)
        owner_client.post(f"{URL}{item.pk}/mappings/", {"proposal_id": proposal["id"], "point_id": str(point.pk)}, format="json")
    parse = sdatch_importer.prepare_sdatch

    def interrupt(*args, **kwargs):
        prepared = parse(*args, **kwargs)
        if change == "remove":
            owner_client.delete(f"/api/v1/zev/non-imported-meter-ids/{entry['id']}/")
        else:
            record(owner_client, zev, PROD_ID)
        return prepared

    with patch.object(sdatch_importer, "prepare_sdatch", side_effect=interrupt):
        jobs.consume(row.pk)
    assert not MeterReading.objects.exists() and not ImportLog.objects.exists()
    row.refresh_from_db()
    assert row.consumer_error == ("mapping" if change == "remove" else "") and not row.consumed_at
    if change == "record":
        jobs.consume(row.pk)
        assert MeterReading.objects.get().metering_point.meter_id == CONS_ID


def test_recording_leaves_other_deliveries_alone(route, zev, owner_client):
    other = ZevFactory()
    grant(route, zev, PROD_ID)
    grant(route, other, "CH9999901234500000000000000000003")
    item = pickup(route, xml(CONS_ID, PROD_ID, "CH9999901234500000000000000000003"))
    run(item)
    foreign = item.deliveries.get(zev=other)
    before = foreign.proposals
    record(owner_client, zev, PROD_ID)
    record(owner_client, zev, "CH9999901234500000000000000000003")
    foreign.refresh_from_db()
    assert foreign.proposals == before and foreign.consumer_error == "mapping"
    assert item.deliveries.get(zev=zev).consumer_error == ""


def test_settlement_blocks_never_use_the_list(zev):
    NonImportedMeterId.objects.create(zev=zev, meter_id=PROD_ID)
    blocks = [{"source": PROD_ID, "direction": "consumption", "community_id": community} for community in ("", "123456-LEG123")]
    assert len(routing.resolve(zev.pk, blocks)) == 1
    assert [block.get("skip") for block in blocks] == [True, None]
