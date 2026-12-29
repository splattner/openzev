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

For positive local trades use `min(F, G) + C / (C + P) × |G − F|` before
limits. More demand never lowers the price, even with feed-in above grid.
This gives the midpoint at balance. With feed-in below grid, producers
still get a quarter of the spread at three times demand. Both sides use
the same rate for the same pool, tariff and period-end VAT inputs.
See the [feature spec](../specs/2026-12-supply-demand-local.md) for worked examples.

## Consequences

- Replay can change production for both split and price without database
  reads in pricing. A tariff alone cannot quote the rate.
- Missing readings during service can delay all bills. Document partial
  days, flag estimates and freeze the pool and prices with each invoice.
- Participants see daily totals for the community and each named member,
  plus their own hourly local/grid split. Quarter-hour prices can reveal
  surplus timing. Restrict interval detail and savings simulations to managers.
- When buyers are rebilled at a new rate and a [settled payout](0037-issued-invoices-are-corrected-not-deleted.md)
  stays fixed, the ZEV carries the difference until manual reconciliation.

## Alternatives considered

- Looking up meters in the resolver would couple it to allocation and
  could substitute measured production for simulated production.
- Publishing a price series would expose community usage and require
  revisions for corrections and different VAT dates.
- A period ratio loses the timing of sharing. A formula language adds
  validation and versioning for a single new weight.
- The signed spread of fixed share, `F + w × (G − F)`, follows the value of
  exporting but lowers the price as demand rises when feed-in exceeds grid,
  the opposite of what this mode promises. Any cap removes the difference.
