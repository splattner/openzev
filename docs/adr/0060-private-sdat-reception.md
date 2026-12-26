# ADR 0060: Separate SDAT custody, tenant delivery and consumption

- Status: Accepted
- Date: 2026-12-23

## Context

Several communities can authorise the same receiver EIC. One XML document may contain
blocks for several communities. The existing reading importer records details in a
tenant-visible protocol. The transport may retry independently of document processing.

## Decision

Keep the original in bounded private database chunks. Use a tenant-independent receipt
for central pickup. A web session names exactly one target. Verify every block against
independent, dated authority before publishing any tenant delivery. Use local UUIDs and
a manifest of ordered block hashes to reproduce each selection from the sealed source.

Poll each authenticated mailbox once. Its routes distinguish senders, roles,
processes and profiles. A header selects a candidate within that mailbox.
An independently authorised pickup can replace an identical, unconsumed web
submission to survive the loss of the uploader's access.

Workers receive opaque keys. The database owns progress, leases, retry deadlines and
the consumption result. Recheck authority and the delivery identity at publication.
Commit the local result, provenance and audit together. Each consumer applies its own
profile rules. See the [reception specification](../specs/2026-12-sdat-reception.md).

Prove the whole original once and create all its deliveries together. From then on
each community confirms its metering points and imports on its own.
Every publication rechecks only its own blocks. One community's missing mapping,
revoked mandate, disabled account or restore must not hold up another community's readings.

Take the [identity lock](0042-meter-identity-and-history-write-boundary.md) to create
deliveries, not to import them. Writing a large delivery can take minutes, and every
metering point edit in the installation waits for that lock. Publication therefore writes under
locks of its own community: the exclusive
[participant-link lock](0049-coordinate-participant-links-and-invoice-numbering.md),
the ZEV key-share lock, the billing lock and the affected points. The first lets concurrent
invoice and credit numbering finish before publication needs the ZEV row.
Check authority and meter identities before writing. Check them again under route,
receipt, delivery and ZEV row locks just before the commit, and roll back on any change.
Parse and prepare outside these locks.
Receipt admission takes its own advisory lock before any row lock.

Limit web reservations per community and in total, separately from pickup. An uploader
cannot exhaust a shared route, and pickup always keeps half of the storage.

Delete the original once every delivery was imported without error. The readings and
their provenance remain. Keep originals with a rejected or unfinished delivery for 30 days.

## Consequences

Web and worker processes can share custody without a public file route or a second
permanent copy for each tenant. A revocation during the write discards finished work.
As with manual imports, an edit to a metering point that is being imported waits for the
import while holding the identity lock, and other edits then queue behind it. Edits to
any other point proceed.
Provision database storage and WAL capacity for the retained input, plus a private
temporary volume for remote pickup. Instance backups and community transfers exclude
these operational records. Arrange separate retention where evidence must outlive them.

## Alternatives considered

- Public media storage makes downloads addressable independently of current authority.
- Importing each matching block immediately can commit readings before a foreign last
  block or failed gzip checksum invalidates the message.
- Requiring a shared private filesystem adds mount, coordination and cleanup requirements
  to deployments where the API and worker already share PostgreSQL.
