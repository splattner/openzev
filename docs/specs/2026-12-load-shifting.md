# Participant load shifting (backend prototype)

- Spec ID: SPEC-2026-load-shifting
- Status: In Progress
- Scope: Minor
- Type: Feature
- Owners: Core maintainers
- Created: 2026-12-29
- Target release: Internal prototype only
- Related issue: [#940](https://github.com/splattner/openzev/issues/940), building on [participant savings](2026-12-participant-savings.md)
- Related ADRs: [0013](../adr/0013-shared-allocation-service.md), [0026](../adr/0026-swiss-civil-time-for-billing.md), [0030](../adr/0030-supplementary-energy-data-is-not-billing-input.md), [0046](../adr/0046-pure-invoice-pricing.md)
- Impacted areas: Backend

## 1. Problem and outcome

How much less would a participant have paid by moving part of their demand
by a few hours? Compare historical purchase costs in CHF and local and grid
use in kWh. The fraction that can move is an assumption.

### Reproduce the example

With the backend environment active, run `python manage.py demo_load_shifting`.
Use `--share-pct 10` for a smaller move. The command prints JSON with
`synthetic: true`, ISO dates and decimal strings. It accepts no account,
community or meter selection. Use this example for review. The ordinary
`seed_demo` history has only 14 days of quarter-hour data, below the 21 required.

From 1 through 28 January 2026, the synthetic household buys 0.20 kWh per
quarter from 18:00 to 22:00 and 0.05 kWh otherwise. Other demand is
0.20 kWh per quarter. Production is 0.50 kWh per quarter from 11:00 to
15:00 and zero otherwise. Grid and local energy cost CHF 0.30 and 0.10
per kWh respectively. Moving 25% of the 89.6 evening kWh to midday saves
CHF 4.48 over four weeks. Each week costs less.

| Purchases | Grid kWh | Local kWh | Total kWh | CHF |
| --- | ---: | ---: | ---: | ---: |
| Recorded | 179.2 | 22.4 | 201.6 | 56.00 |
| Shifted | 156.8 | 44.8 | 201.6 | 51.52 |

## 2. Scope

Use official purchases including weighted community consumption. Only
personal demand can move. Exclude production credits, fixed and capacity
fees, one-off charges, payments and invoice cash rounding as in Savings.
For behind-the-meter systems this sees only the connection meter. No
supplementary, live or forecast series enters the comparison.

## 3. Actors, permissions and ZEV scope

`metering.load_shifting.simulate_load_shift(user, *, zev_id, participant_id,
date_from, date_to, share_pct=25)` is an internal Python entry point.
`LoadShiftParams` extends `SavingsRange`. Require UUIDs, an inclusive
range of 1–366 closed Swiss civil days and an integer share of 1–25%.
Invalid inputs raise DRF `ValidationError`.

Use the personal branch of `metering.savings.replay_participant`. Require an
authenticated, active account with a primary key, its own participant link
satisfying `access.live_participant_q()` and the selected enabled ZEV.
Mismatch raises `Http404`. Admin, manager and viewer rights add no access.
Decline periods beginning before the participation, then reject ranges
shorter than 21 days before loading readings or tariffs.

## 4. Data model and calculation

No new model or migration. Load `invoices.replay.consumption_replay`
once. Pass purchases clipped to the range, keyed by the first of each
Swiss month, and `consumption_meter_counts` to `compare_windows`. Use Decimal.

1. Require at least three complete seven-day blocks starting on the first
   selected day. Require aligned 15-minute purchases. Count expected
   quarters between the UTC instants from `period_window`, including
   92 or 100 on Swiss clock-change days. Count a timestamp once when all
   expected personal and allocated shared consumption meters reported and
   at least one personal meter reported. An unassigned day contributes no
   covered quarters. Require at least `max(0.95, SUPPLEMENTARY_MIN_COVERAGE)`
   of all expected quarters, before rounding.
2. Try the following same-day Swiss windows in order. End times are
   exclusive. Pair each quarter by position, e.g. 20:15 maps to 13:15
   in the first experiment. All windows start after the clock change.

   | Source | Target | Pairs per day |
   | --- | --- | ---: |
   | 18:00–22:00 | 11:00–15:00 | 16 |
   | 07:00–09:00 | 11:00–13:00 | 8 |
   | 20:00–22:00 | 22:00–24:00 | 8 |

   Then take the distinct start and end times of grid energy and percentage
   bands in force on observed dates, respecting months and weekdays. For each
   whole-hour boundary from 18:00 through 21:00 in ascending order, try moving
   the preceding two hours to the following two. For example, a 20:00 switch
   adds 18:00–20:00 → 20:00–22:00. Price each candidate over the entire
   period, including days when the band does not apply.

3. Require the same coverage threshold for pairs with both quarters
   covered, out of all expected pairs for that move. Keep unpaired
   purchases unchanged. For each paired personal reading, move
   `energy_kwh × share_pct / 100` without rounding. Match the destination
   by timestamp and personal `assignment_id` on that day. Add to the
   existing row. A second row can create a positive grid remainder during
   proportional allocation. Apply the same delta to a copy of community
   demand at both ends. Conserve daily kWh and leave production, shared
   readings and weights unchanged.
4. Price the recorded replay and each eligible nonempty move with
   `ConsumptionReplay.price()`. This calls `price_invoice` with the new
   denominators, so even the allocation of an unchanged shared reading
   can change. Use the original monthly resolvers, including historical
   bands, grid bases for percentage tariffs, stored dynamic intervals
   and VAT at the end of each selected month segment. Sum the monthly
   rounded results, including any partial final week. A missing required
   price in any priced case withholds the comparison. Explicit zero is valid.
5. Price complete seven-day blocks separately using the same monthly
   inputs, splitting at month boundaries and summing each week's parts.
   These rounded costs only decide stability. Require a positive total
   CHF saving and lower CHF costs in a strict majority of all complete
   weeks, at least three. Ties and empty weeks count against a move.
   Pick the greatest qualifying total CHF saving, keeping the first on
   ties.

## 5. Result contract

No HTTP endpoint. The internal dictionary has `unavailable=None` on success.

| Fields | Meaning |
| --- | --- |
| `share_pct`, `weeks`, `includes_shared` | Integer assumption, complete block count and presence of weighted readings |
| `behind_meter` | A personal assignment with behind-meter generation overlaps the period. Only the connection meter is visible. The synthetic example sets this to false. |
| `coverage_pct`, `minimum_pct`, `paired_pct` | Decimal percentages for the profile, threshold and chosen pairs |
| `source`, `target` | Each has `from` and `to` as Swiss HH:MM strings, including 24:00 for end of day |
| `source_kwh`, `moved_kwh`, `saving_weeks` | Personal kWh in paired source quarters, quantity moved and count of cheaper complete weeks |
| `actual`, `shifted` | Each has decimal `total_chf`, `local_kwh` and `grid_kwh` |
| `saved_chf`, `delta_local_kwh` | Recorded less shifted cost, shifted less recorded local energy |
| `hourly_profile` | 24 rows with Swiss `hour` (0–23), covered `quarters`, `mean_personal_kwh_per_quarter` and `surplus_pct` of quarters with physical production above demand. Both measures are null without observations. Count both occurrences of the autumn hour. |

Zero surplus can accompany a saving. A cheaper band can lower cost without
changing local kWh. A household can also receive a larger share of limited
solar production. Read the cost and local kWh deltas alongside the profile.

On failure return `unavailable` with a reason. Never include windows,
costs or curves. Reasons before a usable profile are `outside_participation`,
`insufficient_weeks`, `quarter_hour_required` and `no_personal_readings`
(including shared-only consumption). Allocation failures, including mixed
resolutions, return `allocation`. Missing or invalid required prices return
`tariff`. The following outcomes also carry `share_pct`, `weeks`,
`includes_shared`, `coverage_pct` and `minimum_pct`.

- `low_coverage` means too few covered quarters in the period.
- `unstable` means a cheaper move failed the weekly test.
- `low_window_coverage` means a candidate lacked enough pairs and none
  of the tested moves saved money.
- `no_tested_move_saves` means all candidate windows met coverage and none reduced cost.

## 6. Async and integration behavior

Synchronous, read-only replay. No invoice workflow, network fetch, job or
saved output. The profile returns personal consumption and aggregate
surplus frequency only. No identifiers, peer readings or pool totals leave
the calculation.

## 7. Future participant UI

Offer a participant-only comparison on demand next to Savings. For a pilot,
start at 10% with a 1–25% control. Keep the request private and uncached,
and clear results on scope changes. Explain the winning tariff or allocation
change, grid-side limits and withheld estimates. Keep devices out of scope.

## 8. Risks and rollout

The search misses some band boundaries and dynamic price opportunities.
Peak charges, forgone exports or simultaneous shifts can erase a saving.
Edited tariffs and corrected readings can change estimates. Even rounding
alone can produce a one-cent win. Coverage measures the participant's
purchases. Other demand and production use the recorded pool as in Savings.

**Before rollout**, obtain explicit authorisation for a private check on a
real community. Check pool completeness, reconcile recorded monthly purchases
against the corresponding invoice previews, sample the source and destination
splits and benchmark the longest range. Review the windows, fraction, weekly
threshold and minimum worthwhile saving with participants. Keep identifiers
and traces private. This check is still pending.

### Public measurement experiment (2026-12-29)

This example uses Huber et al.’s
[iHomeLab RAPT v1](https://doi.org/10.5281/zenodo.3581895)
([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)).
The [paper](https://doi.org/10.3390/data5010017) documents Swiss local
timestamps and preprocessing. No household files are included here.

Group the A, D and E total load series and only the E solar production series
as a hypothetical shared plant. Use the first 28 days of each month from
April 2017 to September 2018 with all four preprocessed series complete
and nonnegative. Treat five-minute timestamps as interval ends. For each
quarter sum the watts at +5, +10 and +15 minutes and divide by 12,000. Round kWh to
six decimals. The ten complete windows were May, July, October and December
2017 and January, February, April, July, August and September 2018. None
crossed a clock change. Upstream preprocessing can include interpolated data.

Use the §1 example prices, no other charges and the normal `compare_windows`
calculation. Move one household at a time, then treat the summed loads as
one customer to model all three moving together. The latter removes
intra-pool distribution and rounds the combined cost once.

| Assumed share | Personal runs passing the weekly rule | Personal saving per 28 days | Combined runs passing |
|---|---|---|---|
| 10% | 30 of 30 | CHF 0.12–2.17, 19 below CHF 1 | 7 of 10 |
| 25% | 30 of 30 | CHF 0.26–5.02, 7 below CHF 1 | 7 of 10 |

All winning shifts moved demand from 18:00–22:00 to 11:00–15:00. At both
shares the combined December and January cases saved nothing. February returned
`unstable`. At 25% in January 2018 the individual savings added to CHF 3.41.
The combined replay found no saving. An individual can receive a larger
share of existing solar energy without increasing total local use.

Each personal estimate holds everyone else's load fixed. Never sum these
estimates or promise lower connection demand. The experiment cannot establish
a feasible movable share, invoice agreement or completeness for a real ZEV.

## 9. Test plan

`metering/test_load_shifting.py` has 22 `LoadShiftingTests` and 2
`SyntheticDemoTests` cases.

| Test | Evidence |
| --- | --- |
| `test_only_own_live_link_in_enabled_community_even_with_management_rights` | Account, grant, expiry and community checks |
| `test_replay_rejects_anonymous_and_inactive_accounts_before_either_lookup` | Both access modes refuse access without a query |
| `test_share_and_closed_period_bounds` | Input limits, participation and short history |
| `test_both_pool_denominators_change_without_mutating_the_replay` | Hand-calculated partial allocations, kWh conservation and original replay |
| `test_shift_preserves_distinct_meters_even_in_different_row_orders` | Per-assignment destination kWh |
| `test_replay_with_missing_pool_demand_fails_closed` | Inconsistent physical map raises an allocation error |
| `test_weighted_shared_load_is_repriced_but_never_moved` | Weighted totals and shared-only refusal |
| `test_meter_handover_excludes_next_holder_and_never_exposes_peer_usage` | No peer series in evidence |
| `test_read_only_even_with_invoice_and_private_history` | SELECT only, no supplementary query and unchanged invoice |
| `test_time_of_use_alone_can_save_without_more_local_energy` | Grid-only evening saving at 10% |
| `test_weekday_grid_band_ending_at_twenty_adds_an_earlier_move` | Savings on 20 weekdays over four weeks |
| `test_larger_morning_saving_wins_and_all_local_gives_no_benefit` | Compare competing moves and all-local consumption |
| `test_percentage_uses_destination_grid_band_and_explicit_zero` | Percentage base, zero and missing local price |
| `test_dynamic_gaps_at_baseline_and_new_purchase_are_not_free_energy` | Stored dynamic prices at both times |
| `test_fully_local_destination_needs_no_dynamic_grid_price` | Missing grid price blocks only when grid energy is required |
| `test_no_saving_and_one_holiday_week_are_withheld` | Flat, one holiday, three of four, three of six and more expensive outcomes |
| `test_coverage_floor_counts_all_assigned_meters_and_accepts_exactly_95_percent` | Multiple meters and the exact threshold |
| `test_missing_targets_are_never_filled_and_require_window_coverage` | Paired coverage |
| `test_ties_keep_first_move_and_missing_pairs_allow_later_winner` | Priority and fallback |
| `test_hour_without_observations_has_no_estimated_values` | Null profile measures above 95% coverage |
| `test_mixed_coarse_and_off_grid_readings_are_rejected` | Resolution and alignment |
| `test_swiss_dst_counts_real_quarters_and_keeps_daily_pairs_across_months` | Both clock changes and monthly boundaries |
| `test_example_runs_without_database_access` | Synthetic command and worked totals |
| `test_example_accepts_ten_percent_and_rejects_out_of_bounds` | CLI share and bounds |

`SupplementaryIsolationTests.test_billing_and_quality_do_not_consume_participant_simulations`
also guards the dependency direction.
