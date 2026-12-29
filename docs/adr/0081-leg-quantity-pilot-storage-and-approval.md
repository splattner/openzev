# ADR 0081: Keep LEG deliveries as scoped blocks and approve months by input digest

- Status: Proposed
- Date: 2026-12-24
- Related: ADRs 0013, 0023, 0026–0030, 0037, 0038, 0041, 0042, 0049, 0058, 0060

This is gate G2 for the [LEG quantity pilot](../specs/2026-12-leg-settlement-import.md), phase 1 sections 1–7.
Shared reception, linked communities and anything financial need a further decision.

## Context

The grid operator (VNB) calculates how a local electricity community (LEG) shares its energy.
A manager uploads one month of C40 files, checks the figures and approves them as read-only kWh.

[ADR 0060](0060-private-sdat-reception.md) already gives openZEV resumable uploads, dated authority,
routing, meter mapping and the entry point `consume_settlement`. The first phase 1 draft predates it
and describes several of these again. Reception deletes the original once every delivery is consumed
without error, or after 30 days, and no backup contains it. The evidence for a month has to live elsewhere.

An approval depends on readings, roster, meter holders and open uploads. Many existing screens, commands
and restores change holders or meter identities. None of them knows about LEG.

## Decision

### 1. One intake, and settlement starts at the delivery

Reception stays the only upload service and `metering/sdat-intakes/` keeps its one contract.

| Phase 1 need | Existing record | Added for settlement |
|---|---|---|
| Exchange profile and parties | `SdatRoute`, one each for E66 and E31 | `monthly_evidence`, the operator's reference to the G4 result. Blank keeps the profile diagnostic. |
| Authority over community, point or grid area | `SdatMandate` with community ID and type, direction, supply and validity dates | Provisioning accepts C40 and these fields. An unrevoked E31 mandate records that the VNB promised aggregates. |
| Proof of an earlier receipt | `SdatReceiptProof` | Nothing |
| Upload, lease, retry, duplicates | `SdatIntake`, `SdatChunk` | The hold in section 2 |
| Mapping of unknown meters, handoff | `SdatDelivery`, `consume_settlement(delivery_id, zev_id, prepare)` | A consumer and its job. `SettlementDelivery` gains intake ID and revision, original file digest, sender, document key and report period. |

Provision C40 for web upload only, on an endpoint without a configured transport. The recovery loop for
readings (`jobs.consume`, `retry_consumer`, `sweep`) serves both consumers instead of being copied.

`prepare` reads every block with `metering.settlement.profile.read_series`, refuses gaps and repeats and
publishes nothing. The function it returns stores one message, its blocks and the audit event in the
transaction that records `result_id`. A replay returns that ID.

### 2. The reservation takes the hold

`intake.reserve` inserts a `LegHold` for the declared dates in the transaction that inserts a C40
`SdatIntake`. Without a reservation there is no hold, and no byte is accepted without one.
Reception already refuses a header outside the declared dates, so the hold covers whatever the file contains.

**A hold stays open unless something closes it.** Rejection, cancellation, expiry and failure therefore need
no code and cannot be forgotten.

| Event | Hold |
|---|---|
| Reception proves an identical document, and settlement uses its stored values in every month of the file | Closes this hold with a reference to the first receipt. Others stay open. |
| Same document, but the values are missing or at least one month is marked as daily information | Stays open, and the purpose is asked again. The new upload replaces the earlier receipt. Its adoption also closes the earlier hold if the bytes are identical. |
| Delivery stored, purpose unknown | Stays open |
| Purpose recorded as daily information, monthly run or correction, for every month the message touches | Closes. A monthly run or correction now changes the digest in section 4. |
| Rejected, cancelled, expired or failed | Stays open as a dispute until a manager closes it with a reason and a redelivery or VNB reference |

Only a message with its document key and stored blocks can count as a duplicate. Each month must
be classified as monthly or correction, or still await classification under the original hold.
Reception tests this under the billing-input lock. Adoption repeats the test before replacing a message.
Keep the old evidence and any blocks referenced by a batch. Changed bytes under a stored document key
remain a conflict.

### 3. Storage

Eight new tables. Every row has a UUID key and belongs to one community. All are append-only except
the approval flag of a batch, the closing of a hold and the document key of a message, which a redelivery takes
over (section 2). A message without a document key counts in no month. Deleting a referenced row is refused (`PROTECT`).

| Record | Content | Uniqueness |
|---|---|---|
| `zev.LegRosterEntry` | Dated VNB roster line with point, direction, participant, supply, storage and EVS status. A change adds a row that supersedes the old one. | One successor per entry |
| `metering.LegSourceMessage` | One adopted delivery with times, profile, route digest, sender, status, document key, original file digest, intake revision, scoped digest and rule version | Delivery ID. Community and document key. |
| `metering.LegSourceBlock` | Canonical block XML, compressed, with its SHA-256. Resolved point or grid area, direction, product and bounds. Quantities in Wh by position, derived from the XML. | Message and ordinal |
| `metering.LegDeliveryEvidence` | Purpose of a message for a month with method, reference and reason. The latest row counts. | Message, month and sequence. Operation ID. |
| `metering.LegHold` | Dates, cause, intake ID. Closing sets the closing fields and a new revision ID once. | Intake ID. Operation IDs of opening and closing. |
| `metering.LegSettlementBatch` | One assembled snapshot and its effect digest. `current_approval` can change. | Community, month and revision. One current approval per community and month. |
| `metering.LegBatchSegment` | Winning range of positions of a block, with frozen roster entry and holder | Batch, block and first position |
| `metering.LegBatchDecision` | Every action with resulting state, actor, findings, totals, input manifest, source digest and operation ID. Replacing an approval adds a second decision to the old batch, without an operation ID. | Batch and sequence. Operation ID. |

**Evidence outlives the original.** Before deleting a verified single-community upload, retain the
intake revision and SHA-256 of the received file in the private message record. A sender's receipt
can then identify the file even if two envelopes contain identical blocks. Keep these fields out of
tenant responses. A shared receiver must keep original evidence centrally (§8 of the spec).

The delivery's scoped digest covers the block hashes in order. The kept
blocks reproduce it without the original, and a changed rule can be tested on them. The header, the other
party's data and foreign blocks are never stored.

**Values are not rows.** One point and product is one block for the month. Phase 1 reads whole months or one
point, never a single slot across communities. In a synthetic test a block of 2,880 values compressed to 18 kB
and its quantities to 6 kB. A month with 100 members then needs 300 blocks and about 7 MB before indexes,
instead of 864,000 values plus 864,000 references for each snapshot. `LegSettlementQuantity` remains the
API shape and is computed from the segments.

### 4. An approval is valid for one digest

The **source digest** is a SHA-256 over everything that can change a month: file, route and scoped digests, intake revisions and times of the
messages classified as monthly run or correction, their evidence, effective roster entries, holder and
membership windows cut to the month, point identities, community identity and dates, whether an unrevoked
mandate promises E31 totals for any part of the month, and the rule version.
`metering.settlement.rules` holds that version with the rules a real delivery may still change.
The effect digest covers only quantities, quality and attribution (participant, member kind, supply, storage and
EVS status).

An approval may be used only while all of these hold:

1. It is the current approval of the month.
2. The digest recomputed from the database equals the one in its latest decision.
3. No open hold overlaps the month.
4. Every block has an unrevoked mandate for the original route, community, source, direction and supply dates. Expiry alone is no obstacle.
5. The community has a VNB-confirmed ID and activation date. Its effective window covers the approved supply.

Every read and every dependent action goes through this one function. **Existing writers need no LEG code to
invalidate an approval.** The comparison notices assignment, membership and point edits, admin changes,
commands, restores and writers added later. The change itself keeps its own audit event.

`approve/` checks these conditions again under the lock, together with the reviewed revision, the approved
batch the client saw, blocking findings and `monthly_evidence` for every source route. Persist a digest of
endpoint, sender, receiver, roles, document type, process and profile. A new mandate for the same exchange
can restore access. Evidence from a different endpoint or edition cannot qualify the source.
If a new delivery leaves the effect digest unchanged and all of these checks pass, assembly appends a decision with the new source digest to
the approved batch. It creates neither a successor nor a second effect.

### 5. Lock order

The community's billing-input lock (ADR 0041) serializes everything that opens a hold, stores a source or
decides on a month. Take it after the parent and any reception locks below, before writing LEG rows.

| Transaction | Order |
|---|---|
| Reserve a C40 upload | Receipt capacity, route, ZEV key-share, billing inputs, then intake and hold |
| Publish a settlement delivery | ZEV key-share, route, intake, delivery, ZEV, mandates, billing inputs, LEG rows |
| Evidence, manual hold, roster, assembly, reconciliation, approval | ZEV (`access.lock_zevs`), billing inputs, LEG rows |
| Scoped restore | Meter identity, ZEV exclusively (unchanged) |
| Purge | ZEV exclusively, billing inputs, LEG rows |

**Change `_publish` for settlement only.** Today it calls the consumer's `commit()` before
`recheck(lock=True)`. For C40, take the ZEV key-share lock, run the locked recheck and return
the recorded result on replay. Then lock billing inputs before calling `commit()`. Keep the
final recheck and result write in the same transaction. Otherwise adoption could hold billing
inputs while waiting for a route locked by a reservation or a ZEV locked by an approval,
each waiting for those same billing inputs. Keep the existing order for ordinary readings.

- Existing writers of assignments, participants and points take no new lock. An edit committing beside an
  approval counts as an edit after it, and the next read finds a different digest.
- Invoice generation locks a participant before the billing inputs (ADR 0038). It must refuse LEG before
  either lock, and so must ordinary imports. The orders then never meet.
- Reception takes the global meter identity lock only to create deliveries. Settlement publication
  uses community locks and skips the readings consumer’s participant-link lock. The pilot issues no invoices.
- Reservation holds the instance-wide capacity lock while it waits. Parsing, compression and comparison
  therefore happen before the billing-input lock, never under it.
- PostgreSQL provides these guarantees. SQLite has a single writer.

Two existing guards need LEG data. `MeteringPoint.has_reading_history` (and its `history_protected` query) includes
LEG blocks and so keeps the community and type of a used point and refuses its deletion. A changed meter ID is
allowed and detected by the digest. Participant deletion treats roster entries and segments as history.

### 6. Retention, purge, backup, restore and transfer

- **Originals** follow ADR 0060 and usually disappear with the commit that stores the blocks.
- **Daily information** loses its blocks once all months are classified as daily and no batch uses them. Its message
  and evidence remain. The same file can be uploaded again and then asks for
  its purpose again. Unclassified files stay and keep the month on hold.
- **Pilot data** is due 90 days after `Zev.leg_pilot_end`, once G3 confirms the period. Set the date before
  provisioning. An operator command lists due communities and deletes all LEG rows of one of them after
  confirmation. It refuses open holds. `zev.purge` deletes the same rows first. Audit events remain. Copies in
  backups end with the backup retention.
- **Backup** includes all eight tables from the migration that creates them, in one ZEV section after
  participants and points. The coverage test of the registry enforces this.
- **Restore** keeps primary keys (ADR 0023), so digests still match. Mandates are revoked or absent after any
  restore. Condition 4 therefore suspends every approval until an operator has reconciled documents received
  since the backup and granted new mandates. A scoped restore reports lost or reverted approvals as
  overridable conflicts, like sent invoices.
- **Transfer** export and import refuse a LEG community in the pilot. New identifiers would invalidate every
  digest and the new instance has no authority. Decide the format before production use.

### 7. Existing energy models

- **ADR 0030.** LEG quantities are VNB evidence, not device data, but the same isolation applies. They stay out
  of `MeterReading`. Nothing in `allocation/`, `tariffs/`, the invoice engine, reports or exports may read the
  LEG tables, and a test enforces it. Billing on them requires the financial G2 decision.
- **ADR 0013.** The shared allocation service remains the only place that calculates a ZEV's own split.
  Settlement never allocates energy. `metering.settlement.reconcile` checks the VNB's figures and leaves them
  unchanged.

## Consequences

Positive:
- One upload contract and no second authority model. Eight new tables instead of the twelve in the draft.
- A forgotten hook can neither release a hold nor keep an outdated approval usable.
- A restore cannot bring an old approval back into use.

Trade-offs:
- Each use of an approval recomputes the source digest, which reads the month's messages and a few rows per member.
- A new rule version suspends all approved pilot months until they are assembled again.
- Quarter-hour values cannot be queried in SQL. Community-wide listings need the summary in the decision.
- The database cannot enforce one winner per slot. Assembly checks it and the batch never changes afterwards.
- A mistaken upload blocks its month until a manager explains it.
- A suspension has no audit event of its own. The change that caused it does.

## Alternatives considered

1. **Separate LEG upload and authority models.** Two routing and retry implementations would need the same
   security review, and one endpoint would have two contracts.
2. **Use the open `SdatIntake` row as the hold.** Saves a table, but a restore deletes intakes and with them
   every unresolved dispute. A clearance needs its own record anyway.
3. **One row per quarter-hour and one reference per winner.** Easier SQL and a database constraint per slot, at
   about 1.7 million rows a month for 100 members and another 864,000 references per revision.
4. **Keep reception's originals longer.** Extends custody of headers and complete files, contradicts ADR 0060
   and still leaves backups without evidence.
5. **Invalidate from every writer.** Needs changes in assignments, participants, points, admin, commands and
   restore. A missed one leaves an outdated approval in use.
6. **A month row holding the approval.** Adds a table and a circular reference. A partial unique constraint on
   the batch gives the same guarantee.
7. **A separate advisory lock for LEG.** Avoids nothing, because LEG has no generation or import competing for
   the billing-input lock, and adds another lock to every future financial step.
8. **Store readings as `MeterReading` with a LEG source.** Every billing query would have to exclude them, the
   reason ADR 0030 gives for a separate table.
