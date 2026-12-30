"""
PDF invoice generation using WeasyPrint.
The HTML template is rendered via Django's template engine, then
converted to PDF. Optionally embeds a Swiss QR-Rechnung.
"""
import io
import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from accounts.models import AppSettings
from allocation.read_model import (
    ParticipantSharesByDate,
    community_totals_by_timestamp,
    eligible_participant_shares,
)
from allocation.validity import period_window
from allocation.windows import AssignmentWindows
from config.logging import Event
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db.models import Q
from django.template import Context, Template
from django.template.loader import render_to_string
from tariffs.models import TariffCategory

from zev.models import QR_NAME_MAX_LENGTH
from .document_parties import copy_for_render, draft_needs_regeneration, template_parties
from .models import InvoiceStatus
from .dates import format_date_value
from .description_utils import strip_period_suffix
from .pdf_charts import (
    _build_energy_chart_svg,
    _build_energy_flow_svg,
    _build_hourly_profile_chart_svg,
)
from .payment_reference import payment_address_error, reference_scheme, validate_reference
from .pdf_origin import rendered_pdf_name
from .pdf_render import render_pdf
from .pdf_stats import (
    _build_energy_summary,
    _build_savings_data,
    _compute_period_participant_stats,
)
from .pdf_translations import INVOICE_TRANSLATIONS, PRODUCER_SETTLEMENT
from .workflow import InvoicePaymentError

logger = logging.getLogger(__name__)

TEMPLATE_NAME = "invoices/invoice_pdf.html"


@dataclass(frozen=True)
class InvoicePdfPeriodContext:
    """ZEV-period data shared by every invoice PDF in a batch."""

    scope: tuple[UUID, date, date]
    shares_by_date: ParticipantSharesByDate
    participant_stats: tuple[dict, list[dict]]
    zev_totals_by_ts: tuple[dict, dict]
    assignment_windows: AssignmentWindows

    def validate_for(self, invoice) -> None:
        if self.scope != (invoice.zev_id, invoice.period_start, invoice.period_end):
            raise ValueError("PDF period context does not match invoice scope.")


def build_invoice_pdf_period_context(invoice) -> InvoicePdfPeriodContext:
    shares_by_date = eligible_participant_shares(
        invoice.zev, invoice.period_start, invoice.period_end,
    )
    start_dt, end_dt = period_window(invoice.period_start, invoice.period_end)
    zev_totals_by_ts = community_totals_by_timestamp(
        invoice.zev, start_dt, end_dt,
    )
    assignment_windows = AssignmentWindows.for_zev(
        invoice.zev, invoice.period_start, invoice.period_end,
    )
    return InvoicePdfPeriodContext(
        scope=(invoice.zev_id, invoice.period_start, invoice.period_end),
        shares_by_date=shares_by_date,
        participant_stats=_compute_period_participant_stats(
            invoice,
            shares_by_date=shares_by_date,
            zev_totals_by_ts=zev_totals_by_ts,
            assignment_windows=assignment_windows,
        ),
        zev_totals_by_ts=zev_totals_by_ts,
        assignment_windows=assignment_windows,
    )


# Kept as an alias so existing callers (annual_statement, tasks,
# financial_summary) keep importing ``_format_date_value`` from here. The
# implementation is shared with the contract PDF via invoices/dates.py.
_format_date_value = format_date_value


def _normalize_text(value: str | None) -> str:
    return (value or "").strip()


def _build_qr_party(block: dict, role: str, required: bool):
    name = _qr_name(block)
    street = _normalize_text(block.get("address_line1"))
    postal_code = _normalize_text(block.get("postal_code"))
    city = _normalize_text(block.get("city"))
    error = payment_address_error(name, street, postal_code, city)
    if error:
        field, limit = error
        label = field.replace("_", " ")
        message = f"Missing {role} {label}." if not limit else f"The {role} {label} exceeds {limit} characters."
        if required:
            raise InvoicePaymentError(message, "payment_address", role=role, field=field, limit=limit)
        return None

    return {"name": name, "street": street, "house_num": "", "pcode": postal_code, "city": city, "country": "CH"}


def _group_items_by_category(items, period_start: date, period_end: date, tr: dict):
    labels = {
        TariffCategory.ENERGY: tr["cat_energy"],
        TariffCategory.GRID_FEES: tr["cat_grid_fees"],
        TariffCategory.LEVIES: tr["cat_levies"],
        TariffCategory.METERING: tr["cat_metering"],
        TariffCategory.OTHER: tr["cat_other"],
    }
    ordered_categories = [
        TariffCategory.ENERGY,
        TariffCategory.GRID_FEES,
        TariffCategory.LEVIES,
        TariffCategory.METERING,
        TariffCategory.OTHER,
    ]
    grouped = []
    for category in ordered_categories:
        category_items = [item for item in items if item.tariff_category == category]
        if not category_items:
            continue
        prepared_items = []
        for item in category_items:
            if item.unit == "month":
                unit_key = "unit_month_sg" if item.quantity_kwh == 1 else "unit_month_pl"
                unit_label = tr[unit_key]
            elif item.unit == "flat":
                unit_label = tr["unit_flat"]
            else:
                unit_label = item.unit
            prepared_items.append(
                {
                    "description": strip_period_suffix(item.description, period_start, period_end),
                    "quantity_kwh": item.quantity_kwh,
                    "is_supply_demand": item.is_supply_demand,
                    "unit": item.unit,
                    "unit_label": unit_label,
                    "unit_price_chf": item.unit_price_chf,
                    "total_chf": item.total_chf,
                }
            )
        grouped.append({
            "key": category,
            "label": labels[category],
            "items": prepared_items,
            "subtotal": sum(item.total_chf for item in category_items),
        })
    return grouped


def _qr_name(block: dict) -> str:
    """A party's name on the QR bill: its name lines on one line, at most 70
    characters (the QR-bill limit), so a household's second line still shows."""
    lines = block.get("name_lines") or [block.get("name", "")]
    return " ".join(_normalize_text(line) for line in lines if _normalize_text(line))[:QR_NAME_MAX_LENGTH].strip()


def _build_qr_bill(invoice, issuer, recipient):
    """Build and validate the QR bill before approval, rendering or delivery."""
    iban = _normalize_text(issuer.get("iban")).replace(" ", "")
    try:
        validate_reference(invoice.reference_type, invoice.payment_reference, invoice.payment_iban)
    except ValidationError as exc:
        raise InvoicePaymentError("Invalid payment reference for this creditor account.", "invalid_payment_reference") from exc
    structured = invoice.reference_type != "NON"
    if invoice.status == InvoiceStatus.DRAFT and draft_needs_regeneration(
        invoice, iban, issuer.get("party", ""), issuer.get("name", ""),
    ):
        raise InvoicePaymentError("Regenerate this draft with the current payment details.", "regenerate_invoice")
    if not structured and reference_scheme(iban, False) == "QRR":
        logger.warning(Event.QR_SKIPPED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        return None
    if invoice.payment_reference and iban != invoice.payment_iban:
        raise InvoicePaymentError("The invoice creditor account does not match its payment reference.", "invalid_payment_reference")
    if not iban:
        return None

    creditor = _build_qr_party(issuer, "creditor", structured)
    debtor = _build_qr_party(recipient, "debtor", structured)
    if not creditor or not debtor:
        logger.warning(Event.QR_SKIPPED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        return None

    lang = invoice.zev.invoice_language or "de"

    try:
        from qrbill import QRBill
        return QRBill(
            account=iban,
            creditor=creditor,
            debtor=debtor,
            amount=str(invoice.amount_due_chf),
            currency="CHF",
            language=lang,
            reference_number=invoice.payment_reference or None,
            additional_information=invoice.invoice_number or "",
        )
    except ValueError as exc:
        if structured:
            raise InvoicePaymentError("Check the payment account, reference and addresses for this QR slip.") from exc
        logger.warning(Event.QR_SKIPPED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id}, exc_info=True)
        return None


def validate_issued_payment(invoice, issuer, recipient):
    """Reject payment errors before freezing a draft or sending a stored document."""
    if invoice.amount_due_chf > 0 and (
        invoice.reference_type != "NON" or reference_scheme(issuer.get("iban"), False) == "QRR"
    ):
        _build_qr_bill(invoice, issuer, recipient)


def _build_qr_svg(invoice, issuer: dict | None = None, recipient: dict | None = None) -> str | None:
    """Render the payment slip from the invoice's party copies."""
    if invoice.amount_due_chf <= 0:
        return None
    if issuer is None or recipient is None:
        issuer, recipient = copy_for_render(invoice)
    bill = _build_qr_bill(invoice, issuer, recipient)
    if bill is None:
        return None
    try:
        svg_binary = io.BytesIO()
        try:
            bill.as_svg(svg_binary)
            return svg_binary.getvalue().decode("utf-8")
        except TypeError:
            svg_text = io.StringIO()
            bill.as_svg(svg_text)
            return svg_text.getvalue()
    except Exception:
        if invoice.reference_type != "NON":
            raise
        logger.warning(Event.QR_SKIPPED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id}, exc_info=True)
        return None


def _build_access_qr(invoice, energy_summary) -> str | None:
    """The participant-access QR, or ``None``.

    Drawn only when the ZEV opted in *and* there is an insights page to put it
    on. ``energy_summary`` is exactly the condition that renders that page
    (``pdf_stats._build_energy_summary``), so passing it in rather than
    re-deriving keeps the two from drifting into a QR with no page, or a page
    with no QR.

    The case this excludes is a fee-only invoice with no consumption, and it is
    the right one to exclude: the link leads to consumption detail that such an
    invoice does not have.

    The QR never shares a sheet with the QR-Rechnung. ``.payment-page`` and
    ``.insights-page`` both carry ``break-before: page``, so that separation is
    structural rather than a placement someone has to remember not to break.
    """
    if not invoice.zev.participant_invoice_access or not energy_summary or invoice.participant.anonymized_at:
        return None
    try:
        from . import access_tokens

        return access_tokens.qr_svg(access_tokens.get_or_create_for_invoice(invoice))
    except Exception:
        # A missing QR costs a convenience. Raising here would cost the invoice.
        logger.warning(Event.QR_SKIPPED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id}, exc_info=True)
        return None


def _build_template_context(
    invoice,
    *,
    period_context: InvoicePdfPeriodContext | None = None,
) -> dict:
    if period_context is None:
        period_context = build_invoice_pdf_period_context(invoice)
    else:
        period_context.validate_for(invoice)

    issuer, recipient = copy_for_render(invoice)
    draft_payment_warning = False
    try:
        qr_svg = _build_qr_svg(invoice, issuer, recipient)
    except InvoicePaymentError as exc:
        if invoice.status != InvoiceStatus.DRAFT or exc.details["code"] not in {"payment_address", "regenerate_invoice"}:
            raise
        # Approval still checks the payment data. Never hide a malformed reference.
        logger.warning(Event.QR_SKIPPED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        qr_svg = None
        draft_payment_warning = True
    items = list(invoice.items.all())
    app_settings = AppSettings.load()

    lang = invoice.zev.invoice_language or "de"
    # Copied rather than used in place: INVOICE_TRANSLATIONS is a module-level
    # constant shared by every invoice; notes_question (formatted with the
    # support e-mail) is resolved below, and writing it back into the shared
    # dict would mutate the constant for every later invoice in the process.
    tr = dict(INVOICE_TRANSLATIONS.get(lang, INVOICE_TRANSLATIONS["de"]))
    try:
        tr["notes_question"] = tr["notes_question"].format(email=settings.DEFAULT_FROM_EMAIL)
    except (KeyError, ValueError):
        pass  # keep the raw string if a translator removed the placeholder
    savings_data = _build_savings_data(invoice, tr)
    energy_summary = _build_energy_summary(invoice)
    access_qr_svg = _build_access_qr(invoice, energy_summary)

    # Split at the last hyphen so the numeric counter portion renders bold.
    # The hyphen stays with the prefix (e.g. "Q-00001" → prefix "Q-", suffix "00001").
    invoice_number = invoice.invoice_number or ""
    if "-" in invoice_number:
        raw_prefix, invoice_number_suffix = invoice_number.rsplit("-", 1)
        invoice_number_prefix = raw_prefix + "-"
    else:
        invoice_number_prefix = invoice_number
        invoice_number_suffix = ""

    grouped_items = _group_items_by_category(items, invoice.period_start, invoice.period_end, tr)
    # Total rendered rows: category headers + item rows (+ subtotals are one per group)
    total_table_rows = len(grouped_items) * 2 + len(items)

    # ── Content-based height estimate for inline QR decision ───────────────
    # These mm values are derived from the template CSS and serve as a fast
    # pre-filter only.  They assume single-line table rows, so wrapping
    # descriptions can make the real layout taller than estimated.  That drift
    # is harmless: generate_pdf() re-checks the *actual* rendered layout and
    # downgrades to the dedicated payment page if the body would overflow the
    # single page that inline mode requires (otherwise the running QR slip
    # would be duplicated on every body page).
    _HEADER_MM = 25
    _SUMMARY_SAVINGS_MM = 39
    _SUMMARY_NO_SAVINGS_MM = 34
    _TABLE_ROW_MM = 6.5
    _TABLE_HEADER_MM = 6.4
    _CLOSING_MM = 23
    _PAYMENT_MM = 14
    _AVAILABLE_MM = 176  # 297 - 12 (top pad) - 106 (QR) - 3 (safety)

    summary_mm = _SUMMARY_SAVINGS_MM if savings_data else _SUMMARY_NO_SAVINGS_MM
    content_mm = (
        _HEADER_MM + summary_mm + _TABLE_HEADER_MM
        + _TABLE_ROW_MM * total_table_rows
        + _CLOSING_MM + _PAYMENT_MM
    )

    # Convert the stored fraction (0.0810) to percent form (8.1).
    vat_rate_percent = Decimal(invoice.vat_rate or 0) * 100

    # Credit notes set against this invoice, listed after the total (#388).
    credit_application_rows = []
    if invoice.credit_applied_chf:
        for application in invoice.credit_applications.select_related("credit"):
            credit_application_rows.append({
                "label": tr["credit_applied"].format(number=application.credit.credit_number),
                "amount_chf": -application.amount_chf,
            })
    # Each credit line and the amount-due line add a row to the totals block.
    if credit_application_rows:
        content_mm += _TABLE_ROW_MM * (len(credit_application_rows) + 1)
    # The 5-Rappen rounding lines of the totals block (ZEV setting, normally absent).
    content_mm += _TABLE_ROW_MM * (bool(invoice.rounding_chf) + bool(invoice.due_rounding_chf))

    # Use the stored base so producer remuneration includes feed-in only on
    # invoices that excluded it from VAT (#969). Pass-through stays separate.
    producer_credit_chf = None
    if invoice.vat_base_chf is not None:
        producer_credit_chf = (invoice.subtotal_chf - invoice.vat_base_chf - invoice.pass_through_chf) or None
        # Keep the original label for local-only settlements on older invoices.
        if producer_credit_chf and producer_credit_chf > 0 and (
            producer_credit_chf != -invoice.local_sale_chf or any(item.is_local_sale for item in items)
        ):
            tr["producer_credit"] = PRODUCER_SETTLEMENT.get(lang, PRODUCER_SETTLEMENT["de"])

    from .tariff_pricing import supply_text
    has_local_trades = any(item.is_supply_demand for item in items)

    return {
        "estimated_note": supply_text(lang).estimated if invoice.has_estimated_readings else "",
        "supply_legend": supply_text(lang).legend if has_local_trades else "",
        "invoice": invoice,
        "vat_rate_percent": vat_rate_percent,
        "producer_credit_chf": producer_credit_chf,
        "pass_through_chf": invoice.pass_through_chf or None,
        "credit_application_rows": credit_application_rows,
        "invoice_number_prefix": invoice_number_prefix,
        "invoice_number_suffix": invoice_number_suffix,
        "grouped_items": grouped_items,
        # issuer / recipient, plus zev, owner_participant and participant
        # answered from the copy for templates written against the models.
        **template_parties(invoice, issuer, recipient),
        "qr_svg": qr_svg,
        "draft_payment_warning": draft_payment_warning,
        # A short, note-free invoice can share its first page with the standard
        # QR payment part.  Larger invoices retain a separate payment page
        # so their line items can never overlap the payment slip.  The height
        # estimate accounts for savings-card size and category row count.
        "inline_qr_payment": bool(
            qr_svg
            and content_mm <= _AVAILABLE_MM
            and not has_local_trades
            and not invoice.has_estimated_readings
            and not _normalize_text(invoice.notes)
        ),
        "energy_chart_svg": _build_energy_chart_svg(invoice, tr),
        "energy_flow_svg": _build_energy_flow_svg(
            invoice,
            tr,
            period_stats=period_context.participant_stats,
        ),
        "hourly_profile_chart_svg": _build_hourly_profile_chart_svg(
            invoice,
            tr,
            shares_by_date=period_context.shares_by_date,
            zev_totals_by_ts=period_context.zev_totals_by_ts,
            assignment_windows=period_context.assignment_windows,
        ),
        "savings_data": savings_data,
        "energy_summary": energy_summary,
        "access_qr_svg": access_qr_svg,
        "tr": tr,
        # Kept for custom templates written against it; the default template
        # no longer prints the workflow status (audience-specific labels).
        "status_display": tr.get("status_values", {}).get(invoice.status, invoice.status),
        "document_marking": _document_marking(invoice, tr),
        "formatted_dates": {
            "invoice_date": _format_date_value(
                invoice.invoice_date or invoice.created_at, app_settings.date_format_short,
            ),
            "period_start": _format_date_value(invoice.period_start, app_settings.date_format_short),
            "period_end": _format_date_value(invoice.period_end, app_settings.date_format_short),
            "due_date": _format_date_value(invoice.due_date, app_settings.date_format_short),
        },
    }


def _document_marking(invoice, tr) -> dict | None:
    """The plain marking a draft or cancelled document carries, else ``None``.

    An ordinary issued invoice carries no status: approval and delivery are
    staff matters, and current payment state is not something a stored PDF can
    honestly claim.  Only a document that must be read differently (not yet
    final, or void) says so.
    """
    if invoice.status == InvoiceStatus.DRAFT:
        return {"kind": "draft", "label": tr.get("marking_draft", "Draft")}
    if invoice.status == InvoiceStatus.CANCELLED:
        return {"kind": "cancelled", "label": tr.get("marking_cancelled", "Cancelled")}
    return None


def _find_qr_clip_rect(page):
    """Return the QR-Rechnung clip rect on a PDF page, or ``None``.

    Both the inline (``position: running``) and the dedicated payment-page
    layouts emit a full-width ``re`` + ``W`` clip pair for the 106 mm slip at
    the bottom of the page.  Coordinates are CSS px at 96 DPI with WeasyPrint's
    standard 0.75 scale and Y-flip.  Shared by the runtime guard below and the
    integration tests so the detection logic lives in one place.
    """
    content = page.get_contents()
    if content is None:
        return None
    ops = content.operations
    mediabox = page.mediabox
    page_h_css = (float(mediabox[3]) - float(mediabox[1])) / 0.75

    for i, (params, op) in enumerate(ops):
        if op != b"re" or len(params) < 4:
            continue
        _x, y, w, h = (float(p) for p in params[:4])
        # QR rect is full-width (≥700 CSS px) and full slip height (≥300 CSS px)
        if w < 700 or h < 300:
            continue
        # QR rect must sit in the lower half of the page
        if y < page_h_css / 2:
            continue
        if i + 1 >= len(ops) or ops[i + 1][1] != b"W":
            continue
        return y, h, page_h_css
    return None


def _count_qr_slips(pdf_bytes: bytes) -> int:
    """Count pages that carry a QR-Rechnung slip in the rendered PDF."""
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf_bytes))
    return sum(1 for page in reader.pages if _find_qr_clip_rect(page) is not None)


def _render_template(template_name: str, context: dict) -> str:
    """Render a template from DB if customized, otherwise from the on-disk default."""
    # Import here to avoid circular imports at module load time
    from .models import PdfTemplate
    record = PdfTemplate.objects.filter(template_name=template_name).first()
    if record:
        return Template(record.content).render(Context(context))
    return render_to_string(template_name, context)


def generate_pdf(
    invoice,
    *,
    period_context: InvoicePdfPeriodContext | None = None,
) -> bytes:
    """Render the invoice to PDF bytes.

    The inline-QR layout reserves the 106 mm payment slip in the bottom margin
    of *every* page the invoice body spans.  Inline mode is therefore only
    valid when the body fits on a single page.  The height estimate in
    :func:`_build_template_context` is a fast pre-filter but can under-count
    when line-item descriptions wrap onto multiple lines; in that case the
    body overflows and the running slip would be duplicated.  We detect that
    on the real rendered layout (slip on more than one page) and fall back to
    the dedicated payment page, which places a single slip after the invoice
    body and before any insights page regardless of body length.
    """
    context = _build_template_context(invoice, period_context=period_context)
    html_string = _render_template(TEMPLATE_NAME, context)
    pdf_bytes = render_pdf(html_string)

    if context.get("inline_qr_payment") and _count_qr_slips(pdf_bytes) > 1:
        logger.debug(Event.QR_FALLBACK, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        context["inline_qr_payment"] = False
        html_string = _render_template(TEMPLATE_NAME, context)
        pdf_bytes = render_pdf(html_string)

    return pdf_bytes


class InvoicePdfSupersededError(Exception):
    """The invoice changed during both render attempts; no output was published."""


def delete_stored_pdf(storage, stored_name) -> None:
    """Remove an unused PDF, logging storage failures."""
    try:
        storage.delete(stored_name)
    except Exception:
        logger.exception(Event.PDF_CLEANUP_FAILED)


def _pdf_file_matches(name: str | None) -> Q:
    """A new invoice can have a file name of None in memory and '' in the database."""
    if name:
        return Q(pdf_file=name)
    return Q(pdf_file="") | Q(pdf_file__isnull=True)


def pdf_status_guard(invoice) -> Q:
    """Only change the render status if the invoice and its PDF are still current."""
    current = Q(pk=invoice.pk, updated_at=invoice.updated_at, status=invoice.status)
    return current & _pdf_file_matches(invoice.pdf_file.name)


def save_invoice_pdf(
    invoice,
    *,
    period_context: InvoicePdfPeriodContext | None = None,
) -> None:
    """Render and attach a PDF without saving the stale invoice instance.

    Publish only while status, party copies and the previous PDF still
    match. Delete rejected output and retry once.
    Repeated conflicts raise InvoicePdfSupersededError; deletion raises
    Invoice.DoesNotExist after cleanup.
    """
    from django.utils import timezone

    from .models import Invoice, InvoicePdfStatus

    storage = invoice.pdf_file.storage
    for _ in range(2):
        # A slower render may carry a revoked QR.
        previous_file = invoice.pdf_file.name
        pdf_bytes = generate_pdf(invoice, period_context=period_context)
        filename = rendered_pdf_name(invoice.pk, pdf_bytes)
        # Write the file without saving the (possibly stale) model instance.
        invoice.pdf_file.save(filename, ContentFile(pdf_bytes), save=False)
        stored_name = invoice.pdf_file.name
        saved_at = timezone.now()
        try:
            updated = Invoice.objects.filter(
                _pdf_file_matches(previous_file), pk=invoice.pk, status=invoice.status,
                issuer=invoice.issuer, recipient=invoice.recipient,
            ).update(
                pdf_file=stored_name,
                # Same UPDATE as the file, so the status cannot outrun it.
                pdf_status=InvoicePdfStatus.READY,
                updated_at=saved_at,
            )
        except Exception:
            delete_stored_pdf(storage, stored_name)
            raise
        if updated:
            invoice.pdf_status = InvoicePdfStatus.READY
            invoice.updated_at = saved_at
            logger.debug(Event.PDF_SAVED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
            return
        delete_stored_pdf(storage, stored_name)
        try:
            invoice.refresh_from_db()
        except Invoice.DoesNotExist:
            raise Invoice.DoesNotExist(
                f"Invoice {invoice.pk} was deleted while its PDF was rendering."
            ) from None
    raise InvoicePdfSupersededError("Invoice changed during both PDF render attempts.")
