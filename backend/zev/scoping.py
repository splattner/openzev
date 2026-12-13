"""Scope DRF reads and writes by ZEV relationship (ADR 0027).

Reads combine the ZEVs an account can view with rows available through its
participant links. The document inbox preserves access to delivered copies
after participation ends or the ZEV is disabled (ADR 0045).

Writes require management access to both the existing object and its
destination. DRF skips object permissions on create, so the mixin also
checks the submitted relationship (#424). Admins bypass these restrictions.
"""

from django.db.models import Q
from rest_framework import serializers
from rest_framework.permissions import SAFE_METHODS

from config.query_params import parse_optional_uuid

from . import access


def assert_zev_not_disabled(user, zev):
    """Reject writes to disabled ZEVs unless the user is an admin."""
    if not user.is_admin and zev is not None and zev.disabled_at is not None:
        raise serializers.ValidationError(
            {"detail": "This ZEV is disabled. Ask an admin to re-enable it first."}
        )


class ZevScopedQuerySetMixin:
    """Mixin for DRF viewsets that scopes reads and writes by ZEV relationship.

    Class attributes:

    - ``zev_lookup``: ORM path from the model to its ``Zev``, e.g.
      ``"metering_point__zev"``; ``""`` for the ZEV viewset, whose model *is*
      the ZEV.
    - ``participant_path``: ORM path from the model to the ``Participant`` it
      belongs to, e.g. ``"participant"`` or ``"assignments__participant"``;
      ``""`` when the model is ``Participant``. ``None`` means a participant
      link alone grants no access.
    - ``participant_distinct``: set to ``True`` when the participant path
      traverses a to-many relation and may produce duplicate rows.
    - ``participant_visible``: an optional ``Q`` a row must also match to be
      visible through a participant link (e.g. an inbox document must not
      have been withdrawn). This does not restrict grants or admins.
    - ``participant_access_survives_end``: ``True`` when a participant keeps
      seeing these rows after their participation ends (e.g. inbox documents).
    - ``participant_survives_disabled_zev``: ``True`` when a participant keeps
      seeing these rows although their ZEV is disabled. Only the document inbox
      sets it (ADR 0045): what was delivered stays readable, live data does not.
    - ``viewer_allowed_actions``: action names that use an unsafe method but
      only read (a ZIP of PDFs), so a viewer may call them.
    - ``scope_parent_path``: attribute chain from a write payload to the ZEV
      the object would belong to. The first element is the key in
      ``validated_data``; any further elements walk from that object to its
      ``Zev``. ``("zev",)`` means the payload carries the ZEV itself;
      ``("metering_point", "zev")`` means it carries a metering point whose
      ``.zev`` is the one that matters. ``None`` disables the write check.
    """

    zev_lookup: str
    participant_path: str | None = None
    participant_distinct: bool = False
    participant_visible: Q | None = None
    participant_access_survives_end: bool = False
    participant_survives_disabled_zev: bool = False
    viewer_allowed_actions: frozenset[str] = frozenset()
    scope_parent_path: tuple[str, ...] | None = None

    def scope_queryset(self, qs):
        """Apply the optional ZEV filter within the caller's scope (#411).
        Naming an inaccessible ZEV therefore returns no rows.
        """
        return self._narrow_by_zev_id(self._scope_by_relation(qs))

    def is_write_request(self) -> bool:
        """An unsafe method that is not one of the read-only exceptions."""
        if self.request.method in SAFE_METHODS:
            return False
        return getattr(self, "action", None) not in self.viewer_allowed_actions

    def _scope_by_relation(self, qs):
        user = self.request.user
        if user.is_admin:
            return qs
        if self.is_write_request():
            # Keep disabled ZEVs here so the write checks can explain the refusal.
            return self._filter_distinct(qs, self._zev_in(access.managed_zev_ids(user)))
        # Managers and viewers retain read access when a ZEV is disabled.
        condition = self._zev_in(access.viewable_zev_ids(user))
        participant = self._participant_q(user)
        if participant is not None:
            condition |= participant
        return self._filter_distinct(qs, condition)

    def _filter_distinct(self, qs, condition):
        qs = qs.filter(condition)
        return qs.distinct() if self.participant_distinct else qs

    def _zev_in(self, zev_ids) -> Q:
        return Q(**{f"{self.zev_lookup}__in" if self.zev_lookup else "pk__in": zev_ids})

    def _participant_prefix(self) -> str:
        return f"{self.participant_path}__" if self.participant_path else ""

    def _participant_q(self, user):
        """Rows reached through the caller's own participant records, or ``None``."""
        if self.participant_path is None:
            return None
        prefix = self._participant_prefix()
        condition = Q(**{f"{prefix}user": user})
        if not self.participant_survives_disabled_zev:
            condition &= self._not_disabled_q()
        if not self.participant_access_survives_end:
            condition &= access.live_participant_q(prefix)
        if self.participant_visible is not None:
            condition &= self.participant_visible
        return condition

    def _not_disabled_q(self) -> Q:
        """Exclude disabled ZEVs from participant access unless the view opts out."""
        lookup = f"{self.zev_lookup}__disabled_at" if self.zev_lookup else "disabled_at"
        return Q(**{f"{lookup}__isnull": True})

    def _narrow_by_zev_id(self, qs):
        zev_id = parse_optional_uuid(self.request.query_params.get("zev_id"), "zev_id")
        if zev_id is None:
            return qs
        lookup = f"{self.zev_lookup}__id" if self.zev_lookup else "id"
        return qs.filter(**{lookup: zev_id})

    # ── Write scoping ─────────────────────────────────────────────────────

    def resolve_scope_zev(self, validated_data):
        """The ZEV a written object would belong to, or ``None`` if not determinable.

        ``None`` means the payload does not name the parent — a PATCH that
        leaves the relation alone, say — so there is no move to check.
        """
        if not self.scope_parent_path:
            return None
        key, *rest = self.scope_parent_path
        target = validated_data.get(key)
        for attribute in rest:
            if target is None:
                return None
            target = getattr(target, attribute, None)
        return target

    def assert_within_scope(self, validated_data):
        """Check the destination ZEV on create and reassignment.

        DRF skips object permissions on create. Report the offending field
        without disclosing details about an inaccessible community.
        """
        target_zev = self.resolve_scope_zev(validated_data)
        if target_zev is None:
            return
        user = self.request.user
        if user.is_admin:
            return
        field = self.scope_parent_path[0]
        if not access.can_manage(user, target_zev):
            raise serializers.ValidationError(
                {field: ["You do not have access to the ZEV this would belong to."]}
            )
        if target_zev.disabled_at is not None:
            raise serializers.ValidationError(
                {field: ["This ZEV is disabled. Ask an admin to re-enable it first."]}
            )

    def _zev_of(self, instance):
        """The ``Zev`` an existing instance currently belongs to, via
        ``zev_lookup``.

        Unlike ``resolve_scope_zev`` (which reads a *payload*, and only sees
        a ZEV when the write names it), this walks the instance already in
        the database — the ZEV a ``PATCH`` that leaves the relation alone
        still writes into, or the ZEV a ``DELETE`` removes a row from.
        """
        if not self.zev_lookup:
            return instance
        target = instance
        for attribute in self.zev_lookup.split("__"):
            if target is None:
                return None
            target = getattr(target, attribute, None)
        return target

    def assert_target_not_disabled(self, instance):
        """Guard the existing row's ZEV, even when the payload omits its parent.

        CRUD hooks call this below; custom writes must call it before mutating.
        """
        if not self.request.user.is_admin:
            assert_zev_not_disabled(self.request.user, self._zev_of(instance))

    def perform_create(self, serializer):
        self.assert_within_scope(serializer.validated_data)
        super().perform_create(serializer)
        return serializer.instance

    def perform_update(self, serializer):
        self.assert_within_scope(serializer.validated_data)
        self.assert_target_not_disabled(serializer.instance)
        super().perform_update(serializer)
        return serializer.instance

    def perform_destroy(self, instance):
        self.assert_target_not_disabled(instance)
        super().perform_destroy(instance)
