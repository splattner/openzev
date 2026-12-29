# Feature Spec: Combined tariff progression (Preisverlauf)

- Spec ID: SPEC-2026-tariff-progression
- Status: Completed
- Scope: Minor
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-11-03
- Target Release: 1.30.0
- Related Issues: #1117 (this feature), #1081 (suggested there by @spalinger), #1070 (UI patterns rollout)
- Related ADRs: none
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

The price history chart in the tariff pane shows the history of **one** tariff
(`features/tariffs/priceHistory.ts`). A manager or participant asking "what did
the whole electricity price per kWh do over three years?" has to add up several
tariffs by hand: the energy price, the grid fees, the levies and the metering
charge, each with its own versions, bands and VAT treatment.

This feature adds a read-only **combined progression**: for one ZEV and one
energy type (grid, local or feed-in) it shows what one kWh costs, over time, as
the sum of every per-kWh tariff that applies. It is computed on the server by
the same band-resolution and VAT rules the invoice engine uses, so the number on
the screen is the number an invoice would use.

It shows:

- **one line per band** (time-of-use slot), because the summed price depends on
  when the energy is used;
- **subtotals per category** (energy, grid fees, levies, metering) and the tariff
  components behind each, for a chosen date;
- **net and gross** values wherever the ZEV's `vat_mode` makes the two differ;
- the **fixed fees** (monthly, yearly, per metering point, shared) in a separate
  block, never added into the per-kWh total.

It answers the four acceptance points of #1117: the questions are decided in §4,
the view is §8, fixed fees are handled in §5.8, and the summing across version
boundaries is tested in §10.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Backend computation | New module `invoices/tariff_progression.py`; one read-only endpoint `GET /api/v1/tariffs/tariffs/progression/` |
| Frontend | A routed tab `/tariffs/progression` under Tariffs: controls, stepped chart, composition table, fixed-fee table |
| Types, client, i18n | `TariffProgression*` types, `fetchTariffProgression`, `queryKeys.tariffs.progression`, `pages.tariffs.tabs.*` and `pages.tariffs.progression.*` in de/en/fr/it |
| Docs | User guide chapter 07, baseline spec updates (§9) |

### Out of scope

- **Dynamic tariffs at finer than month granularity**, or per-reading prices: a
  dynamic tariff is included as a monthly mean per slot (§5.4a); daily or weekly
  means are a follow-up.
- **Per-participant views**: no consumption assumption, no allocation of shared
  fees to a participant, no annual-cost estimate.
- **Moving the single-tariff chart onto this endpoint.** The existing chart keeps
  its frontend derivation (§11, risk 2).
- Tariff overview PDF, reports, the MCP server and the analytics dataset API.
- Any model, migration, audit or ZEV-transfer change: the endpoint reads existing
  rows and writes nothing.

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Any ZEV |
| `zev_owner` / manager | ZEVs they manage |
| viewer (access grant) | ZEVs they may view; the page is read-only for everyone |
| `participant` | No access, as for the tariffs page |
| anonymous | 401 |

Backend: `TariffViewSet` action `progression` (`detail=False`, `GET`), inherited
permissions `[IsAuthenticated, HasZevAccess]`. The ZEV is resolved through the
same scope as the tariffs (`ZevScopedQuerySetMixin`); a ZEV outside the caller's
scope answers 404 (not an empty result, which would hide the difference between
"no tariffs" and "not yours"). The tariffs used are `scope_queryset(...)`, so
`?zev_id=` cannot widen visibility.

Frontend: `ProtectedRoute` with the same roles as `/tariffs`
(`components/AppRoutes.tsx`). The scope-aware shell keeps the **Tariffs**
navigation item active on `/tariffs/progression`.

## 4. Decisions

These answer the open questions of #1117.

| Question | Decision | Why |
|---|---|---|
| Fixed fees | Not part of the per-kWh total. Shown in a separate block with their own history, in their own unit (CHF per month or per year), with scope (participant / per metering point / community). Shared fees show the **community** amount and the `split_key`; no per-participant share. No assumed kWh. | A per-kWh sum plus an assumed consumption is a number nobody entered and nobody is billed. |
| Which energy and category | The user picks the **energy type**. Every `energy`, `fixed_share` and `percentage_of_energy` tariff of that type is summed, whatever its category (energy, grid fees, levies, metering), grouped into category subtotals. Types are never mixed. Feed-in is its own view with the credit's own sign. | Mirrors how the engine bills a flow (`tariffs.energy(energy_type, day)`), and a participant with local energy has a different price than one without. |
| Time of use | **One line per band.** The summed price is resolved at every time of the week and year; times with the same combination of bands are one *slot*, and each slot is a line (§5.3). | The user's choice. A flat "the price" would hide HT/NT and seasons. |
| Net and gross | The backend uses `vat_mode` and the daily `VatRate` (§5.5). `not_registered` has one series. `registered` adds VAT to consumption and fixed fees and leaves feed-in unchanged. `inclusive` grosses only the input-VAT-bearing tariffs. | Matches participant billing, including the feed-in exclusion in billing spec §4.8. |
| Percentage tariffs | Priced as `percentage × grid base` where the base is the sum of the grid tariffs' bands **at the same slot**. | The engine resolves the grid base per timestamp (`_price_energy`); the existing chart's representative-price shortcut is not repeated here. |
| Dynamic tariffs | Included as the duration-weighted **mean of the fetched prices in each slot, per calendar month** (§5.4a); months with missing prices are reported (§5.9). | They have no bands, but a stored price per interval; a mean over a slot is what the engine's per-reading prices average to, and the monthly cadence keeps the chart readable. |
| Where | A routed **Price progression** tab `/tariffs/progression`, beside **Tariff components** (§8). | Own controls and query; the existing routes keep the pane's draft/scope logic separate. Decided, §12 point 1. |

## 4a. Data model

No model, field, migration or serializer-for-a-model change. Read-only use of
`Tariff`, `TariffPeriod`, `Zev.vat_mode` and `accounts.VatRate`.

## 5. Behaviour

Everything is computed by `invoices/tariff_progression.py::build_progression(zev,
energy_type, date_from, date_to)`, next to `tariff_pricing.py`. It uses
`tariffs.periods.resolve_band` (the one band-resolution rule, shared with the
engine), `tariffs/pricing.py` (billing spec §4.4: `is_active`, `is_active_during`, `daily_vat_rate`, `with_input_vat`,
`percentage_base`, `floored`) and `tariffs.series.series_key`.

### 5.1 Which tariffs

For `energy_type = X` and the ZEV:

- **Displayed set:** tariffs with `billing_mode` in `{energy, percentage_of_energy, fixed_share}`
  and `energy_type == X`, without `dynamic_source`. Dynamic tariffs of type X are
  priced separately (§5.4a).
- **Base set:** if the displayed set contains a `percentage_of_energy` tariff, the
  static `energy` tariffs of type `grid` are resolved too, even when `X != grid`.
  They shape the slots and the percentage base but are not listed as components
  unless `X == grid`.
- **Dynamic tariffs** of type X are components with a monthly mean (§5.4a). The
  dynamic `energy` tariffs of type `grid` also join the base of a percentage
  tariff.
- **Fixed fees** are collected separately (§5.8), independent of `X`.

Tariffs are not filtered by name or category: `energy_type` alone decides, as in
the engine.

### 5.2 Date range and intervals

- `from` defaults to the earliest `valid_from` of the tariffs of the requested
  energy type; `to` to the latest end among them, where an open-ended version
  (or one ending on the placeholder 9999-12-31) ends at `max(today, its valid_from)` (drawn to today, as `terminalBoundary`
  does in the existing chart, and to a scheduled change when that lies later).
  Both are inclusive; `from > to` is a 400. Without any tariff of the type there
  are no intervals, however long the range.
- **Breakpoints:** every `valid_from` and every `valid_to + 1 day` of every tariff
  in the displayed and base sets, plus (only when `vat_mode != not_registered`)
  every `VatRate.valid_from` and `valid_to + 1 day`, plus the first of every
  calendar month while a dynamic tariff that prices this view is in force,
  clipped to `[from, to]`.
- Consecutive breakpoints delimit **elementary intervals** `[d_i, d_{i+1} - 1]`;
  the last ends at `to`. Within an interval the set of active tariffs and the VAT
  rate are constant. Intervals are not merged when their values happen to be equal
  (a new version at an unchanged price is still a version).
- A day on which no displayed tariff is active gives an interval with
  `slots: []` (a gap, drawn as such).

### 5.3 Slots: one line per band

A tariff's price depends on month, weekday and time of day
(`TariffPeriod.months`, `weekdays`, `time_from`, `time_to`). The combined price
is therefore a function of the *combination* of bands in force.

1. **Cells.** The year is cut into cells `(month 1..12, weekday 0..6, segment)`.
   Segments are the day cut at every `time_from`/`time_to` of every band in the
   request (union across intervals, plus 00:00 and 24:00). A cell is resolved at a
   naive wall-clock datetime in reference year 2025 (month `m`, the first date of
   that month with weekday `w`, time = segment start), because `resolve_band`
   reads a naive datetime as the Swiss wall clock (ADR 0026) and bands are wall
   clock rules.
2. **Resolve.** For each tariff active in the interval,
   `resolve_band(tariff.periods, ts)` gives its band for the cell. Results are
   memoised per `(tariff id, cell)`, so each tariff version is resolved at most
   `12 × 7 × segments` times for the whole request.
3. **Group.** Cells whose bands are identical for every tariff of the interval
   form one *slot*.
4. **Rules.** A slot's cells are folded into `rules`: per month a map weekday →
   merged time windows; weekdays with equal windows are merged, then months with
   equal weekday groups. A window that ends at 24:00 beside one that starts at
   00:00 on the same weekday set is reported as one wrapping window
   (`from > to`, the model's convention since #837). All-day is
   `{"from": "00:00", "to": "24:00"}`.
5. **Lines.** The canonical JSON of a slot's `rules` is its *signature*.
   Slots with the same signature in different intervals are the **same line**; a
   changed window gives a new line (the old one ends, the new one begins). Lines
   get stable keys `line-1`, `line-2`, … (free of `.`, which Recharts reads as a
   property path), ordered: the all-hours line first, then by first appearance,
   then by earliest window start.
6. **Limit.** More than 24 slots in one interval (the most 12 months × 2 bands
   give) is refused with 422 `too_many_bands`; the page tells the user to narrow
   the date range.

A single-band set therefore produces one line, `rules` = every month, every
weekday, all day. The frontend names a line from its rules with the existing
helpers (`bandName`, `bandWindow`, `RecurrenceChips`); the backend returns no
display text.

### 5.4 Price of a slot

For a slot, each displayed tariff contributes its resolved band:

- `energy`: `net = band.price_chf_per_kwh`.
- `percentage_of_energy`: `net = band.percentage / 100 × base_net`, where
  `base_net` is the sum, over the **static grid `energy` tariffs active in the
  interval**, of their resolved band prices in this slot (the engine's
  `net_base`). A percentage tariff with a 0 % band contributes 0 and does not
  resolve a base, as in the engine.
- [Fixed share](2026-12-fixed-share-local.md) uses the single feed-in base,
  active feed-in add-ons when enabled, and direct grid components. Their validity and band edges shape the local
  chart. Static inputs resolve once per band combination. Fetched inputs
  split at month boundaries and use actual Swiss calendar durations per
  slot. Resolve the inputs once per slot for both net and inclusive prices.
  Interpolate, floor and cap each price before averaging. A missing or ambiguous
  input anywhere withholds the interval’s slots and reports `fixed_share_unavailable`. The local component
  has no band or grid percentage. Fetched coverage is complete or unavailable.
- A band-priced tariff active in the interval with no bands contributes nothing and is
  reported as `incomplete` (`no_bands`), the same condition readiness flags.

`net` of the slot is the exact sum of the components' `net`.

### 5.4a Dynamic tariffs

A dynamic tariff has a stored price per interval (`DynamicPricePoint`, UTC,
quarter-hourly or hourly, signed) and no bands. Within an interval (never longer
than a calendar month while it is in force) its price for a slot is the
**duration-weighted mean** of the stored prices over the slot's cells on the Swiss
wall clock. A stored interval counts for **every cell it overlaps**, weighted by
the overlap, because the engine prices a reading with the stored interval that
covers it and resolves the reading's band by its own time. So a price valid for a
whole quarter (the BFE reference market price is stored one point per quarter or
month) covers every day of it, and an hourly price that straddles a band edge
counts in both bands. Stored prices are therefore loaded by overlap with the
range, not by start: a quarter that began before the range still applies. A feed-in
tariff's `minimum_price_chf_per_kwh` floor is applied to each stored price before
averaging (`tariffs.pricing.floored`), as the engine applies it per lookup. A
`statutory_premium` tariff is not floored: each stored price gets the premium of the
Zurich quarter of the wall-clock day it falls on (`tariffs.pricing.quarter_premium`,
`max(0, minimum − RMP)` from the tariff's `rmp_source`, loaded once per request and
cached per tariff and quarter). While that quarter has no quarterly reference point,
its prices count as missing, so the month reads `dynamic_partial` or
`dynamic_no_data` rather than a zero premium
([feed-in premium spec](2026-11-feed-in-spot-premium.md) §11 D).

- **Component:** `band_period_id` is `null`, `dynamic` is `true`, `coverage` is the
  share of the slot's hours that have a stored price (0 to 1); `net`/`gross` follow
  §5.5 with the tariff's own classification.
- **Percentage tariffs** on a dynamic grid base take their share of the slot's
  mean: `pct × (Σ static grid band prices + Σ dynamic grid means)`, the average of
  the engine's `pct × base(t)` because the percentage is constant within a slot.
- **Coverage.** A slot whose coverage is below 0.99 (not 1: a clock-change day is
  23 or 25 hours) makes the tariff `dynamic_partial` for the interval; a slot with
  no stored price makes it `dynamic_no_data` and leaves the component out. If every
  slot of an interval is left without a component the interval has no slots, so a
  line at 0.00000 never stands for a missing price.
- **Slots** are shaped by the static bands only; a dynamic tariff alone gives one
  all-hours line per month.
- Stored prices are read with one query per source (rows carry no source id),
  streamed, and summed into cells; no query per interval. A price within one part
  of one day goes straight to its cell; others are walked part by part.

### 5.5 VAT: net and gross

`gross` is `null` everywhere when `vat_mode = not_registered`. Otherwise `rate`
is `tariffs.pricing.daily_vat_rate(rates, interval.from)` over the `VatRate` rows
read once, the rate active on that day, or 0 when none is active
(then `gross == net`). The rate is constant within an interval because VAT
boundaries are breakpoints.

| `vat_mode` | `net` means | `gross` of a component |
|---|---|---|
| `not_registered` | the price as entered, which is final | `null` |
| `registered` | the price as entered (net) | `net` for feed-in, `net × (1 + rate)` for grid and local consumption and fixed fees |
| `inclusive` | the published price | `with_input_vat(tariff, net, rate)`: bearing tariff (`bears_input_vat`): `net × (1 + rate)`; other: `net`. A percentage line takes `percentage_base`: one that does **not** bear VAT uses the **gross** grid base: `pct × gross_base`; one that does bear VAT uses the net base, then `× (1 + rate)` (never both) |

where, for `inclusive`, `gross_base = Σ band price × (1 + rate)` over the grid
tariffs that bear input VAT (`+ price` for those that do not), the engine's
`gross_base`. Gross totals and subtotals are sums of exact component gross
values, then rounded (§5.10), never gross applied to a rounded net.

Differences from invoicing, stated so nobody expects them to vanish:

- The engine uses the rate in force on an invoice's **`period_end`** for the whole
  invoice (`invoice_vat_rate`); the progression uses the rate in force **on the
  day** (`daily_vat_rate`). An invoice that
  spans a rate change is billed at one rate; the chart shows the step on the day.
- The local view prices consumption. The feed-in view shows the tariff before
  the invoice reverses its sign. Under `registered`, feed-in prices are
  unchanged in the gross view. Fixed fees still include VAT.
  See [billing §4.8](2026-03-tariffs-and-billing-engine.md#48-vat-resolution).

### 5.6 Categories and subtotals

For each slot, components are grouped by `Tariff.category` in
`TariffCategory` order (energy, grid_fees, levies, metering; `other` cannot be a
tariff). A category's subtotal is the sum of its components (`net` and `gross`);
the slot `total` is the sum of the subtotals. `expected_categories` (top level)
lists the categories that have a tariff of the requested energy type overlapping
the range.

A category is **missing** in an interval when nothing of it is in force *and* the
interval lies inside the category's own span: after the first of its tariffs
starts and before the last one ends (a tariff without an end never ends). This is
the rule `tariffs.series.find_gaps` applies to the versions of one tariff: before
a category's first tariff or after its last has ended, it simply was not charged
(a levy introduced later, or abolished), and flagging every earlier month would
shade a whole history red. A tariff reported under `incomplete` still counts as
in force, so one problem is not marked twice. A missing category means the total is
**understated** for that interval, so the page marks it (§8).

### 5.7 Gaps

A gap inside a category's own timeline (a day with no active version between two
versions) shows up as a missing category, or an empty interval when nothing is active, never as a
silently lower price. The engine bills no line for a tariff with no active
version, so the figure is the truth, and the mark tells the user why it is low.

### 5.8 Fixed fees

`fixed_fees` lists every tariff series of the ZEV whose `billing_mode` is one of
`monthly_fee`, `yearly_fee`, `per_metering_point_monthly_fee`,
`per_metering_point_yearly_fee`, `shared_monthly_fee`, `shared_yearly_fee`,
regardless of `energy_type` and of the requested type. Grouped by
`series_key`; each version is a row, split at VAT-rate changes when
`vat_mode != not_registered`. All versions are returned, or only those
overlapping the requested `from`/`to` when either is given:

| Field | Meaning |
|---|---|
| `unit` | `month` or `year` |
| `scope` | `participant` (`monthly_fee`, `yearly_fee`), `metering_point` (`per_metering_point_*`), `community` (`shared_*`) |
| `split_key` | `equal` or `weight` for `community`, else `null` |
| `amount_net` | `fixed_price_chf` (for `community`: what the community pays, not a participant's share) |
| `amount_gross` | by §5.5 with the same classifier: `registered` `× (1 + rate)`; `inclusive` `× (1 + rate)` only if the tariff bears input VAT, else equal to `amount_net`; `null` under `not_registered` |
| `vat_rate` | the rate used for the row, `null` under `not_registered` |

Fee amounts are never added to each other or to the per-kWh total, and amounts of
different units are never combined.

### 5.9 Incomplete

`incomplete` per interval lists `{tariff_id, name, reason}` for tariffs that are
active but cannot be priced here:

| `reason` | When |
|---|---|
| `dynamic_partial` | a dynamic tariff whose fetched prices cover less than 0.99 of a slot's hours in the interval; its mean uses only those |
| `dynamic_no_data` | a dynamic tariff with no fetched price in some slot of the interval; it is left out of that slot |
| `dynamic_base` | a percentage tariff in a slot whose dynamic grid base has no fetched price; it is left out of that slot |
| `no_bands` | the tariff has no bands |
| `fixed_share_unavailable` | a required local pricing input is missing or ambiguous, so the interval has no slots |

A tariff reported as `dynamic_no_data`, `dynamic_base` or `no_bands` is left out of
the sum. A non-empty `incomplete` also makes the
total understated, so the page marks the interval like a missing category.

### 5.10 Rounding

All arithmetic is `Decimal`. Prices (net, gross, subtotals, totals) are quantised
to 5 decimal places, `ROUND_HALF_UP` (the precision of `price_chf_per_kwh`);
percentages are not rounded; fee amounts are quantised to 2 places. Components
and totals are each quantised from the exact value, so a displayed total can
differ from the displayed components by one unit in the last place.

## 6. API contracts

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/tariffs/tariffs/progression/` | GET | `IsAuthenticated`, `HasZevAccess` | The combined progression for one ZEV and energy type |

The view is `TariffViewSet.progression` (`tariffs/views.py`), which validates
the query with `TariffProgressionQuerySerializer` and delegates to
`invoices.tariff_progression.build_progression` (imported inside the method, as
`list` does with `tariff_pricing`). The response is built from plain dicts; there
is no response serializer.

Errors use the [tariff error contract](2026-03-tariffs-and-billing-engine.md#tariff-api-error-contract).
The 422 response keeps its top-level `code: "too_many_bands"` for existing
clients and carries one matching structured diagnostic; the code itself is
not a second message. An inaccessible ZEV returns `not_found` with status 404.

### Query

| Param | Type | Required | Notes |
|---|---|---|---|
| `zev_id` | UUID | yes | 400 if missing, 404 if not visible |
| `energy_type` | `grid` \| `local` \| `feed_in` | yes | 400 otherwise |
| `from`, `to` | `YYYY-MM-DD` | no | defaults per §5.2; `from > to` is 400 |

### Response

```jsonc
{
  "zev": "uuid",
  "energy_type": "grid",
  "vat_mode": "inclusive",              // not_registered | registered | inclusive
  "from": "2024-01-01",
  "to": "2026-11-03",
  "expected_categories": ["energy", "grid_fees", "levies", "metering"],
  "lines": [
    { "key": "line-1",
      "rules": [ { "months": [1,2,3,4,5,6,7,8,9,10,11,12],
                   "weekdays": [0,1,2,3,4],
                   "windows": [ { "from": "07:00", "to": "20:00" } ] } ] }
  ],
  "intervals": [
    { "from": "2024-01-01", "to": "2024-12-31",
      "vat_rate": "0.0810",              // null when not_registered
      "missing_categories": [],
      "incomplete": [ { "tariff_id": "uuid", "name": "Spot", "reason": "dynamic_partial" } ],
      "slots": [
        { "line": "line-1",
          "net": "0.27300", "gross": "0.29511",       // gross null when not_registered
          "categories": [
            { "category": "energy", "net": "0.15000", "gross": "0.16215",
              "components": [
                { "tariff_id": "uuid", "name": "Netzstrom",
                  "billing_mode": "energy", "band_period_id": "uuid",
                  "net": "0.15000", "gross": "0.16215",
                  "percentage": null, "base_net": null } ] } ] } ] }
  ],
  "fixed_fees": [
    { "name": "Grundgebühr", "category": "metering",
      "billing_mode": "shared_monthly_fee", "unit": "month",
      "scope": "community", "split_key": "equal",
      "versions": [ { "tariff_id": "uuid", "valid_from": "2024-01-01", "valid_to": null,
                      "amount_net": "40.00", "amount_gross": "43.24", "vat_rate": "0.0810" } ] }
  ]
}
```

Percentage components carry `percentage` (e.g. `"65.00"`) and `base_net` (the
slot's net grid base); other components carry `null` for both.

### Errors

| Status | When |
|---|---|
| 400 | missing/invalid `zev_id`, `energy_type`, `from`, `to`; `from > to` |
| 401/403 | unauthenticated / no ZEV access (as for every tariffs endpoint) |
| 404 | ZEV not visible to the caller |
| 422 | `{"detail": "...", "code": "too_many_bands"}` |

Cost: a constant number of queries, independent of the number of tariffs (the
ZEV, the tariffs with `prefetch_related("periods")`, the `VatRate` rows, plus the
authentication and access lookups); everything else is in memory.
`test_the_query_count_is_bounded` pins it at eight with twelve tariffs.

## 7. Async and integration behavior

None. The endpoint is synchronous and read-only; no Celery task, no audit event,
no cache. Fetched dynamic prices are read, not written (§5.4a).

## 8. Frontend

### 8.1 Entry and route

- Routes `/tariffs` and `/tariffs/progression` share `pages/TariffsHubPage.tsx`
  and the same `ProtectedRoute` access. The hub owns the Tariffs heading and
  `AppTabs`: **Tariff components** (`Tarifbestandteile`) and **Price progression**
  (`Preisverlauf`). Browser titles also name the active tab. Component actions
  sit below the tabs; progression has no navigation action or back button.
- Tab switches replace the current history entry, preserving query parameters,
  hash and pane history state. Progression filter, date and line changes also
  preserve that context (`usePageNavigation.updateParams`). Closing a pane
  opened from the list returns to that list entry, including after visiting
  progression and changing its controls.
- The tab strip stays mounted while each panel lazily loads its own page body.
  Focus stays on the activated tab without a history-state focus command.
  Activating the selected tab does nothing. Arrow keys activate the other tab;
  an unsaved draft asks whether to keep editing or discard it. After keeping
  the draft, arrow navigation can return focus to the selected tab without
  another prompt. Each body owns its queries and scope guard; progression does
  not mount the components editor.
- **No navigation item.** The page is a view of the tariffs, reached from their
  page. `SidebarLink` matches by path prefix (`Layout.tsx`), so **Tariffs** stays
  active on `/tariffs/progression` (`aria-current="true"`) without any change.

### 8.2 Page

**File:** `frontend/src/pages/TariffProgressionPage.tsx`, feature code in
`frontend/src/features/tariffs/progression/` (`progression.ts` pure functions,
`TariffProgressionView.tsx`, `TariffProgressionChart.tsx`,
`ProgressionComposition.tsx`, `ProgressionFixedFees.tsx`) and
`features/tariffs/TariffProgression.css`.

- `useManagedZev` supplies `selectedZevId`; `ScopeGuard` and `useScopeNote` as on
  the tariffs page. Without a selected ZEV: the shared empty state.
- Query: `useQuery({ queryKey: queryKeys.tariffs.progression(zevId, energyType, from, to), queryFn: () => fetchTariffProgression(...) })`.
  The key lives in `lib/api/queryKeys.ts`; the existing tariff invalidation helper
  (`features/tariffs/invalidate.ts`) also invalidates it, so a tariff, band or
  VAT-rate change refetches.
- **Controls** (state in URL params so a view can be linked and survives reload:
  `energy`, `from`, `to`, `basis`, `date`, `line`):
  - Energy type: grid (default), local, feed-in.
  - Date range: two `CivilDateInput`s, placeholder "Whole history" (it gained
    optional `ariaLabel` and `placeholder` props for this).
  - **Net / gross toggle**, shown only when `vat_mode != not_registered`. Labels
    by mode: `registered` "Excl. VAT / Incl. VAT"; `inclusive` "Published price /
    Billed price". Under `not_registered` one series, titled "Price", no toggle.
- **Chart** (`TariffProgressionChart.tsx`): stepped lines, one per `lines[]`, built
  by `buildChartData` in `progression.ts` (same step assembly as `priceHistory.ts`:
  a point at every interval boundary and one at the end; `null` before a line's
  first appearance and during a gap so the line breaks). When a price
  becomes unavailable, both charts close the preceding step on its last day.
  Intervals with
  `missing_categories`, `incomplete` or no slots are shaded red like the existing
  chart's gaps, with separate dark-gold plain-text warnings below listing what is missing
  and from when (`progressionIssues` merges consecutive intervals). A hairline
  separates these spaced notes from the chart; they have no filled or rounded
  container. Each line also has its own dash pattern. Uses the
  colourblind-safe palette and tokens of `TariffPriceHistoryChart.css`; no raw
  colour literals (hex sweep). Each line is named in a direct legend from its
  rules, so colour is never the only cue. A click on the chart sets `date`.
- **Composition** (`ProgressionComposition.tsx`): for the chosen `date` (default
  today, clamped to the range) and `line` (default the first), a table with one
  block per category: the subtotal in the block header, the components below
  (tariff name, band label, price; percentage components "65 % of CHF 0.30840"),
  and a total row. It follows the net/gross toggle and is the accessible
  equivalent of the chart. For a priced `registered` feed-in slot, a note
  (`composition.feedInVat`) explains why net and gross match on either basis.
  Narrow viewports use the shared stacked-row treatment.
- **Fixed fees** (`ProgressionFixedFees.tsx`): grouped by unit, a table of series
  with scope, current amount, and the version history; `community` rows are
  labelled as the amount the community pays, split by headcount or weight. Not
  added up anywhere. Names, scope, shown version start and current numeric amount
  are sortable within each unit group; net/gross and date changes refresh sort values.
- States: loading skeleton; no tariffs for this energy type (message offering
  the other types); 422 `too_many_bands` (narrow the range); request error.
  Request errors use `formatTariffError` to translate recognized codes and
  preserve readable fallback diagnostics without displaying validation metadata.
  Read-only: there are no write controls, so viewers see exactly the same page.

### TypeScript types

**File:** `frontend/src/types/api.ts`

```typescript
export type TariffProgressionVatMode = 'not_registered' | 'registered' | 'inclusive'
export type TariffProgressionIncompleteReason = 'dynamic_partial' | 'dynamic_no_data' | 'dynamic_base' | 'no_bands'

export interface TariffProgressionRule {
    months: number[]
    weekdays: number[]
    windows: Array<{ from: string, to: string }>
}

export interface TariffProgressionComponent {
    tariff_id: string
    name: string
    billing_mode: 'energy' | 'percentage_of_energy' | 'fixed_share'
    band_period_id: string
    net: string
    gross: string | null
    percentage: string | null
    base_net: string | null
}

export interface TariffProgressionSlot {
    line: string
    net: string
    gross: string | null
    categories: Array<{
        category: TariffCategory
        net: string
        gross: string | null
        components: TariffProgressionComponent[]
    }>
}

export interface TariffProgressionInterval {
    from: string
    to: string
    vat_rate: string | null
    missing_categories: TariffCategory[]
    incomplete: Array<{ tariff_id: string, name: string, reason: TariffProgressionIncompleteReason }>
    slots: TariffProgressionSlot[]
}

export interface TariffProgressionFixedFee {
    name: string
    category: TariffCategory
    billing_mode: BillingMode
    unit: 'month' | 'year'
    scope: 'participant' | 'metering_point' | 'community'
    split_key: 'equal' | 'weight' | null
    versions: Array<{
        tariff_id: string
        valid_from: string
        valid_to: string | null
        amount_net: string
        amount_gross: string | null
        vat_rate: string | null
    }>
}

export interface TariffProgression {
    zev: string
    energy_type: EnergyType
    vat_mode: TariffProgressionVatMode
    from: string
    to: string
    expected_categories: TariffCategory[]
    lines: Array<{ key: string, rules: TariffProgressionRule[] }>
    intervals: TariffProgressionInterval[]
    fixed_fees: TariffProgressionFixedFee[]
}
```

(`TariffCategory`, `BillingMode`, `EnergyType` already exist in `api.ts`; reuse them.)

### API client functions

**File:** `frontend/src/lib/api/tariffs.ts`

| Function | Method | Endpoint |
|---|---|---|
| `fetchTariffProgression({ zevId, energyType, from?, to? })` | GET | `/tariffs/tariffs/progression/` |

### i18n

All text under `pages.tariffs.tabs.*` and `pages.tariffs.progression.*` in `de`, `en`, `fr`, `it`
(`frontend/src/i18n/locales`): tab labels, controls, the three net/gross label pairs,
category names (reuse the existing tariff category keys), notice texts per
`incomplete.reason`, fixed-fee scope and unit labels, empty and error states. No
hard-coded text.

## 9. Documentation to update on completion

- `docs/user-guide/07-tariff-configuration.md`: a "Price progression" section
  (what it sums, the energy-type choice, bands as lines, net vs gross per VAT
  mode, why fixed fees are separate, what "not included" means); a screenshot
  `07g-tariff-progression.png` added to the `npm run screenshots` set
  (`07e` was taken). Done in the implementation PR.
- `docs/specs/2026-03-tariffs-and-billing-engine.md`: the endpoint and its
  correspondence to `_price_energy` / §4.8.
- `docs/specs/2026-10-tariff-split-view.md`: the routed tabs (§4), retaining the
  components list and pane independently of the progression view.
- `docs/specs/2026-09-percentage-tariff-bands.md`: a note that the single-tariff
  chart still uses the representative-price derivation (§11, risk 2).
- `docs/specs/README.md`: this spec listed under completed feature specs.

## 10. Test plan

### Backend — `invoices/test_tariff_progression.py` (computation, 65 tests, 72 cases)

A fixture clears the Swiss VAT rates a migration seeds, so each test chooses its
own. Tariffs are built with `factories.TariffFactory` and `TariffPeriodFactory`.

**`TestIntervals`** (7 tests):

| Test | Asserts |
|---|---|
| `test_sum_changes_at_each_version_boundary` | Energy and grid-fee versions with offset dates give an interval, and a new sum, at each boundary |
| `test_valid_to_is_inclusive` | The next interval starts the day after `valid_to` |
| `test_open_ended_version_runs_to_today` | Default range ends today |
| `test_range_clips_intervals` | `date_from`/`date_to` cut the first and last interval |
| `test_gap_gives_empty_interval` | No slots, and the category is missing |
| `test_unchanged_price_new_version_is_still_an_interval` | Intervals are not merged |
| `test_no_tariffs_gives_an_empty_progression` | No intervals, lines or fees |

**`TestSlots`** (9 tests):

| Test | Asserts |
|---|---|
| `test_flat_tariffs_make_one_line` | One line, every month and weekday, all day |
| `test_ht_nt_beside_a_flat_tariff_gives_two_lines` | HT and NT slots, the flat price in both |
| `test_wrapping_window_is_one_window` | 20:00–07:00 is one window; weekends are all day |
| `test_misaligned_windows_split_at_both_edges` | 06–22 beside 07–20 gives three prices |
| `test_seasonal_bands_split_by_months` | Winter HT/NT beside summer flat gives three lines |
| `test_the_same_when_in_two_intervals_shares_a_line` | Equal signature, same key |
| `test_a_changed_window_starts_a_new_line` | Disjoint lines before and after; four in all |
| `test_the_all_hours_line_comes_first` | Ordering of §5.3 |
| `test_too_many_bands_is_refused` | `TooManyBands` over the limit |

**`TestPricing`** (8 tests, 10 cases):

| Test | Asserts |
|---|---|
| `test_category_subtotals_add_up_to_the_total` | Subtotals in category order add up |
| `test_components_are_listed_under_their_category` | Component fields |
| `test_the_energy_type_filter_excludes_other_types` | Grid and local views are separate |
| `test_feed_in_is_a_separate_view` | Feed-in only |
| `test_a_missing_category_is_reported` | A gap between two versions of a grid-fee tariff is `missing_categories`; `expected_categories` |
| `test_a_category_that_starts_later_or_has_ended_is_not_missing` | A levy that ended and a metering tariff that started later are not flagged |
| `test_a_tariff_without_bands_is_incomplete` | `no_bands`, left out of the sum |
| `test_matches_the_engine_price_for_sample_timestamps` (3 cases: `not_registered`, `registered`, `inclusive`) | Per sample timestamp, the slot's price equals what `_price_energy` bills, grossed as the engine does, for grid and local views |

**`TestPercentage`** (5 tests):

| Test | Asserts |
|---|---|
| `test_a_percentage_uses_the_grid_band_at_the_same_slot` | HT and NT local prices follow the grid's bands; `percentage`, `base_net` |
| `test_a_percentage_follows_a_grid_version_change` | A grid version change is a breakpoint |
| `test_a_zero_percent_band_contributes_nothing` | No component |
| `test_inclusive_takes_a_share_of_the_gross_grid_base` | Net 0.15, gross 0.16215 |
| `test_inclusive_never_grosses_a_bearing_percentage_twice` | Net base, then grossed once |

**`TestDynamic`** (21 tests): `test_a_dynamic_tariff_is_averaged_per_month`;
`test_months_are_breakpoints_only_while_the_tariff_is_in_force`;
`test_the_mean_is_added_to_the_static_components`;
`test_a_price_valid_for_a_quarter_covers_every_month_of_it` (one stored point
for 01.04.-30.06., as a quarterly source stores it: three intervals, 0.08500 and
coverage 1.0000 in each);
`test_consecutive_quarterly_prices_switch_on_the_first_day_of_the_next`;
`test_a_price_that_started_before_the_range_still_applies`;
`test_a_quarter_not_yet_published_is_reported_as_no_data` (an unpublished next
quarter is `dynamic_no_data`, not silently zero);
`test_an_hourly_price_across_a_band_edge_is_split_by_overlap` (high band
07:30-20:30 against hourly prices, compared with a brute-force average of
`tariffs.pricing.price_at` over the source's `DynamicSeries`);
`test_the_mean_matches_the_engine_prices_in_every_slot` (seeds a month of prices
that depend on hour and weekday and compares each slot's mean with a brute-force
average of `tariffs.pricing.price_at` over the source's `DynamicSeries` at every
quarter-hour);
`test_a_month_without_prices_is_reported_and_not_priced`;
`test_a_month_without_prices_leaves_the_static_components_in_place`;
`test_a_gap_in_the_fetched_prices_is_partial`;
`test_a_month_with_a_clock_change_is_complete`;
`test_a_feed_in_floor_applies_to_each_interval`;
`test_tariffs_sharing_a_source_keep_their_own_floor` (two feed-in tariffs on one
source, floors 0.05 and 0.08, each averaged with its own floor);
`test_a_premium_tariff_adds_the_premium_of_each_quarter` (hourly market prices of
−0.01 for March and April 2027, minimum 0.06, reference prices 0.04210 (Q1) and
0.06350 (Q2): March reads 0.00790, April −0.01000, never floored, with equal
registered net and gross values in both months);
`test_a_quarter_without_its_reference_price_is_reported_as_no_data` (April without
its quarterly reference is `dynamic_no_data` with no slots);
`test_a_percentage_takes_its_share_of_the_dynamic_grid_mean`;
`test_a_percentage_follows_the_dynamic_mean_in_each_slot`;
`test_a_percentage_is_blocked_when_the_dynamic_base_has_no_data`;
`test_inclusive_grosses_a_dynamic_grid_tariff`.

**`TestVat`** (7 tests):

| Test | Asserts |
|---|---|
| `test_not_registered_has_no_gross_and_no_vat_breakpoints` | `gross` and `vat_rate` null; one interval |
| `test_registered_grosses_grid_and_local_consumption` | `net × (1 + rate)` for grid and local |
| `test_registered_feed_in_keeps_net_prices_but_fixed_fees_still_include_vat` | Both feed-in components, their subtotal and the slot keep net prices. A CHF 10 fee grosses to CHF 10.81 |
| `test_inclusive_grosses_only_the_bearing_tariffs` | Grid grossed; local and feed-in not |
| `test_a_vat_rate_change_is_a_breakpoint` | New interval, same net, new gross |
| `test_no_active_rate_means_gross_equals_net` | Rate `0.0000` |
| `test_prices_round_to_five_places_half_up` | §5.10 |

**`TestFixedFees`** (8 tests, 13 cases):

| Test | Asserts |
|---|---|
| `test_fees_are_listed_but_not_summed` | Not in any total |
| `test_unit_and_scope_per_billing_mode` (6 cases) | All six modes |
| `test_a_shared_fee_reports_the_community_amount_and_split_key` | `weight`, community amount |
| `test_only_a_shared_fee_has_a_split_key` | `null` otherwise |
| `test_fee_rows_split_at_a_vat_change` | One row per rate, gross per rate |
| `test_fee_gross_follows_the_input_vat_classifier` | `inclusive`: metering grossed, energy not |
| `test_fees_are_independent_of_the_requested_energy_type` | Same list for grid and local |
| `test_fee_versions_outside_an_explicit_range_are_left_out` | §5.8 |

### Backend — `tariffs/test_progression_api.py` (endpoint, 15 tests)

**`TestProgressionApi`**:

| Test | Asserts |
|---|---|
| `test_requires_authentication` | 401 |
| `test_zev_id_is_required` | 400 naming `zev_id` |
| `test_an_unknown_energy_type_is_rejected` | 400 naming `energy_type` |
| `test_from_after_to_is_rejected` | 400 naming `from` |
| `test_a_malformed_date_is_named_by_its_query_parameter` | 400 naming `from`, not `date_from` |
| `test_a_zev_outside_the_callers_scope_is_a_404` | A manager of another ZEV |
| `test_an_unknown_zev_is_a_404` | An admin, random id |
| `test_a_viewer_can_read` | 200 for a viewer grant |
| `test_a_user_with_no_access_is_refused` | 403 or 404 |
| `test_an_admin_can_read_any_zev` | 200 |
| `test_the_response_shape` | Keys and values of §6 |
| `test_too_many_bands_is_a_422` | Code `too_many_bands` |
| `test_only_the_requested_zevs_tariffs_are_used` | A second ZEV of the same owner is not mixed in |
| `test_the_query_count_is_bounded` | At most eight queries with twelve tariffs |
| `test_the_default_range_runs_to_today` | `from` earliest `valid_from`, `to` today |

### Backend — `tariffs/test_progression_perf.py` (1 test)

| Test | Asserts |
|---|---|
| `test_prices_are_read_once_per_source` | Two dynamic sources: two price queries, and the summed price |

### Frontend — `frontend/tests/tariff-progression.test.ts` (32 tests)

| Group | Tests |
|---|---|
| `buildChartData` (7) | A point per boundary plus the end; `null` where a line does not exist; gross vs net; fallback to net without gross; line keys without `.`; flagged stretches (understated, empty), end exclusive; empty progression |
| `lookups` (6) | `intervalOn`; `clampDay`; `compositionOn`; `lineOn`; `hasGross`; `valueOf` |
| `lineLabel` (4) | All hours; weekdays with window; season with wrapping window (`Oct–Mar 20:00–07:00`); several rules |
| `progressionIssues` (3) | Merges across consecutive intervals; keeps separate stretches apart and names tariffs; none when complete |
| `fixed fees` (2) | `groupFees`; `feeVersionOn` |
| `ProgressionComposition` (7) | Category components and totals, gross values, missing prices, registered feed-in VAT note, line choice, dynamic coverage, percentage share and base |
| `ProgressionFixedFees` (3) | Scrollable tables per unit, chosen price basis and split, no fees |

The user-guide screenshot `07g` is the capture test in `screenshots/capture.spec.ts`
(`npm run screenshots`).

`screenshots/tariff-progression-errors.spec.ts` checks a structured 400 response
on the actual page: a localized diagnostic without metadata, desktop and 400px
screenshots, no horizontal overflow, and no unexpected console errors.

`screenshots/tariff-tabs.spec.ts` covers the real-page filter-changing round
trip with pane close and Back/Forward, URL/hash preservation, reload focus,
keyboard draft confirmation, and keyboard navigation while the progression
panel's data loads.

### Validation

Backend: `ruff check .`, `python manage.py check`, `python -m pytest -q`.
Frontend: `npm run lint`, `npm run lint:style`, `node ../scripts/check-frontend-hex.mjs`,
`npm run test:unit`, `npm run build`. The page was checked against a seeded demo
backend (its ZEV is `inclusive`) at 1440px and 400px, with the console clean; the
`registered` and `not_registered` presentations rest on the unit tests, not on a
screenshot of each.

### Acceptance criteria

- [ ] This spec decides the questions of #1117 (§4).
- [ ] The endpoint returns the combined per-kWh progression for one energy type, one line per band, with category subtotals and net/gross by `vat_mode`.
- [ ] A slot's price equals what the invoice engine bills per kWh at a timestamp in that slot, in all three VAT modes (parity test).
- [ ] Summing across version and VAT-rate boundaries is covered by unit tests (`TestIntervals`, `TestVat`).
- [ ] Fixed fees are shown separately, in their own unit, and never added into the per-kWh total.
- [ ] A dynamic tariff is included as a monthly mean per slot that matches the engine's prices, and missing or partial prices are visibly reported, never silently averaged away.
- [ ] The page works for viewers read-only, at ~400px, with all four locales.
- [ ] User guide and the baseline specs of §9 updated.

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Computation cost: cells × tariffs × intervals | Medium | Global segment grid and memoised `(tariff, cell)` resolutions; ≤ 4 queries; sanity test with ~20 versions |
| Two derivations of a percentage tariff's price (this endpoint exact, the existing chart a representative-price estimate) can show different numbers | Medium | The chart keeps its "derived" note; the user guide says the progression is exact per band; follow-up issue to move the chart onto this endpoint |
| Drift from the engine's VAT rules | High | Reuse the engine's classifier; the parity test runs all three modes; the baseline spec §4.8 links here |
| Many lines on an irregular tariff set | Medium | Hard limit of 24 slots per interval, a 422 asking for a narrower range, direct legend |
| Understated total read as the real price when something is missing | High | Hatched intervals, a notice naming the missing category or tariff and the date from |
| Participants or viewers misread the community amount of a shared fee as their own | Medium | Scope label and split key shown; no per-participant figure |

## 12. Sign-off points

Decided:

1. **Routed tabs** replace the former header link (navigation contract in §8.1).
2. **Line identity across window changes.** A changed window (HT 07–20 becomes
   06–22) ends the old line and starts a new one (§5.3). The break is honest: the
   two lines describe different times of day. Matching lines by band type
   (HT/NT/flat) was considered and rejected, because it cannot be right once a
   tariff set mixes bands of different tariffs.

3. **`_tariff_bears_input_vat`.** Resolved: promoted to
   `tariffs.pricing.bears_input_vat`, which the engine and this view both call.
4. **Registered feed-in.** Follows §5.5.

Open:

5. **Slot limit.** 24 is the structural maximum for one tariff, not a usability
   limit; the real figure may be lower after trying realistic data.

## 13. Implementation record

Where the build differs from the first draft of this spec:

- **Default `to`** follows each tariff's own end (a scheduled future change extends
  the range), not `max(today, latest valid_from)` (§5.2).
- **`missing_categories`** counts a tariff reported under `incomplete` as in force,
  so one problem is not marked twice, and flags a category only inside its own
  span, as `find_gaps` does for versions (§5.6). The first draft flagged a category
  for the whole range, which shaded the entire history of a community whose grid
  fees begin later.
- **Fixed fees** accept the requested range (§5.8); `amount_gross` is the net
  amount, not `null`, for a non-bearing fee under `inclusive`.
- **Chart:** stretches are shaded, not hatched, as the existing chart shades gaps;
  each line also has a dash pattern.
- **Query count** is a constant, pinned at eight in a test, not "four" (§6).
- **Guide screenshot** is `07g` (`07e` was taken), produced by the capture set; no
  separate Playwright spec.
- **`CivilDateInput`** gained optional `ariaLabel` and `placeholder` props.
- **A stored price counts for every cell it overlaps** (§5.4a). The first
  implementation credited a stored interval to the cell where it starts, which
  left a quarterly price on its first day only and every other month `dynamic_no_data`.
  It also loaded prices by start, which skipped a quarter that began before the range.
- **Dynamic tariffs are included** (§5.4a), not reported-only as the first draft
  had it: an `incomplete` reason `dynamic` no longer exists, replaced by
  `dynamic_partial` and `dynamic_no_data`.

