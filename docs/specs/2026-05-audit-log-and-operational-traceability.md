<!-- markdownlint-disable MD060 -->

# Feature Spec: Audit log and operational traceability

- Spec ID: SPEC-2026-audit-log-traceability
- Status: Approved
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-05-08
- Target Release: Ongoing
- Related Issues: n/a
- Related ADRs: 0008, 0010
- Impacted Areas: backend, frontend, async jobs, docs

---

## 1. Problem and outcome

openZEV currently provides domain-specific operational logs for metering imports
and invoice email delivery, but it does not provide a single cross-cutting audit
stream for privileged, billing-relevant, or destructive actions. This creates a
gap for operational investigations, incident analysis, and finance-sensitive
change traceability.

**Outcome:** openZEV gains a centralized append-only audit event stream for
high-risk write workflows. Admins can search all events; managers and viewers
can inspect and search events scoped to their communities, and the system records
who performed an action, which tenant it affected, whether it succeeded, and
which business fields changed.

This spec defines Audit Log v1 as a backend-first feature with a minimal admin
UI. It is sufficient to implement the first production-ready audit subsystem
without introducing a full compliance ledger or low-value read-access logging.

---

## 2. Scope

[SDAT reception](2026-12-sdat-reception.md) records `sdat.*` events. Operator provisioning
uses the metering category and management-command source. Intake, mapping, transport and
consumption use the import category. Central receipt and route events are platform-only.
Tenant events identify the scoped web session or delivery. No filenames, XML, global hashes,
credentials, external meter identifiers or foreign block positions are included. Mapping
confirmation records the local proposal and point UUIDs. A central retry records the
management-command source on the new queued event.

### In scope

| Area | Details |
|---|---|
| Central audit stream | New `AuditEvent` model storing immutable business audit records |
| Request attribution | Request ID, actor, IP, user agent, source, role snapshot |
| Tenant scoping | Audit events linked to a ZEV when the affected object is tenant-scoped |
| Diff capture | Whitelisted before/after field diffs for audited models |
| Workflow coverage | Auth, governance, participant, metering, tariff, invoice, import, and template write workflows |
| Async outcomes | Audit records emitted from Celery tasks for email/import results and failures |
| Audit API | Filtered list, detail and bounded JSON export for admins and community readers |
| Frontend audit UI | Admin and community audit logs with filters, event details and JSON download |
| Redaction policy | Explicit exclusion and masking rules for secrets and sensitive payloads |
| Rollout phases | Incremental implementation slices starting with backend foundation and invoice/governance coverage |

### Out of scope

- Read-access auditing for normal page/API views
- Full immutable compliance ledger semantics for every model save
- SIEM, webhooks and continuous export integrations
- Auditing raw uploaded file contents, rendered PDFs, or full email bodies
- Historical backfill of pre-feature changes

---

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Read all audit events, filter globally, inspect security and tenant events |
| Manager or viewer community access | Read only audit events in communities returned by `zev.access.viewable_zev_ids(user)` |
| Participant link alone | No audit-log access |
| `guest` | No audit-log access |
| Celery/system | May emit audit events with `actor_user = null` and `source = system` or `source = celery` |

### Backend permission model

Audit endpoints are served under a new `audit` app.

| Endpoint area | Permission |
|---|---|
| `GET /api/v1/audit/events/` | `CanViewAuditEvents`: authenticated admin or account with manager/viewer community access; non-admin queryset limited to `viewable_zev_ids` |
| `GET /api/v1/audit/events/export/` | Same permission and queryset as list. Non-admins must specify one community. |
| `GET /api/v1/audit/events/{id}/` | Same as list; object-level ZEV scope enforced |
| Audit creation | Internal only via service layer; no public POST endpoint |

### Frontend route protection

| Route | Guard |
|---|---|
| `/admin/audit` (`/admin/audit-logs` redirects) | `['admin']` |
| `/zev-settings/audit` (`/audit-logs` redirects) | `ZEV_SCOPE` (`admin`, `manager`, `viewer` shell roles), guarded on the parent settings hub |

The same read-only audit view (`AuditLogsPage({ scope })`) is rendered in two
hub tabs:

- admin scope as the Audit log tab of the admin Overview hub
  (`AdminOverviewHubPage tab="audit"`), with global visibility and search
  enabled,
- owner scope as the Audit log tab of the ZEV settings hub
  (`ZevSettingsPage tab="audit"`), with ZEV-scoped visibility and search
  enabled for accounts with community audit read access. The component accepts
  `embedded` to drop its standalone page header when mounted inside a tab;
  scopes never merge. Owner scope is locked
  to the global ZEV selection. Switching it clears draft/applied search, resets
  pagination and closes the event pane; no event request runs while the managed
  selection is loading, empty or lacks management-view access.

### ZEV resolution rules

The audit service resolves `zev` in this priority order:

1. Explicit `zev` argument passed by the caller.
2. Direct field on the target object (`obj.zev`).
3. Derived from related object graphs, including:
   - `Participant.zev`
   - `MeteringPoint.zev`
   - `MeteringPointAssignment.metering_point.zev`
   - `Invoice.zev`
   - `Tariff.zev`
4. `null` for global/system/auth events that are not tenant-specific.

---

## 4. Data model

### 4.1 AuditEvent

**Model:** `audit.models.AuditEvent`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | auto | Primary key |
| `created_at` | `DateTimeField` | auto_now_add | Indexed |
| `actor_user` | `ForeignKey(User)` nullable | `null` | `SET_NULL`; for authenticated human actor when available |
| `actor_role_snapshot` | `CharField(20)` | `""` | Role value at time of action; not derived dynamically |
| `actor_display` | `CharField(255)` | `""` | Username or human-readable label persisted for history |
| `zev` | `ForeignKey(Zev)` nullable | `null` | `SET_NULL`; indexed |
| `action_category` | `CharField(40)` | required | Indexed; enum-like values listed in §4.2 |
| `action_type` | `CharField(80)` | required | Indexed; machine-readable action name |
| `target_type` | `CharField(120)` | required | Django-style label such as `invoices.Invoice` |
| `target_id` | `CharField(64)` | `""` | Stringified PK for heterogeneous model support |
| `target_display` | `CharField(255)` | `""` | Human-readable object label snapshot |
| `status` | `CharField(20)` | `success` | `success`, `failed`, `denied`, `queued`, `started` |
| `request_id` | `CharField(64)` nullable | `null` | Correlates all events in one request/job |
| `correlation_id` | `CharField(64)` nullable | `null` | Optional cross-request correlation for async follow-up |
| `source` | `CharField(20)` | `api` | `api`, `api_key`, `invoice_link`, `onboarding_link`, `celery`, `system`, `management_command`, `mcp` |
| `ip_address` | `GenericIPAddressField` nullable | `null` | Request-derived; blank for system tasks |
| `user_agent` | `TextField` | `""` | Request-derived; may be truncated to 500 chars before save |
| `summary` | `CharField(500)` | required | One English sentence per event, stored for search and for reading the log outside the app. The UI does not show it: it names the event from `action_type` (§7.1 *Words*) and keeps the sentence in the pane's technical details |
| `reason` | `TextField` | `""` | Optional operator-supplied reason for destructive/admin actions |
| `changes_json` | `JSONField` | `{}` | Structured field diff payload; shape defined in §4.3 |
| `metadata_json` | `JSONField` | `{}` | Small structured metadata; redacted before persistence |

**Ordering:** `['-created_at', 'id']`

**Indexes:**

| Index | Fields |
|---|---|
| `audit_event_created_at_idx` | `created_at` |
| `audit_event_zev_created_at_idx` | `zev`, `created_at` |
| `audit_event_actor_created_at_idx` | `actor_user`, `created_at` |
| `audit_event_action_category_created_at_idx` | `action_category`, `created_at` |
| `audit_event_target_lookup_idx` | `target_type`, `target_id`, `created_at` |
| `audit_event_status_created_at_idx` | `status`, `created_at` |

**Constraints and behavior:**

1. Audit events are append-only from application code.
2. No view, serializer, or admin action may update or delete an `AuditEvent` in
   normal runtime workflows.
3. Retention or archival operations, if introduced later, must be implemented as
   explicit management/ops tooling rather than ordinary CRUD.

**Serializer:** `AuditEventSerializer` — fields:
`id`, `created_at`, `actor_user`, `actor_role_snapshot`, `actor_display`,
`zev`, `action_category`, `action_type`, `target_type`, `target_id`,
`target_display`, `status`, `request_id`, `correlation_id`, `source`,
`ip_address`, `user_agent`, `summary`, `reason`, `changes_json`, `metadata_json`

Read-only: all fields.

### 4.2 Enumerated values

The implementation may use `TextChoices` or module-level constants, but the API
surface and stored values must match these values.

**Action categories:**

| Value | Meaning |
|---|---|
| `auth` | Login, password, verification, impersonation, `auth.reauthenticate` success/failure with method and a reason on failed challenge checks |
| `governance` | ZEV settings, feature flags, VAT, app settings |
| `participant` | Participant CRUD and account link/unlink |
| `metering` | Metering point and assignment CRUD, reading deletion |
| `tariff` | Tariff and tariff period mutations |
| `invoice` | Invoice lifecycle and generation actions |
| `import` | Import start/result/failure events |
| `template` | Email/PDF template changes |
| `system` | Security-sensitive system actions without a business domain |

Atomic invoice replacement records `invoice.replace` on the retained original,
with the replacement ID/number in metadata, and `invoice.generate` on the new
invoice with `replaces_invoice_id`. Known calculation/state failures record a
failed replacement attempt after rollback; they do not record a successful replacement.

**Status values:**

| Value | Meaning |
|---|---|
| `started` | Long-running process started |
| `queued` | Async action queued |
| `success` | Action completed successfully |
| `failed` | Action attempted but failed |
| `denied` | Authorization or guardrail prevented the action |

### 4.3 `changes_json` structure

`changes_json` stores a field-level diff using a predictable object shape:

```json
{
  "field_name": {
    "before": "old value",
    "after": "new value"
  }
}
```

Rules:

1. Only whitelisted business fields are included.
2. Values are serialized to API-safe primitives: string, number, boolean, null,
   or short arrays of primitives.
3. High-volume or sensitive fields are omitted entirely.
4. For create/delete flows, one side of the diff may be `null`.

### 4.4 Redaction and omission policy

The audit service must redact or omit these fields from `changes_json` and
`metadata_json`:

| Field / data type | Rule |
|---|---|
| Passwords, reset tokens, JWTs, OAuth secrets, reauthentication challenges, codes, assertions and proofs | Omit entirely |
| `client_secret`, SMTP credentials, secret keys | Omit entirely |
| IBAN values | Mask all but trailing 4 characters |
| Email template body content | Store summary metadata only, not full body |
| PDF template HTML content | Store template name and content hash only |
| Uploaded file contents | Omit entirely |
| User notes / free-text comments | Exclude by default unless explicitly required |

Redaction recursively traverses dictionaries, lists and tuples, including nested
before/after diff values. Keys are compared case-insensitively against
`SENSITIVE_KEYS` (password, initial_password_hash, temporary_password,
generated_password, user_password, token, access_token, refresh, access,
client_secret, code_verifier, client_secret_encrypted, secret, secret_encrypted,
credential_encryption_keys, token_hash, code_hash, state_hash, onboarding_url,
link_url, secret_key, email_host_password, authorization, api_key,
api_key_value, push_token, refresh_token), plus
body/template keys (`email_body_template`, `body`, `template_content`, `content`).
For OAuth provider URLs, compare raw values before masking each changed
side. Replace the entire query with `[redacted]` if a decoded parameter
name matches `code_verifier` case-insensitively. Keep both sides even when
they now look identical. Historical events remain unchanged.
Fields named `iban` or ending in `_iban` retain only the final four characters;
values of four characters or fewer are fully masked. Diff sides inherit their
field’s masking policy.
The [credential key rotation command](2026-12-stored-credentials.md) records
`auth.credential_key_rotated` for `accounts.CredentialKeyring` in the same
transaction with per-model counts.
Explicit retirement after permanent key loss records `auth.unreadable_link_retired`
in the owning community with the link model, row UUID and corresponding
`invoice_id` or `participant_id` in the revocation transaction.
Safe strings are capped at 500 characters; lists/tuples at 20 entries;
dictionaries at 50 input entries at every level, including the root. An extra
truncation marker records omitted input entries. `build_diff` compares raw values;
`record_audit_event` normalizes metadata and diffs once before persistence.
Trusted API-key attribution survives truncation and overrides caller values.
Diff sides remain explicit even when empty or fully redacted.


---

## 5. API contracts

The audit API is read-only. Events are created only by backend services.
An **audit reader** is an authenticated admin or an account with an active
manager/viewer grant or a managing party role. Non-admin reads are community-scoped.

### 5.1 URL registration

Add a new include in `backend/config/urls.py`:

| Path prefix | Include |
|---|---|
| `/api/v1/audit/` | `include('audit.urls')` |

### 5.2 Endpoints

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/audit/events/` | GET | Audit reader; community-scoped unless admin | Paginated list with role-scoped filtering |
| `/api/v1/audit/events/export/` | GET | Audit reader, explicit `zev` required unless admin | JSON attachment of matching events across all pages (§5.7) |
| `/api/v1/audit/events/{id}/` | GET | Audit reader; community-scoped unless admin | Single event detail if event is visible to actor |
| `/api/v1/audit/events/filter-options/` | GET | Audit reader; community-scoped unless admin | Unpaginated `{zevs, actors}` distinct options derived from the visible event queryset |

### 5.3 List query parameters

| Param | Type | Description |
|---|---|---|
| `actor_user` | int | Filter by actor user ID |
| `zev` | UUID | Filter by ZEV |
| `action_category` | string | Filter by category |
| `action_type` | string | Filter by exact action name; maximum 80 characters |
| `target_type` | string | Filter by target model label; maximum 120 characters |
| `target_id` | string | Filter by target primary key; maximum 64 characters |
| `status` | string | Filter by event status |
| `date_from` | ISO date | Inclusive lower bound on `created_at` date |
| `date_to` | ISO date | Inclusive upper bound on `created_at` date |
| `q` | string | Case-insensitive substring search across summary, target_display and action_type within existing read scope; maximum 50 Unicode code points after trimming; blank means no search |

Text filters are trimmed. Over-limit nonblank filters return HTTP `400`; `%`,
`_`, backslashes, quotes and markup remain literal search text. Search OR
conditions are applied to the visibility-scoped queryset, including pagination
counts. List and export share one budget per account across communities, sessions,
API keys and MCP (60 requests/minute by default, `AUDIT_LIST_THROTTLE_RATE`).
Existing per-key limits also apply. Exhaustion returns
HTTP `429` with `Retry-After`; detail and filter-options retain their existing
throttles.

### 5.4 List response shape

```json
{
  "count": 2,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": "uuid",
      "created_at": "2026-05-08T12:00:00Z",
      "actor_user": 1,
      "actor_role_snapshot": "admin",
      "actor_display": "admin@example.com",
      "zev": "uuid-or-null",
      "action_category": "invoice",
      "action_type": "invoice.approve",
      "target_type": "invoices.Invoice",
      "target_id": "uuid",
      "target_display": "INV-00042",
      "status": "success",
      "request_id": "req-uuid",
      "correlation_id": null,
      "source": "api",
      "summary": "Approved invoice INV-00042 for participant Jane Doe.",
      "reason": "",
      "changes_json": {
        "status": { "before": "draft", "after": "approved" }
      },
      "metadata_json": {
        "participant_id": "uuid",
        "period_start": "2026-05-01",
        "period_end": "2026-05-31"
      }
    }
  ]
}
```

### 5.5 View implementation

**Files:**

- `backend/audit/views.py`
- `backend/audit/serializers.py`
- `backend/audit/urls.py`

| Class | Responsibility |
|---|---|
| `AuditEventListView` | Paginated filtered list |
| `AuditEventDetailView` | Detail retrieval |
| `AuditEventExportView` | Bounded JSON attachment |
| `FilteredAuditEventView` | Validate list and export filters with `AuditEventFilterSerializer`, apply them to the scoped queryset and share `ApiKeyRateThrottle` and `AuditListThrottle` |

### 5.6 Queryset rules

1. Admin: unrestricted queryset.
2. Managers and viewers: only events in `zev.access.viewable_zev_ids(user)` (active manager/viewer grants or active issuer/representative party roles).
3. Events with `zev = null` are admin-only in v1.
4. Non-admin accounts without community audit read access receive HTTP `403` (`CanViewAuditEvents`).

### 5.7 Filtered JSON export

`GET /api/v1/audit/events/export/` uses §5.3 filters without pagination.
Only GET and OPTIONS are supported. HEAD returns 405 before selecting events.
List and export use the same inclusive Swiss dates. Compare `created_at` to UTC
bounds at Zurich midnight and the next midnight after the end date (ADR 0026).
An omitted bound, `date_from=0001-01-01` or `date_to=9999-12-31` leaves that
end open. Invalid filters and a missing `zev` for a non-admin return HTTP 400
field errors. A community outside the reader's scope yields
an empty array. An admin who omits `zev` includes global and community events.

One ordered query reads at most `AUDIT_EXPORT_LIMIT + 1` rows, newest first
with ascending event UUID as the tie-breaker. More than 5,000 matches return
HTTP 422 with `code: "audit_export_limit_exceeded"`, English `detail` and
`params: {"limit": 5000}`. No partial file or matching row count is returned.
Success is an `application/json` array (possibly empty), with
`Cache-Control: private, no-store` and a UTC timestamp in the attachment
filename, e.g. `audit-log-20261222T112233Z.json`.

`AuditEventExportSerializer` selects only `id`, `created_at`, `actor_user`,
`actor_role_snapshot`, `zev`, `action_category`, `action_type`, `target_type`,
`status` and `source` with the same types as the list. The event ID allows
authorized detail lookup. No display names, free text, request or network
identifiers, changes, metadata or filter parameters are copied. Even `target_id`
can contain raw input from a rejected request, so it is omitted.

Before releasing a nonempty result, record `system` / `audit.export` on
`audit.AuditEvent` with standard request attribution and the selected community
(global if omitted). Metadata contains `event_count` and any applied `date_from`,
`date_to`, `action_category` and `status`. For a search or object ID, record only
`has_search: true` or `has_target_id: true`. An audit write failure blocks the file.
The new event can enter later exports, so repeating a selection at the limit
may return 422.

---

## 6. Async and integration behavior

### 6.1 Request audit context

Add middleware in `backend/audit/middleware.py` to attach request-scoped audit
metadata:

| Property | Source |
|---|---|
| `request.audit_request_id` | Upstream `X-Request-ID` only when it matches `^[A-Za-z0-9._:-]{1,64}$`; otherwise a server-generated UUID4 (never truncate a client value) |
| `request.audit_ip_address` | `config.client_ip.client_ip(request)` reads the canonical `REMOTE_ADDR` set by `TrustedProxyMiddleware` |
| `request.audit_user_agent` | Request header, truncated to 500 chars before save |
| `request.audit_source` | `api`; overridden per request by `ApiKeyAuthentication` (`api_key`), `McpApiKeyAuthentication` and MCP sub-requests (`mcp`) |

`AuditRequestContextMiddleware` runs after proxy validation, inside the
[response cache middleware](2026-09-production-hardening.md#http-response-caching)
and before `SecurityMiddleware`, so redirects retain audit context.
It never persists events. It also binds the
[operational log context](2026-09-observability-logging-and-metrics.md)
until the response or exception. Operational logs fingerprint client request
IDs and preserve server-generated UUIDs. Audit keeps the original validated
`request_id`. Both pipelines use `audit.constants.SENSITIVE_KEYS`.
With [workload metrics](2026-09-observability-logging-and-metrics.md#73-workload-metrics-phase-2b)
enabled, the middleware also times the response using only method, status
and resolved view name as labels.

The middleware uses `zev.access.audit_access_scope` to keep team attribution
within one request. Each MCP tool call opens its own scope within that
request. The scope ends on return or exception, even if another request
reuses the same user object or client request ID.
Outside HTTP, callers that need authorization-time attribution must wrap
both the check and the audit in `with zev.access.audit_access_scope():`.
Without a scope, `audit_teams` uses the current access memo.

Audit and DRF share the [verified client address](2026-09-production-hardening.md#2-transport-settings-and-proxy-trust).
Forwarding defaults to disabled. Invalid or missing forwarding leaves the last
verified peer. An invalid socket address yields `NULL`. Scoped IPv6 is
excluded because PostgreSQL `inet` cannot store zone identifiers.
See [deployment examples](../../charts/openzev/README.md#reverse-proxies-and-num_proxies).

### 6.2 Audit service API

**File:** `backend/audit/services.py`

Required functions:

| Function | Responsibility |
|---|---|
| `record_audit_event(...)` | Persist one normalized audit event |
| `record_audit_event_best_effort(...)` | Persist an event whose loss must not undo the work it reports: it writes in a savepoint and logs a failure |
| `build_diff(before, after, allowed_fields)` | Build field-level diff object |
| `infer_zev(obj)` | Resolve ZEV from heterogeneous target objects |
| `redact_metadata(metadata)` | Apply omission/masking policy |
| `snapshot_actor(user)` | Freeze actor display + role at event time; omit the actor FK when `user.pk` is `None` |

`record_audit_event(...)` must accept either explicit request context or
explicit metadata for Celery/system workflows.

Source precedence is `source`, then `request.audit_source`, then `api`. The
public invoice and onboarding links name theirs (`invoice_link`,
`onboarding_link`) on each event.

Invalid request context is dropped before insert (`request_id` must match
`REQUEST_ID_PATTERN`, unparseable IPs become `NULL`, display fields are
truncated to their column limits); database failures propagate so the
surrounding transaction rolls back. The audit write is never silently dropped.

**Team attribution.** For a ZEV event the actor remains the individual.
`record_audit_event` adds `via_teams` for the actor's applicable team
paths to this community. Within an audit scope, each actor and ZEV retain
the paths from the last successful management check or, in its absence,
the last successful view check. These paths survive Swiss midnight,
revocation and cache invalidation.
A post-lock authority refresh discards the preliminary check. Without a
ZEV access check, the first audit lookup supplies the paths for that actor
in the scope. Permission checks continue to evaluate current access.
The usual 20-entry list cap applies to this metadata. Access offers,
acceptances, withdrawals and departures each have an instance event and
a copy scoped only to the requesting ZEV. Team and roster changes emit
`team.*` events at instance scope and in each
currently affected community. Team grants use `zev_access.*` with the team
identity. Pending offers show only the team ID and terms. The audit
list names all team actions in the reader’s language. Each scoped event
omits the roster and other community IDs.
See [team access](2026-12-access-teams.md) for actions and visibility.

**Impersonation attribution.** `record_audit_event` adds `metadata["impersonated_by"]` from
`request.impersonator_id`, stamped by `CookieJWTAuthentication` after JWT validation. This avoids
reading `request.auth` while authentication is still running. The impersonated account remains
the actor; explicit caller attribution is preserved. Ordinary sessions and API keys add no marker.
Both account and external credential refusals record `auth.impersonation.refused` (`DENIED`).
When a signed, unexpired impersonation refresh is rejected, record
`impersonation.end` with its target ID, `impersonated_by` and reason
`refresh_rejected`. Never infer attribution from invalid or expired tokens.

**Privileged access.** A restricted sign-in adds `privileged_setup` to `auth.login`.
The authentication gate records `auth.mfa.privileged_required` (`DENIED`) with
method, route name and next step. A failed audit write is logged separately
and preserves the original 403. A key rejected during a lock wait retains
the 401 response without a browser MFA denial event. `auth.mfa.reset` reports counts of removed
factors, revoked MFA-issued API keys and analytics tokens. Emergency operator recovery records that
event and `auth.password.recovered` with source `management_command`.

The initial password gate records `auth.initial_password_required` (`DENIED`) with
the method and URL name. To limit writes before request throttling, the cache
admits the first event per minute for each account, session version and read/write
category. If the cache is unavailable each refusal is recorded. This covers
authentication refusals. A subsequent locked credential recheck can reject a
stale credential with 401 and roll back the write without a gate event.
An expired temporary password uses the ordinary
`auth.login_failed` event.

Mixin-driven events (`AuditedUpdateMixin`, `AuditedCreateDestroyMixin` in
`backend/audit/mixins.py`) run the model write and the audit insert inside
one `transaction.atomic()` block, so a failing audit insert rolls back the
mutation it describes. The update mixin reads its before-snapshot outside
that block, so the recorded diff is best-effort under concurrent writes.
Password setup/change/recovery also write their audit event inside the credential
transaction; audit failures roll back password/session/link changes and the post-commit
notification. The `recover_password` management command likewise wraps trusted
recovery and `auth.password.recovered` auditing in one transaction; an audit failure
rolls back its password, session and link/code retirement. The openZEV
`changepassword` command records `password.change` with the same management
command source and transaction boundary, preserving credential origin and
pending-change state. Django staff changing their own password through the
admin site also record `password.change` atomically with revocation, with
the staff account as actor and target and `system` source. Initial setup
records the actual prior pending-change flag.
Suspected reuse after the refresh collision window records best-effort
`auth.refresh.reuse` with denied status. A failure to log cannot restore the login.
The maintenance command records `auth.sessions.retired` atomically with retirement
of all browser sessions and pending OAuth flows. Impersonation logout records
`impersonated_by` and ends the issuing login alongside all target sessions.
Session verification failures record `auth.sessions.inspect_denied` with denied status.
`auth.sessions.revoked` carries only the selection scope (`single`, `current`, `others`
or administrator `all`) in its action metadata. Never include session IDs, factors or proofs.
MFA login events follow the [sign-in audit contract](2026-10-account-creation-and-sign-in.md#6-audit-trail).
A [private password delay](2026-03-community-and-access.md#password-sign-in-limits)
adds `metadata_json.reason = password_throttled` to the instance-wide
`auth.login_failed` event. Only admins can read it. The event retains the
submitted identifier without adding an account ID or another sign-in name.
Grant PATCH/DELETE, party-role changes, account deletion and participant account
link/unlink keep the mutation and success audit in one transaction. Denied account
deletion events are recorded after rollback. If authorization refresh discovers
that the caller was deleted during a lock wait, it clears the stale in-memory
primary key; the denied event keeps the caller's display and role snapshot with
`actor_user = null`, and the request returns 403. Grant POST and invitation resend
record delivery outcomes after committing access/token changes; those audit failures
cannot roll back the earlier commit. Other manual workflow audit boundaries remain
follow-up work unless their feature spec defines an atomic transaction.

A confirmed [participant CSV import](2026-03-community-and-access.md#821-participant-csv-import)
writes `participant.create` for each new participant, as single creation does,
and one `participant.import` event (category `participant`, target
`zev.ParticipantImport`, random batch UUID) with the created count. They share
the request ID and commit with the participants. The batch event holds no file
name, CSV values, account matches or token. Its UUID stops a confirmed preview
from being used again.

[Participant anonymisation](2026-12-participant-retention.md) records
`participant.anonymize` (category `participant`, target `zev.Participant`)
inside the transaction that removes the contact and revokes access. The target
display is the replacement identifier. Metadata contains the response summary,
including link and source counts, `participant_exports_revoked` (personal jobs
stopped or newly expired) and the retention notice. The confirmation
and previous name are omitted. Existing audit snapshots remain unchanged.
An invoice email skipped because the membership was archived records a denied
`invoice.email_task` event without a recipient address.

### 6.3 Initial workflow coverage matrix

The first implementation slices must instrument these existing modules:

| File | Coverage |
|---|---|
| `backend/accounts/views.py` | user create/update/delete, impersonation, password changes, email verification, feature flags, app settings, VAT changes |
| `backend/accounts/sign_in.py` | [Completed sign-ins](2026-10-account-creation-and-sign-in.md#6-audit-trail) |
| `backend/zev/views.py` | ZEV create/update/delete, participant CRUD and anonymisation, metering point CRUD, assignment CRUD |
| `backend/tariffs/views.py` | tariff CRUD, tariff preset import/export, `tariff.demand_confirm` and `tariff.demand_clear` (tariff, ZEV and month only, no statement reference, intervals or participant shares) |
| `backend/invoices/views.py` | generate, generate-all, approve, mark-sent, mark-paid, cancel, delete, generate-pdf, send-email, retry-email, [revoke-access](2026-09-participant-invoice-access.md#8-audit) |
| `backend/invoices/views_public.py` | [Invoice link visits](2026-09-participant-invoice-access.md#8-audit) |
| `invoices.0040` | [Legacy invoice link cleanup](2026-09-participant-invoice-access.md#8-audit) (system) |
| `backend/metering/views.py` | import preview/import commit/delete-data and import log–adjacent actions |
| `backend/metering/views_boundary.py` | `boundary.import` (import counts) and `boundary.withdraw` (active count) target the grid meter PK and include batch ID in metadata. `boundary.profile` (internal point and settings). Written within the mutation transaction. No preview token or file contents. |
| `backend/invoices/job_recovery.py` | `FAILED` outcomes with `metadata.stale = true` for PDFs, emails and `generate-all` batches whose worker was killed; `SUCCESS` for an email that had gone out |
| `backend/invoices/tasks.py` | send-email queued/success/failure/retry outcome, including a `FAILED` `invoice.email_task` event when pre-send PDF conflicts exhaust all retries |
| `backend/metering/supplementary/views.py` | `supplementary_source.revoke_push_token` (category `metering`, metadata `prefix`; never the token), see SPEC-2026-tokens-and-keys §5.3 |
| `backend/tariffs/price_feed/tokens.py` | `price_feed_token.create` and `price_feed_token.revoke` (category `auth`, target `tariffs.PriceFeedToken`, ZEV, prefix and expiry, no secret or hash). Price reads update last use without an audit event. |
| `backend/analytics/views.py` | `analytics_token.create` and `analytics_token.revoke` (category `auth`, target `analytics.AnalyticsToken`, `zev` set; metadata never carries the secret); series reads are not audited, see SPEC-2026-analytics-dataset-api §8 |
| `backend/exports/views.py`, `backend/exports/tasks.py` | `participant_data_export.created`, `.failed`, `.completed`, `.downloaded` target `exports.ExportJob` in category `participant`. Creation and download identify the [membership](2026-12-participant-data-export.md). The download event records the start of streaming. An audit failure blocks the download. |
| `backend/audit/views.py` | `audit.export` records preparation of a nonempty download (§5.7) |
| `backend/mcp_server/views.py` | `mcp.tool.call` (category `system`, source `mcp`) once per MCP `tools/call` — success/failed/denied; see SPEC-2026-mcp-server §8 |

New VAT rate events show percentages in `target_display` and `summary`
(e.g. `VAT 8.10%`). The update diff keeps the stored fractions in
`changes_json`. Existing events are unchanged.

### 6.4 Async event rules

1. API endpoints that queue async work record a `queued` or `started` event in
   the request transaction.
2. Celery task completion records a follow-up `success` or `failed` event using
   the same `correlation_id` where available.
3. Async audit events may use `actor_user = null` when no authenticated user is
   present in task context, but should preserve initiating actor metadata in
   `metadata_json` or `correlation_id` when passed from the request layer.

### 6.5 Denied action logging

The system should record `denied` audit events only for security-relevant or
destructive actions where the application has enough context to identify the
target and action, such as:

- forbidden invoice deletion,
- forbidden invoice lifecycle transitions,
- forbidden impersonation attempt,
- forbidden global-settings update.

Ordinary permission denials for generic list/read requests are excluded in v1 to
avoid noise.

The [private security gauges](2026-09-observability-logging-and-metrics.md#74-security-alerts)
count selected committed decisions without exporting identifiers or event content.

---

## 7. Frontend

### 7.1 AuditLogsPage

**File:** `frontend/src/pages/AdminAuditLogsPage.tsx`

- Route: admin scope at `/admin/audit` (Overview hub tab), owner scope at
  `/zev-settings/audit` (ZEV settings hub tab); the legacy routes
  `/admin/audit-logs` and `/audit-logs` redirect there
- ProtectedRoute roles: `['admin']` for admin scope, `ZEV_SCOPE`
  (`['admin', 'manager', 'viewer']` shell roles, #761) for owner scope (guard
  on the parent settings hub)
- `embedded` prop: drops the page header when mounted inside a hub tab
- Query: `useQuery({ queryKey: queryKeys.admin.auditEvents(filters), queryFn: () => fetchAuditEvents(filters) })`
- Detail query: `useQuery({ queryKey: queryKeys.admin.auditEvent(eventId), queryFn: () => fetchAuditEvent(eventId), enabled: !!eventId })`
- Options query: `useQuery({ queryKey: queryKeys.admin.auditFilterOptions(), queryFn: fetchAuditFilterOptions })`

Filters (SPEC-2026-08 §15.3 `Toolbar` in `.page-toolbar`, with `.list-filters`
for the controls, `aria-label`s and an "all …" option on each select):

1. Search input (the first control), then category, ZEV (admin scope only),
   actor and status selects, then the From/To date range (`CivilDateInput`).
   Toolbar actions are *Clear filters* (while a filter, search draft or URL
   filter is set), icon-only Refresh and *Download JSON*. On narrow screens the controls wrap,
   with the date pair together and the actions below the fields.
2. ZEV select, admin scope only (options from `fetchAuditFilterOptions`/
   `queryKeys.admin.auditFilterOptions`, derived from the audit queryset
   itself, so the options match the visible event scope). The owner scope
   has no community selector: the request `zev` is the globally selected
   community.
3. Actor select (options from the same `fetchAuditFilterOptions` endpoint —
   distinct users who actually acted on visible events, including owners and
   admins; `id` + `username` only, no email or names; unrelated accounts never
   appear).
4. Category and status selects. The code filters — action code, object type
   and object ID — sit in a closed `Disclosure` ("Technische Filter") below
   the toolbar in the admin scope only; it opens by itself while a URL filter
   (deep link) is active. The community scope has no use for codes.
5. Search input for summary/target/action-type lookup in both scopes. Platform
   scope requires an admin; community scope requires `isZevScope`, a resolved
   selected community and completed selection loading. The draft applies on
   Enter or blur, or by itself after a 400 ms pause (`SEARCH_DEBOUNCE_MS`); it
   is trimmed and limited to 50 Unicode code points (frontend
   `Array.from`, backend `len`). Oversized drafts show a translated inline error
   and do not apply. Empty search clears `q`. Applying resets page 1; Clear
   clears draft and applied text. Community switches clear both before requesting
   the new scope, so no new-community request carries the old query. Backend
   validation errors are displayed using `formatApiError`. The stored summary is
   English, so a search matches target names, numbers and codes rather than the
   translated event name.
6. Rows (`.table-card.audit-rows`): *Zeitpunkt*, *Ereignis*, *Akteur* and, in
   the admin scope only, *ZEV* (name resolved from the options query, raw UUID
   as fallback). The event cell holds the event's name as the button that opens
   the pane, a status badge **only when the event did not succeed**, and the
   target underneath. Denied and failed events use `badge-danger` (SPEC-2026-08 §15)
   in both scopes and the detail pane. Below a 46rem container width each row becomes a card
   (name and time, then actor and ZEV), so a refused event stays visible at
   400px. No code is shown in the list. An empty result is an `EmptyState`:
   with filters it offers *Clear filters*, without it says nothing has been
   logged yet.

   *Words* (`features/audit/auditEventText.ts`): the event is named from
   `action_type` through `pages.auditLogs.events.<action_type>` (nested by the
   dots of the type; all four locales). A type without a name falls back to the
   stored `summary`, never to the code. The target is `target_display`, or the
   period of a batch run from `metadata_json.period_start/period_end`. The
   actor is `actor_display`, else *System* for `system`/`celery`/
   `management_command`, the link kind for `invoice_link`/`onboarding_link`,
   else *Nicht angemeldet*. Label new actions in all four locales (§10).
7. Pagination row (page label + Zurück/Weiter buttons) below the table,
   rendered only when the result spans more than one page: DRF
   PageNumberPagination returns `next = previous = null` exactly when
   `count <= PAGE_SIZE` (50), so on single-page results the pager is hidden
   entirely instead of showing two permanently disabled buttons. When shown,
   Zurück is disabled on the first page and Weiter on the last page
   (`!data.previous` / `!data.next`).
8. Event detail pane beside the table (`AuditEventPane`, built on the shared
   `DetailPane`; SPEC-2026-10-ui-patterns §5 rule C, §7.2) showing the
   event's name, time, status, actor, source, category and target, then the
   reason and the diff; the action code, event ID, request and operation IDs,
   the stored log text and the metadata are in a lazily rendered
   *Technische Details* `Disclosure`. The table and the pane share a `.detail-split`:
   from a 72rem content width (`SPLIT_MIN_REM`, measured on the split with
   `useMinWidth`) they sit side by side, the pane in a 28–34rem column that
   stays in view while the table scrolls; the narrower table then switches to
   its card rows by container query. Below
   that width the pane replaces the table (rule E): the table is `hidden`, so
   out of the tab order too, and X returns to it at the scroll position it
   left. The pane is not modal: no scrim, focus trap or scroll lock. Picking
   another row while it is open swaps the contents in place and leaves focus
   where it is, so the log can be stepped through; opening it from a closed
   state moves focus to the pane title, and closing it (X, or Escape while
   focus is in the pane) returns focus to the summary button of the row. The
   selected row carries `.is-selected` and its summary button
   `aria-current`. Selection is local state, not a URL parameter, so Back
   does not close the pane.

The page follows the same admin CRUD/table conventions used by existing admin
pages and should reuse shared components where available.

The view names its platform or selected-community scope. Community Audit/Export
navigation and draft retention are described in
`2026-08-zev-transfer-archive.md` §9.

`action_category`, `action_type`, `target_type` and `target_id` filters read
from the URL and update via `usePageNavigation`. Category values validate
against `AUDIT_ACTION_CATEGORIES`; other values are passed to the API
filters. The three text inputs keep editable drafts and commit them to the URL
on Enter or blur; category selection applies immediately. External URL changes
synchronize the drafts. Pagination and other controls stay local.
Unchanged search submissions preserve pagination. Clear discards unfinished
drafts; ordinary blur applies them. List requests and filter options require
resolved audit access; community views also require a matching selected community.
Manual Refresh and Retry use the same list eligibility guard. List queries
retry network/server failures up to three times, skip HTTP 4xx retries and do not
refetch on window focus; error feedback offers a guarded manual retry.
A change in effective URL filters or owner community scope resets pagination to page 1 and closes
the selected event before the new query runs. Unrelated query/hash changes do
not reset those states. Reload restores URL filters; edits replace history,
so Back does not undo individual filter edits. Clear removes contextual keys,
resets local filters and closes the event pane, retaining unrelated query/hash and
the selected community.
Source activity links supply `target_type=tariffs.DynamicTariffSource` and
`target_id`; Backup links supply `action_category=system` (all system events,
not exclusively backups).

Initial event loading uses `PageSkeleton tableRows`; failure uses `Notice`
with retry. Cached events remain visible on refetch failure, and a failed
empty result is not also presented as an empty dataset.
The detail pane follows the same rule: a `lines` skeleton while the event
loads, and `Notice tone="error"` (`pages.auditLogs.detail.loadError`) with
**Retry** when it cannot be loaded.
Each event name is a keyboard-operable button opening its detail pane;
clicking the row remains available.

**Deep-linking an actor** (`?actor=<id>&actorUsername=<username>`, admin scope
only): consumed when received — sets `filters.actorUser`, resets page/selection, remembers
`actorUsername` in local state, then strips both params from the URL
(`usePageNavigation.updateParams`, replacing history and preserving hash), the same consume-then-clear
pattern the Participants page uses for `?focus=`. `actorUsername` exists only
to label the selection when the account has no audit history yet: the actor
`<select>`'s options come from `fetchAuditFilterOptions`, which lists only
accounts that have actually acted on a *visible* event, so a freshly created
or otherwise event-less account would not appear there and the dropdown would
show no visible selection despite the filter being applied correctly. A
synthetic `{id, username: actorUsername}` option is merged into the list
(`actorOptions`, memoized) whenever the linked id is not already present.
Source of the link: **View activity** on an admin accounts row
(`AdminAccountsPage`, §6.4) — `navigate('/admin/audit?actor=<id>&actorUsername=<username>')`.
Filters by *actor*, not *target*: "what has this account done", not "what was
done to it" — the latter is reachable manually via the Target type/Target ID
filters (`accounts.User` / the account's id) but has no dedicated shortcut.

**Download JSON** covers all matches for the applied filters and selected scope.
The toolbar explains which identifiers the file includes. Download requires
access, applied drafts, a successful list with a positive total and no active
download. An empty page with a positive total retains the pager and download.
A missing page (404) resets to page 1. Background refresh and pagination
do not cancel an export. Leaving the view, losing access, switching
accounts or scope, or applying filters cancels a pending file. Editing a draft
alone does not. Errors appear inline with translated narrowing guidance on overflow.

### 7.2 API client functions

**File:** `frontend/src/lib/api/audit.ts`

| Function | Method | Endpoint |
|---|---|---|
| `fetchAuditEvents(params)` | GET | `/audit/events/` |
| `fetchAuditExport(filters, signal)` | GET | `/audit/events/export/` |
| `fetchAuditEvent(eventId)` | GET | `/audit/events/{id}/` |
| `fetchAuditFilterOptions()` | GET | `/audit/events/filter-options/` |

### 7.3 Query keys

**File:** `frontend/src/lib/api/queryKeys.ts`

Add:

```typescript
auditEvents: (filters?: unknown) => ['admin', 'audit-events', filters ?? {}] as const,
auditEvent: (eventId: string) => ['admin', 'audit-event', eventId] as const,
auditFilterOptions: () => ['admin', 'audit-events', 'filter-options'] as const,
```

These keys belong under `queryKeys.admin`.

### 7.4 TypeScript types

**File:** `frontend/src/types/api.ts`

```typescript
export type AuditActionCategory =
  | 'auth'
  | 'governance'
  | 'participant'
  | 'metering'
  | 'tariff'
  | 'invoice'
  | 'import'
  | 'template'
  | 'system'

export type AuditEventStatus = 'started' | 'queued' | 'success' | 'failed' | 'denied'

export interface AuditEvent {
  id: string
  created_at: string
  actor_user: number | null
  actor_role_snapshot: string
  actor_display: string
  zev: string | null
  action_category: AuditActionCategory
  action_type: string
  target_type: string
  target_id: string
  target_display: string
  status: AuditEventStatus
  request_id: string | null
  correlation_id: string | null
  source: 'api' | 'api_key' | 'invoice_link' | 'onboarding_link' | 'celery' | 'system' | 'management_command' | 'mcp'
  ip_address: string | null
  user_agent: string
  summary: string
  reason: string
  changes_json: Record<string, unknown>
  metadata_json: Record<string, unknown>
}

export type AuditExportEvent = Pick<AuditEvent,
    'id' | 'created_at' | 'actor_user' | 'actor_role_snapshot' | 'zev'
    | 'action_category' | 'action_type' | 'target_type' | 'status' | 'source'
>

export interface AuditEventFilters {
  page?: number
  actor_user?: number
  zev?: string
  action_category?: AuditActionCategory
  action_type?: string
  target_type?: string
  target_id?: string
  status?: AuditEventStatus
  date_from?: string
  date_to?: string
  q?: string
}

export interface AuditFilterOptions {
  zevs: { id: string; name: string }[]
  actors: { id: number; username: string }[]
}
```

### 7.5 Navigation and route registration

**Files:**

- `frontend/src/components/AppRoutes.tsx`
- `frontend/src/components/Layout.tsx`
- `frontend/src/pages/AdminOverviewHubPage.tsx`
- `frontend/src/pages/ZevSettingsPage.tsx`

The admin Overview hub embeds `AuditLogsPage scope="admin"` at `/admin/audit`
under an admin-only guard. ZEV settings embeds `AuditLogsPage scope="owner"`
at `/zev-settings/audit` under an admin/owner guard. Both pass `embedded` to
omit the standalone page header. Legacy `/admin/audit-logs` and `/audit-logs`
URLs redirect to these tabs; there are no standalone audit sidebar entries.
See `2026-03-community-and-access.md` §9 for the navigation contract.

---

## 8. Implementation phases

### Phase 0 — Spec and design

1. Create this spec.
2. Confirm action coverage, redaction rules, and permission model.
3. Record the centralized audit-stream architecture in ADR 0010.

### Phase 1 — Backend foundation

1. Add new `audit` Django app.
2. Implement `AuditEvent` model, serializers, services, middleware, and URLs.
3. Add migration and indexes.
4. Add read-only API endpoints.

### Phase 2 — High-risk workflow coverage

Instrument these first:

1. invoice lifecycle mutations,
2. invoice email async flows,
3. app settings / VAT / feature flags / template changes,
4. user role and impersonation actions.

### Phase 3 — Domain expansion

Add participant, metering point, assignment, tariff, and import mutation
coverage.

### Phase 4 — Frontend UI

1. Add admin audit log page.
2. Wire list/detail queries and filters.
3. Add i18n keys for labels, categories, and statuses.

### Phase 5 — Hardening

1. Validate event volume and payload size.
2. Review redaction policy with real data.
3. Add retention/archival guidance in docs if needed.

---

## 9. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Over-auditing low-value events creates noise | High | Restrict v1 to high-risk writes and async outcomes |
| Sensitive values accidentally persisted | High | Central redaction helper and field allowlists per model |
| Generic model signals lose business context | High | Use explicit service calls in view/service workflows instead of relying primarily on signals |
| Owner-scoped visibility leaks cross-tenant events | High | Filter the base queryset by `zev.access.viewable_zev_ids`; apply search and structured filters only to that scope |
| Event rows become too large | Medium | Keep `changes_json` and `metadata_json` compact, avoid raw blobs/templates |
| Async actions cannot be correlated to initiating request | Medium | Persist `request_id` and pass `correlation_id` into Celery payloads where relevant |
| Audit API becomes slow under growth | Medium | Add indexes from day one and keep list/search filter set limited |

### 9.1 Operational retention guidance

Audit events are operational history, not an infinite compliance archive.
Retention or archival, if introduced later, should use explicit maintenance
jobs or archival tooling rather than in-place mutation of existing rows.
Default operational retention should be long enough to cover invoice, account,
and tenant troubleshooting windows, then move older records to an archive or
remove them under controlled maintenance procedures.

The one slice that is automated is the network detail: `AuditEvent.ip_address`
and `user_agent` are blanked (the event row itself stays) once an event is older
than `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` (default 365, `0` keeps them), by the
daily privacy sweep — see
[`2026-10-privacy-retention-sweep.md`](2026-10-privacy-retention-sweep.md). The
sweep leaves a `system` / `privacy.swept` event with its counts. Retention of
the event rows themselves is still not implemented.

---

### Operational limits and follow-up

- Cache-backed throttling does not bound concurrent query work. Substring search
  and pagination counts can scan many rows; measure representative PostgreSQL
  query plans and latency before choosing search indexes.
- Deeply nested metadata can exceed Python's recursion limit and fail an audit
  write, rolling back a surrounding business transaction. A depth cap remains a
  separate hardening task.
- Historical rows are unchanged; production history has not been assessed.
  Before deployment, the deployment owner must inventory affected list/scalar
  IBAN payloads, identify their readers and record a remediation decision.
  Rotate credentials if exposure is confirmed; assess cleanup separately.

## 10. Test plan

### Backend — `backend/audit/tests.py`

**`AuditEventModelTests`** (21 tests):

| Test | Asserts |
|---|---|
| `test_audit_event_orders_by_newest_first` | Default ordering is descending by `created_at` |
| `test_audit_event_persists_actor_and_target_snapshots` | Snapshot fields remain populated independently of related object display changes |
| `test_audit_event_preserves_deleted_actor_snapshot` | A deleted actor's display and role persist with no user FK |
| `test_redaction_omits_secret_fields` | Credential keys and aliases are removed case-insensitively |
| `test_redaction_masks_only_iban_fields` | IBAN fields are masked without altering notes or holder/history fields |
| `test_redaction_caps_stringified_values_before_persistence` | Custom values and Decimal strings respect the string cap |
| `test_redaction_preserves_empty_diff_sides` | Empty and fully redacted sides remain explicit in persisted diffs |
| `test_redaction_truncates_large_strings_and_caps_collections` | Oversized values are capped before persistence |
| `test_redaction_recurses_through_lists_tuples_and_diffs` | Nested secrets are omitted and IBANs masked in persisted metadata and before/after diffs |
| `test_redaction_caps_root_and_nested_dictionaries` | Root/nested dictionaries and persisted diffs retain accurate truncation counts |
| `test_redaction_recomputes_marker_shaped_user_values` | Marker-shaped input cannot forge truncation counts |
| `test_scalar_iban_diffs_are_masked_before_persistence` | Scalar IBAN diff sides are masked in persisted events |
| `test_api_key_attribution_survives_oversized_and_spoofed_metadata` | Trusted attribution survives oversized caller metadata and overrides spoofed values |
| `test_an_explicit_source_wins_over_the_requests` | `source` wins over `request.audit_source`, which wins over `api` |
| `test_a_failed_best_effort_event_leaves_the_surrounding_work` | A lost best-effort event is logged and the surrounding transaction commits |
| `test_record_audit_event_truncates_reason` | Long free-text reasons are truncated |
| `test_build_diff_uses_allowed_fields_only` | Diff helper excludes unapproved fields |
| `test_build_diff_compares_untruncated_values` | Differences beyond the stored string cap still register |
| `test_build_instance_snapshot_reads_fks_without_extra_queries` | Snapshots resolve FKs without extra queries |
| `test_audited_update_mixin_tracks_every_writable_serializer_field` | Audit mixin records every writable serializer field |
| `test_infer_zev_resolves_nested_objects` | ZEV resolution works for invoice/participant/assignment targets |

**`AuditEventApiTests`** (29 tests):

| Test | Asserts |
|---|---|
| `test_admin_can_list_all_audit_events` | Admin sees global and tenant events |
| `test_zev_owner_sees_only_owned_zev_events` | Owner queryset is tenant-scoped |
| `test_owner_cannot_access_global_event_with_null_zev` | Non-admin cannot view global events |
| `test_participant_cannot_access_audit_api` | Participant receives 403 |
| `test_list_filters_by_category_status_and_date_range` | Filtering behavior matches request params |
| `test_list_filters_by_zev_and_actor_user` | List filters by `zev` and `actor_user` params, singly and combined |
| `test_filter_options_admin_sees_all_zevs_and_actors` | Options expose all ZEVs and distinct actors, unpaginated |
| `test_filter_options_owner_scoped_to_own_community` | Owner options only include own ZEVs and actors who acted there (participant, owner, admin) |
| `test_filter_options_participant_forbidden` | Participant receives 403 on options endpoint |
| `test_search_preserves_scope_and_combined_filters` | Matching foreign/global events stay out of results and counts; structured filters cannot widen scope; admins search globally |
| `test_search_matches_each_field` | All three fields match case-insensitively |
| `test_search_treats_input_literally` | Wildcard/SQL-looking/markup/Unicode input remains literal |
| `test_search_ignores_blank_and_trims_input` | Blank returns unfiltered rows; surrounding spaces do not change matches |
| `test_search_validates_text_length_boundaries` | 50-code-point boundary and exact-filter length bounds |
| `test_search_rejects_invalid_structured_filters` | Invalid structured filters return 400 alongside search |
| `test_search_allows_viewer_and_party_derived_manager` | Existing viewer and managing-party read access permits search |
| `test_search_denies_missing_expired_future_and_revoked_access` | No access, inactive grant windows and revoked grants deny search |
| `test_detail_returns_full_diff_and_metadata` | Detail response exposes structured payloads |
| `test_export_schema_includes_filters_array_and_coded_errors` | Live OpenAPI filters, exact array item fields and coded error shape |
| `test_export_applies_combined_filters` | Matching and mismatching filters |
| `test_export_attachment_contains_only_allowed_fields` | Exact fields, timestamped filename and cache policy |
| `test_export_logs_scope_and_filters_without_private_values` | Actor, scope, count and safe filter metadata |
| `test_export_requires_a_successful_audit_write` | Failed insert blocks the file |
| `test_export_rejects_head_before_selecting_events` | HEAD returns 405 without reading the selection |
| `test_export_requires_one_visible_community_for_non_admins` | Manager, multi-community viewer, scoped admin and foreign-community isolation |
| `test_export_rejects_no_access_and_revoked_access` | Anonymous, participant-only and revoked access denied |
| `test_export_includes_exact_swiss_calendar_day_across_clock_change` | List and export agree on a 25-hour Swiss day and extreme date bounds |
| `test_export_validation_matches_list` | Malformed filters and reversed dates give the same field errors |
| `test_export_all_pages_in_stable_order_at_limit_or_no_file` | Global admin export, tie-breaking, ignored page, exact limit, overflow refusal and audit timing |

**`AuditEventThrottleTests`** (5 tests):

| Test | Asserts |
|---|---|
| `test_cookie_search_budget_is_shared_across_filters_and_api_keys` | Cookie and API-key requests share an account budget across filters and keys |
| `test_users_have_separate_budgets_and_detail_options_are_unaffected` | Other accounts have independent budgets; list exhaustion does not throttle detail/options |
| `test_existing_api_key_budget_still_applies` | Existing per-key throttling is retained alongside the account limit |
| `test_export_shares_list_and_api_key_budgets` | Key and account limits shared with list, coded 429 and retry header |
| `test_budget_recovers_after_retry_after` | HTTP 429 includes Retry-After and requests resume after the window expires |

### Backend — workflow instrumentation

Coverage is implemented in `backend/audit/tests.py`:

**`AuditInstrumentationTests`** (3 tests): invoice approve, feature-flag
update, and impersonation-denied each emit an audit event with expected payload.

**`AuditPhase3InstrumentationTests`** (10 tests): participant link,
participant update, metering delete-readings, metering point + assignment
updates, tariff create/update (creating an energy tariff with `initial_periods` also records one `tariff_period.create` per band), tariff period update, user update, and the
import-without-file failure each emit the correct audit event.

### Backend — `backend/audit/test_request_context.py` (15 tests)

| Test | Asserts |
|---|---|
| `test_request_id_boundaries` | Absent/empty/65-char/space/`<`/newline `X-Request-ID` yield a server UUID; valid and 64-char values pass through (middleware level, subtests) |
| `test_long_user_agent_is_truncated` | 600-char user agent is truncated to 500 chars |
| `test_long_request_id_is_replaced_with_server_uuid` | 65-char `X-Request-ID` yields a server UUIDv4; response 2xx |
| `test_missing_request_id_generates_server_uuid` | Missing `X-Request-ID` yields the same UUIDv4 in the audit row and the single access record, with the authenticated user ID and HTTP 200 |
| `test_invalid_forwarded_for_uses_verified_peer` | Malformed XFF leaves the trusted peer's address on a successful PATCH |
| `test_invalid_socket_peer_persists_null` | Invalid socket address leaves a NULL IP in the stored audit row even with a valid forwarded address |
| `test_valid_request_id_and_ip_are_preserved` | Valid request ID and client address survive two trusted proxies and an ignored prefix |
| `test_invalid_context_is_dropped_before_insert` | Overlong request ID, garbage IP, and long user agent are sanitized without a retry |
| `test_invalid_context_succeeds_inside_atomic_block` | Sanitized insert succeeds inside `transaction.atomic()` (no `TransactionManagementError`) |
| `test_overlong_display_fields_are_truncated` | Overlong `actor_display` / `summary` / `target_display` / `correlation_id` are capped to column limits |
| `test_failed_audit_rolls_back_model_change` | `record_audit_event` raising `DatabaseError` rolls back the PATCH |
| `test_create_emits_audit_event` / `test_failed_audit_rolls_back_create` | POST emits `participant.create`; audit failure rolls the create back |
| `test_destroy_emits_audit_event` / `test_failed_audit_rolls_back_destroy` | DELETE emits `participant.delete`; audit failure rolls the delete back |

### Backend — `backend/audit/test_summary_parity.py`

**`AuditSummaryParityTests`**: participant, metering point, and metering point
assignment create/delete each emit the event the hand-written blocks produced
before `AuditedCreateDestroyMixin` replaced them — same action type, summary,
`target_display`, and metadata (create-only extras such as `meter_type` stay
create-only):

| Test | Asserts |
|---|---|
| `test_participant_create_summary` / `test_participant_destroy_summary` | `participant.create`/`participant.delete` with `full_name` display and `zev_id` metadata |
| `test_metering_point_create_summary` / `test_metering_point_destroy_summary` | `metering_point.create`/`metering_point.delete` with `meter_id` display; `meter_type` in create metadata only |
| `test_metering_assignment_create_summary` / `test_metering_assignment_destroy_summary` | `metering_assignment.create`/`metering_assignment.delete` with `str(pk)` display; `metering_point_id` in create metadata only |

### Backend — client-IP and proxy trust boundary

`ClientIpTests` (10) in `backend/config/test_client_ip.py` covers helper,
audit and DRF agreement for direct, one-hop, two-hop, malformed, scoped,
IPv6 and mapped addresses, invalid trust settings, clearing stale HTTPS markers
and bounded, redacted warnings with and without HTTPS redirects. `ForwardedForThrottleTests`
in `backend/accounts/test_throttling.py` (5) exercises actual login buckets.
`ProxyTrustBoundaryTests` in `backend/config/test_proxy_trust_boundary.py` (11)
checks deployment invariants, including the demo override, Helm defaults and count schema.

### Frontend

**File:** `frontend/src/lib/api/audit.ts` (client), `frontend/src/pages/AdminAuditLogsPage.tsx` (page)

- `frontend/src/lib/api/audit.ts` has no standalone client test; the page tests
  below stub its `fetchAuditEvents` / `fetchAuditExport` / `fetchAuditEvent` / `fetchAuditFilterOptions`
  and drive the page through the client's contract.
- `frontend/tests/audit-log-scope.test.ts` for the owner scope binding:
  request carries the selected community, switching rescopes and resets
  page/pane, clearing filters keeps the scope, no request without a
  selection, admin scope keeps its own selector, and source links supply visible
  target filters from the first request. Mounted contextual-filter changes reset
  pagination/pane while unrelated URL edits retain them; Clear retains URL context.
  Text typing, including `q`, remains local until Enter/blur, and new actor
  intents close details. A further case checks the pane is a non-modal region
  named by its title, receives focus on opening, and that Escape closes it,
  restores the log and returns focus to the row's summary button. Search tests cover manager/viewer/admin community access,
  draft/applied search clearing on community changes with no carried-over query,
  Unicode length limits, participant-only list/options denial, unchanged search
  pagination, pointer Clear without an intermediate request, keyboard blur, HTTP 4xx
  feedback without retries, guarded Refresh/Retry, and escaped markup rendering.
- Export cases in `audit-log-scope.test.ts` cover all reader roles, explicit
  community selection, technical filters, drafts, missing pages, refresh,
  disabled states, empty or malformed responses, duplicate clicks, account
  and scope switches, late results and inline limit errors.
  `api-errors.test.ts` checks the narrowing guidance in all four languages.
- `frontend/tests/audit-event-text.test.ts` fails on missing de/en/fr/it labels
  for matched literals and actions inferred from mixins. Check names built at
  runtime separately. The scan covers backend modules and directories marked
  by `__init__.py` or `apps.py`, including nested namespaces and management
  commands. It skips virtual environments, tests, migrations and demo data.
  The test also checks summary fallback and wording for actors and targets.
  `audit-log-scope.test.ts` additionally checks that no code is in the list, only unsuccessful events carry a badge, the code filters exist in the admin scope only and a paused search applies without Enter.
- `frontend/tests/zev-settings-tabs.test.ts` checks that a community switch from
  audit page 3 resets the scoped view to page 1 and closes the old event pane.
- Component/manual validation via `npm run lint`, `npm run build`, and
  `npm run test:unit`.

### Acceptance criteria

- [x] A new append-only `AuditEvent` model is defined with actor, target, ZEV,
      summary, status, and structured diff fields.
- [x] Audit events are written through an explicit service layer with redaction
      and ZEV-resolution helpers.
- [x] The backend exposes read-only audit list/detail endpoints with admin and
      owner-scoped visibility rules.
- [x] Invoice lifecycle, governance settings, account security, and import/email
      async workflows emit audit events in the first rollout slices.
- [x] The frontend provides an admin audit-log page with filters and event
      detail inspection.
- [x] Sensitive secrets, template bodies, raw files, and credentials are not
      stored in audit payloads.
- [x] Oversized audit payloads are truncated or capped before persistence.
- [x] Audit retention guidance exists for long-term operational maintenance.

<!-- markdownlint-enable MD060 -->

Import-log deletion emits one event per affected community. Log counts retain
their original scope; billable/held counts and capped slot samples use the
point's current scope. Legacy moved history never inserts another community's
reading details into the original log community's event. Authorization runs
before waiting for affected-community billing locks and again after waiting.
