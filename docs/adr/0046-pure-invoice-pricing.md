# ADR 0046 — Price invoices through a database-free function

- Status: Accepted
- Date: 2026-12-10

## Context

Testing invoice arithmetic required persisted meters and tariffs. Four
reading loops mixed assignment checks, pricing and database access.

## Decision

Generation and preview use `invoices.pricing.price_invoice` to split energy,
price tariff lines and calculate VAT and rounded totals. It returns tariff
and band IDs so the engine can build descriptions without passing Django
models into pricing.

`generate_invoice` streams billable readings in the order used to break
rounding ties. It supplies physical totals, daily shares, a rate lookup for
each stored interval, and fixed fees. Pricing consumes apportioned charges
last, so the first charge snapshot includes edits committed while pricing
readings. The engine retains the transaction, locks, evidence and persistence.
Preview returns before writing the invoice.

See [ADR 0013](0013-shared-allocation-service.md),
[ADR 0026](0026-swiss-civil-time-for-billing.md),
[ADR 0038](0038-invoice-generation-lock-order.md) and
[ADR 0041](0041-billing-input-advisory-lock.md).

## Consequences

Tests can supply plain data and a stub rate lookup. In production, the
engine closes the reading stream before rollback if a lookup fails.

## Alternatives considered

Resolving every rate up front would load unused prices and reject gaps
outside billed intervals. Readiness keeps its separate full-day check.
