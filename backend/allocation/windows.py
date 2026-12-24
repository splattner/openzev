"""Index metering-point assignments by civil date (ADRs 0001 and 0026).

A period can span several holders. Fetch the windows once and match each
reading on its Swiss local date. Reject overlapping windows even if the
data bypassed model validation, since attribution must be unambiguous.
"""

import itertools
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from allocation.errors import OverlappingAssignmentWindowsError
from allocation.validity import DateWindow, civil_date
from zev.models import AllocationMode, MeteringPointAssignment


@dataclass(frozen=True)
class AssignmentResolution:
    """The assignment covering a metering point at a timestamp.

    ``holder_id`` is the literal holder (``MeteringPointAssignment.participant``)
    regardless of ``allocation_mode`` — a community meter keeps its holder of
    record for provenance, UI and data-quality purposes. Billing code decides
    what to do with ``allocation_mode``; this object only reports it.
    """

    holder_id: Any
    allocation_mode: str
    assignment_id: Any


class AssignmentWindows:
    """Resolve which participant held a metering point at a given timestamp."""

    def __init__(self, rows):
        """``rows``: iterable of ``(metering_point_id, valid_from, valid_to,
        participant_id, allocation_mode, assignment_id)``.
        Overlaps on the same meter raise ``OverlappingAssignmentWindowsError``.
        """
        windows: dict[Any, list[tuple[DateWindow, AssignmentResolution]]] = {}
        for mp_id, valid_from, valid_to, participant_id, allocation_mode, assignment_id in rows:
            window = DateWindow(valid_from, valid_to)
            # Empty rows must not separate two genuinely overlapping windows.
            if window.is_empty:
                continue
            resolution = AssignmentResolution(
                holder_id=participant_id, allocation_mode=allocation_mode, assignment_id=assignment_id,
            )
            windows.setdefault(mp_id, []).append((window, resolution))
        for mp_id, mp_windows in windows.items():
            mp_windows.sort(key=lambda row: row[0].start)
            for (previous, _), (current, _) in itertools.pairwise(mp_windows):
                if previous.overlaps(current):
                    raise OverlappingAssignmentWindowsError(
                        mp_id, (previous.start, previous.end), (current.start, current.end)
                    )
        self._windows = windows

    @classmethod
    def for_zev(cls, zev, start: date, end: date) -> "AssignmentWindows":
        """All assignments of the ZEV's metering points overlapping ``start``..``end``."""
        rows = MeteringPointAssignment.objects.filter(
            metering_point__zev=zev,
        ).active_during(start, end).values_list(
            "metering_point_id", "valid_from", "valid_to", "participant_id",
            "allocation_mode", "id",
        )
        return cls(rows)

    @classmethod
    def for_participant(cls, participant, start: date, end: date) -> "AssignmentWindows":
        """The participant's own assignments overlapping ``start``..``end``."""
        rows = MeteringPointAssignment.objects.filter(
            participant=participant,
        ).active_during(start, end).values_list(
            "metering_point_id", "valid_from", "valid_to", "participant_id",
            "allocation_mode", "id",
        )
        return cls(rows)

    @property
    def participant_ids(self):
        """All participant ids referenced by any window."""
        return {
            assignment.holder_id
            for mp_windows in self._windows.values()
            for _window, assignment in mp_windows
        }

    def metering_points_of(self, participant_ids) -> set:
        """The meters whose readings can count for ``participant_ids``: those they hold and every community meter."""
        return {
            mp_id
            for mp_id, mp_windows in self._windows.items()
            if any(
                assignment.allocation_mode == AllocationMode.COMMUNITY or assignment.holder_id in participant_ids
                for _window, assignment in mp_windows
            )
        }

    def _assignment_on(self, metering_point_id, day: date) -> AssignmentResolution | None:
        for window, assignment in self._windows.get(metering_point_id, ()):
            if window.contains(day):
                return assignment
        return None

    def participant_on(self, metering_point_id, day: date):
        """Return the holder ID even for a community meter, or ``None`` for a gap."""
        assignment = self._assignment_on(metering_point_id, day)
        return assignment.holder_id if assignment is not None else None

    def participant_at(self, metering_point_id, ts: datetime):
        """Resolve the holder on the Swiss civil date of ``ts``."""
        day = civil_date(ts)
        return self.participant_on(metering_point_id, day)

    def assignment_at(self, metering_point_id, ts: datetime) -> AssignmentResolution | None:
        """Resolve the holder and allocation mode on the civil date of ``ts``.

        A community meter retains its holder of record and its costs are shared.
        A gap in assignment coverage returns ``None``.
        """
        return self._assignment_on(metering_point_id, civil_date(ts))

    def is_held_by(self, participant_id, metering_point_id, ts: datetime) -> bool:
        """A community meter has a holder. A gap belongs to nobody."""
        holder = self.participant_at(metering_point_id, ts)
        return holder is not None and holder == participant_id
