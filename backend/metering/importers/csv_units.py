"""Source quantities, interval energy and CSV/XLSX unit evidence."""

import json
import re
from datetime import timedelta
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation, localcontext

from metering.models import READING_DURATIONS


KWH = "interval_kwh"
KW = "average_kw"
INTERVAL_HOURS = {
    minutes: Decimal(minutes) / 60
    for minutes in (duration // timedelta(minutes=1) for duration in READING_DURATIONS.values())
}
MAX_ENERGY_KWH = Decimal("99999999.9999")
MAX_SERIES = 1000
ENERGY_STEP = Decimal("0.0001")

# Numbered value columns (W1, var2) do not declare a physical unit.
_UNIT = re.compile(r"(?<![a-z])(?!(?:w|var)\d)(?:[kmgt]?w[hp]?|[km]?var?h?|kwt)(?![a-z])", re.I)
_COMPOUND = re.compile(r"[/⁄÷]\s*kwh?(?![a-z])|(?<![a-z])kwh?\s*[/⁄÷]", re.I)
_ENERGY_INTERVAL = re.compile(r"(?<![a-z])kwh\s*/\s*(15|30|60)\s*min(?:utes?)?(?!\w)", re.I)
# Active-energy OBIS D groups for maximum, instantaneous and cumulative values.
_UNSUPPORTED_OBIS = re.compile(r"(?<![\d.])[12]\.[678]\.\d+(?!\d)")
_UNSUPPORTED = re.compile(
    r"instant|istantane|momentan|aktuell\w*\s+leistung|live power|"
    r"counter|register|cumul|kumul|z(?:ä|ae?)hlerstand|\bindex\b|relevé (?:du |de )?compteur|"
    r"lettura contatore|meter[ _-]?reading total|meter[ _-]?stand|r[eé]activ|blindenergie|"
    r"maximum|peak[ _-]?(?:demand|power)|spitzen?(?:last|leistung)", re.I,
)
_APARTMENT = re.compile(r"(?:apt|whg)\.?\s+\d+(?:\.\d+)*", re.I)
_UNIT_COLUMN = {"unit", "units", "einheit", "unité", "unità", "measureunit"}


def _normalize_label(label):
    text = str(label or "").strip()
    # A camel-case suffix such as energyKWh is also an explicit unit.
    text = re.sub(r"(?<=[a-z])([kK]W[hH]?)(?![a-zA-Z])", r" \1", text)
    # Multiplication dots, stars and spaces all occur in watt-hour symbols.
    return re.sub(r"(?i)(?<![a-z])([kmgt]?w)\s*(?:[·⋅*×.]\s*)?h(?![a-z])", r"\1h", text)


def header_unit(labels, minutes=None):
    """Return evidence, never an assertion that a power figure is averaged."""
    found = set()
    compound = False
    for label in labels:
        text = _normalize_label(label)
        if _UNSUPPORTED.search(text) or _UNSUPPORTED_OBIS.search(text):
            return "unsupported"
        tokens = {token.lower() for token in _UNIT.findall(text)}
        if re.search(r"peak|spitze|aktuell", text, re.I) and "kwh" not in tokens:
            return "unsupported"
        # A price per kWh or a rate of change of power is neither quantity.
        if "/" in text:
            text = _ENERGY_INTERVAL.sub(lambda m: "kWh" if minutes is None or int(m[1]) == minutes else m[0], text)
        if _COMPOUND.search(text):
            compound = True
        found.update(tokens)
    if found - {"kw", "kwh"}:
        return "unsupported"
    if len(found) > 1:
        return "conflict"
    return "unsupported" if compound else next(iter(found), None)


def clock_label(label):
    """A unit suffix must not disable the clock sequence or DST checks."""
    text = _normalize_label(label).removesuffix("*").rstrip()
    suffix = r"\s*(?:\[(?:avg\.?\s+)?kwh?\]|\((?:avg\.?\s+)?kwh?\)|kwh?)$"
    return re.sub(suffix, "", text, flags=re.I).strip().removesuffix("*").strip()


def is_unit_symbol(value):
    if not isinstance(value, str):
        return False
    label = _normalize_label(value)
    return bool(_UNIT.fullmatch(label) or _COMPOUND.search(label))


def unit_columns(table, has_header, resolved, value_start, count):
    if has_header:
        # "Unit" can be an apartment identifier. Unknown quantities such as J must still block.
        return [
            i for i, name in enumerate(table.columns)
            if str(name).strip().lower() in _UNIT_COLUMN
            and not all(_APARTMENT.fullmatch(str(row[i]).strip()) for row in table.rows)
        ]
    # Headerless exports can carry a standalone symbol beside the OBIS code.
    # Discover it anywhere in the file, then require evidence on every row.
    return [
        i for i in range(max(table.row_widths, default=0))
        if i not in resolved.values() and not value_start <= i < value_start + count
        and any(i < len(row) and is_unit_symbol(row[i]) for row in table.rows)
    ]


def parse_units(default, overrides):
    if default not in (None, "", KWH, KW):
        raise ValueError("Choose interval kWh or average kW.")
    try:
        choices = json.loads(overrides or "{}")
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid series units.") from None
    if not isinstance(choices, dict) or len(choices) > MAX_SERIES or any(
        len(key) > 48 or value not in (KWH, KW) for key, value in choices.items()
    ):
        raise ValueError("Invalid series units.")
    return default or None, choices


ERRORS = {
    "unit_empty": "The file contains no data rows.",
    "unit_required": "Choose interval kWh or average kW for each series.",
    "unit_missing": "A unit cell is empty. Fill in the unit for this row.",
    "unit_conflict": "Check the selected units against the source columns.",
    "unit_unsupported": "Use interval energy or average power. Registers and instantaneous readings are unsupported.",
    "unit_duration": "Average power requires an explicit 15, 30 or 60 minute interval.",
    "unit_series_limit": "Split the file into smaller groups of meters.",
    "unit_confirmation": "The preview is missing or has changed. Load a new preview before importing.",
}


def refusal(code, row=None):
    return {"row": row, "code": code, "error": ERRORS[code]}


def check_unit(unit, evidence, minutes):
    if evidence == "unsupported":
        return "unit_unsupported"
    if evidence == "conflict":
        return "unit_conflict"
    if not unit:
        return "unit_required"
    if evidence and (unit == KW) != (evidence == "kw"):
        return "unit_conflict"
    if unit == KW and minutes not in INTERVAL_HOURS:
        return "unit_duration"
    return None


def source_decimal(raw):
    if raw is None or raw == "":
        raise InvalidOperation("Missing numeric value")
    text = str(raw).strip().replace(",", ".")
    if not text:
        raise InvalidOperation("Empty numeric value")
    try:
        source = Decimal(text)
    except InvalidOperation:
        raise InvalidOperation(f"Invalid numeric value '{text}'") from None
    if not source.is_finite():
        raise InvalidOperation(f"Invalid numeric value '{text}'")
    return source


def to_kwh(source, unit, minutes):
    """Round once, after conversion. Decimal.copy_abs preserves all input digits."""
    if source.adjusted() > 8 and not source.is_zero():
        raise InvalidOperation(f"Numeric value '{source}' exceeds the maximum of 99999999.9999 kWh.")
    value = source.copy_abs()
    if unit == KW:
        with localcontext() as ctx:
            ctx.prec = max(ctx.prec, len(source.as_tuple().digits) + 4)
            value *= INTERVAL_HOURS[minutes]
    value = value.quantize(ENERGY_STEP, rounding=ROUND_HALF_EVEN)
    if value > MAX_ENERGY_KWH:
        raise InvalidOperation(f"Numeric value '{source}' exceeds the maximum of 99999999.9999 kWh.")
    return value


class UnitSelection:
    """One file default with optional overrides for each source stream."""

    def __init__(self, default, overrides, headers, minutes, explicit_minutes):
        self.default = default
        self.overrides = overrides
        self.evidence = header_unit(headers, minutes)
        self.minutes = minutes
        self.explicit_minutes = explicit_minutes
        self.series = {}
        self.errors = {}

    def resolve(self, meter, direction, labels, row, obis_codes):
        key = f"{meter.pk}/{direction or 'signed'}"
        if key not in self.series and len(self.series) >= MAX_SERIES:
            self.errors.setdefault("unit_series_limit", row)
            return None
        unit = self.overrides.get(key, self.default)
        evidence = {self.evidence} if self.evidence else set()
        missing = False
        if any(_UNSUPPORTED_OBIS.search(str(code)) for code in obis_codes):
            evidence.add("unsupported")
        for label in labels:
            if label is None or not str(label).strip():
                missing = True
                self.errors.setdefault("unit_missing", row)
            else:
                evidence.add(header_unit([label], self.minutes) or "unsupported")
        stream = self.series.setdefault(key, {
            "key": key, "meter_id": meter.meter_id, "direction": direction,
            "unit": unit, "header_unit": None,
        })
        if stream["header_unit"]:
            evidence.add(stream["header_unit"])
        if "unsupported" in evidence:
            combined = "unsupported"
        elif len(evidence) > 1:
            combined = "conflict"
        else:
            combined = next(iter(evidence), None)
        stream["header_unit"] = combined
        error = check_unit(unit, combined, self.explicit_minutes)
        if error:
            self.errors.setdefault(error, row)
        return None if missing or error else unit

    def issues(self):
        if self.overrides.keys() - self.series.keys():
            self.errors.setdefault("unit_conflict", None)
        return [refusal(code, row) for code, row in self.errors.items()]
