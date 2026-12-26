# ADR 0061: Price local energy from the allocation pool

- Status: Proposed
- Date: 2026-12-26

## Context

[Step 2 of #1317](https://github.com/splattner/openzev/issues/1317#issuecomment-7337446227)
needs a local price that varies with community demand and supply.
Two Mondays can share a tariff band but have different production.
Even an exact timestamp cannot distinguish two savings scenarios
with different production in the same quarter hour.

## Decision

Compute the rate in [pure invoice pricing](0046-pure-invoice-pricing.md)
where [allocation](0013-shared-allocation-service.md) already supplies
physical consumption C and production P before participant weighting.
The resolver supplies the feed-in F, grid G and limits used by
[fixed share](../specs/2026-12-fixed-share-local.md). Cache only these inputs.

For positive local trades use `F + C / (C + P) × (G − F)` before limits.
This gives the midpoint at balance and still shares a quarter of the
spread with producers at three times demand. Both sides use the same
rate for the same pool, tariff and period-end VAT inputs.
See the [feature spec](../specs/2026-12-supply-demand-local.md) for worked examples.

## Consequences

- Replay can change production for both split and price without database
  reads in pricing. A tariff alone cannot quote the rate.
- A missing channel can delay the whole community. Checking a bill later
  requires freezing the pool and resolved inputs alongside the invoice.
  An interval price can reveal the ratio when both references are known.

## Alternatives considered

- Looking up meters in the resolver would couple it to allocation and
  could substitute measured production for simulated production.
- Publishing a price series would expose community usage and require
  revisions for corrections and different VAT dates.
- A period ratio loses the timing of sharing. A formula language adds
  validation and versioning for a single new weight.
