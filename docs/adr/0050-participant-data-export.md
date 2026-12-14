# ADR 0050: Bind a participant export to one membership and its requester

- Status: Accepted
- Date: 2026-12-12

## Context

[#794](https://github.com/splattner/openzev/issues/794) brings together
billing, metering, delivery and audit data. A single account or party can
span several memberships. Meters can change hands. Annual statement jobs
permit viewers. Viewers can also [export a community for transfer](../specs/2026-08-zev-transfer-archive.md).
Management authority here governs who prepares a response to a participant.

## Decision

Reuse [ADR 0017](0017-async-export-jobs.md) with an explicit participant
binding on the job. Check management authority and the membership's ZEV
throughout the job's lifetime. Keep the owner of each job as its only reader.
Read the selected membership and related records in one database snapshot.
Use a dedicated field allowlist for each section. The [inbox](0045-delivered-documents-are-immutable-and-addressed-to-the-participant.md)
and the current invoice file are independent historical sources. Copy stored
bytes unchanged and explain omissions and field redactions in the manifest.
Use origin, recipient and token records to decide which originals to release.
A QR can be a drawing, so a text search cannot establish that a PDF is safe.
Never render a replacement.

## Consequences

Deleting a participant can sever access while the job remains available for
cleanup. A grant change during generation can cost the work already done.
The operator must check the manifest and review original files before handover.
Keep the shared media volume private. A download requires a successful
audit write before streaming. The event records a start, with no proof of receipt.

## Alternatives considered

A filtered whole-community transfer would inherit settings and import data
unrelated to disclosure. Joining by account or address would include other
memberships and miss historical records after an account change. Re-rendering
documents could alter history and even issue new credentials.
