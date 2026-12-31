# Feature spec for automatic SDAT reception

- Spec ID: SPEC-2026-sdat-reception
- Status: Implemented for reception and the E66 readings consumer
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-12-23
- Impacted areas: metering, async processing, infrastructure, audit
- Related ADRs: 0010, 0027, 0031, 0041, 0042, 0055, 0056, 0057, [0060](../adr/0060-private-sdat-reception.md)

## 1. Boundary and evidence

A receipt proves custody. A tenant delivery proves the selected blocks came from one authorised original.
Neither establishes billability. See the [transport evidence and operator decisions](2026-12-sdat-reception-sources.md).

The [readings importer](2026-03-metering-import-and-quality.md#42-sdat-ch-ebix-xml-importer)
processes authorised E66 1p6 and 2p0 projections for E88 and C38 under billing locks.
Reception can route E31 documents. Their consumer must qualify the full profile
before writing results. C40 goes to a separate settlement handoff. Until its consumer
exists, operators cannot provision C40 routes.
Reception resolves direct points only. LEG settlement must verify boundary links,
membership and monthly eligibility before billing. Energy allocation, invoice
holds and market acknowledgements are outside reception.

## 2. Reception and authority

The [operator contract](2026-12-sdat-transport.md) defines channel settings,
credentials, route and mandate formats, proof registration and revocation.
Use the platform EIC by default and a separate route for a dedicated receiver.
A shared EIC grants no access by itself. Only trusted adapters may submit mixed
messages. Managers and admins may submit for one tenant. Viewers may inspect
local status. Participants have no access.

Keep originals in private database chunks shared by the API and workers.
Exclude them from public media, transfers and automatic restores.

### Records and clocks

Migration `0014_sdat_reception` adds six private tables. All primary keys except
the chunk key are random UUIDs. Proof references are unique per route. Several
profiles can share one mailbox. See the [route constraints](2026-12-sdat-transport.md#operator-provisioning).

| Record | Invariant |
| --- | --- |
| `SdatRoute` | Web disabled by default. Bind parties, roles, document type, process, profile and validity. Track revocation, next poll and last poll error. |
| `SdatMandate` | Bind a route and ZEV to a reference, source, direction, community identity, inclusive supply dates and authority interval. Partitioning defaults to false. |
| `SdatReceiptProof` | Bind an operator reference, route, ZEV, original SHA-256, transmission and actual receipt times. The UUID is the web reference. |
| `SdatIntake` | Unique route and transport ID. Pin channel and, for a web proof, its reference. Only a web intake has a ZEV, uploader and declared civil period. Record byte length, SHA-256, offset, state, error, revision, attempt, token, due time, expiry and purge time. Keep document key or pointer to the previous receipt on duplicate. |
| `SdatChunk` | Unique intake and byte offset with binary data and individual SHA-256. Delete with the intake. |
| `SdatDelivery` | Unique intake and ZEV with stable ID, scoped digest, ordered manifest, mapping proposals and consumer. Keep attempt count, next attempt, error category, completion time and result UUID independently of reception. |

`created_at` dates the reservation. `sealed_at` records completion of the verified copy.
`received_at` records trusted gateway receipt, completed pickup or web sealing unless
independent evidence supplies the earlier receipt. `transmitted_at` stays null without
evidence. A user-entered date never establishes receipt. `source_creation` comes from
the message. `consumed_at` belongs to the individual result.

Require creation ≤ exchange ≤ receipt. For edition selection only, use receipt in the
absence of a proven transmission. In Swiss civil time accept 1p6 E66 and 1p3 E31
from 24 March 2026 to 12 April 2027 inclusive and unversioned 2p0 roots from
13 April 2027. Older editions cannot be routed. Require live authority from exchange
through processing, with an inclusive start and exclusive end. A delayed web receipt
must match the proof's ZEV, route and exact bytes. It conveys no billing eligibility.

### Complete routing

1. Check a single UTF-8 XML document in the Strom namespace. Stream plain input or
   one complete gzip member with checksum. Reject trailing members, DTDs, external
   entities and processing instructions. Process in 64 KiB increments and bound
   unfinished tokens, namespace declarations, allowed attributes and nesting.
   Keep at most 10,000 blocks, 200,000 elements per fragment, 256 characters per
   scalar and 8 MiB per canonical fragment. Ignore schema locations. The closed
   routing grammar checks structure and identity. For E66 validate the header
   and every block against the ordinary importer's offline XSD for its edition
   before routing. Each sequence permits one header and any positive number of independent blocks.
   Validate one canonical header/block pair at a time. An invalid final block
   withholds the whole document. E31 has routing checks only.
   Consumers own full profile qualification and value checks.
2. Require matching route fields, document status 5 or 9, unique block IDs and
   positive half-open intervals inside the header period. The declared web period
   must cover the header. For E66 accept one consumption or production source.
   E31 uses the grid-area Y-code and E17 for consumption or E18 for production.
   C40 additionally requires the exact community ID and CT01 or CT02.
   Reject a document with exchange metering points as `exchange_point`. New Import
   skips such blocks.
3. Require exactly one live mandate per block covering its entire civil period.
   Reject disabled communities. A web submission must resolve entirely to the named
   ZEV, including for a multi-ZEV manager. Central splitting requires permission on
   every grant used. Any ambiguity stops publication of the entire document.
4. Resolve E66 meter IDs and aliases globally. Reject foreign, ambiguous and
   direction-incompatible matches. For an independently authorised unknown source
   create one proposal per ZEV, source and direction. Hold only that ZEV's delivery with
   the consumer error `mapping`. A manager
   can confirm an existing local point of the same direction or bidirectional type.
   Keep that choice only on this delivery. Release the delivery after its last
   confirmation. E31 needs no point.
   A source on the community's [list of non-imported IDs](2026-03-metering-point-management.md#312-non-imported-ids)
   needs no point either. Mark its blocks `skip` in the manifest and let the importer leave them
   out. Schema, block ID and mandate checks still apply to them. The list wins over an
   earlier confirmation and never applies to C40 blocks. Recording or removing an ID
   repeats this step at once for unfinished deliveries that contain it. A waiting
   delivery is thereby released, or asks for the source again after a removal.
   If a source no longer leads to the recorded point, hold the delivery as
   `mapping_changed`. Once a manager retries, match every source again. A current ID or
   alias wins over an earlier confirmation. Ask again for each source without a point.
   Refuse with 409 if a source now belongs to another community or has the wrong direction.
5. Store the original zero-based ordinal, SHA-256 of canonical block XML, source,
   direction, community ID and type, first and last civil dates and
   resolved point UUID where applicable. Leave out the mandate, so a renewed one
   covers unfinished work. The scoped SHA-256 covers the ASCII prefix
   `openzev-sdat-blocks-v1`, one NUL byte and the ordered binary block hashes.
   Reproduce the selection from the original before use. No public raw download exists.
6. Use SHA-256 of the NUL-separated sender, receiver and document ID as a unique
   document key. Authorise before testing for duplicates. Equivalent sealed bytes
   and identical ordered block hashes per community normally yield another receipt
   and no new result. A fresh, independently authorised central pickup can replace
   a web submission or a copy on a revoked or expired route when no community has
   a committed result. Atomically mark the old receipt duplicate, discard its
   pending work and resolve the new pickup from scratch. Never transfer authority,
   mappings or receipt times. Hold conflicting bytes or a changed partition as
   `document_conflict`. If only some communities finished and the original was
   purged or its route retired, hold the replay as `document_pending`. Accept an
   expired document again if no community has a result.

## 3. API and delivery

All paths below are relative to `/api/v1/metering/sdat-intakes/`. Require
`IsAuthenticated`, `HasZevAccess` and the effective target permission. Use
`ApiKeyRateThrottle` and additionally `ImportThrottle` for creation. Return 404
for hidden objects. Web keys identify an intake. Central keys identify only
the authorised tenant delivery. The uploader alone may append and seal.

| Operation | Request and result |
| --- | --- |
| GET collection | Require `zev_id`. Return `routes` with id, process, document type, profile and sender for eligible writers. Return up to 50 web receipts and 50 visible central deliveries. Prioritise mapping holds within each group, then newest first. |
| POST collection | Submit `zev_id`, `route_id`, inclusive dates `period_start` and `period_end`, positive byte `length`, lowercase hex `sha256` and optional `receipt_ref` UUID. Return 201 with status. |
| GET `<uuid>/` | Return scoped status. |
| PUT `<uuid>/chunks/` | Send binary `application/octet-stream` with `Content-Range: bytes start-end/total`, exact Content-Length and `X-Chunk-SHA256`. Accept the next range or an identical retry. Return 200 and current offset. |
| POST `<uuid>/complete/` | Check the received length, seal once and enqueue. Inspection verifies the declared SHA-256 and rejects a mismatch as `checksum`. Return 202 with Location. |
| POST `<uuid>/cancel/` | Allow a manager to cancel web staging, queued work, inspection, failed reception or an unfinished delivery with a consumer error, including `mapping`. Invalidate the attempt, purge and release the document. Return 200. |
| POST `<uuid>/resume/` | Restart failed web inspection, an exhausted readings worker or a delivery held as `not_authorised`, `uploader_access` or `mapping_changed`. Match its sources to current points. Return 202 with Location. |
| GET or POST `<uuid>/mappings/` | Read local unresolved proposals. Submit `proposal_id` and `point_id` UUIDs to confirm. Return 202 with Location. |

`SdatIntake` status includes id, state, error, actions, length, offset,
chunk_limit, upload_sha256, received_at, processing, proposals,
consumer_error, consumed_at and result_id. Expose the upload digest
only while the caller can append. Central status substitutes zero counters
and an empty reception error. Report a stored delivery with open proposals as state
`needs_mapping` without a consumer error. Set `processing` only for pending readings on a stored delivery.
Use `actions` for retry availability. C40 has no consumer retry. Retain local
completed outcomes after route expiry and early purge, for central deliveries until the
retention date. Hide central quarantine and unfinished central work with expired
authority. An action may race
with revocation. Recheck current permissions on the server. Malformed input,
denied authority, conflicts, size limits and capacity return 400, 403, 409, 413
and 429 respectively. Display localised messages without raw diagnostics.

A rejected web submission carries one of these codes. The uploader can act on each.

| `error` | Cause |
| --- | --- |
| `checksum` | The received bytes differ from the declared digest |
| `invalid_gzip`, `invalid_xml`, `invalid_envelope`, `invalid_schema` | Not a valid delivery |
| `file_too_large`, `xml_limit` | A [size or structure limit](2026-12-sdat-transport.md#receipt-retry-and-capacity) |
| `exchange_point` | Exchange metering points |
| `wrong_route` | Parties, roles, process or profile differ from the route |
| `wrong_edition` | The edition was not valid at exchange |
| `wrong_period` | The header period exceeds the declared dates |
| `future_document` | Created after its exchange |
| `uploader_access` | The uploader can no longer manage the community |
| `routing` | Every other refusal, including missing authority and conflicting documents. Never say which |

An unfinished delivery on hold carries one of these consumer errors. Retry all but
`mapping` every hour.

| `consumer_error` | Cause and way out |
| --- | --- |
| `not_authorised` | Check community activation and the mandate on the live route. A retired route requires [a fresh submission](2026-12-sdat-transport.md). |
| `uploader_access` | The uploader of a web delivery can no longer manage the community. Restore the access, or let another manager cancel and upload again. |
| `mapping_changed` | A source no longer leads to its recorded point. Correct the point or retry to assign it again. |
| `mapping` | Sources await confirmation. Shown as state `needs_mapping`. |

### Capacity and recovery

- Reserve declared lengths serially under one advisory lock, taken before any row lock.
  Allow at most 10,000,000,000 unpurged bytes in total. Separate web and pickup limits
  keep one community from blocking others on the route and keep half the total for pickup.

  | Limit on unpurged receipts | Web, per community | Pickup, per route |
  | --- | --- | --- |
  | Simultaneous uploads | 4 | 8 |
  | Receipts | 500 | 4,096 |
  | Bytes | 1,000,000,000, and 5,000,000,000 for all web receipts | 2,000,000,000 |

- Limit each session to 512 chunks of at most 4 MiB.
  This keeps each request below the 10m nginx default and the chart's 50m ingress
  setting. Allow the range and digest headers on configured CORS origins.
  Verify the effective ingress limit before use.
- Apply the [file and expansion limits](2026-12-sdat-transport.md#receipt-retry-and-capacity)
  to all channels. Abandon incomplete web sessions after 24 hours. Remote pickup
  can continue a partial copy or restart after expiry with the same digest.
- `receiving` becomes `queued` on seal. Use the row as a durable outbox and publish
  only ID and revision after commit. `process_sdat_intake` claims `inspecting` with
  a random token and a 15-minute lease renewed after each chunk. Allow four
  active inspections globally and one per route. Check token and deadline again
  at publication under the meter identity, route, intake, mandate and ZEV locks.
  Outcomes include `stored` and `duplicate`.
- A permanent envelope or routing error yields `rejected` and immediate purge
  on web, or private `quarantined` on central pickup, where the audit event has the
  exact code. Unexpected failures retry after one, two and four minutes, then enter `failed`.
  Ignore stale messages. A lost worker can be replaced after lease expiry.
- Every 60 seconds `sweep_sdat_intakes` handles up to 100 expiries, 100 due
  inspections and ten due readings deliveries, then schedules due configured
  mailboxes. Reserve all routes at the endpoint for 15 minutes and schedule
  the next poll two minutes after success or ten minutes after a failure. Poll, inspection and readings tasks have soft
  and hard deadlines of 780 and 840 seconds. Keep one account per endpoint.
- Delete sealed bytes once every delivery of the original has been imported without
  error, and otherwise after 30 days, including quarantine. Delete duplicate
  copies immediately. Purging a receipt that was never stored removes its deliveries
  and releases the document key. Purging a stored receipt keeps manifests and
  receipt metadata, removes the proposals of unfinished deliveries and marks those without
  an error or on hold as `original_expired`. Release the document key unless a
  community has a result.
- Log each unexpected failure with the receipt or delivery UUID and exception class only.
  [Alert operators](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
  about quarantine, exhausted attempts and a second failed poll in a row.
- Stop polling and workers before rollback. Reversing `0014` drops all six tables.
  Committed readings, import logs and audit events survive. Follow the [restore rules](2026-09-backup-and-restore.md#sdat-reception-exclusion)
  and reconcile any outstanding work before re-enabling transport.

### Consumer transactions

Revalidate the original digest and this delivery's own manifest, authorisation
and meter identity before publishing. Another community's revocation, disabling,
missing mapping, restore or failure has no effect. Prepare outside the final write transaction.
In that transaction recheck the snapshot under the community's own locks, write the
database effects, recheck the snapshot under row locks and record a result UUID
and audit together. Never take the global meter identity lock. On replay return the previous result UUID.
A failed commit or a change found by the second check rolls back everything.

- `consume_sdat_readings` handles E88 and C38 via `consume_readings`. Build a
  canonical E66 projection in the received edition, capped at the ordinary importer's
  100 MiB limit for expanded files. That is about 370 metering points for one month of
  quarter-hours.
  `prepare_sdatch` uses the offline schema and existing value checks. For the
  protocol use the scoped UUID as delivery ID and filename stem, replace block
  IDs with UUID5 derived from that UUID and the local index, and omit party fields.
  Commit using the authorised point map under normal billing locks. Classify
  oversized projections and ordinary rejection as `projection_too_large` and
  `readings_rejected`. On `not_authorised`, `uploader_access` and `mapping_changed`
  keep the delivery, reset its attempts and try again every hour. Report a changed original or manifest as `checksum`.
  Reserve attempts under a delivery row lock for 15 minutes, with up to
  four before `consumer_failed`. Discard stale results and failures. Follow
  [ADR 0060](../adr/0060-private-sdat-reception.md) for publication lock order.
  Emit the ordinary [import notifications](2026-11-notification-center.md#43-producers-call-sites)
  after commit, once per new result.
- C40 remains pending for the trusted `consume_settlement(delivery_id, zev_id, prepare)`
  integration. Verify the whole original first. On a second pass supply only
  `(Block, point_id)` pairs in order, with null point for E31. `SettlementDelivery`
  carries delivery, ZEV and route UUIDs, channel, optional
  transmission time, scoped SHA-256, profile, document type, status, source
  creation and receipt time. The preparer must exhaust the iterator without
  publishing and return a zero-argument database commit function returning
  a UUID. No settlement task, price calculation or market response runs here.

## 4. Acceptance

The backend test modules cover intake (49 test functions), envelope (11),
delivery (24), provisioning (10) and transport (13), before parametrisation.
Exercise wrong EIC, expired or revoked grants, foreign final blocks, mixed
files with and without permission, duplicates over two channels, changed
content, worker loss, delayed proof, mapping, cancellation, cleanup, bounded
expansion and damaged gzip. Exercise both consumer isolation and transactional
rollback. Cover renewed mandates, replacement after route expiry or revocation,
stale jobs, repartitioning and partial results, a sibling's missing mapping, revocation or restore, a lost
uploader, changed points, reservations by one community, edits and revocation during a write, early purge, a failing
mailbox file and operator alerts. Browser unit coverage includes upload (4) and inbox (14). Check
desktop and narrow layouts and the confirmation flow with a synthetic file.

Before enabling a real route, exercise full-size payloads, gateway identity,
real TLS, SSH pins, revocation, quota alarms, retention and recovery with
the operator. The source note records decisions that require an agreement.

## Frontend reception on the import history page

`ImportsContent` mounts `SdatInboxPanel` for a selected community and account after scope
loading. The disclosure disappears when there are neither visible receipts nor usable
routes. Scope, account or write-capability changes remount it and abort pending browser
writes. Query keys include all three dimensions. A list error hides cached receipts.
Viewers can check status and open accessible import protocols. Disabled communities cannot submit through this panel.

A writer selects a route and inclusive civil dates, optionally enters an operator-issued
receipt UUID and chooses one XML or gzip file. `uploadSdat` reads at most 4 MiB at a time,
computes SHA-256 incrementally, then sends sequential binary ranges bounded by the server
chunk limit with their own SHA-256. No filename is sent. Reselecting an incomplete upload
requires matching length and full digest before continuing at the accepted offset.
Pausing stops browser requests. Show the first eight characters of the scoped
UUID. Confirm cancellation against this reference before deleting staged data.
Preserve form values when reservation fails and translate safe errors.

Poll queued and inspecting receipts and pending readings every three seconds.
Refresh reading queries on new results. Manual refresh also updates import history. A non-null `consumed_at` means processing finished. For
`readings_rejected` show the translated rejection outcome from the protocol.
For `not_authorised` show that the delivery waits for approval, for `uploader_access`
and `mapping_changed` that it is on hold. Below the status of
unfinished or rejected items translate the codes above, `projection_too_large` and
`original_expired` into the next step. Point to the operator for any other failure.
Other completed deliveries show the completion message. Show processing failure
only for an error without completion. Offer **Open protocol** when a completed
result UUID matches a log in the selected community's accessible history.
Expose only advertised write actions. Mapping offers existing local points of the
matching direction or bidirectional type. Show both full identifiers in a confirmation
dialog before submitting the selected proposal and point IDs. **Do not import** instead records
the source as a non-imported ID after a confirmation that names its lasting effect.
Re-read the scoped list after mutations. Never render raw server errors or XML.
