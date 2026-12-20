# Participant savings estimates

- Spec ID: `SPEC-2026-participant-savings`
- Status: Completed
- Scope: Minor
- Type: Feature
- Owners: Core maintainers
- Created: 2026-12-19
- Target release: Next feature release
- Related issue: [#939](https://github.com/splattner/openzev/issues/939)
- Related decisions: [0013](../adr/0013-shared-allocation-service.md), [0026](../adr/0026-swiss-civil-time-for-billing.md), [0030](../adr/0030-supplementary-energy-data-is-not-billing-input.md), [0046](../adr/0046-pure-invoice-pricing.md)
- Impacted areas: Backend, frontend and user guide

## 1. Problem and outcome

Participants can compare their recorded ZEV purchases with a utility offer
or a higher local share. They supply a flat rate because their utility offer
may differ from the community's contract.

## 2. Scope

Compare variable purchase costs only, including weighted shares of community
meters. Exclude fixed, metering and capacity fees, one-off charges, export
credits, payments and invoice-level cash rounding. Corrected data, edited
tariffs and monthly rounding can also cause differences from past bills.
Forecasts, hypothetical equipment, prospect simulations and MCP are out of scope.

## 3. Actors, permissions and ZEV scope

`MeterReadingViewSet.savings` requires `IsAuthenticated` (401 otherwise).
Match one participation by ID, `user=request.user`, selected `zev_id`,
`zev__disabled_at__isnull=True` and `access.live_participant_q()` (no end
date or ending today or later). Return 404 for any mismatch. Management
rights grant no access to someone else’s simulation, even for dual-role users.

## 4. Data model

No migration or stored result. Only official meter readings, assignment
windows, weights, tariffs and stored prices enter billing replay. Personal
solar history stays in statistics, isolated from billing, allocation and
quality checks.

## 5. API contract

`GET /api/v1/metering/readings/savings/` validates `SavingsParams` (400 on
invalid inputs). Return `SavingsEstimateSerializer` data with HTTP 200 and
`Cache-Control: no-store`. Dates are ISO calendar dates in Swiss civil time.

| Query parameter | Constraint |
| --- | --- |
| `participant_id`, `zev_id` | Required UUIDs |
| `date_from`, `date_to` | Required inclusive range of 1–366 days |
| `grid_chf_per_kwh` | Required decimal 0–99.99999 with up to five places, variable charges and VAT included |
| `extra_local_pct` | Integer 0–100, default 10, percentage points per interval |

On failure return only `unavailable` and, for a failed monthly baseline,
`missing_month` (first day). Reasons are `no_readings` for no assigned
consumption, `allocation` for inconsistent readings including mixed
resolutions, and `tariff` for a missing rate or invalid dynamic configuration.
On success `unavailable` is null and the following fields are present.

| Field | Meaning |
| --- | --- |
| `includes_shared`, `behind_meter` | Booleans for included community consumption and an overlapping personal assignment with behind-meter generation |
| `totals` | Scenario set with `baseline`, `without_zev` and nullable `more_local` |
| Each scenario | Numeric `total_chf`, `grid_kwh`, `local_kwh`, `delta_chf`, `delta_grid_kwh`. Differences are scenario minus baseline. Local means supplied by the ZEV. |
| `months` | Ascending array by Swiss month, including partial months. Each has `month` (first day), `scenarios` (null without purchases) and `solar` (null without an applicable assignment). |
| `minimum_pct` | Required coverage as a percentage, default 95 |
| `solar` | Nullable measured self-use summary with inclusive window bounds `start`, `end`, numeric `self_kwh` and `value_chf` |
| Monthly `solar` | Same fields plus `coverage_pct` and `reason` (null, `no_data` or `low_coverage`). Withhold kWh and CHF as null on either failure. Dates and coverage are null without a source window. |

### Calculation

1. Resolve personal assignments and shared weights at the reading date
   through `invoices.replay.consumption_replay`. Price purchases by month
   with `price_invoice`, the physical pool, historical bands, percentage
   bases, stored dynamic prices and the ZEV VAT mode. Apply one VAT rate
   at the selected end date as for an invoice spanning that range.
   Require applicable prices, including a grid base for nonzero percentages.
   Explicit zero prices count.
2. For `more_local` increase hypothetical production at each interval by
   community demand × extra points / 100. The shared allocation split caps
   local supply at demand. Zero extra points reuse the baseline. A price
   missing only here withholds this scenario alone.
3. For `without_zev` multiply baseline grid plus local kWh by the entered
   rate. This preserves existing solar self-use.
4. Value measured solar self-use separately at the same rate. Apply the
   [coverage rule](2026-10-supplementary-energy-data.md#44-coverage) each
   month to this participation's eligible source windows via `gross_energy`.
   Disabled or missing history yields `no_data`. Never extrapolate, add
   these quantities to official purchases or assume matching intervals.
5. Round flat-rate products to cents with `ROUND_HALF_UP`. Sum displayed
   months, skipping empty purchase months for comparisons. Withhold the
   corresponding total if any relevant month lacks an alternative price
   or sufficient solar coverage.

## 6. Async and integration behavior

Synchronous stored-data reads only. No price fetch, sync, task or invoice generation.

## 7. Frontend

The lazy `SavingsPanel` at `/dashboard?tab=savings` offers only the account's
current participations in the selected community. Show a selector for multiple
links. Keep explicit dates or default to the previous billing period. Offer
last year, the last twelve complete Swiss months and custom dates.

Submit the required price and extra points to estimate. Editing dates or inputs
clears the result. Changing account, community or links resets the form.
`fetchSavings` keys the query by account and all parameters and drops unused
results. `SavingsParams`, `SavingsEstimate`, `SavingsMonth`, `SolarSavings`,
`SavingsScenarios` and `SavingsScenario` follow §5.

Show **Saved with the ZEV** (`without_zev.delta_chf`) and **Potential
additional savings** (`-more_local.delta_chf`). Label negative outcomes
as extra costs on the cards and keep their minus signs in the table.
Omit the higher-share comparison at zero extra points.

Show costs and savings in CHF side by side, one row per month and a total
for multi-month ranges. Keep empty months visible and use a dash for missing
prices. Below 42 rem of available width, put the higher-share columns in
a disclosure alongside the baseline cost. Show grid and local kWh together
on demand without refetching. Report the reduction in grid purchases as
`-more_local.delta_grid_kwh`.

Keep **Without ZEV** consistent regardless of solar coverage. Present solar
self-use separately with measured dates, coverage, kWh and CHF, including
monthly details for windows without purchases. Translate all copy in de,
fr, it and en.

## 8. Risks and mitigations

Flag shared consumption, skipped months and withheld values. Show the failing
month when known. Reverting removes the surface without data recovery.

## 9. Test plan

The 15 `SavingsTests` cover account scope, validation, transfers, weights,
Swiss boundaries, missing prices, VAT and invoice parity, dynamic prices
and independent solar windows. Two isolation tests guard imports and
read-only replay with an existing invoice. Seven dashboard tests cover
shortcuts, eligibility, revoked access, monthly comparisons, extra costs,
zero extra points, scope changes, resubmission and the duration limit.
Check desktop and phone layouts.
