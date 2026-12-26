# Fixed producer share of the local energy price gap

- Spec ID SPEC-2026-12-fixed-share-local · Implemented · 2026-12-24
- [#1317, step 1](https://github.com/splattner/openzev/issues/1317#issuecomment-7337446227), #1173, #804
- ADRs 0016, 0018, 0019, 0026, 0041, 0046 · Backend, frontend, docs

## Tariff

`Tariff.billing_mode = fixed_share` applies to category `energy`, type `local`.
Migrations 0026 and 0027 add four fields, set per version:

| Field | Rule |
| --- | --- |
| `producer_share_percent` | Decimal(5,2), 0–100. Required in this mode, null in others |
| `include_feed_in_add_ons` | Boolean, default false. True only in this mode |
| `local_zero_floor` | Boolean, default false. True only in this mode |
| `grid_price_cap_percent` | Decimal(5,2), 0.01–100, null for no cap. Null in other modes |

The mode has no bands, fixed price or price source. CRUD, `new-version` and
`duplicate` under `/api/v1/tariffs/tariffs/` accept the fields under the usual
permissions. An omitted field keeps the stored value, so a form never overwrites
another manager’s concurrent change to a field it did not touch.

During its validity a fixed share must be the only local per-kWh tariff in
category `energy`, and the community may have only one feed-in base. Both rules
apply whichever tariff is saved first. Local fees in other categories and
feed-in bases outside these days are unaffected. The grid and feed-in
prices themselves can be added later. Until then billing is blocked.

## Settlement

For each interval with shared energy, in unrounded Decimal CHF/kWh:

- **G** is the sum of all active direct grid tariffs, including per-kWh fees and
  levies. It is the base percentage tariffs use, with input VAT at the
  period-end rate in inclusive mode. Percentage tariffs and flat fees are excluded.
- **F** is the single `is_feed_in_base` price after its contractual minimum or
  statutory premium. Bands, dynamic prices and percentages of G all work.
  With `include_feed_in_add_ons`, every active feed-in energy tariff with role
  `add_on` (such as HKN) is added. The role decides, not the name.
- **L = F + (producer_share_percent / 100) × (G − F)**. The optional floor
  `max(0, L)` comes next.
- The optional cap comes last: `min(L, G, (grid_price_cap_percent / 100) × G)`. It
  overrides the floor when G is negative.

The gap keeps its sign. Without a cap, L can exceed G if F exceeds G or the floor
applies. With one, the producer bears the difference, because buyers and producers
keep the same price. The cap is a price setting, not a check of legal limits.

Both inputs are required even at 0% or 100%, but only for intervals with shared
energy. A tariff without bands is missing a price, a zero price is valid.
Bands resolve as in ordinary billing, including the fallback to the first band.
Purchases and producer credits, personal and community, use the same L. Export
payments and the feed-in comparison for local sales do not change.

Buyer-specific prices would need a producer pool weighted by local kWh in
each interval. They are not part of this feature.

## Errors

| Where | Codes |
| --- | --- |
| HTTP 400 on save | `fixed_share_local_only`, `producer_share_required`, `fixed_share_price`, `fixed_share_only`, `fixed_share_local_overlap` (`name`, `date`), `fixed_share_feed_in_overlap` (`name`, `other`, `date`) |
| HTTP 409 on preflight, generation, preview and correction, with `missing_at` | `fixed_share_grid_missing`, `fixed_share_feed_in_missing`, `fixed_share_add_on_missing` and both overlap codes |

Dynamic price errors keep the source tariff’s code, including
`quarterly_rmp_missing`. Readiness lists the same codes in `price_issues` for
whole days, even without shared energy. A quarterly publication can delay monthly bills.
The statutory premium keeps its [release gate](2026-11-feed-in-spot-premium.md#53-release-gate).

## Invoice lines

A line stores the formula and the kWh-weighted average price. Migration 0037 adds
the internal, nullable `InvoiceItem.is_local_sale`: true for producer credits and
false for purchases on every new local line. An amount cannot show the
direction once prices can be zero or negative.

`InvoiceItem.sold` interprets it for reports. Lines from before the migration have
no direction, so a negative total still means a sale. The tax overview and the
savings on invoices, annual statements and the annual report use this property.
The inbox selects producers with the equivalent query.

## Displays

`fixed_share_summary` on a tariff (null in other modes) holds `reference_date`,
today within the version’s validity, and `price_chf_per_kwh`. This is the
time-weighted mean of L over that Swiss day, rounded half up to five places, or null if any
interval lacks a price. It never falls back to an earlier publication.

- Contract and tariff overview print the formula, any cap and the daily mean, or a dash.
  The contract states the chosen cap. Without one it says that no cap applies and
  leaves out its two usual statements that the local price must not exceed the grid price.
  With both a floor and a cap, documents and forms say that the cap takes precedence.
- The price history charts the share. The progression chart shows calculated
  prices and leaves out incomplete intervals.
- The price feed adds other local per-kWh charges. Feasibility uses today’s mean
  and asks for a non-negative planning value if it is negative.
- The form for a new tariff suggests a 50% share and leaves the cap empty.

## Deployment and recovery

Stop older web and billing workers before the first fixed-share tariff is saved,
because they cannot price it. The same goes for the first price cap. Transfer format 17
carries the first three fields, format 18 the cap. Older formats still import, without a cap.

Migration 0026 refuses to reverse while a fixed-share version exists. Restore a
backup or convert those versions first. Migration 0027 refuses while any version has a cap, because older
versions would bill it uncapped. Neither can stop a code-only downgrade.
Reversing 0037 loses the direction of new invoice lines, not their amounts.

## Acceptance

With F = 0.080 and G = 0.276, 50% gives 0.178 and 25% gives 0.129. Including a
0.020 add-on raises the 50% price to 0.188.

With F = 0.30, G = 0.20 and 50%, L is 0.25 without a cap, 0.20 with 100% and 0.16 with 80%.

Backend tests are in `invoices/test_fixed_share.py`, `invoices/test_fixed_share_displays.py`,
`tariffs/test_fixed_share_api.py` and, for quarterly publication, `invoices/test_dynamic_pricing.py`.
Form tests are in `tariff-feed-in-premium-form.test.ts`.
