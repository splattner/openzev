# Physical ZEV grid balance

- Spec ID: SPEC-2026-physical-zev-reconciliation
- Status: Completed
- Created: 2026-12-26
- Decision: [ADR 0080](../adr/0080-physical-grid-balance.md)

## 1. Scope

Compare a physical ZEV's single grid connection with internal meters before
participant allocation. Use the latest readings and service dates, even for
closed periods. No billing, approval, reporting or attention logic consumes
the comparison. Exclude live data, interpolation, invoice parsing and direct
SDAT ingestion. A vZEV uses virtual aggregation ([VSE HER-CH 2025, p.12](https://www.strom.ch/de/media/15256/download#page=12)).
A future LEG link must account for overlapping membership.

The [VSE Metering Code 2026](https://www.strom.ch/system/files/media/documents/20261203-be-metering-code-schweiz.pdf#page=30)
covers interval end labels (§4.4.6(2)), clock changes (§6.2.3.2) and quality
(§6.4, table 12). The CSV and review threshold are openZEV conventions.

## 2. Storage and recovery

Migration `metering.0017_grid_boundary` adds three tables with UUID primary
keys and cascading parent relations.

- `BoundaryMeter` has a ZEV and an immutable, printable, trimmed `meter_id`
  (1–100 characters) unique per ZEV. Unless `released` (default false), it
  reserves the ID globally against grid and internal primary and secondary IDs.
- `BoundaryReading` stores a meter, UTC quarter-hour start `timestamp`,
  nonnegative Decimal(12,4) `import_kwh` and `export_kwh`, `quality` W or E,
  indexed UUID `batch_id`, `filename` (255), `created_at` and `current` (true).
  A partial unique constraint covers current pairs per meter and timestamp.
- `ReconciliationProfile` belongs to one internal `metering_point`. Nullable
  dates `valid_from` and `valid_to` are inclusive and ordered. Only bidirectional
  points may set `signed` (default false). Reset before changing type or ZEV.

Writes lock the ZEV and recheck access. New or reclaimed IDs first acquire
the [identity lock](../adr/0042-meter-identity-and-history-write-boundary.md). Profile
updates also lock the point. `Zev.save()` and `MeteringPoint.save()` lock the
row and recheck a type change, so an intervening grid write is refused.
Serialize corrections across grid meters so only one pair per ZEV and
instant is current. Retire changed slots and release an ID
when its last active pair disappears. A withdrawal leaves gaps until reimport.
Retain all earlier revisions. Audit and writes roll back together.

Require a physical ZEV for reserved meters and profiles. A vZEV can retain
released history. [Transfers](2026-08-zev-transfer-archive.md) with readings
and [backups](2026-09-backup-and-restore.md) preserve the three models.
Reject conflicting identities, active rows on released meters, invalid profiles,
misalignment, overlaps and batches spanning multiple meters, filenames,
receipt times or repeated timestamps. Back up before reversing the migration.

## 3. API

Under `/api/v1/metering/zevs/{zev_id}/`, require `IsAuthenticated`,
`HasZevAccess` and `can_view`. Missing and virtual ZEVs return 404.
Mutations and previews require `can_manage`. Only platform administrators
can write while disabled. See [coded errors](2026-12-api-error-codes.md).

### boundary/

- GET accepts one-based `page` (default 1). Return internal `meters` with
  `id`, `meter_id`, `meter_type` and profile fields, plus `page`, `batch_count`
  and ten `batches` per page, newest first. Each has `batch_id`, `filename`,
  `meter_id`, ISO `created_at` and active `count`, including zero.
- PUT accepts point UUID `id`, both dates (YYYY-MM-DD or null) and `signed`.
  Null dates and false reset the profile. Return 204 and audit `boundary.profile`.
- DELETE takes `batch_id` and positive `expected_count` in the query. Return
  404 for an unknown delivery, 409 for a changed count. Otherwise retire
  its current pairs, audit `boundary.withdraw` with ID and count and return 204.
- POST multipart `file` for a preview, then resend with `preview_token`.
  Both calls use import and API-key throttles and return 200 with `meter_id`,
  first and last UTC starts (`first`, `last`), `added`, `changed`, `unchanged`,
  `estimated` (new or changed E pairs) and `preview_token` (empty after commit).
  Bind the signed 15-minute preview to the user, ZEV, file name and digest,
  meter and current revision IDs. A change in meter or quality counts as a
  correction. Audit `boundary.import` with batch ID and counts only on change.

CSV is UTF-8 with optional BOM. Require the exact five-column header
`meter_id,start,import_kwh,export_kwh,quality`. For `end` instead of `start`,
subtract 15 minutes in UTC. Reject the entire file on error.

- One meter and distinct starts. Use YYYY-MM-DDTHH:MM, optional :00 seconds,
  and Z or ±HH:MM. UTC start years range from 1900 through 9998.
- Require both kWh values with 1–8 integer digits and at most four decimals
  after a point. W or empty means measured, E means replacement.
- Limit files to 8 MiB (`MAX_GRID_BYTES`, about three years) and `IMPORT_MAX_ROWS`
  (default 200,000). This fits the default 10 MB proxy limit, so the endpoint
  needs no proxy configuration of its own.

### GET grid-balance/

Require `period_start` and `period_end` for 1–366 inclusive Europe/Zurich
days in years 1900–9998. Walk ordered UTC quarters (92, 96 or 100 per day).

1. Expect every internal point in service, including inactive and unassigned
   points unless excluded by dates. Use allocation-eligible IN consumption
   and OUT production. Count shared loads once. Require both bidirectional
   channels or exactly one for a signed series.
2. Off-grid, negative, non-quarter-hour, out-of-service or excess readings
   invalidate the quarter. Otherwise require a grid pair and all expected
   internal streams, with at least one internal point. Missing counts can overlap.
3. Sum matched quarters only. For each, r = (import − export) − (consumption
   − production). Count a quarter with grid E or internal condition 56 once.
4. Evaluate each complete day and the complete period independently.
   Warn when |Σr| > 1 kWh and 100 × |Σr| > 2 × Σ(import + export), before
   rounding. With zero flow the 1 kWh limit alone decides. Both limits are
   constants (`WARNING_PCT`, `WARNING_KWH`), not settings.

Return the two limits as decimal strings `threshold_pct` and `minimum_kwh`, a period
`total` and ascending `days`. Both levels have
integer `expected`, `matched`, `missing_boundary`, `missing_internal`, `invalid`,
`estimated`, boolean `warning` and decimal strings `import_kwh`, `export_kwh`,
`consumption_kwh`, `production_kwh`, `residual_kwh` (Σr), `absolute_residual_kwh`
(Σ|r|), null without matches. `deviation_pct` is 100 × |Σr| / gross grid flow
or null for incomplete or zero-flow windows. Days add ISO `date` and sorted
`meter_ids` (grid), `missing_meter_ids` and `invalid_meter_ids` (internal),
and `first_grid_gap` (UTC start of the first absent pair or null).
For otherwise valid intervals with exactly one of two required readings,
`missing_directions` maps the internal meter ID to the distinct missing
channels (`IN`, `OUT`) for that day. No readings at all remain a meter gap.

Return `internal` with decimal strings `consumption_kwh` and `production_kwh`
over the full period when every internal interval is valid and complete,
otherwise null. Compute this separately from matched totals, even when there
is no grid file. The period totals view takes both grid totals from the user for the
same dates. Accept nonnegative values with up to 12 integer and four fractional
digits, point or comma. Require explicit zero. Apply the period formula and
warnings to these totals locally. Never persist or transmit them, create
intervals from them, or infer daily discrepancies. Clear on a date, community
or account change and on leaving the report.

## 4. UI and verification

Offer Grid meter check at `/dashboard?tab=grid-balance` under Energy balance
for physical ZEV management and viewer scopes. The report covers the whole
community regardless of the participant or resolution selected on Balance.
Show Period totals and 15-minute readings as a single-choice filter (Compare with)
beside the period selector. Use the previous complete billing period by default and
preserve explicit dates, including the link from Overview.
Accept month, quarter, year and custom ranges of up to 366 days. For a longer
one, ask for a shorter period without a request and keep the disclosures below.

Default to period totals when internal coverage is complete and no grid
readings exist. The result comes first: the difference, interval coverage, one
sentence on its sign, share and limit, and a table with import/consumption,
export/production and net for the grid meter and the internal meters. Mention
the absolute sum only when it exceeds the net difference. Below it, list the
gaps with their actions: import missing readings and open Data Quality for the
same dates. List missing paired channels by meter with an edit action for managers.

Days to review are flagged days and days with missing or invalid readings.
Replacement values alone are usable and do not add a day, but every day that has them is
labelled. Without any grid file, list only days with internal problems. All
days stay available, ten per page. An incomplete day shows its coverage instead of its difference.

Two closed disclosures below the report load on demand and work even when the
report fails: **Grid imports** (history, import, removal) and **Internal meters in
this check** (service dates, signed or paired). Settings can be reset to their
defaults there. Import history under Metering covers internal meters only.

The import dialog puts the file first and the expected format below it until a
preview replaces it. Show the configured connection point as a reference when
available. Use the file’s meter ID for import. Offer a CSV header download.
Preview on selection and wait for explicit
confirmation. Show Swiss UTC offsets in the preview, once for a single interval.
Refresh inventory pages and reports for the affected ZEV after grid changes,
leaving invoice queries alone. Confirm corrections and withdrawals, refresh stale counts
and preserve loaded data during failed refreshes. Scope edits to the current
community and session. Localize in de, fr, it and en.

On Overview, open cards of ended periods of up to 366 days link to the check
for their dates.

Exercise DST, coverage, signs, threshold equality, replacement and ID reuse,
access changes under lock, rollback, archive round trips, desktop and narrow
views. Verify invoice amounts, approval, PDF figures and dashboard totals
are identical before and after grid imports.
