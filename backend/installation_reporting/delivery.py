"""One tick: claim under the row lock, send without it, apply if still current (spec §5.5)."""

import logging
import random
import uuid
from dataclasses import dataclass
from datetime import timedelta

from django.utils.timezone import now

from accounts.credential_v1 import CredentialError
from accounts.installation_statistics import installation_counts
from config.logging import Event
from config.release import release_version

from . import configuration, contract, secrets, service, transport
from .models import Outcome, State, StopReason

logger = logging.getLogger(__name__)

LEASE = timedelta(minutes=5)
PENDING_LIFETIME = timedelta(hours=24)
DAY = timedelta(hours=24)
DAILY_JITTER_S = 30 * 60
RETRY_DELAYS = (timedelta(minutes=15), timedelta(hours=1), timedelta(hours=4))
# Longer than any request the collector may still commit (it bounds them to 30 s).
DELETE_AFTER_UNCONFIRMED = timedelta(minutes=10)

_OPERATIONS = {State.REGISTERING: "register", State.ACTIVE: "report", State.DELETING: "delete"}
_REJECTED = {(400, "invalid_request"), (400, "unsupported_schema_version"),
             (413, "too_large"), (415, "unsupported_media_type")}


@dataclass(frozen=True)
class Claim:
    token: uuid.UUID
    generation: int
    operation: str


@dataclass(frozen=True)
class Outgoing:
    method: str
    url: str
    credential: str
    body: bytes | None


def _not_before(row, operation):
    if operation == "delete" and row.registered_at is None and row.last_submission_at:
        return row.last_submission_at + DELETE_AFTER_UNCONFIRMED
    return None


def build_report(installation_id) -> dict:
    return {
        "schema_version": 1,
        "installation_id": str(installation_id),
        "report_id": str(uuid.uuid4()),
        "release_version": release_version(),
        **installation_counts(),
    }


def _claim() -> Claim | None:
    with service.locked_row() as row:
        if row is None:
            return None
        service.apply_deadlines(row)
        moment = now()
        in_flight = row.lease_token and row.lease_expires_at > moment
        if not in_flight and row.pending_report and row.pending_created_at + PENDING_LIFETIME <= moment:
            service.drop_pending(row)
            row.attempt_count = 0
        claim = _claim_locked(row, moment)
        row.save()
    return claim


def _claim_locked(row, moment) -> Claim | None:
    operation = _OPERATIONS.get(row.state)
    if not operation or configuration.traffic_blockers(row, operation):
        return None
    if row.next_attempt_at and row.next_attempt_at > moment:
        return None
    if (not_before := _not_before(row, operation)) and not_before > moment:
        return None
    if row.lease_token and row.lease_expires_at > moment:
        return None
    if operation == "report" and not row.pending_report:
        report = build_report(row.installation_id)
        try:
            contract.check("report", contract.encode(report))
        except contract.ContractError:
            _log("invalid_payload")
            row.last_error = "invalid_payload"
            row.next_attempt_at = moment + DAY
            return None
        row.pending_report, row.pending_created_at = report, moment
        row.attempt_count = 0
    row.lease_token, row.lease_expires_at = uuid.uuid4(), moment + LEASE
    return Claim(row.lease_token, row.generation, operation)


def _is_current(row, claim: Claim) -> bool:
    return bool(
        row and row.lease_token == claim.token and row.generation == claim.generation
        and _OPERATIONS.get(row.state) == claim.operation
    )


def _prepare(claim: Claim) -> Outgoing | None:
    """The last check before the request. Commits the submission time first."""
    with service.locked_row() as row:
        if not _is_current(row, claim):
            return None
        if configuration.traffic_blockers(row, claim.operation):
            service.clear_lease(row)
            row.save()
            return None
        try:
            secret = secrets.read(row)
        except CredentialError:
            service.clear_lease(row)
            row.save()
            _log("credential_unreadable")
            return None
        base, credential = row.destination, secret["credential"]
        if claim.operation == "delete":
            return Outgoing("DELETE", f"{base}/v1/installation", credential, None)
        if claim.operation == "register":
            body = {"schema_version": 1, "installation_id": str(row.installation_id),
                    "invitation": secret["invitation"]}
            path = "installations"
        else:
            body, path = row.pending_report, "reports"
        row.last_submission_at = now()
        row.save()
        return Outgoing("POST", f"{base}/v1/{path}", credential, contract.encode(body))


def _log(error_code: str) -> None:
    logger.warning(Event.INSTALLATION_REPORTING_FAILED, extra={"error_code": error_code})


def _transient_error(result: transport.Result) -> str:
    if result.error:
        return result.error
    if result.status == 429:
        return "rate_limited"
    if result.status >= 500:
        return "server_error"
    return "unexpected_response"


def _schedule_retry(row, operation: str, result: transport.Result) -> None:
    row.attempt_count = min(row.attempt_count + 1, 1000)
    if row.attempt_count <= len(RETRY_DELAYS):
        delay = RETRY_DELAYS[row.attempt_count - 1] * random.uniform(0.8, 1.2)
    else:
        delay = DAY
        if operation == "report":
            service.drop_pending(row)
            row.attempt_count = 0
    if result.retry_after is not None:
        delay = max(delay, timedelta(seconds=min(result.retry_after, DAY.total_seconds())))
    row.next_attempt_at = now() + delay


def _succeeded(row) -> None:
    row.attempt_count = 0
    row.last_error = ""


def _apply_register(row, result) -> bool:
    answer = (result.status, result.code)
    if answer in {(201, "registered"), (200, "registered")}:
        secrets.write(row, credential=secrets.read(row)["credential"])
        row.state = State.ACTIVE
        row.registered_at = row.next_attempt_at = now()
        _succeeded(row)
        return True
    if answer in {(403, "invitation_invalid"), (409, "installation_conflict")}:
        service.erase_identity(row, Outcome.INVITATION_REJECTED)
        return True
    if answer in _REJECTED:
        row.last_error = "request_rejected"
        row.next_attempt_at = now() + DAY
        return True
    return False


def _apply_report(row, result) -> bool:
    answer = (result.status, result.code)
    if answer in {(201, "accepted"), (200, "duplicate")}:
        row.last_success_at = now()
        row.last_sent_report = row.pending_report
        row.next_attempt_at = now() + DAY + timedelta(seconds=random.uniform(-DAILY_JITTER_S, DAILY_JITTER_S))
        service.drop_pending(row)
        _succeeded(row)
        return True
    if answer in {(401, "invalid_credential"), (403, "installation_mismatch")}:
        row.state, row.stop_reason = State.STOPPED, StopReason.CREDENTIAL_REJECTED
        row.last_error = "credential_rejected"
        row.next_attempt_at = None
        service.drop_pending(row)
        return True
    if answer == (409, "report_conflict") or answer in _REJECTED:
        row.last_error = "conflict" if result.status == 409 else "request_rejected"
        row.next_attempt_at = now() + DAY
        row.attempt_count = 0
        service.drop_pending(row)
        return True
    return False


def _apply_delete(row, result) -> bool:
    if result.status == 204:
        service.erase_identity(row, Outcome.DELETED)
        return True
    return False


_APPLY = {"register": _apply_register, "report": _apply_report, "delete": _apply_delete}


def _apply(claim: Claim, result: transport.Result) -> None:
    with service.locked_row() as row:
        if not _is_current(row, claim):
            return
        service.clear_lease(row)
        if not _APPLY[claim.operation](row, result):
            row.last_error = _transient_error(result)
            _schedule_retry(row, claim.operation, result)
        if row.last_error:
            _log(row.last_error)
        row.save()


def tick() -> None:
    """Never raises for anything the collector or the network does."""
    claim = _claim()
    if not claim:
        return
    outgoing = _prepare(claim)
    if not outgoing:
        return
    result = transport.send(outgoing.method, outgoing.url, outgoing.credential, outgoing.body)
    _apply(claim, result)
