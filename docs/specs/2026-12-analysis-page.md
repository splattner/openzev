# Feature spec for the Analysis tab

- Spec ID: SPEC-2026-analysis-page
- Status: Completed
- Scope: Minor
- Type: Feature
- Created: 2026-12-14
- Related issue: [#1058, curated views](https://github.com/splattner/openzev/issues/1058)
- Related decisions: [ADR 0039](../adr/0039-analytics-through-a-scoped-dataset-api.md), ADR 0026 (Swiss civil time)
- Impacted areas: frontend, backend, docs

## 1. Problem and outcome

Participants and managers need to distinguish a change in demand from a change in
how much of it the ZEV covered. The Analysis tab explains the observed grid change,
ranks the largest contributions and shows community feed-in or personal
supply mix. All results describe available readings. The tab has no tariff, forecast,
load-shifting or invoice calculation. Behind-meter self-use is excluded.

## 2. Navigation and scope

`DashboardPage` renders `DashboardViews` within the role-specific body. The
tabs are Balance and Analysis in Energy balance (`/dashboard`) or Overview
and Analysis on the participant Dashboard (`/` or `/dashboard`).
Choosing Analysis opens `/dashboard?tab=analysis` from both entry points so that
switching from participant to manager does not lead to the manager's home page.
`tab=analysis` activates the lazy `AnalysisPanel`. Accounts with a live personal
link or management access in an enabled ZEV also see
[Savings](2026-12-participant-savings.md) at `tab=savings`.
Other values select the default.
The active tab alone mounts its contents. The guarded `/analysis` alias replaces
the URL with `/dashboard?tab=analysis`, retaining dates, comparison and fragment.

Balance and Analysis share explicit dates and the manager’s participant filter. The header
provides the scope note and community switch. Resolution applies only to Balance.
For periods up to 100 days, reuse the dashboard summary’s period-specific
participant list. This costs a summary request even on Analysis. Retain choices
during loading only within the same account and community. All plus one
participant uses a visible radio group. Longer lists use a select. Reset the selection before querying
a new community or after changing accounts. The personal view makes no balance requests on Analysis.

| Selected shell role | Requested grouping | Rows used |
|---|---|---|
| Admin, manager or viewer, all participants | `zev` | Physical community consumption and hourly exports, requiring `meta.scope = zev` |
| Same roles, one selected participant | `participant` | Selected ID plus a separate selected-period `zev` series for ZEV feed-in only. Both require `meta.scope = zev` |
| Current participant | `participant` | Only live IDs in the selected membership |
| Former participant or no access | None | No tab or access through the alias |

A disabled personal membership or one without live IDs causes no analysis request.
A mixed account follows the selected shell role. The API grant can be broader than
the personal view. Discard null, unrelated and ended IDs before caching personal
data, even for `meta.scope = zev`. With one ID send it as `participant`.

## 3. Data and periods

No new model, migration, job or endpoint. `fetchAnalysisSeries` uses the signed-in
session and `CanReadAnalytics` on `GET /api/v1/analytics/series/` with `zev`,
inclusive `from` and `to`, `granularity` and the grouping and filter above.
Request `direction=in` except for hourly community totals, which omit direction
to receive both series. See the [dataset contract](2026-10-analytics-dataset-api.md#5-the-series-endpoint)
for visibility, allocation, rounding and limits. Both autumn hours survive aggregation
and zero readings produce rows only for recorded directions.

The client consumes the following subset in `frontend/src/types/api.ts`.

| Type | Fields |
|---|---|
| `AnalysisScope` | `'zev' \| 'participant'` |
| `AnalysisSeries` | `meta` with string `zev`, `from`, `to`, `scope` and `group_by` of type `AnalysisScope`, `granularity: 'hour' \| 'day'`, plus `results: AnalysisRow[]` |
| `AnalysisRow` | Offset-bearing `bucket_start: string`, `participant_id: string \| null`, numeric `total_kwh`, plus numeric `local_kwh` and `grid_kwh` for `direction: 'in'` or numeric `feed_in_kwh` for `direction: 'out'` |

- `useBillingPeriodParams` honours inclusive `period_start` and `period_end`.
  Balance defaults to the current billing period, Analysis to the last 28 Swiss
  days ending yesterday. Use the [same Swiss date](2026-09-swiss-civil-time.md#period-defaults-and-shortcuts)
  for the shortcuts and closed-month cutoff.
  Changing community or interval resets to the active
  default. On both tabs `PeriodSelector` steps aligned periods by billing interval
  and other ranges by their length. Analysis offers labelled 7, 28 and 91-day shortcuts
  and a single-day selection. Over 100 days offer the 28-day shortcut and trend
  without hourly requests.
- Compare equal day counts. **Previous N days** (`compare=previous`) ends the
  day before the selected start and is the default for whole weeks. For other
  lengths default to **N weeks earlier** (`weeks`), rounding the shift up to
  whole weeks. Mark differing weekdays when choosing the preceding days.
  **52 weeks earlier** (`year`) shifts by 364 days. Show the actual counts
  on visible radios. Move the participant and comparison fields together
  below the dates when space is tight. Keep the radios in one row and wrap
  their labels as needed.
- Request both hourly periods in parallel. Expanding `MonthlyTrend` requests
  daily consumption for 12 closed Swiss months ending on or before the selected
  end and before today. Sum by month and count distinct dates with rows against
  calendar days. Use localised month names and years. A missing month has
  dashes, a measured zero has zero consumption and neither has a percentage.
  Scale bars to the largest monthly total.
- Keys are `['metering', 'analysis', zevId, {userId, scope, participants, communityAccess, granularity, from, to}]`.
  Pass the abort signal through Axios and cache aggregated results only. Changes to
  account, community, shell role or selected IDs remount results. Participant writes
  invalidate the ZEV prefix. Metering-wide invalidation covers all periods.

## 4. Measurements and comparisons

Count a recorded hour once per instant, adding energy across eligible IDs.
A zero is recorded. An absent row is missing. Neither a row nor a matching
pair proves all intervals or meters reported. Enumerate every real hour
between Swiss midnights, including missing hours. Calendar denominators
include dates outside membership and 23- and 25-hour clock-change days.

| Term in the view | Definition |
|---|---|
| Matched hour | Same day offset, Swiss clock hour and occurrence in both periods, with consumption rows in both. Never pair a second autumn 02:00 with a first. |
| Grid change | Selected grid kWh minus earlier grid kWh, summed over matched hours. Show both periods, count, differing weekdays and any shortfall against each calendar length. |
| ZEV share | Summed local kWh divided by summed consumption, undefined at zero consumption. |
| Demand and supply mix | In management views with both totals positive, B = current demand × earlier grid / earlier demand. Demand effect = B − earlier grid. Mix effect = current grid − B. These are arithmetic contributions. |
| Largest grid-use changes | Three largest absolute **sums** of grid changes by selected weekday and hour, with signed totals, pair counts and remainder. Omit zero sums. |
| Average | Mean kWh of each recorded weekday/hour group for the selected measure. |
| Change | Mean signed difference per matched hour in that group. Default to grid unless a measure was chosen. |

Below a day’s worth of pairs (the smaller of 24 and the two calendar
hour counts), replace the verdict, stats and ranking with a prompt to
inspect dates. Keep the Change map. If fewer hours match than the shorter
calendar length, offer management roles Data quality for the selected dates.

## 5. Views and evidence

- Personal views lead with the selected period’s stacked ZEV/grid hourly
  means and highest mean grid use with its recorded and possible hour counts.
  Include unmatched hours. Suppress the peak if grid use is zero. For all
  roles, **Compare hourly profiles** opens both matched profiles on one scale.
  Provide numeric tables, with dashes for gaps.
- **Grid feed-in** always covers the whole ZEV, including during participant
  drill-down. Group by Swiss clock hour. Use only hours with readings in both
  directions. Count production-only hours separately even on an empty
  consumption view. The API treats absent consumption as zero in its derived
  feed-in, so these hours cannot establish net exports. Rank groups with
  positive feed-in at least once by median including zeros (middle pair’s
  mean for even counts), then positive count, then earlier hour. Show three
  groups at most, positive counts and gaps. Distinguish all zero from no data.
- **Heatmap** uses Monday–Sunday and 00–23. Select the largest absolute mean
  initially. Stripe missing cells, centre Change at zero and show signed values
  with up to six decimals for very small means. One tab stop, arrow keys,
  Home/End within a row and Ctrl+Home/End across the grid. At up to 1060 px
  transpose the axes, retain logical focus and keep the value visible.
- A tap or Enter on a cell or ranked time opens and focuses the dates.
  Ranked times switch to grid Change. Average shows each date’s total,
  ZEV and grid kWh. Change shows both dates, the selected values, signed
  differences and their sum. Mark the second autumn hour with (2). Escape
  or Back returns to the opener, falling back to the selected cell after
  transposition. Keep the full numeric table independently available.

## 6. Failure handling

Use skeletons for initial loads. An empty selected series offers the previous period.
Distinguish an empty comparison from two populated ranges without overlap. A comparison
failure leaves the selected heatmap usable. On `range_too_large` or
`too_many_rows`, bisect the inclusive date range into non-overlapping halves
and fetch sequentially, stopping at four splits per path or one day. Check
scope on each response, honour cancellation and publish only the full result.
If still capped, suggest shorter hourly dates or explain the fixed trend limit.
Offer retry for other transient errors.
A transient refresh failure may show cached results with a warning. A 401, 403, 404,
wrong community or grouping, or reduced community grant on any active hourly query hides both views.

## 7. Verification

- `backend/analytics/test_series.py` covers explicit zeros, sparse reporting,
  both autumn occurrences in one series and 23/25-hour CSV days.
- `frontend/tests/analysis-consumption.test.ts` has 11 cases covering ranges,
  hour pairing, multiple participations, clock changes, sample counts, zeros,
  weighted shares, export medians, grid contributions and monthly totals.
- `frontend/tests/analysis-page.test.ts` has 16 cases covering sparse comparisons, capped ranges, mixed accounts,
  scope changes, disabled access, hourly limits, keyboard access across transposition, tables,
  drill-down, errors, retries, expired grants and personal data isolation.
  Dashboard, route, navigation and invalidation tests cover integration.
- `frontend/screenshots/analysis-filters.spec.ts` checks the three November
  comparison choices in all four languages from 320 to 1440 pixels.
