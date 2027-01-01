# ADR 0084 — Reconcile connection demand once per Swiss month

- Proposed for #529, 2026-12-29
- Extends ADRs 0002, 0013, 0016, 0026, 0041 and 0046

## Decision

Use one verified operator cost per calendar month. Keep the published rate
separate from the operator measurement and the participant allocation. Require
an explicit confirmation and reconciliation with the net bill even when a
complete connection export is available. Give whole centimes to the largest
fractional remainders, breaking ties by participant UUID. This is a narrow
exception to ADR 0002 for distribution of an already rounded payable amount.

## Alternatives and consequences

An operator amount alone works with many contracts but cannot explain the
quantity or detect transcription errors. A measured connection maximum alone
cannot detect floors, allowances or annual lookbacks. Internal allocation
meters may differ from the grid connection. The federal guide also discusses individual attribution.
Billing independent maxima at the full rate can over-recover. Normalising those maxima or charging only users at the peak
would conserve money but would need interval attribution, tie rules and a
separate agreement. Monthly external kWh is auditable with the existing
allocation model and accommodates moves and shared meters.

Community managers must confirm each month. Missing evidence blocks generation for
that period. Correct incompatible issued shares before reconfirming.
Regenerate stale drafts before approval. Historical invoices retain their
line evidence. See the [evidence and implementation spec](../specs/2026-12-demand.md).
