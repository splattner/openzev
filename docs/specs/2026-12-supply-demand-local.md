# Feature spec: Supply and demand pricing for local energy

- Spec ID: SPEC-2026-12-supply-demand-local
- Status: Implemented in branch · Scope: Major · Type: Feature · Owners: Core maintainers
- Created: 2026-12-26
- Related: [#1317, step 2](https://github.com/splattner/openzev/issues/1317#issuecomment-7337446227), [proposed ADR 0061](../adr/0061-supply-demand-local-pricing.md)
- Impacted areas: Backend, frontend, invoice jobs, documents and transfers

## 1. Scope

Add a local pricing mode alongside [fixed share](2026-12-fixed-share-local.md).
Each quarter hour, measured demand and supply determine the share (§4).
Buyers and producers get one rate given the same readings, tariffs and
period-end VAT inputs. There is no advance quote.

Existing references work independently of the [#804 gate](2026-11-feed-in-spot-premium.md#53-release-gate)
for BFE quarter-hour prices. Exclude a formula editor, buyer-specific
tariffs, legal assessment and the BFE importer.

## 2. Tariff

Add `BillingMode.SUPPLY_DEMAND = "supply_demand"` to `Tariff.billing_mode`
and `ENERGY_BILLING_MODES`. The default remains `energy`.

| Version field | Rule |
|---|---|
| `category`, `energy_type` | Exactly `energy`, `local` |
| `producer_share_percent`, `fixed_price_chf`, `dynamic_source`, `rmp_source`, `minimum_price_chf_per_kwh` | Null. No bands or initial prices. Leave feed-in settings at their defaults |
| `include_feed_in_add_ons`, `local_zero_floor` | Boolean, default false |
| `grid_price_cap_percent` | [Existing cap](https://github.com/splattner/openzev/pull/1556), Decimal(5,2), 0.01–100. Default null (uncapped) |

Extend fixed-share checks in `Tariff.clean()`, serializers, band writes,
copies and import. Under lock enforce a unique local energy base and at
most one feed-in base on covered days in either write order. Permit separate
fees and later reference setup.

`TariffViewSet` CRUD, GET `series/` and POST `{id}/new-version/` and
`{id}/duplicate/` under `/api/v1/tariffs/tariffs/` retain `IsAuthenticated`,
`HasZevAccess` and scoped querysets. Admins and managers write, viewers read.
PATCH and copies inherit omitted options. Null clears the cap.

Reject in-place switches into or out of this mode even on a sole version
where `SERIES_FIELDS` has no siblings to compare. Start a differently named
series after ending the old one. Use 400 `supply_demand_mode_change` for
switches, `supply_demand_local_only` for category/type and
`supply_demand_price` for a price or share. Reuse band, source and
overlap errors otherwise.

## 3. Which readings count

Use the [allocation pool](../adr/0013-shared-allocation-service.md)
from `community_allocation_readings` and `community_totals_by_timestamp`.
C and P sum compatible IN and OUT kWh before attribution. Unassigned
readings count and raise warnings but bill nobody. Exclude held,
supplementary, live and forecast readings.

On each [Zurich day](../adr/0026-swiss-civil-time-for-billing.md) include
points with assignments, eligible readings or documented service, regardless
of `is_active`. Managers check the roster for silent unassigned meters.
Require both sides of the pool, IN for consumption and OUT for production.
Bidirectional meters require both channels, including explicit zeros.
Warn at setup and in readiness that a CSV with one signed value per
slot cannot satisfy this requirement.

### Partial days

Expect every UTC quarter in `period_window` between Zurich midnights
(92/96/100, distinct autumn offsets). Only documented connection or
removal shortens a day. Require every overlapping slot (14:00 for a
14:07 start). Readings wholly outside service block billing. If all meters on
one side are out of service, that side contributes zero.

Keep [ownership](../adr/0001-assignment-only-validity.md) unchanged.
Record one `MeterOperatingDay` per point and boundary date via `/metering/quality`
and GET/PUT/DELETE `/api/v1/zev/metering-points/{id}/operating-day/{date}/`
(scoped `can_manage`, enabled ZEV). Require `{start, end, operator_ref}`
with a nonempty offset-aware `[start, end)` within the day and an operator
record reference. GET returns 204 for an undocumented day. DELETE restores full-day checks. Audit changes and
apply reading locks and invoice impacts.

### Missing readings

Show managers the point, direction and offset-aware start in readiness.
Report up to eight examples across meters and directions, with a count of
additional problems. Distinguish an absent channel, an in-service gap and
an out-of-service reading. Check dynamic overlaps and changes of effective
price inside a quarter hour across the span, including on a fully priced day. Request
[redelivery](2026-03-metering-import-and-quality.md#42-sdat-ch-ebix-xml-importer)
first. Accept billable E88 estimates (condition 56). Never interpolate
a missing reading or infer zero. Without a replacement or agreed estimate,
block the affected period for manual settlement.

For permanent gaps managers can supply `estimate_ref` (approval reference,
1–100 characters) in the CSV wizard and POST `preview-csv/` and `csv/`
under `/api/v1/metering/import/`. Accept standard 15-minute rows with
explicit direction, only for missing in-service slots. Reject the whole
file for a blank value, held slot or overwrite. Recheck under the billing
lock, audit and save `MeterReading.estimate_ref` (default blank). Flag
affected slots and bills for every estimate source.
[Withdraw the estimate batch](2026-03-metering-import-and-quality.md#57-import-logs)
before importing a replacement. Overwriting with a measured value always
clears `estimate_ref`, even at equal energy. Every change triggers review.

Prefill that file with GET `/api/v1/metering/readings/missing-slots-csv/`
(`zev_id`, `date_from`, `date_to`, scoped `can_manage`), linked from
`/metering/quality`. List every missing in-service slot as `meter_id`,
`timestamp` (start with offset), `direction` and an empty `energy_kwh`.
Managers fill in the agreed values and import all meters at once. Limit
each download to the import row limit and return `missing_slots_limit`
for a longer file. With `estimate_ref`, require 15-minute interval starts.
A confirmation retry returns the original receipt under the billing lock.

### Repeated autumn hour listed once

Some portal exports give 96 of 100 slots on the autumn change day. The file
cannot show whether one hour is missing or both were added together, so
never guess. Managers can compare with the register or grid meter.

Check each meter and direction in standard 15-minute files with offset-less
Swiss times. Identify the source stream before routing signed values to
IN or OUT. Shift end labels to starts to identify the stored slots. A series lists the
hour once if these four slots are absent while the four before and the one
after them are listed:

- Start labels: 02:00 to 02:45 at +01:00.
- End labels: 02:45 at +02:00, then 02:00 to 02:30 at +01:00.

This gap alone needs no manual interval selection. Preview then returns
`autumn_hour_once: true`.
The wizard asks and sends `autumn_hour` to `preview-csv/` and `csv/` for
flagged files only. Changing the answer requires a new preview.

- `missing` (default) leaves the four slots absent, as today. If the export
  added both hours, filling them later counts that energy twice.
- `merged` splits each of the four values before the gap evenly between its
  slot and the slot one elapsed hour later. Round the earlier half up at four decimals
  and give the later slot the rest, so energy stays exact. Save
  `estimate_ref = "autumn-hour-merged"` on all eight slots.

Store all eight slots of a series or none. An identical merged overwrite
preserves the existing batch without a correction. A changed group moves
together to its new batch. Return 400 for `merged` if no
series matches, a slot is held, or any is stored and overwrite is off.
Return 400 for `missing` with overwrite if it would replace half of a merged
pair. Managers cannot enter the reserved reference or combine `estimate_ref`
with `merged`. Correct a merged hour by overwriting it with a file that lists
both hours. Withdrawing it removes the whole import it came with.

The estimate changes how eight quarter hours share the energy and therefore
their prices, never the day's total. Daily profiles are out of scope.

## 4. Rate and calculation boundary

Apply `split_consumption` and `split_production` against `min(C, P)`, then
daily community weights to quantities only. Skip local pricing if either
verified total is zero. Grid and export settlement still apply.

For positive billable local kWh require both [fixed-share inputs](2026-12-fixed-share-local.md#settlement),
even without grid draw or export. Resolve bands at Zurich slot start with
first-band fallback. Missing bands on static inputs block pricing. Zero
and negative prices are valid.

- **G** sums direct grid energy, per-kWh fees and levies across categories.
  Exclude percentages and flat fees. Fold period-end input VAT into bearing
  components once in inclusive mode. Registered uses net inputs and invoice
  VAT excluding producer credits. `not_registered` uses entered rates.
- **F** uses the sole `is_feed_in_base()` after minimum or premium, including
  percentage bands on G (even 0%). Optionally add all feed-in `add_on`
  tariffs such as HKN. Export payments and `local_sale_feed_in_chf` are independent.

Dynamic inputs must cover the slot without gaps, overlaps or a change of
effective price. Premium billing requires [Phase C verification and sign-off](https://github.com/splattner/openzev/issues/804#issuecomment-8010819241)
and settlement confirmation. Use the official slot price plus
`max(0, minimum − RMP)` for its Zurich quarter. Monthly invoices may wait
for both publications. Never substitute live or earlier prices.

Use Decimal CHF/kWh, precision 28, half-even, without intermediate rounding.

```text
w = C / (C + P)
L = min(F, G) + w × |G − F|
if local_zero_floor:               L = max(0, L)
if grid_price_cap_percent != null: L = min(L, G, grid_price_cap_percent / 100 × G)
```

Starting from the lower price, more demand never lowers L and more supply
never raises it, even with feed-in above grid. This differs from fixed
share, whose signed spread stays unchanged. With any cap both spreads give
the same price when F exceeds G. L can exceed G uncapped or fall below F.
For negative G the cap overrides the floor. Fees billed separately and
invoice taxes sit outside the cap. Leave [internal cost checks](https://github.com/splattner/openzev/issues/690)
separate.

Extract reference lookup from `TariffResolver._fixed_share_price`. Allow
`SupplyDemandRate(tariff_id, F, G, floor, cap)` in the energy tuple from
`ResolvedRates.rates`. In [pure pricing](../adr/0046-pure-invoice-pricing.md),
`_price_energy` uses the split's C and P for purchases and sales, converting
to `EnergyRate(tariff_id, L, None)` before `_add_rates`. Share only
the limits with fixed share. Reject scalar `price_at` for this mode.

Register both modes in `_energy`, `has_energy_price` and reference selection.
Populate `_banded` for either alone. Bulk-load readings, bands and series.
Cache inputs by exact UTC start and resolution within one ZEV, tariff set
and VAT basis. Reserve `_band_key` for static band lookup here. Recompute L
per scenario. Reset caches between participant transactions, even on rollback.

## 5. Billing checks

Under `/api/v1/invoices/invoices/`, POST `generate-all/` must run
`preflight_invoice_generation` before queueing even with flat prices.
Check the pool, then resolve the prices required by
`_billable_energy_types_by_reading`. Apply the same rules to synchronous
`generate/`, `{id}/calculation-preview/` (read only), `{id}/replace/`
and worker rechecks under [billing](../adr/0041-billing-input-advisory-lock.md)
and [source locks](../adr/0019-frozen-dynamic-price-evidence.md).

| First applicable failure, in order | API result |
|---|---|
| Unsupported resolution anywhere in the period | 400 `AllocationError` |
| Invalid dynamic configuration or premium prerequisites | Existing 409 dynamic or premium error |
| Mixed resolutions anywhere in the period | 400 `AllocationError` |
| Negative reading on a covered day | 400 `AllocationError` |
| Uniform hourly or daily readings | 409 `supply_demand_resolution` |
| Shifted quarter-hour start | 409 `supply_demand_alignment` |
| Missing roster side, missing in-service slot or reading conflicting with a window | 409 `supply_demand_incomplete` |
| Required price missing or conflicting | 409 [fixed-share errors](2026-12-fixed-share-local.md#errors) with neutral text, or underlying source error |

New 409s use `DynamicTariffError` with `code`, `error`, `tariff_id`,
`tariff_name` and `missing_at` (first affected UTC instant). GET `readiness/`
reports `detail_data.price_issues` and `ranges` including unused price gaps.
Use `bfe_publication_pending` for both publications absent in an open quarter,
otherwise `quarterly_rmp_missing` or `dynamic_price_gap` as applicable.
Link to data quality for operating windows, imports for readings and
tariffs for prices, including in `invoiceTariffProblem` and correction preview.
Use the same expected slots for the readiness meter check and pricing.

## 6. Checking and correcting an invoice

### Participant check

For each `local_energy` item (version × personal/shared × purchase/sale)
sum positive local quantities q and products. Use **unrounded** `Q = Σq`
and `A = Σ(q × L)` for the weighted price `s × A / Q` and amount `s × A`.
Set `is_local_sale` by direction (s = −1 sale, +1 purchase), even at zero
or negative prices. Round half up to 4 decimals for kWh, 5 for CHF/kWh
and cents per group before invoice VAT and cash rounding.

Print these quantities to four places and define C, P, F and G on the PDF. Store direction, formula,
options, estimated-input warning when applicable and “kWh-weighted average”
in the description. Participants check kWh × price allowing for display
rounding. On request a manager checks a date or total privately and
confirms the calculation or starts correction. Preserve [delivered copies](../adr/0045-delivered-documents-are-immutable-and-addressed-to-the-participant.md).

The [dashboard](2026-03-metering-import-and-quality.md#54-dashboard-summary)
already shows daily community totals, named participants' consumption,
production and local/grid amounts. The caller's hourly local share averages
`min(1, P/C)` weighted by their consumption. It hides surplus timing.
For a sole buyer using 1 kWh twice in the same hour, production of 1 then
3 kWh or 3 then 1 looks identical. At the §9 prices, the quarter-hour
rates of 17.8 and 12.9 Rp/kWh reveal the order.

Restrict interval detail to managers. Giving participants their own q
and L would let them sum charges independently but also recover
`w = (L − min(F, G)) / |G − F|` for known unequal inputs without binding limits.
Even a single-slot invoice can reveal this ratio.

### Frozen evidence

| Field | Type and rule |
|---|---|
| `Invoice.has_estimated_readings` | Read-only Boolean, default false. Freeze whether any relevant pool reading was estimated, including zeros on an invoice without a local line. Render in invoice detail and the standard PDF |
| `InvoiceItem.is_supply_demand` | Boolean, default false. True exactly on these local items. Read-only in `InvoiceItemSerializer` |
| `InvoiceLocalPriceEvidence.invoice` | One-to-one primary key, CASCADE. One row per invoice covering the mode, including days with no local trades |
| `InvoiceLocalPriceEvidence.payload` | Required JSON, internal only. Save atomically with items and [source evidence](../adr/0019-frozen-dynamic-price-evidence.md) |

Return the trace with priced lines. Schema 1 freezes the rules in §§3–6.
Use finite decimal strings, UUID snapshots, ISO Zurich dates, UTC instants
ending in Z and zero-based indices. Store each version and slot once.

```text
payload = {schema: 1, vat_mode, vat_date, vat_fraction, versions, lines, slots, entries}
version = [tariff_id, first_day, last_day, add_ons, floor, cap_pct_or_null]
line    = [item_id, version_index, bucket]
slot    = [utc_start, C, P, F, G, estimated]
entry   = [line_index, slot_index, reading_kwh, daily_share_or_null]
```

Clip versions to inclusive billing dates. At period end freeze `gross_rate`
for inclusive VAT (invoice `vat_rate` is zero), `vat_rate` for registered,
otherwise zero. Use `default`, `shared`, `producer_credit` and
`shared_producer_credit` buckets. Store entries in accumulation order only
for q > 0. Null share denotes personal readings. Multiple entries may
reference one slot. Require unique aligned UTC starts, positive C and P
and valid indices within version dates.

Recompute q from split and share, then w, L and signed products. Match
marked items one-to-one by ID, direction and rounded figures. Reject
orphan slots. Frozen F and G reproduce arithmetic after edits. They cannot
prove original roster or tariff selection. Cover all applicable source
windows under ADR 0019. Omit names and meter IDs. Never rebuild missing
evidence from current data.

### Private interval check

Add `InvoiceViewSet` GET `/api/v1/invoices/invoices/{id}/local-price-detail/?date=YYYY-MM-DD`.
Require `IsAuthenticated`, scoped `get_object()` and explicit
`zev.access.can_manage(user, invoice.zev)` even for historical reads
on a disabled ZEV. Return 404
outside scope or without marked items, 400 for a missing, invalid or
out-of-period date and 409 for absent or inconsistent evidence.

Reconcile the whole invoice's marked items before returning 200
`{rows: LocalPriceRow[]}` (private, no-store). Group q and signed products
by item and start on the Zurich date in invoice then UTC order. Use ISO
timestamps with offsets and unrounded decimal strings. Return empty rows
for a day without trades.

```typescript
type LocalPriceRow = {
  item_id: string, start: string, end: string, direction: 'purchase' | 'sale',
  kwh: string, feed_in: string, grid: string, weight: string, local: string,
  amount_chf: string, estimated: boolean
}
```

In `InvoiceDetailPage` at `/billing/invoices/:invoiceId` show eligible
managers a date picker calling `getLocalPriceDetail(id, date)` for marked
invoices. Show CHF/kWh and the reconciliation result. Label `weight` as demand
weight and explain the invoice average. Show the same inputs and formulas as
on the tariff without a second disclosure or synthetic example. Label each
value on narrow screens. Round for display to nine significant digits, marking approximations
with ≈ and letting the manager expand each to its original decimal string.
Discard rows and stale responses on scope, invoice or date change. Exclude
raw evidence from ordinary serializers, logs, participant exports and MCP.

### Corrections

Extend [reading impacts](2026-03-invoice-lifecycle-and-communication.md#46-reading-correction-impact)
on current or frozen mode dates to all overlapping non-cancelled ZEV
invoices. Include unassigned changes, zero becoming positive and former
members with continuing assignments. Review both sides together.

- Regenerate drafts explicitly or replace eligible approved or sent unpaid
  invoices atomically. Failure preserves the original.
- For paid or partly paid positive bills use full reversal then regeneration
  where eligible. Partial credits leave impacts open.
- [Paid bills with totals ≤ 0](../adr/0037-issued-invoices-are-corrected-not-deleted.md)
  retain the original rate, payment and evidence even if buyers are
  rebilled at a new rate. Leave the impact open. In `InvoiceDataReviewActions`
  enable read-only `calculation-preview/` for managers on these payouts.
  Show issued minus recalculated `total_chf` once per payout, including
  export changes. The ZEV carries any surplus or shortfall until manual
  reconciliation. Never redistribute it automatically.

## 7. Outside settlement

| Surface | Behaviour |
|---|---|
| Tariffs | `TariffSerializer` returns mode, options, empty periods and null price summaries. On `/tariffs` (`ZEV_SCOPE`), explain when to choose this mode or a fixed producer share. Describe the quarter-hour ZEV totals, midpoint for equal positive totals and price direction on either side before limits. Show price inputs, both formulas and the 12.9 Rp./kWh example inline. Explain why there is no advance quote in the tooltip. `TariffForm` and `TariffVersionForm` keep coverage, disclosure risk, publication delay and limits visible. Hide share, bands and source |
| Overview and contract PDFs | Print inputs, VAT, rule, options in order, publication delay and a labelled synthetic example. Use a dash for the unknown price. State the cap or absence of one in clause 5 and appendix. Remove uncapped grid ceiling promises. Explain negative G and feed-in above grid in forms and contracts. No compliance or savings claim |
| History | Compare dated options in `TariffDetailPane`. No numeric share or delta. GET `/api/v1/tariffs/tariffs/progression/` returns `slots: []` and `incomplete` reason `requires_allocation` for affected local intervals. Never plot fees alone or join across gaps |
| MCP | `explain_invoice` shows frozen descriptions and weighted figures, retaining four-decimal precision on marked quantities. `period_readiness` passes issue codes. No interval or forecast tool |
| ElCom | When profiles are available, report `requires_allocation` for the active local rule. Withhold the local quote and any ratios |
| Feasibility | GET `/api/v1/feasibility/prefill/{zev_id}/` returns null `internal_energy_price_chf_per_kwh` and `internal_price_requires_input: true` for this active mode (false otherwise). Clear the default in `applyPrefillToFormValues` and require an explicit non-negative estimate |
| [Price feed](2026-12-price-feed.md) | Stay meter-free even historically. For affected `component=local` slots GET `/api/v1/price-feed/current/` returns 404 (JSON `complete: false` or empty plain body). GET `/api/v1/price-feed/series/` omits them with `X-Price-Feed-Complete: false` at either resolution. Preserve other windows, grid and feed-in |

### [Savings estimates](2026-12-participant-savings.md) ([#939](https://github.com/splattner/openzev/issues/939))

Under `/api/v1/metering/readings/` retain authenticated participation
checks. For any range touching this mode, GET `savings/` returns
200 `{"unavailable":"privacy"}` before reading meters or prices.
Varying simulated production can reveal supply ratios beyond the billed totals.

GET `managed-savings/` requires `can_manage`. Estimate purchases from
current readings, historical tariffs and monthly VAT dates. Include required
feed-in inputs in `consumption_replay`. Baseline uses C and P. For `more_local`
use `P′ = P + C × extra_local_pct / 100` for both split and price. Only
the split caps sharing at demand. `without_zev` uses the reference price.
Return `unavailable: allocation` for pool errors, `unavailable: tariff` for
baseline price gaps and null `more_local` for alternative-only gaps.
No writes, provider calls, supplementary self-use or interval output.

Regenerate OpenAPI for `Tariff` and `TariffInput` with `'supply_demand'`.
Map `PreviewCsvImportPayload.estimateRef?: string` to `estimate_ref` and
`autumnHour?: 'missing' | 'merged'` to `autumn_hour`.
Reuse `TariffVersionInput` options. Add `Invoice.has_estimated_readings`,
`InvoiceItem.is_supply_demand: boolean`,
`LocalPriceRow`, `FeasibilityPrefill.internal_price_requires_input: boolean`,
`'requires_allocation'` to `TariffProgressionIncompleteReason` and `'privacy'`
to `SavingsEstimate.unavailable` and `SavingsEstimateSerializer`.
Clear stale results in `SavingsPanel` and explain why. Translate UI and PDFs
in de/fr/it/en.

## 8. Deployment and recovery

Upgrade web and billing workers before activation. Bump [transfer format](2026-08-zev-transfer-archive.md)
from 20 to 23. Read versions 1–20 and 23, rejecting the independent formats
21 and 22. Version 20 already carries boundary readings. Include the tariff mode,
`has_estimated_readings` in `INVOICE_FIELDS`, `is_supply_demand` in `INVOICE_ITEM_FIELDS`
and `local_price_evidence` (payload or null) in compact invoice JSON.
Remap item IDs per invoice. Preserve version snapshots. Validate §6 atomically
even without tariffs. Older archives default to false/null. Documents-only
transfers stay unchanged. Include operating days under their point and
`estimate_ref` on billable CSV rows only. Restore approved estimates in one
removable batch per reference. Merged autumn slots stay with the ordinary
readings. Exclude references from `MeterReadingSerializer`
and participant downloads.

GET `/api/v1/zev/zevs/{id}/export/` normally permits viewers. If the
selected invoices include evidence, require `can_manage` inside the
archive snapshot, including when all sections are implicit. Return 403
to viewers and explain in `ZevExportModal` how to omit invoices.

Register evidence via `invoice__zev` and operating days via
`metering_point__zev` in `backups.registry.ZEV_SECTIONS`. Verify instance
and community restores. Measure actual archive sizes for the §9 fixture.
Reject exports exceeding existing archive limits and migration reversal
with dependent rows. Restore a compatible backup for rollback.

## 9. Acceptance

Extend the [premium examples](2026-11-feed-in-spot-premium.md#121-related-proposals-and-acceptance-examples)
with one buyer, one producer, explicit zeros elsewhere and flat F = 8,
G = 27.6 Rp/kWh. No fixed-share tariff, VAT, limits, cash rounding or fees.

| Zurich start | C kWh | P kWh | w | L Rp/kWh | Shared kWh | Buyer CHF | Sale CHF |
|---|---:|---:|---:|---:|---:|---:|---:|
| 12:00 | 1 | 3 | 1/4 | 12.9 | 1 | 0.1290 | −0.1290 |
| 12:15 | 8 | 2 | 4/5 | 23.68 | 2 | 0.4736 | −0.4736 |

`8 + 0.25 × (27.6 − 8) = 12.9`. For 3.0000 kWh the buyer sees
`0.6026 / 3 → 0.20087` CHF/kWh and CHF 0.60. The producer sees −0.20087
and CHF −0.60. Averaging rates gives 18.29 Rp/kWh and pooling first gives
20.6, both wrong. Settle 2 exported kWh (CHF −0.16) and 6 grid kWh
(CHF 1.656 before rounding) separately. The producer total is CHF −0.76.
At 100 extra points the first P becomes 4 and L = 11.92 with the same
shared kWh. With C = 0.0040, P = 0.0120 the PDF shows 0.0040 kWh at
0.12900 CHF/kWh and CHF 0.00 from unrounded CHF 0.000516.

### Boundary cases

- **Partial day.** On a 96-slot day the sole PV meter needs 40 OUT readings
  if connected at 14:00 (grid-only before), 56 if removed at 14:00 and
  all 96 without documentation. A missing required slot blocks billing.
- **Permanent gap.** An hourly register total of 1 kWh less three readings
  totalling 0.75 leaves 0.25 kWh. Import the agreed estimate, mark the bill
  and flag it for review if the supplier later reports 0.24.
- **Autumn hour, missing.** An export lists 96 of 100 slots totalling 9.6 kWh
  against a register total of 10. With start labels the prefilled file lists
  02:00 to 02:45 at +01:00, with end labels 02:45 at +02:00 and 02:00 to
  02:30 at +01:00. Agreed estimates of 0.1 kWh each complete the day. With two
  bidirectional meters one import covers all 16 rows.
- **Autumn hour, merged.** The 96 slots total 10 kWh, matching the register.
  With start labels, 0.2001 listed at 02:00 becomes 0.1001 at 02:00 +02:00 and
  0.1000 at 02:00 +01:00. With end labels it becomes 01:45 and 02:45, both at
  +02:00. All 100 slots exist, eight are flagged and the total stays 10 kWh.
- **Settled payout.** Correct C from 10 to 30 kWh with P fixed at 10.
  The rate rises from 17.8 to 22.7 Rp/kWh. The buyer now owes CHF 2.27
  for local energy. The producer keeps CHF 1.78. The ZEV holds
  `−1.78 − (−2.27) = +0.49` CHF until reconciliation.

`invoices/test_supply_demand.py` · `TestSupplyDemand` (12 methods).
Each row identifies a lead scenario. The additional tests in §10 cover the related cases in that row.

| Test | Expected result |
|---|---|
| `test_lines` | Reconcile both examples, shared and personal prosumer lines. Unassigned production of 2 of the first 3 kWh still yields 12.9 without credit for that meter |
| `test_limits` | Adding 2 Rp HKN raises 12.9 to 14.4. With F = 30, G = 20, C = 1 and P = 3 give 22.5, C = 8 and P = 2 give 28. Both give 20 with a 100% cap and 16 with 80%. At balance F = −8, G = −2 gives −5, then 0 with floor, then −2 with that cap |
| `test_vat` | At balance with F = 0.08 and VAT-bearing net G = 0.276 CHF/kWh, inclusive 8.1% gives 0.189178 and 7.7% gives 0.188626. Registered and unregistered give 0.178 before invoice taxes |
| `test_sources` | Band fallback, 0%, missing add-on, intra-slot price change, both publications across quarters, closed gate |
| `test_pool` | Partial days, permanent gap and both autumn cases above, with start and end labels. Switching between `missing` and `merged` never changes the day's total. Reject an estimate file with one blank, held or existing slot. Explicit zeros skip L. Missing side or channel, conflicting window, mixed, coarse and shifted inputs follow §5 in preflight, preview and worker. Readiness includes unused gaps |
| `test_replay` | Both DST days and scenario orders. Flat inputs without fixed share. Reprice zero production becoming positive. Personal savings return only `privacy` even for mixed ranges |
| `test_evidence` | Reconcile after VAT edits, transfer without tariffs and restore. Reject missing or foreign lines. Round-trip 21 participants × 365 days × 48 shared slots/day, one entry each, on 252 monthly bills within archive limits. Check bounded query counts |
| `test_corrections` | Unassigned zero becoming positive flags former holder and both sides. Failed replacement rolls back. Preview the paid example above without changing the payout |
| `test_detail` | Manager verifies a day. Deny foreign, viewer and participant-only access including archive export. No interval data in PDF, public views or MCP |
| `test_writes` | Both overlap orders, sole-version switch rejection, copy and clear |
| `test_documents` | Weighted and fractional PDF lines, estimated flag, contract and overview with and without cap |
| `test_unavailable` | Mode boundary gaps in progression and feed, explicit feasibility estimate |

Build and type-check the frontend. Test form switching,
manager detail access, savings and prefill clearing, and gap rendering on
desktop and at 400 px. Use synthetic fixtures only.

## 10. Implementation and verification map

| Requirement | Implementation | Further coverage beyond the twelve methods |
|---|---|---|
| §2 Version fields, exclusions and permissions | Tariff model, serializers, band checks and copy actions use the existing write lock. UI forms reuse limit fields. | Tariff API and form switching tests, mode and band errors |
| §§3, 5 Physical pool, gaps and corrections | `metering.pool.check_pool` scans a single ordered reading cursor and checks explicit channels against assignment, reading and service days. Readiness, preflight, preview, generation and manager replay share that check. | `test_worker_preflight_and_preview_agree`, `test_pool_is_bounded_and_removal_does_not_discard_readings`, `test_agreed_estimate`, `test_operating_day_protects_history_and_bounds_export`, `test_manager_savings_honour_documented_connection` |
| §3 Clock changes | Standard CSV planning detects the repeated hour per stream. Confirmation binds the choice to the preview. | `test_single_autumn_hour`, `test_signed_meter_changes_direction_between_folds` and `test_agreed_autumn_hour_across_both_channels` exercise start and end labels |
| §4 Allocation, inputs and rounding | `TariffResolver._local_references` and `SupplyDemandRate.resolve` use period VAT, exact UTC slots and the current scenario. | `test_band_fallback_and_zero_percent_feed_in`, `test_intra_slot_price_change_and_unused_gaps` and the two-mode premium test across quarters in `test_dynamic_pricing.py` |
| §6 Frozen evidence and recovery | `local_evidence.freeze` and `reconcile` validate signed, grouped lines. Only manager detail reads private intervals. | `test_invalid_transfer_rolls_back_even_without_tariffs`, `test_restore_and_replay`, invoice detail component access test |
| §6 Issued bills | Reading and service changes flag overlapping invoices on current and frozen dates. Paid payouts keep their original arithmetic. | `test_unassigned_production_changes_both_sides_and_frozen_dates`, `test_failed_replacement_preserves_evidence` and `test_corrections` |
| §7 Other surfaces | Inline tariff calculation, derived documents, progression gaps, manager-only replay and explicit planning estimates. Existing MCP tools project the summary and readiness responses. | `test_supply_demand_omits_only_the_measured_window`, `test_zero_production_has_no_local_trade_until_simulation`, tariff detail and form, dashboard, progression and feasibility component tests |
| §8 Transfer and backups | Transfer format 23 carries remapped private evidence and point windows. Both backup scopes preserve IDs. | `test_operating_day_and_separate_approved_batch`, `test_year_without_tariffs`, `test_restore_and_replay` |

### Operator sequence

1. Drain billing and import jobs, take a restorable backup and migrate
   tariffs 0029, metering 0019 and invoices 0043. Existing invoices keep
   false markers and no trace. Existing readings keep blank references.
2. Deploy matching API, UI, worker and scheduler versions before creating
   a series. Review the meter roster and references, run readiness, preview
   and check both a purchase and a sale before releasing documents.
   The #804 publication and settlement gate stays closed.
3. To stop future use, end the series and configure another for later
   dates. Keep the matching application version for historical replay.
   Reversals refuse dependent tariffs, marked items, evidence, service
   windows and estimate references. For an application rollback, stop writes,
   restore the compatible pre-upgrade database and documents together and
   reconcile intervening payments and delivered copies before resuming.

A synthetic 2026 export of the ZEV, participants and invoices only, with
21 participants, 252 monthly invoices and 367,920 entries, measured
2,294,077 bytes compressed, 34,697,266 bytes expanded and 34,683,013 bytes
for the invoice member. IDs and names change compression. This measurement
does not include meter series, attachments or digital copies.

### Source boundaries

The [BFE publication schedule](https://www.bfe.admin.ch/de/referenz-marktpreise)
and [federal amendment](https://www.fedlex.admin.ch/eli/oc/2026/99/de) concern
export remuneration. They do not define this local price. The local rule,
optional limits and approved split are openZEV product choices.
Check [EnV article 16b](https://www.fedlex.admin.ch/eli/cc/2017/763/de#art_16_b) for tenancies and leases
separately. The [VSE Metering Code on gaps](https://www.strom.ch/system/files/media/documents/20261203-be-metering-code-schweiz.pdf#page=34), [replacement values](https://www.strom.ch/system/files/media/documents/20261203-be-metering-code-schweiz.pdf#page=39)
and [SDAT profiles](https://www.strom.ch/de/media/13628/download#page=8)
inform the treatment of operator replacement values. A manager-entered
estimate does not confer operator approval.
