# Feature Spec: Dynamic tariffs

- Spec ID: SPEC-2026-dynamic-tariffs
- Status: Completed
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-09-11
- Target Release: Ongoing
- Related Issues: #530 (parent gap #507, importer #520), #702, #703
- Related ADRs: [0018](../adr/0018-dynamic-tariff-price-series.md), [0019](../adr/0019-frozen-dynamic-price-evidence.md)
- Extended by: [BFE reference market price](2026-09-bfe-reference-market-price.md) — a third, period-published protocol and a minimum feed-in price
- Impacted Areas: backend, frontend, async jobs, docs

---

## 1. Problem and outcome

Swiss operators are moving from published price bands to **dynamic tariffs**: the
price is published per quarter-hour on an HTTP endpoint, not in the tariff
document. A community whose operator has gone dynamic cannot bill grid energy at
all — the VSE/AES importer reads `prices.dynamic.url` and refuses the entry, and
there is no way to enter a quarter-hourly price by hand.

**Outcome:** a tariff can be priced from a fetched time series instead of from
recurring bands; the series is retained as billing evidence; and an incomplete
series refuses to bill rather than silently billing zero.

## 2. Scope

### In scope

- Fetching and storing VSE-compatible dynamic price series (v1.0.5 and v2.0.0)
- Provider-neutral endpoint discovery and capability probing
- Pricing an energy tariff from a stored series, including negative prices
- Refusing to bill a period the series does not fully cover
- Retaining prices for as long as the invoices derived from them, with a
  guarded administrator cleanup for data that has not contributed to an invoice

### Out of scope

- Demand (`CHF_kW_*`) and reactive-energy (`CHF_kVarh`) charges in fetched
  series. The [verified monthly demand workflow](2026-12-demand.md) uses
  a separate static rate and operator statement.
- Per-customer authenticated endpoints (v2's `/customerTariffs`, OIDC, EMS link).
- Forecasting or optimisation against future prices.

## 3. The standard

SmartGridready publishes a VSE-compatible JSON Schema and OpenAPI template,
derived from the VSE document
[*Dynamische Netznutzungstarife im Verteilnetz (HDN-CH 2025)*](https://www.strom.ch/de/service/shop/dynamische-netznutzungstarife-im-verteilnetz-hdn-ch-2025):

- Repository: <https://github.com/SmartGridready/SGrSpecifications/tree/master/DynamicTariff>
- **v1.0.5** (2026-05-28) — array-based price components using `CHF_kWh`
- **v2.0.0** (2026-09-01) — object-based tariff types using `CHF/kWh`

### 3.1 Request contract (v1)

```
GET {url}?tariff_type=&tariff_name=&start_timestamp=&end_timestamp=
```

| Parameter | Meaning |
|---|---|
| `tariff_type` | Which component. Omitted → all available. |
| `tariff_name` | Operator's product. Omitted → the operator's default. |
| `start_timestamp` / `end_timestamp` | ISO-8601 **with offset**. Omitted → the current day. |

### 3.2 Response contract (v1)

```jsonc
{
  "publication_timestamp": "2026-01-31T18:00:00+01:00",
  "prices": [
    {
      "start_timestamp": "2026-02-01T00:00:00+01:00",
      "end_timestamp":   "2026-02-01T00:15:00+01:00",
      "grid":        [{"unit": "CHF_kWh", "value": 0.113}, {"unit": "CHF_m", "value": 5}],
      "electricity": [{"unit": "CHF_kWh", "value": 0.121}]
    }
  ]
}
```

A tariff type holds an **array** because it can carry several units at once — an
energy price and a monthly base fee in the same interval. The billable value is
selected **by unit**, never by position.

`publication_timestamp` may be the empty string: the v1 schema declares
`anyOf: [date-time, empty]` for a response with no published data.

### 3.3 Tariff types

| v1 `tariff_type` | Meaning | openZEV `energy_type` |
|---|---|---|
| `electricity` | Supply to end consumers | `grid` — bought through the connection, not from the roof |
| `grid` | Grid usage, incl. Art. 35 EnG surcharge, reserve, socialised transmission costs | `grid` |
| `integrated` | **`electricity` + `grid` combined** | `grid` |
| `regional_fees` | Local/regional surcharges (concession fees) | `grid` |
| `feed_in` | Compensation for export (positive = paid to the customer) | `feed_in` |

v2 additionally defines `metering`, `national_fees`, `dso`, `dso_complete`,
`integrated_complete`, and `refund`. openZEV offers any returned type carrying
an `energy` value in `CHF/kWh`, except `refund`; consumption-oriented types map to
`grid`. Storage refunds require storage-qualified metering and are excluded from
billable discovery, tariff linking, and import. Only `feed_in` prices ordinary exports. Components containing only base,
power, or reactive-energy prices are not offered because the billing engine
cannot apply them per metered kWh.

⚠️ **Double counting.** What an aggregate bundles depends on the endpoint's
API version (sources: `SGrSpecifications/DynamicTariff/OpenAPI/`
`dynamic_tariff_vse_openapi_v1.yaml`, valid 2026, and
`..._v2.yaml`, in effect 2027-01-01):

| Aggregate | v1 | v2 |
|---|---|---|
| `integrated` | `electricity` + `grid` | `electricity` + `dso` (i.e. electricity, grid, metering, national_fees) |
| `dso` | n/a (v2 only) | `grid` + `metering` + `national_fees` |
| `dso_complete` | n/a (v2 only) | `dso` + `regional_fees` |
| `integrated_complete` | n/a (v2 only) | `electricity` + `dso_complete` |

(v2 moves the Art. 35 surcharge/reserve/socialised costs out of `grid` into
`national_fees`, which is why `dso` adds it back. A DSO does not sell energy,
so `dso` never contains `electricity`.)

Billing one of these beside a community's existing tariff for a type it
already contains charges the same money twice. openZEV does not block the
combination — a community's tariffs are configured independently and nothing
enumerates "what else prices this ZEV" — but §10 warns at both configuration
points (picking the component, and linking a tariff to it) naming exactly
which types the choice already contains. The warning is version-aware:
the import preview (no version known yet) names the components bundled on
*every* version plus the possible extras; the pickers read the exact
expansion (`aggregated_tariff_types`) off the source/discovery object, and
the applied import upgrades to the probed version's exact list. The
canonical composition lives in `tariffs/dynamic/components.py`; there is no
frontend copy.

The mapping above is enforced for `energy_type` (a `feed_in` series must not
price consumption). `category` is deliberately *not* constrained: whether an
operator's grid series is filed under grid fees or levies changes no number.

## 4. Data model

`backend/tariffs/dynamic/models.py`, migrations `tariffs/0012`–`0015`;
invoice provenance in `invoices/models.py`, migration `invoices/0018`.

### 4.1 `DynamicTariffSource`

Global, **not** ZEV-scoped — see ADR 0018.

| Field | Type | Note |
|---|---|---|
| `id` | UUID pk | |
| `label` | `CharField(200)` | Shown when picking a source |
| `url` | `URLField(500)` | |
| `api_version` | `CharField(20)` | `v1_0_5` \| `v2_0_0` \| `bfe_rmp` (see [BFE reference market price](2026-09-bfe-reference-market-price.md)) \| reserved `bfe_market_price` (source creation awaits the [feed-in premium importer](2026-11-feed-in-spot-premium.md)) |
| `request_mode` | `CharField(20)` | discovered `standard` \| `exact_url` |
| `query_tariff_type` | `CharField(20)` | discovered wire spelling, not user-entered |
| `supports_range` | `BooleanField` | discovered endpoint capability |
| `empty_on_not_found` | `BooleanField` | administrator-configured opt-in for successful empty HTTP 404; default false |
| `tariff_type` | `CharField(20)` | §3.3 |
| `tariff_name` | `CharField(120)`, blank for v1 | Operator product; v2 requires a nonblank identity |
| `enabled` | `BooleanField` | disabled sources retain evidence; no automatic initial backfill or scheduled refresh |
| `last_fetch_status` | `CharField(10)` | `pending` \| `ok` \| `failed` |
| `last_fetch_at` / `last_success_at` | `DateTimeField`, null | |
| `last_fetch_error` | `CharField(500)`, blank | **User-safe text only**, retained for existing API consumers |
| `last_fetch_diagnostics` | `JSONField`, default `[]`, blank | Up to three distinct `{code, params}` diagnostics; parameters are allowlisted and validated; no rendered text is stored |
| `covers_from` / `covers_to` | `DateTimeField`, null | Denormalised series extent |
| `recovery_from` | `DateTimeField`, null | Earliest unresolved fetch window; retained until a successful refresh attempts it |

`UniqueConstraint(url, api_version, tariff_type, tariff_name)` defines unique
identity. Immutability is an application rule, not a database constraint. Model saves and the API refuse identity edits; Django admin makes
those fields read-only after creation. `CheckConstraint(dynamic_exact_url_no_range)`
rejects `request_mode=exact_url` with `supports_range=true`. New v2 sources must
carry a nonblank product. A legacy blank v2 source can be disabled, but cannot
be re-enabled, fetched or used for billing; create a named replacement. Raw
`QuerySet.update()` bypasses model validation and is not a configuration API.

### 4.2 `DynamicPricePoint`

| Field | Type | Note |
|---|---|---|
| `source` | FK, CASCADE | |
| `valid_from` / `valid_to` | `DateTimeField` | UTC, half-open interval |
| `price_chf_per_kwh` | `DecimalField(8, 5)` | **Signed** |

The v1, v2 and BFE parsers reject NaN and infinite prices with
`component_value_invalid`. Finite negative prices remain valid.

`UniqueConstraint(source, valid_from)` (whose backing index also serves ordered
source lookups) plus `CheckConstraint(valid_to > valid_from)`.
`ordering = ["source", "valid_from", "id"]` (total, for paginated walks).

`valid_to` is stored rather than derived from a resolution setting — see §6.

### 4.3 `Tariff.dynamic_source`

Nullable FK, `on_delete=PROTECT`. A dynamic tariff keeps
`billing_mode=energy`; there is no new billing mode. `dynamic_source` is **not**
one of `SERIES_FIELDS`, so a tariff series may go static → dynamic at a version
boundary.

`Tariff.clean()` rejects a source on a tariff that is not billed by energy, and
a source whose `tariff_type` disagrees with `energy_type` per §3.3.

A dynamic tariff has no `TariffPeriod` price bands. This is enforced by the
model, API serializers, tariff version and duplication paths, the VSE importer,
and the admin forms. Linking a source to an existing static tariff therefore
requires its existing bands to be removed first; copied dynamic versions keep
the source link and receive no bands.

### 4.4 InvoiceDynamicSourceEvidence

| Field | Type | Constraint |
|---|---|---|
| `id` | BigAutoField PK | |
| `invoice` | FK → Invoice, CASCADE | related_name `dynamic_evidence` |
| `source` | FK → DynamicTariffSource, PROTECT | related_name `invoice_evidence` |
| `tariff_id_snapshot` | UUIDField | copied value, not a mutable tariff FK |
| `evidence_from` / `evidence_to` | DateTimeField | half-open interval (UTC instants of Swiss midnights, `period_window`); end strictly after start. Rows written before ADR 0026 keep UTC-midnight bounds |

Unique on `(invoice, tariff_id_snapshot, source)`; ordered by invoice_id, source_id, id.
A statutory premium tariff records both the market-price and quarterly reference-price sources.
Generation records each applicable dynamic tariff's intersection with the invoice
period, conservatively including tariffs with no priced quantity. Drafts protect
points. Cancelled invoices cease protecting points but retain source provenance
until the invoice is deleted. Migration 0018 snapshots existing relationships;
relationships removed before migration cannot be recovered from current rows.
The atomic migration writes batches of at most 1,000 evidence objects. Current
links cannot prove which tariffs actually contributed invoice lines: historical
backfill and live recording intentionally protect whole applicable windows.
The tariff edit/delete guard also remains conservative across tariffs sharing a
source within the same ZEV; `tariff_id_snapshot` records provenance, not a claim
that only that tariff could have consumed a source interval.

### 4.5 Version detection and parsing

v1 holds `prices[].grid` as a **list**; v2 holds an **object** with
`base`/`energy`/`power`/`reactive_energy` sub-components plus metadata. This
shape detects the version from any non-empty response. An empty response cannot
be detected, so the creation wizard lets the operator select v1.0.5 or v2.0.0
and then choose the expected component/product explicitly. Each version has its
own parser; both normalize the
billable energy value to signed CHF/kWh points.

## 5. Generic protocol and endpoint discovery

No provider/VNB is a format choice. `backend/tariffs/dynamic/protocol.py`
detects `v1_0_5` versus `v2_0_0` from the response shape and discovers every
component that carries a billable CHF/kWh energy value. For v2, the response's
embedded `tariff_name` is included in the choice. V1 responses contain no
product catalogue, so the wizard offers an optional manual product-name field.
A blank v2 creation request resolves exactly one discovered product and stores
its embedded name. Multiple products require a choice; an empty endpoint
requires the expected name to be typed. A persistent blank v2 identity is
refused, including archive imports. Each fetched v2 component must include the
required `tariff_name` and match the configured product. Missing and different
names produce distinct errors; disjoint publication periods do not permit
mixing products. An unnamed v2 creation must re-probe to resolve its product,
even if the resolved natural key is later reused.

`backend/tariffs/dynamic/discovery.py` then probes the selected series to learn
request capabilities rather than matching the hostname:

1. Try the standard `tariff_type`/optional `tariff_name` query.
2. For underscore names, also tolerate a hyphenated query enum when that is the
   spelling the endpoint accepts; the response key remains canonical.
3. If query parameters are rejected but the bare URL carries the selected
   component, persist `request_mode=exact_url` and disable history backfill.
4. If standard filtering works, probe a returned interval using
   `start_timestamp`/`end_timestamp` and persist whether ranges are supported.

These are stored capabilities, not visible provider adapters. A URL may already
contain a query; standard request construction preserves unrelated parameters
and lets the selected source identity win.

## 6. Coverage and gaps

`fetch.coverage_gaps(source, start, end)` returns the uncovered spans. A SQL
window computes only boundaries that begin after every preceding interval has
ended, so readiness does not transfer an entire year of quarter-hour points
into Python merely to locate a few gaps.

Coverage is **never** derived from a count. An operator-local quarter-hour day
can contain 92, 96, or 100 intervals around DST transitions. Billing and
readiness use civil-day windows (Swiss midnight to Swiss midnight, `allocation.validity.period_window`) under ADR 0026. Interval coverage handles
both publication offsets and hourly prices without a resolution assumption.

Holes are ordinary: an endpoint may omit an interval when its upstream source
has no value for it.

## 7. Fetching

`backend/tariffs/dynamic/fetch.py`, reusing
`tariffs/importers/remote.py::fetch_tariff_document` (extended with HTTP status codes) — the SSRF guard,
per-hop redirect revalidation, 5 MB cap and the user-safe/log-only error split
all apply, because the URL is operator-supplied.

Backfills use 31-day chunks to remain below the HTTP size and timeout limits.

| Mode | Window |
|---|---|
| Scheduled | Resume `recovery_from`, otherwise stored extent/last success; clamp every scheduled lookback to 14 days, no later than yesterday; end at UTC today + 2 days |
| Backfill | UTC today − 400 days → UTC today + 2 days, chunked |
| No range support | One request, without a requested time window |

Starting no later than yesterday retains the first hours of operator-local days
that begin before UTC midnight. These UTC transport buffers deliberately stay wider
than any civil day. UI history bounds and evidence guards both use
`allocation.validity.period_window` (Europe/Zurich civil days, ADR 0026); the
former `local_civil_day_window()` helper is gone because it computed the same
window.
Failed/refused windows retain the earliest
recovery cursor, including failures in old backfill chunks. Only requests are
clamped: a later success or failure cannot erase an older, unattempted cursor,
even when that cursor predates the 400-day backfill window.

The reserved [BFE market-price protocol](2026-11-feed-in-spot-premium.md#73-phase-c-quarter-import)
refuses probes and downloads. Its internal writer shares the source lock
and evidence checks below but rejects a conflicting quarter in full.
Both writers raise `PriceSeriesConflict` if the locked source no longer
exists or the writer does not match its protocol.

`dynamic/storage.py::store_points` acquires a source row lock before reading
prices or invoice evidence. It sorts old and incoming intervals into connected
overlap groups. Each group's proposed replacement must be non-overlapping and
cover every displaced old interval in full. Complete unbilled resolution changes
are accepted atomically; partial replacements and overlapping incoming intervals
that change a price are refused without clipping. A same-priced partial overlap
keeps the stored interval boundary and writes only uncovered incoming tails or
gaps, so a range-clipped response can extend coverage without creating overlaps
or rewriting evidence. An old interval overlapping non-cancelled frozen
invoice evidence cannot change price or extent, and a replacement cannot extend
into protected evidence. Identical intervals are idempotent. A resolution
change with exactly the same coverage and price function is also a no-op: keep
the original rows, including billed rows. This does not authorize changes to
prices or coverage within a billed interval. Evidence ranges are merged into
sorted disjoint spans once, then checked with bisection. Independent valid
groups commit before `PriceSeriesConflict` is raised, unless an enclosing
transaction (such as import) rolls the whole operation back.

`BilledPriceChanged` identifies protected replacements;
`PriceIntervalConflict` identifies ambiguous/incomplete interval replacements.
Across fetch windows, `refresh_source` preserves `BilledPriceChanged` only
when every failure protects a billed price. Other refusals raise
`PriceSeriesConflict` and can trigger an [operator alert](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts).
Refusals mark the source failed and are not retried by Celery. See the
[user-guide recovery procedure](../user-guide/07-tariff-configuration.md#recovering-a-refused-price-series).
Migration 0014 refuses invalid or overlapping existing intervals and names the
rows to reconcile before continuing; it does not repair billing evidence. See
the [migration recovery procedure](../user-guide/07-tariff-configuration.md#if-migration-0014-refuses-existing-intervals).
Migration 0015 likewise names legacy exact-URL sources that incorrectly claim
range support before adding `dynamic_exact_url_no_range`.
The database enforces positive intervals and unique `(source, valid_from)`,
not arbitrary non-overlap. Non-overlap is a precondition of batched display
summaries, established by migration preflight and maintained by all supported
writes through the shared storage code under the source lock. Direct ORM/bulk writes to
points are unsupported; admin exposes them read-only. Cross-table price-band
exclusion likewise belongs to supported tariff validation, not a DB trigger.

An empty response is successful but adds no coverage. HTTP 404 remains a failure
unless an administrator explicitly enables `empty_on_not_found` in Django admin
after verifying the endpoint's convention. Discovery and migrations never infer
that flag from `feed_in` or `exact_url`; rechecking capabilities preserves it.
An opted-in source treats every 404 as empty; it cannot distinguish a removed
product from no publication. HTTP 410 remains a failure. Schema/version/product
errors are deterministic refusals and do not consume Celery's transport retries.

## 8. Scheduling

`backend/tariffs/tasks.py`:

| Task | Role |
|---|---|
| `refresh_dynamic_tariff_sources` | Beat queues each enabled source except the reserved `bfe_market_price` protocol. |
| `fetch_dynamic_prices(source_id, backfill=False)` | Refreshes one source; retries twice only on transport failures, never schema/version/product errors, price conflicts, or unexpected program/database errors |
| `fetch_dynamic_prices_impl` | The logic, callable directly from tests |

`CELERY_BEAT_SCHEDULE["refresh-dynamic-tariff-sources"]` runs every **4 hours**,
not daily: endpoints can publish day-ahead data or republish the current day at
different times, so no single moment has final prices.
`publication_timestamp` says when the operator last wrote, not what it covers.

When creation, admin or import creates a new enabled source, it queues
`fetch_dynamic_prices(source_id, backfill=True)` with `transaction.on_commit()`
after the tariff write succeeds. Reusing an existing global source does not
queue another initial backfill; that source already has stored history and is
included in the four-hour fan-out if enabled and supported. A disabled source receives no
automatic backfill; an explicit admin/API/command fetch remains available.

Outcomes are recorded on the source (`last_fetch_*` and `recovery_from`) and as an audit event
(`AuditActionCategory.TARIFF`, `action_type="tariff.dynamic_fetch"`,
`source=CELERY`), written best-effort so an audit failure cannot change the
outcome.

Fetch and destructive maintenance share a cache-backed, per-source 30-minute
lease (`dynamic/locking.py::dynamic_source_lock`). A second fetch skips an
already-busy source; clearing returns HTTP 409 instead of racing an in-flight
upsert. The lock token is checked before release so an expired lease cannot
delete a successor's lock.

### 8.1 Operator command

```
python manage.py fetch_dynamic_prices --list
python manage.py fetch_dynamic_prices <source-id> [--backfill]
python manage.py fetch_dynamic_prices --probe <url> --api-version v1_0_5 --tariff-type grid [--tariff-name <name>]
```

`--probe` fetches and parses **without storing**, which is how a URL from a
published document is checked before it is trusted.

## 9. Billing

### 9.1 Engine price resolution

`backend/invoices/engine.py`. Price resolution funnels through
`TariffResolver.price_at(tariff, ts, reading_resolution=…) -> (price, period)`.
Invoice reading paths must pass the stored `MeterReading.resolution`. A dynamic
tariff resolves via `tariffs.pricing.DynamicSeries` and
always returns `period=None`: a 15-minute series must never itemise per
reading, or a month's invoice would run to thousands of lines.

`invoices.pricing.price_invoice` passes each `BillableReading.reading_resolution`
to the resolver. All of the resolver's price lookups read from `price_at`:

| Site | What it prices |
|---|---|
| `TariffResolver.rates`, energy tariffs | Direct consumption and local-sale credits at a reading |
| `TariffResolver.rates`, percentage base | Sum the grid tariff rates for the same reading interval when the percentage band charges a non-zero rate |
| `TariffResolver.price_at`, [fixed share](2026-12-fixed-share-local.md) | Resolve direct grid, one feed-in base and any enabled feed-in add-ons for every local trade, including when there is no export or grid purchase. Preflight uses the same rates and whole-reading checks. |
| `TariffResolver.feed_in_rates(required=True)` | Export compensation and any local-sale comparison for the same reading |
| `TariffResolver.feed_in_rates(required=False)` | Informational feed-in value for local-only sales |

A failed optional lookup leaves the comparison unknown. An export requires
every active dynamic feed-in tariff to cover the reading, even when some
of the energy was sold locally. Batch preflight checks the grid base for
all billable non-zero percentages, including local sales and exports without a grid purchase.

`DynamicSeries` loads only intervals overlapping the invoice period, once per
source per participant transaction. It rejects overlapping intervals before
lookup, including rows restored outside the normal price-write path. Adjacent
intervals that share an endpoint are valid. Before pricing, `generate_invoice` locks
all applicable dynamic source rows in primary-key order. On PostgreSQL it takes
`FOR NO KEY UPDATE` so a new tariff can reference a source during billing.
Storage, clearing and deletion take `FOR UPDATE` on the same rows and wait
for the invoice transaction to finish. The cache lease coordinates fetches
and maintenance. Frozen evidence is written before the invoice commits.
`InvoiceGenerationContext` retains shared allocation denominators across the
batch but clears its price cache after acquiring each invoice's source locks.

### 9.2 The refusal

Ordinary dynamic billing checks the half-open interval beginning at the stored
timestamp. `15min`, `30min` and `hourly` use 15, 30 and 60 elapsed minutes in UTC. `daily`
uses the Swiss civil day from midnight to midnight, including 23- and 25-hour
days. The interval must fit within the invoice period and tariff validity.
The shared pool check (billing engine spec §4.2) rejects unsupported
intervals before tariff validation. A premium interval violation in its
own validity window takes precedence over mixed intervals.
`unsupported_resolution` below is only a defensive reason.

Starting with the stored price point covering the reading start,
`_dynamic_price_for_reading` walks adjacent points through the reading end.
Every instant needs a stored price, and every effective rate must match.
For ordinary feed-in, rates are compared after applying the contractual
minimum. A single hourly point or several adjacent equal-rate quarter-hour
points can therefore price an hourly reading. The same check applies to
personal and community readings, local sales and grid consumption, export
credits, and each dynamic grid component used in a non-zero percentage base.
An hourly total contains no information about how its kWh fell across
different prices. A duration-weighted average assumes uniform usage and can
change the bill. If finer readings are unavailable, the community needs an
applicable tariff compatible with its readings. Statutory premium billing
has its own quarter-hour and reference-price requirements.

The single-invoice and bulk APIs return HTTP 409 with `code`, `error`,
`tariff_id`, `tariff_name` and, for a linked source, `source_id`. For a resolution or agreement
failure, `source_id` identifies the tariff’s primary price series. The
error code determines which input needs attention.

| Code | Extra fields | Resolution |
|---|---|---|
| `missing_percentage_grid_base` | `missing_at` (reading timestamp) | Add a priced grid tariff covering the local or grid reading |
| `missing_feed_in_grid_base` | `missing_at` (export timestamp) | Add a priced grid tariff covering the export |
| `premium_base_overlap` | `other_name`, `overlap_from` (first shared day in the period) | Adjust the validity dates of the two named base tariffs |
| `dynamic_price_gap` | `missing_at` (first uncovered instant in the reading) | Refresh the source or wait for the missing data |
| `premium_reading_resolution` | No timestamp | Import 15-minute consumption and production readings for the community |
| `premium_settlement_required` | No timestamp | Check the payment and allocation agreements and confirm them on the tariff |
| `dynamic_price_overlap` | `overlap_at` (start of the conflicting point) | Ask an administrator to review the source |
| `dynamic_reading_price_change` | `reading_at`, `price_changed_at` (first effective price change) | Import shorter readings if available or use a compatible tariff |
| `dynamic_reading_interval_invalid` | `reading_at`, `reason` (`daily_start`, `unsupported_resolution`, or `outside_billing_window`) | Correct the reading start or resolution, or review invoice and tariff dates |

A statutory premium tariff whose reference source has no point spanning the
reading's Zurich quarter returns `quarterly_rmp_missing` with `missing_at`, and
`source_id` identifies the reference source
([feed-in premium spec](2026-11-feed-in-spot-premium.md) §7.1).
Single and bulk actions and the correction preview show a distinct message
for each code with timestamps in the user locale
(`frontend/src/features/invoices/invoiceTariffProblem.ts`).

A coverage gap takes precedence over a price change within the same reading.
`generate_invoice` rolls the entire transaction back on refusal.
`generate_invoices_for_zev` (ADR 0011) records the same structured error
in its per-participant failures.

After authorization, `generate-all` validates source configuration and applies
the same guard to positive quantities from the
[billing allocation](2026-03-tariffs-and-billing-engine.md) (§4.4.3).
For example, with draws of 1 and 2 kWh and production of 3 kWh, the
`Decimal` calculation `1 − 3 × (1 / 3)` leaves a positive grid remainder
for the first consumer (ADR 0013). It requires a grid rate even though it
rounds to zero on the invoice. An applicable non-zero percentage band also
requires the grid base. Producers need a feed-in rate only for a positive
share of the export pool. Mixed resolutions return HTTP 400.
For price checks, participants whose overlapping invoices prevent regeneration
cannot receive a new bill. Their readings still contribute to community totals
and their weights still count in the historical split. After validating reading
resolutions, a batch without dynamic or fixed-share tariffs skips the reading
scan when there are no non-zero percentage bands or when banded direct grid
tariffs cover the whole period.
Known failures stop the batch before it is queued. Workers validate again
under source locks. Invalid dynamic configurations, including legacy refund
links, use `code=invalid_dynamic_tariff`.

### 9.3 Readiness coverage

Fixed share adds [its own codes](2026-12-fixed-share-local.md#errors) to
`price_issues`. Failures of its dynamic inputs keep the codes above.

`backend/invoices/readiness.py`. The predicate that decides whether a tariff
is "priced" on a given day now branches on `tariff.dynamic_source_id`:

- **Static** (unchanged): `len(tariff.periods.all()) > 0`.
- **Dynamic**: the day is not inside a gap returned by
  `tariffs.dynamic.fetch.coverage_gaps` for that tariff's source.
- **Statutory premium** (a tariff with `rmp_source`): additionally, its
  `rmp_source` has a point spanning the full Zurich calendar quarter of the
  day, the rule billing applies (`tariffs.pricing.quarterly_reference_price`).
  The operator must also confirm the settlement and each contributing reading must be quarter-hourly.
  A gap-free monthly series therefore leaves every day uncovered, as billing
  would refuse it with `quarterly_rmp_missing`
  ([feed-in premium spec](2026-11-feed-in-spot-premium.md) §7.2).

An energy type is covered on a day when at least one active tariff of that type
is priced and no active dynamic tariff of that type is unpriced: the engine
bills every active tariff and refuses a dynamic one it cannot price, so a
priced static tariff (an HKN add-on beside a premium tariff, say) must not
mask it.

`_dynamic_uncovered_days_by_source` computes this **once per source for the
whole span** inside `_load_bulk` (one bounded gap calculation per source, not
per day and not per period), stored on `BulkData.dynamic_uncovered` so
`compute_readiness_many` — which reuses one `BulkData` across many periods —
does not recompute it. `_quarterly_reference_missing_days` does the same for
premium reference sources, once per quarter, into `BulkData.reference_missing`.
When a reference source is present, a single additional span-wide query
uses `community_allocation_readings` and groups non-quarter-hour readings
by Zurich day in `BulkData.coarse_days`. It includes unassigned meters in
the physical pool. Only active premium days are affected.

The existing `tariffs` warning keeps its day count and date ranges.
`detail_data.price_issues` lists distinct, sorted codes for the period.

- `missing_percentage_grid_base` identifies a percentage tariff with a non-zero band but no direct grid price that day. A dynamic grid gap alone keeps its gap code.
- `tariff_missing` identifies a separate coverage or band problem alongside a pricing issue.
- `dynamic_price_gap` identifies missing intervals in the primary series.
- `quarterly_rmp_missing` identifies a missing full-quarter reference.
- `bfe_market_billing_unavailable` blocks an active market-price tariff until
  billing is released, including after a full instance restore.
- If a missing input's latest refresh failed, report `bfe_market_import_failed`
  or `bfe_reference_import_failed` in place of that gap. The failure may
  concern another quarter. It leaves covered days intact.
- With both premium inputs missing, replace generic gaps with
  `bfe_publication_pending` during the Zurich quarter. Keep any failed
  refresh messages. After close, use pending until an announced joint
  target and `bfe_publication_overdue` from that instant. Readiness uses
  `PUBLICATION_TARGETS` keyed by quarter start (currently empty).
  Missing, naive or pre-close targets give separate gaps or failures
  immediately at close. A single gap always identifies its source.
- `premium_settlement_required` flags a missing declaration.
- `premium_reading_resolution` links to `/metering/imports` and takes priority
  over the usual `/tariffs` link. All applicable messages remain visible.

Bulk readiness checks coarse readings once across the requested span if
any quarterly reference tariff overlaps it, even when its series is complete.
Only days within the tariff's validity contribute to its warning.

A static coverage gap alone has no `price_issues` unless a [percentage
tariff needs a missing grid base](2026-09-percentage-tariff-bands.md#53-readiness-invoicesreadinesspy). No configured energy tariff still gives a `todo`
step. The warning itself never starts a fetch.

Coverage uses stored intervals over civil-day windows (Europe/Zurich), never a fixed
number of readings. The existing continuous-interval test demonstrates coverage
across a DST date; parser fixtures separately verify offset normalization.
Generation and bulk preflight additionally check interval-by-interval price compatibility.

Readiness loads direct and percentage tariffs across categories. See
[percentage bands §5.3](2026-09-percentage-tariff-bands.md)
for grid dependencies.

### 9.4 Printed documents (tariff overview PDF, participation contract)

`tariffs.dynamic.pricing` computes dynamic averages and
`tariffs.display_pricing` uses them in representative grid bases. Documents
and management screens have no consumption profile from which to select a live
price, so they share one display policy:

- intersect the tariff's validity with the trailing `DYNAMIC_DISPLAY_DAYS = 30` window ending on
  the document/reference date;
- compute a duration-weighted average of the stored intervals in that bounded
  window, so hourly and quarter-hour intervals carry their actual time weight;
- return `complete`, `partial`, or `unavailable` coverage alongside the number
  and reference dates.

The tariff overview always prints the dynamic tariff. Complete and partial
averages carry distinct localized explanations; an unfetched source prints an
explicit unavailable placeholder instead of silently dropping the tariff. A
percentage tariff gets no numeric effective price when any dynamic grid-base
component is unavailable, because summing only the static remainder would
understate its base. The participation contract shares the same grid-base
summary and prints the matching dynamic-average/partial/unavailable note. The
tariff API exposes direct source averages as `dynamic_price_summary`. A
`statutory_premium` feed-in tariff's summary covers one published Zurich quarter
and includes its premium instead of a floor; see the
[feed-in premium spec](2026-11-feed-in-spot-premium.md) §11 D.
Static display fallback is flat → HT → NT → first band.

The [tariff API's reference-date rule](2026-03-tariffs-and-billing-engine.md#312-dynamic-tariffs)
uses the percentage version's validity. The all-versions PDF illustrates expired
and future versions using the grid tariffs in force on the document date.
The [single-tariff history](2026-09-percentage-tariff-bands.md) leaves gaps
where a dated dynamic average cannot stand for a historical grid price.

List and series read price points at most once per source across all reference
dates. Overlapping windows are merged and gaps between disjoint windows are
excluded from the query. The same batch includes fixed-share reference days
and any quarterly reference prices. A fixed-share mean always requires
complete coverage of the stated day, even when the underlying feed-in
summary uses the last published quarter.

Invoices still use exact interval prices. A month's dynamic readings accumulate
into one line, whose derived `unit_price_chf` is the consumption-weighted
effective rate; its localized description identifies it as such rather than as
a published static tariff rate.

## 10. Import and UI

### 10.1 VSE importer

Import UI messages are translated by the existing frontend `react-i18next`
resources. The backend keeps English diagnostics and attaches optional
`{code, params}` metadata only to normal outcomes, billing warnings and actionable
failures. No Django catalogs, request-language decorator or language headers are
needed. Published names, candidate keys, prices and document digests are unchanged.

`config/ui_notices.py::UiNotice` is a string carrying that metadata; the original
string remains the legacy API/CLI text. Response serializers add nullable
`detail_diagnostic`, `error_diagnostic` or `reason_diagnostic` objects, and
parallel `warning_diagnostics` arrays. Arrays preserve order and use `null` for
unclassified details. Created tariff results use
`dynamic_source_warning_diagnostics` alongside `dynamic_source_warnings`.
Archive errors attach a nullable top-level `diagnostic`; entry errors attach a
`diagnostics` map parallel to their `errors` fields.

The frontend validates and formats known notices with semantic parameters.
Shared-source warnings carry up to three normalized fetch diagnostics and reuse
the existing source-error renderer. Unknown/malformed metadata uses a translated
contextual headline. The original safe English detail is mounted only after the
user opens the shared `Disclosure` labelled “Technical details”; generic document
or parser failures (`keepsTechnicalDetails`), and a reused-source failure whose
stored diagnostics yield no usable cause, also retain that disclosure. Dynamic
source types in `tariff_type`, `components` and `extra_components` are shown
through `pages.dynamicSources.types.*`. Known notices include omitted
charges, first-band fallback, version boundaries and double-billing warnings.
A series conflict on the billing mode the user chose (`tariff_mode_conflict`)
names the mode to choose; other field conflicts (`tariff_conflict`) can only be
resolved by renaming. An unreadable storage refund (`storage_unreadable`) is
distinct from a published-but-not-imported one (`storage_omitted`). Serializers
expose the metadata through the read-only `NoticeField` (and `notice_list` for
the parallel arrays). Request failures (`importRequestFailure`) translate a
known top-level `diagnostic`; otherwise coded `validation_errors` are rendered
by `formatTariffErrorData`, keeping every entry and its field label. The modals
store the raw request error and translate it at render time. Archive
inspection falls back to `zevTransfer.unreadableArchive`, import to
`zevTransfer.importFailed`.
Logs, low-level parser messages and model validation prose are not translated.

`backend/tariffs/importers/vse_json.py`. A `tariffForm: dynamic` entry no
longer returns a single blocked candidate; `_dynamic_candidate()` builds an
*importable* one carrying `dynamic_url` and `dynamic_tariff_type`. Dynamic
headers use the combined v1/v2 parser vocabulary from §3.3 rather than the
smaller static tariff-document category table, so `feed_in` and the
aggregate forms reach the dynamic branch. `refund` is blocked because its
storage-qualified quantity cannot be represented. It stays blocked only when this
importer genuinely cannot represent the entry:

- **No URL** — `prices.dynamic.url` is empty.
- **No billable energy component at the fetched endpoint** — discovery refuses
  a component whose response contains no CHF/kWh energy value.

A dynamic candidate warns that the document names no product. Each selected
dynamic row must supply `dynamic_tariff_name`: a product string or an explicit
empty string confirming the endpoint default. Omission yields a per-candidate
error. The UI shows a product input and the default's meaning before import.
V2's discovered product name is persisted; if an empty endpoint cannot resolve
it, an explicit nonblank name is required. Missing or different response names
are refused.

`is_free` (governs pre-selection, §4's `recommended`) is checked explicitly
for a dynamic candidate rather than falling through to the static formula:
`all(price == 0 for price in [])` is vacuously `True`, which would have
marked every dynamic candidate "free" and never pre-selected.

### 10.2 Linking the source

`backend/tariffs/importers/planner.py`. `apply_import` probes every selected
dynamic component **before** opening its per-candidate `transaction.atomic()`
block. Source reuse/creation and tariff writes happen inside that transaction;
a slow or failing network fetch holds no database savepoint open.

The prepare/write source path:

1. Require an explicit product choice, then probe before opening a transaction
   to determine the protocol version and capabilities.
2. Match `(url, api_version, tariff_type, tariff_name)`; a matching source is
   reused after probing. Keep the probe's dropped-unit and aggregate-component
   warnings, adding warnings for disabled/failed/unfetched state.
3. Create a new source and tariff in the same per-candidate transaction. Store
   probe prices, mark the source successful, and queue one post-commit backfill.
   Reused sources receive no duplicate initial backfill.
4. Report transport, validation, integrity, and price conflicts per candidate.
   A failed candidate rolls back its source and predecessor-version edits.

Units the probe found but cannot bill (a demand charge, a fixed fee riding
beside the requested energy component — the same vocabulary the parsers
already warn about, §3.3) travel with the created tariff as
`dynamic_source_warnings` in the apply result, rather than being visible only
in a Celery audit event after the next scheduled fetch. The manual creation
endpoint (§10.3) surfaces the same probe warnings in its response for the
same reason: the point a dropped unit is most useful to know about is right
when the source is being configured, not after an invoice already used it.

`_create` links the resolved source via `Tariff(..., dynamic_source=...)`
before `.save()`, so `Tariff.clean()`'s existing energy-type check runs for
free — `_dynamic_candidate` already computed `energy_type` from the same
`ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE` mapping the model checks against, so
the two never disagree. It does not create price bands for a dynamic candidate.

### 10.3 API

- `VseTariffCandidateSerializer` / `_candidate_payload` gain `dynamic_url`
  (blank for a static candidate).
- `VseTariffImportCreatedSerializer` gains `dynamic: bool`, so the apply
  result can say which created tariffs were linked to a source.
- **`GET /tariffs/dynamic-sources/`** (`DynamicTariffSourceViewSet`, paginated):
  every configured source, for the tariff form and admin console. It includes
  fetch state/coverage plus annotated `point_count`, `linked_tariff_count`,
  `linked_zev_count`, and `supports_backfill`. `HasZevAccess` gates the global
  list (ADR 0018). Each source counts tariff versions referencing it through
  either `dynamic_source` or `rmp_source`, and distinct ZEVs across those links.
- **`POST /tariffs/dynamic-sources/discover/`**: owner/admin wizard endpoint.
  It fetches through the SSRF-safe client, auto-detects v1.0.5/v2.0.0 unless a
  fallback version was supplied, returns the billable component/product pairs,
  and writes nothing.
- **`POST /tariffs/dynamic-sources/`**: owner or admin creation. The server
  re-probes the chosen version/component/product, discovers generic request and
  range capabilities, stores the probe response, and post-commit queues an
  initial backfill if enabled. A
  natural-key match returns the existing shared source with HTTP 200 without
  probing; a new source returns 201. The response carries `warnings`: units
  the probe found but cannot bill. An exact key reuse skips the probe and
  returns no new warnings; reuse after resolving an unnamed v2 request retains
  the probe warnings.
- **`PATCH /tariffs/dynamic-sources/{id}/`**: admin only. Label and `enabled`
  changes are allowed and audited. A disabled source retains every stored point
  but leaves the four-hour refresh fan-out. Identity changes remain guarded;
  the UI directs operators to create a replacement source rather than mixing
  two series.
- **`POST /tariffs/dynamic-sources/{id}/recheck/`**: admin only; re-probes the
  source's own endpoint with its existing identity to correct
  `request_mode`/`query_tariff_type`/`supports_range`, without touching
  identity fields or stored points. The initial probe's range check asks
  around one sample interval, and a transient blip or an endpoint with
  nothing published at that exact moment reads as "no range support"; since
  identity is immutable afterwards, this was otherwise a one-way door short
  of deleting and recreating the source. Refused while a fetch holds the
  lock, and writes a `tariff.dynamic_source_recheck` audit event recording
  the resulting capabilities.
- **`GET /tariffs/dynamic-sources/{id}/prices/?date_from=&date_to=`**: imported
  point history, aggregate min/max/average/count/negative-count, and interval
  gaps. Dates are inclusive. The default is seven days and the limit is 31 days,
  except for `bfe_rmp`, where both are 7,320 days. Admins may read any source.
  Other callers need a tariff in a ZEV they can view that links the source
  through `dynamic_source` or `rmp_source`. Otherwise the API returns 403.
- **`POST /tariffs/dynamic-sources/{id}/fetch/`**: admin-only queueing of a
  normal refresh or `backfill=true`, returning a task/correlation id and writing
  a queued audit event which pairs with the Celery outcome.
- Tariff responses include `dynamic_price_summary` (`complete`/`partial`/
  `unavailable`, average, and reference dates) for a linked dynamic source.
  It also carries `quarter` (`"2027-Q1"`) and `premium_chf_per_kwh` (decimal
  string, only alongside an average), both `null` except for a
  `statutory_premium` tariff, whose average already includes the quarter's
  premium (feed-in premium spec §11 D).
  Percentage tariffs carry the shared `percentage_base_summary` described in §9.4.
- **`DELETE /tariffs/dynamic-sources/{id}/prices/`**: admin only; requires exact
  source-label confirmation. Under the cache lease and database source lock,
  refuse with 409 when any non-cancelled invoice retains source evidence.
  Otherwise delete points, reset coverage/fetch state, and audit the count.
- **`DELETE /tariffs/dynamic-sources/{id}/`**: admin only; same confirmation
  and locks. A link through either tariff field returns 409 `source_in_use`
  with `tariff_count` and `community_count` matching the usage counts. Tariff
  and invoice-evidence PROTECT relations return 409 `source_protected` for
  concurrent links or retained evidence, even after a tariff is deleted.
  Return 204 and audit the source label and deleted point count on success.

Destructive actions require exact source-label confirmation; an optional reason
is audited. Existing API guards on billed tariff deletion/repointing remain
conservative workflow checks. Retention itself uses frozen invoice evidence,
so validity/ZEV changes, importer predecessor truncation, and Django admin
cannot remove that provenance. Django admin cannot delete sources or edit
price points; source identity fields are read-only after creation.

### 10.4 Frontend

Managers/admins discover and create sources from the energy-tariff form.
Viewers read linked tariffs/history; existing-source maintenance is admin-only.

`DynamicSourceSummary` in the tariff detail pane shows the linked source's
label, fetch status, disabled state, last success and user-safe fetch error
up front. Failed fetches use the shared red `badge-danger` pill, matching
failed source statuses in the admin source table, its activity dialog and audit logs.
The endpoint, protocol, component/product, stored range/point
count and global linked-tariff/ZEV totals are shown directly under the status, not in a disclosure. A positive point count shows stored coverage and a gap
hint; zero points show “No stored prices yet.” Last success is shown only when
its timestamp is present. The history panel is scoped to the shown tariff's validity.
When the stored series has no price for time that has already passed, the summary
also shows plain dark-gold warning text (`warning-text`, polite `status`, no box;
`missing` prop, fed by `useElapsedPriceGaps` through
`DynamicSourceSection`): the merged missing date ranges in the business timezone, in
bold, as the notice's heading (“No prices for 03.10.2026 – 05.10.2026”; there is no separate title), a line saying invoice generation stops
for a period that needs a missing price (§9); the exact timestamps are not listed.
`dynamicPriceGaps.ts` holds the pure helpers:
`elapsedPriceGaps` cuts each gap off at now (a gap wholly in the future is dropped,
since prices may not be published yet), `missingPriceDates` merges adjacent or
overlapping gaps into inclusive date ranges. The notice reads the window the chart
opens on (last 30 days within the tariff's validity; the same query key, so one
request), from the existing `gaps` of the price-history response — no API change.
Only admins see the maintenance link to `/admin/dynamic-sources?source=<id>`.

`AdminDynamicSourcesPanel` uses the **Dynamic prices** tab label and the hub's
description. The unfiltered empty state owns the single **New source** action.
With existing sources or a source filter the same action sits in the toolbar
beside the operator-feed explanation. The responsive stat grid appears only
for a nonzero count of failed fetches. Reuse counts are platform-wide.
The Platform usage (`reuse`) column sorts by `linked_tariff_count + linked_zev_count`, descending
first, with equal totals tied (`frontend/tests/dynamic-sources.test.ts`).
The optional `source` query filters the table, survives reload, and has a
Show all sources control that removes only `source`, preserving query/hash.
Unknown IDs show “Source not found.” Initial loading/failure uses
`PageState` with skeleton/retry, avoiding false zero counts or an empty-source
message on failure. Refetch failures retain cached source rows with a retry
warning that identifies the last loaded sources. Activity loading/failure uses
`PageState` with retry; a failed refetch
keeps cached events visible with a warning. The activity modal links to the platform Audit tab
with `target_type`/`target_id` filters for that source. The tariff creation
picker explains that sources are shared and existing-source maintenance is
performed by platform admins.
`dynamic-source-summary.test.ts` covers empty coverage, optional last success,
positive coverage and maintenance-link permissions.

`frontend/src/features/tariffs/`:

- **`TariffForm`** — an energy tariff (`billing_mode = 'energy'`) gets a
  "Dynamic price source" picker alongside its bands. Picking a source sets
  `energy_type` to match it (`dynamicSources.impliedEnergyType`, mirroring
  `ENERGY_TYPE_BY_DYNAMIC_TARIFF_TYPE`) for a brand-new tariff; editing an
  existing version — whose `energy_type` is already locked — instead filters
  the picker to sources that would still validate
  (`dynamicSources.dynamicSourceOptions`), so nothing offered could fail on
  save. Selecting a source whose `tariff_type`
  is an aggregate (`integrated` and v2's `dso`/`dso_complete`/
  `integrated_complete`) shows a warning naming exactly which other types it
  already contains (the `aggregated_tariff_types` field served per API
  version) — the
  double-counting trap from §3.3, surfaced at the point a community decides
  whether to keep its separate grid-fee/levy tariffs beside it.
  A new tariff can create a source inline. In premium mode both forms
  use the shared quarterly reference editor and source feedback described
  in the [feed-in premium spec](2026-11-feed-in-spot-premium.md) §7.2.
- **`DynamicSourceFormModal`** — creation is a two-step discovery flow. Step 1
  asks for a display name and URL, with API version set to automatic by default
  and v1.0.5/v2.0.0 as fallbacks. Step 2 shows only billable series returned by
  the endpoint. V2 product names are shown directly; an empty v2 endpoint
  requires manual product entry. V1 offers an optional
  product-name input because the v1 response cannot enumerate products. The
  same aggregate-type warning as the tariff form's picker appears here too,
  since a source is just as often created from this wizard directly. A
  successful save also toasts any `warnings` the create response carries
  (units the endpoint publishes but this source cannot bill), rather than
  leaving them visible only in the audit trail.
- **`TariffCategorySections`** / **`TariffDetailPane`** — the price and
  the "Dynamic" label are branched on the *shown version's* `dynamic_source`,
  not the series: because `dynamic_source` is deliberately not a
  series-coherence field (§3.1.2 of the billing-engine spec), one series can
  hold both a static and a dynamic version across a static→dynamic
  switchover, and the two versions must render differently. A dynamic
  version's list row reads "Dynamic, average 15.09.2026 – 14.10.2026" (or
  "Dynamic, incomplete average …") in its Applies column beside the average
  price (`rateLines`); the dates are the summary's `reference_from` /
  `reference_to`, the window the average covers, which ends today and is not
  the version's validity shown in the Valid column;
  the pane shows the source label with it (`priceSummary`, text from
  `rateLines.dynamicPriceLabel`). A `statutory_premium` version's row reads
  "Market price + premium CHF 0.0179/kWh, average Q1 2027 (01.01.2027 – 31.03.2027)"
  and its pane summary "Q1 2027: avg CHF 0.008/kWh · market price + max(0,
  CHF 0.060/kWh − reference market price of the quarter)", with the quarter
  named by `pages.tariffs.quarter` (`T1 2027` in French and Italian); a floor
  version keeps `min. CHF x/kWh`. Without a premium rate, the tooltip is
  `pages.tariffs.premiumUnavailableTooltip` instead of the generic
  `dynamicPriceUnavailableTooltip`. When the source's `last_fetch_status` is `failed`, a
  red "Price fetch failed" issue text (`pages.tariffs.dynamicFetchFailed`, `IssueText`)
  appears beside the name in both, with the fetch error as its tooltip.
  Its representative number and percentage-of-grid display use the API's
  bounded summary; partial and unavailable data are labelled instead of shown
  as complete or zero.
  `TariffVersionForm` also hides both the band editor and the fixed-price editor
  for a dynamic energy version. A feed-in version can also set a minimum.
  For the pricing model, source choices and settlement confirmation see
  [feed-in premium spec §7](2026-11-feed-in-spot-premium.md).
- **`VseTariffImportModal`** — a dynamic candidate's price cell shows a
  "Dynamic" badge, URL and explicit product input instead of a period list; the result view shows "Dynamic" in place of a billing-mode label for
  a tariff the apply step linked to a source.
- **`dynamicSources.ts`** — the two pure functions above, tested directly
  (`tests/dynamic-sources.test.ts`).
- **`types/api.ts`** — `DynamicTariffSource`, `DynamicTariffType`,
  `Tariff.dynamic_source` / `TariffInput.dynamic_source`,
  `VseTariffCandidate.dynamic_url`, `VseTariffImportResult.created[].dynamic`.
- **`DynamicPriceHistoryModal`** — opened from the platform admin table; the same
  `DynamicPriceHistoryPanel` is shown inline in the tariff detail pane
  (`compact`). It exposes a seven-day default/31-day maximum date window (opened
  for a tariff: the last 30 days within its validity, or, when that window misses
  the validity entirely, the same length ending on its end date (today while it
  runs, its start date before it starts), so the request stays within the cap; a
  `bfe_market_price` source ends on its last covered day instead of today, and a BFE source's coverage is
  read as Zurich dates in any viewer timezone), summary statistics, a step
  chart, explicit coverage gaps, and a paginated interval table. Without loaded
  prices (a failed first load, or no range yet) the table is left out rather than
  claiming there are none; the failure shows `Notice tone="error"` with Retry, and
  a failed refresh keeps the loaded prices under the catalogue's refresh warning
  (§10.2), both covered by `dynamic-price-history-paging.test.ts`. The inline
  chart passes up to six Swiss-midnight tick candidates to the axis and grid.
  `ReferenceArea` shades elapsed gaps, and the chart's accessible label gives
  the date window, the price range when both bounds are available, and missing
  dates. The chart tooltip shows
  interval values at five decimals, for example `CHF 0.08450/kWh`.
  A missing or invalid interval price shows `—` in the table and breaks
  the chart line. A display floor applies only to valid prices, including
  zero. If a returned point lacks a valid price, the panel withholds the
  recomputed minimum, maximum and average for the floored series. The pane
  passes the existing `source` and tariff version (`tariff`) objects from query
  data so the memoized panel can skip rerendering when the delete confirmation
  opens.
  The source summary lists gaps. The admin dialog presents a single gap inline.
  The pane shows a skeleton while fetching an uncached range and an empty range
  message with statistics when there are no prices. Only ranges with prices
  offer the lazy “Fetched interval prices” disclosure. It remembers its open
  state across period changes and contains four flat `StatCard`s in a
  `.kpi-row.kpi-row--fit` grid with a 9.5rem minimum column width, plus the interval table. On phones the four tiles form
  a 2×2 grid (`screenshots/tariff-price-tiles.spec.ts`). The pane sets `DataTable`'s
  `pageSize` to 12, and the modal uses the default of 100. The table uses the
  [shared paging controls](2026-04-frontend-management-page-design.md#72-information-architecture-rules).
  Paging keeps the date range and leaves the read-only dialog clean. A new
  range returns to the first page (`tests/dynamic-price-history-paging.test.ts`).
  The interval table has one "Validity" column (`intervalLabel`, sorted by its
  start): `01.10.2026 00:00 – 00:15`, with the end's date repeated only when it
  falls on another day than the start. Price uses a numeric CHF accessor, so
  decimal and negative values sort numerically; covered by
  `dynamic-price-history-paging.test.ts`.
- **`AdminDynamicSourcesPanel`** — routed as `/admin/dynamic-sources` in the
  Admin Overview hub. It displays global source/point/reuse/failure KPIs and a
  `DataTable` with current fetch state, last error/time and reuse counts. Its
  icon-only ellipsis `ActionMenu` (named with the source label, with a hover/focus
  tooltip) opens history or source-filtered audit activity, queues refresh
  or backfill (the backfill item is absent, not disabled, while
  `supports_backfill` is false), re-checks discovered capabilities (§10.3's
  `recheck`, for correcting a wrongly-negative `supports_backfill`), edits
  configuration (including enabling/disabling scheduled refreshes), and opens
  the guarded typed confirmation form for either
  destructive action — clearing the fetched prices, or deleting the source
  outright. Delete is disabled in the menu while `linked_tariff_count > 0`,
  so the 409 the server would return is visible before the round trip. The
  source list refreshes every 30 seconds. Both destructive actions validate
  and capture submitted inputs, and follow the shared
  [dialog contract](2026-04-frontend-management-page-design.md#dialog-behavior).

Source and linked-tariff failures use the shared
[tariff API error contract](2026-03-tariffs-and-billing-engine.md#tariff-api-error-contract).
Source deletion and invoice-protected price clearing have distinct codes; linked
source errors carry tariff/community counts. Operational logs use the first failed window’s
reviewed error code and exclude remote diagnostics. Background refreshes preserve up to three distinct
coded failures in read-only `last_fetch_diagnostics`, deduplicated by code and
validated parameters before capping. Only `{code, params}` is stored; legacy
envelope fields are ignored by readers. The same backend normalizer protects
storage, serialization and import summaries, including original transport
codes/parameters through window aggregation. Deterministic refusals take precedence
over transport failures: `invalid_dynamic_response` identifies other parser failures,
`billed_price_changed` identifies protected price changes, and
`price_series_conflict` identifies other storage conflicts. Actionable parser
failures use `timestamp_missing`, `timestamp_invalid`, `timestamp_offset_missing`,
`component_value_invalid`, `price_interval_invalid`, `price_intervals_overlap`,
`product_response_missing` and `product_mismatch`, with field/value, interval or
product parameters as applicable. Unexpected exceptions
clear diagnostics and retain only the existing safe legacy summary. Successful
refreshes (including partial transport success), successful probe initialization,
price clearing and demo reseeding clear both error fields. Celery retry rules are
unchanged.

Tariff source summaries, list/detail issue tooltips, pricing tooltips and source
administration use `formatDynamicFetchError` with the existing tariff code and
parameter validation whenever the fetch status is failed, including when the
legacy string is empty. Both readers skip malformed entries, unknown codes and
unusable parameters, retaining up to three distinct usable causes. A translated
generic fetch failure appears only when no usable cause remains. Tooltips show
only that translated text; the source summary and source administration
(`DynamicFetchFailure`) also keep a non-empty `last_fetch_error` behind a lazy
“Technical details” `Disclosure`, so uncoded parser causes stay diagnosable. Older records receive an empty
list from migration 0021, without guessing codes from English text; their generic
message becomes specific after the next failed fetch. Safe legacy text remains
available to API consumers and command-line diagnostics.
`price_series_conflict` gives neutral review guidance. The BFE diagnostics
`bfe_market_price_unavailable` (reserved protocol), `bfe_market_coverage`
(invalid quarter or intervals) and `bfe_market_price_invalid` (unit, value or
precision) take no parameters.

## 11. Transfer archive

`Tariff.dynamic_source` travels as a nested **natural key**
(`DYNAMIC_SOURCE_FIELDS`: label, url, api_version, request_mode,
query_tariff_type, supports_range, empty_on_not_found, enabled, tariff_type,
tariff_name), not as
its surrogate id, which means nothing on another instance. The importer
get-or-creates the matching global source. A disabled source stays disabled
when newly created on import (no backfill is queued for it). Reused sources
keep destination settings; mismatches and disabled/failing state produce
warnings displayed in the transfer result. A restored tariff must meet
[market-price eligibility rules](2026-11-feed-in-spot-premium.md) (§7.1).
Price points and the
`recovery_from` retry cursor never travel.

The price **points do not travel**: they are a global series of tens of thousands
of rows per year, not one community's data, and the importing instance fetches
its own. Invoices already issued are unaffected — an `InvoiceItem` records what
was charged as values, not as a live reference to the price that produced it.
Each invoice also carries `dynamic_evidence` entries with embedded source
descriptors, tariff UUID snapshots, and evidence bounds, independently of tariff
selection. Older archives infer provenance once from imported tariffs when
available. Version 2 adds `enabled`, `empty_on_not_found`, and this invoice
provenance to the archive contract; current code still
accepts version 1 static archives and legacy adapter-based dynamic descriptors.

## 12. Test plan

### 12.1 Backend

| Module | Coverage |
|---|---|
| `tariffs/test_dynamic_parsing.py` | v1/v2 detection and parsing; unit selection (including a missing-unit warning); empty/malformed responses; DST; generic request construction |
| `tariffs/test_dynamic_discovery.py` | Version/product discovery; named exact-v2 verification; override and empty-response fallback; standard, exact-URL, range, and query-spelling capability detection |
| `tariffs/test_dynamic_fetch.py` | Coded failure persistence through aggregation, deduplication, success/reset cleanup, and private-detail exclusion; chunking, UTC storage, upsert idempotency, same-price clipped overlap extension, half-open invoice evidence, partial conflict writes, resulting-set overlap checks, recovery cursors including old failed/unattempted windows, coverage gaps, windows, failure recording, tasks, source identity |
| `tariffs/test_bfe_market_price.py`, `tariffs/test_bfe_market_import.py` | Synthetic quarter coverage, signed conversion and precision, atomic storage, replay, frozen evidence, missing inputs and refusal before download (§7) |
| `tariffs/test_dynamic_tariff_link.py` | `Tariff.clean()` rules, capability validation, static→dynamic series versioning, PROTECT retention, no dynamic price bands |
| `zev/test_transfer.py::DynamicTariffTransferTests` | Natural-key match, recreation on a fresh instance, static tariffs unaffected, premium tariffs and evidence round-tripping both sources with an HKN add-on keeping its role, a premium tariff with a monthly reference rejected, format 11 tariffs defaulting to floor pricing, format 12 tariffs defaulting to the base role |
| `invoices/test_dynamic_evidence.py` | Frozen provenance after tariff mutation/deletion, legacy-refund refusal, migration backfill, interval-overlap and exact-URL capability preflights, equivalent billed-resolution no-op, UTC permissions and bounded migration batches. Bulk preflight tests cover static-only resolution checks without price requirements, unused tariff types, non-zero percentage bases and zero-percentage exclusion. PostgreSQL tests cover maintenance after commit or rollback and concurrent tariff versioning in another ZEV. |
| `invoices/test_dynamic_pricing.py` | Restored-source generation and approval refusals, `DynamicSeries` bisection, `TariffResolver.price_at` (static and dynamic), the gap refusal, end-to-end `generate_invoice` (consumption, negative prices, percentage base, feed-in); statutory feed-in premium billing: the feed-in premium spec §10 example, reference and market-price coverage, coarse readings in the community totals, floor and spot-only modes, billed reference revision, local-sale value, an HKN add-on crediting beside the premium |
| `invoices/test_dynamic_reading_coverage.py` | Single and bulk pricing of half-hourly and hourly CSV and Excel uploads, rate changes, missing tails, interior gaps, positive grid remainders, missing export prices, zero quantities and weights, assignment gaps, valid hourly and quarter-hour coverage, contractual floor equivalence in personal and community feed-in, dynamic grid percentage bases, informational feed-in comparison, cache isolation by resolution, Swiss DST daily intervals and tariff boundaries, misaligned daily starts and unrecognised resolutions refused by the pool check before pricing. |
| `tariffs/test_feed_in_premium_api.py` | Statutory premium configuration: field errors through the tariff API, feed-in-only mode, the market-price source gate, writing and correcting the reference source, billed reference-source and delete guards, version and duplicate copies in both modes; `feed_in_role` written, limited to feed-in energy, refused on a premium tariff and kept by copies; the base-overlap guard from both sides, add-ons exempt, stacking unchanged without a premium tariff; fresh settlement confirmation, closing an unconfirmed predecessor, changed-reference minima and switching static or dynamic copies to premium |
| `tariffs/test_tariff_save_concurrency.py` | PostgreSQL tariff and band writes ([billing spec §3.1](2026-03-tariffs-and-billing-engine.md)) |
| `invoices/test_readiness.py::DynamicTariffPricingCoverageTests` | Full/partial/no coverage, type-masking, a priced static tariff not masking an unpriced dynamic one of its type, percentage-tariff coupling, DST, static→dynamic series versioning, and coverage checked regardless of category (a dynamic tariff filed under `grid_fees`) |
| `invoices/test_readiness.py::PremiumTariffPricingCoverageTests` | Both sources required, monthly reference rejected, quarter boundaries, gaps despite an HKN add-on, bulk parity, pending and overdue publication, unknown targets, failed imports, settlement confirmation and coarse readings alongside a missing reference |
| `invoices/test_dynamic_tariff_pricing.py` | Duration weighting, bounded batches, version-specific dates, off-page grid lookup, flat/HT/NT/band fallback, nonpositive and unavailable bases, and static multi-band flags; `TestStatutoryPremiumSummary`: the last published quarter with its premium while the next is pending, market prices waiting for their quarter's reference price, a zero premium, a monthly reference refused as unavailable, a quarter missing inside the reference series not skipped, a reference price without market prices carrying no premium, missing market prices giving a partial average, a tariff starting mid-quarter, no published quarter within validity, and `quarter`/`premium_chf_per_kwh` in the tariff response |
| `invoices/test_tariff_overview.py::TariffOverviewDynamicTariffTests` | Unfetched tariff prints an unavailable row, fetched average with its footnote, floored feed-in minimum, statutory premium formula and quarter in all four languages, the partial premium footnote, premium without a reference price, percentage-tariff footnote and amount |
| `tariffs/test_dynamic_components.py` | Per-version aggregate composition, recursive v2 expansion, `dso` excludes electricity, `integrated` certain/possible split, plain/unknown types empty |
| `tariffs/test_vse_import.py` | Dynamic grid candidate is importable, no-URL and storage-refund blocks, the missing-product warning, version-aware aggregate warnings (preview names certain + possible-extra, apply upgrades to the probed version's exact list), `is_free` correctness, source get-or-create + probe + version-aware reuse after probing, real probe-point initialization with successful status/timestamps, unreachable-URL error, post-commit initial-backfill enqueueing only after a successful new-source tariff write, auto-detection of the probed API version (not hardcoded v1.0.5), and a new source's dropped-unit warnings reaching the apply result |
| `tariffs/test_dynamic_source_api.py` | Authenticated role access, global list and picker fields |
| `tariffs/test_dynamic_source_management_api.py` | Discovery (components carry the versioned expansion), served `aggregated_tariff_types` on the source list, probed creation/reuse (and the probe's dropped-unit warnings reaching the response and audit metadata), API-version validation, admin editing, scoped history, stats and inclusive BFE date limits, queue audit, permissions, guarded clear (label only, mistyped label refused), guarded delete (unused source removed with its points and audited, direct and quarterly reference links refused with 409 even during deletion, mistyped/absent label refused, owner refused, refused while the fetch lock is held), and capability re-checking (corrects a wrongly-detected `supports_range`, reports dropped units, admin-only, refused while the fetch lock is held, a fetch failure leaves identity untouched) |
| `tariffs/test_dynamic_source_link_api.py` | List, series and detail return identical percentage bases for historical and scheduled versions, including unavailable coverage and an empty grid base. Also covers linking through the ordinary tariff API, validation, version copying and billed-source evidence guards. |

CI runs the whole suite on both SQLite and PostgreSQL. The evidence/rollback
barrier tests run on PostgreSQL only: SQLite cannot verify row-lock behavior.

### 12.2 Fixtures

The [fixture catalogue](../../backend/tariffs/dynamic/testdata/README.md)
lists the Groupe E and BFE captures. Synthetic UTC feed-in days test all 96
quarter-hours with both repeated hourly rates and distinct signed prices.
The [feed-in premium spec](2026-11-feed-in-spot-premium.md) §5.2 documents
BKW's historical API and restrictions on redistributing its prices.

`zev/management/commands/seed_demo.py::_seed_dynamic_tariff` creates a local
screenshot fixture on **ZEV STWEG Sonnenhof**:

- Tariff `Netznutzung dynamisch` (`grid_fees`, `energy`, `grid`, no bands),
  valid from `quarter_start(end_date)`, open-ended. It is deleted and recreated
  before invoice generation, so it never overlaps a seeded invoice period and a
  demo session's extra versions or bands cannot break a re-seed.
- Source `https://dynamic-tariffs.openzev.invalid/v2/tariffs` (`v2_0_0`, `grid`,
  `demo-grid`), labelled `Demo – dynamische Netznutzung (synthetisch)`. Every
  seed sets `enabled=False` and `last_fetch_status=ok`; nothing is fetched or
  queued.
- Deterministic quarter-hourly prices, with morning/evening peaks and negative
  midday prices, cover Swiss civil days from the tariff start through
  `end_date + 1 day`, DST days included. They are written with `store_points`,
  so re-seeds keep existing points and extend coverage.
- Captures `07d`/`17b` in `frontend/screenshots/capture.spec.ts` fail early with
  a `seed_demo` hint when the fixture is missing.

Tests: `zev/test_seed_dynamic_tariff.py` and `zev/tests.py::SeedDemoEndToEndTests`.

### 12.3 Frontend

| Module | Coverage |
|---|---|
| `screenshots/dynamic-fetch-errors.spec.ts` | Translated source summary, list issue tooltip and source administration (German); legacy fallback with the “Technical details” disclosure, a language switch without refetching, desktop/400px screenshots and console checks |
| `tests/dynamic-sources.test.ts` | Source/energy-type helpers; discovery; paginated list; manual create; bounded history query; fetch queueing; typed clear request; typed source delete; the statutory premium's market-price and quarterly reference source filters; every API version named in every language (the aggregate expansion is served by the backend — see `test_dynamic_components.py`) |
| `tests/tariff-feed-in-premium-form.test.ts`, `tests/feed-in-pricing.test.ts` | Premium configuration and inheritance, capacity thresholds, rounding and settlement confirmation ([premium spec](2026-11-feed-in-spot-premium.md) §7.2) |
| `tests/dynamic-source-form-modal.test.ts` | Two-step rendering, version-only choices, absence of provider choices, and discovered component/product selection |
| `tests/vse-tariff-import.test.ts` (extended) | A dynamic candidate is selectable, offers no billing-mode choice, can be the pre-selected recommendation |
| `tests/tariff-form-mapping.test.ts` (extended) | `dynamic_source` round-trips through the form, is dropped when billing mode is not energy, defaults to blank. Premium mode sends both sources and the base role. Floor mode clears the quarterly reference |

Frontend `tests/import-warning-modals.test.ts` verifies that applied VSE
warnings stay under their created tariff and transfer warnings remain visible
until the result is closed. `tests/invoice-actions-hook.test.ts` covers
structured single/bulk generation refusals, including `quarterly_rmp_missing`,
`premium_settlement_required` and `premium_reading_resolution`.
The source wizard test covers required product entry for empty v2 endpoints.

## 13. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Operator drops history before we fetch it | High — the period becomes unbillable forever | Backfill on creation; 4-hourly schedule; prices retained as evidence (ADR 0018) |
| A gap bills as zero | High — silently wrong invoice | Engine refuses (§9); readiness flags the day first |
| Endpoint URL rots | Medium | Failures recorded per source in user-safe text; `--probe` before trusting |
| An aggregate component (`integrated`, `dso*`) billed beside a tariff for a type it contains | High — double charge | §3.3 documented; version-aware warning by name at both configuration points (preview names certain + possible-extra, pickers and apply result name the exact versioned expansion), not blocked |
| A billed dynamic tariff changes or disappears | High — provenance loss | Frozen invoice/source/window rows survive tariff changes; shared source locks serialize billing and maintenance |
| A wrongly-detected `supports_range` traps a source with no way back | Low — history stays unfetchable, not a correctness bug | §10.3's `recheck` re-probes the endpoint without touching identity or stored points |
| A response parsed as the wrong version | High — bills nothing or the wrong component | Shape detection plus explicit version validation (§4.5) |
| Shared source edited by one community affects others | Medium | Owners may create/reuse but only admins may edit; identity fields remain locked after creation |

## 14. Acceptance criteria

- [x] A VSE v1 response is parsed by unit, not by array position
- [x] Unbillable units are reported rather than silently ignored
- [x] Provider-neutral request capability discovery, verified against recorded fixtures
- [x] Component and product are explicit configuration, never an implicit default
- [x] Fetching is scheduled, chunked below the fetch cap, and reuses the SSRF guards
- [x] Empty 200 responses are successful; 404 needs explicit administrator opt-in; 410 fails
- [x] Coverage is computed on intervals, correct across both DST transitions
- [x] Billed prices remain protected independently of later tariff edits
- [x] V1.0.5 and v2.0.0 payloads are detected and parsed by their versioned contracts
- [x] The transfer archive carries the source link by natural key
- [x] The engine prices from the series and refuses an uncovered period
- [x] Readiness flags an uncovered day before generation is attempted
- [x] Printed documents (tariff overview, participation contract) show a dynamic tariff's fetched average rather than skipping it or printing zero
- [x] The importer creates dynamic tariffs instead of blocking them, and refuses (per-candidate) rather than creating a dead tariff when the named URL cannot be fetched
- [x] The UI shows that a tariff is dynamic, which source it uses, and when that source's last fetch failed
- [x] An owner can discover, create, and select a dynamic source in a two-step wizard
- [x] Linked tariffs expose bounded interval-price history, statistics, and explicit gaps
- [x] Admins can inspect every shared source and its fetch activity, queue refresh/backfill, safely clear unbilled points, delete a source once no tariff uses it, and re-check discovered capabilities without touching identity or stored points
- [x] Readiness flags an uncovered day for a dynamic tariff regardless of its `category`, matching the engine's own category-agnostic resolution
- [x] Choosing an aggregate component (`integrated`, v2's `dso`/`dso_complete`/`integrated_complete`) surfaces a warning naming what it already contains, at both the source wizard and the tariff form's picker
- [x] Deleting or repointing a tariff's `dynamic_source` is refused once that tariff has priced a non-cancelled invoice, mirroring the source-side clear/delete guard
