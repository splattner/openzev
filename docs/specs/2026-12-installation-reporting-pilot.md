# Feature spec: Voluntary installation reporting pilot

- Spec ID: SPEC-2026-12-installation-reporting-pilot
- Status: Draft · Scope: Major · Type: Feature · Owners: Core maintainers
- Created: 2026-12-30
- Related: [#1034](https://github.com/splattner/openzev/issues/1034), [ADR 0082](../adr/0082-local-installation-statistics-preview.md)
- Impacted areas: Administration, operations, backups and a separate collector

## 1. Proposed scope

Measure recent voluntary participation, version adoption and installation
sizes. Only the [local preview](2026-12-installation-statistics.md) exists.
All policies, retention periods, responsibilities and deployment choices
below need approval. No production operator or endpoint has been appointed.

## 2. Consent and authority

Keep a separate installation singleton outside `AppSettings`. Its absence
on new and upgraded systems means disabled. An unchecked option for signed-in
platform admins explains purpose, named operator, jurisdiction, HTTPS origin,
daily frequency, exact payload, persistent pseudonym, source IP, retention,
withdrawal and deletion limits. Declining has no functional consequences.

Require explicit confirmation of the current policy and destination and the
absence of a deployment veto. Suspend sends after changes to policy, destination,
payload scope or precision until fresh approval. Version policy separately
from the wire schema. Audit consent, withdrawal, reset and deletion requests
locally with actor and policy version. Omit credentials, payloads and routine
heartbeats. Show admins status, last success, coarse errors and deletion state.

- Default `enabled` to false and authorization generation to zero. Keep policy,
  destination, consent time, identity, credential, deployment binding, due time,
  lease, last success, error and pending deletion fields initially empty.
- Only after approval generate a random installation UUID and a high-entropy
  credential encrypted using a separate deployment secret. Never derive them
  from a host, URL, account, machine ID or Django secret.
- Missing secrets, unknown policy or invalid configuration block registration
  and reporting. `OPENZEV_TELEMETRY_DISABLED=true` blocks all collector traffic,
  including deletion retries, in every process. Force this in development,
  test and staging. Preserve local preview and withdrawal. Removing a veto
  never creates consent. Defer unattended opt-in pending an explicit audit model.

## 3. Payload and disclosure

Use the [eight version 1 fields and counting rules](2026-12-installation-statistics.md#3-version-1-contract-and-counting)
with the installation UUID and a fresh random UUID per report. Reject both
sample IDs. Use the preview's release grammar and one consistent database
snapshot. Explain that daily counts and report IDs change. Incompatible changes
require a new schema version. Exclude client timestamps and extra metadata.

Exact counts allow summing the latest reports. Buckets prevent exact totals
and still permit linkage. Disclose how a rare combination of version, counts
and stable ID can identify a deployment. Keep exact counts private and offer
no anonymity guarantee. Operators who decline stay local.

## 4. Recovery, cloning and withdrawal

- Preserve identity on restart and upgrade. Full backups may contain encrypted
  reporting state. Keep the deployment secret outside backups. Exclude all
  reporting state from ZEV transfers and per-ZEV restores.
- Restore with egress blocked, workers stopped and hard-off set. Invalidate
  approval, leases and queued sends even after a raw database restore. For
  recovery retire the old deployment, verify the original secret and require
  fresh admin confirmation. A stale backup cannot reinstate consent.
- A database copy cannot distinguish recovery from cloning. Copying both
  database and secret defeats automated detection. For clones erase all local
  reporting and deletion state without contacting the original, provision a
  fresh secret and require new approval.
- Disable locally in one transaction. Increment the generation, cancel due
  work and discard queued reports. A request in transit may arrive. Retain
  encrypted deletion authority for the disclosed retention window.
- Offer a separate **Disable and delete** action. Stop sends and persist only
  deletion authority and status. Retry transient failures with bounded backoff
  for seven days, then show failed with manual retry. Hard-off leaves deletion
  visibly pending. Block re-enrolment while pending. On confirmation erase
  credentials and identity.
- If proof is lost or a deletion receipt has expired, show **unconfirmed**,
  the expiry policy and a support contact. A timeout never confirms deletion.
  Allow fresh opt-in only after operator confirmation or expiry of the detail
  and backup retention windows measured from the last possible delivery.
  At expiry erase the old identity and retain the unconfirmed outcome.

## 5. Delivery and collector contract

A daily Celery job with jitter and an operator command share a database
claim. Under a short row lock check due time, consent and binding, then claim
an expiring lease and generation. Release the lock before network calls.
Recheck authority before every attempt and verify lease and generation again
before recording results. Keep outages off startup, login, billing and invoice paths.

Use a fixed reviewed HTTPS origin, certificate verification, no redirects,
two-second connect and five-second read timeouts. Retry timeouts, 429 and
5xx up to three times with jitter and bounded Retry-After. Keep one immutable
pending report for at most one day. Discard expired work and sample again.

| Collector request | Behavior |
|---|---|
| `POST /v1/installations` | Register UUID and installation-specific bearer credential after consent. Store only its hash. Allow identical proof to retry. Never replace a credential by ID alone. |
| `POST /v1/reports` | Authenticate, match the ID and validate v1. Return 201, 200 for an identical retry, or 409 for ID reuse with different content. |
| `DELETE /v1/installation` | Delete the authenticated installation. Serialize against submissions, revoke access and remove registry, snapshots and report receipts. Return 204. Retain a short-lived credential-hash receipt for authenticated retries and replay protection. |

Reject unknown or duplicate keys, missing fields, unknown schemas, invalid
versions or UUIDs and bodies over 2 KiB. Counts must be integers in
0–2,147,483,647, excluding booleans. Subsets cannot exceed totals. Zero enabled
ZEVs require zero current participations. Return bounded errors without echoes.
Forbid callbacks, remote commands, shared client secrets and executable responses.

Atomically record a unique `(installation_id, report_id)` receipt with digest
and server time and upsert the latest snapshot per installation and UTC receipt
day. A duplicate must never advance time or replace a newer observation, even
across midnight. Reports are untrusted claims. Limit submissions globally and
per installation. Budget registration separately to protect existing reports
and deletions. Before rollout test exhaustion and choose admission controls
such as single-use invitations for the pilot without retaining IP-based keys.

## 6. Deployment, privacy and retention

Propose a separate open-source collector repository with its own releases,
migrations, images and Compose setup. Use stateless Django/DRF, dedicated
PostgreSQL, scheduled SQL aggregation and expiry, health probes, managed secrets
and private Grafana OSS. Optional Helm deployments can use an existing Kubernetes
cluster. Participating installations need no inbound service or cluster. Share
no database, credentials or business API with openZEV.

Maintainers would own protocol compatibility. The deploying organisation
would fund and operate the service, publish region, terms and incident,
privacy and deletion contacts, and own restores and abuse prevention.
Provide no default destination. HTTPS ingress sees source IPs. Suppress or
redact IPs, forwarded headers, authorization, request bodies, identifying
URLs and trace attributes across proxies, CDN, application, infrastructure
logs and error reporting. Verify with synthetic requests before launch and
after changes. Reject hosting that cannot meet the policy.

Purge daily. Expire snapshots and report receipts after 90 days, inactive
registrations after 90 days and deletion receipts after 14 days. Limit
encrypted backups to 30 days. Keep a minimal deletion journal covering the
oldest backup. Replay it and apply expiry before exposing any restore. Expire
journal entries afterwards. Disclose residual backup lifetime.

## 7. Analysis and launch gates

For each completed UTC day use the seven UTC days ending at the next midnight,
exclusive. Take each installation's latest accepted snapshot once. Count
installations, sum the four metrics and group by latest version. Derive
observed transitions between daily snapshots only. Track first observations
and ingestion health. First seen does not prove installation time. Silence
may reflect withdrawal or outages. These figures establish neither fleet
size, UI reachability nor human activity.

Restrict a read-only dashboard role to aggregate views for maintainers.
A single volunteer's totals can reveal its exact report. Adjacent windows
can reveal a single change. Require approved minimum group sizes and protection
against differencing across windows and version groups before retaining any
identifier-free series for up to 24 months. Until then treat all aggregates
as detail subject to 90-day expiry and recomputation on deletion. Disclose
that qualifying aggregates may be irreversible. Public exports require
separate review of rounding and small-cell suppression.

1. Obtain operator acceptance and test isolation, admission limits, strict
   validation, retries across midnight, deletion races, log redaction, small
   groups, purge and restored-backup deletion with synthetic installations.
2. Require client tests for zero egress on fresh installs, upgrades, hard-off
   and withdrawal, concurrent workers, stale leases, outages, transfer exclusion,
   raw restores, clone reset, lost deletion replies and credential expiry.
3. Verify end-to-end coverage and publish operator procedures and translated
   instructions before offering production opt-in.
