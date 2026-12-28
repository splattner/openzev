# ADR 0061: Keep operator readings separate from participant energy

- Status: Accepted
- Date: 2026-12-26

## Context

Managers of a physical ZEV need an independent reference for checking internal
meters. Unassigned points contribute to physical allocation (ADR 0013). A
connection point can also have a live source whose observations lack the
assurances of a closed operator delivery (ADRs 0030 and 0044).

## Decision

Store a ZEV's immutable grid identities and revisioned import/export pairs in
separate tables. Reserve IDs in the existing meter namespace (ADR 0042)
while readings are active. Release unused IDs without losing the evidence.
Serialize changes per ZEV, retain superseded pairs and treat withdrawal as a
gap. Compare only aligned, complete quarter-hours before participant allocation
and aggregate by Swiss civil date (ADR 0026). Expose the result on demand, with
a link from Overview outside the readiness steps. Keep all approval, pricing and correction decisions independent.

## Consequences

A manager can explain the period residual down to daily coverage without
changing invoices. Reports always use the current evidence. A new file or
profile change can therefore change the report for a closed period. Keeping
revisions costs storage and requires explicit support in transfer and restore.

## Alternatives considered

1. An unassigned bidirectional metering point would feed both sides of the
   comparison and change community totals.
2. A live connection source could silently fill missing operator data.
3. A readiness step could change the next action and reopen a completed period.

See the [physical ZEV reconciliation spec](../specs/2026-12-physical-zev-reconciliation.md).
