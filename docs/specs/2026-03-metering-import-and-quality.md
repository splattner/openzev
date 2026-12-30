# Feature Spec: Metering import and data quality

- Spec ID: SPEC-2026-metering-import-quality
- Status: Approved
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-03-24
- Target Release: Ongoing baseline
- Related Issues: n/a (baseline)
- Related ADRs: 0005, 0026 (supersedes 0007)
- Impacted Areas: backend, frontend, async jobs

## 1. Problem and outcome

Metering data quality determines billing correctness.  Operators need safe
imports, transparent validation, and actionable quality visibility.

**Outcome:** a reliable import pipeline with preview-first validation,
configurable column mapping, two format profiles, two file format importers
(CSV/Excel and SDAT-CH), role-scoped analytics endpoints, and per-metering-point
data quality monitoring.  This spec is sufficient to re-implement the metering
import and quality features from scratch.

---

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Data model | `MeterReading`, `ImportLog`, reading directions, resolutions, import sources |
| CSV/Excel import | Standard (one row per reading) and daily 15-min profile formats |
| SDAT-CH import | Swiss ebIX XML metering data format, including authorised projections from [automatic reception](2026-12-sdat-reception.md) |
| Preview workflow | Dry-run import that validates mapping and reports meter accessibility |
| Write modes | Skip-existing (default), overwrite-existing (explicit opt-in) |
| Import audit log | Per-import log with counts, errors, batch tracking |
| Chart data | Single-meter or ZEV energy totals pivoted by direction |
| Raw data | Per-metering-point daily-grouped individual readings |
| Dashboard summary | Role-aware ZEV/participant energy analytics with local/grid split |
| Data quality | Per-metering-point gap detection with severity thresholds |

### Out of scope

- Real-time streaming metering ingestion
- Utility-specific protocols beyond CSV/Excel and SDAT-CH
- SDAT-CH roles beyond the qualified E66 receiver profile: E31/`ImbalanceData`
  messages as reading inputs, ACK/error exchange, LEG/community settlement,
  and non-15-minute or non-kWh billing data (see §4.2)
- Metering point and assignment management — see `SPEC-2026-metering-point-management`

---

## 3. Data model reference

### 3.1 MeterReading

`estimate_ref` is a blank-by-default CharField(100). It records CSV approval or
`autumn-hour-merged`. The public reading serializer and participant downloads omit it.
Billable E88 condition 56 independently identifies operator estimates.
`MeterOperatingDay` stores a UUID key, a cascading metering point FK
(`operating_days`), date, aware start and end and required `operator_ref`
(CharField(100)). A unique point/date and a positive duration are enforced.
Only a manager of an enabled ZEV can GET, PUT or DELETE
`/api/v1/zev/metering-points/{id}/operating-day/{date}/`. GET returns 204
without documentation. Writes lock billing inputs, audit changes and flag invoices.

| Field | Type | Description |
|---|---|---|
| `id` | `UUIDField` (PK) | Auto-generated |
| `metering_point` | FK → `MeteringPoint` (`CASCADE`) | Source meter |
| `timestamp` | `DateTimeField` | Start of measurement interval, a UTC instant; its civil day and hour are read in Europe/Zurich (ADR 0026) |
| `energy_kwh` | `Decimal(12,4)` | Energy value in kWh |
| `direction` | `ReadingDirection` | `in` (consumption) or `out` (production/feed-in) |
| `resolution` | `ReadingResolution` | `15min`, `30min`, `hourly`, or `daily` |
| `import_source` | `ImportSource` | `csv`, `sdatch`, or `manual` |
| `import_batch` | `UUIDField` (nullable) | Groups readings from the same import |
| `source_creation` | `DateTimeField` (nullable) | SDAT-CH `InstanceDocument/Creation` of the delivery that wrote the row; `NULL` for CSV/manual/legacy rows (replacement provenance) |
| `source_document_id` | `CharField(40)` | SDAT-CH `MeteringData/DocumentID` for a manual import or a delivery-scoped UUID5 in hex for automatic reception |
| `source_delivery_id` | `CharField(64)` | SDAT-CH outer `InstanceDocument/DocumentID` for a manual import or the scoped delivery UUID for automatic reception |
| `business_reason` | `CharField(10)` | SDAT-CH `BusinessReasonType` of the delivery (`E88` billing) |
| `condition` | `CharField(5)` | SDAT-CH observation `Condition` (`""` unflagged, `56` estimated) — estimated billable rows keep their quality for audit and quality reporting; returned as stored by the raw-data detail response and shown/filterable in `MeterReadingAdmin` (§5.3, §8.4) |
| `source_product` | `CharField(32)` | SDAT-CH `Product/ID` code (ebIX/VSE, e.g. `8716867000030` active energy) |
| `source_unit` | `CharField(10)` | SDAT-CH `MeasureUnit` (`KWH` on the supported profile) |
| `source_meter_id` | `CharField(64)` | Meter identity as observed in the delivery (`VSENationalID`), before alias resolution |
| `created_at` | `DateTimeField` (auto) | Creation timestamp |

Ordering: `["metering_point", "timestamp", "id"]`.

**Database constraints:**

| Constraint | Fields | Effect |
|---|---|---|
| `unique_reading_per_point_time_direction` | `metering_point`, `timestamp`, `direction` | Prevents duplicate readings |

### 3.2 Enumerations

**ReadingDirection:**

| Value | Label |
|---|---|
| `in` | Consumption (IN) |
| `out` | Production / Feed-in (OUT) |

**ReadingResolution:**

| Value | Label |
|---|---|
| `15min` | 15 minutes |
| `30min` | 30 minutes |
| `hourly` | Hourly |
| `daily` | Daily |

**ImportSource:**

| Value | Label |
|---|---|
| `csv` | CSV Upload |
| `sdatch` | SDAT-CH (ebIX XML) |
| `manual` | Manual entry |

**SdatResultStatus** (machine-readable SDAT-CH outcome; blank for CSV/manual):

| Value | Meaning |
|---|---|
| `accepted` | Billable writes committed |
| `held` | Only quarantine writes committed |
| `unchanged` | Valid file, no writes |
| `rejected` | No observation writes, failure log preserved |

**ReadingChangeKind** (committed billable-slot change signal for D):

| Value | Meaning |
|---|---|
| `availability` | Slot created (with `promoted: true` when it absorbed a held predecessor) |
| `value` | Stored energy or interval resolution changed |
| `metadata` | Provenance-only refresh, energy identical |

### 3.3 ImportLog

| Field | Type | Description |
|---|---|---|
| `id` | `UUIDField` (PK) | Auto-generated |
| `batch_id` | `UUIDField` | Groups this log with its readings |
| `zev` | FK → `Zev` (`CASCADE`, nullable in DB for legacy rows) | Required target ZEV for every current import (CSV/SDAT-CH assign `zev` at creation; `null` only for pre-migration rows) |
| `imported_by` | FK → `User` (`SET_NULL`, nullable) | User who triggered the import |
| `source` | `ImportSource` | `csv` or `sdatch` |
| `filename` | `CharField(255)` | Original upload filename |
| `rows_total` | `IntegerField` | Total rows in file |
| `rows_imported` | `IntegerField` | Successfully imported count |
| `rows_overwritten` | `PositiveIntegerField` (default `0`) | CSV writes that replaced an existing reading (also included in `rows_imported`); nonzero protects the import from deletion |
| `rows_skipped` | `IntegerField` | Skipped/duplicate count |
| `errors` | `JSONField` (default `[]`) | Array of error objects: CSV uses `{row, meter_id?, error, code?, direction?, day?}` (`meter_id` attached whenever the row names a meter), SDAT-CH uses `{meter_id?, error}` or `{error}` |
| `warnings` | `JSONField` (default `[]`) | Informational notes, never failures: CSV overwrite reports `{row: null, warning: "Overwrote N existing readings."}` and zero-energy rows in the spring DST gap report `{row: null, warning: "Skipped N rows at <date> 02:00–02:59: that hour does not exist in Swiss time (DST start)."}` here so success toasts stay success |
| `result_status` | `CharField(16)` | Machine-readable SDAT-CH outcome: `accepted` (billable writes committed), `held` (only quarantine writes), `unchanged` (valid file, no writes), `rejected` (no observation writes, failure log preserved); blank for CSV/manual imports |
| `result_counts` | `JSONField` (default `{}`) | Typed SDAT-CH observation accounting: `created`, `overwritten`, `held`, `promoted`, `duplicate`, `original_existing`, `stale`, `excluded`, `rejected`, `quarantine_overwritten` (existing quarantine rows updated — replacement protection evidence), `reading_changes_truncated`. Identity: `rows_total == created+overwritten+held+duplicate+original_existing+stale+excluded` on committed files (`rejected` only on rejected files); `promoted` is informational overlap, never added on top of `created`/`overwritten` |
| `issues` | `JSONField` (default `[]`) | Structured SDAT-CH issues: `{code, severity: error|info, message, detail_code?, meter_id?, block_id?, position?, ...}` with stable codes (e.g. `unsupported_unit`, `missing_position`, `equal_creation_conflict`, `source_conflict`, `reactive_excluded`); the machine-readable source behind `errors`/`warnings` prose. Optional diagnostic details are specified in §8.4 |
| `csv_decision` | `JSONField` (default `{}`) | CSV/XLSX approval or refusal detail (§4.1), omitted on lists |
| `reading_changes` | `JSONField` (default `[]`) | Committed billable-slot changes for invoice-impact consumers (written by SDAT-CH and CSV imports): `{metering_point, meter_id, timestamp, direction, kind: availability|value|metadata, old_energy, new_energy, old_resolution?, new_resolution?, promoted, source_document_id}` (CSV sets `promoted: false` and an empty `source_document_id`). Written in the same transaction as the readings — rolled-back imports record none |
| `source_delivery` | `JSONField` (default `{}`) | SDAT-CH delivery identity: `{delivery_id, creation, status, reason, sender_id, sender_role, receiver_id, receiver_role}`. The inbox omits the four party fields |
| `timestamp_timezone` | `CharField(40, blank)` (default `""`) | Zone offset-less timestamps were read in: `"Europe/Zurich"` or `"UTC"` for CSV (the import setting), `"Europe/Zurich"` for SDAT-CH. `""` marks imports from before ADR 0026, which read them as UTC — the batches `reanchor_readings` operates on (spec `2026-09-swiss-civil-time.md` §6.3). Migration `0006_importlog_timestamp_timezone` |
| `timestamp_position` | `CharField(8, blank)` (default and database default `""`) | Which edge of its interval a standard CSV/Excel timestamp marked: `"start"` or `"end"` (§4.1.3). Also set on failed-attempt logs. `""` for daily profiles, SDAT-CH, ZEV transfer imports and logs from before the setting, which read timestamps as the start. Migration `0016_importlog_timestamp_position` |
| `created_at` | `DateTimeField` (auto) | Import timestamp |

Ordering: `["-created_at", "id"]` (matches `metering/models.py:ImportLog.Meta.ordering`).

The new SDAT-CH fields (`result_status`, `result_counts`, `issues`,
`reading_changes`, `source_delivery`) are exposed by the import-log
serializer (`fields = "__all__"`, so no serializer change was needed) and
typed in `frontend/src/types/api.ts` as `ImportLog.result_status?:
'' | SdatResultStatus`, `result_counts?: SdatResultCounts`,
`issues?: SdatIssue[]`, `reading_changes?: SdatReadingChange[]` and
`source_delivery?: SdatDelivery`. Migration
`0010_importlog_issues_importlog_reading_changes_and_more` (after `0009`)
adds them together with the `MeterReading` provenance fields
(`source_delivery_id`, `business_reason`, `condition`, `source_product`,
`source_unit`, `source_meter_id`) and the `QuarantinedReading` provenance
fields (`source_delivery_id`, `source_product`, `source_unit`,
`source_meter_id`).

**ZEV assignment:** CSV import and preview require `zev_id`. `log.zev` is
the validated target at creation (not inferred). `backend/metering/views.py:
_resolve_import_target_zev` rejects missing (400), malformed UUID (400),
unknown ZEV (404), foreign-owned ZEV (403, non-admin), or writes to a disabled
ZEV (400, non-admin) before parsing. Admins may import into disabled ZEVs;
owners retain read-only CSV preview access.
The resolver returns the ZEV object even on 403 so denied preview/upload
audits keep `target`/`target_id`/`zev` attribution with a DENIED status.
Cross-ZEV meters are per-row "not found or not accessible" errors.

---

## 4. Import pipeline

### 4.1 CSV / Excel importer

[Approved estimates and the repeated hour](2026-12-supply-demand-local.md#missing-readings)
extend preview and commit. `estimate_ref` requires explicit directions, 15-minute starts
and empty in-service slots. The wizard clears the reference on file or source replacement
and layout changes. Whitespace alone blocks preview. A consumed confirmation for the
same uploader, ZEV, file and settings returns the original import before checking slot
occupancy. Overwriting an estimate with a measurement changes provenance even when
the energy and interval match. An identical merged group keeps its original batch.
Preview reports `autumn_hour_once` for eligible standard files.
`autumn_hour` selects `missing` (default) or `merged` per file. Reconfirm after a change.
The manager's Data Quality panel downloads in-service gaps for both directions from
GET `/api/v1/metering/readings/missing-slots-csv/` with `zev_id`, `date_from` and `date_to`.
Accept `text/csv`. Spool the result and refuse a download beyond `IMPORT_MAX_ROWS`
(default 200,000) with `missing_slots_limit` so a partial file cannot look complete.

**Supported file types:** `.csv` (stdlib `csv`), `.xlsx` (`openpyxl`). Legacy `.xls`
is rejected with an explicit error asking for `.xlsx` or CSV.

**Format profiles:**

| Profile | Row layout | Required columns |
|---|---|---|
| `standard` | One reading per row | `meter_id`, `timestamp`, `energy_kwh`, optional `direction` |
| `daily_15min` | One day per row with a configurable number of interval values | `meter_id`, `timestamp` (date), columns starting at `energy_start` position, optional `direction` |

**Configuration parameters:**

| Parameter | Default | Description |
|---|---|---|
| `column_map` | `{}` | Overrides for column name/index mapping; keys sent as `col_{name}` form fields |
| `has_header` | `true` | Whether file has a header row |
| `delimiter` | `,` | Column separator for CSV |
| `format_profile` | `standard` | `standard` or `daily_15min` |
| `timestamp_format` | auto-detect | Python `strftime` format string |
| `timestamp_timezone` | `Europe/Zurich` | Zone for offset-less timestamps and daily-profile dates: `Europe/Zurich` or `UTC`; anything else is a 400 |
| `timestamp_position` | `start` | For `standard`, whether timestamps mark the `start` or the `end` of their interval (§4.1.3). Blank means `start`; anything else is a 400. Ignored by `daily_15min` |
| `interval_minutes` | `15` | For `daily_15min`, intervals of `15`, `30`, `60`, and `1440` minutes store `15min`, `30min`, `hourly`, and `daily` respectively |
| `standard_interval_minutes` | omitted | For `standard`, check an explicit `15`, `30` or `60` against the file instead of requiring automatic detection |
| `values_count` | `96` | Number of interval columns per row in `daily_15min` profile |
| `overwrite_existing` | `false` | Replace existing readings vs skip duplicates |

**Default column map:**

```python
{
    "meter_id": "meter_id",
    "timestamp": "timestamp",
    "energy_kwh": "energy_kwh",
    "direction": "direction",
    "energy_start": "4",       # column index for daily_15min profile
}
```

**Column resolution:** columns are resolved by name first; if the reference is
a numeric string, it is used as a zero-based column index.  Out-of-range
indices raise a column error that terminates the import with all rows skipped.
A whitespace-only required reference produces a file-level missing-mapping
error (§5.6).
For the optional `direction` reference, a blank value or a missing default
column (`"direction"`) falls back to meter-type inference. An explicit
nonblank reference to a different column must resolve. Otherwise the import
reports a column error, since falling back could assign the wrong direction.
Internally a reference resolves to a column *position*, so named columns and the
positional `daily_15min` interval slots are read the same way.

**Parsing semantics:**

| Aspect | Behaviour |
|---|---|
| Format profile | `standard` or `daily_15min`. An invalid profile skips column resolution and reports a file-level error (§5.6). An invalid `timestamp_format` produces a separate error |
| Encoding | UTF-8, BOM tolerated (`utf-8-sig`). Anything else is rejected with a 400 asking for a UTF-8 re-export |
| Delimiter | Exactly one character. `\t` may be written as the two-character escape, since the UI field is free text. Multi-character delimiters are rejected with a 400 |
| Blank lines | CSV blank lines are skipped and do **not** consume a row number |
| Excel blank rows | Trailing all-empty rows are dropped; mid-file blank rows are kept and reported as rows with a missing `meter_id` |
| Excel sheet | The first sheet is read, regardless of which sheet was active when the workbook was saved |
| Ragged rows | Short rows are padded for positional access. Fall-back CSV records must supply their own interval fields (§4.1.1). Excel uses the columns of the worksheet. |
| Direction cells | The mapped `direction` column accepts the literals `in`/`out` (case-insensitive) and OBIS identifiers of the form `[A-B:]C.D.E[*F]` — e.g. `1-1:1.29.0*255`, `1.29.0`, `1-0:2.29.0`. The C group decides the flow for active energy: `1` → `in` (grid import), `2` → `out` (feed-in). Any other C group (reactive energy `3`/`4` included) is rejected rather than guessed. For active energy, reject D groups 6 (maximum), 7 (instantaneous) and 8 (register) as unsupported quantities. An empty cell falls back to meter-type inference. The column applies to both format profiles |
| Missing values | An absent cell reports "Missing …"; a whitespace-only cell reports "Empty …" |
| Numbers | Comma decimal separators are accepted. Non-finite values (`nan`, `inf`) are rejected. Unparseable numbers report `Invalid numeric value '<input>'` rather than leaking `decimal` conversion codes. Magnitudes above `99999999.9999` kWh (the `DecimalField(max_digits=12, decimal_places=4)` bound) are rejected with an actionable error in both preview and import, so no `DataError` can escape the import transaction on PostgreSQL |
| Timestamps | `timestamp_format` (a `strptime` string) wins if supplied; otherwise ISO-8601 is parsed first, falling back to a lenient parser. A parsed offset is converted to UTC (`astimezone`), never discarded. An offset-less value — text or a native Excel datetime cell — is a wall-clock time in `timestamp_timezone` (default Europe/Zurich), with the DST rules of §4.1.1. For `daily_15min`, non-ISO dates are parsed day-first to suit European exports |
| Daily row interpretation | Daily rows are interpreted by the shared `_interpret_daily_row` helper, which returns a `DailyRow` (fitted slots, source directions, error), so preview and import use the same UTC timestamp, direction and absolute kWh for each fitted slot. Blanks keep their interval positions. After validating the date, check the column count, numeric cells from left to right, presence of at least one value, civil-day length and direction. A slot timestamp past the supported range reports the same out-of-range date error. A rejected row yields no slots and counts as one skip on import |
| Daily duplicates / gap-fill | Skip mode fills missing slots and reports one duplicate error on upload when every slot exists. Preview flags existing slots and uses same-day hints (§4.3). Overwrite writes new or changed slots. An unchanged row is skipped while `existing_data` remains set |
| Standard duplicates | Preview and import use `_interpret_standard_row` to validate timestamps, energy and direction. Both cache the interpreted rows for known meters in file order before determining the interval. A matching row sets `existing_data`, and in skip mode it increments `summary.rows_skipped_existing` without blocking import when the interval agrees (§4.3) |

Unreadable files (wrong format, bad encoding, invalid delimiter) return **400**
before any `ImportLog` row is created, so a failed read leaves no orphan log.

**Direction inference logic:**

```python
def _directed_source(meter_type, energy, explicit_direction=None):
    if explicit_direction in {"in", "out"}:
        return explicit_direction, energy
    if meter_type == "production":
        return "out", energy
    if meter_type == "bidirectional":
        return ("in" if energy >= 0 else "out"), energy
    return "in", energy       # consumption default
```

An explicit direction overrides sign inference on a bidirectional meter. It is resolved
once per row by `_row_direction(row, resolved_cols)`, which reads the mapped
`direction` column and hands the cell to `_parse_direction_token`; both format
profiles use the same pair, so all slots in a daily row share the row's
direction. Without it, sign-based inference sends every positive value of a
bidirectional meter to `in` — so a VNB profile export that ships grid import
(`1.29.0`) and feed-in (`2.29.0`) as two positive-valued files for the *same*
metering point collides on `(metering_point, timestamp, direction)`: the
second file is skipped wholesale in skip mode, and in overwrite mode replaces
the first file's readings. Mapping the OBIS column as `direction` is the
supported way to import such a pair.

For known meters, both profiles validate the mapped direction against the
billing meter types before accepting a row. Only consumption and bidirectional
meters accept `in`. Only production and bidirectional meters accept `out`.
Check for zero before rounding to four decimal places. If the direction
conflicts and any source value is nonzero, preview and upload report one
`{row, meter_id, error}` pointing to the direction column mapping and meter
type. Reject the entire row, including every daily slot. Skip conflicting
rows with only zero values without an error.
Both cases count as one `rows_skipped` on upload, supply no standard interval
evidence and never create, overwrite or count duplicate slots. Matching
zeros remain readings. A nonzero mismatch blocks the whole file.

**CSV change evidence and invoice flags.** `reading_changes` uses the SDAT
shape with `promoted: false` and an empty `source_document_id`. Creates are
`availability`. Energy or resolution changes are `value`. CSV and SDAT
overwrites include `old_resolution` and `new_resolution` when they differ.
Unchanged readings keep their source and batch. Evidence retains up to
`READING_CHANGE_CAP` (10,000) entries and sets `reading_changes_truncated`
in `result_counts` when capped. The importer flags affected invoices in the same
transaction, using all changed slots (invoice lifecycle spec §4.6).
`rows_overwritten` counts committed changes, including repeated ones. Standard
no-ops and daily rows with no changed slots increment `rows_skipped`.
Overwriting an SDAT slot transfers it to CSV and clears SDAT provenance.
Subsequent SDAT deliveries cannot replace that slot.

An unparseable direction produces one row error and blocks the whole file. Standard rows
report it from `_interpret_standard_row` after the timestamp and energy
checks; daily rows report it after the interval-value checks, so both profiles
surface the same single error per row.

**Source quantities and confirmation**

Use `_prepare_csv` for both endpoints. Map one value column in standard files
or one homogeneous block of interval cells per daily row. Import independent
columns separately. Let `source_unit` set a file default and `series_units`
override it by the opaque `key` returned in `series` (up to 1,000 streams).
Each entry includes `meter_id`, source `direction` (null for signed streams),
chosen `unit` and `header_unit`. A signed stream stays together across sign changes.
The initial detection `unit_hint` and preview evidence can be `kw`, `kwh`,
`conflict`, `unsupported` or null. Check mapped headings, including extended
autumn slots, and recognized unit columns throughout the file. Exclude trailing
totals. For headed files check `unit`, `units`, `Einheit`, `unité`, `unità` and
`MeasureUnit` case-insensitively. For headerless files check all unmapped
columns outside the selected value block for standalone unit symbols, such as
`KWH` alongside OBIS, or a compound unit such as `CHF/kWh`. A match anywhere
makes the column evidence for every row with readings. A headed column consisting entirely of apartment identifiers such as
`Apt 3` or `Whg 2.1` is metadata. Otherwise a blank cell gives `unit_missing`
with the first affected row. Unknown or conflicting evidence blocks confirmation.

| Source evidence | Result |
|---|---|
| No unit label | Require an explicit choice. Never infer a unit from magnitude, provider or direction. |
| kW, kWh, spaced or multiplied watt-hours, camel-case suffixes | Suggest the unit. kW still requires the user to confirm interval averages. |
| kWh/15min, kWh/30min or kWh/60min | Accept only for the matching interval, including inferred standard intervals. |
| CHF/kWh, kW/min, unsupported units, reactive energy, registers, instantaneous power or maximum demand | Refuse with `unit_unsupported`. A supported row label cannot override this result. Check the value headings, the mapped direction and any separate column named `OBIS`. |
| Mixed units within a value block or stream, or a selection contradicting the source | Refuse with `unit_conflict`. |
| Off-peak or Spitze with kWh, French meter descriptions, W1 or var1 | Accept tariff labels and numbered columns. Reject unknown clock annotations. |

Parse finite signed decimals, accepting decimal commas. Resolve direction and
zero placeholders before rounding. Keep `interval_kwh` magnitudes unchanged.
For `average_kw`, require an explicit interval (15, 30 or 60 minutes) and
multiply each present magnitude by minutes / 60, including the last. Gaps add
no duration. Standard timestamps default to interval starts (§4.1.3). Daily totals accept
only kWh. Round once to four decimals (ties to even), then enforce the stored kWh bound.
SDAT-CH and supplementary imports retain their own unit rules.

A clean preview includes up to three `samples` (row, meter ID, UTC timestamp, destination
direction, source decimal, unit, energy in kWh) and decimal strings per `in`
and `out` for `total_kwh` (file sum) and `change_kwh` (net change after skips
or overwrites). Prefer nonzero readings from different meters and directions.
Omit aggregates and samples for blocked previews. Set `check_profile_width` when
unlabelled daily kW slots cover less than their civil day. Allow partial profiles.
Simulate repeated keys in file order. Issue a [timestamped
Django signature](https://docs.djangoproject.com/en/6.0/topics/signing/) only
for nonempty files without errors or missing meters. Bind a random UUID to
the SHA-256 digest of the bytes, filename, actor, ZEV and parsed settings,
and to the planned slot keys, meter types, converted values, resolutions and
prior energy, resolution and batch. The token expires after 30 minutes.

On upload, parse the file and resolve the mapping before taking the ZEV
billing and meter locks. Under those locks rebuild the database-dependent
plan. Compute daily existing-data hints only for displayed preview rows. Store
each consumed UUID as a `CsvConfirmation` primary key with an indexed
`consumed_at` timestamp and nullable one-to-one `log` reference. Deleting a
log clears the reference and subsequent retries require a new preview.
Prune receipts older than 30 minutes on successful imports. See §5.6 for
upload responses. Store the series, resolved mapping, interval, profile and
overwrite choice in the log. Use the request fingerprint only for confirmation.
Preview and upload audits include source units and series count. Keep the
token out of audit metadata. Use `unit_empty` for empty files, `unit_required`
for missing choices, `unit_duration` for an unspecified or unsupported kW
interval and `unit_series_limit` for too many streams.

**EBL fixture gap**

[EBL's instructions, page 5](https://www.ebl.ch/hubfs/Klickanleitung%20Kundenportal%20Lastgangdatei%20Tarifrechner.pdf#page=5)
describe a quarter-hour energy export in kWh. Before adding a provider-specific
parser, obtain an anonymized workbook with original headings, unit and
direction metadata, timestamp convention, time zone and verified totals.

**Timestamp handling** (all through `TimestampReader`, §4.1.1):
- Explicit `timestamp_format` → `strptime`. A parsed offset is converted to UTC (`astimezone`); naive results are wall-clock times in `timestamp_timezone`. The format must contain `%` and capture the full calendar date: year-less formats (e.g. `%d.%m`) are rejected up front, otherwise data would silently land in 1900; day-of-year (`%Y-%j`) and week-based (`%U`/`%W`/`%V`) patterns count as month+day. The frontend `isValidTimestampFormat` mirrors this (year + (month+day | `%j` | week)). The validation probe is timezone-aware so offset-bearing formats (`%z`/`%Z`) round-trip. Unparseable timestamps report `Invalid timestamp value '<input>'` (standard) / `Invalid date value '<input>'` (daily), never dateutil internals.
- Timezone-aware timestamps → normalized to UTC.
- Naive timestamps → wall-clock time in `timestamp_timezone` (default
  Europe/Zurich; `UTC` keeps the pre-ADR-0026 behaviour).
- `daily_15min` profile → the declared calendar day wins: parse the date's
  year/month/day, anchor it at midnight in `timestamp_timezone`, then offset
  each slot by `interval_minutes × slot_index` in UTC arithmetic (an
  offset-bearing value does not shift the billing day). In Europe/Zurich the
  row is fitted to the day's real length first (§4.1.1).
  A daily total occupies the first interval cell at the declared day's start
  in either zone. Its energy column can have a total heading such as
  `Summe`. Additional populated cells in the selected interval block reject the row.

#### 4.1.1 Declared zone and daylight saving (ADR 0026)

`TimestampReader(timestamp_format, zone_name, position="start")` turns cells into instants.
`parse()` returns an aware UTC value or a naive wall clock.
`resolve(parsed, series_key)` localizes a wall clock and tracks repeated autumn
times in file order. `day_window()` returns a daily row's `DayWindow(day, start,
end)` from local midnight to local midnight in UTC. The transfer-archive
importer uses `_parse_datetime_utc` for timestamps carrying offsets.

- **Autumn hour** (02:00–02:59 on the last Sunday of October occurs twice):
  per source series (§4.1.2), in file order, the first occurrence is summer time
  and the second winter time.
- **Spring hour** (02:00–02:59 on the last Sunday of March does not exist): a
  standard row with energy `0` is skipped — counted in `rows_skipped`, one
  warning per day on the log, and `rows_skipped_dst_gap` in the preview — and a
  row with energy is a row error `Timestamp <value> does not exist in Swiss time (DST start).`
- **Daily rows** span local midnight to the next midnight. If either bound
  falls outside the supported timestamp range, both preview and import
  report a row error; so does a slot timestamp beyond that range. With Swiss
  quarter-hour data, a day has 92, 96 or 100 slots. Half-hour days have 46, 48 or 50. A fixed spring clock grid
  reserves the missing 02:00 hour for blank or zero values, even when the
  last reading is blank. Unlabelled rows trim surplus trailing blanks first
  and drop a remaining blank or zero 02:00 hour. A full autumn day requires 100 quarter-hour, 50 half-hour or 25 hourly
  columns. Automatic extension requires clock headings in chronological
  order. Unlabelled profiles use the configured count. Individual cells may
  stay blank. `UTC` rows skip civil-day fitting. Neither zone admits a populated slot beyond the declared day.

See §6.1 of the [Swiss civil time spec](2026-09-swiss-civil-time.md) for import details.

#### 4.1.2 Standard reading intervals

Preview and upload check the full file, including stored duplicates. Upload
rechecks under the import locks. Resolve timestamps in file order (§4.1.1).
Group valid, accessible readings by meter and direction. A bidirectional
meter's readings without an explicit direction form **one signed series**,
even when the sign changes during the repeated hour. Exclude spring-gap
skips and row errors. Sort distinct UTC instants within each series for
the spacing check only.

| Evidence | Decision |
|---|---|
| No valid series | No interval or writes. Report row errors, missing meters and DST skips as applicable. |
| Shortest step other than 15, 30 or 60 minutes, or longer steps that are not whole multiples | Reject with `standard_interval_unsupported`. Daily totals use the daily layout. |
| Series disagree or contradict a selection | Reject with `standard_interval_mixed` in automatic mode or `standard_interval_conflict` for a selection. |
| Any series has just one distinct instant or a gap (a step longer than its shortest), except the exact autumn pattern below | Require a selection (`standard_interval_required`). Leave missing readings absent. |
| Regular series agree | Use their common interval. |

For standard files, omitted or blank `standard_interval_minutes` selects
automatic detection. Accept 15, 30 or 60 after trimming whitespace, otherwise
return HTTP 400 before creating a log. Ignore the legacy daily setting
`interval_minutes` for this decision. Older clients send 15 even for hourly
files. Daily imports ignore `standard_interval_minutes`.

For both layouts, check half-open intervals by **destination** meter and direction
after splitting signed readings and converting end labels to UTC starts. Reject
overlap at different starts (`standard_interval_collision`), even across midnight
or when signed and explicit streams converge. Adjacent intervals are valid.
Daily totals end at the next midnight in their source zone (UTC or Swiss time).
Apply the selected skip or overwrite policy at an exact start. Daily checks use
the planned changes and compare them to all retained neighbouring readings.

For Standard, reject unrepresentable Swiss days (`standard_interval_date`).
A different interval on an affected day requires an exact incoming key for
each conflicting reading (`standard_interval_unmatched`), explicit selection
and overwrite (`standard_interval_overlap`). Never delete unmatched slots.
In automatic mode, preview warns if a destination's latest stored reading uses
another interval. This comparison does not block a change between days.

Interval refusals are file errors with `row: null`, `code`, English `error`,
`meter_id`, direction when known and the Swiss day for storage conflicts.
An upload of a file with interval errors and no token returns HTTP 201 with the log, all rows skipped, the file and
row errors, and no reading changes or invoice impacts.

#### 4.1.3 Timestamps at the interval end

`MeterReading.timestamp` is always the interval start. With
`timestamp_position=end`, each label is resolved by the rules of §4.1.1. After
§4.1.2 has determined the interval, `_prepare_standard_rows` subtracts it in
UTC. Stored-interval checks, duplicates, overwrite, `reading_changes`, invoice
flags and the preview all use the start. Without a valid interval, nothing can
be placed or written. SDAT-CH is unaffected.

- **Clock changes.** Labels must show the Swiss clock time at which the interval
  ends: `03:00` for the last one before the spring change, the second `02:00` for
  the last of the first autumn hour. All 92 or 100 quarter-hours stay distinct.
  Start label plus interval (spring `02:00`, first autumn `03:00`) is not
  supported on these days. In spring a zero reading is skipped with a warning and a nonzero reading is an error. In autumn both
  `03:00` rows mean 03:00 CET, so the second is a duplicate, or replaces the
  first with overwrite.
- **Autumn hour listed once.** Some sources merge both passes into one row per
  label. Look for the four summer-time labels followed by 03:00 and no repeated
  pass within the same source series. Check before routing a signed meter by sign
  or shifting end labels. This exact gap alone needs no manual interval selection.
  With end labels, `missing` leaves starts at 02:45 CEST and at 02:00, 02:15 and
  02:30 CET absent. Only explicit `merged` splits the four values and marks
  both passes as estimates. See [the allocation rules](2026-12-supply-demand-local.md#repeated-autumn-hour-listed-once).
- **`24:00`** ends the named day. `TimestampReader.parse` and the format
  detection normalize the clock after a date, including compact ISO `T2400`,
  to midnight of the next day. Minutes, seconds and fractions must be zero.
  The date and UTC offset are parsed unchanged. With `start` the row error
  has code `timestamp_requires_end` and a translated message in the wizard and protocol.

**Wrong choice.** openZEV never changes the position. With `start`, the preview
returns `suggested_timestamp_position: "end"` if every series would cover whole
days as ends, for example from 00:15 to 00:00. Each series must contain every
distinct UTC instant at the resolved spacing between those boundaries.
An offset on a resolved label suppresses the hint. The hint does not block the import.

The daily profile needs no setting. Values map by position within the civil
day, and `_matches_clock_sequence` accepts headings from `00:00` to `23:45` and
from `00:15` to `00:00` or `24:00`.

**Write modes:**

| Mode | Behavior | DB operation |
|---|---|---|
| Default (skip) | Skip if `(metering_point, timestamp, direction)` already exists | `bulk_create` of the new keys inside `transaction.atomic()`. Standard: up to 1,000 per metering point and direction; daily: one per row |
| Overwrite | Update energy and the validated resolution in place, including resolution-only corrections. | `select_for_update().get_or_create()` and `save(update_fields=...)` |

Standard readings use the validated interval for both creation and overwrite.
Daily profiles use the declared interval. To repair historical hourly data
stored as `15min`, verify the original measurement interval and re-import
the original file with the same mapping and time zone, overwrite enabled
and `standard_interval_minutes=60` (standard) or `interval_minutes=60` (daily).
This updates matching slots and flags affected invoices. No backfill runs.
An export missing three out of every four quarter-hours can look hourly.

Daily preview and skip-mode import fetch existing reading keys in one range
query per contiguous block of file days. Both track slots earlier in the
file. Standard preview and skip-mode import fetch existing keys with
exact-timestamp `__in` queries in chunks of 500, per metering point and
direction. A repeated key stores its
first row. Upload uses the current meter type.

A late collision invalidates the preview. Roll back all writes for the file,
including reading changes and invoice flags. Require a new preview.
Overwrites appear in `warnings` as `"Overwrote N existing readings."`.

**Meter visibility:** meters are scoped to role **and** the validated
target ZEV (`_meter_queryset_for_user(user, zev)`): `admin` → all meters in the
ZEV; an account that manages it (`zev.access.can_manage`) → that ZEV (403
otherwise); a participant → no import access. An unknown or out-of-scope meter prevents confirmation of the entire file. CSV uses canonical primary `meter_id` values; the secondary SDAT alias is not a CSV lookup key.

### 4.2 SDAT-CH (ebIX XML) importer

VSE adopted SDAT-CH 2026 on 3 December 2026. The exchange dates come
from *Grundlagen* §1.5 and *Anhang 4* §4 (pp. 10–12). Both profiles remain
available for manual imports, including historical readings and corrections.

| Edition | E66 schema | Root in `http://www.strom.ch` | Exchange dates |
|---|---|---|---|
| SDAT-CH 2025 | `ValidatedMeteredData_1p6.xsd` | `ValidatedMeteredData_16` | 24 March 2026 through 12 April 2027 |
| SDAT-CH 2026 | `ValidatedMeteredData_2p0.xsd` | `ValidatedMeteredData` | From 13 April 2027 |

**Checks for both editions**

- Both use `HeaderVersion=1.0`, `VersionID=2007B` and the same reading paths.
  The namespace prefix is arbitrary. Require an explicit 15/MIN resolution.
  For reactive quadrants the XSDs accept `8716867000139`/`8716867000146`
  and reject the process diagrams' `8716867000039`/`8716867000046`.
- openZEV accepts electricity (sector `23`) and the 1p6 sender roles
  `MDR`, `ASP`, `DEC`. The 2p0 XSD admits additional senders.
  The customer process still shows `MDR` and retains the sender's EIC
  through the national platform (2026 processes §§1.2.2, 1.4.4).
- Require 1–35 characters after trimming each instance and block `DocumentID`,
  including excluded blocks. Preserve case and underscores as in the examples.
  This importer limit follows Grundlagen §4.8 and Annex 3 §3.20, even though
  §3.20 gives the XSD precedence and the 2p0 common ID type has no length facet.
- Historical 1p6 files with blank IDs, sector `27` (gas) or a DTD now
  reject the whole delivery. The same XML hardening applies to both (§4.4).

**2p0 differences.** The new common types and code lists require a separate
schema bundle. UTC timestamps now use a string pattern, so calendar errors
can reach semantic validation. `Feature` now has empty content. Its presence
still disqualifies an active observation from billing (§4.2 step 12).

Only E66 is accepted:
`AggregatedMeteredData` (E31), `ImbalanceData` and any other root are
rejected with a named error, never silently imported.

The following profile governs both the manual importer and the readings consumer of
[automatic reception](2026-12-sdat-reception.md). `prepare_sdatch` validates and plans
without writing. Its commit runs under the existing billing locks. The reception consumer
also checks the sealed manifest, authority and current local point mappings. Its protocol
uses the local delivery UUID, derived block IDs and a generated filename. The manual
endpoint keeps the sender's original identifiers. The identity row below describes
manual import. The inbox can also use a manager-confirmed mapping for that delivery alone.

**Supported readings profile**

| Aspect | Supported (writes billing data) | Held / rejected outcome |
|---|---|---|
| Message/root | E66 1p6 or 2p0 with the exact root and namespace above, XSD-valid | Other roots → `unsupported_root`; other `ValidatedMeteredData_*` versions → `unsupported_schema_version`; schema-invalid → `schema_invalid` |
| Header | `DocumentType` E66; `Status` 9 original / 5 replacement; `Creation` with explicit zone; reason `E88`/`C38` | Other types → `unsupported_document_type`; `Status` 1 → `cancellation_rejected`, other `Status` values → `unsupported_status`; missing/invalid `Creation` → `missing_creation`/`invalid_creation`; missing reason → `missing_reason`; other reasons (incl. `C40`, `C23`) → `unsupported_reason`; missing header structure → `invalid_header` |
| Sender and sector | MDR, ASP or DEC and electricity (`23`) | `invalid_header` with `element` and either `unsupported_sender_role` or `unsupported_sector` as `detail_code` |
| Instance and block IDs | 1–35 characters after trimming | `invalid_document_id` with `element` and `xml_line` |
| Product/unit | Active energy `8716867000030` in `KWH` | Other unit → `unsupported_unit` (rejects file); reactive `…047` → `reactive_excluded` skip; LEG `…123/…124` → `leg_excluded` skip; unknown product → `unknown_product` |
| Direction | `ConsumptionMeteringPoint` → IN, `ProductionMeteringPoint` → OUT | `ExchangeMeteringPoint` → `exchange_excluded` skip |
| Interval | 15/MIN, UTC-aligned, whole slot count, complete positions `1..n` | Missing/unaligned Interval or Resolution → `missing_interval`/`invalid_interval`/`unaligned_interval`/`missing_resolution`; missing/duplicate/conflicting/out-of-range positions → `missing_position`/`duplicate_position`/`conflicting_position`/`invalid_position` (rejects file) |
| Quality | E88 + absent/`56` → billable (`condition` retained); C38 or `21` → held quarantine | Held rows never enter billing; promotion of predecessors counts as `promoted` |
| Identity | `VSENationalID` resolves via `zev.models.resolve_metering_point` | Unknown → `unknown_meter`; multi-point → `ambiguous_meter` (both reject file) |
| Overlap | SDAT-only slots | CSV/manual overlap → `source_conflict` (rejects file, existing data kept) |
| Freshness | Newer `Creation` (replace) / skip-existing (original) | Stale skip; equal-`Creation` value conflict → `equal_creation_conflict` (rejects file) |
| Observation detail | Well-formed volumes with known `Condition` (absent/`56`/`21`) | Bad volume → `invalid_volume`; unknown `Condition` → `unknown_condition`; block without meter → `missing_meter_point` (all reject file) |
| File/delivery envelope | Well-formed non-empty delivery within size caps | Oversize → `file_too_large`/`decompressed_too_large`; bad gzip → `gzip_error`; malformed XML → `malformed_xml`; no blocks → `empty_delivery`; unexpected failure → `internal_error` (all reject with zero observation writes) |
| Diagnostic truncation | `too_many_issues` reports omitted details | Truncation does not independently reject a file; `result_status` remains authoritative |
| Replay outcome | Changed data commits | Fully superseded/duplicate deliveries commit nothing and report info `stale_superseded`/`duplicate_delivery` |

**XSD-gate precedence.** Except for the Status-1 pre-check in step 3, the
schema gate runs before the header and per-block semantic checks, so a value
the selected XSD already constrains is reported as `schema_invalid` rather than by
the specific code named above:
`Resolution` is fixed at `15`/`MIN` (so `unsupported_resolution` is a
defensive handler, unreachable for schema-valid input), `Condition` is
restricted to `21`/`56` (so `unknown_condition` is likewise defensive),
`Creation` must carry an explicit zone, and offset-less `Interval` timestamps
are schema-invalid (so `naive_timestamp` is defensive). Tests pin this
(`test_derived_hourly_resolution_is_rejected`,
`test_derived_bad_condition_is_schema_rejected` assert `schema_invalid`). The
named codes remain a catalogue and would guard a future schema change.
`missing_interval` and `missing_resolution` stay reachable because those
elements are optional in the schema.
Missing required IDs fail with `schema_invalid` in both editions. The 1p6
XSD also checks the raw 35-character maximum before trimming, so overlong
1p6 IDs fail there. The 2p0 importer checks length after trimming.
Required header structure, reason and Creation and fixed document type/status
also normally fail at the schema gate (`schema_invalid`), before
`invalid_header`, `missing_reason`, `missing_creation`,
`unsupported_document_type` or `unsupported_status`. A malformed Creation can pass the 2p0
string pattern and still fail with `invalid_creation`. The deliberate pre-schema cancellation
check remains a named `cancellation_rejected` outcome.

**Cancellation policy (#956).** The manual E66 E88/C38 importer rejects
`InstanceDocument/Status=1` before schema validation, including deliveries
without `MeteringData`. It returns HTTP 201 with a persisted import log:
`result_status=rejected`, issue `cancellation_rejected`, zero imported and
overwritten rows, and empty `reading_changes`.

Existing billable and held readings, invoice documents and review state stay
unchanged. No billing period is blocked and rejected `Creation` timestamps
cannot supersede later valid imports. Corrections use `Status=5`, new message
IDs and a newer `Creation`; originals (`9`) retain skip-existing behavior.

Both pinned E66 core schemas restrict `InstanceDocument/Status` to
`9` and `5` (inline in 1p6, named type `rsm:Status` in 2p0).
*Messdatenaustauschprozesse* (2025 §1.2, 2026 §1.2.5) specifies
new replacement messages for corrections. *Anhang 2* §2(1) directs metering
errors to updates and limits cancellation rules to switching processes.
Its §4.2 cancellation target `ReferenceToOriginalDocumentID` is absent
from E66. The optional `ReferenceToRequestingDocumentID` refers to a request.

The generic E66 diagram in *Anhang 3* (Abbildung 8) includes `1`.
Process §1.4.4 (Abbildung 7) illustrates `5` and `9`. The two E66 XSDs
determine which codes validate.

A future cancellation extension requires a documented partner profile and
sample, a schema admitting it, defined target/scope and ordering rules, and
an agreed invoice response. No such profile is currently established;
[LEG settlement](2026-06-leg-billing-model.md#43-settlement-data-new) remains
separate, blocked design work.

Sources checked on 22 October 2026 (2025 edition) and 23 December 2026
(2026 edition). VSE reuses the media URLs. Match the SHA-256 before use.

| Source / edition | Exact evidence | SHA-256 |
|---|---|---|
| [Grundlagen und Definitionen, 2026](https://www.strom.ch/de/media/13633/download) | §1.5, §4.8, §4.10 | `46cc0a1e9633e7c74511d2a5fb5a053929813b62596adf3c5680aa97d6f116b7` |
| [Messdatenaustauschprozesse, 2026](https://www.strom.ch/de/media/13628/download) | §1.2.4–5, §1.4.4 / Abbildung 7 | `77a305f558f58030f7e0106b15e0605bbac18e4b776f91c12bf20c0fefa90257` |
| [Anhang 3, 2026](https://www.strom.ch/de/media/13636/download) | §3.9, §3.20 | `013a9755d05abb9b7b9909f0a5d197a8f39fb54d6684de28e2b42ee20d9fa211` |
| [Anhang 4, 2026](https://www.strom.ch/de/media/13631/download) | §3.1, §4, §5 | `a81c6f66714da536e17c383e9eb42898d413b77f54b099901548901d5cbbe93f` |
| [Beispieldateien, SDAT-CH 2026 archive](https://www.strom.ch/de/media/13704/download) | E66 2p0 and §1.4.4 | `e85527f6fbb22767ec424d4c3ea330d9a5bcbf2f789a18c16c25668c9f3c29b0` |
| [Grundlagen und Definitionen, 2025 / 4 December 2025](https://www.strom.ch/system/files/media/documents/20251204-be-standardisierter-datenaustausch-ch-grundlagen-und-definitionen.pdf) | §1.5(1), §4.4(1) | `88beaac3f5174c0d01d53ee8fa283f3db035f876712f0115d21e917a706e8f7e` |
| [Messdatenaustauschprozesse, 2025 V2 / 1 November 2025](https://www.strom.ch/system/files/media/documents/20251204-be-standardisierter-datenaustausch-ch-messdatenaustauschprozesse.pdf) | §1.2(1)–(2), §1.4.4 / Abbildung 7 | `8e25fdda790610ab0131a3dad232413f11800a71469df204380fb2ec98d06035` |
| [Anhang 2, July 2010 edition](https://www.strom.ch/sites/default/files/media/documents/20181024-be-standardisierter-datenaustausch-ch-anhang2-annullierung-prozessabbruch.pdf) | §2(1), §4.1–§4.2 | `ecf7a61bc583e5758de1d763147aa41ddcd5b52ad6f334ac5425cb082c0f477a` |
| [Anhang 3, 2025 / 4 December 2025](https://www.strom.ch/system/files/media/documents/20251204-be-standardisierter-datenaustausch-ch-anhang3-core-components.pdf) | §3.1, Abbildung 8, §5.10 (generic definitions) | `c6aa6ce970b4cc9150340069fd673a6f812413c240aab17659a467df969782ea` |
| [Anhang 4, 2025 / 4 December 2025](https://www.strom.ch/system/files/media/documents/20251204-be-standardisierter-datenaustausch-ch-anhang4-xml-schemas.pdf) | §4, validity of E66 1p6 | `14e9f8a395d14ed5b533c050c959de15d1bc24b206bdef220c610946d26d8179` |
| Beispieldateien, SDAT-CH 2025 (historical archive, download replaced) | `ValidatedMeteredData_1p6.xsd` and its core type above | `7d715163f1ab7cb2f0e0e5d9d3b8ddb9dc6a4a7786edda459b70eb4492019a3f` |

**Customer examples (§1.4.4).** Import into separate equivalent ZEVs because
the IDs and Creation match. Only the root and schema hint differ. Both yield
384 observations, 190 billable (188 measured, 2 estimated), 2 temporary held
(400 kWh), 192 reactive excluded and zero overwrites. Billable totals are
14,060.102 kWh IN and 33,060.302 kWh OUT. The [acceptance tests](../../backend/metering/test_import_sdatch_strict.py)
pin both example hashes and reconstruct 2p0 in memory from the 1p6 fixture.

**Required parameter:** `zev_id` (explicit ZEV selection in request body).

**File handling:** `.xml` and `.xml.gz` (gunzip, decompressed cap
`MAX_SDAT_DECOMPRESSED_BYTES` 100 MB). Size cap `MAX_SDAT_BYTES` (50 MB)
applies to the upload, including compressed bytes. Reads stop at the cap plus
one byte, even when the file has no size hint.

**Parsing logic** (`backend/metering/importers/sdatch_importer.py`):

Strict support policy — only this profile writes billing data; anything else
is a named rejection before any observation write:

1. Parse XML via `lxml.etree` (hardened parser: no entities/DTD/network).
   Malformed XML → rejected log, `malformed_xml`.
2. Match the exact root QName from the edition table. Wrong namespace,
   E31 aggregates, imbalance data and unrelated roots → `unsupported_root`.
   Unknown `ValidatedMeteredData_*` versions → `unsupported_schema_version`.
   Ignore the filename, `xsi:schemaLocation`, header version and dates for
   selection. The filename suffix only selects gzip decompression.
3. Reject `Status=1` as `cancellation_rejected` before validation. Use
   only the selected [offline bundle](../../backend/metering/importers/sdat_xsd/README.md).
   Decode local file URIs for lookup within that edition and map the three exact
   eCH URLs locally for 2p0. Never fetch or try another schema. Compile both
   editions when the module is imported, before the server starts any thread:
   lxml's document loader is process-wide, so other threads can break a
   compilation. Log a failed preload and retry it on that edition's next
   import. Cache only successful compilations and isolate validation
   diagnostics per delivery.
   Return `validation_unavailable` on infrastructure failures and
   `schema_invalid` for invalid instances.
4. Header: `DocumentType` must be exactly E66 (`unsupported_document_type`
   otherwise); `Status` `5` means replace (upsert), `9` means original
   (skip-existing), anything else is rejected. `Creation` is mandatory and
   must carry an explicit zone — a missing or offset-less `Creation` rejects
   the file (`missing_creation`/`invalid_creation`); it is
   never defaulted to now. `BusinessReasonType` must be `E88` (billing) or
   `C38` (information). Every other schema-valid reason is a named
   unsupported profile (`unsupported_reason`): `C40` LEG settlement, `C23`
   queries, `E44`/`E89`/`E0D`/`C12`/`C37`/`C87`/`C89` — E66 root alone never
   implies support.
5. Check each block ID before classifying exchange points and reactive/LEG
   products. Report these as exclusions even if they omit optional billing
   interval/resolution fields.
   Supported blocks must lie entirely within the header's non-empty UTC
   `ReportPeriod` (`invalid_report_period` / `outside_report_period`).
   Per supported `MeteringData` block: `Interval` (`StartDateTime`/`EndDateTime`, UTC
   `…Z`) must exist, be aligned to the 15-minute grid and span a whole
   number of 15-minute slots (`missing_interval`/`invalid_interval`/
   `unaligned_interval` otherwise). `Resolution` must be exactly `15`/`MIN`
   (`missing_resolution`/`unsupported_resolution`). Both schemas fix the
   value and unit when present.
6. Metering point: `ConsumptionMeteringPoint` → `in`,
   `ProductionMeteringPoint` → `out` (direction lives in the element name,
   never in a tag). The observed `VSENationalID` resolves through the
   shared `zev.models.resolve_metering_point` rule at commit time under point
   row locks: unknown identities reject the whole file
   (`unknown_meter`); an identity matching several points raises instead of
   letting dictionary overwrite order choose one (`ambiguous_meter`).
   `ExchangeMeteringPoint` (grid interconnection) blocks are intentional
   `exchange_excluded` skips with a named info issue.
7. Product/unit filter: active energy `8716867000030` in `KWH` is the only
   billable combination — any other unit (e.g. schema-valid `KWT`) rejects
   the whole file (`unsupported_unit`); there is no unit conversion.
   Reactive `8716867000047`/`8716867000139`/`8716867000146` and LEG `2404050010123`/`2404050010124` blocks
   are intentional reported skips (`reactive_excluded`/`leg_excluded`);
   unknown products reject the file (`unknown_product`).
8. Per `Observation`: timestamp = `start + 15min × (Sequence − 1)`
   (interval-start storage; source timestamps describe interval ends and the
   left endpoint is the documented conversion, not a shift). Every supported
   billing block must supply every position `1..n`: missing, duplicate,
   conflicting-overlap and out-of-range positions reject the whole file
   (`missing_position`/`duplicate_position`/`conflicting_position`/
   `invalid_position`); readings are never invented. Volumes are `Decimal`
   checked for finiteness, non-negativity and the storable range before
   quantizing to 4 dp; invalid values reject the file (`invalid_volume`).
   Missing-position diagnostics retain at most 50 positions without allocating
   the entire declared interval. `Condition` absent/`56` = final-grade,
   `21` = temporary.
9. Routing: `E88` + (absent|`56`) → `MeterReading`, keeping `condition`
   (`56` estimated rows stay billable with their quality for audit and
   quality reporting); `C38` (any condition) or `21` (any reason) →
   `QuarantinedReading` (invisible to billing, dashboards and charts).
10. File atomicity: phases 5–9 only build a plan. Any invalid supported
    billing data, any unknown/ambiguous meter, any overlapping CSV/manual
    reading, or any equal-`Creation` value conflict rejects the ENTIRE file:
    zero observation writes, prior readings unchanged, and the `ImportLog`
    persists the rejected outcome with structured issues. Separate files in a
    multi-file upload stay independent.
    Successful logs are published with their readings in the commit transaction;
    a pending SDAT log cannot be deleted while its import is running. Rejected
    files publish only their failure log after the observation transaction rolls back.
11. Atomic compare + write: the plan commits inside one transaction under a
    per-ZEV advisory lock (PostgreSQL; ADR 0041; row locks alone cannot protect
    not-yet-existing slots). Identities are resolved and point rows locked
    inside this transaction, then checked against configured meter types
    (`meter_direction_mismatch`): consumption permits IN, production OUT,
    bidirectional both. Within-file conflicts are checked on the resolved
    physical point. Stored reading rows are fetched with `select_for_update`
    over coalesced delivered intervals, in bounded query batches; sparse gaps
    are not loaded or locked; the full plan is compared and buffered before any
    writes. Reading inserts, locked-row upserts and quarantine predecessor
    deletions use SQL batches of at most `PERSIST_BATCH_SIZE = 1000`.
    Upserts conflict on the locked primary key and update only
    `READING_UPDATE_FIELDS`, preserving stored identity and `created_at`.
    Every batch stays inside the same file transaction and billing lock;
    a later failure rolls back all earlier batches and invoice impacts.
    Freshness compares only `Creation` across both editions.
    The schema version never changes slot identity or precedence. Originals (`Status=9`) never overwrite: they create or skip.
    A newer original on an occupied slot counts as `original_existing`, with
    `original_exists` guidance on both mixed accepted and unchanged outcomes, rather than pretending the
    quantity matched a replay. Unexpected integrity failures are infrastructure errors, not protected-source overlaps.
    Replaces (`Status=5`) overwrite only when strictly newer; stale
    deliveries skip. A `NULL` stored `Creation` (legacy rows) counts as older
    than any dated delivery. Different semantic observations (quantity, condition, business reason or resolution) at equal `Creation` reject the
    conflicting file and expose both document identities
    (`equal_creation_conflict` with `incoming_document_id`, `incoming_delivery_id`,
    `stored_document_id`, `stored_delivery_id`); identical repeats are
    idempotent duplicates. Overlapping CSV/manual readings reject the file
    (`source_conflict`) and are preserved. A commit is attempted once under the billing lock; unexpected database failures roll back readings and flags before a separate rejected log is saved. Internal exceptions are logged server-side and return generic `internal_error` plus `import_log_id`; unavailable schema infrastructure returns `validation_unavailable`, distinct from invalid user XML (`schema_invalid`).
12. Freshness separation: validated and informational/temporary streams are
    independent. A newer held observation never blocks validated billing —
    the billable write lands and the newer held discrepancy stays visible.
    Promotion deletes matching quarantine rows only when they are
    predecessors (older, equal or legacy-NULL `Creation`) and counts them as
    `promoted` (informational overlap, never added on top of
    `created`/`overwritten`). Stale info deliveries never shadow validated
    billing data. Originals skip existing held rows as well as existing billable rows. Only newer replacements update held rows; updates count as `held`
    and additionally as `quarantine_overwritten` (replacement protection
    evidence for deletion/archives).
    Any `Observation/Feature` in a supported block rejects the file with
    `unsupported_feature`. Include `feature` for a 1p6 tariff band
    (E10/E11/E12) and omit it for an empty 2p0 element.
13. Result contract: `result_status` is `accepted` (billable writes),
    `held` (only quarantine writes), `unchanged` (valid file, no writes) or
    `rejected`. `result_counts` carries the typed accounting, `issues` the
    stable codes (error/info severities; legacy `errors`/`warnings` prose is
    derived from them for the existing protocol display). `reading_changes`
    records each committed billable slot as `availability` (created,
    `promoted: true` when it absorbed a held predecessor), `value` (energy
    or resolution changed) or `metadata` (provenance-only refresh) in the same transaction
    — rolled-back imports record none. Rejected files clear committed counters
    and success warnings; after header validation, `rows_total` includes all
    observations, including blocks not reached after an early rejection. The `import.upload` audit event
    carries `result_status`, `result_counts`, `rows_overwritten` and the
    issue count for SDAT-CH imports.

Additional issue codes: `invalid_report_period` (empty/unrepresentable header
period), `outside_report_period` (supported block escapes it),
`meter_direction_mismatch` (configured point cannot bill that flow),
`validation_unavailable` (schema infrastructure unavailable), `unsupported_feature` (tariff-band volumes), and `original_exists`
(info, original overlaps existing readings). `too_many_issues` is informational,
including when only exclusions filled the diagnostic cap.

**Quarantine model:** `QuarantinedReading` (metering app) mirrors the
`MeterReading` key (`metering_point`, `timestamp`, `direction`, unique)
plus `business_reason`, `condition`, `source_creation`,
`source_document_id`, `source_delivery_id`, `source_product`,
`source_unit`, `source_meter_id`. Nothing in allocation, tariffs, invoices,
dashboards or charts reads it — billing safety by construction, covered
by `invoices/test_engine_edge_cases.py:
test_quarantined_sdat_observations_are_not_billed` and the importer-side
`test_import_sdatch_strict.py:InvoiceBillingRegressionTests` (estimated
billable, temporary excluded, promotion completes the billing input).

**Provenance model:** `MeterReading.source_creation` /
`source_document_id` record the SDAT-CH delivery that wrote the row, and
`source_delivery_id`, `business_reason`, `condition`, `source_product`,
`source_unit`, `source_meter_id` retain the delivery identity, quality and
observed meter identity. `ImportLog.source_delivery` keeps the outer
delivery identity (sender/receiver identifiers and roles, `Creation`,
reason) and `reading_changes` the committed per-slot change signal
(`availability`/`value`/`metadata`) for invoice-impact consumers.
The full provenance set travels in whole-ZEV transfer archives
(`READING_CSV_COLUMNS`, format 9) and backups so moved/restored ZEVs keep
their replace guards; `MeteringPoint.secondary_meter_id` travels in
`METERING_POINT_FIELDS` for the same reason. Held observations travel in
`quarantine/` members with the same columns, counted as
`quarantined_readings` under the readings section; archives older than
format 9 hold none and import zero held rows. `ImportLog`s do not travel
in transfer archives; backups carry them whole (Django serialization, so
`result_counts`, `issues`, `reading_changes` and `source_delivery`
survive restore without further work).

**Inspection:** operators can inspect current held rows through §5.3.1 from
raw data or an import protocol (§8.4). Historical import counters do not
constitute a retained list of every original observation.

**Retention:** held observations and provenance fields have no timed
expiry. Newer held deliveries update rows and their batch provenance in
place. Validated deliveries can remove predecessors during promotion.
Explicit import-log deletion (§5.7) removes the log's remaining billable and
held rows; deleting the whole ZEV also removes them. The privacy retention
sweep (`2026-10-privacy-retention-sweep.md`)
does not touch `MeterReading`, `QuarantinedReading` or `ImportLog` —
accounting and billing evidence is its documented out-of-scope floor, not
a privacy ceiling. Backup retention follows the backup spec; any future
timed purge of freshness, audit or billing evidence needs a separate
explicit retention policy.

**Permission:** non-admins must manage the ZEV (`zev.access.can_manage`, an active manager grant; #761).

**No preview:** SDAT-CH imports directly; the `ImportLog` (counts, errors,
warnings incl. quarantine/promotion notes) is the protocol.

**Recorded correction inspection:** the protocol displays persisted SDAT-CH and
CSV events using the same recorder shape; see §8.4 for retrieval, display and
retention limits.

### 4.3 Preview workflow

**Endpoint:** `POST /api/v1/metering/import/preview-csv/` — requires
`zev_id` (same validation as import, §3.3) and does not write data.

**Coverage:** missing-meter counts cover the whole file as unique meter IDs,
not rows in the first `max_rows` (display rows stay capped at 30).

**Row-level validation.** Preview reports missing or blank meter IDs separately
from errors in the timestamp, energy and direction fields. Daily field
validation reports the first error in the order described in §4.1. Preview
validates those fields for unknown meters as well. Upload checks meter
accessibility before interpreting the row. Preview returns errors in `errors`,
where they block **Start Import** in the wizard, and adds a truncation note
at the error cap if further rows remain. The meter-ID scan continues through
the whole file so coverage counts stay exact.

**Duplicate counts.** `summary.readings_existing` counts exact
`(metering_point, UTC timestamp, direction)` matches with stored readings or
earlier rows. It counts one per duplicate standard row or daily slot, including
identical values. Rows after the error cap are excluded. A capped preview has
errors, so the wizard blocks overwrite confirmation for that preview. Stored
readings may change between preview and upload.

**Confirmation contract.** Both the wizard and direct API clients need a clean
preview (§4.1). The response adds `series`, `samples`, `total_kwh`, `change_kwh`
and, only when ready to import, `confirmation` to the common fields below.

**Common preview fields**

```json
{
  "rows_total": 100,
  "interval_minutes": 15,
  "preview_rows": [
    {
      "row": 2,
      "meter_id": "CH-12345",
      "metering_point_exists": true,
      "meter_type": "consumption",
      "timestamp": "2026-01-01T00:00:00+00:00",
      "interval_start": "2026-01-01T00:00:00+00:00",
      "energy": "1.5000",
      "directions": ["in"]
    }
  ],
  "summary": {
    "existing_metering_points": 8,
    "missing_metering_points": 2,
    "rows_previewed": 30,
    "rows_skipped_existing": 0,
    "readings_existing": 0
  },
  "missing_meter_ids": ["CH-MISSING-1", "CH-MISSING-2"],
  "errors": [],
  "timestamp_timezone": "Europe/Zurich",
  "timestamp_position": "start",
  "rows_skipped_dst_gap": 0
}
```

- Top-level `interval_minutes` and the preview audit report the validated file interval or `null` when unresolved. Each file preview shows this interval next to the meter counts. Optional `interval_warning` identifies one destination with a different latest interval (§4.1.2).
- For `standard`, `timestamp` is the value from the file and `interval_start` the instant the import stores, as ISO 8601. It is `null` for rows without a valid reading. With `timestamp_position=end` it is also `null` while the interval is unresolved, including after stored-interval conflicts. `timestamp_position` echoes the setting, `""` for `daily_15min`. The preview and upload audit events record it. Optional `suggested_timestamp_position` is described in §4.1.3.
- `missing_meter_ids` is the sorted distinct missing set, capped at 50
  (truncated with +N). A meter appearing 30× counts as 1.

The sorted `directions` list can be `[]`, `["in"]`, `["out"]`, or
`["in", "out"]`. Standard rows report the direction of a valid reading. Daily
rows report directions inferred from parseable source values, including in
rejected rows and in a zero-filled hour removed during DST fitting.
An all-zero row in a direction the meter cannot record shows `[]` and
contributes no existing-data hint. For unknown meters,
preview validates direction tokens and defaults to consumption without
checking meter compatibility. An invalid direction or a row past the validation cap
gives an empty list.

For `daily_15min` profile, each preview row includes `interval_minutes` and
`values_count` instead of `energy`. `existing_data` is direction-aware and
uses one range query per contiguous block of file days. It flags any stored
reading on the row's civil day (`DayWindow`) with a direction shown for the row.
For valid rows it also flags exact duplicate slots earlier in the file.
In skip mode, fully duplicate daily rows contribute to
`summary.rows_skipped_existing`. This count covers validated rows and is zero
in overwrite mode and for invalid configuration. New days in the same file
remain importable without overwrite. Upload still records skipped fully
duplicate rows in the import protocol; the preview notice is advisory.

### 4.3.1 Settings detection

**Endpoint:** `POST /api/v1/metering/import/detect-csv/` (multipart, `file` only) — `IsAuthenticated, HasZevAccess`, `ImportThrottle` (each call counts against the shared per-user `import` budget). Advisory: it reads a bounded sample of the file (`SAMPLE_ROWS = 60` data rows, via the `limit` argument of `_read_table`), never touches the database, is not audited, and never gates an import — the preview stays the gate. Implemented in `backend/metering/importers/csv_detect.py:detect_csv_settings`; an unreadable file (`.xls`, bad encoding) is a 400 `{"error": ...}` like the other import endpoints, a missing `file` a 400 `No file provided.`.

Response:

```json
{
  "detected": true,
  "unit_hint": "kwh",
  "undetected": [],
  "settings": {
    "has_header": true, "delimiter": ",", "format_profile": "standard",
    "timestamp_format": "%d.%m.%Y %H:%M", "timestamp_timezone": "Europe/Zurich", "interval_minutes": null, "values_count": 96,
    "column_map": {"meter_id": "meter_id", "timestamp": "timestamp", "energy_kwh": "energy_kwh", "direction": null, "energy_start": null}
  }
}
```

`settings` uses the same names as the import settings. A `column_map` entry is a unique header label or the column index as a string, with `null` for inapplicable or unknown mappings. `undetected` can contain `meter_id`, `timestamp`, `energy_kwh`, `timestamp_format`, `interval_minutes`, or `file` for an empty file or a header without data. `detected` is true when the layout and required mappings are known, even if the timestamp format or interval requires input.

- **Delimiter** (CSV only; XLSX reports `,`): candidates `; , \t |` are split over the first 30 lines of the first 64 KB; a candidate needs ≥ 2 columns on ≥ 80 % of lines, the widest split wins and `;` breaks ties (so a `;` file with decimal commas is not read as `,`). Default `,`.
- **Header row:** the first row is a header unless it contains a date-like cell or a decimal number (numeric labels such as `1, 2, 3` are still a header).
- **Cell kinds** (a column's kind is the one covering ≥ 80 % of its non-empty sampled cells): `date` (`YYYY-MM-DD…`/`DD.MM.YYYY…` text or a native datetime), `time` (`HH:MM`), `direction` (`in`/`out` or an OBIS code), `number` (parseable by `csv_units.source_decimal`, so decimal commas count), else `text`.
- **Columns:** timestamp = a `date` column (header hint `date|datum|time|zeit|stamp|tag|day` wins among several); direction = the first `direction` column; meter ID candidates are text and all-digit numeric columns. Prefer a meter heading on a text column, then a whole meter ID heading such as `Zählpunkt` on a numeric column. A substring in `Metered energy [kWh]` does not qualify. Otherwise prefer a standalone `ID` heading, then text, all digits and finally text containing unit symbols. A bare uppercase KW may mean calendar week and ranks after other matching headings. For the standard value column prefer the first numeric column with a supported unit or an unlabelled quantity matching `energy|energie|wert|value|verbrauch|menge|consum|reading`. Fall back to the first numeric candidate. Preview enforces conflicts and unsupported units even on fallback.
- **Row layout.** With at least 12 clock headings, `daily_15min` uses the full span from the first to the last heading. Without enough clock headings, it uses the longest run of at least 12 consecutive numeric columns. A numeric run with a recognized fall-back width (with or without a possible trailing total) is detected as the ordinary-day count. Other runs one longer than a recognized day width drop the possible trailing total. Files without either kind of interval block use `standard`. A single headerless data row is sufficient.
- **Standard interval.** Detection returns `settings.interval_minutes: null` without adding it to `undetected`. The wizard resets to automatic detection for the full preview (§4.1.2).
- **Daily interval.** For a clock-labelled block, use the most common positive difference in minutes between adjacent clock headings (first observed wins ties). This tolerates a single daylight-saving jump. For a numeric block, use `1440 / values_count` only if integral. Otherwise leave the interval unknown. In particular, 23, 46 or 92 unlabelled values on a Swiss spring day require confirmation.
- **Per-file validation.** Preview and upload check each clock heading against consecutive interval starts or ends in the declared zone (§4.1.1). Allow a trailing asterisk and the suffix `Uhr`. For ranges such as `00:00-00:15`, use the start for detection and validate both endpoints against consecutive slot boundaries. Beyond the selected block, any populated clock column or numeric value, including zero, rejects the row. A recognized total heading or mapped metadata column ends the scan. Remove unlabelled totals or give them a total heading.
- **Daily interval requiring input.** For an unknown or unsupported interval the response sets `settings.interval_minutes` to `null` and adds `interval_minutes` to `undetected`. Only a known unsupported interval includes `unsupported_interval_minutes`. The wizard applies the detected column mapping, shows a localized warning and requires an explicit supported interval before preview.
- **Timestamp format:** `""` (auto-detect) for native datetimes and ISO-8601 text; else the first of a fixed list of `strptime` formats (`%d.%m.%Y[ %H:%M[:%S]]`, `%d.%m.%y…`, `%d/%m/%Y…`, `%d-%m-%Y…`, `%Y/%m/%d…`, `%m/%d/%Y…`, day-first before month-first) that parses every sampled cell and passes `_check_timestamp_format`; if none does, `""` plus `timestamp_format` in `undetected`.

### 4.4 Hardening and limits (C+ — 2026-08)

All import paths enforce app-level and nginx-level limits; the parser is pinned to prevent version drift.

**Nginx body limits:**
- Global `client_max_body_size 10m` (`docker/fullstack-nginx.conf`, `frontend/nginx.conf`).
- Per-location `50m` on `/api/v1/metering/import/` (CSV/SDAT) and `/api/v1/zev/zevs/(import|inspect)-archive` (transfer) — the paths include the `/api/v1/` prefix the Django router mounts. The Helm chart sets `nginx.ingress.kubernetes.io/proxy-body-size: "50m"` on the ingress (ingress-nginx defaults to 1m, which would block even small uploads).
- `error_page 413` returns JSON `{"detail":"File too large."}` rather than HTML.

**SDAT-CH XML parser (pinned):**
```python
parser = etree.XMLParser(
    resolve_entities=False, load_dtd=False, no_network=True, huge_tree=False,
    remove_comments=True, remove_pis=True,
)
root = etree.fromstring(raw, parser)
```
Reject any document type declaration as `malformed_xml`. Strip comments and
processing instructions and join adjacent text before reading values
(e.g. `2<!-- note -->.25` means `2.25`).

On lxml 6.1.1 the default is `resolve_entities='internal'` with a libxml2 amplification ceiling (~100x, `huge_tree=False`), so Billion Laughs does not reach GB-scale — explicit flags pin behaviour against future `huge_tree=True` drift. See `backend/metering/importers/sdatch_importer.py`. An oversized SDAT file is reported as an ImportLog error (HTTP 201) — the SDAT importer always reports through its log — unlike CSV, whose oversize files return HTTP 400.

**CSV / Excel streaming and caps (`backend/metering/importers/csv_importer.py`):**
- `MAX_CSV_BYTES 50 MB` enforced via the upload's `size` attribute (nginx rejects oversized bodies earlier with 413); `MAX_XLSX_DECOMPRESSED_BYTES 50 MB`, `MAX_CSV_ROWS 200k` (env `IMPORT_MAX_ROWS`, `backend/config/settings.py`), `MAX_CSV_COLUMNS 1500`. The row cap counts data rows — a header row does not consume it. Headroom by profile: `standard` (one reading per row) is the tight case at ~5.7 meter-years of 15-minute data (35,040 rows/meter-year); `daily_15min` (one row per meter-day) has ~548 meter-years of headroom. Raise `IMPORT_MAX_ROWS` for larger standard-profile exports.
- `MAX_XLSX_MEMBERS 200`, `MAX_XLSX_RATIO 500:1` (XLSX is a ZIP; `openpyxl` with `read_only=True` still materializes shared strings, so the ZIP is validated before inflation). The ratio is a heuristic, deliberately loose: legitimate sparse sheets compress far beyond 100:1, and the decompressed-size sum is the hard bound. Sheet row caps are enforced *during* iteration and the column cap on *every* row, so an oversized sheet is rejected before it is materialized and a wide row cannot hide behind a narrow first row.
- `MAX_VALUES_COUNT 1440` caps values per daily-profile row. Preview and import validate the positive integer settings and supported intervals from §4.1. The views map `ImportFileError` to a 400.
- Streaming via `TextIOWrapper` over the uploaded file (`detach()` in a `finally` keeps the underlying upload readable on error paths); `file.read().decode` whole-file buffering removed.
- `MAX_REPORTED_ERRORS 50` (shared across importers from `backend/metering/importers/limits.py`) — further per-row errors are truncated with a sentinel error. SDAT-CH caps canonical structured diagnostics at `MAX_ISSUES` (200) plus one informational `too_many_issues` marker, including resolution errors; the legacy error projection also uses `add_error`. Rejection accounting is independent of truncated details. The overwrite note lives in `warnings`, never in `errors`, so it cannot push the error list past its cap.

**Shared limits module (`backend/metering/importers/limits.py`):**
- `MAX_UPLOAD_BYTES 50 MB` (aliased as `MAX_CSV_BYTES`, `MAX_SDAT_BYTES`, `MAX_TRANSFER_COMPRESSED_BYTES`), `MAX_REPORTED_ERRORS 50`, the `mb()` formatter, `add_error()`, and `validate_zip()` — one ZIP validator (member count, declared decompressed sum, ratio with a 1 MB decompressed floor) used by both `_read_xlsx_table` and `open_archive`, parameterized by limits and error class. `reject_unsafe_member_path()` rejects absolute paths, `..` traversal on `/`- or `\`-separated paths, and Windows drive letters.

**Transfer archive ZIP caps (`backend/zev/transfer/importer.py:open_archive`):**
- `MAX_TRANSFER_COMPRESSED_BYTES 50 MB`, `MAX_TRANSFER_DECOMPRESSED_BYTES 500 MB` (env `TRANSFER_MAX_DECOMPRESSED_MB`, `backend/config/settings.py`), `MAX_TRANSFER_MEMBERS 500`, `MAX_TRANSFER_RATIO 500:1`.
- The decompressed cap is derived from the archive scale the feature documents: 2M readings ≈ 150 MB of CSV (`docs/specs/2026-08-zev-transfer-archive.md`). Decompressed members are streamed, never materialised, so the cap is a trust bound rather than a memory bound; a guard test (`zev/test_transfer_limits.py:TransferArchiveLimitTests`) fails if it is lowered below that scale. The compressed cap pairs with nginx's 50m location and is not tunable.
- Checked inside `open_archive`, which validates the opened `ZipFile` through the shared `validate_zip` before returning it (no second open); unsafe member paths (traversal, absolute, drive letters) are rejected.

**Throttling (worker exhaustion, not just OOM):**
- `backend/accounts/throttling.py:ImportThrottle` (`UserRateThrottle` subclass, `600/hour` per-user) on `POST /import/csv`, `/import/sdatch`, `/import/preview-csv`, `/import/detect-csv` (`backend/metering/views.py`), shared with the [participant CSV import](2026-03-community-and-access.md#821-participant-csv-import). The budget is sized for multi-file wizard runs: one file costs up to three requests (detect once per selection, preview and import per file), so a large ZEV can bring in a few hundred files per hour; `backend/accounts/throttling.py:TransferArchiveThrottle` (`UserRateThrottle` subclass, `20/hour` per-user) on `POST /zev/zevs/import-archive` and `inspect-archive` (`backend/zev/views.py`).
- Both views list `ApiKeyRateThrottle` alongside their specific throttle: view-level `throttle_classes` *replace* `DEFAULT_THROTTLE_CLASSES`, so without it key-authenticated requests would stop counting against the API-key budget. These endpoints are authenticated (DRF checks permissions before throttles), so per-user keying always applies.
- Rates in `backend/config/settings.py` (`REST_FRAMEWORK.DEFAULT_THROTTLE_RATES`) with env overrides `IMPORT_THROTTLE_RATE`, `TRANSFER_IMPORT_THROTTLE_RATE`; disabled in tests (`backend/config/settings_test.py` → `None`). The env-tunable volume caps (`IMPORT_MAX_ROWS`, `TRANSFER_MAX_DECOMPRESSED_MB`) are pinned to their defaults there.
- Rationale: sync gunicorn workers tie up on parse duration even for legal-sized files; size caps alone do not bound concurrency.

**Frontend error shapes:** the import UI reads `error` (app 400s) with `detail` as a fallback — the proxy's 413 body (`{"detail":"File too large."}`) — and treats a 201 whose log has `rows_imported == 0` with errors as a failure (the SDAT-CH oversize path reports through its log).

---

## 5. API endpoints

All metering endpoints are routed under `/api/v1/metering/` via DRF routers.

### 5.1 Read-only readings

| Method | URL | Permission | Description |
|---|---|---|---|
| `GET` | `/readings/` | `IsAuthenticated`, `HasZevAccess` | List readings (role-scoped) |
| `GET` | `/readings/{id}/` | `HasZevAccess` | Retrieve single reading |

`MeterReadingViewSet` is a `ReadOnlyModelViewSet`: POST/PUT/PATCH/DELETE
return `405`. Its serializer exposes all model fields as read-only, including
source, quality and revision provenance. Django admin also permits inspection
only. Correct readings through CSV/SDAT import; remove them through protected
import deletion or the admin-only point `delete-readings` action. The sample
`generate_metering_data` command is development-only (`DEBUG=True`).

### 5.2 Chart data

| Method | URL | Permission | Query params |
|---|---|---|---|
| `GET` | `/readings/chart-data/` | `IsAuthenticated` | `metering_point` or `zev_id` required, `date_from`, `date_to`, `bucket` |

**Bucket options:** `day` (default), `hour`, `month`.

**Response:** array of `{bucket, in_kwh, out_kwh}` objects, pivoted by
direction within each time bucket. With `zev_id` alone, aggregate the caller's
visible readings using the billing direction rules (§4.1). With `metering_point`,
show all stored directions for that meter, including historical mismatches.
An additional `zev_id` narrows the single-meter request.

**Participant visibility:** filter each reading by an assignment belonging to
the caller that covers the reading's civil date (Europe/Zurich), before aggregation
(§6.1). Selecting a meter does not grant access to its previous or next
holder's readings, even when no date bounds are supplied.

**Date bounds:** explicit start/end instants from
`allocation.validity.period_window` — Swiss midnights converted to UTC — never
Django `__date` lookups (ADR 0026).

**Bucket boundaries** (`_bucket_trunc(bucket)`): `TruncDay` and `TruncMonth`
receive `business_tz()` (Europe/Zurich), so day and month buckets are civil
days and months and serialize with their offset (`2026-07-01T00:00:00+02:00`).
`TruncHour` receives UTC: Zurich's offset is a whole number of hours, so the
boundaries are identical, and the two 02:00 hours of the autumn DST change stay
separate (`…T00:00:00Z`, `…T01:00:00Z`). The frontend labels every bucket in
Europe/Zurich (`formatMeteringBucketLabel`), never from the string's date part
(ADR 0026).

### 5.3 Raw data

| Method | URL | Permission | Query params |
|---|---|---|---|
| `GET` | `/readings/raw-data/` | `IsAuthenticated` | `metering_point` (required), `date` (detail mode), `date_from`, `date_to` |
| `GET` | `/readings/raw-data-csv/` | `IsAuthenticated` | `metering_point` (UUID), `date_from`, `date_to` (YYYY-MM-DD), all required |

Both the daily summary and single-day detail (`date=YYYY-MM-DD`) apply the
assignment-date visibility rule in §6.1. Unauthorized readings are omitted;
a day with no visible readings returns an empty array with HTTP 200.

**Detail response** (`date=YYYY-MM-DD`) adds the stored `condition` to every
row: `""`, `56`, or whatever code the importer stored. The code is preserved
verbatim — the frontend translates it, so an unknown future code still shows
the raw value instead of being dropped.

**Summary response** (no `date`) — one object per civil day:

```json
[
  {
    "date": "2026-01-01",
    "in_kwh": 12.5,
    "out_kwh": 3.0,
    "readings_count": 96
  }
]
```

**Detail response** (`date=YYYY-MM-DD`) — a bare array of that day's readings:

```json
[
  {
    "timestamp": "2026-01-01T00:00:00+00:00",
    "direction": "in",
    "energy_kwh": 0.125,
    "resolution": "15min",
    "import_source": "csv",
    "condition": ""
  }
]
```

`RawMeteringTable` lists one row per day. Opening a day must not widen the
sheet: columns size to their content, the open day's content uses
`contain: inline-size`, and day-table headers may hyphenate or wrap. Even at
320px the date, both four-digit totals and the reading count fit without
clipping. The date cell holds a button with `aria-expanded` (and `aria-controls` while open), the
row-expansion pattern of SPEC-2026-10-ui-patterns §6.3. Days open
independently; a new meter or period closes them and returns to page 1. Each
total pairs a slim bar, scaled per direction to the period's largest magnitude
(`dataBarPercent`), with the right-aligned value; bars are hidden on phones.
The zero-consumption day flag is not shown for `meter_type === 'production'`.

**Unusual daily totals.** `RawMeteringTable` runs `dailyOutliers` on the loaded
summary for one meter and the viewer's full visible period before sorting or
paging. Participants need no assignment lookup. The flags are advisory and
leave imports, stored readings, existing warnings, severity, CSVs and billing unchanged.

- Group counts of 1 and 2 separately. For interval data, group by
  `readings_count` per Swiss civil hour (1, 2, 4 or 8 over 23, 24 or 25 hours).
  Skip other counts and invalid dates. The combined count cannot prove coverage
  per direction. For example, 48 readings can be two hourly streams or half
  a quarter-hourly day. Compare daily energy without scaling for day length.
- Each group needs 14 distinct days with positive, finite totals per direction
  (`in_kwh` and `out_kwh` independently), including the candidate. Zero can mean
  an absent direction. Compare at 0.0001 kWh precision and skip unsafe values.
- Compute median M and the medians Q1 and Q3 of the sorted halves, excluding
  the middle value for odd samples. Average each even sample's middle pair.
  **High** requires a value above Q3 + 3 × (Q3 − Q1). **Low** requires
  a value below Q1 × (Q1 / Q3)³ rounded to 0.0001 kWh. This proportional lower
  fence stays meaningful when subtracting three interquartile ranges would
  give zero or less. Both require a deviation from M exceeding 50% of M
  and 1 kWh. All comparisons are strict.
- Bold unusual totals. Keep **High** or **Low** in the cell for screen readers
  at every width and display it below the total only when the bars are hidden.
  Above the table, list flagged dates once in chronological order with their
  affected directions and a brief explanation. Omit hidden directions and
  empty lists. More than three dates start collapsed under the count.
- Selecting a date opens and focuses its row on the correct page in the current
  sort order. Other days stay open. Changing the sort returns to page one.
  Show each flagged direction's median in the expanded day, with up to two
  decimal places or four below 1 kWh. Only opening a day loads its readings.

After a successful, nonempty summary, `RawTableHeader` shows two downloads
beside the description (below it on narrow screens). Both cover all pages
for the selected meter and period (§6.1).

- **Download daily totals (CSV)** saves `{meter_id}_{from}_{to}_daily-totals.csv`.
  `rawDailySummaryCsv(days)` writes the loaded summary in date order without
  another request. Days without visible readings have no row. Columns are
  `date,in_kwh,out_kwh,readings_count`, unquoted with dot decimals and `\n` line endings.
- **Download readings (CSV)** saves `{meter_id}_{from}_{to}_readings.csv`.
  Above 3,660 days, only this button is disabled, with an explanation.
  The button shows progress. Failures offer a retry below the buttons.
  The download stops when the user switches meters, changes dates or leaves
  the table. A failed summary refresh leaves it running.

`MeterReadingViewSet.raw_data_csv` uses the table's scoped queryset (§6.1).
`ReadingsCsvParams` requires both Swiss dates, inclusive. Missing or invalid
parameters, reversed or unrepresentable dates and ranges over 3,660 days
return HTTP 400 with JSON errors, including for `Accept: text/csv`.
The API streams `readings.csv` as a private, no-store UTF-8 CSV attachment with header
`timestamp,direction,energy_kwh,resolution,import_source,condition` and one row
per visible accepted reading ordered by timestamp, then direction. If no
readings match, the API returns only the header (HTTP 200). Timestamps are ISO 8601 Swiss
interval starts with offset. kWh retain four decimal places. Code fields
starting with `=`, `+`, `-`, `@` or their full-width equivalents after leading
whitespace get an apostrophe prefix for spreadsheet safety.

An open day shows the anomaly banners, an intraday sparkline labelled at
00:00/06:00/12:00/18:00 where those intervals exist, and, for a day with both
directions, each direction's day total and a `role="group"` of `aria-pressed`
buttons choosing the direction the table shows (production/feed-in first on a
production meter, otherwise consumption). The value table (`buildHourTable`)
has one row per Swiss hour, split 00–11 and 12–23 side by side when there is
room. For aligned half-hour data, show two columns (:00 and :30). Quarter-hour
data and values off the half-hour grid retain four columns. Other whole-hour
data uses one column. Missing slots show an em dash (`—`).

`≈` marks condition `56`; `·N` counts readings combined in one cell, such as
the repeated autumn quarter-hours. The legend states the unit (as hourly
values when all of the direction's readings are `hourly`) and lists only the
markers that occur. A cell button controls (`aria-controls`) a detail
listing each reading's value, quality/code and Swiss timestamp with UTC
offset. Unflagged values are not labelled measured or validated.

### 5.3.1 Held observations (read-only)

| Method | URL | Permission | Query params |
|---|---|---|---|
| `GET` | `/held-readings/` | `IsAuthenticated` + `HasZevAccess` | `zev_id`, `metering_point`, `import_batch`, `date_from`, `date_to`, `page` |
| `GET` | `/held-readings/{id}/` | same | — |

`QuarantinedReadingViewSet` (`metering/views.py`) exposes current held rows,
not immutable import history. A newer held delivery can update a slot and
reassign its `import_batch`; promotion removes its held predecessor. Import
log counters retain the outcome of the original import. `accepted_energy_kwh`
is also computed at request time for the same meter, timestamp and direction.

**Response fields** (`HeldMeteringReading` in `frontend/src/types/api.ts`):

| Fields | Type / meaning |
|---|---|
| `id`, `metering_point` | UUID strings; observation and meter IDs |
| `meter_id` | String; the meter's canonical identifier |
| `timestamp`, `created_at` | ISO-8601 datetime strings; interval start and local record creation |
| `direction` | `in` or `out` |
| `resolution` | `15min`, `30min`, `hourly` or `daily` |
| `energy_kwh` | Decimal string, four decimal places; held energy |
| `accepted_energy_kwh` | Current accepted energy as a four-place decimal string, or `null`; accepted zero is `"0.0000"` |
| `condition` | Raw quality-code string, blank when unflagged |
| `business_reason` | Raw delivery-purpose code, e.g. `E88` billing energy or `C38` information-only; not a derived hold reason |
| `import_source` | `csv`, `sdatch` or `manual` |
| `import_batch` | UUID string or `null`; current source batch |
| `source_creation` | ISO-8601 datetime string or `null`; source delivery creation |
| `source_document_id`, `source_delivery_id`, `source_product`, `source_unit`, `source_meter_id` | Stored provenance strings, blank when unavailable |

Held values are excluded from accepted-energy totals and do not replace an
accepted value for the same interval. The API is read-only: managers/admins
receive 405 for `POST`, `PUT`, `PATCH` and `DELETE`; other accounts can be
refused by permissions first. There is no manual release: promotion requires
a validated delivery.

**Filtering and ordering:** `metering_point` and `import_batch` must be valid
UUIDs, `date_from`/`date_to` are `YYYY-MM-DD` civil dates applied through
`period_start_dt`/`period_end_exclusive_dt` (Swiss midnight, ADR 0026), and a
malformed value is a field-specific HTTP 400. Results are ordered
`metering_point_id, timestamp, direction, id` so pagination is deterministic
when observations share a timestamp. The list response (`HeldMeteringPage`)
contains `count`, `next`, `previous`, `results`, and numeric `page_size`: the
effective server page size, including on a short final page. The default is
50; the UI derives its ranges and page count from this metadata.

**Scope:** the queryset is scoped (`ZevScopedQuerySetMixin`, `zev_lookup =
"metering_point__zev"`) before DRF counts or paginates, so `count`, `next`,
`previous` and direct retrieval all follow the same rule. `participant_path =
None`: this is an operator diagnostic and a participant link does not reveal
it — an account with only participant links receives 403 from `HasZevAccess`.
An account with a viewer/manager grant elsewhere sees only its grant-based
communities, never held rows from a participant-only community. The
`?zev_id=` filter can only narrow what the caller already sees. Provenance
fields name only the caller's own observations; no import contents, meters or
ZEVs outside the scope are reachable through them.

**UI:** `HeldReadingsPanel` appears below raw-day pagination on management
surfaces only. It fetches the first page for the selected meter
and period before showing its disclosure. The collapsed section is hidden while
that initial request is pending or its count is zero, except on error.
Changing the meter or period remounts the panel. Columns show meter/interval
start, direction, held kWh, quality/code, current accepted kWh, translated
delivery purpose, source delivery/document IDs with source creation, and local
record creation. Values have four decimal places; timestamps use Swiss time
with UTC offsets. The source region supports keyboard scrolling.

While loading an uncached page, keep the displayed rows, range and focused
control together. Indicate loading and block further page changes until the
request settles. Errors offer Retry. Failed or empty later pages also offer a
return to page 1. A failed refresh of rows already shown
(here, in the raw summary and in an open raw day) keeps them under the
catalogue's refresh warning with Retry (SPEC-2026-ui-patterns-and-component-catalog
§10.2) instead of replacing them with the error. Protocol presentation is specified in §8.4.

### 5.4 Dashboard summary

| Method | URL | Permission | Query params |
|---|---|---|---|
| `GET` | `/readings/dashboard-summary/` | `IsAuthenticated` | `zev_id`, `participant_id`, `date_from`, `date_to`, `bucket` |

Returns two response shapes, told apart by `summary_kind` (#761; the key was
`role`, with `"zev_owner"` / `"participant"`, until the platform role
collapsed):

Both dashboard endpoints reject malformed `zev_id`, `participant_id`,
`date_from` and `date_to` with field-specific HTTP 400 errors before resolving
scope. Dashboard summary dates are optional; hourly profile requires both.

**Community (manager, viewer, admin) response:**

```json
{
  "summary_kind": "zev",
  "bucket": "day",
  "totals": {
    "produced_kwh": 500.0,
    "consumed_kwh": 800.0,
    "imported_kwh": 300.0,
    "exported_kwh": 0.0
  },
  "timeline": [{"bucket": "...", "consumed_kwh": ..., "produced_kwh": ..., "imported_kwh": ..., "exported_kwh": ...}],
  "participant_stats": [
    {
      "participant_id": "...",
      "participant_name": "Alice Muster",
      "total_consumed_kwh": 200.0,
      "total_produced_kwh": 0.0,
      "from_zev_kwh": 150.0,
      "from_grid_kwh": 50.0,
      "has_behind_meter_generation": false
    }
  ],
  "selected_participant_id": null,
  "selected_participant_name": null,
  "zev_has_behind_meter_generation": false
}
```

For repeated names in the [management filters](2026-12-analysis-page.md),
non-anonymised `participant_stats` rows include `valid_from` (ISO date) and,
when available, `meters` (array of `{ meter_id: string, location: string }`).
Only personal assignments on the scoped meters overlapping the first through
last Swiss reading dates qualify. The personal dashboard omits both fields.

`has_behind_meter_generation` per participant and the top-level
`zev_has_behind_meter_generation` are from `SPEC-2026-behind-the-meter-generation`
§4.2/§5.2: a participant who personally held a metering point with
generation behind it (PV behind a bidirectional/production meter) for at
least one direction-compatible reading in the window is net-metered — consumers of this payload
(dashboard, annual report, MCP) suppress that participant's self-sufficiency
/ local-share rate rather than the backend, which keeps sending kWh, not a
rate. The top-level flag is true when any metering point with eligible readings in the
queryset is flagged, regardless of allocation mode.

When `participant_id` is provided, `totals` and `timeline` are narrowed to that
participant's readings and the response includes `selected_participant_name`.
If no eligible readings are attributed to them, return zero `totals`, an
empty `timeline` and a null name. Keep the selected ID and the community's
`zev_totals`.
The narrowed `totals.exported_kwh` is the participant's true grid export — the
surplus fed to the grid (`exported(t) = max(produced − consumed, 0)`, see
"ZEV-level aggregates" below) — not their total production. (Earlier revisions
reported total production here; corrected alongside the per-holder attribution
routing, ADR 0013.)

**Participant response:**

```json
{
  "summary_kind": "participant",
  "bucket": "day",
  "totals": {
    "consumed_from_zev_kwh": 150.0,
    "imported_from_grid_kwh": 50.0,
    "total_consumed_kwh": 200.0
  },
  "timeline": [{"bucket": "...", "consumed_from_zev_kwh": ..., "imported_from_grid_kwh": ..., "total_consumed_kwh": ...}],
  "has_behind_meter_generation": false,
  "zev_has_behind_meter_generation": false
}
```

`has_behind_meter_generation` here is whether the *current* participant is
net-metered in the window (personally holds a flagged meter); each entry of
`zev_participant_stats` (the Sankey/ZEV-wide breakdown) also carries its own
`has_behind_meter_generation`, same semantics as the owner response above.

Participant cards, timeline and flow use one pass over date-filtered readings
from enabled membership ZEVs. Personal totals include consumption attributed
to the account's live records (`valid_to` null or at least today), including
community shares normalized by `allocation_weight` and membership eligibility
on each reading's Swiss civil date, even without a personal meter.
Raw-reading access remains assignment-scoped. Each ZEV has its own timestamp
pool; imports and exports are calculated per ZEV before summing communities.
Names are loaded for every attributed participant, including community-only members.

Personal `total_consumed_kwh`, `consumed_from_zev_kwh` and
`imported_from_grid_kwh` equal the sum of the account's flow rows'
`total_consumed_kwh`, `from_zev_kwh` and `from_grid_kwh`, respectively; timeline
sums equal the same values. The flow combines live membership rows with
consumption into one node, labelled Total consumption when several rows consume,
and groups other records as Others. Manager drill-downs highlight only the selection.
If membership IDs are absent or empty, highlighting falls back to
`current_participant_id` (the smallest live UUID in scope); this preserves
single-record highlighting but cannot reconstruct other account-owned IDs.

Disabled-only participant scopes return zero totals, empty rows and a null
`current_participant_id`. Management access to disabled communities is unchanged.

**Local/grid energy split algorithm (timestamp-level):**

For each timestamp $t$:

0. Attribute the reading to the participant whose assignment is active on
   $t$'s civil date (`allocation.validity.civil_date`, Europe/Zurich — the
   same day the period and the tariff use, ADR 0013/0026). Readings with no
   active assignment (gap readings) are excluded from per-participant totals
   and the timeline, but remain in the ZEV-level aggregates (§"ZEV-level
   aggregates" below).
1. $\text{local\_pool}(t) = \min(\text{total\_produced}(t),\; \text{total\_consumed}(t))$
2. If $\text{total\_consumed}(t) > 0$ and $\text{local\_pool}(t) > 0$:

$$\text{from\_zev}_i(t) = \text{local\_pool}(t) \times \frac{\text{consumed}_i(t)}{\text{total\_consumed}(t)}$$

3. $\text{from\_grid}_i(t) = \text{consumed}_i(t) - \text{from\_zev}_i(t)$

This is identical to the billing engine's proportional allocation but computed
at dashboard query time rather than per-billing-period. All arithmetic is
`Decimal` end to end (fail-fast on non-`Decimal`, negative, or inconsistent
totals — see the billing-engine spec §4.3); floats appear only at JSON
serialization (hourly profile values are rounded to 4 decimals).

**ZEV-level aggregates:**

For each timestamp $t$:
- $\text{imported}(t) = \max(\text{consumed}(t) - \text{produced}(t),\; 0)$
- $\text{exported}(t) = \max(\text{produced}(t) - \text{consumed}(t),\; 0)$

These are aggregated per bucket for the timeline. Both dashboards and the
balance timeline apply the billing direction rules (§4.1) before computing
physical pools or attributing readings. Historical mismatches remain stored
and contribute no buckets or shares. Eligible readings from unassigned or
inactive meters still feed the pool (ADR 0013).

**Owner/admin computation:** summaries process readings by timestamp, including
unassigned meters in the physical pool. Assignment distributions are reused
within each Swiss civil day. All participants receive totals and flow stats;
only the selected participant needs a participant timeline. Participant stats
sort by descending consumption, then participant ID. No response cache is introduced.

**ZEV selection logic:**
- If `zev_id` provided → validate ownership for non-admin users.
- If omitted and user owns exactly 1 ZEV → auto-select.
- If omitted and user owns multiple ZEVs → return 400 requiring selection.

**Hourly profile:** `GET /readings/hourly-profile/` returns `hourly_profile`
(24 hourly local/grid averages, or null) and, when computed,
`has_behind_meter_generation`. Participant scope excludes disabled ZEVs before
selecting a community; disabled-only scopes return a null profile. With several
enabled memberships and no `zev_id`, it retains a single-community profile,
selecting the smallest enabled ZEV UUID; it does not combine communities.
Management requests require a participant selection to compute a profile.

### 5.4a Participant savings

`GET /readings/savings/` (`MeterReadingViewSet.savings`, `IsAuthenticated`)
requires the caller's own current `participant_id` and matching enabled
`zev_id`. It compares recorded purchases over `date_from` through `date_to`
with a flat `grid_chf_per_kwh` or a published `reference` and an optional
`extra_local_pct` increase. `GET /readings/managed-savings/` requires
management access and skips personal solar data. `GET /readings/savings-options/`
lists price choices and current participations with their personal consumption
meter labels. Only management can list other accounts' participations.
See [participant savings §5](2026-12-participant-savings.md#5-api-contract)
for validation, monthly results and withheld comparisons.

### 5.5 Data quality status

Below the table, Data Quality offers active managers a personal, per-community
email checkbox. A one-line hint shows only while email is off. The [scheduled gap check](2026-11-notification-center.md#61-missing-metering-days)
uses assigned, billable Swiss days, a two-day upload grace period and a longer
wait while the whole community has no new readings.
The interactive table continues to count all days in the selected range,
including unassigned days, and also reports partial days, which raise no alert.
The alert link supplies `zev`, `period_start`
and `period_end` and selects no individual meter.

Grid connection CSV imports preview on selection and require confirmation.
The [Grid meter check](2026-12-physical-zev-reconciliation.md) in Energy balance
(`/dashboard?tab=grid-balance`) supports a local comparison with statement totals and a
quarter-hour comparison with imported readings. Both check internal coverage
independently of the quality counts below.

| Method | URL | Permission | Query params |
|---|---|---|---|
| `GET` | `/readings/data-quality-status/` | `IsAuthenticated` | `date_from` (default: 30 days ago), `date_to` (default: yesterday, or `date_from` if that is later — today's readings arrive with the next import), `zev_id`, `metering_point` (both optional) |

**Response:**

```json
{
  "date_from": "2026-01-01",
  "date_to": "2026-01-31",
  "metering_points": [
    {
      "id": "...",
      "meter_id": "CH-12345",
      "participant_name": "Alice Muster",
      "has_period_assignment": true,
      "severity": "yellow",
      "data_completeness": 83,
      "days_with_data": 28,
      "partial_days": 2,
      "total_days": 31,
      "gaps": [
        {
          "kind": "missing",
          "start_date": "2026-01-15",
          "end_date": "2026-01-17",
          "duration_days": 3
        },
        {
          "kind": "partial",
          "start_date": "2026-01-18",
          "end_date": "2026-01-19",
          "duration_days": 2
        }
      ],
      "unassigned_days": 0,
      "unassigned_readings": 0,
      "assignment_overlap": false
    }
  ]
}
```

Meter selection unions manager/viewer ZEVs with the caller's current
participant assignments. The participant branch excludes disabled ZEVs;
managers/viewers and admins retain quality reads there.

**Gap detection algorithm:**

1. Check every Swiss civil date in `[date_from, date_to]` regardless of assignment.
   Only accepted `MeterReading` rows count, including zero energy. A day with no
   rows is `missing`.
2. `metering.coverage.reading_days` checks the stored resolution. Expect
   `day_length(day)` divided by 15, 30 or 60 minutes (92/96/100, 46/48/50 or 23/24/25
   on Swiss clock changes and normal days), or one reading for `daily`.
   A mixed or unknown resolution makes the day `partial`. Never infer the
   interval from timestamps, including 24 hourly values labelled `15min`.
3. Count distinct instants. A single series can alternate directions with the
   sign of the CSV value. If any instant has both directions, check IN and OUT
   separately for the day, using the smaller row count (the key is unique by
   point, instant and direction). A shortfall makes the day `partial`. A wholly
   absent direction alone causes no warning.
   The check measures counts, without validating alignment to a time grid.
4. Combine consecutive dates of the same gap `kind` into ascending ranges
   with inclusive `start_date`, `end_date` and `duration_days`.
5. `days_with_data` includes partial days. `partial_days` counts those days once
   per meter. `data_completeness = floor(100 × (days_with_data − partial_days) / total_days)`.

**Severity thresholds:**

| Completeness | Severity |
|---|---|
| 100% | `green` |
| 50–99% | `yellow` |
| 0–49% | `red` |

`severity` reflects daily *completeness* only. The Status column displays
**Complete**, **Some gaps** or **Major gaps** as text. Assignment warnings
appear below that label. A meter with complete readings and no holder
still shows **Complete** alongside a warning that its readings are unbilled.

The filter cards show the percentage thresholds beneath the meter counts.

**Reading aggregation:** one query per nonempty set of scoped meters for
the entire span, also used by invoice readiness and the period overview.
PostgreSQL uses a lateral aggregate over each point’s indexed half-open time
range between consecutive Swiss midnights. Other databases group using
`TruncDate(tzinfo=business_tz())` (ADR 0026). Each populated meter-day yields
row, distinct timestamp and IN counts plus minimum and maximum resolution.
Tests: `test_readings_are_read_in_one_query_regardless_of_meter_count`,
`test_readings_are_bucketed_by_swiss_civil_day` and `ReadingDaysTests`.

**Participant resolution:** the displayed holder is the assignment with the
latest `valid_from` among those overlapping the reviewed period — the most
recent holder within the period, not today's (one batched query).
Each point returns `has_period_assignment` (boolean), true if at least one
assignment overlaps the period. `compute_data_quality_status` derives it from
membership in `period_holder_by_mp`. With no match the API keeps the legacy
`participant_name` value `"Unassigned"`. Only an explicit false flag replaces
that field in the UI, preserving real names and compatibility with older
responses. The quality table, its sorting and the gap dialog share the display
value **No assignment** / **Ohne Zuweisung** / **Sans attribution** /
**Nessuna assegnazione** (EN/DE/FR/IT). This describes the entire period.
A partly assigned meter can still have individual unassigned readings.

**Unassigned-holder detection:** a reading whose metering point has no
assignment active at the reading's civil date is billed to nobody but
still inflates the ZEV pool (ADR 0013); that is always a misconfiguration,
not a valid state. Such readings are counted per metering point as
`unassigned_readings` plus the distinct `unassigned_days` they fall on, so
an operator can assign the meter (e.g. to an *Allgemein* / community
participant) or confirm the exclusion. Holders are resolved through the
shared `AssignmentWindows` with the same civil-date semantics as billing
(`AssignmentWindows.participant_on`), once per distinct day rather than once
per reading — assignment validity is date-granular, so day-level resolution
is exactly equivalent. `unassigned_readings` counts reading *rows*: a
bidirectional meter with `in` and `out` readings at one timestamp
contributes 2.

**Overlapping-window flagging:** `AssignmentWindows` fails fast on
overlapping windows (only possible via direct-DB edits once the model
`save()` guard rejects them). The status check catches that per metering
point, so one corrupt meter degrades to one flagged row
(`assignment_overlap: true`) while every other meter still reports — the
page never 400s wholesale. For a flagged meter, `unassigned_days` /
`unassigned_readings` are 0 (holders cannot be resolved); gap detection and
severity are unaffected.

**Frontend routes:** chart and quality are routes, not
query state — `/metering/chart` (management scope and current participants)
and `/metering/quality` (`admin`/`manager`/`viewer`, same `MeteringChartPage` mounted with `tab`). Both
share the `ProtectedRoute` shell so tab switches don't remount the page
(period/resolution persist); legacy `/metering-data?tab=quality` redirects
to the guarded quality route with `tab` stripped. The quality query only
fires on the quality tab after period/scope readiness and explicit meter
resolution, with a selected management community and `zev_id`.
`ScopeGuard` handles community loading, failures and empty scope before the
tab controls and content. An empty filtered result links permitted readers
to `/metering/points`; only admins and managers can add points. Points without
readings appear under Major gaps.

The Status header sorts worst severity first (red, yellow, green) on its first click.
Overlapping assignments and readings without a holder
link writers to `/metering/points?search=<encoded meter ID>`. Each link’s
accessible name includes the meter ID. Search can match multiple rows. Read-only users
see the warnings as text. Severity filters omit empty groups and disappear
when there is only one group, except that an active filter remains available
to clear, including when it has no matches. If the response has no points,
the empty state offers to clear the active severity filter.

The Data gaps header sorts by the sum of `gaps[].duration_days` (zero for
no gaps), descending on the first click. `frontend/tests/metering-default-selection.test.ts`
covers total days versus gap count and points without gaps.

Import previews and skipped-row details provide raw-value header sorting. Retained corrections sort over the complete loaded array before their 50-row pagination; Values sorts by numeric `new_energy`, and source row/interval identities and truncation warnings remain intact.

Frontend raw daily totals support header sorting over the complete loaded period before pagination (date, numeric import/export and reading count); expanded day identity is retained. The fixed hour/minute grid and server-paginated held-reading stream keep their chronological layout. Raw days, held readings and correction history use the shared paging controls. Sorting and paging are specified in [management-page design §7.2](2026-04-frontend-management-page-design.md#72-information-architecture-rules).

**Gap details:** for points without gaps the Data gaps column shows a dash
with **Complete** for screen readers. For every point with gaps (including
a single range), it shows a button whose
text lists nonzero missing and partial day counts separately
(`meteringGapDays`). Its accessible name adds the meter (`showGapsFor`).
**Complete days** displays integer `data_completeness`, including `0 %`.
The bar stays 80 px wide. Percentages use right-aligned tabular digits
in a space beside the bar wide enough for `100 %`.
The filter hints use the same percentage format.
`frontend/src/features/meteringPoints/MeteringGapsModal.tsx` opens a
`FormModal` (size `xs`) titled **Data gaps**, with the dialog's focus trap,
Escape handling, labelled close button and focus return to the button that
opened it. It has no list beside it, so SPEC-2026-10-ui-patterns §5 rule C
makes it a dialog (not a pane or an inline section), which keeps the modal
interaction the former Mantine `Drawer` had. It displays the meter
ID, the period's holder (`participant_name`), the selected period, and the first three
`mp.gaps` ranges with localized dates (`formatShortDate`) and pluralized
`duration_days` labelled by kind. The **N more gaps** toggle reveals all remaining
ranges and can collapse them again. The dialog reads the existing quality
payload; it makes no API request. Selection is resolved by ID against the
current payload and cleared as soon as it no longer resolves: on tab,
community, period, meter or severity changes, and when a refetch removes the
point or its gaps — a later refetch restoring them does not reopen it.
The expansion state lives in the dialog body, which is keyed by `point.id`, so
it resets on a different point and on close and reopen.
**Go to imports** clears selection and navigates to `/metering/imports` via
`updateParams`, removing legacy `tab` while retaining period, meter, severity,
other query parameters and hash. It links to the shared import history; upload permissions
remain in `ImportsContent`. Writers see `importGapsHint`. Viewers see
`importGapsHintViewer` asking them to contact a manager.

**URL period state:** `MeteringChartPage` uses `useBillingPeriodParams` for its period
from canonical `?period_start` + `?period_end` parameters. Legacy metering
links using `?from` + `?to` remain readable when neither canonical key is
present; if either canonical key is present, that pair takes precedence and
the two formats are never mixed. Every selector change writes the canonical
pair back into the URL (`replace`) and removes the legacy keys. The URL is
authoritative for any calendar-valid, ordered range — cockpit/attention links
arrive as whole aligned periods, while user-picked custom ranges (including
dates not aligned to the billing interval) survive navigation and
metering-point changes verbatim. Only malformed input falls back: missing,
non-ISO, impossible dates (e.g. `2026-02-30`) or a reversed range reset to the
[current Swiss billing period](2026-09-swiss-civil-time.md#period-defaults-and-shortcuts).
Explicit dates stay fixed. The community's earliest billable period (see the
navigation-regroup spec §7 floor rule) disables the previous-period button at
the boundary. This floor limits period navigation; it does not clamp a valid
custom URL range to the aligned floor.

Management period queries wait for the selected ZEV record and its interval;
participants retain the monthly fallback without needing a management-only
ZEV record. Valid custom ranges remain unchanged on community/interval
switches. URL edits retain unrelated filters and the hash. The meter selection
also follows the URL on navigation: requests with an explicit meter selection
wait for the current scope's meter list; unfiltered quality remains independent
of that list's fetch state. An unavailable meter (or a whole-ZEV sentinel outside
management scope) is cleared only after that list resolves. A cached list and
chart/quality data survive failed refetches, with an error notice; meter-list
failure has Retry. Import history does not request the meter list or period
data.

**Default chart selection:** without `?metering_point=`, the Chart tab derives a
selection (`defaultMeterSelection`) and never writes it to the URL, so links
stay role-neutral and explicit-meter cleanup is unchanged. Management readers
(admin, manager, viewer) with a selected community get the whole-ZEV total
(`__zev_total__`): it is requested without waiting for the meter list but
shown only once that list has resolved (or failed), with a skeleton until then,
so an empty community never flashes a chart. A participant gets their only
meter in the selected community once the list resolves (skeleton until then),
and no selection with several (placeholder option and the `noPointSelected`
empty state); the empty placeholder option is offered only while nothing is
selected. A resolved empty meter list replaces the chart with `noMeters`
(management, linking to `/metering/points`) or `noOwnMeters` (participant),
hides the meter selector and stops the chart query. An explicit
`metering_point` always wins; Data Quality keeps "all metering points" when none
is given.

For a participant with a single point, the chart shows **Metering point**
and its value as a definition list. The value wraps and includes the same
ID, type and inactive indication as an option. Several points keep
the selector. Management readers can still switch between a single point
and the total. For a whole-community total with available points the selector references the
adjacent raw-readings hint via `aria-describedby`. A single point replaces
the hint with the raw table below the chart.

**Chart resolution.** Hourly, daily (default) and monthly totals are available
for any period. The choice survives date changes. The summary counts intervals
with readings and reports their average consumption and highest total.
Hourly details include the Swiss UTC offset to distinguish repeated hours.

**Chart density.** Grouped bars switch to lines when the bars would be too
narrow. The chart flags missing intervals, omits them from the axis and breaks
lines at gaps. Production or feed-in stays visible if positive anywhere in the
period. The initial request still fetches every bucket. To support long hourly
periods beyond the former 31-day limit, the chart limits tick labels and
retains the extremes of both series where multiple readings share a pixel.
Zooming reveals individual readings.

**Chart zoom.** With three or more readings, drag in either direction or use
**Select range** to choose the first and last readings without dragging.
A drag previews the range. Escape or lost capture cancels it. Taps and small
movements leave the zoom unchanged. Vertical scrolling remains available.

Zoom buttons halve or double the visible count around the centre (round up,
minimum two). Arrows move by one window. The toolbar announces the range and
**Show all** restores the full view. Zoom makes no request and leaves the URL,
summary and raw table unchanged. Changing community, meter, dates, resolution
or the number of returned buckets resets zoom.

Import history is the third tab of the same hub —
`/metering/imports` renders `MeteringChartPage tab="imports"`, which
mounts `ImportsContent` (header-free body shared with `ImportsPage`, `PeriodSelector` hidden on
that tab); admin, manager and viewer reads, with imports/deletes restricted to
`canWriteSelectedCommunity` (admin, or a manager of a non-disabled community). The standalone nav entry is gone; the
legacy `/imports` alias still redirects with its query preserved.

### 5.6 Import endpoints

The [SDAT inbox API](2026-12-sdat-reception.md#3-api-and-delivery) uses its own
`/sdat-intakes/` sessions, status and asynchronous completion. The endpoints below
are synchronous.

| Method | URL | Permission | Description |
|---|---|---|---|
| `POST` | `/import/csv/` | `IsAuthenticated, HasZevAccess` | CSV/Excel import (multipart form data) |
| `POST` | `/import/sdatch/` | `IsAuthenticated, HasZevAccess` | SDAT-CH XML import (multipart, requires `zev_id`) |
| `POST` | `/import/preview-csv/` | `IsAuthenticated, HasZevAccess` | CSV preview (audited, no reading changes) |
| `POST` | `/import/detect-csv/` | `IsAuthenticated, HasZevAccess` | Suggest wizard settings from the file content (§4.3.1) |

All import endpoints use `MultiPartParser` and `FormParser`.

**CSV import form fields:**

| Field | Required | Description |
|---|---|---|
| `file` | Yes | Upload file |
| `zev_id` | **Yes** | Target ZEV UUID (validated before parsing; missing → 400, bad UUID → 400, unknown → 404, foreign-owned for non-admin → 403) |
| `col_meter_id` | No | Column name/index for meter_id |
| `col_timestamp` | No | Column name/index for timestamp |
| `col_energy_kwh` | No | Column name/index for energy |
| `col_direction` | No | Column name/index for direction; accepts `in`/`out` or an OBIS code, and applies to both format profiles |
| `col_energy_start` | No | Column name/index for first energy value (`daily_15min`) |
| `has_header` | No | `true`/`false` (default `true`) |
| `delimiter` | No | CSV separator (default `,`) |
| `format_profile` | No | `standard` or `daily_15min` |
| `timestamp_format` | No | Python strftime string |
| `timestamp_timezone` | No | `Europe/Zurich` (default) or `UTC`; any other value → 400 `timestamp_timezone must be one of Europe/Zurich, UTC.` |
| `timestamp_position` | No | `start` (default) or `end` for the standard profile (§4.1.3); any other value → 400 `timestamp_position must be one of start, end.` |
| `interval_minutes` | No | Daily-profile interval in minutes (§4.1) |
| `standard_interval_minutes` | No | Explicit standard interval, 15, 30 or 60 minutes (§4.1.2). Omit or leave blank for automatic detection |
| `values_count` | No | Interval columns per row (default `96`) |
| `overwrite_existing` | No | `true`/`false` (default `false`) |
| `source_unit` | Unless every series has an override | `interval_kwh` or `average_kw` |
| `series_units` | No | JSON object from preview series keys to source units |
| `confirmation` | Upload only | Signed string from the same file and settings |

**CSV preview form fields:** omit `confirmation`. Send the other import fields, including
the required `zev_id` and optional `overwrite_existing` (default `false`).
With overwrite enabled, daily duplicate rows remain valid; malformed values
and missing meters still block the wizard.

**CSV caller migration.** Every CSV/XLSX client must first POST the file and
settings to `preview-csv/`. Read the 200 response, resolve errors and missing
meters and review the totals. POST the identical file, filename, community,
mapping, units, interval, timestamp and overwrite settings to `csv/` with
the returned `confirmation`. One request covers one file.

| Upload response | Side effects and next step |
|---|---|
| 201, new log | Inspect `csv_decision.rejected` and `errors`. An invalid file submitted without approval can create a rejected log with every row skipped. Correct the file and preview again. A valid import may skip duplicates. |
| 400 `unit_confirmation` | An otherwise valid upload lacks a preview. Request one. |
| 409 `unit_confirmation` | Approval expired, inputs or prior readings changed, the original log was deleted or a write collided. Reload the preview. |
| No reliable response | Retry the exact upload with the same token within 30 minutes. A consumed token returns 200 with the original log and repeats no side effects. |

Confirmation errors write a failed audit event without an import log, manager
notification or reading changes. An unknown meter blocks the file. A late
collision rolls back all readings, provenance and invoice flags.
Malformed unit parameters return 400. Invalid column mappings, profiles and
timestamp formats produce preview errors with `row: null` and empty
`preview_rows`. Audit an unsupported profile as `invalid`.

**SDAT-CH import form fields:**

| Field | Required | Description |
|---|---|---|
| `file` | Yes | Upload file |
| `zev_id` | Yes | Target ZEV UUID |

**Response:** `201` with `ImportLog` serialized as JSON.

### 5.7 Import logs

| Method | URL | Permission | Description |
|---|---|---|---|
| `GET` | `/import-logs/` | `IsAuthenticated, HasZevAccess` | List import logs |
| `GET` | `/import-logs/{id}/` | `IsAuthenticated, HasZevAccess` | Retrieve single import log |
| `DELETE` | `/import-logs/{id}/` | `IsAuthenticated, HasZevAccess` | Delete a single import log and all readings in its `batch_id` |
| `POST` | `/import-logs/bulk-delete/` | `IsAuthenticated, HasZevAccess` | Delete the exact reviewed set in the writable scope, optionally by creation period |

**List payload:** `reading_changes` and `csv_decision` are omitted and deferred from the database
query; upload responses and detail retrieval retain the bounded evidence array.
The protocol displays one source unit decision inline and groups multiple decisions in a disclosure. It loads both fields in `CorrectionHistory` when it opens (correction
history, §8.4); CSV logs use the same event shape with `promoted: false` and no
`source_document_id`.
Deletion eligibility is computed directly from persisted counters.

**Queryset scoping:**
- `admin` → all import logs.
- otherwise, reads → logs of ZEVs the caller holds a manager or viewer grant for, OR `imported_by == user`; deletes (single and bulk) → logs of ZEVs the caller manages, OR logs it imported that belong to no ZEV (#761).
- Before deletion, managers must also manage every community reached through
  the batch's billable and held rows, including legacy logs without a ZEV.
  Disabled communities reject the entire selection with 400; admins are exempt.

**Deletion semantics:**
- Single and bulk deletion obey the [disabled-ZEV rules](2026-03-community-and-access.md#45-write-scoping-zevscopedquerysetmixin), preserving all selected logs and readings on refusal.
- An import is deletable only when it added values without replacing prior
  billable or held data. Replacement is read from persisted counters —
  `rows_overwritten` for billable slots, `result_counts.quarantine_overwritten`
  for held slots — so protection survives promotion and import-batch
  reassignment. A log with zero billable overwrites may still be protected
  because it replaced held data. Malformed persisted replacement counters
  protect the import rather than being treated as zero replacements.
- Both endpoints return **400** with `{code, error}` and change nothing when
  any selected log is protected: `overwrite_import_protected` ("Imports that
  overwrote readings cannot be deleted. No imports were deleted.") for
  billable replacements, `quarantine_replace_protected` ("Imports that
  replaced held readings cannot be deleted. No imports were deleted.") for
  held-only replacements. The entire bulk operation is rejected without
  deleting any log or reading; this is not a rollback API and previous values
  are not restored.
- An unprotected single-log delete removes the selected `ImportLog` and all
  `MeterReading` **and** `QuarantinedReading` rows with
  `import_batch == batch_id`. Deleting a held-only batch removes its held
  rows, so no orphaned held data remains to affect later delivery selection;
  re-importing the same delivery afterwards is held again, not skipped.
  Promoting a held row deletes the quarantine predecessor at import time, so
  deleting the earlier held log afterwards removes zero rows while the
  promoting billable log stays deletable as an additive import.
- Every `ImportLog` carries structured deletion eligibility for the UI:
  `deletable: boolean` and `deletion_protection_code:
  'overwrite_import_protected' | 'quarantine_replace_protected' | null`
  (typed in `frontend/src/types/api.ts`). Delete responses return
  `deleted_logs`, `deleted_readings`, `deleted_quarantined_readings` and
  `deleted_slots_truncated`.
- Deletion evidence for invoice-impact consumers: the audit events
  (`import_log.delete`, `import_log.bulk_delete`) carry the per-ZEV counts
  plus `deleted_slots` — the removed slots as `{metering_point, meter_id,
  timestamp, direction, energy_kwh, stream: billable|held}`. The collector
  locks captured reading rows and retains up to 20 slots per community
  (`DELETION_EVIDENCE_CAP = MAX_AUDIT_LIST_ITEMS`). The community event and
  the response mark `deleted_slots_truncated` when more slots exist. Deletion and
  its audit events commit together, so an audit failure rolls back the deletion.
  `metering/deletion.py:collect_deleted_slots` collects the evidence;
  `protection_code` defines replacement protection.
- CSV import runs in one transaction, publishing its readings and finalized overwrite count together. The successful log is created inside that transaction, so no half-finished import is ever visible or deletable. An unexpected failure rolls everything back and is then recorded as a separate failed-attempt log outside the transaction, before an `ImportFileError` propagates (400 with an actionable message, never an untraced 500). Deletion freezes the visible selection, locks its logs in primary-key order, checks protection, and deletes only that selection in one transaction.
- Migration `0005_importlog_rows_overwritten` backfills the count from exact `Overwrote N existing readings.` notes in both legacy `errors` and newer `warnings`; other logs keep zero. The field is exposed by the import-log serializer and represented by `ImportLog.rows_overwritten: number` in TypeScript. Counts include repeated energy or resolution changes within the same file, so those overwrite imports are protected too. Identical reimports leave existing batch ownership intact.
- The frontend disables the protected row's delete action, explains the policy in its protocol and bulk-delete dialog, and maps server rejections to the same localized message. The bulk dialog additionally lists the blocking protected imports (filename + creation time) and disables review/confirmation while any is in scope; the server stays authoritative. Correct a protected import by uploading corrected readings with overwrite enabled. (`quarantine_replace_protected` is mapped to its own localized message in the protocol and bulk-delete dialogs, in all four languages.)
- `ImportLog` is read-only in Django admin (no add/change/delete): deletion, with its overwrite protection and batch cleanup, happens only through the application's protected workflow. Whole-ZEV deletion still removes the community's meters, readings and logs together.
- Bulk deletion requires `mode` (`reviewed_all` or `reviewed_period`) and
  `reviewed_imports`, an unordered array of `{id, batch_id}` UUID strings with distinct
  log IDs. An empty list matches only an empty selection. Missing or invalid reviews
  return 400 `import_review_required`. Older servers reject these modes. Never retry
  with `all` or `period`, which remain the response and audit values only.
- An absent, null or empty `zev_id` selects the caller's writable scope. Otherwise it
  must be a UUID string. `reviewed_period` requires inclusive Swiss creation dates
  `date_from` and `date_to` via `period_window`. Invalid or overflowing dates and
  reversed ranges return 400. `reviewed_all` ignores dates.
- Match the complete selection before locking, on the locked logs and after billing
  locks and access refresh. A changed set returns 409 `import_selection_changed`
  without deletion or audit, even if only a batch ID changed.
- The UI requires a selected ZEV. Table filters do not narrow the selection.
  Show matching filenames and times. Refresh incomplete or duplicate history.
  Disable review and confirmation for protected or empty selections, reversed dates,
  or a pending, paused or failed refresh. Freeze the reviewed pairs and scope during
  submission. Never queue or replay deletion. A conflict preserves dates, invalidates
  the review and refreshes history, with inline retry on failure.
- Both endpoints write an audit event (`import_log.delete`, `import_log.bulk_delete`) per affected ZEV. Log counts follow the original log's ZEV; reading/held counts and sampled `deleted_slots` follow the point's current ZEV, including legacy moved history. Before locking, deletion checks management access to every affected community. After the billing locks, it refreshes the caller's role and active status, discards cached grants, rechecks access and reloads the communities. Lost management access returns 403. A disabled community blocks non-admin deletion with 400. Each event carries only its community's evidence. Samples are capped at the audit list limit (20), with `deleted_slots_truncated`; invoice attribution uses complete distinct slots independently. The request's `zev_id` never supplies audit attribution; no-op bulk deletes and unscoped logs produce unscoped metadata without another ZEV's reading details.
- Delete responses return counts for deleted logs, billable readings and held readings (`deleted_logs`, `deleted_readings`, `deleted_quarantined_readings`); bulk deletion also returns `timezone: "Europe/Zurich"` (also in its audit metadata); the frontend invalidates both import-log and metering queries so charts/quality refresh.

---

## 6. Actors, permissions, and ZEV scope

### 6.1 Readings queryset scoping

| Role | Visible readings |
|---|---|
| `admin` | All readings |
| manager / viewer grant | Readings for meters of ZEVs the caller holds a grant for (writes: managed ZEVs only) |
| participant link | Readings with an assignment for the same meter whose `participant.user = user`, on a current participant row (`valid_to` null or ≥ today), and whose validity window contains the reading's civil date |

`MeterReadingViewSet` aliases `reading_day` with
`TruncDate("timestamp", tzinfo=business_tz())` (`_scope_by_relation`) and
leaves the grant branch to `ZevScopedQuerySetMixin`; its participant branch
(`_participant_q`, unioned with the grant branch) is a correlated `Exists`
over `MeteringPointAssignment`: `metering_point_id` equals the outer
reading's meter, `participant__user` equals the caller, `valid_from <=
reading_day`, and `valid_to IS NULL OR valid_to >= reading_day`. All conditions
must match the same assignment. This avoids implicit Zurich date conversion
and avoids multiplying aggregate sums or reading counts when a holder has
multiple assignments to one meter.

Both assignment bounds are inclusive; a null end is open-ended. Readings
before/after the caller's windows and in assignment gaps are excluded.
Multiple noncontiguous windows authorize only their union, without granting
access to intervening holders. Assignment allocation mode does not change
holder access. The shared `scope_queryset()` still applies `?zev_id=` after
role scoping, so that filter can only narrow visibility. Generic reading
routes are read-only; raw-data and chart-data retain their response shapes.

### 6.2 Permission summary

| Action | `admin` | `zev_owner` | `participant` |
|---|---|---|---|
| List/read readings | All | Own ZEV | Own assignment windows |
| Generic reading writes | No (405) | No (405) | Not supported |
| Chart data, raw data and individual readings CSV | Yes | Yes | Only readings within own assignment windows |
| Dashboard summary | Yes (with `zev_id`) | Yes (own ZEV) | Yes (own data, different response shape) |
| Data quality status | Yes | Yes | Yes (own meters) |
| CSV/SDAT-CH import | Yes | Yes | No (403) |
| Preview CSV | Yes | Yes | No (403) |
| List import logs | Yes | Own ZEV / own imports | No (403) |

---

## 7. Timezone policy

Per ADR 0026 (superseding ADR 0007), metering timestamps are stored as UTC
instants, and every calendar question — which day, hour, weekday or month a
reading belongs to — is answered in Europe/Zurich (`settings.TIME_ZONE`) through
`allocation.validity` (`business_tz`, `civil_date`, `wall_clock`, `day_length`,
`period_window`). A civil day is 23, 24 or 25 hours long.

**Query boundary construction:** date parameters (`date_from`, `date_to`) are
converted to local-midnight instants via `allocation.validity`:

```python
start, end = period_window(date_from, date_to)
# Filter: timestamp >= start AND timestamp < end
```

A lone `date_from`/`date_to` still filters one-sided
(`period_start_dt`/`period_end_exclusive_dt`); both parameters are optional
wherever the endpoint documents them as such. This avoids Django's `__date`
lookup, whose result depends on the connection timezone rather than the helper.

Bounds derived from the readings themselves follow the same rule: the
dashboard's assignment window takes `civil_date()` of the earliest and latest
reading timestamp (`metering.analytics._dashboard_readings`), never the UTC date of
those instants — otherwise a reading after local 22:00/23:00 would put the
window one day early and drop the assignment holding it.

**Import normalization:**
- Timezone-aware timestamps → converted to UTC.
- Naive CSV/Excel timestamps → wall-clock time in the import's
  `timestamp_timezone` (default Europe/Zurich), §4.1.1.
- Both SDAT-CH E66 schemas require UTC with a trailing `Z`. The standalone
  timestamp helper also accepts explicit offsets and rejects naive values.

**Legacy data:** readings imported from offset-less files before ADR 0026 are
stored as "Swiss wall clock labelled UTC". `python manage.py reanchor_readings`
moves selected legacy batches to the real instant (dry run by default); see
`2026-09-swiss-civil-time.md` §6.3.

---

## 8. Serialization

### 8.1 MeterReadingSerializer

| Fields | Mode | Notes |
|---|---|---|
| All model fields | Read-only | `fields = "__all__"`; `read_only_fields` contains every model field |

### 8.2 ImportLogSerializer

| Fields | Mode | Notes |
|---|---|---|
| All model fields | Read-only | `fields = "__all__"`; logs are created by import workflows, never public CRUD |
| `zev_name` | Read-only | `zev.name`, for history/protocol display |
| `imported_by_display` | Read-only | `get_full_name() or username or email`, for history/protocol display |

The list endpoint uses `select_related("zev", "imported_by")` so the display
fields cost no extra queries.

### 8.3 Frontend types

```typescript
interface ImportError {
  row: number | null
  error: string
  code?: string
  meter_id?: string | null
  direction?: 'in' | 'out'
  day?: string
}

type CsvUnit = 'interval_kwh' | 'average_kw'
type CsvUnitHint = 'kwh' | 'kw' | 'conflict' | 'unsupported' | null
type CsvFileUnits = { sourceUnit?: CsvUnit; seriesUnits?: Record<string, CsvUnit> }

interface CsvSeries {
  key: string
  meter_id: string
  direction: 'in' | 'out' | null
  unit: CsvUnit | null
  header_unit: CsvUnitHint
}

interface ImportLog {
  id: string
  batch_id?: string
  zev?: string                   // always the validated target on import
  zev_name?: string | null       // display field from the serializer
  imported_by?: number | null
  imported_by_display?: string | null  // display field from the serializer
  filename: string
  rows_total?: number
  rows_imported: number
  rows_overwritten: number
  rows_skipped: number
  source: string
  errors?: ImportError[]
  warnings?: Array<{ row?: number | null; warning: string }>  // SDAT-CH warnings carry no row
  timestamp_timezone?: 'Europe/Zurich' | 'UTC' | ''  // '' = imported before ADR 0026
  timestamp_position?: 'start' | 'end' | ''  // '' = not a standard CSV import, or imported before the setting
  created_at: string
  result_status?: '' | SdatResultStatus  // '' = CSV/manual/legacy
  result_counts?: SdatResultCounts       // created/overwritten/held/promoted/duplicate/stale/excluded/rejected/quarantine_overwritten
  issues?: SdatIssue[]                   // stable codes + params, never parsed from prose
  csv_decision?: {
    rejected?: boolean
    series?: CsvSeries[]
    interval_minutes?: number | null
    mapping?: Record<string, number | null>
    format_profile?: 'standard' | 'daily_15min'
    overwrite_existing?: boolean
  }
  reading_changes?: SdatReadingChange[]  // committed billable-slot changes (invoice-impact consumers)
  source_delivery?: SdatDelivery          // delivery vs block identity, creation, reason, sender/receiver
  deletable?: boolean
  deletion_protection_code?: 'overwrite_import_protected' | 'quarantine_replace_protected' | null
}
```

interface ImportPreviewRow {
  row: number
  meter_id: string | null
  metering_point_exists: boolean
  meter_type?: string | null
  timestamp?: string | null
  interval_start?: string | null    // standard profile: stored interval start, null while unknown
  energy?: string | null
  existing_data?: boolean
  directions?: string[]             // reading directions this row would import ('in' / 'out')
  interval_minutes?: number
  values_count?: number
}

interface ImportPreviewResult {
  check_profile_width?: boolean
  series?: CsvSeries[]
  confirmation?: string
  samples?: Array<{ row: number; meter_id: string; timestamp: string; direction: 'in' | 'out'; source: string; unit: CsvUnit; energy_kwh: string }>
  total_kwh?: Record<'in' | 'out', string>
  change_kwh?: Record<'in' | 'out', string>
  interval_warning?: { meter_id: string; direction: 'in' | 'out' }
  suggested_timestamp_position?: 'end'  // read as starts, but covers whole days only as ends (§4.1.3)
  interval_minutes: number | null
  rows_total: number
  preview_rows: ImportPreviewRow[]
  summary: {
    existing_metering_points: number  // unique meters over the whole file that exist in the target ZEV
    missing_metering_points: number   // unique meters over the whole file that are missing in the target ZEV
    rows_previewed: number            // display-row cap (max_rows, currently 30)
    rows_skipped_existing: number     // rows skipped because every slot already exists
    readings_existing: number         // exact matches in validated rows (§4.3)
  }
  missing_meter_ids: string[]         // sorted distinct missing IDs over the whole file, capped at 50
  errors: ImportError[]
  timestamp_timezone: 'Europe/Zurich' | 'UTC'
  timestamp_position: 'start' | 'end' | ''  // '' for daily_15min
  rows_skipped_dst_gap: number        // zero-energy rows in the spring DST gap, skipped (not errors)
}

interface ChartDataPoint {
  bucket: string
  in_kwh: number
  out_kwh: number
}

interface RawMeteringDailyRow {
  date: string
  in_kwh: number
  out_kwh: number
  readings_count: number
}

interface RawMeteringReading {
  timestamp: string
  direction: 'in' | 'out'
  energy_kwh: number
  resolution: string
  import_source: string
  condition: string      // stored SDAT-CH code: '' unflagged, '56' estimated
}

type DataQualitySeverity = 'green' | 'yellow' | 'red'

interface MeteringPointDataQuality {
  id: string
  meter_id: string
  participant_name: string
  has_period_assignment: boolean
  severity: DataQualitySeverity
  data_completeness: number
  days_with_data: number
  partial_days: number
  total_days: number
  gaps: Array<{ kind: 'missing' | 'partial'; start_date: string; end_date: string; duration_days: number }>
  unassigned_days: number
  unassigned_readings: number
  assignment_overlap: boolean
}

// Dashboard responses discriminated by summary_kind:
type MeteringDashboardSummary =
  | ZevOwnerDashboardSummary    // summary_kind: "zev"
  | ParticipantDashboardSummary // summary_kind: "participant"
```

### 8.4 Import protocol and deletion UI

`ImportsContent` also mounts the optional [SDAT inbox](2026-12-sdat-reception.md#frontend-reception-on-the-import-history-page).
Completed readings deliveries can open their protocol from the selected community’s history.
A rejected import shows the protocol outcome in the inbox. C40 never creates a readings protocol.

`ImportHistoryTable` has one **New Import** entry for a writer. It is the
empty-state action when there are no logs. If the last log disappears, an
active filter can still be cleared. With logs, the toolbar offers filename
search, **New Import** and the quieter **Delete imports**. The source
filter appears for multiple sources or an active source selection. A filter
matching nothing leaves the controls in place and shows `pages.imports.noRows`.
Bulk deletion still uses the selected
community and deletion interval independently of those table filters.
A viewer can filter and open a protocol but gets neither write action.
`ImportWizardModal` stays `xl`, with the preview table (seven columns for standard files, six for daily profiles) in its own
scrolling area ([sizing decision](2026-10-ui-patterns-and-component-catalog.md#64-pages-and-longer-workflows)).
While loading, **Load Preview** stays focusable with `aria-disabled` and no
click handler. `previewInFlight` guards rapid activation before the pending
state renders and resets when the request settles. Invalid settings still
disable the button natively. Each table has a scrollable region with
`tabIndex={0}`. Its `aria-label` combines
the translated Preview text and filename. Repeated filenames include their
position in both the heading and region name. In `import-units.spec.ts`, Tab
and arrow keys reach the last column of both layouts at 1440, 400 and 320 px.
Separate cases cover repeated activation, moving focus during loading and
invalidation after a unit change.

`ImportProtocolModal` renders SDAT-CH logs from the structured contract
only (`frontend/src/features/imports/sdatOutcome.ts`): the outcome text
from `result_status` (`accepted` / `held` / `unchanged` / `rejected`, plus
`correctionOnly` for accepted overwrites with zero created rows), nonzero
observation counters from `result_counts` (promotion shown as a subset with
an explicit note, never added on top), delivery identity from
`source_delivery`, and one row per `issues[]` entry with the translated message
for its stable code (`pages.imports.issues.<code>`) plus structured params
(meter/block/position/document/delivery/counts). Optional `detail_code` selects
a more specific translation (`pages.imports.issueDetails.<detail_code>`);
unknown subtypes fall back to the general code translation. Translations include the
supported E66 editions, document ID length, status, reason, unit and resolution requirements. Unknown codes use
a translated fallback naming the code. Original `issue.message` diagnostics
remain in the API log and are neither rendered nor parsed into state. Older
logs without structured details show the general translated finding.
Logs without `result_status`
(CSV/legacy) keep the row-totals/notes/skipped-reasons rendering.

The protocol shows optional structured diagnostics from the log JSON.

- Header/root: `element`, `document_type`, `status`, `creation`, `root_element`, `namespace`.
  The role and sector details include the supplied `sender_role` or
  `business_sector` with a translated label in all four languages.
- XML/parser/schema: `xml_line`, `xml_column`, `xml_path`, `xml_error_type`, from lxml’s last error when available. The document ID check uses the element’s source line.
- Interval/resolution/positions: `interval_start`, `interval_end`, `resolution`, `resolution_unit`, `expected_positions`, `missing_count`. The `missing` array remains capped at 50; `missing_count` retains the total.
- Energy/limits/conflicts: `volume`, `volume_limit`, `condition`, `meter_type`, `other_block_id`, `size_bytes`, `limit_bytes`, alongside existing block/source identifiers. Volume strings preserve the supplied decimal representation; incoming conflict `creation` is an ISO timestamp.

`size_bytes` uses the upload's size metadata when available; bounded-read
overflow reports only `limit_bytes`, not a total inferred from a partial read.

Diagnostic subtypes are `wrong_namespace`, `aggregated_data`, `imbalance_data`
for `unsupported_root`; `invalid_timestamp`, `empty_interval`,
`non_minute_interval` for `invalid_interval`; and `invalid_number`,
`negative_volume`, `volume_out_of_range` for `invalid_volume`. Older logs are
not backfilled. The frontend localizes field labels and known meter types,
retaining supplied identifiers and values. It never parses English diagnostics.

**Notification links.** A scoped import notification selects its community
before opening the protocol. `ImportsContent` matches the `import` parameter
against that community's history when `location.state.notificationScope.path`
matches the current path and query.
A missing or mismatched log shows the existing unavailable warning after
refresh. Ordinary correction links still resolve across all readable logs.

**Correction history** (`CorrectionHistory.tsx`): opening a protocol lazily
fetches `GET /api/v1/metering/import-logs/{id}/`; the list still omits
`reading_changes`. The protocol uses the named `xl` dialog size. Detail data stays fresh for one minute and shares the
existing `metering` prefix invalidation. Pages mount at most 50 events by
slicing the loaded array; this does not reduce database reads or JSON transfer.
Upload-result protocol navigation preserves partial/rejected wizard drafts
without a discard prompt; leaving the page still requires confirmation.

Each event shows meter, Swiss interval timestamp with UTC offset, direction,
change kind, energy in kWh, promotion and source document. Where recorded,
the event shows the old and new resolutions. Resolution-only events show the
unchanged kWh once. Null old energy means no previous value. Promotion means
a held observation became billable. The history displays retained evidence.
The filename heads the protocol, with community, import time and source in one
context line. Successful outcomes, including corrections and held values, are
neutral; only rejected imports use error colouring. The history follows the
outcome. Counts and always-visible technical facts sit side by side on wide
screens and stack on phones; findings and current held observations follow.
Outcome, finding and change-kind labels use plain text without decorative
icons or badges; informational findings omit a repeated severity prefix.
Structured diagnostic parameters remain visible with their finding.
The history table omits sort controls for fewer than two filtered rows; protected
imports omit **Delete import**. Deletable rows show a trash icon named for the
file or import timestamp.
Closing a protocol opened from the history table returns focus to its
**Open protocol** button if the button is still present.
Import screens and dialogs render error/warning/information notices as plain
feedback, without coloured banner backgrounds; retry actions remain usable.

The retained count includes zero. Metadata-only histories say no energy-value
changes occurred **in the retained history**. Empty, untruncated
`result_status: unchanged` logs say no reading changes; other empty/legacy
histories only say no detailed history was recorded. `READING_CHANGE_CAP`
remains 10 000: `reading_changes_truncated` is boolean, so the omitted count is
unknown. Its warning remains visible even with no events or a failed detail
request when list data already supplies the flag. Pagination cannot recover
discarded events; complete retention requires a separate persistence change.

Initial detail failures show an unavailable message and retry. A failed
background refresh keeps cached history with a warning and retry, except
401/403/404 responses discard it until a successful read. Cancelled requests
cannot purge later cached data. Retry is unavailable while fetching. Invoice
links focus and scroll to the section after loading only if focus is still on
the document or dialog container; an operator's control focus is preserved.

When `result_counts.held > 0`, the protocol opens `HeldReadingsPanel` filtered
to `log.batch_id`, without a disclosure toggle. It labels these as remaining
held observations and distinguishes their current state (§5.3.1) from the
historical import counters, including when no rows remain.

Batch upload (`ImportsPage.handleUploadOutcomes`) treats a rejected 201 log
like a thrown 413/429 failure: the file stays selected for retry while
successful files are cleared, its protocol opens, and one rejected file does
not undo another file's import. Deletion gating mirrors
`metering/deletion.py::protection_code` client-side
(`importLogProtectionCode`): both `overwrite_import_protected` and
`quarantine_replace_protected` omit the row’s delete menu, explain themselves in
the protocol, and block bulk deletion all-or-nothing before dispatch; the
server stays authoritative. The existing upload/protocol flow is kept — no
preview or quarantine dashboard.

---

## 9. Observability, auditability, and security

- **Import audit trail:** every import creates an `ImportLog` with batch ID,
  row counts, per-row errors, filename, and user.
- **Batch grouping:** `import_batch` UUID on each reading links it back to its
  import log for traceability.
- **Scope enforcement:** reading visibility is enforced via queryset scoping;
  import endpoints require `HasZevAccess`.
- **Quality and held diagnostics:** the read-only contracts are in §5.3–§5.3.1.
- **Non-destructive defaults:** imports skip duplicates by default; overwrite
  must be explicitly opted into.
- **Error isolation:** report CSV and Excel errors per row. A malformed row
  prevents confirmation and rejects the entire file.  Malformed XML in SDAT-CH generates a
  rejected import log with `malformed_xml` and zero writes.

---

## 10. Rollout and rollback

- New import parsing rules should be backward-compatible with existing file
  formats or gated behind a new `format_profile` value.
- Reverting 2p0 support stops new 2p0 imports. Existing billable and held
  rows, provenance, import logs and invoice impacts remain. Both editions
  use the same storage and correction ordering, with no migration.
- Removing an unprotected import deletes its currently linked readings through the import-log endpoints. Protected overwrite imports cannot be deleted; previous values have no stored version and cannot be rolled back.
- Import logs are never automatically deleted; they serve as permanent audit
  records.
- The preview endpoint can be used to verify a new format without any write
  risk.

---

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Incorrect column mapping producing wrong readings | High | Preview-first validation with meter existence check and row-level feedback (§4.3) |
| Timezone misalignment causing off-by-one-day errors | High | All day bounds and civil dates come from `allocation.validity` (§7, ADR 0026) |
| Partial import writes with mixed valid/invalid rows | Medium | Refuse confirmation and write no readings for the file (§4.1) |
| Duplicate readings inflating billing totals | High | Unique constraint `(metering_point, timestamp, direction)` + skip-existing default (§3.1) |
| Overwrite mode silently changing billing-critical data | Medium | Overwrite requires explicit `overwrite_existing=true`; `warnings` reports the count of overwrites |
| Concurrent standard-profile duplicate | Medium | A late unique-key collision rolls back every batch and requires a new preview |
| Overwrite has no version history | Medium | Previous values cannot be restored automatically. Overwrite imports are protected from single and bulk deletion; correct values through another overwrite import. |
| Duplicate race errors lose exact cause | Low | Race `IntegrityError`s are currently reported using the same duplicate message as ordinary duplicates; improve classification if operational distinction is needed |
| SDAT-CH XML format variations across VNBs | Medium | Strict E66 schema/profile gate; unsupported or malformed files reject atomically with named issues (§4.2) |
| Data quality severity thresholds misleading operators | Low | Deterministic integer-percent completeness with documented thresholds (§5.5) |

---

## 12. Test plan

The [reception test plan](2026-12-sdat-reception.md#4-acceptance) covers automatic
handoff, locked commit, replay and isolation from the ordinary importer.

### Backend (`metering/tests.py`)

| Test class | Validates |
|---|---|
| `DashboardSummaryAlignmentTests` | §5.4 covers the timestamp-level local/grid split, owner participant filtering, management-only personal meter labels for repeated names and malformed query parameters for participant, manager and admin accounts |
| `DashboardAggregationRegressionTests.test_owner_participant_ties_are_sorted_by_id` | Equal-consumption and production-only rows sort by participant ID regardless of reading order |
| `DashboardAggregationRegressionTests.test_owner_selection_keeps_exports_zero_buckets_and_global_totals` | Selected totals, grid exports, explicit-zero buckets and unchanged global statistics |
| `DashboardMidPeriodTransferTests` | §5.4: readings attributed per assignment timestamp for owner stats, participant totals/timeline, ZEV-wide stats, and the hourly profile; post-transfer readings excluded |
| `SharedMeteringDashboardTests` | §5.4: personal/community reconciliation; multi-record accounts; separate ZEV pools; membership and assignment boundaries; Swiss period boundaries; disabled membership scopes; weighted hourly profile |
| `ParticipantImportRestrictionTests` | §6.2: participant cannot list import logs, preview CSV, or upload CSV (all 403) |
| `MeteringRawDataEndpointTests` | §5.3: daily totals, day details, participant access and CSV export (values, ordering, DST, scope, negotiation, date limits and formula escaping). |
| `ChartDataEndpointTests` | §5.2: direction aggregates; Swiss day/month boundaries agree with raw data (`test_daily_bucket_uses_the_same_civil_day_as_raw_data`, `test_month_bucket_does_not_cross_the_civil_month_boundary`); hourly buckets stay distinct across both DST transitions |
| `DashboardCivilDayBucketingTests` | §5.4: a 23:45 Swiss-time reading stays in its civil-day bucket (`+02:00`); 00:00 the next day is excluded |
| `DashboardBucketParityTests` | §5.4 / ADR 0026: derived day/month and UTC-hour keys match the ORM at month/DST boundaries; bare truncators use Django's current timezone; unsupported truncators and local-hour buckets are rejected; the dashboard's hourly cache keeps both autumn instants |
| `DashboardAggregationRegressionTests` | §5.4: one row per timestamp combines both directions; explicit zero readings still create buckets; production-only timestamps do not create participant timeline buckets |
| `invoices/test_allocation_reconciliation.py::AnnualStatementDirectionTypePairingTests` | §5.2/5.4: both mismatch directions across billing, annual statements, dashboards, annual report and charts, including the unfiltered single-meter view |
| `QualityVisibilityTests` (`metering/test_quality_visibility.py`) | §5.3/§5.3.1: detail rows carry the stored `condition` while the summary shape and totals stay unchanged; held observations list with provenance, accepted/held coexistence and zero-vs-missing accepted values; filters including Swiss midnight/DST boundaries, invalid-filter 400s, deterministic 50-row pagination, read-only methods (405), participant 403, positive admin/manager/viewer reads, viewer/participant relationship isolation including direct retrieval, and effective page-size metadata under a changed pagination setting |
| `OutOfOrderPositionTests` (`metering/test_import_sdatch_strict.py`) | §4.2: the self-authored `test_fixtures/sdatch/e66_out_of_order_positions.xml` lists `Position 2` before `Position 1`; each value and condition stays on its own interval (00:15 and 00:00) |
| `metering/test_coverage.py` | `ReadingCoverageTests` (5) cover Swiss clock changes, mixed and legacy intervals, extra readings, signed series and separate streams. |
| `DataQualityStatusTests` | §5.5: owner sees gaps and severity; participant sees own meters; default range is the 30 days ending yesterday, and a lone `date_from` of today still yields a one-day window; fully assigned readings report no unassigned; holder-less meter flags every reading; assignment-gap readings flagged unassigned; overlapping windows flag only the corrupt meter (others still report) |

### Backend (`metering/test_disabled_zev.py`)

`metering/test_disabled_zev.py` covers `test_disabled_import_log_deletion`
(6 cases), `test_bulk_delete_with_a_disabled_zev_preserves_the_entire_selection`
(1), and `test_data_quality_visibility` (8): deletion access, retained data,
and participant versus grant-based quality visibility.

### Backend (`metering/test_import_csv.py`, `metering/test_import_csv_characterization.py`, `metering/test_import_limits.py`)

| Test module / class | Validates |
|---|---|
| `metering/test_import_units.py` | CSV/XLSX, both profiles, precision, gaps, Swiss days, conflicting units, per-series overrides, confirmation expiry, altered input, replay, overwrite delta and provenance |
| `metering/test_import_csv.py::CsvImportTests` | §4.1/4.3/5.6/8.3. CSV configuration, parsing, preview, upload and ZEV scoping |
| ↳ Standard intervals | §4.1.2: detection, clock changes, corrections, sparse history, both import orders and the 24 kWh invoice regression. `test_import_csv_detect.py` covers CSV and Excel detection. |
| ↳ Configuration and parsing | `test_invalid_format_profile_is_rejected_by_preview_and_upload` covers unknown, blank and control-character profiles, safe preview audit metadata, and zero readings on upload. `test_whitespace_only_required_column_mapping_is_rejected` covers file-level errors at both endpoints. Further cases cover malformed CSV, headerless positions, blank and missing values, numeric errors, timestamp offsets and `%z`, invalid and year-less formats, `daily_15min` interval settings, OBIS direction overrides, unsupported reactive codes and invalid direction cells |
| ↳ ZEV scoping | Both endpoints require a ZEV. Missing or malformed ID returns 400, unknown returns 404 and foreign returns 403 with an audit event. Owners can preview disabled ZEVs. Upload to a disabled ZEV returns 400 for owners and succeeds for admins. Mixed-ZEV files are refused even if the same account manages both ZEVs |
| ↳ Preview | Read-only preview validates unknown-meter rows, reports unique whole-file meter counts and caps displayed rows and missing IDs. `test_preview_stops_validating_past_the_error_cap` covers whole-file meter counts and excludes later duplicates. Cases also cover exactly 50 missing IDs, row-specific meter IDs in errors, direction-aware same-day hints without an exact match, and skip/overwrite parity through upload |
| ↳ Upload | Direct upload refusal, duplicate skips and idempotent replay, overwrite warnings and overwrite in place, atomic rejection of empty or truncated daily rows, daily rollback on a write failure, and bounded queries for contiguous file days |
| `CsvImportCharacterizationTests` | §4.1/4.3: mixed CSV and Excel rows in both profiles, bidirectional readings, exact zeros, mismatches below storage precision and protection of existing readings on overwrite |
| `metering/test_import_csv.py::CsvOverwriteImpactTests` | §4.1: billed-slot CSV overwrite flags invoices with `csv-import` filename evidence and change counts/warnings; an hourly re-import repairs the resolution with unchanged kWh; standard interval repairs require explicit selection and overwrite; past holders and Swiss civil days match correctly; CSV clears SDAT provenance; unchanged prefixes consume no evidence capacity, and capped changes still flag later-period invoices; daily rollback and late collisions leave only committed evidence; identical standard/daily replays and skips flag nothing; failure after flag creation restores the previous quantity and batch with no surviving flag |
| `metering/test_import_csv_characterization.py` | §4.1/4.3 parsing semantics (BOM, blank lines, ragged rows, Excel first-sheet and blank rows, empty-vs-missing, comma decimals, etc.), plus ZEV-required calls (every `upload_csv`/`preview_csv` passes `zev_id`; helper injects it by default), the unique preview summary (`"existing_metering_points" == 1` not 30), atomic daily validation (truncated/invalid rows write nothing: one error, one skip, zero readings) with per-slot gap-fill for partial duplicates, overwrite of repeated slots (standard and daily) compared against the current value with only real changes recorded, native Excel datetimes bypassing `timestamp_format` (standard and daily), `meter_id` on CSV errors, and `direction` column resolution (an explicitly mapped but unresolvable reference is a column error; the default reference stays lenient and falls back to meter-type inference) |
| `metering/test_import_limits.py::CsvLimitTests` / `XlsxZipLimitTests` / `BackendUploadCapTests` | §4.4/§8.3: size/row/col caps, `values_count`/`interval_minutes` bounds on both import and preview (with `zev_id`), error truncation with sentinel; overwrite note lives in `warnings`, XLSX ZIP limits; characterization also exercises preview with `zev_id` |
| `metering/test_import_csv.py::CsvImportTests::test_preview_standard_parses_each_row_once` | §4.3. Standard preview interprets each fixture row once and preserves duplicate and validation counts |
| `metering/testing.py` | Shared CSV preview, detection, confirmed upload and reviewed bulk deletion requests. |
| `metering/test_import_csv_detect.py` | §4.3.1 detection and preview round-trips across CSV/Excel layouts, hourly fall-back totals, ambiguous spring-day widths, clock sequences in both zones, spring gaps and sparse numeric suffixes, bounded sampling, undetected settings and role gating |
| `invoices/test_dynamic_reading_coverage.py` | Hourly CSV and Excel uploads retain their interval through [dynamic grid pricing](2026-09-dynamic-tariffs.md#121-backend). |
| `metering/test_import_logs.py::ImportLogDeletionTests` | §5.7: reviewed selection, incompatible clients, Swiss periods, permissions, protection, rollback and scoped evidence. |
| `metering/test_import_logs.py::ImportLogCommitVisibilityTests` | §4.1 PostgreSQL concurrent uploads share one receipt. Independently approved overlapping writes invalidate the second preview. A batch committed during the billing-lock wait invalidates bulk deletion. |
| `metering/test_import_timezone.py::ImportTimezoneTests` (33) / `SdatTimestampTests` (2) | §4.1.1/§5.6 covers Swiss defaults, UTC, explicit offsets, repeated autumn readings by source series including changes of sign, spring gaps, half-hour ranges across both clock changes, invalid zones, civil-day existing checks, 92/96/100-slot days, and daily totals at the declared midnight. Fall-back cases exercise ordered headings, ambiguous widths, missing fields and Excel blanks. SDAT cases cover rejected offset-less timestamps and retained explicit offsets. |
| `metering/test_import_interval_end.py::IntervalEndImportTests` (26) | §4.1.3: first 30 preview starts and all stored starts, month and year boundaries, DST and merged autumn hours, descending files with offsets, midnight parsing and rejection, Excel, gaps, overwrite, interval conflicts, overlap and adjacency after shifting end labels, whole-day hints, validation, audit, defaults and daily profiles |
| `metering/test_reanchor_readings.py` (12) | §7 legacy data: `reanchor_readings` list, dry run, apply, idempotency, refusals (SDAT, collisions outside the selection, spring-gap readings with energy, invoiced periods without `--allow-invoiced`), adjacent batches planned together, audit event |

### Backend (`metering/test_reading_visibility.py`)

72 parametrized API cases cover raw summaries, raw single-day details, and
day/hour/month chart buckets:

| Test function | Cases | Validates |
|---|---|---|
| `test_only_assignment_days_are_visible_without_duplicate_totals` | 35 | Before/after-transfer exclusion, inclusive civil-day boundaries (fixtures in Swiss time), gaps, returning-holder windows, open-ended assignments through DST, and unduplicated IN/OUT totals |
| `test_next_holder_can_read_their_own_readings` | 5 | The next holder retains access during their own window |
| `test_unbounded_requests_only_aggregate_owned_readings` | 2 | Requests without date bounds aggregate only owned readings, including exact raw reading counts |
| `test_assignment_to_one_meter_does_not_grant_access_to_another` | 5 | Assignment correlation includes the meter, not only caller/date |
| `test_zev_filter_cannot_widen_participant_visibility` | 5 | Foreign meter access is denied and a mismatched ZEV filter excludes an otherwise authorized meter |
| `test_participant_without_assignments_sees_no_readings` | 5 | ZEV membership alone grants no raw/chart access |
| `test_managers_can_read_assignment_gaps` | 10 | Admin/owner access does not depend on assignments |
| `test_owner_cannot_read_another_zevs_meter` | 5 | Owner tenant isolation remains enforced |

### Backend (`metering/test_import_limits.py`, `metering/test_import_sdatch.py`, `metering/test_import_sdatch_strict.py`)

`metering/test_import_sdatch_strict.py::BatchedPersistenceTests` covers billable
and held updates, promotion deletions across batches, distinct stored values,
identity/provenance preservation and rollback after a later batch fails. The
held API follows batch reassignment and promotion while original log counters
remain unchanged.
`invoices/test_reading_impact.py::CorrectionImportTests` also verifies history
rollback after promotion deletions and invoice-impact creation.

| Test class | Validates |
|---|---|
| `CsvLimitTests` | §4.4: CSV over the size cap, row cap, or column cap is rejected with a 400 before parsing (CSV path requires `zev_id`); the header row does not consume the row cap, and headerless files get the full budget; `values_count` outside `1..1440`, `interval_minutes < 1`, non-integer `interval_minutes`/`values_count` and unrepresentable daily intervals rejected on import and preview, `values_count` at maximum accepted; per-row error list capped at 50 with a truncation sentinel, and the overwrite `warnings` entry never touches the error cap |
| `XlsxZipLimitTests` | §4.4: XLSX ZIP with too many members or a high-ratio member is rejected before openpyxl inflates it; a non-ZIP `.xlsx` is rejected; a sheet whose width appears only after the first row is rejected (column cap holds per row) |
| `SdatchLimitTests` | §4.4: SDAT-CH file over the size cap produces an ImportLog error without parsing; the per-row error list is capped at 50 with a truncation sentinel during the parse loop |
| `SdatchImportTests` (ZEV validation) | §4.2/5.6: SDAT-CH import rejects missing `zev_id` (400), malformed UUID (400), and unknown ZEV (404); foreign-owned ZEV → 403; disabled ZEV for its owner → 400; admins can import into disabled ZEVs |
| `SdatchImportTests.test_cancellation_is_rejected` | §4.2: older/equal/newer cancellations with listed data or header-only scope preserve all billable and held row fields; a replacement newer than the seed but older than the rejected cancellation still imports |
| `StrictHeaderTests.test_derived_e66_schema_permits_original_and_replace_but_not_cancellation` | §4.2: the same self-authored message validates directly against both E66 schemas with Status 9/5 and fails with Status 1, independently of the importer's pre-check |
| `OfficialCustomerAcceptanceTests` and `OfficialCustomer2p0AcceptanceTests` | §4.2: independent uploads, quality, timestamps, energy totals and provenance for both §1.4.4 examples |
| `OfflineSchemaTests` (`metering/test_sdat_schema.py`) | §4.2: preloading, concurrent validation, diagnostics, isolated dependencies and directory names with URI special characters |
| `E66EditionTests` | §4.2: both editions’ ID limits, XML hardening, sender and sector checks, 2p0 XML/gzip, misleading or absent schema hints, quality and position mapping, 92/100 slots, cross-edition replay, conflict, replacement and promotion, invoice impact, schema unavailability and atomic rejection |

### Backend (`metering/test_generate_metering_data.py`)

| Test class | Validates |
|---|---|
| `GenerateMeteringDataResolutionTests` | `generate_metering_data` writes only `ReadingResolution` choices: 15-minute intervals write the 15-minute resolution (not `"QH"`), hourly intervals write hourly |

### Backend (`accounts/test_throttling.py`)

| Test class | Validates |
|---|---|
| `UploadEndpointThrottleTests` | §4.4: import endpoints and transfer-archive endpoints each return 429 past their per-user budget; the two budgets are independent; key-authenticated import requests still count against the API-key budget |

### Backend (`zev/test_transfer_limits.py`)

| Test class | Validates |
|---|---|
| `TransferArchiveLimitTests` | §4.4: transfer archives with traversal member paths (`/`- and `\`-separated, plus Windows drive letters), absolute paths, too many members, over the compressed or decompressed caps, or a high-ratio member are rejected; non-ZIP archives are rejected; the decompressed cap cannot drop below the documented 2M-row archive scale |

Deletion policy regressions in `ImportLogDeletionTests` cover both CSV profiles, retaining the replacement when the predecessor is deleted, all-or-nothing rejection of period/all bulk deletion, backfilling legacy error/warning notes, and invalid date bounds.
`SdatHeldDeletionTests` covers mixed and held-only batches, persistent held
replacement protection, disabled communities, legacy batches reaching foreign
communities, malformed counters, audit-failure rollback and truncated audit
evidence. The PostgreSQL visibility tests also verify that captured slots in
both streams stay locked until the transaction commits.

### Frontend

- Account, community or effective write-capability changes reset the wizard,
  bulk-delete modal and pending confirmations, including writable-to-writable
  switches. Delete/overwrite confirmations verify current scope at dispatch.
  Upload, single-delete and bulk-delete mutation functions use the shared
  `useWriteScope.assertWritable` guard immediately before API dispatch, so queued
  writes also reject a replaced scope. Upload requires a selected community;
  deletions retain the supported all-visible-community context.
  Upload completions always invalidate metering data, but obsolete scope or
  wizard completions do not alter file selection, previews, protocols or toasts.
  Single/bulk deletion completions also invalidate metering data, but only the
  submitting scope may close dialogs/protocols, reset fields or receive success
  or error toasts.
- Import wizard: ZEV taken from the global header selector for both CSV and SDAT-CH (step 2 shows it as a read-only line; the wizard cannot advance past step 1 or load a preview without one — `selectZevFirst` hint names the header selector), file summary card with size/extension feedback (legacy `.xls` rejected with the backend guidance, 50 MB cap; Remove clears the native file input so the same file can be re-picked; switching source clears file/preview and resets to step 1).
- Inline validation blocks preview and import until fixed. Numeric fields use strings (`valuesCount` 1–1440 for daily profiles only, `intervalMinutes` selected from the supported intervals for the layout or left blank for automatic standard detection). Validate the tab-aware delimiter (`\t` escape accepted, mirroring the backend) and full-date timestamp formats including `%Y-%j` and week formats with a weekday plus matching calendar/ISO year. The backend round-trip probe remains authoritative. Switching to Standard preserves the daily count for a return to the daily layout and excludes it from validation, preview comparison and both requests. Send only the active value mapping (`col_energy_kwh` or `col_energy_start`).
- The preview stamp includes overwrite mode; every file selection clears the preview even for identical metadata, and closing the wizard or replacing a file invalidates in-flight preview callbacks; stale preview table, banners, and error list are suppressed while `previewOutdated`; the stamp normalizes numeric strings so "096" equals "96" but strictly rejects non-numeric input like "96foo".
- `csvConfigFor(hasHeader, profile)` re-derives mappings and clears the preview when the header or profile changes. Headed defaults are `meter_id/date/00:00` for daily files and `meter_id/timestamp/energy_kwh` for Standard.
- Preview bounds `missing_meter_ids`, shows a pluralized overflow, and offers copy, download and a Metering Points link. Errors or missing meters block Start Import.
- The overwrite confirmation owns Escape and Tab above the wizard. Cancellation restores focus. Success resets the wizard. Errors and warnings open the protocol, with a success toast for warnings alone. See [§5.7](#57-import-logs) for bulk deletion. Covered by `frontend/tests/imports-wizard.test.ts`.
- Import history shows localized source labels plus serializer `zev_name`/`imported_by_display`; the protocol shows ZEV, imported-by, batch ID, and per-error meter IDs. Sample files live in `frontend/public/samples/` and are linked from wizard step 1. History offers filename search. The source filter uses the API values `csv` and `sdatch`. History uses raw-value sorting (`created_at`, `filename`, `rows_total` accessors + display cells, `created_at` desc default); row actions use a compact Protocol button plus an `ActionMenu` delete. The protocol renders errors in a `DataTable` (row/meter/reason). Upload and preview show `importTooLarge` for HTTP 413 and a localized retry delay for coded 429 responses. Uncoded 429s retain `importThrottled`. `previewLoadedWithIssues` and `deleteSuccess` use `_one`/`_other` plural pairs (the latter keyed on the log count).
- SDAT-CH protocol and deletion UI (§8.4): outcome badge, nonzero counters, delivery identity and per-issue rows from the structured contract; deletion gating on both protection codes with protocol explanations and all-or-nothing bulk gating; delete toasts name held values when `deleted_quarantined_readings > 0` (`deleteSuccessWithHeld_one`/`_other`). Covered by `frontend/tests/import-protocol-sdat.test.ts` (mixed/held-only/correction-only/replay/rejected/unsupported-profile/legacy rendering), `frontend/tests/sdat-outcome.test.ts` (protection, outcome kinds, retry partition, issue params) and `frontend/tests/imports-sdat-batch.test.ts` (gzip picker, mixed batch retry, quarantine bulk gating).
  SDAT batches also open the first structured protocol when no file reports
  errors or notes, including held-only and unchanged results without legacy
  warnings. Other files remain available in history. Both single and bulk
  deletion toasts pass the log count for held-value result pluralization.
  Protocol fields wrap long filenames and delivery identities, including at 400px.
- Reading quality and held views (`RawMeteringTable`, `HeldReadingsPanel`,
  §5.3–§5.3.1): `raw-metering-quality.test.ts` covers estimated/unknown quality,
  distinct DST timestamps, zero versus missing accepted values, raw-day jumps,
  focus and range during a delayed held-page jump, retry and return to page 1
  after failed or invalid later pages, ranges on a short final page with a
  non-default server page size, the direction switch (production first, column
  change, open interval closed), and several open days closing on a meter
  change even when that meter's days are cached.
  It also checks unusual-day navigation, lazy loading and period changes.
  `daily-outliers.test.ts` covers grouping, clock changes, exclusions and strict
  thresholds. `metering-chart.spec.ts` checks accessible labels, desktop row
  heights and the fit of dates and totals on narrow screens.
  `raw-metering-table-anomalies.test.ts` also covers `buildHourTable` (hourly
  day one column; 15-minute day four, with a quarter missing all day; off-hour
  readings; direction filter; spring's missing and autumn's repeated
  quarter-hours).
  `raw-metering-csv.test.ts` covers the exact daily CSV (all 40 days while
  31 show), both file names, empty periods, the on-demand readings request,
  date limit, progress, retry, failed summary refresh and cancellation on
  meter change or unmount.
  `metering-labels.test.ts` checks actual
  translated quality codes; `import-protocol-sdat.test.ts` checks batch scoping,
  meter identity and delivery/document provenance.
  `screenshots/metering-quality.spec.ts` exercises desktop/400px interaction,
  keyboard scrolling, paging by arrow and Tab to **Go**, held-only periods and remaining-row empty
  states with mocked APIs, and opens two two-direction days with four-digit
  totals at 320/353/360/500/600/900/1440px (900 leaves a narrow sheet beside the
  sidebar). It checks that the page and card stay within bounds, dates, totals
  and counts fit their cells, direction buttons stay inside the card, and IDs
  are unique. It also checks for console errors.
- Types: `frontend/src/types/api.ts:ImportPreviewResult.missing_meter_ids: string[]` and preview `zevId` required payload in `frontend/src/lib/api/metering.ts:previewCsvImport`.
- Wizard step 2 (CSV) shows the target ZEV beside the step number. Use five sections in this order.
  1. **File format** groups row format, delimiter, date/time format and time zone above the header checkbox.
  2. **Column mapping** groups meter ID, date/timestamp, energy or first interval and optional direction. Daily profiles also show intervals per row and an interval selector before direction. On wide screens the four standard mappings share a row.
  3. **Source units** (`CsvUnits`) asks for a choice per file and offers overrides after preview for multiple series. Header hints never set the choice. Applying the first file’s unit to all files preserves explicit series overrides. Remapping keeps defaults and clears series overrides.
  4. **Options** offers one-click standard interval choices (Automatic by default, 15 minutes, 30 minutes, 1 hour) using the shared `ChoiceFilter` next to overwrite. A second `ChoiceFilter`, **Timestamps mark**, chooses interval start (default) or end for standard files. Changing layout preserves the daily interval, including a blank choice, and resets the standard interval to automatic and the timestamp position to start. A new file selection and a successful **Detect again** reset both. Retrying failed files preserves the interval and timestamp position without rerunning detection. The overwrite confirmation warns about irreversible changes and SDAT ownership.
  5. **Preview** shows the validated interval, up to three conversion samples in Swiss time with UTC offset and both direction totals and changes. Display daily totals as one day, including on Swiss clock changes. Disable the wizard fieldset during upload. Standard rows show the file's timestamp next to **Interval (Swiss time)**, the range the import stores (`formatStoredInterval`, covered by `frontend/tests/import-stored-interval.test.ts`). A missing or invalid interval start shows `—`. If either endpoint falls in the repeated autumn hour, both show UTC offsets. `suggested_timestamp_position` appears as a warning. In end mode each standard preview must echo `timestamp_position=end` or the wizard blocks upload. Changing the interval or timestamp position invalidates the preview. The wizard and protocol translate `pages.imports.intervalErrors.*` by code.
- Settings detection (frontend side of §4.3.1): entering step 2 of a CSV import calls `detectCsvSettings` (`frontend/src/lib/api/metering.ts`) for the first selected file — once per selection, tracked by a signature of the selection, so moving back and forth never overwrites manual edits; SDAT-CH skips it. A detected result or one requiring an explicit interval is applied through `settingsFromDetection` (`importUtils.ts`): header, delimiter (a tab shown as the `\t` escape the field accepts), profile, timestamp format, interval, values count and the column map, with defaults for unmapped required columns and empty values for direction and the unused energy field when unmapped. For daily profiles, a null interval clears the selection and blocks preview even if another required mapping is missing. For standard files, a null interval enables automatic detection in preview. Applying settings clears previews. `DetectionState` drives a notice above the settings: loading (Load Preview disabled), done (info; warning naming `undetected` fields via the existing field labels), or failed (defaults kept, preview not blocked), each with a **Detect again** button that re-runs and overwrites edits; with several files the notice says the settings apply to all of them. Locale keys: `pages.imports.detection.*`. Covered by `imports-wizard.test.ts` (`ImportsPage settings detection`) and `api-metering.test.ts`.
- Multi-file import uses one `SelectedImportFile` per file with a stable ID,
  file, unit settings and preview result. A new pick replaces the selection.
  Removal preserves the remaining settings and approvals, even for identical
  names. Files share mapping and timing. The preview stamp includes all files,
  units and settings. Preview and upload requests run sequentially per file.
  Require valid previews with a common interval and no missing meters. Combine
  missing IDs for copy and download. Sum matching readings for overwrite confirmation.
- Retain only unsuccessful files after upload. Preserve the approval for unknown
  outcomes (no status, 408 or 5xx) while reloading the others. A definitive client
  error or rejected log requires a fresh preview. Translate `unit_confirmation`
  for both 400 and 409. `isFailedBatchOutcome` in `importUtils.ts` includes
  rejected CSV and SDAT logs and standard interval refusals. Show the protocol
  for a rejected log. Cover mixed batches in `imports-wizard.test.ts`,
  `imports-sdat-batch.test.ts` and `api-metering.test.ts`.
- Chart display and zoom. Verify a full year of hourly readings, line breaks
  at gaps, both zoom methods without refetching, and readable tooltips on
  narrow screens and across the repeated autumn hour.
- Dashboard summary role-differentiated behavior; energy-flow headings identify
  the selected community for management and participant views. Participant
  headings use the membership’s community name when no community record is loaded.
- Data quality severity indicators and gap display. Unit coverage in
  `frontend/tests/metering-default-selection.test.ts` exercises the real page's
  partial day labels and selection reconciliation: updated payloads refresh the open dialog; removing
  the point or filling its gaps closes it permanently until selected again;
  tab, community, period, meter and severity changes close it without reopening
  when the previous context returns. These tests run in CI via `test:unit`.
  Browser coverage in
  `frontend/screenshots/metering-gaps.spec.ts` verifies gap expansion/collapse,
  single-day/range durations, single-gap and complete points, keyboard focus
  trapping and return, closing on period/filter/community changes, staying
  closed after a refetch drops and then restores the selected point,
  role-dependent import guidance, and imports
  navigation preserving canonical and legacy periods, query filters and hash.
  Admin, manager and viewer flows are checked at 1440px and 400px with screenshots
  and console/error assertions. At 400px the final cell for a complete meter
  has the accessible name **Complete** and the page fits the viewport even
  when the table scrolls horizontally.
- Locale parity: every new `pages.imports.*` leaf exists in `frontend/src/i18n/locales/{en,de,fr,it}.ts` (`selectZevForCsv`, `selectZevFirst`, `previewOutdated`, `overwriteConfirm*`, `preview.missingIdsLabel`, `preview.andMore_one`, `preview.andMore_other`, `wizard.fileSummary*`/`supportedExtensions`/`sizeLimit`/`sample*`/`xlsRejected`/`fileTooLarge`/`*Invalid` config keys, `messages.fixConfigFirst`/`importSuccessWithIssues`, `preview.copy*`/`downloadMissingIds`/`createMetersCta`, `columns.zev`/`importedBy`, `protocol.zev`/`importedBy`/`batchId`/`meter`, `delete.reviewAction`/`visibleImpact`/`readingImpactUnknown`, `delete.bulkDescriptionAll`/`bulkPeriodMessageAll`/`bulkAllMessageAll`, `sdatchNoPreview`, `history.searchFilename`/`filterSource`/`allSources`, `actions.rowActions`, `messages.importTooLarge`/`importThrottled`, `messages.previewLoadedWithIssues_one`/`_other`, `messages.deleteSuccess_one`/`_other`, `messages.deleteSuccessWithHeld_one`/`_other`, `messages.importSdatRejected`, `delete.quarantineProtected`, `protocol.outcome.*`, `protocol.counts.*`, `protocol.issueParam.*`, `protocol.delivery.*`, `protocol.issues`/`issueError`/`issueInfo`, `issues.*` per stable code) — `frontend/tests/locale-parity.test.ts` enforces it; `frontend/tests/dead-i18n-keys.test.ts` guards against orphaned keys (e.g. the retired stacked-confirm `bulkTitle`). Wizard behavior is covered by `frontend/tests/imports-wizard.test.ts` (gating, reset, overwrite confirm, file feedback, config validation including year-less timestamp formats, tab delimiter escape and `%Y-%j` acceptance, and overwrite-warning success, protocol auto-open, bulk-delete armed flow including the all-ZEV copy, history search/filter/sort, row action menu, 413/429 mapping); `FormModal` dialog semantics, Escape, top-most-only Escape for stacked dialogs, top-most-only Tab/Escape traps, Shift+Tab wrap from outside, confirmation focus trap + dialog semantics, focus restoration, and focus stability across re-renders with a fresh `onClose` are covered by `frontend/tests/form-modal.test.ts` and `frontend/tests/modal-stack.test.ts` (inner close returns focus to the outer dialog; background modal stays inert under a confirmation); `importUtils` stamp strictness and the timestamp-format rule are covered by `frontend/tests/imports-samples.test.ts`. The page composes `frontend/src/features/imports/` presentational components (`ImportWizardModal`, `ImportHistoryTable`, `ImportProtocolModal`, `BulkDeleteModal`) with shared config in `importUtils.ts`; repeated layout patterns use shared CSS (`.field-error`, `.list-filters`, `.actions-row`).
- Build and type checks: `npm run build`

The unassigned-holder and overlapping-window warning renders are conditional
JSX in `MeteringChartPage` backed by the `MeteringPointDataQuality` type; they
are covered by backend tests plus the manual check below; frontend component
tests do not assert these two warnings.

### Manual verification

- Upload standard CSV, daily 15-min CSV, and SDAT-CH XML files; verify import
  log counts and per-row errors.
- Preview a file with missing meters and verify accessible meters are flagged.
- Import same file twice; verify duplicates are skipped (no overwrite).
- Import with `overwrite_existing=true`; verify values updated and count
  reported.
- Check dashboard summary for ZEV owner vs participant; verify local/grid
  split matches timestamp-level calculation.
- Verify data quality severity thresholds: 100% → green, 50–99% → yellow,
  0–49% → red.
- Create a metering point with no assignment and import readings; verify the
  Data Quality table shows the amber "no assignment holder" warning with the
  reading/day counts.
- Inject overlapping assignment windows via the DB (bypassing the model
  guard); verify only the affected meter shows the overlap warning and all
  other meters still report.

---

## 13. Acceptance criteria

- [x] CSV import supports both `standard` and `daily_15min` profiles with configurable column mapping; requires `zev_id` and scopes meters to the target ZEV intersection (§4.1, §5.6)
- [x] SDAT-CH import validates the supported E66 profile and rejects the whole file for unknown or ambiguous metering points; requires `zev_id` (§4.2, §5.6). No preview step: malformed/oversized files return a 201 log with errors, and the UI explains this upfront and auto-opens the protocol when the log contains errors
- [x] Preview endpoint requires `zev_id`, returns row-level validation without writing data, covers the whole file as unique meters with bounded `missing_meter_ids`, keeps display rows capped at `max_rows`, validates fields regardless of meter existence, stops row validation at the error cap while keeping whole-file meter coverage, and reports truncated daily rows once — matching import (§4.3, §5.6). Daily import validation is atomic for truncated/invalid rows (no readings); duplicates gap-fill per slot, fully duplicate rows write no readings
- [x] Default write mode gap-fills per slot and skips duplicates; overwrite mode is opt-in, confirmed in the UI, and reports the count in `warnings`; import `log.zev` is always the validated target (§4.1, §8.3)
- [x] Import log captures filename, batch ID, row counts, and per-row errors for every import (§3.3)
- [x] Chart data endpoint returns direction-pivoted aggregates with configurable time buckets (§5.2)
- [x] Raw data endpoint returns daily-grouped individual readings (§5.3)
- [x] Dashboard summary returns role-differentiated response with correct local/grid split (§5.4)
- [x] Dashboard readings are attributed per assignment timestamp; gap readings appear in ZEV aggregates but on no participant's totals (§5.4)
- [x] Data quality status returns per-metering-point gap detection with severity thresholds (§5.5)
- [x] Data quality status flags holder-less readings and overlapping windows per metering point without failing the whole response (§5.5)
- [x] All date queries and civil dates go through `allocation.validity` (§7)
- [x] Participants cannot import or access import logs (§6.2)
- [x] Metering data filters and date ranges behave consistently across all endpoints (§7)

## Supplementary energy data (2026-10)

`dashboard-summary` gains `gross_energy` blocks that read the participant's own energy data, never
`MeterReading` ([2026-10-supplementary-energy-data.md](2026-10-supplementary-energy-data.md) §5.1): top-level `gross_energy` (with a `timeline`) on the participant
payload, `participant_stats[].gross_energy` and `selected_gross_energy` on the owner payload. Each is
`null` while the feature is off or without a source. Everything else in the payload is unchanged.
Supplementary data is not imported through this module's importers and has no `ImportLog`.

### Correction boundary regressions

- `metering/test_reading_mutations.py::ReadingMutationPolicyTests` (5): generic
  reading writes return 405, all reading serializer fields are read-only,
  point deletion/type/community changes refuse billable or held history,
  direct model writes cannot bypass the guard, empty points remain editable, and PATCH revalidates the locked configuration.
- `metering/test_import_sdatch_strict.py::DeliveryBoundaryTests` (7): direction
  mismatch rejects the whole file, bidirectional data reaches both billing pools,
  ReportPeriod bounds/straddling, excluded optional fields, commit-time identity
  resolution, sparse history fetching and informational diagnostic truncation.
- `zev/test_meter_identity_concurrency.py::MeterIdentityConcurrencyTests` (3,
  PostgreSQL only): cross-column writes in different communities cannot both
  commit; an import locks configuration until its readings commit; live restore
  waits for import without acquiring its parent lock out of order.
- E66 builders/constants live in `backend/testing/sdat.py`; archive/backup and
  invoice tests import them without importing another app's test module.
- `reanchor_readings --apply` locks selected logs and affected billing scopes,
  replans under those locks, and flags both old and new Swiss civil dates with
  `csv-reanchor` evidence. Flags, readings, timezone markers and audit roll back
  together (`metering/test_reanchor_readings.py`, 14 tests).

Import deletion and timestamp repair lock all original-log and current-reading
ZEVs before locking logs, recheck scope, then take the billing advisory locks
([ADR 0041](../adr/0041-billing-input-advisory-lock.md)).
Three PostgreSQL regressions in `ImportLogCommitVisibilityTests` cover deletion.
`test_deletion_waits_for_live_restore_before_locking_import_logs` verifies the
wait at `FOR KEY SHARE` and deletion of the restored reading.
`test_deletion_rechecks_authority_after_waiting` verifies that disabling the
community or downgrading the manager during the wait preserves both log and reading.
`test_deletion_rechecks_legacy_importer_after_admin_demotion` verifies that a
demoted admin who still manages the reading's community cannot delete a legacy
log without a ZEV unless they imported it.

`RevisionBoundaryTests` pins tariff-band rejection, all schema-admitted reactive exclusions, capped unknown/ambiguous/direction diagnostics, held-original preservation, semantic-quality conflicts, mixed-outcome guidance and logged rollback on infrastructure failures.

### Reading mutation feedback and cache refresh

Import completion and single/bulk import deletion call the shared frontend
`invalidateReadingQueries` helper, invalidating `metering` and `invoices`
query prefixes before the selected-community UI guard. This covers invoice
detail/list/personal queries, period overview, readiness, readiness lists and
attention. Point-data deletion uses the same helper after its session-ownership
guard. Existing account/session and modal-generation protections remain in place.

Single SDAT success toasts use `sdatOutcomeKind`: accepted, correction-only,
held-only and unchanged have distinct messages. Notes are not overwrite evidence.
Batch messages report new, corrected and held observations, including successful
files in a partial batch. CSV `rows_imported` includes overwrites, so its new
count is `rows_imported - rows_overwritten`; SDAT uses `result_counts.created`.
Promotion is already a subset of created/overwritten and is not added again.
The protocol retains all structured counters and rejected-file retry behavior.
