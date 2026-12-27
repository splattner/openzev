"""Bank files (camt.054) and the payments in them (SPEC-2026-12-bank-reconciliation-camt054)."""

from functools import partial

from django.db import transaction
from django.db.models import Case, F, OuterRef, Subquery, When
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.permissions import HasZevAccess
from accounts.throttling import ApiKeyRateThrottle, ImportThrottle
from audit.models import AuditActionCategory, AuditEventStatus
from audit.services import build_diff, record_audit_event
from config.api_errors import ApiErrorSerializer
from zev.scoping import ZevScopedQuerySetMixin, assert_zev_not_disabled

from .bank_reconciliation import (
    BankTransactionError,
    assign_transaction,
    dismiss_transaction,
    import_bank_file,
)
from .camt054 import MAX_CAMT_FILE_BYTES, Camt054Error
from .models import BankImport, BankTransaction, Invoice
from .serializers_bank import (
    AssignBankTransactionSerializer,
    BankFileUploadSerializer,
    BankImportResultSerializer,
    BankImportSerializer,
    BankTransactionSerializer,
    DismissBankTransactionSerializer,
)


def _record_booking(request, booking) -> None:
    """The payment as an event of its invoice, like one recorded by hand."""
    amount, number = f"{booking.payment.amount_chf:.2f}", booking.invoice.invoice_number
    if booking.taken_back:
        action_type = "invoice.payment_delete"
        summary = f"Removed a payment of CHF {amount} from invoice {number}: the bank reversed it."
    else:
        action_type = "invoice.payment_record"
        summary = f"Recorded a payment of CHF {amount} for invoice {number} from a bank file."
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.INVOICE,
        action_type=action_type,
        target_type="invoices.Invoice",
        target=booking.invoice,
        target_id=str(booking.invoice.pk),
        target_display=number,
        summary=summary,
        changes=build_diff({"status": booking.before_status}, {"status": booking.invoice.status}, ["status"]),
        metadata={
            "payment_id": str(booking.payment.pk),
            "amount_chf": amount,
            "paid_on": booking.payment.paid_on.isoformat(),
            "bank_transaction_id": str(booking.transaction.pk),
        },
    )


def _record_acceptance(request, bank_import):
    record_audit_event(
        request=request, action_category=AuditActionCategory.IMPORT, action_type="bank_import.accept",
        target_type="invoices.BankImport", target=bank_import, target_id=str(bank_import.pk),
        target_display=bank_import.file_name, summary="Stored a bank file for reconciliation.",
        metadata={"file_sha256": bank_import.file_sha256, "new": bank_import.review_count},
    )


class BankImportViewSet(ZevScopedQuerySetMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """The bank files imported for a ZEV, and the import itself."""

    serializer_class = BankImportSerializer
    permission_classes = [IsAuthenticated, HasZevAccess]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ApiKeyRateThrottle, ImportThrottle]
    zev_lookup = "zev"
    participant_path = None
    scope_parent_path = ("zev",)

    def get_throttles(self):
        # The import budget bounds uploads, not looking at the list.
        return super().get_throttles() if self.action == "create" else [ApiKeyRateThrottle()]

    def get_queryset(self):
        return self.scope_queryset(BankImport.objects.select_related("created_by"))

    @extend_schema(
        request={"multipart/form-data": BankFileUploadSerializer},
        responses={201: BankImportResultSerializer, 400: ApiErrorSerializer},
    )
    def create(self, request):
        """Import one camt.054 file and book the payments whose reference names a sent invoice."""
        body = BankFileUploadSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        self.assert_within_scope(body.validated_data)
        zev, upload = body.validated_data["zev"], body.validated_data["file"]
        try:
            # One byte more than allowed is enough to refuse the file without reading the rest.
            outcome = import_bank_file(
                zev=zev, file_name=upload.name, content=upload.read(MAX_CAMT_FILE_BYTES + 1), user=request.user,
                accepted=partial(_record_acceptance, request), record=partial(_record_booking, request),
            )
        except Camt054Error as exc:
            record_audit_event(
                request=request, zev=zev,
                action_category=AuditActionCategory.IMPORT,
                action_type="bank_import.create",
                target_type="invoices.BankImport",
                target_display=upload.name,
                summary=f"Bank file import failed: {exc.detail}",
                status=AuditEventStatus.FAILED,
                metadata={"code": exc.code},
            )
            return Response(
                {"code": exc.code, "detail": exc.detail, "params": exc.params}, status=status.HTTP_400_BAD_REQUEST,
            )

        bank_import = outcome.bank_import
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.IMPORT,
            action_type="bank_import.create",
            target_type="invoices.BankImport",
            target=bank_import,
            target_id=str(bank_import.pk),
            target_display=bank_import.file_name,
            summary=f"Imported a bank file: {bank_import.booked_count} payments booked, "
                    f"{bank_import.review_count} to check.",
            metadata={
                "file_sha256": bank_import.file_sha256,
                "booked": bank_import.booked_count, "review": bank_import.review_count,
                "reversed": bank_import.reversed_count, "duplicates": bank_import.duplicate_count,
                "skipped": bank_import.skipped_count,
            },
        )
        bank_import.other_zevs = outcome.other_zevs
        return Response(BankImportResultSerializer(bank_import).data, status=status.HTTP_201_CREATED)


_ORDERING = ("payer", "-payer", "amount", "-amount")


class BankTransactionViewSet(ZevScopedQuerySetMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """The payments of the imported bank files, and the decisions on those left open."""

    serializer_class = BankTransactionSerializer
    permission_classes = [IsAuthenticated, HasZevAccess]
    zev_lookup = "zev"
    participant_path = None

    def get_queryset(self):
        named = Invoice.objects.filter(
            zev_id=OuterRef("zev_id"), payment_reference=OuterRef("reference"),
        ).exclude(payment_reference="").order_by()
        return self.scope_queryset(
            BankTransaction.with_usage().exclude(foreign_copy=True, payments__isnull=True)
            .annotate(invoice_number=Subquery(named.values("invoice_number")[:1]))
            .select_related("zev", "resolved_by").prefetch_related("payments__invoice")
        )

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        raw_status = self.request.query_params.get("status")
        if self.action == "list" and raw_status:
            if raw_status not in BankTransaction.Status.values:
                raise ValidationError({"status": [f"Must be one of: {', '.join(BankTransaction.Status.values)}."]})
            queryset = queryset.filter(status=raw_status)
        ordering = self.request.query_params.get("ordering")
        if self.action == "list" and ordering:
            if ordering not in _ORDERING:
                raise ValidationError({"ordering": ["Unknown payment order."]})
            field = "debtor_name"
            if ordering.endswith("amount"):
                field = "signed_amount"
                queryset = queryset.annotate(signed_amount=Case(
                    When(is_reversal=True, then=-F("amount")), default=F("amount"),
                ))
            return queryset.order_by(f"-{field}" if ordering.startswith("-") else field, "pk")
        return queryset

    @extend_schema(parameters=[
        OpenApiParameter("status", enum=BankTransaction.Status.values),
        OpenApiParameter("ordering", enum=_ORDERING),
    ])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def _respond(self, row):
        return Response(self.get_serializer(self.get_queryset().get(pk=row.pk)).data)

    def _record(self, request, row, *, action_type, summary, event_status=AuditEventStatus.SUCCESS, metadata=None):
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.INVOICE,
            action_type=action_type,
            target_type="invoices.BankTransaction",
            target=row,
            target_id=str(row.pk),
            target_display=str(row),
            summary=summary,
            status=event_status,
            metadata=metadata,
        )

    def _refuse(self, request, row, exc, *, action_type):
        self._record(
            request, row, action_type=action_type, event_status=AuditEventStatus.DENIED,
            summary=f"Denied a change to a bank payment: {exc.detail}", metadata={"code": exc.code},
        )
        return Response({"code": exc.code, "detail": exc.detail}, status=status.HTTP_409_CONFLICT)

    @extend_schema(
        request=AssignBankTransactionSerializer,
        responses={200: BankTransactionSerializer, 409: ApiErrorSerializer},
    )
    @action(detail=True, methods=["post"], url_path="assign")
    @transaction.atomic
    def assign(self, request, pk=None):
        """Book an open payment, or part of it, on an invoice of the same ZEV."""
        row = self.get_object()
        assert_zev_not_disabled(request.user, row.zev)
        body = AssignBankTransactionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        invoice = get_object_or_404(
            Invoice.objects.select_related("zev", "participant__party"),
            pk=body.validated_data["invoice"], zev_id=row.zev_id,
        )
        try:
            booking = assign_transaction(
                row, invoice, amount=body.validated_data.get("amount_chf"), user=request.user,
                expected_remaining=body.validated_data.get("expected_remaining"),
            )
        except BankTransactionError as exc:
            return self._refuse(request, row, exc, action_type="bank_transaction.assign")
        _record_booking(request, booking)
        return self._respond(row)

    @extend_schema(
        request=DismissBankTransactionSerializer,
        responses={200: BankTransactionSerializer, 409: ApiErrorSerializer},
    )
    @action(detail=True, methods=["post"], url_path="dismiss")
    @transaction.atomic
    def dismiss(self, request, pk=None):
        """Close an open payment without booking it and delete the payer's name and text."""
        row = self.get_object()
        assert_zev_not_disabled(request.user, row.zev)
        body = DismissBankTransactionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        try:
            dismiss_transaction(row, user=request.user, **body.validated_data)
        except BankTransactionError as exc:
            return self._refuse(request, row, exc, action_type="bank_transaction.dismiss")
        self._record(
            request, row, action_type="bank_transaction.dismiss",
            summary=f"Dismissed a bank payment of {row.currency} {row.amount:.2f}.",
        )
        return self._respond(row)
