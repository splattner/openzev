"""Access combines an account's relationships in each ZEV (ADRs 0027 and 0028).

Active manager grants allow writes and viewer grants allow reads. Both
can be held directly or through current team membership.
An issuer or representative role also confers management while active,
through the party's account, a linked participation or a linked team.
Participant access to individual rows follows ``Participant.user``.

``can_manage`` and ``can_view`` include admins. The ID sets contain only the
account's own relationships, so callers filtering by ID must handle admins
separately.

The per-user cache expires on the next Swiss civil date (ADR 0026) or when
a grant, participant, party, role, team or membership change replaces
the process generation (see ``ZevConfig.ready``).
``invalidate`` clears one user's cache directly.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, timedelta

from django.core.exceptions import PermissionDenied
from django.db import connection, transaction
from django.db.models import Exists, OuterRef, Q
from django.http import Http404
from django.utils import timezone

from allocation.validity import active_on

from .locks import lock_participant_links
from .models import MANAGING_ROLES, Participant, Party, Team, TeamMembership, Zev, ZevAccessGrant, ZevAccessRole, ZevPartyRole

_CACHE_ATTR = "_zev_access_cache"
_generation = object()


@dataclass(slots=True)
class _AuditPaths:
    managed: dict[uuid.UUID, list] = field(default_factory=dict)
    viewed: dict[uuid.UUID, list] = field(default_factory=dict)
    fallback: dict | None = None


_audit_authority: ContextVar[dict[int, _AuditPaths] | None] = ContextVar("zev_audit_authority", default=None)


@contextmanager
def audit_access_scope():
    """Wrap authorization and audit together for one operation outside HTTP.

    Requests and individual MCP tool calls already open their own scope.
    """
    with _audit_authority.set(defaultdict(_AuditPaths)):
        yield


def bump_generation(**_kwargs) -> None:
    """Invalidate cached access decisions in this process."""
    global _generation
    # A read-modify-write counter can publish the same generation twice
    # under concurrent saves. Only identity matters to a cached decision.
    _generation = object()


def _today() -> date:
    return timezone.localdate()


def _memo(user) -> dict:
    today = _today()
    generation = _generation
    memo = getattr(user, _CACHE_ATTR, None)
    if memo is None or memo["day"] != today or memo["generation"] is not generation:
        memo = {"day": today, "generation": generation}
        setattr(user, _CACHE_ATTR, memo)
    return memo


def invalidate(user) -> None:
    """Forget what was memoised for ``user`` (after granting or revoking)."""
    if user is not None and hasattr(user, _CACHE_ATTR):
        delattr(user, _CACHE_ATTR)


def _is_account(user) -> bool:
    return user is not None and getattr(user, "is_authenticated", False) and user.pk is not None


def _grants_for(user):
    return ZevAccessGrant.objects.filter(Q(user=user) | Q(team__memberships__user=user))


def _team_source(pk, name, role, party_role=None):
    return {"team": str(pk), "name": name, "role": role, "party_role": party_role}


def audit_teams(user, zev):
    """Use the scoped authorization paths, or current grants outside a scope."""
    if not _is_account(user) or user.is_admin:
        return []
    authority = _audit_authority.get()
    zev_id = _zev_id(zev)
    if authority is None:
        return _grant_memo(user)["via_teams"].get(zev_id, [])

    # A direct-only management decision also takes precedence over a later read.
    paths = authority[user.pk]
    if zev_id in paths.managed:
        return paths.managed[zev_id]
    if zev_id in paths.viewed:
        return paths.viewed[zev_id]

    # Team administration can emit several events without a ZEV check.
    if paths.fallback is None:
        paths.fallback = _grant_memo(user)["via_teams"]
    return paths.fallback.get(zev_id, [])


def _grant_ids(user, *, for_management: bool, zev_id=None) -> frozenset:
    memo = _grant_memo(user)
    managed, viewable = memo["grants"]
    ids = managed if for_management else viewable
    if (authority := _audit_authority.get()) is not None:
        # A single-object check authorizes only its target. A queryset
        # filter uses the whole returned set, which can span several ZEVs.
        paths = authority[user.pk]
        checked = paths.managed if for_management else paths.viewed
        sources = memo["via_teams"]
        if zev_id is None:
            checked.update((pk, sources.get(pk, [])) for pk in ids)
        elif zev_id in ids:
            checked[zev_id] = sources.get(zev_id, [])
    return ids


def _grant_memo(user) -> dict:
    memo = _memo(user)
    if "grants" not in memo:
        managed, viewable = set(), set()
        sources = {}
        rows = active_on(_grants_for(user), memo["day"]).values_list("zev_id", "role", "team_id", "team__name")
        for zev_id, role, team_id, name in rows:
            if team_id:
                sources.setdefault(zev_id, []).append(_team_source(team_id, name, role))
            viewable.add(zev_id)
            if role == ZevAccessRole.MANAGER:
                managed.add(zev_id)
        for row in role_holdings(user, memo["day"]).select_related("party__team"):
            managed.add(row.zev_id)
            viewable.add(row.zev_id)
            if row.via_team:
                team = row.party.team
                sources.setdefault(row.zev_id, []).append(_team_source(team.pk, team.name, ZevAccessRole.MANAGER, row.role))
        memo["via_teams"] = sources
        memo["grants"] = (frozenset(managed), frozenset(viewable))
    return memo


def _party_of_account_q(user, prefix: str = "") -> Q:
    """Parties linked through their login, participations or organisation team."""
    return (Q(**{f"{prefix}user": user}) | Q(**{f"{prefix}participations__user": user})
            | Q(**{f"{prefix}team_id__in": user.team_memberships.values("team_id")}))


def role_holdings(user, day: date | None = None):
    """The account's managing role rows in effect on ``day`` (issuer, representative)."""
    rows = ZevPartyRole.objects.filter(role__in=MANAGING_ROLES).filter(_party_of_account_q(user, "party__"))
    return active_on(rows, day or _today()).annotate(
        via_team=Exists(TeamMembership.objects.filter(team_id=OuterRef("party__team_id"), user=user)),
        via_account=Q(party__user=user) | Exists(
            Participant.objects.filter(party_id=OuterRef("party_id"), user=user)
        ),
    ).distinct()


def holds_managing_role_ever(user) -> bool:
    """Whether the account has ever been issuer or representative of any ZEV."""
    return ZevPartyRole.objects.filter(role__in=MANAGING_ROLES).filter(_party_of_account_q(user, "party__")).exists()


def party_accounts(party) -> list:
    """The accounts that belong to ``party``: its own, then its participations'."""
    accounts = []
    if party.user_id is not None:
        accounts.append(party.user)
    for participation in party.participations.select_related("user").exclude(user=None).order_by("-valid_from", "id"):
        if participation.user not in accounts:
            accounts.append(participation.user)
    return accounts


def managing_roles(zev, day=None):
    return active_on(
        ZevPartyRole.objects.filter(zev_id=_zev_id(zev), role__in=MANAGING_ROLES)
        .select_related("party__user", "party__team"), day or _today(),
    )


def role_managers(zev, day: date | None = None) -> list[tuple]:
    """``(account, role_row)`` for every account managing ``zev`` through its party's role on ``day``."""
    result = []
    for row in managing_roles(zev, day):
        accounts = party_accounts(row.party)
        if row.party.team_id:
            for member in row.party.team.memberships.select_related("user"):
                if member.user not in accounts:
                    accounts.append(member.user)
        result.extend((account, row) for account in accounts)
    return result


def role_holdings_by_account(day: date | None = None) -> dict:
    """Every managing role row in effect on ``day``, by account id — for a list
    of accounts, in a fixed number of queries (``build_memberships(roles=…)``)."""
    rows = active_on(ZevPartyRole.objects.filter(role__in=MANAGING_ROLES), day or _today())
    by_account: dict = {}
    for row in rows.select_related("zev", "party__team").prefetch_related(
        "party__participations", "party__team__memberships",
    ):
        accounts = {row.party.user_id} | {p.user_id for p in row.party.participations.all()}
        members = {m.user_id for m in row.party.team.memberships.all()} if row.party.team_id else set()
        for account_id in (accounts | members) - {None}:
            by_account.setdefault(account_id, []).append((row, account_id in accounts, account_id in members))
    return by_account


def has_manager(zev, *, exclude_grant=None, day: date | None = None) -> bool:
    """Whether ``zev`` has an active account managing it by grant or role on
    ``day``; an inactive account, such as an unaccepted invitation, cannot act."""
    grants = active_on(
        ZevAccessGrant.objects.filter(
            Q(user__is_active=True) | Q(team__memberships__user__is_active=True),
            zev_id=_zev_id(zev), role=ZevAccessRole.MANAGER,
        ),
        day or _today(),
    )
    if exclude_grant is not None:
        grants = grants.exclude(pk=exclude_grant.pk)
    return grants.exists() or any(account.is_active for account, _row in role_managers(zev, day))


NO_MANAGER_LEFT = "This would leave the ZEV without a manager. Give someone manager access first."


class NoManagerLeft(Exception):
    """A change would leave a ZEV without a manager today."""


class AccountRelationshipsChanged(Exception):
    """Account deletion discovered relationships outside its acquired locks."""


def refresh_write_access(user, zev=None) -> None:
    """Reload actor authority and ZEV state after lock waits."""
    authority = _audit_authority.get()
    if authority is not None:
        authority.pop(user.pk, None)
    invalidate(user)
    try:
        user.refresh_from_db(fields=["role", "is_superuser", "is_active", "may_create_zev", "must_change_password"])
    except type(user).DoesNotExist as exc:
        user.pk = None  # Keep the actor snapshot without a deleted account's audit FK.
        raise PermissionDenied("This account is no longer active.") from exc
    if not user.is_active:
        raise PermissionDenied("This account is no longer active.")
    # A wait can cross a grant activation, team promotion or the rollout
    # deadline. An authenticated actor cannot gain new authority on reload.
    if getattr(user, "_requires_privileged_mfa", None) is not None:
        from accounts import privileged_mfa

        if (privileged_mfa.enforcing() and (user._requires_privileged_mfa or user.must_change_password)
                and privileged_mfa.privileged(user)):
            raise PermissionDenied("Sign in with two-factor authentication to continue.")
    if zev is not None:
        try:
            zev.refresh_from_db(fields=["disabled_at"])
        except Zev.DoesNotExist as exc:
            raise Http404 from exc


def lock_zevs(*zevs) -> None:
    """Serialize manager removals; call inside a transaction, before other row locks."""
    # Grant creation holds the user lock; allow its FK key-share lock on the ZEV.
    list(
        Zev.objects.select_for_update(no_key=connection.features.has_select_for_no_key_update)
        .filter(pk__in={_zev_id(zev) for zev in zevs}).order_by("pk").values_list("pk", flat=True)
    )


def _account_relationships(account):
    parties = dict(account.parties.values_list("pk", "zev_id"))
    zev_ids = (set(parties.values()) | set(account.zev_grants.values_list("zev_id", flat=True))
               | set(account.participations.values_list("zev_id", flat=True)))
    return zev_ids, set(parties)


@contextmanager
def keeping_a_manager(*zevs, account=None):
    """Lock affected ZEVs and roll back if one loses its last manager today.

    Already-unmanaged ZEVs need not gain a manager. Account deletion discovers
    relationships regardless of dates, locks ZEVs, parties and the account,
    then refuses new relationships rather than locking more ZEVs out of order.
    """
    zev_ids = {_zev_id(zev) for zev in zevs}
    with transaction.atomic():
        if account is not None:
            related_zevs, party_ids = _account_relationships(account)
            zev_ids |= related_zevs
        else:
            # Participant unlink and deletion also lock the participant after the ZEV.
            for zev_id in sorted(zev_ids):
                lock_participant_links(zev_id)
        lock_zevs(*zev_ids)
        if account is not None:
            list(Party.objects.select_for_update().filter(pk__in=party_ids)
                 .order_by("pk").values_list("pk", flat=True))
            account = type(account).objects.locked().get(pk=account.pk)
            current_zevs, current_parties = _account_relationships(account)
            if not current_zevs <= zev_ids or not current_parties <= party_ids:
                raise AccountRelationshipsChanged
        managed = [zev_id for zev_id in zev_ids if has_manager(zev_id)]
        yield account
        if any(not has_manager(zev_id) for zev_id in managed):
            raise NoManagerLeft


def managed_zev_ids(user) -> frozenset:
    """ZEVs the account manages: an active ``manager`` grant, or a managing role."""
    return _grant_ids(user, for_management=True) if _is_account(user) else frozenset()


def viewable_zev_ids(user) -> frozenset:
    """ZEVs the account may view: any active grant, or a managing role."""
    return _grant_ids(user, for_management=False) if _is_account(user) else frozenset()


def live_participant_q(prefix: str = "") -> Q:
    """Participant rows still current today: ``valid_to`` open or not yet passed.

    Rows that start in the future count as current, as they always have, so a
    participant can be onboarded before their start date.
    """
    return Q(**{f"{prefix}valid_to__isnull": True}) | Q(**{f"{prefix}valid_to__gte": _today()})


def participant_zev_ids(user, *, include_ended: bool = False) -> frozenset:
    """ZEVs the account is linked to as a participant (current rows only by default)."""
    if not _is_account(user):
        return frozenset()
    memo = _memo(user)
    key = "participant_all" if include_ended else "participant_live"
    if key not in memo:
        rows = Participant.objects.filter(user=user)
        if not include_ended:
            rows = rows.filter(live_participant_q())
        memo[key] = frozenset(rows.values_list("zev_id", flat=True))
    return memo[key]


def _zev_id(zev):
    """A ``Zev``, a ``UUID`` or an id string (as query parameters carry it) → ``UUID``."""
    zev_id = getattr(zev, "pk", zev)
    if isinstance(zev_id, uuid.UUID):
        return zev_id
    try:
        return uuid.UUID(str(zev_id))
    except (ValueError, AttributeError, TypeError):
        return None


def _can_access(user, zev, *, for_management: bool) -> bool:
    if not _is_account(user):
        return False
    if user.is_admin:
        return True
    zev_id = _zev_id(zev)
    return zev_id is not None and zev_id in _grant_ids(user, for_management=for_management, zev_id=zev_id)


def can_manage(user, zev) -> bool:
    return _can_access(user, zev, for_management=True)


def can_view(user, zev) -> bool:
    return _can_access(user, zev, for_management=False)


def active_grants(user):
    """The account's grants in effect today, oldest ZEV relationship first."""
    return active_on(_grants_for(user), _today()).select_related("zev", "team")


def is_last_manager(grant: ZevAccessGrant) -> bool:
    """Whether ending ``grant`` would take away its ZEV's last manager (see
    ``has_manager``). Ending a pending or future grant of an already-unmanaged
    ZEV takes nothing away, so it stays allowed."""
    if grant.role != ZevAccessRole.MANAGER:
        return False
    return has_manager(grant.zev_id) and not has_manager(grant.zev_id, exclude_grant=grant)


@transaction.atomic
def revoke(grant: ZevAccessGrant, *, today: date | None = None) -> ZevAccessGrant | None:
    """End ``grant`` so it no longer applies today.

    The window is inclusive, so ending it *today* would leave today's access in
    place: it ends yesterday instead. A grant that has not taken effect yet
    (starts today or later) never applied and is deleted. An already-ended grant
    is left alone. Unprotected pending invitation grants are deleted regardless of age.
    Returns the ended row, or ``None`` when it was deleted.
    """
    from .services import is_pending_invitation

    if grant.team_id:
        Team.objects.select_for_update().get(pk=grant.team_id)
    else:
        grant.user = type(grant.user).objects.locked().get(pk=grant.user_id)
    grant.refresh_from_db(fields=["valid_from", "valid_to"])
    today = today or _today()
    if grant.user_id and is_pending_invitation(grant.user) and not grant.user.independent_login_required:
        # Unaccepted grants never became usable, regardless of their start date.
        grant.delete()
        return None
    if grant.valid_to is not None and grant.valid_to < today:
        return grant
    if grant.valid_from >= today:
        grant.delete()
        return None
    grant.valid_to = today - timedelta(days=1)
    grant.save(update_fields=["valid_to", "updated_at"])
    return grant


@transaction.atomic
def change_role(grant: ZevAccessGrant, role: str, *, by=None, start_today=False) -> ZevAccessGrant:
    """Change the role from today or its scheduled start, preserving expiry.

    Two rows rather than an edit, so the history shows when the role changed.
    """
    zev_id, user_id = grant.zev_id, grant.user_id
    start = _today() if start_today else max(_today(), grant.valid_from)
    end = grant.valid_to
    revoke(grant)
    return ZevAccessGrant.objects.create(
        zev_id=zev_id, user_id=user_id, team_id=grant.team_id, role=role, valid_from=start, valid_to=end, granted_by=by,
    )


def grant_manager(zev, user, *, by=None) -> ZevAccessGrant:
    """Give ``user`` an active manager grant on ``zev`` from today.

    What a transfer import does for the importing account. The wizard and
    self-setup make the creator issuer instead (``grant_manager_until_role``). An open grant the account
    already holds is promoted rather than duplicated.
    """
    today = _today()
    grants = ZevAccessGrant.objects.filter(zev_id=_zev_id(zev), user=user)
    current = active_on(grants.filter(role=ZevAccessRole.MANAGER), today).first()
    if current is not None:
        return current
    open_grant = grants.filter(valid_to__isnull=True).first()
    if open_grant is not None:
        return change_role(open_grant, ZevAccessRole.MANAGER, by=by, start_today=True)
    return ZevAccessGrant.objects.create(
        zev_id=_zev_id(zev), user=user, role=ZevAccessRole.MANAGER, valid_from=today, granted_by=by,
    )


def grant_manager_until_role(zev, user, role_start: date) -> ZevAccessGrant | None:
    """Bridge the days before ``user``'s managing role starts.

    Creating a ZEV makes the creator's party its issuer from the start date
    (ADR 0028, amended), and the role is all the access the creator needs. A
    ZEV that starts later would leave the creator locked out until then, so
    they get a manager grant from today that ends the day before the role
    starts. ``None`` when the role already applies today.
    """
    today = _today()
    if role_start <= today:
        return None
    return ZevAccessGrant.objects.create(
        zev_id=_zev_id(zev), user=user, role=ZevAccessRole.MANAGER,
        valid_from=today, valid_to=role_start - timedelta(days=1),
    )


def build_memberships(grants, participants, *, roles=(), today: date | None = None) -> list[dict]:
    """One entry per ZEV the account relates to, for ``/auth/me`` and the admin
    accounts list (spec §7.7).

    ``grants`` are the account's active grants and ``participants`` all its
    participant rows (current and ended, so a former participant can still
    reach its invoices), each with ``zev`` loaded — passed in rather than
    queried so a list of accounts can build this from prefetched rows.
    Each item in ``roles`` is a managing role row with flags for the
    individual and team paths. Either path confers manager access.
    """
    today = today or _today()
    by_zev: dict = {}

    def entry(zev):
        return by_zev.setdefault(zev.pk, {
            "zev": str(zev.pk),
            "zev_name": zev.name,
            "zev_disabled": zev.disabled_at is not None,
            "zev_billing_interval": zev.billing_interval,
            "access": None,
            "roles": [],
            "participants": [],
        })

    for grant in grants:
        item = entry(grant.zev)
        if item["access"] != ZevAccessRole.MANAGER:
            item["access"] = grant.role
        if grant.team_id:
            item.setdefault("via_teams", []).append(_team_source(grant.team_id, grant.team.name, grant.role))
        elif item.get("direct_access") != ZevAccessRole.MANAGER:
            item["direct_access"] = grant.role
    for row, direct, via_team in roles:
        item = entry(row.zev)
        if via_team:
            team = row.party.team
            item.setdefault("via_teams", []).append(_team_source(team.pk, team.name, ZevAccessRole.MANAGER, row.role))
        if direct:
            item["direct_access"] = ZevAccessRole.MANAGER
        item["access"] = ZevAccessRole.MANAGER
        if row.role not in item["roles"]:
            item["roles"].append(row.role)
    for participant in participants:
        entry(participant.zev)["participants"].append({
            "id": str(participant.pk),
            "valid_from": participant.valid_from.isoformat(),
            "valid_to": participant.valid_to.isoformat() if participant.valid_to else None,
            "live": participant.valid_to is None or participant.valid_to >= today,
        })
    return sorted(by_zev.values(), key=lambda item: (item["zev_name"].lower(), item["zev"]))


def memberships_for(user) -> list[dict]:
    """``build_memberships`` for one account, with its own queries."""
    return build_memberships(
        active_grants(user),
        Participant.objects.filter(user=user).select_related("zev").order_by("valid_from", "id"),
        roles=((row, row.via_account, row.via_team) for row in
               role_holdings(user).select_related("zev", "party__team").order_by("role")),
    )


def team_grants_by_account():
    rows = active_on(ZevAccessGrant.objects.filter(team__isnull=False), _today())
    by_account = {}
    for grant in rows.select_related("zev", "team").prefetch_related("team__memberships"):
        for member in grant.team.memberships.all():
            by_account.setdefault(member.user_id, []).append(grant)
    return by_account


def active_grants_prefetch():
    """``Prefetch`` of each account's active grants into ``active_zev_grants``."""
    from django.db.models import Prefetch

    return Prefetch(
        "zev_grants",
        queryset=active_on(ZevAccessGrant.objects.select_related("zev"), _today()),
        to_attr="active_zev_grants",
    )
