"""Provision immutable SDAT exchange authority from one private JSON document."""
import json
import re
import sys
from contextlib import contextmanager
from datetime import date, datetime
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from allocation.validity import civil_date
from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event
from metering.reception.envelope import PARTY_EIC, profile_valid_on, validate_route
from metering.reception.intake import check_session, live, queue
from metering.reception.models import SdatIntake, SdatMandate, SdatReceiptProof, SdatRoute
from zev.locks import lock_meter_identities
from zev.models import MeteringPoint, Zev

MAX_MANDATES = 10_000


class InvalidField(ValueError):
    """Name the input to correct. Never carry its value."""


@contextmanager
def _at(name):
    try:
        yield
    except Exception as exc:
        inner = f".{exc}" if isinstance(exc, InvalidField) else ""
        raise InvalidField(name + inner) from None


def _require(ok, name):
    if not ok:
        raise InvalidField(name)


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "duplicate keys")
    return obj


def _fields(obj, required, optional=""):
    _require(isinstance(obj, dict), "JSON object")
    # Unknown names are input too. Report only names this command defines.
    for name in required.split():
        _require(name in obj, name)
    _require(obj.keys() <= set((required + " " + optional).split()), "unknown field")


def _instant(data, name):
    with _at(name):
        instant = datetime.fromisoformat(data[name])
        if timezone.is_naive(instant):
            raise ValueError
        return instant


def _uuid(data, name):
    with _at(name):
        return UUID(data[name])


def _pattern(pattern, data, name):
    _require(isinstance(data[name], str) and re.fullmatch(pattern, data[name]), name)


def _zev(data):
    with _at("zev_id"):
        return Zev.objects.get(pk=UUID(data["zev_id"]), disabled_at=None)


def _audit(obj, action):
    record_audit_event(
        action_category=AuditActionCategory.METERING, action_type=f"sdat.{action}",
        target_type=obj._meta.label, target_id=str(obj.pk), zev=getattr(obj, "zev", None),
        source=AuditEventSource.MANAGEMENT_COMMAND, summary=f"SDAT {action.replace('_', ' ')}.",
    )


def _grant(route, data):
    _fields(data, "zev_id reference source direction supply_from supply_to valid_from valid_to", "allow_partition")
    start, end = _instant(data, "valid_from"), _instant(data, "valid_to")
    _require(route.valid_from <= start, "valid_from")
    _require(start < end <= route.valid_to, "valid_to")
    with _at("supply_from"):
        first = date.fromisoformat(data["supply_from"])
    with _at("supply_to"):
        last = date.fromisoformat(data["supply_to"])
    _require(first <= last, "supply_to")
    _pattern(r"[A-Za-z0-9._-]{1,100}", data, "reference")
    source, direction = data["source"], data["direction"]
    _require(direction in ("consumption", "production"), "direction")
    zev = _zev(data)
    _pattern(r"[A-Z0-9-]{33}", data, "source")
    points = MeteringPoint.objects.filter(Q(meter_id=source) | Q(secondary_meter_id=source))
    _require(not points.exclude(zev=zev, meter_type__in=[direction, "bidirectional"]).exists(), "source")
    consent = data.get("allow_partition", False)
    _require(type(consent) is bool, "allow_partition")
    identity = dict(source=source, direction=direction)
    _require(not route.mandates.filter(
        **identity, revoked_at=None, supply_from__lte=last, supply_to__gte=first,
        valid_from__lt=end, valid_to__gt=start,
    ).exists(), "source")
    grant = route.mandates.create(
        **identity, zev=zev, reference=data["reference"], valid_from=start, valid_to=end,
        supply_from=first, supply_to=last, allow_partition=consent,
    )
    _audit(grant, "mandate_created")
    return grant


def _check_partition(route):
    live_mandates = route.mandates.filter(revoked_at=None)
    if live_mandates.values("zev_id").distinct().count() > 1:
        _require(not live_mandates.filter(allow_partition=False).exists(), "allow_partition")


def _provision(data):
    _fields(data, "endpoint sender receiver sender_role receiver_role process document_type profile valid_from valid_to mandates",
            "web_enabled")
    grants = data.pop("mandates")
    _require(isinstance(grants, list) and 1 <= len(grants) <= MAX_MANDATES, "mandates")
    _pattern(r"[A-Za-z0-9._-]{1,80}", data, "endpoint")
    for name in ("sender", "receiver"):
        _pattern(PARTY_EIC, data, name)
    # C40 settlement data has no consumer yet. Its originals would only wait for expiry.
    _require(data["process"] in ("E88", "C38"), "process")
    route = SdatRoute(**data)
    _require(type(route.web_enabled) is bool, "web_enabled")
    _require(route.web_enabled or route.endpoint in settings.SDAT_TRANSPORTS, "endpoint")
    with _at("document_type, profile, process and roles"):
        validate_route(route.document_type, route.profile, route.process, route.sender_role, route.receiver_role)
    route.valid_from, route.valid_to = _instant(data, "valid_from"), _instant(data, "valid_to")
    _require(route.valid_from < route.valid_to, "valid_to")
    lock_meter_identities()
    with _at("endpoint"):  # Another live route already serves this exchange.
        route.save(force_insert=True)
    _audit(route, "route_created")
    mandates = []
    for index, grant in enumerate(grants):
        with _at(f"mandates[{index}]"):
            mandates.append(_grant(route, grant))
    _check_partition(route)
    return {"route_id": str(route.pk), "mandate_ids": [str(grant.pk) for grant in mandates]}


def _add_mandate(data):
    _fields(data, "route_id mandate")
    lock_meter_identities()
    with _at("route_id"):
        route = SdatRoute.objects.select_for_update().get(
            pk=UUID(data["route_id"]), revoked_at=None, valid_to__gt=timezone.now(),
        )
    _require(route.mandates.filter(revoked_at=None).count() < MAX_MANDATES, "route_id")
    with _at("mandate"):
        grant = _grant(route, data["mandate"])
    _check_partition(route)
    return {"mandate_id": str(grant.pk)}


def _proof(data):
    _fields(data, "route_id zev_id sha256 reference transmitted_at received_at")
    _pattern(r"[a-f0-9]{64}", data, "sha256")
    _pattern(r"[A-Za-z0-9._-]{1,128}", data, "reference")
    sent, received = _instant(data, "transmitted_at"), _instant(data, "received_at")
    with _at("route_id"):
        route = SdatRoute.objects.select_for_update().get(pk=UUID(data["route_id"]), web_enabled=True)
    now = timezone.now()
    _require(live(route, now), "route_id")
    _require(live(route, sent) and profile_valid_on(route.profile, civil_date(sent)), "transmitted_at")
    _require(sent <= received <= now, "received_at")
    zev = _zev(data)
    _require(route.mandates.filter(
        zev=zev, revoked_at=None, valid_from__lte=received, valid_to__gt=now,
    ).exists(), "zev_id")
    with _at("reference"):
        proof = SdatReceiptProof.objects.create(
            route=route, zev=zev, sha256=data["sha256"], reference=data["reference"],
            transmitted_at=sent, received_at=received,
        )
    _audit(proof, "proof_created")
    return {"receipt_ref": str(proof.pk)}


def _revoke(action, data):
    _fields(data, "id")
    pk = _uuid(data, "id")
    with _at("id"):
        if action == "revoke-route":
            obj = SdatRoute.objects.select_for_update().get(pk=pk)
        else:
            route_id = SdatMandate.objects.values_list("route_id", flat=True).get(pk=pk)
            route = SdatRoute.objects.select_for_update().get(pk=route_id)
            obj = route.mandates.select_for_update().get(pk=pk)
    if obj.revoked_at is None:
        obj.revoked_at = timezone.now()
        obj.save(update_fields=["revoked_at"])
        _audit(obj, "route_revoked" if action == "revoke-route" else "mandate_revoked")
    return {"revoked": True}


def _retry(data):
    _fields(data, "id")
    pk = _uuid(data, "id")
    with _at("id"):
        route_id = SdatIntake.objects.values_list("route_id", flat=True).get(pk=pk)
        route = SdatRoute.objects.select_for_update().get(pk=route_id)
        item = SdatIntake.objects.select_for_update().get(
            pk=pk, route=route, zev=None, state__in=["failed", "quarantined"], sealed_at__isnull=False,
        )
        check_session(item, route)
    # The worker rechecks the original and every block before publishing.
    _require(route.mandates.filter(
        revoked_at=None, zev__disabled_at=None,
        valid_from__lte=item.transmitted_at or item.received_at, valid_to__gt=timezone.now(),
    ).exists(), "mandate for this receipt")
    queue(item, source=AuditEventSource.MANAGEMENT_COMMAND)
    return {"queued": True}


class Command(BaseCommand):
    help = "Read one private SDAT provisioning, proof, retry or revocation JSON object from stdin."

    def add_arguments(self, parser):
        parser.add_argument("action", choices=[
            "provision", "add-mandate", "proof", "retry-receipt", "revoke-route", "revoke-mandate",
        ])

    def handle(self, action, **options):
        try:
            raw = sys.stdin.read(8_000_001)
            with _at("JSON input"):
                _require(len(raw) <= 8_000_000, "size")
                data = json.loads(raw, object_pairs_hook=_unique)
            with transaction.atomic():
                if action == "provision":
                    result = _provision(data)
                elif action == "add-mandate":
                    result = _add_mandate(data)
                elif action == "proof":
                    result = _proof(data)
                elif action == "retry-receipt":
                    result = _retry(data)
                else:
                    result = _revoke(action, data)
        except InvalidField as exc:
            raise CommandError(f"SDAT operation refused. Check {exc}.") from None
        except Exception as exc:
            raise CommandError(f"SDAT operation failed ({type(exc).__name__}).") from None
        self.stdout.write(json.dumps(result))
