"""
CSV / Excel metering data importer.

Supported formats:
    1) standard: one reading per row (meter_id, timestamp, energy_kwh, optional direction)
    2) daily_15min: one day per row (meter_id, date, then interval energy values).
       The API name also covers hourly and daily profiles.

Both formats support header-based mapping and index-based mapping for headerless files.
"""

import csv
import io
import re
import uuid
import zipfile
from contextlib import nullcontext
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from itertools import batched, pairwise
from zoneinfo import ZoneInfo

import openpyxl
from dateutil import parser as dateutil_parser
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import OuterRef, Q, Subquery

from allocation.read_model import CONSUMPTION_METER_TYPES, PRODUCTION_METER_TYPES
from allocation.validity import civil_date, period_window
from metering.importers.reading_changes import READING_CHANGE_CAP, ReadingChangeRecorder
from metering.importers.limits import (
    MAX_REPORTED_ERRORS,
    MAX_UPLOAD_BYTES,
    TRUNCATION_NOTE,
    add_error,
    mb,
    validate_zip,
)
from metering.models import ImportLog, ImportSource, MeterReading, ReadingChangeKind, ReadingDirection, ReadingResolution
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
MAX_ENERGY_KWH = Decimal("99999999.9999")  # MeterReading.energy_kwh bound (max_digits=12, decimal_places=4)
MAX_XLSX_DECOMPRESSED_BYTES = 50 * 1024 * 1024  # decompressed budget, deliberately not aliased to MAX_UPLOAD_BYTES
MAX_XLSX_MEMBERS = 200
MAX_XLSX_RATIO = 500
_DUPLICATE_READING = "Duplicate reading for metering_point + timestamp + direction."
FORMAT_PROFILES = ("standard", "daily_15min")
DAILY_TOTAL_MINUTES = 1440
INTERVAL_RESOLUTIONS = {
    15: ReadingResolution.FIFTEEN_MIN,
    60: ReadingResolution.HOURLY,
    DAILY_TOTAL_MINUTES: ReadingResolution.DAILY,
}
_TIME_LABEL_RE = re.compile(
    r"(?!24:(?!00))([01]?\d|2[0-4]):([0-5]\d)(?::00)?"
    r"(?:\s*(CEST|CET|MESZ|MEZ|\+(?:[01]\d|2[0-3]):?[0-5]\d)|"
    r"\s+(-(?:[01]\d|2[0-3]):?[0-5]\d))?",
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
    """The uploaded file could not be read at all (bad format, encoding or delimiter)."""


# Zones an offset-less timestamp may be declared in (ADR 0026). Swiss sources
# export Swiss local time; UTC is for the few that export UTC without saying so.
TIMESTAMP_TIMEZONES = {"Europe/Zurich": ZoneInfo("Europe/Zurich"), "UTC": timezone.utc}
DEFAULT_TIMESTAMP_TIMEZONE = "Europe/Zurich"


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
    """

    def __init__(self, timestamp_format=None, zone_name=DEFAULT_TIMESTAMP_TIMEZONE):
        self.timestamp_format = timestamp_format
        self.zone = TIMESTAMP_TIMEZONES[zone_name]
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
            if self.timestamp_format:
                parsed = datetime.strptime(text, self.timestamp_format)
            else:
                parsed = _parse_flexible(text)
        except (ValueError, TypeError, OverflowError):
            preview = text[:100] + ("…" if len(text) > 100 else "")
            raise ValueError(f"Invalid timestamp value '{preview}'.") from None
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else parsed

    def resolve(self, parsed, series_key=None):
        """The UTC instant for a value from ``parse``."""
        if parsed.tzinfo is not None:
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
    payload = {"row": row_number, "error": error}
    if meter_id is not None:
        payload["meter_id"] = meter_id
    return payload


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
    error: str | DstGapSkip | None = None


def _interpret_standard_row(row, *, resolved_cols, reader, meter_type, series_key=None):
    """Resolve a timestamp within its source series before splitting signed energy."""
    raw_ts = row[resolved_cols["timestamp"]]
    if _is_missing(raw_ts):
        return StandardRow(error="Missing timestamp value.")
    try:
        parsed = reader.parse(raw_ts)
        energy_raw, nonzero = _parse_energy(row[resolved_cols["energy_kwh"]])
    except (InvalidOperation, ValueError, TypeError, OverflowError) as exc:
        return StandardRow(error=str(exc))
    explicit_direction, error = _row_direction(row, resolved_cols)
    if error is not None:
        return StandardRow(error=error)
    if mismatch := _direction_mismatch(meter_type, explicit_direction):
        # Some exports include a zero placeholder for the opposite direction.
        return StandardRow(error=mismatch if nonzero else None)
    direction, energy = _infer_direction_and_energy(meter_type, energy_raw, explicit_direction)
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
    return _parse_energy(raw_value)[0]


def _parse_energy(raw_value):
    """Return kWh at storage precision and whether the source was nonzero."""
    if _is_missing(raw_value):
        raise InvalidOperation("Missing numeric value")
    value_str = str(raw_value).strip()
    if not value_str:
        raise InvalidOperation("Empty numeric value")
    value_str = value_str.replace(",", ".")
    try:
        source = Decimal(value_str)
        value = source.quantize(Decimal("0.0001"))
    except InvalidOperation:
        # Otherwise the raw conversion code ("[<class 'decimal.ConversionSyntax'>]")
        # leaks into user-facing error lists.
        raise InvalidOperation(f"Invalid numeric value '{value_str}'") from None
    # Decimal happily accepts "nan"/"NaN", which would otherwise reach the
    # database as a non-finite value. ("inf" already fails in quantize.)
    if not value.is_finite():
        raise InvalidOperation(f"Invalid numeric value '{value_str}'")
    # MeterReading.energy_kwh is max_digits=12/decimal_places=4 (at most
    # 99999999.9999). Reject larger magnitudes here — shared by preview and
    # import — so no DataError can escape the import transaction on
    # PostgreSQL (SQLite does not enforce the bound).
    if abs(value) > MAX_ENERGY_KWH:
        raise InvalidOperation(f"Numeric value '{value_str}' exceeds the maximum of 99999999.9999 kWh.")
    return value, not source.is_zero()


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


def _infer_direction_and_energy(meter_type, energy, explicit_direction=None):
    if explicit_direction in {"in", "out"}:
        return explicit_direction, abs(energy)

    if meter_type == "production":
        return "out", abs(energy)
    if meter_type == "bidirectional":
        return ("in" if energy >= 0 else "out"), abs(energy)
    return "in", abs(energy)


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
        raise ImportFileError("Daily profiles must use 15, 60 or 1440 minutes per interval.")
    return interval_minutes


@dataclass(frozen=True)
class SlotChange:
    timestamp: datetime
    direction: str
    energy: Decimal
    old_energy: Decimal | None = None
    old_resolution: str | None = None


def _upsert_reading(mp, ts, direction, energy, batch_id, overwrite_existing, *, resolution) -> SlotChange | None:
    queryset = MeterReading.objects.select_for_update() if overwrite_existing else MeterReading.objects
    defaults = {"energy_kwh": energy, "import_source": ImportSource.CSV, "import_batch": batch_id, "resolution": resolution}
    existing, created = queryset.get_or_create(
        metering_point=mp, timestamp=ts, direction=direction, defaults=defaults,
    )
    if created:
        return SlotChange(ts, direction, energy)
    if not overwrite_existing:
        return None

    old_energy, old_resolution = existing.energy_kwh, existing.resolution
    if old_energy == energy and old_resolution == resolution:
        return None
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


def _upsert_slots(mp, slots, batch_id, overwrite_existing, *, resolution):
    """Return changed slots with any previous energy and resolution."""
    changes = []
    for ts, direction, energy in slots:
        change = _upsert_reading(
            mp, ts, direction, energy, batch_id, overwrite_existing, resolution=resolution,
        )
        if change is not None:
            changes.append(change)
    return changes


def _create_daily_slots(mp, slots, batch_id, *, resolution):
    def create_slot(ts, direction, energy):
        MeterReading.objects.create(
            metering_point=mp,
            timestamp=ts,
            direction=direction,
            energy_kwh=energy,
            resolution=resolution,
            import_source=ImportSource.CSV,
            import_batch=batch_id,
        )
        return SlotChange(ts, direction, energy)

    try:
        with transaction.atomic():
            return [create_slot(*slot) for slot in slots]
    except IntegrityError:
        # Retry individually so a duplicate doesn't block the other slots.
        changes = []
        for slot in slots:
            try:
                with transaction.atomic():
                    change = create_slot(*slot)
            except IntegrityError:
                continue
            changes.append(change)
        return changes


def _contiguous_day_ranges(windows):
    """Coalesce day windows into half-open [start, end) ranges.

    Adjacent civil days share a boundary (one day's end is the next day's
    start), so contiguous blocks merge whatever each day's length.
    """
    ranges = []
    for window in sorted(windows, key=lambda w: w.start):
        if ranges and window.start <= ranges[-1][1]:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], window.end))
        else:
            ranges.append((window.start, window.end))
    return ranges


@dataclass(frozen=True)
class DailyLayout:
    """Clock headings and the first known non-interval column, relative to energy_start."""

    clock_labels: tuple[re.Match[str] | None, ...]
    stop: int | None


def _daily_layout(table, resolved_cols, has_header, interval_minutes):
    start = resolved_cols["energy_start"]
    stop = min(
        (pos - start for key, pos in resolved_cols.items() if key != "energy_start" and pos is not None and pos >= start),
        default=None,
    )
    labels = []
    if has_header:
        end = start + stop if stop is not None else table.width
        for offset, cell in enumerate(table.columns[start:end]):
            label = "" if _is_missing(cell) else str(cell).strip()
            # In a daily-total profile the selected energy column can itself be labelled "Total".
            if _TOTAL_LABEL_RE.fullmatch(label) and (offset or interval_minutes != DAILY_TOTAL_MINUTES):
                stop = offset
                break
            labels.append(_TIME_LABEL_RE.fullmatch(label.removesuffix("*")))
    return DailyLayout(tuple(labels), stop)


def _matches_clock_sequence(labels, window, interval, tz, *, end_labels, fixed_spring):
    """Match either interval starts or ends, including the Swiss repeated hour."""
    for index, label in enumerate(labels, start=int(end_labels)):
        if label is None or index * interval > max(_NORMAL_DAY, window.end - window.start):
            return False
        if fixed_spring:
            local = window.start.astimezone(tz) + index * interval
        else:
            local = (window.start + index * interval).astimezone(tz)
        hour, minute, zone, negative_offset = label.groups()
        expected_hour = 24 if int(hour) == 24 and local == window.end else local.hour
        if (int(hour), int(minute)) != (expected_hour, local.minute):
            return False
        zone = (zone or negative_offset or "").upper()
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
            energy, nonzero = _parse_energy(raw_energy)
        except (InvalidOperation, ValueError, TypeError, OverflowError) as exc:
            values.append(None)
            if error is None:
                error = str(exc)
        else:
            has_energy = has_energy or nonzero
            values.append(_infer_direction_and_energy(meter_type, energy, explicit_direction))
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
            _parse_decimal(value)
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
    return DailyRow(slots, directions)


def _fetch_existing_daily_set(mp_ids, min_start, max_end):
    """One range query for daily duplicate/existing checks: (mp_id, ts, direction)."""
    if not mp_ids or min_start is None or max_end is None:
        return set()
    rows = MeterReading.objects.filter(
        metering_point_id__in=list(mp_ids),
        timestamp__gte=min_start,
        timestamp__lt=max_end,
    ).values_list("metering_point_id", "timestamp", "direction")
    return set(rows)


def _prefetch_daily_existing(table, resolved_cols, meter_lookup, reader):
    """Fetch existing daily readings in one query per contiguous file-day block.

    Sparse files must not turn their earliest/latest dates into a large range
    query. Rows with unresolvable meters or dates are skipped here; the main
    loop reports them individually.
    """
    windows = set()
    mp_ids = set()
    for row in table.rows:
        try:
            raw_meter = row[resolved_cols["meter_id"]]
            raw_day = row[resolved_cols["timestamp"]]
        except (IndexError, TypeError):
            continue
        meter_id, _ = _parse_meter_id(raw_meter)
        mp = meter_lookup.get(meter_id)
        if mp is None:
            continue
        try:
            window = reader.day_window(raw_day)
        except (ValueError, TypeError, OverflowError):
            continue
        mp_ids.add(mp.id)
        windows.add(window)
    if not mp_ids or not windows:
        return set()

    existing = set()
    for start, end in _contiguous_day_ranges(windows):
        existing.update(_fetch_existing_daily_set(mp_ids, start, end))
    return existing


def _coerce_standard_interval(value):
    if value is None or not str(value).strip():
        return None
    if str(value).strip() not in ("15", "60"):
        raise ImportFileError("standard_interval_minutes must be 15 or 60.")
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
        if step not in (timedelta(minutes=15), timedelta(hours=1)) or any(delta % step for delta in steps):
            return None, _interval_error(
                "standard_interval_unsupported",
                "Check the spacing. Use 15-minute or hourly readings, or a daily profile for daily totals.", *key,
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


def _standard_overlap(slots, resolution, allow_repair):
    """Only exact-key overwrites can repair a different interval on an affected Swiss day."""
    ranges = []
    for (mp, direction), timestamps in slots.items():
        try:
            days = {civil_date(ts) for ts in timestamps}
            windows = [DayWindow(day, *period_window(day, day)) for day in days]
        except OverflowError:
            return _interval_error(
                "standard_interval_date", "A timestamp is outside the supported Swiss date range.", mp.meter_id, direction,
            )
        for start, end in _contiguous_day_ranges(windows):
            ranges.append(Q(metering_point=mp, direction=direction, timestamp__gte=start, timestamp__lt=end))

    # Limit SQL parameters and expression depth even for many isolated dates.
    points = {mp.id: mp for mp, _ in slots}
    repair = None
    for batch in batched(ranges, 100):
        rows = MeterReading.objects.filter(Q(*batch, _connector=Q.OR)).exclude(resolution=resolution)
        for pk, direction, ts in rows.order_by("timestamp").values_list("metering_point_id", "direction", "timestamp").iterator():
            mp = points[pk]
            if ts not in slots[mp, direction]:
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


def _prepare_standard_rows(table, resolved_cols, meter_lookup, reader, selected, overwrite):
    """Resolve DST in file order. Check spacing by source and storage by destination."""
    streams, slots = {}, {}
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
            slots.setdefault((mp, reading.direction), set()).add(reading.timestamp)

    minutes, error = _standard_interval(streams, selected)
    if minutes:
        error = _standard_overlap(slots, INTERVAL_RESOLUTIONS[minutes], selected is not None and overwrite)
    return interpreted_rows, slots, minutes if not error else None, error


def _prefetch_standard_existing(series):
    """Query by exact timestamps in bounded chunks."""
    mp_ids = {mp.id for mp, _ in series}
    directions = {direction for _, direction in series}
    timestamps = {ts for values in series.values() for ts in values}
    existing = set()
    ordered_timestamps = sorted(timestamps)
    for chunk_start in range(0, len(ordered_timestamps), _STANDARD_PREFETCH_CHUNK):
        chunk = ordered_timestamps[chunk_start : chunk_start + _STANDARD_PREFETCH_CHUNK]
        rows = MeterReading.objects.filter(
            metering_point_id__in=list(mp_ids),
            timestamp__in=chunk,
            direction__in=list(directions),
        ).values_list("metering_point_id", "timestamp", "direction")
        existing.update(rows)
    return existing


def preview_csv(
    file,
    user,
    *,
    zev,
    column_map=None,
    timestamp_format=None,
    has_header=True,
    delimiter=",",
    format_profile="standard",
    interval_minutes=15,
    standard_interval_minutes=None,
    values_count=96,
    max_rows=30,
    overwrite_existing=False,
    timestamp_timezone=DEFAULT_TIMESTAMP_TIMEZONE,
):
    col = {**DEFAULT_COLUMN_MAP, **(column_map or {})}
    has_header = _to_bool(has_header, default=True)
    overwrite_existing = _to_bool(overwrite_existing, default=False)
    interval_minutes = _coerce_interval_minutes(interval_minutes, format_profile)
    if format_profile == "standard":
        standard_interval_minutes = _coerce_standard_interval(standard_interval_minutes)
    values_count = _coerce_values_count(values_count)
    timestamp_timezone = _coerce_timestamp_timezone(timestamp_timezone)
    table = _read_table(file, has_header=has_header, delimiter=delimiter)

    resolved_cols, config_errors = _resolve_import_config(table, col, format_profile, timestamp_format)
    if config_errors:
        return {
            "rows_total": len(table.rows),
            "interval_minutes": None,
            "preview_rows": [],
            "summary": {"existing_metering_points": 0, "missing_metering_points": 0, "rows_previewed": 0, "rows_skipped_existing": 0, "readings_existing": 0},
            "missing_meter_ids": [],
            "errors": [{"row": None, "error": error} for error in config_errors],
            "timestamp_timezone": timestamp_timezone,
            "rows_skipped_dst_gap": 0,
        }

    meter_lookup = {mp.meter_id: mp for mp in _meter_queryset_for_user(user, zev)}
    preview_rows: list[dict] = []
    existing_ids: set[str] = set()
    missing_ids: set[str] = set()
    errors: list[dict] = []
    meter_pos = resolved_cols["meter_id"]
    is_daily = format_profile == "daily_15min"
    reader = TimestampReader(timestamp_format, timestamp_timezone)
    interval_warning = None
    resolved_minutes = interval_minutes
    if is_daily:
        layout = _daily_layout(table, resolved_cols, has_header, interval_minutes)
        known = _prefetch_daily_existing(
            table, resolved_cols, meter_lookup, reader,
        )
    else:
        interpreted_standard, series, resolved_minutes, interval_error = _prepare_standard_rows(
            table, resolved_cols, meter_lookup, reader, standard_interval_minutes, overwrite_existing,
        )
        if interval_error:
            errors.append(interval_error)
        elif resolved_minutes and standard_interval_minutes is None:
            interval_warning = _standard_interval_warning(series, INTERVAL_RESOLUTIONS[resolved_minutes])
        known = _prefetch_standard_existing(series)
    # Day-level index for the existing_data flag: any reading that day with an
    # overlapping direction warns, even when no exact slot collides (e.g. an
    # hourly 06:00 reading vs a midnight daily slot).
    preexisting_by_mp_dir: dict = {}
    if is_daily:
        for mp_id, ts, direction in known:
            preexisting_by_mp_dir.setdefault((mp_id, direction), []).append(ts)
    dst_gap_skipped = 0

    skipped_existing = 0
    readings_existing = 0
    truncated = False
    for idx, row in enumerate(table.rows):
        row_number = idx + (2 if has_header else 1)
        # Rows are padded to table width, so positional access is safe.
        raw_timestamp = row[resolved_cols["timestamp"]]
        meter_id, meter_error = _parse_meter_id(row[meter_pos])
        mp = None
        window = None
        row_directions: list = []
        slot_keys = ()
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
                    values_count=values_count,
                    layout=layout,
                    meter_type=mp.meter_type if mp is not None else None,
                )
                source_directions = daily.source_directions
                if mp is not None:
                    preview_existing_data = any(
                        window.start <= ts < window.end
                        for direction in source_directions
                        for ts in preexisting_by_mp_dir.get((mp.id, direction), ())
                    )
                if daily.error is not None:
                    add_error(errors, _csv_error(row_number, meter_id, daily.error))
                elif mp is not None:
                    slot_keys = [(mp.id, ts, direction) for ts, direction, _ in daily.slots]
        elif deep:
            interpreted = interpreted_standard[idx]
            if interpreted is None:
                interpreted = _interpret_standard_row(
                    row,
                    resolved_cols=resolved_cols,
                    reader=reader,
                    meter_type=None,
                    series_key=meter_id,
                )
            ts, direction, row_error = interpreted.timestamp, interpreted.direction, interpreted.error
            if isinstance(row_error, DstGapSkip):
                # Not an error: the import skips it with a warning.
                dst_gap_skipped += 1
            elif row_error is not None:
                add_error(errors, _csv_error(row_number, meter_id, row_error))
            elif ts is not None:
                row_directions = [direction]
                if mp is not None:
                    slot_keys = ((mp.id, ts, direction),)
        duplicates = 0
        for key in slot_keys:
            if key in known:
                duplicates += 1
            else:
                known.add(key)
        if duplicates:
            readings_existing += duplicates
            preview_existing_data = True
            if duplicates == len(slot_keys) and not overwrite_existing:
                skipped_existing += 1
        if idx < max_rows:
            exists = mp is not None
            if is_daily:
                date_value = None if _is_missing(raw_timestamp) else str(raw_timestamp)
                if window is not None:
                    date_value = window.day.isoformat()
                preview_rows.append(
                    {
                        "row": row_number,
                        "meter_id": meter_id,
                        "metering_point_exists": exists,
                        "meter_type": mp.meter_type if mp else None,
                        "timestamp": date_value,
                        "existing_data": preview_existing_data,
                        "directions": sorted(source_directions),
                        "interval_minutes": interval_minutes,
                        "values_count": values_count,
                    }
                )
            else:
                preview_rows.append(
                    {
                        "row": row_number,
                        "meter_id": meter_id,
                        "metering_point_exists": exists,
                        "meter_type": mp.meter_type if mp else None,
                        "timestamp": None if _is_missing(raw_timestamp) else str(raw_timestamp),
                        "energy": None if _is_missing(row[resolved_cols["energy_kwh"]]) else str(row[resolved_cols["energy_kwh"]]),
                        "existing_data": preview_existing_data,
                        "directions": row_directions,
                    }
                )

    if truncated and len(errors) == MAX_REPORTED_ERRORS:
        errors.append({"row": None, "error": TRUNCATION_NOTE})

    return {
        "rows_total": len(table.rows),
        "interval_minutes": resolved_minutes,
        **({"interval_warning": interval_warning} if interval_warning else {}),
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
        "timestamp_timezone": timestamp_timezone,
        "rows_skipped_dst_gap": dst_gap_skipped,
    }


def import_csv(
    file,
    user,
    *,
    zev,
    column_map=None,
    timestamp_format=None,
    has_header=True,
    delimiter=",",
    format_profile="standard",
    interval_minutes=15,
    standard_interval_minutes=None,
    values_count=96,
    overwrite_existing=False,
    timestamp_timezone=DEFAULT_TIMESTAMP_TIMEZONE,
):
    """Import metering readings from a CSV or Excel file and return an ImportLog instance.

    The successful log is created inside the same transaction as the readings,
    so no half-finished import is ever visible or deletable: readings and the
    finalized log (including the overwrite count that drives deletion
    protection) commit together. An unexpected failure rolls everything back
    and is then recorded as a separate failed-attempt log outside the
    transaction, before an ImportFileError propagates to the caller.
    """
    col = {**DEFAULT_COLUMN_MAP, **(column_map or {})}
    batch_id = uuid.uuid4()

    has_header = _to_bool(has_header, default=True)
    overwrite_existing = _to_bool(overwrite_existing, default=False)
    interval_minutes = _coerce_interval_minutes(interval_minutes, format_profile)
    if format_profile == "standard":
        standard_interval_minutes = _coerce_standard_interval(standard_interval_minutes)
    values_count = _coerce_values_count(values_count)
    timestamp_timezone = _coerce_timestamp_timezone(timestamp_timezone)
    table = _read_table(file, has_header=has_header, delimiter=delimiter)
    filename = getattr(file, "name", "upload")

    try:
        with transaction.atomic():
            lock_zev_key_share(zev.pk)
            lock_billing_inputs(zev.pk)
            log = ImportLog.objects.create(
                batch_id=batch_id,
                zev=zev,
                imported_by=user,
                source=ImportSource.CSV,
                filename=filename,
                rows_total=len(table.rows),
                timestamp_timezone=timestamp_timezone,
            )
            resolved_cols, config_errors = _resolve_import_config(table, col, format_profile, timestamp_format)
            if config_errors:
                log.rows_imported = 0
                log.rows_skipped = len(table.rows)
                log.errors = [{"row": None, "error": error} for error in config_errors]
                log.save()
                return log
            _import_table_rows(
                table,
                log,
                user,
                zev,
                batch_id,
                resolved_cols,
                timestamp_format,
                timestamp_timezone,
                has_header,
                format_profile,
                interval_minutes,
                standard_interval_minutes,
                values_count,
                overwrite_existing,
            )
            return log
    except ImportFileError:
        raise
    except Exception as exc:
        # The transaction rolled back the readings and the in-transaction log
        # alike. Record the failed attempt as a separate log outside the
        # transaction and report an actionable error instead of an
        # unexplained server failure with no trace of the attempt.
        ImportLog.objects.create(
            batch_id=batch_id,
            zev=zev,
            imported_by=user,
            source=ImportSource.CSV,
            filename=filename,
            rows_total=len(table.rows),
            rows_imported=0,
            rows_overwritten=0,
            rows_skipped=len(table.rows),
            errors=[{"row": None, "error": f"Import failed: {exc}"}],
            warnings=[],
            timestamp_timezone=timestamp_timezone,
        )
        raise ImportFileError(f"Import failed: {exc}") from exc


def _import_table_rows(
    table,
    log,
    user,
    zev,
    batch_id,
    resolved_cols,
    timestamp_format,
    timestamp_timezone,
    has_header,
    format_profile,
    interval_minutes,
    standard_interval_minutes,
    values_count,
    overwrite_existing,
):
    """Row loop of import_csv; runs inside the import transaction."""
    meter_lookup = {
        mp.meter_id: mp
        for mp in _meter_queryset_for_user(user, zev).order_by("pk").select_for_update(of=("self",))
    }

    imported = 0
    skipped = 0
    overwritten = 0
    errors: list[dict] = []
    is_daily = format_profile == "daily_15min"
    gap_fill = is_daily and not overwrite_existing
    reader = TimestampReader(timestamp_format, timestamp_timezone)
    resolved_minutes = interval_minutes
    if is_daily:
        layout = _daily_layout(table, resolved_cols, has_header, interval_minutes)
    else:
        interpreted_standard, _, resolved_minutes, interval_error = _prepare_standard_rows(
            table, resolved_cols, meter_lookup, reader, standard_interval_minutes, overwrite_existing,
        )
        if interval_error:
            errors.append(interval_error)
    resolution = INTERVAL_RESOLUTIONS.get(resolved_minutes)
    # Gap-fill skips reading keys in the database or written earlier in this file.
    known: set = set()
    if gap_fill:
        known = _prefetch_daily_existing(
            table, resolved_cols, meter_lookup, reader,
        )
    # Zero-energy rows inside the spring DST gap, per civil day.
    dst_gap_skipped: dict = {}
    # Committed billable-slot changes in SDAT reading_changes shape, consumed
    # by invoices.reading_impact.flag_import_impacts (invoice-lifecycle §4.6).
    change_log = ReadingChangeRecorder(cap=READING_CHANGE_CAP)

    for idx, row in enumerate(table.rows):
        row_number = idx + (2 if has_header else 1)
        meter_id = None
        try:
            meter_id, meter_error = _parse_meter_id(row[resolved_cols["meter_id"]])
            if meter_error is not None:
                skipped += 1
                add_error(errors, _csv_error(row_number, None, meter_error))
                continue

            mp = meter_lookup.get(meter_id)
            if mp is None:
                skipped += 1
                add_error(
                    errors,
                    _csv_error(
                        row_number,
                        meter_id,
                        f"Metering point '{meter_id}' not found or not accessible.",
                    ),
                )
                continue

            if is_daily:
                window = reader.day_window(row[resolved_cols["timestamp"]])
                daily = _interpret_daily_row(
                    row,
                    row_width=table.row_widths[idx],
                    resolved_cols=resolved_cols,
                    window=window,
                    zone=reader.zone,
                    interval_minutes=interval_minutes,
                    values_count=values_count,
                    layout=layout,
                    meter_type=mp.meter_type,
                )
                if not daily.slots:
                    skipped += 1
                    if daily.error is not None:
                        add_error(errors, _csv_error(row_number, meter_id, daily.error))
                    continue
                slots = daily.slots
            else:
                reading = interpreted_standard[idx]
                row_error = reading.error
                if isinstance(row_error, DstGapSkip):
                    skipped += 1
                    dst_gap_skipped[row_error.day] = dst_gap_skipped.get(row_error.day, 0) + 1
                    continue
                if row_error is not None:
                    skipped += 1
                    add_error(errors, _csv_error(row_number, meter_id, row_error))
                    continue
                if reading.timestamp is None or resolution is None:
                    skipped += 1
                    continue
                slots = ((reading.timestamp, reading.direction, reading.energy),)

            if gap_fill:
                slots = [(ts, direction, energy) for ts, direction, energy in slots
                         if (mp.id, ts, direction) not in known]
                changes = _create_daily_slots(mp, slots, batch_id, resolution=resolution) if slots else []
            else:
                # A daily row commits or rolls back as a unit.
                with transaction.atomic() if is_daily else nullcontext():
                    changes = _upsert_slots(mp, slots, batch_id, overwrite_existing, resolution=resolution)

            if not changes:
                skipped += 1
                # Without overwrite every slot already exists; with it, nothing changed.
                if not overwrite_existing:
                    add_error(errors, _csv_error(row_number, meter_id, _DUPLICATE_READING))
                continue

            for change in changes:
                if change.old_energy is None:
                    imported += 1
                    kind = ReadingChangeKind.AVAILABILITY
                else:
                    overwritten += 1
                    kind = ReadingChangeKind.VALUE
                change_log.record(
                    metering_point=mp, timestamp=change.timestamp, direction=change.direction,
                    kind=kind, old=change.old_energy, new=change.energy,
                    old_resolution=change.old_resolution, new_resolution=resolution,
                )
                if gap_fill:
                    known.add((mp.id, change.timestamp, change.direction))
        except IntegrityError:
            # Safety net: get_or_create absorbs insert races itself, and a
            # daily overwrite collision rolls back inside the row savepoint.
            add_error(errors, _csv_error(row_number, meter_id, _DUPLICATE_READING))
            skipped += 1
        except (KeyError, InvalidOperation, TypeError, ValueError) as exc:
            add_error(errors, _csv_error(row_number, meter_id, str(exc)))
            skipped += 1

    log.rows_imported = imported + overwritten
    log.rows_overwritten = overwritten
    log.rows_skipped = skipped
    warnings: list[dict] = []
    if overwritten > 0:
        warnings.append({"row": None, "warning": f"Overwrote {overwritten} existing readings."})
    for day, count in sorted(dst_gap_skipped.items()):
        warnings.append({
            "row": None,
            "warning": (
                f"Skipped {count} rows at {day.isoformat()} 02:00–02:59: "
                "that hour does not exist in Swiss time (DST start)."
            ),
        })
    log.errors = errors
    log.warnings = warnings
    log.reading_changes = change_log.changes
    if change_log.truncated:
        log.result_counts["reading_changes_truncated"] = True
    # Flags and readings commit together, including changes beyond the evidence cap.
    from invoices.reading_impact import flag_import_impacts

    flag_import_impacts(
        zev=zev,
        import_log=log,
        changes_truncated=change_log.truncated,
        delivery={},
        affected_slots=change_log.affected_slots,
    )
    log.save()
    return log
