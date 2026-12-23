"""Daily manager alerts for assigned civil days without any reading."""

from datetime import date, timedelta
from functools import partial
import hashlib
import logging

from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone

from allocation.validity import DateWindow, business_tz
from config.logging import Event
from metering.coverage import reading_days
from zev.models import MeteringPointAssignment, Participant, Zev

from .models import MeteringAlertState
from .recipients import manager_accounts
from .services import record_manager_event

logger = logging.getLogger(__name__)
GRACE_DAYS = 2
# Reaches back over a full month that is delivered late in the next one.
LOOKBACK_DAYS = 62
# Until then, days after the community's last reading count as not delivered yet.
PENDING_DAYS = 45
DAY = timedelta(days=1)
# Snapshot key for an overdue delivery. Points keep their own keys, so a point
# still missing once the delivery arrives is recognised as a new gap.
UNDELIVERED = "undelivered"


def email_key(user):
    """Bind opt-in to the current address without keeping a second copy of it."""
    try:
        validate_email(user.email)
    except ValidationError:
        return ""
    return hashlib.sha256(f"{user.pk}:{user.email}".encode()).hexdigest()


def missing_dates(zev, first, last):
    """Missing days per assigned point, and the last day any of these points has a reading."""
    holders = Participant.objects.for_billing_period(first, last).filter(zev=zev)
    rows = (
        MeteringPointAssignment.objects.active_during(first, last)
        .filter(metering_point__zev=zev, participant__in=holders)
        .order_by()
        .values_list("metering_point_id", "valid_from", "valid_to", "participant__valid_from", "participant__valid_to")
    )
    # Older assignments can outlive their holder. Intersect the windows before
    # taking their union, even when a point changed hands within this scan.
    windows = [
        (point, max(first, start, joined), min(last, end or last, left or last))
        for point, start, end, joined, left in rows
    ]
    readings = reading_days({point for point, _, _ in windows}, first, last)
    missing = {}
    for point, start, end in windows:
        covered = readings[point].counts if point in readings else {}
        missing.setdefault(str(point), set()).update(
            day for day in DateWindow(start, end).days() if day not in covered
        )
    delivered = max((day for days in readings.values() for day in days.counts), default=None)
    return {point: sorted(days) for point, days in missing.items() if days}, delivered


def reportable_gaps(missing, delivered, today):
    """Split off days still awaiting delivery. Return the snapshot to compare and the days to report."""
    gaps, pending = {}, {}
    for point, days in missing.items():
        for day in days:
            target = gaps if delivered and day <= delivered else pending
            target.setdefault(point, []).append(day)
    snapshot = {point: [day.isoformat() for day in days] for point, days in gaps.items()}
    overdue = sorted({day for days in pending.values() for day in days})
    if not overdue or overdue[0] > today - timedelta(days=PENDING_DAYS):
        return snapshot, gaps
    snapshot[UNDELIVERED] = [day.isoformat() for day in overdue]
    return snapshot, missing


def has_new_gap(previous, current):
    """A continuous outage extending into another day needs no reminder."""
    for point, dates in current.items():
        known = set(previous.get(point, ()))
        for day in dates:
            if day not in known and (date.fromisoformat(day) - DAY).isoformat() not in dates:
                return True
    return False


@transaction.atomic
def scan_community(zev_id):
    # Lock even on the first scan, before looking up managers or coverage.
    # State, the unread row and the decision to attempt mail commit together.
    zev = Zev.objects.select_for_update(no_key=True).filter(pk=zev_id, disabled_at=None).first()
    if not zev:
        return
    today = timezone.localdate(timezone=business_tz())
    last = today - timedelta(days=GRACE_DAYS + 1)
    first = max(zev.start_date, last - timedelta(days=LOOKBACK_DAYS - 1))
    managers = {user.pk: user for user in manager_accounts(zev) if user.is_active}
    states = MeteringAlertState.objects.filter(zev=zev)
    states.exclude(recipient_id__in=managers).delete()
    if not managers:
        return
    snapshot, gaps = reportable_gaps(*missing_dates(zev, first, last), today) if first <= last else ({}, {})
    known = {row.recipient_id: row for row in states}
    for user_id, user in managers.items():
        state = known.get(user_id)
        if state is None:
            if not snapshot:
                continue
            state = MeteringAlertState(zev=zev, recipient=user)
        if state.email_key and state.email_key != email_key(user):
            state.email_key = ""
            state.save(update_fields=["email_key"])
        if state.gaps == snapshot:
            continue
        notify = has_new_gap(state.gaps, snapshot)
        state.gaps = snapshot
        state.save()
        if not notify:
            continue
        row = record_manager_event(
            "metering.gap", zev=zev, recipient=user, dedupe_key=f"metering.gap:{zev.pk}",
            payload={
                "period_start": min(days[0] for days in gaps.values()).isoformat(),
                "period_end": max(days[-1] for days in gaps.values()).isoformat(),
                "affected_points": len(gaps), "missing_days": sum(map(len, gaps.values())),
            },
        )
        if state.email_key:
            transaction.on_commit(partial(_queue_email, zev.pk, state.pk, row))


def _queue_email(zev_id, state_id, row):
    from .tasks import send_metering_alert

    try:
        send_metering_alert.delay(state_id, str(row.pk), row.created_at.isoformat())
    except Exception as error:
        logger.error(Event.METERING_MAIL_FAILED, extra={"zev_id": zev_id, "exception_class": type(error)})
