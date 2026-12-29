import io
import logging
import uuid
import zipfile
from datetime import date as date_type

from django.db import transaction
from django.db.models import Count, Exists, F, OuterRef, Prefetch, Subquery, Sum
from django.utils import timezone
from rest_framework import mixins, viewsets, status
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.generics import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.http import FileResponse, Http404, HttpResponse
from accounts.permissions import HasZevAccess
from config.http import content_disposition, sanitize_filename
from config.logging import Event
from config.query_params import parse_optional_uuid
from allocation.errors import AllocationError
from zev.models import Zev, Participant
from zev import access
from zev.scoping import ZevScopedQuerySetMixin, assert_zev_not_disabled
from .demand import lock_demand_inputs
from .job_recovery import pending_pdf, queued_deadline
from .models import (
    Credit, CreditApplication, CreditStatus, EmailLog, Invoice, InvoiceGenerationRun, InvoiceItem, InvoicePdfStatus,
    InvoiceReadingImpact, InvoiceStatus, Payment,
)
from .serializers import (
    CorrectInvoiceSerializer, CreditSerializer, InvoiceCalculationSerializer, InvoiceListSerializer, InvoiceSerializer, GenerateInvoiceSerializer,
    GenerateZevInvoicesSerializer, MarkPaidSerializer, PaymentSerializer,
    ConfirmPaymentSerializer, RecordPaymentSerializer, RefundCreditSerializer,
)
from . import access_tokens, email_attempts
from .engine import (
    DynamicTariffError, InvoiceNotReplaceableError, InvoiceParticipantUnavailable, generate_invoice,
    preflight_invoice_generation,
)
from .pdf import InvoicePdfSupersededError, pdf_status_guard, save_invoice_pdf
from .replacement import replace_invoice
from .tasks import (
    generate_credit_pdf_task,
    generate_invoice_pdf_task,
    generate_zev_invoices_task,
    generate_zev_pdfs_task,
    send_invoice_email_task,
)
from .period_overview import compute_period_overview, period_invoices_by_participant
from .workflow import (
    EMAIL_RETRY_STATUSES,
    EMAILABLE_STATUSES,
    InvoiceApprovalError,
    InvoiceConflict,
    InvoicePaymentError,
    InvoiceWorkflowError,
    approve_invoice,
    cancel_invoice,
    correct_invoice,
    delete_refusal,
    delete_payment,
    mark_invoice_paid,
    mark_invoice_sent,
    market_evidence,
    record_payment,
    refund_credit,
)
from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import build_diff, record_audit_event

logger = logging.getLogger(__name__)


def _invoice_target_display(invoice: Invoice) -> str:
    return invoice.invoice_number or str(invoice.pk)


def _record_invoice_event(*, invoice: Invoice | None = None, target_id: str = "", target_display: str = "", **kwargs):
    """Record an invoice audit event, defaulting the target to ``invoice``.

    Unlike the other apps this wrapper earns its keep: callers pass the invoice
    itself and get target/id/display derived from it.
    """
    record_audit_event(
        action_category=AuditActionCategory.INVOICE,
        target_type=kwargs.pop("target_type", "invoices.Invoice"),
        target=invoice,
        target_id=target_id or (str(invoice.pk) if invoice else ""),
        target_display=target_display or (_invoice_target_display(invoice) if invoice else ""),
        **kwargs,
    )


def _payment_metadata(before: dict) -> dict | None:
    """Audit metadata for the payment a workflow call booked, if any."""
    payment = before.get("payment")
    if payment is None:
        return None
    return {
        "payment_id": str(payment.pk),
        "amount_chf": f"{payment.amount_chf:.2f}",
        "paid_on": payment.paid_on.isoformat(),
    }


def _is_uuid(value) -> bool:
    try:
        uuid.UUID(str(value))
    except ValueError:
        return False
    return True


def _deny_if_zev_disabled(request, invoice: Invoice, *, action_type: str, denied_verb: str):
    """Audit and deny non-admin writes to existing invoices in disabled ZEVs.

    Custom actions must call this check explicitly. Generation checks the ZEV
    directly. Downloads are reads, and revoking a link only reduces access.
    """
    if request.user.is_admin or invoice.zev.disabled_at is None:
        return None
    _record_invoice_event(
        request=request,
        action_type=action_type,
        summary=f"Denied {denied_verb} for {_invoice_target_display(invoice)}: ZEV is disabled.",
        status=AuditEventStatus.DENIED,
        invoice=invoice,
    )
    return Response(
        {"error": "This ZEV is disabled. Ask an admin to re-enable it first."},
        status=status.HTTP_400_BAD_REQUEST,
    )


def _deny_unless_status(request, invoice: Invoice, allowed, message: str, *, action_type: str, denied_verb: str):
    """Return an audited 400 unless the invoice's status is in ``allowed``."""
    if invoice.status in allowed:
        return None
    _record_invoice_event(
        request=request,
        action_type=action_type,
        summary=f"Denied {denied_verb} for {_invoice_target_display(invoice)}: {message}",
        status=AuditEventStatus.DENIED,
        invoice=invoice,
    )
    return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)


def _deny_email(request, invoice, allowed, message, *, action_type, denied_verb):
    if invoice.participant.anonymized_at:
        return Response({"error": "An archived participant cannot be emailed."}, status=status.HTTP_400_BAD_REQUEST)
    denial = _deny_if_zev_disabled(request, invoice, action_type=action_type, denied_verb=denied_verb)
    if denial is not None:
        return denial
    return _deny_unless_status(request, invoice, allowed, message, action_type=action_type, denied_verb=denied_verb)


def _queue_generated_invoice_pdf(request, invoice):
    """PDF failures leave a committed invoice usable and recoverable."""
    try:
        Invoice.objects.filter(pk=invoice.pk).update(**pending_pdf())
        generate_invoice_pdf_task.delay(str(invoice.pk))
    except Exception as exc:
        logger.exception(Event.PDF_QUEUE_FAILED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
        _record_invoice_event(
            request=request,
            action_type="invoice.generate_pdf",
            summary=f"Could not queue PDF generation for invoice {_invoice_target_display(invoice)}.",
            status=AuditEventStatus.FAILED,
            invoice=invoice,
            metadata={"error": str(exc)},
        )
        Invoice.objects.filter(pk=invoice.pk).update(pdf_status=InvoicePdfStatus.FAILED)


def _queue_invoice_email(attempt):
    """Queue the job for an attempt that is already on record, so that a lost job cannot vanish."""
    try:
        send_invoice_email_task.delay(str(attempt.invoice_id), attempt.recipient, str(attempt.pk))
    except Exception:
        email_attempts.fail_unsent(attempt.pk, "The email could not be queued.")
        raise


class InvoiceViewSet(
    ZevScopedQuerySetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Manage invoices through audited workflow actions.

    Generic create and update routes would bypass the permission and state
    checks on each transition.
    """

    serializer_class = InvoiceSerializer
    permission_classes = [IsAuthenticated]
    zev_lookup = "zev"
    # Participants read delivered copies in the inbox, even after leaving
    # the ZEV. Live invoices require community read access (ADR 0045).
    participant_path = None
    # A ZIP of the period's PDFs is a POST that only reads.
    viewer_allowed_actions = frozenset({"download_pdfs"})

    def get_serializer_class(self):
        # The admin list can span all ZEVs. Omit nested items and email logs.
        if getattr(self, "action", None) == "list":
            return InvoiceListSerializer
        return super().get_serializer_class()

    def get_queryset(self):
        queryset = Invoice.objects.select_related("participant__party", "zev").annotate(
            has_market_evidence=market_evidence(),
        )
        # Skip unused relations on lists. Schema generation may omit action.
        if getattr(self, "action", None) != "list":
            queryset = queryset.prefetch_related(
                # Credits carry their ZEV for their own allowed_actions (one joined query).
                Prefetch("credits", queryset=Credit.objects.select_related("zev")),
                Prefetch("items", queryset=InvoiceItem.objects.defer("demand_evidence")),
                "email_logs", "payments", "credits__applications__invoice",
                "credit_applications__credit__source_invoice",
                Prefetch(
                    "reading_impacts", to_attr="open_reading_impacts",
                    queryset=InvoiceReadingImpact.objects.filter(
                        resolved_at__isnull=True
                    ).order_by("-created_at", "id"),
                ),
            )
        else:
            paid = (
                Payment.objects.filter(invoice=OuterRef("pk"))
                .order_by()
                .values("invoice")
                .annotate(total=Sum("amount_chf"))
                .values("total")
            )
            open_impacts = (
                InvoiceReadingImpact.objects.filter(
                    invoice=OuterRef("pk"), resolved_at__isnull=True
                )
                .values("invoice")
                .annotate(_open_count=Count("id"))
                .values("_open_count")
            )
            # ``allowed_actions`` reads credited_sum/uses_credit beside paid_sum.
            credited = (
                Credit.objects.filter(source_invoice=OuterRef("pk"))
                .order_by()
                .values("source_invoice")
                .annotate(total=Sum(F("amount_chf") - F("rounding_chf")))
                .values("total")
            )
            queryset = queryset.annotate(
                **EmailLog.latest_invoice_annotations(),
                paid_sum=Subquery(paid[:1]),
                open_data_impact_count=Subquery(open_impacts),
                credited_sum=Subquery(credited[:1]),
                uses_credit=Exists(
                    CreditApplication.objects.filter(invoice=OuterRef("pk"), released_at__isnull=True)
                ),
            )
        return self.scope_queryset(queryset)

    def filter_queryset(self, queryset):
        # List filters narrow the scoped queryset and must not affect detail actions.
        queryset = super().filter_queryset(queryset)
        if self.action != "list":
            return queryset
        raw_statuses = self.request.query_params.getlist("status")
        if raw_statuses:
            statuses = [
                value.strip()
                for raw in raw_statuses
                for value in raw.split(",")
                if value.strip()
            ]
            if statuses:
                unknown = [value for value in statuses if value not in InvoiceStatus.values]
                if unknown:
                    raise ValidationError(
                        {
                            "status": [
                                "Unknown status value(s): "
                                + ", ".join(f"'{value}'" for value in unknown)
                                + f". Expected one of: {', '.join(InvoiceStatus.values)}."
                            ]
                        }
                    )
                queryset = queryset.filter(status__in=statuses)
        invoice_id = parse_optional_uuid(self.request.query_params.get("invoice_id"), "invoice_id")
        if invoice_id is not None:
            queryset = queryset.filter(pk=invoice_id)
        participant_id = parse_optional_uuid(self.request.query_params.get("participant_id"), "participant_id")
        if participant_id is not None:
            queryset = queryset.filter(participant_id=participant_id)
        return self._filter_by_period_overlap(queryset)

    def _filter_by_period_overlap(self, queryset):
        """Include invoices overlapping the requested range, allowing either bound alone."""
        raw_from = self.request.query_params.get("period_from")
        raw_to = self.request.query_params.get("period_to")
        if not raw_from and not raw_to:
            return queryset
        parsed_from = self._parse_strict_date("period_from", raw_from) if raw_from else None
        parsed_to = self._parse_strict_date("period_to", raw_to) if raw_to else None
        if parsed_from is not None:
            queryset = queryset.filter(period_end__gte=parsed_from)
        if parsed_to is not None:
            queryset = queryset.filter(period_start__lte=parsed_to)
        return queryset

    @staticmethod
    def _parse_strict_date(field_name, raw):
        import re as _re

        if not _re.match(r"^\d{4}-\d{2}-\d{2}$", raw):
            raise ValidationError({field_name: ["Must be YYYY-MM-DD."]})
        try:
            return date_type.fromisoformat(raw)
        except ValueError:
            raise ValidationError({field_name: ["Must be YYYY-MM-DD."]})

    # destroy's refusals (``workflow.delete_refusal``): audit summary suffix, error, HTTP status.
    _DELETE_REFUSALS = {
        "scope": (" due to tenant scope.", "Permission denied.", status.HTTP_403_FORBIDDEN),
        "credits": (": credit notes issued.", "Invoices with credit notes cannot be deleted.", status.HTTP_400_BAD_REQUEST),
        "payments": (
            ": payments recorded.", "Invoices with recorded payments cannot be deleted.", status.HTTP_400_BAD_REQUEST,
        ),
        "status": (
            " due to status guard.", "Only draft or cancelled invoices that were never approved can be deleted.",
            status.HTTP_400_BAD_REQUEST,
        ),
    }

    def destroy(self, request, *args, **kwargs):
        # get_object() already 404s for anyone who does not manage the ZEV (the
        # write-scoped queryset); the guards then run on the locked row, like
        # every workflow transition, so a concurrent approval or payment is seen.
        invoice = self.get_object()
        with transaction.atomic():
            try:
                locked = Invoice.objects.select_for_update(of=("self",)).select_related("zev").get(pk=invoice.pk)
            except Invoice.DoesNotExist:
                # A concurrent delete committed between get_object() and the lock.
                raise Http404
            refusal = delete_refusal(locked, request.user)
            if refusal is None:
                invoice_number = _invoice_target_display(locked)
                self.perform_destroy(locked)
        if refusal == "disabled":
            return _deny_if_zev_disabled(request, locked, action_type="invoice.delete", denied_verb="invoice deletion")
        if refusal is not None:
            summary, error, http_status = self._DELETE_REFUSALS[refusal]
            _record_invoice_event(
                request=request,
                action_type="invoice.delete",
                summary=f"Denied invoice deletion for {_invoice_target_display(locked)}{summary}",
                status=AuditEventStatus.DENIED,
                invoice=locked,
                changes={"status": {"before": locked.status, "after": locked.status}} if refusal == "status" else None,
            )
            return Response({"error": error}, status=http_status)
        _record_invoice_event(
            request=request,
            action_type="invoice.delete",
            summary=f"Deleted invoice {invoice_number}.",
            target_id=str(invoice.pk),
            target_display=invoice_number,
            changes={"status": {"before": locked.status, "after": "deleted"}},
            metadata={"participant_id": str(locked.participant_id), "zev_id": str(locked.zev_id)},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=False, methods=["post"], url_path="generate",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def generate(self, request):
        """Generate for the named participant, including historical periods outside membership."""
        s = GenerateInvoiceSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            participant = Participant.objects.get(pk=s.validated_data["participant_id"])
        except Participant.DoesNotExist:
            return Response({"error": "Participant not found."}, status=status.HTTP_404_NOT_FOUND)

        if not access.can_manage(request.user, participant.zev):
            return Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        # Direct lookup bypasses the scoping mixin's create check.
        if not request.user.is_admin and participant.zev.disabled_at is not None:
            return Response(
                {"error": "This ZEV is disabled. Ask an admin to re-enable it first."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            invoice = generate_invoice(
                participant,
                s.validated_data["period_start"],
                s.validated_data["period_end"],
            )
        except InvoiceParticipantUnavailable as exc:
            return Response(exc.as_dict(), status=status.HTTP_409_CONFLICT)
        except ValueError as exc:
            _record_invoice_event(
                request=request,
                action_type="invoice.generate",
                summary=f"Failed to generate invoice for participant {participant.id}.",
                status=AuditEventStatus.FAILED,
                target_type="zev.Participant",
                target_id=str(participant.id),
                target_display=participant.full_name,
                metadata={
                    "period_start": s.validated_data["period_start"],
                    "period_end": s.validated_data["period_end"],
                    "error": str(exc),
                },
            )
            if isinstance(exc, AllocationError):
                # Allocation errors are bad input (400). Reserve 409 for conflicts.
                return Response(
                    {"error": f"Allocation error during invoice generation: {exc}"},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if isinstance(exc, (DynamicTariffError, InvoiceNotReplaceableError)):
                return Response(exc.as_dict(), status=status.HTTP_409_CONFLICT)
            return Response(
                {"error": "Invoice generation failed. The invoice may already exist in a non-regenerable state."},
                status=status.HTTP_409_CONFLICT,
            )
        # Queued rather than rendered inline: a render takes seconds, and the
        # caller only needs the invoice back. The PDF follows on its own so it
        # is never something the operator has to ask for.
        #
        # A broker outage must not fail the request. The invoice is the
        # deliverable and it is already committed; failing here would return an
        # error for work that succeeded, and the operator would have no idea the
        # invoice exists. The PDF is recoverable — the email task renders one
        # lazily if it is still missing, and there is a per-invoice regenerate
        # action — so the failure is recorded and the response stands.
        _queue_generated_invoice_pdf(request, invoice)
        _record_invoice_event(
            request=request,
            action_type="invoice.generate",
            summary=f"Generated invoice {_invoice_target_display(invoice)}.",
            invoice=invoice,
            changes=build_diff({}, {"status": invoice.status}, ["status"]),
            metadata={
                "participant_id": str(participant.id),
                "period_start": s.validated_data["period_start"],
                "period_end": s.validated_data["period_end"],
            },
        )
        return Response(InvoiceSerializer(invoice, context={"request": request}).data,
                        status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="generate-all",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def generate_all(self, request):
        """Queue background generation of invoices for all participants of a ZEV."""
        s = GenerateZevInvoicesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            zev = Zev.objects.get(pk=s.validated_data["zev_id"])
        except Zev.DoesNotExist:
            return Response({"error": "ZEV not found."}, status=status.HTTP_404_NOT_FOUND)

        if not access.can_manage(request.user, zev):
            return Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        # Same create-time rule as generate() above — batch invoice creation
        # for a disabled ZEV, blocked for everyone but an admin.
        if not request.user.is_admin and zev.disabled_at is not None:
            return Response(
                {"error": "This ZEV is disabled. Ask an admin to re-enable it first."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        period_start = s.validated_data["period_start"]
        period_end = s.validated_data["period_end"]
        try:
            preflight_invoice_generation(zev, period_start, period_end)
        except AllocationError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        except DynamicTariffError as exc:
            return Response(exc.as_dict(), status=status.HTTP_409_CONFLICT)

        participant_count = zev.participants.for_billing_period(period_start, period_end).count()

        run = InvoiceGenerationRun.objects.create(
            zev=zev, period_start=period_start, period_end=period_end, alive_until=queued_deadline(),
        )
        try:
            generate_zev_invoices_task.delay(str(zev.id), str(period_start), str(period_end), str(run.pk))
        except Exception:
            run.delete()
            raise
        _record_invoice_event(
            request=request,
            action_type="invoice.generate_all",
            summary=f"Queued invoice generation for ZEV {zev.name}.",
            status=AuditEventStatus.QUEUED,
            target_type="zev.Zev",
            target_id=str(zev.id),
            target_display=zev.name,
            metadata={
                "period_start": str(period_start),
                "period_end": str(period_end),
                "participant_count": participant_count,
            },
        )
        return Response(
            {
                "detail": "Invoice generation queued.",
                "queued": True,
                "participant_count": participant_count,
            },
            status=status.HTTP_202_ACCEPTED,
        )

    @action(detail=False, methods=["get"], url_path="period-overview", permission_classes=[IsAuthenticated, HasZevAccess])
    def period_overview(self, request):
        """Return one row per participant for a ZEV/period with invoice + metering data readiness."""
        zev_id = request.query_params.get("zev_id")
        period_start_raw = request.query_params.get("period_start")
        period_end_raw = request.query_params.get("period_end")

        if not zev_id or not period_start_raw or not period_end_raw:
            return Response(
                {"error": "zev_id, period_start and period_end are required query parameters."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            period_start = date_type.fromisoformat(period_start_raw)
            period_end = date_type.fromisoformat(period_end_raw)
        except ValueError:
            return Response({"error": "period_start/period_end must be YYYY-MM-DD."}, status=status.HTTP_400_BAD_REQUEST)

        if period_start > period_end:
            return Response({"error": "period_start must be on or before period_end."}, status=status.HTTP_400_BAD_REQUEST)

        zev_id = parse_optional_uuid(zev_id, "zev_id")
        try:
            zev = Zev.objects.get(pk=zev_id)
        except Zev.DoesNotExist:
            return Response({"error": "ZEV not found."}, status=status.HTTP_404_NOT_FOUND)

        if not access.can_view(request.user, zev):
            return Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        rows = compute_period_overview(zev=zev, period_start=period_start, period_end=period_end, request=request)

        return Response(
            {
                "zev_id": str(zev.id),
                "zev_name": zev.name,
                "billing_interval": zev.billing_interval,
                "period_start": period_start.isoformat(),
                "period_end": period_end.isoformat(),
                "rows": rows,
            }
        )

    @action(detail=True, methods=["get"], url_path="pdf",
            permission_classes=[IsAuthenticated])
    def download_pdf(self, request, pk=None):
        """Serve the stored PDF artifact, authenticated and ZEV-scoped.

        Replaces same-origin /media/ fetches that break in production
        (DEBUG=False drops static() serving; nginx returns SPA HTML instead).
        Queryset scoping enforces owner/participant access.
        """
        invoice = self.get_object()
        if not invoice.pdf_file:
            return Response(
                {"error": "No PDF generated yet."},
                status=status.HTTP_404_NOT_FOUND,
            )
        return FileResponse(
            invoice.pdf_file.open("rb"), content_type="application/pdf",
            filename=sanitize_filename(f"{invoice.invoice_number}.pdf"),
        )

    @action(detail=True, methods=["post"], url_path="generate-pdf",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def generate_pdf(self, request, pk=None):
        """Generate / regenerate the PDF for an invoice.

        Renders inline rather than queueing, so it settles ``pdf_status``
        itself: ``save_invoice_pdf`` writes READY with the file, and a failure
        is recorded as FAILED here rather than left reading whatever the
        previous attempt did.
        """
        invoice = self.get_object()
        denial = _deny_if_zev_disabled(request, invoice, action_type="invoice.generate_pdf", denied_verb="PDF generation")
        if denial is not None:
            return denial
        pdf_state = pdf_status_guard(invoice)
        try:
            save_invoice_pdf(invoice)
        except InvoicePdfSupersededError:
            return Response(
                {"error": "Invoice changed while generating the PDF. Please try again."},
                status=status.HTTP_409_CONFLICT,
            )
        except Invoice.DoesNotExist:
            return Response(
                {"error": "Invoice was deleted while generating the PDF."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except Exception as exc:
            logger.exception(Event.PDF_FAILED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id})
            Invoice.objects.filter(pdf_state).update(pdf_status=InvoicePdfStatus.FAILED)
            _record_invoice_event(
                request=request,
                action_type="invoice.generate_pdf",
                summary=f"PDF generation failed for invoice {_invoice_target_display(invoice)}.",
                status=AuditEventStatus.FAILED,
                invoice=invoice,
                metadata={"error": str(exc)},
            )
            if isinstance(exc, InvoicePaymentError):
                return Response({"error": exc.user_message, **exc.details}, status=status.HTTP_400_BAD_REQUEST)
            return Response(
                {"error": "Could not generate the PDF."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        _record_invoice_event(
            request=request,
            action_type="invoice.generate_pdf",
            summary=f"Generated PDF for invoice {_invoice_target_display(invoice)}.",
            invoice=invoice,
        )
        return Response({"pdf_url": request.build_absolute_uri(f"/api/v1/invoices/invoices/{invoice.pk}/pdf/")})

    @action(detail=True, methods=["post"], url_path="send-email",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def send_email(self, request, pk=None):
        """Queue an invoice PDF email to the participant."""
        invoice = self.get_object()
        denial = _deny_email(
            request, invoice, EMAILABLE_STATUSES, "Only approved or sent invoices can be emailed.",
            action_type="invoice.send_email", denied_verb="email send",
        )
        if denial is not None:
            return denial
        recipient = request.data.get("email") or invoice.participant.email
        if not recipient:
            _record_invoice_event(
                request=request,
                action_type="invoice.send_email",
                summary=f"Failed to queue email for invoice {_invoice_target_display(invoice)}: no recipient.",
                status=AuditEventStatus.FAILED,
                invoice=invoice,
            )
            return Response({"error": "No email address available."}, status=status.HTTP_400_BAD_REQUEST)
        _queue_invoice_email(email_attempts.replace(invoice, recipient))
        _record_invoice_event(
            request=request,
            action_type="invoice.send_email",
            summary=f"Queued invoice email for {_invoice_target_display(invoice)} to {recipient}.",
            status=AuditEventStatus.QUEUED,
            invoice=invoice,
            metadata={"recipient": recipient},
        )
        return Response({"detail": f"Email queued for {recipient}."})

    def _revocation_target(self, pk):
        """Check write scope without loading the invoice's detail collections."""
        invoices = self.scope_queryset(Invoice.objects.only("id", "zev_id", "participant_id"))
        invoice = get_object_or_404(self.filter_queryset(invoices), pk=pk)
        self.check_object_permissions(self.request, invoice)
        return invoice

    @action(detail=True, methods=["post"], url_path="revoke-access",
            permission_classes=[IsAuthenticated, HasZevAccess])
    @transaction.atomic
    def revoke_access(self, request, pk=None):
        """Disable the participant QR on every printed copy of this invoice."""
        invoice = self._revocation_target(pk)
        prefix = access_tokens.revoke_active_for_invoice(invoice)
        # Recheck write scope after waiting. A refusal rolls back the update.
        access.refresh_write_access(request.user)
        if prefix is None:
            self._revocation_target(pk)
            return Response(
                {"error": "This invoice has no active access link."},
                status=status.HTTP_404_NOT_FOUND,
            )

        invoice = self.get_object()
        _record_invoice_event(
            request=request,
            action_type="invoice_link.revoked",
            summary=(
                f"Revoked the printed access link for invoice "
                f"{_invoice_target_display(invoice)}."
            ),
            invoice=invoice,
            # Correlate visits without recording the secret.
            metadata={"token_prefix": prefix},
        )
        return Response(self.get_serializer(invoice).data)

    def _perform_status_transition(
        self, request, *, action_type, workflow_fn, denied_verb, success_summary,
        metadata=None, invoice=None, response_status=status.HTTP_200_OK, respond=None,
    ):
        """Shared body for the status-transition and payment actions below.

        Each just picks a workflow function (which raises InvoiceWorkflowError
        on an invalid transition) and phrasing for the audit log; this method
        owns the get-object/try-except/audit-event/response shape they all
        share identically. ``metadata`` builds the audit metadata from the
        workflow's ``before`` dict; ``respond(invoice, before)`` builds the
        response body when it is not the bare invoice.
        """
        invoice = invoice or self.get_object()
        denial = _deny_if_zev_disabled(request, invoice, action_type=action_type, denied_verb=denied_verb)
        if denial is not None:
            return denial
        try:
            before = workflow_fn(invoice)
        except Invoice.DoesNotExist as exc:
            # A restore or purge may have removed the invoice before we acquired the lock.
            raise Http404 from exc
        except InvoiceWorkflowError as exc:
            _record_invoice_event(
                request=request,
                action_type=action_type,
                summary=f"Denied {denied_verb} for {_invoice_target_display(invoice)}: {exc.user_message}",
                status=AuditEventStatus.DENIED,
                invoice=invoice,
            )
            if exc.code:
                code = status.HTTP_409_CONFLICT if isinstance(exc, InvoiceConflict) else status.HTTP_400_BAD_REQUEST
                return Response({"code": exc.code, "detail": exc.user_message}, status=code)
            details = exc.details if isinstance(exc, InvoiceApprovalError) else {}
            return Response({"error": exc.user_message, **details}, status=status.HTTP_400_BAD_REQUEST)
        _record_invoice_event(
            request=request,
            action_type=action_type,
            summary=success_summary(invoice),
            invoice=invoice,
            changes=build_diff(before, {"status": invoice.status}, ["status"]),
            metadata=metadata(before) if metadata else None,
        )
        # Workflow writes can settle payments, credits, applications and reading impacts.
        invoice.__dict__.pop("open_reading_impacts", None)
        for relation in ("payments", "credits", "credit_applications", "reading_impacts"):
            getattr(invoice, "_prefetched_objects_cache", {}).pop(relation, None)
        if respond is not None:
            return Response(respond(invoice, before), status=response_status)
        return Response(InvoiceSerializer(invoice, context={"request": request}).data, status=response_status)

    @action(detail=True, methods=["post"], url_path="approve",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def approve(self, request, pk=None):
        """Transition a draft invoice to approved."""
        return self._perform_status_transition(
            request,
            action_type="invoice.approve",
            workflow_fn=approve_invoice,
            denied_verb="approval",
            success_summary=lambda invoice: f"Approved invoice {_invoice_target_display(invoice)}.",
        )

    @action(detail=True, methods=["post"], url_path="mark-sent",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def mark_sent(self, request, pk=None):
        """Transition an approved invoice to sent/locked state."""
        return self._perform_status_transition(
            request,
            action_type="invoice.mark_sent",
            workflow_fn=mark_invoice_sent,
            denied_verb="mark-sent",
            success_summary=lambda invoice: f"Marked invoice {_invoice_target_display(invoice)} as sent.",
        )

    @action(detail=True, methods=["post"], url_path="mark-paid",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def mark_paid(self, request, pk=None):
        """Record that a sent invoice has been paid in full: books the
        outstanding amount as one payment."""
        body = MarkPaidSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return self._perform_status_transition(
            request,
            action_type="invoice.mark_paid",
            workflow_fn=lambda invoice: mark_invoice_paid(
                invoice, paid_on=body.validated_data.get("paid_on"), user=request.user,
            ),
            denied_verb="mark-paid",
            success_summary=lambda invoice: f"Marked invoice {_invoice_target_display(invoice)} as paid.",
            metadata=_payment_metadata,
        )

    @action(detail=True, methods=["get", "post"], url_path="payments",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def payments(self, request, pk=None):
        """List an invoice's payments, or record one (managers)."""
        if request.method == "GET":
            invoice = self.get_object()
            if not access.can_view(request.user, invoice.zev):
                return Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
            return Response(PaymentSerializer(invoice.payments.all(), many=True).data)

        return self._record_payment(request, RecordPaymentSerializer)

    # These confirmation routes deliberately do not exist on older servers, which ignore unknown fields.
    @action(detail=True, methods=["post"], url_path="confirm-payment",
            permission_classes=[IsAuthenticated, HasZevAccess])
    @transaction.atomic
    def confirm_payment(self, request, pk=None):
        return self._record_payment(request, ConfirmPaymentSerializer)

    def _record_payment(self, request, serializer):
        body = serializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        return self._perform_status_transition(
            request,
            action_type="invoice.payment_record",
            workflow_fn=lambda invoice: record_payment(
                invoice,
                amount_chf=data["amount_chf"],
                expected_outstanding_chf=data.get("expected_outstanding_chf"),
                expected_updated_at=data.get("expected_updated_at"),
                paid_on=data.get("paid_on") or timezone.localdate(),
                note=data.get("note", ""),
                user=request.user,
            ),
            denied_verb="payment",
            success_summary=lambda invoice: (
                f"Recorded a payment of CHF {data['amount_chf']:.2f} for invoice {_invoice_target_display(invoice)}."
            ),
            metadata=_payment_metadata,
            response_status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["delete"], url_path=r"payments/(?P<payment_id>[^/.]+)",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def remove_payment(self, request, pk=None, payment_id=None):
        """Remove a payment entered by mistake (managers)."""
        invoice = self.get_object()
        payment = invoice.payments.filter(pk=payment_id).first() if _is_uuid(payment_id) else None
        if payment is None:
            return Response({"error": "Payment not found."}, status=status.HTTP_404_NOT_FOUND)
        payment.invoice = invoice
        return self._perform_status_transition(
            request,
            invoice=invoice,
            action_type="invoice.payment_delete",
            workflow_fn=lambda _invoice: delete_payment(payment),
            denied_verb="payment removal",
            success_summary=lambda inv: (
                f"Removed a payment of CHF {payment.amount_chf:.2f} from invoice {_invoice_target_display(inv)}."
            ),
            metadata=lambda _before: {
                "payment_id": str(payment.pk),
                "amount_chf": f"{payment.amount_chf:.2f}",
                "paid_on": payment.paid_on.isoformat(),
            },
        )

    @action(detail=True, methods=["post"], url_path="confirm-correction",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def confirm_correction(self, request, pk=None):
        return self.correct(request, pk)

    @action(detail=True, methods=["post"], url_path="correct",
            permission_classes=[IsAuthenticated, HasZevAccess])
    @transaction.atomic
    def correct(self, request, pk=None):
        """Correct a paid invoice (or a sent one with payments) by issuing a
        credit note: a full reversal that cancels it, or a partial credit."""
        body = CorrectInvoiceSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data
        context = {"request": request}
        return self._perform_status_transition(
            request,
            action_type="invoice.correct",
            workflow_fn=lambda invoice: correct_invoice(
                invoice,
                kind=data["kind"],
                reason=data["reason"],
                amount_chf=data.get("amount_chf"),
                expected_credit_count=data.get("expected_credit_count"),
                user=request.user,
            ),
            denied_verb="correction",
            success_summary=lambda invoice: f"Corrected invoice {_invoice_target_display(invoice)}.",
            metadata=lambda before: {
                "kind": data["kind"],
                "credit_id": str(before["credit"].pk) if before["credit"] else None,
                "credit_number": before["credit"].credit_number if before["credit"] else None,
                "amount_chf": f"{before['credit'].amount_chf:.2f}" if before["credit"] else "0.00",
                "released_chf": f"{before['released_chf']:.2f}",
                "reason": data["reason"].strip(),
            },
            response_status=status.HTTP_201_CREATED,
            respond=lambda invoice, before: {
                "invoice": InvoiceSerializer(invoice, context=context).data,
                "credit": (
                    CreditSerializer(before["credit"], context=context).data if before["credit"] else None
                ),
            },
        )

    @action(detail=True, methods=["post"], url_path="cancel",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def cancel(self, request, pk=None):
        """Cancel an invoice that has not yet been paid."""
        return self._perform_status_transition(
            request,
            action_type="invoice.cancel",
            workflow_fn=cancel_invoice,
            denied_verb="cancellation",
            success_summary=lambda invoice: f"Cancelled invoice {_invoice_target_display(invoice)}.",
        )

    @action(detail=True, methods=["post"], url_path="calculation-preview",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def calculation_preview(self, request, pk=None):
        """Price the source period without changing invoices or reserving a number."""
        invoice = self.get_object()
        assert_zev_not_disabled(request.user, invoice.zev)
        try:
            calculation = generate_invoice(
                invoice.participant, invoice.period_start, invoice.period_end, preview=True,
            )
        except (DynamicTariffError, InvoiceParticipantUnavailable) as exc:
            return Response(exc.as_dict(), status=status.HTTP_409_CONFLICT)
        except (ValueError, AllocationError) as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(InvoiceCalculationSerializer(calculation).data)

    @action(detail=True, methods=["post"], url_path="replace",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def replace(self, request, pk=None):
        """Atomically cancel an unpaid issued invoice and calculate its replacement."""
        original = self.get_object()
        denial = _deny_if_zev_disabled(request, original, action_type="invoice.replace", denied_verb="replacement")
        if denial is not None:
            return denial
        try:
            replacement, before = replace_invoice(original)
        except InvoiceParticipantUnavailable as exc:
            return Response(exc.as_dict(), status=status.HTTP_409_CONFLICT)
        except DynamicTariffError as exc:
            _record_invoice_event(
                request=request, action_type="invoice.replace", invoice=original,
                summary=f"Failed to replace invoice {_invoice_target_display(original)}.",
                status=AuditEventStatus.FAILED, metadata={"error": str(exc)},
            )
            return Response(exc.as_dict(), status=status.HTTP_409_CONFLICT)
        except (InvoiceWorkflowError, ValueError) as exc:
            _record_invoice_event(
                request=request, action_type="invoice.replace", invoice=original,
                summary=f"Failed to replace invoice {_invoice_target_display(original)}.",
                status=AuditEventStatus.FAILED, metadata={"error": str(exc)},
            )
            message = exc.user_message if isinstance(exc, InvoiceWorkflowError) else str(exc)
            return Response({"error": message}, status=status.HTTP_400_BAD_REQUEST)
        _queue_generated_invoice_pdf(request, replacement)
        _record_invoice_event(
            request=request, action_type="invoice.generate", invoice=replacement,
            summary=f"Generated replacement invoice {_invoice_target_display(replacement)}.",
            metadata={"replaces_invoice_id": str(original.pk)},
        )
        _record_invoice_event(
            request=request, action_type="invoice.replace", invoice=original,
            summary=f"Replaced invoice {_invoice_target_display(original)} with {_invoice_target_display(replacement)}.",
            changes=build_diff(before, {"status": InvoiceStatus.CANCELLED}, ["status"]),
            metadata={"replacement_id": str(replacement.pk), "replacement_number": replacement.invoice_number},
        )
        return Response(InvoiceSerializer(replacement, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path=r"retry-email/(?P<email_log_id>[^/.]+)",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def retry_email(self, request, pk=None, email_log_id=None):
        """Retry the latest failed attempt at its original address."""
        invoice = self.get_object()
        denial = _deny_email(
            request, invoice, EMAIL_RETRY_STATUSES, "Draft and cancelled invoices cannot be emailed.",
            action_type="invoice.retry_email", denied_verb="email retry",
        )
        if denial is not None:
            return denial
        try:
            latest = EmailLog.newest_first(invoice.pk).values("id")[:1]
            email_log = EmailLog.objects.annotate(latest_id=Subquery(latest)).get(
                pk=parse_optional_uuid(email_log_id, "email_log_id"), invoice=invoice,
            )
        except EmailLog.DoesNotExist:
            _record_invoice_event(
                request=request,
                action_type="invoice.retry_email",
                summary=f"Failed email retry for {_invoice_target_display(invoice)}: email log not found.",
                status=AuditEventStatus.FAILED,
                invoice=invoice,
                metadata={"email_log_id": email_log_id},
            )
            return Response({"error": "Email log not found."}, status=status.HTTP_404_NOT_FOUND)

        if email_log.status != EmailLog.Status.FAILED or email_log.pk != email_log.latest_id:
            reason = (
                "Email already sent." if email_log.status == EmailLog.Status.SENT
                else "Only the latest failed attempt can be retried."
            )
            _record_invoice_event(
                request=request,
                action_type="invoice.retry_email",
                summary=f"Denied email retry for {_invoice_target_display(invoice)}: {reason}",
                status=AuditEventStatus.DENIED,
                invoice=invoice,
                metadata={"email_log_id": str(email_log.id), "recipient": email_log.recipient},
            )
            if email_log.pk != email_log.latest_id:
                raise email_attempts.EmailAttemptOutdated
            if email_log.status == EmailLog.Status.PENDING and email_log.send_started_at:
                raise email_attempts.EmailInProgress
            return Response({"error": reason}, status=status.HTTP_400_BAD_REQUEST)

        # The privacy sweep blanks the recipient of old logs; there is nobody to retry to.
        if not email_log.recipient:
            return Response(
                {"error": "The recipient of this attempt was removed by the privacy retention sweep. Send the invoice again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        _queue_invoice_email(email_attempts.replace_failed(email_log))
        _record_invoice_event(
            request=request,
            action_type="invoice.retry_email",
            summary=f"Queued email retry for {_invoice_target_display(invoice)} to {email_log.recipient}.",
            status=AuditEventStatus.QUEUED,
            invoice=invoice,
            metadata={"email_log_id": str(email_log.id), "recipient": email_log.recipient},
        )
        return Response({"detail": f"Email retry queued for {email_log.recipient}."})

    # ── Batch operations ────────────────────────────────────────────────

    def _get_period_invoices(self, request, *, require_active=True):
        """Resolve the ZEV and period invoices and check access.

        PDF downloads pass ``require_active=False`` so viewers can download
        documents and disabled communities remain readable.
        """
        s = GenerateZevInvoicesSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        try:
            zev = Zev.objects.get(pk=s.validated_data["zev_id"])
        except Zev.DoesNotExist:
            return None, None, Response({"error": "ZEV not found."}, status=status.HTTP_404_NOT_FOUND)

        # The write actions need a manager; the one read (download-pdfs, which
        # passes require_active=False) is open to viewers too.
        allowed = access.can_manage if require_active else access.can_view
        if not allowed(request.user, zev):
            return None, None, Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        if require_active and not request.user.is_admin and zev.disabled_at is not None:
            return None, None, Response(
                {"error": "This ZEV is disabled. Ask an admin to re-enable it first."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        invoices = Invoice.objects.filter(
            zev=zev,
            period_start=s.validated_data["period_start"],
            period_end=s.validated_data["period_end"],
        ).select_related("participant__party", "zev").prefetch_related("items", "email_logs")
        return zev, invoices, None

    @action(detail=False, methods=["post"], url_path="approve-all",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def approve_all(self, request):
        """Approve all draft invoices for a ZEV period."""
        _zev, invoices, error = self._get_period_invoices(request)
        if error:
            return error

        return self._approve_drafts(request, _zev, invoices)

    @transaction.atomic(savepoint=False)
    def _approve_drafts(self, request, zev, invoices):
        # Validate the request first. Each approval has its own savepoint
        # inside this shared billing and tariff snapshot.
        count = 0
        blocked = []
        lock_demand_inputs(zev.pk)
        demand_cache = {}
        drafts = (
            invoices.filter(status=InvoiceStatus.DRAFT).select_related(None).prefetch_related(None)
            .only("pk", "invoice_number", "zev_id")
        )
        for draft in drafts:
            try:
                approve_invoice(draft, demand_cache=demand_cache)
            except InvoiceApprovalError as exc:
                blocked.append({"invoice_number": draft.invoice_number, "reason": exc.user_message, **exc.details})
                continue
            except (Invoice.DoesNotExist, InvoiceWorkflowError):
                # A draft changed or deleted concurrently does not count.
                continue
            count += 1
        _record_invoice_event(
            request=request,
            action_type="invoice.approve_all",
            summary=f"Approved {count} invoices in batch.",
            target_type="zev.Zev",
            target_id=str(zev.id),
            target_display=zev.name,
            metadata={"approved": count, "blocked": len(blocked)},
        )
        return Response({"approved": count, **({"blocked": blocked} if blocked else {})})

    @action(detail=False, methods=["post"], url_path="send-all",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def send_all(self, request):
        """Queue emails for all approved invoices in a ZEV period, except those that may have arrived."""
        _zev, invoices, error = self._get_period_invoices(request)
        if error:
            return error

        approved = invoices.filter(
            status=InvoiceStatus.APPROVED, participant__anonymized_at__isnull=True,
        ).prefetch_related(None)
        queued = []
        skipped = 0
        unconfirmed = 0
        for invoice in approved:
            recipient = invoice.participant.email
            if not recipient:
                skipped += 1
                continue
            attempt = email_attempts.replace_unless_delivered(invoice, recipient)
            if attempt is None:
                unconfirmed += 1
                continue
            _queue_invoice_email(attempt)
            queued.append(str(invoice.pk))
        _record_invoice_event(
            request=request,
            action_type="invoice.send_all",
            summary=(
                f"Queued {len(queued)} invoice emails in batch; skipped {skipped} without an address"
                f" and {unconfirmed} that may have arrived already."
            ),
            status=AuditEventStatus.QUEUED,
            target_type="zev.Zev",
            target_id=str(_zev.id),
            target_display=_zev.name,
            metadata={"queued": len(queued), "skipped": skipped, "unconfirmed": unconfirmed},
        )
        return Response({
            "queued": len(queued), "skipped": skipped, "unconfirmed": unconfirmed, "invoice_ids": queued,
        })

    @action(detail=False, methods=["post"], url_path="generate-pdfs-all",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def generate_pdfs_all(self, request):
        """Queue background PDF generation for all invoices in a ZEV period."""
        _zev, invoices, error = self._get_period_invoices(request)
        if error:
            return error

        invoice_count = invoices.count()
        # Marked before the task is queued: the worker may start rendering the
        # moment it is, and it must not find rows it is about to overwrite.
        Invoice.objects.filter(pk__in=invoices.values("pk")).update(**pending_pdf())
        generate_zev_pdfs_task.delay(
            str(_zev.id),
            str(request.data["period_start"]),
            str(request.data["period_end"]),
        )
        _record_invoice_event(
            request=request,
            action_type="invoice.generate_pdfs_all",
            summary=f"Queued PDF generation for {invoice_count} invoices.",
            status=AuditEventStatus.QUEUED,
            target_type="zev.Zev",
            target_id=str(_zev.id),
            target_display=_zev.name,
            metadata={"invoice_count": invoice_count},
        )
        return Response(
            {
                "detail": "PDF generation queued.",
                "queued": True,
                "invoice_count": invoice_count,
            },
            status=status.HTTP_202_ACCEPTED,
        )

    @action(detail=False, methods=["post"], url_path="download-pdfs",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def download_pdfs(self, request):
        """Download available period PDFs as a ZIP."""
        _zev, invoices, error = self._get_period_invoices(request, require_active=False)
        if error:
            return error

        current = period_invoices_by_participant(
            invoices.select_related(None).prefetch_related(None).only(
                "participant_id", "zev_id", "invoice_number", "period_start", "pdf_file",
            )
        )
        invoices_with_pdf = [invoice for invoice in current.values() if invoice.pdf_file]
        if not invoices_with_pdf:
            return Response({"error": "No PDFs available for this period."}, status=status.HTTP_404_NOT_FOUND)

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            for invoice in invoices_with_pdf:
                try:
                    with invoice.pdf_file.open("rb") as pdf:
                        pdf_content = pdf.read()
                except OSError:
                    logger.warning(
                        Event.PDF_SKIPPED, extra={"invoice_id": invoice.pk, "zev_id": invoice.zev_id},
                        exc_info=True,
                    )
                    continue
                filename = sanitize_filename(f"{invoice.invoice_number}.pdf")
                zf.writestr(filename, pdf_content)

        response = HttpResponse(buf.getvalue(), content_type="application/zip")
        period = invoices_with_pdf[0].period_start.isoformat()
        response["Content-Disposition"] = content_disposition("attachment", f"invoices-{period}.zip")
        return response


class CreditViewSet(ZevScopedQuerySetMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Credit notes (#388), issued through the invoice correction actions.

    Scoped like the invoices: an admin sees all, managers and viewers their
    ZEVs. A participant gets their credit notes from the document inbox.
    """

    serializer_class = CreditSerializer
    permission_classes = [IsAuthenticated]
    zev_lookup = "zev"
    participant_path = None

    def get_queryset(self):
        queryset = Credit.objects.select_related(
            "zev", "participant__party", "source_invoice", "created_by"
        ).prefetch_related("applications__invoice")
        return self.scope_queryset(queryset)

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        if self.action != "list":
            return queryset
        raw_status = self.request.query_params.get("status")
        if raw_status:
            if raw_status not in CreditStatus.values:
                raise ValidationError({"status": [f"Must be one of: {', '.join(CreditStatus.values)}."]})
            queryset = queryset.with_status(raw_status)
        for param in ("participant_id", "source_invoice_id"):
            value = parse_optional_uuid(self.request.query_params.get(param), param)
            if value is not None:
                queryset = queryset.filter(**{param: value})
        return queryset

    @action(detail=True, methods=["get"], url_path="pdf", permission_classes=[IsAuthenticated])
    def download_pdf(self, request, pk=None):
        """Serve the stored credit note, authenticated and ZEV-scoped."""
        credit = self.get_object()
        if not credit.pdf_file:
            return Response({"error": "No PDF generated yet."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(
            credit.pdf_file.open("rb"), content_type="application/pdf",
            filename=sanitize_filename(f"{credit.credit_number}.pdf"),
        )

    @action(detail=True, methods=["post"], url_path="generate-pdf",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def generate_pdf(self, request, pk=None):
        """Re-render the credit note's PDF (managers); queued like the first render."""
        credit = self.get_object()
        if not request.user.is_admin and credit.zev.disabled_at is not None:
            return Response(
                {"error": "This ZEV is disabled. Ask an admin to re-enable it first."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        Credit.objects.filter(pk=credit.pk).update(**pending_pdf())
        try:
            generate_credit_pdf_task.delay(str(credit.pk))
        except Exception:
            logger.exception(Event.PDF_QUEUE_FAILED, extra={"credit_id": credit.pk, "zev_id": credit.zev_id})
            Credit.objects.filter(pk=credit.pk).update(pdf_status=InvoicePdfStatus.FAILED)
            return Response({"error": "Could not queue the PDF."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.INVOICE,
            action_type="credit.generate_pdf",
            summary=f"Queued PDF generation for credit note {credit.credit_number}.",
            target_type="invoices.Credit",
            target=credit,
            target_id=str(credit.pk),
            target_display=credit.credit_number,
        )
        return Response({"pdf_status": InvoicePdfStatus.PENDING}, status=status.HTTP_202_ACCEPTED)

    @action(detail=True, methods=["post"], url_path="confirm-refund",
            permission_classes=[IsAuthenticated, HasZevAccess])
    def confirm_refund(self, request, pk=None):
        return self.refund(request, pk)

    @action(detail=True, methods=["post"], url_path="refund",
            permission_classes=[IsAuthenticated, HasZevAccess])
    @transaction.atomic
    def refund(self, request, pk=None):
        """Pay out what remains of a credit (managers): the remainder is booked
        as refunded. The queryset is write-scoped for POST, so a viewer or a
        participant gets a 404."""
        credit = self.get_object()
        body = RefundCreditSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        data = body.validated_data

        def audit(summary, *, event_status=None, metadata=None):
            kwargs = {"status": event_status} if event_status else {}
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.INVOICE,
                action_type="credit.refund",
                summary=summary,
                target_type="invoices.Credit",
                target=credit,
                target_id=str(credit.pk),
                target_display=credit.credit_number,
                metadata=metadata,
                **kwargs,
            )

        if not request.user.is_admin and credit.zev.disabled_at is not None:
            audit(
                f"Denied refund for {credit.credit_number}: ZEV is disabled.", event_status=AuditEventStatus.DENIED,
            )
            return Response(
                {"error": "This ZEV is disabled. Ask an admin to re-enable it first."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            booked = refund_credit(
                credit, expected_remaining_chf=data["expected_remaining_chf"], expected_refunded_chf=data["expected_refunded_chf"],
                refunded_on=data["refunded_on"], note=data.get("note", ""), user=request.user,
            )
        except Credit.DoesNotExist as exc:
            raise Http404 from exc
        except InvoiceWorkflowError as exc:
            audit(
                f"Denied refund for {credit.credit_number}: {exc.user_message}", event_status=AuditEventStatus.DENIED,
            )
            if isinstance(exc, InvoiceConflict):
                return Response({"code": exc.code, "detail": exc.user_message}, status=status.HTTP_409_CONFLICT)
            return Response({"error": exc.user_message}, status=status.HTTP_400_BAD_REQUEST)
        audit(
            f"Refunded credit note {credit.credit_number}.",
            metadata={"amount_chf": f"{booked['amount']:.2f}", "refunded_on": data["refunded_on"].isoformat()},
        )
        # The workflow wrote behind the prefetch this instance carries.
        getattr(credit, "_prefetched_objects_cache", {}).pop("applications", None)
        return Response(CreditSerializer(credit, context={"request": request}).data)
