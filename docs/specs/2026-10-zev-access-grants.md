# Feature Spec: Per-ZEV access grants (accounts layer of #761)

- Spec ID: SPEC-2026-10-zev-access-grants
- Status: Completed
- Scope: Major
- Type: Change
- Owners: Sebastian Plattner
- Created: 2026-10-01
- Target Release: 1.21.0
- Related Issues: [#761](https://github.com/splattner/openzev/issues/761) (phase 1), prerequisite [#861](https://github.com/splattner/openzev/issues/861) / PR #863, related [#862](https://github.com/splattner/openzev/issues/862)
- Related ADRs: [ADR 0027](../adr/0027-per-zev-access-grants.md) (supersedes [ADR 0003](../adr/0003-role-and-zev-scope-enforcement.md)), [ADR 0001](../adr/0001-assignment-only-validity.md) (dated windows), [ADR 0026](../adr/0026-swiss-civil-time-for-billing.md) (civil dates)
- Impacted Areas: backend | frontend | docs

---


> [Team access](2026-12-access-teams.md) extends this contract to team grants
> and managing roles through an organisation’s linked team.

> **Amended by ADR 0028 decision 8 (#761 phase 2).** Besides grants, an account manages a ZEV
> while a party it belongs to is the ZEV's issuer or representative — access derived from the
> dated role, listed read-only in Zugang (SPEC-2026-10-zev-parties §5.5). Zugang can also give
> access to a party of the ZEV. Everything below about grants is unchanged.

## 1. Problem and outcome

openZEV decides what an account may do from one platform-wide `User.role`
(`admin` / `zev_owner` / `participant` / `guest`) and two single-valued
relations: `Zev.owner` (the one account allowed to manage a ZEV) and
`Participant.user`. That cannot express:

1. **A tenant in two ZEVs** with one login.
2. **An owner of ZEV A who rents in ZEV B.** `link_account` rejects owner-role
   accounts, and `ZevScopedQuerySetMixin._scope_by_role` returns from its owner
   branch without adding participant rows.
3. **Several people managing one ZEV** (co-owners in a vZEV, a Verwaltung's
   staff) or **one account managing several owners' ZEVs** (a Verwaltung).
4. **Read-only access** for a bookkeeper (Treuhänder) or a co-owner who only
   wants to look.

**Outcome.** `User.role` only says whether the account is an admin. Managing or
viewing a ZEV is a dated per-ZEV grant (`manager` or `viewer`) that admins and
the ZEV's managers hand out, also to people without an account yet (by email
invitation). Participant access keeps coming from `Participant.user`, and an
account may be linked to many participant rows. Every endpoint answers with the
union of what the account holds. An account with exactly one relationship
(today's every account) sees and can do exactly what it does today.

This is phase 1 (accounts) of #761. Phase 2 (dated issuer/representative party
roles, dropping `Zev.owner`) and phase 3 (buildings/sites) are separate specs.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Data model | New `ZevAccessGrant` + `ZevAccessRole`; `User.role` → `admin`/`user`; new `User.may_create_zev`; `EmailVerificationToken.purpose`; `AppSettings.mfa_required` replaces `mfa_required_roles` |
| Access helpers | New `backend/zev/access.py`, the only place "may this account view/manage this ZEV" is answered |
| Scoping | `ZevScopedQuerySetMixin` rewritten to a union of grants and participant links; default-deny writes below `manager`; former participants keep sent invoices only |
| Permissions | `BaseZevScopedPermission`, `IsZevOwnerOrAdmin` → `HasZevAccess`, ~25 hand-written owner checks |
| Grant API | `/api/v1/zev/zevs/{zev_id}/access/` list/create/update/revoke/resend-invitation |
| Invitations | Unknown email → pending account + grant + invitation email (7-day link) |
| Account plumbing | Link/unlink without role gate, impersonation of any non-admin, single 2FA switch, self-setup gate, `/auth/me` memberships, admin accounts list |
| Frontend | Community switcher, capability-based routes and navigation, viewer read-only UI, ZEV settings "Access" section, MFA switch, link dialog |
| Docs | ADR 0027, this spec, baseline spec updates, user guide |

### Out of scope

- Party roles (issuer, representative, landowner), non-participant parties,
  person/organisation participants, dropping `Zev.owner` — #761 phase 2.
- Buildings/sites and metering-point addresses — #761 phase 3.
- Who may link an account to a participant row: stays admin-only.
- The participant document inbox (#862).
- Exporting grants in the ZEV transfer archive (accounts are not exported).

## 3. Actors, permissions, and ZEV scope

"Relation to a ZEV" is one of: **manager** (active `manager` grant), **viewer**
(active `viewer` grant), **participant** (linked to a participant row of that
ZEV whose `valid_to` is null or ≥ today), **former participant** (linked only to
rows whose `valid_to` < today). An account can hold several at once; it gets the
union. "Today" is `django.utils.timezone.localdate()` (Swiss civil date, ADR 0026).

| Capability | admin | manager | viewer | participant | former participant |
|---|---|---|---|---|---|
| See ZEV-wide data (participants, metering points, readings, tariffs, all invoices, readiness, audit log, reports) | all ZEVs | that ZEV | that ZEV | — | — |
| Write anything in the ZEV (CRUD, imports, invoice workflow, contract issue, settings, onboarding links, disable) | all ZEVs | that ZEV | — | — | — |
| Downloads/exports (invoice PDFs ZIP, annual statements export, transfer archive, contract PDF GET) | yes | yes | yes | own only, as today | — |
| [Participant data ZIP](2026-12-participant-data-export.md) | any ZEV | that ZEV while enabled | — | — | — |
| Grant / change / revoke manager & viewer access | yes | that ZEV | — | — | — |
| Own participant data (own metering points within assignment windows, dashboard, statement, financial summary) | — | — | — | yes | — |
| Own invoices | — | — | — | sent ones (#861) | sent ones |
| Disabled ZEV | read + write | read only | read only | invisible | invisible |
| Enable / purge a ZEV, create a ZEV for someone, link/unlink accounts, platform settings, impersonation | yes | — | — | — | — |

Admin needs no grant; an admin cannot be granted access (the API refuses) or
linked to a participant row (unchanged).

Backend permission classes after this change:

- `accounts.permissions.IsAdmin` — unchanged.
- `accounts.permissions.HasZevAccess` (replaces `IsZevOwnerOrAdmin`) —
  authenticated and (admin, or safe method and `viewable_zev_ids(user)` is
  non-empty, or unsafe method and `managed_zev_ids(user)` is non-empty). A
  coarse gate only; the per-ZEV decision is the scoped queryset or an explicit
  `can_manage`/`can_view`.
- `zev.permissions.BaseZevScopedPermission` and subclasses — see §6.2.

Frontend: `ProtectedRoute` takes `requires: 'admin' | 'zevAccess' | 'participant'`
instead of `allowedRoles` (§9.3).

## 4. Data model

### 4.1 `ZevAccessRole`

**Enum:** `zev.models.ZevAccessRole(models.TextChoices)`: `MANAGER = "manager"`, `VIEWER = "viewer"`.

### 4.2 `ZevAccessGrant`

**Model:** `zev.models.ZevAccessGrant`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | primary key, not editable |
| `zev` | FK `Zev` | — | `on_delete=CASCADE`, `related_name="access_grants"` |
| `user` | FK `AUTH_USER_MODEL` | `null` | `on_delete=CASCADE`, `related_name="zev_grants"` |
| `team` | FK `Team` | `null` | `on_delete=CASCADE`, `related_name="zev_grants"` |
| `role` | `CharField(max_length=10, choices=ZevAccessRole.choices)` | — | |
| `valid_from` | `DateField` | `timezone.localdate` | inclusive |
| `valid_to` | `DateField` | `null` | inclusive; null = open-ended |
| `granted_by` | FK `AUTH_USER_MODEL` | `null` | `on_delete=SET_NULL`, `related_name="+"`; null for migrated and invariant-created grants |
| `created_at` | `DateTimeField(auto_now_add=True)` | | |
| `updated_at` | `DateTimeField(auto_now=True)` | | |

**Meta:** `ordering = ["zev_id", "role", "user_id", "valid_from", "id"]` (total
order). Constraints:

- `zev_grant_exactly_one_recipient` enforces exactly one of user and team.
- `one_open_zev_grant_per_team` makes (zev, team) unique for null valid_to.
- `UniqueConstraint(fields=["zev", "user"], condition=Q(valid_to__isnull=True), name="one_open_zev_grant_per_user")`.
- `CheckConstraint(condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")), name="zev_grant_valid_window")`.
- Index on `(user, valid_to)` for the per-request lookup.

**Active on day `d`:** `valid_from <= d and (valid_to is null or valid_to >= d)`.
A grant whose `valid_from` is in the future is not active yet (a planned start).

**Revocation:** `revoke(grant, today)` sets `valid_to = today - 1 day` and saves;
if `valid_from >= today` (the grant never took effect) the row is deleted
instead. Unaccepted invitation grants without permanent login protection are
deleted regardless of their start date. Accepted access keeps independent
authentication required after either form of revocation (onboarding spec §4).
Grant `zev`, `user` and `team` are immutable in model saves and read-only on existing
Django admin rows; saving a grant deleted in the meantime raises `ValidationError`. Either way access ends immediately. **Role change** (`manager` ↔
`viewer`): the previous grant is revoked as above. The new role
starts today for active access or at the original future start for
scheduled access. The replacement keeps the original end unless `valid_to`
is supplied explicitly (null removes it). `start_today: true` moves a
future start to today without changing the role. Reject an already active
grant or a simultaneous role change with a 400 field error.

**`__str__`:** `f"{self.user or self.team} {self.role} {self.zev.name}"`.

**Admin (`zev/admin.py`):** `ZevAccessGrantAdmin` — `list_display = (zev, user, role, valid_from, valid_to, granted_by)`, `list_filter = (role,)`, `search_fields = (zev__name, user__email, user__username)`, `raw_id_fields = (user, granted_by)` for support.
The form excludes `team`. Team grants cannot be changed or deleted in
Django admin. Bulk deletion is disabled.

### 4.3 `User` changes (`accounts.models`)

| Field | Change |
|---|---|
| `role` | Choices are `UserRole.ADMIN = "admin"` and `UserRole.USER = "user"`; default `user`. Migration `accounts.0021_collapse_user_role` (PR 7) maps `zev_owner`/`participant`/`guest` → `user`; its best-effort reverse maps an open manager grant → `zev_owner`, a participant link → `participant`, anything else → `guest` |
| `may_create_zev` | New `BooleanField(default=False)`. Set to `True` by self-registration (`register`). Gates `ZevViewSet.self_setup` (§7.6). Data migration: `True` for every account whose role was `zev_owner` |

Properties: `is_admin` unchanged (`role == ADMIN or is_superuser`).
`is_zev_owner` is **removed** (PR 4) so that every remaining reader fails at
import/test time instead of silently answering the old question.

`OpenZevUserManager.create_superuser` keeps forcing `role=admin`.

### 4.4 `EmailVerificationToken.purpose` (`accounts.models`)

| Field | Type | Default | Notes |
|---|---|---|---|
| `purpose` | `CharField(max_length=20, choices=[("signup","Signup"),("invitation","Invitation")])` | `"signup"` | |

`is_valid()`: not consumed and `now < created_at + lifetime`, where lifetime is
24 h for `signup` (unchanged) and 7 days for `invitation`
(`INVITATION_LINK_LIFETIME = timedelta(days=7)`).

### 4.5 `AppSettings.mfa_required` (`accounts.models`)

`mfa_required_roles` (JSON list) is replaced by `mfa_required =
BooleanField(default=False)`. `MFA_POLICY_FIELDS = ("mfa_required",
"mfa_grace_period_days")`; `validate_mfa_required_roles` is replaced by a check
that `mfa_required=True` is refused when `settings.MFA_ENCRYPTION_KEYS` is empty
(same message as today). `mfa_grace_period_days` and `mfa_policy_changed_at`
are unchanged.

**Migration** (schema + data, one migration): `mfa_required = bool(mfa_required_roles)`;
when that is `True`, `mfa_policy_changed_at = now()` so every account the old
list did not cover gets a full grace period rather than being locked out; then
drop `mfa_required_roles`. Release notes must say this.

### 4.6 Data migration for grants

`zev/migrations/0031_zev_access_grant.py`: create the model, then
`RunPython(grant_owners, drop_grants)` — for every `Zev`:
`ZevAccessGrant(zev=zev, user_id=zev.owner_id, role="manager",
valid_from=<local date of zev.created_at>)`. The creation date, not
`start_date`: a ZEV planned to start in the future would otherwise lock its owner
out until then. Reverse: delete all grants. Lossless — the input is exactly
`Zev.owner`.

### 4.7 Transitional invariant: the owner holds a manager grant

> **Superseded (#761 phase 2, SPEC-2026-10-zev-parties §4.6).** `Zev.owner`,
> `sync_owner_grant` and `ensure_a_manager` are gone. The wizard and self-setup
> make the creator issuer, which is its manager access (a grant only bridges a
> later start); a transfer import uses `zev.access.grant_manager`; a per-ZEV
> restore that recreates a community leaves it without managers (§4.8). The text
> below describes phase 1.

`zev.access.sync_owner_grant(zev, previous_owner_id=None)` ensures `zev.owner`
has an active manager grant (creating an open one with `valid_from = today`,
`granted_by=None`, if missing; an active `viewer` grant is converted per the
role-change rule). When `previous_owner_id` differs from the current owner, the
previous owner's open manager grant is revoked — this preserves today's
behaviour where reassigning `Zev.owner` removed the old owner's access.

It is called from `Zev.save()` when the instance is being added or `owner_id`
changed (tracked as `_loaded_owner_id`, set in `Zev.from_db`; an instance loaded
with `owner` deferred triggers a harmless no-op sync). That one hook covers
`create_zev_with_owner_setup`, `create_zev_for_existing_owner`,
`zev.transfer.importer`, `seed_demo`, `ZevSerializer.update` and every test
fixture that does `Zev.objects.create(owner=...)`. Bulk `QuerySet.update(owner=…)`
bypasses it; nothing in the codebase does that (pinned by a test that greps).

The invariant is not enforced afterwards: a manager may revoke the owner's grant
(a legal owner handing management to a Verwaltung). Phase 2 removes it together
with `Zev.owner`.

### 4.8 Backups and transfer archive

- `backups/registry.py`: new per-ZEV section `access_grants`
  (`ZevPart("zev.ZevAccessGrant", "zev")`) right after `zev` (the coverage test
  requires every model to be listed). An instance restore loads it like any
  other section.
- `backups/restore_zev.py`: `access_grants` is a **kept** section
  (`_KEPT_SECTIONS = {"audit_events", "access_grants"}`): a per-ZEV restore rolls
  data back, not who may act on the community today, just as it never writes
  accounts. A community recreated by a per-ZEV restore is left without
  managers (its grants were deleted with it); an admin grants access afterwards.
  Restoring an archive from before grants existed needs the database migrated
  back first (`check_migrations`); migrating forward again runs §4.6.
  Recorded in `2026-09-backup-and-restore.md` (decision 18a).
- ZEV transfer archive: grants are **not** exported (accounts never are). On
  import, `zev.access.grant_manager` gives the importing account a manager
  grant. Recorded in `2026-08-zev-transfer-archive.md`.

## 5. Access helpers (`backend/zev/access.py`)

`can_manage`/`can_view` treat an admin as allowed everywhere; the id-set
helpers return only what the account itself holds, so callers filtering by
them check `user.is_admin` first. An anonymous user is allowed nowhere.
The user instance memo (`user._zev_access_cache`) expires on a change of
Swiss civil day or process-local generation. The first grant lookup loads
grants and managing roles in two queries. Participant ID sets are cached
separately for current and all rows. `invalidate(user)` drops the memo.

`zev.apps.ZevConfig.ready` connects `bump_generation` to `post_save` and
`post_delete` for `ZevAccessGrant`, `Participant`, `Party`, `ZevPartyRole`,
`Team` and `TeamMembership`. Call it explicitly after writes that skip
those signals, such as `QuerySet.update`. Each bump publishes a fresh
object. Comparing its identity prevents overlapping invalidations from
reusing a generation held by a cached decision.

| Function | Returns |
|---|---|
| `managed_zev_ids(user) -> frozenset[UUID]` | ZEVs with an active `manager` grant |
| `viewable_zev_ids(user) -> frozenset[UUID]` | ZEVs with an active `manager` or `viewer` grant |
| `participant_zev_ids(user, *, include_ended=False) -> frozenset[UUID]` | ZEVs of the account's participant rows (live rows only unless `include_ended`) |
| `can_manage(user, zev) -> bool` | admin, or `zev.pk in managed_zev_ids(user)` |
| `can_view(user, zev) -> bool` | admin, or `zev.pk in viewable_zev_ids(user)` |
| `active_grants(user)` | queryset of active grants (for `/auth/me`) |
| `live_participant_q(prefix="") -> Q` | participant rows that are still current (see below) |
| `grant_manager(zev, user, *, by=None)` | an active manager grant from today; returns one the account already holds, promotes an open grant of another role (what a transfer import does for the importing account) |
| `grant_manager_until_role(zev, user, role_start)` | bridges the days before a managing role starts: a manager grant from today to the day before `role_start`; `None` when the role already applies today |
| `revoke(grant, *, today=None)` / `change_role(grant, role, *, by=None, start_today=False)` | §4.2; `revoke` leaves an already-ended grant alone |
| `has_manager(zev, *, exclude_grant=None, day=None) -> bool` | a manager grant or managing party role in effect on `day` whose account is active (`is_active`). An inactive account, such as an unaccepted invitation, does not count |
| `is_last_manager(grant) -> bool` | the grant is `manager`, its ZEV has a manager (`has_manager`) and would have none without it. A pending or future grant of an already-unmanaged ZEV is not the last manager |
| `lock_zevs(*zevs) -> None` | Inside the caller's transaction, locks matching ZEV rows in primary-key order before any operation-specific row locks; PostgreSQL uses `FOR NO KEY UPDATE` |
| `keeping_a_manager(*zevs, account=None)` | Locks affected ZEVs before checking managers today; rolls back a change that removes the last one (`has_manager`). Account deletion also stabilizes its relationships (§7.1), yielding the locked account |
| `refresh_write_access(user, zev=None)` | After waiting, invalidates the caller's access memo and refreshes platform role/active flags and the ZEV's disabled state; deleted/inactive callers are denied (a deleted caller's stale `pk` is cleared for audit snapshots), a deleted ZEV returns 404 |
| `invalidate(user)` | drop the per-request memo after a write |

`zev` arguments accept a `Zev`, a `UUID` or an id string (as query parameters
carry it); anything that is not a UUID is treated as no access.

A participant row is **live** when `valid_to is null or valid_to >= today`.
Future-dated rows count as live (unchanged from today, so onboarding before the
start date keeps working).

## 6. Scoping and permissions

### 6.1 `ZevScopedQuerySetMixin` (`backend/zev/scoping.py`)

Class attributes after the change:

| Attribute | Meaning |
|---|---|
| `zev_lookup: str` | ORM path from the model to its `Zev` (`""` for `ZevViewSet`). Declared directly; replaces `zev_owner_filter`, from which it used to be derived |
| `participant_path: str \| None` | ORM path from the model to `Participant` (e.g. `"participant"`, `"assignments__participant"`, `""` for `ParticipantViewSet`). `None` = a participant link reveals nothing (manager-only resource). Replaces `participant_filter` (a path to the user). `ZevViewSet` sets `None`: a ZEV record (settings, bank details, templates) is readable only through a grant — participants were always refused there, and an account that manages one ZEV and rents in another must not read the other's record through its link |
| `participant_distinct: bool` | unchanged |
| `participant_visible: Q \| None` | unchanged (#861); `InvoiceViewSet` sets `sent_to_participant()` |
| `participant_access_survives_end: bool = False` | when `True`, ended participant rows still grant access (subject to `participant_visible`). Only `InvoiceViewSet` sets it |
| `viewer_allowed_actions: frozenset[str] = frozenset()` | action names that are unsafe HTTP methods but reads, allowed for viewers (`InvoiceViewSet`: `{"download_pdfs"}`) |
| `scope_parent_path` | unchanged |

**Read rule** (`_scope_by_relation`, replaces `_scope_by_role`):

```
if user.is_admin: return qs
if is_write_request():            # unsafe method, action not in viewer_allowed_actions
    return filter(_zev_in(managed_zev_ids(user)))
condition = _zev_in(viewable_zev_ids(user))
participant = _participant_q(user)  # None when participant_path is None
if participant is not None:
    condition |= participant
return filter(condition)            # .distinct() when participant_distinct

_participant_q(user):
    p = f"{participant_path}__" if participant_path else ""
    q = Q(**{f"{p}user": user}) & _not_disabled_q()
    if not participant_access_survives_end:
        q &= live_participant_q(p)
    if participant_visible is not None:
        q &= participant_visible
    return q
```

The grant branch keeps today's owner behaviour for disabled ZEVs (visible,
read-only); the participant branch keeps excluding them. `participant_visible`
narrows only the participant branch: a manager who is also a participant of the
same ZEV sees every invoice through the grant branch.

**Write rule (default-deny).** For a request whose method is not in
`SAFE_METHODS` and whose `self.action` is not in `viewer_allowed_actions`, the
grant branch uses `managed_zev_ids(user)` and the participant branch is dropped.
So any unsafe request by a viewer or participant to a detail route resolves to
404 in `get_object()` before view code runs, including custom actions that
forgot an explicit check.

`assert_within_scope`: `target_zev.owner_id != user.pk` → `not can_manage(user, target_zev)`.
Disabled-state guards and custom-action exceptions follow
[community and access §4.5](2026-03-community-and-access.md#45-write-scoping-zevscopedquerysetmixin).

`MeterReadingViewSet` overrides `_scope_by_relation` only to alias
`reading_day` (`TruncDate("timestamp", tzinfo=business_tz())`) and
`_participant_q` to return its assignment-window `Exists` (holder, both window
bounds on the same assignment, current participant row) and the disabled-ZEV
exclusion; the grant branch and the union come from the mixin. Its
`participant_path` (`"metering_point__assignments__participant"`) only marks
the resource as reachable by participants.

### 6.2 Permission classes

`zev.permissions.BaseZevScopedPermission`:

- `has_permission`: authenticated and (admin, or safe method and (`allow_participant_safe_methods` or viewable ZEVs
  non-empty), or unsafe method and `managed_zev_ids` non-empty). As before,
  `allow_participant_safe_methods` admits safe methods without a participant row
  (an account with nothing gets an empty list from `MeteringPointViewSet`).
- `has_object_permission`: admin → allow. Resolve the ZEV (`_get_zev`, unchanged).
  Disabled ZEV and unsafe method → admin only (unchanged). Unsafe → `can_manage`.
  Safe → `can_view`, or (`allow_participant_safe_methods` and a live participant
  link in that ZEV).
- `ZevManagementPermission`: POST stays admin-only.
- `ZevDisablePermission`: `can_manage(user, zev)` (was `zev.owner == user`).

`accounts.permissions.IsZevOwnerOrAdmin` is renamed `HasZevAccess` (§3); every
use is replaced. `HasZevReadAccess` (a `HasZevAccess` that treats every request
as a read) guards the MCP endpoint, which is POST-only but read-only (ADR 0025),
so a viewer may use it.

**No role gate.** Until PR 7 a transitional `may_hold_management_access(user)`
(`role == "zev_owner"`) let an account without a grant pass the coarse gates
and get empty lists. It is removed with the role collapse: an account with no
grant (for example a self-registered one that never finished setup) gets 403
from the management endpoints, and its shell shows nothing to manage.

### 6.3 Hand-written checks replaced

| Site | Old | New |
|---|---|---|
| `invoices/views.py` `destroy`, `generate`, `generate_all` | `is_zev_owner`, `zev.owner != request.user` | `can_manage` |
| `invoices/views.py` `_get_period_invoices` (shared by `approve_all`, `send_all`, `generate_pdfs_all`, `download_pdfs`) | `zev.owner != request.user` | its existing `require_active` flag already separates the batch writes (`True`) from the one read, `download_pdfs` (`False`): `can_manage` for the former, `can_view` for the latter |
| `invoices/views.py` `period_overview` | `zev.owner_id != request.user.id` | `can_view` |
| `invoices/views_readiness.py` `_resolve_zev` | `zev.owner_id != user.id` | `can_view` |
| `invoices/views_reports.py` `_get_authorised_zev` | `zev.owner != user` | `can_view` |
| `invoices/views_reports.py` `_is_self_service` / `_own_participant` | `role == PARTICIPANT` | `_self_service(request) -> (bool, participant)`, §7.8 |
| `exports/views.py` create, status, download, list | `zev.owner != user`, `zev__owner=user` | Annual statements use `can_view` / `viewable_zev_ids`. Participant data requires current management authority and an enabled ZEV for non-admins (ADR 0050). |
| `tariffs/views_import.py` | `zev.owner_id != user.id` | `can_manage` |
| `tariffs/views.py` `DynamicTariffSourceViewSet._require_source_reader` (price history) | `tariffs.filter(zev__owner=user)` | `tariffs.filter(zev_id__in=viewable_zev_ids)` (a read; source writes stay admin-only) |
| `metering/views.py` `_resolve_import_target_zev` (import, preview) | `zev.owner != user` | `can_manage` |
| `metering/views.py` `dashboard_summary`, `hourly_profile` | `role == "zev_owner"`, `owner=user` | `_resolve_dashboard_scope`, §6.4 |
| `metering/views.py` `data_quality_status` | `is_zev_owner`, `zev__owner=user` | meters of viewable ZEVs ∪ meters assigned to a current own participant row |
| `metering/views.py` `ImportLogViewSet.get_queryset` | `zev__owner=user` OR `imported_by=user` | reads: viewable ZEVs OR `imported_by=user`; deletes (incl. bulk): managed ZEVs OR own logs without a ZEV |
| `metering/importers/csv_importer.py` `_meter_queryset_for_user` | `is_zev_owner`, `zev.owner_id == user.id` | `can_manage` |
| `feasibility/views.py` | `Zev.objects.filter(id=…, owner=user)` | `can_view` |
| `mcp_server/views.py` `_resolve_zev_for_audit` | `Zev.objects.filter(owner=user)` | `can_view` |
| `mcp_server/views.py` `McpView.permission_classes` | `IsZevOwnerOrAdmin` | `HasZevReadAccess` |
| `audit/views.py` `CanViewAuditEvents`, `_base_queryset` | `role == ZEV_OWNER`, `zev__owner=user` | admin, or viewable ZEVs non-empty; `zev_id__in=viewable_zev_ids` |
| `zev/views.py` `ParticipantViewSet._contract_pdf_access_denied` | `is_zev_owner` | GET: `can_view` or own participant; POST (issue): `can_manage` |
| `zev/views.py` `self_setup` | `is_zev_owner`; `Zev.objects.filter(owner=user, disabled_at__isnull=True)` | admin or `may_create_zev`; "already have a ZEV" = an active manager grant on a non-disabled ZEV (§7.6) |
| `zev/services.py` `own_participant_for_user(user, zev_id=None)` | first participant row | first **current** row in an enabled ZEV, in `zev_id` when given |
| `zev/serializers.py` `ParticipantSerializer.validate` | `user.role != PARTICIPANT` | unchanged in step 4; removed in step 5 with the link/unlink rework |
| `accounts/serializers.py` `SelfUserSerializer.validate_preferred_zev` | `is_zev_owner`, `value.owner_id != user.pk` | `can_view(user, value)` or any participant row (current or past) in it; message "You can only set a community you belong to as the default." |
| `accounts/models.py` `User.is_zev_owner` | property | removed |

### 6.4 Dashboard summary (`metering/views.py` `dashboard_summary`)

Both `dashboard_summary` and `hourly_profile` decide through
`_resolve_dashboard_scope(user, zev_id)` (`metering/views.py`), where "manages"
means admin, or a manager or viewer grant anywhere:

- `?zev_id=` given: `can_view` → community (owner) summary for that ZEV; else a
  current participant row in that ZEV → participant summary for that ZEV only;
  else, for an account that manages anything → 403 `Permission denied for
  selected ZEV.`; for an account that only participates → its participant
  summary across all its current rows, `zev_id` notwithstanding (as before —
  pinned by the regression suite, and it never reveals another ZEV's totals).
- No `zev_id`: an account that manages anything gets the community summary
  when it can see exactly one ZEV (admin: when exactly one exists), else 400
  `zev_id query parameter is required.`; any other account gets its
  participant summary across all its current rows.

Both endpoints validate UUID/date parameters before resolving scope and exclude
disabled ZEVs from participant analytics. Management access is unchanged;
response and aggregation details are in the [metering baseline §5.4](2026-03-metering-import-and-quality.md#54-dashboard-summary).

The response says which summary it is in `summary_kind`: `"zev"` (the
community summary) or `"participant"`. (Until PR 7 the key was `role`, with
`"zev_owner"` / `"participant"`.)

## 7. API contracts

### 7.1 Grants — `zev/views_access.py`

Three `APIView`s (`ZevAccessListView`, `ZevAccessDetailView`,
`ZevAccessResendInvitationView`, `permission_classes = [IsAuthenticated]`),
registered in `zev/urls.py` as `zev-access-list`, `zev-access-detail` and
`zev-access-resend-invitation` with `<uuid:zev_id>` / `<uuid:pk>` paths:

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/zev/zevs/{zev_id}/access/` | GET | `can_view(zev)` | List grants. Default: active and future grants; `?include_ended=true` adds ended ones. Ordered by role, user email (teams last), start and ID |
| `/api/v1/zev/zevs/{zev_id}/access/` | POST | `can_manage(zev)`, ZEV not disabled (admin exempt) | Body includes `role`, optional `valid_to` and exactly one of `email`, `party` or `team`. 201 with the grant or 202 with a team offer |
| `/api/v1/zev/zevs/{zev_id}/access/{id}/` | PATCH | `can_manage(zev)`, not disabled | Body `{role?, valid_to?, start_today?}`. Role change per §4.2; `valid_to` sets a planned end (≥ `valid_from`). 200 for immediate changes, 202 for a team offer. A model `ValidationError` during the change → 400 `{detail}` and nothing is written |
| `/api/v1/zev/zevs/{zev_id}/access/{id}/` | DELETE | `can_manage(zev)`, not disabled | Revoke per §4.2. 204 |
| `/api/v1/zev/zevs/{zev_id}/access/{id}/resend-invitation/` | POST | `can_manage(zev)`, not disabled | Only for a user with a pending invitation (inactive, unconsumed invitation token); earlier unused invitation links stop working (marked consumed), a new token and email are issued. 202 `{"email_sent": bool}`; 400 otherwise, 404 for a team grant |

A ZEV the caller cannot view answers 404 on every route. A caller who can view
but not manage it gets 403 on writes (`"Only a manager of this ZEV can change
who has access."`, audited as `DENIED`); on a disabled ZEV a non-admin manager
gets 400 (`"This ZEV is disabled. Ask an admin to re-enable it first."`).
PATCH, DELETE and resend only find grants of that ZEV that are in effect or yet
to start (an ended grant is history, 404).

**Team grants.** A team admin must accept the specific [offer](2026-12-access-teams.md#5-api)
before a grant starts or expands. The same form can offer management
through an organisation. Grant responses use a nullable `user` and a nullable
`team` summary. Managers can inspect members of current team sources. A
team grant cannot resend an invitation. Changing or revoking one grant
leaves other sources intact.

**Create.** `email` is normalised (strip, case-insensitive match on
`User.email`):

- matches an admin account → 400 `{"email": ["Admins already have access to every ZEV."]}`;
- matches an account with an open grant on this ZEV → 400 `{"email": ["This account already has access to this ZEV. Change its role instead."]}`;
- matches an account with a password, linked enabled OAuth identity or passkey → grant created (`valid_from = today`, `granted_by = request.user`), notification email `zev_access_granted`;
- matches an account without these credentials → a non-admin may start this transition only for a participant confined to this ZEV and without independent access; otherwise 403 on `email`/`party` (audited `DENIED`). Admins may invite other passwordless accounts. The same scope restriction applies to already-pending accounts. The account is locked, deactivated and its participant credentials retired (§8);
- matches no account → invitation (§8): account created, grant created, `invitation` email.

`valid_to` in the past → 400. The response is the grant plus
`"email_sent": bool`; a failed send leaves the grant and pending inactive account in place. An invited participant account is deactivated before the send, so its participant links stop working until the invitation is resent and accepted. The access list exposes `pending_invitation`; resend returns 202 and replaces the failed invitation token. The audit event is `FAILED`, distinguishing delivery failure from rollback.

If the selected party or existing recipient is deleted during POST's lock wait,
the request returns 404 rather than recreating the recipient. PATCH/DELETE mutations
and success audits share a transaction. POST and resend retain their post-commit
delivery-outcome audits: an audit failure cannot undo the committed grant/invitation.

**Refusals on PATCH/DELETE:** downgrading or revoking the last manager
(`is_last_manager`) → 400 `{"detail": "A ZEV needs at least one manager."}`
(also when a manager revokes themself). A planned `valid_to` on the last
manager is refused the same way. A `valid_to` before the start that
applies (today when the role also changes) → 400, checked before anything is
written.

**Concurrent removals.** Grant PATCH/DELETE, managing-role assignment/end,
account deletion and participant unlink/deletion lock affected ZEVs in primary-key
order before operation-specific locks and manager checks. PostgreSQL uses
`FOR NO KEY UPDATE` to allow concurrent foreign-key inserts. SQLite ignores the
row lock in development and tests. Waiting grant, role and
participant removal writes reread their targets; a revoked grant or deleted
participant returns 404, a removed role 400. Unlinking an already unlinked
participant returns 400. Participant link, unlink and deletion first take the
exclusive participant-link advisory lock for the ZEV ([ADR 0049](../adr/0049-coordinate-participant-links-and-invoice-numbering.md)).
They then lock the ZEV, parties, users and participant in that order and audit
the current links.

Grant POST/PATCH/DELETE, invitation resend and participant link/unlink/deletion refresh caller authority
and the disabled state after relationship-lock waits; account deletion rechecks
admin eligibility. Role writes acquire their role/party/account locks before
rechecking authorization and changing the role. These checks reject
revocations, demotions and deactivations committed while waiting; they do not
freeze the actor's platform authority throughout the transaction. Grant POST keeps
its party/user locks without acquiring a ZEV lock after them.

Account deletion passes `account=user` to `keeping_a_manager`. Discovery includes
all grant, party and participant ZEVs regardless of dates. It locks ZEVs, then
the account's own parties in primary-key order, then the user. New management
relationships serialize on that user lock; existing role dates are protected by
the related ZEV locks. If rediscovery finds a new ZEV or party outside the locks,
deletion is refused with 400 `{"detail": "This account's relationships changed.
Retry deletion."}` and a denied `user.delete` event. No deletion is attempted;
the caller can review the relationships and retry. Last-admin and linked-account
checks use the locked account; manager checks run after relationship validation.
Denied deletion audits are written outside the rolled-back transaction. The platform-wide
last-admin check remains separate and does not serialize concurrent admin removals.

The guard counts today's dated relationships of active accounts only.
It does not repair unmanaged ZEVs or guarantee future expiry coverage.
Admins may still leave a ZEV without an active manager: deactivating an account
(`PATCH /auth/users/{id}/` with `is_active: false`) is not guarded, so a
compromised account can always be shut off, and inviting an account without
independent credentials (grant POST, admin only) deactivates it until it
accepts, also where it manages another ZEV.
Django admin and direct database/script writes bypass these API guards.

**Serializer `ZevAccessGrantSerializer`** — fields: `id`, `zev`, `role`,
`valid_from`, `valid_to`, `is_active`, `granted_by` (`{id, full_name}` or null),
`created_at`, `source`, nullable `user` (`{id, email, first_name, last_name, pending_invitation}`)
and nullable `team` (`{id, name, members?}`). All are read-only. Separate
input serializers handle writes. `pending_invitation` means inactive with
an unconsumed `invitation` token.

**Audit** (`audit.services.record_audit_event`, category `governance`,
`target_type="zev.ZevAccessGrant"`, `zev` set): `zev_access.grant`,
`zev_access.invite` (both `FAILED` when the email could not be sent),
`zev_access.change` (`changes` holds `role`/`valid_to` before/after),
`zev_access.revoke` (metadata `removed_unaccepted_account`),
`zev_access.resend_invitation`; a non-manager's write is recorded as `DENIED`
under the action it attempted. Metadata carries `user_id` (null for team grants) and the team ID and name for team changes.

### 7.2 Participant account link / unlink (`ParticipantViewSet`)

- `link-account` (admin only, unchanged): the role gate
  (`participant`/`guest` only) and `already_linked_elsewhere` are removed, so
  one account may hold any number of participant rows. Refused: target is an
  admin (400 `"Admin accounts cannot be linked to a participant."`). Linking a
  row that already has an account replaces the link, as before.
- `unlink-account` (admin only): no longer touches `User.role`. The
  "cannot unlink the owner account from the owner participant" rule stays until phase 2.

### 7.3 `zev.services`

`ensure_participant_account` creates passwordless `role=user` accounts and
syncs participant fields only for accounts without independent access.
`requires_independent_login`, `link_account_for` and `protect_account_login`
follow the canonical [onboarding account policy](2026-09-participant-onboarding-link.md#no-link-signs-in-an-account-with-its-own-login).
`has_independent_login_credentials` checks independent password/provider/passkey ownership
under that policy; `is_pending_invitation` checks an inactive account with an unused
invitation. `validate_account_login` accepts either for managing-role assignment
and later links; the parties spec §5.5 describes its field errors.
`own_participant_for_user(user, zev_id=None)` returns the first current row in
an enabled ZEV, restricted to the named ZEV when given.

`ParticipantSerializer.validate` keeps the non-admin edit guard: a linked
independent account returns 400 on `user`. Party contact edits are ZEV-local
and do not sync onto protected authentication identities (parties spec §5.2).

### 7.4 Impersonation (`accounts/views_impersonation.py`)

`IMPERSONATABLE_ROLES` is removed. `ImpersonateParticipantView` (name kept)
refuses only admins and inactive accounts (400 `"Admin and inactive accounts
cannot be impersonated."`, audited `DENIED` with metadata `is_admin`,
`is_active`). The session sees everything the account holds, but it may not
*issue*: `accounts.authentication.enforce_impersonation_limits` refuses every
unsafe `accounts` write except refresh, MFA, logout, stop-impersonation, the
profile and key revocation, and `accounts.permissions.NotWhileImpersonating`
closes the credential issuers outside that app
(`SPEC-2026-10-account-creation-and-sign-in` §5.10). The frontend's
`canImpersonateAccount` mirrors this (`role !== 'admin' && is_active`).

### 7.5 Two-factor policy

- `accounts.mfa.removal_blocked(user, leaving=0)` prevents removing the last factor when `mfa_required` is on.
- `accounts.mfa.grace_deadline(user)` → `None` unless `mfa_required`.
- `accounts.authentication.enforce_mfa_enrolment` → returns early unless `mfa_required`.
- `AppSettings.validate_mfa_required` replaces `validate_mfa_required_roles`
  (refuses `True` without `MFA_ENCRYPTION_KEYS`).
- `AppSettingsSerializer`: `mfa_required` (bool) replaces `mfa_required_roles`.
- Migration `accounts.0020_access_grants_accounts` adds `mfa_required`,
  `EmailVerificationToken.purpose` and `User.may_create_zev`, then
  `carry_over`: a non-empty role list → `mfa_required=True` and
  `mfa_policy_changed_at=now()`; every `zev_owner`-role account →
  `may_create_zev=True`; then drops `mfa_required_roles`. Reverse
  (`carry_back`): `mfa_required=True` → all four roles.
  `PATCH /api/v1/auth/app-settings/` with `mfa_required` is admin-only as before;
  changing it or `mfa_grace_period_days` stamps `mfa_policy_changed_at` (unchanged).
- `AdminUserSerializer.mfa_compliance`: `null` when the policy is off.

### 7.6 Self-registration and self-setup

- `register` creates the pending account with `role=user`,
  `may_create_zev=True`, and a `signup`-purpose token.
- `ZevViewSet.self_setup`: allowed for an admin or when `user.may_create_zev`,
  and only while the account has no active manager grant on a non-disabled ZEV
  (the old "you already have a ZEV" guard). 403 `"This account cannot create a
  ZEV."` otherwise.
- OAuth auto-provisioning and the admin wizard (`create_zev_with_owner_setup`)
  leave `may_create_zev=False`; the wizard's owner gets its grant from §4.7.
- Test helpers: `testing.helpers.make_user(username, role=USER, password, *,
  may_create_zev=False)`; `OwnerFactory` sets `may_create_zev=True` (a
  self-registered owner; owning a ZEV makes it manager).

### 7.7 `/api/v1/auth/me/` and the admin accounts list

`_serialize_me` adds `may_create_zev` and (built by
`zev.access.memberships_for(user)`, one query each for grants, managing roles and participations):

```json
"memberships": [
  {
    "zev": "<uuid>",
    "zev_name": "Sonnenhof",
    "zev_disabled": false,
    "zev_billing_interval": "quarterly",
    "access": "manager",
    "direct_access": "viewer",
    "via_teams": [{"team": "<uuid>", "name": "Office", "role": "manager", "party_role": "issuer"}],
    "roles": ["issuer"],
    "participants": [{"id": "<uuid>", "valid_from": "2025-01-01", "valid_to": null, "live": true}]
  }
]
```

`access` is manager, viewer or null. Omit `direct_access` or `via_teams`
when that path is absent. One entry per ZEV the account relates to through
an active grant, a managing role or any participant row (ended rows included, so a former participant can still reach
their invoices); sorted by `zev_name` (case-insensitive), then `zev`. Admins get
the entries for their own participant rows only (normally `[]`).
The former participant-only `zev_name` / `zev_count` keys are removed (PR 7);
the frontend labels from `memberships`.

`AdminUserSerializer.get_memberships` returns the same shape through
`zev.access.build_memberships`, from rows `UserListCreateView.get_queryset`
prefetches (`zev.access.active_grants_prefetch()` into `active_zev_grants`, and
`participations` with `zev`). `role_holdings_by_account` and
`team_grants_by_account` gather the additional paths once per request.
The list stays a fixed number of queries. It
replaces the per-ZEV merge of `owned_zevs` and `participations`; the frontend
`AccountMembership` type is replaced by `Membership`.

The admin accounts list filters by role on the client; the choices are
`admin` and `user` (PR 7).

### 7.8 Reports self-service (`invoices/views_reports.py`)

`AnnualStatementView` and `FinancialSummaryView` decide through
`_self_service(request) -> (is_self_service, participant)`:

1. The caller can view the requested `zev_id` → manager branch
   (`participant_id` required for the statement).
2. The caller manages or views anything (admin, or a grant) → self-service only when it names a `zev_id`
   in which it holds a current participant row (that row); otherwise the
   manager branch, where naming a ZEV it cannot view is a 403.
3. A participant-only account gets its current row in the named `zev_id`, or
   its first current row only when no ZEV is named. Rows in disabled ZEVs are
   ineligible. An unavailable explicit selection returns 404 without rendering
   another community's document. An account that never took part is served by
   the manager branch (400 without IDs).

The participant Reports page names the selected community (`zev_id`) when the
account has more than one (§9.4), so a participant of two ZEVs gets the
statement of the one it is looking at.

Disabling suspends participant-only reads; manager/viewer/admin report reads
remain available. Re-enabling restores eligible participant access.

Self-service statements keep `sent_only=True` (#861).

### 7.9 JWT claims

`role` stays a claim (`admin` or `user`). The frontend never decodes
tokens; it reads `/auth/me`.

## 8. Invitations

Triggered by a grant create requiring an invitation (§7.1):

1. Create a passwordless inactive `role=user` account when none exists, or
   deactivate the authorized existing account without independent credentials under
   its user lock. Passwords/passkeys enrolled through participant links do not count;
   an unmarked password/passkey or enabled verified social account does.
2. `issue_invitation` locks and rechecks the inactive user, consumes earlier unused invitation tokens and creates
   `EmailVerificationToken(purpose="invitation", token=token_urlsafe(48))`.
3. Create the grant; `protect_account_login` retires participant credentials under
   onboarding spec §4. Pending invitations do not set the permanent independent-login flag.
4. Send `zev_access_invitation`; failure retains the grant for resend (§7.1).

`POST /auth/verify-email/` consumes the invitation, activates the account and
sets `independent_login_required=True` before issuing a session. Its response
includes `purpose` (also for MFA challenges); `VerifyEmailPage` asks for a
password and skips self-setup for invitations. The flag persists after access
revocation; cancelling an unprotected account's unaccepted grant deletes it even
after its start date.
Cancellation and resend lock the user first and reload the grant before acting.
Resend requires an inactive account and a grant that has not ended. Email delivery
follows commit. Without remaining open/current access, cancellation deletes an
unprotected unattached account or reactivates a retained account and consumes only
invitation tokens. Permanent protection remains set for previously accepted accounts;
a passwordless protected account needs independent credential recovery through
someone with server access (user guide §11).
See [onboarding §4](2026-09-participant-onboarding-link.md#no-link-signs-in-an-account-with-its-own-login)
for eligibility and history policy. An expired invitation keeps the account
pending; resend issues a fresh token. An invited account is inactive until it
accepts, so it does not count as a manager (§7.1).

**Templates.** Two new `EmailTemplate` keys, `zev_access_invitation` and
`zev_access_granted`, follow the magic-link contract: shipped defaults per
language in `invoices.models.ZEV_ACCESS_INVITATION_EMAIL_DEFAULTS_BY_LANGUAGE`
and `ZEV_ACCESS_GRANTED_EMAIL_DEFAULTS_BY_LANGUAGE` (`en`/`de`/`fr`/`it`; the
English ones are the `EMAIL_TEMPLATE_DEFAULTS` entries), sent in the ZEV's
`invoice_language`; an operator's saved template for the key replaces them for
every language; a saved template with an unusable placeholder falls back to the
shipped default. Context (`invoices.email_context.build_zev_access_email_context`):
`zev_name`, `role_name` (from `ZEV_ACCESS_ROLE_NAMES_BY_LANGUAGE`, e.g.
"Verwaltung" / "Einsicht (nur lesen)"), `inviter_name` (`granted_by`'s full
name or email), `link_url` (invitation: `{FRONTEND_URL}/verify-email?token=…`;
notice: `{FRONTEND_URL}/login`) and, for the invitation only, `valid_days` (7).
Both keys have field catalogues (`invoices/field_catalog_data.py`) and sample
contexts (`invoices/field_catalog.py EMAIL_SAMPLE_CONTEXTS`), and appear as two
more tabs on the admin email-templates page.

Both are sent synchronously; a send failure leaves the grant in place, returns
201 with `"email_sent": false`, and is audited as `FAILED` on
`zev_access.invite`/`zev_access.grant`.

## 9. Frontend

### 9.1 Types (`frontend/src/types/api.ts`)

```typescript
export type UserRole = 'admin' | 'user'
export type ZevAccessRole = 'manager' | 'viewer'

export interface MembershipParticipant {
    id: string
    valid_from: string
    valid_to: string | null
    live: boolean
}

export interface Membership {
    zev: string
    zev_name: string
    zev_disabled: boolean
    zev_billing_interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
    access: ZevAccessRole | null
    direct_access?: ZevAccessRole
    via_teams?: { team: string; name: string; role: ZevAccessRole; party_role: 'issuer' | 'representative' | null }[]
    roles?: Array<'issuer' | 'representative'>
    participants: MembershipParticipant[]
}

export interface User {
    // …existing fields…
    memberships?: Membership[]   // from /auth/me
    may_create_zev?: boolean
}

export interface ZevAccessGrant {
    id: string
    zev: string
    role: ZevAccessRole
    valid_from: string
    valid_to: string | null
    is_active: boolean
    granted_by: { id: number; full_name: string } | null
    created_at: string
    user: AccessAccount | null
    team?: { id: string; name: string; members?: AccessAccount[] } | null
    source?: 'grant' | 'role'
    party_role?: { role: 'issuer' | 'representative'; party: string; party_display_name: string }
}

export interface AccessAccount { id: number; email: string; first_name: string; last_name: string; pending_invitation: boolean }
export type ZevAccessGrantCreated = (ZevAccessGrant & { email_sent?: boolean }) | { offer: TeamAccessOffer }
export interface ZevAccessGrantInput { email?: string; party?: string; team?: string; organisation?: string; role: ZevAccessRole; valid_to?: string | null }
```

`AccountMembership` (admin accounts list) is replaced by `Membership`.
`AppSettings.mfa_required_roles: UserRole[]` → `mfa_required: boolean`.

### 9.2 Community context (`frontend/src/lib/managedZev.tsx`, `lib/membership.ts`, `lib/communityAccess.ts`)

`ManagedZevProvider` / `useManagedZev()` keep their names and existing fields
(dozens of pages and tests use them) and gain two:

- **`entries: CommunityEntry[]`** (`{ id, name, relation }`) — every community the
  account relates to, built by `communityEntries(user, zevs)`: admin → every ZEV
  (`fetchZevs`), relation `admin`; an account with `user.memberships` → one entry
  per membership with `relationOf(membership)` (`lib/membership.ts`: the grant's
  `manager` / `viewer`, else `participant` while a row is live, else `former`).
- **`relation?: CommunityRelation`** — the selected entry's relation.

`managedZevs` (ZEV records) is now every ZEV for an admin and the ZEVs the
account holds a grant for otherwise; `fetchZevs` runs for admins and grant
holders. Entries come from `/auth/me`, so a non-admin's selection resolves
before the ZEV list arrives.
`selectedZev` is `null` for a participant-only entry (its record is not
readable).

**Selection** — `resolveCommunitySelection({ isAdmin, entryIds, currentId,
preferredZevId })`, pure: explicit in-session pick if still listed →
`user.preferred_zev` if listed → first entry. An admin may always switch;
anyone else once there is more than one entry. Reset on account change
(unchanged). (The role-only `resolveManagedSelection` was removed in PR 7.)

**`useCommunityAccess()`** (`lib/communityAccess.ts`) →
`{ shellRole, isZevScope, canManage, isParticipantScope, isAdmin }`:

| `shellRole` | from | `isZevScope` (read the management view) | `canManage` (write) | `isParticipantScope` |
|---|---|---|---|---|
| `admin` | `user.role === 'admin'` | yes | yes | no |
| `manager` | selected relation | yes | yes | no |
| `viewer` | selected relation | yes | no | no |
| `participant` | selected relation | no | no | yes |
| `former` | selected relation | no | no | yes (invoices only) |
| `none` | anything else | no | no | no |

`shellRoleFor(user, relation)`: `admin` for an admin, else the relation, else
`none` (the old-role fallback was removed in PR 7). Outside the auth provider (an isolated page test) the hook answers as for a
manager — those pages' old behaviour; the backend enforces access regardless.
`relationToZev(user, zevId)` / `shellRoleForZev` answer for a given community,
for pages about one record that may belong to another community than the
selected one (`InvoiceDetailPage`).

`preferred_zev` may name any ZEV the account relates to (backend §6.3).

### 9.3 Routes (`components/AppRoutes.tsx`, `components/ProtectedRoute.tsx`)

`ProtectedRoute`'s `allowedRoles` now lists **shell roles** (`ShellRole[]`) and
compares them with `useCommunityAccess().shellRole`. Accounts with shell role
`none` may open only `/` and `/account` (including a trailing slash) inside
the protected shell; other paths redirect to `/` before the page mounts.
The outer guard uses `allowUnlinked` to check authentication before the
community provider mounts, and an inner guard checks the selected relation.
Public authentication and bearer-link routes remain outside these guards:

| Routes | Old `allowedRoles` | New `allowedRoles` |
|---|---|---|
| `/admin/**`, `/admin/system-settings` | `admin` | `['admin']` |
| `/participants`, `/zev-settings`, `/zev-settings/:tab`, `/metering/quality`, `/tariffs`, `/billing/periods`, `/billing/invoices`, `/billing/emails`, `/feasibility`, `/metering/imports` | `admin`, `zev_owner` | `ZEV_SCOPE` = `['admin', 'manager', 'viewer']` |
| `/me/statement` | `participant` | `['participant']` |
| `/me/invoices` | `participant` | `['participant', 'former']` (since #862 an alias of `/me/documents`) |
| `/reports` | `admin`, `zev_owner`, `participant` | `[...ZEV_SCOPE, 'participant']` |

### 9.4 Navigation (`components/Layout.tsx`)

The sidebar follows the selected entry's shell role: `isZevScope` → Overview,
Energy balance, Metering, Billing, Reports and the Setup group (the owner
navigation as before), Feasibility when enabled; `participant` → Dashboard, My
documents, Annual statement; `former` → My documents only (My invoices was folded into it, #862). The Platform group
stays admin-only. Shell role `none` gets only the Account navigation entry.

The **switcher** shows when the account can manage something or has more than
one entry, and not with exactly one entry (nothing to switch). It lists
`entries`, each with the relation below the name (`nav.relation.*`, class
`zev-dropdown-relation`). Its header shows the selected ZEV's current issuer when it has one, else
the account's relation. A context without
`entries` (the older shape) lists `managedZevs`.

`DashboardPage`: `isZevScope` → the community dashboard for the selected ZEV
(as before); `isParticipantScope` → the participant dashboard, asking about the
selected ZEV (`zev_id`) only when the account has more than one entry, so a
single membership sends exactly the old request. The page branches on
`summary.summary_kind` (`zev` / `participant`). `HomePage`: `isZevScope` →
Overview; shell role `none` → `GuestHomePage`, explaining how to obtain a grant
or a participant link and offering a secondary Account link; otherwise the
dashboard.

**Community labels (PR 7).** Pages that list across every membership (My
invoices, metering points, the chart) name the community only when the account
has exactly one membership (`soleCommunityName(user)` in `lib/membership.ts`);
My documents adds a community column with more than one. The participant
dashboard and Reports name the selected entry, because they ask about it:
`ReportsPage` passes `zevId` to `ParticipantYearDocuments` (statement and tax
overview downloads) when the account has more than one entry.

### 9.5 Viewer read-only

When `canManage` is false, hide write actions, participant data export and metering point inventory CSV export.
Other downloads and exports remain available.

| Page / component | Hidden for a viewer | Kept |
|---|---|---|
| `ParticipantsPage` → `ParticipantToolbar`, `ParticipantCardsSection` (`readOnly`) | New participant, [CSV import](2026-03-community-and-access.md#821-participant-csv-import) (also hidden for disabled ZEVs), the name as edit link, the fix controls on missing details, the whole row menu (edit, contract delivery, participant data export, onboarding links, link/unlink account, delete), the empty state's create action | Contract PDF through `downloadIssuedParticipantContractPdf` (GET of the latest issued version, 404 before the first), assignment history and individual issued PDF downloads |
| `MeteringPointsPage` → `MeteringPointsToolbar`, `MeteringPointsList`, `MeteringPointsEmptyState` (`readOnly`) | New metering point, assign, point and assignment edit/delete menus, selection, bulk activation/deactivation and inventory CSV export | assignment history, summary stats, chart links |
| `TariffsPage` → `TariffActions`, `TariffDetailPane` (`readOnly`, no write actions in the rows or empty state) | New tariff, VSE import, Edit, new version / rename / duplicate, version edit/delete, add/edit/delete band | tariff overview PDF, version history |
| `InvoicesPage` | row and batch writes | conflict, correction and draft review, stored PDFs, email history and Download all PDFs |
| `InvoiceDetailPage` (decided by the invoice's own ZEV, `shellRoleForZev`) | Generate PDF, revoke access link | the PDF, back link |
| `BillingEmailsPage` | Retry in delivery history | delivery history |
| `ImportsPage` → `ImportHistoryTable` (`onNewImport` optional) | the "start import" card (new import, delete imports), the row delete column, the empty state's create action | history, protocols |
| `ZevSettingsPage` | every form is read-only (`readOnly = disabledForMe \|\| !canManage`), the disable section | audit log, transfer export, Access list |
| `ReportsPage`, `MeteringChartPage`, Overview | — (reads only) | everything |

A viewer who reaches a write through a stale link gets the backend 404/403 and
the page's existing error state.

### 9.6 ZEV settings → Access (`features/zev/ZevAccessSection.tsx`, new)

> The original section described below has been replaced by **People & access**
> (`/zev-settings/people`, SPEC-2026-10-zev-parties §8.3). Individual access
> appears on each person's row and team access on a separate card. See
> [team access](2026-12-access-teams.md) for roster visibility, overlapping
> rights and organisation links. Role actions submit only the new role.
> **Start today** requires separate confirmation on a scheduled grant.
> `/zev-settings/access` redirects there.

Tab `access` on `/zev-settings/:tab` (after Documents; `ZevSettingsTab`
includes `'access'`; no save button, like Audit and Export). Query
`queryKeys.zev.access(zevId, includeEnded)` → `fetchZevAccess(zevId, { includeEnded })`.
The section gets `canManage = canManage && !disabledForMe` (a disabled ZEV is
read-only for everyone but an admin).

- List (`zev-access-list`, one row per grant): name (or email), email, role
  badge, "Invitation pending" badge, "Ended" badge (`valid_to` before today),
  since / until, granted by. Rows stack on a phone and turn two-column from
  48rem. Ended grants behind a "Show ended access" checkbox (`include_ended`).
- Primary action "Give access" (managers/admins): the dialog on People & access accepts email or a contact, role
  (`manager` / `viewer`, default viewer) and optional end date →
  `createZevAccess`. Toast: "Invitation sent" when the account is new
  (`user.pending_invitation`), "Access granted" otherwise, an error toast when
  `email_sent` is false. An empty email is refused before the request.
- Row actions on a grant that has not ended (managers/admins only): "Make
  manager" (immediate), "Make viewer" (through `ConfirmDialog`), "Resend
  invitation" (pending accounts, `resendZevInvitation`), "Remove access"
  (`ConfirmDialog`, danger). Changing an end date is API-only for now.
- Grant failures stay in the dialog beside the relevant field or in a notice.
  Row actions such as revoking or changing access still report failures by toast.
- Viewers see the list without actions.
- On mutation success: invalidate `['zev', 'access', zevId]` and, when the
  grant is the signed-in account's, `refreshUser()` (memberships change).

Shipped in PR 5, because the API shapes they read changed there:

- `features/accounts/AccountMemberships.tsx`: renders `Membership[]`, one chip
  per community labelled `pages.accounts.membership.{manager,viewer,participant,former}`
  (grant first; otherwise participant while a row is current, else former),
  followed by ` · pages.accounts.membership.{issuer,representative}` for each
  entry of `membership.roles` (#761);
  clicking opens the Participants page focused on the current (or first)
  participant row. The admin list's role filter, create and edit forms offer
  `admin` and `user` (PR 7); the "accounts without a community" stat counts
  non-admin accounts with no membership.
- `features/settings/MfaPolicySection.tsx`: one checkbox
  (`adminSystemSettings.mfaPolicy.requiredLabel`, hint `requiredHint`) plus the
  grace period; it sends `mfa_required`.
- `features/accounts/accountList.ts`: `linkableAccounts` = every non-admin
  account (the Participants page link dialog); `canImpersonateAccount` =
  `role !== 'admin' && is_active`.
- `VerifyEmailPage`: §8.
- Admin email templates: `EMAIL_TEMPLATE_KEYS` gains `zev_access_invitation`
  and `zev_access_granted`, labelled `admin.emailTemplates.zevAccessInvitationEmail`
  / `zevAccessGrantedEmail` (hub: `pages.adminTemplates.items.*`), with the
  "sent in each ZEV's invoice language" note; field labels
  `admin.emailTemplates.fields.{roleName,invitationLinkUrl,validDays,loginUrl}`.

### 9.7 API client (`frontend/src/lib/api/zev.ts`)

| Function | Method | Endpoint |
|---|---|---|
| `fetchZevAccess(zevId, { includeEnded })` | GET | `/zev/zevs/{zevId}/access/` |
| `createZevAccess(zevId, { email, role, valid_to })` | POST | `/zev/zevs/{zevId}/access/` |
| `updateZevAccess(zevId, id, { role, valid_to })` | PATCH | `/zev/zevs/{zevId}/access/{id}/` |
| `revokeZevAccess(zevId, id)` | DELETE | `/zev/zevs/{zevId}/access/{id}/` |
| `resendZevInvitation(zevId, id)` | POST | `/zev/zevs/{zevId}/access/{id}/resend-invitation/` |

### 9.8 i18n

New keys in all four locales (`frontend/src/i18n/locales/{de,fr,it,en}`):
`nav.relation.{admin,manager,viewer,participant,former}`,
`pages.zevSettings.tabs.access`, `pages.zevSettings.access.*` (title,
description, form labels and hints, actions, confirmations, toasts, badges,
since/until/granted-by); PR 5 added the invitation, email-template and
`adminSystemSettings.mfaPolicy.required*` keys and removed the per-role MFA
checkbox labels.

## 10. Async and integration behavior

- No new Celery tasks. Invitation and notification emails send synchronously
  (§8), like `email_verification` today.
- MCP: tools call REST views in-process (ADR 0025), so they inherit the new
  scoping. `list_zevs` returns every viewable ZEV; a viewer's MCP session is
  read-only anyway.
- API keys inherit their owner's grants (unchanged principle); a `read_only`
  key is still refused unsafe methods before scoping.

## 11. Delivery

Each PR is green on its own; numbering follows the implementation plan.

| PR | Content |
|---|---|
| — | #861 fix (PR #863), prerequisite |
| 1 | This spec + ADR 0027 |
| 2 | Regression suite pinning today's behaviour (`zev/test_access_regression.py`), tests only |
| 3 | `ZevAccessGrant`, migration, `zev/access.py`, owner invariant, backups registry/restore — no behaviour change |
| 4 | Scoping/permissions/hand checks on grants; viewer; union; former participants; dashboard/reports `zev_id`; remove `is_zev_owner` |
| 5 | Grant API, invitations, link/unlink, impersonation, MFA switch, self-setup gate, `/auth/me` memberships — plus the frontend consumers of the changed shapes: `Membership` type and account chips, link/impersonation rules in `accountList.ts`, the single 2FA switch, `VerifyEmailPage` invitation path, the two new email-template tabs |
| 6 | Frontend (§9): community switcher with relations, shell roles in routes and navigation, viewer read-only pages, ZEV settings → Access |
| 7 | Collapse `User.role` to `admin`/`user` (`accounts.0021`); remove `may_hold_management_access`, the frontend's old-role fallbacks, `zev_name`/`zev_count`; `summary.role` → `summary_kind`; participant statements ask about the selected community; test-suite role churn; `seed_demo` viewer and property-manager personas. `ManagedZevProvider` / `useManagedZev` keep their names |

Baseline specs updated in the PR that changes their behaviour:
`2026-03-community-and-access.md`, `2026-03-admin-governance-and-settings.md`,
`2026-09-two-factor-authentication.md`, `2026-03-invoice-lifecycle-and-communication.md`,
`2026-08-zev-transfer-archive.md`, `2026-09-mcp-server.md`; user guide
`11-roles-and-permissions.md`, `02-zev-setup.md` (Access), `14-admin-console.md`
(2FA switch, accounts list).

## 12. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| A rewritten read path leaks another ZEV's rows | High | PR 2 pins today's visible sets per endpoint before any change; union tests per relation; `?zev_id=` narrowing unchanged |
| A custom action lets a viewer write | High | Default-deny write queryset (§6.1); router-walking test asserts every unsafe route answers 403/404 for a viewer except `viewer_allowed_actions` |
| Owner loses access after migration | High | Migration creates a manager grant per `Zev.owner`; regression suite runs on migrated data; invariant on create/owner change |
| Per-request query cost of grant lookups | Medium | One grant query + one participant query per request, memoised (§5) |
| 2FA policy migration forces 2FA on accounts that never had it | Medium | Grace period restarts at migration; release notes |
| Invitation spam / account creation by managers | Medium | Only managers/admins can invite; invited accounts are inactive until accepted; audit trail; resend is per grant |
| Frontend drift between shell roles and backend rules | Medium | Backend is authoritative; frontend gating is UX only (ADR 0027 keeps ADR 0003's layering) |
| `Zev.owner` and grants diverge during the transition | Low | Intended (owner handing over to a Verwaltung); phase 2 removes `Zev.owner` |

## 13. Test plan

### Backend — `zev/test_access_regression.py` (PR 2; 17 tests, shipped)

World (`AccessWorldMixin.setUpTestData`): two communities built with
`zev.test_transfer.build_populated_zev` — Alpha (owner `acc_owner_a`, who is
also Alpha's participant "Olivia Owner") and Beta (owner `acc_owner_b`); a
tenant linked to Alpha's Bob (holder of `ALPHA-CONS-1`) with one sent and one
draft invoice; a draft invoice in Beta; an extra 100 kWh Beta production
reading so a leak of Beta's totals is visible; one import log and one audit
event per community; plus an admin and a guest. Expected sets are computed from
the database. Every write attempt runs in a rolled-back savepoint.

**`SingleRelationshipVisibilityMatrixTests`** (7):

| Test | Asserts |
|---|---|
| `test_list_matrix` | For admin/owner/tenant/guest on zevs, participants, metering points, assignments, tariffs, tariff periods, invoices, readings, import logs, audit events: admin = all rows, owner = Alpha's rows, tenant = their meter and their sent invoice (other lists 403), guest = empty meter/invoice lists (other lists 403) |
| `test_owner_cannot_open_another_communitys_rows` | Owner gets 404 on Beta's ZEV, participant, metering point, tariff and invoice detail |
| `test_tenant_opens_only_their_own_sent_invoice` | Own sent invoice 200; own draft and Alice's invoice 404 |
| `test_zev_scoped_reports_matrix` | Readiness and period overview: admin 200/200, owner 200 (Alpha) / 403 (Beta), tenant and guest 403 |
| `test_dashboard_summary_matrix` | Admin needs `zev_id` (400 without); owner gets the owner summary for Alpha, 403 for Beta; tenant/guest always get the participant summary and never Beta's totals |
| `test_self_service_statement_matrix` | Tenant self-service 200; guest 400 (not self-service, so `zev_id`/`participant_id` required); owner 200 for Alpha's participant, 403 for Beta's |
| `test_mcp_list_zevs_matrix` | Admin lists both ZEVs, owner only Alpha; tenant and guest are refused by the endpoint (403) |

**`SingleRelationshipWriteMatrixTests`** (10) — status per (admin, owner, tenant, guest):

| Test | Asserts |
|---|---|
| `test_zev_settings` | PATCH Alpha 200/200/403/403; PATCH Beta 200/404/403/403 |
| `test_participant_edit` | PATCH Alpha participant 200/200/403/403; Beta participant 200/404/403/403 |
| `test_create_metering_point` | POST under Alpha 201/201/403/403; under Beta 201/400/403/403 (field error) |
| `test_create_tariff` | Same shape as metering points |
| `test_invoice_workflow` | Approve Alpha draft 200/200/403/403, Beta draft 200/404/403/403; delete Alpha draft 204/204/404/404, Beta draft 204/404/404/404 |
| `test_export_job_creation` | Alpha 202/202/403/403; Beta 202/403/403/403 |
| `test_disable_zev` | Alpha 200/200/403/403; Beta 200/404/403/403 |
| `test_account_linking_is_admin_only` | 200/403/403/403 |
| `test_impersonation` | Admin may impersonate tenant and another owner (200), not a guest or an admin (400); owner always 403 |
| `test_self_setup_needs_an_owner_account` | Tenant and guest 403; owner with an active community 400 |

A deliberate mutation (owner branch of `_scope_by_role` returning every row)
fails the list, detail and MCP checks, so the suite discriminates.

### Backend — `zev/test_access.py` (PR 3)

Currently 30 tests. `AccessGrantRestoreTests` in
`backups/test_restore_zev.py` covers restore separately.

**`ZevAccessGrantModelTests`** (7): one open grant per account and ZEV; a closed
and an open grant may coexist; the window may not end before it starts; revoke
ends the window yesterday; revoking a grant that never took effect deletes it;
revoking an ended grant changes nothing; a role change ends one row and opens
another.

**`AccessHelperTests`** (11) covers manager, viewer, stranger, admin and
anonymous access, string and invalid IDs, ID sets, inclusive date bounds,
future grants and `is_last_manager`. `participant_zev_ids` skips ended rows
unless asked and counts future rows as current. Repeated grant checks reuse
both queries. Overlapping invalidations cannot revive revoked access.

**`ManagerAvailabilityTests`** (5): only active accounts, by grant or role,
count as managers; pending and future grants of an unmanaged ZEV can go.

**`CreatorGrantTests`** (6): creating a ZEV makes its owner manager;
saving without an owner change adds nothing; granting manager to a viewer
promotes the existing grant; the owner's grant can be revoked afterwards;
granting manager twice keeps one grant; a transfer import makes the importer
manager.

**`GrantMigrationTests`** (1, `TransactionTestCase`): migrating forward from
`0030` grants every owner, from the creation date even when `start_date` is in
the future.

### Backend — `zev/test_access_scoping.py` (PR 4; 14 tests, shipped)

World: the regression world (`AccessWorldMixin`) plus `acc_viewer` (viewer of
Alpha) and `acc_viewer_manager` (viewer of Alpha, manager of Beta).

**`ViewerTests`** (6): a viewer's lists equal the manager's for every list in
the regression suite; readiness/period overview of its ZEV only, and the
community dashboard; it cannot file a row under Alpha (403 at the gate for a
pure viewer, 400 on the payload for one that manages Beta); `download-pdfs`
(200) and annual statement export creation (202) are open to it. It may use the MCP server
(`list_zevs` = Alpha); a disabled Alpha stays readable, refuses writes (viewer
and manager 403) and disappears for its participants.

**`ViewerWriteRouterWalkTests`** (1): walks the URL configuration (every
`api/v1/` route except `auth/`, `public/`, `backups/`, and the declared
read-only POSTs `invoice-download-pdfs`, `export-job-create`,
`feasibility-calculate`, `mcp`) and tries every unsafe method with an empty
body, in a rolled-back savepoint, as both accounts. Alpha's rows (ZEV,
participants, meters, assignments, tariffs, periods, invoices, readings, import
logs, grants) must be unchanged after every attempt, and the pure viewer must
never get a 2xx. More than 100 attempts. With the write rule disabled it fails
on tariff edits/deletes, reading deletes and invoice approve/cancel/PDF/send.

**`MultiRelationshipScopingTests`** (4): a tenant in two ZEVs sees both
ZEVs' sent invoices and meters; an owner of Alpha who rents in Beta sees all of
Alpha plus its own Beta invoice (not Beta's draft), only Alpha's ZEV record, no
Beta tariffs, cannot write its Beta participant row (404), gets the participant
dashboard for `zev_id=Beta` and its own Beta statement (`sent_only=True`); a
manager of two ZEVs sees and edits both and must name one on the dashboard
(400); a manager who is also a participant of the same ZEV sees its unsent
invoices through the grant.

**`FormerParticipantTests`** (3): with the row ended yesterday the tenant keeps
its sent invoice (list and detail) and loses meters, community dashboard totals
and the self-service statement (404); a current row elsewhere keeps that ZEV.

Existing tests adjusted in PR 4: `zev/test_scoping.py` (new attribute names,
fake request carries a method); `accounts/tests.py` `test_user_role_helpers`
and `testing/test_factories_smoke.py` (no `is_zev_owner`; the factory owner can
manage its ZEV); `exports/tests.py` "lost ownership" changes `owner` through
`save()` so the grant moves; two time-travel tests
(`invoices/test_dynamic_tariff_pricing.py`, `tariffs/test_dynamic_source_link_api.py`)
backdate the owner grant before patching "today" into the past.

### Backend — current coverage of PR 5 and later corrections

`zev/test_access_api.py` (44 tests):

**`ZevAccessGrantApiTests`** (17): managers, viewers and admins list the
grants, a stranger gets 404; ended grants only with `include_ended`; a manager
gives an existing account access (case-insensitive email, notice in the ZEV's
language, audited); the grantee sees the ZEV at once; viewers get 403 (audited
`DENIED`) and strangers 404 on create; refusals (an admin, an account that
already has access, a past end date, an unknown role); a disabled ZEV refuses
changes except by an admin; a role change keeps the history (two rows); the
last manager cannot be downgraded, given an end date or revoked; with a second
manager the first may leave; revoking a viewer ends its access; a planned end
date keeps access until then; an unknown grant returns 404 before PATCH payload validation;
a deactivated manager does not count; an admin may deactivate the only manager.
Audit failure rolls back PATCH and DELETE.

**`ZevAccessInvitationTests`** (20): an unknown email gets an inactive account
without password or `may_create_zev`, a grant and an `invitation` token, and
the email carries the link and the 7 days; accepting signs in, reports
`purpose: "invitation"` and reaches the ZEV (a signup token still reports
`"signup"`); the link is valid at 6 days and not at 8; resending replaces the
link and is refused once the account is active; revoking an unaccepted
invitation removes the account, an accepted one keeps it; a failed send keeps
the grant, answers `email_sent: false` and is audited `FAILED`; a custom
template is used and a broken one falls back to the default; attribute traversal
in a template falls back safely; a passwordless participant receives an access
invitation, accepts it and sets a password; a role change between accepting the
invitation and choosing a password succeeds; a participant whose invitation email
failed is inactive and the resend issues a fresh token; a participant session is invalidated
on its first grant; cancellation restores participant login and spends the
invitation when no independent access remains, but preserves inactivity with
another grant; only enabled OAuth providers count as login credentials; a
manager invitation lets the inviter leave only once accepted; an admin can
revoke the pending invitation of an unmanaged ZEV; only an admin can invite a
passwordless manager of another ZEV.

**`AccountsAroundGrantsTests`** (7): `/auth/me` lists every ZEV the account
relates to with access and participant rows, plus `may_create_zev`; self-setup
needs `may_create_zev`; self-registration sets it; a grant holder's password
survives `ensure_participant_account`; a manager cannot edit a participant row
of an account with its own login (its email stays); a manager's party edit never
reaches a login of its own; a participant-only account still follows its
participant record.

`zev/test_manager_concurrency.py` — PostgreSQL regressions cover competing removals,
multi-ZEV rollback, stale targets/audit links, authority changes during parent and
relationship-lock waits (including a deleted caller returning 403 with a denied
audit snapshot and no actor FK), onboarding consumption after unlink, changing account
relationships, lock ordering and concurrent FK insertion. Workers have SQL timeouts;
blocking assertions identify the intended holder. SQLite skips these cases;
PostgreSQL CI runs them.

`accounts/test_access_migration.py` — **`AccessGrantsAccountsMigrationTests`**
(3, `TransactionTestCase`): a role list turns the switch on and restarts the
grace period; an empty list leaves it off; existing owner accounts keep
`may_create_zev`.

Existing tests changed with the behaviour: the 2FA tests
(`accounts/test_mfa_enforcement.py`, `test_passkeys.py`,
`test_admin_users_list.py`) set `mfa_required`, and per-role cases became
"covers every account" / "off blocks nobody"; `zev/tests.py` (an account may
hold several participant rows, admins cannot be linked, unlink leaves the role,
onboarding leaves roles alone); `accounts/test_impersonation.py` (any active
non-admin; admins and inactive accounts refused); `accounts/test_api_keys.py`
(`/auth/me` costs two more queries); `invoices/test_field_catalog.py` covers
the new keys; `zev/test_access_regression.py` `test_impersonation` (a guest is
now 200, commented as intended).

Frontend in PR 5 (the parts the changed API shapes require):
`tests/account-list.test.ts` (new `Membership` shape, link and impersonation
rules) and `tests/templates-hub.test.ts` (PDF and email template tabs).

### Frontend (PR 6, shipped)

- `tests/community-access.test.ts` (25) covers relationship priority, shell
  roles, write scope, participant IDs, community selection, names and scope
  notes. `communityEntries` carries team paths and the direct level together.
- `tests/route-guard-matrix.test.ts`: the route matrix per shell role, plus
  relation cases (a viewer reads the ZEV pages, a participant-only selection
  gets the participant routes, `former` reaches My documents only, a manager
  relation opens the ZEV pages for a `participant`-role account).
- `tests/layout-nav.test.ts`: navigation per role with `entries` in the mock
  (single-relationship accounts unchanged).
- `tests/zev-access-section.test.ts` (5): lists grants with role and pending
  badge; a viewer gets no actions; a manager gives access by email (invited
  toast); "Make manager" acts at once, "Make viewer" asks first; the
  last-manager refusal is shown from the server message.
- `tests/viewer-readonly.test.ts` checks the Participants and Tariffs toolbars,
  invoice setup and empty import history. `screenshots/tariff-presentation.spec.ts`
  checks that the empty tariff list keeps the PDF action and hides creation for viewers.
- The PR 5 tests (`verify-email`, MFA switch, account chips) are unchanged.

Plus `npm run lint`, `lint:style`, hex check, `test:unit`, `build`.

### PR 7 (shipped)

Backend: `accounts/test_access_migration.py`
`CollapseUserRoleMigrationTests.test_every_role_but_admin_becomes_user_and_back`
(forward to `user`, reverse by grant / participant link); the suite's old
roles became `UserRole.USER`, with `may_create_zev=True` where a test
self-sets up a ZEV and an owned ZEV where a test needs an account that
manages something (no role gate any more). Changed expectations:
`accounts/tests.py` `MeEndpointParticipantContextTests` (memberships instead
of `zev_name` / `zev_count`); `invoices/test_reports.py`
`test_account_that_never_took_part_is_served_as_a_manager` (400, was a 404
for the participant role); role loops in `test_impersonation.py`,
`test_dashboard.py`, `test_oauth.py` and `zev/tests.py` iterate account kinds
(plain, manager, participant, self-registered) instead of roles.

Frontend: tests build accounts as `role: 'user'` plus `memberships` or a
mocked `relation`; `managed-zev-selection.test.ts` tests
`resolveCommunitySelection` and the provider on memberships (the selection
resolves before the ZEV list loads); `community-eyebrow.test.ts` covers the
labels above, including the dashboard naming the selected community with two
memberships; `account-list.test.ts` the admin/user filter and the
"without a community" stat.

### Acceptance criteria

- [x] Every account with one relationship sees and can do exactly what it could before (PR 2 suite green from PR 3 on).
- [x] One account can be a participant in two ZEVs, and a manager in one ZEV and a participant in another; each ZEV shows what that relation allows.
- [x] A ZEV can have several managers and viewers; the last manager cannot be removed.
- [x] A viewer sees everything a manager sees in that ZEV and every write is refused by the backend.
- [x] A manager can invite an unknown email; the invitee sets a password and lands in the ZEV without the setup wizard.
- [x] A former participant sees their sent invoices and nothing else of that ZEV.
- [x] Admins can impersonate any non-admin account and see its full union.
- [x] 2FA is the single global `AppSettings.mfa_required` switch; turning it on gives every account the grace period.
- [x] `User.role` holds only `admin`/`user` after PR 7, and nothing reads `is_zev_owner`.
