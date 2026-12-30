# Feature spec: Voluntary installation reporting pilot

- Spec ID: SPEC-2026-12-installation-reporting-pilot
- Status: In Progress
- Scope: Major · Type: Feature · Owners: Core maintainers
- Created: 2026-12-30 · Target release: Unscheduled
- Related: [#1034](https://github.com/splattner/openzev/issues/1034), [ADR 0083](../adr/0083-installation-reporting-pilot.md), [local preview](2026-12-installation-statistics.md), [stored credentials](2026-12-stored-credentials.md)
- Impacted areas: backend, frontend, async jobs, backups, infra and a separate collector

**Implementation state.** No openZEV version can send installation statistics
and no collector is running: `INSTALLATION_REPORTING` is empty until the
[launch conditions](#7-launch-conditions) hold.

| Part | State |
|---|---|
| [Local preview](2026-12-installation-statistics.md), [wire contract](#4-wire-contract) | Implemented |
| openZEV backend: §5 | Implemented |
| Settings UI and user guide (§5.8) | Implemented |
| Collector (§6) | Implemented and tested locally in its own repository; not published or deployed |
| Launch conditions (§7) | Open |

## 1. Outcome and scope

Measure recent voluntary participation, version adoption and installation
sizes. Reporting is off on new and upgraded installations. Declining has no
functional consequences. The figures cover participating installations that
recently reported. They establish neither fleet size, UI reachability nor
human activity.

In scope: consent, identity, delivery, withdrawal and deletion in openZEV, a
collector, aggregate views and private dashboards. Out of scope: unattended
opt-in, open registration, long-term aggregate series, public statistics,
remote commands and any field beyond version 1.

The openZEV maintainer operates the collector, self-hosted on Kubernetes
behind a reverse proxy with a tunnel in front. Participating installations
need no inbound service or cluster.

## 2. Actors and authority

| Actor | Capability |
|---|---|
| Signed-in platform admin (`IsAdmin`) | Read status, enable, approve, disable, request deletion |
| Admin via API key | None |
| Manager, viewer, participant, anonymous | None |
| Backend operator (shell) | Dry run, run a due tick, reset local state, set hard-off |
| Collector operator (the maintainer) | Issue and revoke invitations, delete by installation ID, run restores, read aggregate dashboards |

Enabling requires an explicit confirmation of the current policy version and
destination, a single-use invitation issued by the collector operator, no
[blocker](#52-blockers) and an unchecked-by-default consent box. Before it, the
admin sees: purpose, named operator, hosting region, privacy contact, HTTPS
origin, daily frequency, exact payload, persistent pseudonym, receipt of the
source IP, retention, withdrawal, deletion limits and the disclosure below.

**Disclosure.** Counts are exact. A rare combination of version, counts and
stable ID can identify a small installation, and daily values show when it
changes. Exact counts stay private to the operator. This is not anonymous.

## 3. Payload

The [eight version 1 fields and counting rules](2026-12-installation-statistics.md#3-version-1-contract-and-counting)
apply, taken from one database statement. `installation_id` is a random UUID 4
created at opt-in. `report_id` is a fresh UUID 4 per report. The preview's
sample IDs are invalid on the wire. Never derive an identifier or secret from a
host, URL, account, machine ID or Django secret. No client timestamp or other
metadata is sent. A new or changed field needs a new `schema_version`. A
materially wider payload or precision also needs a new policy version.

`installation_statistics_preview()` and the reporter share one count query.
The existing preview endpoint and its sample IDs stay unchanged.

## 4. Wire contract

`backend/contracts/installation_reporting/v1/` holds `registration.schema.json`,
`report.schema.json` (JSON Schema draft 2020-12) and
`examples/{registration,report}/{valid,schema-invalid,rule-invalid}/*.json`.
It sits under `backend/` because the backend tests, the dev container (which
mounts only `backend/`) and the backend CI job can read it there, and because a
change under `docs/` alone would not run CI. The separate collector repository
keeps a copy pinned to an openZEV commit, and its CI fails when the copy differs
from that commit.

Every `valid` example passes its schema and the rules below. Every
`schema-invalid` example fails its schema. Every `rule-invalid` example must be
rejected although a plain schema validator accepts it (after parsing, where it
parses as usual). Load those files as bytes. All values are synthetic.

Rules both sides enforce beyond JSON Schema:

1. The body is at most 2048 bytes, measured before parsing.
2. It is one UTF-8 JSON object with no duplicate key, `NaN` or `Infinity`.
3. `schema_version` and counts are JSON integer literals. `1.0` and `1e0` are
   invalid, although draft 2020-12 calls them integers. Booleans are never
   integers. Counts are 0–2,147,483,647.
4. `zevs_enabled <= zevs_total`.
5. `participations_current <= participations_total`.
6. `zevs_enabled == 0` implies `participations_current == 0`.

`release_version` uses the grammar of `config/release.py`: `dev`, `unknown`
or three dot-separated components matching `0|[1-9][0-9]{0,5}`. Match the whole
string. The schemas add a no-whitespace rule because `$` in some regex engines
also matches before a trailing newline.

The bearer credential is not part of a body. It is 32 random bytes as 43
unpadded base64url characters (`secrets.token_urlsafe(32)`), sent as
`Authorization: Bearer <credential>` and matching `^[A-Za-z0-9_-]{43}$`.
An invitation is 24 random bytes as 32 such characters.

## 5. openZEV client

New Django app `installation_reporting`.

### 5.1 Model `ReportingState`

A singleton (`pk=1`, enforced by a check constraint), separate from
`AppSettings`. No row means `off`. It has **no foreign key to `User`** or any
other model. It is not registered in the Django admin or any shared serializer.

| Field | Type | Default | Notes |
|---|---|---|---|
| `id` | PositiveSmallIntegerField, PK | 1 | |
| `state` | CharField(16) | `off` | `off`, `registering`, `active`, `stopped`, `deleting`, `delete_failed` |
| `stop_reason` | CharField(32), blank | `""` | `withdrawn`, `credential_rejected`, `registration_failed` |
| `generation` | PositiveIntegerField | 0 | Authorization generation |
| `policy_version` | PositiveIntegerField, null | null | Version the admin approved |
| `destination` | CharField(255), blank | `""` | HTTPS origin the admin approved |
| `consented_at` | DateTimeField, null | null | Last enable or approve |
| `installation_id` | UUIDField, null | null | |
| `secret_ciphertext` | TextField, blank | `""` | §5.3 |
| `registered_at` | DateTimeField, null | null | Set when registration is confirmed |
| `last_submission_at` | DateTimeField, null | null | Committed **before** each registration or report request |
| `pending_report` | JSONField, null | null | The one immutable report body |
| `pending_created_at` | DateTimeField, null | null | |
| `attempt_count` | PositiveSmallIntegerField | 0 | Failures of the current operation |
| `next_attempt_at` | DateTimeField, null | null | Database due time |
| `lease_token` | UUIDField, null | null | |
| `lease_expires_at` | DateTimeField, null | null | |
| `last_success_at` | DateTimeField, null | null | |
| `last_sent_report` | JSONField, null | null | Exact body last accepted |
| `last_error` | CharField(32), blank | `""` | §5.6 |
| `deletion_requested_at` | DateTimeField, null | null | |
| `last_outcome` | CharField(32), blank | `""` | `deleted`, `unconfirmed`, `invitation_rejected` |

"Erase identity" means: `state=off`; empty `installation_id`,
`secret_ciphertext`, policy, destination, consent time, pending and last sent
report, registration, submission, due, lease, success, error and deletion
fields; keep `generation` and set `last_outcome`.

### 5.2 Blockers

Computed, never stored. Each stops enabling, approval and the listed traffic.

| Blocker | Condition | Stops |
|---|---|---|
| `hard_off` | `INSTALLATION_REPORTING_HARD_OFF` | All collector traffic, including deletion |
| `not_configured` | Origin, operator name, hosting region or privacy contact empty, or origin not a bare `https://host[:port]` | All collector traffic |
| `keys_unavailable` | `CREDENTIAL_ENCRYPTION_KEYS` missing or invalid, or the stored ciphertext cannot be read | All collector traffic |
| `policy_changed` | Identity exists and `policy_version` differs from `POLICY_VERSION` | Registration and reports. Deletion continues. |
| `destination_changed` | Identity exists and `destination` differs from the configured origin | All collector traffic. Never send a credential to another origin. |

`policy_changed` clears through **approve** (same identity, no invitation).
`destination_changed` clears only by restoring the origin, the expiry in §5.5
or a reset. Removing a blocker never creates consent.

### 5.3 Secret storage

`secret_ciphertext` uses the [ADR 0066](../adr/0066-stored-credentials.md)
ring and format (`accounts.credential_v1`). The authenticated context is
`[1, "installation_reporting.ReportingState", [installation_id, destination]]`.
The protected value is compact JSON with `credential` and `invitation`. A
confirmed registration rewrites it without the invitation. Disable and delete
never rewrite it, so they work without keys. Add the model to
`rotate_credential_key`, including `--check-only`, and update the
[stored-credentials spec](2026-12-stored-credentials.md). Backend and worker
need the same ring.

### 5.4 State machine

| From | Event | To and effect |
|---|---|---|
| `off` | enable | `registering`. New ID and credential, approval recorded, `generation+1`, due now. |
| `registering` | 201 or 200 registered | `active`. Set `registered_at`, remove the invitation, due now. |
| `registering` | 403 `invitation_invalid` or 409 `installation_conflict` | Erase identity, `invitation_rejected`. |
| `registering` | still unconfirmed 7 days after `consented_at`, not blocked | `stopped` / `registration_failed` |
| `registering`, `active` | disable | `stopped` / `withdrawn`, `generation+1`, drop pending report, due time and lease. With `last_submission_at` empty, erase identity instead. |
| `active` | 401 `invalid_credential` or 403 `installation_mismatch` | `stopped` / `credential_rejected`, drop pending report. Never re-register. |
| `active` | approve | `active`, record the new approval, `generation+1`, drop pending report, due now |
| `registering` | approve | As above, staying `registering` |
| `stopped` / `withdrawn` | approve | Resume the same identity: `active`, or `registering` while `registered_at` is empty. Clear `stop_reason`, record the new approval, `generation+1`, due now. |
| `registering`, `active`, `stopped`, `delete_failed` | delete | `deleting`, `generation+1`, drop pending report and lease, set `deletion_requested_at`, due now. With `last_submission_at` empty, erase identity instead, `deleted`. |
| `deleting` | 204 | Erase identity, `deleted`. |
| `deleting` | 7 days after `deletion_requested_at` without 204, not blocked | `delete_failed`. A new delete request restarts the 7 days. |
| `stopped`, `deleting`, `delete_failed` | 120 days after `last_submission_at` | Erase identity, `unconfirmed`. |

Enabling is allowed only from `off` and always creates a new identity with a
new invitation. After a withdrawal the admin can instead approve the current
disclosure again, without an invitation. If the collector has expired the
registration meanwhile, the next report gets 401 and stops. From `stopped` for
any other reason the admin first deletes, which succeeds even when the
collector no longer holds the registration.

Without a new approval the stopped credential is deletion authority only. 120 days is the collector's
90-day inactivity expiry plus 30 days of backup life, so nothing can remain by
then. Local erasure contacts nobody and runs despite blockers. If keys are lost
or the destination changed, the UI shows `installation_id` and the privacy
contact. After the operator confirms a deletion by ID, a
[reset](#59-management-commands) ends the wait.

**Delete during an unconfirmed registration.** With `registered_at` empty, send
`DELETE` no earlier than 10 minutes after `last_submission_at`. Otherwise a
`DELETE` could overtake a slow registration, receive 204 and leave that
registration behind. The collector bounds every request to 30 seconds.

### 5.5 Delivery

Celery task `installation_reporting.tasks.run_installation_reporting`
(`soft_time_limit=60`, no Celery retry) runs from
`CELERY_BEAT_SCHEDULE["installation-reporting"]` every 900 seconds. The command
in §5.9 runs the same tick. Each tick:

1. Under `select_for_update` of the row: apply the time-based transitions of
   §5.4 and expire a pending report older than 24 hours. Stop if there is no
   operation, a blocker applies, it is not due or a lease is live. Otherwise set
   a random `lease_token` with `lease_expires_at = now + 5 min`. For a report
   without a pending body, create one from current counts. Remember
   `generation`.
2. Release the lock. Immediately before the request, re-lock and verify lease,
   generation, state and blockers, then commit `last_submission_at` (not for
   `DELETE`). Release again and send.
3. Re-lock. Discard the result unless lease and generation still match.
   Otherwise apply it and clear the lease.

Admin actions never wait for a lease. A request already in transit may arrive.
Hard-off is read per process, so restart backend and workers to apply it.
Collector failures never raise out of the task and never touch startup, login,
billing or invoice paths.

Due times: after registration, immediately. After a successful report, 24 hours
plus a uniform jitter of ±30 minutes. After the n-th transient failure of a
report or registration: 15 minutes, 1 hour, 4 hours (±20%). After the third
retry, a report is dropped and the next is sampled in 24 hours, and
registration retries every 24 hours. Deletion retries at the same three delays
and then every 24 hours. A valid `Retry-After` in seconds raises a delay, capped
at 24 hours. No backlog: at most one pending report, resent with the same ID
and bytes until it is accepted, refused or 24 hours old. A tick after an outage
samples anew.

### 5.6 Transport and results

`config.net.resolve_destination(url, allowed_schemes={"https"})` and
`build_pinned_opener` with a redirect handler that refuses, per
[ADR 0055](../adr/0055-connect-to-checked-outbound-addresses.md). Public
addresses only, verified certificates, 5-second timeout for connect and each
socket operation, at most 1024 response bytes read. Headers: `Authorization`,
`Content-Type: application/json` and the fixed
`User-Agent: openzev-installation-reporting/1`. An installation whose HTTP
proxy is mandatory cannot report unless `NO_PROXY` includes the collector.

A result counts only with both the status and the exact body code of §6.2.
An intermediary's 401, 403 or 2xx page is a transient failure.

| `last_error` | Cause | Handling |
|---|---|---|
| `network`, `timeout`, `tls`, `proxy_required`, `redirect` | Transport | Transient |
| `rate_limited`, `server_error`, `unexpected_response` | 429, 5xx, anything unrecognised | Transient |
| `request_rejected` | 400, 413 or 415 with a §6.2 code | Report: drop it, sample again in 24 h. Registration: retry in 24 h. |
| `conflict` | 409 `report_conflict` | Drop the report, sample again in 24 h |
| `credential_rejected`, `invitation_invalid` | §5.4 | State change |
| `invalid_payload` | The local body fails the contract | Send nothing, retry in 24 h |
| `keys_unavailable` | Ciphertext unreadable | Blocker |

Success clears `last_error` and `attempt_count`. `last_success_at` records
accepted reports only. A deletion answered with anything but 204 is retried as
a transient failure. Never log bodies, credentials,
invitations or response text. Log events carry only a fixed message and an
error code.

### 5.7 Settings

| Name | Source | Default | Meaning |
|---|---|---|---|
| `OPENZEV_TELEMETRY_DISABLED` | env | unset | Any non-empty value other than `false`, `0`, `no`, `off` (case-insensitive) disables, so a typo fails closed |
| `INSTALLATION_REPORTING_HARD_OFF` | derived | | The variable above, or `DEBUG`. `config.settings_test` sets `True`. |
| `INSTALLATION_REPORTING` | `settings.py` literal | all empty | `ORIGIN`, `OPERATOR_NAME`, `HOSTING_REGION`, `PRIVACY_CONTACT`. No environment or UI override. |
| `POLICY_VERSION` | app constant | 1 | Independent of `schema_version` |
| `CREDENTIAL_ENCRYPTION_KEYS` | env | empty | Existing ring |

`DEBUG` covers development and test. Staging cannot be detected: its operator
must set the variable. The Compose files pass it through their env file. In the
Helm chart, `installationReporting.disabled` sets it on backend and worker, the
two processes that send; `extraEnv` may not override it.

### 5.8 Admin API

Base `/api/v1/installation-reporting/`. Every view sets
`authentication_classes = [CookieJWTAuthentication]` and
`permission_classes = [IsAdmin, NotWhileImpersonating]`. Setting the
authentication class is what refuses API keys: the default-deny key allowlist
covers only views in `accounts`. OpenAPI advertises `CookieJwtAuth` only.
Responses are `private, no-store`.

| Method and path | Body | Effect |
|---|---|---|
| `GET /` | | Status. No collector traffic and no state change. |
| `POST enable/` | `invitation`, `policy_version`, `destination` | §5.4, then one synchronous registration attempt |
| `POST approve/` | `policy_version`, `destination` | §5.4 |
| `POST disable/` | | §5.4. Works under every blocker. A no-op from other states. |
| `POST delete/` | | §5.4. Works under every blocker (the request waits). A no-op from `off` and `deleting`. |

Every success returns 200 with the status object. Errors use the
[coded shape](2026-12-api-error-codes.md): 400 `validation_error` for a
malformed invitation or missing field; 409 `reporting_blocked`,
`reporting_state_conflict` (enable not from `off`, approve not from
`registering`, `active` or `stopped`/`withdrawn`) or `reporting_disclosure_changed` (submitted policy or
destination is not current). `approve/` ignores `policy_changed` as a blocker.

```typescript
export interface InstallationReportingStatus {
    state: 'off' | 'registering' | 'active' | 'stopped' | 'deleting' | 'delete_failed'
    stop_reason: '' | 'withdrawn' | 'credential_rejected' | 'registration_failed'
    blockers: ('hard_off' | 'not_configured' | 'keys_unavailable' | 'policy_changed' | 'destination_changed')[]
    disclosure: {
        policy_version: number
        destination: string
        operator_name: string
        hosting_region: string
        privacy_contact: string
    }
    installation_id: string | null
    consented_policy_version: number | null
    consented_destination: string
    consented_at: string | null
    next_attempt_at: string | null
    last_success_at: string | null
    last_sent_report: InstallationStatisticsReport | null
    last_error: string
    deletion_requested_at: string | null
    authority_expires_at: string | null // last_submission_at + 120 days, when stopped, deleting or delete_failed
    last_outcome: '' | 'deleted' | 'unconfirmed' | 'invitation_rejected'
}

export interface InstallationStatisticsReport {
    schema_version: 1
    installation_id: string
    report_id: string
    release_version: string
    zevs_total: number
    zevs_enabled: number
    participations_total: number
    participations_current: number
}
```

No response ever contains the credential or invitation.

**Audit.** In the same transaction as the change, record
`installation_reporting.enabled`, `.approved`, `.disabled`,
`.deletion_requested`, `.reset` (category `governance`, target type
`installation_reporting`), with the actor and policy version. Omit the
installation ID, credential, invitation and payload. No event per heartbeat.

**Frontend.** `InstallationStatisticsSection` on
`/admin/system-settings?tab=privacy` contains `InstallationReportingPanel`
with disclosure, consent box, invitation field, status, last sent report,
blockers and actions. Confirm delete in a dialog. While `off`, any blocker
replaces the form; with `not_configured` one line says reporting is not
available yet, and the preview stays. Resume and approval show the disclosure
and an unchecked box without an invitation field. The collector's errors, the
states and the blockers are translated; `reporting_*` API codes are in
`translateApiError`. API functions live in `frontend/src/lib/api/auth.ts`, the query key is
`queryKeys.auth.installationReporting()`, mutations replace that entry with the
returned status, and copy uses `adminSystemSettings.installationReporting` in
every locale. The admin user-guide chapter gains a short entry in every
edition.

### 5.9 Management commands

| Command | Behaviour |
|---|---|
| `report_installation_statistics` | Run one tick (§5.5). Deployments without beat schedule it hourly. Exits non-zero only on a local error. |
| `report_installation_statistics --dry-run` | Print the body that would be sent (the pending report, else a new one; sample IDs without an identity) to stdout, state and blockers to stderr. No DNS or socket use, no writes. |
| `reset_installation_reporting --yes` | Delete the row without contacting the collector, under any blocker. Audit `.reset`. Without `--yes` it refuses. |

### 5.10 Backups, transfers and clones

- Add `installation_reporting.ReportingState` to `EXCLUDED_MODELS`. Logical
  backups, ZEV transfers and per-ZEV restores carry no reporting state.
- `restore_instance` leaves the live row untouched, so an old archive cannot
  undo a withdrawal. A fresh server starts `off`, must opt in again and counts
  as a new installation. This knowingly does not preserve identity across
  disaster recovery from a logical backup.
- A raw database copy or snapshot carries the state, and nothing automated can
  tell a clone from a recovery. Two copies with the same keys report as one
  installation.
- Operator procedure for a clone: before starting it, set
  `OPENZEV_TELEMETRY_DISABLED=true`, block egress or withhold the keys, then
  run the reset command. The original is unaffected.
- Restoring a raw dump in place rewinds the state and can undo a disable. Set
  hard-off before it and reset afterwards. A deleted registration stays
  deleted: its credential gets 401.
- Restarts and upgrades keep the identity.

## 6. Collector

A separate open-source repository with its own releases, migrations, image,
Compose setup and optional Helm chart. Stateless Django/DRF, a dedicated
PostgreSQL database, a daily purge job, health probes, managed secrets and
private Grafana OSS. No database, credential or business API shared with
openZEV.

### 6.1 Tables

| Table | Column | Type and constraint |
|---|---|---|
| `installation` | `installation_id` | uuid PK |
| | `credential_hash`, `invitation_hash` | char(64), SHA-256 hex, unique, not null |
| | `registered_at` | timestamptz not null |
| | `last_accepted_at`, `first_report_at` | timestamptz null |
| | `last_report_id` | uuid null |
| | `last_report_digest` | char(64) null, SHA-256 of the body as compact JSON with sorted keys |
| `snapshot` | `installation_id` | FK, on delete cascade |
| | `day` | date, UTC receipt day; unique with `installation_id` |
| | `received_at`, `release_version` | timestamptz, varchar(20) |
| | four counts | integer, check ≥ 0 |
| `invitation` | `code_hash` | char(64) PK |
| | `created_at`, `expires_at` | timestamptz, default lifetime 30 days |
| | `consumed_at`, `revoked_at` | timestamptz null |
| `health_hour` | `hour` | timestamptz PK |
| | `probes_ok`, `probes_total`, `accepted`, `duplicates`, `client_errors`, `server_errors` | integer, default 0 |
| `rate_window` | `key`, `expires_at`, `count` | one fixed limit window, unique on key and expiry |
| `journal_link` | `identity` | uuid, the journal that belongs to this database |
| `deletion_journal` (separate store, §6.4) | `installation_id`, `deleted_at` | uuid PK, timestamptz |
| `journal_identity` (separate store) | `identity` | uuid |

`invitation` rows do not reference installations. Purge them 30 days after
`expires_at`: an unknown code is refused like a consumed one. No table holds an
IP address, header or request body. A `rate_window` key names an installation or
a credential hash, so passed windows are removed when a new one starts.

### 6.2 Endpoints

| Request | Success | Errors |
|---|---|---|
| `POST /v1/installations`, bearer and registration body | 201 `{"code":"registered"}`; 200 same body for an identical retry | 403 `invitation_invalid`, 409 `installation_conflict` |
| `POST /v1/reports`, bearer and report body | 201 `{"code":"accepted"}`; 200 `{"code":"duplicate"}` | 401 `invalid_credential`, 403 `installation_mismatch`, 409 `report_conflict` |
| `DELETE /v1/installation`, bearer, no body | 204, held or not | |
| `GET /healthz`, `GET /readyz` | 200 | 503 |

Common errors: 400 `invalid_request` or `unsupported_schema_version`, 401
`invalid_credential` (missing or malformed header), 413 `too_large`, 415
`unsupported_media_type` (anything but `application/json`, or any
`Content-Encoding`), 429 `rate_limited` with `Retry-After`, 503 `unavailable`.
An error body is exactly `{"code":"…"}`, with no echo of input. No response
carries commands, configuration or URLs, and there are no redirects or
callbacks. An unknown path (404) or method (405) is `invalid_request`.

The credential header is checked first. Reports and deletions then take their
rate budget before the body is read; a registration takes its budget only once
its body is valid, so junk cannot use it up.

**Registration.** Treat an installation past inactivity expiry as absent. In
one transaction, if `installation_id` exists: 200 when both hashes equal the
request's (even after the invitation expired; no timestamp changes), else 409.
Otherwise lock the invitation by hash. It must exist and be neither consumed,
revoked nor expired; consume it and insert the installation, else 403. A
consumed invitation therefore registers nothing else and cannot bring back a
deleted installation. Never replace a credential.

**Report.** Lock the installation by credential hash (`FOR UPDATE`); absent or
expired gives 401. A different `installation_id` gives 403. If `report_id`
equals `last_report_id`: same digest gives 200 and changes nothing (no time,
no snapshot, even after midnight), another digest 409. Otherwise take server
time, upsert the snapshot for its UTC day, set the last ID, digest and
`last_accepted_at`, set `first_report_at` if empty, and return 201.

**Delete.** Lock as above, so it serialises against reports. If held, write the
journal entry durably, then delete the installation and snapshots and commit;
a failed journal write gives 503. A credential not held returns 204 too, so a
lost reply is retried safely. A request without a well-formed credential gets
401.

Only the last ID is remembered. Its limit: a copy of an older report, delayed
until after a newer one was accepted, would overwrite that day's snapshot. The
client never resends a replaced report and the server bounds request lifetime,
so this is accepted; the next report corrects it.

### 6.3 Limits

Server, proxy and database statement time out so that no request commits more
than 30 seconds after it arrives. The application rolls a change back when it
is older than 20 seconds, its workers time out at 25, and the operator limits
the hops in front to 30. Body limit 2048 bytes. Rate limits use a
shared store and no IP-derived key:

| Budget | Initial limit |
|---|---|
| Reports, per installation | 10 per hour |
| Deletions, per credential hash | 10 per hour |
| Registrations, global | 20 per hour |
| Authenticated reports and deletions, global | 600 per minute |
| Requests with an unknown credential, global | 120 per minute |

Separate budgets keep registration or invalid traffic from exhausting reports
and deletion. Tune them after the exhaustion tests. Invitations are the
admission control. Open registration needs its own review.

Operator commands: `create_invitation`, `revoke_invitations [--all]` and
`delete_installation <uuid>` (journaled, for support requests). An invitation
is printed once and stored only as a hash. Without `--all`,
`revoke_invitations` reads codes from standard input, never from arguments.
Further commands: `purge`, `replay_deletions [--journal-lost]`,
`init_journal [--replace]`, `grant_reader <role>` and `probe --url`.

### 6.4 Privacy, retention and restore

| Data | Kept for |
|---|---|
| Snapshots | 90 days after receipt |
| Installation rows | 90 days after `last_accepted_at`, or `registered_at` without a report |
| Encrypted database backups | at most 30 days |
| Deletion journal entries | 31 days, outliving the oldest backup |
| Health counters | 90 days |

Purge daily, and treat an expired installation as absent even before the purge.
Deletion is complete in live data at once and in backups within 30 days.

The journal lives in a separate database or volume that is never rewound with
the main database. Restore with ingress closed: load the backup, delete every
journaled installation, apply expiry, revoke all unconsumed invitations (the
backup may show consumed ones as unused), then open. If the current journal is
lost, expose no restored installation data. Registrations made after the
backup are lost and their clients get 401.

Both databases carry the same journal identity, set by `init_journal`. When they
differ, `/readyz` answers 503 and `replay_deletions` refuses;
`--journal-lost` deletes all restored installation data.

Reverse proxy, tunnel, ingress and application must each suppress source IPs,
forwarded headers, `Authorization` and bodies in access logs, error logs,
traces, metrics labels and error reporting. Verify with synthetic requests
carrying marker values, before launch and after every change to the path. Do
not use hosting that cannot meet this. The source IP is still received, and any
third party operating a hop is named in the privacy notice.

### 6.5 Metrics and dashboards

Grafana signs in as a role with `SELECT` on aggregate views only. The pilot
keeps no series beyond the 90-day data: views are computed from current rows,
so expiry and deletion also change past points. Say so on the dashboard. No
public dashboard or export. External probes are the `probe` command, run on a
schedule: it requests `/readyz` through the public address and counts the result
per hour. It sees the public path from wherever it runs.

For each completed UTC day `d`, the window is receipt days `d-6` to `d`. Each
installation's latest snapshot in it counts once.

| Metric | Definition |
|---|---|
| Reporting installations | Installations with a snapshot in the window, and its daily trend |
| Version distribution | Those snapshots grouped by `release_version` |
| ZEVs total / enabled, participations total / current | Sums over those snapshots. Never sum repeated daily rows. |
| First observed | Installations whose `first_report_at` falls on `d`. Not an installation date. |
| Version transitions | Consecutive retained snapshots of one installation with different versions, dated to the later one |
| Stopped reporting | In the window ending `d-7` and not in the window ending `d`. Not an uninstall. |
| Ingestion health | Per hour: successful/total external probes through the public path, and accepted, duplicate and failed requests |

Show the window, the coverage caveat of §1 and days with failed or missing
probes beside the adoption figures. Participations are billing relationships,
not unique people. Aggregates over very few installations reveal individuals,
so they stay private. A longer identifier-free series or a public export needs
a separate decision on minimum group sizes, differencing and suppression.

## 7. Launch conditions

`INSTALLATION_REPORTING` stays empty, and therefore nothing can be enabled,
until all hold:

1. Exact collector hostname, hosting region and privacy contact are decided,
   with the operator's published name, terms and privacy notice (retention,
   any third party in the request path, incident and deletion contact).
2. Log suppression is verified with synthetic requests on the real path.
3. A restore drill with journal replay and invitation revocation passes.
4. Rate-limit exhaustion, admission, deletion-race, midnight-retry and purge
   tests pass with synthetic installations.
5. All tests in §8 pass, operator procedures are written, and UI and guide are
   translated.

The release that fills the constants is the first that offers production
opt-in.

## 8. Test plan

Client, in `backend/installation_reporting/`:

| Module | Tests |
|---|---|
| `test_contract.py` (4) | `test_valid_examples_pass`, `test_invalid_examples_are_rejected`, `test_built_report_matches_schema`, `test_release_pattern_matches_config_release` |
| `test_api.py` (5) | `test_only_admin_sessions_have_access` (roles, API key, impersonation), `test_enable_requires_current_disclosure_and_invitation`, `test_each_blocker_refuses_enable`, `test_status_never_exposes_secrets`, `test_actions_are_audited_without_identity` |
| `test_state.py` (8) | `test_fresh_and_upgraded_installations_send_nothing`, `test_hard_off_parsing_and_zero_egress`, `test_withdrawal_stops_sends_and_late_results`, `test_only_a_new_approval_resumes_after_withdrawal`, `test_rejected_credential_never_reregisters`, `test_delete_retries_fails_and_expires_unconfirmed`, `test_delete_waits_after_unconfirmed_registration`, `test_policy_and_destination_changes_suspend` |
| `test_races.py` (2, PostgreSQL) | `test_concurrent_enables_create_one_identity`, `test_disable_does_not_wait_for_a_request_in_flight` |
| `test_delivery.py` (6) | `test_concurrent_workers_send_once`, `test_stale_lease_and_generation_are_ignored`, `test_retry_resends_identical_body_and_expires`, `test_intermediary_responses_are_transient`, `test_outage_does_not_raise`, `test_transport_is_pinned_without_redirects` |
| `test_commands.py` (2) | `test_dry_run_has_no_network_or_writes`, `test_reset_erases_without_network` |
| `test_recovery.py` (3) | `test_backup_excludes_state_and_restore_keeps_live_row`, `test_zev_transfer_excludes_state`, `test_key_rotation_and_missing_keys` |

Frontend, `frontend/tests/installation-reporting.test.ts` (5): consent box
unchecked and required, blocked states, payload and status display, disable and
delete flows, resume after withdrawal.

Collector repository:

| Module | Tests |
|---|---|
| `test_contract.py` (2) | `test_examples`, `test_contract_copy_matches_pinned_commit` |
| `test_registration.py` (3) | `test_identical_retry`, `test_invitation_is_single_use_even_after_delete`, `test_concurrent_consumption` |
| `test_reports.py` (4) | `test_duplicate_changes_nothing_across_midnight`, `test_same_id_other_content_conflicts`, `test_one_snapshot_per_utc_day`, `test_expired_credential_is_rejected` |
| `test_deletion.py` (3) | `test_delete_is_idempotent`, `test_delete_serialises_with_report`, `test_journal_failure_keeps_data` |
| `test_operations.py` (5) | `test_budgets_are_isolated`, `test_limits_and_error_bodies`, `test_purge_boundaries`, `test_restore_replays_journal_and_revokes_invitations`, `test_views_use_latest_snapshot_once` |

Deployment checks: the log-marker probe of §6.4, and the Compose and Helm
rendering with the hard-off variable.

### Acceptance criteria

The [acceptance criteria of #1034](https://github.com/splattner/openzev/issues/1034),
with identity preserved across restarts, upgrades and in-place restores but,
deliberately, not across recovery from a logical backup.

## 9. Risks and recovery

| Risk | Mitigation |
|---|---|
| Exact counts identify a small installation | Disclosure, private dashboards, 90-day detail, deletion |
| Fabricated reports | Invitations; treat figures as claims, not a census |
| Clone reports under one identity | Documented reset; cannot be detected automatically |
| Collector restore resurrects data or invitations | §6.4 procedure |
| Single self-hosted collector is unavailable | Bounded retries, visible probe coverage, no effect on openZEV |

Reverting the client leaves one table and no scheduled traffic. Remote data
expires within 90 days, plus 30 days in backups.
