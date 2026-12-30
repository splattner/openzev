"""
CSV / Excel metering data importer.

Supported formats:
    1) standard: one reading per row (meter_id, timestamp, energy_kwh, optional direction)
    2) daily_15min: one day per row (meter_id, date, then interval energy values).
       The API name also covers half-hourly, hourly and daily profiles.

Both formats support header-based mapping and index-based mapping for headerless files.
"""

import csv
import hashlib
import io
import re
import zipfile
from bisect import bisect_left
from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from itertools import batched, pairwise
from zoneinfo import ZoneInfo

import openpyxl
from dateutil import parser as dateutil_parser
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Q, Subquery

from allocation.read_model import CONSUMPTION_METER_TYPES, PRODUCTION_METER_TYPES
from allocation.validity import civil_date, merge_intervals, period_end_exclusive_dt, period_window
from metering.importers import csv_confirmation, csv_units
from metering.importers.csv_confirmation import PreviewChanged
from metering.importers.reading_changes import READING_CHANGE_CAP, ReadingChangeRecorder
from metering.importers.limits import (
    MAX_REPORTED_ERRORS,
    MAX_UPLOAD_BYTES,
    TRUNCATION_NOTE,
    add_error,
    mb,
    validate_zip,
)
from metering.pool import MERGED, QUARTER, aligned, check_pool
from metering.models import (
    QuarantinedReading,
    READING_DURATIONS, ImportLog, ImportSource, MeterReading, ReadingChangeKind, ReadingDirection, ReadingResolution,
)
from zev.locks import lock_billing_inputs, lock_zev_key_share
from zev.models import MeteringPoint

# Upload hardening limits — rationale: docs/specs/2026-03-metering-import-and-quality.md §4.4.
MAX_CSV_BYTES = MAX_UPLOAD_BYTES
MAX_CSV_ROWS = getattr(settings, "IMPORT_MAX_ROWS", 200_000)
MAX_CSV_COLUMNS = 1_500
MAX_VALUES_COUNT = 1440  # one value per minute per day
# Timestamp __in chunk size for the standard-profile existence prefetch:
# well below SQLite's 999 and PostgreSQL's 32767 parameter limits.
_STANDARD_PREFETCH_CHUNK = 500
_CREATE_BATCH = 1000  # new standard readings per INSERT
MAX_XLSX_DECOMPRESSED_BYTES = 50 * 1024 * 1024  # decompressed budget, deliberately not aliased to MAX_UPLOAD_BYTES
MAX_XLSX_MEMBERS = 200
MAX_XLSX_RATIO = 500
_DUPLICATE_READING = "Duplicate reading for metering_point + timestamp + direction."
FORMAT_PROFILES = ("standard", "daily_15min")
DAILY_TOTAL_MINUTES = 1440
INTERVAL_RESOLUTIONS = {duration // timedelta(minutes=1): key for key, duration in READING_DURATIONS.items()}
INTERVAL_RESOLUTIONS[DAILY_TOTAL_MINUTES] = ReadingResolution.DAILY
_TIME_LABEL_RE = re.compile(
    r"(?!24:(?!00))(?P<hour>[01]?\d|2[0-4]):(?P<minute>[0-5]\d)(?::00)?"
    r"(?:\s*(?P<zone>CEST|CET|MESZ|MEZ|\+(?:[01]\d|2[0-3]):?[0-5]\d)|\s+Uhr|"
    r"\s*[-–]\s*(?!24:(?!00))(?P<end_hour>[01]?\d|2[0-4]):(?P<end_minute>[0-5]\d))?",
    re.IGNORECASE,
)
_TOTAL_LABEL_RE = re.compile(
    r"(?:sum|somme|summe|tagessumme|tagestotal|gesamtsumme|total|daily total|day total|totale)"
    r"(?:\s*(?:kwh|\(kwh\)|\[kwh\]))?",
    re.IGNORECASE,
)
_NORMAL_DAY = timedelta(hours=24)

DEFAULT_COLUMN_MAP = {
    "meter_id": "meter_id",
    "timestamp": "timestamp",
    "energy_kwh": "energy_kwh",
    "direction": "direction",
    "energy_start": "4",
}


class ImportFileError(ValueError):
    """The complete file is rejected before writing any readings."""

    def __init__(self, message, *, code=None):
        super().__init__(message)
        self.payload = {"error": message}
        if code:
            self.payload.update(code=code, detail=message)


# Zones an offset-less timestamp may be declared in (ADR 0026). Swiss sources
# export Swiss local time; UTC is for the few that export UTC without saying so.
TIMESTAMP_TIMEZONES = {"Europe/Zurich": ZoneInfo("Europe/Zurich"), "UTC": timezone.utc}
DEFAULT_TIMESTAMP_TIMEZONE = "Europe/Zurich"
TIMESTAMP_POSITIONS = ("start", "end")
# Match the hour after a full date, never a two-digit year or a UTC offset.
_HOUR_24 = re.compile(
    r"(?P<date>(?:\d{4}-?W\d{2}-?\d|\d{8}|\d{4}-\d{2}-\d{2}).|\d{1,4}[-./]\d{1,2}[-./]\d{1,4}[Tt ]+)"
    r"24(?P<rest>.*)"
)
_MIDNIGHT_SUFFIX = re.compile(r"(?::00(?::00)?|00(?:00)?)?(?:[.,]0+)?(?:Z|[+-]\d{2}(?::?\d{2})?)?")


class IntervalEndRequired(ValueError):
    """A dated midnight label requires interval-end mode."""


class NonexistentLocalTime(ValueError):
    """A wall-clock time inside the spring DST gap (02:00–02:59 on the switch day)."""


@dataclass(frozen=True)
class DstGapSkip:
    """A zero-energy row at a non-existent local time: skipped with a warning."""

    day: date


@dataclass(frozen=True)
class DayWindow:
    """A daily-profile row's civil day and its [start, end) as UTC instants."""

    day: date
    start: datetime
    end: datetime


@dataclass
class DailyRow:
    """Slots eligible for import and directions visible in the original cells."""

    slots: list[tuple[datetime, str, Decimal]]
    source_directions: set[str]
    error: str | None = None


class TimestampReader:
    """Reads one file's timestamps into UTC instants (ADR 0026).

    A value with an offset is converted as written. An offset-less value is a
    wall-clock time in the declared zone. In Europe/Zurich the autumn DST hour
    occurs twice: per source series, in file order, the first
    occurrence is summer time and the second winter time. The spring hour does
    not exist at all and raises ``NonexistentLocalTime``.

    The repeated-hour rule keeps state, so resolve standard rows in file order.

    With ``position="end"`` the result is the end of the interval. The caller
    subtracts the interval once it is known.
    """

    def __init__(self, timestamp_format=None, zone_name=DEFAULT_TIMESTAMP_TIMEZONE, position="start"):
        self.timestamp_format = timestamp_format
        self.zone = TIMESTAMP_TIMEZONES[zone_name]
        self.marks_end = position == "end"
        self.saw_offset = False
        self._occurrences: dict = {}

    @property
    def is_local(self):
        return self.zone is not timezone.utc

    def parse(self, raw_value):
        """Aware UTC datetime for a value with an offset; naive wall clock otherwise."""
        if isinstance(raw_value, datetime):
            return raw_value.astimezone(timezone.utc) if raw_value.tzinfo else raw_value
        text = "" if raw_value is None else str(raw_value).strip()
        try:
            parsed, closes_day = self._parse_label(text)
            if closes_day:
                if parsed.time() != time.min:
                    raise ValueError(text)
                parsed += timedelta(days=1)
            if parsed.tzinfo:
                parsed = parsed.astimezone(timezone.utc)
        except (ValueError, TypeError, OverflowError):
            preview = text[:100] + ("…" if len(text) > 100 else "")
            raise ValueError(f"Invalid timestamp value '{preview}'.") from None
        if closes_day and not self.marks_end:
            raise IntervalEndRequired(f"Invalid timestamp value '{text[:100]}'. A time of 24:00 marks the end of an interval.")
        return parsed

    def _parse_label(self, text):
        # An explicit format determines which digits are hours. strptime rejects hour 24.
        if self.timestamp_format:
            try:
                return datetime.strptime(text, self.timestamp_format), False
            except ValueError:
                readable, closes_day = _without_2400(text)
                if not closes_day:
                    raise
                return datetime.strptime(readable, self.timestamp_format), True
        readable, closes_day = _without_2400(text)
        return _parse_flexible(readable), closes_day

    def resolve(self, parsed, series_key=None):
        """The UTC instant for a value from ``parse``."""
        if parsed.tzinfo is not None:
            self.saw_offset = True
            return parsed
        if not self.is_local:
            return parsed.replace(tzinfo=timezone.utc)
        summer = parsed.replace(tzinfo=self.zone, fold=0)
        instant = summer.astimezone(timezone.utc)
        if instant.astimezone(self.zone).replace(tzinfo=None) != parsed:
            raise NonexistentLocalTime(parsed)
        winter = parsed.replace(tzinfo=self.zone, fold=1)
        if summer.utcoffset() != winter.utcoffset():
            key = (series_key, parsed)
            seen = self._occurrences.get(key, 0)
            self._occurrences[key] = seen + 1
            if seen:
                return winter.astimezone(timezone.utc)
        return instant

    def day_window(self, raw_day):
        """The civil day a daily-profile row covers."""
        if _is_missing(raw_day):
            raise ValueError("Missing date value for daily profile.")
        if isinstance(raw_day, datetime):
            day = raw_day.date()
        else:
            text = str(raw_day).strip()
            try:
                if self.timestamp_format:
                    day = datetime.strptime(text, self.timestamp_format).date()
                else:
                    # Preserve unambiguous ISO dates; fall back to day-first parsing for
                    # European CSV exports such as 07.01.2026 or 07/01/2026.
                    iso_like = text[:10].count("-") == 2 and text[:4].isdigit()
                    day = _parse_flexible(text, dayfirst=not iso_like).date()
            except (ValueError, TypeError, OverflowError):
                preview = text[:100] + ("…" if len(text) > 100 else "")
                raise ValueError(f"Invalid date value '{preview}'.") from None
        try:
            next_day = day + timedelta(days=1)
            start = datetime(day.year, day.month, day.day, tzinfo=self.zone)
            end = datetime(next_day.year, next_day.month, next_day.day, tzinfo=self.zone)
            return DayWindow(day, start.astimezone(timezone.utc), end.astimezone(timezone.utc))
        except OverflowError:
            raise ValueError(f"Date '{day.isoformat()}' is out of range for a daily profile.") from None


def _coerce_timestamp_timezone(value):
    """Validate the declared zone for offset-less timestamps; default Europe/Zurich."""
    name = DEFAULT_TIMESTAMP_TIMEZONE if value in (None, "") else str(value).strip()
    if name not in TIMESTAMP_TIMEZONES:
        raise ImportFileError(f"timestamp_timezone must be one of {', '.join(TIMESTAMP_TIMEZONES)}.")
    return name


def _coerce_timestamp_position(value, format_profile):
    """Validate the interval edge that timestamps mark; daily profiles have none."""
    if format_profile != "standard":
        return ""
    position = str(value).strip() if value is not None else ""
    if not position:
        return "start"
    if position not in TIMESTAMP_POSITIONS:
        raise ImportFileError(f"timestamp_position must be one of {', '.join(TIMESTAMP_POSITIONS)}.")
    return position


def _day_length_error(window, slots, provided):
    length = window.end - window.start
    kind = ""
    if length < _NORMAL_DAY:
        kind = " (DST start)"
    elif length > _NORMAL_DAY:
        kind = " (DST end)"
    unit = "interval columns" if length > _NORMAL_DAY else "values"
    return (
        f"{window.day.isoformat()} has {slots} intervals in Swiss time{kind}, "
        f"but the row has {provided} {unit}."
    )


def _fit_daily_values(values, window, interval_minutes, zone, *, fixed_spring):
    """Fit (direction, energy) pairs and blank slots to the local day.

    On a fixed spring clock grid the missing hour must be removed before
    trimming blanks, or a blank final slot shifts all readings after 02:00.
    """
    if all(value is None for value in values):
        return None, "Row contains no interval values."
    if interval_minutes == DAILY_TOTAL_MINUTES:
        if values[0] is None or any(value is not None for value in values[1:]):
            return None, "Enter the daily total in the first interval column only."
        return values[:1], None
    if zone is timezone.utc:
        return values, None
    interval = timedelta(minutes=interval_minutes)
    length = window.end - window.start
    if length % interval:
        return values, None
    slots = length // interval
    provided = len(values)
    if provided > slots:
        fitted = list(values)
        width = _NORMAL_DAY // interval if fixed_spring else slots
        while len(fitted) > width and fitted[-1] is None:
            fitted.pop()
        hour = timedelta(hours=1)
        if len(fitted) > slots and length < _NORMAL_DAY and not hour % interval:
            per_hour = hour // interval
            first = 2 * per_hour
            gap_values = (value for value in fitted[first:first + per_hour] if value is not None)
            if len(fitted) - slots == per_hour and all(energy == 0 for _, energy in gap_values):
                fitted = fitted[:first] + fitted[first + per_hour:]
        if len(fitted) > slots:
            return None, _day_length_error(window, slots, provided)
        return fitted, None
    return values, None


@dataclass
class Table:
    """A parsed spreadsheet: column labels plus rows of raw cell values.

    Rows are padded to ``width`` so positional access is always safe. Labels are
    kept as read — strings for CSV headers, native cells for Excel headers and
    integers for headerless files. ``row_widths`` records CSV record widths or
    the rectangular row widths returned by the Excel reader.
    """

    columns: list = field(default_factory=list)
    rows: list = field(default_factory=list)
    row_widths: list[int] = field(default_factory=list)

    @property
    def width(self):
        return len(self.columns)


def _to_bool(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _normalise_delimiter(delimiter):
    if not delimiter:
        return ","
    # The UI exposes a free-text delimiter field, where a tab cannot be typed.
    if delimiter == "\\t":
        return "\t"
    if len(delimiter) != 1:
        raise ImportFileError(
            f"Delimiter must be a single character (got {delimiter!r}). Use '\\t' for a tab."
        )
    return delimiter


def _build_table(raw_rows, *, has_header):
    if not raw_rows:
        return Table()
    if has_header:
        columns, data = list(raw_rows[0]), raw_rows[1:]
    else:
        # Like pandas, the column count is fixed by the first row.
        columns, data = list(range(len(raw_rows[0]))), raw_rows
    width = len(columns)
    rows = [
        list(row) + [None] * (width - len(row)) if len(row) < width else list(row)
        for row in data
    ]
    return Table(columns=columns, rows=rows, row_widths=[len(row) for row in data])


def _read_csv_table(file, *, has_header, delimiter, limit=None):
    # The file is decoded incrementally (no up-front read().decode() pass);
    # blank rows are skipped the way pandas does.
    size_hint = getattr(file, "size", None)
    if size_hint is not None and size_hint > MAX_CSV_BYTES:
        raise ImportFileError(f"File too large ({mb(size_hint)}). Maximum is {mb(MAX_CSV_BYTES)}.")

    file.seek(0)
    # Unwrap Django UploadedFile to the underlying stream for TextIOWrapper.
    binary = getattr(file, "file", file)

    rows = []
    # The header is not a data row, so a headered file may carry one extra row.
    row_cap = MAX_CSV_ROWS + (1 if has_header else 0)
    text_wrapper = None
    try:
        text_wrapper = io.TextIOWrapper(binary, encoding="utf-8-sig", newline="")
        reader = csv.reader(text_wrapper, delimiter=delimiter)
        for row in reader:
            if not row:
                continue
            if limit is not None and len(rows) >= limit:
                break
            if len(row) > MAX_CSV_COLUMNS:
                raise ImportFileError(
                    f"Row {len(rows) + 1} has too many columns ({len(row)} > {MAX_CSV_COLUMNS})."
                )
            if len(rows) >= row_cap:
                raise ImportFileError(f"File has too many rows (exceeds {MAX_CSV_ROWS}).")
            rows.append(row)
    except UnicodeDecodeError as exc:
        raise ImportFileError(
            "File is not valid UTF-8. Re-export it as UTF-8 (in Excel: 'CSV UTF-8') and try again."
        ) from exc
    except csv.Error as exc:
        raise ImportFileError(f"CSV parse error: {exc}") from exc
    finally:
        # Detach (not close): the finalizer of a TextIOWrapper closes the
        # underlying stream, and the caller may still want to read the file.
        if text_wrapper is not None:
            text_wrapper.detach()

    return _build_table(rows, has_header=has_header)


def _read_xlsx_table(file, *, has_header, limit=None):
    # XLSX is a ZIP: validate members / decompressed size / ratio before
    # openpyxl inflates anything (sharedStrings.xml alone can be a bomb).
    file.seek(0)
    try:
        with zipfile.ZipFile(file) as zf:
            validate_zip(
                zf,
                label="Excel file",
                max_members=MAX_XLSX_MEMBERS,
                max_total_bytes=MAX_XLSX_DECOMPRESSED_BYTES,
                max_ratio=MAX_XLSX_RATIO,
                error_cls=ImportFileError,
            )
    except ImportFileError:
        raise
    except zipfile.BadZipFile as exc:
        raise ImportFileError(f"Could not read the Excel file: {exc}") from exc
    except Exception as exc:
        raise ImportFileError(f"Could not validate Excel archive: {exc}") from exc

    file.seek(0)
    try:
        workbook = openpyxl.load_workbook(file, read_only=True, data_only=True, keep_links=False)
    except Exception as exc:  # openpyxl raises a variety of types for bad files
        raise ImportFileError(f"Could not read the Excel file: {exc}") from exc
    try:
        # pandas reads sheet index 0, which is not necessarily the sheet that was
        # selected when the workbook was saved (openpyxl's ``active``).
        sheet = workbook.worksheets[0]
        # A headered sheet carries one extra row beyond the data-row cap.
        row_cap = MAX_CSV_ROWS + (1 if has_header else 0)
        raw_rows = []
        for row in sheet.iter_rows(values_only=True):
            if limit is not None and len(raw_rows) >= limit:
                break
            if len(raw_rows) >= row_cap:
                raise ImportFileError(
                    f"Excel sheet has too many rows (exceeds {MAX_CSV_ROWS})."
                )
            if len(row) > MAX_CSV_COLUMNS:
                raise ImportFileError(
                    f"Excel sheet has too many columns ({len(row)} > {MAX_CSV_COLUMNS})."
                )
            raw_rows.append(list(row))
    finally:
        workbook.close()

    # pandas trims trailing all-empty rows but keeps mid-file ones.
    while raw_rows and all(cell is None for cell in raw_rows[-1]):
        raw_rows.pop()
    return _build_table(raw_rows, has_header=has_header)


def _read_table(file, *, has_header=True, delimiter=",", limit=None):
    name = (getattr(file, "name", "") or "").lower()
    if name.endswith(".xls"):
        raise ImportFileError(
            "Legacy .xls files are not supported. Please save the file as .xlsx or CSV."
        )
    if name.endswith(".xlsx"):
        return _read_xlsx_table(file, has_header=has_header, limit=limit)
    return _read_csv_table(
        file, has_header=has_header, delimiter=_normalise_delimiter(delimiter), limit=limit
    )


def _is_missing(value):
    """True for cells pandas would have reported as NA.

    Note that whitespace-only cells are *not* missing: callers distinguish an
    absent value from a blank one (``Missing`` vs ``Empty`` errors).
    """
    if value is None:
        return True
    if isinstance(value, str):
        return value == ""
    return isinstance(value, float) and value != value


def _parse_meter_id(raw):
    if _is_missing(raw):
        return None, "Missing meter_id value."
    meter_id = str(raw).strip()
    if not meter_id:
        return None, "Empty meter_id value."
    return meter_id, None


def _cell(row, position):
    """Positional access that returns None on a miss, like ``Series.get``."""
    if position is None or position < 0 or position >= len(row):
        return None
    return row[position]


def _csv_error(row_number, meter_id, error):
    """Row error payload; meter_id is attached when the row names a meter."""
    payload = {"row": row_number, "error": str(error)}
    if isinstance(error, IntervalEndRequired):
        payload["code"] = "timestamp_requires_end"
    if meter_id is not None:
        payload["meter_id"] = meter_id
    return payload


def _without_2400(text):
    """Normalize only midnight. Leave the date and offset to the configured parser."""
    match = _HOUR_24.fullmatch(text)
    if not match:
        return text, False
    rest = match["rest"]
    if not _MIDNIGHT_SUFFIX.fullmatch(rest):
        raise ValueError(text)
    return match["date"] + "00" + rest, True


def _parse_flexible(text, *, dayfirst=False):
    """Parse a date/datetime string, preferring ISO-8601 then falling back to dateutil."""
    if not dayfirst:
        try:
            return datetime.fromisoformat(text)
        except ValueError:
            pass
    return dateutil_parser.parse(text, dayfirst=dayfirst)


def _parse_datetime_utc(raw_value):
    """Parse a timestamp that is UTC unless it says otherwise (transfer archives)."""
    try:
        parsed = _parse_flexible(str(raw_value).strip())
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"Invalid timestamp '{str(raw_value)[:100]}'.") from exc


@dataclass(frozen=True, slots=True)
class StandardRow:
    timestamp: datetime | None = None
    direction: str | None = None
    energy: Decimal | None = None
    source_direction: str | None = None
    error: str | IntervalEndRequired | DstGapSkip | None = None


def _interpret_standard_row(row, *, resolved_cols, reader, meter_type, series_key=None):
    """Resolve a timestamp within its source series before splitting signed energy."""
    raw_ts = row[resolved_cols["timestamp"]]
    if _is_missing(raw_ts):
        return StandardRow(error="Missing timestamp value.")
    try:
        parsed = reader.parse(raw_ts)
        energy_raw = csv_units.source_decimal(row[resolved_cols["energy_kwh"]])
    except IntervalEndRequired as exc:
        return StandardRow(error=exc)
    except (InvalidOperation, ValueError, TypeError, OverflowError) as exc:
        return StandardRow(error=str(exc))
    explicit_direction, error = _row_direction(row, resolved_cols)
    if error is not None:
        return StandardRow(error=error)
    if mismatch := _direction_mismatch(meter_type, explicit_direction):
        # Some exports include a zero placeholder for the opposite direction.
        return StandardRow(error=mismatch if energy_raw else None)
    direction, energy = _directed_source(meter_type, energy_raw, explicit_direction)
    # A signed bidirectional stream can change sign even between autumn folds.
    source_direction = explicit_direction if meter_type == "bidirectional" else direction
    try:
        ts = reader.resolve(parsed, (series_key, source_direction))
    except NonexistentLocalTime:
        if energy == 0:
            return StandardRow(error=DstGapSkip(parsed.date()))
        return StandardRow(error=f"Timestamp {str(raw_ts).strip()[:100]} does not exist in Swiss time (DST start).")
    except OverflowError:
        return StandardRow(error="Timestamp is out of range.")
    return StandardRow(ts, direction, energy, source_direction)


def _at_interval_start(reading, minutes):
    """Shift a reading labelled with its interval end; unplaced while the interval is unknown."""
    if reading.timestamp is None:
        return reading
    try:
        return replace(reading, timestamp=reading.timestamp - timedelta(minutes=minutes) if minutes else None)
    except OverflowError:
        return StandardRow(error="Timestamp is out of range.")


def _resolve_column(table, ref):
    """Resolve a column reference to a *position*.

    A reference is either a literal column label or a decimal index. Returning a
    position rather than a label keeps row access uniform for both the named
    columns and the positional interval slots.
    """
    if ref is None:
        return None
    key = str(ref).strip()
    if not key:
        return None
    if key in table.columns:
        return table.columns.index(key)
    if key.isdigit():
        idx = int(key)
        if idx < 0 or idx >= table.width:
            raise KeyError(f"Column index {idx} is out of range (0..{table.width - 1}).")
        return idx
    raise KeyError(f"Column '{key}' not found.")


def _parse_decimal(raw_value):
    """Archive values already represent signed kWh."""
    source = csv_units.source_decimal(raw_value)
    return csv_units.to_kwh(source, csv_units.KWH, None).copy_sign(source)


# OBIS identifiers as VNB exports write them: an optional medium/channel prefix
# ("1-1:"), the C.D.E value groups, and an optional tariff suffix ("*255") —
# e.g. "1-1:1.29.0*255". The C group carries the flow direction for active
# energy: 1 = positive (grid import / consumption), 2 = negative (feed-in).
# Reactive energy (3/4) and every other group are rejected rather than guessed.
_OBIS_RE = re.compile(r"^(?:\d+-\d+:)?(\d+)\.(\d+)\.(\d+)(?:\*\d+)?$")
_OBIS_DIRECTIONS = {"1": "in", "2": "out"}
_DIRECTION_HINT = "Expected 'in', 'out', or an OBIS code such as 1.29.0 (in) or 2.29.0 (out)."


def _parse_direction_token(raw):
    """Map one direction cell to ``in``/``out``.

    Returns ``(direction, error)``; exactly one is None. Accepts the literal
    ``in``/``out`` and the OBIS identifiers VNB profile exports carry in their
    own column, so a file whose only consumption/feed-in discriminator is the
    OBIS code imports without renaming columns.
    """
    token = str(raw).strip()
    if not token:
        return None, None
    lowered = token.lower()
    if lowered in {"in", "out"}:
        return lowered, None
    match = _OBIS_RE.match(token)
    if match is not None:
        direction = _OBIS_DIRECTIONS.get(match.group(1))
        if direction is not None:
            return direction, None
    return None, f"Invalid direction '{token}'. {_DIRECTION_HINT}"


def _row_direction(row, resolved_cols):
    """Explicit direction for a row, from the mapped direction column.

    ``(None, None)`` when no column is mapped or the cell is empty — the
    caller then falls back to meter-type inference.
    """
    direction_col = resolved_cols.get("direction")
    if direction_col is None:
        return None, None
    raw = _cell(row, direction_col)
    if _is_missing(raw):
        return None, None
    return _parse_direction_token(raw)


def _direction_mismatch(meter_type, explicit_direction):
    if meter_type is None or explicit_direction is None:
        return None
    allowed = CONSUMPTION_METER_TYPES if explicit_direction == ReadingDirection.IN else PRODUCTION_METER_TYPES
    if meter_type not in allowed:
        return (
            f"A {meter_type} meter cannot accept '{explicit_direction}'. "
            "Check the direction column mapping and meter type."
        )
    return None


def _directed_source(meter_type, energy, explicit_direction=None):
    if explicit_direction in {"in", "out"}:
        return explicit_direction, energy

    if meter_type == "production":
        return "out", energy
    if meter_type == "bidirectional":
        return ("in" if energy >= 0 else "out"), energy
    return "in", energy


def _meter_queryset_for_user(user, zev):
    qs = MeteringPoint.objects.select_related("zev").filter(zev=zev)
    # Importing writes readings, so it takes a manager of the ZEV (#761).
    from zev.access import can_manage

    return qs if can_manage(user, zev) else qs.none()


def _resolve_columns(table, col, required_keys):
    missing_mapping_keys = [key for key in required_keys if not str(col.get(key) or "").strip()]
    if missing_mapping_keys:
        return None, f"Missing required column mappings for: {', '.join(missing_mapping_keys)}"

    resolved_cols = {}
    try:
        for key in required_keys:
            resolved_cols[key] = _resolve_column(table, col[key])
    except KeyError as exc:
        return None, str(exc)

    direction_ref = col.get("direction")
    try:
        resolved_cols["direction"] = _resolve_column(table, direction_ref) if direction_ref else None
    except KeyError as exc:
        # The default reference is lenient: most files carry no direction
        # column, and falling back to meter-type inference is correct there.
        # A reference the caller chose is not — silently dropping it sends a
        # feed-in file to `in` and collides with the consumption file for the
        # same metering point, so report it as the configuration error it is.
        if str(direction_ref).strip() != DEFAULT_COLUMN_MAP["direction"]:
            return None, str(exc)
        resolved_cols["direction"] = None

    return resolved_cols, None


def _resolve_import_config(table, col, format_profile, timestamp_format):
    format_error = _check_timestamp_format(timestamp_format)
    if not isinstance(format_profile, str) or format_profile not in FORMAT_PROFILES:
        # Required columns depend on the profile.
        profile_error = "Invalid format profile. Expected 'standard' or 'daily_15min'."
        return None, [error for error in (profile_error, format_error) if error]

    required_keys = (
        ["meter_id", "timestamp", "energy_kwh"]
        if format_profile == "standard"
        else ["meter_id", "timestamp", "energy_start"]
    )
    resolved_cols, column_error = _resolve_columns(table, col, required_keys)
    return resolved_cols, [error for error in (column_error, format_error) if error]


def _check_timestamp_format(timestamp_format):
    if not timestamp_format:
        return None
    if "%" not in str(timestamp_format):
        return f"Invalid timestamp format '{timestamp_format}'."
    try:
        fmt = str(timestamp_format)
        # Probe with a timezone-aware datetime so offset-bearing formats
        # (%z/%Z) round-trip instead of being rejected by an empty offset.
        probe = datetime(2000, 1, 2, 3, 4, 5, tzinfo=timezone.utc).strftime(fmt)
        parsed = datetime.strptime(probe, fmt)
        # The format must capture the full calendar date: a year-less
        # format (e.g. "%d.%m") parses to 1900 and would silently shift data.
        if (parsed.year, parsed.month, parsed.day) != (2000, 1, 2):
            return f"Invalid timestamp format '{timestamp_format}'."
    except (ValueError, TypeError):
        return f"Invalid timestamp format '{timestamp_format}'."
    return None


def _coerce_values_count(values_count):
    """Bounds the per-row slot loop."""
    try:
        values_count = int(values_count)
    except (TypeError, ValueError):
        raise ImportFileError(f"values_count must be an integer (got {values_count!r}).")
    if values_count < 1 or values_count > MAX_VALUES_COUNT:
        raise ImportFileError(
            f"values_count must be between 1 and {MAX_VALUES_COUNT} (got {values_count})."
        )
    return values_count


def _coerce_interval_minutes(interval_minutes, format_profile):
    """Timestamps are spaced by this many minutes."""
    try:
        interval_minutes = int(interval_minutes)
    except (TypeError, ValueError):
        raise ImportFileError(f"interval_minutes must be an integer (got {interval_minutes!r}).")
    if interval_minutes < 1:
        raise ImportFileError("interval_minutes must be at least 1.")
    if format_profile == "daily_15min" and interval_minutes not in INTERVAL_RESOLUTIONS:
        raise ImportFileError("Daily profiles must use 15, 30, 60 or 1440 minutes per interval.")
    return interval_minutes


@dataclass(frozen=True)
class SlotChange:
    timestamp: datetime
    direction: str
    energy: Decimal
    old_energy: Decimal | None = None
    old_resolution: str | None = None


def _upsert_reading(mp, ts, direction, energy, batch_id, *, resolution, ref="") -> SlotChange | None:
    defaults = {"estimate_ref": ref, "energy_kwh": energy, "import_source": ImportSource.CSV, "import_batch": batch_id, "resolution": resolution}
    existing, created = MeterReading.objects.select_for_update().get_or_create(
        metering_point=mp, timestamp=ts, direction=direction, defaults=defaults,
    )
    if created:
        return SlotChange(ts, direction, energy)

    old_energy, old_resolution = existing.energy_kwh, existing.resolution
    if old_energy == energy and old_resolution == resolution and not existing.estimate_ref and existing.condition != "56" and not ref:
        return None
    existing.estimate_ref = ref
    existing.energy_kwh = energy
    existing.resolution = resolution
    existing.import_source = ImportSource.CSV
    existing.import_batch = batch_id
    existing.source_creation = None
    existing.source_document_id = ""
    existing.source_delivery_id = ""
    existing.business_reason = ""
    existing.condition = ""
    existing.source_product = ""
    existing.source_unit = ""
    existing.source_meter_id = ""
    existing.save(
        update_fields=[
            "estimate_ref",
            "energy_kwh",
            "resolution",
            "import_source",
            "import_batch",
            "source_creation",
            "source_document_id",
            "source_delivery_id",
            "business_reason",
            "condition",
            "source_product",
            "source_unit",
            "source_meter_id",
        ]
    )
    return SlotChange(ts, direction, energy, old_energy, old_resolution)


def _upsert_slots(mp, slots, batch_id, *, resolution, references=None):
    """Return changed slots with any previous energy and resolution."""
    changes = []
    for ts, direction, energy in slots:
        change = _upsert_reading(mp, ts, direction, energy, batch_id, resolution=resolution,
                                 ref=(references or {}).get((mp.pk, ts, direction), ""))
        if change is not None:
            changes.append(change)
    return changes


def _create_slots(mp, slots, batch_id, *, resolution, references=None):
    """Bulk insert the planned slots, propagating any late collision."""
    def build(ts, direction, energy):
        return MeterReading(
            metering_point=mp,
            timestamp=ts,
            direction=direction,
            energy_kwh=energy,
            estimate_ref=(references or {}).get((mp.pk, ts, direction), ""),
            resolution=resolution,
            import_source=ImportSource.CSV,
            import_batch=batch_id,
        )

    MeterReading.objects.bulk_create([build(*slot) for slot in slots])


def _create_standard_rows(writes, batch_id, *, resolution, references=None):
    """Batch the already converted, deduplicated slots selected by the preview."""
    by_series = {}
    for mp, slots in writes:
        for slot in slots:
            by_series.setdefault((mp, slot[1]), []).append(slot)
    for (mp, _), slots in by_series.items():
        for batch in batched(slots, _CREATE_BATCH):
            _create_slots(mp, batch, batch_id, resolution=resolution, references=references)


@dataclass(frozen=True)
class DailyLayout:
    """Clock headings and the first known non-interval column, relative to energy_start."""

    clock_labels: tuple[re.Match[str] | None, ...]
    stop: int | None
    invalid_clock: int | None = None


def _daily_layout(table, resolved_cols, has_header, interval_minutes):
    start = resolved_cols["energy_start"]
    stop = min(
        (pos - start for key, pos in resolved_cols.items() if key != "energy_start" and pos is not None and pos >= start),
        default=None,
    )
    labels = []
    invalid_clock = None
    if has_header:
        end = start + stop if stop is not None else table.width
        for offset, cell in enumerate(table.columns[start:end]):
            label = "" if _is_missing(cell) else str(cell).strip()
            # In a daily-total profile the selected energy column can itself be labelled "Total".
            if _TOTAL_LABEL_RE.fullmatch(label) and (offset or interval_minutes != DAILY_TOTAL_MINUTES):
                stop = offset
                break
            clock = _TIME_LABEL_RE.fullmatch(csv_units.clock_label(label))
            if not clock and invalid_clock is None and re.search(r"\d{1,2}:\d{2}", label):
                invalid_clock = offset
            labels.append(clock)
    return DailyLayout(tuple(labels), stop, invalid_clock)


def _matches_clock_sequence(labels, window, interval, tz, *, end_labels, fixed_spring):
    """Match either interval starts or ends, including the Swiss repeated hour."""
    def clock_at(index):
        if fixed_spring:
            return window.start.astimezone(tz) + index * interval
        return (window.start + index * interval).astimezone(tz)

    def matches(local, hour, minute):
        expected_hour = 24 if int(hour) == 24 and local == window.end else local.hour
        return (int(hour), int(minute)) == (expected_hour, local.minute)

    span = max(_NORMAL_DAY, window.end - window.start)
    for index, label in enumerate(labels, start=int(end_labels)):
        if label is None or index * interval > span:
            return False
        local = clock_at(index)
        if not matches(local, label["hour"], label["minute"]):
            return False
        if label["end_hour"] and (
            end_labels or (index + 1) * interval > span
            or not matches(clock_at(index + 1), label["end_hour"], label["end_minute"])
        ):
            return False
        zone = (label["zone"] or "").upper()
        if zone:
            zone = {"MEZ": "CET", "MESZ": "CEST"}.get(zone, zone)
            if zone.replace(":", "") not in (local.tzname(), local.strftime("%z")):
                return False
    return True


def _daily_read_count(layout, window, interval, values_count, available, zone, fixed_spring):
    """Select the interval count and report any conflicting layout."""
    length = window.end - window.start
    long_day = length > _NORMAL_DAY and not length % interval
    fall_back_slots = length // interval if long_day and values_count * interval >= _NORMAL_DAY else None
    stop = layout.stop
    if stop is not None and (stop < values_count or (fall_back_slots and stop < fall_back_slots)):
        if fall_back_slots and stop < fall_back_slots:
            return stop, _day_length_error(window, fall_back_slots, stop)
        return stop, f"Non-interval column at slot {stop + 1} overlaps the configured interval columns."

    count = fall_back_slots or values_count
    if layout.invalid_clock is not None and layout.invalid_clock < count:
        return count, "Check the clock headings. Use consecutive interval starts or ends from midnight."
    labels = layout.clock_labels[:count]
    if any(labels):
        if len(labels) < count:
            return values_count, _day_length_error(window, count, len(labels)) if fall_back_slots else "Missing clock headings."
        if not any(
            _matches_clock_sequence(labels, window, interval, zone, end_labels=end, fixed_spring=fixed_spring)
            for end in (False, True)
        ):
            if fall_back_slots:
                return values_count, (
                    f"{window.day.isoformat()} needs {count} interval columns in Swiss time (DST end), "
                    "with both occurrences of the repeated hour in chronological order."
                )
            return values_count, "Check the clock headings. Use consecutive interval starts or ends from midnight."
    elif fall_back_slots and values_count < fall_back_slots:
        error = _day_length_error(window, fall_back_slots, values_count)
        if available >= fall_back_slots:
            error += " Set Intervals per row to the full count after verifying the extra columns are intervals."
        return values_count, error

    if fall_back_slots and stop == fall_back_slots == available:
        return available, "Missing trailing column on the fall-back row. Keep empty fields in their declared positions."
    return max(values_count, count), None


def _parse_daily_values(row, start_pos, values_count, meter_type, explicit_direction):
    """Keep all parseable cells for preview hints, plus the first validation error."""
    required_end = start_pos + values_count
    width = len(row)
    error = None
    if required_end > width:
        error = (
            f"Missing interval column at position {width} "
            f"(slot {max(1, width - start_pos + 1)}/{values_count})."
        )
    values: list = []
    has_energy = False
    for raw_energy in row[start_pos:required_end]:
        if _is_missing(raw_energy) or str(raw_energy).strip() == "":
            values.append(None)
            continue
        try:
            energy = csv_units.source_decimal(raw_energy)
        except (InvalidOperation, ValueError, TypeError, OverflowError) as exc:
            values.append(None)
            if error is None:
                error = str(exc)
        else:
            has_energy = has_energy or bool(energy)
            values.append(_directed_source(meter_type, energy, explicit_direction))
    return values, has_energy, error


def _extra_intervals(row, start, count, layout):
    """Do not silently truncate a wider profile under another file's settings."""
    end = None if layout.stop is None else start + layout.stop
    for index, value in enumerate(row[start + count:end], start=count):
        if _is_missing(value) or not str(value).strip():
            continue
        if index < len(layout.clock_labels) and layout.clock_labels[index]:
            return True
        try:
            csv_units.source_decimal(value)
        except (InvalidOperation, ValueError, TypeError, OverflowError):
            continue  # A trailing text comment is allowed.
        return True
    return False


def _interpret_daily_row(
    row, *, row_width, resolved_cols, window, zone, interval_minutes, values_count, layout, meter_type,
):
    """Return validated UTC slots, source directions, and the row error, if any."""
    start_pos = resolved_cols["energy_start"]
    interval = timedelta(minutes=interval_minutes)
    length = window.end - window.start
    fixed_spring = length < _NORMAL_DAY and interval < _NORMAL_DAY and any(
        layout.clock_labels[length // interval:values_count]
    )
    count, layout_error = _daily_read_count(
        layout, window, interval, values_count, max(0, row_width - start_pos), zone, fixed_spring,
    )
    explicit_direction, direction_error = _row_direction(row, resolved_cols)
    inference_type = meter_type if meter_type is not None else "consumption"
    interval_row = row[:row_width] if length > _NORMAL_DAY and row_width < len(row) else row
    values, has_energy, error = _parse_daily_values(interval_row, start_pos, count, inference_type, explicit_direction)
    error = error or layout_error
    if not error and _extra_intervals(row, start_pos, count, layout):
        error = "Extra interval columns. Check the count or label the trailing total."
    # Day-level hints include parseable cells even when validation or DST fitting drops them.
    directions = set()
    if direction_error is None:
        directions = {value[0] for value in values if value is not None}
    if error is None:
        values, error = _fit_daily_values(values, window, interval_minutes, zone, fixed_spring=fixed_spring)
    error = error or direction_error
    # Unknown meters need field validation and hints without constructing timestamps.
    if error is not None or meter_type is None:
        return DailyRow([], directions, error)
    if mismatch := _direction_mismatch(meter_type, explicit_direction):
        if has_energy:
            return DailyRow([], directions, mismatch)
        return DailyRow([], set())

    try:
        slots = [
            (window.start + timedelta(minutes=interval_minutes * slot), *value)
            for slot, value in enumerate(values) if value is not None
        ]
    except OverflowError:
        # A long row or interval can run past the last representable timestamp.
        return DailyRow([], directions, f"Date '{window.day.isoformat()}' is out of range for a daily profile.")
    if slots and slots[-1][0] >= window.end:
        # UTC profiles have no DST fitting. A populated extra slot would
        # fall outside the day checked for existing readings and overwrites.
        return DailyRow([], directions, f"Interval extends past the end of {window.day.isoformat()}.")
    return DailyRow(slots, directions)


def _reading_state(rows):
    """Keep the previous values, resolution and batch bound to the confirmation."""
    return {
        (mp, ts, direction): (energy, resolution, batch, ref or condition == "56")
        for mp, ts, direction, energy, resolution, batch, ref, condition in rows.values_list(
            "metering_point_id", "timestamp", "direction", "energy_kwh", "resolution", "import_batch", "estimate_ref", "condition",
        )
    }


def _overlap_bounds(start, end):
    """Include intervals that can spill into the first day, even from a different time zone."""
    try:
        fixed = start - max(READING_DURATIONS.values())
        daily = start - timedelta(hours=25)  # longest Swiss day
    except OverflowError:
        return Q(timestamp__lt=end)
    return Q(timestamp__gt=daily, timestamp__lt=end) & (Q(timestamp__gt=fixed) | Q(resolution=ReadingResolution.DAILY))


def _duration(start, resolution):
    if resolution != ReadingResolution.DAILY:
        return READING_DURATIONS[resolution]
    if start.astimezone(timezone.utc).time() == time.min:
        return _NORMAL_DAY
    return period_end_exclusive_dt(civil_date(start)) - start


def _collision(mp, direction, ts):
    return _interval_error(
        "standard_interval_collision",
        "Intervals overlap. Check start times and the time zone. Overwrite requires matching start times.",
        mp.meter_id, direction, civil_date(ts),
    )


def _overlapping_start(starts, resolution, ts, stored):
    """Compare a retained reading with its two neighbours in a sorted, non-overlapping series."""
    pos = bisect_left(starts, ts)
    if pos and ts - starts[pos - 1] < _duration(starts[pos - 1], resolution):
        return starts[pos - 1]
    if pos < len(starts) and starts[pos] - ts < _duration(ts, stored):
        return starts[pos]
    return None


def _prefetch_daily_existing(table, resolved_cols, meter_lookup, reader):
    """Fetch existing daily readings in one query per contiguous file-day block.

    Sparse files must not turn their earliest/latest dates into a large range
    query. Rows with unresolvable meters or dates are skipped here; the main
    loop reports them individually.
    """
    windows = set()
    mp_ids = set()
    for row in table.rows:
        meter_id, _ = _parse_meter_id(row[resolved_cols["meter_id"]])
        mp = meter_lookup.get(meter_id)
        if mp is None:
            continue
        try:
            window = reader.day_window(row[resolved_cols["timestamp"]])
        except (ValueError, TypeError, OverflowError):
            continue
        mp_ids.add(mp.id)
        windows.add((window.start, window.end))

    existing = {}
    for start, end in merge_intervals(windows):
        rows = MeterReading.objects.filter(_overlap_bounds(start, end), metering_point_id__in=mp_ids)
        existing.update(_reading_state(rows))
    return existing


def _coerce_standard_interval(value):
    if value is None or not str(value).strip():
        return None
    if str(value).strip() not in ("15", "30", "60"):
        raise ImportFileError("standard_interval_minutes must be 15, 30 or 60.")
    return int(value)


def _interval_error(code, message, meter_id, direction, day=None):
    return {
        "row": None, "code": code, "error": message, "meter_id": meter_id,
        **({"direction": direction} if direction else {}),
        **({"day": day.isoformat()} if day else {}),
    }


def _standard_interval(streams, selected):
    """Check each source independently. A selection confirms gaps, never a different step."""
    minutes = selected
    ambiguous = None
    for key, timestamps in streams.items():
        steps = {b - a for a, b in pairwise(sorted(timestamps))}
        if not steps:
            ambiguous = ambiguous or key
            continue
        step = min(steps)
        if step not in READING_DURATIONS.values() or any(delta % step for delta in steps):
            return None, _interval_error(
                "standard_interval_unsupported",
                "Check the spacing. Use 15-minute, 30-minute or hourly readings, or a daily profile for daily totals.", *key,
            )
        if minutes is not None and step != timedelta(minutes=minutes):
            if selected is not None:
                return None, _interval_error(
                    "standard_interval_conflict", "The selected interval does not match the readings.", *key,
                )
            return None, _interval_error("standard_interval_mixed", "Import each interval in a separate file.", *key)
        minutes = step // timedelta(minutes=1)
        if len(steps) > 1:
            ambiguous = ambiguous or key

    if ambiguous and selected is None:
        return None, _interval_error(
            "standard_interval_required",
            "Gaps or a single timestamp prevent detection. Check the source and select its interval.", *ambiguous,
        )
    return minutes if streams else None, None


def _standard_overlap(slots, resolution, allow_repair, existing):
    """Check half-open destination intervals, including across Swiss midnight."""
    duration = READING_DURATIONS[resolution]
    ordered = {}
    affected_days = {}
    ranges = []

    for (mp, direction), timestamps in slots.items():
        try:
            days = {civil_date(ts) for ts in timestamps}
            windows = merge_intervals(period_window(day, day) for day in days)
            for start, end in windows:
                bounds = _overlap_bounds(start, end + duration)
                ranges.append(Q(bounds, metering_point=mp, direction=direction))
        except OverflowError:
            return _interval_error(
                "standard_interval_date", "A timestamp is outside the supported Swiss date range.", mp.meter_id, direction,
            )
        # Signed and explicit source streams may converge on the same destination.
        starts = sorted(timestamps)
        for a, b in pairwise(starts):
            if b - a < duration:
                return _collision(mp, direction, b)
        ordered[mp, direction] = starts
        affected_days[mp, direction] = days

    # Limit SQL parameters and expression depth even for many isolated dates.
    points = {mp.id: mp for mp, _ in slots}
    repair = None
    for batch in batched(ranges, 100):
        rows = MeterReading.objects.filter(Q(*batch, _connector=Q.OR)).order_by("timestamp").values_list(
            "metering_point_id", "direction", "timestamp", "resolution", "energy_kwh", "import_batch",
            "estimate_ref", "condition",
        )
        for pk, direction, ts, stored, energy, import_batch, ref, condition in rows.iterator():
            mp = points[pk]
            exact = ts in slots[mp, direction]
            if stored != resolution and civil_date(ts) in affected_days[mp, direction]:
                if not exact:
                    return _interval_error(
                        "standard_interval_unmatched",
                        "Existing readings at another interval are missing from this file. Overwrite cannot remove them.",
                        mp.meter_id, direction, civil_date(ts),
                    )
                if not allow_repair and repair is None:
                    repair = _interval_error(
                        "standard_interval_overlap",
                        "To correct the stored interval, select the source interval and enable overwrite.",
                        mp.meter_id, direction, civil_date(ts),
                    )
            if exact:
                existing[pk, ts, direction] = energy, stored, import_batch, ref or condition == "56"
                continue
            overlap = _overlapping_start(ordered[mp, direction], resolution, ts, stored)
            if overlap is not None:
                return _collision(mp, direction, overlap)
    return repair


def _standard_interval_warning(slots, resolution):
    """Compare only the latest reading in each incoming direction, for preview advice."""
    for direction in ReadingDirection.values:
        ids = [mp.id for mp, d in slots if d == direction]
        if not ids:
            continue
        latest = MeterReading.objects.filter(
            metering_point_id=OuterRef("pk"), direction=direction,
        ).order_by("-timestamp").values("resolution")[:1]
        points = MeteringPoint.objects.filter(pk__in=ids).annotate(latest=Subquery(latest))
        for meter_id, stored in points.values_list("meter_id", "latest"):
            if stored and stored != resolution:
                return {"meter_id": meter_id, "direction": direction}
    return None


@dataclass(slots=True)
class StandardRows:
    rows: list[StandardRow | None]
    slots: dict
    minutes: int | None
    error: dict | None
    existing: dict
    sources: set = field(default_factory=set)
    suggested_position: str | None = None


def _autumn_sources(labels):
    """Recognize one local pass before shifting end labels or routing signed values."""
    result = set()
    for ts in labels:
        if ts.minute or not aligned(ts):
            continue
        local = ts.astimezone(TIMESTAMP_TIMEZONES[DEFAULT_TIMESTAMP_TIMEZONE])
        if local.hour != 2 or local.fold or (ts + 4 * QUARTER).astimezone(local.tzinfo).fold != 1:
            continue
        if all(((ts + i * QUARTER) in labels) == (i < 4 or i == 8) for i in range(9)):
            result.update(ts + i * QUARTER for i in range(4))
    return result


def _prepare_standard_rows(table, resolved_cols, meter_lookup, reader, selected, overwrite, *, preview=False, estimate=False):
    """Resolve DST in file order. Check spacing by source and storage by destination.

    Slots group interval starts by meter and direction.
    """
    streams, slots = {}, {}
    points = [None] * len(table.rows)
    interpreted_rows = [None] * len(table.rows)
    for idx, row in enumerate(table.rows):
        meter_id, _ = _parse_meter_id(row[resolved_cols["meter_id"]])
        mp = meter_lookup.get(meter_id)
        if mp is None:
            continue
        reading = _interpret_standard_row(
            row, resolved_cols=resolved_cols, reader=reader, meter_type=mp.meter_type, series_key=meter_id,
        )
        interpreted_rows[idx] = reading
        if reading.timestamp is not None:
            streams.setdefault((meter_id, reading.source_direction), set()).add(reading.timestamp)
            points[idx] = mp

    once = {}
    detection = streams
    if reader.is_local and not reader.saw_offset and not estimate and selected in (None, 15):
        once = {key: originals for key, labels in streams.items() if (originals := _autumn_sources(labels))}
        if once:
            detection = streams.copy()
            for key, originals in once.items():
                detection[key] = streams[key] | {ts + 4 * QUARTER for ts in originals}
    minutes, error = (15, None) if estimate else _standard_interval(detection, selected)
    sources = set()
    for idx, mp in enumerate(points):
        if mp is None:
            continue
        reading = interpreted_rows[idx]
        label = reading.timestamp
        if reader.marks_end:
            reading = interpreted_rows[idx] = _at_interval_start(reading, minutes)
        if reading.timestamp is not None:
            slots.setdefault((mp, reading.direction), set()).add(reading.timestamp)
            if once and label in once.get((mp.meter_id, reading.source_direction), ()):
                sources.add((mp.pk, reading.timestamp, reading.direction))

    existing = {}
    if minutes:
        error = _standard_overlap(slots, INTERVAL_RESOLUTIONS[minutes], selected is not None and overwrite, existing)
    if error:
        # Rejected files still report duplicate counts even if the overlap scan stopped early.
        existing = _prefetch_standard_existing(slots)
    result = StandardRows(interpreted_rows, slots, None if error else minutes, error, existing, sources)
    if preview and result.minutes:
        result.suggested_position = _suggested_position(detection, timedelta(minutes=minutes), reader)
    return result


def _suggested_position(streams, interval, reader):
    """``"end"`` if a file read as starts covers whole days only as ends: 00:15 to 00:00.

    No hint for offsets: a UTC day of starts also runs from 01:00 to 00:00 Swiss time.
    """
    if not streams or reader.marks_end or reader.saw_offset:
        return None

    def is_midnight(instant):
        return instant.astimezone(reader.zone).time() == time.min

    for stream in streams.values():
        start, end = min(stream) - interval, max(stream)
        if end - start != len(stream) * interval or not is_midnight(start) or not is_midnight(end):
            return None
    return "end"


def _prefetch_standard_existing(series):
    """Fetch only the file's exact timestamps for each meter and direction."""
    existing = {}
    for (mp, direction), timestamps in series.items():
        for chunk in batched(timestamps, _STANDARD_PREFETCH_CHUNK):
            rows = MeterReading.objects.filter(metering_point=mp, direction=direction, timestamp__in=chunk)
            existing.update(_reading_state(rows))
    return existing


class SlotImpact:
    """Simulate an import in file order so the preview and the write plan agree."""

    def __init__(self, known, minutes, overwrite, sample_limit):
        self.known = known
        self.minutes = minutes
        self.resolution = INTERVAL_RESOLUTIONS.get(minutes)
        self.overwrite = overwrite
        self.sample_limit = min(3, sample_limit)
        self.examples = {}
        self.extra = []
        self.zeros = []
        self.totals = {d: Decimal("0.0000") for d in ("in", "out")}
        self.delta = self.totals.copy()
        self.state = hashlib.sha256()

    @property
    def samples(self):
        return [*self.examples.values(), *self.extra, *self.zeros][:self.sample_limit]

    def _sample(self, meter, ts, direction, source, unit, energy, row):
        # Prefer nonzero examples from distinct streams over midnight placeholders.
        key = meter.pk, direction
        fallback = self.extra if energy else self.zeros
        representative = energy and key not in self.examples
        if not representative and len(fallback) >= self.sample_limit:
            return
        value = str(source)
        sample = {
            "row": row, "meter_id": meter.meter_id, "timestamp": ts.isoformat(),
            "direction": direction, "source": value if len(value) <= 100 else f"≈{source:.16E}",
            "unit": unit, "energy_kwh": str(energy),
        }
        if representative:
            self.examples[key] = sample
        else:
            fallback.append(sample)

    def add_row(self, meter, slots, unit, row_number, errors, *, split=False):
        valid = unit and (self.minutes is not None or unit != csv_units.KW)
        try:
            energies = [csv_units.to_kwh(source, unit, self.minutes) for _, _, source in slots] if valid else None
        except InvalidOperation as exc:
            add_error(errors, _csv_error(row_number, meter.meter_id, str(exc)))
            return [], 0
        if split and energies:
            first = (energies[0] / 2).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            ts, direction, original = slots[0]
            slots = [slots[0], (ts + 4 * QUARTER, direction, original)]
            energies = [first, energies[0] - first]
        changes = []
        duplicates = 0
        for index, (ts, direction, source) in enumerate(slots):
            key = (meter.pk, ts, direction)
            prior = self.known.get(key)
            if prior is not None:
                duplicates += 1
            if energies is None:
                # Count duplicates even when a unit choice is still missing.
                self.known.setdefault(key, (Decimal(0), None, None, False))
                continue
            energy = energies[index]
            self.state.update(repr((key, meter.meter_type, prior, energy, self.resolution)).encode())
            self.totals[direction] += energy
            if len(self.examples) < self.sample_limit:
                self._sample(meter, ts, direction, source, unit, energy, row_number)
            if prior is None or (self.overwrite and (prior[:2] != (energy, self.resolution) or prior[3] or split)):
                self.delta[direction] += energy - (prior[0] if prior else 0)
                changes.append((ts, direction, energy))
                self.known[key] = (energy, self.resolution, None, False)
        return changes, duplicates


@dataclass
class CsvPlan:
    writes: list = field(default_factory=list)
    duplicates: list = field(default_factory=list)
    gaps: dict = field(default_factory=dict)
    decision: dict = field(default_factory=dict)
    key: str | None = None
    expected_state: str | None = None
    previous: ImportLog | None = None
    digest: str = ""
    state: str = ""
    references: dict = field(default_factory=dict)


@dataclass
class CsvOptions:
    column_map: dict | None = None
    timestamp_format: str | None = None
    has_header: bool | str = True
    delimiter: str = ","
    format_profile: str = "standard"
    interval_minutes: int | str | None = None
    standard_interval_minutes: int | str | None = None
    values_count: int | str = 96
    overwrite_existing: bool | str = False
    timestamp_timezone: str | None = DEFAULT_TIMESTAMP_TIMEZONE
    timestamp_position: str | None = "start"
    source_unit: str | None = None
    series_units: str | None = None
    estimate_ref: str | None = None
    autumn_hour: str = "missing"

    def __post_init__(self):
        if self.autumn_hour not in ("missing", "merged"):
            raise ImportFileError("Choose missing or merged for the autumn hour.", code="csv_autumn_series")
        if self.estimate_ref is not None:
            if not isinstance(self.estimate_ref, str):
                raise ImportFileError("Enter an approval reference.", code="csv_estimate_reference")
            self.estimate_ref = self.estimate_ref.strip()
            if not 1 <= len(self.estimate_ref) <= 100 or self.estimate_ref == MERGED:
                raise ImportFileError("Enter an approval reference of 1–100 characters.", code="csv_estimate_reference")
            if self.format_profile != "standard" or self.autumn_hour == "merged" or _to_bool(self.overwrite_existing, default=False):
                raise ImportFileError("Estimates require a standard file without merging or overwriting.", code="csv_estimate_format")
            if self.timestamp_position not in (None, "", "start") or _coerce_standard_interval(self.standard_interval_minutes) not in (None, 15):
                raise ImportFileError("Estimates require quarter-hour starts.", code="csv_estimate_format")
            self.timestamp_position = "start"
            self.standard_interval_minutes = 15
        if self.autumn_hour == "merged" and self.format_profile != "standard":
            raise ImportFileError("Only standard quarter-hour files support the autumn split.", code="csv_autumn_series")
        self.column_map = {**DEFAULT_COLUMN_MAP, **(self.column_map or {})}
        self.has_header = _to_bool(self.has_header, default=True)
        self.overwrite_existing = _to_bool(self.overwrite_existing, default=False)
        if self.interval_minutes is not None:
            self.interval_minutes = _coerce_interval_minutes(self.interval_minutes, self.format_profile)
        if self.format_profile == "standard":
            self.standard_interval_minutes = _coerce_standard_interval(self.standard_interval_minutes)
        self.values_count = _coerce_values_count(self.values_count)
        self.timestamp_timezone = _coerce_timestamp_timezone(self.timestamp_timezone)
        self.timestamp_position = _coerce_timestamp_position(self.timestamp_position, self.format_profile)


def _source_columns(table, resolved_cols, options, interval_minutes):
    """Limit unit evidence to the selected block, including any extended autumn slots."""
    is_daily = options.format_profile == "daily_15min"
    layout = None
    start = resolved_cols["energy_start" if is_daily else "energy_kwh"]
    count = options.values_count if is_daily else 1
    if is_daily:
        layout = _daily_layout(table, resolved_cols, options.has_header, interval_minutes)
        if interval_minutes < DAILY_TOTAL_MINUTES and count * interval_minutes >= 1440:
            # The clock sequence can extend the selected block on a 25-hour day.
            count = max(count, min(1500 // interval_minutes, len(layout.clock_labels)))
    headers = table.columns[start:start + count] if options.has_header else []
    unit_columns = csv_units.unit_columns(table, options.has_header, resolved_cols, start, count)
    obis_columns = {i for i, name in enumerate(table.columns) if options.has_header and str(name).strip().lower() == "obis"}
    if resolved_cols.get("direction") is not None:
        obis_columns.add(resolved_cols["direction"])
    return layout, headers, unit_columns, obis_columns


def _standard_inputs(zev, standard, options):
    references = {}
    if options.autumn_hour == "merged":
        if not standard.sources or standard.minutes != 15:
            raise ImportFileError("No single autumn hour found.", code="csv_autumn_series")
        for (mp, direction), starts in standard.slots.items():
            added = {ts + 4 * QUARTER for ts in starts if (mp.pk, ts, direction) in standard.sources}
            starts.update(added)
        references = {(pk, ts + delta, d): MERGED for pk, ts, d in standard.sources
                      for delta in (timedelta(0), 4 * QUARTER)}
        known = _prefetch_standard_existing(standard.slots)
    else:
        known = standard.existing
    if options.estimate_ref:
        if known or not standard.slots:
            raise ImportFileError("Estimates must fill empty slots.", code="csv_estimate_slot")
        references = {(mp.pk, ts, d): options.estimate_ref for (mp, d), times in standard.slots.items() for ts in times}
        expected = set(references)
        dates = {civil_date(ts) for _, ts, _ in expected}
        check_pool(zev, dict.fromkeys(dates), missing=lambda point, _name, ts, d: expected.discard((point, ts, d)))
        if expected:
            raise ImportFileError("Only missing in-service quarter hours can be estimated.", code="csv_estimate_slot")
    elif not options.overwrite_existing and references.keys() & known.keys():
        raise ImportFileError("The repeated hour already contains readings.", code="csv_autumn_overwrite")
    if references:
        dates = [ts for _, ts, _ in references]
        held = QuarantinedReading.objects.filter(
            metering_point_id__in={pk for pk, _, _ in references}, timestamp__range=(min(dates), max(dates)),
        ).values_list("metering_point_id", "timestamp", "direction")
        if any(key in references for key in held):
            raise ImportFileError("A held reading cannot be estimated.", code="csv_estimate_slot")
    return known, references


def _check_replacements(plan, replaced, original, resolution):
    # Keep both passes together in one deletable batch. Leave identical groups untouched.
    affected = {(pk, civil_date(ts), d) for pk, ts, d in replaced}
    dates = [day for _, day, _ in affected]
    start, end = period_window(min(dates), max(dates))
    for pk, ts, d in MeterReading.objects.filter(
        metering_point_id__in={pk for pk, _, _ in affected}, timestamp__gte=start, timestamp__lt=end, estimate_ref=MERGED,
    ).values_list("metering_point_id", "timestamp", "direction"):
        if (pk, civil_date(ts), d) in affected and (pk, ts, d) not in replaced:
            raise ImportFileError("Correct both passes of the autumn hour together.", code="csv_autumn_overwrite")
    if not original:
        return
    changed = {
        (mp.pk, civil_date(ts), d)
        for mp, slots in plan.writes for ts, d, energy in slots
        if (mp.pk, ts, d) in plan.references and original.get((mp.pk, ts, d)) != (energy, resolution)
    }
    plan.writes = [
        (mp, slots) for mp, slots in plan.writes
        if (mp.pk, slots[0][0], slots[0][1]) not in plan.references
        or (mp.pk, civil_date(slots[0][0]), slots[0][1]) in changed
    ]


def _prepare_csv(file, user, zev, options, *, commit=False, confirmation=None, max_rows=30):
    try:
        default, overrides = csv_units.parse_units(options.source_unit, options.series_units)
    except ValueError as exc:
        raise ImportFileError(str(exc)) from exc
    interval_minutes = options.interval_minutes if options.interval_minutes is not None else 15
    table = _read_table(file, has_header=options.has_header, delimiter=options.delimiter)
    settings = {**asdict(options), "source_unit": default, "series_units": overrides}
    plan = CsvPlan(digest=csv_confirmation.fingerprint(file, user, zev, settings))
    resolved_cols, config_errors = _resolve_import_config(table, options.column_map, options.format_profile, options.timestamp_format)
    if commit:
        # A file-level error can still create a rejection log.
        lock_zev_key_share(zev.pk)
        lock_billing_inputs(zev.pk)
        if confirmation:
            plan.key, plan.expected_state = csv_confirmation.verify_preview(confirmation, plan.digest)
            if not plan.key:
                raise PreviewChanged
            plan.previous = csv_confirmation.prior_import(plan.key)
            if plan.previous:
                return None, plan
    if config_errors and (options.estimate_ref or options.autumn_hour == "merged"):
        raise ImportFileError("The entire estimate file must be valid.", code="csv_estimate_format")
    if config_errors:
        return {
            "rows_total": len(table.rows),
            "interval_minutes": None,
            "preview_rows": [],
            "summary": {"existing_metering_points": 0, "missing_metering_points": 0, "rows_previewed": 0, "rows_skipped_existing": 0, "readings_existing": 0},
            "missing_meter_ids": [],
            "errors": [{"row": None, "error": error} for error in config_errors],
            "timestamp_timezone": options.timestamp_timezone,
            "timestamp_position": options.timestamp_position,
            "rows_skipped_dst_gap": 0,
        }, plan

    layout, headers, unit_columns, obis_columns = _source_columns(table, resolved_cols, options, interval_minutes)
    is_daily = layout is not None
    explicit_minutes = options.interval_minutes if is_daily else options.standard_interval_minutes

    meters = _meter_queryset_for_user(user, zev)
    if commit:
        meters = meters.order_by("pk").select_for_update(of=("self",))
    meter_lookup = {mp.meter_id: mp for mp in meters}
    preview_rows: list[dict] = []
    existing_ids: set[str] = set()
    missing_ids: set[str] = set()
    errors: list[dict] = []
    meter_pos = resolved_cols["meter_id"]
    reader = TimestampReader(options.timestamp_format, options.timestamp_timezone, options.timestamp_position)
    interval_warning = suggested_position = None
    resolved_minutes = interval_minutes
    sources = set()
    if is_daily:
        known = _prefetch_daily_existing(
            table, resolved_cols, meter_lookup, reader,
        )
    else:
        standard = _prepare_standard_rows(
            table, resolved_cols, meter_lookup, reader, options.standard_interval_minutes, options.overwrite_existing,
            preview=not commit, estimate=bool(options.estimate_ref),
        )
        resolved_minutes = standard.minutes
        suggested_position = standard.suggested_position
        if standard.error:
            errors.append(standard.error)
        elif resolved_minutes and options.standard_interval_minutes is None:
            interval_warning = _standard_interval_warning(standard.slots, INTERVAL_RESOLUTIONS[resolved_minutes])
        sources = standard.sources
        known, plan.references = _standard_inputs(zev, standard, options)
    # Only rows that will actually be written can replace a merged series.
    marked = {key for key, prior in known.items() if prior[3] == MERGED} if options.overwrite_existing else set()
    replaced = set()
    split_sources = set()
    original = {key: known[key][:2] for key in marked if key in plan.references}
    # Day-level index for the existing_data flag: any reading that day with an
    # overlapping direction warns, even when no exact slot collides (e.g. an
    # hourly 06:00 reading vs a midnight daily slot).
    preexisting_by_mp_dir: dict = {}
    daily_changes = {}
    if is_daily:
        for mp_id, ts, direction in known:
            preexisting_by_mp_dir.setdefault((mp_id, direction), []).append(ts)
    units = csv_units.UnitSelection(default, overrides, headers, resolved_minutes, explicit_minutes)
    unlabelled_profile = is_daily and not any(layout.clock_labels)
    impact = SlotImpact(known, resolved_minutes, options.overwrite_existing, max_rows)
    dst_gap_skipped = 0
    check_profile_width = False

    skipped_existing = 0
    readings_existing = 0
    truncated = False
    for idx, row in enumerate(table.rows):
        row_number = idx + (2 if options.has_header else 1)
        # Rows are padded to table width, so positional access is safe.
        raw_timestamp = row[resolved_cols["timestamp"]]
        meter_id, meter_error = _parse_meter_id(row[meter_pos])
        mp = None
        window = None
        interval_start = None
        row_directions: list = []
        slots = ()
        source_direction = None
        # After the error cap, keep scanning meter IDs so summary counts stay exact.
        deep = len(errors) < MAX_REPORTED_ERRORS
        if not deep:
            truncated = True
        if meter_error is not None:
            if deep:
                add_error(errors, _csv_error(row_number, None, meter_error))
        else:
            mp = meter_lookup.get(meter_id)
            if mp is None:
                missing_ids.add(meter_id)
                if commit:
                    add_error(errors, _csv_error(row_number, meter_id, f"Metering point '{meter_id}' not found or not accessible."))
                    continue
            else:
                existing_ids.add(meter_id)
        # Fields are validated whether or not the meter exists, so a file of
        # unknown meters cannot hide errors the import would surface.
        preview_existing_data = False
        if is_daily:
            source_directions: set[str] = set()
            if deep or idx < max_rows:
                try:
                    window = reader.day_window(raw_timestamp)
                except (ValueError, TypeError, OverflowError) as exc:
                    if deep:
                        add_error(errors, _csv_error(row_number, meter_id, str(exc)))
            if deep and window is not None:
                daily = _interpret_daily_row(
                    row,
                    row_width=table.row_widths[idx],
                    resolved_cols=resolved_cols,
                    window=window,
                    zone=reader.zone,
                    interval_minutes=interval_minutes,
                    values_count=options.values_count,
                    layout=layout,
                    meter_type=mp.meter_type if mp is not None else None,
                )
                source_directions = daily.source_directions
                if mp is not None and idx < max_rows:
                    preview_existing_data = any(
                        window.start <= ts < window.end
                        for direction in source_directions
                        for ts in preexisting_by_mp_dir.get((mp.id, direction), ())
                    )
                if daily.error is not None:
                    add_error(errors, _csv_error(row_number, meter_id, daily.error))
                elif mp is not None:
                    slots = daily.slots
                    explicit, _ = _row_direction(row, resolved_cols)
                    source_direction = explicit if mp.meter_type == "bidirectional" else next(iter(source_directions), None)
        elif deep:
            interpreted = standard.rows[idx]
            if interpreted is None:
                interpreted = _interpret_standard_row(
                    row,
                    resolved_cols=resolved_cols,
                    reader=reader,
                    meter_type=None,
                    series_key=meter_id,
                )
                if reader.marks_end:
                    interpreted = _at_interval_start(interpreted, resolved_minutes)
            ts, direction, row_error = interpreted.timestamp, interpreted.direction, interpreted.error
            if options.estimate_ref and (not ts or not direction or not _row_direction(row, resolved_cols)[0]):
                raise ImportFileError("Estimates require a timestamp, explicit direction and energy on every row.", code="csv_estimate_format")
            if isinstance(row_error, DstGapSkip):
                # Not an error: the import skips it with a warning.
                dst_gap_skipped += 1
                plan.gaps[row_error.day] = plan.gaps.get(row_error.day, 0) + 1
            elif row_error is not None:
                add_error(errors, _csv_error(row_number, meter_id, row_error))
            elif direction is not None:
                row_directions = [direction]
                if ts is not None and (not reader.marks_end or resolved_minutes):
                    interval_start = ts
                if mp is not None and interval_start is not None:
                    slots = [(ts, direction, interpreted.energy)]
                    source_direction = interpreted.source_direction
        if slots:
            unit = units.resolve(mp, source_direction, [_cell(row, i) for i in unit_columns],
                                 row_number, [_cell(row, i) for i in obis_columns])
            if unlabelled_profile and unit == csv_units.KW:
                if len(slots) * timedelta(minutes=interval_minutes) != window.end - window.start:
                    check_profile_width = True
            split = options.autumn_hour == "merged" and (mp.pk, interval_start, direction) in sources
            if split:
                key = (mp.pk, interval_start, direction)
                if key in split_sources:
                    raise ImportFileError("Duplicate estimate slot.", code="csv_estimate_slot")
                split_sources.add(key)
            changes, duplicates = impact.add_row(mp, slots, unit, row_number, errors, split=split)
            if marked:
                replaced.update((mp.pk, ts, d) for ts, d, _ in changes if (mp.pk, ts, d) in marked)
            if duplicates and (options.estimate_ref or split and not options.overwrite_existing):
                raise ImportFileError("Duplicate estimate slot.", code="csv_estimate_slot")
            if is_daily:
                for ts, direction, _ in changes:
                    if (mp.id, direction) in preexisting_by_mp_dir:
                        daily_changes.setdefault((mp, direction), set()).add(ts)
            if changes and commit:
                plan.writes.append((mp, changes))
            if duplicates:
                readings_existing += duplicates
                preview_existing_data = True
                if duplicates == len(slots) and not options.overwrite_existing:
                    skipped_existing += 1
                    add_error(plan.duplicates, _csv_error(row_number, meter_id, _DUPLICATE_READING))
        if idx < max_rows:
            item = {
                "row": row_number,
                "meter_id": meter_id,
                "metering_point_exists": mp is not None,
                "meter_type": mp.meter_type if mp else None,
                "timestamp": None if _is_missing(raw_timestamp) else str(raw_timestamp),
                "existing_data": preview_existing_data,
                "directions": sorted(source_directions) if is_daily else row_directions,
            }
            if is_daily:
                if window is not None:
                    item["timestamp"] = window.day.isoformat()
                item.update(interval_minutes=interval_minutes, values_count=options.values_count)
            else:
                item["interval_start"] = interval_start.isoformat() if interval_start else None
                raw_energy = row[resolved_cols["energy_kwh"]]
                item["energy"] = None if _is_missing(raw_energy) else str(raw_energy)
            preview_rows.append(item)

    # Daily slots are aligned to each other, but a Standard upload can already occupy part of one.
    # Only retained readings can conflict: the plan has replaced all changed exact starts.
    for (mp, direction), changed in daily_changes.items():
        starts = sorted(changed)
        for ts in preexisting_by_mp_dir[mp.id, direction]:
            if ts in changed:
                continue
            stored = known[mp.id, ts, direction][1]
            overlap = _overlapping_start(starts, impact.resolution, ts, stored)
            if overlap is not None:
                add_error(errors, _collision(mp, direction, overlap))
                break

    if not table.rows:
        add_error(errors, csv_units.refusal("unit_empty"))
    if truncated and len(errors) == MAX_REPORTED_ERRORS:
        errors.append({"row": None, "error": TRUNCATION_NOTE})

    strict = options.estimate_ref or options.autumn_hour == "merged"
    if strict and (errors or missing_ids):
        raise ImportFileError("The entire estimate file must be valid.", code="csv_estimate_format")
    for issue in units.issues():
        add_error(errors, issue)
    if strict and errors and commit:
        raise ImportFileError("Resolve the units before importing.", code="csv_estimate_format")
    if replaced:
        _check_replacements(plan, replaced, original, impact.resolution)
    plan.state = impact.state.hexdigest()
    plan.decision = {
        "series": list(units.series.values()), "interval_minutes": resolved_minutes,
        **({"estimate_ref": options.estimate_ref} if options.estimate_ref else {}),
        **({"autumn_hour": options.autumn_hour} if sources else {}),
        "mapping": resolved_cols, "format_profile": options.format_profile, "overwrite_existing": options.overwrite_existing,
    }
    payload = {
        "series": plan.decision["series"],
        **({"autumn_hour_once": True} if sources else {}),
        **({"check_profile_width": True} if check_profile_width else {}),
        "rows_total": len(table.rows),
        "interval_minutes": resolved_minutes,
        **({"interval_warning": interval_warning} if interval_warning else {}),
        **({"suggested_timestamp_position": suggested_position} if suggested_position else {}),
        "preview_rows": preview_rows,
        "summary": {
            "existing_metering_points": len(existing_ids),
            "missing_metering_points": len(missing_ids),
            "rows_previewed": len(preview_rows),
            "rows_skipped_existing": skipped_existing,
            # Duplicate readings, not rows, for the overwrite confirmation.
            # Rows past the error cap do not contribute to this count.
            "readings_existing": readings_existing,
        },
        "missing_meter_ids": sorted(missing_ids)[:MAX_REPORTED_ERRORS],
        "errors": errors,
        "timestamp_timezone": options.timestamp_timezone,
        "timestamp_position": options.timestamp_position,
        "rows_skipped_dst_gap": dst_gap_skipped,
    }
    if not commit and not errors and not missing_ids:
        payload.update(
            confirmation=csv_confirmation.sign_preview(plan.digest, plan.state),
            samples=impact.samples,
            total_kwh={key: str(value) for key, value in impact.totals.items()},
            change_kwh={key: str(value) for key, value in impact.delta.items()},
        )
    return payload, plan


def preview_csv(file, user, *, zev, max_rows=30, **options):
    payload, _ = _prepare_csv(file, user, zev, CsvOptions(**options), max_rows=max_rows)
    return payload


@dataclass(frozen=True)
class CsvResult:
    log: ImportLog
    replayed: bool = False


def _slot_collision(exc):
    # PostgreSQL names the constraint. SQLite reports the column list instead.
    constraint = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
    if constraint:
        return constraint == "unique_reading_per_point_time_direction"
    return str(exc).startswith(
        "UNIQUE constraint failed: metering_meterreading.metering_point_id, "
        "metering_meterreading.timestamp, metering_meterreading.direction"
    )


def import_csv(file, user, *, zev, confirmation=None, **options):
    """Rebuild the preview under the billing locks and commit that exact decision."""
    settings = CsvOptions(**options)
    log = ImportLog(
        zev=zev, imported_by=user, source=ImportSource.CSV, filename=getattr(file, "name", "upload"),
    )
    try:
        with transaction.atomic():
            preview, plan = _prepare_csv(file, user, zev, settings, commit=True, confirmation=confirmation, max_rows=0)
            if plan.previous:
                return CsvResult(plan.previous, replayed=True)
            log.timestamp_timezone = preview["timestamp_timezone"]
            log.timestamp_position = preview["timestamp_position"]
            log.rows_total = preview["rows_total"]
            log.csv_decision = plan.decision
            key = plan.key
            if preview["errors"] and not key:
                log.rows_skipped = log.rows_total
                log.errors = preview["errors"]
                log.csv_decision["rejected"] = True
                log.save()
                return CsvResult(log)
            if not key or preview["errors"] or plan.expected_state != plan.state:
                raise PreviewChanged
            log.save()
            try:
                changes = _import_table_rows(log, plan)
            except IntegrityError as exc:
                if _slot_collision(exc):
                    raise PreviewChanged from exc
                raise
            from invoices.reading_impact import flag_import_impacts

            flag_import_impacts(
                zev=zev, import_log=log, changes_truncated=changes.truncated,
                delivery={}, affected_slots=changes.affected_slots,
            )
            log.save()
            csv_confirmation.consume(key, log)
            return CsvResult(log)
    except (ImportFileError, PreviewChanged):
        raise
    except Exception as exc:
        # Roll back all effects, then preserve the failed attempt separately.
        ImportLog.objects.create(
            batch_id=log.batch_id, zev=zev, imported_by=user, source=ImportSource.CSV,
            filename=log.filename, timestamp_timezone=log.timestamp_timezone, timestamp_position=log.timestamp_position,
            rows_total=log.rows_total, rows_skipped=log.rows_total, csv_decision={**log.csv_decision, "rejected": True},
            errors=[{"row": None, "error": f"Import failed: {exc}"}],
        )
        raise ImportFileError(f"Import failed: {exc}") from exc


def _import_table_rows(log, plan):
    changes = ReadingChangeRecorder(cap=READING_CHANGE_CAP)
    overwrite = plan.decision["overwrite_existing"]
    resolution = INTERVAL_RESOLUTIONS.get(plan.decision["interval_minutes"])
    daily = plan.decision["format_profile"] == "daily_15min"
    if not overwrite and not daily:
        _create_standard_rows(plan.writes, log.batch_id, resolution=resolution, references=plan.references)

    # Report changes in file order, regardless of insertion order.
    imported = overwritten = 0
    for mp, slots in plan.writes:
        if overwrite:
            written = _upsert_slots(mp, slots, log.batch_id, resolution=resolution, references=plan.references)
        else:
            if daily:
                _create_slots(mp, slots, log.batch_id, resolution=resolution)
            written = [SlotChange(*slot) for slot in slots]
        if len(written) != len(slots):
            raise PreviewChanged
        for change in written:
            imported += 1
            overwritten += int(change.old_energy is not None)
            changes.record(
                metering_point=mp, timestamp=change.timestamp, direction=change.direction,
                kind=ReadingChangeKind.AVAILABILITY if change.old_energy is None else ReadingChangeKind.VALUE,
                old=change.old_energy, new=change.energy, old_resolution=change.old_resolution, new_resolution=resolution,
            )
    log.rows_imported = imported
    log.rows_overwritten = overwritten
    log.rows_skipped = log.rows_total - len(plan.writes)
    log.errors = plan.duplicates
    if overwritten:
        log.warnings.append({"row": None, "warning": f"Overwrote {overwritten} existing readings."})
    for day, count in sorted(plan.gaps.items()):
        log.warnings.append({
            "row": None, "warning": (
                f"Skipped {count} rows at {day.isoformat()} 02:00–02:59: "
                "that hour does not exist in Swiss time (DST start)."
            ),
        })
    log.reading_changes = changes.changes
    if changes.truncated:
        log.result_counts["reading_changes_truncated"] = True
    return changes
