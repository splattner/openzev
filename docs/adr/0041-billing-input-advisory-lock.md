# ADR 0041: Serialize billing-input writes and generation with a per-ZEV advisory lock

- Status: Accepted
- Date: 2026-10-18

## Context

Imported corrections (SDAT-CH and CSV), import-log deletions and
metering-point deletions all commit billing-input changes inside their own
transaction, while single-invoice generation reads those inputs and prices a
new invoice. Running concurrently, two of the three can interleave: a
correction that commits after generation has priced billable slots still
flags the freshly generated invoice as outdated, and a deletion that lands
mid-generation removes readings the run is billing from. Both outcomes are
honest (the flag points at the committed truth), but the first flags an
invoice that was regenerated seconds later, and the second bills from a
partially deleted history.

Blocking on readings or participants as row locks would deadlock against
generation's lock order (ZEV key-share, participant, overlapping invoices,
numbering — ADR 0038) and would block unrelated readers of the same rows.

## Decision

`zev.locks.lock_zev_key_share(zev_id)` protects the ZEV row from live restore.
`lock_billing_inputs(zev_id)` takes the advisory lock in namespace 1641412,
keyed by ZEV. Call both inside the transaction that performs the protected work.
With autocommit, the locks are released at the end of each statement.

- Generation and issued-invoice replacement take the shared participant-link
  lock, ZEV key-share, participant row lock and billing lock before locking
  invoices (ADRs 0038 and 0049).
- Import-log deletion and legacy CSV timestamp repair take key-share on all
  affected ZEVs in ID order, lock the selected logs, and recheck scope before
  taking the billing locks in the same ZEV order.
- SDAT-CH and CSV import commits and metering-point reading deletion take
  ZEV key-share and the billing lock before locking points or readings.

An advisory lock needs no table and releases at commit or rollback. All
participating operations must follow a compatible advisory- and row-lock order;
advisory locks can participate in deadlocks if that order is inverted. The
PostgreSQL lock helpers are no-ops on SQLite.

## Consequences

Import, deletion and generation serialize per community: a correction
waiting behind a generation flags the replacement invoice after it commits
(invoice-lifecycle spec §4.6), and generation never bills against a
half-applied import. Cached participant weights remain valid while each
invoice reloads its readings under the lock. Bulk generation deliberately
keeps independent participant transactions (throughput and per-participant
failure isolation); its interleaving window with imports is accepted because
flags stay truthful — the invoice either incorporated the correction or
carries the open flag. The class number is arbitrary but fixed; two
openzev installations share no keyspace.

## Alternatives considered

- Row-locking the read range would block unrelated participants and
  deadlocks with the invoice/numbering order generation already holds.
- A serialization table (one row per ZEV) would add a migrating-and-locking
  ceremony the advisory path avoids.
- Extending the lock to bulk generation would serialize a whole batch
  behind every import and forfeit per-participant failure isolation.

Taking the parent lock first matches live restore, which locks the ZEV
exclusively before its children. This prevents lock-order inversions and
deadlocks with deferred foreign-key checks at import commit.
Generic reading writes are closed; point history guards and commit-time point
locks are specified in ADR 0042. With these participating paths serialized,
regeneration settles incorporated impacts directly; no tracked correction can
commit halfway through pricing and require timestamp-based carry-forward.

Joined workflow queries are part of this order: paid-invoice correction locks
only its invoice (`select_for_update(of=("self",))`), leaving the joined ZEV
unlocked. Credit numbering uses `NO KEY UPDATE`, compatible with import KEY SHARE.

Assignment-window edits are outside this reading-correction protocol. They remain
a separate management operation; the reading-impact guarantee covers the listed
import/deletion/timestamp-repair writers, not all historical allocation changes.
