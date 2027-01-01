# Feature Spec: Annual ZEV report

- Spec ID: SPEC-2026-annual-zev-report
- Status: Completed
- Scope: Minor
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-09-30
- Target Release: 1.21.0
- Related Issues: —
- Related ADRs: [0013](../adr/0013-shared-allocation-service.md) (readings attributed at their timestamp), [0017](../adr/0017-async-export-jobs.md) (async exports), [0026](../adr/0026-swiss-civil-time-for-billing.md) (Swiss civil time), [0043](../adr/0043-annual-report-sql-aggregation.md) (SQL read model)
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

The owner/admin Reports page (`/reports`) offered one download (the tax
overview) and a "Reports are coming soon" placeholder promising
self-consumption over time, energy balance, and participant benefit. The
whole-ZEV annual-statement ZIP, the other yearly document, sat on a separate
Billing tab (`/billing/statements`) that repeated the Reports page's year
selector and empty states.

The pieces existed but were scattered. **Energy balance** (`/dashboard`) shows
rates for one billing period at a time, never a year or a trend. Each
participant's annual statement PDF computes their savings, but nobody sees the
ZEV-wide picture.

**Outcome:** for the selected ZEV and year, `/reports` shows

1. the year's key figures: self-consumption rate, self-sufficiency rate,
   production, consumption, and total participant savings, with the previous
   year's rates for comparison;
2. both rates month by month, with the previous year as dashed lines;
3. a table of each participant's consumption, ZEV coverage, and savings;

followed by **Annual documents** with the tax overview PDF, billed
electricity costs workbook and annual-statement ZIP.

Energy figures use the Energy balance dashboard's definitions, implemented
through SQL aggregation. Savings use the annual statement's calculation.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Backend — analytics | `metering/analytics.py`: `_zev_balance(qs, trunc_fn)` and public `zev_balance_timeline(qs, trunc_fn)` supply the dashboard's ZEV-wide balance |
| Backend — report | New `invoices/annual_report.py` with `build_annual_report(zev, year)`; year energy aggregated in SQL by `metering/annual_balance.py` (see §5) |
| Backend — savings | `invoices/annual_statement.py`: `_compute_savings` renamed to public `compute_savings` (behaviour unchanged) |
| Backend — API | `AnnualReportView` in `invoices/views_reports.py`, `GET /api/v1/invoices/invoices/annual-report/` |
| Frontend — report | `AnnualReportSection` on the ZEV branch of `ReportsPage` for admins, managers and viewers |
| Frontend — move | `AnnualStatementsExportCard` moved from the Billing hub to `ReportsPage`; `BillingStatementsPage.tsx` deleted; `/billing/statements` → alias to `/reports` |
| Docs | User guide chapter 09 and 01; route tables in the community-and-access, invoice-lifecycle, and UI-redesign specs |

### Out of scope

- A PDF version of the report (possible follow-up; would reuse the shared PDF design base).
- A participant-facing version. Participants already get their own savings on their annual statement.
- Caching the report. It is computed on request (see §8).
- Exposing the report through the MCP server.

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Any ZEV |
| manager / viewer | ZEVs they hold a grant for (`zev.access.can_view`, #761) |
| `participant` | None (`403`). Their `/reports` branch is unchanged |
| anonymous | `401` |

- Backend: `permission_classes = [IsAuthenticated, HasZevAccess]`, then
  `_get_authorised_zev(request, zev_id)` (shared with the other report views):
  unknown or malformed id → `404 {"error": "ZEV not found."}`, a ZEV outside
  the caller's read access → `403 {"error": "Permission denied."}`.
- Frontend: `/reports` stays open to any authenticated user. The report and
  all three document cards render on the admin/manager/viewer branch, gated by
  the [ScopeGuard contract](2026-04-frontend-management-page-design.md#41-shared-components).
  Participant views render their own document tabs.
- `/billing/statements` is now `<AliasNavigate to="/reports" />` without a
  `ProtectedRoute`. A participant following an old link lands on their own
  Reports branch.

## 4. Data model

No model or migration changes here directly; the report reads
`MeteringPoint.has_behind_meter_generation` added by
`SPEC-2026-behind-the-meter-generation`.

## 5. API contracts

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/invoices/invoices/annual-report/` | GET | `IsAuthenticated`, `HasZevAccess` + `_get_authorised_zev` | JSON annual report for `zev_id` and `year` |

URL name `invoice-annual-report`. It is registered in `invoices/urls.py`'s
`extracted_urlpatterns` ahead of the router, like the other report endpoints.

**Query parameters** (both required):

| Param | Validation | Error |
|---|---|---|
| `year` | `_parse_year`: present, integer, `MINYEAR..MAXYEAR-1`; additionally `!= MINYEAR` because `year - 1` is read | `400 {"error": "year is required."}` / `"year must be a number."` / `"year must be between …"` |
| `zev_id` | present | `400 {"error": "zev_id is required."}` |

Validation order: year, then zev_id, then ZEV lookup and authorisation.

**Response `200`** (`build_annual_report(zev, year)`):

```json
{
  "zev_id": "uuid",
  "year": 2025,
  "has_data": true,
  "excluded_cross_year_invoices": 0,
  "has_behind_meter_generation": false,
  "totals": { /* Balance */ },
  "previous_totals": { /* Balance */ } | null,
  "months": [ /* 12 × Month, January first */ ],
  "participants": [ /* Participant, sorted by case-insensitive name, then participant_id */ ],
  "savings_total_chf": "504.30" | null
}
```

`Balance`: `produced_kwh`, `consumed_kwh`, `imported_kwh`, `exported_kwh`,
`self_consumed_kwh` (floats, kWh), `self_consumption_rate`,
`self_sufficiency_rate` (float percent rounded to one decimal, or `null` when
the denominator is `<= 0`).

`Month`: `Balance` + `month` (1–12) + `previous_self_consumption_rate`,
`previous_self_sufficiency_rate` (`null` when the previous year has no data for
that month). A month without readings has zero kWh and `null` rates.

`Participant`: `participant_id`, `participant_name`, `consumed_kwh`,
`produced_kwh`, `from_zev_kwh`, `from_grid_kwh` (floats),
`self_sufficiency_rate` (`from_zev_kwh / consumed_kwh`, percent, or `null`),
`has_behind_meter_generation` (boolean, see below), `savings` (object or
`null`, see below).

**Behind-the-meter generation** (`SPEC-2026-behind-the-meter-generation`): a
participant who personally held a metering point with
`has_behind_meter_generation=True` for at least one eligible reading in the year gets
`has_behind_meter_generation: true` and `self_sufficiency_rate: null` — their
`consumed_kwh`/`produced_kwh`/`from_zev_kwh`/`from_grid_kwh` and `savings` are
unaffected. A participant added only because they have savings but no
readings that year always gets `has_behind_meter_generation: false`. Top-level
`has_behind_meter_generation` is true when any metering point with generation
behind it had eligible readings in the year (`YearEnergy.has_behind_meter_generation`).
ZEV-wide `totals`, `previous_totals`, and `months` are never affected by the flag.

### Definitions

- `self_consumed_kwh = max(produced_kwh − exported_kwh, 0)`
- `self_consumption_rate = self_consumed / produced × 100`: the share of the
  ZEV's production used inside the ZEV.
- `self_sufficiency_rate = self_consumed / consumed × 100`: the share of the
  ZEV's consumption covered by the ZEV.

These are the Energy balance page's definitions (`DashboardPage`
`ownerSelfConsumption` / `fromZevRate`). Import and export are netted per
timestamp, then summed, in both the dashboard and the annual report.

### How the figures are computed

- **Readings**: `MeterReading` of the ZEV's metering points with
  `period_start_dt(Jan 1) <= timestamp < period_end_exclusive_dt(Dec 31)`, the
  civil year in `Europe/Zurich` (ADR 0026). A reading at local midnight on
  1 January belongs to the new year.
- **Current year**: `metering.annual_balance.year_energy(zev, year,
  with_participants=True)` aggregates the year in the database and returns
  `YearEnergy` for the monthly balance and participant energy columns.
- **Previous year**: `year_energy(zev, year - 1)` with monthly buckets only
  (no participant query). `previous_totals` is `null` when that year has no
  eligible readings.
- **`has_data`**: `YearEnergy.has_data` — at least one monthly bucket for the
  selected year.
- **Invoice coverage**. `annual_invoices` selects the ZEV's issued,
  uncancelled bills overlapping the year. Those with `period_start < Jan 1`
  or `period_end > Dec 31` contribute only to `excluded_cross_year_invoices`,
  an integer count for the entire ZEV. A bill crossing both boundaries
  contributes one to this count. No invoice amount is split or moved.
  Metered energy is unchanged.
- **Savings**: wholly contained bills grouped by participant, each
  group passed to `compute_savings`. The report and operator ZIP include
  approved, unsent bills. The inbox statement uses only sent bills.
  The function returns `null` unless local and grid kWh and
  the grid CHF are positive, there is a local purchase, and the average local
  rate is below the average grid rate. Producer credits do not count as
  purchases. Free or negatively priced local energy does. Otherwise it returns strings:
  `{local_kwh, local_chf, local_rp, grid_rp, hypothetical_chf, saved_chf}`,
  where `hypothetical_chf = local_kwh × grid_rp / 100` and
  `saved_chf = hypothetical_chf − local_chf`.
- **Participants**: everyone in `YearEnergy.participants`, plus anyone with
  savings but no readings that year (still a participant of the ZEV), with
  zero energy and `null` rate. Use the organisation name or a person's first
  and last name without a title, including for historical cross-ZEV assignments.
- **`savings_total_chf`**: sum of `saved_chf` over rows with savings, two
  decimals, or `null` when no row has savings.

### SQL aggregation (`metering/annual_balance.py`)

- Both years apply [billing's meter and direction rules](2026-03-metering-import-and-quality.md)
  (§4.1) before timestamp netting and participant attribution. Unassigned
  meters still feed the physical pool. Mismatches create no monthly buckets
  or participant shares.
- The SQL checks the range of interval labels per Swiss day and requires
  matching start instants for daily totals. It checks both years against the [metering split rules](2026-03-metering-import-and-quality.md#54-dashboard-summary).
  Incompatible readings or invalid allocations return HTTP 422
  `inconsistent_readings` after the existing access checks.
- Any negative source `energy_kwh` in the selected or previous civil year
  raises `InvalidAllocationInputError`, including unassigned readings and
  negatives offset by positive readings at the same timestamp. The minimum
  reading is carried through the existing SQL aggregation; no extra query
  is needed. Other ZEVs and years are outside this check.
- Each reading is attributed on its civil day: personal assignments go wholly
  to the holder, community assignments split by normalized
  `allocation_weight` among the participants valid that day, and days in a gap
  go to nobody while still counting in the ZEV totals.
- A consumer's local part is
  `energy × min(produced, consumed) / consumed` at its own timestamp
  (`split_consumption`'s formula).
- Only a **personal** assignment on a flagged meter with an eligible reading
  makes a participant net-metered. The ZEV flag is independent of assignment.

The query uses Django's backend month/date SQL hooks for PostgreSQL and SQLite.
The year's readings are read once, in one index scan over the ZEV's metering points, with the civil day computed per timestamp and community shares inline; see ADR 0043.
`AssignmentWindows` rejects overlapping assignments before they can duplicate
energy in the join. [ADR 0043](../adr/0043-annual-report-sql-aggregation.md)
records the separate SQL implementation and its validation requirements.

## 6. Async and integration behavior

None. The report is synchronous. The annual-statement ZIP keeps its async
export-job flow (ADR 0017); only its location in the UI changed.

## 7. Frontend

The participant-savings and producer-uplift tables sort by raw names and numeric figures, with missing figures last. Totals remain in the footer and are not reordered. They follow the shared sorting contract in [management-page design §7.2](2026-04-frontend-management-page-design.md#72-information-architecture-rules).

### 7.1 ReportsPage (admin, manager and viewer)

**File:** `frontend/src/pages/ReportsPage.tsx`, route `/reports`.

Order when `isZevScopedRole && hasValidZev`:

1. Shared `YearPicker` (last 5 years, default last year), disabled while the tax
   overview downloads or the ZIP card reports busy (`zipBusy` via
   `onBusyChange`).
2. `<AnnualReportSection zevId={selectedZevId} year={selectedYear} />`
3. `<h3>{t('pages.reports.documentsTitle')}</h3>` and a `grid grid-3` holding
   the tax overview `YearDownloadCard`, [`AncillaryCostsCard`](2026-03-invoice-lifecycle-and-communication.md#billed-electricity-costs-workbook)
   for the selected ZEV with an optional custom period, and `AnnualStatementsExportCard`. Changing
   the selection cancels a pending workbook download.

The `pages.reports.ownerComing` placeholder card and its keys are gone.

`ReportsPage` offers the Swiss calendar year and the four preceding years.
The default is the last completed Swiss year. Keep a selected year even
outside this five-year window. Starting a ZIP or restoring a queued or
running ZIP selects its year. On remount look up the latest job for the
displayed year again. A completed ZIP does not pin the default.
Tax overview requests retain the selected community and year while offline.
The filename uses the requested year.

Participants choose from issued years as described in [inbox §7.3](2026-11-participant-document-inbox.md#73-participant-pages-on-the-inbox-phase-6b).
Both use the native `YearPicker` when a choice is available.

### 7.2 AnnualReportSection

**File:** `frontend/src/features/reports/AnnualReportSection.tsx`

- Query: `useQuery({ queryKey: queryKeys.invoices.annualReport(zevId, year), queryFn: () => fetchAnnualReport({ zev_id: zevId, year }) })`
- Pending: `PageSkeleton variant="cardList"`. Error without a loaded report:
  `Notice tone="error"` (`role="alert"`) with `pages.reports.annualReport.error`
  and **Retry** (`refetch`). A 422 hides stale figures and downloads and shows
  the translated reason. Only a successful response restores the rejected
  report. A transient failure while a valid report is visible keeps the figures
  under the catalogue's refresh warning (SPEC-2026-ui-patterns-and-component-catalog
  §10.2). `has_data === false`:
  `EmptyState` with `annualReport.noData` (`{ year }`) as title and
  `annualReport.noDataHint`, plus a link to `/metering/imports`
  (`annualReport.importAction`) when `canWriteSelectedCommunity`; the document
  cards below stay usable.
- When `excluded_cross_year_invoices > 0`, show a warning `Notice` with the
  count before the report or the no-data state. Link to the focusable
  `#billed-electricity-costs` card. The workbook lists excluded bills on
  Reconciliation. Explain that a custom period covering the full bill
  includes it in workbook totals.
- `AnnualReportKpis`: a `.kpi-row` of five `StatCard`s. The accent card is
  self-consumption rate, then self-sufficiency rate, production, consumption,
  and savings. The savings `StatCard` takes `currency="CHF"`, a value from
  `formatChfAmount` and the hint `hints.savings`. The two rate cards take
  `hints.previousYear` (`{{year}}: {{rate}}`) when `previous_totals` has that
  rate. When `report.has_behind_meter_generation` is true, a muted note
  (`behindMeter.zevNote`) renders below the KPI row.
- `AnnualTrendCard`: Recharts `LineChart`, x = abbreviated month names in the app locale, y = 0–100 %.
  Current-year lines are `CHART_LOCAL` (self-consumption) and
  `CHART_CONSUMPTION` (self-sufficiency). Previous-year lines appear only when
  `previous_totals` is set: same colours, `strokeDasharray="5 4"`, opacity
  0.6, no dots. Null months leave gaps.
- `ParticipantSavingsCard`: a `table.participant-table.participant-table--static`
  inside `.table-scroll`, with columns participant, consumption, from ZEV,
  self-sufficiency, ZEV electricity cost (`savings.local_chf`), cost at grid
  rate (`savings.hypothetical_chf`), savings (`savings.saved_chf`). Missing
  values show `—`. For net-metered participants, `NetMeteredRate` shows
  the own-system rate when available and `—` otherwise. The name cell
  also gets a `BehindMeterBadge`. A `tfoot`
  total row appears when `savings_total_chf` is set, followed by an
  explanatory note (`participants.note`). A year with data but no
  participant rows shows an `EmptyState` titled `participants.emptyTitle`:
  for a writer with the same import link and no description, otherwise with
  `participants.emptyDescription` (readings must be imported first) and no
  link. `ParticipantSavingsCard` receives the permission as `canImport` from
  `AnnualReportSection` rather than reading it again.
- kWh is shown whole (`formatKwh(v, { maxDecimals: 0, withUnit: true })`).
  Missing figures show `—` alone. Money columns name CHF in the header and use
  `formatChfAmount` for the figures.

CSS (`styles/components/table.css`): `.participant-table--static tbody tr { cursor: default }`
and `.participant-table tfoot td` (bold, top border).

#### Section CSV downloads

On a successful report with `has_data`, admins, managers and viewers see a
download icon beside the chart title and each nonempty table title.
Its accessible name and hover/focus tooltip identify the CSV and section.
Only an idle, successful query offers downloads. A pending or failed refresh
keeps cached figures visible. Single and bulk approvals cancel in-flight reads
and invalidate annual reports for the submitted ZEV.

The browser saves `annual-report-{year}-{section}-{zev_id}.csv` from the
loaded report. Table exports follow the current sort order and omit totals.

| Section | Rows | Columns after `year`, in order |
|---|---|---|
| `monthly-energy` | The 12 months in calendar order | `month` (1–12), `produced_kwh`, `consumed_kwh`, `imported_kwh`, `exported_kwh`, `self_consumed_kwh`, `self_consumption_pct`, `self_sufficiency_pct`, `previous_self_consumption_pct`, `previous_self_sufficiency_pct` |
| `participant-savings` | All report participants | `participant_id`, `participant_name`, `consumed_kwh`, `from_zev_kwh`, `self_sufficiency_pct`, `self_sufficiency_source`, `local_cost_chf`, `cost_at_grid_rate_chf`, `savings_chf` |
| `producer-uplift` | Producers, including those with unknown comparisons | `participant_id`, `participant_name`, `local_sold_kwh`, `local_revenue_chf`, `revenue_at_feed_in_tariff_chf`, `uplift_chf` |

Round metered kWh to four decimal places. Preserve the report's decimal
strings for sold kWh and CHF, including negative uplift. Rates are percentages.
Missing figures are blank. `self_sufficiency_source` is `metering` or
`own_system` and stays blank when the rate is missing or withheld.

Use UTF-8 with a BOM, commas, decimal points and CRLF after every record.
Quote fields containing commas, semicolons, quotes or line breaks and double
embedded quotes. Prefix formula-like names (including hidden or full-width
operators) and names starting with a tab, CR or LF with an apostrophe.
This precaution targets initial import. A spreadsheet may remove the prefix
when [saving and reopening the CSV](https://owasp.org/www-community/attacks/CSV_Injection).

### 7.3 Billing hub

`BillingHubPage` has two tabs, `invoices` and `emails`
(`BillingTab = 'invoices' | 'emails'`). `pages.billingHub.tabs.statements` has
been removed and `pages.billingHub.description` reworded in all four locales.

`ReportsPage` owns year selection, defaulting
to the previous year independently of invoice periods. Alias/query behavior is
documented in `2026-03-community-and-access.md` §9.2.

### TypeScript types

**File:** `frontend/src/types/api.ts`

```typescript
export interface AnnualReportBalance {
    produced_kwh: number
    consumed_kwh: number
    imported_kwh: number
    exported_kwh: number
    self_consumed_kwh: number
    self_consumption_rate: number | null
    self_sufficiency_rate: number | null
}

export interface AnnualReportMonth extends AnnualReportBalance {
    month: number
    previous_self_consumption_rate: number | null
    previous_self_sufficiency_rate: number | null
}

export interface AnnualReportSavings {
    local_kwh: string
    local_chf: string
    local_rp: string
    grid_rp: string
    hypothetical_chf: string
    saved_chf: string
}

export interface AnnualReportParticipant {
    participant_id: string
    participant_name: string
    consumed_kwh: number
    produced_kwh: number
    from_zev_kwh: number
    from_grid_kwh: number
    self_sufficiency_rate: number | null
    /** A personal assignment covers an eligible reading on a flagged meter this year. */
    has_behind_meter_generation: boolean
    savings: AnnualReportSavings | null
}

export interface AnnualReport {
    zev_id: string
    year: number
    has_data: boolean
    excluded_cross_year_invoices: number
    /** A flagged meter had an eligible reading in the year. */
    has_behind_meter_generation: boolean
    totals: AnnualReportBalance
    previous_totals: AnnualReportBalance | null
    months: AnnualReportMonth[]
    participants: AnnualReportParticipant[]
    savings_total_chf: string | null
}
```

### API client functions

**File:** `frontend/src/lib/api/invoices.ts`

| Function | Method | Endpoint |
|---|---|---|
| `fetchAnnualReport({zev_id, year})` | GET | `/invoices/invoices/annual-report/` |

Query key: `queryKeys.invoices.annualReport(zevId, year)` →
`['invoices', 'annual-report', zevId, year]`.

### i18n

All four locales, under `pages.reports`: `documentsTitle`, and
`annualReport.{title, error, noData, noDataHint, importAction}`,
`annualReport.downloadCsv.{trend, participants, uplift}`,
`annualReport.stats.{selfConsumptionRate, selfSufficiencyRate, produced, consumed, savings}`,
`annualReport.hints.{previousYear, savings}`,
`annualReport.trend.{title, description, selfConsumption, selfSufficiency}`,
`annualReport.participants.{title, description, emptyTitle, emptyDescription, total, note}`,
`annualReport.col.{participant, consumption, fromZev, selfSufficiency, localCost, gridCost, savings}`.
Behind-the-meter generation reuses the shared top-level namespace
`behindMeter.{badge, participantHint, zevNote}` (`SPEC-2026-behind-the-meter-generation` §7.5), not a `pages.reports`-scoped key.

## 8. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Response time on a full year | Medium | SQL aggregation, no cache; see [ADR 0043](../adr/0043-annual-report-sql-aggregation.md) |
| SQL aggregation drifts from the dashboard's per-reading rules | High | `metering.analytics.owner_dashboard_summary` stays the reference for the dashboard; `test_annual_report_aggregation.py` builds randomized fixtures (reassignments, community meters, membership changes, gaps, flags, DST, two years) and asserts every monthly and participant field agrees |
| Savings disagree with the statements | Medium | Same `compute_savings` for the same bills. Test the inbox sent-only filter separately |
| Rates disagree with Energy balance | Low | Same per-timestamp netting and split formulas; differential test compares totals, months and participant rows |
| Old `/billing/statements` bookmarks | Low | Alias redirect to `/reports`; route-guard matrix covers it |
| Year with no data looks broken | Low | `has_data` → explicit notice; documents stay available |

## 9. Test plan

### Backend — `backend/invoices/test_annual_report.py`

**`AnnualReportContentTests`** (25 tests including the producer uplift cases below):

| Test | Asserts |
|---|---|
| `test_community_shares_follow_participant_weights` | Community consumption follows participant weights across reading days |
| `test_totals_carry_the_balance_and_both_rates` | kWh totals, `self_consumed_kwh`, 40 %/40 % rates |
| `test_months_are_always_twelve_with_null_rates_where_there_is_no_data` | 12 months; June rates; January zeros and `null` rates |
| `test_previous_year_supplies_the_comparison_rates` | previous June rates, `previous_totals` |
| `test_previous_totals_are_null_without_previous_year_readings` | `previous_totals` null, all previous month rates null |
| `test_year_follows_swiss_civil_time` | local-midnight reading in January of the new year; 23:45 on 31 Dec in the previous year |
| `test_participants_carry_their_split_and_rate` | consumer split and rate; producer rate `null` |
| `test_organisation_names_with_and_without_a_contact` | organisation name on metered and invoice-only rows |
| `test_participant_from_another_zev_keeps_their_name` | cross-ZEV/historical assignment's name resolved from the global participant |
| `test_net_metered_participant_has_null_rate_and_flag` | flagged holder's `self_sufficiency_rate` null and `has_behind_meter_generation` true; kWh/savings unchanged; top-level flag true (SPEC-2026-behind-the-meter-generation) |
| `test_totals_are_unchanged_by_the_flag` | `totals` identical with the flag toggled on an otherwise-unchanged reading set |
| `test_participants_are_sorted_by_name` | name order |
| `test_equal_names_are_sorted_by_participant_id` | an energy row and an invoice-only row with equal names use participant ID as the tie-breaker |
| `test_savings_match_the_statement_for_the_same_invoices` | `savings == compute_savings([invoice])`, `saved_chf`, total |
| `test_inbox_statement_savings_exclude_unsent_bills` | mixed sent and approved invoices |
| `test_cross_year_bills_are_disclosed_in_both_years_without_allocating_money` | exclusions by year, scope and status, no savings or uplift from crossing bills |
| `test_cancelled_invoices_and_other_years_do_not_count` | no savings, total `null` |
| `test_invoiced_participant_without_readings_keeps_a_row` | row present with savings |
| `test_year_without_readings_reports_no_data` | `has_data` false, null rates, no participants, 12 months |

**`AnnualReportValidationTests`** (5 tests):
`test_daily_readings_must_use_the_same_midnight` rejects conflicting daily starts.
`test_interval_change_at_midnight_preserves_both_days` and
`test_mixed_intervals_block_current_and_comparison_years_and_statements`
cover interval changes, both report years and both statement paths.
`test_negative_readings_are_rejected_even_when_timestamp_totals_are_positive`
checks both directions in the selected and previous year;
`test_negative_readings_outside_the_zev_and_report_years_are_ignored` checks
ZEV scoping and the Swiss civil-year boundaries.

**`AnnualReportAccessTests`** (8 tests): `test_admin_can_read_any_zev`,
`test_viewer_can_only_read_the_granted_zev` (same rows as the manager, 403 outside the grant),
`test_owner_cannot_read_another_owners_zev` (403),
`test_participant_is_forbidden` (403), `test_anonymous_is_rejected` (401),
`test_zev_id_is_required` (400), `test_year_is_required_and_bounded` (400 for
missing and for `year=1`), `test_unknown_or_malformed_zev_is_404`.

### Backend — `backend/invoices/test_annual_report_aggregation.py`

`AnnualReportReferenceTests` compares three seeded two-year fixtures against
the dashboard, covering assignments, community shares, gaps, flags and civil
boundaries. UTC normalization preserves both autumn instants, whose database
presence is asserted explicitly. Independent expected-value tests cover a
personal handover and community membership change at Swiss midnight, both
autumn instants, whole-number SQLite allocation, and rejection of overlapping
assignments. Existing dashboard and allocation reconciliation tests cover
selected-producer exports, mixed personal/community energy and separate ZEV pools.

### Frontend

- `tests/reports-page.test.ts`: the owner test now asserts the report, the
  documents heading, and all three document cards. The `ReportsPage annual
  report` block covers the request parameters; rates, previous-year
  hint, savings, table rows, `—` for rows without savings, and the footer
  total; the no-data empty state with documents still available, its
  import link for a writer and none for a viewer; the error
  alert with its retry bringing the report back; the participant empty
  state per audience; and (SPEC-2026-behind-the-meter-generation) a net-metered
  participant's row rendering `—` plus the `behindMeter.badge`, and the
  `behindMeter.zevNote` note under the KPI row when the top-level flag is set.
  CSV checks cover year selection by a viewer, downloads without refetching,
  table order, empty states and recovery after a failed refresh.
- `tests/annual-report-csv.test.ts` covers filenames, encoding, column order,
  precision, name escaping, missing figures, rate sources and negative uplift.
- `tests/participant-documents.test.ts` checks that participant document tabs
  omit the report downloads.
- `tests/annual-statements-export.test.ts` renders `ReportsPage` and checks
  active exports at Swiss New Year and completed exports after remount.
- `tests/billing-hub-order.test.ts`: two tabs.
- `tests/route-guard-matrix.test.ts`: `/billing/statements` resolves to the
  Reports page for all roles.
- `npm run build`, `npm run lint`, `npm run lint:style`, hex sweep.

### Acceptance criteria

- [x] Owners/admins see key figures, the monthly trend with the previous year, and the savings table for the selected ZEV and year on `/reports`.
- [x] Participant savings agree for the same set of invoices.
- [x] Rates match the Energy balance definitions.
- [x] The annual-statement ZIP is on `/reports`; `/billing/statements` redirects there; Billing has two tabs.
- [x] Participants cannot call the endpoint; owners cannot read other owners' ZEVs.
- [x] No horizontal page overflow at 400 px; no console errors.

## Supplementary energy data (2026-10)

`participants[]` gains `gross_energy` (`GrossEnergy | null`, no timeline) for the civil year
([2026-10-supplementary-energy-data.md](2026-10-supplementary-energy-data.md) §5.1). `self_sufficiency_rate` stays `null` for net-metered participants; the table cell
shows the gross rate with an info marker when `gross_energy` carries one (`NetMeteredRate`). Totals,
`previous_totals` and `months` are unchanged. TypeScript: `AnnualReportParticipant.gross_energy`.

## Producer uplift (2026-10)

The report also answers the producer's question that the savings column answers
for consumers: how much more did selling inside the ZEV earn than feeding the
same energy to the grid?

### What it measures

For a producer's locally sold kWh (`split_production`'s `local_sold_kwh`, the
part of production consumed in the ZEV at the same timestamp):

- **ZEV revenue** — what the invoices credited for them (`local_sale_chf`).
- **Feed-in benchmark** — `local_sale_feed_in_chf` prices those kWh per interval
  through `TariffResolver.feed_in_rates` ([billing spec](2026-03-tariffs-and-billing-engine.md)
  §4.5.2). Under inclusive VAT, percentage feed-in rates use the gross grid
  base. The benchmark adds no further VAT, even when the rate is negative.
- **Uplift** — revenue minus benchmark. Signed: a ZEV price below the feed-in
  tariff gives a negative uplift, which the report shows rather than hides
  (unlike `compute_savings`, which returns `null` when local is not cheaper).

### Data model

`generate_invoice` stores three `price_invoice` totals for personal production
and the participant's share of community production (migration
`invoices/0021_invoice_local_sale_feed_in`).

| Field | Type | Meaning |
|---|---|---|
| `total_local_sold_kwh` | `Decimal(12,4)`, default 0 | Energy sold locally, quantized like the sibling kWh totals |
| `local_sale_chf` | `Decimal(10,2)`, default 0 | Negated sum of the local `producer_credit` and `shared_producer_credit` groups. Excludes grid exports |
| `local_sale_feed_in_chf` | `Decimal(10,2)`, nullable | The benchmark, `ROUND_HALF_UP` to 0.01. `0.00` when nothing was sold locally; `null` when it cannot be priced |

A single unpriced local sale makes the entire comparison `null`. A partial
sum would inflate the uplift. A configured 0% band contributes zero.
For local-only sales, a missing tariff, bandless percentage tariff or
`DynamicTariffError` leaves the local credit intact. If the same reading
also includes exports, `TariffResolver.feed_in_rates` supplies both values
and a dynamic price gap or missing required grid base stops generation.

Invoices issued before these columns existed keep a null comparison.
Regenerating a draft recalculates it.

The columns are read-only in `InvoiceSerializer`, listed in the transfer
archive's `INVOICE_FIELDS` (additive and optional on import, no format bump:
`_pick` drops absent values and the defaults apply), and not shown on the
invoice PDF or any invoice screen.

### API

`participants[]` gains `uplift` and the report gains `uplift_total_chf`:

```json
"uplift": {
  "local_sold_kwh": "200.00", "local_chf": "40.00", "local_rp": "20.00",
  "feed_in_chf": "16.00", "feed_in_rp": "8.00", "uplift_chf": "24.00"
} | null,
```

`compute_producer_uplift(invoices)` in `invoices/annual_report.py` sums the
participant's whole invoices from `annual_invoices`, the same selection
used for report savings. It returns `null` when there are
no invoices, when **any** invoice's `local_sale_feed_in_chf` is `null` (summing
only the known ones would compare different periods), or when the summed sold
kWh is `<= 0`. `*_rp` are centimes per kWh. `uplift_total_chf` is the sum of
`uplift_chf` over rows with an uplift, two decimals, or `null`.

### Frontend

- `AnnualReportKpis`: a sixth `StatCard` (`stats.uplift`, hint `hints.uplift`)
  only when `uplift_total_chf` is not `null`.
- `ProducerUpliftCard` (`AnnualReportSection.tsx`): a
  `participant-table--static` table for participants with `uplift` or
  `produced_kwh > 0`, columns participant, sold in ZEV, ZEV revenue, at
  feed-in tariff, uplift. A producer whose comparison is unknown renders `—`
  in every figure (never zero); a `tfoot` total appears when
  `uplift_total_chf` is set; `uplift.note` explains the definition and the
  dash. The card is omitted when there is no such participant.
- Types: `AnnualReportUplift`, `AnnualReportParticipant.uplift`,
  `AnnualReport.uplift_total_chf`; `Invoice.total_local_sold_kwh`,
  `local_sale_chf`, `local_sale_feed_in_chf` (optional).
- i18n (four locales, `pages.reports.annualReport`): `stats.uplift`,
  `hints.uplift`, `uplift.{title, description, total, note}`,
  `col.{sold, zevRevenue, feedInRevenue, uplift}`.

### Tests

- `invoices/test_engine_local_sale_feed_in.py` (10): static pricing; only the
  locally sold part of production counts; the tariff in force on the day
  applies; zero (not null) without local sales; null without a feed-in tariff,
  and when it is missing on one sale day, with billing unaffected; per-interval
  dynamic prices; the contractual minimum; a series gap leaves null without
  failing billing; a community-allocated share.
- `invoices/test_annual_report.py` (6 added): uplift equals revenue minus
  benchmark and matches `compute_producer_uplift`; sums across invoices; a
  negative uplift is kept; one unknown invoice makes the year `null`;
  non-producers have none; cancelled invoices and other years are ignored.
- `tests/reports-page.test.ts` (4 added): table and KPI with values, a negative
  value, dashes for an unknown producer, no card without producers.
- `zev/test_transfer.py`: `SchemaParityTests` keeps the archive field list in step
  with the model, and `test_the_local_sale_figures_behind_the_producer_uplift_round_trip`
  covers the round trip.

### Known limits

- Invoices issued before this change show `—` until regenerated. Only drafts can be
  regenerated; sent and paid invoices keep `null`, so a year that mixes both has no uplift.
- The benchmark follows the feed-in tariff configured in the ZEV, not the
  producer's actual grid contract; it is as accurate as that tariff.
