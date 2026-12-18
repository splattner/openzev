"""In-memory index over metering-point assignment windows.

Readings carry a timestamp; assignments carry a date-granular validity window
(``valid_from``/``valid_to``, see ADR 0001). Attributing a reading to the
participant who held the metering point at that moment is a per-timestamp
lookup, which a period-level SQL overlap cannot express in one query. These
windows are fetched once per consumer call and resolved in Python, the same
"single fetch, then Python" pattern the billing engine already uses.

Overlapping assignments for one metering point are forbidden by model
validation, so at most one window can match a given timestamp. As a guard
against direct-DB edits or migration errors, the constructor fails fast on
overlaps instead of resolving them silently.

Matching is done on the *civil date* of the reading's timestamp in the
business timezone (``allocation.validity.civil_date``), the same day periods,
tariff validity and daily completeness use (ADR 0026). A reading at 23:30
Swiss time belongs to that Swiss day, whatever its UTC date.
"""

import itertools
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from allocation.errors import OverlappingAssignmentWindowsError
from allocation.validity import DateWindow, civil_date
from zev.models import MeteringPointAssignment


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
