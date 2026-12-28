"""Three views of the same billed electricity costs, including unresolved amounts."""

from collections import Counter, defaultdict
from datetime import date
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter

from .ancillary_costs import load_documents
from .ancillary_labels import workbook_labels

COSTS = (
    "total", "local_kwh", "grid_kwh", "local", "grid", "sales", "feed_in", "fixed",
    "additional", "unclassified", "correction", "vat", "rounding", "embedded",
)
SUMMARY = (
    "recipient", "meter", "total", "reason", "assigned_from", "assigned_to", "local_kwh", "grid_kwh",
    "sales", "feed_in", "building", "location", "candidates", "point", "member",
)
PERIODS = ("start", "end", "recipient", "meter", "reason", *COSTS, "candidates", "point", "member")
DOCUMENTS = (
    "number", "kind", "day", "source", "start", "end", "exclusion", "face", *COSTS,
    "applied", "payments", "refund", "credit_status", "remaining", "recipient", "meter",
    "reason", "identifier", "member", "point",
)
MONEY = {*COSTS, "face", "applied", "payments", "refund", "remaining"} - {"local_kwh", "grid_kwh"}
WIDTHS = {
    "source": 24, "recipient": 32, "meter": 24, "location": 24, "reason": 38, "candidates": 48,
    "identifier": 40, "member": 40, "point": 40, "number": 24, "exclusion": 32, "credit_status": 20,
}


def _cell(sheet, value, key="", *, highlight=False):
    if isinstance(value, str):
        value = ILLEGAL_CHARACTERS_RE.sub("", value)
    cell = WriteOnlyCell(sheet, value=value)
    if isinstance(value, str):
        # Override openpyxl's automatic formula and error recognition.
        cell.data_type = "s"
        if key:
            cell.alignment = Alignment(wrap_text=True, vertical="center")
    elif isinstance(value, date):
        cell.alignment = Alignment(horizontal="left", vertical="center")
    elif value is not None and (key in MONEY or key.endswith("_kwh")):
        cell.alignment = Alignment(vertical="center")
        cell.number_format = '#,##0.00' if key in MONEY else '#,##0.0000'
    if highlight:
        cell.font = Font(bold=True)
    return cell


def _sheet(book, title, columns, labels, count, notes=()):
    sheet = book.create_sheet(labels[title])
    header = len(notes) + 1
    sheet.freeze_panes = f"C{header + 1}"
    if count:
        sheet.auto_filter.ref = f"A{header}:{get_column_letter(len(columns))}{header + count}"
    for i, key in enumerate(columns, 1):
        sheet.column_dimensions[get_column_letter(i)].width = WIDTHS.get(key, 18)
    for note in notes:
        sheet.append([_cell(sheet, note, highlight=True)])
    sheet.row_dimensions[header].height = 42
    sheet.append([_cell(sheet, labels[key] + (" CHF" if key in MONEY else ""), key, highlight=True)
                  for key in columns])
    return sheet


def _row(sheet, columns, data, *, highlight=False):
    sheet.append([_cell(sheet, data.get(key), key, highlight=highlight) for key in columns])


def _amounts(totals):
    # An absent embedded VAT figure is distinct from a recorded zero.
    return {key: totals.get(key) if key == "embedded" else totals[key] for key in COSTS}


def _finish(sheet, columns, labels, total, unallocated=None):
    first = columns[0]
    if sheet.auto_filter.ref:
        # LibreOffice extends the filter over adjoining rows, which would hide the totals.
        sheet.append([])
    _row(sheet, columns, {first: labels["all_rows"], **_amounts(total)}, highlight=True)
    if unallocated:
        _row(sheet, columns, {first: labels["unallocated"], **_amounts(unallocated)})
    sheet.close()


def _occupancy_fields(unit, warnings, labels):
    notes = dict.fromkeys((unit.reason if unit else "", *warnings))
    return {
        "meter": unit.meter if unit else "",
        "point": str(unit.point) if unit and unit.point else "",
        "reason": " · ".join(labels[key] for key in notes if key),
    }


def _summary(book, labels, documents, *, by_period=False, notes=()):
    columns = PERIODS if by_period else SUMMARY
    groups = defaultdict(list)
    for doc in documents:
        groups[doc.period if by_period else None, doc.occupancy].append(doc)
    sheet = _sheet(book, "periods" if by_period else "summary", columns, labels, len(groups), notes)

    def order(key):
        period, unit = key
        return period, bool(unit.reason), unit.building, unit.meter, unit.start, unit.participant

    total = Counter()
    unallocated = Counter()
    for period, unit in sorted(groups, key=order):
        amounts = Counter()
        names = {}
        warnings = []
        for doc in groups[period, unit]:
            amounts.update(doc.amounts)  # Counter addition would discard negative balances.
            if doc.name:
                names[doc.name] = None
            warnings.extend(doc.warnings)
        total.update(amounts)
        if unit.reason:
            unallocated.update(amounts)
        _row(sheet, columns, {
            **_occupancy_fields(unit, warnings, labels),
            "recipient": " / ".join(names), "member": str(unit.participant),
            "assigned_from": unit.start, "assigned_to": unit.end,
            "start": period[0] if period else None, "end": period[1] if period else None,
            "building": unit.building, "location": unit.location, "candidates": unit.candidates,
            **_amounts(amounts),
        })
    _finish(sheet, columns, labels, total, unallocated)


def _reconciliation(book, labels, documents):
    sheet = _sheet(book, "documents", DOCUMENTS, labels, len(documents))
    total = Counter()
    for doc in documents:
        if doc.amounts is not None:
            total.update(doc.amounts)
        # Leave unsupported kWh and tariff cells empty on a counted adjustment.
        amounts = doc.amounts if doc.amounts is not None else Counter()
        values = dict(amounts) if "correction" in amounts else _amounts(amounts)
        _row(sheet, DOCUMENTS, {
            "number": doc.number, "identifier": str(doc.identifier), "kind": labels[doc.kind],
            "day": doc.day, "source": doc.source,
            "recipient": doc.name, "member": str(doc.participant),
            "start": doc.period[0] if doc.period else None, "end": doc.period[1] if doc.period else None,
            **_occupancy_fields(doc.occupancy, doc.warnings, labels),
            "exclusion": labels.get(doc.exclusion),
            "face": doc.face, "payments": doc.paid, "applied": doc.applied,
            "credit_status": labels.get(doc.credit_status), "remaining": doc.remaining, "refund": doc.refunded,
            **values,
        })
    _finish(sheet, DOCUMENTS, labels, total)


def _review(documents, labels):
    crossing = [doc for doc in documents if doc.exclusion == "crossing" and doc.is_invoice]
    issues = []
    if crossing:
        issues.append(labels["partial"].format(count=len(crossing), amount=sum(doc.face for doc in crossing)))
    for key, count in (
        ("overlap", sum("overlap" in doc.warnings for doc in documents)),
        ("no_source", sum(doc.exclusion == "no_source" for doc in documents)),
        ("outside", sum(doc.exclusion == "outside" for doc in documents)),
    ):
        if count:
            issues.append(f"{labels[key]} ({count})")
    unresolved = [doc for doc in documents if doc.amounts is not None and doc.occupancy.reason]
    if unresolved:
        count = sum(doc.is_invoice for doc in unresolved)
        amount = sum(doc.amounts["total"] for doc in unresolved)
        issues.append(f"{labels['unallocated']} ({count}) CHF {amount:.2f}")
    if issues:
        return [f"{labels['review']} · {issue}" for issue in issues]
    return [] if any(doc.amounts is not None for doc in documents) else [labels["empty"]]


def ancillary_workbook(zev, start, end):
    labels = workbook_labels(zev.invoice_language)
    documents = load_documents(zev, start, end)
    counted = [doc for doc in documents if doc.amounts is not None]
    book = Workbook(write_only=True)
    now = timezone.localtime().strftime("%Y-%m-%d %H:%M %Z")
    notes = [
        f"{zev.name}   |   {start} – {end}   |   {labels['as_of']} {now}",
        *_review(documents, labels),
        labels["notice"], labels["policy"], labels["proxy"],
    ]
    _summary(book, labels, counted, notes=notes)
    _summary(book, labels, counted, by_period=True)
    _reconciliation(book, labels, documents)
    output = BytesIO()
    book.save(output)
    return output.getvalue()
