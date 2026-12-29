# Feature Spec: Tariffs and billing engine

- Spec ID: SPEC-2026-tariffs-billing
- Status: Approved
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-03-24
- Target Release: Ongoing baseline
- Related Issues: n/a (baseline)
- Related ADRs: 0002, 0006, 0026 (supersedes 0007), 0038
- Impacted Areas: backend, frontend, docs

## 1. Problem and outcome

A ZEV community must allocate locally produced energy fairly among participants
and bill them deterministically.  The billing engine is the core of openZEV: it
takes metering data and tariff configuration as input and produces invoice
documents (with line items, totals, and VAT) as output.

**Outcome:** given identical metering data and tariff configuration, the engine
always produces byte-identical invoice totals.  The spec below is sufficient to
re-implement the engine from scratch.

---

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Tariff data model | `Tariff`, `TariffPeriod`, categories, billing modes, energy types |
| Timestamp-level allocation | Local vs. grid energy split per 15-min / 30-min / hourly reading |
| Consumer pricing | Energy tariffs, percentage-of-energy tariffs |
| Producer credits | Local-energy revenue credit and feed-in compensation |
| Fixed-fee billing | Monthly, yearly, per-metering-point monthly/yearly, shared monthly/yearly |
| Rounding | kWh precision, CHF precision, unit-price precision |
| VAT | Conditional application, rate resolution |
| Invoice construction | Line items, sort order, description templates, subtotals |
| Tariff preset export/import | JSON export of all ZEV tariffs, JSON import into a ZEV |
| Guard rails | Draft/locked handling, regeneration rules |

### Out of scope

- Fetching and storing dynamic tariff price series — see `docs/specs/2026-09-dynamic-tariffs.md`. This spec covers only *resolving* an already-fetched series during pricing (§3.1.2, §4.4.3, §4.5.2).
- Country-specific tariff engines beyond Swiss model
- Invoice lifecycle transitions (see `SPEC-2026-invoice-lifecycle-comms`)
- PDF rendering and email delivery

---

## 3. Data model reference

### 3.1 Tariff

| Field | Type | Description |
|---|---|---|
| `zev` | FK → `Zev` | Owning community |
| `name` | `CharField(200)` | Human-readable label, used in invoice line descriptions |
| `category` | `TariffCategory` | One of: `energy`, `grid_fees`, `levies`, `metering` |
| `billing_mode` | `BillingMode` | Determines how quantity and price are computed (see §5) |
| `energy_type` | `EnergyType` (nullable) | `local`, `grid`, or `feed_in`; required when `billing_mode ∈ {energy, percentage_of_energy, fixed_share}` |
| `producer_share_percent` | nullable decimal(5,2) | Required for `fixed_share` only, 0–100 |
| `include_feed_in_add_ons` | Boolean | Defaults to false. Include all active feed-in add-ons in the local reference only for `fixed_share` |
| `local_zero_floor` | Boolean | Defaults to false, true allowed for `fixed_share` only |
| `grid_price_cap_percent` | nullable decimal(5,2) | Highest local price in percent of the grid price, 0.01–100. Null for no cap, and always null outside `fixed_share` |
| `price_chf_per_kw` | `Decimal(10,5)` (nullable) | Positive monthly grid rate only for `demand` |
| `published_power` | JSON list, default `[]` | Original imported power entries, internal |
| `demand_months` | JSON object, default `{}` | Month-start dates mapped to statement terms and allocation digest, internal. The API lists `confirmed_months` instead |
| `fixed_price_chf` | `Decimal(10,2)` (nullable) | Unit price for fixed-fee modes; may be negative for credits |
| `valid_from` | `DateField` | First day this tariff is active (inclusive) |
| `valid_to` | `DateField` (nullable) | Last day this tariff is active (inclusive); `NULL` = open-ended |
| `notes` | `TextField` | Free text |
| `split_key` | `SplitKey` (`equal` \| `weight`) | Default `equal`. Read only by the two `SHARED_*` billing modes (§3.4): `equal` divides the fee by headcount (today's behaviour, byte-identical); `weight` divides it by `Participant.allocation_weight` — the same key a `COMMUNITY`-mode metering point always uses (`SPEC-2026-08-shared-metering-points` §7.2). All other modes ignore it. Demand requires the default |

A tariff is **active on day `d`** iff `valid_from ≤ d` and (`valid_to IS NULL` or `valid_to ≥ d`).

### 3.1.1 Tariff series (versioning)

Every tariff in a ZEV sharing a `name` is a **version** of one **series**.  This
is not a convention layered on the data — it follows from the overlap rule
below: versions of a series form a non-overlapping timeline by construction, and
§4.4.1 already selects the right one because tariff resolution is evaluated
**per day**, not once per invoice.

There is no separate series table.  The series is derived from `(zev, name)`;
helpers live in `tariffs/series.py`.

Every version of one series must agree on `category`, `billing_mode`, and
`energy_type` (`SERIES_FIELDS`), enforced in `Tariff.clean()`.  Without that,
"the same tariff over time" would be meaningless and comparing versions could
compare a local-energy rate against a grid fee.  `split_key` is **not** in
`SERIES_FIELDS`: a series may change its split key across versions (for
example switching a shared fee from headcount to weight).  `new_version` and
`duplicate` still copy `split_key` from the source — without that copy a
weight-split shared fee silently reverts to the model default `equal` on the
new row, and every subsequent invoice under that version splits by headcount.

**Version prices.** Energy prices live on
`TariffPeriod`. Fixed fees use `fixed_price_chf` and connection demand uses `price_chf_per_kw`. A
`percentage_of_energy` tariff has no own price at all.  Any operation that
copies a version must therefore copy its price bands too, or the copy prices
nothing.

#### Gaps are a billing hazard

A missing version can omit a charge or credit. For example, a per-kWh levy
with no version in July contributes nothing for July consumption, even if
another levy still applies. Readiness checks coverage by energy type and
does not guarantee continuity of every series. Fixed fees count intersecting
calendar months, so a gap within a month need not remove the monthly fee.

`find_gaps()` reports only interior gaps between versions. Time before the
first version or after the last version ends is outside the series.

#### Version window arithmetic

`plan_new_version(versions, valid_from)` decides how a new version slots in:

- The **predecessor** (greatest `valid_from` below the new one) is truncated to
  `valid_from − 1 day`, but **only** if it would otherwise overlap.  A
  predecessor that already ends earlier is left alone — extending a closed
  window would change what that period bills, and the gap may be deliberate.
- The new version is capped at `successor.valid_from − 1 day` when a later
  version exists, so a mid-chain insert is bounded on **both** sides.  Without
  the upper bound the new version would swallow its successor's window and be
  rejected by the overlap guard for reasons the caller cannot see.
- Two versions of one series may not share a `valid_from`.

`new-version` shortens the planned predecessor without revalidating it,
then validates the new version. A failed request rolls back the shortening.

`duplicate` starts a separate series and leaves the source's timeline alone.
The copy takes the payload's `valid_from` (default: the source's) and keeps the
source's `valid_to` only while it is on or after that start; a copy that starts
after the source ended is open-ended instead of ending before it begins.
Model validation failures (such as an overlapping window under an existing
name) return `400` with the field errors, not a server error; the pane shows
them in the open form.

Custom version, duplicate, and rename writes obey the
[disabled-ZEV rules](2026-03-community-and-access.md#45-write-scoping-zevscopedquerysetmixin).

openZEV rejects overlapping validity windows for two tariffs of the same
`(zev, name)` — regardless of billing mode.

The rule is deliberately keyed on **name**, not on
`(category, billing_mode, energy_type)`.  A ZEV normally carries several
simultaneous per-kWh components inside one category — grid fees are
*Netznutzung* **and** *Systemdienstleistung*; levies are the *Netzzuschlag*
**and** a cantonal charge — and §4.4.1 accumulates them into separate invoice
lines by design (see also the risk table in §12).  Keying the check on the
category tuple made that ordinary structure unrepresentable.

The [fixed-share rule](2026-12-fixed-share-local.md) additionally rejects
overlapping local energy-category per-kWh tariffs and ambiguous feed-in
bases for the days this mode applies. The same ZEV write lock covers
creation, edits, versioning, duplicates and archive import.

What the check does catch is the case that is almost always a mistake:
a new seasonal version of a tariff created without closing the previous one,
where both windows stay open and every participant is billed twice with nothing
to signal it.

The check covers fixed-fee modes too.  It previously applied only to
`energy` and `percentage_of_energy`, so a duplicated monthly fee was charged
twice unguarded.

`Tariff.save()` runs `full_clean()` inside the write transaction. On PostgreSQL
it first takes a per-community advisory lock (`lock_tariff_writes`, after a
`FOR KEY SHARE` on the ZEV row; ADR 0038), so concurrent saves in the same
community run in sequence without blocking invoice numbering. The second save
checks for both same-name and base feed-in overlaps
([feed-in premium spec §6.1](2026-11-feed-in-spot-premium.md)) against the
committed result. On SQLite the lock is a no-op. `TariffSerializer` saves
through the same path and returns a conflict as HTTP 400.
For edits, deletions, new versions, duplicates and series renames, `TariffViewSet`
takes the same lock before it rereads the source, refreshes write access and
uses the committed series to plan changes. A move locks both communities in
primary-key order. PUT and PATCH resolve and authorize a supplied destination
first, then validate the full payload once against the reloaded row. The
response includes concurrent changes to omitted fields. Price-band API
writes use the same locks and recheck the parent before validating bands.

### 3.1.2 Dynamic tariffs

`Tariff.dynamic_source` (nullable FK to `tariffs.dynamic.DynamicTariffSource`)
lets a `billing_mode = energy` tariff price from a fetched time series instead
of from `TariffPeriod` rows — see `docs/specs/2026-09-dynamic-tariffs.md` and
[ADR 0018](../adr/0018-dynamic-tariff-price-series.md) for the full design.
Only what this spec's own algorithm needs to know:

- `dynamic_source` is **not** one of the series-coherence fields above, so a
  tariff series may go static → dynamic at a version boundary — exactly what
  happens when an operator switches on 1 January.
- Tariff create, update, and response fields include `feed_in_pricing_mode`
  (`floor` by default or `statutory_premium`) and nullable `rmp_source` (source
  UUID). Premium mode requires a positive minimum, a reserved BFE day-ahead
  source and the quarterly PV or hydropower reference series. See the
  [premium spec §7.1](2026-11-feed-in-spot-premium.md) for source eligibility,
  inheritance and the production gate.
- `feed_in_settlement_confirmed` is a boolean defaulting to false. Every
  premium create, update, version or duplicate must affirm the agreement
  for this ZEV to receive and distribute one common premium
  (`premium_settlement_required`). Other modes clear the flag. A new
  quarterly reference requires an explicit minimum. Premium copies accept
  a BFE market source in `dynamic_source` and leave the original price
  bands on the predecessor. The tariff API never carries confirmation
  over to an edit or copy.
- `feed_in_role` (`base` by default, or `add_on` for a supplement such as HKN,
  §4.5.2) is accepted only on feed-in energy tariffs (`add_on_feed_in_only`)
  and never on a premium tariff (`premium_add_on`). Version and duplication
  carry it unless the request overrides it. PATCH changes neither the role nor
  the pricing mode on its own: an edit leaving feed-in pricing sends them.
- Wherever a `statutory_premium` tariff is valid, no other `base` feed-in
  energy or percentage tariff of the ZEV may overlap it, checked from either side
  (`premium_base_overlap` on `valid_from`, after the same-name `overlap`
  error). The rule and its rationale: [feed-in premium spec](2026-11-feed-in-spot-premium.md) §6.1.
- A dynamic tariff carries **no** `TariffPeriod` rows. §4.4's period-matching
  (§3.2) does not apply to it at all; §4.4.3 below is the whole of its pricing
  rule.
- Tariff API responses include `dynamic_price_summary` for a linked source:
  a bounded, duration-weighted display average with `complete`, `partial`, or
  `unavailable` coverage and its reference dates. It is display metadata; the
  engine always resolves exact intervals. Its `quarter` (`"2027-Q1"`) and
  `premium_chf_per_kwh` (the premium only alongside an average) are `null`
  except in `statutory_premium` mode, whose window is one Zurich quarter with
  that quarter's premium in every interval, and which is `unavailable` without
  the quarter's reference point, never priced at a zero premium
  ([feed-in premium spec](2026-11-feed-in-spot-premium.md) §11 D).
- Percentage tariff responses include `percentage_base_summary` (null for
  other billing modes): `price_chf_per_kwh` (decimal string or null),
  `dynamic_status` (`complete`, `partial`, `unavailable`, or null for static
  bases), and `reference_date` (ISO date). Today is clamped to that version's
  validity for both grid-version selection and dynamic averages on list,
  series, and detail. Paginated lists include applicable grid versions outside
  the page. Without a banded or dynamic grid component in force,
  `price_chf_per_kwh` and `dynamic_status` are both null. If a representative
  static band lacks a price, the total is null even when other components
  are priced. Dynamic coverage still describes the fetched inputs. A priced zero
  remains numeric. The list and version cards show no derived amount without
  a base except for a 0 % band, which has a known price of zero.

### 3.2 TariffPeriod (price bands within a tariff)

German product copy calls each pricing rule within a tariff version a
**Tarifperiode**. English uses **price band**, French **période tarifaire**
and Italian **fascia tariffaria**. **Zeitband** names the specific `band` period type.

| Field | Type | Description |
|---|---|---|
| `tariff` | FK → `Tariff` | Parent tariff |
| `period_type` | `PeriodType` | `flat`, `high` (HT), `low` (NT), or `band` (see §3.2c) |
| `label` | `CharField(60)` | Name for a `band`; blank falls back to its window. Unused by the other types |
| `price_chf_per_kwh` | `Decimal(8,5)` (nullable) | Price in CHF per kWh. Required on a band of an `energy` tariff, and must be null on a `percentage_of_energy` tariff |
| `percentage` | `Decimal(5,2)` (nullable) | Percentage of the grid base price, for a band of a `percentage_of_energy` tariff (see SPEC-2026-percentage-tariff-bands). Required there, and must be null on an `energy` tariff |
| `time_from` | `TimeField` (nullable) | Start of the window. Both times or neither on a non-flat band; neither makes it the catch-all "all other hours" band (matching rule 4) |
| `time_to` | `TimeField` (nullable) | End of the window (exclusive). An end not after `time_from` wraps past midnight (see matching rule 3) |
| `weekdays` | `CharField(20)` | Comma-separated weekday numbers `0`–`6` (Mon–Sun); blank = all days |
| `months` | `CharField(40)` | Comma-separated month numbers `1`–`12`; blank = all months |

Both masks are validated on write (`validate_weekday_list`, `validate_month_list`
in `tariffs/models.py`): the engine parses them with a bare `int()`, so a stray
value has to be refused at entry rather than discovered at invoice time.
The editor reads Unicode decimal digits on both masks, just as the model
does. For example, `０１`, `١` and `1` all select January.

**Exactly one of `price_chf_per_kwh`/`percentage` is set**, enforced by a DB
`CheckConstraint` (`tariffperiod_exactly_one_price`) in addition to
`TariffPeriod.clean()` — see SPEC-2026-percentage-tariff-bands §4.1.

**Ordering** is `["period_type", F("time_from").asc(nulls_first=True), "id"]`,
so a tariff's bands read down the day. The null placement is stated rather than
inherited: `time_from` is normally null for flat bands, SQLite and Postgres disagree on
where nulls sort, and the engine's fallback reads `periods[0]` — that must be
the same row on every database. `id` keeps the order total, which
`testing/test_pagination_ordering.py` enforces for every model (its helper
reads through `OrderBy` expressions to the column they sort on).

`bandsForDisplay` (`features/tariffs/recurrence.ts`) sorts a copy for every
band list on the tariff page, its forms and the import preview: year-round
first, then by the season's first month (`seasonSortKey`, so Apr–Sep precedes
Oct–Mar), `months`, type (`flat`, `high`, `low`, `band`), `time_from`, `time_to`
(missing times first) and `weekdays`. Price history and coverage use the API
order. The price-change and duplicate forms submit the sorted order, which their
"Band N" errors count in; the create form keeps each draft's submitted index.

**Period matching rules** (evaluated per-timestamp, `tariffs.periods.resolve_band`, which `tariffs.pricing.price_at` prices a static tariff with; `TariffResolver` memoises the result per tariff and per wall-clock month, weekday and time of day, the only inputs the rule reads; `TariffResolver.rates` likewise keeps every rate an energy type is priced at — per set of tariffs in force and that band key, or per instant once a dynamic tariff takes part).
Months, weekdays and hours describe the **Swiss wall clock**: `resolve_band`
first converts an aware `ts` (the ORM returns UTC) with
`allocation.validity.wall_clock`, so HT 06:00–22:00 means 06:00 in Zurich in
winter and summer alike, for every import source (ADR 0026). A naive `ts` —
only synthetic ones, e.g. `average_percentage`'s reference year — is taken as a
wall clock already. On the autumn DST day both 02:00 hours resolve at 02:xx;
on the spring day there is no 02:xx reading.

1. Restrict to periods whose `months` contain the timestamp's month. A blank
   mask matches every month, so every period predating seasonal support
   qualifies unchanged.
2. Among those, if a `flat` period exists → use its price; ignore time/weekday.
3. For every other period that **has a window** (both `time_from` and
   `time_to`; `tariffs.periods.has_window`): extract the timestamp's **time** and
   **weekday**. Match periods where the time is in the window (`tariffs.periods.in_window`)
   and weekday ∈ allowed weekdays. A window with `time_from < time_to` matches
   `time_from ≤ time < time_to`. Otherwise it **wraps past midnight** and
   matches `time ≥ time_from or time < time_to`: `22:00–06:00` is the night,
   an end of `00:00` means the end of the day (`16:00–00:00` is the evening),
   and equal ends cover the whole day. The weekday is always the timestamp's
   own, so a weekday-only `22:00–06:00` band covers Friday 22:00–24:00 and
   Friday 00:00–06:00, not Saturday morning. Before #837 such windows matched
   nothing and silently fell through to the fallback.
   The number of such periods is irrelevant — a band is matched by its window,
   never by its name, so three or five resolve exactly as two do.
4. **Catch-all band ("all other hours", #1109):** when no windowed period
   matches, the season's **catch-all** prices the hour — a non-flat period
   (`high`, `low` or `band`) without a complete window
   (`tariffs.periods.is_catch_all`: `time_from` or `time_to` is null) whose
   `weekdays` (blank = all) include the timestamp's weekday. "HT Mon–Fri
   07:00–21:00, NT the rest" is therefore an HT band with a window and an NT
   band with none.
5. **Fallback:** when there is no catch-all either, the day's **first band in
   this season** — `periods[0]` under the ordering above, which is the earliest
   window. Preferring an in-season band matters once seasons exist: billing a
   January night at the summer rate would be the worse guess. When no band is
   in season at all, the tariff's first band overall. A tariff without
   a catch-all band prices exactly as before step 4 existed.

**Flat bands.** The band editor offers months and hides times and weekdays.
The list, pane, coverage notice, version form and printed recurrence ignore
legacy times and weekdays. Both per-kWh and percentage bands follow this rule.
New flat bands from the editor have null times and an empty weekday mask.
`TariffPeriod.validate_flat_schedule` rejects a weekday subset, a single time
or unequal endpoints on new or changed schedules (`period_type` error
`flat_band_schedule`). Equal endpoints and explicit all-week masks remain
compatible. The check runs in the standalone and inline admin forms and in
the API, including `initial_periods` and supplied version/duplicate bands.

Editing a saved flat band leaves unchanged legacy hours and days intact.
The editor omits these fields on a flat-to-flat PATCH. When changing between
flat and non-flat, the API clears any omitted hours and weekdays, keeping
the months. Versions and duplicates may copy a schedule once per matching
source band. Times must match exactly. Month and weekday masks compare as
sets, with blank meaning all. Equivalent masks retain their stored spelling
on PATCH and copy, including whitespace. Repeated matches consume the
original masks in source order. Stored rows and archives are not rewritten,
because clearing start times could change which band applies.

Validation (`TariffPeriodSerializer._reject_ambiguous_catch_all`): a non-flat
band takes **both times or neither** (a single time is a field error on the
missing one), and **at most one catch-all may
apply per month and weekday** — a second one sharing at least one month and one
weekday with a sibling catch-all of the same tariff is rejected on `time_from`,
naming the shared months. The catch-all checks run only in the API serializer.
VSE import and transfer archives bypass them. The flat/timed rule in §3.2c counts
a catch-all as timed. Contracts, the tariff overview and band-itemised invoices
name such a band "all other hours"
(`band_labels.band_window` / `band_recurrence`, key `tariff_other_hours` in
`CONTRACT_TRANSLATIONS`); an unlabelled `band` catch-all is named that way once.
`resolve_band` is shared with percentage bands and `average_percentage`, which
therefore get the catch-all too.

The month check comes **first, before the flat short-circuit**. A winter-only
flat band that short-circuited on `period_type` would bill its winter price in
July, which is the whole hazard seasonal support introduces.

Step 2 is only safe because a flat band may not share months with a timed one —
see §3.2c.

### 3.2c Tariffs with more than two bands

`PeriodType` names the two bands a Swiss tariff traditionally has. HT and NT are
not merely labels: the contract PDF and the price-history chart both look bands
up *by name*, so a third band was previously not just unstorable but invisible
where it did exist.

A tariff with three or more prices has no such names — the VSE/AES standard
does not label its bands at all — so those bands are stored as `band` and told
apart by their windows. The mapping is by count, not by preference:

| Distinct prices in one season | Stored as |
|---|---|
| 1 | one `flat` band, no window |
| 2 | `high` and `low` — the existing shape, unchanged |
| ≥ 3 | all `band`, ordered by start time |

`TariffPeriod.display_name` is what to call a band where a name is needed: the
type's own name for `flat`/`high`/`low`, and for a `band` its `label` if one was
given, else its window (`07:00–17:00`), which is the thing that actually
distinguishes it. The frontend mirrors this in `features/tariffs/bands.ts`
(`bandName`), so a band is called the same thing on screen and on the contract.

**A flat band may not share months with a timed band.** Blank months mean all
twelve months. Disjoint seasons are valid. Conflicts appear on `period_type`
with code `flat_timed_conflict` and ascending shared month numbers in `months`.
The band being edited is excluded from its siblings. Malformed masks on the
band being validated report a `months` error before any overlap check.

The API checks individual writes and supplied replacement bands. Nested
`initial_periods` are checked against earlier submitted bands. The standalone
admin form and transfer importer use model validation. Admin inlines check
submitted bands against each other and retained siblings, applying edits and deletions
together. VSE import checks its own seasonal groups. Verbatim duplicate or
new-version copies, backup restores and unchecked ORM or SQL writes can carry
forward legacy conflicts. The application check gives no guarantee for
concurrent writes.

Consumers:

- **Contract PDF** takes timed bands *by exclusion* (`period_type != FLAT`)
  rather than by naming HIGH and LOW, so all of them print. A `band` row is
  described by `label` or window; `tariff_band` is the last-resort name for a
  band with neither.
- **Price-history chart** gives each unnamed band its own series, keyed
  `band-0…band-N` by position — meaningful because the model orders by start
  time, so one line follows the same band of the day across versions — and
  labelled from `bandLabels`. Named bands keep their fixed colours; unnamed
  ones cycle the consumer ramp.
- **New version / duplicate** copy `label` along with the rest of the band.
- The form offers `band` as a fourth period type with an optional name. The
  label is cleared when the type is switched away from `band`, so one left
  behind cannot surface on a contract under a name nothing set.

Remaining gap: nothing enforces that a tariff's bands cover the whole day (a
catch-all band covers it without enforcement). The
fallback above is deterministic and stated rather than accidental, and the
importer warns when a document leaves hours unpriced — but a hand-entered
tariff can still have a hole. Enforcing coverage would make a half-entered
tariff invalid mid-edit, the same reason month coverage is not enforced either.

### 3.2e Creating a tariff together with its bands (#1113)

`POST /tariffs/tariffs/` accepts an optional write-only, create-only
`initial_periods`: a non-empty list of bands for a **static `energy`** tariff.
Each item has the fields `period_type, label, price_chf_per_kwh, percentage,
time_from, time_to, weekdays, months` (`InitialTariffPeriodSerializer`, a
`TariffPeriodSerializer` without `tariff` and `id`). It is not part of any
response; the created bands come back in `periods`.

- **Rejected** (400, error keyed `initial_periods`) on update (PATCH/PUT), for any
  billing mode other than `energy` (percentage tariffs keep `initial_percentage`,
  fee tariffs take no bands), when a `dynamic_source` is set, and when the list
  is empty (`allow_empty=False`).
- **Validated before anything is written.** `TariffSerializer.validate` builds an
  unsaved `Tariff` from the validated attributes and runs each band through
  `TariffPeriodSerializer.validate_parent(attrs, tariff, siblings)`, with the
  bands before it as `siblings` (in-memory `TariffPeriod`s). That applies the
  same rules as the band endpoint: the per-mode price/percentage rules of
  `TariffPeriod.validate_band_fields()`, flat/timed month overlap, time pairs, and
  at most one window-less band per month and weekday (§3.2b–c).
  Field-level problems (a bad time format) are reported by the
  child serializer in the same shape.
- **Error shape**: a list indexed like the request, `{}` for a good band:
  `{"initial_periods": [{}, {"price_chf_per_kwh": ["A price band needs a price."]}]}`.
  A rule that names no field appears under `non_field_errors` of its band. A
  conflict between two bands is reported on the later one.
- **Atomic**: tariff and bands are saved in one `transaction.atomic()` block in
  `TariffSerializer.create`; a failure leaves no `Tariff` or `TariffPeriod` row.
- **Audit**: `TariffViewSet.perform_create` records `tariff.create`, then one
  `tariff_period.create` per band (`_record_period_created`, shared with
  `TariffPeriodViewSet.perform_create`; metadata `{"tariff_id": ...}`). Creation with
  `initial_percentage` records only `tariff.create`, as before. Permissions are
  those of plain tariff creation.

Frontend: `TariffInput.initial_periods` (`InitialTariffPeriodInput[]`);
`TariffFormValues.initial_periods` holds the drafts and `mapTariffFormValuesToInput`
sends them only for a new `energy` tariff without a dynamic source and with at
least one band. The create form of the detail pane shows a "Bands" section
(`TariffDraftBands`: add, edit, remove, live `TariffBandCoverage` over the drafts
and the typed validity) built on the field set shared with the band form
(`TariffBandFields`). `useTariffCrud` splits a 400 with `splitIndexedErrors`
(`lib/api/errors.ts`) and hands `saveBandErrors` to the form, which marks the
rejected rows and shows the messages beside the named fields when a row is opened.

While adding or editing a band, the other rows' Edit and Delete actions and
both Add actions are absent until Keep or Cancel. Enter in an input keeps the
band. The editor's unsaved changes participate in the pane's discard guard.
Switching billing mode, dynamic source or premium pricing hides and disables
the band section while preserving the open edit. Returning to static energy
restores it. Create requires Keep or Cancel only while the editor is visible.
In incompatible modes a warning explains that creating the tariff drops the drafts.
Focus moves to the band type on open and back to the trigger on Keep or
Cancel. It moves to Add price band after Delete or if the trigger disappears.
Confirming Discard when starting another new tariff resets the entire form.

The [OpenAPI snapshot](../../backend/openapi.yaml) covers tariff and band CRUD
and `GET /api/v1/tariffs/tariffs/series/`. Tariff and band lists always include
nullable `next` and `previous` links. The unpaginated series response nests
versions and their bands. Band times use local clock values without a UTC offset.

The snapshot restricts `initial_periods` and `initial_percentage` to creation
and requires a nonempty list when `initial_periods` is present. Django checks
whether the billing mode and price source allow these fields. Every premium
write requires `feed_in_settlement_confirmed: true`, even when an edit omits
the pricing mode and the server uses the saved mode (§3.1.2).

### 3.2b Seasonal bands

Winter/summer pricing is ordinary in Switzerland. A seasonal tariff is several
bands over one tariff, each restricted to its months — and seasons combine with
HT/NT, so a tariff can carry four bands and four distinct prices even though
`PeriodType` offers only three slots. That works because `period_type` only has
to tell apart bands competing for the same moment, and a winter band never
competes with a summer one.

`tariffs/periods.py` holds what both the engine and the contract PDF need:
`months_of` / `weekdays_of` (parsed once and memoised on the instance, since
the engine reads them per reading), and `month_ranges`, which treats December
and January as adjacent so a winter season reads as one `Oct–Mar` range rather
than two the reader has to piece together.

Consequences elsewhere:

- **Contract PDF** (`invoices/contract_pdf.py`) renders one row per *band*, not
  one per band type, and qualifies a seasonal row with its month range
  (`_band_description`). Picking the first band of a type would print a winter
  price with nothing to say it applies for half the year.
- **New version / duplicate** copy `months` along with the rest of the band. A
  copy that dropped it would keep the winter price and apply it all year.
- **Price-history chart** (`features/tariffs/priceHistory.ts`) splits each
  version at its season boundaries and charts the result as steps, which is
  what a seasonal price actually does over time. A tariff with no seasonal band
  is passed through untouched.
- **The band form** (`features/tariffs/RecurrenceChips.tsx`) sets both axes
  with toggle groups rather than free-text number lists. Asking the user to
  know that Monday is `0` while January is `1` was tolerable for one axis and
  not for two, and a typo was only reported by the server. Blank is rendered as
  *every* chip lit, so an unrestricted band shows what it does rather than
  showing nothing, and turning one off reads as "not this one" instead of "now
  only this one". Selecting everything stores blank again; selecting nothing is
  refused, since a band applying on no day at all cannot be stored and would
  not mean anything if it could. The chips sit on a fixed grid — a selected
  chip is wider than an unselected one, so wrapping made every click reflow the
  rows below it.
- The **representative price** used for percentage-of-energy tariffs (contract
  PDF and chart) still takes one band per tariff. For a seasonal grid tariff
  that is one season's price — the same approximation the HT/NT case already
  makes by preferring HT. The [single-tariff history](2026-09-percentage-tariff-bands.md)
  marks missing and dynamic grid references as gaps for nonzero shares.

More than two distinct prices within one season are stored as unnamed bands —
see §3.2c.

**Tests (catch-all band, #1109).** `backend/tariffs/test_catch_all_band.py` covers
`is_catch_all`/`has_window`; HT Mon–Fri 07–21 plus a window-less NT pricing
nights, weekends and weekday daytime, in either band order; `band` and `high`
catch-alls; one catch-all per season; a catch-all of another season not
applying; a weekday-restricted catch-all leaving other days on the first-band
fallback; a tariff without a catch-all keeping that fallback; a flat band still
short-circuiting; a half-open window counting as no window; percentage bands;
the seed-demo "Grid Energy HT/NT" tariff billing NT outside HT hours unchanged;
`average_percentage`; serializer validation (one time rejected on the missing
field, two catch-alls sharing month and weekday rejected, disjoint seasons or
weekdays accepted, the catch-all editable, clearing a window into a second
catch-all rejected); and the "all other hours" label/recurrence in de and en,
all languages carrying `tariff_other_hours`, an unlabelled `band` named once,
and legacy flat labels retaining only their season.
Frontend: `frontend/tests/tariff-band-coverage.test.ts` covers catch-all
coverage, weekday restrictions, overlaps and unresolved fallback order before saving;
`frontend/tests/tariff-rate-lines.test.ts` covers "all other hours" in the
rate lines.

**Shared band scenarios.** The cases in
[`backend/tariffs/testdata/band-resolution.json`](../../backend/tariffs/testdata/README.md#band-resolutionjson)
check billing's band selection and the coverage warning's gaps and fallback band.

**Tests (§3.2c).** `backend/tariffs/test_multi_band_periods.py` (13): a
three-band tariff pricing each window and its boundaries; bands read back in
start-time order; an uncovered hour billing at the day's first band; band naming
by label, by window, and the named types keeping their own; the flat-beside-timed
refusal in both directions, allowed across seasons, several timed bands together,
and editing a band not colliding with itself; a new version carrying band labels.
`backend/tariffs/test_flat_timed_validation.py` covers the model and admin.
`test_error_codes.py` checks the flat schedule error on direct and nested writes,
explicit full days and weeks, legacy PATCH ordering and switching types.
`backend/invoices/test_contract_context.py::ContractPdfSeasonalTariffTests`
covers a three-band contract printing every band.
`backend/tariffs/test_midnight_bands.py` (8, #837): `in_window` for ordinary,
wrapping, end-at-midnight and whole-day windows; an HT/NT tariff with NT
22:00–06:00 billing night hours at NT and day hours at HT; the weekday being the
timestamp's own; and a stored night band resolved through the engine.
`backend/tariffs/test_band_timezone.py::BandsResolveInSwissLocalTimeTests` (5,
ADR 0026): UTC-aware timestamps resolve on the Swiss wall clock — 06:30 and
22:30 CEST, 06:30 CET, Saturday 00:30 CET (Friday in UTC) and 1 April 00:30
CEST (31 March in UTC).
`backend/invoices/test_civil_time_billing.py` (5): a reading at 23:45 CET on
31 January bills in January and 00:00 in February; a full Swiss summer day of
hourly readings bills 16 h HT and 8 h NT; a move-out takes effect at Swiss
midnight; an offset-less CSV reading is priced with the dynamic price of the
same Swiss quarter-hour; SDAT production and Swiss-time CSV consumption share
one timestamp and allocate. Frontend:
`frontend/tests/tariff-bands.test.ts` (11) covers band naming and the chart
giving each unnamed band its own labelled series while leaving HT/NT and flat
tariffs as they were.

**Tests (§3.2b).** `backend/tariffs/test_seasonal_periods.py` (16): month-range wrapping;
the parsed masks being memoised; a winter flat band not pricing July; seasons and
time bands combining into four prices; a band with no months still pricing every
month; the unpriced-hour fallback staying inside its own season; weekday and month
restrictions applying together; and the write-time validation of both masks.
`backend/tariffs/test_versioning.py` covers a new version keeping each band in its
own season. `backend/invoices/test_contract_context.py::ContractPdfSeasonalTariffTests`
(4) covers the contract rows. Frontend: `frontend/tests/tariff-recurrence.test.ts` (22)
covers parsing, naming, display ordering, the toggle group's blank-means-all and
refuse-empty rules, and the chart stepping between seasons.
Display order: `frontend/tests/tariff-rate-lines.test.ts` (prices, changes and
ties), `tariff-draft-bands.test.ts` (errors and actions follow their draft),
`tariff-overview-list.test.ts` (price-change form) and
`import-warning-modals.test.ts` (import preview).
`tariff-price-history.test.ts` checks that the grid reference keeps the API order.
`tariff-price-delta.test.ts` covers overlapping seasons and incomplete comparisons.
The draft and feed-in form tests cover Keep, Cancel, keyboard focus,
sibling actions and switching pricing.

### 3.2a Importing bands from a grid operator's publication

Tariffs no longer have to be typed in from a PDF. `POST
/api/v1/tariffs/imports/vse/preview/` reads a grid operator's Art. 7b StromVV
tariff publication and reports the `Tariff` + `TariffPeriod` records it would
create; `.../apply/` creates the ones the user selects. Imported tariffs are
ordinary tariffs — nothing in this document special-cases them.

For a known operator and unambiguous site postal code, the preview also
returns the available ElCom H4 standard-product references for the document
years. The wizard compares the selected rates with those benchmarks and can
flag a possible missing federal grid surcharge or a unit error. This is
advisory only. Apply, percentage bases and invoice pricing do not use these
figures. See [VSE tariff import §9.1](2026-09-vse-tariff-import.md#91-elcom-comparison).

Two consequences are worth knowing here, because they follow from the shape of
`Tariff` and `TariffPeriod` rather than from the import:

- One published tariff carrying both a base fee and a per-kWh price becomes
  **two** tariffs, because `Tariff` has a single `billing_mode`, named
  `"… (Grundpreis)"` and `"… (Arbeitspreis)"`. An eligible `power` component adds
  an optional `"… (Leistungspreis)"` proposal. It is never preselected.
- Seasonal bands (`months[]`) are imported: bands are grouped by their month
  set and the band shape is decided per season. Groups whose months
  merely *overlap* are refused, because which one prices the shared months
  would be ambiguous.
- A published base price is an amount per month, but the document cannot say
  *who* pays it, so the preview asks: a fee row is imported as
  `shared_monthly_fee`, `monthly_fee` or `per_metering_point_monthly_fee` at
  the user's choice. The yearly modes are never offered — they read
  `fixed_price_chf` as a per-year amount.
- What decides the shape of a published multi-band tariff is the number of
  **distinct prices**, not the number of windows: a three-window/two-price
  document maps onto one `high` and two `low` rows, while three or more
  distinct prices become unnamed `band` rows (§3.2c).

Full mapping table, the constructs that are refused, and the fetch guards:
`2026-09-vse-tariff-import.md`.

### 3.2d One-off charges and `TariffCategory.OTHER`

A cost that happens once is not a tariff: it is a `Charge` (`invoices/models.py`),
specified in [2026-10-variable-charges.md](2026-10-variable-charges.md). The
engine adds each bearer's share after the tariff lines (`charges.py`,
`engine.py`), as an `InvoiceItem` with `item_type = fee`, `tariff_category =
other`, `unit = flat`, quantity 1 and `sort_order = 950`. `TariffCategory.OTHER`
exists only for these lines: `Tariff.clean` rejects it for a tariff.

### 3.3 Energy types

| Value | Meaning |
|---|---|
| `local` | Energy produced and consumed within the ZEV (solar/battery) |
| `grid` | Energy drawn from the public grid |
| `feed_in` | Surplus energy exported to the grid |

### 3.4 Billing modes

| Mode | Quantity source | Unit price source | Unit |
|---|---|---|---|
| `energy` | kWh from timestamp allocation | `TariffPeriod.price_chf_per_kwh` (HT/NT aware) | `kWh` |
| `fixed_share` | Local kWh from timestamp allocation | Feed-in + producer share × (grid − feed-in), then the optional zero floor and price cap | `kWh` |
| `percentage_of_energy` | kWh from timestamp allocation | `sum(grid ENERGY tariff prices at ts) × (TariffPeriod.percentage / 100)` (band resolved per timestamp, HT/NT aware like `energy`) | `kWh` |
| `demand` | One allocated share per confirmed month with external consumption | Share of the verified CHF amount (§4.6a) | `flat` |
| `monthly_fee` | Months with a billed day of membership (§4.6.1) | `fixed_price_chf` | `month` |
| `yearly_fee` | Months with a billed day of membership (§4.6.1) | `fixed_price_chf / 12` | `month` |
| `per_metering_point_monthly_fee` | Sum of metering-point-months | `fixed_price_chf` | `month` |
| `per_metering_point_yearly_fee` | Sum of metering-point-months | `fixed_price_chf / 12` | `month` |
| `shared_monthly_fee` | Number of charged months (see §4.6.3) | Derived: `fixed_price_chf` divided per month by that month's participant count (`split_key = equal`) or weight sum (`split_key = weight`) | `month` |
| `shared_yearly_fee` | Number of charged months (see §4.6.3) | Derived: `fixed_price_chf / 12` divided per month by that month's participant count (`split_key = equal`) or weight sum (`split_key = weight`) | `month` |

> **`fixed_price_chf` changes meaning for the two shared modes.** For every
> other fixed fee it is the amount *one participant* pays. For `shared_*` it is
> the amount the *whole community* pays, which the engine divides between its
> members. Their unit price is therefore derived rather than configured.

### 3.5 Invoice and InvoiceItem

See `SPEC-2026-invoice-lifecycle-comms` for lifecycle details.  Relevant fields
produced by the engine:

**Invoice** (created per participant per period):

| Field | Description |
|---|---|
| `total_local_kwh` | Sum of local energy allocated to this participant |
| `total_grid_kwh` | Sum of grid energy allocated to this participant |
| `total_feed_in_kwh` | Sum of exported energy allocated to this producer |
| `total_local_sold_kwh` | Sum of locally sold energy allocated to this producer (personal plus community share) |
| `local_sale_chf` | The producer-credit groups as a positive amount: what the producer was credited for locally sold energy |
| `local_sale_feed_in_chf` | What local sales would earn at the export rates (§4.5.2). Null if any sale cannot be priced, zero if there were no sales. Informational only. See `2026-09-annual-zev-report.md` |
| `subtotal_chf` | Sum of all line-item totals |
| `vat_rate` | Resolved VAT rate (decimal fraction, e.g. `0.0810`); 0 unless `vat_mode = registered` |
| `pass_through_chf` | Sum of pass-through charge shares for registered ZEVs, zero otherwise (§4.8) |
| `vat_base_chf` | Under `vat_mode = registered`, the ZEV's supplies to the participant. Excludes local producer credits, feed-in and pass-through charges (§4.8). Null in the other modes |
| `vat_chf` | `(vat_base_chf ?? subtotal_chf) × vat_rate`, rounded to 0.01 |
| `embedded_vat_chf` | Non-recoverable VAT folded into the line totals under `vat_mode = inclusive`; null otherwise (§4.8) |
| `rounding_chf` | Adjustment for rounding the payable amount to CHF 0.05, zero when disabled (§5.1) |
| `total_chf` | `subtotal_chf + vat_chf + rounding_chf` |
| `credit_applied_chf` | Open credit notes of the participant set against the total after VAT (default 0), see §4.9. For positive totals, `amount_due_chf` is `max(total_chf − credit_applied_chf, 0) + due_rounding_chf`. Payouts keep `total_chf` |

**InvoiceItem** (one per tariff and bucket, optionally split by band, plus one per charge and per monthly demand share):

| Field | Description |
|---|---|
| `item_type` | `local_energy`, `grid_energy`, `feed_in`, `demand`, `fee`, or `credit` |
| `tariff_category` | Tariff category or `other` for a one-off charge |
| `description` | Tariff description (§7.2) or charge description with a marker for shared costs |
| `quantity_kwh` | Accumulated kWh or months, or 1 for a charge or demand share |
| `demand_evidence` | Nullable private JSON snapshot of the monthly statement, distribution digest, VAT and participant grid kWh |
| `unit` | `kWh`, `month` or `flat` |
| `unit_price_chf` | Effective price per unit |
| `total_chf` | Tariff line after group rounding (§5) or apportioned charge amount |
| `sort_order` | Display order (§7.3) |

---

## 4. Algorithm: `generate_invoice(participant, period_start, period_end)`

Generation and preview call `invoices.pricing.price_invoice`
([ADR 0046](../adr/0046-pure-invoice-pricing.md)). The engine streams personal
consumption, personal production, community consumption, and community
production, each in timestamp order. Each billable reading carries its stored
resolution for dynamic price lookups (§4.4.3). The engine uses the returned
tariff and band IDs to build line descriptions and persist the invoice.

The [participant savings estimate](2026-12-participant-savings.md) uses
`invoices.replay.consumption_replay` to resolve official purchases and
`price_invoice` to price the recorded and hypothetical local share by month.
Both use `pricing_inputs` for rate resolution and tariff treatment. Invoices
resolve VAT at the invoice period end. Replay uses the end of each selected
month segment and bypasses persistence. Manual and variable ElCom prices
and own-system data remain in statistics and never affect applied tariffs.

For the [load-shifting prototype](2026-12-load-shifting.md), personal
`BillableReading` rows retain the assignment UUID. It pairs quarters on the
same meter within a day. Pricing ignores this internal field. The prototype
adjusts personal and pool demand on a copy and reuses monthly replay.

Regeneration refuses partial replacement of an overlapping draft: the new period must contain the entire old period before any pricing or deletion.

The engine runs **inside a single database transaction**.

### 4.0 Guard rails

Persisted generation and issued-invoice replacement call `lock_invoice_generation`
before locking invoices. PostgreSQL holds the locks until the transaction ends.

1. Shared advisory lock on participant links for this ZEV ([ADR 0049](../adr/0049-coordinate-participant-links-and-invoice-numbering.md)).
2. ZEV `FOR KEY SHARE` to synchronize with restore ([ADR 0038](../adr/0038-invoice-generation-lock-order.md)).
3. Participant `FOR UPDATE` by primary key, excluding the related party. Refuse a missing or archived recipient before changing any existing invoice.
4. The community's billing-input advisory lock, shared with SDAT/CSV writes and reading deletions, before reading prices or metering inputs ([ADR 0041](../adr/0041-billing-input-advisory-lock.md)).
5. Overlapping invoice rows `FOR UPDATE`, ordered by primary key, before checking their status or deleting them. Approval uses the same invoice-row lock.
6. Applicable dynamic sources in primary-key order, using PostgreSQL `FOR NO KEY UPDATE` ([ADR 0019](../adr/0019-frozen-dynamic-price-evidence.md)).
7. The ZEV row `FOR NO KEY UPDATE` to allocate the invoice number.

A calculation preview checks the same recipient without locking it. It takes
only locks 2 and 4 so it prices the same readings whose intervals it validates.

Pricing and numbering may still serialize on shared dynamic-price sources and the ZEV row.

- An `approved`, `sent` or `paid` invoice overlapping the requested inclusive period for the same participant → **raise `InvoiceNotReplaceableError`** (a `ValueError`); so does a never-approved overlapping invoice the period does not fully cover ([invoice lifecycle §4.4](2026-03-invoice-lifecycle-and-communication.md#44-regeneration-rules)).
- After successfully creating the replacement, delete overlapping drafts and never-approved cancellations (`approved_at` null) through `reading_impact.settle_regeneration`. Keep issued cancellations with their numbers next to the new draft (ADR 0037). `_replaceable_overlapping_invoice_ids` locks overlaps and applies `replacement_blocker` before pricing.

### 4.1 Collect metering points

Metering points are resolved through **`MeteringPointAssignment`** (not a direct FK).

- **Consumption MPs:** `meter_type ∈ {consumption, bidirectional}`, assigned to participant, assignment window overlaps `[period_start, period_end]`.
- **Production MPs:** `meter_type ∈ {production, bidirectional}`, same assignment-overlap filter.
- **Community MPs:** same meter types, with a `COMMUNITY` assignment overlapping the period.
- **ZEV-wide pools:** every meter of the relevant type, regardless of assignment or active status (ADR 0013).

Assignment overlap condition:
```
assignment.valid_from ≤ period_end
AND (assignment.valid_to IS NULL OR assignment.valid_to ≥ period_start)
```

Overlap selects candidates. The assignment on the reading's Swiss civil
date determines who pays (§4.3). Both assignment dates are inclusive.

### 4.2 Collect readings

| Reading set | Metering points | Direction | Time window |
|---|---|---|---|
| `participant_consumption` | Participant's consumption MPs | `IN` | `period_window(period_start, period_end)`: `[period_start 00:00, period_end+1 00:00)` Europe/Zurich, as UTC instants |
| `participant_production` | Participant's production MPs | `OUT` | same |
| `community_consumption` | Community consumption MPs | `IN` | same |
| `community_production` | Community production MPs | `OUT` | same |
| `zev_production_by_ts` | ZEV-wide production MPs | `OUT` | same, grouped by timestamp |
| `zev_consumption_by_ts` | ZEV-wide consumption MPs | `IN` | same, grouped by timestamp |

The time window uses **exclusive upper bound**: readings at midnight on the day after `period_end` are excluded.

Exact-timestamp allocation requires one supported reading resolution across
the physical ZEV pool for the requested period. The check includes unassigned
meters and uses the pool-totals filters. An empty pool or a single supported
resolution (`15min`, `30min`, `hourly` or `daily`) passes. Mixed or unsupported labels
raise `AllocationError` with the labels found. The check uses stored labels.
Completeness and timestamp alignment are separate. Static tariffs price a
daily total at its stored timestamp; dynamic tariffs apply the reading-interval
rule (§4.4.3). Reject unknown labels first. A half-hourly, hourly or daily reading
inside a premium tariff window then takes precedence over a mixed pool.

### 4.3 Timestamp-level energy allocation (consumers)

The pool includes only internal `MeterReading` data. The independent
[physical ZEV reconciliation](2026-12-physical-zev-reconciliation.md) comparison reads these flows before
splitting common loads. Grid connection readings never enter allocation,
pricing, correction detection or invoice statistics.

For **each** consumption reading (ordered by timestamp):

```
ts          = reading.timestamp
resolution  = assignment_at(metering_point_id, ts)   # holder + allocation_mode, or None for a gap

IF resolution is None:
    SKIP this reading, count as a gap             (no assignment covers ts)
IF resolution.allocation_mode != PERSONAL OR resolution.holder_id != participant.id:
    SKIP this reading, NOT counted as a gap        (community energy — see §4.3a — or somebody else's meter)

participant_kwh       = reading.energy_kwh
zev_consumption_at_ts = sum of all IN readings at ts across ZEV
zev_production_at_ts  = sum of all OUT readings at ts across ZEV
local_pool_at_ts      = min(zev_production_at_ts, zev_consumption_at_ts)

IF zev_consumption_at_ts > 0 AND local_pool_at_ts > 0:
    participant_share  = participant_kwh / zev_consumption_at_ts
    r_local            = local_pool_at_ts × participant_share
ELSE:
    r_local = 0

r_grid = participant_kwh − r_local
```

A meter can appear in both reading sets when its assignment changes mid-period.
`assignment_at` prevents double billing by selecting the mode at each timestamp.
Personal readings go to the holder in full. Community readings are split by
weight and priced per participant (§4.3a). Only unassigned readings count as gaps.

At each timestamp, the **local** pool is the lesser of total production and
total consumption. The rest of each participant's consumption comes from the **grid**.

The physical totals include **every** ZEV meter, as in dashboards, PDFs and
annual statements (ADR 0013). Unassigned readings contribute to the pool
but appear on no bill. Deactivated meters still follow their assignments
because `is_active` affects inventory only (§4.6.5).

**Assignment matching** uses the *civil date* of the reading's timestamp in Europe/Zurich (`allocation.validity.civil_date(ts)` — raises on a naive datetime), consistent with period, tariff-validity, and completeness conventions (ADR 0026). A reading at 23:45 Swiss time on the day an assignment ends belongs to that day's holder; 00:15 the next day belongs to the next holder, whatever the UTC date.

**Fail-fast contracts** (implemented in `allocation/split.py`): all inputs must be `Decimal` (`TypeError` otherwise) and non-negative (`InvalidAllocationInputError`); a participant's draw above the community's total consumption, a producer's output above the community's total production, or a participant's share above the total in `proportional_share`, raises `InvalidAllocationInputError` — with consistent data these are impossible (the total includes the participant's own reading), so they indicate duplicate readings or the wrong metering-point scope. No arithmetic is clamped silently. All allocation failures (`InvalidAllocationInputError`, and `OverlappingAssignmentWindowsError` from the assignment-window index) derive from `AllocationError` (a `ValueError`), so the billing API reports them as HTTP `400` with the underlying message instead of the `409` reserved for an existing invoice (ADR 0013).

When any readings fall in assignment gaps, the engine logs a warning with
the ZEV ID and a count for each of the four reading sets (§4). If a gap
appears in both personal and community readings, the engine counts it
once, on the personal side. The metering data-quality check flags meters
without any assignment overlapping the period, which fall outside these
queries.

### 4.3a Community-allocated energy (shared metering points)

For a `COMMUNITY` assignment, `participant` remains the holder of record.
The engine splits each reading against the physical pool, then prices each
eligible participant's weighted share.

```
FOR EACH reading IN community_consumption:
    ts = reading.timestamp
    assignment = assignment_at(reading.metering_point_id, ts)
    IF assignment is None OR assignment.allocation_mode != COMMUNITY:
        SKIP    (a gap, or this window is personal — billed in §4.3 instead)

    day = civil_date(ts)
    IF day < participant.valid_from OR (participant.valid_to IS NOT None AND day > participant.valid_to):
        SKIP

    weight_sum = allocation_weight_sum_by_date.get(day)
    IF weight_sum is None:
        SKIP    (no positive total weight)
    share = participant.allocation_weight / weight_sum

    r_local, r_grid = split_consumption(reading.energy_kwh, zev_consumption_at_ts, zev_production_at_ts)
    price positive quantities r_local × share and r_grid × share under bucket="shared" (§4.4)
```

`allocation_weight_sum_by_date` sums weights over inclusive membership dates
and omits days with no positive total. A zero individual weight gives a zero
share. With all weights at the default `1`, each share is `1 / headcount`.

For a full `generate_invoices_for_zev` run, this map is built once from the
batch's participant rows and stored in `InvoiceGenerationContext`; every
participant invoice reads the same map. Direct single-invoice generation
builds it on demand and produces the same totals.

`zev.participants.for_billing_period(start, end)` selects unarchived memberships
that share at least one [civil date](2026-09-swiss-civil-time.md) with the period.
The queued participant count and the worker
use this selection even when a member has no assigned meter or no charges.
The overview and readiness use the same membership dates (invoice lifecycle
§5.5–5.6a). Historical weight windows use `include_archived=True` so removing
contact details leaves every other member's share unchanged. Community energy
is still apportioned on each reading's date.

**Shared-build failure.** `generate_invoices_for_zev` builds the
`InvoiceGenerationContext` once, before the per-participant loop. If that
build fails, the batch creates no invoices, records one failure entry per
participant in scope (all carrying the same error), and returns normally so
the Celery task writes its FAILED audit event (ADR 0011). The build is not
retried per participant. `SoftTimeLimitExceeded` is never swallowed. An
empty participant list returns an empty result without building the context.
Unexpected batch failures can trigger an [operator alert](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts).

Community production follows the same membership and weighting rules.
Local sales use `shared_producer_credit` to keep credits separate from
consumption charges. Exports use `shared`. Invoice kWh totals include both
personal and shared energy.

### 4.4 Consumer energy pricing (per timestamp)

The pricing rules live in `backend/tariffs/pricing.py`, shared by the engine
and the views that show a price (tariff progression, tariff overview, readiness,
feasibility prefill):

| Function | Rule |
|---|---|
| `is_active(item, day)` | `valid_from <= day <= valid_to`; `valid_to = None` is open-ended |
| `is_active_during(item, start, end)` | in force on at least one day of `start..end` |
| `invoice_vat_rate(period_end)` | the invoice's one rate (§4.8) |
| `daily_vat_rate(rates, day)` | the rate on `day`, for day-by-day views only (`2026-11-tariff-progression.md` §5.5) |
| `bears_input_vat(tariff)` | §4.8 classifier |
| `with_input_vat(tariff, net, rate)` | `net × (1 + rate)` if the tariff bears input VAT, else `net` |
| `gross_price(vat_mode, tariff, net, rate)` | Shared by the price feed and progression. Registered mode applies VAT except to per-kWh feed-in, inclusive mode uses input VAT, unregistered mode returns `None` (entered price is final). |
| `percentage_base(tariff, net_base, gross_base)` | net base if the percentage tariff bears input VAT, else gross (§4.8) |
| `DynamicSeries` | a source's stored points; `point_at(ts)` returns the interval and price by bisection, `price_at(ts)` returns the price, and both return `None` for a gap |
| `floored(tariff, price)` | `max(price, minimum_price_chf_per_kwh)` when a minimum is set |
| `is_statutory_premium(tariff)` | a dynamic tariff in `statutory_premium` mode |
| `quarter_bounds(day)` | the first day of the calendar quarter containing `day` and of the next quarter; shared by premium pricing and readiness |
| `quarterly_reference_price(rmp_series, ts)` | the reference price of the point spanning exactly the Zurich calendar quarter containing `ts`, `None` otherwise; shared by premium pricing and readiness |
| `civil_quarter(ts)` | the UTC bounds of the Zurich quarter containing `ts` |
| `quarter_premium(tariff, ts, rmp_series)` | `max(0, minimum − RMP)` for `ts`'s quarter, or `None` without a reference point spanning exactly that quarter (displays; billing raises `QuarterlyRmpMissing`) |
| `price_at(tariff, ts, *, series=None, rmp_series=None, band=…)` | `(price, band)`: dynamic from `series`, with either a contractual floor or the statutory premium from `rmp_series`, no band, `None` for a missing market price. Static by its band at `ts` (or the passed `band`), `0` without one |

After computing `r_local` and `r_grid` for a reading at timestamp `ts`:

#### 4.4.1 Standard energy tariffs (`billing_mode = energy`)

For each `(energy_type, quantity)` in `{(local, r_local), (grid, r_grid)}` where `quantity > 0`:

1. Find all tariffs where `billing_mode = energy`, `energy_type` matches, and tariff is active on `civil_date(ts)`.
2. For each matching tariff, resolve the price via period matching (§3.2).
3. Accumulate: `quantity` kWh at `quantity × price` CHF.

#### 4.4.2 Percentage-of-energy tariffs (`billing_mode = percentage_of_energy`)

These tariffs price energy as a percentage of the **grid base price sum**. The
percentage is not a single value on the tariff: like an energy tariff, a
percentage tariff carries `TariffPeriod` bands, each with its own percentage,
time window, weekdays and months, resolved by the **same** band resolution
rule as §3.2/§3.2b/§3.2c — see SPEC-2026-percentage-tariff-bands for the full
design (data model, migration from the single-percentage shape, engine,
documents, transfer archive, frontend).

1. **Grid base price sum** = sum of `price_chf_per_kwh` at `ts` for all tariffs where `billing_mode = energy` AND `energy_type = grid` AND active at `civil_date(ts)`.
2. For each percentage tariff with at least one band, resolve the band at `ts` (`TariffResolver.percentage_bands`, the same memoised `tariffs.periods.resolve_band` as `price_at`). When the resolved band's percentage is non-zero and the tariff's `energy_type` matches (a zero-percent band produces no line and does not resolve the grid base):
   - `effective_price = grid_base_price_sum × (band.percentage / 100)`
   - Accumulate: `quantity` kWh at `quantity × effective_price` CHF, keyed by the resolved band so §4.7a can itemise it like an energy band.
   - Also track `base_total = quantity × grid_base_price_sum` (used for description rendering and `effective_percentage`, the blended rate an unitemised multi-band line actually billed at).

Generation, preview, replacement and batch preflight require a priced grid
component for billable non-zero percentages. See [percentage bands §5.2](2026-09-percentage-tariff-bands.md#52-engine-invoicesenginepy)
for missing bases, explicit zero rates and error codes.

**Fixed producer share.** The price follows the
[feature spec](2026-12-fixed-share-local.md#settlement): the grid base above, one
feed-in base and any included add-ons. `TariffResolver.rates` returns an unbanded
`EnergyRate`. The rate cache key includes every input tariff, and dynamic inputs
must price the whole reading. Preflight calls the same resolver for each billable
reading, so it also finds missing feed-in prices when nothing is exported.

#### 4.4.3 Dynamic tariffs (`Tariff.dynamic_source` set)

A dynamic tariff still bills `billing_mode = energy`, so §4.4.1's loop reaches
it exactly like a static tariff — the branch is entirely inside price
resolution, not in which tariffs are selected.

Until [release sign-off](2026-11-feed-in-spot-premium.md#53-release-gate),
an active `bfe_market_price` source blocks batch preflight, invoice preview
and generation with `bfe_market_billing_unavailable` (HTTP 409 for generation).
This includes spot-only and premium tariffs restored with complete prices.
The gate leaves `bfe_rmp` tariffs with a floor unchanged.

For statutory premium pricing, the resolver adds `max(0, minimum − RMP)` to
the signed market price. The reference point must span the full Zurich
calendar quarter. A missing or partial reference point raises
`QuarterlyRmpMissingError` (`quarterly_rmp_missing`); a missing market price
raises `DynamicPriceGapError` (`dynamic_price_gap`), including when no one
market-price interval covers the whole quarter-hour reading. Single generation and
batch preflight reject non-quarter-hour readings in the community totals
during the premium tariff’s validity: consumption-meter imports and
production-meter exports of every internal ZEV meter, assigned or not (ADR 0013).
The period's resolution set answers this check for a full-period tariff or
when all readings are quarter-hourly. Otherwise the tariff window is checked.
Coarse readings yield `premium_reading_resolution`. A premium tariff without confirmed settlement
yields `premium_settlement_required`, including an older record whose
declaration defaults to false. Both abort generation and batch preflight.

Generation records `InvoiceDynamicSourceEvidence` for each price source of
every applicable dynamic tariff before committing. Premium tariffs retain
both sources. Each row freezes the source, tariff UUID and the
intersection of invoice and tariff validity as a `period_window` (Swiss
midnights, stored as UTC instants; rows written before ADR 0026 keep their
UTC-midnight windows and stay valid protected ranges). These rows survive tariff edits
and use `PROTECT` on the source. Storage and clearing lock the same source
rows `FOR UPDATE` before checking retained evidence. Drafts protect prices; cancelled
invoices no longer protect points but still retain the source row. Applicable
windows are conservative, including tariffs that produced no line items.
Invalid dynamic configurations reuse `Tariff._dynamic_source_errors()` and
`Tariff._feed_in_premium_errors()` and raise `DynamicTariffError` (`code=invalid_dynamic_tariff`), including legacy
refund links.

Before queueing a batch, the engine checks dynamic tariff configuration and
price coverage. It streams readings through `_reading_rows`, skipping assignment
gaps and personal readings whose holders are outside the batch. It includes
community readings on days with positive total weight (§4.3a). At least one
participant then has a positive share, so the batch can split each eligible
reading once. For each timestamp and resolution it records the energy types
with positive quantities from `split_consumption` (§4.3) or `split_production`
(§4.5) before rounding. Workers repeat price validation under source locks (ADR 0019).

Resolve the tariff's `DynamicTariffSource` series through
`engine.TariffResolver.price_at(tariff, ts, reading_resolution=…)`.
Personal and community energy, export credits, and the dynamic grid base in
§4.4.2 use the [same reading-interval rule](2026-09-dynamic-tariffs.md#92-the-refusal).
Dynamic lines have `period=None` and never itemise by band (§4.7).

### 4.5 Producer credit allocation (per timestamp)

For **each** production (feed-in) reading:

```
ts          = reading.timestamp
resolution  = assignment_at(metering_point_id, ts)
IF resolution is None:
    SKIP this reading, count as a gap
IF resolution.allocation_mode != PERSONAL OR resolution.holder_id != participant.id:
    SKIP this reading, NOT counted as a gap   (community production — §4.3a — or somebody else's meter)
produced_kwh          = reading.energy_kwh
zev_production_at_ts  = sum of all OUT readings at ts
zev_consumption_at_ts = sum of all IN readings at ts
local_pool_at_ts      = min(zev_production_at_ts, zev_consumption_at_ts)
export_pool_at_ts     = max(zev_production_at_ts − zev_consumption_at_ts, 0)

IF zev_production_at_ts > 0:
    producer_share   = produced_kwh / zev_production_at_ts
    local_sold_kwh   = local_pool_at_ts × producer_share
    exported_kwh     = export_pool_at_ts × producer_share
ELSE:
    local_sold_kwh = 0
    exported_kwh   = 0
```

Same assignment matching (civil date), fail-fast contracts, and gap logging as §4.3.

#### 4.5.1 Local energy credit

For `local_sold_kwh > 0`, multiply matching local `energy`,
`percentage_of_energy` and `fixed_share` rates by the negated sold quantity.
A negative rate reverses the transfer. The stored kWh remain positive.

These are accumulated in a separate **`producer_credit`** bucket so the line item is distinct from the consumer's local-energy charge.

#### 4.5.2 Feed-in compensation

For `exported_kwh > 0`, `invoices.pricing._price_production`
applies all matching `energy` and banded `percentage_of_energy` tariffs.
The latter use the grid base and resolved percentage band from §4.4.2,
including band itemisation and the VAT base rules of §4.8. Positive rates
produce credits and negative rates produce charges. Personal exports use the
`default` bucket, and community exports use `shared` after allocation by
the participant's date-granular weight share (§4.3a).

`TariffResolver.feed_in_rates` resolves each production reading at most once.
With exports, a dynamic price gap or missing required grid base fails billing.
An HKN add-on credits the same kWh on a separate line.
The same rates price any local-sale comparison. Without an active tariff,
the engine records exported kWh without a credit. A local sale without a
feed-in rate makes the comparison unknown.

Both 4.5.1 and 4.5.2 resolve their price through the same `price_at` funnel as
§4.4.1, so a dynamic `feed_in` tariff (§4.4.3, §3.1.2) credits the export at
its fetched series price — including negative values, which pay the exporter
*less* than zero for feeding in at a moment the grid is oversupplied.

### 4.6 Fixed-fee tariffs

Fixed fees are computed **after** all timestamp-level processing.  They apply to every tariff whose `billing_mode ∉ {energy, percentage_of_energy, fixed_share, demand}`.

#### 4.6.1 Billable months and membership

For each tariff version, **billed days** are days covered by both the invoice
period and that version. A **billable month** contains at least one billed day.
All dates are inclusive. A missing `valid_to` leaves the end open.

For plain monthly and yearly fees, `member_months` counts calendar months
with at least one billed day of membership, regardless of readings or meter
assignments. Each version counts separately, without daily proration.

If billing starts on Jan 15, a participant who left on Jan 14 owes nothing
for January. A participant whose last day was Jan 15 owes the full month.

#### 4.6.2 Per-mode computation

| Mode | quantity | unit_price |
|---|---|---|
| `monthly_fee` | `member_months` | `fixed_price_chf` |
| `yearly_fee` | `member_months` | `fixed_price_chf / 12` |
| `per_metering_point_monthly_fee` | `metering_point_months` (see below) | `fixed_price_chf` |
| `per_metering_point_yearly_fee` | `metering_point_months` (see below) | `fixed_price_chf / 12` |
| `shared_monthly_fee` | `charged_months` (see §4.6.3) | derived — see §4.6.3 |
| `shared_yearly_fee` | `charged_months` (see §4.6.3) | derived — see §4.6.3 |

Omit a plain fee line when `member_months = 0`. Otherwise keep it even at CHF 0.00.

**Metering-point-months:** for each billable calendar month in the tariff overlap, count the number of **distinct metering points** assigned to the participant during that month. A metering point counts for a month if:
- It has an assignment to the participant overlapping that month.
- The window that **owns** the month (see §4.6.4) is a `PERSONAL`-mode assignment to the participant — a month owned by a `COMMUNITY`-mode window (or by another participant's window) is excluded from this personal count and billed separately in §4.6.4, with the same per-window care as the §4.3 energy gate (a meter personal in one month and community the next counts in the first and is excluded from the second). Ownership makes the counts disjoint by construction: a mid-month mode switch or holder change bills the month exactly once, on whichever side the owning window names.

Sum across all months to get the total metering-point-months.

If `metering_point_months = 0`, the tariff produces no line item — but a participant with zero personal metering points may still owe a community metering-point contribution (§4.6.4).

#### 4.6.3 Shared fees

For `shared_monthly_fee` and `shared_yearly_fee`, `fixed_price_chf` is the
amount the **community** pays, not the amount each participant pays.  The
engine divides it between the participants active in each billed month.

**The denominator depends on `tariff.split_key`** (`SPEC-2026-08-shared-metering-points`
§7.2). `split_key = equal` (the default) keeps the structure below verbatim —
the numerator is `1` and `N` is the headcount, so existing shared-fee tariffs
produce byte-identical invoices. `split_key = weight` replaces `N` with the
**sum of `Participant.allocation_weight`** active that month
(`allocation_weight_sum_by_month`) and the numerator with this participant's
own weight — the same key a `COMMUNITY`-mode metering point always uses
(§4.6.4). With every weight at the default `1`, `weight` and `equal` agree
exactly.

**Exclusion of zero-value shares:** a member whose charged months produce a
share that rounds to CHF 0.00 (half-up, like every rendered amount) gets no
line item at all — the same rule as the per-metering-point gate in §4.6.4.
This covers a zero-weight member under `split_key = weight`, who previously
received a bogus "`N Monate / CHF 0.00`" line, and equally a `SHARED_*` fee
configured at `fixed_price_chf = 0` under *either* split key — both shapes
bill nothing. Plain fees follow §4.6.2.

**Both denominators are clamped to the same months as the numerator** — the
overlap of the invoice period *and this tariff's own validity*, not the period
alone. A tariff clipped inside the period (a version starting mid-month, which
tariff versioning makes ordinary — §3.1.1) otherwise counts a participant who
is a member of the calendar month but not of the part the tariff actually
bills: they land in the denominator while the numerator loop below skips them,
and the community recovers less than the whole fee. The weight-sum helper
therefore takes the tariff, exactly as the headcount helper always has.

```
monthly_amount = fixed_price_chf / 12  if shared_yearly_fee else fixed_price_chf
IF split_key == WEIGHT:
    numerator   = participant.allocation_weight
    denominator_for(month) = allocation_weight_sum_by_month(tariff)[month]  # weights active in the BILLED window
ELSE:
    numerator   = 1
    denominator_for(month) = N   # headcount over the same billed window, as below

total = 0
charged_months = 0
for each billable month M in the tariff overlap:
    billed_from, billed_to = first and last billed days of M (§4.6.1)
    N = participants of the ZEV whose validity overlaps [billed_from, billed_to]
    if denominator_for(M) is absent or zero:
        continue
    if this participant's validity does not overlap [billed_from, billed_to]:
        continue                     # not a member that month
    total += monthly_amount × numerator / denominator_for(M)
    charged_months += 1

quantity   = charged_months
unit_price = total / quantity        # derived; the average monthly share
```

If `charged_months = 0`, the tariff produces no line item.

**Both sides are evaluated per month.**  The denominator `N` is community-wide;
the months summed are only those this participant was a member of.  Getting
either wrong breaks reconciliation:

- Computing `N` once over the whole period would let a member joining in
  February retroactively dilute January's share.
- Summing every month the *tariff* was live, rather than every month the
  *participant* was a member, would bill a mid-period joiner for months before
  they arrived and over-recover the fee.

**Membership is tested against the billed part of the month**, not the whole
calendar month.  A period opening on Jan 15 therefore excludes a participant
whose validity ended Jan 10 — they receive no invoice for the period, so
counting them into `N` would leave the community short.
A reversed membership contributes neither headcount nor weight.

**Participant count source.**  `N` is derived from the ZEV's participants, not
from which invoices happen to exist.  Generating a single participant's invoice
in isolation therefore yields the same share as a full ZEV run.

**Reconciliation property.**  Across a full
`generate_invoices_for_zev(zev, period_start, period_end)` run, each version's
`monthly_amount` is recovered once per month with a positive denominator,
subject to the rounding below.

**Rounding.**  Line totals are rounded half-up to the centime independently
(§6), so a fee that does not divide evenly can miss the monthly amount by up to
half a centime per participant, in either direction: CHF 100 across 3
participants bills 33.33 each and recovers 99.99; across 6 it bills 16.67 each
and recovers 100.02.  This is deliberate.  The alternative — assigning the leftover
centimes to one participant by a deterministic order — couples every invoice to
the others and reconciles only when every participant is actually invoiced.
Consistent with the treatment of an indivisible local-energy pool, where the
unallocated remainder likewise stays where it falls rather than being
force-balanced (`ADR-0002`, §4.3).

**Owner participation.**  No special-casing: `N` counts every active
`Participant` row, and a ZEV owner who holds one is counted like any other
member.

#### 4.6.4 Community metering-point fees

For `per_metering_point_monthly_fee` and `per_metering_point_yearly_fee`,
each **active** metering point whose month is *community-owned* (defined
below) contributes its own fee — split by weight, month-granular — in
addition to (not instead of) the participant's personal
metering-point-months count from §4.6.2:

**Window ownership of a month.** Every calendar month, every active metering
point is owned by exactly one assignment window: the one with the latest
`valid_from` among the windows overlapping the billed part of that month.
An assignment with reversed dates cannot own a fee. The non-overlap rule
allows at most one assignment per meter on any date, so "last to start"
is unambiguous. Ownership is
what keeps the personal count (§4.6.2) and this community count disjoint by
construction: each meter-month is billed on exactly one side, named by the
owning window's `allocation_mode`. A meter whose mode switches mid-month
(PERSONAL→COMMUNITY or back) — or whose holder changes mid-month — bills the
transition month exactly once, on the side of the window that starts latest
in that month. §4.6.1 already commits to a tie-break of this shape: months
are never prorated, so one side always gets the full month; this rule merely
decides *which* side. When every mode switch falls on a month boundary the
ownership pick degenerates to plain per-mode window counting, so
single-mode meters are unchanged — including `PERSONAL` → gap, where the
last overlapping window is still the personal one.

The community count must see *every* window of a metering point — including
`PERSONAL` windows and windows held by other participants — so a superseding
window can take ownership; filtering the fetch by mode would bring the
double-bill back. The personal count likewise needs the full history of the
participant's own metering points, for the same reason.

```
community_counts = for each billable month M, count distinct metering points
                    of the ZEV whose month-owning window (§4.6.4) is COMMUNITY-mode
                    (metering_point.is_active is not consulted — see §4.6.5)

total = 0
shared_months = 0
for each billable month M in community_counts:
    if this participant's validity does not overlap M (clamped to the overlap):
        continue
    weight_sum = allocation_weight_sum_by_month(tariff)[M]   # clamped to this tariff's billed window
    total += unit_price × community_counts[M] × participant.allocation_weight / weight_sum
    shared_months += 1

if shared_months > 0 and round_half_up(total, 0.01) != 0:
    add a second line item: quantity = shared_months, total = total, bucket = "shared"
```

`split_key` plays no part here — it is read only by the two `SHARED_*`
billing modes. The cost being divided belongs to a community *metering
point*, which always allocates by weight (§1.1 of the feature spec). A
per-assignment split key is a documented follow-up, out of scope.

Both weight-split paths (this one and §4.6.3) resolve their denominator per
tariff. In a full ZEV run, `InvoiceGenerationContext` caches each tariff's
weight denominator and headcount after its first use, so the whole batch
fetches membership once and derives each denominator once. Direct
single-invoice generation creates a fresh call-scoped context and keeps the
same lazy calculation without sharing it beyond that invoice. A supplied
context records its ZEV and period and is rejected if those do not match the
invoice being generated.

#### 4.6.5 `is_active` is not a billing input

Neither fee counter consults `MeteringPoint.is_active` (#408). It is a
present-state boolean, and reading it while pricing a past period let an
operator action taken today change what that period cost: deactivating a meter
in December silently reduced the fee already invoiced for January, and
regenerating the same period produced a different amount with no record of why.

Every other input to these counters is resolved against the billed month.
The fact the flag was standing in for — *this meter stopped being billable on
date X* — is what `MeteringPointAssignment.valid_to` already records, with a
date, per month, and without rewriting history. **Ending billing for a meter
means closing its assignment**, not unticking the flag; a meter whose
assignment still runs is still billed, deactivated or not.

Adding a separate deactivation *date* to `MeteringPoint` was considered and
rejected: it would duplicate `valid_to` one table over and create two dates
that can disagree, with no rule for which wins.

`is_active` remains an inventory status — the badge and active/inactive filter
on the metering-point list, and the Django admin filter. #406 removed it from
the energy pool for the same reason; this closes the equivalent gap in fee
counting, leaving it with no behavioural consumer in the engine.

### 4.6a Verified monthly connection demand

Use [the monthly demand rules](2026-12-demand.md) for `grid_fees` with
`billing_mode=demand`. This tariff has no energy type, bands, dynamic source
or fixed amount. It requires non-overlapping whole Swiss months. Preflight,
generation, readiness and approval check the same operator statement and
external kWh distribution. Invoice pricing consumes a separate `ChargeAmount`
with the allocated amount and any embedded VAT. It never enters a kWh base.
Demand is independent of one-off `Charge` records.

Batch generation holds the reading and tariff locks across participants
only when a demand tariff overlaps the period. A savepoint isolates each
participant’s failure. A worker interruption rolls back that batch,
including its finished drafts. Other periods keep per-invoice commits.

### 4.7 Item accumulation

All tariff applications use a shared **accumulator map** keyed by
`(tariff_id, bucket, period_id)`. The last component is `None` unless the ZEV
sets `itemize_tariff_bands` and the tariff has more than one band (§4.7a).

- Default bucket: `"default"` (personal consumption, personal feed-in and ordinary fees).
- Producer-credit bucket: `"producer_credit"` (for local-energy credits on producers).
- Community buckets (§4.3a, §4.6.4): `"shared"` (community energy, feed-in credit, and per-metering-point fee lines) and `"shared_producer_credit"` (community local-energy production credit, kept distinct from `"shared"` so a consumption charge and a production credit under the same local-energy tariff render as separate lines). Entries in a `"shared"*` bucket get a `community_marker` appended to their description (§7.2).

Each accumulator entry tracks:
- `quantity` (running sum of kWh or months)
- `total` (running sum of CHF, before rounding)
- `unit` (`"kWh"` or `"month"`)
- `base_total` (for percentage-of-energy tariffs: running sum of `quantity × grid_base_price_sum`)
- `base_signs` (for percentage-of-energy tariffs: the set of signs, `True` for positive, of the non-zero `base_total` contributions; a zero base adds no sign. Two signs suppress the `Ø` blend, §7.2)
- `tariff_id` and `bucket` (the group the entry rounds against, §5)
- `period_id` (the ID of the band that priced it, set only when the entry is band-split)

Zero-quantity + zero-total entries are skipped.

### 4.7a Band itemisation (`Zev.itemize_tariff_bands`)

Off by default. A multi-band tariff otherwise accumulates into one entry, so
its line is priced at `total / quantity` — the quantity-weighted average of
whichever bands the participant's consumption fell into. That average matches
no band's published rate, and differs between two participants on the same
tariff, so the invoice cannot be checked against the tariff.

With the setting on, the band resolved per timestamp (§3.2b) also keys the
entry, and each band that was used bills as its own line at its own rate. A
tariff with a single band is never split: there is nothing to distinguish.

The band is named by `band_labels.band_description`, which the participation
contract also uses, so both documents call a band the same thing (§7.2). The
name is written into the line's `description` rather than stored as a foreign
key, following the rule that an invoice records what was charged rather than
referencing the pricing structure that produced it.

Percentage-of-energy tariffs are split exactly like energy tariffs (since
SPEC-2026-percentage-tariff-bands): each is now itself a band, so a tariff
with several percentage bands bills each one as its own line when the setting
is on. Unitemised, a multi-band percentage line shows the blended average
percentage (`effective_percentage`, §4.4.2) rather than the flat one. Fixed
fees are per-month and have no band.

Existing invoices are untouched; the setting applies to invoices generated
after it is changed.

### 4.8 VAT resolution

`zev.vat_mode` selects one of three treatments. In all three, the rate — where
one is needed — is `VatRate.active_for_day(period_end).rate` (or 0 if no rate is
active), `tariffs.pricing.invoice_vat_rate(period_end)`. `VatRate` records have non-overlapping `[valid_from, valid_to]`
windows, and the rate active on `period_end` applies to the whole invoice.

| `vat_mode` | `vat_rate` on invoice | `vat_chf` | line totals | `embedded_vat_chf` |
|---|---|---|---|---|
| `not_registered` | 0 | 0 | as entered | null |
| `registered` | active rate | `vat_base × rate` | net (as entered) | null |
| `inclusive` | 0 | 0 | VAT-bearing lines grossed by `1 + rate` | non-recoverable VAT folded in |

**`registered`** adds the active rate on top of net prices, and the data migration moves every ZEV
that had a non-empty `vat_number` into it (the number is now required in this
mode and forbidden in the other two).

**Participant VAT base** (`registered`, [#969](https://github.com/splattner/openzev/issues/969)).
All lines enter the subtotal. Subtract the **signed, rounded** totals for local
producer credits (`producer_credit` and `shared_producer_credit` buckets),
feed-in and [pass-through expenses](2026-10-variable-charges.md).

`vat_base_chf = subtotal_chf − local_credit_chf − Σ FEED_IN lines − pass_through_chf`

Use `ItemType.FEED_IN` for personal and shared exports, including add-ons and
itemised bands. A negative export price produces a positive line to subtract.
Shared consumption, fees and taxable charges stay in the base. Discounts on
these supplies still reduce it, with no floor at zero.

For 100 kWh sold locally at CHF 0.20 and 100 kWh exported at CHF 0.10 with
no other lines, the subtotal is −CHF 30.00. The base is −30.00 − (−20.00)
− (−10.00) = CHF 0.00, VAT is CHF 0.00 and the total is −CHF 30.00.

**Release hold.** openZEV treats exports as separate from supplies to the
participant both when the ZEV buys and resells the electricity and when it
collects payment on the producer's behalf. [ESTV, MWST-Branchen-Info 17
§8.4.3](https://www.gate.estv.admin.ch/mwst-webpublikationen/public/MBI/17/8-8.4-8.4.3)
calls for assessing the parties' dealings and contracts case by case.
Before release, obtain written external accountant confirmation for both
arrangements covering the participant VAT base, who issues each invoice or
credit note, and positive charges from negative export prices. Confirmation
is outstanding. This calculation does not determine the producer's own VAT.

Previews and regenerated drafts use this rule. Regenerate affected older
drafts before approval, including bulk approval. Issued invoices, PDFs and
reversals retain the stored figures, including legacy null bases.

**`inclusive`** is for a ZEV that is not VAT-registered but buys in costs that
carry VAT it cannot reclaim. Tariff prices stay net in storage. At invoice
time, each positive line whose tariff *bears input VAT* has its raw total multiplied by
`1 + rate` before rounding (a credit carries no input VAT), so the derived unit price is gross too. No VAT line
appears — a non-registered issuer must not show one — but the amounts billed
are gross. The VAT thus folded in is summed into `Invoice.embedded_vat_chf`
for the operator's own records (annual statement, bookkeeping); it is never
shown on the participant invoice.

`tariffs.pricing.bears_input_vat` excludes per-kWh and percentage feed-in
tariffs in every category. Negative export rates charge the producer at the
net price. Otherwise `grid_fees`, `levies`, `metering` and grid `energy` bear
input VAT. Fixed and shared fees follow this rule even with a stale feed-in type.

**Percentage tariffs under `inclusive`** (#1173). A `percentage_of_energy` tariff
means "x % of what the participant would otherwise pay for grid power". Under
`inclusive` that is the grid price *with* VAT, so the percentage base is
`Σ price × (1 + rate)` over the active grid `energy` tariffs that bear input VAT
(the same classifier and the same `period_end` rate as the grossing above), not
the net sum. Consequences (`TariffResolver.rates` chooses the base with
`tariffs.pricing.percentage_base`; `invoices.pricing` applies it):

- The local line itself still gets no VAT added (local energy bears none); only
  its base changes, and `base_rate` — the "65% von CHF 0.3084/kWh" in the line
  description — and `effective_percentage` use that base.
- A producer credit (`sign=-1`) takes the same base, so the credit and the
  consumers' charges for the same kWh still net to zero.
- Under `inclusive`, percentage feed-in tariffs use the gross grid base in
  every category, including `levies`. Neither credits nor charges from
  negative export rates incur additional input VAT. Under `registered`,
  feed-in uses the net base and stays outside `vat_base_chf` (#969).
- VAT-bearing percentage tariffs such as local levies use the net base.
  Only positive line totals incur input VAT. Credits stay net.
- A rate change inside the period is ignored, as for the grossing: the rate
  active on `period_end` applies to the whole invoice.
- `not_registered` and `registered` retain the net grid base. Under `registered`,
  VAT applies to consumption and excludes the corresponding producer credit.
- It is always the behaviour under `inclusive`, not an option. Existing
  `inclusive` ZEVs with a percentage tariff bill about `rate` higher local prices
  for periods generated after this change; already issued invoices store their
  values and stay as they are. The feasibility prefill follows the same base
  for retail and percentage-based local and feed-in estimates. For an
  `inclusive` ZEV, it includes input VAT on eligible grid components at
  today's rate. The tariff overview and contract PDF still print the net
  grid price as the representative base.

**Installed defaults:** migration `accounts/0015_seed_vat_rates` installs the
dated history every installation bills against — `0.0770` for
`2018-01-01..2023-12-31`, `0.0810` open-ended from `2024-01-01` — while
preserving administrator-managed rows (see `2026-03-admin-governance-and-settings.md`
§4.2). The period-end rule and the zero fallback are unchanged: a period
crossing 2023-12-31/2024-01-01 bills wholly at the `period_end` rate, the
generation date never selects the rate, and pre-2018 periods (no seeded rate)
resolve to zero.

Rationale and alternatives: ADR 0016.

### 4.9 Credit application (#388)

After the invoice row exists (step 8) and only when `total_chf > 0`, `generate_invoice` calls
`workflow.apply_open_credits(invoice)`. It locks the participant's credits in the ZEV
(`select_for_update`, oldest `created_at, id` first; the balances are computed afterwards in separate
queries because PostgreSQL cannot lock rows under an aggregate), and creates one `CreditApplication`
per credit with money remaining until `total_chf` is covered or the credits run out. The sum goes to
`credit_applied_chf`. Line items, `subtotal_chf`, `vat_chf` and `total_chf` are untouched, so tariff
grouping and the allocation reconciliation hold. Regeneration deletes the replaced drafts
(`reading_impact.settle_regeneration`) before applying credits to the replacement, so their applications
cascade away and the replacement sees the credit as free. Specified in `2026-10-payments-and-credits.md` §4.7.

---

## 5. Rounding rules

| Value | Precision | Rounding mode |
|---|---|---|
| kWh quantities (`total_local_kwh`, `total_grid_kwh`, `total_feed_in_kwh`, line-item quantities) | 4 decimal places (`0.0001`) | `ROUND_HALF_UP` |
| Line-item `total_chf` | 2 decimal places (`0.01`) | `ROUND_HALF_UP` |
| Line-item `unit_price_chf` | 5 decimal places (`0.00001`) | `ROUND_HALF_UP` |
| `subtotal_chf` | 2 decimal places | `ROUND_HALF_UP` |
| `vat_base_chf` | exact difference using signed local credits, feed-in and pass-through shares (§4.8) | (already rounded) |
| `vat_chf` | 2 decimal places | `ROUND_HALF_UP` |
| `rounding_chf` | the difference to the nearest CHF 0.05 of `subtotal_chf + vat_chf`; `0` unless the ZEV rounds (§5.1) | `ROUND_HALF_UP` to a multiple of 0.05 |
| `total_chf` | exact: `subtotal_chf + vat_chf + rounding_chf` | (already rounded) |

`unit_price` is back-calculated from the unrounded line total divided by
quantity (rounded to 5 dp). It retains the rate when group rounding adjusts
the line total.

`subtotal_chf` is the sum of already-rounded line-item totals.

**Lines round against their group.** A group is one
`(tariff_id, bucket)` pair — a single line, or that tariff's band lines when
§4.7a applies. The group's unrounded total is rounded once, and the difference
against the individually-rounded lines is distributed a centime at a time,
ranked by absolute rounding error, then line magnitude and input order. The
band lines sum to the rounded tariff-and-bucket total. Inclusive VAT is applied
to positive VAT-bearing lines before group rounding, so itemising bands with
positive and negative amounts can change the group total.

### 5.1 Rounding to 5 Rappen (`Zev.invoice_rounding`)

A ZEV can round what participants are asked to pay to the nearest CHF 0.05, the smallest coin
in Switzerland. `Zev.invoice_rounding` is `none` (default) or `five_rappen`. Rounding touches
the payable figures only, never the line items, the subtotal or the VAT: the difference is stored
beside them and printed as its own "Rundung" line, so the VAT base is unchanged.

| Figure | Rounded | Stored as |
|---|---|---|
| Invoice total | `subtotal_chf + vat_chf` | `Invoice.rounding_chf`, included in `total_chf` |
| Amount due after credit | `total_chf − credit_applied_chf`, when credit was applied | `Invoice.due_rounding_chf`, added by `amount_due_chf` |
| Credit note | the credited amount (reversal: what was received; adjustment: what was entered) | `Credit.rounding_chf`, included in `Credit.amount_chf` |

`invoices.rounding.round_to_step` rounds half away from zero, so a producer payout (negative
total) rounds symmetrically. Cent amounts never tie on 0.05: x.x1 and x.x2 go down, x.x3 and x.x4 up,
x.x6 and x.x7 down, x.x8 and x.x9 up.

- The values are written at generation (engine step 7, `apply_open_credits`) and by `correct_invoice`,
  and frozen as issued. Changing the setting never alters an issued document. Invoices from before
  the setting have `0`.
- A credit note's VAT split and the creditable cap work on the exact amount (`amount_chf −
  rounding_chf`). Earlier credits are also summed before rounding. See
  [Payments and credits §4.4](2026-10-payments-and-credits.md#44-credit-phase-2) for the VAT split.
  An adjustment that rounds to zero is refused. A reversal issues no note if its credit rounds to zero.
- The payment limit, `outstanding_chf`, the QR-bill amount and the "paid" comparison all use the
  rounded `amount_due_chf`.
- Reports show `total_chf` as billed, so on a rounding ZEV `subtotal + VAT` and `total` differ by
  the rounding in the annual statement table.

The centime a line gains or gives up lands on its `total_chf` only. Its
`unit_price_chf` stays derived from the unrounded total, so an itemised line
still shows its band's real rate.

---

## 6. Actors, permissions, and ZEV scope

- `admin` and `zev_owner` can trigger invoice generation and manage tariffs within their ZEVs.
- Participants can read their invoices and, when enabled, access their community’s per-kWh prices through a dedicated token.

### 6.1 Tariff transfer (superseded)

The tariff-only JSON export and import — `GET /api/v1/tariffs/tariffs/export/`,
`POST /api/v1/tariffs/tariffs/import/`, and their `TariffExportModal` /
`TariffImportModal` UI — were **removed** and replaced by whole-ZEV transfer
(issue #389). An export with only the `tariffs` section selected produces the
same tariff structure, in an archive that also has somewhere to put it.

See `backend/zev/transfer/` for the archive contract and
`docs/user-guide/17-zev-transfer.md` for the behaviour.

The all-or-nothing-with-every-failure-reported semantics the tariff import
established are preserved: `zev/transfer/importer.py` collects failures across
every section and rolls the whole import back rather than stopping at the first
one.

---

### External price feed

The [price feed](2026-12-price-feed.md) exposes `GET /api/v1/price-feed/current/`
and `GET /api/v1/price-feed/series/` for one ZEV. It sums per-kWh prices using
the active versions, daily VAT and §4.4’s grid base. It never queries readings or
changes invoice calculations.

### Combined price progression

`GET /api/v1/tariffs/tariffs/progression/?zev_id=&energy_type=[&from=&to=]`
(`TariffViewSet.progression`, read-only, view access to the ZEV, 404 otherwise)
adds up every per-kWh tariff of one energy type over time with the engine's own
rules (`tariffs.pricing`, §4.4): band resolution by `tariffs.periods.resolve_band`,
a percentage tariff as a share of the grid bands in force at the same time
(`percentage_base`), and VAT by `zev.vat_mode` (§4.8). Under `registered`,
grid and local consumption and fixed fees include VAT in the gross view,
while feed-in has `gross == net`. Under `inclusive` only tariffs bearing input
VAT are grossed. Under `not_registered` there is no gross value.
It returns one line per time-of-use slot, category subtotals and
the fixed fees listed separately, including each version's own `split_key`.
The [combined progression](2026-11-tariff-progression.md) resolves prices and
flags incomplete totals per slot, using elapsed time for dynamic averages.
A resolved band missing its required price or percentage is omitted with
`missing_band_price`. A nonzero share also requires a price on every
resolved static grid band.
Static prices and gaps can span the full calendar. Only a dynamic price
needed on `0001-01-01` or `9999-12-31`, including a required reference,
causes a calendar-limit error (`400`, `invalid_date` on `from` or `to`).
It uses the VAT rate in force on each day (`daily_vat_rate`), where an invoice uses
the rate on its `period_end` (`invoice_vat_rate`). Computed in
`invoices/tariff_progression.py`.

### Frontend tariff screen and write forms

The **Tariffs** screen has **Tariff components** (`/tariffs`) and read-only
**Price progression** (`/tariffs/progression`) tabs. The components tab retains
its editor and unsaved-draft guard. Navigation, URL preservation and focus
behavior are specified in `2026-11-tariff-progression.md` §8.1.

With a listed operator and connection postcode, `ElcomComparison` on the
components tab reads `GET /api/v1/tariffs/elcom-advisory/?zev_id=…&as_of=…`.
The [ElCom advisory](2026-12-elcom-advisory.md) uses the per-slot price
resolver for the local total and direct grid base. Only stable annual inputs
qualify for ratios. Neither billing nor the VSE preview reads this advisory.

The components tab is an overview beside an in-flow detail pane
(SPEC-2026-10-tariff-split-view; it replaced the Valid / Upcoming / All tabs and
the overlay detail drawer). The overview lists a series once, under **Current**
(a version is in force), **Upcoming** (scheduled with none in force) or a collapsed
**Ended tariffs** (no current or scheduled version). Current rows link to
the next scheduled price change, if any. A tariff opens
beside the list when the content area is at least 62rem wide, otherwise the pane
replaces the list (the list is `hidden`, so it leaves the tab order and the
accessibility tree). At list widths up to 56rem the card header shows the
category only. Sortable headings return in table mode. Forced colours add
a 3px inset `Highlight` outline to the selected row. The selected version
supplies the prices for **Schedule price change** and **Duplicate**, even
when its card or history is folded. Closing the pane
restores focus to the original name, scheduled-change or validity button when
present, even after switching versions. See the split-view spec for the layout contract.
The toolbar is the sole **New Tariff** opener for writers even on an empty
list. Cancelling creation returns focus to it even if the previous row vanished.

The overview and pane follow the [money rule](2026-10-ui-patterns-and-component-catalog.md#104-money).
Fee and band price changes require both prices. The lowest rate ignores
unavailable bands and keeps a real zero.

[Validity by billing period](2026-10-tariff-split-view.md#41-validity-by-billing-period)
compares each tariff's versions and gaps below the list.

Tariff create, edit, rename, duplicate, schedule price
change, price-band create/edit and the dynamic source form are forms inside the
pane. Version and band rows offer pencil and trash controls to writers.
Version actions name the validity window. Saved and draft band actions
[distinguish repeated names](2026-10-tariff-split-view.md). Flat bands
display their season without any retained hours or weekdays, as in billing.
Deleting a saved version or band requires confirmation naming the target.

Selection lives in the URL (`tariff`, `version`): opening from the list adds one
history step, switching tariff or version replaces it, X, Back, Forward and a
reload agree. Unsaved input is guarded for X, Cancel, Escape, Back/Forward,
links, selecting another tariff or version and reload (`useDraftGuard`).

The forms and pane reset when account, selected community or effective write
capability changes: the selection, focus targets, open form and draft are dropped
without asking, and pending delete confirmations are cancelled and recheck
current scope before dispatch. CRUD and version completions invalidate the
submitting community's series; a completion applies only to its scope **and**
its editing session, so an obsolete one neither selects a tariff, closes or
replaces a newer form, nor shows a message. Overview grouping and status labels
use the business date calculated on each render.

Tariff and price-band submissions both require a selected community as well as
effective write capability, including for admins.

For a feed-in energy tariff, the tariff form and the schedule/duplicate form
also carry the statutory premium's pricing model, quarterly BFE reference price,
statutory minimum and remuneration type (`feed_in_pricing_mode`, `rmp_source`,
`minimum_price_chf_per_kwh`, `feed_in_role`). Both forms also offer a
capacity-based minimum suggestion and require a fresh settlement declaration
(`feed_in_settlement_confirmed`) in premium mode. The first switch to premium
requires a `bfe_market_price` source. Visibility, filtering and payloads
are specified in the [feed-in premium spec](2026-11-feed-in-spot-premium.md) §7.2,
and their validation codes are translated like every other tariff code below.

The tariff series query waits for a matching selected community record. ScopeGuard
keeps the header visible during scope loading/failure/empty states and retains
usable cached scope after refresh failures. Missing selection never means all
communities in the management series filter. Retained tariff/period/version submit
callbacks and each mutation's API dispatch check the current scope token.

The series follows the [management list rules](2026-04-frontend-management-page-design.md#41-shared-components).
Tariff, band and version writes also check the shell role. An open import
dialog shows **Retry** inside it.

### Tariff API error contract

Tariff, period and shared dynamic-source viewsets, plus VSE preview/apply,
return their existing error statuses. Dictionary field-error properties are
preserved alongside `validation_errors`, a flat list of
`{code, field, path, params, message}`. Top-level message arrays change root
shape: they are wrapped under `detail` before returning metadata. Clients must
accept this wrapper rather than relying on an array root. The browser accepts
both shapes; other API consumers must account for this compatibility change.

```json
{
  "initial_periods": [{}, {"time_to": ["A band takes both a start and an end time, or neither: without times it prices all other hours."]}],
  "validation_errors": [{
    "code": "band_time_pair",
    "field": "time_to",
    "path": ["initial_periods", 1, "time_to"],
    "params": {},
    "message": "A band takes both a start and an end time, or neither: without times it prices all other hours."
  }]
}
```

`path` follows the original error tree: field names and zero-based nested
indexes, without indexes for individual message strings. A wrapped root message
retains `path: []`; an originally supplied `detail` message has `["detail"]`.
`field` is the last field name, or null for root messages, `detail`,
`non_field_errors` and `__all__`. Empty `{}` placeholders are skipped without
changing following band indexes. Replacement `periods` on version/duplicate
requests retain their indexes, and failed requests roll back tariff/band writes.

Native DRF codes are preserved. Field-specific `invalid` becomes `invalid_date`,
`invalid_time`, `invalid_number` or `invalid_url`. Length/digit limits carry numeric
`count`; numeric bounds carry `value`, with Decimal bounds encoded as exact
strings. Model conversion allows only contract parameters and excludes native
validator inputs and model objects. Serializer validation and model saves share
field annotation. Fixed-price errors carry the submitted or existing/copied
`billing_mode`, including partial updates and version/duplicate actions.

| Parameterized codes | Parameters |
|---|---|
| `flat_timed_conflict`, `catch_all_conflict` | `months`: month numbers 1–12 |
| `duplicate_date` | `name`, `date`: ISO date |
| `premium_base_overlap` | `name`: the other tariff, `date`: first overlapping day (ISO date) |
| `name_exists`, `overlap`, `series_identity`, `confirmation_mismatch` | `name` |
| `history_limit`, native length/digit limits | `count`: numeric limit |
| `http_status`, `host_unresolved`, `document_size` | `status`, `host`, `size` (MB), respectively |
| `timestamp_missing`, `timestamp_offset_missing` | `field`: schema field/path |
| `timestamp_invalid`, `component_value_invalid` | `field`, `received`: safe string values |
| `price_interval_invalid` | `start`, `end`: interval timestamps |
| `price_intervals_overlap` | `start`, `end`, `other_start`, `other_end`: interval timestamps |
| `product_mismatch` | `expected`, `actual`: product names |
| `source_in_use` | `tariff_count`, `community_count`: integer dependency counts |

Business codes cover tariff rules, imports, permissions and source operations.
`source_protected` prevents source deletion while tariffs or invoice evidence
retain it. `prices_in_use` prevents clearing prices needed by a non-cancelled
invoice, including a draft. These conditions have distinct user explanations.

Clients translate recognized codes using allowlisted, validated parameters;
unusable parameters preserve the readable `message`. Codes and technical logs
are not translated. Provider/parser code `invalid_dynamic_response` has a translated
explanation, as do `billed_price_changed` and `price_series_conflict` for stored fetch refusals.
The reserved market-price protocol uses `bfe_market_price_unavailable`.
Its [quarter importer](2026-11-feed-in-spot-premium.md#73-phase-c-quarter-import)
distinguishes `bfe_market_coverage` from `bfe_market_price_invalid`.
All three use parameterless translations.
Recognized [request errors](2026-12-api-error-codes.md) take precedence over
tariff diagnostics, so a 429 shows the retry delay when available. Both the API
and browser preserve field lists named `code` or `params`. A string root `code`
marks both keys as response metadata.
Unknown API error codes retain their safe messages. Stored background-fetch
diagnostics instead use a translated generic fallback; see the
[dynamic tariff error contract](2026-09-dynamic-tariffs.md#103-api). Uncoded responses
and malformed/empty metadata preserve all readable field messages and band context;
the band splitter applies the same all-or-nothing metadata check as the formatter.
Inline bands are matched by their full path, including non-field messages;
unconsumed diagnostics remain in the notice. Root response metadata such as
`code` is never treated as a diagnostic. Progression retains its legacy
`too_many_bands` response code alongside one structured diagnostic.
The progression page also uses `formatTariffError` for other request failures,
so field-error responses do not expose the structured metadata in its notice.
`empty` uses its path: `initial_periods` requests a band, `selections` requests a
tariff selection, and other lists receive a generic nonempty-list message.
Clients must not parse English message text or display metadata as diagnostics.
Remote diagnostics are excluded from operational logs. Other apps retain their error handling.

OpenAPI permits legacy `detail` and other field-error properties alongside the
structured list. Common statuses are 400/401/403, with 404 on detail operations
and imports. Source delete/clear/recheck and import apply advertise 409; manual
fetch advertises 503; progression advertises 404/422. Successful response schemas
remain unchanged. Error files and bodies without readable string diagnostics
are left untouched.

## 7. Invoice line-item construction

### 7.1 Item type mapping

| Condition | `item_type` |
|---|---|
| `billing_mode ∈ {energy, percentage_of_energy}` and `energy_type = feed_in` | `feed_in` |
| `billing_mode ∈ {energy, percentage_of_energy}` and `energy_type = grid` | `grid_energy` |
| `billing_mode ∈ {energy, percentage_of_energy, fixed_share}` and `energy_type = local` | `local_energy` |
| `billing_mode = demand` | `demand`, grid fee with the stored month, peak, minimum, rate and fraction (§4.6a) |
| Fixed-fee mode with `fixed_price_chf < 0` | `credit` |
| Fixed-fee mode with `fixed_price_chf ≥ 0` | `fee` |
| A `Charge` share (no tariff) | `fee`, `tariff_category = other`, `unit = flat` |

A `fixed_share` line is `local_energy` for both charges and credits. The
stored description identifies a purchase or sale and includes the formula, floor if enabled, and the
quantity-weighted average label. Its unit price uses the signed line total
before monetary rounding divided by the line quantity.
Carry the pricing bucket into the internal `InvoiceItem.is_local_sale`
flag for all new local lines, including zero-rate lines. The flag preserves
physical direction independently of the sign of the amount.

### 7.2 Description generation

Descriptions are **localized** using the ZEV's `invoice_language` (de/fr/it/en).

| Billing mode | Description format |
|---|---|
| `energy` | `"{tariff.name}"`, or `"{tariff.name} – {band}"` when the line is band-itemised (§4.7a); a dynamic line appends a localized consumption-weighted effective-rate explanation |
| `percentage_of_energy` | Band-itemised: `"{tariff.name} – {band} ({pct}%)"` using that band's own percentage. Not itemised, every non-zero band sharing one percentage (a 0 % band bills nothing and is ignored): `"{tariff.name} ({pct}%)"`, unchanged. Not itemised, non-zero bands differing: `"{tariff.name} (Ø {pct}%)"` using the blended `effective_percentage`, or just `"{tariff.name}"` when no blend is defined (zero or mixed-sign grid base). Each form with a percentage adds `" of CHF {base_rate}/kWh"` inside the parens when the base rate is known (see SPEC-2026-percentage-tariff-bands §5.2) |
| `demand` | Tariff, month, source, 15-minute peak with local time and offset if known, minimum, billed kW × CHF/kW, inclusive tax if applicable and grid kWh fraction |
| `monthly_fee` | `"{tariff.name} ({n} Monat/Monate)"` |
| `yearly_fee` | `"{tariff.name} ({n} monatliche Rate(n) der Jahresgebühr)"` |
| `per_metering_point_monthly_fee` | `"{tariff.name} ({n} Messpunkt-Monat(e))"` |
| `per_metering_point_yearly_fee` | `"{tariff.name} ({n} monatliche Rate(n) pro Messpunkt)"` |
| `shared_monthly_fee` | `"{tariff.name} ({n} Monat/Monate, Gemeinschaftskosten anteilig)"` |
| `shared_yearly_fee` | `"{tariff.name} ({n} monatliche Rate(n) der Jahresgebühr, Gemeinschaftskosten anteilig)"` |

Singular vs. plural forms are selected based on `quantity == 1`.

**Band qualifier.** A band-itemised energy line (§4.7a) names its band with
`band_labels.band_description` — the same function the participation contract
uses, so a band the contract calls "HT (Hochtarif)" or "Peak (Okt–März)" is
called that on the invoice too. The band is set off with a dash rather than parenthesised, because band
names carry their own brackets. A line carrying both a band and the community
marker keeps them apart: `"{tariff.name} – {band} ({marker})"`.

The shared modes carry **no participant count** in the description: the
denominator is per month and can differ between the months covered by a single
line, so no one figure would be truthful.  The derived `unit_price` column
carries the participant's average monthly share instead.

**Community marker.** A line item in the `"shared"` or `"shared_producer_credit"`
bucket (§4.3a, §4.6.4 — community-allocated metering points, distinct from the
`SHARED_*` billing modes above) gets a localized `community_marker` appended:
de `"Gemeinschaftsanteil"`, fr `"Part communautaire"`, it `"Quota comunitaria"`,
en `"Community share"`. For `energy`, the format becomes
`"{tariff.name} ({marker})"`; for the month-count modes it is appended inside
the existing parentheses: `"{tariff.name} ({n} {suffix}, {marker})"`.

### 7.3 Sort order

Line items are sorted by a deterministic integer `sort_order` to group related items:

```
sort_order = category_rank + energy_type_rank + billing_mode_rank
```

| Category | Rank | | Energy type | Rank | | Billing mode | Rank |
|---|---|---|---|---|---|---|---|
| `energy` | 100 | | `local` | 10 | | `energy` | 0 |
| `grid_fees` | 200 | | `grid` | 20 | | `percentage_of_energy` | 1 |
| `levies` | 300 | | `feed_in` | 30 | | `monthly_fee` | 2 |
| (other) | 900 | | (none) | 40 | | `yearly_fee` | 3 |
| | | | | | | `per_mp_monthly` | 4 |
| | | | | | | `per_mp_yearly` | 5 |
| | | | | | | `shared_monthly_fee` | 6 |
| | | | | | | `shared_yearly_fee` | 7 |

Generation sorts tariff lines by rank and case-insensitive tariff name,
then appends charge lines in charge date, creation time and ID order
(`CHARGE_SORT_ORDER = 950`). `InvoiceItem.Meta.ordering` sorts stored items by
`sort_order`, `item_type`, `description` and `id`.
Charge lines snapshot the [charge revision](2026-10-variable-charges.md) in
`InvoiceItem.charge_revision`.

---

## 8. Worked examples

### 8.1 Basic local + grid allocation (single consumer, single producer)

**Setup:**
- 1 participant (Alice) with 1 consumption MP and 1 production MP
- Tariffs: local = 0.15 CHF/kWh, grid = 0.25 CHF/kWh, feed-in = 0.08 CHF/kWh (all flat)
- Period: January 2026

**Readings at 2026-01-15 00:00 (Swiss time):**
- Consumption MP: 10.0 kWh IN
- Production MP: 6.0 kWh OUT

**Allocation:**
```
zev_consumption = 10.0, zev_production = 6.0
local_pool = min(6.0, 10.0) = 6.0
Alice share = 10.0 / 10.0 = 1.0 (sole consumer)
r_local = min(10.0, 6.0 × 1.0) = 6.0
r_grid  = 10.0 − 6.0 = 4.0
```

**Producer credit (Alice is also the producer):**
```
export_pool = max(6.0 − 10.0, 0) = 0.0
local_sold  = 6.0 × (6.0 / 6.0) = 6.0
exported    = 0.0
```

**Line items:**

| Description | Qty (kWh) | Unit price | Total |
|---|---|---|---|
| Local tariff (consumer) | 6.0 | 0.15 | 0.90 |
| Grid tariff (consumer) | 4.0 | 0.25 | 1.00 |
| Local tariff (producer credit) | 6.0 | 0.15 | −0.90 |

**Invoice:** `subtotal = 0.90 + 1.00 − 0.90 = 1.00 CHF` (3 line items; zero-quantity entries are skipped per §4.7)

### 8.2 Multiple producers with export

**Setup:**
- Alice: 1 production MP (6 kWh OUT)
- Charlie: 1 production MP (4 kWh OUT)
- Bob: 1 consumption MP (5 kWh IN)
- Same tariffs as §8.1

**At timestamp ts:**
```
zev_production  = 6 + 4 = 10 kWh
zev_consumption = 5 kWh
local_pool      = min(10, 5) = 5 kWh
export_pool     = 10 − 5 = 5 kWh
```

**Bob's allocation:**
```
r_local = min(5, 5 × 1.0) = 5 kWh
r_grid  = 0 kWh
```

**Alice's producer credit:**
```
producer_share = 6 / 10 = 0.6
local_sold     = 5 × 0.6 = 3.0 kWh  → credit = −3.0 × 0.15 = −0.45
exported       = 5 × 0.6 = 3.0 kWh  → credit = −3.0 × 0.08 = −0.24
```

**Charlie's producer credit:**
```
producer_share = 4 / 10 = 0.4
local_sold     = 5 × 0.4 = 2.0 kWh  → credit = −2.0 × 0.15 = −0.30
exported       = 5 × 0.4 = 2.0 kWh  → credit = −2.0 × 0.08 = −0.16
```

### 8.3 Fixed fees across billing period boundaries

**Setup:**
- Period: Jan 15 – Feb 14, 2026
- Participant is a member throughout the period
- Monthly service fee: 12.00 CHF/month (valid from Jan 1)
- Annual platform fee: 120.00 CHF/year (valid from Jan 1)

**Computation:**
```
member_months = 2 (January and February)

Monthly fee:  2 × 12.00 = 24.00 CHF
Annual fee:   2 × (120.00 / 12) = 2 × 10.00 = 20.00 CHF
```

### 8.4 Per-metering-point fees

**Setup:**
- Period: Jan 15 – Feb 14, 2026
- Participant has 2 active metering points (consumption + production) assigned for full period
- Per-MP monthly fee: 3.00 CHF/MP/month
- Per-MP yearly fee: 120.00 CHF/MP/year

**Computation:**
```
January:  2 active metering points → 2 MP-months
February: 2 active metering points → 2 MP-months
Total metering-point-months = 4

Per-MP monthly: 4 × 3.00  = 12.00 CHF
Per-MP yearly:  4 × (120.00 / 12) = 4 × 10.00 = 40.00 CHF
```

### 8.4a Shared fee with changing membership

**Setup:**
- Period: Jan 1 – Mar 31, 2026
- Shared monthly fee: 60.00 CHF/month for the community (valid from Jan 1)
- Participants: Alice and Bob (whole period), Carol (from Feb 1), Dave (until Jan 31)

**Per-month denominators:**
```
January:  Alice, Bob, Dave    → N = 3
February: Alice, Bob, Carol   → N = 3
March:    Alice, Bob, Carol   → N = 3
```

**Per-participant computation:**
```
Alice: 60/3 + 60/3 + 60/3 = 60.00 CHF   (3 months)
Bob:   60/3 + 60/3 + 60/3 = 60.00 CHF   (3 months)
Carol:      —  + 60/3 + 60/3 = 40.00 CHF   (2 months)
Dave:  60/3 +  —  +  —     = 20.00 CHF   (1 month)
```

**Reconciliation:** 60.00 + 60.00 + 40.00 + 20.00 = 180.00 = 3 months × 60.00.

Note Dave is invoiced at all — `generate_invoices_for_zev` invoices anyone
active at *any* point in the period — and is charged only for the month he was
a member of.

### 8.5 Percentage-of-energy tariff

**Setup (extends §8.1):**
- Additional grid-fee tariff: 0.05 CHF/kWh (energy mode, grid)
- Additional levy tariff: 0.02 CHF/kWh (energy mode, grid)
- Percentage tariff: one flat band at 50%, energy_type = local (a percentage
  tariff can carry several time-of-use bands instead — see
  SPEC-2026-percentage-tariff-bands — but a single flat band bills exactly as
  shown here)

```
Grid base price sum = 0.25 + 0.05 + 0.02 = 0.32 CHF/kWh
Effective price     = 0.32 × 50/100 = 0.16 CHF/kWh

Consumer (local kWh = 6.0):  6.0 × 0.16 = +0.96 CHF
Producer credit:              6.0 × 0.16 = −0.96 CHF
Net: 0.00 CHF  (the surcharge passes through symmetrically)
```

The description renders as: `"Surcharge 50% (50% von CHF 0.32/kWh)"` (German).

---

## 9. Async and integration behavior

- Invoice generation may be triggered asynchronously for heavy periods (via Celery).
- Batch requests check the pool before queueing. The engine repeats the check
  under the billing-input lock for each invoice, including the premium check
  for its applicable tariff windows, because imports can commit between invoices.
- The engine runs inside `@transaction.atomic`; partial failures roll back cleanly.
- `Zev.next_invoice_number()` allocates transactionally; a failed invoice returns
  its number (see the [numbering contract](2026-03-admin-governance-and-settings.md#43-zev-governance-fields)).
- Re-runs / regeneration must honor locking rules (§4.0).

---

## 10. Observability, auditability, and security

- Calculation provenance is inspectable through invoice line items: each item links to a tariff category, quantity, unit price, and total.
- The grid base price used for percentage-of-energy items is preserved in the item's description (e.g. `"50% von CHF 0.32/kWh"`).
- A dynamic line's derived `unit_price_chf` is identified in its description as
  the consumption-weighted effective rate; it is not presented as one
  published interval price.
- Role/scoped access ensures only authorized actors can view billing artifacts.
- On successful generation the engine logs the invoice and ZEV UUIDs. It omits the invoice number, participant name and amount.

---

## 11. Rollout and rollback

- Engine changes require regression run against the engine test fixture set.
- Rollback must not corrupt existing invoice states and totals.
- Tariff validity windows ensure historical invoices remain reproducible: changing a tariff's future `valid_from` does not affect already-generated invoices.

---

## 12. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Allocation regressions in edge timestamps | High | Golden-case regression tests and ADR alignment checks |
| Historical invoice drift after tariff changes | High | Versioned validity windows and non-mutating historical invoices |
| Concurrent generation creates overlapping drafts for one participant | High | Participant row lock precedes overlap checks and replacement (§4.0) |
| Rounding/VAT discrepancies | Medium | Currency rounding tests and explicit VAT selection tests |
| Zero-production timestamps causing division by zero | Medium | Guard clause: `if zev_production_at_ts > 0` before share computation |
| Overlapping tariff validity windows | Medium | Tariff matching applies **all** active tariffs (no conflict — they accumulate) |
| `fixed_price_chf` entered per-participant on a shared fee | Medium | Field label and form hint state "total for the community"; §3.4 and §4.6.3 call out the changed meaning |
| Shared fee over- or under-recovering after a membership change | Medium | Denominator and charged months both evaluated per month (§4.6.3); reconciliation asserted across a full ZEV run |
| A dynamic tariff's fetched series has a gap inside a billed period | High — would otherwise bill zero for a real reading | Engine refuses to generate rather than degrade (§4.4.3); readiness flags the gap before generation is attempted (`2026-09-dynamic-tariffs.md` §9.3) |
| Concurrent generation for one participant and period | High — duplicate invoices with distinct numbers | Serialized: the participant row lock precedes overlap checks and replacement, and overlapping invoice rows are held through the status check and deletion (§4.0) |

---

## 13. Test plan

### Fixed share (29 billing and display tests with 56 cases, 6 tariff API tests with 25 cases)

`invoices/test_fixed_share.py` covers the formula, VAT, add-ons, missing and
ambiguous inputs, the price cap, version and clock changes, replay, corrections and the price feed.
`invoices/test_fixed_share_displays.py` covers daily means, documents, charts,
savings and the tax overview. `tariffs/test_fixed_share_api.py` covers field rules,
scope, versioning and the overlap checks.

### Backend (`invoices/test_pricing.py`) — invoice arithmetic (17 tests, 24 cases)

These tests use plain readings and a stub rate lookup.

| Test | Asserts |
|---|---|
| `test_prices_personal_and_shared_energy_with_fees_and_charges` (3 VAT modes) | kWh, local-sale value and comparison, subtotal, VAT fields, pass-through, 5 Rappen rounding, total, line order, buckets, unit prices and amounts |
| `test_band_lines_share_one_rounding_target` (2 cases) | Blended and itemised lines share one rounding target |
| `test_rate_lookups_receive_each_reading_resolution` | Stored resolutions reach the resolver. A mixed reading uses one required lookup for the export credit and comparison |
| `test_unavailable_feed_in_comparison_leaves_local_sale_value_unknown` | A missing comparison price makes `local_sale_feed_in_chf` null without failing pricing |
| `test_unavailable_required_export_price_fails_pricing` (4 cases) | Export-only and mixed readings fail if the required lookup raises or returns `None` |
| `test_export_with_no_configured_feed_in_tariff_leaves_local_sale_comparison_at_zero` | Export kWh counted, comparison `0.00`, no lines |
| `test_rejects_both_vat_modes_even_at_zero` | `gross_rate` and `vat_rate` together raise |
| `test_zero_vat_rate_keeps_the_selected_mode` (2 cases) | A zero rate still selects registered or inclusive VAT fields |
| `test_repeated_adds_for_one_tariff_accumulate_into_a_single_entry` | One entry per tariff and bucket |
| `test_buckets_keep_a_charge_and_a_credit_apart` | Default and producer-credit buckets stay separate |
| `test_different_tariffs_never_share_an_entry` | Entries are per tariff |
| `test_entries_come_back_in_first_seen_order` | Iteration follows first contribution |
| `test_a_wholly_empty_add_is_dropped` | Zero quantity and zero total add nothing |
| `test_a_zero_quantity_carrying_a_total_is_kept` | A total without quantity is kept |
| `test_base_total_accumulates_only_when_supplied` | `base_total` sums only supplied bases |
| `test_a_zero_base_records_no_sign` | A zero base adds no sign to `base_signs` |
| `test_the_unit_of_the_first_add_wins` | The first unit is kept |

### Backend (`invoices/test_pricing_persistence.py`) — persisted invoices (2 tests, 3 cases)

- `test_persisted_mixed_meter_invoice` checks weighted energy, banded levies,
  fees, pass-through postage, VAT and rounded totals under registered and
  inclusive VAT for a meter that becomes shared after an assignment gap.
- `test_charge_vat_edit_during_reading_pricing_reaches_the_draft` (PostgreSQL)
  commits a change from taxable to pass-through on another connection during
  pricing and checks the persisted pass-through amount, VAT base, VAT and total.

### Backend (`invoices/test_engine.py`)

| Test case | Validates |
|---|---|
| Local + grid pricing (single participant) | §4.3/4.4 allocation, 3-item invoice |
| Categories and fixed fees combined | §4.6, category segregation, monthly/yearly fee math |
| Fixed fees across month boundaries | §4.6.1 non-prorated month counting |
| Per-metering-point monthly and yearly fees | §4.6.2 MP-month accumulation |
| Percentage-of-energy billing mode | §4.4.2 base-rate computation, symmetric consumer/producer |
| Multi-producer with export | §4.5 producer share allocation, feed-in credits |
| Feed-in total half-up rounding | §5 rounding table — a .00005 tie quantizes `total_feed_in_kwh` with `ROUND_HALF_UP`, matching the sibling kWh totals |

### Backend (`invoices/test_engine_allocation.py`)

| Test case | Validates |
|---|---|
| Mid-period transfer splits the period's readings between both holders | §4.1 per-timestamp attribution (ADR 0013) |
| Reading on the transfer boundary date belongs to the outgoing holder | §4.1 inclusive `valid_to` (ADR 0001) |
| Gap readings are billed to nobody | §4.1 gap exclusion (ADR 0013) |
| Producer transfer attributes output per timestamp | §4.1/§4.5 producer side |

### Backend (`invoices/test_allocation_reconciliation.py`)

| Test case | Validates |
|---|---|
| Engine bills each holder exactly their readings, gap excluded | §4.1/§4.3 gap exclusion |
| `test_boundary_measurements_do_not_reach_invoices_reports_or_dashboard` | Identical invoice amounts, quantities, PDF statistics and dashboard totals after importing grid connection data |
| PDF stats reconcile with engine invoices | PDF stats == billed totals on the same fixture |
| Owner dashboard reconciles with engine invoices | Dashboard == billed totals, gap only in physical totals |
| Analytics and PDF stats agree on participant splits | Charting consumers are mutually consistent |
| Multi-meter fixture: two consumption meters, two producers, a bidirectional meter, producer-meter transfer, two transfers of one meter, never-assigned meter | §4.3/§4.5 allocation and pool coverage on a mixed fixture; all comparisons at the 0.0001 kWh settlement quantum |
| Producer local credits and feed-in lines reconstruct exactly to the per-timestamp split shares | §4.5 producer credits are the billed image of the allocation (ADR 0013) |
| Direction/type pairing: a consumption meter's OUT reading leaves the production pool and a production meter's IN reading leaves the consumption pool; the annual statement still agrees with the engine invoices | §4.3 pool is paired by (meter type, direction); pre-read-model union pivot grouped by direction only, inflating the statement's local share on corrupt readings |

### Backend (`allocation/tests.py`)

| Test case | Validates |
|---|---|
| Split/proportional-share arithmetic | §4.3/§4.5 formulas, shared service (ADR 0013) |
| Assignment windows: overlap handling, boundary dates, gaps | §4.1 attribution index |
| Non-`Decimal` input, negative inputs, totals above the community total | §4.3 fail-fast contracts |
| Overlapping assignment windows raise; adjacent (non-overlapping) windows pass | Fail-fast on direct-DB corruption |
| Swiss civil-date matching at 23:30/00:30 boundaries, the same instant expressed in UTC and CEST (`test_matching_uses_the_swiss_civil_date_of_the_timestamp`) | §4.3 civil-date assignment matching |
| Conservation invariants (Σ local == pool; producer sold == consumer local) | §4.3 pool conservation |
| Exact Decimal arithmetic where floats would drift | §4.3/5 Decimal end-to-end billing contract |

### Backend (`invoices/test_meter_resolution.py`)

Mixed and unknown intervals block billing, including preview and replacement.
The pool includes unassigned producers. Readings outside the pool do not block
billing at any of the four supported intervals. A daily total uses the static
band at the reading start, even when a later band has another rate.

### Backend (`invoices/test_dynamic_reading_coverage.py`)

CSV and Excel uploads retain their interval. Single generation and batch
preflight require one effective rate throughout the reading (§4.4.3).
For a half-hour CSV upload, 4 kW averaged over the interval previews and
stores 2 kWh. Two quarter-hours at CHF 0.20/kWh give a CHF 0.40 subtotal.

### Backend (`invoices/test_charges.py`, `invoices/test_charges_api.py`)

One-off charges: bearers on the charge date, equal and weight split, per-share rounding, VAT
treatments in each mode, survival across regeneration, the issued-invoice lock, the readiness step,
and the charge API. Listed in [2026-10-variable-charges.md](2026-10-variable-charges.md#9-test-plan).

### Backend (`invoices/test_fixed_fee_membership.py`)

Monthly and yearly fees agree across preview, single and batch generation.
Separate cases cover partial membership, zero prices, no overlap and version changes.

### Backend (`invoices/test_shared_fee.py`)

| Test case | Validates |
|---|---|
| Per-month participant counter: stable membership, joiner, leaver, member gone before the window opens, months outside tariff validity, month with nobody active | §4.6.3 denominator, including the billed-window clamp and the absent-rather-than-zero rule |
| Preloaded reversed membership | Excluded from the monthly headcount and from monthly weights in `test_allocation_weight_helpers.py` |
| Sole participant carries the whole fee; three carry a third each | §4.6.3 basic split |
| Shared yearly fee is a twelfth per month | §4.6.3 `monthly_amount` |
| Joiner's line spans only their own months | §4.6.3 charged-months rule (numerator) |
| Participant with no readings still charged | Fixed fees are independent of metering |
| Negative shared amount produces a credit item | §7.1 item type |
| Reconciliation across a full ZEV run, with and without membership changes | §4.6.3 reconciliation property; worked example §8.4a |
| CHF 100 across 3 participants recovers 99.99 | §4.6.3 documented rounding shortfall |
| Description text and average-share unit price | §7.2 |
| `equal` key ignores weights entirely (isolation guarantee); `weight` key splits by weight; default is `equal`; two shared tariffs can use different keys in the same invoice; default weights reproduce the equal split under `weight`; a joiner shifts the weight-sum denominator only from their own month; a negligible-weight member bills almost nothing; an indivisible weighted share leaves the documented rappen shortfall | §4.6.3 `split_key` (`SPEC-2026-08-shared-metering-points` §7.2) |
| Zero-value shares get no line: a zero-weight member, an exact half-cent share surviving the gate (ROUND_HALF_UP, not banker's rounding), and a shared fee configured at CHF 0.00 under either split key | §4.6.3 zero-value gate |
| A tariff starting mid-month: both keys agree, a full ZEV run recovers the whole fee, and a member active *inside* the billed window still dilutes it | §4.6.3 tariff-clamped denominators (regression, #465) |

### Backend (`invoices/test_shared_metering.py`)

Community-allocated metering points (`SPEC-2026-08-shared-metering-points`):
weighted consumption/production splits (incl. the holder-of-record paying no
more than their own share, and a sole participant carrying a meter alone);
kWh-total conservation within rounding; a meter personal in one month and
community the next billing correctly on both sides with no double count and no
lost readings (§4.3a); community readings tracked in their own gap/skip counters;
per-metering-point community fees, the
disjoint-by-construction month ownership tie-break — a mid-month mode switch
or holder change bills the month exactly once, on the side of the last window
to start (§4.6.4); a mid-period joiner/leaver's
date-granular energy share vs. the month-granular fee share; the description
marker in all four locales; single-participant regeneration reproducing a full
run's share.

`invoices/test_allocation_reconciliation.py` gains a community-meter fixture
class: engine, `pdf_stats`, and `analytics` all attribute the same weighted
share, including to the meter's own holder of record — no consumer attributes
community energy to a single participant.

### Backend (`tariffs/tests.py`) — export/import

| Test case | Validates |
|---|---|
| `test_owner_can_export_tariffs_as_json` | §6.1: export returns preset array, strips `id`/`zev`, includes nested periods without `tariff` FK |
| `test_owner_can_import_tariffs_from_json` | §6.2: import creates tariff + periods in target ZEV, returns 201 with created count |
| `test_import_accepts_several_simultaneous_components_in_one_category` | §3.1: multiple per-kWh components sharing category/mode/energy type import cleanly |
| `test_import_reports_every_rejected_tariff_and_saves_nothing` | §6.2: every rejected entry reported by position and name in one response; valid entries rolled back with them |
| `test_import_rejects_invalid_period_payload` | §6.2: nested period errors surface per entry |

### Backend (`tariffs/test_series.py`) — version arithmetic (no DB)

| Test case | Validates |
|---|---|
| `active_version` across both inclusive bounds, open-ended, and inside a gap | §3.1.1 day resolution |
| `find_gaps`: contiguous, one missing month, **one missing day**, several interior gaps, leading/trailing stretches ignored, input order irrelevant | §3.1.1 gap detection |
| `plan_new_version`: append onto open-ended, truncate an over-long predecessor, mid-chain insert bounding both sides, predecessor already ending earlier left alone, prepend, first version of a series, only the immediate predecessor touched | §3.1.1 window arithmetic |

### Backend (`tariffs/test_versioning.py`) — series API

| Test case | Validates |
|---|---|
| Versions collapse into one series, newest first, active version identified, retired series has none | §6.1a `GET series/` |
| Gaps reported / absent; series scoped to the caller's ZEVs; `?zev_id=` filter | §6.1a |
| New version closes the predecessor the day before and leaves no gap | §3.1.1 |
| New version copies HT/NT bands including times; can set new prices in one call; fixed-fee amount overridable | §6.1a |
| New version and duplicate preserve `split_key` (`weight` and `equal`) | §3.1.1 |
| New version and duplicate preserve legacy flat schedules, restore repeated masks in source order and roll back on new restrictions | §3.2 |
| Mid-chain insert is capped against its successor | §3.1.1 |
| Duplicate starts a separate series without touching the source; refuses a blank or identical name | §6.1a |
| Rename renames every version; refuses a name already in use; identical name is a no-op | §6.1a |
| A version cannot change the series' category/billing mode/energy type | §3.1.1 |

### Backend (`tariffs/test_initial_periods.py`) — create with bands (19 tests)

| Test case | Validates |
|---|---|
| One request creates the tariff and its bands, no `initial_periods` in the response | §3.2e |
| Bad band: 400 with the error at its index and field; missing price key; several bad bands in one response; nothing written | §3.2e error shape, atomicity |
| Flat beside timed reported on the later band; two window-less bands on the same hours rejected, different seasons fine; one of the two times rejected | §3.2c rules in the create path |
| Empty list; percentage, fee and dynamic tariffs; PATCH and PUT rejected | §3.2e rejections |
| `initial_percentage` still creates one band and logs no band event | unchanged contract |
| One `tariff.create` plus one `tariff_period.create` per band; none on failure | §3.2e audit |
| Viewer and a user without access to the ZEV cannot create | permissions |

### Backend (`tariffs/test_disabled_zev.py`)

`tariffs/test_disabled_zev.py::test_custom_write_access` (18 cases) covers
manager/viewer/admin access in both ZEV states and unchanged tariff and band
values after refusal.

### Backend (`tariffs/tests.py`) — validity windows

| Test case | Validates |
|---|---|
| `test_rejects_overlapping_tariffs_with_the_same_name` | §3.1: the forgotten-`valid_to` double-billing case is blocked |
| `test_allows_overlapping_tariffs_with_different_names` | §3.1: distinct simultaneous components are permitted |
| `test_allows_the_same_name_in_consecutive_windows` | §3.1: seasonal versioning with the old window closed |
| `test_rejects_overlapping_fixed_fees_with_the_same_name` | §3.1: the check covers fixed-fee modes, not only energy modes |

`tariffs/test_tariff_save_concurrency.py` (9 PostgreSQL cases) covers invoice
numbering, base overlap, concurrent PATCH and band writes, moves between
communities, series renaming and version planning (§3.1).

### Backend (`invoices/test_engine_edge_cases.py`) — VAT modes (§4.8)

| Test case | Validates |
|---|---|
| `InvoiceVatRateSelectionTests` | `registered`: rate resolved at `period_end`, VAT line added; missing rate → 0% (class clears the migration-installed defaults and owns its history) |
| `InvoiceVatInclusiveModeTests` | `inclusive`: VAT-bearing lines grossed by `1 + rate`, `embedded_vat_chf` recorded, no VAT line; no active rate → prices unchanged; `not_registered` bills verbatim (class clears the migration-installed defaults) |
| `ProducerCreditVatRegisteredTests` (`invoices/test_engine_vat_producer_credit.py`, 12 tests) | Local and shared production, export-only VAT base, fees and discounts, pass-through charges, signed itemised bands and add-ons, annual reporting, rendered PDF totals, preview and historical reversal |
| `PercentageBaseInclusiveVatTests`, `PercentageBaseOtherVatModesTests` (`invoices/test_engine_percentage_inclusive_vat.py`) | #1173: `inclusive` local 65 % line bills 0.14053/kWh (base 0.2162 with VAT, 28.11 on 200 kWh), no VAT added to it, producer credit nets the charge to zero, a VAT-bearing percentage levy is grossed once (2.16); `not_registered` keeps the net base (26.00; levy 2.00) |
| `ProducerCreditVatNotRegisteredTests`, `ProducerCreditVatInclusiveTests` (2 tests each) | Null base, zero charged VAT, local and feed-in credits settle at entered prices. Only `inclusive` grosses the fee and records embedded VAT |
| `InvoiceSeededVatHistoryTests` (5 tests, seeded via the real migration function) | `registered` 2023 → VAT 0.77/total 10.77 and 2024 → 0.81/10.81 on CHF 10.00 net; `inclusive` 2023/2024 gross 10.77/10.81 with embedded 0.77/0.81 and zero explicit VAT; cross-year period ending 2024 uses `0.0810` for the whole invoice; `not_registered` ignores seeds (10.00, null embedded); pre-2018 periods use the zero fallback in `registered` and `inclusive` |

### Backend (`tariffs/test_pricing.py`) — pricing rules (§4.4, 20 tests)

| Test class | Validates |
|---|---|
| `TestActivity` (5) | Inclusive boundaries, open ends and reversed tariff or query dates |
| `TestVatRate` (3) | `invoice_vat_rate` and `daily_vat_rate` across the 2023/2024 change; 0 when no rate is in force |
| `TestInputVat` (5) | Input VAT by category and energy type, including the feed-in exception and fixed and shared fees with a stale feed-in type. `with_input_vat` grosses only a bearing tariff. `percentage_base` takes the net base for a bearing percentage tariff and the gross base otherwise. |
| `TestPriceAt` (7) | dynamic price raised to the floor; negative price stands without one; a gap is `None`; a dynamic tariff needs its series; a static tariff priced by its band, `0` without one; a `band=None` the caller passed is not resolved again |

### Backend (`zev/tests.py`) — VAT-mode validation

| Test case | Validates |
|---|---|
| `ZevVatModeTests` | default `not_registered`; `clean()` requires a number for `registered` and forbids one otherwise; PATCH to `inclusive` accepted, PATCH to `registered` without a number rejected |

### Backend — percentage-of-energy bands

`tariffs/test_percentage_bands.py` and `invoices/test_percentage_bands_engine.py` cover the
data model, migration, serializers, `average_percentage`/`resolve_band`, and engine pricing/
itemisation/preflight for percentage bands introduced by SPEC-2026-percentage-tariff-bands.
Coverage includes static grid expiry, mixed recipients, zero rates and rollback.
Feed-in cases cover personal and shared exports, comparisons, signed rates,
VAT, missing grid bases and explicit zero prices.

Every other test file that used to construct a percentage tariff via `Tariff.percentage`
(`invoices/test_engine.py`, `test_readiness.py`, `test_contract_context.py`,
`test_tariff_overview.py`, `test_dynamic_pricing.py`, `test_dynamic_tariff_pricing.py`,
`test_dynamic_evidence.py`, `tariffs/test_dynamic_source_link_api.py`, `tariffs/test_tariffs.py`,
`feasibility/test_prefill.py`, `zev/tests.py`, `zev/test_transfer.py`) was migrated to a flat
`TariffPeriod` band instead, with no change to any asserted billed amount.

### Frontend

Tariff overview rows sort within categories by name, actual unit (`kWh`, `month`, `year`), lowest numeric CHF rate and validity start. Applies stays a plain heading for multi-line schedules and descriptions. Effective percentage rates and dynamic averages use their raw summaries; unavailable rates stay last. Detail actions retain series/version identity. See [management-page sorting](2026-04-frontend-management-page-design.md#72-information-architecture-rules).

- Tariff management page behaviors and invoice detail rendering
- Build and type checks (`npm run build`)

### Manual verification

- Verify worked examples (§8) against generated invoices
- Validate VAT / no-VAT totals for same input period

---

## 14. Acceptance criteria

- [x] Timestamp-level allocation matches the formulas in §4.3
- [x] Mid-period assignment transfers attribute every reading to the holder active at its timestamp (§4.1), and gap readings appear on no bill
- [x] All ten billing modes produce correct quantities and totals per §4.4–4.6a
- [x] Producer credits are symmetric with consumer charges for local energy
- [x] Plain monthly and yearly fees count only months with at least one billed day of membership, without proration (§4.6.1)
- [x] Shared fees divide by the participant count of each billed month, and charge only the months the participant was a member (§4.6.3)
- [x] A full ZEV run recovers each version's shared fee once per month with a positive denominator, subject to rounding (§4.6.3)
- [x] Rounding matches §5 for all output fields
- [x] VAT treatment follows `zev.vat_mode` (§4.8). `not_registered` bills tariff prices verbatim with no VAT line, `registered` applies the active `VatRate` to the ZEV's supplies to the participant, and `inclusive` grosses the VAT-bearing lines by the active rate. The calculation uses the mode independently of `zev.vat_number`.
- [x] Worked examples (§8) pass as automated tests
- [x] Historical invoice totals remain stable across non-historical tariff changes
- [x] A dynamic tariff (§3.1.2) prices from its fetched series via the same `price_at` funnel as a static tariff, and generation refuses rather than bills zero when the series does not cover a billed reading (§4.4.3)
