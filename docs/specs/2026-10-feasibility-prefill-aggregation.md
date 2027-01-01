# Feasibility prefill aggregation

- Spec ID: SPEC-2026-feasibility-prefill-aggregation
- Status: Completed
- Scope: Minor
- Type: Refactor
- Created: 2026-10-28
- Related ADR: [0013](../adr/0013-shared-allocation-service.md)
- Impacted areas: backend, frontend, docs

## Outcome and scope

`feasibility/prefill.py` batches participant energy reads, aggregates the
physical local pool in SQL and estimates prices from active tariffs.
The calculator math, models and response shape are unchanged.

## API and access

`GET /api/v1/feasibility/prefill/{zev_id}/` retains `IsAuthenticated`,
`HasZevAccess` and `can_view`. A disabled feature returns 403 before ZEV lookup;
permissions can deny 403, and unknown/inaccessible ZEV lookups return 404.

The response contains `participants[]` (`name`, `annual_production_kwh`,
`annual_consumption_kwh`, `has_metering_data`), `self_consumption_rate`,
`retail_price_chf_per_kwh`, `feed_in_price_chf_per_kwh`, and
`internal_energy_price_chf_per_kwh`. Energy is serialized to four decimal
places, rate to four, and prices to five; rate and prices can be null.

## Tariff estimates

Use active tariffs. For energy billed per kWh, take the first static band in
model order or the [dynamic display average](2026-09-dynamic-tariffs.md#94-printed-documents-tariff-overview-pdf-participation-contract)
as of today. Partial coverage uses the duration-weighted mean of priced
intervals. An unavailable dynamic component makes its whole sum null.
Skip empty static tariffs unless a feed-in add-on would mask an unpriced base.
Return null for an empty sum.

- **Grid base** includes energy, fees and levies across all grid categories.
  For `vat_mode = inclusive`, apply `with_input_vat` per eligible tariff at
  today's rate (#1173). Other modes use net prices.
- **Retail** adds grid percentages to that base.
- **Local and feed-in** each sum only the energy category, including
  percentages of the same grid base. Feed-in includes applicable add-ons.
  A positive band requires a known base even if its annual mean rounds to
  zero. An all-zero schedule needs no grid price.

Use `average_percentage` per tariff and round each final price to five
places. Keep the grid base unrounded until all percentages are applied.
Prices outside ±999.99999 CHF/kWh serialize as null. For null, keep the
current input. A retained percentage follows the updated retail price.
A supplied internal price, including zero, selects CHF/kWh. If a price
rounds to 1000 CHF/kWh or more, hide results and prompt for a lower value.

For an active [fixed share](2026-12-fixed-share-local.md), use today’s
duration-weighted local energy mean including both inputs, rounded to
five decimals. Return null if the day lacks complete prices. Other local
fees remain separate. The planning model still requires non-negative
prices. Keep a negative estimate visible, hide old results and prompt for
a non-negative assumption. A zero price permits calculation.

## Participant history

For participants active today, fetch distinct participant/meter pairs, clearing
assignment ordering so repeated windows cannot duplicate a meter. Group readings
once by meter, meter type and direction, with sum and first/last timestamps.

Combine eligible summaries before extrapolating:
`annual_kwh = total * 365 / max((last - first).days, 1)`. Consumption uses `in` on
consumption/bidirectional meters; production uses `out` on production/bidirectional
meters. Non-positive or absent totals have no data. If neither direction has data, use
`DEFAULT_PARTICIPANT_CONSUMPTION_KWH` for consumption.

All history of each assigned meter is included once per participant, including
previous assignment windows. This planning approximation uses the combined
first-to-last span even for disjoint histories; billing ownership and community
weights do not apply.

## Physical self-consumption rate

Use every ZEV meter, including unassigned meters. Apply the same meter type
and direction pairs as participant history before grouping by timestamp.
Treat absent directions as zero. Compute `Σ min(produced_ts, consumed_ts) / Σ produced_ts`, preserving
timestamp-level netting. If the [metering split rules](2026-03-metering-import-and-quality.md#54-dashboard-summary)
fail or any contributing reading is daily, the rate is null. Even aligned
daily totals cannot establish simultaneous production and consumption.
This preserves participants, tariffs and any usable annual estimates.
The form keeps the current rate. An inline warning appears beside it while
the value matches the retained setting. A measured prefill clears the warning.
Zero production or consumption also gives null. Otherwise quantize
to `0.0001` in Python using Decimal.

## Verification

Run the feasibility suite on SQLite and PostgreSQL. Correctness coverage in
`feasibility/test_prefill.py` includes:

- `test_combines_meter_spans_before_extrapolation`
- `test_repeated_assignments_count_meter_history_once_per_participant`
- `test_zero_and_ineligible_directions_keep_the_default`
- `test_sql_rate_matches_decimal_interval_reference`
- `test_mismatched_readings_leave_the_measured_rate_unchanged` (both directions)
- `test_disjoint_production_and_consumption_have_no_local_pool`
- `test_omits_rate_for_negative_readings_even_when_period_total_is_positive` (both directions)
- `test_preserves_decimal_half_even_rounding` (fractional readings, multiple meters/timestamps)
- `test_ignores_other_zevs_and_includes_unassigned_pool_readings`

`test_prefill_view.py::TestFeasibilityPrefillHappyPath::test_keep_estimates_without_claiming_a_measured_rate`
covers mixed intervals and uniform daily readings.

Verify mixed tariffs, per-tariff VAT, partial and missing prices, feed-in
floors and add-ons, zero rates and complete-day fixed shares. Check price
limits at the endpoint and retained percentages in the form.
