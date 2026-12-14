"""Access to annual statements and to single-membership disclosure jobs."""

from django.db.models import F, Q

from zev import access
from zev.models import Participant

from .models import ExportJob, ExportType


def can_request(user, zev, export_type):
    if not user or not user.is_active:
        return False
    if export_type == ExportType.PARTICIPANT_DATA:
        return access.can_manage(user, zev) and (user.is_admin or not zev.is_disabled)
    return access.can_view(user, zev)


def exportable_participants(zev_id):
    """Ended memberships are eligible until their contact details are removed."""
    return Participant.objects.filter(zev_id=zev_id, party__zev_id=zev_id, anonymized_at__isnull=True)


def lock_export_participant(zev_id, participant_id):
    """Lock only the membership. Release it before rendering or streaming."""
    rows = exportable_participants(zev_id).filter(pk=participant_id).select_for_update(of=("self",))
    return rows.order_by("pk").values_list("pk", flat=True).first() is not None


def scoped_jobs(user):
    """Apply both access levels before list filters and the latest-job limit."""
    if not user or not user.is_active:
        return ExportJob.objects.none()
    annual = Q(export_type=ExportType.ANNUAL_STATEMENTS, participant__isnull=True)
    personal = Q(
        export_type=ExportType.PARTICIPANT_DATA,
        participant__zev_id=F("zev_id"),
        participant__party__zev_id=F("zev_id"),
        participant__anonymized_at__isnull=True,
    )
    if not user.is_admin:
        annual &= Q(zev_id__in=access.viewable_zev_ids(user))
        personal &= Q(zev_id__in=access.managed_zev_ids(user), zev__disabled_at__isnull=True)
    return ExportJob.objects.filter(annual | personal, requester=user)


def matches_binding(job):
    return job.export_type != ExportType.PARTICIPANT_DATA or (
        job.participant_id is not None and job.params == {"participant_id": str(job.participant_id)}
    )


def still_authorized(job):
    """Re-read both the job and requester. A worker can outlive a grant or account."""
    current = ExportJob.objects.select_related("requester").filter(
        pk=job.pk, export_type=job.export_type, zev_id=job.zev_id,
        participant_id=job.participant_id, requester_id=job.requester_id,
    ).first()
    return (
        current is not None and matches_binding(job) and matches_binding(current)
        and current.file_expires_at is None
        and scoped_jobs(current.requester).filter(pk=job.pk).exists()
    )
