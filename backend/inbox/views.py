"""Participant inbox and manager outbox (SPEC-2026-11-participant-document-inbox §5.1)."""

import uuid

from django.db import transaction
from django.db.models import Count, OuterRef, Q, Subquery
from django.db.models.functions import Coalesce
from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema, extend_schema_view, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.throttling import InboxUploadThrottle
from allocation.errors import AllocationError
from config.api_errors import ApiErrorSerializer
from config.http import sanitize_filename
from config.pagination import ContractPageNumberPagination
from config.query_params import parse_optional_uuid
from invoices.models import ContractIssue, InvoiceReadingImpact
from metering.analysis_inputs import analysis_error
from notifications import producers as notification_producers
from zev.access import can_manage, refresh_write_access
from zev.models import Participant, Zev
from zev.scoping import ZevScopedQuerySetMixin, assert_zev_not_disabled

from .emails import queue_document_emails
from .models import DeliveredDocument, DocumentKind
from . import issuing
from .schema import DocumentSchema
from .serializers import (
    DeliveredDocumentSerializer,
    DeliverContractSerializer,
    DeliveryResultSerializer,
    IssueSerializer,
    IssueTariffOverviewSerializer,
    IssueYearSerializer,
    UploadDocumentSerializer,
    UploadErrorSerializer,
)
from .services import deliver, discard_file, store_file
from .services import withdraw as withdraw_document
from .uploads import validated_upload

_TRUE = {"1", "true", "yes"}
ZEV_FILTER = OpenApiParameter("zev_id", OpenApiTypes.UUID, description="Filter results to one ZEV.")
CREATED_DELIVERY = OpenApiResponse(DeliveryResultSerializer, description="Delivery created.")


def manageable_zev(request, zev_id) -> Zev:
    """The ZEV the caller may write to, else 404: the same answer for "no such ZEV" and
    "not yours", so ids cannot be probed. A disabled ZEV refuses everyone but an admin."""
    zev = Zev.objects.filter(pk=zev_id).first()
    if zev is None or not can_manage(request.user, zev):
        raise NotFound()
    assert_zev_not_disabled(request.user, zev)
    return zev


def delivery_response(
    delivery: issuing.Delivery, context, *, notify=False, created_status=status.HTTP_201_CREATED
):
    """Notify new recipients and queue email only when `notify` is true."""
    notification_producers.notify_documents_delivered(delivery.fresh)
    emailed, without_email, unconfirmed, skipped = queue_document_emails(delivery.fresh) if notify else (0, 0, [], [])
    payload = {
        "batch_id": delivery.batch_id,
        "delivered": delivery.created,
        "without_account": delivery.without_account,
        "emailed": emailed,
        "without_email": without_email,
        "email_queue_unconfirmed": unconfirmed,
        "email_queue_skipped": skipped,
        "documents": delivery.documents,
    }
    return Response(
        DeliveryResultSerializer(payload, context=context).data,
        status=created_status if delivery.created else status.HTTP_200_OK,
    )


def _participants_of(zev, ids, field="participant_ids"):
    """The named participants, which must all belong to ``zev``."""
    rows = list(Participant.objects.filter(zev=zev, pk__in=ids, anonymized_at__isnull=True).select_related("zev", "user"))
    if len(rows) != len(set(ids)):
        raise ValidationError({field: ["Every participant must belong to this ZEV."]})
    return rows


@extend_schema_view(
    list=extend_schema(
        description="List documents delivered to you or visible through your ZEV grants.",
        parameters=[
            OpenApiParameter(
                "kind", str, many=True, enum=DocumentKind.values,
                description="Repeatable. Also accepts comma-separated values.",
            ),
            OpenApiParameter("participant_id", OpenApiTypes.UUID),
            ZEV_FILTER,
            OpenApiParameter("year", int, description="Period start year, or delivery year if there is no period."),
            OpenApiParameter("include_superseded", bool, default=True),
            OpenApiParameter("include_withdrawn", bool, default=False, description="Only for management access."),
        ],
    ),
    retrieve=extend_schema(
        parameters=[ZEV_FILTER],
        description="Invoice and credit figures reflect the current balance. The delivered PDF stays unchanged.",
    ),
)
class DocumentViewSet(
    ZevScopedQuerySetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    # Let OpenAPI infer the ID from the model without calling the request-scoped get_queryset.
    queryset = DeliveredDocument.objects.none()
    schema = DocumentSchema()
    serializer_class = DeliveredDocumentSerializer
    pagination_class = ContractPageNumberPagination
    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
    zev_lookup = "zev"
    participant_path = "participant"
    # Delivery history follows the participant row after membership ends or the ZEV is disabled.
    participant_access_survives_end = True
    participant_survives_disabled_zev = True
    # A participant never sees a withdrawn document; grants and admins do.
    participant_visible = Q(withdrawn_at__isnull=True)

    def get_throttles(self):
        throttles = super().get_throttles()
        if self.action == "create":
            throttles.append(InboxUploadThrottle())
        return throttles

    def get_queryset(self):
        queryset = DeliveredDocument.objects.select_related(
            "zev", "participant__party", "invoice", "delivered_by"
        )
        if getattr(self, "action", None) in ("list", "retrieve"):
            # The figures an invoice row shows (``invoice_figures``) are read live.
            open_impacts = (
                InvoiceReadingImpact.objects.filter(invoice_id=OuterRef("invoice_id"), resolved_at__isnull=True)
                .order_by().values("invoice_id").annotate(total=Count("pk")).values("total")
            )
            queryset = queryset.prefetch_related("invoice__payments").annotate(
                open_data_impacts=Coalesce(Subquery(open_impacts), 0)
            )
        return self.filter_documents(self.scope_queryset(queryset))

    def filter_documents(self, queryset):
        """Narrow-only filters; they never widen what ``scope_queryset`` allows."""
        if getattr(self, "action", None) != "list":
            return queryset
        params = self.request.query_params
        kinds = [value for raw in params.getlist("kind") for value in raw.split(",") if value]
        if kinds:
            unknown = [kind for kind in kinds if kind not in DocumentKind.values]
            if unknown:
                raise ValidationError({"kind": [f"Unknown kind(s): {', '.join(unknown)}."]})
            queryset = queryset.filter(kind__in=kinds)
        if participant_id := parse_optional_uuid(params.get("participant_id"), "participant_id"):
            queryset = queryset.filter(participant_id=participant_id)
        if year := params.get("year"):
            if not year.isdigit():
                raise ValidationError({"year": ["Must be a year."]})
            queryset = queryset.filter(
                Q(period_start__year=int(year)) | Q(period_start__isnull=True, delivered_at__year=int(year))
            )
        if params.get("include_superseded", "true").lower() not in _TRUE:
            queryset = queryset.filter(superseded_at__isnull=True)
        if params.get("include_withdrawn", "").lower() not in _TRUE:
            queryset = queryset.filter(withdrawn_at__isnull=True)
        return queryset

    @extend_schema(
        request={"multipart/form-data": UploadDocumentSerializer},
        responses={201: CREATED_DELIVERY, 400: UploadErrorSerializer, 429: ApiErrorSerializer, 503: ApiErrorSerializer},
    )
    def create(self, request, *args, **kwargs):
        """Deliver one operator document to the whole ZEV or to chosen participants.

        Recipients are fixed at delivery.
        """
        serializer = UploadDocumentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        manageable_zev(request, data["zev"])
        upload = data["file"]
        body = validated_upload(upload, zev_id=data["zev"])
        # Validation can take several seconds. Recheck grants and resolve the
        # audience afterwards, without holding database locks while parsing.
        refresh_write_access(request.user)
        zev = manageable_zev(request, data["zev"])
        if data["audience"] == "selected":
            participants = _participants_of(zev, data["participant_ids"])
        else:
            participants = list(issuing.current_participants(zev))
            if not participants:
                raise ValidationError({"audience": ["This ZEV has no participants to deliver to."]})
        participants = issuing.one_per_person(participants)
        stored = store_file(zev, body, upload.name)
        batch_id = uuid.uuid4()
        try:
            with transaction.atomic():
                results = [
                    deliver(
                        participant=participant, kind=DocumentKind.OPERATOR, title=data["title"],
                        stored=stored, file_name=stored.file_name,
                        delivered_by=request.user, batch_id=batch_id,
                    )
                    for participant in participants
                ]
        except BaseException:
            discard_file(stored.name)
            raise
        delivery = issuing.delivery_of(batch_id, results)
        return delivery_response(delivery, self.get_serializer_context(), notify=data["notify"])

    @extend_schema(
        parameters=[ZEV_FILTER],
        request=None,
        responses={200: DeliveredDocumentSerializer},
    )
    @action(detail=True, methods=["post"], url_path="withdraw")
    def withdraw(self, request, pk=None):
        """Withdraw an operator document without deleting its record or PDF."""
        document = self.get_object()
        if not can_manage(request.user, document.zev):
            raise NotFound()
        assert_zev_not_disabled(request.user, document.zev)
        if document.kind != DocumentKind.OPERATOR:
            raise ValidationError({"detail": "Only operator documents can be withdrawn; corrections are issued again."})
        withdraw_document(document, request.user)
        return Response(self.get_serializer(document).data)

    @extend_schema(
        parameters=[
            ZEV_FILTER,
            OpenApiParameter("Content-Disposition", str, OpenApiParameter.HEADER, response=[200], required=True),
            OpenApiParameter("Cache-Control", str, OpenApiParameter.HEADER, response=[200], required=True),
            OpenApiParameter("X-Content-Type-Options", str, OpenApiParameter.HEADER, response=[200], required=True),
        ],
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    @action(detail=True, methods=["get"], url_path="file")
    def file(self, request, pk=None):
        """Download the delivered PDF."""
        document = self.get_object()
        response = FileResponse(
            document.open_file(),
            content_type=document.content_type,
            as_attachment=True,
            filename=sanitize_filename(document.file_name or f"{document.title}.pdf"),
        )
        # A delivered document is personal: never cached, never sniffed into something else.
        response["X-Content-Type-Options"] = "nosniff"
        response["Cache-Control"] = "private, no-store"
        return response

    @extend_schema(
        request=DeliverContractSerializer,
        responses={
            200: OpenApiResponse(DeliveryResultSerializer, description="Existing delivery returned."),
            201: CREATED_DELIVERY,
            409: OpenApiResponse(
                inline_serializer("StaleContract", {"detail": serializers.CharField()}),
                description="The requested contract version is outdated.",
            ),
        },
    )
    @action(detail=False, methods=["post"], url_path="deliver-contract")
    def deliver_contract(self, request):
        """Deliver the participant's latest issued contract. A stale version returns 409."""
        # A preview also creates a ContractIssue. Only an explicit delivery may reach the participant.
        serializer = DeliverContractSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        issues = ContractIssue.objects.select_related("zev", "participant__party", "participant__zev")
        if "participant" in serializer.validated_data:
            # The participant's latest issued version: what a manager sees as "the contract".
            issue = (
                issues.filter(participant_id=serializer.validated_data["participant"])
                .order_by("-version")
                .first()
            )
        else:
            issue = issues.filter(pk=serializer.validated_data["contract_issue"]).first()
        # The same answer for "no such issue", "no contract issued yet" and "not yours", so ids cannot be probed.
        if issue is None or issue.zev is None or not can_manage(request.user, issue.zev):
            raise NotFound()
        participant = issue.participant
        if participant is None:
            raise ValidationError({"contract_issue": ["This contract's participant no longer exists."]})
        if participant.anonymized_at:
            raise ValidationError({"contract_issue": ["This participant has been anonymised."]})
        assert_zev_not_disabled(request.user, issue.zev)
        latest = ContractIssue.objects.filter(participant=participant).order_by("-version").first()
        if latest is not None and latest.pk != issue.pk:
            return Response(
                {"detail": f"Version {issue.version} is outdated: the latest contract is version {latest.version}."},
                status=status.HTTP_409_CONFLICT,
            )
        batch_id = uuid.uuid4()
        document, created = deliver(
            participant=participant,
            kind=DocumentKind.CONTRACT,
            title=issue.document_number,
            document_number=issue.document_number,
            contract_issue=issue,
            delivered_by=request.user,
            batch_id=batch_id,
        )
        delivery = issuing.delivery_of(document.batch_id or batch_id, [(document, created)])
        return delivery_response(delivery, self.get_serializer_context(), notify=serializer.validated_data["notify"])


class IssueView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = IssueSerializer

    @extend_schema(responses={201: CREATED_DELIVERY})
    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        zev = manageable_zev(request, data["zev"])
        delivery = self.issue(zev, data, request.user)
        return delivery_response(delivery, {"request": request}, notify=data["notify"])

    def audience(self, zev, data, eligible: set):
        """The named participants, or every eligible one; always limited to the eligible."""
        if "participant_ids" in data:
            participants = _participants_of(zev, data["participant_ids"])
            ineligible = [p for p in participants if p.pk not in eligible]
            if ineligible:
                raise ValidationError({"participant_ids": ["Some participants have nothing to report for this year."]})
        else:
            participants = list(
                Participant.objects.filter(zev=zev, pk__in=eligible, anonymized_at__isnull=True).select_related("zev", "user")
            )
        if not participants:
            raise ValidationError({"detail": "No participant has anything to report for this year."})
        return participants


class IssueAnnualStatementView(IssueView):
    """Issue annual statements for the selected year."""

    serializer_class = IssueYearSerializer

    @extend_schema(responses={201: CREATED_DELIVERY, 422: ApiErrorSerializer})
    def post(self, request):
        try:
            return super().post(request)
        except AllocationError as exc:
            return Response(analysis_error(exc), status=status.HTTP_422_UNPROCESSABLE_ENTITY)

    def issue(self, zev, data, user):
        year = data["year"]
        participants = self.audience(zev, data, issuing.statement_participant_ids(zev, year))
        return issuing.issue_annual_statements(zev, participants, year, user)


class IssueFinancialSummaryView(IssueView):
    """Issue financial summaries for the selected year."""

    serializer_class = IssueYearSerializer

    def issue(self, zev, data, user):
        year = data["year"]
        participants = self.audience(zev, data, issuing.summary_participant_ids(zev, year))
        return issuing.issue_financial_summaries(zev, participants, year, user)


class IssueTariffOverviewView(IssueView):
    """Issue the tariff overview valid on a date to current participants or to the specified recipients."""

    serializer_class = IssueTariffOverviewSerializer

    def issue(self, zev, data, user):
        participants = list(issuing.current_participants(zev))
        if "participant_ids" in data:
            participants = _participants_of(zev, data["participant_ids"])
        if not participants:
            raise ValidationError({"detail": "This ZEV has no participants to deliver to."})
        return issuing.issue_tariff_overview(
            zev, issuing.one_per_person(participants), user, as_of=data.get("as_of"),
        )
