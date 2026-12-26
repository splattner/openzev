# Feasibility participant allocation

- Spec ID: SPEC-2026-feasibility-participant-allocation
- Status: Completed
- Scope: Minor
- Type: Change
- Created: 2026-12-08
- Related ADR: [0013](../adr/0013-shared-allocation-service.md)
- Impacted areas: backend, frontend, docs

## Calculate API

`POST /api/v1/feasibility/calculate/` takes community totals in
`annual_production_kwh` and `annual_consumption_kwh`. The optional
`participants` list can account for all or part of either total. An omitted
or empty list produces aggregate results and an empty participant breakdown.

Previously accepted requests whose listed production or consumption exceeds
the corresponding community total now return HTTP 400. Each exceeded field
has its own list of error messages. Validation compares exact input decimals
even when the local pool is zero.

## Allocation

The annual local pool is the smaller of `self_consumption_rate × annual_production_kwh`
and `annual_consumption_kwh`. Allocate `local pool × row energy ÷ community energy`
separately for production and consumption. A zero community total yields zero local
energy, and full coverage allocates the row's entire energy locally. The row
remainders are `exported_kwh` and `from_grid_kwh`, respectively.

- Producer gain is `local production × (internal price − feed-in price)`.
- Consumer savings is `local consumption × (retail price − internal price)`.

Row outputs are rounded independently to two decimal places and may differ
from the aggregate when summed, even for a complete list.

## Frontend

In Participants mode, only named rows contribute to the scenario. The browser
rounds each named row to four decimal places and sums those values in units of
0.0001 kWh for the community totals. With no named rows, it submits the
aggregate form fields and an empty list. Partial breakdowns against separately
supplied community totals are available to direct API callers.

Validate only the active energy and internal price fields. Each named row
requires nonnegative production and consumption. Hide invalid row totals.
Clearing the last name restores the aggregate consumption and production
inputs (kWh or kWp and specific yield). A blank internal price stays blank
when switching units. Show field errors after blur. Reject excess decimals
in aggregate consumption (4), retail and feed-in prices (5) and costs (2).

Calculate immediately on mount. A changed payload hides prior results and
errors. Invalid input suspends requests. Debounce valid changes for 400 ms
and show progress until the current request settles. Retry sends the same
payload immediately for network and server failures. Ignored edits preserve
results and table sorting.

Show one accessible ZEV by name, a selector for several and no card for
an empty list. Discard pending [prefill](2026-10-feasibility-prefill-aggregation.md#tariff-estimates)
results and errors when the selection changes. Only admins get a link to
settings when the calculator is disabled.

Use response position for table and chart row IDs. Collapse whitespace
in display names and number duplicates in response order, skipping literal
names such as `Flat (1)`. Preserve numbers during sorting and chart
truncation. Leave input and API names unchanged.
