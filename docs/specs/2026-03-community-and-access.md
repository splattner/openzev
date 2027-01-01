# Feature Spec: Community and access management

- Spec ID: SPEC-2026-community-access
- Status: Approved
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-03-24
- Target Release: Ongoing baseline
- Related Issues: n/a (baseline)
- Related ADRs: 0001, 0003, 0008
- Impacted Areas: backend, frontend, docs

---

## 1. Problem and outcome

ZEV operators, administrators, and energy consumers need a safe, multi-tenant
system for managing communities (ZEVs), users, participants, and metering
points while enforcing strict role boundaries. Access must be scoped per ZEV
ownership so that no user can see or modify data outside their tenant.

**Outcome:** consistent role-aware behaviour in every UI page and API endpoint,
with backend-enforced ZEV scoping and frontend UX guardrails.

---

## 2. Scope

### In scope

- User model with a platform role (`admin` or `user`) plus per-ZEV access
  from grants and participant links (#761, SPEC-2026-10-zev-access-grants)
- Authentication (JWT via SimpleJWT), self-registration, email verification,
  password management, impersonation
- ZEV CRUD and owner lifecycle (creation wizard, self-setup, owner transfer)
- Participant master data CRUD and account lifecycle (auto-creation, invitation,
  link/unlink)
- Metering point and assignment CRUD (covered in depth in
  `2026-03-metering-point-management.md`)
- Frontend route protection and navigation visibility
- Community switcher and per-community shell (ManagedZevProvider)

### Out of scope

- External IAM / SSO providers
- Multi-tenant billing across unrelated organisations
- Metering data import, tariffs, invoicing (separate specs)

---

## 3. Data model

### 3.1 User

Extends `AbstractUser` (Django `accounts.models`).

| Field | Type | Description |
|---|---|---|
| `id` | `IntegerField` (PK, auto) | Django default PK |
| `username` | `CharField(150)` | Unique login name |
| `email` | `EmailField` | The account's identifier: unique case-insensitively among non-blank addresses (`UniqueConstraint(Lower("email"), condition=~Q(email=""), name="accounts_user_email_unique_ci")`, `accounts.0027`). Blank is allowed and not unique. `accounts.0026` first folded existing duplicates: participant-only accounts move their participant rows and parties to the strongest account for the address and are deleted; an account with a login of its own that cannot be folded keeps its username but loses the address (printed by the migration). #1005 |
| `first_name` | `CharField(150)` | |
| `last_name` | `CharField(150)` | |
| `role` | `CharField(20)` choices `UserRole` | `admin` or `user` (default `user`); migration `accounts.0021` mapped the old `zev_owner` / `participant` / `guest` to `user` |
| `may_create_zev` | `BooleanField` (default `False`) | May set up a ZEV of its own through self-setup (§7.3); set by self-registration |
| `independent_login_required` | `BooleanField` (default `False`, `editable=False`) | Preserves independent authentication after access revocation; account policy in onboarding spec §4; schema migration `accounts.0024`, existing independent accounts backfilled by `accounts.0025` without revoking credentials or sessions |
| `password_from_participant_link` | `BooleanField` (default `False`, `editable=False`) | Password enrollment origin; lifecycle and upgrade policy in onboarding spec §4 |
| `must_change_password` | `BooleanField` (default `False`) | True for issued passwords, self-registration and first-use invitation acceptance without independent credentials. Participant-only accounts start False. |
| `initial_password_hash` | `CharField(max_length=128, blank=True, default="", editable=False)` | Salted Django verifier of the issued first password, retained for reuse checks only (§5.8) |
| `temporary_password_expires_at` | `DateTimeField(null=True, editable=False)` | Absolute deadline for the issued first password, cleared with setup |
| `is_active` | `BooleanField` | `False` until email verification for self-registered users |
| `preferred_zev` | `ForeignKey('zev.Zev')`, null, `SET_NULL` | Account-level default community: an account with several communities lands here on login. `None` = first managed by name. Set by the frontend via `/auth/me/` |

**Computed properties:**

| Property | Logic |
|---|---|
| `is_admin` | `role == 'admin'` OR `is_superuser` |

`is_zev_owner` was removed with #761: whether an account may manage a ZEV is
`zev.access.can_manage(user, zev)` (§4).

### 3.2 UserRole enum

| Value | Label |
|---|---|
| `admin` | Admin |
| `user` | User |

What a `user` account may do in a ZEV comes from its grants and participant
links there (§4.1), never from the role.

### 3.3 EmailVerificationToken

| Field | Type | Description |
|---|---|---|
| `id` | `IntegerField` (PK, auto) | |
| `user` | FK → `User` (`CASCADE`) | |
| `token_hash` | `CharField(64)`, unique, indexed, non-editable | SHA-256 hex of `secrets.token_urlsafe(48)`, see [credential storage](2026-12-stored-credentials.md) |
| `purpose` | `CharField(20)` | `signup` (default) or `invitation` |
| `created_at` | `DateTimeField` (auto) | |
| `consumed_at` | `DateTimeField` (nullable) | Set when consumed |

An unconsumed link is valid for 24 hours after creation for signup and 7 days for an invitation.

### 3.4 Zev

(Full field list in `2026-03-admin-governance-and-settings.md`; key access-relevant fields here.)

| Field | Type | Description |
|---|---|---|
| `id` | `UUIDField` (PK) | Auto-generated |
| `name` | `CharField(200)` | Community display name |
| `start_date` | `DateField` | Community start date |
| `zev_type` | `CharField(10)` | `zev` or `vzev` |
| `postal_code` | `CharField(10)`, blank | Connection postcode used for operator suggestions, VSE preview, savings and the [ElCom advisory](2026-12-elcom-advisory.md) |
| `grid_operator` | `CharField(200)`, blank | Name of the VNB — free text (see §3.4a) |
| `grid_operator_elcom_id` | `PositiveIntegerField`, null | ElCom operator id when the name was picked from the official list; null when typed |
| `tariff_source_url` | `URLField(500)`, blank | Where this operator publishes its machine-readable tariffs (Art. 7b StromVV); used by the tariff import — see `2026-09-vse-tariff-import.md` |
| `billing_interval` | `CharField(20)` | `monthly`, `quarterly`, `semi_annual`, `annual` |
| `disabled_at` | `DateTimeField`, null, indexed | Set when the ZEV is disabled (retired, not deleted); `null` = active. Read-only on `ZevSerializer` — only `disable`/`enable` may change it (§7.1a) |
| `disabled_by` | FK → `User` (`SET_NULL`), null | Who disabled it (manager or admin); `related_name="+"` |
| `disabled_reason` | `CharField(500)`, blank | Free-text reason passed to `disable` |
| `created_at` | `DateTimeField` (auto) | |
| `updated_at` | `DateTimeField` (auto) | |

**Ordering:** `["name", "id"]` — the trailing `id` keeps paginated walks
stable (§3.7).

### 3.4a Grid operator picker

`grid_operator` stays free text; `grid_operator_elcom_id` records *which*
official operator it is when the user picked one. The pair exists because the
same utility was reaching the database as "EKZ", "Elektrizitätswerke des
Kantons Zürich", or a typo — and the value is printed on contracts and
invoices via `{{ zev.grid_operator }}`.

**Source.** ElCom publishes its electricity-tariff data as Linked Data on the
federal LINDAS platform under `TermsOfUse/Provide-the-Source`. `manage.py
fetch_grid_operators` queries the SPARQL endpoint and writes
`backend/zev/data/grid_operators.json` (553 operators for 2026, ~82 KB): id,
name, UID, website, plus the source, cube, licence, period and fetch date.

**Shipped as a fixture, not queried live.** The list changes on a tariff-year
cadence, and the self-setup wizard is the first form a new owner sees — it
must not fail because an external SPARQL endpoint is unreachable. Run the
command once per tariff year and commit the result. It refuses to write when
fewer than `--min-operators` (default 400) come back, so a changed query or
cube cannot silently truncate a good fixture.

**A suggestion source, not a constraint.** Deliberately not a foreign key: an
operator missing from ElCom's tariff cube — a recent merger, a small municipal
works — must still be enterable. The frontend uses an `Autocomplete`, and
`grid_operator_elcom_id` is derived from the typed name on every change, so
editing a picked name by one character drops the id rather than leaving it
pointing at a different utility. `ZevSerializer.validate_grid_operator_elcom_id`
rejects ids that are not in the shipped list; `None` is always valid.

Existing ZEVs needed no backfill — the field is simply null for them.

`tariff_source_url` sits beside these two for the same reason they do: it
belongs to the operator relationship, not to billing configuration. It is
per ZEV rather than in `AppSettings` because there is no central registry —
each operator hosts its own address — and one deployment serves ZEVs on
different operators.

### 3.5 Participant and Party

Since #761 phase 2 (ADR 0028, SPEC-2026-10-zev-parties) a participant is a
**party's** billing relationship with the ZEV. Names, contact data and the
address are the party's.

**`zev.Party`**

| Field | Type | Description |
|---|---|---|
| `id` | `UUIDField` (PK) | Auto-generated |
| `zev` | FK → `Zev` (`CASCADE`, `related_name="parties"`) | A party belongs to one ZEV |
| `kind` | `CharField(20)` choices `PartyKind` | `person` (default) or `organisation` |
| `title` | `CharField(10)` choices `PartyTitle` | `mr`, `mrs`, `ms`, `dr`, `prof`, or blank |
| `first_name`, `last_name` | `CharField(100)`, blank OK | For an organisation: its contact person |
| `organisation_name` | `CharField(200)`, blank OK | |
| `name_addition` | `CharField(200)`, blank OK | Second name line (another household member, "c/o …") |
| `email` | `EmailField`, blank OK | Required at participant API validation level |
| `phone` | `CharField(30)` | |
| `address_line1`, `address_line2` | `CharField(200)` | |
| `postal_code` | `CharField(10)` | |
| `city` | `CharField(100)` | |
| `notes` | `TextField` | |
| `sort_name` | `CharField(200)`, indexed, not editable | `organisation_name` or `last_name`, set on save |
| `created_at`, `updated_at` | `DateTimeField` (auto) | |

`clean()`: a person needs `last_name`, an organisation `organisation_name`.
Properties: `person_name` (`"{title_display} {first_name} {last_name}"`),
`display_name` (organisation name or person name), `name_lines`
(`display_name`, then `name_addition`), `qr_name` (name lines on one line, at
most 70 characters). Ordering `["sort_name", "first_name", "id"]`.

**`zev.Participant`**

| Field | Type | Description |
|---|---|---|
| `id` | `UUIDField` (PK) | Auto-generated |
| `zev` | FK → `Zev` (`CASCADE`) | Parent community |
| `party` | FK → `Party` (`RESTRICT`, `related_name="participations"`) | Same ZEV (`clean()`); several participations may share a party |
| `user` | FK → `User` (`SET_NULL`, nullable) | Linked user account (optional) |
| `valid_from` | `DateField` | Start of participation |
| `valid_to` | `DateField` (nullable) | End of participation (open = active) |
| `anonymized_at` | `DateTimeField` (nullable, non-editable) | Set once on anonymisation. `anonymized_participant_unlinked` requires a null `user` once set. |
| `notes` | `TextField` | |
| `allocation_weight` | `DecimalField(12, 4)`, `MinValueValidator(0.0001)` | Default `1`. Unitless relative weight for splitting a `COMMUNITY`-mode metering point's costs and a `weight`-keyed `SHARED_*` tariff (`SPEC-2026-08-shared-metering-points`) — never a percentage, per-mille, or Wertquote |
| `created_at` | `DateTimeField` (auto) | |
| `updated_at` | `DateTimeField` (auto) | |

**Facade:** `kind`, `title`, `first_name`, `last_name`, `organisation_name`,
`name_addition`, `email`, `phone`, `address_line1`, `address_line2`,
`postal_code`, `city` (`PARTY_FACADE_FIELDS`) are properties that read the
party; setting one stages the value, and `save()` creates the party (none yet)
or writes the staged values to it, in one transaction. `save(update_fields=…)`
routes facade names to the party. `refresh_from_db()` drops staged values. ORM
lookups use `party__…`. The default manager (`ParticipantManager`, also the
base manager) always `select_related("party")`.

**Ordering:** `["party__sort_name", "party__first_name", "id"]`.

**Computed properties:** `full_name` / `display_name` → `party.display_name`;
`name_lines` → `party.name_lines`; `get_title_display()`.

**`zev.ZevPartyRole`** — a party's dated role in the ZEV (`issuer`,
`representative`, `landowner`; at most one issuer and one representative on
any day). The issuer and the representative make the party's accounts
managers of the ZEV while the role lasts (§4.1); a landowner gets nothing.
Model, constraints and the `zev/parties.py` service: SPEC-2026-10-zev-parties
§4.4–4.5, access §5.5.

### 3.6 MeteringPoint and MeteringPointAssignment

Covered in `2026-03-metering-point-management.md`. Relevant to access:
- MeteringPoint has FK → Zev (CASCADE).
- MeteringPointAssignment links a metering point to a participant with
  `valid_from`/`valid_to` range.
- Assignments are constrained within the participant's own validity window.
- Only one active assignment per metering point at a time.

### 3.7 List ordering must be a total order

Every DRF list endpoint is paginated by the project default
(`PageNumberPagination`, `PAGE_SIZE = 50`), which is `LIMIT`/`OFFSET`. Page 1
and page 2 are separate queries, and Postgres makes no promise about the
relative order of rows that tie on the `ORDER BY` key across separate queries.
A tie straddling a page boundary can therefore come back on *both* pages or on
*neither* — silently, with no error.

This was latent while clients only ever fetched page 1. Once the frontend
started walking the whole chain (`fetchAllPages`, #484), "the complete set"
could quietly be missing a row (#489).

**Rule:** every `Meta.ordering` must reach a unique column — in practice by
appending `"id"` unless a unique field is already in the list
(`MeteringPoint.meter_id`, `FeatureFlag.name`, `OAuthProvider.name`,
`User.username` are the exceptions that need nothing). The same applies to any
`.order_by()` in a view, which **replaces** `Meta.ordering` outright rather
than extending it, so a model-level tiebreaker does not reach it —
`VatRateListCreateView` and `AdminApiKeyListView` sort for themselves and
carry their own trailing `"id"`.

Changing `Meta.ordering` generates an `AlterModelOptions` migration, which is
metadata only and a no-op against the database.

Both halves are pinned by `backend/testing/test_pagination_ordering.py`: a
model-level check that walks every model in the project's own apps, and
per-view checks driven through a real request.

---

## 4. Roles and permission classes

Accounts combine their relationships within each ZEV (ADR 0027, superseding
ADR 0003). `backend/zev/access.py` resolves management and read access through
`can_manage`, `can_view`, `managed_zev_ids` and `viewable_zev_ids`.
`participant_zev_ids` and `live_participant_q` cover participant links.

### 4.1 Relationships and the platform role

`User.role` is either `admin` or `user`. Admins have platform-wide access,
including configuration and impersonation. Other accounts get access as follows.

| Relationship | Access |
|---|---|
| Active `ZevAccessGrant` with role `manager` | Manage that ZEV |
| Active grant with role `viewer` | Read community data, excluding team rosters |
| Active issuer or representative role | Manage the ZEV through `Party.user`, a linked participation or a linked team |
| Landowner role alone | No management access |
| Participant link (`Participant.user`) | Read own rows where permitted (§4.4). Rows with no `valid_to` or an end date of today or later count, even before `valid_from`. |
| No relationship | No access to community records |

A grant can be direct or held through current team membership. The strongest
active relationship wins. A team admin controls the roster and accepts
specific access offers. Members can leave their team. Independent sign-in
remains required after departure. See [team access](2026-12-access-teams.md)
for authority and revocation.

`User.is_zev_owner` and `Zev.owner` were removed (#761, `zev.0037_remove_zev_owner`).
The dated issuer role identifies the issuer on documents. Active issuer and
representative roles count towards the last-manager rule and appear in
`memberships` under `roles` (SPEC-2026-10-zev-parties §5.5).

- The wizard and self-setup make the designated account’s party issuer and
  landowner. `grant_manager_until_role` covers the days before a future start
  date. Self-setup requires an admin or `User.may_create_zev` and checks for
  existing active communities (§7.3).
- A transfer import calls `grant_manager(zev, user)` for the importer. It keeps
  an active manager grant, promotes an open grant or creates a new one.
- Direct admin creation via `POST /zevs/` creates no grant.

For annual statements and financial summaries, `_is_participant_call` in
`invoices/views_reports.py` checks community access first. A caller who can
view the named ZEV can request a report. A caller with community access elsewhere
is treated as a participant only for a named ZEV where they currently participate.
For accounts without community access, any participation, even an ended one,
counts. Participant calls return `404` because issued documents are in the inbox
(ADR 0045). Other calls still require the appropriate IDs and ZEV access.

Concurrent manager removal and waiting-request authorization follow
SPEC-2026-10-zev-access-grants §7.1; regressions are listed in its §13.

### 4.2 Backend permission classes

Defined in `accounts/permissions.py` and `zev/permissions.py`.

| Class | Location | Logic |
|---|---|---|
| `IsAdmin` | `accounts` | `user.is_authenticated AND user.is_admin` |
| `HasZevAccess` | `accounts` | Requires authentication. Admins pass. Other accounts need a non-empty `viewable_zev_ids(user)` for safe methods and `viewer_allowed_actions`, or `managed_zev_ids(user)` for writes. The scoped queryset or an explicit `can_view` or `can_manage` check restricts access to the target ZEV. |
| `HasZevReadAccess` | `accounts` | `HasZevAccess` that treats every request as a read — for the MCP endpoint, POST-only but read-only (ADR 0025), so a viewer may use it |
| `BaseZevScopedPermission` | `zev` | Base class for ZEV-tenant-aware permissions; `has_permission` (coarse gate) and `has_object_permission` (per-ZEV decision), §4.3 |
| `ZevManagementPermission` | `zev` | Extends `BaseZevScopedPermission`; POST restricted to admin only (DELETE is not a supported method on `ZevViewSet` at all); write methods on an already-disabled ZEV also require admin (`has_object_permission`) |
| `ZevDisablePermission` | `zev` | `admin` or `can_manage(user, zev)`, without the disabled-ZEV write block |
| `MeteringPointPermission` | `zev` | Extends `BaseZevScopedPermission`; `allow_participant_safe_methods = True` |
| `MeteringPointAssignmentPermission` | `zev` | Extends `BaseZevScopedPermission`; no participant safe-method override |

### 4.3 BaseZevScopedPermission detail

`has_permission(request, view)` checks the account before loading any object.

1. Reject anonymous requests. Allow admins.
2. For safe methods, allow requests if `allow_participant_safe_methods` is set
   or `viewable_zev_ids(user)` is non-empty.
3. For other methods, require a non-empty `managed_zev_ids(user)`.

`has_object_permission(request, view, obj)` checks the individual record.

1. Allow admins.
2. Resolve the ZEV from the object itself (`Zev`), from `obj.zev` (`Participant`,
   `Party`, `ZevPartyRole`, `Building`, `MeteringPoint`), or from
   `obj.metering_point.zev` (`MeteringPointAssignment`, `PvPlane`). Deny access
   if the ZEV cannot be resolved.
3. For writes, require an enabled ZEV and `can_manage(user, zev)`.
4. For safe methods, require `can_view(user, zev)` or both
   `allow_participant_safe_methods` and `zev.participants.filter(user=user).exists()`.
   The queryset applies the participant visibility restrictions in §4.4.

`ZevViewSet.disable` uses `ZevDisablePermission` so managers can reach the
action on an already disabled ZEV. The view returns `400` ("already disabled")
instead of a permission error (`403`).

### 4.4 Read scoping and the `zev_id` filter (`ZevScopedQuerySetMixin`)

`scope_queryset` applies `_scope_by_relation` before the optional `?zev_id=`
filter. An explicit ID can only narrow the caller's access (#411).

Class attributes each viewset declares:

| Attribute | Meaning |
|---|---|
| `zev_lookup` | ORM path from the model to its `Zev` (`""` for `ZevViewSet`) |
| `participant_path` | ORM path from the model to its `Participant` (`""` for `ParticipantViewSet`); `None` = a participant link reveals nothing |
| `participant_distinct` | `True` when the participant path crosses a to-many relation |
| `participant_visible` | optional `Q` a row must also match to be visible through a participant link |
| `participant_access_survives_end` | `True` when ended participant rows still count (document inbox) |
| `participant_survives_disabled_zev` | `True` when a participant keeps seeing the rows although their ZEV is disabled; default `False`, set only by the document inbox (`inbox.views.DocumentViewSet`, ADR 0045) |
| `viewer_allowed_actions` | unsafe-method actions that only read (`InvoiceViewSet`: `{"download_pdfs"}`) |
| `scope_parent_path` | write-scoping path, §4.5 |

| Viewset | `zev_lookup` | `participant_path` | Notes |
|---|---|---|---|
| `ZevViewSet` | `""` | `None` | Participants need separate community read access to see settings and bank details |
| `ParticipantViewSet` | `zev` | `""` | |
| `MeteringPointViewSet` | `zev` | `assignments__participant` | distinct |
| `MeteringPointAssignmentViewSet` | `metering_point__zev` | `participant` | |
| `TariffViewSet` / `TariffPeriodViewSet` | `zev` / `tariff__zev` | `None` | |
| `InvoiceViewSet` | `zev` | `None` (since #862 a participant reads their invoices from the document inbox) | `viewer_allowed_actions = {"download_pdfs"}` |
| `CreditViewSet` | `zev` | `None` (as above) | |
| `MeterReadingViewSet` | `metering_point__zev` | `metering_point__assignments__participant` | Custom `_participant_q` requires a current participant row and an assignment covering the reading’s Swiss calendar date. |
| `PvPlaneViewSet` | `metering_point__zev` | `metering_point__assignments__participant` | distinct |
| `PartyViewSet`, `BuildingViewSet`, `ZevPartyRoleViewSet` | `zev` | `None` | |
| `inbox.views.DocumentViewSet` | `zev` | `participant` | Exclude withdrawn documents from participant access. Keep delivered copies accessible after participation ends or the ZEV is disabled. |

**Reads.** Safe methods and `viewer_allowed_actions` include all rows for
admins. Other accounts see the union of two sets.

- Rows from `viewable_zev_ids(user)`, including disabled communities.
- Rows linked by `<participant_path>__user = user`. By default, these require
  a current participant record and an enabled ZEV. The inbox overrides both
  conditions and applies `participant_visible = Q(withdrawn_at__isnull=True)`
  to this set only.

**Writes.** For other methods, non-admin querysets include only rows from
`managed_zev_ids(user)`. A detail lookup outside that scope returns `404`
if the request reaches `get_object()`. A permission class can reject the
request earlier (§4.2). `ViewerWriteRouterWalkTests` in `zev/test_access_scoping.py`
checks that write attempts leave the viewed ZEV unchanged.

| `?zev_id=` | Result |
|---|---|
| omitted, or empty | relation scope only, unchanged |
| a ZEV in the caller's scope | narrowed to that ZEV |
| a ZEV outside the caller's scope | empty list (never that ZEV's data) |
| a non-UUID value | `400` with `zev_id` in the body |

`InvoiceViewSet` and `CreditViewSet` have no participant path (#862).
Participant-only accounts get empty lists and `404` for individual records.
They read delivered copies in the inbox. `sent_to_participant()` still
filters invoices for the inbox backfill and participant annual statements.

### 4.5 Write scoping (`ZevScopedQuerySetMixin`)

DRF checks object permissions on existing rows. On creation or reassignment,
the mixin also checks the **destination** ZEV (#424). Each viewset declares
the path from the submitted relation to that ZEV.

| Viewset | `scope_parent_path` |
|---|---|
| `ParticipantViewSet`, `PartyViewSet`, `BuildingViewSet`, `MeteringPointViewSet`, `TariffViewSet` | `("zev",)` |
| `MeteringPointAssignmentViewSet`, `PvPlaneViewSet` | `("metering_point", "zev")` |
| `TariffPeriodViewSet` | `("tariff", "zev")` |

`MeterReadingViewSet` and `ZevPartyRoleViewSet` declare paths but are
read-only. They expose no standard create, update or delete routes.

`perform_create` and `perform_update` call `assert_within_scope(validated_data)`
before saving.

1. Resolve the destination via `scope_parent_path`. Skip this check if the
   payload omits the relation or the caller is an admin.
2. If `can_manage(user, zev)` is false, return `400` on the relation field.
3. If `zev.disabled_at` is set, return `400` on the same field with the
   disabled-ZEV message. Otherwise allow the write.

Rejection is a field validation error rather than a permission denial so it
reads like DRF's other related-field errors and names the offending field
without describing the ZEV behind it.

**`assert_target_not_disabled(instance)`** checks the existing row's ZEV via
`zev_lookup`, including writes whose payload omits the parent relation.
Admins return before resolving the parent; other callers delegate to
`zev.scoping.assert_zev_not_disabled(user, zev)`, which raises 400
`{detail: "This ZEV is disabled. Ask an admin to re-enable it first."}`.
CRUD hooks and custom writes must check before mutation: tariff versioning,
duplication, series renaming, contract issuance, VSE apply, and import-log
deletion. Import-log deletion checks every selected ZEV before deleting any
log or reading; a mixed enabled/disabled selection is refused in full.
Reads, VSE preview, and invoice-link revocation retain their existing access.
These checks enforce disabled-state restrictions; they do not serialize a
concurrent disable with an in-flight request.

Tariffs, tariff periods, invoices and meter readings do not use
`BaseZevScopedPermission`. Their write paths need separate disabled-ZEV checks.
The reading viewset is read-only. `TariffViewSet` and `TariffPeriodViewSet`
delete directly in `perform_destroy` and must call the guard themselves.
Invoice actions use their audited `_deny_if_zev_disabled` check (invoice lifecycle spec §5.2).

Two consequences for anything added later:

- A new ZEV-scoped viewset must declare `scope_parent_path`, or its create
  route is unscoped. `None` disables the check.
- `perform_create` / `perform_update` overrides must go through
  `super()` rather than calling `serializer.save()` directly, or they step
  over the check. `AuditedUpdateMixin` sits in front of the scoping mixin and
  cooperates for this reason.

---

## 5. Authentication and account lifecycle

All API responses use [`Cache-Control: private, no-store`](2026-09-production-hardening.md#http-response-caching).

### 5.1 JWT authentication

Simple JWT signs and verifies access and refresh tokens with HS256 and
`JWT_SIGNING_KEY`. The issuer (`iss`) is the configured `FRONTEND_URL` with
surrounding whitespace and trailing slashes removed. The audience (`aud`) is
`openzev-api`. The same validation applies to cookies, Bearer authentication,
refresh and saved impersonation credentials. Tokens from the former Django
key or without the required claims fail validation. See
[ADR 0075](../adr/0075-independent-jwt-signing.md) for the cutover.

**Pre-authentication CSRF.** `GET /api/v1/auth/csrf/` (`AllowAny`, no authentication)
calls Django's `get_token` and returns `200 {"csrfToken": "<masked>"}` with
`Cache-Control` including `private, no-store` and `Vary` including `Cookie`.
Django sets the host-only CSRF cookie (`__Host-csrftoken` in production, `csrftoken` in debug) when missing or malformed.
For a valid cookie the view masks the secret again and clears the renewal
flag set by `get_token`. A delayed GET cannot overwrite a later rotation
with the old secret.

`SignInCsrf` and `JSONParser` apply to the following POST routes under `/api/v1/`.

- `auth/token/`, `auth/token/mfa/` and `auth/verify-email/`
- `auth/passkeys/authenticate/begin/` and `auth/passkeys/authenticate/complete/`
- `auth/oauth/login/<provider_slug>/` (send `{}`) and `auth/oauth/token-exchange/`
- `public/magic-link/consume/` and `public/onboarding/consume/`

OpenAPI requires a JSON body even for OAuth and passkey initiation, where
all fields are optional and callers can send `{}`. OAuth exchange also
requires the signed cookie from the provider callback in the same browser.

Send `application/json`, the cookie and `X-CSRFToken` with the masked value
or the current cookie value. The permission rejects other media types (415)
and uses `SessionAuthentication.enforce_csrf` even for anonymous callers and
requests with an Authorization header. Django checks the token and any
`Origin` against the API origin or `CSRF_TRUSTED_ORIGINS`. HTTPS requests
without `Origin` need a matching secure `Referer`. A CSRF failure returns
403 [`csrf_failed`](2026-12-api-error-codes.md) before throttling, credential
verification, account activation or link use. IP throttles run before JSON
parsing. The MFA throttle reads the challenge to identify the account and
charges malformed input to the caller’s IP. Invalid JSON returns 400.
Non-object JSON also returns 400 except on onboarding, which gives all
invalid links the same 404. Existing authentication can refuse a request earlier.

`accounts.sign_in.complete_sign_in` requires the `sign_in_csrf_checked`
marker set by the permission and calls `rotate_token` on session issuance.
Failures and pending challenges retain the pre-login secret. Routine refresh
reissues the same CSRF secret. Cookie clients must use the rotated value for
subsequent writes. Header-only bearer and API-key access to other resources
is unchanged.

**Token endpoint:** `POST /api/v1/auth/token/`

**Payload:** `{ email, password }` (preferred) or `{ username, password }` (backward-compatible)

Password fields preserve surrounding whitespace on creation, sign-in, setup, change and recovery. Rejected credentials return the same [401 response](2026-12-api-error-codes.md) for email and username sign-in. Missing or malformed input returns 400. See §5.9 for retry delays and temporary unavailability.

**Two-factor challenge.** With a confirmed TOTP device or passkey, password,
magic-link, onboarding, email verification and privileged OAuth sign-ins
return `200 {"mfa_required": true, "mfa_token": "<signed>", "methods": ["totp", "recovery_code"]}`
without auth cookies. Only `recovery_code` is offered for passkey-only accounts.
POST `/api/v1/auth/token/mfa/` with `{mfa_token, code}` completes the challenge.
User-verified passkey authentication signs in directly. The optional provider
`require_mfa_claim` check remains additional.

Helper `accounts.jwt_utils.make_jwt_for_user` and `add_custom_claims(token, user)` set the custom claims used for sign-in, session replacement, and impersonation:

| Claim | Value |
|---|---|
| `role` | `user.role` |
| `email` | `user.email` |
| `full_name` | `user.get_full_name()` |
| `must_change_password` | Snapshot for clients. Authorization uses the current user row (§5.8). |
| `setup_until` | Absolute Unix deadline for temporary-password sessions only. Checked on access, refresh and locked session rechecks. |
| `independent_setup` | True only for pending sessions authenticated by verified email, passkey or OAuth. Without it the live temporary password deadline applies even if `setup_until` is absent. |
| `impersonator_sv` | Session version of the admin starting impersonation. Required on access and refresh (§5.7). |
| `sid` | UUID of a live login, mandatory on access and refresh (§5.6b) |
| `mfa_verified` | True for an independent passkey or completed local MFA login, inherited by its child |
| `sv` | `user.session_version` — the account's session version when the token was issued (§5.6b) |
| `impersonated_by` | admin ID from the supplied (ID, session version) pair, only on impersonation sessions |
| `mfa_verified` | true only for verified sign-ins or impersonation by a verified administrator |
| `mfa_setup_until` | absolute Unix deadline for privileged setup, preserved across renewal |
| `src` | `"participant_link"` when `participant_link=True`; retains participant origin through credential login and session renewal, independently of recovery authority |
| `password_recovery_until` | set only with `password_recovery=True`: absolute Unix deadline, 15 minutes after completed participant-link login; preserved without extension by refresh, absent after recovery |
| `initial_setup_until` | Absolute Unix deadline 15 minutes after eligible email verification or temporary password login with `initial_setup=True`. Refresh preserves the original deadline. Absent during impersonation and after setup. |

**Session version check:** `CookieJWTAuthentication.get_user` refuses an access token without a live matching session or whose `sv` differs from `user.session_version` (`401`, code `session_revoked`) — see §5.6b. That check, and token validation generally, applies to an `Authorization: Bearer` header as before; an invalid, expired or signed-out **access cookie** is instead treated as no credentials (the browser sends it unprompted), so public `AllowAny` endpoints — the login page's `registration-enabled/` and `oauth/providers/` — keep answering `200`, while protected views answer `401` and drive the client's refresh.

**MFA policy enforcement.** The optional overdue policy limits interactive writes.
The [privileged requirement](2026-09-two-factor-authentication.md#73b-privileged-access)
also gates reads and checks live admin, creation, community and team authority.
Enforcement is immediate by default except in the isolated localhost demo.
Once enforced, unverified sessions get a restricted profile or 403 `privileged_mfa_required`,
and privileged API keys require `issued_with_mfa=True`. Pending password changes
always block API key access on both REST and MCP.

### 5.1b API key authentication

`accounts.authentication.ApiKeyAuthentication` (`backend/accounts/authentication.py`) accepts `Authorization: Api-Key ozv_<prefix>_<secret>` on every REST endpoint except the default-deny `accounts` app surface (`ACCOUNTS_API_KEY_ALLOWLIST`; see the module docstring). A key inherits its owner's access (admin, grants, participant links), is refused on unsafe methods when `read_only=True`, and marks the request `audit_source = "api_key"`.

`mcp_server.authentication.McpApiKeyAuthentication` (`backend/mcp_server/authentication.py`) subclasses it for the MCP endpoint (`POST /api/v1/mcp/` only — SPEC-2026-mcp-server): it also accepts `Authorization: Bearer ozv_…` (many MCP clients cannot send a custom scheme), skips the `accounts` allow-list and the read-only-by-method check (the endpoint is always `POST`; each MCP tool declares its own `read_only`), and marks the request `audit_source = "mcp"` instead of `"api_key"`. Only an admin or an account with a manager or viewer grant passes there (`HasZevReadAccess`); cookies/JWT are not accepted on that endpoint at all.

`analytics.authentication.AnalyticsTokenAuthentication` (`backend/analytics/authentication.py`) is a second non-user credential, accepted only by `GET /api/v1/analytics/series/` (SPEC-2026-analytics-dataset-api §8): `Authorization: Bearer oza_<prefix>_<secret>`, `request.user` anonymous and `request.auth` the `AnalyticsToken`, scoped to one ZEV or one participant, and re-checked per request against its creator's current access. It passes on any bearer value that is not shaped `oza_…`, so session JWTs still authenticate on that view. Every other endpoint answers `401` for it.

`PriceFeedAuthentication` accepts `Bearer ozp_<prefix>_<secret>` only on the
[price feed](2026-12-price-feed.md). The user stays anonymous. Each read rechecks the
token's community and access binding. Only sessions can issue or revoke credentials.

`GET /api/v1/auth/me/credentials/` and `GET /api/v1/auth/credentials/` (admin) list API keys, analytics tokens, price feed tokens and energy data push tokens in one shape (SPEC-2026-tokens-and-keys §5). Session-only: they authenticate with `CookieJWTAuthentication` alone and are absent from `ACCOUNTS_API_KEY_ALLOWLIST`.

### 5.1a Last-login tracking

`User.last_login` (Django's own `AbstractUser` field; no migration) is stamped
by `accounts.jwt_utils.record_login(user)` — a thin wrapper around Django's
own `django.contrib.auth.models.update_last_login`, the function
`django.contrib.auth` wires to the `user_logged_in` signal for the admin site,
which none of this project's login views raise (they return JSON, not a
redirect through `django.contrib.auth.login()`).

Called once by `accounts.sign_in.complete_sign_in` when any of these entry points issues a session:

- `CustomTokenObtainPairView.post` (password login, no second factor)
- `TokenMfaView.post` (the second step of a two-step login)
- `verify_email` (the auto-login on first verification)
- `oauth_token_exchange`
- `PasskeyAuthenticateCompleteView.post`
- `invoices.views_public.magic_link_consume`
- `zev.views_public.onboarding_consume`

Session renewal (including `session_revocation.keep_current_session` after a
password write), impersonation, failed attempts and pending MFA challenges
leave `last_login` as it was.

Surfaced only on `AdminUserSerializer` (§6.1); `/auth/me/`, impersonation
responses, and the detail view do not carry it.

**Token refresh** uses the CSRF-protected refresh cookie and single-use rotation under account and login locks.
See the [browser session contract](2026-12-browser-sessions.md) for expiry, 401 and 409 handling.

**Cookie transport** uses these root cookie names. All omit Domain, use
`Path=/` and `SameSite=Lax`, and set Secure outside debug. Only the CSRF
cookie is JavaScript-readable. `get_token` asks `CsrfViewMiddleware` to issue it.

| Purpose | Production | Debug |
|---|---|---|
| Access and refresh | `__Host-openzev_access`, `__Host-openzev_refresh` | `openzev_access`, `openzev_refresh` |
| Parked admin pair | `__Host-openzev_admin_access`, `__Host-openzev_admin_refresh` | `openzev_admin_access`, `openzev_admin_refresh` |
| Django session and CSRF | `__Host-sessionid`, `__Host-csrftoken` | `sessionid`, `csrftoken` |

Production never authenticates legacy names. `accounts.cookies.read_cookie`
uses the same prefix selection as issuance and deletion. The
`browser_cookie_middleware` wraps Django's session and CSRF middleware.
It rejects duplicate prefixed names and names that only match after
non-HTTP whitespace normalization. Space and tab may separate cookie pairs.
When a replacement is written or cleared, expire the corresponding old
host-only cookie if present. A main-pair change retires both old JWT pairs.
So does a refresh with no current refresh token. In that case, never
expire new names from a late response.
The [OAuth binding](2026-10-account-creation-and-sign-in.md#57-oauth) has
its own path in debug only. `CSRF_TRUSTED_ORIGINS` defaults to `CORS_ALLOWED_ORIGINS` in
development. Production requires a public HTTPS trusted origin (`accounts.E005`).

`accounts.W003` warns when the public HTTPS frontend origin has no exact or
wildcard match in the configured CSRF origins. Compare the frontend hostname in
lowercase and omit the default HTTPS port. Preserve the configured trust list.

**Production configuration checks:** `accounts.checks.production_hosts_configured` rejects empty, wildcard, or loopback-only `ALLOWED_HOSTS` (`accounts.E003`) and requires `FRONTEND_URL` to be a public HTTPS origin (`accounts.E004`). `production_configuration_configured` rejects the console email backend and incomplete SMTP settings (`accounts.E006`/`E007`), and rejects empty or development WebAuthn relying-party settings (`accounts.E008`/`E009`). These checks are skipped when `DEBUG=True`, which is the development `.env.example` mode.

**Frontend.** The credentialed Axios instance in `frontend/src/lib/api/client.ts`
bootstraps a mask for each sign-in and logout POST and for unsafe requests to the
configured API on a different scheme or hostname. Concurrent callers share the in-flight GET only.
The client never refreshes or replays bootstrap and sign-in requests on 401.
The login form renders immediately. `OAuthCallbackPage` waits for startup identity before
exchanging the code. After 15 seconds it offers a return to login without spending the code. `LinkEntry` removes public credentials from the address bar
immediately. `VerifyEmailPage` and `useLinkSignIn` wait for startup identity before
exchanging them. If the subsequent profile load fails, `SignInProfile` retries
only the profile for the current link visit and session.
Bootstrap times out after ten seconds. Identity, refresh, sign-in and logout
requests each time out after fifteen seconds.
`postSession` queues sign-in and logout behind any active refresh or prior session
change. A request started before or during the change cannot trigger refresh or
replay, even after completion. Browsers with Web Locks serialize these cookie
updates and refresh across tabs on the same frontend origin (`openzev-session`).
Without Web Locks, writers use a 30-second IndexedDB lease. Lock acquisition times out after 15 seconds.
Only a completed session or logout increments `openzev.sessionVersion` in
local storage. OAuth and passkey initiation and pending MFA leave it unchanged.
This counter contains no account data or credentials. A refresh
or logout waiting for the lock checks it again before sending. A changed
counter also prevents replay after refresh. With storage disabled the version
guard is local to the tab. Without Web Locks or IndexedDB only in-tab ordering is guaranteed.
Other writes to the configured API on the same scheme and hostname use
Axios's live cookie lookup, preferring `__Host-csrftoken` over `csrftoken`
even across ports. The client sends the value in `X-CSRFToken`.
Separate frontend and API origins require credentialed CORS and CSRF trust
for the exact frontend origin and a same-site deployment for Lax cookies.

**Rollout.** Deploy or revert the UI and API together. No migration, new
dependency, trust-list expansion or JWT invalidation is required. Reload old
tabs and restart pending OAuth exchanges. A rollback removes pre-login
enforcement and the extra exchange binding. Keep these checks on new sign-in
paths and retain the callback proof if OAuth handling changes independently.

**Audit.** Completed sessions follow the
[sign-in audit contract](2026-10-account-creation-and-sign-in.md#6-audit-trail).
`CustomTokenObtainPairView.post` records `auth.login_failed` with `status=failed`
and no actor for a wrong password, unknown username, or inactive account. Its
`target_display` holds the attempted `email` or `username` after field conversion.
For earlier field errors, retain only the first nonblank string (trimmed email,
then username). In both cases, replace NUL and lone surrogates with `?`. Credential failures
share one public response. Only admins see the [private delay reason](2026-05-audit-log-and-operational-traceability.md).

### 5.2 Self-registration

**Endpoint:** `POST /api/v1/auth/register/` (AllowAny)

**Payload:** `{ email }`

**Flow:**
1. Apply the per-IP throttle (`429` when exceeded). Return `403` when
   `zev_self_registration_enabled` is off. Require an object payload and validate
   the email, including the `User.email` model length limit (254 characters).
   Invalid input gets `400` before reserving a mail slot or issuing a credential.
2. Use the shared queue below. A throttle, reservation or job cache connection failure returns a
   [coded 503](2026-12-api-error-codes.md). Normal responses, including
   duplicate requests and broker failures, remain `201` with
   `{"detail": "If that address can be used, check your inbox."}`.
3. The worker locks the matching user and rechecks the feature flag before
   deciding eligibility. A pending signup is inactive, has an unusable password
   and at least one `signup` token with no invitation or consumed-token history.
   Other existing accounts get no mail or token. For an unused address create
   an inactive user (`role=user`, `may_create_zev=True`, `must_change_password=True`,
   unusable password). Reserve 16 characters of the username limit for a random
   hex suffix. Check the base name and suffixes 2–10 in one query. Use the first
   free name or append the random suffix if all ten are taken. Retry only
   confirmed username collisions, up to three attempts.
4. Create the new 24-hour `signup` token and capture the IDs of earlier unused
   signup links in the same transaction. A failed initial issuance rolls back
   the user too. After commit, render the editable template with
   `config.safe_format.render_with_fallback` and send
   `{FRONTEND_URL}/verify-email#token={token}`. A failed send leaves the
   pending credential and earlier links intact.
5. After delivery, lock the user again. Retire only the captured older links,
   and only if the issued token is still unused and the account inactive. Never
   delete a later issuance, recreate a cancelled token, or undo verification.

On `/login`, **Create account** opens the registration dialog when public registration is enabled.
Closing with an unsent address prompts for discard. A pending request continues while the
dialog is closed, and its **Cancel** reads **Close**. Reopening shows the same attempt or its
result; a failure while the dialog is closed also raises an error toast. Errors preserve the
address for retry. On success, the dialog announces a neutral, localized confirmation, clears
the discard guard and ends with a primary **Close**. Closing returns focus to **Create account**.

**Lifecycle:** pending signup → verification activates it; explicit admin
`is_active: false` → cancelled signup with no unused activation credentials.
Cancellation applies even when already inactive, including edits that also
change other fields. The admin edit form omits `is_active`, preserving its
links. Session revocation remains an active → inactive transition. Verified
accounts and invitation accounts are excluded from signup resends. Initial
user/token creation is atomic, so a failed first issuance cannot leave a new
account without the token history that identifies a pending signup.

Registration, verification and admin updates serialize on the user row, always
locking it before issuing or changing credentials. The partial unique constraint
`accounts_user_email_unique_ci` on `Lower(email)` excludes blank addresses.
If another creation wins the race, this worker skips the new account.

### 5.2a Signup and password reset mail

Both endpoints call `accounts.link_mail.enqueue` for every valid, admitted request.
The HTTP path performs the same operations even during cooldown. Eligibility,
account writes, token creation, template rendering and SMTP all run on the worker.
Database and network latency can vary.

1. Attempt `cache.add` with a fresh UUID and five-minute expiry under
   `register-mail:<sha256(lowercase email)>` or `password-reset-mail:<sha256(lowercase email)>`.
   Unclaimed jobs free the slot on expiry.
2. Make one non-locking, case-insensitive read of the nonblank address. Compute
   an HMAC-SHA256 fingerprint of the JSON array of PK, email, password hash,
   session version, active flag and independent-login requirement (JSON null
   for absence). This binds queued work to the original account, including
   requests made just before revocation, reassignment or deletion.
3. Cache the encrypted request and publish `accounts.tasks.deliver_account_link`
   once with only its UUID, even for a losing reservation. Both expire after
   five minutes. The existing per-IP limit bounds submissions. See
   [ADR 0076](../adr/0076-account-link-delivery.md) for privacy and deployment.
4. Read both the job and reservation from the cache primary to avoid replica lag.
   Claim the job with `delete_if_value`. Missing or already claimed work stops.
   Authenticate the payload, check the job ID and its embedded deadline, then
   use `touch_if_value` to extend only the owner's reservation to 15 minutes
   from submission, including for ineligible addresses. Round remaining time
   up to whole seconds, capped at 15 minutes. Stop if ownership was lost.
   Acquire the user lock and recheck state, ownership and deadline.
   Issue only for an eligible, unchanged account. Recheck ownership and deadline
   before committing signup writes and after rendering, immediately before SMTP.
   A stale signup rolls back inside the transaction. After commit, keep the
   pending state and skip delivery. SMTP runs outside the transaction.
5. A failed publish races the worker for the same claim and frees the slot
   only if cancellation wins. Workers acknowledge early, have a 120-second
   time limit and never automatically resend. Expiry during processing,
   an issuance error or a mail failure (including a zero send count)
   releases only that job's reservation for a fresh request. After extension, lost workers, failed releases and
   post-send failures leave the cooldown to expire.
   Task failures surface as `AccountLinkError` without the original error text.

### 5.3 Email verification

**Endpoint.** `POST /api/v1/auth/verify-email/` (`SignInCsrf`, §5.1)

**Payload:** `{ token }`

**Flow:**
1. Require an object payload and a string token. Trim surrounding whitespace;
   empty, over-64-character or unprintable tokens return `400` before lookup.
2. Resolve the token's user ID, then acquire that user row's lock in a transaction.
3. Reload the token under the lock; require an inactive user and a valid, unused
   token within its purpose-specific lifetime (signup: 24 hours; invitation: 7 days).
   Missing, cancelled, consumed, expired and already-active cases return `400`.
4. Mark it consumed, delete other unused verification tokens, activate the user,
   and record `email.verify` in the same transaction. Invitation acceptance sets
   `independent_login_required`, revokes earlier sessions and OAuth exchange codes,
   and requires initial password setup if
   `has_independent_login_credentials` is false.
5. After commit, call `accounts.sign_in.complete_sign_in` to return an MFA
   challenge or issue and audit the session. Both responses include the token's
   `purpose`. A later admin cancellation revokes sessions using the version
   counter (§5.6b).

If session issuance fails after activation, the link stays spent. Active
invitees and self-registrants without a password can use the emailed password
reset in §5.6d, then sign in. A failed issuance leaves `last_login` unchanged.

When a cleaned `VerifyEmailPage` is reopened without a token, a signed-in
user with no usable password or a required change can continue at `/account`.
Other missing or blank links show `auth.verify.missingToken` and offer sign-in
and password reset. Verification waits for the initial account lookup and runs once per visit, including under React
Strict Mode. A challenge opens `MfaChallengeForm` before any session refresh.
A completed sign-in clears the previous query cache and loads the new identity.
If that read fails, offer Retry, email recovery
through `/forgot-password` with the verified address, and Sign in. Retry only
reloads the profile. It never replays the link or second factor.
Bind the password form to the verified `session_context` and close it if the login changes.
Accounts already set up go to `/`. Otherwise the password form supplies the account
email for username autofill and marks both password fields as `new-password`.
Signup shows two numbered steps, password and community setup. Each step
focuses its heading, with the translated step count as its description. The
second badge only appears when coming from the signup password form
(`state.signup`), so returning through Account shows the form without a step count.
Invitees see no step count and go directly to `/` after setting their password.
After a successful password write, retrying a failed profile refresh only reloads the profile.
Accounts eligible for community setup resume on the initial community page (§5.8).

OAuth exchange codes are consumed under a user lock followed by the code lock.
Redemption requires an active account, a valid 60-second code and the matching
signed exchange cookie from the provider callback. Concurrent
redemptions allow one success. If the sign-in audit write fails, redemption
rolls back and the code can be retried before it expires.
Login and linking use S256 PKCE. Callbacks consume the provider-specific state,
check its ten-minute expiry and validate the initiating browser's binding cookie
before sending the verifier to the token endpoint
([account creation §5.7](2026-10-account-creation-and-sign-in.md#57-oauth)).
Callback issuance locks/rechecks the active user's
session version before creating a code. Account-wide revocation discards pending
codes, so an exchange racing recovery either precedes revocation (its JWT is
then invalid) or fails. Account deactivation refuses redemption.

### Password policy

[ADR 0077](../adr/0077-offline-password-policy.md) applies to new credentials.
`AUTH_PASSWORD_VALIDATORS` loads `accounts.password_policy.PasswordPolicyValidator`.
Self-registration accepts an email and creates no usable password. Signup and
invitation verification lead to initial setup. Validate with the prospective
user for admin creation and bootstrap, and with the locked account for initial
setup, change, participant recovery, emailed reset and operator recovery.
Django admin forms also run the configured policy. Bootstrap checks the password
at `OpenZevUserManager.create_superuser` even for `--noinput` or a requested
Django bypass. Omitting a password can still create an unusable credential.
Low-level ORM writes and the development-only demo seed remain trusted code.

- Accept 15–1024 Unicode code points inclusive. Reject invalid Unicode, NUL,
  CR, LF and all-whitespace submissions. Browser password controls silently
  discard CR and LF, so refuse multiline paste and drop before insertion. Numeric or single-case values are allowed.
  `PasswordField` requires strings with `trim_whitespace=False` on login,
  admin creation and change. Compare both copies exactly. Hash and verify
  without normalization, trimming or truncation. Existing password checks
  including email change have no new length or strength requirements.
- Compare the entire value, stripped and case-folded for lookup only, by
  SHA-256 against the 3,000 unique digests in `accounts/blocked_passwords.sha256`.
  Run Django’s `CommonPasswordValidator` on the original input and, if case
  folding differs from lowercasing, on the folded comparison value too.
  Never store or send a candidate fingerprint. The snapshot is public screening
  data. Account password hashing continues to use Django's configured hashers.
- Reject when all case-folded letters, in order, consist of one or more of
  the following words, allowing repeats. Use the letters of username, email,
  email local part, first name and last name. Include their individual words
  (split on non-letters, except for the full email), plus `openzev`, `zev`, `openzevch`,
  `openzevlocal`, `admin`, `administrator`, `login`, `anmeldung`, `connexion`,
  `accesso`, `password`, `passwort` and `motdepasse`. Ignore empty words. This
  catches punctuation and year variants while allowing unrelated passphrases.
- When `must_change_password` is set and a usable password exists, refuse an
  exact match with that hash (`initial_password_reused`). Use `check_password`
  without a setter to leave the hash and any reset token untouched.
- The snapshot uses the Xato breach-derived frequency list in SecLists
  [revision 9d4bac7, MIT](https://github.com/danielmiessler/SecLists/blob/9d4bac77227046b9dfb13f9caa4e5f0f96377e09/LICENSE),
  file `Passwords/Common-Credentials/xato-net-10-million-passwords.txt`,
  source SHA-256 `c95989fecfae9c91aa9f5c730344d5cabd6335bb094c9c60aba16bf1742a72fe`.
  To refresh, use a reviewed ranked source offline. Read UTF-8 lines without
  CR/LF, skip undecodable rows, NUL, lengths outside 15–1024 and stripped
  lengths under 15. Take the first 3,000 distinct comparison digests, sort the
  lowercase hex lines, terminate each with LF, and update the source reference,
  license and validator checksum together. Missing or changed data prevents
  validator initialization. The Django security check `accounts.E017` flags
  incomplete packaging during `manage.py check`. No request triggers a download.
- `NewPasswordFields` and `usePasswordForm` serve verification, account security
  and emailed reset. Read masked controls via FormData, count code points and
  focus the first invalid field. Preserve values when refusing multiline paste
  or drop, and ignore transfers while saving. Allow paste and autofill with
  `new-password` for both copies and `current-password` for the old value.
  Account and initial password forms reset on account change, check the
  current session before submitting and invalidate `queryKeys.auth.mfa()`
  after saving. Initial setup checks the refreshed account ID before
  continuing. Email changes read the current password from the submitted form.
  [Password errors](2026-12-api-error-codes.md#password-validation) are localized.

**Deployment and rollback.** No schema, data, worker or network migration.
Ship the digest file and license with the backend. Compose updates the API and UI
in one image. For separate deployments, switch all API instances together before
enabling the new UI. A mixed fleet may trim spaces differently.
Existing hashes remain valid, with no periodic rotation. For older credentials
created through a trimming field, use the value that was actually stored without
the outer spaces. Reverting restores the previous rules. Keep the exact-input
login change on rollback or use emailed recovery for newly space-sensitive
passwords. The temporary-password gate and session lifetime are separate controls.

### 5.3a Confirm sensitive credential operations

[Credential confirmation](2026-12-sensitive-action-reauthentication.md) binds one
operation to the account and current access JWT. Verify the existing passkey or
password with any required local factor before MFA and login management, key
issuance, and administrative credential changes. Password and email changes
retain the current password check and require fresh verification with local MFA.

### 5.4 Initial password set

**Endpoint:** `POST /api/v1/auth/me/set-initial-password/` (IsAuthenticated)

**Payload:** `{ new_password }`

**Guard:** allowed only if `must_change_password == True` or no usable password exists.
Require a live 15-minute initial setup or participant recovery permission, or
the verification described in §5.3a for a passwordless or pending account.
An established password requires the old password or the separate, timed
`reset-password` permission. Other requests return 400
("Use the change-password endpoint instead."). An impersonation session is refused
here as at every other credential issuer (§5.7).

**Flow:**
1. Apply the [password policy](#password-policy) after locking the current session.
2. Set password and its participant origin from the authenticated session, clear `must_change_password`, then `_finish_password_change` revokes other sessions and all onboarding/magic links across communities. API keys are retained.
3. `keep_current_session` sets fresh cookies retaining credential origin but without recovery permission; schedule `password_changed` after commit. Audit `password.set_initial` records both link-retirement counts and the actual prior pending-change flag.

### 5.5 Password change

**Endpoint:** `POST /api/v1/auth/me/change-password/` (IsAuthenticated)

**Payload:** `{ old_password, new_password }`

Both password fields preserve whitespace. Apply the [password policy](#password-policy) under the session lock before
confirmation and check the current password afterward without upgrading its hash. Account throttling
covers the current-password check. Invalid old passwords
emit a failed `auth.reauthenticate` event. A user with local factors must
verify for this action unless completing a forced change within the initial
setup window. A pending account cannot use that verification elsewhere.

Success sets the password, clears `must_change_password`, then **signs the account out of every other session** (`revoke_sessions`, §5.6b) and revokes the account's onboarding and outstanding magic links: whoever knew the old password, or held a stolen session, must not stay signed in. The response carries a fresh token pair under the new session version, so the caller stays signed in. Impersonation cannot change passwords (§5.7). API keys are not revoked — they are separate credentials. `_finish_password_change` shares retirement, cookies and the post-commit notification with initial setup and recovery; `password.change` audits both link-retirement counts inside the password transaction;
a failing audit insert rolls back credentials, sessions and links and schedules no notification.

### 5.6 Profile (me)

**Endpoint:** `GET | PATCH /api/v1/auth/me/` (IsAuthenticated)

- Pending setup restricts this to GET with `memberships=[]`, `preferred_zev=null`,
  `may_create_zev=false`, `can_change_email=false` and `password_recovery_expires_at=null`.
  The other profile rules below apply after setup.
- GET → returns `UserSerializer` of current user (including `preferred_zev`,
  always present, `null` when unset).
  (The participant-only `zev_name` / `zev_count` were removed in #761 step 7;
  `memberships` carries every community name.)
- GET additionally carries `memberships` — every community the account relates
  to, in the shape of §6.4's `memberships` — and `may_create_zev: boolean`
  (#761).
- GET carries `has_usable_password: boolean`, including participant-created passwords.
- GET/PATCH carries `can_change_email: boolean`: a usable, independently established password, no manager-maintained participant identity (`email_change.is_managed`), and no impersonation. The form is offered only when true.
- GET/PATCH carries `password_recovery_expires_at: ISO datetime | null` from completed link sign-in. PasswordCard offers explicit replacement without the old password during that fixed 15-minute window; credential provenance alone does not authorize it. Passwordless accounts use initial setup. See [setup and recovery](2026-09-participant-onboarding-link.md#password-setup-and-explicit-recovery).
- PATCH → partial update of **first name, last name and `preferred_zev` only**
  (`SelfUserSerializer`). A payload that tries to *change* `email`, `username`,
  `role`, `must_change_password` or `is_active` is rejected `400` naming the
  field (`"This cannot be changed here."`) and nothing in it is applied; a
  payload that merely repeats the current value is accepted and ignored, so a
  client that sends the whole object back keeps working. (Before this, any user
  could change their own email — the sign-in identifier and magic-link target —
  without re-authenticating, clear a forced password change, or deactivate
  themselves.) Admin updates follow §6.3. The
  response is shaped like GET.
- `preferred_zev` accepts a ZEV UUID or `null`. Only a community the account
  belongs to is accepted — one it can view (admin, grant) or holds a current
  or past participant row in (`400` "You can only set a community you belong
  to as the default." otherwise).

`ProfileCard` submits only changed name fields. It serializes saves per
account and displays pending names across remounts. New edits survive a save
and tab changes. Leaving with edits or a pending save prompts for confirmation.
Validation errors apply only to unchanged inputs. A failed save after the form
is hidden or closed shows a toast in the originating session.
`AuthProvider.saveProfileName` checks the session at dispatch and completion,
checks the response ID and merges only the returned names, even across a late
identity refresh. Cancel and invalidate account, team and access list queries.

### 5.6a Email change

The email is the login identifier and the target of every emailed sign-in link,
so whoever controls it controls the account. Changing it therefore survives a
stolen session: the request needs the current password, the new address must
prove it is reachable before anything changes, and the old address is told.

**Request:** `POST /api/v1/auth/me/email-change/` (IsAuthenticated) `{ new_email, current_password }`,
throttled per account (`AuthEmailChangeThrottle`, scope `auth_email_change`,
`5/hour`, `AUTH_EMAIL_CHANGE_THROTTLE_RATE` — it also bounds password guessing by
a session holder).

| Outcome | Response |
|---|---|
| Impersonation session | `403` |
| Participant-only account with a manager-maintained participant identity, including one with a chosen password | `403` `{code: "managed_email"}` |
| Other account has no usable password or its password is participant-derived | `403` `{code: "no_password"}` |
| Malformed address | `400` with `detail` and `code: "invalid_email"` |
| Same as current address | `400` with `detail` and `code: "unchanged_email"` |
| Missing or wrong password | `400` with `detail` and `code: "bad_password"`. Audited `auth.email_change.failed`. |
| Address held by another account (case-insensitive) | `202`, **same body as success**, no mail sent — cannot be used to find which addresses have accounts; audited `auth.email_change.failed` (`DENIED`, reason `address_in_use`) |
| Otherwise | `202`; a confirmation link is emailed to the **new** address; audited `auth.email_change.requested`. A mail failure returns the same `202` body, is logged and audited as `auth.email_change.failed` (`FAILED`, reason `mail_failed`), and is not recorded as requested. |

**Token:** `accounts/email_change.py` — a `django.core.signing` token (salt
`accounts.email-change`, 24 h) carrying `{u: user id, n: new address, f: fingerprint}`,
where the fingerprint is a hash of the account's *current* address and password
hash. It is stateless yet single-use and mortal: applying it changes the
address, and any later change of address or password makes the fingerprint
differ. It also dies if the account is deactivated or someone else took the
target address meanwhile. A participant-only account cannot redeem it, including
a token issued before the account became linked to a participant.

**Confirm:** `POST /api/v1/auth/confirm-email-change/` `{ token }` (AllowAny,
`AuthVerifyThrottle`, `auth_verify`) — unauthenticated because the link is opened
from a mailbox, possibly on another device. Every refusal is the same `400 "This
link is invalid or has expired."`. `email_change.resolve_token(token, user=locked)`
revalidates signature/expiry, account id, activity, current email/password fingerprint,
managed-email policy and destination availability after the user lock is acquired.
A deleted account also returns the generic refusal. On success: set the
address, **revoke all sessions** (§5.6b), email the *previous* address (which
shows only a masked new address), audit `auth.email_change.confirmed` (actor =
the account, diff of `email`). No session is minted; the person signs in again
with the new address.

Resolution also refuses a token during initial password setup or while the password is participant-derived,
including a token issued before credential provenance was recorded on upgrade.
Confirmation repeats the active-account, password/hash, provenance and email checks
under the user lock before applying the new address.

Frontend: `EmailChangeForm` opens a dialog from the Profile tab with the new email
and current password. Address and password refusals focus the affected field.
Users whose email is managed see guidance to contact the administrator.
`no_password` and `managed_email` refusals show the same guidance in the form. Public route
`/confirm-email-change` renders `ConfirmEmailChangePage`, which spends the single-use
link once even under React StrictMode. Rate limits and connection failures show
a retry message under the change-email heading. The mails are fixed system messages
(`accounts/emails.py`), deliberately not `EMAIL_TEMPLATE_DEFAULTS` entries: a
security notice an admin can reword can be made to stop saying what happened.

### 5.6d Password reset

Recovery for an account whose password is lost (#1006), by an emailed one-time link.

**Request:** `POST /api/v1/auth/password-reset/` `{ email }` (AllowAny, `PasswordResetRequestView`,
`AuthPasswordResetThrottle`, scope `auth_password_reset`, per IP, `10/hour`,
`AUTH_PASSWORD_RESET_THROTTLE_RATE`). A malformed address is `400`. A valid address within
budget gets the same
`202 {detail: "If you can reset your password by email, check your inbox in a few minutes."}`.
Use the [shared mail queue](#52a-signup-and-password-reset-mail). An unavailable
throttle, reservation or job cache gives the neutral answer without sending.
The worker issues a signed link only when
`password_reset.can_reset(user)` holds: active, has an address and either a **usable password** or no
password but `zev.services.requires_independent_login` (a manager, admin or accepted invitee who left before
choosing a password). Participant-only accounts without a password, other OAuth-only accounts and inactive
(pending signup or invitation, resend the invitation instead) accounts get the neutral answer and nothing else. A participant who has chosen a password can be reset like anyone
else. A successful send records `password.reset_requested` against the account,
with the original API request ID, client IP and user agent and no actor. An audit
failure cannot reopen the reservation or trigger a resend.

**Token:** `accounts/password_reset.py`, modelled on `email_change.py`: a `django.core.signing` token (salt
`accounts.password-reset`, 1 h) carrying `{u: user id, f: fingerprint}`, the fingerprint a keyed MAC of the
account's *current* address, password hash and session version. Using it changes the hash, so it is single-use without a
table; a password or address change, account-wide revocation, deactivation, or losing the password also kills it. The link is
`{FRONTEND_URL}/reset-password#token=…`.

**Confirm:** `POST /api/v1/auth/password-reset/confirm/` `{ token, new_password }` (AllowAny,
`AuthVerifyThrottle`). An unusable token is `400 "This link is invalid or has expired."`; a missing
password returns 400. Under the user lock, `password_reset.resolve_token(token, user=locked)`
rechecks signed expiry, activity, address, password hash and session version.
Then validate the new password against that account. Policy failures return
400 `{code, detail}` and leave the token valid. On success set an
independent password (`password_from_participant_link=False`), clear
`must_change_password`, **revoke all sessions** (§5.6b), revoke the account's participant onboarding
and outstanding magic links, and audit `password.reset` (actor = the account;
`metadata.onboarding_links_revoked` and `metadata.magic_links_revoked`) inside the same transaction.
An audit failure rolls back the password, sessions and links. Schedule the
`password_reset` security notice after commit (§5.6c). **No session is minted and no second factor is touched**: the
person signs in normally and meets the TOTP / passkey challenge.

Both routes are absent from `ACCOUNTS_API_KEY_ALLOWLIST` (default-deny) and exempt from
`enforce_mfa_enrolment` (`MFA_ENROLMENT_EXEMPT_URL_NAMES`), so an overdue account can still recover.

Frontend: "Forgot your password?" on `LoginPage` → public `/forgot-password` (`ForgotPasswordPage`, same
inbox guidance for every address, with the one-hour lifetime and 15-minute wait) and `/reset-password#token=` (`ResetPasswordPage`; new password twice,
success points at sign-in). i18n keys `auth.forgot.*` and `auth.reset.*` in all four locales.

Tests: `accounts/test_password_reset.py`; `test_api_keys.py::…::test_a_key_cannot_request_or_complete_a_password_reset`.

### 5.6b Session revocation ("sign out everywhere")

[ADR 0078](../adr/0078-browser-session-lifetime.md) adds one `BrowserSession` per login to
the ADR 0022 account counter. Both access and refresh require the signed `sid`, current `sv`
and a matching unexpired row. [Session policy and API](2026-12-browser-sessions.md)
cover the 30-minute inactivity and 12-hour absolute limits, activity signals, concurrent
refresh, proof of identity and individual termination.

`revoke_sessions(user)` atomically increments `User.session_version`, deletes pending
`OAuthExchangeCode` and login rows and reloads the counter. `keep_current_session`
replaces the caller’s locked row with fresh tokens under the new version, retaining
the original start, last activity, expiry, device and public handle. Plain `User.save()` excludes session/protection and
password/provenance fields. `set_password()` and `set_unusable_password()` record
intentional password writes, so either followed by plain `save()` persists; later profile saves do not
replay that intent. Explicit hash writes require `update_fields`.
Profile serializers save only submitted writable fields. Admin/self-setup promotion
preserves independent password/requirement changes and synchronizes retired credential
state; combining a marked password write with promotion raises `ValidationError`.
The `recover_password <username>` command checks activation before prompting twice, then
`accounts.passwords.recover_password` locks the user and validates the password.
Operator changes, including admin resets, reject inactive accounts with unconsumed
signup or invitation records. The account holder must finish activation,
even after a link is reissued. The admin form attaches this message to the
usable-password option when present or the first password field. Successful
operator writes retire any unused verification links in the same transaction.
Independent recovery writes the password, clears `password_from_participant_link` and
`must_change_password`, and revokes sessions, onboarding links and outstanding magic tokens. Invalid input leaves the account
unchanged. Password-hash upgrades use a conditional update against the verified
hash, preserve provenance, and refuse authentication if a concurrent credential
write wins. `acheck_password` delegates to the same protected synchronous path
through `sync_to_async`, including its conditional hash upgrade. The command records `auth.password.recovered` with management-command
source in the recovery transaction; audit failure rolls back credentials and
session/link/code retirement. The openZEV `changepassword [username]` command
also revokes sessions and links, preserving both origin and pending-change
flags and recording `password.change`. It keeps the original temporary password
deadline. Before prompting and again under the account lock, refuse an expired
temporary password and direct the operator to `recover_password`. Refusal
changes no credentials, sessions or links. The accounts app precedes Django auth for
command resolution. Both commands take one matching pair per invocation.
Django admin's `IndependentPasswordChangeForm` uses the same recovery service, including
password disabling; Django admin records its normal change log. `commit=False` only
stages the hash: deferred callers must use the recovery service to establish independent
ownership and revoke sessions/links. The optional Django staff console also uses
`StaffSelfPasswordChangeForm` for its own-password page. Selecting your own
account for a privileged reset redirects there. Verify the old value,
then under lock require an unchanged password hash and active staff status.
Revalidate the policy there and revoke openZEV sessions and sign-in links,
preserving origin and pending flags. Django keeps its current staff session.
Ordinary
`set_password()` and password-hash upgrades never clear provenance automatically.

Participant-derived JWTs are rejected when independent login is required.
Credential provenance, promotion cleanup and upgrade behavior are defined in
[onboarding spec §4](2026-09-participant-onboarding-link.md#no-link-signs-in-an-account-with-its-own-login).

`lock_current_session(request)` reloads and locks the account within the caller's
transaction and rejects deleted/inactive accounts or a mismatched session version
with 401. Initial password setup, password changes, signing out other devices,
API-key creation, TOTP setup/confirmation/removal, recovery-code regeneration and
passkey registration/removal use it before writes and hold the lock through
token/key issuance.
A request authenticated before independent-access promotion or another revocation
cannot obtain a fresh session by completing afterward. User locks go through
`User.objects.locked()`, which requests `no_key` only on a database that supports
it; otherwise it uses ordinary `FOR UPDATE`.

Sessions are revoked, all with `auth.*` audit events where the action is an
explicit one:

| Trigger | Effect |
|---|---|
| Password change / initial password set | other sessions end; caller keeps theirs |
| Password reset confirmed (§5.6d) | all sessions end |
| Email change confirmed | all sessions end |
| Admin two-factor reset (`DELETE /users/{id}/mfa/`) | target's sessions end in the same user-locked transaction as factor and recovery-code removal and audit, and MFA-issued API keys are revoked |
| Admin deactivates an account (`PATCH /users/{id}/` `is_active: false`) | sessions end — so reactivating later does not bring back unexpired tokens |
| `POST /api/v1/auth/me/sessions/revoke/` (IsAuthenticated; `403` while impersonating) | other sessions end; caller keeps theirs; audited `auth.sessions.revoked` (`scope: others`) |
| `POST /api/v1/auth/users/{id}/revoke-sessions/` (IsAdmin; `400` for the admin's own account) | all of the target's sessions end; audited `auth.sessions.revoked` (`scope: all`, admin as actor) |
| `POST /api/v1/auth/logout/` (AllowAny; CSRF-enforced, unauthenticated by design so it still clears cookies when the access token is already expired — the user is resolved from the refresh cookie instead) | **all** of the caller's sessions end, on every device; audited `auth.logout` (`scope: all`). Only a token from a currently valid session revokes; stale tokens just clear cookies. During impersonation this revokes the *impersonated* account and ends the exact parked admin login. Other admin logins survive. The event names the target as actor and includes `impersonated_by`. |

API keys and price feed tokens remain separate credentials. Independent-access promotion also retires
them (onboarding spec §4). MFA challenges carry the session version and become
invalid when sessions are revoked. OAuth exchange locks the user before the code,
rechecks account activity and code validity, and consumes/mints in one transaction.
Concurrent redemption succeeds at most once; an exchange racing revocation either
fails or yields a session invalidated by the revocation. Callback code issuance
locks the current user and rejects activity/session-version changes since identity
resolution. Linking binds `OAuthState.login_id` to the initiating login and rechecks
its lifetime and version after provider I/O before attaching an identity.

`SessionsCard` on the Security tab allows confirmed termination of any login or all
others. These endpoints are absent from `ACCOUNTS_API_KEY_ALLOWLIST`. The admin accounts
menu can sign out another account everywhere. Explicit logout signs out everywhere.

### 5.6c Security notification emails

The app sends its selected language in `Accept-Language`, unless the caller
supplies one. For an Italian request, including `it-CH`, the fixed email-change
confirmation, notice to the previous address, setup code, password reset link and security
notices use Italian. Otherwise these messages retain their English defaults.
Each action uses its own request language, including a confirmation opened on
another device. The security task carries the language in its context and
defaults to English for older or requestless jobs. Editable registration and
participant invitation emails follow [the template rules](2026-03-invoice-lifecycle-and-communication.md#74-system-email-template-management).

`accounts/notifications.py`. Every change to how an account is secured emails
that account's own address a short, fixed notice — not an editable
`EMAIL_TEMPLATE_DEFAULTS` entry, and it cannot be turned off (a security notice
an admin can reword can be made to stop saying what happened).

| Trigger | Event | Names |
|---|---|---|
| `POST /me/passkeys/register/complete/` | `passkey_added` | the passkey |
| `DELETE /me/passkeys/{id}/` | `passkey_removed` | the passkey |
| `POST /me/mfa/totp/confirm/` | `totp_enabled` | — |
| `DELETE /me/mfa/totp/` (only if the device was confirmed) | `totp_removed` | — |
| `POST /me/mfa/recovery-codes/` | `recovery_codes_regenerated` | — |
| `POST /token/mfa/` (only a successful recovery code sign-in) | `recovery_code_used` | Number of unused codes left at sign-in |
| `POST /me/api-keys/` | `api_key_created` | key name |
| Successful OAuth link or trust upgrade through linking | `login_linked` | provider name |
| `DELETE /me/social-accounts/{id}/` | `login_unlinked` | provider name |
| `POST /me/change-password/` | `password_changed` | — |
| `POST /password-reset/confirm/` | `password_reset` | — |
| `DELETE /users/{id}/mfa/` (only if something was removed) | `mfa_reset_by_admin` | — |
| `POST /users/{id}/revoke-sessions/` | `sessions_revoked_by_admin` | — |

Not sent for: an abandoned (unconfirmed) TOTP enrolment either begun or
discarded; `POST /me/sessions/revoke/` (the person's own action, on themselves);
a `DELETE /users/{id}/mfa/` that had nothing to remove. The email-change
confirmation and notice (`emails.py`, §5.6a) are part of that flow and are not
`notifications.py` events.

Each action calls `notify(user, event, *, request=None, detail="")`. It queues
`accounts.tasks.send_security_notification` with `transaction.on_commit`, so a
rollback sends nothing. No recovery code appears in the message. Queueing errors
are logged and do not fail the account action. Celery retries delivery for
`OSError` and `SMTPException` up to three times with backoff. `django.conf.settings.EMAIL_TIMEOUT` (default 20s,
`EMAIL_TIMEOUT` env var) bounds that server-side. The task re-reads the account
by id at send time and sends nothing if it is gone, deactivated, or has no
address by then. `compose(user, event, *, detail, when, ip, language)` is pure (no I/O),
so its wording is unit-tested directly. For self-service changes and recovery-code
sign-ins, `ip` comes from `request.audit_ip_address` (the audit middleware).
The email omits unknown addresses. Administrator-triggered MFA resets and sign-outs
omit the administrator's IP from the queued task and the email, including
when rendering older tasks that still carry an address.

### 5.7 Impersonation

**Endpoint:** `POST /api/v1/auth/users/{user_id}/impersonate/` (IsAuthenticated)

**Permission:** admin only (`request.user.is_admin`).

**Allowed targets:** active non-admin accounts that have completed setup.
A pending target returns 400 `initial_password_required` with a denied audit event.
(#761: impersonation is on
the account, and the session sees everything it holds — every grant and
participant row). Impersonating an admin or an inactive account returns 400
(`"Admin and inactive accounts cannot be impersonated."`, audited `DENIED` with
metadata `is_admin` / `is_active`).

**Flow:**
1. Issue the target's child JWT pair via `make_jwt_for_user(target, parent=…)` with `impersonated_by = request.user.id` and `impersonator_sv = request.user.session_version`, request the CSRF cookie via `get_token`, and park the caller's tokens in the admin pair using the cookie names in §5.
2. Return `{ impersonated_user, impersonator }` (tokens are cookies, not body).

**Frontend flow (`AuthContext.startImpersonation`):**
1. Call impersonate endpoint (cookies handled via `api` with `withCredentials`); backup cookies stored httpOnly.
2. Re-fetch `/auth/me/` even after a refusal so the admin can submit new
   actions while earlier callbacks stay invalid. If identity verification
   fails, clear local authentication. A newer session takes precedence.

**Restrictions.** Access and refresh require an active admin with a matching
session version and no pending setup. Legacy impersonations without this version
are refused. Only `StopImpersonationAuthentication` may accept a stale issuer
for cleanup, and the parked refresh must match both issuer and version for
restoration. Impersonation cannot create credentials or change account security settings.
Account writes are default-denied in authentication; external credential issuers use
`NotWhileImpersonating`. Refusals are audited with the admin's id. The account page disables
security controls and shows disabled credential creation/rotation with explanatory tooltips while profile names and token revocation
remain available. Full contract: [account creation §5.10](2026-10-account-creation-and-sign-in.md#510-impersonation).

**Stop impersonation:** `POST /api/v1/auth/users/stop-impersonation/`
(`IsAuthenticated`) requires the caller's validated `impersonated_by` claim.
`validate_refresh_token()` checks `ADMIN_REFRESH_COOKIE` for signature, expiry,
an active account, and a current `sv`. Before rotation, the token's `user_id`
must match the claim, and the parked token must not itself carry impersonation.
`rotate_refresh` checks the exact parent session under lock and consumes its refresh once.
It issues the restored credentials and retires the child login. Then the endpoint sets the
main cookies, clears the backup pair, and returns 200
`{"detail": "Impersonation ended."}`. The backup access cookie is not required.

If the parked refresh is missing, invalid, expired, revoked, or belongs to an
unavailable account, clear all four auth cookies and return 400
`{"detail": "Your admin session expired. Sign in again.", "code": "impersonation_session_expired"}`.
Account deletion or deactivation during refresh takes the same fallback.
Other sessions stay active. A stale issuer may reach only the cleanup path. Both outcomes audit `impersonation.end`
against the impersonated account with `impersonated_by` metadata.
Without the claim, return 400 `{"detail": "No active impersonation session."}`
without cookie changes or auditing; anonymous callers receive 401.

If the browser first attempts refresh and the impersonation is rejected, the
refresh endpoint returns 401 `impersonation_session_expired` and clears both
cookie pairs. The client forwards the code to the caller even when refreshing
another request, discards the identity and queries, and does not retry.
After a transient stop failure the browser keeps the impersonated identity
and watches for expiry on subsequent requests. Earlier requests stay retired.

`AuthProvider.stopImpersonation()` clears the participant identity after
restoration, shows the existing loading state while `/auth/me/` reloads,
and lets `Layout` navigate to `/admin/accounts` on success. If that reload
fails, local authentication remains cleared and `ProtectedRoute` opens `/login`
with the normal error toast. On `impersonation_session_expired`, it clears local
authentication without logout or an identity reload; `ProtectedRoute` opens
`/login`, and `Layout` shows the translated `auth.adminSessionExpired` toast.
Other stop-request failures recheck the identity via `/auth/me/` before
accepting new actions. If verification fails, clear local authentication.

### 5.7a Frontend query cache lifecycle

Most TanStack Query keys (invoices, metering data, dashboard summaries, ...)
are not partitioned by user identity — see `queryKeys.ts`. Without an
explicit reset, a response still in flight for the outgoing account could
resolve after the switch and land in the cache the incoming account reads
from, or a component still mounted through the transition could go on
showing the previous account's cached data (openzev#573).

`AuthProvider` closes that gap with a single `resetQueryCache()` helper,
called at every point the authenticated identity changes — `login`,
`logout`, `startImpersonation`, and `stopImpersonation`, plus passkey login
and MFA completion. `invalidateSessionRequests()` also guards these boundaries
(see 9.4):

1. `await queryClient.cancelQueries()` — marks every in-flight query
   cancelled, so a response that resolves after this point is discarded by
   react-query instead of being written into the cache.
2. `queryClient.clear()` — drops every cached query result and mutation
   state, so nothing from the outgoing identity survives for a component
   that stays mounted across the transition to read.

`beginSignIn()` clears the local identity before requesting a new session or
loading a newly exchanged one. A cancelled passkey prompt precedes this step,
so the current account can still save edits.
`login` and the impersonation transitions await the cache reset before issuing their
network request, so the cache is empty before the new identity's data can
start loading. `logout` hides private content and starts the reset immediately.
It waits for a pending impersonation switch, then signs out the resulting login
before showing the login page. A failed request offers a retry pinned to the
same handle. A change of session removes that action.

`loadCurrentUser()` captures `sessionVersion`; session transitions increment it
in `invalidateSessionRequests()`, so late identity responses cannot overwrite
the incoming account or restore cleared local authentication. The user snapshot exposes
`isCurrentSession()` so a pending write can check that its session still owns the shared cache.
Magic sign-in, onboarding and email verification wait for boot to finish
before exchanging a credential. This includes any automatic cookie refresh
triggered by an initial 401 in that document. After a session is established,
`completeLinkSignIn()` clears the query cache and retires earlier identity reads
so a late result cannot replace the account in React state.
Provider sign-ins use `refreshUser('signed-in')` to reset the cache.
Only the current session's `refreshUser()` updates the same-account user snapshot without clearing the
query cache. Account link/unlink changes in another session are picked up
on page reload or an explicit `refreshUser()` call; the client has no polling
or push for these changes. Link/unlink actions leave JWT sessions valid, while API
permissions use the current database user. Reloading also starts a fresh
frontend query cache.

### 5.8 First password setup

`CookieJWTAuthentication.authenticate` calls `enforce_initial_password` after
CSRF and impersonation checks. For a live `must_change_password=True` it
allows only these methods on named accounts views. All other requests using
that session, including reads, return 403 `initial_password_required` before
view permissions. The first refusal per minute for each account version and read/write category
records `auth.initial_password_required` with method and route. Each allowed endpoint retains its own checks.

- GET/HEAD (where supported) for `me`, `mfa-status`, `registration-enabled`,
  `oauth-providers-public`, `oauth-callback`. OAuth linking also checks the
  locked account at callback.
- POST for `set-initial-password`, `change-password`, `reset-password`,
  `reauth` (only to confirm password setup or change),
  `password-reset-request`, `password-reset-confirm`, `sessions-revoke-own`,
  `stop-impersonation`, `token_refresh`, `token-mfa`, `verify-email`,
  `passkey-authenticate-begin`, `passkey-authenticate-complete`,
  `oauth-login-initiate`, `oauth-token-exchange`.
- Password login, logout, the public privacy notice and public bearer links
  do not authenticate with this JWT. Logout still checks CSRF and revokes
  the session version. Factor enrolment, recovery-code generation, linking,
  credential issuance, email changes, profile edits and all business access
  wait for password setup. An overdue MFA policy permits password setup first.
- Pending owners' API keys (including MCP), analytics and price feed tokens
  fail authentication (401) before usage tracking. Existing keys remain
  independent and resume after setup except those revoked during migration. Source-bound device push tokens have
  no account session. The optional Django admin refuses pending staff at
  login and on existing sessions. Its add form requires an email for a usable
  password so staff can complete setup through the browser.

New users created with a usable first password and the flag set get a
24-hour deadline. Both creation paths (§6.2, §7.2) use the same 20-character
generator, sampling letters and digits with `secrets.choice` and retrying a
Django policy failure up to ten attempts. Expired passwords fail like invalid
credentials, including at MFA completion before spending a code. Password
sessions carry the absolute deadline through rotation and signing out other
devices. A verified link, passkey or IdP independently authenticates without
that deadline. Only flagged accounts need setup. Eligible participant links
retire the pending password, flag, deadline, sessions and exchange codes after
full authentication, before issuing the new session (§8.4).

`InitialPasswordValidator` checks the original salted Django hash without
upgrading it, even after participant sign-in, reset or a later password change.
It also rejects the current password when a change is required on an existing
account. REST setup, change and both recovery endpoints return 400
`initial_password_reused`, even if a legacy password also fails current policy. Trusted recovery and Django forms enforce the
same restriction. The verifier stays private like the login hash, including in
sensitive instance backups. There is no general password history. Plain profile
saves omit the flag, deadline and verifier. A password write that also clears
the flag clears the deadline.

**Deployment.** Follow the [maintenance rollout and recovery procedure](../credential-provenance-upgrade.md#initial-password-setup).
Resolve parallel accounts migration leaves before deploying.
`accounts.0034_initial_password_deadline` follows `0032_appsettings_map_and_privacy`,
`analytics.0001_initial` and `tariffs.0025_price_feed_token`. For flagged users
with a usable hash it saves the verifier, sets the deadline to 24 hours after
the earlier of date joined and migration time, bumps `session_version`, deletes
OAuth exchange codes and revokes API keys, analytics and price feed tokens.
This includes manually flagged passwords of unknown origin. Reversal drops
deadlines and verifiers but leaves revocations in place.

`ProtectedRoute` redirects pending accounts to `/account` and renders only
`InitialPasswordPage` before the shell or MFA enrolment gate. App settings
stay disabled. Password setup posts to §5.4, refreshes the identity and
continues to `/` (signup requests `/?setup=zev`). Sign-out and recovery remain
available. After verification, MFA, password setup or community creation, a
failed profile read can be retried without repeating the completed operation.

`CommunityRoot` shows `InitialCommunityPage` automatically at `/` for eligible
users without memberships. `AccountProfilePage` links to `/?setup=zev` for all
eligible users. `canResumeSignup` requires role `user`, a loaded membership list,
completed password setup, `may_create_zev`, no impersonation and no enabled
community managed by the account. A participation or viewer grant does not
prevent creation. The form links back to Account and waits for MFA status,
with retry and Account access on failure. Enrolment and new sign-in do not
require replaying the verification link.

### 5.9 Auth endpoint throttling

The DRF throttles in `accounts/throttling.py` use the client IP unless
the table specifies another identity. Password validation also enforces
[progressive delays](#password-sign-in-limits) across networks.

| Endpoint | Throttle class | Scope | Default rate (env override) |
|---|---|---|---|
| `POST /api/v1/auth/token/` | `AuthLoginThrottle` | `auth_login` | `40/hour` per network identity (`AUTH_LOGIN_THROTTLE_RATE`) |
| `POST /api/v1/auth/token/mfa/` | `AuthMfaThrottle` | `auth_mfa` | `10/hour` (`AUTH_MFA_THROTTLE_RATE`), keyed on the account in the challenge token (per-IP if the token is unreadable) |
| `POST /api/v1/auth/me/` + `mfa/totp/confirm/`, `passkeys/register/complete/` or `mfa/recovery-codes/` | `MfaSetupThrottle` | `mfa_setup` | `10/hour` (`MFA_SETUP_THROTTLE_RATE`), shared per authenticated account across all three routes. Regeneration checks the limit without charging until the request includes a nonempty `X-Reauth-Token` |
| `POST /api/v1/auth/me/` + `mfa/totp/` or `passkeys/register/begin/` | `MfaSetupPreflightThrottle` | `mfa_setup` | Check the same limit before device setup without counting a second attempt |
| `POST /api/v1/auth/me/reauth/`, `POST /api/v1/auth/me/change-password/` | `ConfirmationThrottle`, `ReauthThrottle` | `auth_reauth` | `20/hour` (`AUTH_REAUTH_THROTTLE_RATE`) per account, separate counter at the same rate for `begin_passkey` |
| `POST /api/v1/auth/passkeys/authenticate/{begin,complete}/` | `AuthPasskeyThrottle` | `auth_passkey` | `30/hour` (`AUTH_PASSKEY_THROTTLE_RATE`), per IP, both calls counted |
| `POST /api/v1/auth/token/refresh/` | `AuthRefreshThrottle` | `auth_refresh` | `60/hour` (`AUTH_REFRESH_THROTTLE_RATE`) |
| `POST /api/v1/auth/register/` | `AuthRegisterThrottle` | `auth_register` | `10/hour` (`AUTH_REGISTER_THROTTLE_RATE`) |
| `POST /api/v1/auth/password-reset/` | `AuthPasswordResetThrottle` | `auth_password_reset` | `10/hour` (`AUTH_PASSWORD_RESET_THROTTLE_RATE`) |
| `POST /api/v1/auth/verify-email/` | `AuthVerifyThrottle` | `auth_verify` | `30/hour` (`AUTH_VERIFY_THROTTLE_RATE`) |
| `POST /api/v1/auth/confirm-email-change/` | `AuthVerifyThrottle` | `auth_verify` | shares the verify budget |
| `POST /api/v1/auth/me/email-change/` | `AuthEmailChangeThrottle` | `auth_email_change` | `5/hour` (`AUTH_EMAIL_CHANGE_THROTTLE_RATE`), per authenticated account |
| `POST /api/v1/auth/oauth/login/<provider_slug>/` | `AuthOAuthInitiateThrottle` | `auth_oauth_initiate` | `60/hour` (`AUTH_OAUTH_INITIATE_THROTTLE_RATE`) |
| `POST /api/v1/auth/oauth/token-exchange/` | `AuthOAuthExchangeThrottle` | `auth_oauth_exchange` | `40/hour` (`AUTH_OAUTH_EXCHANGE_THROTTLE_RATE`) |

DRF reads these rates from `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]` and
returns `429 Too Many Requests` before the view body when a scope is full.
The test settings (`config/settings_test.py`) disable all scopes so the rest of the
suite is not throttled.

For per-IP limits, DRF's `get_ident()` reads only `REMOTE_ADDR`
(`REST_FRAMEWORK["NUM_PROXIES"] = 0`). `TrustedProxyMiddleware` normalizes it
for DRF, audit and `config.client_ip.client_ip(request)`. The deployment
setting `NUM_PROXIES` defaults to zero. Positive counts require explicit
`TRUSTED_PROXY_CIDRS`. Production Compose uses two trusted proxies, the TLS
edge and bundled nginx. Helm and development default to zero.

Only a complete trusted chain can set the private HTTPS marker for Django.
Gunicorn's independent scheme inference is disabled. See
[production hardening](2026-09-production-hardening.md#2-transport-settings-and-proxy-trust)
for address selection, invalid input and deployment requirements.

#### Password sign-in limits

[ADR 0073](../adr/0073-password-sign-in-limits.md) applies to `POST /api/v1/auth/token/`.
The optional Django admin and other sign-in methods are outside this limit.

1. `AuthLoginThrottle` counts successes and malformed requests too. Group
   `config.client_ip.client_ip(request)` by IPv4 (including mapped IPv6) or
   IPv6 /64. Missing or invalid addresses share one bucket and log
   `LOGIN_ADDRESS_UNAVAILABLE`. Keep up to the configured number of timestamps
   for one rolling interval. Return 429 until capacity frees up, or for the
   full interval if the limit is nonpositive.
2. After field validation, trim both identifiers. Prefer nonblank email
   (`email__iexact`) over exact username. Fetch at most two matches. Reserve
   the submitted name and, for a unique match including inactive users,
   the account ID and session version in one transaction before hashing.
   Django authentication must return that same account and version to rule
   out username reassignment or revocation between reads.
3. Check the name first regardless of the lookup result. A name delay returns
   [429 with the remaining wait](2026-12-api-error-codes.md) without hashing
   or charging either password history. A private account delay charges only
   the name, performs one dummy hash and returns the same 401 as a missing
   or ambiguous account. Only the admin audit event records
   `metadata_json.reason = password_throttled`. Each rejection counts once
   toward the `auth_login` metric.
4. Each history retains up to nine (random ticket, time) pairs. Check the
   last reservation's delay **before** discarding entries at least 15 minutes
   old. Apply `LOGIN_FAILURE_DELAYS` to the count including the new reservation.
5. A verified password removes each ticket and its predecessors, even before
   an MFA challenge. Leave newer attempts, replaced records, other names,
   network and MFA limits intact. A session version change (including password
   reset) starts a fresh private budget. The displayed wait survives a reset.

| Attempts within 15 minutes | 1–4 | 5 | 6 | 7 | 8 | 9+ |
|---|---|---|---|---|---|---|
| Minimum wait in seconds | 0 | 2 | 4 | 8 | 16 | 30 |

Identify entries by HMAC-SHA256 under Django's secret with salt
`accounts.login.v1`. Hash the field and lowercase email or exact username.
The first four hex digits select one of 65,536 name slots. A different full
digest replaces the slot without inheriting its wait. Account keys use the
full digest. Network records expire one interval after the last write and
password records after 15 minutes. Tests disable the schedule with an empty
tuple and serialize LocMemCache updates with a process-local lock.

The [shared cache primary](../../charts/openzev/README.md#valkey) must support
multi-key transactions. Retry only confirmed WATCH conflicts, up to 16 total
attempts. An unsupported or unavailable cache, invalid URL, uncertain EXEC
or exhausted retries returns 503 `login_unavailable` before verification.
Log only the fixed diagnostic and exception class. Failed cleanup leaves a
bounded reservation without reversing successful authentication.

---

## 6. User management (admin)

### 6.1 User list

**Endpoint:** `GET /api/v1/auth/users/` (IsAdmin)

Admin only — the user list is the instance-wide account registry; exposing it
to owners would leak every participant's contact details across communities.
Owners have no consumer for it: account linking is admin-only.

**Queryset:** all users, ordered by username. Any non-admin role → 403.

**Serializer:** `AdminUserSerializer` (list only) — `UserSerializer` plus two
read-only fields, so the page can say where an account belongs without a second
request per row:

- `memberships` — one entry per community the account relates to, sorted by
  community name (case-insensitive) then id:
  `{ zev, zev_name, zev_disabled, zev_billing_interval, access: "manager" | "viewer" | null,
  roles, direct_access?, via_teams?: [{team, name, role, party_role}],
  participants: [{ id, valid_from, valid_to, live }] }`. `access` includes all
  grants and managing roles. `direct_access` excludes teams. Each team path
  includes a UUID, name, access level and managing role or null. Include
  every participant row, current or ended
  (#761, SPEC-2026-10-zev-access-grants §7.7). `zev_billing_interval` is the
  community's `Zev.billing_interval`, which sets a participant's dashboard
  periods. Built by `zev.access.build_memberships` from prefetched rows (active
  direct and team grants, managing roles and participations with their
  ZEV), so the list stays a fixed number of queries. `/auth/me` returns the same shape for
  the caller.
- `mfa_methods` — `"totp"` (a *confirmed* authenticator device; an abandoned
  enrolment does not count) and/or `"passkey"`, in that order.
- `mfa_compliance` for the earliest applicable policy (instance requirement
  or privileged access), or `null` when neither applies. The shape is
  `{ status: "compliant" | "grace" | "overdue", deadline }`. The deadline is
  an ISO datetime or null for immediate privileged enforcement. The list
  uses the active grant and role records that build memberships plus an
  `is_team_admin` annotation for non-retired teams, the administrator flag
  and the community creation permission of active users. `"compliant"` once the account holds
  any factor, regardless of the deadline; otherwise `"grace"` before the
  deadline and `"overdue"` after it. Computed by `mfa.compliance_status(user,
  app_settings=..., has_factor=..., privileged=...)`, called with the `AppSettings` singleton
  loaded once per request (cached on the one child serializer instance a
  `many=True` list reuses for every row) rather than once per account — see
  the query-count test.

Both `memberships` and `mfa_methods` are derived from prefetched relations
(`select_related("totp_device")`, `prefetch_related` on the active grants,
`participations__zev`, `webauthn_credentials`), so the list costs a fixed
number of queries whatever the number of accounts (pinned by a query-count
test). `/auth/me/`, impersonation responses and the detail view keep the plain
`UserSerializer` and do not carry these fields.

`last_login` — the account's own `User.last_login`, stamped at every genuine
sign-in (§5.1a) and `null` for an account that has never signed in. This is
the one added field that is not derived from a prefetched relation; it costs
nothing extra since it is a plain column on the already-selected row.

### 6.2 User create

**Endpoint:** `POST /api/v1/auth/users/` (IsAdmin)

**Payload:** `{ username, email, first_name, last_name, role, password?, password2? }`

The acting admin must [confirm their identity](2026-12-sensitive-action-reauthentication.md).
An `email` that another account already holds (any case) is a
`400` on `email`; the same check applies to `PATCH /auth/users/{id}/` (§6.3). `password`/`password2` are **optional**. The admin console's "New
account" action sends neither: `UserCreateSerializer.validate()` then generates
a random 20-character password (`generate_temporary_password`) and stashes it
on `self.generated_password` for the view to read. Only salted hashes persist. `UserListCreateView.create()` overrides the default
`CreateModelMixin` behaviour to add `generated_password` to the response body
when one was generated (never present when the caller supplied their own).
Either way `password2` must match `password` (`400` otherwise) and the account
is created with **`must_change_password=True`**: nobody but the account holder
should keep a password an admin picked or generated. Both paths validate against the prospective account.
`accounts.initial_password.generate_temporary_password` draws 20 ASCII
letters or digits independently with `secrets.choice`, retrying up to ten
candidates before raising `ValidationError`. New ZEV owners use the same generator.
Both expire after 24 hours (§5.8).

### 6.3 User detail

**Endpoint:** `GET | PATCH | DELETE /api/v1/auth/users/{id}/` (IsAdmin)

- PATCH: `UserSerializer` partial update. Requiring a change revokes sessions
  on the false-to-true transition. Clearing the flag here returns 400. The
  edit form omits this field. Role-change safety:
  - Reconfirm the acting administrator before a change of email, username,
    role, forced setup flag or reactivation. An unchanged field or a
    deactivation alone does not trigger verification.
  - Admin cannot change own role away from admin.
  - Non-admin cannot change any role.
  - **Deactivation safety** (`validate_is_active`): an admin cannot set
    `is_active: false` on their **own** account (`400`) — deactivating already
    revokes every session (`UserDetailView.perform_update`, §5.6b), so doing it
    to yourself would sign you out mid-edit with no way back in except another
    administrator. There is no separate "last active admin" guard: the only way
    to reach zero active admins through `is_active` is exactly this case (a
    non-self deactivation always leaves the acting admin active).
- DELETE: eligibility and manager guards, checked under the account's locks:
  1. **Last-admin guard** — blocked if the target `is_admin` and no other
     user with `role=admin` exists (→ 403 "Cannot delete the last admin
     account."). Self-deletion is allowed when another admin remains.
  2. **Linked-account guard** — blocked if user has linked participant records
     (→ 403 "Linked participant accounts cannot be deleted.").
  3. **Last-manager guard** — the delete runs inside `zev.access.keeping_a_manager`
     with `account=instance`, covering all related ZEVs, including historical/future
     relationships. When its cascaded manager grants or cleared `Party.user` leave one without a
     manager, it is rolled back (→ 403 `NO_MANAGER_LEFT`, denied `user.delete` audit
     event). Concurrent relationship additions may instead cause a retryable 400;
     lock order, fresh authorization and response: access-grants §7.1.

  Success audit is recorded before `instance.delete()` so the actor FK is
  valid; `on_delete=SET_NULL` nullifies `actor_user` on self-deletion while
  preserving `actor_display` and `target_id`.
  If the caller is deleted while waiting for a lock, return 403 and record a
  denied `user.delete` event with `actor_user=null`, preserving the caller's
  display and role snapshot; leave the target account intact.

### 6.4 Admin accounts page (frontend)

**File:** `frontend/src/pages/AdminAccountsPage.tsx` (Users tab of
`AdminAccountsHubPage`). Helpers in `frontend/src/features/accounts/`.

**Model of the page:** one row per *account* — not per participant. An account
that belongs to several communities is still one row, with one chip per
community. This replaced a participant-first table in which the same account
repeated per participant row and the role editor on each row silently changed
the account's role everywhere.

- **Columns:** *Account* (display name, platform-role badge, `Inactive` pill (`badge-neutral`)
  when `is_active` is false, `username · email`), *Communities*
  (`AccountMemberships`), *Security* (a badge per `mfa_methods` entry or "No
  two-factor", `AccountMfaComplianceBadge` when `mfa_compliance` is non-null
  and not `"compliant"`, and a muted "Last sign-in `<date>`" /
  "Never signed in" line from `last_login`), *Actions*.
- **Inactive rows:** `.account-row.is-inactive` uses the metering-point list's
  neutral grey background and readable grey name/supporting text. Buttons and
  membership chips retain their normal appearance and remain usable.
- **Membership chips** show the relation (`Manager`, `Viewer`, `Participant` or
  `Former participant`), including issuer/representative roles, before the community.
  Selecting one
  calls `setSelectedZevId(zev)` (as the scope-line community switch does — which also
  saves the admin's `preferred_zev`, as any switch does) and opens
  `/participants?focus=<participant>` for the first live participation,
  falling back to the first listed participation. A grant without a participant
  record opens `/participants`.
- **Stats:** accounts, accounts with two-factor, accounts without a community
  (non-admin accounts with no membership: the ones waiting for access or a
  participant link), accounts the MFA policy names that have not enrolled
  yet (`accountList.needsTwoFactor`: `"grace"` or `"overdue"`), accounts that
  have never signed in (`last_login === null`).
- **Filters** (`accountList.filterAccounts`, client-side): search over display
  name, username and email; platform role (`admin` / `user`); community; two-factor (all accounts,
  or only those `needsTwoFactor`). The community filter matches *any*
  membership, owner or participant.
- **New account** (`AccountCreatedNotice` in
  `frontend/src/features/accounts/`): a platform account not tied to any
  community — a second admin, an API-only service account, or any account an
  operator wants to set up ahead of use. The form asks for username, email,
  names and platform role only; there is no password field — `createUser`
  never sends one, so the server always generates it (§6.2). The response's
  `generated_password` (when present) is shown once in the shared `SecretReveal`
  and is never requested from the server again.
  The form displays its generic creation error in the selected language.
- **Actions:** *Edit* (username, email, names, **platform role** — labelled as
  such, with a hint that it applies in every community); menu: *Impersonate*
  (active non-admin account with setup complete, `canImpersonateAccount`), *Reset
  two-factor*, **View activity** (navigates to
  `/admin/audit?actor=<id>&actorUsername=<username>` — the platform audit log
  pre-filtered to this account as actor; see
  `2026-05-audit-log-and-operational-traceability.md` §7.1), *Sign out
  everywhere*, *Deactivate*/*Activate* (toggles `is_active`; not offered on
  the admin's own row — the server refuses deactivating yourself, §6.3),
  *Delete*. *Delete* is disabled while the account belongs to any community
  (`canDeleteAccount`, mirroring the server's guard), saying why under its label
  (`pages.accounts.deleteNeedsNoMemberships`; `tests/admin-accounts-delete.test.ts`),
  and is not offered for
  the admin's own row.
- **Activation:** follows the
  [dialog contract](2026-04-frontend-management-page-design.md#dialog-behavior)
  and leaves open edit forms unchanged.
- **Removed from this page:** the participant-linking *Link existing*/*Create
  account*/*Unlink* actions and the participants-without-account rows — see
  §6.5. ("Create account" there created an account *for a specific
  participant*; "New account" above is unrelated — a platform account with no
  participant attached.)

### 6.5 Account linking on the Participants page (frontend)

Linking is a fact about one community's participant, so it lives with the
participants (`ParticipantCardsSection`, `useParticipantAccountLinking`,
`LinkAccountModal` in `frontend/src/features/participants/`).

- Each participant row's Status column has an **Invitation** icon: done once
  the onboarding link has been used, otherwise open; its tooltip names the
  link's state (not invited, invited until a date, used, expired, or revoked,
  which includes a participant setting a password). The generated username
  is not listed; the unlink confirmation names it.
- **Admin only** (the endpoints are admin-only; the accounts query only runs for
  admins): *Link existing* in the row menu when the participant has no account
  and at least one linkable account exists (`accountList.linkableAccounts` —
  any non-admin account, also one already holding participant rows elsewhere,
  matching the server's rule since #761); *Unlink* when it has one, except on
  the owner's own participant, which the server refuses to detach.
- Unlink failures produce one operation-owned error toast, including after
  dismissing the pending confirmation. `onConfirm` uses `consumeReportedError`
  to avoid a second generic dialog error; retry requires reopening the dialog.
  `participant-account-linking.test.ts` covers failures with the dialog open
  and dismissed; `confirmation-operations.spec.ts` exercises both through the
  Participants page.
- Owners keep the existing *Send/Copy/Revoke onboarding link* actions, which
  create the account. Nothing about the endpoints or permissions changed.

---

## 7. ZEV management

### 7.1 ZEV viewset

**URL prefix:** `/api/v1/zev/zevs/`
**Permission:** `[IsAuthenticated, ZevManagementPermission]`

Admins can read and write every ZEV. For other accounts, reads use
`zev.access.viewable_zev_ids` and writes use `managed_zev_ids`. These include
access through active grants and managing party roles (§4). A participant
link alone grants no access to the ZEV record.

Only admins can create a ZEV with `POST /api/v1/zev/zevs/`.
`ZevViewSet.http_method_names` excludes `DELETE`. Permanent removal requires
disabling the ZEV and confirming its name in the admin-only purge action (§7.1b).

Managers and viewers retain read access to a disabled ZEV.
`ZevManagementPermission.has_object_permission` blocks non-admin edits.
The serializer keeps all three disable fields read-only even for admins.

**Serializer:** `ZevSerializer` (all model fields; `id`, `created_at`, `updated_at`,
`invoice_counter`, `contract_counter`, and `disabled_at`/`disabled_by`/
`disabled_reason` are read-only — see §7.1a and
`2026-03-admin-governance-and-settings.md` §4.3). Retrieve
uses `ZevDetailSerializer` which nests `participants` (via
`ParticipantSerializer`, many=True, read-only). Community detail and the
participant list batch the same accounts, roles, meters, onboarding tokens
and retention checks. Link actions read tokens afresh after writing.

The read-only `issuer` contains today's issuer as `{party, display_name}`
or `null`. `ZevViewSet.get_queryset` prefetches issuer roles with their
parties into `issuer_roles` to avoid a query per ZEV. There is no `owner` field.

### 7.1a Disable and enable (ZEV lifecycle, phases 1–2)

Disabling a ZEV preserves its data. `ZevViewSet.get_permissions()` selects the
permission for each action. Both require authentication, return the updated
`ZevDetailSerializer` on success and record a governance event.

- **`POST /api/v1/zev/zevs/{id}/disable/`** — `ZevDisablePermission` allows managers
  and admins. Set `disabled_at` to the current time, `disabled_by` to the caller
  and `disabled_reason` to the trimmed optional `reason` (default `""`).
  The `zev.disable` event includes `metadata.reason` when non-empty.
  An already disabled ZEV returns `400`.
- **`POST /api/v1/zev/zevs/{id}/enable/`** — `IsAdmin` only. Clear `disabled_at`
  and `disabled_by` to `null`, reset the reason to `""` and record `zev.enable`.
  An active ZEV returns `400`.

**Access while disabled**

- Participants lose access through their assignments to metering points and
  readings, including `raw-data` and `chart-data` (§4.4). Data-quality status
  excludes disabled ZEVs from its participant-assignment branch.
- A participant link alone never grants access to live invoices, annual
  statements or financial summaries (#862). The inbox keeps delivered,
  unwithdrawn copies accessible after disablement or the end of participation
  (ADR 0045). Management access still permits reports.
- Managers and viewers retain read access. Non-admin writes to existing rows
  are blocked through object permissions (§4.3), `assert_target_not_disabled`
  (§4.5) or explicit invoice checks. Managers can still revoke invoice access
  links. PDF downloads are reads.
- `assert_within_scope` rejects new rows (§4.5). Invoice generation looks up the
  participant or ZEV directly, so `generate` and `generate-all` each reject
  non-admin requests with `400` (invoice lifecycle spec §5.2).
- `invoices.access_tokens.resolve()` and `zev.onboarding.resolve()` return
  `None` for disabled ZEVs, just as for invalid invoice QR and onboarding links.
- The `self_setup` check for an existing managed community (§7.3) counts only
  active ZEVs (`disabled_at__isnull=True`).

The ZEV list and Settings share the disable warning. It explains that managers
and viewers keep read access and participants can still open delivered documents.

The ZEV list awaits enable/disable requests, reports failures through the
operation's mutation, and disables repeat actions while pending. Confirmations
follow the [dialog contract](2026-04-frontend-management-page-design.md#dialog-behavior).

### 7.1b Purge (ZEV lifecycle, phase 4)

`POST /api/v1/zev/zevs/{id}/purge/` requires `IsAuthenticated` and `IsAdmin`.
The view compares the trimmed `confirm_name` with the ZEV’s exact name.
A mismatch returns `400`. `zev.purge.purge_zev()` raises `ZevPurgeError` for
an active ZEV, also returned as `400`. Neither failure deletes data.

`ZevListPage` enables confirmation only when the trimmed names match and
captures the ZEV ID and confirmation on submission. See the
[dialog contract](2026-04-frontend-management-page-design.md#dialog-behavior).

Purge is irreversible and takes no automatic backup. For a recovery copy,
export a transfer archive or run `openzev_backup` first.

1. Collect the storage paths for invoice and credit PDFs, delivered documents
   and export files. Deduplicate shared inbox files.
2. In one `transaction.atomic()` block, lock the ZEV and preserve shared
   spending, reversals and batch links on surviving [bank payments](2026-12-bank-reconciliation-camt054.md#9-personal-data-transfer-purge-and-backup).
   Delete export jobs, credit applications,
   credits and invoices in that order to satisfy `PROTECT` relations. Then
   delete the ZEV. Django cascades to dependent rows, including participants,
   meters, readings, assignments, tariffs, invoice items and delivered documents.
3. `SET_NULL` preserves audit events, contract issues and backup jobs. It clears
   their ZEV references, the contract issue’s participant reference and any
   matching `User.preferred_zev`.
4. After the database block succeeds, delete the collected files from storage.

The response contains `detail`, `media_files_deleted` and `deleted_counts`.
The counts cover `export_jobs`, `delivered_documents`, `invoices`,
`credit_applications`, `credits`, `bank_transactions`, `participants`, `metering_points` and `tariffs`.
The `zev.purge` governance event uses the deleted ZEV’s ID and display name
and includes both count fields in its metadata.

### 7.2 Create-with-owner wizard

The `ZevListPage` wizard has four steps and a confirmation screen.
The shared `.dialog-actions` footer wraps its buttons on narrow screens.

1. Enter ZEV details.
2. Enter payment details and choose the responsible person. “Existing account”
   lists non-admin accounts from `GET /auth/users/` and hides the username,
   name and email fields shown for “New person” (#1009). The account list
   offers Retry on failure and keeps cached choices on refresh errors. A paused
   lookup resumes on reconnect. Without selectable accounts the wizard explains
   how to continue with “New person”. Entering an IBAN marks address line 1,
   postal code and city as required. Next checks the account selection or the
   new person's name and email together with payment details. It shows all
   errors inline and focuses the first invalid field. Clearing the IBAN
   removes only the payment errors.
3. Edit meter IDs, types and location descriptions inline. The list starts
   with one empty row. Adding a row focuses its meter ID. With two or more
   rows, removal focuses the next ID (the previous one for the last row). “Next” requires nonblank, unique IDs after trimming whitespace.
   A banner summarizes errors and each missing or repeated ID is flagged in place.
4. Review the entries and create the ZEV. Creation blocks Back, dismissal and duplicate
   submission while pending. Offline submissions queue no write. Failures
   keep the review open for retry.

The confirmation screen shows a new owner’s username with a Copy
button and the temporary password in `SecretReveal`. For an existing account
it shows the username and confirms that no temporary password was created.
The confirmation stays open if the list refresh fails. “Done” closes the wizard.

**Endpoint:** `POST /api/v1/zev/zevs/create-with-owner/` (admin only)

Creating a new login requires [admin confirmation](2026-12-sensitive-action-reauthentication.md)
before saving the community or issuing the temporary password. Selecting an
existing owner issues no credentials and does not trigger this check.
An admin write key can select an existing owner, but creating a new owner
returns 403 `reauth_unavailable` for a key. Audit the new account as
`user.create` with its ID and the new community's `zev_id` in metadata.

`owner.email` of a new person must not belong to an existing account (`400` on
`owner.email`). To use an existing account as the owner, send its id as
`owner.account` instead (#1009):

- `owner.account` is an integer account id; `owner.username`, `first_name`,
  `last_name` and `email` are then ignored (`ZevOwnerAccountSerializer.to_internal_value`
  drops them, so a taken email or username does not matter). Without
  `owner.account`, `first_name`, `last_name` and `email` are required.
- `title`, `phone` and the address fields still apply: they describe the owner
  participant, not the account.
- Return `400` on `owner.account` for a missing account or an admin. Other
  accounts need either a pending invitation or an active account with an
  independent sign-in method (`has_independent_login_credentials`). The check is
  `existing_owner_problem()` (`zev/services.py`), run in the serializer and again under the
  account's row lock in the service.
- The account keeps its name, email and independent credentials. Assigning
  the issuer role calls `protect_account_login`. Already protected accounts
  are unchanged. Otherwise, retire participant-link credentials, end sessions
  and revoke API keys, price feed tokens, onboarding links and magic links.
  Removing a participant password also clears `must_change_password`. Set
  `independent_login_required` unless an invitation is still pending.
- The view records an audit event `zev.owner_existing_account` (governance) on the new ZEV.

**Payload:** `ZevCreateWithOwnerSerializer`:
```json
{
  "name": "...",
  "start_date": "...",
  "zev_type": "vzev",
  "billing_interval": "monthly",
  "grid_operator": "...",
  "bank_name": "...",
  "bank_iban": "...",
  "scor_enabled": true,
  "qr_creditor_number": "",
  "owner": {
    "username": "",
    "title": "mr",
    "first_name": "...",
    "last_name": "...",
    "email": "...",
    "phone": "...",
    "address_line1": "...",
    "postal_code": "...",
    "city": "..."
  },
  "metering_points": [
    { "meter_id": "CH...", "meter_type": "consumption" }
  ]
}
```

`bank_name` is an optional informational label for the payment account, and
`bank_iban` is optional (both allow_blank). Non-empty IBANs are
normalized to compact uppercase form and validated with the ISO 13616 MOD-97
checksum. The wizard and self-setup endpoint use the shared
`has_required_iban_address()` helper for the recipient-address rule. When an
IBAN is provided, the owner participant's address,
postal code, and city are required because they form the creditor address on a
QR-Rechnung. The wizard collects payment details alongside the responsible
person's address; the step-4 review echoes the IBAN (or `—` when blank, with
the informational bank name in parentheses only when non-empty). A blank or
invalid IBAN keeps the billing-settings warning until it is corrected.

**Service:** `create_zev_with_owner_setup()` (atomic transaction):
1. For `owner.account`, lock the account, recheck `existing_owner_problem()`
   and use the stored name and email. Skip step 2.
2. For a new account, use the supplied username or generate a unique one.
   Create a `User` with `role=user`, `must_change_password=True` and a temporary password.
3. Create the `Zev` and link the account to a `Participant` from `zev.start_date`.
4. Make the participant’s party issuer and landowner from that date. Create
   the initial building. A manager grant covers the days before a future start.
5. For each meter, set the building, call `full_clean()`, save the meter and
   assign it to the participant from `zev.start_date`.
6. Return `{ zev: {id, name}, owner: {id, username, temporary_password, existing_account}, owner_participant_id, metering_points: [{id, meter_id}] }`. For an existing account `temporary_password` is `null` and `existing_account` is `true`.

Model-guard `ValidationError`s raised while promoting the account are returned as `400`.

Meter IDs cannot duplicate a primary or secondary ID anywhere on the instance,
or another primary ID within the payload. Model validation failures return
`400 {"metering_points": {"meter_id": [...]}}` and roll back the entire setup,
including the new owner account. See the [meter identity rules](2026-03-metering-point-management.md#311-meter-identity-rules);
`MeterIdentityCreateTests.test_setup_wizard_rejects_collisions_and_rolls_back`
in `zev/test_meter_identity.py` verifies these cases.

### 7.3 Self-setup

**Endpoint:** `POST /api/v1/zev/zevs/self-setup/` (IsAuthenticated; admin or
`user.may_create_zev`, else 403 `"This account cannot create a ZEV."`; refused
with 400 while the account manages a non-disabled ZEV)

For self-registered users who have completed email verification and password
setup. Creates a ZEV + owner Participant in one step.

**Payload:** `ZevSerializer` — the same optional bank fields as the wizard,
including `bank_name` / `bank_iban`. The authenticated signup create-ZEV card collects
the payment details first, followed by the owner participant's creditor
address. Entering an IBAN marks the required address fields. The form
normalizes and validates non-empty IBANs before submission and sends `""` when
left blank. The address is sent as `owner_address_line1`,
`owner_address_line2`, `owner_postal_code`, and `owner_city`; it is copied to
the owner participant created by the service.

The owner address fields are optional when no IBAN is supplied. A non-empty
IBAN requires `owner_address_line1`, `owner_postal_code`, and `owner_city`.

**Guards:**
- Admin, or `user.may_create_zev`.
- Reject the request if `managed_zev_ids(user)` includes an enabled ZEV.
  Active manager grants and active issuer or representative roles count (§4.1).

**Service:** `create_zev_for_existing_owner()` → creates Zev + Participant.

---

## 8. Participant management

### 8.1 Participant viewset

**URL prefix:** `/api/v1/zev/participants/`
**Permission:** `[IsAuthenticated, BaseZevScopedPermission]`

**Queryset scoping:**
- `admin` → all participants (with prefetched assignments).
- manager / viewer grant → participants of the ZEVs held (writes: managed ZEVs only).
- participant link → only own current record(s) where `user == request.user`.

### 8.2 Participant create

**Serializer:** `ParticipantSerializer` with auto-account creation.

On create:
1. Validate `email` is present (required at serializer level), and the name
   by kind: a person needs `last_name`, an organisation `organisation_name`.
2. Reject if `user` field is passed directly (accounts are created
   automatically).
2a. Without `party`, a new party is created from the name, contact and address
   fields; with `party` (an existing party of the same ZEV, else 400
   `"The party belongs to another ZEV."`), the new participation shares it.
3. Call `ensure_participant_account()`; the participant's email identifies the account:
   - An account that already holds the address (any case) is linked as it is: its password, email and
     name are untouched. Participant rows with one address, in one ZEV or several, share one account.
     A non-admin cannot attach a row to such an account when it has its own login
     (`requires_independent_login`): 400 on `user`.
   - Otherwise `build_unique_username` uses the email local part, falling back to the
     name or `participant`. It shortens the base to fit the 150-character username
     field, leaving room for a numeric suffix starting at 2 on collision. The
     email stays intact. The service creates `User` with
     `role=user`, an unusable password and `must_change_password=False`. A concurrent request that
     creates the same address first is resolved by linking to its account.
   - Links user to participant, unless its managing party requires an access invitation first.
4. Return participant data including `account_username` and `onboarding_status`; no password is returned.

On update:
1. Sync the linked user's `email`, `first_name`, and `last_name` via
   `sync_participant_user_fields()` — only for an account without its own
   login. Names are copied only while the row is the account's only participation. When the
   address changed to one another account holds, the row is relinked to that account; when it
   changed to a free address, a sole row moves its account there and a row sharing its
   account with other rows gets an account of its own. Accounts with independent access keep their authentication identity
   (onboarding spec §4). The role is never written (#761).
2. Edit guard: only admins may edit a participant record linked to an account
   requiring independent authentication (`zev.services.requires_independent_login`,
   onboarding spec §4) — 400 on `user`. Ordinary owners
   cannot edit their own owner-linked participant record through this
   endpoint.

A participant's address is no longer geocoded: the participants map draws buildings, and the
geocode cache warm-up is dispatched (`transaction.on_commit()`, so a rolled-back write cannot
enqueue a task that reads uncommitted data) when a building with `address_line1` and `city`
is saved (SPEC-2026-10-buildings-and-sites §7.7). `ParticipantSerializer` no longer carries
`building_footprint`.

### 8.2.1 Participant CSV import

Two multipart POST actions under `/api/v1/zev/participants/` take one `zev_id`
query parameter and one upload named `file`. They need management access or
platform admin and an enabled ZEV, even for admins. A refused destination
returns 403 before any row is read, with `params.reason` `community`. Both
count against the shared `import` throttle.

- `import-preview/` stores nothing and returns `{rows: [{line, values, issues}],
  token}`. `line` is the physical line including the header. `values` are the
  trimmed cells, with valid dates as ISO, `kind` filled in and both `kind` and
  `title` lowercased. A missing name for the selected kind and a missing or
  invalid email are reported together. An issue has `field`
  (empty for surplus cells), `code` and optionally `limit` or `other_line`.
  `token` is null if any row has an issue. Otherwise it signs the actor, ZEV,
  SHA-256 of the file and a batch UUID.
- `import-confirm/` takes the same file and `token` within 15 minutes and
  returns 201 `{created}`. In one transaction it locks the ZEV, refreshes write
  access, refuses a batch UUID already audited, repeats the checks and creates
  the rows in email order through `perform_create`. Each row gets its own party.
  Any failure rolls everything back. An unusable token or changed data yields
  409 `participant_csv_stale`. File errors are 400
  ([API errors](2026-12-api-error-codes.md)).

| CSV rule | Value |
|---|---|
| File | UTF-8, optional BOM, at most 256 KiB and 100 nonblank rows. Comma, semicolon or tab with strict quoting. |
| Required headers | `email`, `valid_from` |
| Optional headers | `kind` (default `person`), `title`, `first_name`, `last_name`, `organisation_name`, `name_addition`, `phone`, `address_line1`, `address_line2`, `postal_code`, `city`, `valid_to`, `notes`. Unknown and repeated names are refused. A blank heading is ignored only if every cell in that column is blank or omitted. |
| Cells | A row may omit trailing cells but not exceed the header. Blanks count as omitted. |
| Dates | YYYY-MM-DD or D.M.YYYY |
| Lengths | `email` 254, `notes` 2,000. Other fields follow §8.2. |
| Duplicates | The same email (ignoring case) and start date may not repeat in the file or ZEV. Single creation still allows it. |

Both create paths check again for an account with its own login after locking or
creating the account. The import sends no invitation and creates no role, meter
or assignment. Each row is audited as `participant.create`, the batch as
[`participant.import`](2026-05-audit-log-and-operational-traceability.md).

`ParticipantImportModal` lists rows with errors first. Summaries and expanded
rows use the configured short date format, preserving invalid dates and
unvalidated cells in rows with surplus columns. The dialog asks before discarding
a chosen file. After a confirmation it refreshes participants, accounts and
audit events even if the response was lost.

### 8.3 Participant actions

The row action **Export participant data** uses the separate
[export jobs API](2026-12-participant-data-export.md). An active admin or
current manager of an enabled community can request one membership, including
an ended one until anonymisation. Admins can also request one in a disabled
community. Only the requester can see the job or download its result while
still authorised. Anonymisation ends access to that membership's ZIPs for
all requesters and prevents new requests, including by admins.
Viewers retain annual statement exports only among these two job types.

| Action | URL | Method | Permission | Description |
|---|---|---|---|---|
| Send onboarding link | `/{id}/send-onboarding-link/` | POST | admin or `can_manage` | Email an eligible participant's sign-in link |
| Copy onboarding link | `/{id}/onboarding-link/` | POST | admin or `can_manage` | Return an eligible participant's link without emailing |
| Revoke onboarding link | `/{id}/revoke-onboarding-link/` | POST | admin or `can_manage` | Revoke the link without changing the account |
| Participant history | `/{id}/history/` | GET | admin or `can_view` | Dated assignments and issued contract metadata for this participation |
| Contract version | `/{id}/contract-versions/{version}/` | GET | admin or `can_view` | Download the selected frozen PDF and audit the download. Missing versions return 404. |
| Contract PDF (read) | `/{id}/contract-pdf/` | GET | `can_view` or the linked participant within read scope | Stream the latest issued contract snapshot. Returns 404 before the first issuance. |
| Contract PDF (issue) | `/{id}/contract-pdf/` | POST | admin (any ZEV) or manager (active ZEV) | Issue or reuse the persisted versioned contract snapshot and stream it as PDF (see SPEC-2026-08-contract-pdf-redesign) |
| Link account | `/{id}/link-account/` | POST | admin only | Link an existing non-admin account; it may already hold participant rows here or elsewhere (#761). An admin account → 400 |
| Unlink account | `/{id}/unlink-account/` | POST | admin only | Detach the account and revoke its onboarding link in one transaction; refused if it would remove the last manager |
| Anonymise | `/{id}/anonymize/` | POST | admin or `can_manage` | Confirm the full name, remove this ended membership's contact and revoke its access. Keep shared parties, independent accounts, dated roles and accounting history. |

DELETE is reserved for mistaken entries without protected history. Anonymisation
requires an ended membership with closed assignments and settled or cancelled
invoices. The [retention spec](2026-12-participant-retention.md) defines
blockers, the audit payload and restrictions on archived participants.
These rows remain readable by authorised staff. Issued contracts can be read,
while editing, linking accounts, onboarding and issuing contracts are refused.

Managers and viewers retain history and version access in a disabled ZEV.
A participant link alone grants neither, even with access to another ZEV.
Both reads accept the `zev_id` filter and restrict results to the participant
and its community. Downloading a positive version records `contract.download`
without issuing or delivering a contract.

`GET /{id}/history/` returns two unpaginated arrays.

- `assignments` keeps each window distinct, ordered by `-valid_from`,
  `-created_at`, then `id`. Each has an assignment `id` (UUID), ISO dates
  `valid_from` and nullable `valid_to`, and `allocation_mode` (`personal` or
  `community`). The strings `meter_id` and `location_description` come from
  the current meter record, including for ended windows.
- `contracts` lists `version` (integer, descending), `document_number` (string)
  and `rendered_on` (ISO date). Only a version download reads the PDF.

### 8.4 Participant onboarding links

`send_participant_onboarding_link` ensures an eligible account, creates or reuses
its 30-day onboarding token and emails the link. The reusable secret is [encrypted](2026-12-stored-credentials.md). Copy returns the same URL and
expiry without requiring email; revoke retires the token. Independent accounts
receive `own_login_required`; unlinked managing parties receive `login_setup_required`.
Eligibility and account lifecycle are specified in
[onboarding §4](2026-09-participant-onboarding-link.md#no-link-signs-in-an-account-with-its-own-login).
[Public consumption](2026-09-participant-onboarding-link.md#5-api-contracts)
validates credentials before lookup and rechecks eligibility before issuing auth cookies.


---

## 9. Frontend routing and access control

The participant, community-people, account and community record tables provide column sorting through `useTableSorting` and `SortableHeader`, retaining existing row actions, permissions and responsive cards. The shared defaults and deliberate exceptions are specified in [management-page design §7.2](2026-04-frontend-management-page-design.md#72-information-architecture-rules).
Account and community tables use `.table-card > .table-scroll > table` to
contain overflow and keep the header flush with the sheet.

The app root (`App.tsx`) mounts `AppRoutes` through a data router
(`createBrowserRouter([{ path: '*', element: <AppRoutes /> }])` +
`RouterProvider`). `ZevSettingsPage` and `AccountProfilePage` use `useBlocker`
to guard drafts when leaving their pages. Tests that render either page
also need a data router.

### 9.1 ProtectedRoute component

`ProtectedRoute({ children, allowedRoles?, allowUnlinked? })`:
1. If loading → show loading indicator.
2. Redirect signed-out arrivals to `/login`. `signInDestination` keeps only
   `/me/documents`, `/account?tab=teams` and Data Quality alerts (§9.4).
   Password, second factor and passkey sign-in use that destination unless
   a password change is required. Successful sign-in replaces the login
   history entry so Back cannot reuse it. OAuth consumes a tab-local copy once.
   It waits up to 15 seconds for the initial identity check before offering
   a return to sign-in. Signing out also clears any link left in tab storage
   by an abandoned OAuth flow.
3. If `must_change_password` and not impersonating and not on `/account`
   (with an optional trailing slash) → redirect to `/account`. On that route render only password setup (§5.8).
4. Unless `allowUnlinked` is true, if the selected shell role is `none` and
   the path is neither `/` nor `/account` (with an optional trailing slash)
   → redirect to `/` before mounting the protected page.
5. If `allowedRoles` (a `ShellRole[]`) is specified and the account's shell
   role for the selected community (`useCommunityAccess().shellRole`, §9.4) is
   not in the list → redirect to `/`.
6. Otherwise → render children.

The outer shell guard uses `allowUnlinked` for authentication before
`ManagedZevProvider` mounts. A second guard inside the provider checks the
selected relation before mounting `Layout`. Public authentication and
bearer-link routes stay outside both guards.

### 9.2 Route → role mapping

Protected routes below exclude shell role `none` through the inner shell
guard, except `/` and `/account`.

Allowed roles are **shell roles** (`ShellRole` in `lib/communityAccess.ts`:
`admin` · `manager` · `viewer` · `participant` · `former` · `none`), the
account's relation to the selected community (§9.4). "ZEV scope" below is
`ZEV_SCOPE = ['admin', 'manager', 'viewer']` in `AppRoutes.tsx`; a viewer
reaches every ZEV-scope route and sees its pages read-only
(SPEC-2026-10-zev-access-grants §9.5).

| Route | Allowed roles | Page component |
|---|---|---|
| `/` | any authenticated | Initial community setup for eligible accounts without memberships or with `?setup=zev` (§5.8). Otherwise `HomePage`: `OverviewPage` in ZEV scope, `DashboardPage` for current participants, `/me/documents` redirect for former participants, `GuestHomePage` for shell role `none` (linking explanation + secondary account link) |
| `/dashboard` | ZEV scope, `participant` | `DashboardPage` shows Energy balance for ZEV scope and Dashboard for participants. `?tab=analysis` opens [Analysis](2026-12-analysis-page.md) with the same explicit dates and participant selection, defaulting to the last 28 closed Swiss days. Selecting Analysis from the participant home also opens this dashboard URL. [Savings](2026-12-participant-savings.md) at `?tab=savings` requires a live participation or management rights in the enabled community. Only the linked participant has access to their solar history through Savings. Physical ZEVs in ZEV scope also show [Grid meter check](2026-12-physical-zev-reconciliation.md) at `?tab=grid-balance`. |
| `/analysis` | ZEV scope, `participant` | Alias for `/dashboard?tab=analysis`, retaining other query keys and the fragment. The personal view filters to live participations even when the API allows broader visibility. |
| `/my-energy` | ZEV scope, `participant` | `MyEnergyPage` ("My energy system"): live energy of the selected community and the own-system history, Today / 7 days / Period via `?range=` (SPEC-2026-live-energy-data §7.1); shows notices while the live flag or the energy data feature is off |
| `/live` | alias | `AliasNavigate` to `/my-energy` (query and hash kept) |
| `/account` | any authenticated | `AccountProfilePage` — tabs `profile` (default) · `security` (password, linked accounts, two-factor) · `tokens` (Tokens & keys, legacy `api-keys` accepted) · `teams` (Teams), chosen by `?tab=`. The selected tab names the Profile and Tokens & keys panels without a duplicate heading. OAuth link returns default to `security` (`resolveAccountTab`). Pending setup precedes the tabs (§5.8) |
| `/admin` | `admin` | `AdminOverviewHubPage` (tabs = routes; default tab `overview`) |
| `/admin/overview` · `/admin/zevs` · `/admin/invoices` · `/admin/dynamic-sources` · `/admin/audit` · `/admin/health` | `admin` | `AdminOverviewHubPage tab=…` (KPIs · ZEVs table · all invoices · dynamic price sources · platform audit log · System health) |
| `/admin/audit-logs` | `admin` | alias → `/admin/audit` |
| `/admin/system-settings` | `admin` | `AdminSystemSettingsPage` |
| `/admin/accounts` | `admin` | `AdminAccountsHubPage` (Users tab) |
| `/admin/accounts/users` · `/admin/accounts/api-keys` | `admin` | `AdminAccountsHubPage tab=…` |
| `/admin/api-keys` | `admin` | alias → `/admin/accounts/api-keys` |
| `/admin/templates` | `admin` | `AdminTemplatesHubPage` (PDF tab) |
| `/admin/templates/pdf` · `/admin/templates/email` | `admin` | `AdminTemplatesHubPage tab=…` |
| `/admin/pdf-templates` | `admin` | alias → `/admin/templates/pdf` |
| `/admin/email-templates` | `admin` | alias → `/admin/templates/email` |
| `/participants` | ZEV scope | `ParticipantsPage` |
| `/zev-settings` | ZEV scope | `ZevSettingsTabRoute` → `ZevSettingsPage` (General tab) |
| `/zev-settings/:tab` (`general` · `people` · `billing` · `documents` · `energy` · `audit` · `export`; `parties` and `access` redirect to `people`) | ZEV scope | `ZevSettingsTabRoute` → `ZevSettingsPage tab=…` (people tab: roles and people, each with its access on its row, SPEC-2026-10-zev-parties §8.3; audit tab embeds `AuditLogsPage scope="owner"`; export tab keeps the transfer archive) |
| `/audit-logs` | ZEV scope | alias → `/zev-settings/audit` (owner-scoped log in the settings hub) |
| `/metering/points` | ZEV scope, `participant` | `MeteringPointsPage` (read-only for participants, no nav entry; former participants redirect home) |
| `/metering-points` | ZEV scope, `participant` | alias → `/metering/points` |
| `/metering/chart` | ZEV scope, `participant` | `MeteringChartPage` (`tab="chart"`, guarded against former participants; tab switches preserve state) |
| `/metering/quality` | ZEV scope | `MeteringChartPage` (`tab="quality"`) — intentional participant restriction: quality shows whole-ZEV severity counts, participant names, and overlap warnings (operator view; backend role-scoping means no leak either way) |
| `/metering/imports` | ZEV scope | `MeteringChartPage` (`tab="imports"`, consuming the header-free `ImportsContent` body) |
| `/metering-data` | any authenticated | alias → `/metering/chart`, except `?tab=quality` → guarded `/metering/quality`; `tab` is always stripped, remaining params preserved |
| `/imports` | ZEV scope | alias → `/metering/imports` (query preserved) |
| `/tariffs` · `/tariffs/progression` | ZEV scope | `TariffsHubPage tab=…` (components · price progression) |
| `/billing/invoices` · `/billing/payments` · `/billing/emails` | ZEV scope | `BillingHubPage tab=…` (invoices · [bank payments](2026-12-bank-reconciliation-camt054.md) · email delivery/history + retry) |
| `/documents` | ZEV scope | `ParticipantDocumentsPage` (what was delivered to the community's participants, and where to issue or upload: the participant inbox's outbox, [participant document inbox §7.2](2026-11-participant-document-inbox.md)); `/billing/documents`, the old billing tab, redirects here |
| `/billing/statements` | any authenticated | alias → `/reports` (the annual-statement ZIP moved there with the other yearly documents) |
| `/billing/periods` | ZEV scope | compatibility alias → `/`, where period work lives on manager Overview |
| `/billing/emails?invoice_id` | ZEV scope | **Go to Emails** from invoice history selects one invoice. Switching tabs clears `invoice_id`. |
| `/billing/invoices?period_start&period_end` | ZEV scope | deep link from the Overview period table preselects that period |
| `/billing` | ZEV scope | alias → `/billing/invoices` |
| `/invoices` | ZEV scope | alias → `/billing/invoices` (query preserved) |
| `/invoices/:invoiceId` · `/billing/invoices/:invoiceId` | any authenticated | `InvoiceDetailPage` (managers and admins; a participant has no live invoice, #862) |
| `/me/statement` | `participant` | `ReportsPage` (participant branch; impersonating admins carry the target account's relations) |
| `/me/documents` | `participant`, `former`, and the management shells for an account that holds a participation (nav entry only then) | `DocumentsPage` (what was delivered to the account; read-only list over `/api/v1/inbox/documents/`, own rows only; [participant document inbox §7.1](2026-11-participant-document-inbox.md)) |
| `/me/invoices` | any authenticated | alias → `/me/documents` (My invoices was folded into My documents, #862; the bell, bookmarks and the former-participant home land there) |
| `/me/metering-points` | `participant`, `manager`, `viewer`, `admin` | `MyMeteringPointsPage` (the participant's own metering points and the energy data setup of those with generation behind the meter; a management shell shows only the flagged meters the user holds personally; see [supplementary energy data §7.1](2026-10-supplementary-energy-data.md)) |
| `/reports` | ZEV scope, `participant` | `ReportsPage` shows admins, managers and viewers the annual ZEV report with [section CSV downloads](2026-09-annual-zev-report.md#section-csv-downloads), tax overview, [billed electricity costs workbook](2026-03-invoice-lifecycle-and-communication.md#billed-electricity-costs-workbook) and annual-statement ZIP. Participants see their own issued documents. |
| `/login` | public | `LoginPage` |
| `/privacy` | public | `PrivacyPage` (operator notice, linked from `AppFooter` and the signed-in account menu) |
| `/verify-email` | public | `VerifyEmailPage` |
| `/confirm-email-change` | public | `ConfirmEmailChangePage` |
| `/oauth/callback` | public | `OAuthCallbackPage` |
| `/join/:prefix` | public | `ParticipantOnboardingPage` (onboarding bearer link) |
| `/signin/:token?` | public | `MagicSignInPage` (magic sign-in link) |
| `/i/:prefix` | public | `PublicInvoicePage` (invoice bearer link) |

`LinkEntry` reads the `#token=` fragment for verification, reset,
email-change confirmation and magic sign-in (`/signin/`). Invoice and
onboarding links use `#s=`. It also accepts existing query links and
`/signin/<token>`, then replaces the history entry before mounting the page.
Only a fresh random visit identifier goes into history state during that
exchange. Each visit mounts a separate consumer. Back and Forward cannot
reuse a different visit's credential or form. `runSessionExchange` orders link,
password, MFA and passkey sign-ins and their identity reads in the document.
`useLinkExchange` skips queued work for abandoned visits, including account
setup. A successful sign-in still reconciles the cookies with the displayed
account after navigation. Only the active visit can advance its form or
redirect. After 10 seconds, `LinkProgress` offers recovery advice before the
15-second session transport timeout, without
replaying the request. The account APIs receive
credentials in POST bodies. See [ADR 0064](../adr/0064-public-link-transport.md).

`LoginPage` and `OAuthCallbackPage` translate `oauth_error=invalid_state` into a
retry message in all four locales; unknown errors retain the generic message
(`oauth-callback-page.test.ts`, 11 cases including missing exchange-code handling).
An exchange rate limit shows the retry delay when available and a link back to sign-in.

`AccountProfilePage` handles OAuth linking feedback once under React StrictMode,
shows the result on the Security tab, and removes callback query parameters.
Unverified mailbox refusals have a specific message. Revoked authorization
and invalid state show `reauth.expired`. A missing provider MFA claim has
specific guidance (`account-oauth-feedback.test.ts`, 5 cases).

Sign-in and the Security tab's `LinkedAccountsCard` offer Retry if the
provider list fails to load (`account.providersLoadError`). The card shows
`account.noProviders` only after an empty response. Link and Unlink actions
wait for the linked accounts, with their own Retry on a failed lookup
(`account.linkedAccountsLoadError`). A paused lookup without data shows
`common.offlineLoad`. Refresh errors leave cached data visible. During impersonation
Retry remains available while Link and Unlink are disabled
(`linked-accounts-card.test.ts`, 6 cases).

Legacy admin routes `/admin/settings/regional`, `/admin/settings/vat`,
`/admin/features`, and `/admin/oauth` redirect into tabs on
`/admin/system-settings` and remain admin-only.

Aliases use `AliasNavigate`, `InvoiceDetailAlias` or `MeteringDataAlias`:
redirects replace
history and retain incoming query parameters/hash; destination-pinned query
keys (System tabs) win over incoming values. Invoice IDs are encoded in the
canonical detail path; legacy Metering removes only `tab`. Settings `access`
and `parties` use `AliasNavigate` to `/zev-settings/people`, retaining
`focus`, other query parameters and the hash. Destination guards remain
responsible for access.

Same-hub workflow links replace history and
retain query/hash/state. Cross-hub links open the destination's own context;
Reports owns year selection, and source/audit links supply their documented
filter parameters. Draft retention is described in
`2026-08-zev-transfer-archive.md` §9; source filtering in
`2026-09-dynamic-tariffs.md` §10.4.

Shared hub URL edits use `usePageNavigation`: routed tabs in Billing, Metering,
Admin Accounts, Admin Overview, Templates and ZEV Settings replace history and
retain query parameters/hash. Templates updates `template`; Metering removes
the obsolete `tab` parameter. Account and System keep query-based tabs and
push changes into history while preserving unrelated parameters/hash. Account
keeps hidden panels mounted for one-time secrets; existing active-panel and
shared settings-draft behavior in the other hubs remains intact. Standalone
invoice/import wrappers render a header plus the same body the hub consumes,
so scope/loading failures retain one route title.

### 9.3 Navigation visibility

The sidebar (`Layout.tsx`) shows sections conditionally:

| Section | Condition |
|---|---|
| Overview (`/`), Energy balance (`/dashboard`), Metering (`/metering/chart`, active on `/metering/chart` + `/metering/quality` + `/metering/imports`), Billing (`/billing/invoices`, active on `/billing/*`), Documents (`/documents`, right after Billing; `nav.documents`), Reports | `isZevScope` (shell role `admin`, `manager` or `viewer`; the `/reports` route itself also allows participants) |
| Live energy (`/my-energy`, right after Energy balance) | `isZevScope` + `live_energy_data_enabled` effective (`GET /metering/live/enabled/`) |
| Account (`/account`) | shell role `none` (only nav entry; landing page offers setup to eligible accounts or explains linking) |
| Dashboard (`/`, also active on `/dashboard`) | shell role `participant` |
| My energy system (`/my-energy`, right after Dashboard) | shell role `participant` (not `former`) + (live flag effective, or the energy data feature on and a held meter an own system can be connected to) |
| My documents (`/me/documents`) | Shell role `participant` or `former`. Former participants retain access to delivered documents. In a management shell the *Personal* block (below) shows this link when the account holds a participation in any community (`ownParticipantIds`). |
| Annual statement (`/me/statement`) | shell role `participant` (consumption is available on the participant dashboard) |
| My metering points (`/me/metering-points`) | shell role `participant` (not `former`); for a participant it also lights on `/metering/chart` and `/metering/points`, which they reach from it (they have no Metering hub entry); also `admin`, `manager` or `viewer` who personally hold a flagged metering point in the selected community while the energy data feature is on, in the *Personal* block (below) |
| Personal group (*Personal*, `nav.personalGroup`: My metering points and My documents), after the Setup group and Feasibility and before the Platform group | `isZevScope` and the account holds a flagged meter (My metering points) or a participation (My documents); empty, the group is not drawn. It keeps a manager's own side apart from the community they manage, and is styled like the Setup group |
| Setup group (participants, metering points `/metering/points`, tariffs, ZEV settings `/zev-settings`) | `isZevScope` (audit logs live in the ZEV settings hub; no standalone entry) |
| Feasibility (`/feasibility`, standalone entry below Setup) | `isZevScope` + `feasibility_calculator_enabled` (planning tool, not a setup step) |
| Platform group (four entries: Overview `/admin`, Accounts `/admin/accounts`, Templates `/admin/templates`, Settings `/admin/system-settings`) | `role == 'admin'` (ZEVs/API keys/invoices/audit-logs/pdf+email templates live as hub tabs) |

Overview stays active on `/admin` and its six tab routes, without matching
Accounts, Templates or Settings.

The community is chosen where it is named: in the page's scope line. Every
ZEV-scoped page header names the selected community as its eyebrow
(`PageHeader` `eyebrow`); pages that name the *selected* community also pass
`communitySwitch`, and `PageHeader` then renders the name through
`CommunitySwitcher` (`frontend/src/components/CommunitySwitcher.tsx`). When
the provider lists more than one entry (§9.4), the name is a button
(`.community-switch`: the kicker's type plus a down caret) that opens a
Mantine `Menu` of every community the account relates to; otherwise — one
community, none, or no provider — it stays plain text, so a participant or
manager with one community sees no control. Each menu item shows the
community name and, for non-admin relations, the account's relation below it
(`nav.relation.{manager,viewer,participant,former}`, class
`community-menu-relation`); the current community carries `aria-current="true"`
and a check mark. It remains readable but cannot be selected. When selection
is fixed (`isSelectable` false), no item can be selected.
The switch chooses a community; it manages nothing. Its
accessible name is `nav.chooseZevCurrent` ("Choose (v)ZEV, current:
{{name}}"), its `title` `nav.chooseZev`. Keyboard handling, focus return to
the trigger on Escape or selection, and outside-click dismissal are the
menu's. Arrow-key navigation skips the disabled current item; the trigger's
accessible name announces the current community.
When the ZEV settings draft or the tariff form is dirty, or a tariff save is
in flight, selecting a different community opens `ConfirmDialog` (portalled to
`document.body`, since the scope line is a paragraph): Cancel keeps the
current selection and edits; Switch without saving changes the selection and
drops the draft. A save in flight keeps running in the community it was sent
from; its completion no longer touches the page. With nothing unsaved and no
save in flight, the switch opens no confirmation.
The switch always shows as a small button (a pill in the kicker's type), so it
reads as a control without motion or stored state.
`ZevSettingsPage` and `TariffsPage` publish and clear this state through
`zevUnsavedGuard`. Changing community closes the tariff pane and its forms.
`community-switcher.test.ts` covers the list, the relation labels, the plain
fallbacks, the dirty-draft flow and fixed selections;
`tariffs-page-guard.test.ts` covers publishing a changed draft or a save in
flight, and closing an open form on a community change. The community cases in
`screenshots/layout-overflow.spec.ts` cover named switch targets at desktop and
phone widths, keyboard navigation past the disabled current item, selection,
and focus return on Escape. Pages with the switch:
Overview, Energy balance and its Analysis tab (`DashboardPage`), Metering chart and imports,
Metering points, Billing hub and invoices, Reports, Participants, Tariffs, ZEV
settings, and the owner audit log (not its `/admin` view). The invoice
detail page (the invoice's own community), My documents and every `/admin/*`
page keep a plain eyebrow. When a former participation is selected and another
community is available, My documents offers a separate `CommunitySwitcher`
action. It changes the saved community without changing document filters.
The sidebar names no scope: it holds the logo, the
navigation and the account. On mobile, Escape closes the sidebar drawer and
returns focus to its menu button. Mobile navigation ignores the saved desktop
collapse preference. Returning to desktop restores it, closes the drawer and
releases the scroll lock; focus on a control that the breakpoint hides moves
to the visible equivalent (the drawer's menu button ↔ the sidebar's collapse
button). Focus elsewhere is preserved.
The shell's skip link, `main` landmark and focus after navigation follow
SPEC-2026-04 §7.1. The account disclosure is the sidebar's last control
(`.sidebar-footer .sidebar-user`). It shows the display name and an
up/down selector. The panel `#user-menu-list` opens upward. It shows the login
email, Account, Privacy notice, language choices, Logout and the openZEV
version linking to the source code in a new tab. Opening the panel focuses
Account. Escape closes it and returns focus to the trigger. Tabbing out or
clicking outside closes it. Selecting a language keeps the panel open
and focus on the chosen language. It ignores repeat activation and has
`aria-current`, `aria-disabled` and `tabIndex={-1}`.
On `/account` the trigger carries `is-current`.

In the collapsed sidebar the button shows first and last initials, falling
back to the first character of the username. Its accessible name and tooltip
retain the full display name. Activating it expands the sidebar before
opening the panel.

On desktop the notification bell aligns with the scope line, including on
platform pages. Pages without a scope line keep a separate bell row. During impersonation,
a sticky gold strip spans the full viewport above both sidebar and content,
identifies the account in use, and keeps the stop button at the right. The phone
navigation scrim dims the strip while it is inert. Sticky detail panes and the
phone notification panel clear the strip and the app bar when present. A wide
pane scrolls independently. A narrow pane's heading sticks below the shell as
the page scrolls. Keyboard focus scrolls controls clear of the shell and of the
narrow pane's heading.
My documents considers only memberships with a participation from `/auth/me`.
It names the sole community or the one chosen in its filter. When the filter
covers several communities, the page shows `inbox.allCommunities` and names
the community on each row. The participant dashboard, statement page,
metering points and chart name the selected community, because they ask about
it (`zev_id`): `selectedCommunityName` (`frontend/src/lib/membership.ts`) takes
the readable ZEV record, else the selected switcher entry. Viewers get
`nav.relation.viewer` after the community name (`PageHeader` `scopeNote`),
whether or not the name is a switch; invoice detail uses the relation to
the invoice's own community. No other relation adds a note, and the note is not
part of the browser tab title.
The invoice detail page shows the invoice's own `zev_name` (a deep link may
land on an invoice of a different community than the global selection). The
owner audit-logs page follows the Setup convention (selected ZEV name); every
`/admin/*` page instead shows the platform label (`nav.platformScope`), so
platform headers never name a community and never a role.
Group labels (`nav.setupGroup`, `nav.platformGroup`) separate ZEV-scoped
entries from platform tooling; the operational links above Setup
(Overview, Energy balance, optional Live energy, Metering, Billing, Documents, Reports) have no group heading.
Platform reuses `Overview` and `Settings`; its link accessible names include
the translated Platform group label (`nav.scopedLabel`: `{{scope}}: {{label}}`).
Tooltips appear only in the collapsed desktop rail; visible labels wrap.
There is no header or sidebar scope chip: every page header names its scope
in the eyebrow (the community, or "Platform administration" under
`/admin/*`), so the working context stays visible when the nav scrolls, the
sidebar collapses, or the sidebar lives in the mobile drawer.
On phones (`max-width: 768px`) the sidebar is an off-canvas drawer that is modal while
open. Closed, `#app-sidebar` is `inert`, so its off-screen links are not in the tab
order. Open, focus moves to the drawer's close button (`.mobile-sidebar-close`, shown on
phones only, label `common.close`), the aside gets `role="dialog"`, `aria-modal` and
`aria-label` `nav.menu`, and `.content` is `inert`, which keeps Tab and screen-reader
browsing out of the page behind the scrim. The close button, Escape and the scrim
return focus to the menu button. A pathname change closes the drawer before
`useRouteFocus` moves focus to the new page heading or, if absent, `main`.
If navigation is blocked, the top dialog closes the drawer and receives focus
even while the pathname stays the same. `setBackgroundInert` keeps the latest
responsive state for the sidebar, banner and content during stacked dialogs.
The Manage action on `/admin/zevs` (`setSelectedZevId` + jump to `/`) is
how an admin enters a ZEV's working scope from platform scope.

Active navigation state is exposed to assistive tech: the active sidebar
entry carries `aria-current` alongside its visual class — `"page"` on the
exact route, `"true"` on hub entries visually active on sub-routes (Metering
on `/metering/chart` + `/metering/quality` + `/metering/imports`, Billing on
`/billing/*`).

The manager Overview uses period cards (`BillingPeriodsPage` and
`BillingPeriodCard`) plus `SetupGuidance` for first-run setup and warnings. It uses
`/api/v1/invoices/invoices/readiness/` and `…/attention/` — the contract is
documented in `2026-03-invoice-lifecycle-and-communication.md` §5.6a.

### 9.4 ManagedZevProvider (global community context)

`ManagedZevProvider` / `useManagedZev()` provide the selected community for
every page (`lib/managedZev.tsx`; the names were kept through #761).

**Behaviour:**
- `entries: CommunityEntry[]` (`{id, name, relation, viaTeams?, direct?}`) from
  `communityEntries(user, zevs)`: an admin → every ZEV with relation `admin`;
  otherwise one entry per `user.memberships` item with team sources for the switcher (`/auth/me`), its relation
  from `relationOf` in `lib/membership.ts` (the grant's `manager` / `viewer`,
  else `participant` while a participant row is live, else `former`).
- `managedZevs`: ZEV records — every ZEV for an admin, the ZEVs with a
  manager or viewer entry otherwise. The ZEV list is fetched for admins and
  grant holders.
- `selectedZev` is the record for the selection, `null` for a
  participant-only entry; `relation` is the selected entry's relation.
- `isSelectable`: an admin always; anyone else with more than one entry
  (`resolveCommunitySelection`).
- The selection is server-authoritative: the account's `User.preferred_zev`
  (saved on every switch) follows the user across browsers. No browser
  storage is used, so one account's choice cannot leak into another session.
- Resolution order: the session's explicit pick (if still listed) → the
  account's `preferred_zev` (if listed) → the first entry by name. The pick
  resets on every account change; until the user switches, the server
  preference wins.
- [Manager notifications](2026-11-notification-center.md#72-rendering-and-links)
  supply `zev` with a date range on `/metering/quality` and `/billing/invoices`,
  or an `import` ID on `/metering/imports`. `CommunityLinkScope` resolves the
  target before mounting the guarded page. It refreshes memberships and checks
  the community list for an enabled community with manager access. It selects
  with `persist: false`, consumes `zev` and retains only the dates or import ID.
  The history entry stores `notificationScope` (community ID and resulting path
  with query) for revalidation on reload or Back. A manual switch clears it.
  Dates must be valid and ordered. Invoice ranges cannot predate the community.
  Invalid or unavailable targets return home with a notice. A failed request
  keeps the link and offers a retry or a way home.
- Switches apply optimistically; `AuthProvider.updatePreferredZev`
  serializes the `PATCH /auth/me/` saves per user so the latest choice wins,
  and session transitions prevent queued saves from dispatching and ignore
  late in-flight responses. A failed save keeps the local selection
  for the rest of the session.
- Before the community list loads, management memberships supply selection.
  Loaded records remove missing management entries; participant/former entries
  remain selectable without a readable ZEV record. Failed refreshes retain the
  cached selection.
- Exposes the ZEV query's loading/fetching/error state and a retry callback alongside
  the reconciled selection. Page behavior follows the
  [ScopeGuard contract](2026-04-frontend-management-page-design.md#41-shared-components).

**`useCommunityAccess()`** (`lib/communityAccess.ts`) turns the selected
relation into `{shellRole, isZevScope, canManage, canWriteSelectedCommunity,
isParticipantScope, isAdmin}`: `canManage` is role capability (`admin` and
`manager`); `canWriteSelectedCommunity` is the effective write availability
(role capability plus a resolved selected community permitting writes — a manager
keeps read access to a disabled ZEV but loses write access, an admin can
still write; a manager without a resolved community record cannot write). `viewer` only reads it (pages hide write controls);
`participant` and `former` get the participant view; without a relation the shell role is
`none`. `shellRoleForZev(user, zevId)` answers for a record's own community
(the invoice detail page). AuthProvider is required: provider errors propagate,
and missing auth never grants manager access. The outer authentication route
uses `useOptionalManagedZev()` before ManagedZevProvider mounts; without a
community relation, a non-admin gets `none`. The required `useManagedZev()`
hook still rejects a missing provider. Details: SPEC-2026-10-zev-access-grants §9.

---

## 10. API endpoint summary

### 10.1 Auth endpoints (`/api/v1/auth/`)

| Method | URL | Permission | Description |
|---|---|---|---|
| GET | `/csrf/` | AllowAny, no authentication | Masked `csrfToken` and CSRF cookie (§5.1) |
| POST | `/token/` | SignInCsrf | Password login sets HttpOnly access and refresh cookies and rotates the CSRF secret on success |
| POST | `/token/mfa/` | SignInCsrf | Complete a two-factor login with `{mfa_token, code}` (TOTP or recovery code). An unreadable TOTP secret returns `503 totp_unavailable` |
| POST | `/passkeys/authenticate/begin/`, `/passkeys/authenticate/complete/` | SignInCsrf | Passwordless passkey sign-in requires user verification. Completion sets the same cookies as `/token/` |
| POST | `/oauth/login/<provider_slug>/`, `/oauth/token-exchange/` | SignInCsrf | Start provider sign-in and redeem the browser-bound code |
| POST | `/token/refresh/` | AllowAny | Refresh JWTs using the refresh cookie and an explicit CSRF check |
| POST | `/register/` | AllowAny | Request a signup link for an account that may set up a ZEV (`may_create_zev`) |
| POST | `/password-reset/` | AllowAny | Request a one-hour recovery link (§5.6d) |
| GET / POST | `/me/sessions/activity/` | IsAuthenticated | Read remaining seconds or signal activity. Blocked during required password or privileged MFA setup. |
| POST | `/me/sessions/inspect/` | IsAuthenticated | Confirm password or passkey, return login list and one approval |
| POST | `/me/sessions/{handle}/revoke/` | IsAuthenticated | End a selected login with that approval |
| POST | `/verify-email/` | SignInCsrf | Consume verification token, activate user and start sign-in |
| GET / PATCH | `/me/` | IsAuthenticated | View/update own profile. Browser sessions include `session_context` and `session_remaining_seconds` even during setup. Privileged MFA restrictions allow only a read with empty memberships, null preferred ZEV and `privileged_mfa: "enrol" \| "password" \| "sign_in"` |
| POST | `/me/change-password/` | IsAuthenticated | Change password (requires old password) |
| POST | `/me/set-initial-password/` | IsAuthenticated | Set a first password or replace a required initial password (§5.4) |
| POST | `/me/reauth/` | IsAuthenticated | Verify one credential operation (§5.3a) |
| POST | `/me/reset-password/` | IsAuthenticated, current eligible link JWT | Replace password without old value during the 15-minute recovery window; retire sessions/onboarding/magic links and keep caller signed in |
| POST | `/me/email-change/` | IsAuthenticated | Ask for an email change; needs the current password; link goes to the new address (§5.6a) |
| POST | `/confirm-email-change/` | AllowAny (token) | Apply an emailed email-change link (§5.6a) |
| POST | `/me/sessions/revoke/` | IsAuthenticated | Sign out every other session (§5.6b) |
| POST | `/users/{id}/revoke-sessions/` | IsAdmin | Sign an account out everywhere (§5.6b) |
| GET / POST | `/users/` | IsAdmin | List users / Create user |
| GET / PATCH / DELETE | `/users/{id}/` | IsAdmin | User detail (delete blocked if linked, last admin, or a ZEV's last manager) |
| GET | `/me/mfa/` | IsAuthenticated | Own second-factor status `{totp, passkeys, recovery_codes_remaining, has_legacy_recovery_codes, required, grace_until}`. The boolean flags unused older codes so the Security tab can recommend regeneration |
| POST / DELETE | `/me/mfa/totp/` | IsAuthenticated | Begin TOTP enrolment (`{provisioning_uri, secret, qr_svg}`, `503 totp_not_configured` when `MFA_ENCRYPTION_KEYS` is missing or malformed) / remove the device and, if no factor remains, the recovery codes |
| POST | `/me/mfa/totp/confirm/` | IsAuthenticated | `{code}` activates the device and returns ten recovery codes once for a first factor. Returns `503 totp_setup_unavailable` when the pending secret cannot be read |
| POST | `/me/mfa/recovery-codes/` | IsAuthenticated | Replace all codes and return ten numbered codes once with `Cache-Control: no-store`. See [storage and legacy printouts](2026-09-two-factor-authentication.md#43-mfarecoverycode) |
| GET | `/me/passkeys/` | IsAuthenticated | Own passkeys (`id, name, aaguid, transports, created_at, last_used_at`) |
| POST | `/me/passkeys/register/begin/`, `/me/passkeys/register/complete/` | IsAuthenticated | Register a passkey (`{credential, name}`); the first factor also returns recovery codes once |
| PATCH / DELETE | `/me/passkeys/{id}/` | IsAuthenticated | Rename / remove own passkey (`409` if the role's policy would be left unmet) |
| DELETE | `/users/{id}/mfa/` | IsAdmin | Remove factors and recovery codes, retire sessions and MFA-issued keys, audit `auth.mfa.reset` |
| POST | `/users/{user_id}/impersonate/` | IsAuthenticated (admin only) | Impersonate participant/owner |
| GET / PATCH | `/app-settings/` | IsAuthenticated (update: admin only) | Date formats and update time for all accounts. Admins also get the two-factor policy, analytics threshold, tile settings and public notice translations ([admin settings §4.1](2026-03-admin-governance-and-settings.md#41-appsettings-global-singleton)). |
| GET | `/privacy-notice/` | AllowAny, no authentication | Only the four public texts keyed by `en`, `de`, `fr`, `it`. |
| GET | `/installation-statistics/preview/` | IsAdmin | [Read-only local preview](2026-12-installation-statistics.md) across the whole installation. Unavailable to API keys and ZEV-only managers. |
| GET | `/system-health/` | IsAuthenticated, IsAdmin | Platform health snapshot for the admin Overview hub's System-health tab: `{database: {status, engine, size_bytes}, celery: {status, workers_responding, queue_depth, broker_configured, detail?}, mfa: {status, encryption_key_configured, encryption_key_problem}, credentials: {status, encryption_key_configured}, email: {status, mode, backend}, backups: {status, destinations_enabled?, schedule_enabled?, last_successful_at?, age_hours?, stale?, encrypted?, encryption_required?, encryption_key_problem?}, supplementary: {status, feature_enabled?, encryption_key_configured?, sources_by_status?, stale_sources?, oldest_last_success_at?, live_flag_enabled?, live_sources?, live_fresh?, forecast_sources?, forecast_stale?, forecast_solar_calls_last_hour?}, checked_at}`. Best-effort probes: DB failure, zero responding workers and a malformed MFA key are `degraded`; an unavailable broker ping or an unset `MFA_ENCRYPTION_KEYS` (ADR 0021, `SPEC-2026-09-two-factor-authentication` §4.5) is `unknown` — an expected state on an instance that hasn't opted into two-factor auth, not a fault. The credential probe checks key configuration only (`unknown` for missing, `degraded` for invalid or shared, `ok` for a valid configuration). Email reports configuration only. The backups probe is `unknown` without an enabled destination or when its probe fails; it reports whether encryption is required and whether a configured key was rejected, so the health card distinguishes blocked creation from permitted plaintext backups. Broker connection and Valkey/Redis socket timeouts are one second with connection retries disabled; worker replies have a one-second timeout; the ping returns once every worker queue bound to the control exchange has replied (no limit when none is bound). A dedicated Kombu mailbox publishes on that same connection without the application producer pool and with publication retries disabled. The shared `config.broker_health.probe_celery` checks the default Redis/Valkey queue passively across all priority buckets. `queue_depth` is zero for an empty queue, including when no bucket exists, and null for an unsupported transport or failed read. Optional `detail` contains only an exception class, never a raw exception message or broker credentials. |
| GET / POST | `/vat-rates/` | IsAdmin | VAT rate management |
| GET / PATCH / DELETE | `/vat-rates/{id}/` | IsAdmin | VAT rate detail |
| GET | `/feature-flags/` | IsAuthenticated, IsAdmin | List all feature flags (admin-only; syncs defaults on read) |
| PATCH | `/feature-flags/{id}/` | IsAuthenticated (admin only) | Toggle a feature flag |
| GET | `/registration-enabled/` | AllowAny | Public, minimal `{enabled: bool}` — self-registration status for the login page (no flag enumeration) |

### 10.2 ZEV endpoints (`/api/v1/zev/`)

| Method | URL | Permission | Description |
|---|---|---|---|
| GET / POST | `/zevs/` | IsAuthenticated, ZevManagementPermission (create: admin only) | List/create ZEVs |
| GET / PATCH / PUT | `/zevs/{id}/` | IsAuthenticated, ZevManagementPermission (only admins may edit a disabled ZEV) | Retrieve with nested participants or update settings (§7.1) |
| POST | `/zevs/create-with-owner/` | IsAuthenticated, ZevManagementPermission (admin only) | Wizard: create ZEV + owner + metering points |
| POST | `/zevs/self-setup/` | IsAuthenticated | Self-setup: create ZEV for self-registered owner |
| POST | `/zevs/{id}/disable/` | IsAuthenticated, ZevDisablePermission (manager of that ZEV or admin) | Disable a ZEV — reversible, touches nothing else (§7.1a) |
| POST | `/zevs/{id}/enable/` | IsAuthenticated, IsAdmin | Re-enable a disabled ZEV — admin only (§7.1a) |
| POST | `/zevs/{id}/purge/` | IsAuthenticated, IsAdmin | Purge a disabled ZEV after name confirmation (§7.1b) |
| GET | `/grid-operators/` | IsAuthenticated | The official ElCom grid-operator list for the ZEV form picker — static reference data, **unpaginated** (see §3.4a) |
| GET / POST | `/participants/` | IsAuthenticated, BaseZevScopedPermission | List/create participants |
| POST | `/participants/import-preview/`, `/participants/import-confirm/` | IsAuthenticated, BaseZevScopedPermission | Preview or create a batch in an enabled ZEV (§8.2.1) |
| GET | `/participants/geocoding-enabled/` | IsAuthenticated | `{enabled}` plus `tiles: {url, attribution}` only for admins and accounts with a viewable ZEV when enabled and valid ([buildings §7.7](2026-10-buildings-and-sites.md#77-map-participants-page-adr-0012-amended)). |
| GET / PATCH / PUT / DELETE | `/participants/{id}/` | IsAuthenticated, BaseZevScopedPermission | Participant detail and guarded deletion (§8.3) |
| POST | `/participants/{id}/anonymize/` | IsAuthenticated, BaseZevScopedPermission | Anonymise an ended membership (§8.3) |
| POST | `/participants/{id}/send-onboarding-link/` | admin or `can_manage` | Email onboarding link |
| POST | `/participants/{id}/onboarding-link/` | admin or `can_manage` | Copy onboarding link |
| POST | `/participants/{id}/revoke-onboarding-link/` | admin or `can_manage` | Revoke onboarding link |
| GET | `/participants/{id}/history/` | IsAuthenticated, BaseZevScopedPermission | Assignment windows and contract versions (§8.3) |
| GET | `/participants/{id}/contract-versions/{version}/` | IsAuthenticated, BaseZevScopedPermission | Stored PDF for one issued version (§8.3) |
| GET | `/participants/{id}/contract-pdf/` | IsAuthenticated | Read the issued participation contract (404 before the first issuance; never mints) |
| POST | `/participants/{id}/contract-pdf/` | IsAuthenticated | Issue the participation contract (issues or reuses the persisted versioned snapshot) |
| POST | `/participants/{id}/link-account/` | admin only | Link user account to participant |
| POST | `/participants/{id}/unlink-account/` | admin only | Unlink user account from participant |
| GET / POST / PATCH / DELETE | `/parties/`, `/parties/{id}/` | IsAuthenticated, BaseZevScopedPermission (viewers read, managers write; no participant link) | A ZEV's parties with their participations and current roles; delete only while unused (SPEC-2026-10-zev-parties §5.2) |
| GET / POST | `/party-roles/`, `/party-roles/{id}/` | IsAuthenticated, BaseZevScopedPermission (viewers read, managers write; no participant link) | Current and future roles (`?include_ended=true` adds the history); POST assigns a role from a date (§5.3) |
| POST | `/party-roles/{id}/end/` | IsAuthenticated, BaseZevScopedPermission (managers) | End a role on `last_day`; 204 when that removed a role that had not started |
| GET / POST | `/metering-points/` | IsAuthenticated, MeteringPointPermission | List/create metering points |
| GET / PATCH / PUT / DELETE | `/metering-points/{id}/` | IsAuthenticated, MeteringPointPermission | Metering point detail |
| GET / POST | `/metering-point-assignments/` | IsAuthenticated, MeteringPointAssignmentPermission | List/create assignments |
| GET / PATCH / PUT / DELETE | `/metering-point-assignments/{id}/` | IsAuthenticated, MeteringPointAssignmentPermission | Assignment detail |

---

## 11. Queryset scoping matrix

All domain viewsets enforce tenant scoping at the queryset level. This is the
backend's primary access control mechanism.

The grant column includes active manager and viewer grants and access through
issuer or representative roles (§4.4). Writes require management access. A
participant link refers to the caller’s own current participation unless stated
otherwise. Reads combine both forms of access. Managers and viewers can still
read disabled ZEVs. Participants keep delivered documents in the inbox.

| Resource | admin | grant on the ZEV | participant link | nothing |
|---|---|---|---|---|
| Zev | all | the ZEV | — (never through a link) | PermissionDenied |
| Participant | all | all of the ZEV's | own row (list only; the permission class refuses participant detail reads) | PermissionDenied |
| MeteringPoint | all | all of the ZEV's | meters assigned to the own row | empty list |
| MeteringPointAssignment | all | all of the ZEV's | own assignments | PermissionDenied |
| Tariff / TariffPeriod | all | all of the ZEV's | — | PermissionDenied |
| User (list) | all (`IsAdmin`) | PermissionDenied | PermissionDenied | PermissionDenied |
| ImportLog | all | read: all of the ZEV's, plus logs the caller imported; delete: logs of managed ZEVs (and own logs without a ZEV) | PermissionDenied | PermissionDenied |
| MeterReading | all | all of the ZEV's | raw/chart readings only within own assignment dates (civil day); CRUD routes denied | PermissionDenied |
| Invoice | all | all of the ZEV's | none: empty list, 404 on detail (the invoices are in the document inbox, #862) | empty list |
| AuditEvent | all | events of the ZEV | — | PermissionDenied |

An ordinary user with no grant, managing role or participant link passes no management gate
(403) and sees empty metering-point and invoice lists.

For participant raw/chart metering access, the assignment's meter and linked
user must match the reading and caller, and its inclusive validity window
must contain the reading's Swiss calendar date. A null assignment end is
open-ended; gaps and other holders' periods remain hidden even when the caller
held the same meter before or after them. The query uses a correlated
assignment `Exists` check so returning holders' readings are not duplicated
in aggregates. See the [metering spec §6.1](2026-03-metering-import-and-quality.md#61-readings-queryset-scoping)
and its `metering/test_reading_visibility.py` regression coverage.

---

## 12. RBAC endpoint access matrix (tested)

The `RbacEndpointMatrixTests` test class verifies this matrix. Since #761 the
columns are relations, not roles: *owner* is a `user` account managing the ZEV
(it owns it, so it holds a manager grant), *participant* a `user` account
linked to a participant row, *guest* a `user` account with no relation.

### 12.1 List endpoints

| Endpoint | admin | owner | participant | guest |
|---|---|---|---|---|
| `/api/v1/zev/zevs/` | 200 | 200 | 403 | 403 |
| `/api/v1/zev/participants/` | 200 | 200 | 403 | 403 |
| `/api/v1/zev/metering-points/` | 200 | 200 | 200 | 200 |
| `/api/v1/zev/metering-point-assignments/` | 200 | 200 | 403 | 403 |
| `/api/v1/tariffs/tariffs/` | 200 | 200 | 403 | 403 |
| `/api/v1/metering/readings/` | 200 | 200 | 403 | 403 |
| `/api/v1/invoices/invoices/` | 200 | 200 | 200 | 200 |

### 12.2 Create endpoints

| Endpoint | admin | owner | participant | guest |
|---|---|---|---|---|
| `/api/v1/zev/zevs/` | 201 | 403 | 403 | 403 |
| `/api/v1/zev/metering-points/` | 201 | 201 | 403 | 403 |
| `/api/v1/tariffs/tariffs/` | 201 | 201 | 403 | 403 |

### 12.3 Update endpoints

| Endpoint | admin | owner | participant | guest |
|---|---|---|---|---|
| `/api/v1/zev/participants/{id}/` (PATCH) | 200 | 200 | 403 | 403 |

### 12.4 Invoice dashboard

| Endpoint | admin | owner | participant | guest |
|---|---|---|---|---|
| `/api/v1/invoices/invoices/dashboard/` | 200 | 403 | 403 | 403 |

### 12.5 Unauthenticated access

All API endpoints return 401 for unauthenticated requests.

---

## 13. Serialization

### 13.1 UserSerializer

**Fields:** `id`, `username`, `email`, `first_name`, `last_name`, `role`,
`must_change_password`, `is_active`, `date_joined`, `preferred_zev` (ZEV
UUID or `null`; always present in responses, `null` when unset — the
frontend types it as required-nullable).
**Read-only:** `id`, `date_joined`.

**Role-change validation:**
- Admin cannot change own role (from admin to anything else).
- Non-admin cannot change any role at all.

**`preferred_zev` validation:** a community the account belongs to — one it
can view (admin: any; a grant) or holds a current or past participant row in.
`null` clears the preference.

### 13.1a AdminUserSerializer

Subclass of `UserSerializer` used by `GET /auth/users/` only. Adds the
read-only `memberships` and `mfa_methods` fields described in §6.1. Not used on
create (`UserCreateSerializer`) or detail/update (`UserSerializer`).

### 13.2 UserCreateSerializer

**Fields:** `username`, `email`, `first_name`, `last_name`, `password`,
`password2`, `role`.
**Validation:** passwords must match; password validated via Django validators.

### 13.3 ParticipantSerializer

**Fields:** `id`, `zev`, `user`, `party` (write on create: attach to an
existing party; a participation cannot move to another party), the party's
fields written through — `kind`, `title`, `first_name`, `last_name`,
`organisation_name`, `name_addition`, `email`, `phone`, `address_line1`,
`address_line2`, `postal_code`, `city` — `valid_from`, `valid_to`, `notes`,
`allocation_weight`, `created_at`, `updated_at`, plus computed:
- `account_username` (read-only, from linked user)
- `onboarding_status` and `onboarding_link_expires_at` (read-only, from onboarding tokens)
- `full_name`, `display_name` (read-only, the party's display name)
- `roles` (read-only, the party's roles active today or later:
  `[{id, role, valid_from, valid_to}]`, from the `party__roles` prefetch)
- `metering_points` (read-only, nested `MeteringPointSerializer`)
- `has_metering_point_assignment` (read-only, boolean)
- `anonymized_at` (read-only, nullable datetime) and `has_issued_contract` (read-only, boolean)
- `deletion_blocker` and `anonymization_blocker` (read-only, nullable reason codes in §8.3)

**Validation:**
- `user` field cannot be set directly ("Participant accounts are created
  automatically.").
- The participant needs an email address. On create with an existing `party`,
  the optional write-only `party_email_if_missing` fills a blank address under
  lock. See [party validation](2026-10-zev-parties.md).
- A person needs `last_name`, an organisation `organisation_name`.
- `Participant.clean()` and the API reject an end before the start. On create
  or a date edit, the API returns HTTP 400 on `valid_to`. A partial edit uses
  the stored value of the omitted date. A same-day membership or a cleared
  end date is valid.
- A non-admin may not edit a row whose account has its own login (§8.2).

### 13.4 ZevSerializer / ZevDetailSerializer

`ZevSerializer`: all model fields plus read-only `issuer`; there is no `owner`
field. Read-only fields are listed in §7.1; settings persistence is described
in `2026-03-admin-governance-and-settings.md` §4.3.

`ZevDetailSerializer`: extends `ZevSerializer`, adds nested `participants`
(ParticipantSerializer, many=True, read-only).

### 13.5 ZevCreateWithOwnerSerializer

Composite serializer for the creation wizard. Nested:
- `owner`: `ZevOwnerAccountSerializer` (username, name, contact details)
- `metering_points`: `OwnerMeteringPointInputSerializer[]` (min_length=1)

Optional scalar fields include `bank_iban` (max 34) and the informational
`bank_name` (max 200), both `required=False, allow_blank=True` — the wizard
collects them with the responsible person's details on step 2 (see §7.2).
The create-with-owner API also accepts optional `scor_enabled` (boolean,
default true) and `qr_creditor_number` (blank or six ASCII digits).
The wizard uses the defaults. Managers can edit both in Billing & payment.
Self-setup goes through `ZevSerializer`
(all model fields), so the same optional bank fields are accepted there.

### 13.6 CustomTokenObtainPairSerializer

`CustomTokenObtainPairSerializer` verifies the password through SimpleJWT's
`TokenObtainSerializer`. It resolves a supplied email case-insensitively to a
unique username and otherwise accepts the username directly. The view passes
the authenticated user and password provenance to `complete_sign_in` (§5.1).

---

## 14. Frontend TypeScript types

Selected fields from `frontend/src/types/api.ts`. The server sets session
cookies. The client’s `LoginResult` in `frontend/src/lib/api/auth.ts` indicates
whether a second factor is required (§5.1).

```typescript
type UserRole = 'admin' | 'user'

interface User {
    id: number; username: string; email: string;
    first_name: string; last_name: string;
    role: UserRole; must_change_password: boolean;
    preferred_zev: string | null;
    has_usable_password?: boolean; can_change_email?: boolean;
    password_recovery_expires_at?: string | null;
    session_context?: string; session_remaining_seconds?: number;
    impersonated_by?: User; memberships?: Membership[]; may_create_zev?: boolean;
}

interface RegisterInput { email: string }
interface SelfSetupZevInput {
    name: string; start_date: string; zev_type: 'zev' | 'vzev';
    billing_interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual';
    postal_code?: string; grid_operator?: string; grid_operator_elcom_id?: number | null;
    bank_name?: string; bank_iban?: string;
    owner_address_line1?: string; owner_address_line2?: string;
    owner_postal_code?: string; owner_city?: string;
}

interface Zev {
    id: string; updated_at: string; name: string; start_date: string;
    issuer?: { party: string; display_name: string } | null;
    disabled_at?: string | null; disabled_by?: number | null; disabled_reason?: string;
}
interface ZevInput {
    name: string; start_date: string; zev_type: 'zev' | 'vzev';
    billing_interval: 'monthly' | 'quarterly' | 'semi_annual' | 'annual';
}
interface ZevWizardInput extends ZevInput {
    owner: ZevOwnerInput; metering_points: OwnerMeteringPointInput[]
}
interface ZevWizardResult {
    zev: { id: string; name: string };
    owner: { id: number; username: string; temporary_password: string | null; existing_account: boolean };
    owner_participant_id: string; metering_points: { id: string; meter_id: string }[];
}

interface Participant { id: string; zev: string; user: number | null }
interface ParticipantOnboardingLinkResult { onboarding_url: string; onboarding_expires_at: string; participant: Participant }
```

---

## 15. Django admin

### 15.1 accounts admin

| Model | Admin class | Key config |
|---|---|---|
| `User` | `CustomUserAdmin` | Extends `UserAdmin`; adds `role` and read-only `must_change_password`. List display: username, email, name, role, is_active. Filter: role, is_active, is_staff. |
| `AppSettings` | `AppSettingsAdmin` | List: date formats + updated_at |
| `VatRate` | `VatRateAdmin` | List: rate, valid_from, valid_to, updated_at. Ordering: `-valid_from`, `-created_at` |

### 15.2 zev admin

| Model | Admin class | Key config |
|---|---|---|
| `Zev` | `ZevAdmin` | ParticipantInline. List: name, zev_type, owner, billing_interval, disabled_at. Filter: zev_type, billing_interval, disabled_at. Search: name, grid_operator |
| `Participant` | `ParticipantAdmin` | MeteringPointAssignmentInline. List: full_name, zev, email, validity. Filter: zev. Search: name, email |
| `MeteringPoint` | `MeteringPointAdmin` | List: meter_id, zev, meter_type, is_active. Filter: meter_type, is_active. Search: meter_id |

---

## 16. Test plan

### 16.1 Backend test classes

Class tables count `test_*` methods. Module totals include standalone test
functions and count each parametrized case separately.

**`accounts/tests.py`** (18 test classes):

| Class | Tests | Description |
|---|---|---|
| `UserModelTests` | 3 | Role helper properties; superuser creation sets `role=ADMIN`; superuser creation rejects non-admin role |
| `PasswordChangeFlagTests` | 1 | `must_change_password` cleared on password change |
| `TokenLoginCredentialTests` | 1 | Email login issues httpOnly cookie JWTs instead of a response body token |
| `PasswordLoginAuditTests` | 7 | Successful sign-in records `auth.login`. Rejections record `auth.login_failed` with the attempted identifier and no actor. Covers equivalent credential rejections and missing or malformed input. |
| `RegistrationTests` | 35 | Email-only signup and validation, including rejection above the model email length limit before issuance and acceptance at the limit; uniform response; pending-registration resend rules (invitation, verified/disabled and active accounts excluded); per-address reservation and release; retry after a mail failure; username-collision retry and long-name fallback; explicit inactive-signup cancellation and full admin-form edit preservation; atomic initial issuance, delivery/cleanup failure handling and cache outages; verification payload types/length and active-account refusal; template fallback; disabled registration |
| `FeatureFlagRegistryTests` | 1 | Registered flag descriptions fit the database column |
| `FeatureFlagsApiTests` | 5 | Anonymous 401 and non-admin 403 on list; admin can list and toggle; defaults sync on read |
| `ImpersonationTests` | 4 | Admin can impersonate participant/owner; non-admin blocked; admin cannot impersonate admin |
| `LinkedAccountSafetyTests` | 8 | Admin can edit linked account; cannot delete linked; can delete unlinked; cannot delete last admin (with audit-denied assertion); can delete self when other admin exists (with audit actor SET_NULL assertion); can delete other admin when multiple exist; cannot change own role (via both detail and me endpoints) |
| `MeEndpointParticipantContextTests` | 5 | `GET /auth/me/` lists a participant's community in `memberships` and carries no `zev_name` / `zev_count`; the membership carries the community's `zev_billing_interval`; an admin and an account without a community get `[]`; two memberships are both listed, by name |
| `AppSettingsTests` | 5 | Authenticated user reads settings; non-admin read omits the MFA policy, admin read includes it; admin updates; non-admin cannot update |
| `VatRateSettingsTests` | 4 | Admin CRUD; non-admin blocked; overlap rejection; valid_to validation |
| `OAuthProviderConfigTests` | 7 | Production token/userinfo HTTPS and malformed URL validation; admin creates provider (internal host URLs, scheme-less URLs, default redirect URL); non-admin blocked; login initiate uses provider redirect URL |
| `OAuthProviderSecretWriteOnlyTests` | 5 | `client_secret` is write-only: create/list/detail responses never contain it and report `has_client_secret`; create without a secret is refused; blank secret on update keeps the stored value; new secret on update rotates it |
| `UserListCreateAdminOnlyTests` | 6 | Owner/participant/anonymous cannot list or create users; admin can list all users and create |
| `RbacEndpointMatrixTests` | 6 | Full list/create/update/action-delete/unauthenticated matrix across all endpoints |
| `OAuthTokenCleanupTaskTests` | 1 | Token cleanup task keeps active and removes expired entries |
| `PreferredZevApiTests` | 7 | Account-level default community (`preferred_zev`) on `/auth/me/`: none by default; an owner sets one of their own, cannot prefer another owner's or an unknown ZEV, and clears it back to first-by-name; a participant is refused; an admin may prefer any community |

**Other `accounts/` test modules** (class counts exclude helpers and fixture-only bases):

| Module | Classes | Tests | Coverage |
|---|---|---|---|
| `test_privileged_mfa.py` | 3 | 34 | Optional enrolment before cutover, live grants and locked writes, invitations, setup and expiry, password state, keys, passkey reset race, export revocation, OAuth assurance and first passkey for an OAuth-only admin, impersonation and emergency recovery |
| `test_jwt_signing.py` | 1 | 2 | Login signatures and refresh rotation, issuer and audience, cookie and Bearer validation, rejection of old sessions |
| `test_csrf.py` | 2 | 22 | Anonymous bootstrap, JSON and origin policy, session creation and rotation, delayed responses, issuer guard, OAuth exchange binding, link and MFA state, authenticated cookie writes, bearer and API-key access |
| `test_browser_sessions.py` | 2 | 25 | Timeout boundaries, retirement, device controls, renewed proof, concurrent refresh, impersonation and setup limits |
| `test_session_hardening.py` | 7 | 61 | Profile lockdown, session revocation, verified email changes, PostgreSQL lock-wait revalidation and source/credential retirement |
| `test_browser_cookies.py` | 1 | 6 | Production cookie names, malformed and duplicate name rejection, refusal and retirement of legacy cookies, CSRF, impersonation, refresh and logout |
| `test_reauth.py` | 1 | 27 | Session and action binding, existing factors, setup and provider boundaries, expiry across lock waits, admin and owner creation checks, denial, overlapping sends and notification |
| `test_independent_password_recovery.py` | 1 | 18 | Operator/admin recovery and password disabling, provenance, stale writes, source containment and OAuth exchange-code retirement |
| `test_security_notifications.py` | 5 | 31 | Administrator IPs omitted from tasks and notices. Every event composes (subject, body, `{detail}` filled, admin vs. self advice, no-turn-off line); guards (no address, inactive, gone/deactivated by send time); hooked into passkey add/remove, TOTP enable/disable (not for an abandoned enrolment), recovery-code regeneration, successful recovery-code sign-in (with the remaining count), password change (not on failure), admin MFA reset (not when nothing was removed) and admin session revocation (not for the self-service one); a broker or mail failure never fails the triggering request |
| `test_admin_users_list.py` | 2 | 14 | Admin user list: memberships per relationship (participant, owner-who-is-also-participant merged into one, owner of several communities sorted by name), confirmed-only `mfa_methods`, `last_login` exposed and `null` before the first sign-in, fixed query count, `/auth/me/` unaffected; `mfa_compliance` (`null` outside the policy, `"grace"` before the deadline, `"overdue"` after it, `"compliant"` once enrolled regardless of the deadline, no added query per account) |
| `test_last_login.py` | 4 | 8 | `last_login` tracking for successful, failed and pending sign-ins. Refresh, password writes and impersonation preserve the stamp and add no `auth.login` event |
| `test_initial_password.py` | 2 | 17 | Staff creation, password whitespace, legacy reuse, pending session and key restrictions, self-state, migration, deadline, reuse, MFA, independent sign-in, participant retirement, invitations and revocation |
| `test_password_policy.py` | 2 | 22 | Length, composition, local screening, snapshot checks, temporary reuse, exact input, registration, pending activation, admin routes, scripted and interactive bootstrap, change, email confirmation and reset, locked recovery, concurrent staff password changes, operator commands, expired temporary credentials and generator retry |
| `test_password_writes.py` | 1 | 4 | Stale profile saves, intentional usable/unusable writes, synchronous/asynchronous hash upgrades and concurrent password replacement |
| `test_password_recovery.py` | 2 | 32 | Password preservation, real TOTP, legacy challenge claims, event-local source, recovery and retirement, managed email, audit rollback, stale profile writes, OAuth retirement and PostgreSQL races |
| `test_admin_account_actions.py` | 2 | 12 | Account creation (generated password when omitted, returned once and never re-listed, two accounts get different passwords, a supplied password is still accepted, mismatched/weak supplied passwords rejected, generated password meets the prospective account policy and cannot be reused after issuance, response carries the new id, non-admin blocked); self-deactivation guard (blocked with a field error, deactivating someone else works and is audited, reactivating your own account is unaffected, deactivating someone else still revokes their sessions) |
| `test_api_keys.py` | 11 | 83 | Generation, hashing, auth, read-only keys, scope deny-list, audit, throttling, CRUD, admin management; an impersonation session cannot create a key |
| `test_oauth.py` | 18 | 124 | Connections to validated addresses, TLS hostname preservation, safe proxy refusal diagnostics, private provider opt-in and bounded provider data. Provider configuration and redacted URL changes, callback guards, verified-email provisioning, explicit linking, legacy mailbox evidence and MFA claims. S256 PKCE for login and linking, RFC 7636 vector, swapped codes, provider rejection, private diagnostics, legacy state, key rotation and endpoint changes. Browser-bound state (cross-client, missing/wrong/stale binding, cookie attributes and expiry, in-flight/stale callback isolation, atomic state consumption, correlated error cleanup). Linking-session revocation before/during provider I/O, deleted/unbound state refusal, identity-owner and PostgreSQL competing-link races. Exchange single-use/revocation |
| `test_passkeys.py` | 9 | 70 | Passkey registration, shared setup budget and passwordless sign-in against a software authenticator, MFA policy and grace arithmetic, privileged cutover, removal guard, admin reset, RP-ID/origin system checks; registration refused while impersonating |
| `test_mfa.py` | 7 | 38 | TOTP enrolment/removal/recovery codes, unreadable TOTP secrets, sign-in and MFA entry points, rejection of invalid issuance arguments, per-account throttling and impersonation restrictions |
| `test_mfa_models.py` | 2 | 14 | TOTP timing and replay, numbered codes, password hashing, verification cost, account and key isolation, failed replacement |
| `test_recovery_codes.py` | 3 | 8 | Resumable upgrade, isolated retirement on rollback, setup throttle, legacy status, replacement, sign-in failure and PostgreSQL races between login, regeneration and reset |
| `test_link_worker.py` | — (1 function) | 1 case | Real PostgreSQL, Valkey and separate Celery worker, simulated lagging replica, one reset email and audit event across redelivery |
| `test_link_mail.py` | — (21 functions) | 45 cases | Uniform request work, cache and broker privacy, failure alerts, failed delivery and audit, cooldown ownership, expiry, account changes, PostgreSQL concurrent submission and redelivery |
| `test_registration_concurrency.py` | — (3 functions) | 7 cases | PostgreSQL cancellation/verification/resend row-lock ordering; SMTP outside transactions; transitions during delivery; late cleanup preserves newer links |
| `test_cookie_oauth.py` | — (8 module-level test functions) | 8 | Refresh/logout cookie handling; token exchange sets cookies, consumes codes, and stamps `last_login` |
| `test_impersonation.py` | 6 | 38 | Permissions, audit, cookie round-trip, stop-impersonation; parked identity binding before rotation, unavailable accounts during refresh, and invalid refresh ending only the browser session; credential issuers (API key, TOTP, recovery codes, passkey, OAuth link, password change) refused while impersonating over bearer *and* cookie sessions with nothing written and a `DENIED` `auth.impersonation.refused` event, reads and `PATCH /auth/me/` unaffected, key revocation, refresh, logout and stop allowed |
| `test_throttling.py` | 4 | 17 | Auth and upload limits, MCP fan-out, zero-hop wiring and login bucket isolation for direct clients, one and two proxies, IPv6 aliases, mapped IPv4, spoofed prefixes and malformed forwarding |
| `test_login_limits.py` | 1 and 1 module-level function | 39 cases | Password delay progression and window boundaries, alias changes, Unicode case rules, audit identifiers, account isolation, successful checks, recovery, MFA, network identity, bounded name slots, collisions, account changes between reads, outages, configuration errors, confirmed conflicts, a lost EXEC reply and late cleanup. Concurrent POSTs exercise network, name and mixed-alias admission with LocMemCache and Valkey on PostgreSQL. |

**`config/test_settings_guards.py`** (4 classes and 9 test functions, 69 cases):

| Class or function | Cases | Description |
|---|---:|---|
| `test_database_configuration_at_startup` | 11 | Production requires PostgreSQL. SQLite works in development and test settings. See [production hardening](2026-09-production-hardening.md#5-upgrade-and-validation). |
| `test_unsafe_signing_keys_are_rejected` | 11 | Both production keys reject short, blank, placeholder, repetitive and whitespace-containing values |
| `test_signing_configuration` | 5 | Generated and literal keys from the environment or `.env`, temporary and persistent debug keys, HS256, issuer and audience |
| `test_production_requires_signing_settings` | 3 | Reject missing signing keys and a blank issuer |
| `test_signing_keys_must_be_independent` | 1 | Reject identical keys |
| `test_key_reuse_blocks_startup_without_disclosing_values` | 12 | Compare both signing keys to three database password sources and three encryption key lists without printing secrets |
| `test_only_the_effective_database_password_is_compared` | 2 | Respect Django and libpq password precedence |
| `test_ambiguous_database_password_fails_without_disclosing_values` | 1 | Reject repeated password query parameters without exposing values |
| `test_browser_cookie_defaults_at_startup` | 2 | Production and debug cookie names, Secure and HSTS defaults |
| `ProductionHostsCheckTests` | 11 | Rejects unsafe hosts and frontend origins; accepts a complete production configuration; preserves distinct system-check IDs |
| `ProductionConfigurationCheckTests` / `SeedDemoGuardTests` | 8 | Rejects empty/insecure CSRF origins, console or incomplete SMTP mail, and empty WebAuthn settings. Warns on frontend origin mismatch and refuses demo seeding in production |
| `ProxySettingsTests` | 3 | Isolated settings imports check private HTTPS marker configuration, zero DRF hops and the required proxy allowlist |

**`config/test_transport_behavior.py`** (`TransportBehaviorTests`, 10 tests)
covers HTTP redirects, native TLS, trusted forwarded HTTPS with HSTS, incomplete
and untrusted chains, ambiguous schemes, the template’s HSTS opt-out,
cookie middleware order, session and CSRF cookie replacement and real Gunicorn parsing with legacy
scheme headers.

**`zev/tests.py`** (33 test classes)

| Class | Tests | Description |
|---|---|---|
| `ZevPaymentTermTests` | 4 | Payment term default (30 days), range validation, API accept/reject |
| `ParticipantEndpointRestrictionTests` | 7 | Participant cannot access ZEV/participant lists; can list own metering points; cannot create/update/delete metering points; cannot access assignments |
| `ZevCreationWizardTests` | 6 | Non-admin cannot create ZEV; admin wizard rejects an invalid IBAN and an IBAN without the owner address; creates ZEV + owner + participant + assignments keeping the ZEV's own postal code apart from the owner's; payload persists normalized `bank_iban` + `bank_name` |
| `ZevSelfSetupTests` | 3 | Self-setup persists `bank_iban` + `bank_name` on the created ZEV (owner participant created); an IBAN without the required owner address is rejected without creating the ZEV; falsy-but-valid JSON address values reach serializer validation without being replaced as missing |
| `ParticipantAccountLifecycleTests` | 5 | Account creation, contact updates, onboarding, date order on create and partial edits |
| `AdminCanEditOwnerParticipantTests` | 4 | `test_admin_can_edit_the_owner_participant_address` preserves access; `test_editing_the_participant_leaves_a_privileged_login_alone` preserves account identity; `test_onboarding_link_leaves_roles_alone_and_keeps_privileged_logins` refuses protected accounts and emails eligible ones; `test_zev_owner_cannot_edit_their_own_owner_participant_record` enforces the admin edit guard |
| `ParticipantAccountLinkingTests` | 8 | Admin can link/unlink accounts (unlink leaves the role); an account may hold several participant rows; an admin account cannot be linked; admin can create-and-link a passwordless account via onboarding link, even without email; owner can obtain an onboarding link for their participant; non-admin cannot link existing accounts |
| `ZevOwnerRoleSyncTests` | 1 | A PATCH with `owner` leaves both accounts with the platform role `USER` |
| `MeteringPointAssignmentValidationTests` | 9 | Unique assignment, no overlaps, historical OK, open-end blocks future, dates within participant window, self-update OK |
| `AssignmentSaveOverlapGuardTests` | 9 | Date order, ISO date input and overlap guards on full and partial saves |
| `SeedDemoAssignmentReseedTests` | 1 | Demo seed re-creates assignments |
| `SeedDemoSecondCommunityTests` | 5 | ZEV upsert is idempotent and refreshes config drift; legacy flagship name is renamed, not duplicated; other-owner legacy names untouched; each community carries the config its name implies; previous-month helper returns the complete prior month |
| `SeedDemoSecondCommunitySeedTests` | 2 | Second community seeds a closed and an open month; re-seeding the second community is idempotent |
| `SeedDemoQualityGapTests` | 2 | Deliberate quality gap deletes only the recent reading window; skipped when the period is too young |
| `SeedDemoVatRateTests` | 6 | Swiss VAT history install; idempotent re-run; foreign rates untouched; admin-edited canonical row kept; overlapping custom dates preserved; demo helper is a no-op on migration-seeded rows (class starts empty except the no-op test, which seeds via the real migration function) |
| `SeedDemoCounterRefreshTests` | 2 | Re-seed resets the invoice counter; re-seed keeps the contract counter |
| `SeedDemoHourlyHistoryTests` | 3 | History fills hourly up to the window; an hourly row sums the four quarter samples it replaces; skipped when the window precedes history |
| `SeedDemoReadingResolutionTests` | 3 | Window is hourly until the fine 15-minute tail; last hourly row sums its quarter samples; short windows stay entirely 15-minute |
| `SeedDemoInvoiceSettlementTests` | 2 | Closed run marks every invoice paid and the last cancelled; settlement survives a re-seed |
| `MeteringPointReadingsDeletionTests` | 11 | Admin whole-meter and inclusive-range deletion of accepted and held readings, invoice flags and audit counts; string/omitted false values stay bounded; invalid booleans and invalid/incomplete/reversed ranges return 400 without writes; non-admin denied |
| `NextInvoiceNumberTests` | 3 | Invoice number allocation |
| `SeedDemoPeriodHelpersTests` | 6 | Demo seed period helpers |
| `SeedDemoTariffVersionTests` | 12 | Demo seed tariff versioning |
| `SeedDemoLegacyNameCollisionTests` | 5 | Legacy row next to an already-migrated row dropped; duplicate legacy rows keep the newest; a duplicate legacy row with invoices is cleared; current-name upsert does not take over another owner's community; only the demo owner is affected |
| `SeedDemoWindowShiftTests` | 1 | Shifted seed window leaves no readings outside it |
| `SeedDemoAuditResetTests` | 1 | Audit reset clears demo trails but keeps events on other communities |
| `SeedDemoReseedTests` | 1 | One seeded-then-re-seeded database (seeded once in `setUpTestData`), checked as four sub-tests of a single test so `--dist=worksteal` cannot split the class and repeat the seed per worker: Anna's invoice PDFs generated after commit, deterministic reseeding including three import logs and Anna's open correction-review impact linked to the accepted SDAT delivery, the flagship's representative and contact, access personas |
| `SeedDemoEndToEndTests` | 7 | Seed runs that need their own database: dynamic tariff rollover on a next-quarter reseed; real-storage PDF lifecycle across a reseed; rollback preserves invoice rows/files; cleanup preserves referenced PDFs; rendering/database and deletion failures are isolated within and between commit callbacks |
| `ZevVatModeTests` | 5 | ZEV VAT mode: default `not_registered`; `clean()` requires a number for `registered` and forbids one otherwise; a PATCH to `inclusive` is accepted and to `registered` without a number rejected |
| `SeedDemoFeatureFlagTests` | 3 | Demo seed enables the features that ship off by default (#691): enables the feasibility-calculator flag, re-enables a flag an admin turned off, and is idempotent |
| `MeteringPointCascadeInfoTests` | 4 | Metering-point list/retrieve/create responses report cascade counts (`reading_count`, `assignment_count`) and the first/last reading span |
| `MeteringPointBehindMeterGenerationTests` | 4 | Behind-the-meter generation flag (SPEC-2026-behind-the-meter-generation): defaults false, allowed on bidirectional/production meters, rejected on consumption (including via PATCH) |
| `AllocationModelAndApiTests` | 6 | Shared-metering-point allocation (SPEC-2026-08-shared-metering-points): `allocation_mode`/`allocation_weight` model defaults and API round-trip, zero/negative weight rejected, both exposed in the serializers |

The second demo community's reading wipe in `seed_demo._seed_second_community`
filters `MeterReading.metering_point` through a `MeteringPoint` subquery scoped to
that ZEV. This avoids a readings self-join in the generated `DELETE`, which can
become a costly nested loop on PostgreSQL when test fixtures are uncommitted and
table statistics estimate an empty readings table. The wipe still removes all
prior readings for that community, including rows outside the new seed window.

**Other `zev/` test modules:**

| Module | Classes | Tests | Coverage |
|---|---|---|---|
| `test_scoping.py` | 1 | 4 | `ZevScopedQuerySetMixin` read scoping (admin, grant, participant link, manager-only resource) |
| `test_access_regression.py` | 2 | 17 | #761: pins what an account with one relationship sees and may change (lists, cross-ZEV detail, reports, dashboard, statements, MCP, main writes); unchanged by the per-ZEV rewrite |
| `test_access.py` | 5 | 30 | Access grants, relationship helpers, overlapping cache invalidations, manager availability, creator grants and migration 0031 (§4) |
| `test_access_api.py` | 3 | 44 | Grant lifecycle, last-manager checks, invitations, membership reporting and independent sign-in |
| `test_teams.py` | 1 | 42 | #961 team consent, governance, grants, roles, login protection, notices, self-removal, revocation and scoped audit attribution by actor and ZEV |
| `test_manager_concurrency.py` | 0 | 68 | PostgreSQL concurrency contract and regressions: access-grants §7.1 and §13 |
| `test_access_scoping.py` | 4 | 14 | #761: viewers read what managers read and write nothing (`ViewerWriteRouterWalkTests` tries every unsafe route); accounts with several relationships get the union; former participants keep sent invoices only |
| `test_write_scoping.py` | 5 | 19 | Write scoping: foreign create refused, move-via-PATCH refused, legit writes and admin bypass still work, audit retained; DELETE on a ZEV is `405` for every role, since the only supported removal path is disable then purge |
| `test_disable_enable.py` | 4 | 17 | Disable and enable permissions, audits, write protection and self-setup (§7.1a) |
| `test_disabled_zev_scoping.py` | 5 | 28 | Creation, existing-row writes, participant visibility and reactivation (§7.1a) |
| `test_purge.py` | 2 | 11 | Purge eligibility, name confirmation, audit, protected rows, retained history and shared document files (§7.1b) |
| `test_zev_id_filter.py` | 5 | 19 | ZEV narrowing and metering UUID filters on lists and detail routes |
| `test_participant_history.py` | 1 | 6 | Assignment windows and ordering, exact PDF and audit event, empty history, missing versions, community permissions and disabled ZEV reads |
| `test_participant_import.py` | 1 | 16 | CSV preview and confirmation, including read-only preview, empty columns, mixed case, multiple errors per row, long email addresses, file errors, duplicates, replay, token binding, roles, protected accounts, rollback, audit events and concurrent confirmations on PostgreSQL |
| `test_transfer_boundary.py` | 1 | 12 | Grid readings, meter replacements, comparison profiles, old formats, invalid rows and rollback |
| `test_transfer.py` | 15 | 152 | Whole-ZEV archive shape, round-trip, rejected archives, schema parity, transfer endpoints, percentage-band/dynamic-source/party/building sections and exclusion of team links |
| `test_without_owner.py` | 5 | 8 | Issuer access and migrations, including preservation of direct grants when teams are added |
| `test_geocoding.py` | 5 | 30 | Building footprint cache, warm tasks for buildings, dispatch after commit, feature flag, address-free lookup and cache failure logs including Celery |
| `test_geocode_participants_command.py` | 2 | 6 | Building cache backfill, sanitized command errors, geocoding flag endpoint |
| `test_iban.py` | 4 | 13 | `normalize_iban`/`is_valid_iban` vectors plus shared recipient-address validation: whitespace/case normalization, MOD-97 accept/reject, blank-means-absent, and required address completeness when an IBAN is configured |

### 16.2 Frontend

- `npm run build` checks TypeScript and the production build. Route tests
  verify access and redirects.
- `ProtectedRoute` handles loading, unauthenticated, forced password change,
  redirects for accounts without community access, and shell-role gating.
- `frontend/tests/layout-nav.test.ts` — role navigation, scoped link names,
  the account row's name and initials, the email in the account panel, active state (including the account row on `/account`),
  no scope in the sidebar, the account panel's keyboard behaviour and source
  link, and mobile presentation independent of desktop collapse.
- `frontend/tests/community-switcher.test.ts` — the scope-line community
  switch: list, current mark, relation labels, plain-text fallbacks, the
  dirty-draft confirmation and fixed selections.
- `frontend/screenshots/layout-overflow.spec.ts` — the community menu's
  scrolling and placement across viewport sizes, and focus recovery across
  the mobile breakpoint with browser CSS applied.
- `frontend/screenshots/community-navigation.spec.ts` covers switching back
  from former participation, blocked drawer navigation, focus restoration and
  breakpoint changes with nested dialogs.
- `frontend/tests/nav-labels.test.ts` — distinct labels within community,
  platform and participant navigation plus the charts-tab-vs-hub guard, in
  all four locales.
- `frontend/tests/route-guard-matrix.test.ts` — the §9.2 matrix for all six
  shell roles, denial before rendering for accounts without community access,
  public routes without a session, and
  forced-password access including trailing-slash account URLs.
- `frontend/screenshots/initial-password.spec.ts` covers a deep link to tokens,
  setup before any business requests and entry to the shell at 1280 and 400 px.
- `frontend/tests/route-aliases.test.ts` — legacy alias redirects preserve
  query and params (the §9.2 matrix is the frozen contract).
- `frontend/tests/managed-zev-selection.test.ts` (28 tests) — the §9.4
  resolution order (explicit pick → account preference → first managed),
  optimistic switches, failed-save tolerance, and account-switch isolation
  (no cross-account leakage). `frontend/tests/auth-preferred-zev.test.ts`
  covers serialized preference saves, name updates across older identity and
  account list reads, and the §5.7a query cache reset on login, logout and
  impersonation transitions. `frontend/screenshots/profile-name.spec.ts`
  checks dirty drafts, remounts, field errors and saving during navigation.
  In-flight queries from the outgoing account must not repopulate the cache
  after the switch. Expired impersonation clears local account state without calling
  logout. A failed stop requires a fresh identity check.
  Restoration clears the outgoing identity while it reloads, including on
  failure; late identity responses are ignored after logout, restoration, or
  expiry. The route integration test checks `/login`, the translated recovery
  toast, and absence of logout or another identity fetch.
- `frontend/tests/zev-create-wizard.test.ts` (15 tests) covers Edit and Manage
  order, payment fields and inline validation, meter editing and validation,
  new and existing owners, account lookup and creation retries, offline
  behavior, pending actions and the confirmation after a failed refresh.
- `frontend/screenshots/admin-form-grid.spec.ts` checks that all three French
  wizard actions fit the second step at 360 px without horizontal scrolling.
  At 400 px it checks for overflow from the second step through review.
- `frontend/tests/email-change-capability.test.ts` covers silent password-manager fills.
- `frontend/tests/password-card.test.ts` covers exact autofill, simultaneous field errors, policy error focus,
  change, setup, link recovery and expiry.
- `frontend/tests/verify-email-self-setup.test.ts` covers Unicode length and exact
  confirmation on verification and emailed reset, incomplete links, one
  verification request under Strict Mode, delayed boot, translated refusals, session changes, profile retries, email
  recovery after verification or MFA, delayed enrolment status, signup progress and focus, invitation
  navigation, and populated or blank bank fields in `createSelfSetupZev`.
- `frontend/screenshots/initial-password.spec.ts` follows a failed profile read
  through email reset, fresh sign-in and creation of the first ZEV with a mocked API.

---

## 17. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Scope leakage across ZEV boundaries | High | Backend queryset scoping per role; `BaseZevScopedPermission` object-level checks; regression test matrix |
| UI-only enforcement drift | High | Backend always enforces permissions; frontend guards are UX convenience only (ADR 0003) |
| Assignment validity edge cases | Medium | Date-boundary tests; serializer + model double validation; ADR 0001 rules |
| Impersonation abuse | High | Admin-only guard; cannot impersonate other admins; impersonation state tracked in JWT claims and `ADMIN_*` backup cookies |
| Query cache leaking one account's data to the next in the same tab | High | §5.7a `resetQueryCache()` cancels in-flight queries and clears the cache at every login/logout/impersonation boundary (openzev#573) |
| Self-registration spam | Medium | Email verification required; unusable password until verified |
| Linked account deletion | Medium | Delete blocked if `participations.exists()`; `SET_NULL` FK prevents cascade |

---

## 18. Acceptance criteria

1. User model has the platform role `admin` or `user` with
   a correct `is_admin` computed property; managing a ZEV is a per-ZEV grant
   (`zev.access`, #761).
2. JWT tokens embed `role`, `email`, `full_name`, `must_change_password`.
3. Self-registration creates an inactive `user` with `may_create_zev`, sends verification email,
   and auto-logs in on verification.
4. Pending accounts are restricted to setup and recovery (§5.8).
5. Admins may impersonate active non-admin accounts after setup.
6. All domain viewsets scope querysets by role and ZEV ownership.
7. `BaseZevScopedPermission` enforces object-level ZEV ownership checks.
8. Participant creation auto-provisions a linked user account with temporary
   password.
9. Account linking is admin-only and is done from the community's
   **Participants** page (link any existing non-admin account, or unlink —
   the account's role is unchanged); the admin accounts page only *lists*
   memberships and links out to that page. Delete is blocked for accounts that
   belong to a community and for the last admin. `create_superuser` enforces
   `role=ADMIN`, so the `role` column is the canonical admin count.
10. ZEV creation wizard atomically creates ZEV + owner user + owner participant
    + metering points + assignments.
11. Owner transfer promotes new owner and demotes previous owner if they no
    longer own any ZEV.
12. Frontend `ProtectedRoute` enforces role-based route access; navigation
    visibility matches role capabilities.
13. `ManagedZevProvider` scopes all management pages to the selected ZEV.
14. `CopyButton` and `ImportsPage` use `copyToClipboard` from `frontend/src/lib/clipboard.ts`.
    `ZevListPage` uses `CopyButton` for the generated username. The button reports success
    or failure through a toast. `ParticipantsPage` uses `getTitleLabelMap` from
    `frontend/src/lib/participantTitle.ts` for translated titles. `frontend/src/lib/options.ts`
    exports `BILLING_INTERVAL_OPTIONS`, `ZEV_TYPE_OPTIONS` and `METER_TYPE_OPTIONS`,
    checked by `frontend/tests/options.test.ts`.
15. Full RBAC matrix (list, create, update, delete, unauthenticated) is covered
    by automated tests.
