from rest_framework.permissions import BasePermission, SAFE_METHODS

from . import access


class BaseZevScopedPermission(BasePermission):
    """Per-ZEV access for the ZEV, participant and metering-point viewsets.

    Managers can edit enabled ZEVs. Managers and viewers can read disabled
    ZEVs too. Participant links permit reads only where
    ``allow_participant_safe_methods`` is enabled (ADR 0027).
    """

    allow_participant_safe_methods = False

    def has_permission(self, request, view):
        user = request.user
        if not user.is_authenticated:
            return False
        if user.is_admin:
            return True
        if request.method in SAFE_METHODS:
            return self.allow_participant_safe_methods or bool(access.viewable_zev_ids(user))
        return bool(access.managed_zev_ids(user))

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_admin:
            return True
        zev = self._get_zev(obj)
        if zev is None:
            return False
        # DRF checks existing objects here. On create, assert_within_scope
        # checks the destination ZEV instead.
        if zev.disabled_at is not None and request.method not in SAFE_METHODS:
            return user.is_admin
        if request.method not in SAFE_METHODS:
            return access.can_manage(user, zev)
        if access.can_view(user, zev):
            return True
        if self.allow_participant_safe_methods:
            return zev.participants.filter(user=user).exists()
        return False

    def _get_zev(self, obj):
        from .models import Zev, Participant, MeteringPoint, MeteringPointAssignment, Party, ZevPartyRole, Building, PvPlane, NonImportedMeterId
        if isinstance(obj, Zev):
            return obj
        if isinstance(obj, (Participant, Party, ZevPartyRole, Building, NonImportedMeterId)):
            return obj.zev
        if isinstance(obj, MeteringPoint):
            return obj.zev
        if isinstance(obj, (MeteringPointAssignment, PvPlane)):
            return obj.metering_point.zev
        return None


class ZevManagementPermission(BaseZevScopedPermission):
    # Custom actions such as disable override the admin-only POST rule.
    ADMIN_ONLY_METHODS = frozenset({"POST"})

    def has_permission(self, request, view):
        if not super().has_permission(request, view):
            return False
        if request.method in self.ADMIN_ONLY_METHODS:
            return request.user.is_admin
        return True


class ZevDisablePermission(BaseZevScopedPermission):
    """Let managers and admins reach the disable action even on a disabled ZEV.

    The view reports a repeated request as 400 (already disabled). The usual
    write check would reject it as 403 before the view runs.
    """

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.is_admin:
            return True
        zev = self._get_zev(obj)
        return zev is not None and access.can_manage(user, zev)


class MeteringPointPermission(BaseZevScopedPermission):
    allow_participant_safe_methods = True


class MeteringPointAssignmentPermission(BaseZevScopedPermission):
    pass
