# Feature Spec: Metering point management

- Spec ID: SPEC-2026-metering-point-management
- Status: Approved
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-03-24
- Target Release: Ongoing baseline
- Related Issues: n/a (baseline)
- Related ADRs: 0001, 0005, 0009, 0026 (supersedes 0007)
- Impacted Areas: backend, frontend, docs

## 1. Problem and outcome

Metering points are the foundation for imports, quality checks, and billing
correctness.  Operators need predictable rules for creating, assigning, and
maintaining metering points over time.

**Outcome:** a deterministic metering-point lifecycle with strong validation,
clear role boundaries, and traceable changes that prevent billing-impacting
inconsistencies.  This spec is sufficient to re-implement the metering-point
management feature from scratch.

---

## 2. Scope

### In scope

| Area | Details |
|---|---|
| MeteringPoint CRUD | Create, edit, soft-deactivate metering points within scoped ZEVs |
| Inventory (#626) | Select visible points, activate or deactivate in bulk, export the filtered list as CSV |
| Meter types | `consumption`, `production`, `bidirectional` |
| MeteringPointAssignment | Temporal ownership windows linking meters to participants |
| Assignment validation | Overlap prevention, ZEV-scope enforcement, participant-validity containment |
| Participant serializer | Exposes nested metering points and assignment status |
| Permission model | ZEV-scoped permission classes with participant read-only access |

### Out of scope

- Real-time meter device communication/provisioning
- Utility-side meter master-data synchronization beyond existing imports
- Metering data (readings, imports, quality) — see `SPEC-2026-metering-import-quality`
- Billing logic — see `SPEC-2026-tariffs-billing`

---

## 3. Data model reference

### 3.1 MeteringPoint

Defined in `zev.models`.

| Field | Type | Description |
|---|---|---|
| `id` | `UUIDField` (PK) | Auto-generated |
| `zev` | FK → `Zev` (`CASCADE`) | Owning ZEV community |
| `meter_id` | `CharField(100)` | Swiss metering-point identifier (e.g. `CH9876543210987000000000044440859`) |
| `secondary_meter_id` | `CharField(100)`, `unique`, `null`, blank allowed | Second 33-char VSENationalID of the same physical meter (SDAT-CH assigns one per flow direction: Bezug and Abgabe). Either ID matches on SDAT-CH import (see "Meter identity rules" below) |
| `meter_type` | `MeteringPointType` | `consumption`, `production`, or `bidirectional` |
| `is_active` | `BooleanField` (default `True`) | Soft-deactivation flag; inactive meters are not deleted |
| `building` | FK → `Building` (`RESTRICT`, `related_name="metering_points"`) | The building the meter is in (required; [SPEC-2026-10-buildings-and-sites](2026-10-buildings-and-sites.md)). `save()` falls back to the ZEV's default building when unset; `clean()` rejects a building of another ZEV |
| `location_description` | `CharField(200)` | Unit within the building: flat, floor, common areas (blank allowed) |
| `has_behind_meter_generation` | `BooleanField` (default `False`) | Generation (e.g. PV) sits behind this meter, so it records only the surplus fed in and the residual grid draw (net / surplus metering). Only allowed when `meter_type` is `bidirectional` or `production` — see below. See `SPEC-2026-behind-the-meter-generation`. |
| `created_at` | `DateTimeField` (auto) | Creation timestamp |
| `updated_at` | `DateTimeField` (auto) | Last modification timestamp |

Ordering: `["meter_id"]`.

**Design decisions:**
- Metering points have no `valid_from` / `valid_to` of their own (ADR 0001).
  Temporal ownership is modeled exclusively on `MeteringPointAssignment`.
- The formerly deprecated `MeteringPoint.participant` FK has been removed
  (ADR 0009).  Assignments are the single source of truth for ownership.

**`has_behind_meter_generation` validation:** enforced in both
`MeteringPoint.clean()` and `MeteringPointSerializer.validate()`, using the
effective `meter_type` (the incoming value, or the instance's on a partial
update). Setting it `True` while `meter_type` is `consumption` is rejected:
`400 {"has_behind_meter_generation": ["Only bidirectional or production
metering points can have generation behind the meter."]}`. A PATCH that
changes `meter_type` to `consumption` while the flag is still `True` on the
instance is rejected the same way.

### 3.1.1 Meter identity rules

Both IDs must be distinct from reserved grid meter IDs. Reset any comparison
profile before changing the internal point's ZEV or type.
See [physical ZEV reconciliation](2026-12-physical-zev-reconciliation.md).

`meter_id` and `secondary_meter_id` are each globally unique (instance-wide,
not per ZEV). Validation also rejects cross-column collisions and a secondary
ID equal to its own primary ID.

- **Normalization:** `normalize_secondary_meter_id()` in `zev.models` trims
  secondary IDs and converts absent/blank values to `NULL`. `save()`, `clean()`
  and the serializer use it; `save(update_fields=...)` normalizes secondary
  IDs only when that field is included. Primary IDs retain their existing semantics.
- **Shared validation:** `validate_meter_identities(meter_id=...,
  secondary_meter_id=..., exclude_pk=..., exclude_boundary_pk=..., grid_meter=False)` checks
  both internal columns and reserved grid IDs, excluding the edited identity. It raises field-keyed
  Django `ValidationError` without revealing the other point or its ZEV.
  `MeteringPoint.clean()` serves admin and archive `full_clean()` paths;
  `MeteringPointSerializer.validate()` serves CRUD. Per-field uniqueness
  validation remains enabled. The setup wizard service also calls `full_clean()`
  before saving each point; collisions, including duplicate IDs within the
  wizard payload, return `400 {"metering_points": {"meter_id": [...]}}` and
  roll back the whole setup, including the new owner account.
- **Lookup:** `resolve_metering_point(zev, source_id, for_update=False)` matches either column
  within the given ZEV: zero matches return `None`, one returns the point,
  several raise `AmbiguousMeterIdentity` carrying `identity` and `point_ids`.
  The SDAT importer uses `for_update=True` inside its billing transaction to
  resolve and lock current mappings before checking direction and writing.
- **Legacy inspection:** `find_ambiguous_meter_identities()` reports normalized
  identities shared by several points (`shared`) or repeated on one point
  (`redundant`), as `{identity, kind, point_ids}` sorted by identity.
  `python manage.py check_meter_identities` prints this read-only report and
  exits non-zero while collisions remain. An operator must identify and
  correct the wrong secondary ID through the API, Django admin or Django shell;
  no point or reading is deleted or reassigned automatically.
- **Migration `0047`:** trims secondary IDs, converts blanks and self-redundant
  aliases to `NULL`, and adds `metering_point_secondary_differs_from_primary`
  (`secondary IS NULL OR secondary != meter_id`). If trimming would duplicate
  secondary IDs, it aborts before changing any IDs and names the points to
  reconcile before rerunning. Cross-point primary/secondary collisions remain
  for manual reconciliation. Clearing redundant aliases preserves lookup
  through the primary; these aliases are cleared before trimmed aliases are saved.
- **Concurrency:** `MeteringPoint.save()` takes the instance-wide identity
  advisory lock (`zev.locks`, namespace 1641413), then locks the current point,
  revalidates both persisted IDs and saves in the same transaction. Partial
  saves validate only the identities actually persisted. API PATCH refreshes
  its instance and reruns dependent validation under that lock so omitted
  fields retain concurrent changes.
  Admin form POSTs and demo upserts take the identity lock before point locks.
  Setup and transfer use model saves; community restore takes the identity lock
  before its ZEV lock and validates identities after raw deserialization.
  Same-column unique constraints and the per-row inequality CHECK remain.
  Raw SQL/QuerySet updates and bulk writes bypass model validation and are
  unsupported for ordinary identity edits; migration/restore code must follow
  the explicit protocol (ADR 0042).
- **Reading history:** the read-only `history_protected` response boolean is
  annotated from billable, held and supplementary readings or a connected supplementary source on lists/details (no extra per-row query).
  The frontend disables point deletion and the type selector while it is true; the disabled
  *Delete* menu item says why (`pages.meteringPoints.deleteNeedsNoHistory`: not possible while it has
  readings or a connected energy source; `tests/metering-points-list.test.ts`).
  Model saves reject changing `zev` or `meter_type` while
  billable/held/supplementary readings or a supplementary source exists, returning field-keyed API
  `400`s. Model deletion also refuses either stream (`400` through the API).
  Admin disables those edits/deletion and removes bulk point deletion. Rehoming also refuses existing assignment history, even with a destination building. The effective building must belong to the destination ZEV on partial updates. Remove supplementary sources/data explicitly before deletion; they cannot silently cascade through point deletion. Imports
  hold point row locks until readings commit, so a concurrent configuration edit
  either precedes resolution or observes history and is refused. Delete history
  through the protected import or admin reading-deletion workflow first; soft
  deactivation and dated assignments preserve history.


### 3.1.2 Non-imported IDs

`NonImportedMeterId` (`zev`, `meter_id`, `created_at`, UUID key) lists IDs the grid
operator delivers but nobody bills, such as the virtual metering point of a vZEV.
A ZEV may record several. They are not metering points: totals include every point
(ADR 0013), so the energy would count twice.

- `meter_id` holds exactly 33 non-space characters, as in SDAT-CH. A shorter ID could never match.
- An ID is unique per ZEV. Two ZEVs may record the same one independently.
- An ID must not equal the primary or secondary ID of any metering point on the instance,
  and vice versa. `NonImportedMeterId.save()` and `validate_meter_identities()` check this
  under the meter identity lock, as do transfer and restore. Errors never name the other ZEV.
  A [grid meter](2026-12-physical-zev-reconciliation.md) may be on the list (`grid_meter=True`),
  since SDAT imports must not treat it as an internal point.
- Entries are created and deleted, never edited. In the same transaction either change matches
  unfinished SDAT deliveries containing the ID [again](2026-12-sdat-reception.md#complete-routing).
- Migration `0055` adds the empty table. Without entries nothing changes and nothing warns.

`/api/v1/zev/non-imported-meter-ids/` offers `GET`, `POST` and `DELETE` under
`BaseZevScopedPermission`, with the shared `?zev_id=` filter. Viewers read, managers write.
Participants have no access. Audit events are `non_imported_meter_id.create` and `.delete`.

`NonImportedIdsPanel` on the import history page lists, adds and removes entries.
It is a closed disclosure for writers. Viewers see it only when an ID is recorded.

### 3.2 MeteringPointType

| Value | Label | Direction inference |
|---|---|---|
| `consumption` | Consumption | Readings default to `in` |
| `production` | Production | Readings default to `out` |
| `bidirectional` | Bidirectional (Consumption + Production) | Sign of energy value determines direction: `≥ 0 → in`, `< 0 → out` |

Direction inference is applied during the import pipeline (see
`SPEC-2026-metering-import-quality`), not during management operations.

### 3.3 MeteringPointAssignment

Defined in `zev.models`. German product copy calls the dated link between a
**Teilnehmer** and a **Messpunkt** a **Zuweisung**.

| Field | Type | Description |
|---|---|---|
| `id` | `UUIDField` (PK) | Auto-generated |
| `metering_point` | FK → `MeteringPoint` (`CASCADE`) | Assigned meter |
| `participant` | FK → `Participant` (`CASCADE`) | Assigned participant |
| `valid_from` | `DateField` | Start of assignment (inclusive) |
| `valid_to` | `DateField` (nullable) | End of assignment (inclusive); `null` = open-ended |
| `allocation_mode` | `CharField(10)` choices `AllocationMode` | `personal` (default) or `community`. Does not change who holds the meter — `participant` stays the holder of record; it changes only who pays. `community` splits the meter's costs across every eligible participant by `Participant.allocation_weight` instead of billing the holder alone (`SPEC-2026-08-shared-metering-points`) |
| `created_at` | `DateTimeField` (auto) | Creation timestamp |
| `updated_at` | `DateTimeField` (auto) | Last modification timestamp |

Assignments sort by `["-valid_from", "-created_at", "id"]`. The period overview
uses this order for the first occurrence of each point in a row's gap list (§8.2).

**Database constraints:**

| Constraint | Fields | Description |
|---|---|---|
| `uniq_metering_point_assignment_start` | `metering_point`, `participant`, `valid_from` | Prevents duplicate assignment start dates per meter+participant pair |

### 3.4 Assignment validation rules

The assignment serializer calls `full_clean()` on the proposed assignment.
Single-object ORM saves also check date order and meter overlaps.

#### Rule 1 — ZEV-scope match

The participant must belong to the same ZEV as the metering point:

```
participant.zev_id == metering_point.zev_id
```

The model and API report `Participant must belong to the same ZEV as the metering point.` on `participant`.

#### Rule 2 — Date integrity

`valid_to` (when set) must be on or after `valid_from`:

```
valid_to >= valid_from
```

Model violation → `"valid_to must be on or after valid_from."`
Serializer violation → `{"valid_to": "valid_to must be on or after valid_from."}` (field-level error)

#### Rule 3 — Non-overlapping windows

A meter may have at most one assignment on any [civil date](2026-09-swiss-civil-time.md).
The overlap check excludes the current row and ignores reversed windows.
An open assignment conflicts with later assignments on the same meter.

Violation → `"A metering point can only have one active assignment at a time."`

On a partial save of the meter or either bound, validate the fields being
written together with the stored values of the omitted fields. Bulk writes
bypass the save guard. `AssignmentWindows` still rejects overlapping rows
when resolving readings (ADR 0013).

#### Rule 4 — Participant validity containment

Assignment dates must fall within the participant's own validity window:

```
valid_from >= participant.valid_from
valid_to   <= participant.valid_to  (when both are set)
```

Violations (raised as field-level errors in the serializer):
- `{"valid_from": "Assignment valid_from cannot be before the participant's valid_from ({date})."}`
- `{"valid_to": "Assignment valid_to cannot be after the participant's valid_to ({date})."}`

---

## 4. API endpoints

### 4.1 Metering points

Routed under `/api/v1/zev/metering-points/` via DRF `ModelViewSet`.

| Method | URL | Permission | Description |
|---|---|---|---|
| `GET` | `/metering-points/` | Authenticated (scoped) | List metering points |
| `POST` | `/metering-points/` | `MeteringPointPermission` | Create metering point |
| `GET` | `/metering-points/{id}/` | Authenticated (scoped) | Retrieve single metering point |
| `PUT/PATCH` | `/metering-points/{id}/` | `MeteringPointPermission` | Update metering point |
| `DELETE` | `/metering-points/{id}/` | `MeteringPointPermission` | Delete metering point |
| `POST` | `/metering-points/{id}/delete-readings/` | `IsAdmin` | Delete every reading or an inclusive civil-date range (Europe/Zurich) after request validation |

The optional `?building=<uuid>` filter narrows the list and object lookups,
including delete-readings. Omit it or pass it empty to skip filtering.
A malformed UUID returns 400 with `{"building": ["Must be a valid UUID."]}`.
A valid filter that excludes the requested object returns 404.
The shared `?zev_id=<uuid>` filter also constrains detail lookups. The inventory
action uses it on each status PATCH, including for an admin managing several ZEVs.

#### Delete readings request

`MeteringPointReadingsDeleteSerializer` validates the complete request before
any reading is counted or deleted:

| Field | Type | Required | Semantics |
|---|---|---|---|
| `delete_all` | `BooleanField` | No (default `false`) | Only a value accepted by DRF as true enables whole-meter deletion; accepted false strings such as `"false"`, `"0"`, and `"off"` use bounded deletion |
| `date_from` | `DateField` | When `delete_all=false` | Inclusive civil-date lower bound (Swiss midnight, via `period_window`) |
| `date_to` | `DateField` | When `delete_all=false` | Inclusive civil-date upper bound (to the next Swiss midnight); must be on or after `date_from` |

The range picker opens on the selected start or today's Swiss date.
Its [six shortcuts](2026-09-swiss-civil-time.md#period-defaults-and-shortcuts)
sit above the calendar at widths up to 500px. A date change never replaces
the selected endpoints.
The confirmation and bounded deletion request use the same dates.

An omitted `delete_all` value defaults to false. Missing, malformed, or
reversed date ranges and invalid boolean values return HTTP 400 with field-keyed
serializer errors and perform no writes. When `delete_all=true`, dates are
optional and all readings belonging to the selected meter are deleted. A
successful response contains `deleted_readings` (billable),
`deleted_quarantined_readings` (held), and `deleted_count` (a compatibility alias
of `deleted_readings`). Both streams use the same date window. The audit event
stores both counts, the normalized boolean and ISO date strings (or null dates
for an all-reading deletion). The confirmation names both streams; the success
message reports their separate counts. Held-only deletion does not flag invoices.
Successful deletion invalidates metering and invoice queries, including period
and readiness state, before any community-specific UI update. An obsolete
account/session response does not update the new session's cache.

### 4.2 Metering point assignments

Routed under `/api/v1/zev/metering-point-assignments/` via DRF `ModelViewSet`.

| Method | URL | Permission | Description |
|---|---|---|---|
| `GET` | `/metering-point-assignments/` | Authenticated (scoped) | List assignments (filterable, see §4.3) |
| `POST` | `/metering-point-assignments/` | `MeteringPointAssignmentPermission` | Create assignment (validated per §3.4) |
| `GET` | `/metering-point-assignments/{id}/` | Authenticated (scoped) | Retrieve single assignment |
| `PUT/PATCH` | `/metering-point-assignments/{id}/` | `MeteringPointAssignmentPermission` | Update assignment (re-validated per §3.4) |
| `DELETE` | `/metering-point-assignments/{id}/` | `MeteringPointAssignmentPermission` | Delete assignment |

### 4.3 Assignment filtering

The optional `?metering_point=<uuid>` filter narrows the list and object lookups
to one meter. Omit it or pass it empty to skip filtering. A malformed UUID returns
400 with `{"metering_point": ["Must be a valid UUID."]}`. A valid filter that excludes
the requested object returns 404.

### 4.4 Participant serializer enrichment

The `ParticipantSerializer` exposes computed metering-point data:

| Field | Type | Source |
|---|---|---|
| `metering_points` | `MeteringPointSerializer[]` | All distinct metering points linked via any assignment |
| `has_metering_point_assignment` | `boolean` | `True` if participant has any assignment records |

---

## 5. Actors, permissions, and ZEV scope

### 5.1 Permission classes

Both permission classes inherit from `BaseZevScopedPermission`, which resolves
the ZEV from the object (via `_get_zev()`) and enforces owner matching.

| Class | View-level (list/create) | Object-level (read/write) | Participant safe methods |
|---|---|---|---|
| `MeteringPointPermission` | Admin or ZEV owner | Admin, or owner of meter's ZEV | **Yes** — participants may read |
| `MeteringPointAssignmentPermission` | Admin or ZEV owner | Admin, or owner of assignment's ZEV | **No** |

**ZEV resolution chain** in `_get_zev()`:

| Object type | Resolution |
|---|---|
| `MeteringPoint` | `obj.zev` |
| `MeteringPointAssignment` | `obj.metering_point.zev` |

### 5.2 Queryset scoping

| ViewSet | `admin` | manager / viewer grant (#761) | participant link |
|---|---|---|---|
| `MeteringPointViewSet` | All metering points | Meters of the ZEVs held (writes: managed ZEVs only) | Meters linked via `assignments__participant__user = user` on a current participant row (read-only) |
| `MeteringPointAssignmentViewSet` | All assignments | Assignments of the ZEVs held (writes: managed ZEVs only) | `participant__user = user` on a current row (read-only, but blocked at view-level permission) |

The `MeteringPointAssignmentViewSet` queryset uses `select_related("metering_point", "metering_point__zev", "participant")` to minimize N+1 queries.

### 5.3 Permission summary matrix

| Action | `admin` | `zev_owner` (own ZEV) | `participant` |
|---|---|---|---|
| List metering points | All | Own ZEV | Own assigned meters (read-only) |
| Create metering point | Yes | Yes | No (403) |
| Update metering point | Yes | Yes (own ZEV) | No (403) |
| Delete metering point | Yes | Yes (own ZEV) | No (403) |
| List assignments | All | Own ZEV | Blocked (403 at view level) |
| Create assignment | Yes | Yes | No (403) |
| Update assignment | Yes | Yes (own ZEV) | No (403) |
| Delete assignment | Yes | Yes (own ZEV) | No (403) |

---

## 6. Serialization

### 6.1 MeteringPointSerializer

| Fields | Mode | Notes |
|---|---|---|
| All model fields | Read/write | `fields = "__all__"` |
| `id`, `created_at`, `updated_at` | Read-only | Auto-generated |
| `secondary_meter_id` | Read/write, optional | Blank/`null` normalized to `NULL`; cross-column collisions and self-redundancy rejected via `validate_meter_identities()` with field-keyed 400s (see §3.1.1) |
| `building` | Read/write, optional | `PrimaryKeyRelatedField`; `validate()` rejects a building of another ZEV and, on create without one, uses the ZEV's only building (several buildings: `"Choose the building of this metering point."`; none: the default building is created) |
| `building_name` | Read-only | `building.name` |

### 6.2 MeteringPointAssignmentSerializer

| Fields | Mode | Notes |
|---|---|---|
| All model fields | Read/write | `fields = "__all__"` |
| `id`, `created_at`, `updated_at` | Read-only | Auto-generated |
| `participant_anonymized_at` | Read-only | Nullable `participant.anonymized_at` |

The assignment API locks both holders in primary-key order, then locks and
reloads the assignment. A concurrent move or removal returns 400. It refuses
creation, reassignment, edits or deletion involving an anonymised membership
(400). The form omits these participants and the meter row hides assignment
edit and removal controls. A participant with any assignment cannot be deleted
via the participant API. [Anonymisation](2026-12-participant-retention.md)
preserves assignment windows and readings. The meter menu and Django admin
disable deletion for a meter with an archived assignment. On instance or bulk
meter deletion, `protect_archived_assignments` locks holders in primary-key
order before their assignments, matching the assignment API. It refuses the
cascade if the holder set changed while waiting or any holder is archived
(API 400), even without readings.
Community restore already cleared assignments, so it needs no additional row
locks. Whole-community purge still cascades from the ZEV.

The serializer's `validate()` method enforces all four assignment validation
rules from §3.4. This runs on both create and update, resolving fields from the
incoming data or falling back to the existing instance values.

### 6.3 Frontend types

```typescript
interface MeteringPoint {
  id: string
  zev: string
  meter_id: string
  meter_type: 'consumption' | 'production' | 'bidirectional'
  is_active: boolean
  location_description?: string
  building: string       // Building id (MeteringPointInput: optional)
  building_name: string  // read-only
}

interface MeteringPointAssignment {
  id: string
  metering_point: string
  participant: string
  participant_anonymized_at?: string | null
  valid_from: string
  valid_to?: string | null
  created_at: string
  updated_at: string
  allocation_mode: 'personal' | 'community'
}
```

---

## 7. Soft deactivation

Metering points use the `is_active` boolean flag instead of hard deletion when
operational history must be preserved:

- Setting `is_active = False` marks a meter as deactivated.
- Deactivated meters remain visible in list views and are queryable.
- Historical readings, assignments, and invoice references remain intact.
- Deactivation does **not** affect energy allocation (`SPEC-2026-tariffs-billing`,
  ADR 0013): a deactivated meter's readings are still attributed to their
  assignment holder and still feed the physical community pool.
- Deactivation does **not** affect billing either, as of #408. `is_active` is
  a present-state boolean and the billing engine reasons per billed month, so
  consulting it let a deactivation today rewrite what a past period cost.
  See `SPEC-2026-tariffs-billing` §4.6.5.
- Inactive points appear grey in the inventory. Live snapshots and
  production forecasts exclude them.
- **To stop billing a meter, close its assignment** (`valid_to`) rather than
  deactivating it. That is the field that carries a date, so the fee stops from
  the right month onward instead of retroactively for every period ever
  invoiced. Deactivating a meter whose assignment still runs leaves it billable.
- Hard deletion (`DELETE`) is allowed but cascades to readings and assignments.

Managers may delete a populated point, including its readings and assignments;
the separate `delete-readings` operation is admin-only. Point and assignment
deletion currently have no issued-invoice or locked-period guard. Stored invoices
remain, but deleting source history can affect future recalculation. Assignment
removal confirms the participant, point identifier and validity dates, and advises
setting an end date to retain the relationship instead.

**Guidance:** prefer soft deactivation when a meter has historical readings or
invoices.  Use hard deletion only for meters created in error with no data.

### 7.1 Filtered inventory actions (#626)

Both actions require visible rows and write access to the selected ZEV.
Admins retain access in disabled communities. Viewers and participants
have neither action. Changing account, ZEV or write access clears selection,
pending confirmations and failure details.

**Selection.** Managers and admins enter selection mode with **Select** in the
toolbar’s **…** menu. Focus moves to select all, and back to the menu on Cancel or Escape.
A checkbox appears before each meter type icon, with the meter ID in its accessible
name. The row also toggles selection, excluding controls and text selection.
Cancel or Escape clears the selection and exits. A successful batch exits too.
Select all covers
visible rows across buildings, shows a mixed state for partial selection
and announces the count. Sorting preserves selection. Hidden rows lose it.
Offer activation for inactive selections and deactivation for active ones.
Confirm the number that would change. Cancelling that confirmation preserves selection. Reject
changed, hidden or deselected targets before dispatch, including after an
offline pause. There is no bulk delete.

**Status updates.** Disable inventory controls during the batch. Send at
most one sequential `PATCH /api/v1/zev/metering-points/{id}/?zev_id={zevId}`
per affected UUID, with only `is_active` (boolean). A 401 refreshes credentials
for later requests without replaying the failed request. Scope loss stops
unsent requests. A request in progress can still finish in its original ZEV.
Continue after individual failures and invalidate the original ZEV’s point
list once under the session guard in §8.2. Report results only in the
original scope. Show the success count, failed IDs and reasons. Keep only
visible failures selected for retry.

**Export CSV.** Download `metering-points-YYYY-MM-DD.csv` (Swiss date) with
every visible row in display order regardless of selection. Use UTF-8 with
a BOM, commas, CRLF and this header.

```csv
meter_id,type,active,location,current_holder,valid_from,valid_to,allocation_mode
```

Use the primary ID, meter type, lowercase boolean and location description.
Choose today's latest-starting assignment (inclusive dates, Europe/Zurich).
Use the person or organisation name from this ZEV, configured short dates
and `personal` or `community`. Leave missing values blank, including the last
four fields without a current holder. Disable export while required data
loads or after a failed list, assignment, required name or settings refresh,
even with cached data. Offer retry on failure.

Double quotes within fields and quote fields containing quotes, commas,
semicolons or line breaks. Prefix formula-like values (including hidden or
full-width operators) and leading tabs or line breaks with an apostrophe.
This precaution targets initial import. Spreadsheet re-saves can remove it.

---

## 8. Downstream integration
### 8.1 Billing engine

A single assignment must overlap the period and match any requested holder
and allocation mode. Billing checks the assignment again on each reading's
Swiss civil date (ADRs 0013 and 0026). A transfer splits readings between
holders, and a change of mode switches between personal and community billing.

Readings in a gap contribute to the ZEV pool only. They are excluded from
individual bills, PDF statistics, annual statements and participant dashboards.
`AssignmentWindows` raises `OverlappingAssignmentWindowsError` if multiple
assignments cover the same meter on the same day.

### 8.2 Period overview

The invoice period-overview endpoint (see `SPEC-2026-invoice-lifecycle-comms`)
checks each distinct metering point once per participant. It combines that
holder's assignment windows within the period and skips days between them.
A row without assigned meters has zero expected meter-days and an empty gap list.

MeteringPointsPage mounts its management queries only after ScopeGuard resolves
usable community scope; they are also disabled without a selection. Initial
list failures offer retry. Failed list or scope refreshes keep cached content,
filters and dialogs mounted with a warning. Participant meter lists use the
selected membership's ID and name; health checks cover all accessible meters.

The assignment dialog lists only non-anonymized participants in the
selected community. A paused lookup shows an offline notice. Failed
lookups offer retry and retain cached options. An empty result links to
Participants. An offline submit keeps the draft open without queuing a
write. Save errors stay in the dialog.

When a proposed period overlaps an editable open-ended assignment, the
warning offers to edit it. The discard guard protects a dirty draft. The
dialog checks the cached assignment's ID, update timestamp and anonymization
status before switching and again on submit. A stale version keeps the
draft open. Switching focuses the end date without saving. During a save
the dialog disables editing and dismissal. Edits PATCH only changed fields.
The response updates the community assignment cache before refetching so
the next assignment can start the day after the saved end date.

Write controls and mutation dispatch require management access and an active
community; admins may write to disabled communities. Account, community or
effective write-access changes reset create/edit, assignment and deletion
dialogs. Losing admin access also closes reading deletion. Meter submissions
retain the draft's original ZEV and reject a selection mismatch. All
metering mutations carry the submitting `scope` in their variables and use it
for dispatch-time write guards, mutation context and error notifications.
An offline queued write cannot dispatch after scope replacement, even if the
same mutation observer stays mounted and receives new options. Writes already
sent may complete on the server. Successful metering writes invalidate the
submitting community's affected keys and shared assignment/reading keys even
after a community or capability remount; local dialogs and notifications require
a current write scope (`useWriteScope`), revoked on account/community/capability
changes or unmount. AuthProvider clears the mutation cache at account/session
boundaries; completions whose mutation context is no longer in that cache skip invalidation, protecting the
new session while allowing ordinary page navigation to refresh the original data.
`frontend/tests/metering-draft-scope.test.ts` covers offline resume and delayed
failures on an observer that stays mounted through a community switch, in
addition to page remount and cache-invalidation cases.

### 8.3 Data quality

The data-quality-status endpoint (see `SPEC-2026-metering-import-quality`)
resolves current participant assignment to display participant names alongside
gap detection results.

The metering-point health indicators query the 30 complete Swiss days
ending yesterday (`getMeteringPointHealthWindow`). Today's readings arrive with
the next import, so ending today would flag every meter with a one-day gap.
Management views wait for a selected community and send its `zev_id`;
participant views leave scoping to the endpoint.

### 8.4 Import pipeline

The CSV and SDAT-CH importers look up metering points by `meter_id` within the
user's accessible ZEV scope.  The `meter_type` determines default reading
direction when no explicit direction column is present.

---

### 8.5 Participants page deep links (`?focus=`)

Readiness/attention links for participant-validity warnings open the
participants page with `?focus=<participant id>&field=valid_to`. The page
consumes the parameters once: it clears the search and selects the
Ended tab for an ended participation, otherwise the default tab, opens the
edit modal with the validity focused, scrolls the participant row into view
and flashes it (`.participant-row-focus`, a CSS-only highlight), then drops the parameters from the URL so a later
refresh or another deep link re-triggers cleanly. URL consumption and the
scroll/flash lifecycle are separate effects, so removing the parameters
never cancels the highlight timers. Edit-intent links wait for community loading
to resolve before consumption; writable users get the edit modal and read-only
users get the highlight alone. Rows marked **Archived** only receive the highlight.

The participant form blocks submission when **Valid To** precedes **Valid From**.
It focuses **Valid To** and shows one translated inline error there. Changing
either date rechecks the range after submission.

Participant forms and confirmations for **Delete** or **Remove contact details**
reset on account, selected community or effective write-capability changes,
including a switch between two writable communities. Deferred delete callbacks
check their original scope against the current scope before dispatch. Successful
participant writes invalidate related participant, People and access, building,
community, metering, billing and outbox queries for the affected community and
shared views. Deletion and anonymisation also invalidate meter lists, charge
lists, My Documents and all meter assignments. Anonymisation additionally
invalidates accounts, supplementary sources and audit events. Active queries refetch, including an in-flight first read that
started before the write succeeded.
Only completions in the submitting auth session invalidate queries. A community
switch still allows the original data to refresh. Dialogs and notifications also
require the original write scope.
Create/update failures also notify only in their submitting scope. All participant
write mutations recheck current scope immediately before API dispatch; retained
submit callbacks are inert after a scope change. Send/copy/revoke onboarding
operations refresh only the submitting scope's participant list on success,
leaving open histories untouched. Notices appear only in that scope. Existing
onboarding notices clear on account, community or effective write-access changes.
Participants uses ScopeGuard beneath its header; its main query waits for a
matching selected community record, and its management filter never treats a
missing selection as all communities. Covered by
`frontend/tests/participant-write-scope.test.ts` and `frontend/tests/write-invalidation.test.ts`.

### 8.6 Participant allocation-weight display

The participant list (`ParticipantCardsSection.tsx`) shows today's allocation-weight
share among current members. Ended and upcoming memberships show `–` over
their configured weight. See
[shared metering points §8.2](2026-08-shared-metering-points.md#82-participants)
for eligibility, filtering, formatting and billing rules.

### 8.7 Participant data ZIP

The [operator export](2026-12-participant-data-export.md) includes assignment
history and readings within personal assignment and membership dates.
Archived memberships retain that history but cannot be exported individually.

### 8.8 Search and empty lists

The participant list follows the [management list rules](2026-04-frontend-management-page-design.md#41-shared-components).
**Retry** appears in the open form. Refresh updates untouched fields and
rechecks submitted errors. If a later page returns 404, the client restarts
pagination once with the same `zev_id`. Confirmed deletions and anonymisations immediately remove
the cached row. A missing or archived row closes its editor and account-link
dialog. The latter also closes when its admin scope ends.

`createSearch` matches every term as a substring of one scoped record, in any
order across fields. `normalizeSearch` folds case and accents, trims and
collapses whitespace. An empty normalized query applies no search filter.
Accounts, the platform's invoice list and the template field reference match
the same way.

- **Participants** search display name, email, formatted address and any
  meter label shown below the name. As in Billing, identify repeated parties
  before filtering, across the selected community. Show the trimmed location
  (fallback meter ID) only for a repeated party's entry with exactly one
  distinct meter across all assignment dates. Counts use the selected tab
  as the total. When only other tabs have matches,
  the shortcut keeps the query and prefers **Current & upcoming** over
  **Ended** if both have matches. Reset clears the query and selects
  **Current & upcoming**, or **Ended** if all participations have ended.
- **Metering points** search primary and secondary meter IDs, location,
  building name and names on all available assignments. Counts use the
  scoped inventory as the total. When filters hide all search matches, the
  shortcut removes `view`, `type` and `building`. Reset also removes `search`.
  Both preserve `sort`, unrelated parameters and the hash.

While search is available, `FilterSummary` keeps a status region mounted.
It reports the count, including zero, for participant searches and active
meter filters. `NoMatches` provides the reset when no rows match. Reset and
recovery return focus to search.

Empty inventories omit search and reserve creation guidance and actions for
writers. The empty participant list links to metering points. Both the empty
list and participant toolbar offer [CSV import](2026-03-community-and-access.md#821-participant-csv-import)
to writers in an enabled community. Unfiltered
meter lists keep empty building headers. Without groups, writers can create
a meter, add a building or open Participants. A filtered bookmark with no
meters offers only **Clear filters** and focuses the main content on reset.

### 8.9 Participant history

Each row, including an archived participation, expands independently to load
[assignments and issued contracts](2026-03-community-and-access.md#83-participant-actions).
Participants use `RowExpansionButton` (`aria-expanded`
and `aria-controls` for the open cell). Clicking the row also toggles it,
except on controls, menu actions or text selection. The open row is tinted.
Switching account, community or write access closes all rows.

**Meter assignments** uses the same `MeterAssignmentDetails` as the earlier
assignments pane on Metering Points. Participant rows show upcoming, ended
and community badges beside the meter and dates below. Ended windows explain that meter details are current. Each ID
opens `/metering/points?search=<encoded meter ID>`. **Issued contracts** lets
the user download or retry a specific version.

Successful issuance cancels any pending history read before refreshing that
participation. An initial load failure offers Retry. A failed refresh keeps
the previous result with a warning unless a 401, 403 or 404 clears it.

## 9. Observability, auditability, and security

- **Timestamps:** `created_at` and `updated_at` on both models provide
  modification history.
- **Role enforcement:** queryset scoping is the server-side source of truth;
  frontend route guards are UX-only.
- **Cross-ZEV isolation:** assignment validation rejects cross-ZEV
  participant-to-meter links at both model and serializer levels.
- **Cascade behavior:** `MeteringPoint` deletion cascades to readings and
  assignments.  `MeteringPointAssignment` deletion cascades from both the
  metering point and the participant side.

---

## 10. Rollout and rollback

- Tightened validations should be rolled out with compatibility checks for
  existing data.
- Rollback must not orphan participant links or invalidate historical invoice
  references.
- Recovery path must include data-fix guidance for invalid assignment windows.
- The migration that removed the deprecated `MeteringPoint.participant` FK
  backfilled missing assignments from legacy data before dropping the column
  (ADR 0009).

---

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Overlapping assignment windows causing double-counting in billing | High | Assignment validation on full and partial saves, plus a runtime check for existing overlaps (§3.4 rule 3) |
| Ambiguous meter identity silently misrouting import data to the wrong point | High | Cross-column validation in model `clean()` + serializer `validate()` (§3.1.1); `AmbiguousMeterIdentity` refusal in `resolve_metering_point()` as importer defense-in-depth; `check_meter_identities` surfacing legacy state |
| Cross-ZEV assignment or data exposure | High | ZEV-scope checks in permissions + queryset scoping + serializer validation (§3.4 rule 1) |
| Hard-deleting meters breaks historical billing/import traceability | High | Soft-deactivation via `is_active` flag; CASCADE only on explicit delete (§7) |
| Assignment dates outside participant validity window | Medium | Containment check in serializer `validate()` (§3.4 rule 4) |
| Meter type mismatch causing wrong direction inference on import | Medium | Explicit `meter_type` validation on create/update; import pipeline uses inferenced direction (§3.2) |

---

## 12. Test plan

### Backend

Tests are distributed across `metering/tests.py` and the invoice test suite.

| Area | Validated |
|---|---|
| Queryset scoping | Admin sees all; owner sees own ZEV; participant sees assigned meters (read-only) |
| Meter identity | `zev/test_meter_identity.py` (39 methods): primary/secondary collisions in every direction fail with field-keyed 400s on create and update (never 500s); blank/`null`/whitespace aliases, unchanged updates and valid distinct aliases succeed; cross-ZEV collisions rejected without leaking the other tenant; `full_clean`/`save` normalization pinned at model level; `resolve_metering_point` matches either identity, is ZEV-scoped, returns `None` for unknown IDs and raises `AmbiguousMeterIdentity` on legacy ambiguity; `find_ambiguous_meter_identities` + `check_meter_identities` surface direct-DB ambiguity read-only; viewer/participant write refusal and disabled-ZEV rules intact |
| Meter identity migration | `zev/test_meter_identity_migration.py` (2 methods): trimmed-secondary collisions abort without changing IDs; blanks and self-redundancy normalize, while cross-point collisions remain for reconciliation |
| Assignment validation | Overlap rejection, ZEV scope, participant containment, date order on full and partial saves |
| Participant form | `participant-form-mapping.test.ts` covers same-day, open and reversed dates. `participant-form-modal-focus.test.ts` checks the inline error and blocked submission |
| Date filters | `zev/test_validity_queries.py` checks that `active_on` and `active_during` keep the selected ZEV or meter, include boundary days and exclude reversed windows |
| CRUD operations | Create/update/delete for metering points and assignments with permission checks |
| Reading deletion | `MeteringPointReadingsDeletionTests` (11 methods): admin whole-meter and inclusive-range deletion; false JSON/form values and omission remain bounded; invalid booleans and invalid/incomplete/reversed ranges return 400 without writes; owners are denied; held-only/mixed deletion response and audit counts match both streams |
| Soft deactivation | `is_active = False` preserves history; meter remains queryable |
| Inventory status | `zev/test_meter_inventory.py` (3 methods) covers viewer, participant and mixed-grant refusal, a mismatched ZEV even for admins, disabled communities and preserving assignments |
| Billing integration | Engine resolves assignments for period; only overlapping assignments contribute readings |
| Period overview | Assignment-aware gap detection and period-active members with no assigned meters |

Test commands:
```
python -m pytest -q
```

### Frontend

- Inventory actions (#626) are covered by `metering-point-inventory.test.ts`,
  `metering-point-csv.test.ts`, `api-zev.test.ts` and `screenshots/metering-points.spec.ts`.
- `frontend/tests/participant-history.test.ts` covers disclosure, meter links,
  exact downloads, retry and access loss. `participant-write-scope.test.ts`
  covers issuance during a pending read, discarding an [ElCom contract
  preview](2026-12-elcom-advisory.md) on community switch and onboarding. The browser check in
  `frontend/screenshots/layout-overflow.spec.ts` covers keyboard focus and long labels.
- Form validation and error rendering for metering-point create/edit
- Secondary meter ID editing in the existing form (`MeteringPointFormModal`):
  blank clears the alias (payload normalizes to `null`, mirroring
  `normalize_secondary_meter_id`), server collisions surface as field errors
  under the field (`meteringPointFieldErrors` reads the field-keyed 400s;
  editing clears them, scope switches remount the page so they never leak;
  delayed save results cannot close a newer form or attach errors to it),
  and the set alias shows on the meter card and matches search. Covered by
  `frontend/tests/metering-point-secondary-id.test.ts` and
  `frontend/tests/metering-draft-scope.test.ts`.
- Assignment date-range picker with overlap/containment feedback
- The Needs attention count includes missing assignments and incomplete/no data,
  not only severe errors; its presentation follows SPEC-2026-08 §15.
- Metering point lists support status, attention, search, type and building filters, with sort
  and filters stored in the URL, including same-page navigation. Search recovery (§8.8)
  is covered by `search.test.ts`, `metering-draft-scope.test.ts`,
  `participant-write-scope.test.ts` and `page-anatomy.spec.ts`.
  Clickable Meter, Assignment and Last reading
  headings share the menu's `sort` parameter: `meter_id`, `location`, `holder`, `last_reading`,
  or a `-` prefix to reverse direction. Without a valid explicit `sort`, rows use
  ascending meter-ID order but headers have no arrow or `aria-sort`. The first header
  click selects ascending order; later clicks reverse it. Explicit `sort=meter_id`
  stays in the URL so its selected header survives reloads. ID/name collation follows the UI language with numeric
  IDs ordered naturally. Holder uses the latest-starting current assignment's raw name.
  Unavailable names/locations sort last; oldest-reading order still starts with never-reported
  meters. Groups retain building identity and sorted rows within them. Single-row groups have
  plain headers; phone headings remain visible. The menu hides when fewer than two filtered
  rows remain. Covered by `metering-points-list.test.ts` and `screenshots/table-sorting.spec.ts`.
- Attention covers active inventory with confirmed missing/incomplete data or readings without a
  current assignment. Unavailable quality/assignment responses are not confirmed problems; cached
  results remain usable and failed requests offer retry. Inactive points can remain billable through
  dated assignments.
- Each meter occupies one row. **Last reading** and **First reading** show date
  and time or a dash. **Data quality** shows the status and, above zero, the
  ungrouped reading count.
  Data issues use the same attention predicate as the filter. Missing current
  assignments appear in **Assignment**. Healthy, unknown-only and inactive
  points have no warning. Inactive meters retain a grey row, a neutral
  **Inactive** badge and their actions. Only management readers, including
  viewers, get quality links. Participants see
  neither assignment column. They can open the chart.
- **Assignment** and **Validity** align current then upcoming assignments,
  newest start first per state. A single ended assignment follows in muted
  text with its full date range and its own menu for writers. With two or
  more ended assignments, **History (count)** opens `MeteringAssignmentHistory`
  in a shared `DetailPane` for the visible `?history=<metering point UUID>`.
  An edit or removal leaving fewer than two closes the pane and clears
  the history parameter. A meter hidden by the current filter shows no pane
  but keeps the parameter, so a linked attention view still opens it when the
  quality response arrives. Changing a filter or entering selection mode clears it.
  The pane filters already loaded ended assignments, newest start first.
  Each search term must match part of the name (case and accent insensitive)
  or of any year in the inclusive period, so `202` already narrows the list.
  Browser Back, Close and Escape in the pane return to the list. With text in
  the search field, the first Escape clears it.
- Writers use the point menu to edit a meter or assign a participant. An
  active meter without current or upcoming assignments also offers assignment
  inline once assignment data is available. The menu targets a single current
  assignment for edit and removal. Multiple current assignments and upcoming
  assignments have individual actions, as do ended entries in the pane.
  Each uses the same assignment form and removal confirmation. Anonymised
  assignments have no actions. Viewers can search history without editing.
  The building header retains its named edit button and offers **Delete
  building** when empty. See the [icon contract](2026-04-frontend-management-page-design.md#43-icon-contract).
- `metering-points-list.test.ts` covers reading columns, the inline previous
  holder's menu, search across 20 past assignments and read-only access.
  `metering-draft-scope.test.ts` covers failed removal, the return to one
  inline assignment on retry and a linked history awaiting quality data.
  `metering-point-inventory.test.ts` covers selection mode and batch guards.
  See also the `04c-metering-point-inactive` guide capture.
- Building headings use the name and metadata without a decorative icon.
  `MeteringPointTypeLegend` below the last sheet names just the displayed
  meter types and adds the warning triangle for **Needs attention** when
  the list contains an `IssueText`. This key
  explains the symbol. The filter count retains its own predicate above.
- Buildings group the list; see [building operations](2026-10-buildings-and-sites.md).
- See [UI interaction and accessibility](2026-08-ui-redesign-pdf-style.md#154-pages) for list
  presentation and verification.
- German terminology uses Messpunkt / Messpunkt-ID for the logical object and import identifier,
  Zuweisung for its dated participant relationship, and Zähler for physical hardware, including
  behind-the-meter generation. The input identifier follows the data source; a device serial number
  is not rejected by validation.
- Build and type checks: `npm run build`

### Manual verification

- Create/modify/deactivate meters across role boundaries and verify access
  control.
- Update assignment windows mid-period (close old assignment `valid_to`, create
  new with `valid_from`) and verify no gap/overlap regression.
- Attempt cross-ZEV assignment and verify rejection.
- Confirm billing and quality views behave correctly after metering-point
  lifecycle changes.

---

## 13. Acceptance criteria

- [x] Metering-point CRUD is fully ZEV-scope-safe: platform `admin`, plus per-ZEV managers through their grants (§5; the `zev_owner` platform role was replaced by per-ZEV access in #761/ADR 0027)
- [x] Participants can read their assigned metering points but cannot mutate (§5.3)
- [x] Assignment overlap is rejected by model validation (`clean()` and `save()`) and serializer validation (§3.4 rule 3)
- [x] Cross-ZEV participant-to-meter assignment is rejected (§3.4 rule 1)
- [x] Assignment dates must fall within participant validity window (§3.4 rule 4)
- [x] Soft deactivation preserves historical readings, assignments, and invoice references (§7)
- [x] Assignment queryset supports filtering by `metering_point` parameter (§4.3)
- [x] Participant serializer exposes nested metering points and assignment flag (§4.4)
- [x] Billing engine and period overview correctly resolve assignment windows (§8)

## Supplementary energy data (2026-10)

A metering point with `has_behind_meter_generation` can have one energy data source connected by the
participant who personally holds it ([2026-10-supplementary-energy-data.md](2026-10-supplementary-energy-data.md)). `MeteringPointSerializer` gains the read-only
`supplementary_source_status` (`pending | ok | error | reconnect_required | disabled`, or `null`):
`null` while the feature flag is off, without a source, and for anyone who could not read the
source themselves. Clearing the flag is refused while a source exists. The community's sources are managed in
[ZEV settings → Energy data](2026-10-supplementary-energy-data.md#72-owner-the-energy-data-tab).
An existing source or readings prevent ordinary metering point deletion.
