# Feature spec: Supply and demand pricing for local energy

- Spec ID: SPEC-2026-12-supply-demand-local
- Status: Draft · Scope: Major · Type: Feature · Owners: Core maintainers
- Created: 2026-12-26 · Target release: Pending design review
- Related: [#1317, step 2](https://github.com/splattner/openzev/issues/1317#issuecomment-7337446227), [proposed ADR 0061](../adr/0061-supply-demand-local-pricing.md)
- Impacted areas: Backend, frontend, invoice jobs, documents and transfers

## 1. Recommendation

Add a local pricing mode alongside [fixed share](2026-12-fixed-share-local.md).
Each quarter hour, measured demand and supply determine the share (§4).
Buyers and producers get one rate given the same readings, tariffs and
period-end VAT inputs. There is no advance quote.

**Decisions for review**

- Require complete channels across the community (§3).
- Freeze each calculation. Give participants weighted lines and private
  interval checks through managers (§6). Restrict replay to managers (§7).
- Allow existing references independently of Phase C. Preserve the
  [#804 gate](2026-11-feed-in-spot-premium.md#53-release-gate) for BFE
  quarter-hour prices. Exclude a formula editor, buyer-specific tariffs,
  legal assessment and the BFE importer.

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
readings count and raise warnings but bill nobody. Flag a slot as estimated
if any billable reading has SDAT condition 56. Exclude held, supplementary,
live and forecast readings.

One gap can change both quantity and rate for everyone. Apply the following
checks on [Zurich days](../adr/0026-swiss-civil-time-for-billing.md) covered by this mode.

- Require every point assigned or contributing eligible readings that day,
  regardless of `is_active`. Consumption needs IN, production OUT,
  bidirectional both. A pool missing either direction fails, including
  a community with no configured production.
- Match each channel to every UTC quarter-hour start between local midnights
  (half-open `period_window`, 92/96/100 starts, distinct autumn offsets).
  Never fill or resample. A signed bidirectional CSV with one direction per
  slot is insufficient. Warn at setup and in readiness.
- A silent unassigned point has no dated presence. Show the roster for
  managers to check against their import. Only explicit readings prove zero.

Apply `split_consumption` and `split_production` against `min(C, P)`, then
daily community weights to quantities only. Skip local pricing if either
verified total is zero. Grid and export settlement still apply.

## 4. Rate and calculation boundary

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
L = F + w × (G − F)
if local_zero_floor:               L = max(0, L)
if grid_price_cap_percent != null: L = min(L, G, grid_price_cap_percent / 100 × G)
```

Keep the signed spread. L can exceed G uncapped or fall below F capped.
For negative G the cap overrides the floor. Fees billed separately and
invoice taxes sit outside the cap. Leave [internal cost checks](https://github.com/splattner/openzev/issues/690)
separate.

Extract reference lookup from `TariffResolver._fixed_share_price`. Allow
`SupplyDemandRate(tariff_id, F, G, floor, cap)` in the energy tuple from
`ResolvedRates.rates`. In [pure pricing](../adr/0046-pure-invoice-pricing.md),
`_price_energy` uses the split's C and P for purchases and sales, converting
to `EnergyRate(tariff_id, L, None)` before `_add_rates`. Share interpolation
and limits with fixed share. Reject scalar `price_at` for this mode.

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
| Missing side, channel or slot | 409 `supply_demand_incomplete` |
| Required price missing or conflicting | 409 [fixed-share errors](2026-12-fixed-share-local.md#errors) with neutral text, or underlying source error |

New 409s use `DynamicTariffError` with `code`, `error`, `tariff_id`,
`tariff_name` and `missing_at` (first affected UTC instant). GET `readiness/`
reports `detail_data.price_issues` and `ranges` including unused price gaps.
Use `bfe_publication_pending` for both publications absent in an open quarter,
otherwise `quarterly_rmp_missing` or `dynamic_price_gap` as applicable.
Link to imports for readings and tariffs for prices, including in
`invoiceTariffProblem` and correction preview.

## 6. Checking and correcting an invoice

### Participant check

For each `local_energy` item (version × personal/shared × purchase/sale)
sum positive local quantities q and products. Use **unrounded** `Q = Σq`
and `A = Σ(q × L)` for the weighted price `s × A / Q` and amount `s × A`.
Set `is_local_sale` by direction (s = −1 sale, +1 purchase), even at zero
or negative prices. Round half up to 4 decimals for kWh, 5 for CHF/kWh
and cents per group before invoice VAT and cash rounding.

Print these quantities to four places on the PDF. Store direction, formula,
options, estimated-input warning when applicable and “kWh-weighted average”
in the description. Participants check kWh × price allowing for display
rounding. On request a manager checks a date or total privately and
confirms the calculation or starts correction. Preserve [delivered copies](../adr/0045-delivered-documents-are-immutable-and-addressed-to-the-participant.md).

Omit interval detail and weights from participant views. Without binding
limits and with unequal references, `w = (L − F) / (G − F)`. Even one
billed slot can reveal the ratio. For example, a CHF 3.07 line and a
known CHF 1.78 contribution expose CHF 1.29 for the remaining 10 kWh.
That gives w ≈ ¼ at the §9 prices. Overlapping estimates carry the same risk.

### Frozen evidence

| Field | Type and rule |
|---|---|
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
invoices. Show CHF/kWh and the reconciliation result.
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
  where eligible. Partial credits leave impacts open. For paid totals ≤ 0
  leave impacts open for manager review, hide and explain unavailable
  [corrections](../adr/0037-issued-invoices-are-corrected-not-deleted.md).
  Never auto-adjust another bill.

## 7. Outside settlement

| Surface | Proposed behaviour |
|---|---|
| Tariffs | `TariffSerializer` returns mode, options, empty periods and null price summaries. On `/tariffs` (`ZEV_SCOPE`), `TariffForm` and `TariffVersionForm` show the rule, coverage requirements, disclosure risk and limits. Hide share, bands and source |
| Overview and contract PDFs | Print inputs, VAT, rule, options in order, publication delay and a labelled synthetic example. Use a dash for the unknown price. State the cap or absence of one in clause 5 and appendix. Remove uncapped grid ceiling promises. Explain negative G in forms and contracts. No compliance or savings claim |
| History | Compare dated options in `TariffDetailPane`. No numeric share or delta. GET `/api/v1/tariffs/tariffs/progression/` returns `slots: []` and `incomplete` reason `requires_allocation` for affected local intervals. Never plot fees alone or join across gaps |
| MCP | `explain_invoice` shows frozen descriptions and weighted figures. `period_readiness` passes issue codes. No interval or forecast tool |
| Feasibility | GET `/api/v1/feasibility/prefill/{zev_id}/` returns null `internal_energy_price_chf_per_kwh` and `internal_price_requires_input: true` for this active mode (false otherwise). Clear the default in `applyPrefillToFormValues` and require an explicit non-negative estimate |
| [Price feed](2026-12-price-feed.md) | Stay meter-free even historically. For affected `component=local` slots GET `/api/v1/price-feed/current/` returns 404 (JSON `complete: false` or empty plain body). GET `/api/v1/price-feed/series/` omits them with `X-Price-Feed-Complete: false` at either resolution. Preserve other windows, grid and feed-in |

### [Savings estimates](2026-12-participant-savings.md) ([#939](https://github.com/splattner/openzev/issues/939))

Under `/api/v1/metering/readings/` retain authenticated participation
checks. If **any** requested date uses this mode, GET `savings/` returns
only 200 `{"unavailable":"privacy"}` before looking up references or readings.
This covers every scenario, even a purchase created only by simulation.

GET `managed-savings/` requires `can_manage`. Estimate purchases from
current readings, historical tariffs and monthly VAT dates. Include required
feed-in inputs in `consumption_replay`. Baseline uses C and P. For `more_local`
use `P′ = P + C × extra_local_pct / 100` for both split and price. Only
the split caps sharing at demand. `without_zev` uses the reference price.
Return `unavailable: allocation` for pool errors, `unavailable: tariff` for
baseline price gaps and null `more_local` for alternative-only gaps.
No writes, provider calls, supplementary self-use or interval output.

Regenerate OpenAPI for `Tariff` and `TariffInput` with `'supply_demand'`.
Reuse `TariffVersionInput` options. Add `InvoiceItem.is_supply_demand: boolean`,
`LocalPriceRow`, `FeasibilityPrefill.internal_price_requires_input: boolean`,
`'requires_allocation'` to `TariffProgressionIncompleteReason` and `'privacy'`
to `SavingsEstimate.unavailable` and `SavingsEstimateSerializer`.
Clear stale results in `SavingsPanel` and explain why. Translate UI and PDFs
in de/fr/it/en.

## 8. Deployment and recovery

Upgrade web and billing workers before activation. Bump [transfer format](2026-08-zev-transfer-archive.md)
from 18. Include the tariff mode, `is_supply_demand` in `INVOICE_ITEM_FIELDS`
and `local_price_evidence` (payload or null) in compact invoice JSON.
Remap item IDs per invoice. Preserve version snapshots. Validate §6 atomically
even without tariffs. Older archives default to false/null. Documents-only
transfers stay unchanged.

GET `/api/v1/zev/zevs/{id}/export/` normally permits viewers. If the
selected invoices include evidence, require `can_manage` inside the
archive snapshot, including when all sections are implicit. Return 403
to viewers and explain in `ZevExportModal` how to omit invoices.

Register evidence via `invoice__zev` in `backups.registry.ZEV_SECTIONS`.
Verify instance and community restores. At 120 bytes per slot and entry,
the §9 annual fixture needs about 42 MiB of uncompressed interval data.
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

Proposed `invoices/test_supply_demand.py` · `SupplyDemandTests` (12 methods).

| Test | Expected result |
|---|---|
| `test_lines` | Reconcile both examples, shared and personal prosumer lines. Unassigned production of 2 of the first 3 kWh still yields 12.9 without credit for that meter |
| `test_limits` | Adding 2 Rp HKN raises 12.9 to 14.4. At balance F = 30, G = 20 gives 25 or 16 with an 80% cap. F = −8, G = −2 gives −5, then 0 with floor, then −2 with that cap |
| `test_vat` | At balance with F = 0.08 and VAT-bearing net G = 0.276 CHF/kWh, inclusive 8.1% gives 0.189178 and 7.7% gives 0.188626. Registered and unregistered give 0.178 before invoice taxes |
| `test_sources` | Band fallback, 0%, missing add-on, intra-slot price change, both publications across quarters, closed gate |
| `test_pool` | Explicit zeros skip L. Absent producer, one missing direction, mixed, coarse and shifted inputs follow §5 across preflight, preview and worker. Readiness includes unused gaps |
| `test_replay` | Both DST days and scenario orders. Flat inputs without fixed share. Reprice zero production becoming positive. Personal replay returns only `privacy` even for mixed ranges |
| `test_evidence` | Reconcile after VAT edits, transfer without tariffs and restore. Reject missing or foreign lines. Round-trip 21 participants × 365 days × 48 shared slots/day, one entry each, on 252 monthly bills within archive limits. Check bounded query counts |
| `test_corrections` | Correct unassigned zero to 2 kWh. Flag former holder and both sides. Failed replacement rolls back. Paid CHF −0.76 remains open |
| `test_detail` | Manager verifies a day. Deny foreign, viewer and participant-only access including archive export. No interval data in PDF, public views or MCP |
| `test_writes` | Both overlap orders, sole-version switch rejection, copy and clear |
| `test_documents` | Weighted and fractional PDF lines, estimated flag, contract and overview with and without cap |
| `test_unavailable` | Mode boundary gaps in progression and feed, explicit feasibility estimate |

When implemented, build and type-check the frontend. Test form switching,
manager detail access, savings and prefill clearing, and gap rendering on
desktop and at 400 px. Use synthetic fixtures only. [danistst's comparison
offer](https://github.com/splattner/openzev/issues/1317#issuecomment-8075066918)
covers future checks. The fixed-share result does not validate this mode.
