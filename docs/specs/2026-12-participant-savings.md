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

Compare recorded purchases with a utility price or a higher local share.
A household can use a published benchmark or enter its own variable price.

## 2. Scope

Compare variable purchase costs only, including weighted shares of community
meters. Exclude fixed, metering and capacity fees, one-off charges, export
credits, payments and invoice-level cash rounding. Corrected data, edited
tariffs and monthly rounding can also cause differences from past bills.
Forecasts, hypothetical equipment, prospect simulations and MCP are out of scope.

## 3. Actors, permissions and ZEV scope

Require `IsAuthenticated` (401 otherwise), an enabled ZEV and a matching
participation satisfying `access.live_participant_q()` (no end date or ending
today or later). A mismatch returns 404.

- Personal replay requires `user=request.user`, including for dual-role users.
- Managed replay requires `access.can_manage` (admin or manager of the selected
  community). Viewers have no management access. Skip the solar assignment,
  feature flag and history lookups, even for the manager's own meter.
  Return `behind_meter=false` and null solar objects in this mode.

## 4. Data model

No migration or stored result. Only official readings enter allocation
and billing. Personal solar history stays in statistics.

## 5. API contract

Under `/api/v1/metering/readings/`, GET `savings/` and `managed-savings/`
validate `SavingsParams` (400 on invalid inputs). The route determines the
access check. Return `SavingsEstimateSerializer` data with HTTP 200 and
`Cache-Control: private, no-store`. Dates are ISO calendar dates in Swiss civil time.

| Query parameter | Constraint |
| --- | --- |
| `participant_id`, `zev_id` | Required UUIDs |
| `date_from`, `date_to` | Required inclusive range of 1–366 days |
| `grid_chf_per_kwh` | Manual decimal 0–99.99999 with up to five places, variable charges and VAT included |
| `reference` | Alternative to manual entry. Supply exactly one of the two fields. Accept H1–H8 or C1–C7 only when available for the entire period. |
| `extra_local_pct` | Integer 0–100, default 20, percentage points per interval |

On failure return only `unavailable` and, for a failed monthly baseline,
`missing_month` (first day). Reasons are `no_readings` for no assigned
consumption, `allocation` for inconsistent readings including mixed
resolutions, and `tariff` for a missing rate or invalid dynamic configuration.
On success `unavailable` is null and the following fields are present.

| Field | Meaning |
| --- | --- |
| `reference` | Only for a successful published-price comparison. The actual option applied, as defined below. |
| `includes_shared`, `behind_meter` | Booleans for included community consumption and an overlapping personal assignment with behind-meter generation |
| `totals` | Scenario set with `baseline`, `without_zev` and nullable `more_local` |
| Each scenario | Numeric `total_chf`, `grid_kwh`, `local_kwh`, `delta_chf`, `delta_grid_kwh`. Differences are scenario minus baseline. Local means supplied by the ZEV. |
| `months` | Ascending array by Swiss month, including partial months. Each has `month` (first day), `incomplete` (boolean), `scenarios` (null without purchases) and `solar` (null without an applicable assignment). |
| `minimum_pct` | Required coverage as a percentage, default 95 |
| `solar` | Nullable measured self-use summary with numeric `self_kwh` and `value_chf` |
| Monthly `solar` | Same fields plus inclusive source bounds `start`, `end`, `coverage_pct` and `reason` (null, `no_data` or `low_coverage`). Withhold kWh and CHF as null on either failure. Dates and coverage are null without a source window. |

### Price and participant options

GET `savings-options/` takes `zev_id`, `date_from` and `date_to` with the
same limits and no-store policy. Require management access or a live link.
Return `participants` and `references`. Scope participants to the caller's
live links, or all live links in the selected ZEV for management.
Each has `id`, `name`, `valid_from` and `meters`. List each personal consumption
or bidirectional meter assigned during the period once, with its primary
`meter_id` and trimmed `location`. Exclude shared meters and private notes.
Each option has `source` (profile code), `annual_kwh` and `prices` with
`year` and a decimal `chf_per_kwh` string per year.
Resolve again on submission. Never substitute another profile or year.

Use the same unambiguous operator, connection postcode and year match as
the [VSE comparison](2026-09-vse-tariff-import.md#91-elcom-comparison).
Refresh offline via `manage.py fetch_elcom_profiles 2026 2027`. For each
[ElCom standard product](https://energy.ld.admin.ch/elcom/electricityprice)
subtract metering from the total in Rp/kWh, then subtract annual energy
and grid base and power fees in CHF × 100 / profile kWh. The shared
[ElCom fixture](2026-12-elcom-advisory.md) retains the municipality, published
total, metering and summed annual fees. Derive net variable Rp/kWh to nine
decimal places, half up. Omit conflicting, discounted or incomplete observations.
Use the profile volumes in [ElCom's guide, §7.3](https://www.elcom.admin.ch/dam/de/sd-web/r2cyvoFjFaT1/Wegleitung%20zur%20Tarifdeklaration%20f%C3%BCr%20Tarife%202027%20-%20DE.pdf).

Require a VAT record covering each selected year segment. Add VAT and
convert to CHF/kWh. Only the UI rounds rates to five decimal places.
A similar imported rate cannot establish which standard product applies.

### Calculation

For ranges touching [supply and demand](2026-12-supply-demand-local.md#savings-estimates-939),
personal requests return only `{"unavailable":"privacy"}` after checking participation
and before meter or price access. Manager replay checks the billing pool, loads both
references and uses P + C × extra_local_pct / 100 for the split and the price.
A pool failure gives `allocation`, a baseline price gap gives `tariff` and an
alternative-only gap gives a null `more_local`.

1. Resolve personal assignments and shared weights at the reading date
   through `invoices.replay.consumption_replay`. Price purchases by month
   with `price_invoice`, the physical pool, historical bands, percentage
   bases, stored dynamic prices and the ZEV VAT mode. Resolve VAT at the last selected
   day of each month, as for separate monthly invoices.
   Require applicable prices, including a grid base for nonzero percentages.
   For [fixed share](2026-12-fixed-share-local.md) also load the feed-in base
   and, if the version includes them, the add-ons. Other feed-in tariffs stay
   outside replay. Missing required prices make the comparison unavailable.
   Explicit zero prices count. Mark a month `incomplete` if any selected
   day lacks an assigned consumption meter or has fewer readings than
   expected across personal and shared meters. Count daily, hourly, half-hour or
   quarter-hour slots using the actual length of each Swiss day. For supply and
   demand days the successful physical pool check already verifies every
   in-service slot. A documented partial day needs no additional readings
   outside service. Still require an assigned consumption meter.
2. For `more_local` increase hypothetical production at each interval by
   community demand × extra points / 100. The shared allocation split caps
   local supply at demand. Zero extra points reuse the baseline. A price
   missing only here withholds this scenario alone.
3. For `without_zev` multiply baseline grid plus local kWh by the entered
   rate or the selected reference for that Swiss year. This preserves existing solar self-use.
4. Value measured solar self-use separately at the same rate. Apply the
   [coverage rule](2026-10-supplementary-energy-data.md#44-coverage) each
   month to this participation's eligible source windows via `gross_energy`.
   Disabled or missing history yields `no_data`. Never extrapolate, add
   these quantities to official purchases or assume matching intervals.
5. Round flat-rate products to cents with `ROUND_HALF_UP`. Sum displayed
   months, skipping empty purchase months for comparisons. Withhold the
   corresponding total if any relevant month lacks an alternative price
   or sufficient solar coverage. Report dates per source month only.
   Windows separated by an unassigned month remain distinct.

## 6. Async and integration behavior

Synchronous stored-data reads only. No price fetch, sync, task or invoice generation.

## 7. Frontend

At `/dashboard?tab=savings`, `SavingsPanel` groups meter locations by
participation under **Consumption site**. Use meter IDs for blank locations
or the participant name if no meter exists. Disambiguate by start date,
then meter IDs or short participation ID. Management sees the participant
name and must explicitly select anyone else's entry. Show a sole default site
as text in management mode. Keep the selector focused after a manual choice. Submit the participation ID.

Keep explicit dates or default to the previous complete Swiss billing period.
Offer [shortcuts](2026-09-swiss-civil-time.md#period-defaults-and-shortcuts) for last year
and twelve complete Swiss months, plus custom dates. Suggest H4 when available,
otherwise manual entry. Explain that extra points apply even at night.
Show each profile's description, code, annual kWh and rounded CHF/kWh by
year before and after selection. Explain H and C below the picker. Hide
the picker when no prices match. Always allow manual entry.

Submit `SavingsParams` explicitly. Key `SavingsEstimate` by account and inputs,
discard it on edits and reset the form on account, community or link changes.
Show `without_zev.delta_chf` as savings and `-more_local.delta_chf` as additional
savings. Label losses as extra costs on cards and keep signs in monthly rows.
Show monthly costs alongside savings, a multi-month total, empty months and
dashes for missing prices. Hide the additional comparison at zero points.
Below 42 rem, move it and the baseline cost into a disclosure. Reveal grid
and local kWh and `-more_local.delta_grid_kwh` on demand without refetching.

Keep **Without ZEV** consistent across months. Show solar self-use and
avoided grid costs separately with monthly dates and coverage, even when
purchases are missing. When `canManage` is true, an empty participant list links
to `/participants`, missing prices to `/tariffs`, and missing readings or an
allocation failure to `/metering/quality` with `period_start` and `period_end`.
Managers keep these links when they select their own entry. Users without
`canManage` see no management links. For a tariff error they are directed to
the community manager. Show the first affected month only if the response
includes `missing_month`. Translate all copy in de, fr, it and en.

## 8. Risks and mitigations

Name incomplete months. Flag shared consumption and withheld values. Show the failing
month when known. Reverting removes the surface without data recovery.

## 9. Test plan

The 22 `SavingsTests` cover personal and managed isolation, replay against monthly
invoice previews, VAT changes, dynamic price gaps, weighted meters, Swiss
clock changes, incomplete readings and disjoint solar windows. Check ElCom
fee removal against source observations and verify read-only replay with
an existing invoice. The 14 dashboard cases cover prices, site selection,
comparisons, resubmission and scope. Inspect desktop and phone layouts.
