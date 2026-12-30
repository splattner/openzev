"""State changes of spec §5.4. Every one happens on a freshly locked row."""

import uuid
from contextlib import contextmanager
from datetime import timedelta

from django.db import transaction
from django.utils.timezone import now
from rest_framework import status
from rest_framework.exceptions import APIException

from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event

from . import configuration, secrets
from .models import Outcome, ReportingState, State, StopReason

REGISTRATION_GIVE_UP = timedelta(days=7)
DELETION_GIVE_UP = timedelta(days=7)
# The collector's 90-day inactivity expiry plus 30 days of backup life.
AUTHORITY_LIFETIME = timedelta(days=120)
_WITH_DEADLINE = (State.STOPPED, State.DELETING, State.DELETE_FAILED)


class Conflict(APIException):
    status_code = status.HTTP_409_CONFLICT

    def __init__(self, code: str, detail: str):
        super().__init__({"code": code, "detail": detail})


@contextmanager
def locked_row(*, create: bool = False):
    """Yield the singleton under ``select_for_update``, or None if there is none."""
    with transaction.atomic():
        if create:
            ReportingState.objects.get_or_create(pk=1)
        yield ReportingState.objects.select_for_update().filter(pk=1).first()


def clear_lease(row) -> None:
    row.lease_token = row.lease_expires_at = None


def drop_pending(row) -> None:
    row.pending_report = row.pending_created_at = None


def due_now(row) -> None:
    row.next_attempt_at = now()
    row.attempt_count = 0
    row.last_error = ""


def erase_identity(row, outcome: str = "") -> None:
    """Keep only the authorization generation and what happened."""
    keep = {"id", "generation"}
    for field in ReportingState._meta.concrete_fields:
        if field.name not in keep:
            setattr(row, field.attname, field.get_default())
    row.last_outcome = outcome


def authority_expires_at(row):
    if row.state in _WITH_DEADLINE and row.last_submission_at:
        return row.last_submission_at + AUTHORITY_LIFETIME
    return None


def apply_deadlines(row) -> None:
    """Time-based transitions. The last one contacts nobody and ignores blockers."""
    moment = now()
    if (row.state == State.REGISTERING and row.consented_at + REGISTRATION_GIVE_UP <= moment
            and not configuration.traffic_blockers(row, "register")):
        row.state, row.stop_reason = State.STOPPED, StopReason.REGISTRATION_FAILED
        row.next_attempt_at = None
        clear_lease(row)
    elif (row.state == State.DELETING and row.deletion_requested_at + DELETION_GIVE_UP <= moment
            and not configuration.traffic_blockers(row, "delete")):
        row.state = State.DELETE_FAILED
        row.next_attempt_at = None
        clear_lease(row)
    deadline = authority_expires_at(row)
    if deadline and deadline <= moment:
        erase_identity(row, Outcome.UNCONFIRMED)


def _audit(action: str, row, summary: str, *, request=None) -> None:
    """Actor and policy version only: no identity, credential, invitation or payload."""
    record_audit_event(
        action_category=AuditActionCategory.GOVERNANCE,
        action_type=f"installation_reporting.{action}",
        target_type="installation_reporting",
        summary=summary,
        request=request,
        source=None if request else AuditEventSource.MANAGEMENT_COMMAND,
        metadata={"policy_version": row.policy_version},
    )


def _require_unblocked(row, *, ignore=()) -> None:
    if set(configuration.blockers(row)) - set(ignore):
        raise Conflict("reporting_blocked", "Reporting is blocked on this installation.")


def _require_current_disclosure(policy_version: int, destination: str) -> None:
    if policy_version != configuration.POLICY_VERSION or destination != configuration.origin():
        raise Conflict("reporting_disclosure_changed", "The disclosure changed. Read it again.")


def _state_conflict() -> Conflict:
    return Conflict("reporting_state_conflict", "Reporting is not in a state that allows this.")


def _approve(row, policy_version: int, destination: str) -> None:
    row.policy_version = policy_version
    row.destination = destination
    row.consented_at = now()
    row.generation += 1


def enable(request, *, invitation: str, policy_version: int, destination: str) -> None:
    with locked_row(create=True) as row:
        _require_unblocked(row)
        _require_current_disclosure(policy_version, destination)
        if row.state != State.OFF:
            raise _state_conflict()
        erase_identity(row)
        _approve(row, policy_version, destination)
        row.state = State.REGISTERING
        row.installation_id = uuid.uuid4()
        secrets.write(row, credential=secrets.new_credential(), invitation=invitation)
        due_now(row)
        row.save()
        _audit("enabled", row, "Installation reporting enabled.", request=request)


def approve(request, *, policy_version: int, destination: str) -> None:
    """Confirm the current disclosure again, or resume after a withdrawal."""
    with locked_row() as row:
        _require_unblocked(row, ignore=("policy_changed",))
        _require_current_disclosure(policy_version, destination)
        withdrawn = row and row.state == State.STOPPED and row.stop_reason == StopReason.WITHDRAWN
        if not row or not (row.state in (State.REGISTERING, State.ACTIVE) or withdrawn):
            raise _state_conflict()
        if withdrawn:
            row.state = State.ACTIVE if row.registered_at else State.REGISTERING
            row.stop_reason = ""
        _approve(row, policy_version, destination)
        drop_pending(row)
        clear_lease(row)
        due_now(row)
        row.save()
        _audit("approved", row, "Installation reporting disclosure approved.", request=request)


def disable(request) -> None:
    """Stop locally. Needs no keys, configuration or collector."""
    with locked_row() as row:
        if not row or row.state not in (State.REGISTERING, State.ACTIVE):
            return
        _audit("disabled", row, "Installation reporting disabled.", request=request)
        row.generation += 1
        if row.last_submission_at is None:
            erase_identity(row)
        else:
            row.state, row.stop_reason = State.STOPPED, StopReason.WITHDRAWN
            row.next_attempt_at = None
            drop_pending(row)
            clear_lease(row)
        row.save()


def request_deletion(request) -> None:
    with locked_row() as row:
        if not row or row.state in (State.OFF, State.DELETING):
            return
        _audit("deletion_requested", row, "Installation reporting deletion requested.", request=request)
        row.generation += 1
        if row.last_submission_at is None:
            erase_identity(row, Outcome.DELETED)
        else:
            row.state, row.stop_reason = State.DELETING, ""
            row.deletion_requested_at = now()
            drop_pending(row)
            clear_lease(row)
            due_now(row)
        row.save()


def reset() -> bool:
    """Forget everything local without contacting the collector."""
    with locked_row() as row:
        if not row:
            return False
        _audit("reset", row, "Installation reporting state reset.")
        row.delete()
    return True


def current_status() -> dict:
    """Read only. Due deadlines are applied by the next tick, not here."""
    row = ReportingState.objects.filter(pk=1).first() or ReportingState()
    running = row.state in (State.REGISTERING, State.ACTIVE, State.DELETING)
    return {
        "state": row.state,
        "stop_reason": row.stop_reason,
        "blockers": configuration.blockers(row),
        "disclosure": configuration.disclosure(),
        "installation_id": row.installation_id,
        "consented_policy_version": row.policy_version,
        "consented_destination": row.destination,
        "consented_at": row.consented_at,
        "next_attempt_at": row.next_attempt_at if running else None,
        "last_success_at": row.last_success_at,
        "last_sent_report": row.last_sent_report,
        "last_error": row.last_error,
        "deletion_requested_at": row.deletion_requested_at,
        "authority_expires_at": authority_expires_at(row),
        "last_outcome": row.last_outcome,
    }
