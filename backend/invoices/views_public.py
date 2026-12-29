"""Unauthenticated invoice access, reached from the QR printed on the invoice.

Anyone with the link can read that invoice, including its current payment
status and the charts printed on it. Signing in requires a separate link
sent to the address on file. Read the scope rules in
``docs/specs/2026-09-participant-invoice-access.md`` §9 before adding a field.
"""
import logging

from django.db import transaction
from django.core.cache import cache
from django.http import FileResponse
from config.logging import Event
from config.http import sanitize_filename
from drf_spectacular.utils import inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    parser_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.parsers import JSONParser
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts import magic_links, public_links
from accounts.permissions import SignInCsrf
from accounts.schema import sign_in_schema
from accounts.sign_in import SignInMethod, complete_sign_in
from accounts.throttling import InvoiceLinkThrottle, MagicLinkRequestThrottle
from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import record_audit_event

from . import access_tokens
from .emails import send_magic_link_email
from .pdf import build_invoice_pdf_period_context
from .pdf_charts import (
    _build_energy_chart_svg,
    _build_energy_flow_svg,
    _build_hourly_profile_chart_svg,
)
from .models import InvoiceStatus
from .pdf_translations import INVOICE_TRANSLATIONS
from .pdf_stats import _build_energy_summary

logger = logging.getLogger(__name__)

def _not_found():
    """Every failure looks the same from outside.

    Unknown prefix, revoked token, wrong secret and a ZEV that has not opted in
    all return this. Telling a caller that a prefix exists but the secret is
    wrong is the one piece of information that would make walking the keyspace
    worth starting.
    """
    return Response({"detail": "This link is not valid."}, status=status.HTTP_404_NOT_FOUND)


def _invoice_language(invoice) -> str:
    """The language the invoice was issued in.

    Every text on the document — the line-item descriptions the engine wrote,
    the chart labels, the headings — is in this language, so it is also the
    language the page reading that document should be in. The visitor's browser
    locale is the wrong answer here: a German invoice opened on an English
    phone must not print English headings over German line items.
    """
    return invoice.zev.invoice_language or "de"


def _serialize_item(item) -> dict:
    return {
        "category": item.tariff_category,
        "description": item.description,
        "quantity": str(item.quantity_kwh),
        "unit": item.unit,
        "total_chf": str(item.total_chf),
    }


def _open_public_pdf(invoice):
    """Open the delivered PDF or fall back to the invoice file.

    The caller must close the stream or pass it to FileResponse.
    """
    context = {"invoice_id": invoice.pk, "zev_id": invoice.zev_id}
    delivered = invoice.delivered_documents.first()
    if delivered is not None:
        try:
            return delivered.open_file()
        except (OSError, ValueError) as exc:
            logger.warning(Event.PUBLIC_SNAPSHOT_OPEN_FAILED, extra={**context, "exception_class": type(exc)})

    if not invoice.pdf_file:
        return None
    try:
        return invoice.pdf_file.open("rb")
    except (OSError, ValueError) as exc:
        logger.warning(Event.PUBLIC_INVOICE_PDF_OPEN_FAILED, extra={**context, "exception_class": type(exc)})
        return None


def _has_public_pdf(invoice) -> bool:
    source = _open_public_pdf(invoice)
    if source is None:
        return False
    source.close()
    return True


def _serialize(invoice) -> dict:
    """The public shape of one invoice.

    Deliberately absent: the participant's email and address, any bank detail,
    anything about another participant, and any ZEV-wide figure. What is here
    is what the paper already carries, plus the line items behind the total.
    """
    return {
        "invoice_number": invoice.invoice_number,
        "zev_name": invoice.zev.name,
        # Not a preference — the language this document is written in. See
        # _invoice_language.
        "language": _invoice_language(invoice),
        "participant_name": invoice.participant.full_name,
        "period_start": invoice.period_start.isoformat(),
        "period_end": invoice.period_end.isoformat(),
        "status": invoice.status,
        # The one field that can change after the paper was printed, which is
        # the point: "have I paid this?" is the reader's second question.
        "is_paid": invoice.status == InvoiceStatus.PAID,
        # On the paper already; lets the page tell "payment due" from "overdue".
        "due_date": invoice.due_date.isoformat() if invoice.due_date else None,
        "total_chf": str(invoice.total_chf),
        # What is still to pay after any credit note was set against it; the
        # QR on the paper asks for this amount.
        "credit_applied_chf": str(invoice.credit_applied_chf),
        "amount_due_chf": str(invoice.amount_due_chf),
        "currency": "CHF",
        # Verbatim from the insights page rather than recomputed, so the page
        # and the paper cannot disagree. None when the invoice has no
        # consumption, which is also when no QR was printed.
        "energy_summary": _build_energy_summary(invoice),
        "items": [_serialize_item(item) for item in invoice.items.defer("demand_evidence")],
        "has_pdf": _has_public_pdf(invoice),
    }


def _resolve(request, prefix):
    """``(token, None)`` or ``(None, response)``."""
    # Only the SPA reads legacy query links. Never accept a credential in
    # the API URL, even for a PDF or a warm chart cache.
    scheme, _, secret = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or "s" in request.query_params:
        return None, _not_found()
    token = access_tokens.resolve(prefix, secret)
    if token is None:
        return None, _not_found()
    return token, None


@api_view(["GET"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([InvoiceLinkThrottle])
def public_invoice(request, prefix):
    """One invoice, for the bearer of the link printed on it."""
    token, error = _resolve(request, prefix)
    if error is not None:
        return error

    invoice = token.invoice
    # Preparing the response can open a stored file. Keep it outside the token lock.
    data = _serialize(invoice)
    with transaction.atomic():
        viewed = access_tokens.note_use(token)
        if viewed is None:
            return _not_found()
        if viewed:
            record_audit_event(
                action_type="invoice_link.viewed",
                action_category=AuditActionCategory.INVOICE,
                status=AuditEventStatus.SUCCESS,
                source=AuditEventSource.INVOICE_LINK,
                request=request,
                zev=invoice.zev,
                target_type="invoices.Invoice",
                target_id=str(invoice.pk),
                target_display=invoice.invoice_number,
                summary=f"Invoice {invoice.invoice_number} opened from its printed link.",
                metadata={"token_prefix": token.prefix},
            )

    return Response(data)


@api_view(["GET"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([InvoiceLinkThrottle])
def public_invoice_pdf(request, prefix):
    """The stored PDF for that invoice.

    Streams what is on disk and 404s when there is nothing — an unauthenticated
    caller must not be able to trigger a WeasyPrint render, which is the most
    expensive thing this process can be asked to do.
    """
    token, error = _resolve(request, prefix)
    if error is not None:
        return error

    invoice = token.invoice
    source = _open_public_pdf(invoice)
    if source is None:
        return _not_found()

    return FileResponse(
        source, content_type="application/pdf",
        filename=sanitize_filename(f"{invoice.invoice_number}.pdf"),
    )


@api_view(["POST"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([MagicLinkRequestThrottle, InvoiceLinkThrottle])
def magic_link_request(request):
    """Email a sign-in link to the address already on file.

    The invoice token identifies the participant, so **the caller never
    supplies an email address.** That is what removes account enumeration from
    this design rather than mitigating it: there is no address field to probe,
    and no answer that could confirm one.

    Once past throttling, return 202 even if no message was sent. The
    response must not reveal whether the account can receive a link.
    """
    prefix, secret = public_links.credentials_from_body(request.data)
    accepted = Response(
        {"detail": "If the account can be reached, a link has been sent."},
        status=status.HTTP_202_ACCEPTED,
    )

    token = access_tokens.resolve(prefix, secret)
    if token is None:
        return accepted

    invoice = token.invoice
    try:
        with transaction.atomic():
            user = magic_links.account_for_participant(invoice.participant)
            if user is None:
                return accepted
            link = magic_links.issue(user)
        send_magic_link_email(invoice.participant, invoice.zev, link)
    except Exception as exc:
        # A different response would reveal whether the participant is reachable.
        logger.error(Event.MAGIC_LINK_FAILED, extra={
            "invoice_id": invoice.pk, "zev_id": invoice.zev_id, "exception_class": type(exc),
        })
        return accepted

    record_audit_event(
        action_type="invoice_link.magic_link_requested",
        action_category=AuditActionCategory.AUTH,
        status=AuditEventStatus.SUCCESS,
        source=AuditEventSource.INVOICE_LINK,
        request=request,
        zev=invoice.zev,
        target_type="accounts.User",
        target_id=str(user.pk),
        target_display=user.username,
        # Records the invoice it came from, not the address it went to.
        summary=f"Sign-in link requested from invoice {invoice.invoice_number}.",
        metadata={"token_prefix": token.prefix},
    )
    return accepted


@sign_in_schema(request=inline_serializer("MagicLinkRequest", fields={"token": serializers.CharField()}))
@api_view(["POST"])
@permission_classes([SignInCsrf])
@parser_classes([JSONParser])
@authentication_classes([])
@throttle_classes([InvoiceLinkThrottle])
@transaction.atomic
def magic_link_consume(request):
    """Trade a one-time link for an ordinary participant session."""
    token = request.data.get("token") if isinstance(request.data, dict) else None
    user = magic_links.consume(token)
    if user is None:
        return Response(
            {"detail": "This sign-in link has expired or already been used."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    record_audit_event(
        action_type="invoice_link.magic_link_consumed",
        action_category=AuditActionCategory.AUTH,
        status=AuditEventStatus.SUCCESS,
        source=AuditEventSource.INVOICE_LINK,
        request=request,
        user=user,
        target_type="accounts.User",
        target=user,
        target_id=str(user.pk),
        target_display=user.username,
        summary=f"Consumed an invoice sign-in link for {user.username}.",
    )

    return complete_sign_in(
        request, user, method=SignInMethod.INVOICE_LINK, participant_link=True, password_recovery=True,
        success_body={"detail": "Signed in."},
    )


# Charts are minutes of allocation work away from the figures beside them:
# building them reads every meter reading in the period
# (``community_totals_by_timestamp``). They therefore live behind their own
# route, so the invoice itself renders without waiting, and behind a cache, so
# an unauthenticated caller cannot make the server redo that work per request.
#
# Keyed on the invoice's ``updated_at`` as well as its id: a regenerated
# invoice must not keep serving the previous period's picture.
_CHART_CACHE_SECONDS = 60 * 60

# (key, title, description), in the order the insights page prints them.
#
# The headings travel with the pictures rather than being looked up in the
# frontend's own locale, because a chart's *embedded* labels are baked into the
# SVG in ``_invoice_language`` and cannot be re-translated on the client at all.
# The rest of the page follows the same rule by a different route: the payload
# names the language (``_invoice_language``) and the page renders itself in it.
_CHART_COPY = (
    ("energy", "chart_title", "chart_description"),
    ("hourly", "hourly_chart_title", "hourly_chart_description"),
    ("flow", "flow_title", "flow_description"),
)


def _empty_charts() -> dict:
    return {"title": "", "intro": "", "charts": []}


# Bumped whenever the payload *shape* changes, which is a different thing from
# the invoice changing. Keying only on the invoice meant a deploy that
# restructured this response kept serving the previous shape for an hour, to a
# frontend that had just been taught to expect the new one — the page crashed
# on a key that was no longer there. Data freshness and schema compatibility
# need separate parts of the key because they change for separate reasons.
_CHART_PAYLOAD_VERSION = 2


def _chart_cache_key(invoice) -> str:
    stamp = invoice.updated_at.isoformat() if invoice.updated_at else "new"
    return f"public-invoice-charts:v{_CHART_PAYLOAD_VERSION}:{invoice.pk}:{stamp}"


@api_view(["GET"])
@permission_classes([AllowAny])
@authentication_classes([])
@throttle_classes([InvoiceLinkThrottle])
def public_invoice_charts(request, prefix):
    """The three figures the invoice's insights page prints.

    Served **verbatim** from ``pdf_charts``, the same builders the PDF uses.
    That is the point rather than an optimisation: the reader is holding the
    page these came from, and a second rendering path would be somewhere the
    screen and the paper could quietly start disagreeing.

    The printed flow diagram includes producer names and community totals.
    Keep these figures scoped to this invoice (§9).
    """
    token, error = _resolve(request, prefix)
    if error is not None:
        return error

    invoice = token.invoice
    cache_key = _chart_cache_key(invoice)
    cached = cache.get(cache_key)
    if cached is not None:
        return Response(cached)

    lang = _invoice_language(invoice)
    # Copied, not used in place: INVOICE_TRANSLATIONS is a module-level
    # constant shared by every invoice in the process, and pdf.py documents
    # why writing into it is a bug. Nothing here mutates it today; copying
    # costs nothing and removes the chance that something later does.
    tr = dict(INVOICE_TRANSLATIONS.get(lang, INVOICE_TRANSLATIONS["de"]))
    try:
        period_context = build_invoice_pdf_period_context(invoice)
        svgs = {
            "energy": _build_energy_chart_svg(invoice, tr),
            "hourly": _build_hourly_profile_chart_svg(
                invoice, tr, shares_by_date=period_context.shares_by_date,
                zev_totals_by_ts=period_context.zev_totals_by_ts,
                assignment_windows=period_context.assignment_windows,
            ),
            "flow": _build_energy_flow_svg(
                invoice, tr, period_stats=period_context.participant_stats,
            ),
        }
    except Exception:
        # The invoice already rendered without these. Failing the whole page
        # for a missing picture would be the wrong trade.
        logger.exception(Event.CHARTS_FAILED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        return Response(_empty_charts())

    payload = {
        "title": tr["insights_page_title"],
        "intro": tr["insights_page_intro"],
        "charts": [
            {"key": key, "title": tr[title_key], "description": tr[desc_key], "svg": svgs[key]}
            for key, title_key, desc_key in _CHART_COPY
            if svgs[key]
        ],
    }
    cache.set(cache_key, payload, _CHART_CACHE_SECONDS)
    return Response(payload)
