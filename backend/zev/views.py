import logging
import tempfile

from django.conf import settings as django_settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, Exists, OuterRef, Prefetch, ProtectedError, Q, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.http import FileResponse, Http404, HttpResponse
from config.api_errors import ApiErrorSerializer
from config.http import content_disposition, sanitize_filename
from config.query_params import parse_optional_uuid
from django.utils import timezone as dj_timezone
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view, inline_serializer
from config.ui_notices import UiNotice, notice_data
from accounts import reauth
from accounts.emails import request_language
from accounts.permissions import IsAdmin
from accounts.throttling import ApiKeyRateThrottle, ImportThrottle, TransferArchiveThrottle
from accounts.models import AppSettings, FeatureFlag, User
from allocation.validity import period_window
from metering.models import MeterOperatingDay, MeterReading, QuarantinedReading, SupplementaryReading, SupplementarySource
from . import access, onboarding, participant_import
from .locks import lock_billing_inputs, lock_meter_identities, lock_participant_links, lock_zev_key_share
from .models import MANAGING_ROLES, Building, PvPlane, Zev, Participant, Party, PartyRole, MeteringPoint, MeteringPointAssignment, ZevPartyRole
from .buildings import ensure_initial_building
from .geocoding import footprint_centroid, geocode_building_footprint
from .parties import assign_role, end_role, lock_role_assignment, lock_role_end, participant_sort_name, set_landowner_building
from .purge import ZevPurgeError, purge_zev
from .retention import REFUSALS, anonymize_locked, resolve_anonymization_blockers, with_retention
from .scoping import ZevScopedQuerySetMixin
from .serializers import (
    PvPlaneSerializer,
    django_validation_error,
    GridOperatorListSerializer,
    GridOperatorSuggestionSerializer,
    ZevSerializer,
    ZevDetailSerializer,
    ZevCreateWithOwnerSerializer,
    SelfSetupOwnerAddressSerializer,
    ParticipantHistorySerializer,
    ParticipantSerializer,
    PartySerializer,
    BuildingSerializer,
    ZevPartyRoleAssignSerializer,
    ZevPartyRoleBuildingSerializer,
    ZevPartyRoleEndSerializer,
    ZevPartyRoleSerializer,
    MeteringPointSerializer,
    MeteringPointReadingsDeleteSerializer,
    MeteringPointAssignmentSerializer,
)
from .permissions import (
    BaseZevScopedPermission,
    MeteringPointAssignmentPermission,
    MeteringPointPermission,
    ZevDisablePermission,
    ZevManagementPermission,
)
from .grid_operators import load_grid_operators, grid_operators_for_postal_code
from .iban import IBAN_ADDRESS_REQUIRED_MESSAGE, has_required_iban_address
from .services import (
    LinkRefused,
    OnboardingDeliveryError,
    create_zev_for_existing_owner,
    get_participant_onboarding_link,
    lock_participant_account,
    send_participant_onboarding_link,
)
from .transfer import (
    SECTION_DEPENDENCIES,
    SECTIONS,
    ArchiveError,
    ArchiveLimitExceeded,
    ImportFailed,
    InvoiceEvidenceRestricted,
    archive_filename,
    build_archive,
    import_archive,
    inspect_archive,
)
from audit.models import AuditActionCategory, AuditEventStatus
from audit.mixins import AuditedCreateDestroyMixin, AuditedUpdateMixin
from audit.services import record_audit_event

logger = logging.getLogger(__name__)

ARCHIVE_REQUIRED = UiNotice("A ZIP archive is required.", "archive_required")


def _archive_payload(exc_or_notice):
    return {"detail": str(exc_or_notice), "diagnostic": notice_data(exc_or_notice)}


def _archive_error(exc_or_notice):
    return Response(_archive_payload(exc_or_notice), status=status.HTTP_400_BAD_REQUEST)


@extend_schema_view(
    update=extend_schema(responses={200: ZevSerializer, 400: ApiErrorSerializer}),
    partial_update=extend_schema(responses={200: ZevSerializer, 400: ApiErrorSerializer}),
)
class ZevViewSet(ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, ZevManagementPermission]
    zev_lookup = ""
    # A participant link must never expose bank details or settings (#761).
    participant_path = None
    # Deletion requires a disabled ZEV, name confirmation and ordered cleanup
    # of protected rows. Only purge handles all three.
    http_method_names = [name for name in viewsets.ModelViewSet.http_method_names if name != "delete"]

    def get_permissions(self):
        if self.action == "self_setup":
            return [IsAuthenticated()]
        # Managers may disable a ZEV even though POST normally requires an admin.
        if self.action == "disable":
            return [IsAuthenticated(), ZevDisablePermission()]
        if self.action == "enable":
            return [IsAuthenticated(), IsAdmin()]
        if self.action == "purge":
            return [IsAuthenticated(), IsAdmin()]
        return super().get_permissions()

    def get_queryset(self):
        issuer_roles = Prefetch(
            "party_roles",
            queryset=ZevPartyRole.objects.filter(role=PartyRole.ISSUER).select_related("party"),
            to_attr="issuer_roles",
        )
        queryset = Zev.objects.prefetch_related(issuer_roles)
        if self.action == "retrieve":
            queryset = queryset.prefetch_related(Prefetch("participants", queryset=participant_queryset(for_list=True)))
        return self.scope_queryset(queryset)

    def get_serializer_class(self):
        if self.action == "create_with_owner":
            return ZevCreateWithOwnerSerializer
        if self.action == "retrieve":
            return ZevDetailSerializer
        return ZevSerializer

    def create(self, request, *args, **kwargs):
        if not request.user.is_admin:
            return Response({"detail": "Only admins can create a new ZEV."}, status=status.HTTP_403_FORBIDDEN)
        return super().create(request, *args, **kwargs)

    def perform_create(self, serializer):
        with transaction.atomic():
            zev = serializer.save()
            ensure_initial_building(zev)

    @action(detail=False, methods=["post"], url_path="create-with-owner")
    def create_with_owner(self, request):
        if not request.user.is_admin:
            return Response({"detail": "Only admins can create a new ZEV."}, status=status.HTTP_403_FORBIDDEN)

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            if serializer.validated_data["owner"].get("account") is None:
                # Creating a new owner also returns a temporary password.
                reauth.require_admin(request)
            result = serializer.save()
            if not result["owner"]["existing_account"]:
                record_audit_event(
                    request=request, action_category=AuditActionCategory.AUTH, action_type="user.create",
                    target_type="accounts.User", target_id=str(result["owner"]["id"]),
                    summary="Created an account for a new community owner.",
                    metadata={"zev_id": result["zev"]["id"]},
                )
        if result["owner"]["existing_account"]:
            self._record_audit_best_effort(
                request,
                action_category=AuditActionCategory.GOVERNANCE,
                action_type="zev.owner_existing_account",
                target_type="zev.Zev",
                zev=Zev.objects.filter(pk=result["zev"]["id"]).first(),
                target_id=result["zev"]["id"],
                target_display=result["zev"]["name"],
                summary=(
                    f"Created ZEV {result['zev']['name']} with the existing account "
                    f"{result['owner']['username']} as its owner."
                ),
                metadata={"owner_user_id": result["owner"]["id"]},
                status=AuditEventStatus.SUCCESS,
            )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["post"], url_path="self-setup")
    def self_setup(self, request):
        """Create a ZEV for the authenticated self-registered zev_owner."""
        user = request.user
        # Self-registration grants this; it is not a role (#761).
        if not (user.is_admin or user.may_create_zev):
            return Response({"detail": "This account cannot create a ZEV."}, status=status.HTTP_403_FORBIDDEN)
        # Allow a replacement once the last managed community is disabled.
        if Zev.objects.filter(pk__in=access.managed_zev_ids(user), disabled_at__isnull=True).exists():
            return Response({"detail": "You already have a ZEV."}, status=status.HTTP_400_BAD_REQUEST)

        address_fields = (
            "address_line1",
            "address_line2",
            "postal_code",
            "city",
        )
        zev_payload = {
            key: value for key, value in request.data.items()
            if key not in {f"owner_{field}" for field in address_fields}
        }
        owner_address_serializer = SelfSetupOwnerAddressSerializer(data={
            field: request.data.get(f"owner_{field}", "")
            for field in address_fields
        })
        owner_address_serializer.is_valid(raise_exception=True)
        participant_data = owner_address_serializer.validated_data
        serializer = ZevSerializer(data=zev_payload, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        zev_data = dict(serializer.validated_data)
        if not has_required_iban_address(
            zev_data.get("bank_iban"),
            address_line1=participant_data["address_line1"],
            postal_code=participant_data["postal_code"],
            city=participant_data["city"],
        ):
            raise serializers.ValidationError({
                "owner_address": IBAN_ADDRESS_REQUIRED_MESSAGE,
            })
        result = create_zev_for_existing_owner(
            owner_user=user,
            zev_data=zev_data,
            participant_data=participant_data,
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="disable")
    def disable(self, request, pk=None):
        """Managers and admins can disable a ZEV without deleting its data."""
        zev = self.get_object()
        if zev.disabled_at is not None:
            return Response({"detail": "This ZEV is already disabled."}, status=status.HTTP_400_BAD_REQUEST)

        reason = (request.data.get("reason") or "").strip()
        zev.disabled_at = dj_timezone.now()
        zev.disabled_by = request.user
        zev.disabled_reason = reason
        zev.save(update_fields=["disabled_at", "disabled_by", "disabled_reason"])

        summary = f"Disabled ZEV {zev.name}."
        if reason:
            summary += f" Reason: {reason}"
        self._record_audit_best_effort(
            request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type="zev.disable",
            target_type="zev.Zev",
            target=zev,
            target_id=str(zev.id),
            target_display=zev.name,
            zev=zev,
            summary=summary,
            metadata={"reason": reason} if reason else {},
        )
        return Response(ZevDetailSerializer(zev, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], url_path="enable")
    def enable(self, request, pk=None):
        """Only admins can re-enable a disabled ZEV."""
        zev = self.get_object()
        if zev.disabled_at is None:
            return Response({"detail": "This ZEV is not disabled."}, status=status.HTTP_400_BAD_REQUEST)

        zev.disabled_at = None
        zev.disabled_by = None
        zev.disabled_reason = ""
        zev.save(update_fields=["disabled_at", "disabled_by", "disabled_reason"])

        self._record_audit_best_effort(
            request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type="zev.enable",
            target_type="zev.Zev",
            target=zev,
            target_id=str(zev.id),
            target_display=zev.name,
            zev=zev,
            summary=f"Enabled ZEV {zev.name}.",
        )
        return Response(ZevDetailSerializer(zev, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], url_path="purge")
    def purge(self, request, pk=None):
        """Permanently delete a disabled ZEV (admin only).

        Supply the exact ZEV name in ``confirm_name``. This action is irreversible
        and takes no automatic backup. See ``zev.purge`` for retained records.
        """
        zev = self.get_object()
        confirm_name = (request.data.get("confirm_name") or "").strip()
        if confirm_name != zev.name:
            return Response(
                {"error": "Type the ZEV's exact name to confirm this irreversible action."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = purge_zev(zev)
        except ZevPurgeError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        self._record_audit_best_effort(
            request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type="zev.purge",
            target_type="zev.Zev",
            target_id=result.zev_id,
            target_display=result.zev_name,
            summary=f"Purged ZEV {result.zev_name}: {result.deleted_counts}.",
            metadata={
                "deleted_counts": result.deleted_counts,
                "media_files_deleted": result.media_files_deleted,
            },
            status=AuditEventStatus.SUCCESS,
        )
        return Response({
            "detail": f"ZEV {result.zev_name} permanently deleted.",
            "deleted_counts": result.deleted_counts,
            "media_files_deleted": result.media_files_deleted,
        })

    # Exports use the read scope of get_object(). Import creates a ZEV
    # and therefore requires an admin.

    @action(detail=False, methods=["get"], url_path="transfer-sections")
    def transfer_sections(self, request):
        """The section list and its dependency graph.

        Served rather than hard-coded in the frontend so the rule that
        assignments need participants lives in exactly one place.
        """
        return Response(
            {
                "sections": [
                    {"name": name, "requires": list(SECTION_DEPENDENCIES[name])}
                    for name in SECTIONS
                ]
            }
        )

    def _record_audit_best_effort(self, request, **kwargs):
        """Record an audit event without failing an already-completed operation.

        On import the ZEV is already committed by the time this runs, on
        export the archive is already built, and on delete the row is already
        gone — an audit failure must not turn a completed operation into an
        error (or, worse for import, into a duplicate when the client retries
        what looked like a failure).
        """
        try:
            record_audit_event(request=request, **kwargs)
        except Exception:  # noqa: BLE001 - the audit is a log line, not the operation
            logger.exception("Failed to record audit event")

    @action(detail=True, methods=["get"], url_path="export")
    def export_archive(self, request, pk=None):
        """Download the ZEV as a transfer archive."""
        zev = self.get_object()
        sections = self._parse_sections(request.query_params.getlist("sections"))

        # Spool small archives in memory and let large ones spill to disk.
        buffer = tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024)
        try:
            manifest = build_archive(
                zev,
                sections,
                buffer,
                user=request.user,
                instance_name=getattr(django_settings, "INSTANCE_NAME", ""),
            )
        except ValueError as exc:
            buffer.close()
            self._record_audit_best_effort(
                request,
                action_category=AuditActionCategory.GOVERNANCE,
                action_type="zev.export",
                target_type="zev.Zev",
                target=zev,
                target_id=str(zev.id),
                target_display=zev.name,
                zev=zev,
                summary=f"ZEV export failed for {zev.name}: {exc}",
                status=AuditEventStatus.FAILED,
            )
            if isinstance(exc, ArchiveLimitExceeded):
                return Response({"code": "archive_limit", "detail": str(exc)}, status=400)
            if isinstance(exc, InvoiceEvidenceRestricted):
                return Response({"code": "omit_invoice_evidence"}, status=403)
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        buffer.seek(0)
        self._record_audit_best_effort(
            request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type="zev.export",
            target_type="zev.Zev",
            target=zev,
            target_id=str(zev.id),
            target_display=zev.name,
            zev=zev,
            # An export is a personal-data extract — names, addresses, emails
            # and consumption profiles in one file — so the event records
            # exactly which sections left the instance.
            summary=f"Exported ZEV {zev.name} ({', '.join(manifest['sections'])}).",
            metadata={"sections": manifest["sections"], "counts": manifest["counts"]},
        )

        response = FileResponse(
            buffer,
            content_type="application/zip",
            as_attachment=True,
            filename=sanitize_filename(archive_filename(zev, today=dj_timezone.localdate())),
        )
        return response

    @action(
        detail=False,
        methods=["post"],
        url_path="inspect-archive",
        parser_classes=[MultiPartParser, FormParser],
        throttle_classes=[ApiKeyRateThrottle, TransferArchiveThrottle],
    )
    def inspect_archive_action(self, request):
        """Read an archive's manifest without importing anything."""
        upload = request.FILES.get("file")
        if upload is None:
            return _archive_error(ARCHIVE_REQUIRED)
        try:
            manifest = inspect_archive(upload)
        except (ArchiveError, ValueError) as exc:
            return _archive_error(exc)
        return Response(manifest)

    @action(
        detail=False,
        methods=["post"],
        url_path="import-archive",
        parser_classes=[MultiPartParser, FormParser],
        throttle_classes=[ApiKeyRateThrottle, TransferArchiveThrottle],
    )
    def import_archive_action(self, request):
        """Create a new ZEV from an uploaded transfer archive.

        Never touches an existing ZEV: the import is not idempotent, so running
        it twice yields two communities rather than merging into one.
        """
        upload = request.FILES.get("file")
        if upload is None:
            return _archive_error(ARCHIVE_REQUIRED)

        sections = self._parse_sections(request.data.getlist("sections"))
        name_override = (request.data.get("name") or "").strip()

        def _failed(summary, payload, http_status=status.HTTP_400_BAD_REQUEST):
            self._record_audit_best_effort(
                request,
                action_category=AuditActionCategory.IMPORT,
                action_type="zev.import",
                target_type="zev.Zev",
                target_display=name_override or upload.name,
                summary=summary,
                status=AuditEventStatus.FAILED,
                metadata={"filename": upload.name},
            )
            return Response(payload, status=http_status)

        try:
            result = import_archive(
                upload,
                owner=request.user,
                sections=sections,
                name_override=name_override,
            )
        except ImportFailed as failure:
            return _failed(
                f"ZEV import failed: {failure.summary}",
                {
                    "detail": failure.summary,
                    "errors": failure.errors,
                    "total_errors": failure.total_errors,
                },
            )
        except (ArchiveError, ValueError) as exc:
            return _failed(f"ZEV import failed: {exc}", _archive_payload(exc))

        self._record_audit_best_effort(
            request,
            action_category=AuditActionCategory.IMPORT,
            action_type="zev.import",
            target_type="zev.Zev",
            target_id=result["zev_id"],
            target_display=result["zev_name"],
            zev=Zev.objects.filter(pk=result["zev_id"]).first(),
            summary=f"Imported ZEV {result['zev_name']} ({', '.join(result['sections'])}).",
            metadata={
                "filename": upload.name,
                "sections": result["sections"],
                "counts": result["counts"],
            },
        )
        return Response(result, status=status.HTTP_201_CREATED)

    @staticmethod
    def _parse_sections(raw):
        """Repeated form fields and/or comma-separated values -> a list, or None for all."""
        if raw is None:
            return None
        if not isinstance(raw, (list, tuple)):
            raw = [raw]
        names = []
        for item in raw:
            if item is None:
                continue
            names.extend(part.strip() for part in str(item).split(","))
        names = [name for name in names if name]
        return names or None


def metering_points_with_stats():
    """Metering points with what ``MeteringPointSerializer`` reports per meter, each figure on an index."""
    def rows(model):
        return model.objects.filter(metering_point_id=OuterRef("pk")).order_by()

    def count(model):
        return Coalesce(Subquery(rows(model).values("metering_point_id").annotate(n=Count("*")).values("n")), 0)

    timestamps = rows(MeterReading).values("timestamp")
    return MeteringPoint.objects.select_related("zev", "building").prefetch_related(
        "supplementary_sources__participant"
    ).annotate(
        reading_count=count(MeterReading),
        assignment_count=count(MeteringPointAssignment),
        first_reading_at=Subquery(timestamps.order_by("timestamp")[:1]),
        last_reading_at=Subquery(timestamps.order_by("-timestamp")[:1]),
    ).annotate(
        # A first reading stands in for EXISTS on readings, which Postgres plans as a sequential scan.
        history_protected=Q(first_reading_at__isnull=False) | Exists(rows(QuarantinedReading))
        | Exists(rows(SupplementaryReading)) | Exists(rows(SupplementarySource)) | Exists(rows(MeterOperatingDay)),
    )


def participant_queryset(*, for_list):
    queryset = Participant.objects.select_related("user").prefetch_related(
        Prefetch("metering_point_assignments", MeteringPointAssignment.objects.order_by("metering_point__meter_id")),
        Prefetch("metering_point_assignments__metering_point", queryset=metering_points_with_stats()),
        "party__roles",
    )
    if for_list:
        # Detail actions can mint or revoke links before serializing the response.
        return with_retention(queryset).prefetch_related("onboarding_tokens")
    return queryset


class ParticipantViewSet(AuditedCreateDestroyMixin, AuditedUpdateMixin, ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    serializer_class = ParticipantSerializer
    permission_classes = [IsAuthenticated, BaseZevScopedPermission]
    zev_lookup = "zev"
    participant_path = ""
    scope_parent_path = ("zev",)

    audit_action_category = AuditActionCategory.PARTICIPANT
    audit_action_type = "participant.update"
    audit_target_type = "zev.Participant"
    audit_target_label = "participant"

    def get_audit_target_display(self, instance):
        return instance.full_name

    def get_queryset(self):
        if self.action in {"history", "contract_version"}:
            return self.scope_queryset(Participant.objects.select_related("zev"))
        return self.scope_queryset(participant_queryset(for_list=self.action == "list"))

    def get_audit_create_summary(self, instance):
        return f"Created participant {instance.full_name}."

    def get_audit_destroy_summary(self, instance):
        return f"Deleted participant {instance.full_name}."

    def get_audit_create_metadata(self, instance):
        return {"zev_id": str(instance.zev_id)}

    def get_audit_destroy_metadata(self, instance):
        return {"zev_id": str(instance.zev_id)}

    @extend_schema(
        parameters=[OpenApiParameter("zev_id", type={"type": "string", "format": "uuid"}, required=True)],
        request=participant_import.ParticipantCsvUpload,
        responses={200: participant_import.ParticipantCsvPreview, 400: ApiErrorSerializer, 403: ApiErrorSerializer},
    )
    @action(
        detail=False, methods=["post"], url_path="import-preview", parser_classes=[MultiPartParser],
        throttle_classes=[ApiKeyRateThrottle, ImportThrottle],
    )
    def import_preview(self, request):
        """Check a participant CSV without creating parties or accounts."""
        return Response(participant_import.preview(request))

    @extend_schema(
        parameters=[OpenApiParameter("zev_id", type={"type": "string", "format": "uuid"}, required=True)],
        request=participant_import.ParticipantCsvConfirmation,
        responses={
            201: participant_import.ParticipantCsvResult, 400: ApiErrorSerializer, 403: ApiErrorSerializer,
            409: ApiErrorSerializer,
        },
    )
    @action(
        detail=False, methods=["post"], url_path="import-confirm", parser_classes=[MultiPartParser],
        throttle_classes=[ApiKeyRateThrottle, ImportThrottle],
    )
    def import_confirm(self, request):
        """Create every participant from the verified preview in one transaction."""
        return Response(participant_import.confirm(request, self.perform_create), status=status.HTTP_201_CREATED)

    def destroy(self, request, *args, **kwargs):
        return self._remove(request, anonymize=False)

    @extend_schema(
        request=inline_serializer("AnonymizeParticipant", fields={"confirm_name": serializers.CharField()}),
        responses={200: inline_serializer("ParticipantAnonymization", fields={
            "id": serializers.UUIDField(),
            "anonymized_at": serializers.DateTimeField(),
            "shared_party_preserved": serializers.BooleanField(),
            "account_unlinked": serializers.BooleanField(),
            "onboarding_links_revoked": serializers.IntegerField(),
            "invoice_links_revoked": serializers.IntegerField(),
            "participant_exports_revoked": serializers.IntegerField(),
            "sources_disconnected": serializers.IntegerField(),
            "retained": serializers.CharField(),
        })},
    )
    @action(detail=True, methods=["post"])
    def anonymize(self, request, pk=None):
        """Remove an ended membership's contact details and revoke its access."""
        return self._remove(request, anonymize=True)

    def _remove(self, request, *, anonymize):
        participant = self.get_object()

        def refuse(code):
            return Response({"code": code, "detail": REFUSALS[code]}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # The issuer's or representative's participant may carry the ZEV's only manager.
            with access.keeping_a_manager(participant.zev_id):
                lock_participant_account(participant, for_retention=True)
                if anonymize:
                    # Payment corrections can reopen an invoice. Recheck status
                    # in a fresh statement after any in-flight correction finishes.
                    list(participant.invoices.select_for_update().order_by("pk").values_list("pk", flat=True))
                participant = with_retention(Participant.objects.all()).get(pk=participant.pk, zev_id=participant.zev_id)
                access.refresh_write_access(request.user, participant.zev)
                self.check_object_permissions(request, participant)
                if not anonymize:
                    if participant.deletion_blocker:
                        return refuse(participant.deletion_blocker)
                    self.perform_destroy(participant)
                    return Response(status=status.HTTP_204_NO_CONTENT)

                resolve_anonymization_blockers([participant])
                if participant.anonymization_blocker:
                    return refuse(participant.anonymization_blocker)
                return self._anonymize_confirmed(request, participant)
        except ProtectedError:
            return refuse("accounting_history")
        except Participant.DoesNotExist as exc:
            raise Http404 from exc
        except DjangoValidationError as exc:
            raise django_validation_error(exc) from exc
        except access.NoManagerLeft:
            return Response({"detail": access.NO_MANAGER_LEFT}, status=status.HTTP_400_BAD_REQUEST)

    @staticmethod
    def _anonymize_confirmed(request, participant):
        name = request.data.get("confirm_name") if hasattr(request.data, "get") else None
        name = name.strip() if isinstance(name, str) else ""
        if not name or name != participant.full_name.strip():
            code = "confirmation_mismatch"
            return Response({"code": code, "detail": REFUSALS[code]}, status=status.HTTP_400_BAD_REQUEST)
        result = anonymize_locked(participant)
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.PARTICIPANT,
            action_type="participant.anonymize",
            target_type="zev.Participant",
            target=participant,
            target_id=str(participant.pk),
            target_display=participant.full_name,
            summary="Membership archived. Original PDFs and operator titles may still identify the participant.",
            metadata=result,
        )
        return Response(result)

    # A participant link alone grants access only to the latest PDF via contract_pdf.
    @extend_schema(responses=ParticipantHistorySerializer)
    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        participant = self.get_object()
        assignments = participant.metering_point_assignments.filter(
            metering_point__zev_id=participant.zev_id,
        ).select_related("metering_point")
        contracts = participant.contract_issues.filter(zev_id=participant.zev_id).values(
            "version", "document_number", "rendered_on",
        )
        return Response(ParticipantHistorySerializer({"assignments": assignments, "contracts": contracts}).data)

    @extend_schema(
        parameters=[OpenApiParameter("version", int, OpenApiParameter.PATH)],
        responses={(200, "application/pdf"): OpenApiTypes.BINARY},
    )
    @action(detail=True, methods=["get"], url_path=r"contract-versions/(?P<version>[1-9][0-9]{0,9})")
    def contract_version(self, request, pk=None, version=None):
        participant = self.get_object()
        issue = participant.contract_issues.filter(zev_id=participant.zev_id, version=version).first()
        if issue is None:
            raise Http404
        self._audit_contract_download(request, participant, issue)
        return self._stream_contract_issue(participant, issue)

    def _contract_pdf_access_denied(self, request, participant):
        """True when the caller may not reach this participant's contract.

        Reading the issued contract is open to whoever can view the ZEV and to
        the participant themselves; issuing a version takes a manager (#761).
        """
        if request.method == "GET":
            return not (access.can_view(request.user, participant.zev) or participant.user_id == request.user.id)
        return not access.can_manage(request.user, participant.zev)

    @staticmethod
    def _stream_contract_issue(participant, issue):
        filename = f"contract_{participant_sort_name(participant, '_')}_v{issue.version}.pdf"
        response = HttpResponse(issue.pdf, content_type="application/pdf")
        response["Content-Disposition"] = content_disposition("attachment", filename)
        return response

    def _audit_contract_download(self, request, participant, issue):
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.PARTICIPANT,
            action_type="contract.download",
            target_type="zev.Participant",
            target_id=str(participant.pk),
            target_display=participant.full_name,
            summary=f"Downloaded participation contract v{issue.version} ({issue.document_number}).",
            metadata={
                "zev_id": str(participant.zev_id),
                "version": issue.version,
                "document_number": issue.document_number,
                "reused_snapshot": True,
            },
        )

    # Issuance is a POST, not a GET, because it writes: it mints a per-ZEV
    # document number under a row lock, creates a ContractIssue and attributes
    # a contract.issue audit event to the caller. A GET that does that is
    # forgeable — SameSite=Lax still sends the auth cookies on a cross-site
    # top-level navigation, and CSRF enforcement deliberately exempts safe
    # methods (see CookieJWTAuthentication.authenticate), so a link on an
    # external page clicked by a logged-in owner would issue a contract in
    # their name. Keeping the write on POST puts it back inside CSRF
    # protection; GET stays a true read of what was already issued.
    @action(detail=True, methods=["get", "post"], url_path="contract-pdf",
            permission_classes=[IsAuthenticated])
    def contract_pdf(self, request, pk=None):
        """Read (GET) or issue (POST) the participation-contract PDF.

        ``GET`` streams the latest existing snapshot and never mints one; it
        404s when the contract has not been issued yet. ``POST`` issues
        version 1 on first use, reuses the frozen snapshot when nothing
        changed, and mints a new numbered version when the data or template
        did.
        """
        participant = self.get_object()
        if self._contract_pdf_access_denied(request, participant):
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        if request.method == "GET":
            from invoices.models import ContractIssue

            issue = (
                ContractIssue.objects.filter(participant=participant)
                .order_by("-version")
                .first()
            )
            if issue is None:
                return Response(
                    {"detail": "No contract has been issued for this participant yet."},
                    status=status.HTTP_404_NOT_FOUND,
                )
            self._audit_contract_download(request, participant, issue)
            return self._stream_contract_issue(participant, issue)

        from invoices.contract_pdf import issue_contract_pdf

        self.assert_target_not_disabled(participant)
        try:
            issue, created = issue_contract_pdf(participant, issued_by=request.user)
        except DjangoValidationError as exc:
            raise django_validation_error(exc) from exc
        if created:
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.PARTICIPANT,
                action_type="contract.issue",
                target_type="zev.Participant",
                target_id=str(participant.pk),
                target_display=participant.full_name,
                summary=f"Issued participation contract v{issue.version} ({issue.document_number}).",
                metadata={
                    "zev_id": str(participant.zev_id),
                    "version": issue.version,
                    "document_number": issue.document_number,
                },
            )
        else:
            self._audit_contract_download(request, participant, issue)
        return self._stream_contract_issue(participant, issue)

    def _deny_non_admin(self, request, pk, *, action_suffix: str, summary: str, detail: str):
        """Audit and reject a non-admin call to an admin-only account action."""
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.PARTICIPANT,
            action_type=f"participant.{action_suffix}",
            target_type="zev.Participant",
            target_id=str(pk or ""),
            target_display=str(pk or ""),
            summary=summary,
            status=AuditEventStatus.DENIED,
        )
        return Response({"detail": detail}, status=status.HTTP_403_FORBIDDEN)

    @action(detail=True, methods=["post"], url_path="link-account")
    def link_account(self, request, pk=None):
        if not request.user.is_admin:
            return self._deny_non_admin(
                request, pk,
                action_suffix="link_account",
                summary="Denied participant account link by non-admin.",
                detail="Only admins can link accounts.",
            )

        participant = self.get_object()
        user_id = request.data.get("user_id")
        if not user_id:
            return Response({"detail": "user_id is required."}, status=status.HTTP_400_BAD_REQUEST)

        try:
            account = User.objects.get(pk=user_id)
        except User.DoesNotExist:
            return Response({"detail": "User not found."}, status=status.HTTP_404_NOT_FOUND)

        # One account may hold any number of participant rows, in this ZEV or
        # others, whatever else it does (#761). Only admins are kept apart: they
        # need no relationship to any ZEV, and a participant row would make one
        # appear in a community it does not belong to.
        try:
            with transaction.atomic():
                lock_participant_links(participant.zev_id)
                access.lock_zevs(participant.zev_id)
                participant.user = account
                previous = lock_participant_account(participant, for_save=True, update_fields={"user"})
                account.refresh_from_db()
                access.refresh_write_access(request.user, participant.zev)
                self.check_object_permissions(request, participant)
                if not request.user.is_admin:
                    return self._deny_non_admin(
                        request, pk, action_suffix="link_account",
                        summary="Denied participant account link by non-admin.",
                        detail="Only admins can link accounts.",
                    )
                if account.is_admin:
                    return Response({"detail": "Admin accounts cannot be linked to a participant."},
                                    status=status.HTTP_400_BAD_REQUEST)
                participant.save(update_fields=["user", "updated_at"])
                record_audit_event(
                    request=request,
                    action_category=AuditActionCategory.PARTICIPANT,
                    action_type="participant.link_account",
                    target_type="zev.Participant",
                    target=participant,
                    target_id=str(participant.pk),
                    target_display=participant.full_name,
                    summary=f"Linked account {account.username} to participant {participant.full_name}.",
                    changes={"user": {"before": str(previous["user_id"]) if previous["user_id"] else None,
                                      "after": str(account.id)}},
                )
        except Participant.DoesNotExist as exc:
            raise Http404 from exc
        except DjangoValidationError as exc:
            error = django_validation_error(exc)
            if "user" in error.detail:
                error.detail["user_id"] = error.detail.pop("user")
            raise error from exc
        serializer = self.get_serializer(participant)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=["post"], url_path="unlink-account")
    def unlink_account(self, request, pk=None):
        if not request.user.is_admin:
            return self._deny_non_admin(
                request, pk,
                action_suffix="unlink_account",
                summary="Denied participant account unlink by non-admin.",
                detail="Only admins can unlink accounts.",
            )

        participant = self.get_object()
        # The account itself is left as it is: what it may do elsewhere comes
        # from its other rows and grants, not from a role (#761).
        try:
            # The issuer's or representative's account may be the ZEV's only manager.
            with access.keeping_a_manager(participant.zev_id):
                lock_participant_account(participant)
                participant.refresh_from_db()
                access.refresh_write_access(request.user, participant.zev)
                self.check_object_permissions(request, participant)
                if not request.user.is_admin:
                    return self._deny_non_admin(
                        request, pk, action_suffix="unlink_account",
                        summary="Denied participant account unlink by non-admin.",
                        detail="Only admins can unlink accounts.",
                    )
                if participant.user is None:
                    return Response({"detail": "Participant has no linked account."}, status=status.HTTP_400_BAD_REQUEST)
                unlinked_account = participant.user
                participant.user = None
                participant.save(update_fields=["user", "updated_at"])
                # Keep detachment and revocation under the participant lock.
                onboarding.revoke_active_for_participant(participant)
                record_audit_event(
                    request=request,
                    action_category=AuditActionCategory.PARTICIPANT,
                    action_type="participant.unlink_account",
                    target_type="zev.Participant",
                    target=participant,
                    target_id=str(participant.pk),
                    target_display=participant.full_name,
                    summary=f"Unlinked account {unlinked_account.username} from participant {participant.full_name}.",
                    changes={"user": {"before": str(unlinked_account.id), "after": None}},
                )
        except Participant.DoesNotExist as exc:
            raise Http404 from exc
        except DjangoValidationError as exc:
            raise django_validation_error(exc) from exc
        except access.NoManagerLeft:
            return Response({"detail": access.NO_MANAGER_LEFT}, status=status.HTTP_400_BAD_REQUEST)
        serializer = self.get_serializer(participant)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def _refuse_link(self, request, participant, action_type, exc):
        """Audit a refused participant-link action."""
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.PARTICIPANT,
            action_type=action_type,
            target_type="zev.Participant",
            target=participant,
            target_id=str(participant.pk),
            target_display=participant.full_name,
            summary=(
                f"Refused to send an onboarding link to participant {participant.full_name}."
                if action_type == "participant.send_onboarding_link"
                else f"Refused an onboarding link for participant {participant.full_name}."
            ),
            metadata={"reason": exc.code},
            status=AuditEventStatus.DENIED,
        )
        return Response({"code": exc.code, "error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post"], url_path="onboarding-link")
    def onboarding_link(self, request, pk=None):
        """Ensure an account and onboarding link exist, without emailing it.

        Backs the "copy onboarding link" action on the participants page — an
        operator handing the link over in person or by some other channel
        needs no email address on file.
        """
        participant = self.get_object()
        try:
            onboarding_url, live_token = get_participant_onboarding_link(participant)
        except Participant.DoesNotExist as exc:
            raise Http404 from exc
        except DjangoValidationError as exc:
            raise django_validation_error(exc) from exc
        except LinkRefused as exc:
            return self._refuse_link(request, participant, "participant.onboarding_link_created", exc)
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.PARTICIPANT,
            action_type="participant.onboarding_link_created",
            target_type="zev.Participant",
            target=participant,
            target_id=str(participant.pk),
            target_display=participant.full_name,
            summary=f"Created an onboarding link for participant {participant.full_name}.",
        )
        serializer = self.get_serializer(participant)
        return Response({
            "onboarding_url": onboarding_url,
            "onboarding_expires_at": live_token.expires_at,
            "participant": serializer.data,
        })

    @action(detail=True, methods=["post"], url_path="send-onboarding-link")
    def send_onboarding_link(self, request, pk=None):
        participant = self.get_object()
        try:
            onboarding_url, live_token = send_participant_onboarding_link(
                participant, request.user, language=request_language(request),
            )
        except Participant.DoesNotExist as exc:
            raise Http404 from exc
        except DjangoValidationError as exc:
            raise django_validation_error(exc) from exc
        except LinkRefused as exc:
            return self._refuse_link(request, participant, "participant.send_onboarding_link", exc)
        except (ValueError, OnboardingDeliveryError) as exc:
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.PARTICIPANT,
                action_type="participant.send_onboarding_link",
                target_type="zev.Participant",
                target=participant,
                target_id=str(participant.pk),
                target_display=participant.full_name,
                summary=f"Failed onboarding email for participant {participant.full_name}.",
                status=AuditEventStatus.FAILED,
                metadata={"error": str(exc)},
            )
            if isinstance(exc, OnboardingDeliveryError):
                return Response(
                    {"code": "onboarding_delivery_failed", "detail": str(exc)},
                    status=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.PARTICIPANT,
            action_type="participant.send_onboarding_link",
            target_type="zev.Participant",
            target=participant,
            target_id=str(participant.pk),
            target_display=participant.full_name,
            summary=f"Sent onboarding link to {participant.email}.",
        )
        return Response(
            {
                "detail": f"Onboarding email sent to {participant.email}.",
                "onboarding_url": onboarding_url,
                "onboarding_expires_at": live_token.expires_at,
            },
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="revoke-onboarding-link")
    def revoke_onboarding_link(self, request, pk=None):
        """Kill the active link without touching the linked account.

        Distinct from ``unlink-account``: a participant may already have set
        their own password and still want an old, possibly leaked link
        invalidated.
        """
        participant = self.get_object()
        onboarding.revoke_active_for_participant(participant)
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.PARTICIPANT,
            action_type="participant.revoke_onboarding_link",
            target_type="zev.Participant",
            target=participant,
            target_id=str(participant.pk),
            target_display=participant.full_name,
            summary=f"Revoked the onboarding link for participant {participant.full_name}.",
        )
        serializer = self.get_serializer(participant)
        return Response(serializer.data, status=status.HTTP_200_OK)


@extend_schema_view(
    update=extend_schema(responses={200: MeteringPointSerializer, 400: ApiErrorSerializer}),
    partial_update=extend_schema(responses={200: MeteringPointSerializer, 400: ApiErrorSerializer}),
)
class MeteringPointViewSet(AuditedCreateDestroyMixin, AuditedUpdateMixin, ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    serializer_class = MeteringPointSerializer
    permission_classes = [IsAuthenticated, MeteringPointPermission]
    zev_lookup = "zev"
    participant_path = "assignments__participant"
    participant_distinct = True
    scope_parent_path = ("zev",)

    audit_action_category = AuditActionCategory.METERING
    audit_action_type = "metering_point.update"
    audit_target_type = "zev.MeteringPoint"
    audit_target_label = "metering point"

    def get_audit_target_display(self, instance):
        return instance.meter_id

    def perform_create(self, serializer):
        # Recheck after rollback: identity races are 400s; unrelated integrity errors propagate.
        try:
            super().perform_create(serializer)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        except IntegrityError:
            serializer.validate(serializer.validated_data)
            raise

    def perform_update(self, serializer):
        try:
            with transaction.atomic():
                lock_meter_identities()
                MeteringPoint.objects.select_for_update().get(pk=serializer.instance.pk)
                # PATCH must preserve fields changed by another request before we acquired the lock.
                serializer.instance = self.get_object()
                serializer.validate(serializer.validated_data)
                super().perform_update(serializer)
        except DjangoValidationError as exc:
            raise django_validation_error(exc) from exc
        except IntegrityError:
            serializer.validate(serializer.validated_data)
            raise

    def perform_destroy(self, instance):
        try:
            super().perform_destroy(instance)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.messages) from exc

    def get_queryset(self):
        qs = self.scope_queryset(metering_points_with_stats())
        building_id = parse_optional_uuid(self.request.query_params.get("building"), "building")
        if building_id is not None:
            qs = qs.filter(building_id=building_id)
        return qs.order_by("meter_id")

    def get_audit_create_summary(self, instance):
        return f"Created metering point {instance.meter_id}."

    def get_audit_destroy_summary(self, instance):
        return f"Deleted metering point {instance.meter_id}."

    def get_audit_create_metadata(self, instance):
        return {"zev_id": str(instance.zev_id), "meter_type": instance.meter_type}

    def get_audit_destroy_metadata(self, instance):
        return {"zev_id": str(instance.zev_id)}

    @action(detail=True, methods=["get", "put", "delete"], url_path=r"operating-day/(?P<date>[^/.]+)")
    @transaction.atomic
    def operating_day(self, request, pk=None, date=None):
        from datetime import date as civil_day
        from invoices.reading_impact import flag_operating_day
        from metering.pool import OperatingDaySerializer

        point = self.get_object()
        if not access.can_manage(request.user, point.zev) or point.zev.is_disabled:
            raise Http404
        try:
            day = civil_day.fromisoformat(date)
            if date != day.isoformat():
                raise ValueError
            period_window(day, day)
        except (ValueError, OverflowError):
            return Response({"code": "invalid_date"}, status=400)
        if request.method in ("GET", "HEAD"):
            row = point.operating_days.filter(date=day).first()
            return Response(OperatingDaySerializer(row).data) if row else Response(status=204)
        lock_zev_key_share(point.zev_id)
        lock_billing_inputs(point.zev_id)
        point = get_object_or_404(
            MeteringPoint.objects.select_related("zev").select_for_update(of=("self",)),
            pk=point.pk, zev_id=point.zev_id,
        )
        if not access.can_manage(request.user, point.zev) or point.zev.is_disabled:
            raise Http404
        row = point.operating_days.filter(date=day).first()
        before = OperatingDaySerializer(row).data if row else None
        if request.method == "PUT":
            serializer = OperatingDaySerializer(row, data=request.data, context={"day": day})
            serializer.is_valid(raise_exception=True)
            serializer.save(metering_point=point, date=day)
            after = serializer.data
        else:
            if row is None:
                raise Http404
            row.delete()
            after = None
        if before != after:
            flag_operating_day(point, day)
            record_audit_event(
                request=request, action_category=AuditActionCategory.METERING, action_type="metering_point.operating_day",
                target_type="zev.MeteringPoint", target=point, target_id=str(point.pk), target_display=point.meter_id,
                summary=f"Updated operating times for {point.meter_id} on {date}.",
                metadata={"day": date, "before": before, "after": after},
            )
        return Response(after) if after else Response(status=204)

    @action(
        detail=True,
        methods=["post"],
        url_path="delete-readings",
        permission_classes=[IsAuthenticated, IsAdmin],
    )
    @transaction.atomic
    def delete_readings(self, request, pk=None):
        metering_point = self.get_object()
        lock_zev_key_share(metering_point.zev_id)
        lock_billing_inputs(metering_point.zev_id)
        serializer = MeteringPointReadingsDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        delete_all = serializer.validated_data["delete_all"]
        date_from = serializer.validated_data.get("date_from")
        date_to = serializer.validated_data.get("date_to")

        readings_qs = MeterReading.objects.filter(metering_point=metering_point)
        held_qs = QuarantinedReading.objects.filter(metering_point=metering_point)

        if not delete_all:
            start_dt, end_dt_exclusive = period_window(date_from, date_to)
            readings_qs = readings_qs.filter(timestamp__gte=start_dt, timestamp__lt=end_dt_exclusive)
            held_qs = held_qs.filter(timestamp__gte=start_dt, timestamp__lt=end_dt_exclusive)

        from invoices.reading_impact import flag_deleted_slot_impacts

        deleted_count = readings_qs.count()
        deleted_held = held_qs.count()
        batch_ids = readings_qs.exclude(import_batch=None).order_by().values_list("import_batch", flat=True).distinct()
        flag_deleted_slot_impacts(
            zev=metering_point.zev, readings=readings_qs, batch_ids=list(batch_ids),
        )
        readings_qs.delete()
        held_qs.delete()

        record_audit_event(
            request=request,
            action_category=AuditActionCategory.METERING,
            action_type="metering_point.delete_readings",
            target_type="zev.MeteringPoint",
            target=metering_point,
            target_id=str(metering_point.pk),
            target_display=metering_point.meter_id,
            summary=f"Deleted {deleted_count} billable readings and {deleted_held} held observations for {metering_point.meter_id}.",
            metadata={
                "deleted_readings": deleted_count,
                "deleted_quarantined_readings": deleted_held,
                "delete_all": delete_all,
                "date_from": date_from.isoformat() if date_from else None,
                "date_to": date_to.isoformat() if date_to else None,
            },
        )

        return Response({
            "deleted_count": deleted_count, "deleted_readings": deleted_count,
            "deleted_quarantined_readings": deleted_held,
        }, status=status.HTTP_200_OK)


class MeteringPointAssignmentViewSet(AuditedCreateDestroyMixin, AuditedUpdateMixin, ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    serializer_class = MeteringPointAssignmentSerializer
    permission_classes = [IsAuthenticated, MeteringPointAssignmentPermission]
    zev_lookup = "metering_point__zev"
    participant_path = "participant"
    scope_parent_path = ("metering_point", "zev")

    audit_action_category = AuditActionCategory.METERING
    audit_action_type = "metering_assignment.update"
    audit_target_type = "zev.MeteringPointAssignment"

    def get_audit_target_display(self, instance):
        return str(instance.pk)

    def get_audit_summary(self, instance):
        return f"Updated metering point assignment for {instance.metering_point.meter_id}."

    def get_queryset(self):
        qs = self.scope_queryset(
            MeteringPointAssignment.objects.select_related(
                "metering_point",
                "metering_point__zev",
                "participant",
            )
        )

        mp_id = parse_optional_uuid(self.request.query_params.get("metering_point"), "metering_point")
        if mp_id is not None:
            qs = qs.filter(metering_point_id=mp_id)

        return qs

    @staticmethod
    def _lock_holders(*ids):
        rows = Participant.objects.select_for_update().filter(pk__in=ids).order_by("pk")
        markers = list(rows.values_list("anonymized_at", flat=True))
        if len(markers) != len(set(ids)) or any(markers):
            raise serializers.ValidationError({"participant": "A removed or anonymised participant cannot be assigned."})

    def _lock_assignment(self, instance, new_holder=None):
        # A move may have committed since validation. Never overwrite or delete
        # an assignment unless its current holder is among the locked rows.
        self._lock_holders(instance.participant_id, new_holder or instance.participant_id)
        current = MeteringPointAssignment.objects.select_for_update().filter(pk=instance.pk).first()
        if current is None or current.participant_id != instance.participant_id:
            raise serializers.ValidationError({"detail": "The assignment changed. Refresh and try again."})
        return current

    @transaction.atomic
    def perform_create(self, serializer):
        self._lock_holders(serializer.validated_data["participant"].pk)
        return super().perform_create(serializer)

    @transaction.atomic
    def perform_update(self, serializer):
        participant = serializer.validated_data.get("participant")
        serializer.instance = self._lock_assignment(serializer.instance, participant.pk if participant else None)
        serializer.validate(serializer.validated_data)
        return super().perform_update(serializer)

    @transaction.atomic
    def perform_destroy(self, instance):
        return super().perform_destroy(self._lock_assignment(instance))

    def get_audit_create_summary(self, instance):
        return f"Created metering point assignment for {instance.metering_point.meter_id}."

    def get_audit_destroy_summary(self, instance):
        return f"Deleted metering point assignment for {instance.metering_point.meter_id}."

    def get_audit_create_metadata(self, instance):
        return {
            "metering_point_id": str(instance.metering_point_id),
            "participant_id": str(instance.participant_id),
        }

    def get_audit_destroy_metadata(self, instance):
        return {"participant_id": str(instance.participant_id)}


class PartyViewSet(AuditedCreateDestroyMixin, AuditedUpdateMixin, ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    """The people and organisations of a ZEV, with their participations and
    roles (#761). Managers write, viewers read. A party that is still a
    participant or holds a role cannot be deleted."""

    serializer_class = PartySerializer
    permission_classes = [IsAuthenticated, BaseZevScopedPermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    zev_lookup = "zev"
    scope_parent_path = ("zev",)

    audit_action_category = AuditActionCategory.GOVERNANCE
    audit_action_type = "party.update"
    audit_target_type = "zev.Party"
    audit_target_label = "party"

    def get_queryset(self):
        return self.scope_queryset(
            Party.available().select_related("zev", "user", "team").prefetch_related(
                Prefetch("participations", queryset=Participant.objects.select_related(None).select_related("user")),
                "roles",
            )
        )

    def get_audit_target_display(self, instance):
        return instance.display_name

    def get_audit_create_metadata(self, instance):
        return {"zev_id": str(instance.zev_id), "team": str(instance.team_id) if instance.team_id else None}

    def get_audit_destroy_metadata(self, instance):
        return self.get_audit_create_metadata(instance)

    def perform_update(self, serializer):
        if "team_id" not in serializer.validated_data:
            return super().perform_update(serializer)
        zev = serializer.instance.zev
        try:
            with access.keeping_a_manager(zev):
                party = get_object_or_404(Party.objects.select_for_update(), pk=serializer.instance.pk)
                access.refresh_write_access(self.request.user, zev)
                self.assert_within_scope({"zev": zev})
                if party.team_id != serializer.instance.team_id:
                    raise serializers.ValidationError({"team": "Team changed. Refresh and try again."})
                return super().perform_update(serializer)
        except access.NoManagerLeft as exc:
            raise serializers.ValidationError({"team": access.NO_MANAGER_LEFT}) from exc

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        party = self.get_object()
        access.lock_zevs(party.zev)
        access.refresh_write_access(request.user, party.zev)
        self.check_object_permissions(request, party)
        try:
            party.refresh_from_db(from_queryset=Party.objects.select_for_update())
        except Party.DoesNotExist as exc:
            raise Http404 from exc
        if party.participations.exists() or party.roles.exists():
            return Response(
                {"detail": "This party is still a participant or holds a role."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        self.perform_destroy(party)
        return Response(status=status.HTTP_204_NO_CONTENT)


class BuildingViewSet(AuditedCreateDestroyMixin, AuditedUpdateMixin, ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    """The sites of a ZEV (#890, ADR 0029). Managers write, viewers read. A
    building that still has metering points cannot be deleted."""

    serializer_class = BuildingSerializer
    permission_classes = [IsAuthenticated, BaseZevScopedPermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    zev_lookup = "zev"
    scope_parent_path = ("zev",)

    audit_action_category = AuditActionCategory.GOVERNANCE
    audit_action_type = "building.update"
    audit_target_type = "zev.Building"
    audit_target_label = "building"

    def get_queryset(self):
        return self.scope_queryset(
            Building.objects.select_related("zev")
            .prefetch_related(
                Prefetch(
                    "metering_points__assignments",
                    queryset=MeteringPointAssignment.objects.select_related("participant__party"),
                )
            )
            .annotate(metering_point_count=Count("metering_points", distinct=True))
        ).order_by("name", "id")

    def get_audit_target_display(self, instance):
        return instance.name

    def get_audit_create_metadata(self, instance):
        return {"zev_id": str(instance.zev_id)}

    def get_audit_destroy_metadata(self, instance):
        return {"zev_id": str(instance.zev_id)}

    @action(detail=False, methods=["post"])
    def locate(self, request):
        """The coordinates of an address, for the building form. Nothing is saved: the form saves them like any field.

        Resolves the address through the same Nominatim lookup as the participant map and takes the centre of the
        building's outline, so only a mapped building answers. At most one lookup per user every two seconds.
        """
        address = {name: str(request.data.get(name) or "").strip() for name in ("address_line1", "postal_code", "city")}
        if not (address["address_line1"] and address["city"]):
            raise serializers.ValidationError({"address_line1": ["Enter the street and the city first."]})
        if not cache.add(f"building-locate:{request.user.pk}", 1, timeout=2):
            return Response({"detail": "Try again in a moment."}, status=status.HTTP_429_TOO_MANY_REQUESTS)
        footprint = geocode_building_footprint(**address)
        centre = footprint_centroid(footprint) if footprint else None
        if centre is None:
            raise serializers.ValidationError(
                {"address_line1": ["This address could not be located. Enter the coordinates by hand."]}
            )
        return Response({"latitude": centre[0], "longitude": centre[1]})

    def destroy(self, request, *args, **kwargs):
        building = self.get_object()
        if building.metering_points.exists():
            return Response(
                {"detail": "This building still has metering points."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        self.perform_destroy(building)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PvPlaneViewSet(AuditedCreateDestroyMixin, AuditedUpdateMixin, ZevScopedQuerySetMixin, viewsets.ModelViewSet):
    """The roof planes of one producing metering point (SPEC-2026-live-energy-data §4.3).

    Nested under ``/metering-points/{id}/pv-planes/``. Whoever can read the metering point reads; managers and
    admins write.
    """

    serializer_class = PvPlaneSerializer
    permission_classes = [IsAuthenticated, MeteringPointPermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    zev_lookup = "metering_point__zev"
    participant_path = "metering_point__assignments__participant"
    participant_distinct = True
    scope_parent_path = ("metering_point", "zev")

    audit_action_category = AuditActionCategory.METERING
    audit_action_type = "pv_plane.update"
    audit_target_type = "zev.PvPlane"
    audit_target_label = "PV plane"

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PvPlane.objects.none()
        return self.scope_queryset(
            PvPlane.objects.select_related("metering_point__zev").filter(metering_point_id=self.kwargs["metering_point_id"])
        )

    def create(self, request, *args, **kwargs):
        # The metering point is the URL's, whatever the body says; the scoping mixin then checks it like any payload.
        data = request.data.copy() if hasattr(request.data, "copy") else dict(request.data)
        data["metering_point"] = str(self.kwargs["metering_point_id"])
        serializer = self.get_serializer(data=data)
        serializer.is_valid(raise_exception=True)
        self.perform_create(serializer)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def get_audit_target_display(self, instance):
        return f"{instance.metering_point.meter_id}: {instance}"

    def get_audit_create_metadata(self, instance):
        return {"zev_id": str(instance.metering_point.zev_id), "metering_point_id": str(instance.metering_point_id)}

    def get_audit_destroy_metadata(self, instance):
        return self.get_audit_create_metadata(instance)


class ZevPartyRoleViewSet(ZevScopedQuerySetMixin, viewsets.ReadOnlyModelViewSet):
    """Who is a ZEV's issuer, representative and landowners, and since when
    (#761). Active and future roles; ``?include_ended=true`` adds the history.

    History is written by assigning (``POST``) and ending (``end``), never by
    editing a row, so it stays the record of who held a role when.
    """

    serializer_class = ZevPartyRoleSerializer
    permission_classes = [IsAuthenticated, BaseZevScopedPermission]
    zev_lookup = "zev"
    scope_parent_path = ("zev",)

    def get_queryset(self):
        qs = ZevPartyRole.objects.select_related("zev", "party", "building")
        if self.action == "list" and self.request.query_params.get("include_ended", "").lower() not in ("1", "true"):
            today = dj_timezone.localdate()
            qs = qs.filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today))
        return self.scope_queryset(qs)

    def _audit(self, request, action_type, row, summary):
        # The accounts this role makes managers of the ZEV (ADR 0028, amended),
        # so the trail shows an access change hidden in a role change.
        managing = row.role in MANAGING_ROLES
        accounts = [account.email or account.username for account in access.party_accounts(row.party)] if managing else []
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type=action_type,
            target_type="zev.ZevPartyRole",
            target_id=str(row.pk),
            target_display=f"{row.party.display_name} ({row.role})",
            zev=row.zev,
            summary=summary,
            metadata={
                "role": row.role,
                "party": str(row.party_id),
                "valid_from": row.valid_from.isoformat(),
                "valid_to": row.valid_to.isoformat() if row.valid_to else None,
                "manager_accounts": accounts,
                "manager_team": str(row.party.team_id) if managing and row.party.team_id else None,
                "building": str(row.building_id) if row.building_id else None,
            },
        )

    @staticmethod
    def _invalid(exc):
        error = django_validation_error(exc)
        if "user" in error.detail:
            error.detail["party"] = error.detail.pop("user")
        return error

    @extend_schema(request=ZevPartyRoleAssignSerializer, responses=ZevPartyRoleSerializer)
    def create(self, request, *args, **kwargs):
        payload = ZevPartyRoleAssignSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        self.assert_within_scope(data)
        try:
            with transaction.atomic():
                lock_role_assignment(data["zev"], data["party"], data["role"])
                access.refresh_write_access(request.user, data["zev"])
                self.assert_within_scope(data)
                row = assign_role(
                    data["zev"], data["party"], data["role"], data["valid_from"],
                    valid_to=data.get("valid_to"), building=data.get("building"),
                )
                self._audit(request, "party_role.assign", row, f"{row.party.display_name} is {row.role} from {row.valid_from}.")
        except DjangoValidationError as exc:
            raise self._invalid(exc)
        return Response(ZevPartyRoleSerializer(row).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ZevPartyRoleBuildingSerializer, responses=ZevPartyRoleSerializer)
    @action(detail=True, methods=["post"])
    def building(self, request, pk=None):
        row = self.get_object()
        self.assert_target_not_disabled(row)
        payload = ZevPartyRoleBuildingSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        building = payload.validated_data["building"]
        try:
            with transaction.atomic():
                row = set_landowner_building(row, building)
                record_audit_event(
                    request=request,
                    action_category=AuditActionCategory.GOVERNANCE,
                    action_type="party_role.building",
                    target_type="zev.ZevPartyRole",
                    target_id=str(row.pk),
                    target_display=f"{row.party.display_name} ({row.role})",
                    zev=row.zev,
                    summary=(
                        f"{row.party.display_name} owns {building.name}." if building
                        else f"{row.party.display_name} no longer owns a specific building."
                    ),
                    metadata={
                        "role": row.role,
                        "party": str(row.party_id),
                        "building": str(building.pk) if building else None,
                    },
                )
        except DjangoValidationError as exc:
            raise self._invalid(exc)
        return Response(ZevPartyRoleSerializer(row).data)

    @extend_schema(request=ZevPartyRoleEndSerializer, responses=ZevPartyRoleSerializer)
    @action(detail=True, methods=["post"])
    def end(self, request, pk=None):
        row = self.get_object()
        self.assert_target_not_disabled(row)
        payload = ZevPartyRoleEndSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        last_day = payload.validated_data["last_day"]
        try:
            with transaction.atomic():
                lock_role_end(row)
                access.refresh_write_access(request.user, row.zev)
                self.check_object_permissions(request, row)
                # The event names the row as it was; an end before the start deletes it.
                ended = end_role(row, last_day)
                self._audit(
                    request, "party_role.end", ended or row,
                    f"{row.party.display_name} is {row.role} until {last_day}." if ended
                    else f"{row.party.display_name} is no longer {row.role}; the role never started.",
                )
        except DjangoValidationError as exc:
            raise self._invalid(exc)
        if ended is None:
            return Response(status=status.HTTP_204_NO_CONTENT)
        return Response(ZevPartyRoleSerializer(ended).data)


class GridOperatorListView(APIView):
    """The official ElCom list of Swiss grid operators, for the ZEV form picker.

    A static reference list served whole rather than paginated: the picker
    filters client-side, and 553 entries is ~82 KB. Read from a checked-in
    fixture, so creating a ZEV never depends on an external SPARQL endpoint
    being reachable — see ``zev.grid_operators`` and
    ``manage.py fetch_grid_operators``.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=GridOperatorListSerializer)
    def get(self, request):
        return Response(load_grid_operators())


class GridOperatorSuggestionView(APIView):
    """Operator suggestion(s) for a postal code, from the same checked-in fixture.

    A separate, lightweight endpoint rather than a query param on the list
    above: the picker needs the whole 553-entry list once and caches it
    forever, while this is looked up fresh whenever the postal-code field
    changes and returns only what matched — usually zero or one entry.

    An empty or unrecognised postal code returns ``{"operators": []}``, not
    an error — the caller falls back to the free-text picker, which is the
    correct outcome for a postal code the register does not cover.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=GridOperatorSuggestionSerializer)
    def get(self, request):
        postal_code = request.query_params.get("postal_code", "")
        operators = grid_operators_for_postal_code(postal_code)
        return Response(GridOperatorSuggestionSerializer({"operators": operators}).data)


class ParticipantGeocodingEnabledView(APIView):
    """Report the flag to signed-in users and the active provider to map readers.

    A cached building outline can outlive the flag, so it cannot authorize tile requests.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        enabled = FeatureFlag.is_enabled(FeatureFlag.PARTICIPANT_GEOCODING_ENABLED)
        if not enabled or not (request.user.is_admin or access.viewable_zev_ids(request.user)):
            return Response({"enabled": enabled})
        settings = AppSettings.load()
        try:
            AppSettings.validate_map_tiles(settings.map_tile_url, settings.map_tile_attribution)
        except DjangoValidationError:
            # Even an invalid restored configuration must not redirect traffic to the default.
            return Response({"enabled": enabled})
        return Response({
            "enabled": enabled,
            "tiles": {
                "url": settings.map_tile_url or AppSettings.DEFAULT_MAP_TILE_URL,
                "attribution": settings.map_tile_attribution,
            },
        })
