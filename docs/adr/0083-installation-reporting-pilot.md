# ADR 0083: Invitation-only, opt-in installation reporting to a maintainer-run collector

- Status: Accepted
- Date: 2026-12-30
- Issue: [#1034](https://github.com/splattner/openzev/issues/1034)

## Context

The [local preview](0082-local-installation-statistics-preview.md) shows what
openZEV could measure but sends nothing. Answering adoption questions needs
consent, a persistent pseudonym, delivery and a collector. Each adds privacy,
recovery and abuse risks, and an installation database can be restored or
copied without the software noticing. The
[pilot spec](../specs/2026-12-installation-reporting-pilot.md) holds the
detail. Nothing is implemented yet.

## Decision

- The openZEV maintainer operates one collector, self-hosted on Kubernetes
  behind a reverse proxy with a tunnel in front. No hop or application logs
  source IPs, forwarded headers, `Authorization` or bodies. Hostname, region
  and privacy contact are launch conditions. No destination ships until set.
- Reporting is off until a platform admin opts in with a single-use invitation
  from the operator. A hard-off variable overrides consent.
- Reports carry exact counts, kept private, with 90-day detail retention and
  no long-term series.
- Logical backups, ZEV transfers and per-ZEV restores exclude all reporting
  state. A fresh server opts in again as a new installation. An in-place
  restore leaves the live state alone. The model has no foreign key to `User`.
- The client generates its installation credential. It is encrypted with the
  [`CREDENTIAL_ENCRYPTION_KEYS`](0066-stored-credentials.md) ring, bound to
  purpose, installation ID and destination. The collector stores its hash.
- Delivery is idempotent with one pending report on the client and the last
  report ID and digest on the collector. Deletion is idempotent, and a small
  journal reapplies it after a collector restore.
- An expired or rejected registration stops reporting until a new opt-in.
- The wire contract is JSON Schema and examples under
  `backend/contracts/installation_reporting/`, copied by the collector.

## Consequences

- A withdrawal cannot be undone by restoring an openZEV backup, and a clone
  made from a backup cannot report under the original identity.
- Recovery from a logical backup loses identity. Issue #1034 asked to preserve
  it across disaster recovery; this relaxes that. History shows one
  installation stopping and another appearing.
- Raw database copies keep the identity and need a manual reset. Nothing
  automated can distinguish a clone, and a separate deployment secret would
  not change that.
- Exact counts give exact totals but can identify a small installation. The
  consent text says so.
- Invitations cap abuse and enrolment at what the maintainer hands out, so the
  figures describe an invited pilot. Open registration needs its own review.
- One maintainer carries availability, backups, deletion requests and incident
  response.
- Losing the key ring blocks reporting and confirmed deletion. Remote data
  still expires.

## Alternatives considered

- **Keep identity in backups.** Meets disaster recovery, but an old archive
  could undo a withdrawal and a test restore would report as production.
- **A separate deployment secret kept outside backups.** One more key to
  manage. With the state excluded from logical backups it adds nothing, and a
  raw copy that includes the deployment configuration copies it too.
- **Open registration with a global limit.** Easier to join, but anyone could
  fill the budget or fabricate installations without an identity to revoke.
- **Bucketed counts.** Harder to single out an installation, but still
  linkable through the stable ID, and no exact totals.
- **A 90-day receipt per report.** Detects any old replay, but the client only
  ever resends its single pending report.
- **Deletion receipts kept for authenticated retries.** Answering 204 for an
  unknown credential makes retries safe without them.
- **Hosted or proprietary analytics.** The issue requires open,
  self-hostable components and a closed payload.
- **A collector inside openZEV.** It would give the business application a
  public unauthenticated write path and couple their data and releases.
