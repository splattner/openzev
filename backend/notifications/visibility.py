"""Check the recipient's access when reading notifications.

Hide notices for disabled ZEVs and for management or participant access
the recipient has lost. Restoring access makes retained notices visible again.
"""

from django.db.models import Q

from zev import access

from .models import Notification, NotificationAudience


def visible_to(user):
    """The notifications ``user`` may see now, newest first."""
    if user is None or not getattr(user, "is_authenticated", False):
        return Notification.objects.none()
    as_manager = Q(audience=NotificationAudience.MANAGER, zev_id__in=access.managed_zev_ids(user))
    as_participant = Q(
        audience=NotificationAudience.PARTICIPANT, participant__user=user
    ) & access.live_participant_q("participant__")
    return Notification.objects.filter(recipient=user, zev__disabled_at__isnull=True).filter(
        as_manager | as_participant
    )
