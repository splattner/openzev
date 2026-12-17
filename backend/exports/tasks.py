"""Celery tasks for the export job lifecycle.

``run_export_job`` executes one claimed job; ``sweep_export_jobs`` deletes
expired artifacts and recovers jobs a killed worker left ``running``. Sweeping
runs on the beat schedule and opportunistically at the start of every job run,
so deployments without a beat process still clean up while jobs execute.
"""

import logging
from datetime import timedelta

from billiard.exceptions import SoftTimeLimitExceeded
from celery import shared_task
from django.conf import settings
from django.core.files import File
from django.core.files.base import ContentFile
from django.db import models, transaction
from django.utils import timezone as djtimezone

from audit.models import AuditEventSource, AuditEventStatus
from audit.services import record_audit_event
from config.logging import Event
from .exporters import EXPORT_DEFINITIONS, ExportNotPossibleError, render_export
from .models import ExportJob, ExportJobStatus, ExportType
from .scope import lock_export_participant, still_authorized

logger = logging.getLogger(__name__)

# Safe, user-visible summary of a job that died without producing a file.
_STALE_RUNNING_MESSAGE = (
    "The export did not finish. Prepare a new export to try again."
)
_ACCESS_LOST = "This participant export is no longer available."

# ── Time budgets ────────────────────────────────────────────────────────────
# These decorate the Celery task, so they must be import-time constants: a
# soft limit at EXPORT_RUNNER_TIMEOUT_S and a hard limit a grace above it.
# The sweep cutoffs sit above both so it never fails a job still within its
# own limits (a lost ``queued`` job gets far longer than any backlog).
_RUNNER_SOFT_LIMIT_S = int(getattr(settings, "EXPORT_RUNNER_TIMEOUT_S", 1800))
_RUNNER_HARD_GRACE_S = 900
_RUNNER_HARD_LIMIT_S = _RUNNER_SOFT_LIMIT_S + _RUNNER_HARD_GRACE_S
_SWEEP_RUNNING_GRACE_S = 900
_SWEEP_QUEUED_CUTOFF_S = 4 * 60 * 60


def _audit_best_effort(job, *, action_type, category, summary, status, metadata=None):
    """Record a job audit event without ever replacing the original outcome.

    The audit log is a side channel: a write failure must not turn a completed
    export into an error, nor mask the exception a failed job is about to
    re-raise.
    """
    definition = EXPORT_DEFINITIONS[job.export_type]
    try:
        record_audit_event(
            action_category=category,
            action_type=action_type,
            target_type="exports.ExportJob",
            target=job,
            target_id=str(job.pk),
            target_display=definition.display_for(job.zev, job.params),
            summary=summary,
            status=status,
            user=job.requester,
            zev=job.zev,
            source=AuditEventSource.CELERY,
            metadata=metadata or {},
        )
    except Exception:  # noqa: BLE001
        logger.exception(Event.AUDIT_FAILED, extra={"job_id": job.pk, "zev_id": job.zev_id})


def _delete_orphaned_file(job, stored_name) -> None:
    """Best-effort removal of a file just written; failures are logged only."""
    try:
        if stored_name:
            job.result_file.storage.delete(stored_name)
    except Exception:  # noqa: BLE001
        logger.exception(Event.EXPORT_CLEANUP_FAILED, extra={"job_id": job.pk, "zev_id": job.zev_id})


def _mark_failed(job, message: str, *, code="", guard=None) -> bool:
    """Fail only the running job or a row that still meets the sweep cutoff."""
    queryset = ExportJob.objects.filter(pk=job.pk)
    if guard is None:
        guard = models.Q(status=ExportJobStatus.RUNNING)
    return queryset.filter(guard).update(
        status=ExportJobStatus.FAILED,
        error_message=message[:500],
        error_code=code,
    ) == 1


def execute_export_job(job_id: str) -> dict | None:
    """Claim and execute one queued export job.

    Returns the outcome counts, or ``None`` when the claim was lost: the job
    was no longer ``queued`` (duplicate task delivery — the first claim wins)
    or the sweep failed it while the render was running. Raises on failure
    after the job row and audit trail have recorded it.
    """
    now = djtimezone.now()
    claimed = ExportJob.objects.filter(
        pk=job_id, status=ExportJobStatus.QUEUED,
    ).update(status=ExportJobStatus.RUNNING, started_at=now)
    if not claimed:
        return None

    try:
        sweep_export_jobs_impl()
    except Exception:  # noqa: BLE001 - cleanup must never abort the job
        logger.exception(Event.EXPORT_CLEANUP_FAILED, extra={"job_id": job_id})

    job = ExportJob.objects.select_related("zev", "requester").get(pk=job_id)
    definition = EXPORT_DEFINITIONS[job.export_type]
    action_prefix = definition.audit_prefix
    category = definition.audit_category
    personal = job.export_type == ExportType.PARTICIPANT_DATA
    stored_name = None
    failure_event = Event.EXPORT_FAILED
    try:
        if personal and not still_authorized(job):
            raise ExportNotPossibleError(_ACCESS_LOST, code="access_lost")
        result = render_export(job)
        failure_event = Event.EXPORT_STORAGE_FAILED
        storage_name = f"{job.export_type}-{job.pk}.zip"
        payload = result.payload
        content = ContentFile(payload) if isinstance(payload, bytes) else File(payload)
        with content:
            job.result_file.save(storage_name, content, save=False)
            stored_name = job.result_file.name

        failure_event = Event.EXPORT_PUBLISH_FAILED
        # A grant can disappear during rendering. A sweep can also win
        # before publication, so only a running job can claim the file.
        with transaction.atomic():
            if personal and (
                not lock_export_participant(job.zev_id, job.participant_id) or not still_authorized(job)
            ):
                raise ExportNotPossibleError(_ACCESS_LOST, code="access_lost")
            completed_at = djtimezone.now()
            published = ExportJob.objects.filter(
                pk=job.pk, status=ExportJobStatus.RUNNING,
            ).update(
                status=ExportJobStatus.COMPLETED,
                completed_at=completed_at,
                file_expires_at=completed_at + timedelta(
                    hours=int(getattr(settings, "EXPORT_RETENTION_HOURS", 24))
                ),
                result_file=stored_name,
                generated_count=result.generated_count,
                omitted_count=result.omitted_count,
                redacted_count=result.redacted_count,
                error_code="",
                omitted_participant_ids=result.omitted_ids,
                error_message="",
            )
    except SoftTimeLimitExceeded:
        _delete_orphaned_file(job, stored_name)
        logger.exception(Event.EXPORT_FAILED, extra={"job_id": job.pk, "zev_id": job.zev_id})
        _mark_failed(job, _STALE_RUNNING_MESSAGE)
        _audit_best_effort(
            job, action_type=f"{action_prefix}.failed", category=category,
            summary=f"Export for ZEV {job.zev.name} was interrupted by its time limit.",
            status=AuditEventStatus.FAILED, metadata={"error": "soft time limit"},
        )
        raise
    except ExportNotPossibleError as exc:
        _delete_orphaned_file(job, stored_name)
        logger.exception(Event.EXPORT_FAILED, extra={"job_id": job.pk, "zev_id": job.zev_id})
        _mark_failed(job, str(exc), code=exc.code)
        _audit_best_effort(
            job, action_type=f"{action_prefix}.failed", category=category,
            summary=f"Export failed for ZEV {job.zev.name}: {exc}.",
            status=AuditEventStatus.FAILED, metadata={"error": str(exc)},
        )
        raise
    except Exception:
        _delete_orphaned_file(job, stored_name)
        logger.exception(failure_event, extra={"job_id": job.pk, "zev_id": job.zev_id})
        _mark_failed(job, "Could not generate the export.")
        _audit_best_effort(
            job, action_type=f"{action_prefix}.failed", category=category,
            summary=f"Export failed for ZEV {job.zev.name}.",
            status=AuditEventStatus.FAILED,
        )
        raise

    if not published:
        # A sweep already failed the job while the render ran on — discard the
        # artifact and do not resurrect the job.
        logger.warning(Event.EXPORT_DISCARDED, extra={"job_id": job.pk, "zev_id": job.zev_id})
        _delete_orphaned_file(job, stored_name)
        return None

    partial = bool(result.omitted_count or result.redacted_count)
    logger.info(Event.EXPORT_COMPLETED, extra={
        "job_id": job.pk, "zev_id": job.zev_id, "generated": result.generated_count,
        "omitted": result.omitted_count,
    })
    _audit_best_effort(
        job,
        action_type=f"{action_prefix}.completed",
        category=category,
        summary=definition.completed_summary_for(job.zev, job.params, result),
        status=AuditEventStatus.SUCCESS,
        metadata={
            "generated_count": result.generated_count,
            "omitted_count": result.omitted_count,
            "partial": partial,
            **({"redacted_count": result.redacted_count} if personal else {}),
            "omitted_participant_ids": result.omitted_ids,
        },
    )
    return {
        "generated_count": result.generated_count,
        "omitted_count": result.omitted_count,
    }


@shared_task(
    bind=True,
    soft_time_limit=_RUNNER_SOFT_LIMIT_S,
    time_limit=_RUNNER_HARD_LIMIT_S,
)
def run_export_job(self, job_id: str):
    """Execute one export job (see :func:`execute_export_job`)."""
    return execute_export_job(job_id)


def revoke_participant_exports(participant, now):
    """Revoke every requester's personal ZIP while the membership is locked."""
    jobs = ExportJob.objects.filter(export_type=ExportType.PARTICIPANT_DATA, participant=participant)
    stopped = jobs.filter(status__in=[ExportJobStatus.QUEUED, ExportJobStatus.RUNNING]).update(
        status=ExportJobStatus.FAILED, error_code="access_lost", error_message=_ACCESS_LOST,
    )
    expired = jobs.filter(status=ExportJobStatus.COMPLETED, file_expires_at__gt=now).update(file_expires_at=now)
    # The audit or last-manager check may still roll back. Keep the filename
    # until deletion succeeds so the regular sweep can retry a storage failure.
    transaction.on_commit(lambda: delete_expired_files(jobs, now), robust=True)
    return stopped + expired


def delete_expired_files(jobs, now) -> int:
    """Delete expired files in scope, leaving failed deletions for the next sweep."""
    expired_jobs = jobs.filter(
        models.Q(file_expires_at__lte=now)
        | models.Q(export_type=ExportType.PARTICIPANT_DATA, file_expires_at__isnull=True),
        status=ExportJobStatus.COMPLETED,
    ).exclude(result_file="").exclude(result_file__isnull=True)
    files_deleted = 0
    for job in expired_jobs:
        file_name = job.result_file.name
        try:
            job.result_file.delete(save=False)
        except Exception:  # noqa: BLE001
            logger.exception(Event.EXPORT_CLEANUP_FAILED, extra={"job_id": job.pk, "zev_id": job.zev_id})
            continue
        # Guarded update: only clear a name that still points at this file.
        ExportJob.objects.filter(pk=job.pk, result_file=file_name).update(result_file="")
        files_deleted += 1
    return files_deleted


def sweep_export_jobs_impl() -> dict:
    """Delete expired artifacts and fail jobs that can no longer finish."""
    now = djtimezone.now()

    files_deleted = delete_expired_files(ExportJob.objects.all(), now)

    stale_running_cutoff = now - timedelta(
        seconds=_RUNNER_HARD_LIMIT_S + _SWEEP_RUNNING_GRACE_S,
    )
    stale_queued_cutoff = now - timedelta(seconds=_SWEEP_QUEUED_CUTOFF_S)
    stale_jobs = list(
        ExportJob.objects.filter(
            models.Q(status=ExportJobStatus.RUNNING, started_at__lte=stale_running_cutoff)
            | models.Q(status=ExportJobStatus.QUEUED, created_at__lte=stale_queued_cutoff)
        ).select_related("zev", "requester")
    )
    stale_failed = 0
    for job in stale_jobs:
        # Re-check the stale criteria inside the UPDATE: a worker may have
        # claimed the job after the SELECT, and failing it now would kill a
        # healthy run. Only transitions that happen are counted and audited.
        if job.status == ExportJobStatus.RUNNING:
            still_stale = models.Q(
                pk=job.pk,
                status=ExportJobStatus.RUNNING,
                started_at__lte=stale_running_cutoff,
            )
        else:
            still_stale = models.Q(
                pk=job.pk,
                status=ExportJobStatus.QUEUED,
                created_at__lte=stale_queued_cutoff,
            )
        if not _mark_failed(job, _STALE_RUNNING_MESSAGE, guard=still_stale):
            continue
        definition = EXPORT_DEFINITIONS[job.export_type]
        _audit_best_effort(
            job,
            action_type=f"{definition.audit_prefix}.failed",
            category=definition.audit_category,
            summary=f"Export for ZEV {job.zev.name} was marked failed after it stalled.",
            status=AuditEventStatus.FAILED,
            metadata={"stale": True},
        )
        stale_failed += 1

    return {"files_deleted": files_deleted, "stale_failed": stale_failed}


@shared_task
def sweep_export_jobs() -> dict:
    """Periodic cleanup for export artifacts (see :func:`sweep_export_jobs_impl`)."""
    return sweep_export_jobs_impl()
