"""Backup API (SPEC-2026-09-backup-and-restore §5). Admin-only, throughout.

Nothing here is ZEV-scoped: a backup spans the instance, so these views use
``IsAdmin`` directly rather than ``ZevScopedQuerySetMixin`` — an owner restoring
"their" ZEV would be acting on rows from a snapshot holding every community.
"""

import logging

from django.conf import settings
from django.db import transaction
from django.http import FileResponse
from django.utils import timezone
from drf_spectacular.utils import extend_schema, extend_schema_view
from config.api_errors import ApiErrorSerializer
from config.http import sanitize_filename
from config.query_params import parse_limit, parse_optional_uuid
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsAdmin
from zev.models import Zev
from audit.models import AuditActionCategory, AuditEventSource, AuditEventStatus
from audit.services import build_diff, build_instance_snapshot, record_audit_event

from . import crypto
from .models import BackupDestination, BackupJob, BackupJobStatus, RestoreJob
from .serializers import (
    BackupDestinationSerializer,
    BackupJobCreateSerializer,
    BackupJobDetailSerializer,
    BackupJobSerializer,
    BackupScheduleSerializer,
    DestinationChanged,
    RestoreJobCreateSerializer,
    RestoreJobSerializer,
    check_destination_change,
)
from . import retention, schedule
from .health import backup_health, latest_jobs
from .storage import DestinationError, local_archive_path, probe_destination, storage_location
from .tasks import (
    ACTION_FAILED,
    ACTION_RESTORE_FAILED,
    claim_verification,
    run_backup_job,
    run_restore_job,
    run_verify_job,
)

logger = logging.getLogger(__name__)

# The secret is deliberately not tracked: the audit diff must never carry a
# credential, and "rotated" is recorded as a boolean instead.
DESTINATION_TRACKED_FIELDS = (
    "name", "kind", "enabled", "path", "bucket", "prefix", "region", "endpoint_url",
    "access_key_id", "server_side_encryption", "retention_count",
)

_ENQUEUE_FAILED = "The backup could not be queued. Please try again."
_RESTORE_ENQUEUE_FAILED = "The restore could not be queued. Please try again."


def _enqueue(job: BackupJob | RestoreJob, task, message: str) -> bool:
    """Report rejection only if the worker can no longer claim this job."""
    try:
        transaction.on_commit(lambda: task.delay(str(job.pk)))
    except Exception:  # noqa: BLE001
        logger.exception("Could not confirm enqueue of %s %s", type(job).__name__, job.pk)
        # The broker may have accepted the task before losing the acknowledgement.
        failed = type(job).objects.filter(pk=job.pk, status=BackupJobStatus.QUEUED).update(
            status=BackupJobStatus.FAILED, error_message=message, completed_at=timezone.now(),
        )
        return not failed
    return True


def _encryption_refusal() -> Response | None:
    """A 409 when no backup may be created: encryption is required without a key, or a key is rejected."""
    try:
        crypto.ensure_backup_creation_allowed()
    except crypto.BackupKeysNotConfigured as exc:
        code, detail = "backup_encryption_required", str(exc)
    except crypto.BackupCryptoError as exc:
        code, detail = "backup_encryption_invalid", str(exc)
    else:
        return None
    return Response({"code": code, "detail": detail}, status=status.HTTP_409_CONFLICT)


def _record_destination_event(request, *, action_type, destination, summary, changes=None, metadata=None):
    """A destination change is GOVERNANCE, like the other privileged config
    endpoints (OAuth providers): repointing a destination decides where every
    future backup of the instance's data goes."""
    record_audit_event(
        request=request,
        action_category=AuditActionCategory.GOVERNANCE,
        action_type=action_type,
        target_type="backups.BackupDestination",
        target=destination,
        target_id=str(destination.pk),
        target_display=destination.name,
        summary=summary,
        changes=changes,
        metadata=metadata,
    )


class BackupDestinationListCreateView(generics.ListCreateAPIView):
    queryset = BackupDestination.objects.all()
    serializer_class = BackupDestinationSerializer
    permission_classes = [IsAdmin]

    def perform_create(self, serializer):
        destination = serializer.save()
        _record_destination_event(
            self.request,
            action_type="backup_destination.create",
            destination=destination,
            summary=f"Created backup destination {destination.name}.",
            changes=build_diff(
                {}, build_instance_snapshot(destination, DESTINATION_TRACKED_FIELDS), DESTINATION_TRACKED_FIELDS,
            ),
            metadata={"credential_mode": destination.credential_mode},
        )


@extend_schema_view(
    put=extend_schema(responses={200: BackupDestinationSerializer, 409: ApiErrorSerializer}),
    patch=extend_schema(responses={200: BackupDestinationSerializer, 409: ApiErrorSerializer}),
    delete=extend_schema(responses={204: None, 409: ApiErrorSerializer}),
)
class BackupDestinationDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = BackupDestination.objects.all()
    serializer_class = BackupDestinationSerializer
    permission_classes = [IsAdmin]

    @transaction.atomic
    def perform_update(self, serializer):
        current = generics.get_object_or_404(self.get_queryset().select_for_update(), pk=serializer.instance.pk)
        if current.updated_at != serializer.instance.updated_at:
            raise DestinationChanged()
        if serializer.address_changed:
            check_destination_change(current, serializer.verified_archives)
        serializer.instance = current
        before = build_instance_snapshot(serializer.instance, DESTINATION_TRACKED_FIELDS)
        old_secret = bytes(serializer.instance.secret_access_key_encrypted or b"")
        destination = serializer.save()
        _record_destination_event(
            self.request,
            action_type="backup_destination.update",
            destination=destination,
            summary=f"Updated backup destination {destination.name}.",
            changes=build_diff(
                before, build_instance_snapshot(destination, DESTINATION_TRACKED_FIELDS), DESTINATION_TRACKED_FIELDS,
            ),
            metadata={"secret_changed": bytes(destination.secret_access_key_encrypted or b"") != old_secret},
        )

    @transaction.atomic
    def perform_destroy(self, instance):
        instance = generics.get_object_or_404(self.get_queryset().select_for_update(), pk=instance.pk)
        check_destination_change(instance)
        destination_id, name = str(instance.pk), instance.name
        instance.delete()
        # Only reachable once no file is stored here, so nothing is stranded.
        record_audit_event(
            request=self.request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type="backup_destination.delete",
            target_type="backups.BackupDestination",
            target_id=destination_id,
            target_display=name,
            summary=f"Deleted backup destination {name}.",
        )


class BackupDestinationTestView(APIView):
    """Write and delete a small probe object, proving the destination is usable."""

    permission_classes = [IsAdmin]

    def post(self, request, pk):
        destination = generics.get_object_or_404(BackupDestination, pk=pk)
        try:
            probe_destination(destination)
        except DestinationError as exc:
            # Deliberate: a DestinationError is never a traceback. Its message is
            # written to be shown (see storage.py) and never carries credentials
            # or a raw provider response; anything else is a 500, not this branch.
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"ok": True})


def _reserve_destination(destination, field: str):
    current = BackupDestination.objects.select_for_update().filter(pk=destination.pk, enabled=True).first()
    if current is None or storage_location(current) != storage_location(destination):
        raise serializers.ValidationError({field: ["The destination changed. Choose an enabled destination."]})
    return current


class BackupJobListCreateView(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        queryset = BackupJob.objects.select_related("destination", "zev")
        scope = request.query_params.get("scope")
        job_status = request.query_params.get("status")
        if scope:
            queryset = queryset.filter(scope=scope)
        if job_status:
            queryset = queryset.filter(status=job_status)
        limit = parse_limit(request.query_params.get("limit"), default=25)
        return Response(BackupJobSerializer(queryset[:limit], many=True).data)

    def post(self, request):
        serializer = BackupJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if refusal := _encryption_refusal():
            return refusal

        with transaction.atomic():
            destination = _reserve_destination(data["destination"], "destination_id")
            job = BackupJob.objects.create(
                scope=data["scope"], zev=data["zev"], destination=destination, requester=request.user,
            )
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.SYSTEM,
            action_type="backup.created",
            target_type="backups.BackupJob",
            target=job,
            target_id=str(job.pk),
            target_display=f"{job.scope} backup",
            summary=f"Backup queued ({job.scope}) to {data['destination'].name}.",
            status=AuditEventStatus.QUEUED,
            zev=job.zev,
            metadata={"destination": data["destination"].name},
        )

        if not _enqueue(job, run_backup_job, _ENQUEUE_FAILED):
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.SYSTEM,
                action_type=ACTION_FAILED,
                target_type="backups.BackupJob",
                target=job,
                target_id=str(job.pk),
                summary="Backup could not be queued.",
                status=AuditEventStatus.FAILED,
                zev=job.zev,
                metadata={"error": "enqueue failed"},
            )
            return Response({"detail": _ENQUEUE_FAILED}, status=status.HTTP_503_SERVICE_UNAVAILABLE)

        job = BackupJob.objects.select_related("destination", "zev").get(pk=job.pk)
        return Response(BackupJobSerializer(job).data, status=status.HTTP_202_ACCEPTED)


class BackupJobDetailView(generics.RetrieveAPIView):
    queryset = BackupJob.objects.select_related("destination", "zev")
    serializer_class = BackupJobDetailSerializer
    permission_classes = [IsAdmin]


class BackupJobDownloadView(APIView):
    """Stream a finished archive from a local destination.

    S3 artifacts are fetched from the bucket itself: proxying a multi-gigabyte
    object through the application would tie up a worker for the whole transfer
    and duplicate what the storage service does better.
    """

    permission_classes = [IsAdmin]

    def get(self, request, pk):
        job = generics.get_object_or_404(BackupJob.objects.select_related("destination"), pk=pk)
        if job.status != BackupJobStatus.COMPLETED:
            return Response({"detail": "This backup has no artifact to download."}, status=status.HTTP_409_CONFLICT)
        if job.archive_location.startswith("s3://"):
            return Response(
                {"detail": f"This archive is in object storage; download it from {job.archive_location}."},
                status=status.HTTP_409_CONFLICT,
            )

        if job.artifact_deleted_at is not None:
            return Response({"detail": "This backup's file has been deleted."}, status=status.HTTP_410_GONE)

        # The location is written by the runner, but it is still a path read from
        # the database: only ever serve a file inside the destination it names.
        destination = job.destination
        if destination is None or destination.kind != "local":
            return Response(
                {"detail": "The destination this archive was written to no longer exists."},
                status=status.HTTP_410_GONE,
            )
        try:
            archive = local_archive_path(destination, job.archive_location)
        except (FileNotFoundError, ValueError):
            return Response({"detail": "The archive file is no longer available."}, status=status.HTTP_410_GONE)

        return FileResponse(archive.open("rb"), as_attachment=True, filename=sanitize_filename(job.archive_name))


class RestoreJobListCreateView(APIView):
    """Per-ZEV restores: preview (``dry_run``, the default) and apply.

    Admin-only, and not scoped: the community is a parameter checked against the
    backup's own manifest. Whole-instance restore is deliberately absent.
    """

    permission_classes = [IsAdmin]

    def get(self, request):
        queryset = RestoreJob.objects.select_related("source_backup")
        target = parse_optional_uuid(request.query_params.get("zev_id"), "zev_id")
        if target is not None:
            queryset = queryset.filter(target_zev_id=target)
        limit = parse_limit(request.query_params.get("limit"), default=25)
        return Response(RestoreJobSerializer(queryset[:limit], many=True).data)

    @extend_schema(
        request=RestoreJobCreateSerializer,
        responses={202: RestoreJobSerializer, 409: ApiErrorSerializer, 503: ApiErrorSerializer},
    )
    def post(self, request):
        serializer = RestoreJobCreateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        if not data["dry_run"] and Zev.objects.filter(pk=data["target_zev_id"]).exists():
            if refusal := _encryption_refusal():
                return refusal

        with transaction.atomic():
            # A sweep may have selected the archive before validation. Claim
            # its row before registering the reader, then recheck availability.
            if not BackupJob.objects.select_for_update().filter(
                pk=data["backup"].pk, status=BackupJobStatus.COMPLETED, artifact_deleted_at__isnull=True,
            ).exists():
                return Response(
                    {"source_backup_id": ["This backup is no longer available."]}, status=status.HTTP_400_BAD_REQUEST,
                )
            if not RestoreJob.reserve_target(data["target_zev_id"]):
                return Response(
                    {
                        "code": "backup_restore_active",
                        "detail": "Another restore of this community is already queued or running.",
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            safety = data["safety_destination"]
            if safety is not None:
                safety = _reserve_destination(safety, "safety_destination_id")
            job = RestoreJob.objects.create(
                target_zev_id=data["target_zev_id"],
                target_zev_name=data["target_name"],
                source_backup=data["backup"],
                dry_run=data["dry_run"],
                force=data["force"],
                plan_json={"preview": data["preview"]} if "preview" in data else {},
                safety_destination=safety,
                requester=request.user,
            )
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.SYSTEM,
            action_type="restore.created",
            target_type="backups.RestoreJob",
            target=job,
            target_id=str(job.pk),
            target_display=f"restore of {job.target_zev_name}",
            summary=f"{'Preview of a' if job.dry_run else 'A'} restore of {job.target_zev_name} queued.",
            status=AuditEventStatus.QUEUED,
            zev=Zev.objects.filter(pk=job.target_zev_id).first(),
            metadata={
                "source_backup": str(data["backup"].pk), "dry_run": job.dry_run, "force": job.force,
                **({"preview_id": str(data["preview_id"])} if "preview_id" in data else {}),
            },
        )

        if not _enqueue(job, run_restore_job, _RESTORE_ENQUEUE_FAILED):
            record_audit_event(
                request=request,
                action_category=AuditActionCategory.SYSTEM,
                action_type=ACTION_RESTORE_FAILED,
                target_type="backups.RestoreJob",
                target=job,
                target_id=str(job.pk),
                summary="Restore could not be queued.",
                status=AuditEventStatus.FAILED,
                metadata={"error": "enqueue failed"},
            )
            return Response(
                {"code": "backup_restore_enqueue_failed", "detail": _RESTORE_ENQUEUE_FAILED},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        job = RestoreJob.objects.select_related("source_backup").get(pk=job.pk)
        return Response(RestoreJobSerializer(job).data, status=status.HTTP_202_ACCEPTED)


class RestoreJobDetailView(generics.RetrieveAPIView):
    queryset = RestoreJob.objects.select_related("source_backup")
    serializer_class = RestoreJobSerializer
    permission_classes = [IsAdmin]


class BackupJobVerifyView(APIView):
    """Re-read a stored backup and record whether it is still intact.

    Asynchronous, like a backup: the check reads (and for S3 downloads) the whole
    archive, which can take minutes. The result lands on the job row
    (``verified_at``, ``verification_ok``, ``verification_message``), which the
    UI already polls.
    """

    permission_classes = [IsAdmin]

    def post(self, request, pk):
        job = generics.get_object_or_404(BackupJob.objects.select_related("destination"), pk=pk)
        if not job.artifact_available:
            return Response(
                {"detail": "This backup has no file to check."}, status=status.HTTP_409_CONFLICT,
            )
        if not claim_verification(job.pk):
            return Response(
                {"detail": "This backup is already being checked."}, status=status.HTTP_409_CONFLICT,
            )
        try:
            transaction.on_commit(lambda: run_verify_job.delay(str(job.pk)))
        except Exception:  # noqa: BLE001
            logger.exception("Verification of backup %s could not be enqueued", job.pk)
            BackupJob.objects.filter(pk=job.pk).update(verify_started_at=None)
            return Response({"detail": "The check could not be queued. Please try again."}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        job.refresh_from_db()
        return Response(BackupJobSerializer(job).data, status=status.HTTP_202_ACCEPTED)


class BackupJobArtifactView(APIView):
    """Delete a backup's file (the row stays, so the history does)."""

    permission_classes = [IsAdmin]

    def delete(self, request, pk):
        job = generics.get_object_or_404(BackupJob.objects.select_related("destination", "zev"), pk=pk)
        if not job.artifact_available:
            return Response({"detail": "This backup has no file to delete."}, status=status.HTTP_409_CONFLICT)
        try:
            deleted = retention.delete_artifact(
                job, reason=retention.REASON_MANUAL, source=AuditEventSource.API, user=request.user,
            )
        except DestinationError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_502_BAD_GATEWAY)
        if deleted is None:
            return Response(
                {"detail": "A restore or check is using this backup, or its file has already been deleted."}, status=status.HTTP_409_CONFLICT,
            )
        return Response(status=status.HTTP_204_NO_CONTENT)


class BackupScheduleView(APIView):
    """The built-in schedule. A change is a governance decision: it decides when data leaves the instance."""

    permission_classes = [IsAdmin]

    def get(self, request):
        return Response(BackupScheduleSerializer(schedule.get_schedule()).data)

    def put(self, request):
        serializer = BackupScheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        before = schedule.get_schedule()
        after = schedule.set_schedule(
            enabled=data["enabled"], frequency=data["frequency"], hour=data["hour"], minute=data["minute"],
            day_of_week=data["day_of_week"],
        )
        fields = ("enabled", "frequency", "hour", "minute", "day_of_week")
        record_audit_event(
            request=request,
            action_category=AuditActionCategory.GOVERNANCE,
            action_type="backup_schedule.update",
            target_type="backups.BackupSchedule",
            target_id=schedule.TASK_NAME,
            target_display="Backup schedule",
            summary="Backup schedule " + ("enabled" if after["enabled"] else "disabled") + ".",
            changes=build_diff({k: before[k] for k in fields}, {k: after[k] for k in fields}, fields),
            metadata={"timezone": after["timezone"]},
        )
        return Response(BackupScheduleSerializer(after).data)


class BackupStatusView(APIView):
    """Report backup health, schedule and encryption settings.

    ``encrypted`` describes the current key configuration. Each job records whether
    its archive was encrypted. When ``environment_credentials`` is true, the S3
    credentials from the environment take precedence over the stored secret.
    """

    permission_classes = [IsAdmin]

    def get(self, request):
        try:
            encrypted = crypto.encryption_configured()
            fingerprint = crypto.active_fingerprint()
            key_problem = ""
        except crypto.BackupCryptoError as exc:
            # A configured-but-unusable key must be visible, not read as "no key".
            # The message is one of the fixed sentences in crypto.py, never a
            # traceback, and never contains key material.
            encrypted, fingerprint, key_problem = False, "", str(exc)

        last_ok, last_failed = latest_jobs()
        health = backup_health()
        return Response({
            "encrypted": encrypted,
            "encryption_required": bool(settings.BACKUP_REQUIRE_ENCRYPTION),
            "encryption_key_fingerprint": fingerprint,
            "encryption_key_problem": key_problem,
            "environment_credentials": bool(
                settings.BACKUP_S3_ACCESS_KEY_ID and settings.BACKUP_S3_SECRET_ACCESS_KEY
            ),
            "destinations_enabled": health["destinations_enabled"],
            "last_successful": BackupJobSerializer(last_ok).data if last_ok else None,
            "last_failed": BackupJobSerializer(last_failed).data if last_failed else None,
            "age_hours": health["age_hours"],
            "stale": health["stale"],
            "schedule_enabled": health["schedule_enabled"],
            "schedule_interval_hours": health["schedule_interval_hours"],
        })
