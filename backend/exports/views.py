"""Export job API: create, list/latest, status and download.

Lifecycle rules — persist before enqueueing, suppress duplicate renders,
scope every endpoint to the requester's current per-type access — are
explained where each is enforced (async design: ADR 0017).
"""

import logging
from itertools import islice

from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import FileResponse
from config.http import sanitize_filename
from config.query_params import parse_optional_uuid
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audit.models import AuditEventStatus
from audit.services import record_audit_event
from zev import access
from zev.models import Zev

from .exporters import (
    EXPORT_DEFINITIONS,
    ExportValidationError,
    validate_export,
)
from .models import ExportJob, ExportJobStatus, ExportType
from .scope import can_request, lock_export_participant, matches_binding, scoped_jobs
from .serializers import ExportJobSerializer
from .tasks import run_export_job

logger = logging.getLogger(__name__)

_ENQUEUE_FAILED_MESSAGE = (
    "The export could not be queued. Please try again."
)


def _zev_or_error(request, zev_id, export_type) -> tuple[Zev | None, Response | None]:
    """Fetch ``zev_id`` and confirm the caller may start exports for it."""
    try:
        zev = Zev.objects.get(pk=str(zev_id))
    except (Zev.DoesNotExist, ValidationError):
        # ValidationError is what the UUID primary key raises for a malformed
        # id; to the caller it is indistinguishable from a missing one.
        return None, Response({"error": "ZEV not found."}, status=status.HTTP_404_NOT_FOUND)
    if export_type == ExportType.PARTICIPANT_DATA:
        access.refresh_write_access(request.user)
    if not can_request(request.user, zev, export_type):
        return None, Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
    return zev, None


def _get_owned_job_or_error(request, job_id, *, for_download=False) -> tuple[ExportJob | None, Response | None]:
    """Even admins can only access their own jobs."""
    try:
        job = ExportJob.objects.select_related("zev", "requester").get(pk=job_id)
    except (ExportJob.DoesNotExist, ValidationError):
        return None, Response({"error": "Export job not found."}, status=status.HTTP_404_NOT_FOUND)
    if job.requester_id != request.user.id:
        return None, Response({"error": "Export job not found."}, status=status.HTTP_404_NOT_FOUND)
    if for_download and job.export_type == ExportType.PARTICIPANT_DATA:
        if not lock_export_participant(job.zev_id, job.participant_id):
            return None, Response({"error": "Export job not found."}, status=status.HTTP_404_NOT_FOUND)
        access.refresh_write_access(job.requester, job.zev)
    if not can_request(job.requester, job.zev, job.export_type):
        return None, Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
    if not matches_binding(job) or not scoped_jobs(job.requester).filter(pk=job.pk).exists():
        return None, Response({"error": "Export job not found."}, status=status.HTTP_404_NOT_FOUND)
    return job, None


class ExportJobView(APIView):
    """Create and list export jobs.

    ``POST {export_type, zev_id, params}`` creates a job and queues it, with
    ``params`` validated by the export type's validator (annual statements:
    ``{"year": 2026}``); the response is ``202`` with the job. ``GET`` lists
    the caller's own jobs (newest first), optionally narrowed by
    ``?export_type=``/``?zev_id=``/``?participant_id=``.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request, *args, **kwargs):
        access.refresh_write_access(request.user)
        queryset = scoped_jobs(request.user)
        export_type = request.query_params.get("export_type")
        zev_id = parse_optional_uuid(request.query_params.get("zev_id"), "zev_id")
        participant_id = parse_optional_uuid(request.query_params.get("participant_id"), "participant_id")
        if export_type:
            queryset = queryset.filter(export_type=export_type)
        if zev_id is not None:
            queryset = queryset.filter(zev_id=zev_id)
        if participant_id is not None:
            queryset = queryset.filter(export_type=ExportType.PARTICIPANT_DATA, participant_id=participant_id)
        try:
            limit = max(1, min(int(request.query_params.get("limit", 20)), 100))
        except (TypeError, ValueError):
            limit = 20

        if participant_id is not None:
            jobs = queryset.filter(params={"participant_id": str(participant_id)})[:limit]
        else:
            jobs = list(islice(filter(matches_binding, queryset.iterator(chunk_size=limit)), limit))
        return Response(ExportJobSerializer(jobs, many=True).data, headers={"Cache-Control": "private, no-store"})

    def post(self, request, *args, **kwargs):
        if not isinstance(request.data, dict):
            return Response({"error": "Expected an object."}, status=status.HTTP_400_BAD_REQUEST)
        export_type = request.data.get("export_type")
        zev_id = request.data.get("zev_id")
        params = request.data.get("params")

        if not export_type or not isinstance(export_type, str):
            return Response({"error": "export_type is required."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not zev_id:
            return Response({"error": "zev_id is required."},
                            status=status.HTTP_400_BAD_REQUEST)
        if not isinstance(params, dict):
            return Response({"error": "params is required."},
                            status=status.HTTP_400_BAD_REQUEST)

        zev, error = _zev_or_error(request, zev_id, export_type)
        if error:
            return error

        try:
            cleaned_params = validate_export(export_type, zev, params)
        except ExportValidationError as exc:
            data = {"error": str(exc)}
            if exc.code:
                data["code"] = exc.code
            return Response(data, status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            active_jobs = ExportJob.objects.filter(
                export_type=export_type, zev=zev, requester=request.user,
                status__in=[ExportJobStatus.QUEUED, ExportJobStatus.RUNNING],
            ).order_by("-created_at")
            if export_type == ExportType.PARTICIPANT_DATA:
                # Hold the membership lock until the job is created or reused.
                if not lock_export_participant(zev.pk, cleaned_params["participant_id"]):
                    return Response(
                        {"error": "Participant not found in this ZEV.", "code": "participant_unavailable"},
                        status=status.HTTP_400_BAD_REQUEST,
                    )
                # Management access may have changed while waiting.
                access.refresh_write_access(request.user, zev)
                if not can_request(request.user, zev, export_type):
                    return Response({"error": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)
                existing = active_jobs.filter(participant_id=cleaned_params["participant_id"], params=cleaned_params).first()
            else:
                existing = next((job for job in active_jobs.iterator() if job.params == cleaned_params), None)
            if existing is not None:
                return Response(
                    {
                        "detail": "Export already queued.",
                        "job": ExportJobSerializer(existing).data,
                    },
                    status=status.HTTP_202_ACCEPTED,
                )

            job = ExportJob.objects.create(
                export_type=export_type,
                zev=zev,
                requester=request.user,
                params=cleaned_params,
                participant_id=cleaned_params.get("participant_id") if export_type == ExportType.PARTICIPANT_DATA else None,
            )
        definition = EXPORT_DEFINITIONS[job.export_type]
        action_prefix = definition.audit_prefix
        category = definition.audit_category
        try:
            record_audit_event(
                request=request,
                action_category=category,
                action_type=f"{action_prefix}.created",
                target_type="exports.ExportJob",
                target=job,
                target_id=str(job.pk),
                target_display=definition.display_for(zev, cleaned_params),
                summary=definition.created_summary_for(zev, cleaned_params),
                status=AuditEventStatus.QUEUED,
                metadata=definition.audit_metadata_for(cleaned_params),
            )
        except Exception:  # noqa: BLE001 - a lost audit line must not drop the job
            logger.exception("Export creation audit event could not be recorded")

        enqueue_failed = False

        def enqueue():
            nonlocal enqueue_failed
            try:
                run_export_job.delay(str(job.pk))
                return
            except Exception:  # noqa: BLE001
                logger.exception("Export job %s could not be enqueued", job.pk)
                enqueue_failed = True

            # Revocation or a worker may already have moved the job out of the queue.
            updated = ExportJob.objects.filter(pk=job.pk, status=ExportJobStatus.QUEUED).update(
                status=ExportJobStatus.FAILED,
                error_message=_ENQUEUE_FAILED_MESSAGE[:500],
            )
            if not updated:
                return
            try:
                record_audit_event(
                    request=request,
                    action_category=category,
                    action_type=f"{action_prefix}.failed",
                    target_type="exports.ExportJob",
                    target=job,
                    target_id=str(job.pk),
                    target_display=definition.display_for(zev, cleaned_params),
                    summary=definition.enqueue_failed_summary_for(zev, cleaned_params),
                    status=AuditEventStatus.FAILED,
                    metadata={"error": "enqueue failed"},
                )
            except Exception:  # noqa: BLE001
                logger.exception("Enqueue-failure audit event could not be recorded")

        # An outer transaction can defer the callback beyond this response.
        transaction.on_commit(enqueue)
        if enqueue_failed:
            return Response(
                {"error": _ENQUEUE_FAILED_MESSAGE},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "detail": "Export queued.",
                "job": ExportJobSerializer(job).data,
            },
            status=status.HTTP_202_ACCEPTED,
        )


class ExportJobStatusView(APIView):
    """Progress state and download availability of one of the caller's jobs."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk, *args, **kwargs):
        job, error = _get_owned_job_or_error(request, pk)
        if error:
            return error
        return Response(ExportJobSerializer(job).data, headers={"Cache-Control": "private, no-store"})


class ExportJobDownloadView(APIView):
    """Lock through opening the file and recording the start, then stream outside the transaction."""

    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def get(self, request, pk, *args, **kwargs):
        job, error = _get_owned_job_or_error(request, pk, for_download=True)
        if error:
            return error
        if job.status != ExportJobStatus.COMPLETED:
            return Response(
                {"error": "Export is not ready."}, status=status.HTTP_404_NOT_FOUND,
            )
        try:
            artifact = job.result_file.open("rb") if job.result_file and not job.expired else None
        except FileNotFoundError:
            artifact = None
        if artifact is None:
            return Response(
                {
                    "error": (
                        "The export download has expired. "
                        "Prepare a new export to get current data."
                    )
                },
                status=status.HTTP_410_GONE,
            )

        filename = EXPORT_DEFINITIONS[job.export_type].filename(job.params)
        if job.export_type == ExportType.PARTICIPANT_DATA and request.method != "HEAD":
            try:
                record_audit_event(
                    request=request, action_category=EXPORT_DEFINITIONS[job.export_type].audit_category,
                    action_type="participant_data_export.downloaded",
                    target_type="exports.ExportJob", target=job, target_id=str(job.pk),
                    target_display=job.zev.name, summary="Started downloading a participant data export.",
                    metadata={"participant_id": str(job.participant_id)},
                )
            except Exception:
                artifact.close()
                raise
        response = FileResponse(
            artifact,
            content_type="application/zip",
            as_attachment=True,
            filename=sanitize_filename(filename),
        )
        response["Cache-Control"] = "private, no-store"
        return response
