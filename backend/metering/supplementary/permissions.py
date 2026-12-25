"""Permissions for supplementary sources (energy data spec §3).

The participant who connected a source controls its credentials, push
tokens, tests, sync and uploads. Community managers can enable, disable,
disconnect, purge or delete the source. Viewers have read access only.
Managers have owner rights on ZEV-held sources. Admins have all capabilities.

A participant needs a personal assignment on the Swiss civil date of
connection (ADR 0026). Community allocations describe multiple households.
"""

from __future__ import annotations

from django.http import Http404
from django.utils import timezone
from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.models import FeatureFlag
from allocation.validity import active_on
from zev import access
from zev.models import AllocationMode, MeteringPoint, MeteringPointAssignment, Participant

#: What a manager may do to a participant's source. The serializer limits their update to ``enabled``.
MANAGER_ACTIONS = frozenset({"partial_update", "destroy", "disconnect", "purge"})


def feature_enabled() -> bool:
    return FeatureFlag.is_enabled(FeatureFlag.SUPPLEMENTARY_ENERGY_DATA_ENABLED)


def live_feature_enabled() -> bool:
    """The live flag is effective only while the energy data feature is too (SPEC-live §3)."""
    return feature_enabled() and FeatureFlag.is_enabled(FeatureFlag.LIVE_ENERGY_DATA_ENABLED)


def require_feature() -> None:
    """The feature answers ``404`` while its flag is off, as if the endpoints did not exist."""
    if not feature_enabled():
        raise Http404


def holder_participant(user, metering_point: MeteringPoint) -> Participant | None:
    """The participant behind ``user`` who personally holds ``metering_point`` today, if any."""
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    assignment = (
        active_on(
            MeteringPointAssignment.objects.filter(
                metering_point=metering_point,
                participant__user=user,
                allocation_mode=AllocationMode.PERSONAL,
            ),
            timezone.localdate(),
        )
        .select_related("participant")
        .first()
    )
    return assignment.participant if assignment else None


def personally_held_today(metering_point: MeteringPoint, on=None) -> bool:
    """Does anybody hold ``metering_point`` personally on ``on`` (today)? Community mode does not count."""
    return active_on(
        MeteringPointAssignment.objects.filter(
            metering_point=metering_point, allocation_mode=AllocationMode.PERSONAL
        ),
        on or timezone.localdate(),
    ).exists()


def is_owner(user, source) -> bool:
    return (
        user.is_authenticated and source.participant_id is not None and source.participant.user_id == user.pk
    )


def role_for(user, source) -> str:
    """``admin``, ``owner``, ``manager``, ``viewer`` or ``none`` for ``user`` on ``source``."""
    if user.is_admin:
        return "admin"
    if is_owner(user, source):
        return "owner"
    zev = source.zev
    if access.can_manage(user, zev):
        # Nobody else owns a ZEV-held source, so the ZEV's managers do.
        return "owner" if source.held_by == "zev" else "manager"
    if access.can_view(user, zev):
        return "viewer"
    return "none"


class SupplementarySourcePermission(BasePermission):
    """Authenticated callers only; the per-action rules are object-level."""

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated)

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True
        role = role_for(request.user, obj)
        return role in ("admin", "owner") or (role == "manager" and getattr(view, "action", None) in MANAGER_ACTIONS)
