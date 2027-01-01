"""Expire backup files and recover stalled jobs (backup and restore spec §6.4).

At each destination, keep the newest ``retention_count`` completed backups
per scope and ZEV. Zero keeps all. Pre-restore safety backups expire by
date under ``BACKUP_SAFETY_RETENTION_DAYS`` and do not count toward that limit.

Skip files in use by a restore or verification. Keep job history after
deleting files and continue the sweep if a destination is unreachable.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from datetime import timedelta
from uuid import UUID

from django.conf import settings
from django.db import transaction
from django.db.models import Case, F, When
from django.utils import timezone

from audit.models import AuditActionCategory, AuditEventSource
from audit.services import record_audit_event

from config.job_alerts import mark_job_failed
from config.logging import Event
from .models import (
    BackupDestination,
    BackupJob,
    BackupJobScope,
    BackupJobStatus,
    BackupJobTrigger,
    RestoreJob,
)
from .storage import DestinationError, delete_from_destination

logger = logging.getLogger(__name__)

ACTION_ARTIFACT_DELETED = "backup.artifact_deleted"

REASON_RETENTION = "retention"
REASON_EXPIRED = "expired"
REASON_MANUAL = "manual"

STEPS = ("expired", "retention", "stalled")

# Give workers time beyond the task limit. A synchronous CLI operation
# can still be running when the sweep withdraws its claim.
_GRACE_S = 900
_QUEUED_CUTOFF_S = 4 * 60 * 60


def hard_limit_s() -> int:
    return int(settings.BACKUP_RUNNER_TIMEOUT_S) + _GRACE_S


def _active_restores():
    return RestoreJob.objects.filter(status__in=(BackupJobStatus.QUEUED, BackupJobStatus.RUNNING))


def protected_ids() -> set:
    """Protect both the restore input and the safety copy until the restore settles."""
    used = {
        job_id for pair in _active_restores().values_list("source_backup_id", "safety_backup_id")
        for job_id in pair if job_id
    }
    used |= set(BackupJob.objects.filter(verify_started_at__isnull=False).values_list("pk", flat=True))
    return used


def delete_artifact(job, *, reason: str, source: str = AuditEventSource.CELERY, user=None, kept=None) -> bool | None:
    """Delete ``job``'s file, record it on the row, and audit it.

    Returns whether a file was actually removed (``False``: it was already gone,
    which still counts as deleted). Return ``None`` if no longer eligible.
    Raises ``DestinationError`` when the destination cannot be reached, leaving
    the row untouched so the next sweep tries again.
    """
    # Serialize this file with verification and restore claims. Sharing the
    # destination lock with manual deletions also protects the retained set.
    with transaction.atomic():
        job = BackupJob.objects.select_for_update().defer("manifest_json").get(pk=job.pk)
        if not job.artifact_available or job.pk in protected_ids():
            return None
        destination = BackupDestination.objects.select_for_update(no_key=True).filter(pk=job.destination_id).first()
        if reason == REASON_RETENTION:
            # Policy or survivors may have changed during an earlier deletion.
            # Skip a stale decision and let the next sweep replan.
            if not kept or not destination or destination.retention_count != len(kept):
                return None
            if destination.jobs.filter(pk__in=kept, artifact_deleted_at__isnull=True).count() != len(kept):
                return None
        existed = delete_from_destination(destination, job.archive_location)
        BackupJob.objects.filter(pk=job.pk).update(
            artifact_deleted_at=timezone.now(), artifact_deleted_reason=reason,
        )
    try:
        record_audit_event(
            action_category=AuditActionCategory.SYSTEM,
            action_type=ACTION_ARTIFACT_DELETED,
            target_type="backups.BackupJob",
            target=job,
            target_id=str(job.pk),
            target_display=job.archive_name or f"{job.scope} backup",
            summary=f"Backup file deleted ({reason}): {job.archive_name}.",
            user=user,
            zev=job.zev,
            source=source,
            metadata={"reason": reason, "location": job.archive_location, "already_gone": not existed},
        )
    except Exception:  # noqa: BLE001 - the file is gone either way
        logger.exception(Event.AUDIT_FAILED, extra={"job_id": job.pk})
    return existed


def _expired(now, in_use):
    return [
        # A backup with no destination (written with ``--path``, or its destination
        # was deleted) is not ours to delete: nothing says where its file may live.
        (job, None) for job in BackupJob.objects.only("id", "archive_name").filter(
            status=BackupJobStatus.COMPLETED, artifact_deleted_at__isnull=True, file_expires_at__lte=now,
            destination__isnull=False,
        )
        if job.pk not in in_use
    ]


def _retention_key(job: BackupJob) -> tuple[str, UUID | None] | None:
    """Only count identifiable community archives the restore picker can use."""
    if job.scope == BackupJobScope.INSTANCE:
        return job.scope, None
    manifest = job.community_manifest
    if not isinstance(manifest, dict) or manifest.get("kind") != "backup" or manifest.get("scope") != "zev":
        return None
    entries = manifest.get("zevs")
    if not isinstance(entries, list) or len(entries) != 1 or not isinstance(entries[0], dict):
        return None
    entry = entries[0]
    try:
        archived = UUID(str(manifest.get("zev_id")))
    except ValueError:
        return None
    # The restore API looks up the exact canonical id. Purging clears only the FK.
    if (
        entry.get("id") != str(archived) or manifest["zev_id"] != str(archived)
        or not isinstance(entry.get("name"), str) or (job.zev_id and job.zev_id != archived)
    ):
        return None
    return job.scope, archived


def _beyond_retention(in_use):
    doomed = []
    for destination in BackupDestination.objects.filter(retention_count__gt=0):
        kept = defaultdict(list)
        newest_first = (
            BackupJob.objects.only("id", "archive_name", "scope", "zev_id")
            .annotate(community_manifest=Case(When(scope=BackupJobScope.ZEV, then=F("manifest_json"))))
            .filter(destination=destination, status=BackupJobStatus.COMPLETED, artifact_deleted_at__isnull=True)
            .exclude(trigger=BackupJobTrigger.PRE_RESTORE)
            .order_by("-completed_at", "-created_at", "-pk")
        )
        for job in newest_first.iterator(chunk_size=16):
            key = _retention_key(job)
            if key is None:
                continue
            if len(kept[key]) < destination.retention_count:
                kept[key].append(job.pk)
            elif job.pk not in in_use:
                del job.community_manifest
                doomed.append((job, kept[key]))
    return doomed


def _fail_stalled(now, report) -> None:
    """Fail jobs a killed worker left ``queued`` or ``running``, and clear dead verification claims."""
    running_cutoff = now - timedelta(seconds=hard_limit_s())
    queued_cutoff = now - timedelta(seconds=_QUEUED_CUTOFF_S)
    for model, noun in ((BackupJob, "backup"), (RestoreJob, "restore")):
        stuck = model.objects.filter(status=BackupJobStatus.RUNNING, started_at__lt=running_cutoff)
        lost = model.objects.filter(status=BackupJobStatus.QUEUED, created_at__lt=queued_cutoff)
        for queryset, message in (
            (stuck, f"The {noun} did not finish: the worker stopped before it could report."),
            (lost, f"The {noun} was never started. Run it again."),
        ):
            for job in list(queryset):
                if report["dry_run"]:
                    report["stalled"].append(str(job.pk))
                    continue
                changed = model.objects.filter(pk=job.pk, status=job.status).update(
                    status=BackupJobStatus.FAILED, completed_at=now, error_message=message,
                )
                if changed:
                    report["stalled"].append(str(job.pk))
                    logger.warning(Event.JOB_STALLED, extra={"job_id": job.pk})
    dead_claims = BackupJob.objects.filter(verify_started_at__lt=running_cutoff)
    if not report["dry_run"]:
        failed_checks = dead_claims.update(
            verify_started_at=None, verification_ok=False, verified_at=now,
            verification_message="The check did not finish: the worker stopped before it could report.",
        )
        if failed_checks or report["stalled"]:
            mark_job_failed(job="backups.tasks.sweep_backup_artifacts")


def sweep(*, steps=STEPS, dry_run: bool = False, source: str = AuditEventSource.CELERY) -> dict:
    """Run the requested steps and report what was (or, for ``dry_run``, would be) done.

    ``{"expired": [...], "retention": [...], "stalled": [...], "errors": n, "dry_run": bool}``
    where the first two list archive names.
    """
    now = timezone.now()
    report: dict = {"expired": [], "retention": [], "stalled": [], "errors": 0, "dry_run": dry_run}
    in_use = protected_ids()

    for step, reason, jobs in (
        ("expired", REASON_EXPIRED, lambda: _expired(now, in_use)),
        ("retention", REASON_RETENTION, lambda: _beyond_retention(in_use)),
    ):
        if step not in steps:
            continue
        for job, kept in jobs():
            if dry_run:
                report[step].append(job.archive_name)
                continue
            try:
                if delete_artifact(job, reason=reason, source=source, kept=kept) is not None:
                    report[step].append(job.archive_name)
            except DestinationError as exc:
                report["errors"] += 1
                logger.warning(Event.BACKUP_SWEEP_FAILED, exc_info=exc, extra={
                    "job_id": job.pk, "error_code": "destination_unavailable",
                })
            except Exception:  # noqa: BLE001 - one bad row must not stop the sweep
                report["errors"] += 1
                logger.exception(Event.BACKUP_SWEEP_FAILED, extra={"job_id": job.pk})

    if report["errors"]:
        mark_job_failed(job="backups.tasks.sweep_backup_artifacts")
    if "stalled" in steps:
        _fail_stalled(now, report)
    return report
