# Baseline Spec: ZEV Transfer Archive

- Spec ID: SPEC-2026-08-zev-transfer-archive
- Status: Approved
- Scope: Major
- Type: Feature
- Owners: splattner
- Created: 2026-08-05
- Target Release: post-#410
- Related Issues: PR #410
- Related ADRs: none
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

A community (ZEV) must be movable between openZEV instances as one self-contained
archive: its settings, participants, metering points and assignments, tariffs,
meter readings, and billing history. The previous tariff-only JSON transfer is
replaced — an export with only the Tariffs section selected does what it used to
do. An import always creates a **new** ZEV with new internal identifiers; it is a
copy, not an in-place restore (see `docs/user-guide/17-zev-transfer.md`).

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Backend | Archive format (manifest, JSON sections, readings CSVs), export builder, import runner, section dependency graph, manifest count verification, audit events, endpoint trio |
| Frontend | Export/import dialogs with section picker, transfer-sections query, structure-only export default |
| Docs | User guide chapter 17, this baseline spec |

### Out of scope

- SHA-256 per-member checksums in the manifest (decided: not needed — CRC32 is
  validated by the ZIP container itself).
- In-place restore; audit events / import logs do not travel.
- Account references (participant `user` link; formerly `Zev.owner`) and access grants
  (`ZevAccessGrant`, #761), teams, memberships and `Party.team` — never exported.
- Email/PDF templates from the admin console (instance-wide, not ZEV data).

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | `import-archive` (creates a ZEV — admin-only), `inspect-archive` |
| `zev_owner` | `transfer-sections`, `export` on owned ZEVs only (ZEV-scoped queryset) |
| Viewer | Export within scope. With evidence, omit invoices or the snapshot check returns 403. Document sections alone are unaffected |
| `participant` | nothing — neither endpoint is exposed to participants |

Backend: `ZevViewSet` in `backend/zev/views.py` has `permission_classes =
[IsAuthenticated, ZevManagementPermission]`. `export_archive` is a detail action
so `get_object()` scopes it via `ZevScopedQuerySetMixin` — an admin exports any
ZEV, an owner only their own. `import_archive_action` and
`inspect_archive_action` are POST actions, which `ZevManagementPermission`
restricts to admins — the same rule as `create()`. Frontend shows the transfer
UI under ProtectedRoute roles `admin` / `zev_owner` on `ZevSettingsPage.tsx`.

## 4. Data model

No new models or migrations for the archive itself (it reads and writes
existing models); the contract-snapshot work this release adds one column
(`Zev.contract_counter`, migration `zev/0017`) that is exported in the
transfer schema, and the `ContractIssue` snapshot table
(`invoices/`, migration `0010`) is intentionally **not** part of the
archive — issued PDFs travel with their ZEV via the schema, not as rows.
The archive reads and writes:
`zev.models.Zev`, `zev.models.Participant`, `zev.models.MeteringPoint`,
`zev.models.MeteringPointAssignment`, `tariffs.models.Tariff`,
`tariffs.models.TariffPeriod`, `invoices.models.Invoice`,
`invoices.models.InvoiceItem`, `metering.models.MeterReading`,
`metering.models.QuarantinedReading` (held observations, format 9+).

Relevant constraints the import must respect:

- `MeteringPoint.meter_id` is `unique=True` **instance-wide** — the most common
  rejection (importing a community back into the instance it came from).
- `MeterReading` has `UniqueConstraint(fields=["metering_point", "timestamp",
  "direction"])` and `energy_kwh = DecimalField(max_digits=12, decimal_places=4)`
  — both enforced at the DB level; the importer converts violations into
  per-row errors instead of letting them crash the batch.
- `Invoice` has `UniqueConstraint(fields=["zev", "invoice_number"])`; the
  imported ZEV's `invoice_counter` is pushed past the highest imported number.
- `Tariff.save()` runs `full_clean()` (overlap/series validation).

### Import logging

Meter readings imported through the archive are recorded via
`metering`'s import-log mechanism (same plumbing as the CSV importer): a
successful archive import with readings creates an import log entry, asserted by
`test_readings_are_recorded_as_an_import_log`.

## 5. API contracts

All under `ZevViewSet` (`/api/v1/zev/zevs/...`):

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `GET /api/v1/zev/zevs/transfer-sections/` | GET | any authenticated | `{"sections": [{"name": str, "requires": [str]}]}` — the section list and dependency graph, ordered as `SECTIONS`. Served so the rule lives in one place. |
| `GET /api/v1/zev/zevs/{pk}/export/?sections=zev,participants,...` | GET | Admin, manager or viewer | Builds the archive into a `SpooledTemporaryFile(max_size=8 MiB)`, returns it as `FileResponse` (`application/zip`, `as_attachment`, filename from `archive_filename(zev, today)` in `export.py`: `openzev-export-<community>-<date>.zip`). `sections` query param is a comma-separated list; absent = all sections. Errors (`ValueError` from `build_archive`) → 400 `{"detail": str}` with a FAILED audit event. |
| `POST /api/v1/zev/zevs/inspect-archive/` | POST multipart | admin | Reads the manifest only (`inspect_archive`); `ArchiveError`/`ValueError` → 400. Creates nothing. |
| `POST /api/v1/zev/zevs/import-archive/` | POST multipart | admin | Fields: `file` (required, else 400 `{"detail": "A ZIP archive is required."}`), `sections` (repeated form field, comma-separated values, or absent = all), `name` (optional override). On failure: 400 with `{"detail", "errors", "total_errors"}` (ImportFailed) or `{"detail"}` (ArchiveError/ValueError) plus a FAILED audit event. On success: 201 with `{"zev_id", "zev_name", "sections", "counts", "warnings"}` and a SUCCESS audit event. |

Normal archive warnings and actionable failures use frontend translations.
Responses retain English strings and add optional `{code, params}` metadata:
`diagnostic` on file-level failures, a `diagnostics` map of parallel nullable
arrays on entry errors, and `warning_diagnostics` on success. Corrupt ZIP members
and unreadable UTF-8/CSV files have distinct codes (`archive_corrupt` and
`archive_csv_invalid`). Unclassified detail is shown only after opening
“Technical details”. See the [import UI contract](2026-09-dynamic-tariffs.md#101-vse-importer).

All audit events via `_record_transfer_audit(request, **kwargs)`: a try/except
wrapper that logs `logger.exception` and never lets an audit failure fail the
operation (export audit fires before the streamed response, import audit after
commit — a failed audit must not cause a duplicate import on client retry).

## 6. Archive format (`backend/zev/transfer/schema.py`)

`FORMAT_VERSION = 23`. Read versions 1–20 and 23. Reject versions 21 and 22
before creating a ZEV. They belong to separate changes whose data this
reader cannot restore.

[Version 23](2026-12-supply-demand-local.md#8-deployment-and-recovery) adds
`operating_days` per point, `estimate_ref` on billable reading rows,
`supply_demand` tariffs and compact invoice JSON. Each invoice includes
Boolean `has_estimated_readings` and nullable `local_price_evidence`.
Order point windows by date and preserve microseconds in ISO timestamps.
Each item has an archive ID and Boolean
`is_supply_demand`. Remap item IDs within the invoice only and replay
schema 1 even without tariffs. Preserve tariff UUID snapshots. Older archives
default to empty windows, blank references, false markers and null evidence.
Approved estimates form one removable batch per reference. Merged autumn
slots travel with ordinary readings. Check compressed and expanded limits on export.
Write the invoice array to the ZIP in order using prefetch batches of 24.
Read the size-limited member as UTF-8 text, decoding one invoice at a time.
Retain pending credit applications for resolution after all invoices exist.
An invalid array terminator rolls back the import, including earlier invoices.

Version 20 adds two required members to the `readings` section, including when
the community has no grid data. The manifest counts `boundary_meters`,
`boundary_profiles` and `boundary_readings` separately. The existing
`readings` count still covers only ordinary meter readings. If there are grid
readings, the import picker shows both reading counts under **Meter readings**.

- `boundary_config.json` contains a `meters` array of objects with `meter_id` and
  boolean `released`, and a
  `profiles` array. Each profile references an imported internal point by its
  primary `meter_id` and supplies nullable inclusive `valid_from` and `valid_to`
  dates and a boolean `signed`. Signed series require a bidirectional point.
- `boundary_readings.csv` stores every revision in column order
  `meter_id,timestamp,import_kwh,export_kwh,quality,batch_id,filename,created_at,current`.
  The ID must occur in `meters`. Both timestamps include an offset. The first
  identifies the UTC quarter-hour start. `quality` is `W` or `E`, `batch_id` is
  the original UUID and `current` is `True` or `False`. At most one revision
  per instant may be current across all the ZEV's grid meters.

When settings are omitted, any nonzero grid count selects a physical ZEV.
An explicit vZEV may retain released meters with inactive history only.
Only meters with active readings may reserve an ID. A reserved ID colliding with another
reserved grid ID or an internal primary or secondary ID rolls back the import. Importing
versions through 19 or omitting `readings` creates no grid data or profiles.

Version 19 adds `bank_transactions.json`, the `bank_transactions` count and
`bank_transaction_id` on invoice payments. Older importers would discard
the links and allow the same credit to be spent again.

Require unique nonempty transaction IDs and 64-character lowercase hexadecimal
keys. Each `bank_file` payment must name a local CHF credit and allocate a
positive amount. Other payments and older archives cannot have a bank link.
Keep `created_at`, `has_transaction_id`, entry and detail pairs, `covered_entries`,
local references, opaque foreign exclusions and two-decimal shared and local
spending totals. Omit `purged_shares` because transfer assigns new UUIDs.
Check the local sum and [shared balances](2026-12-bank-reconciliation-camt054.md#9-personal-data-transfer-purge-and-backup)
under lock.

Version 18 adds `grid_price_cap_percent` to `TARIFF_FIELDS`. Older tariffs have no cap.

Version 17 adds `producer_share_percent`, `include_feed_in_add_ons` and
`local_zero_floor` to `TARIFF_FIELDS`.
Older tariffs default to null and false. Import applies the tariff model’s
[fixed-share rules](2026-12-fixed-share-local.md). Version 17 also carries the
nullable `is_local_sale` flag in `INVOICE_ITEM_FIELDS`. It stays null for
older invoice items.

Version 16 carries the ZEV’s `qr_creditor_number` and `scor_enabled`. It requires
`reference_type`, `payment_reference` and `payment_iban` on every invoice record.
A duplicate structured reference on the same account rejects the import.
Draft issuer IDs are remapped to the imported parties so that the approval
guard can identify the original creditor. Issued copies remain frozen.
The conflicting archive row carries the translated diagnostic code
`duplicate_payment_reference` under `__all__` with empty parameters.
When an archive omits the ZEV’s SCOR preference, the import leaves SCOR disabled.
Earlier invoice records without reference fields default to NON and empty
payment reference and account fields.

Version 15 adds the nullable `anonymized_at` timestamp to participant rows.
Older archives without it import as ordinary memberships. Older readers must
reject version 15 to avoid making a placeholder linkable to an account that
could then read retained documents. The original documents still travel in
their selected sections. Version 15 also preserves `Charge.billing_revision`
and nullable `InvoiceItem.charge_revision` UUIDs unchanged, independently of
remapped row IDs. A charge missing a selected bearer gets a fresh revision.
Older charges receive fresh UUIDs and older items remain unattributed.
Import times cannot establish charge settlement.

Version 14 adds the boolean `feed_in_settlement_confirmed` to `TARIFF_FIELDS`.
The declaration belongs to the transferred tariff version. Without it the model
defaults to false. Floor tariffs still import and clear any confirmation.
A premium tariff missing confirmation fails tariff validation, including one
from a legacy archive. Confirm the agreement in the source ZEV and export again.
To recover billing history separately, import participants and invoices without
tariffs. The destination must already have the BFE market-price source (§6).
`DynamicTariffTransferTests` covers invoice recovery with both evidence rows
even when market refresh is disabled, the format 13 ordinary tariff import and
premium refusal, the format 14 import with confirmed tariffs and no participant
markers, and the current format round trip.

Version 13 adds `feed_in_role` (`base` or `add_on`) to `TARIFF_FIELDS`; older
archives import every tariff as `base`. Tariff validation, including the
statutory-premium base-overlap guard, runs on import, so a premium tariff
overlapping another `base` feed-in tariff is rejected.
Version 12 carries `feed_in_pricing_mode` and the quarterly reference-price
source for statutory premium tariffs. Older archives default to `floor` with
no `rmp_source`. A premium tariff whose reference is not BFE's quarterly
publication fails tariff validation and is rejected.
Version 11 adds the `delivered_documents` section (the participant document
inbox, ADR 0045): see "Delivered documents" below. A version 10 archive lists no
such section and imports with an empty inbox.
Version 10 requires a `reading_impacts` array on each invoice (empty when none).
Entries preserve `evidence`, `created_at`, `resolved_at` and `resolution`, with
validated timestamps and consistent resolution state. Import/user links do not
travel; the restored evidence still identifies the original delivery or deletion.
Version 9 remains supported and defaults missing invoice correction state to
empty. Older importers reject version 10 rather than dropping review flags. Version 9
(SDAT-CH correction lifecycle) carries the full billable provenance and the
held observations: readings rows gain `source_delivery_id`, `business_reason`,
`condition`, `source_product`, `source_unit` and `source_meter_id`, and
`quarantine/<meter>-<hash>.csv` members (one per meter with held rows, same
columns) travel under the readings section, counted as `quarantined_readings`
(`SUBCOUNT_SECTIONS` maps it there). The bump is required because an older
importer would otherwise restore a version-9 archive as if it had no
correction state — a silent lossy restore; older code rejects version 9
outright via `check_format_version`. An archive older than 9 imports with
documented defaults for missing fields (no Creation, blank identity/quality
fields, zero held rows); existing Creation values are preserved. Meter aliases
(`secondary_meter_id` in `METERING_POINT_FIELDS`) and
`source_meter_id` (stored verbatim, never resolved) travel so aliases are
never rebound on import; metering-point creation runs the shared identity
validation, so colliding or malformed identities reject the whole import.
Version 9 requires the `quarantined_readings` count whenever the readings
section is declared (including zero), and all 14 CSV header columns in both
streams. Missing provenance columns are defaulted only for older formats.
Invoice-impact state for the correction workflow rides the documented
extension rule: additive optional columns or keys with defaults travel
without a version bump; anything an older importer would silently drop
needs one. Version 8
(SPEC-2026-10-variable-charges §6) adds the section `charges` (`SECTION_CHARGES`, requires
`participants`; `charges.json`, one entry per `Charge` with `CHARGE_FIELDS` and, for a charge borne by
selected participants, the archive ids of those participants), and the optional invoice field
`pass_through_chf`. An older archive imports without either. Version 7
(SPEC-2026-supplementary-energy-data §10) adds the **opt-in** section `supplementary_data`
(`SECTION_SUPPLEMENTARY`, requires `metering_points` and `participants`, listed in `OPT_IN_SECTIONS`:
an export that names no sections leaves it out, because it is a participant's own household
profile, shared with managers as statistics under that participant's consent and not as raw data).
It is two parts: `supplementary_sources.json` (one entry per energy data source,
`{"id", "meter_id", "participant_id", <SUPPLEMENTARY_SOURCE_FIELDS>}`, `SUPPLEMENTARY_SOURCE_FIELDS =
(provider, label, external_id, consented_at, covers_from, synced_through)`) and
`supplementary_readings/<meter>-<hash>.csv` (one file per source, even when empty, columns
`SUPPLEMENTARY_READING_CSV_COLUMNS = (meter_id, timestamp, consumption_kwh, production_kwh,
import_kwh, export_kwh)`). Nothing that holds a secret or describes a live connection travels: no
credential, push token or its hash, no `enabled`, `status`, `last_*`, `reconciliation` or
`created_by`. The manifest counts `supplementary_data` (sources) and `supplementary_readings`
(`SUBCOUNT_SECTIONS` maps the latter to the section). An import recreates each source **disconnected**
(`enabled = False`, so `status = disabled`; no key, no token), validates every entry and row (known
meter and participant, flagged meter, provider and id rules from the model, non-negative values,
15-minute alignment, no duplicates), rolls the whole import back on one error, and adds a warning
to the summary that the participants have to connect again. The importing account is not asked to
consent for anyone: reconnecting is the participant's act. Version 6
(#890, SPEC-2026-10-buildings-and-sites §8) carries the ZEV's buildings in the `metering_points`
section: `buildings.json` (`{"id", <BUILDING_FIELDS>}`, `BUILDING_FIELDS = (name, address_line1,
address_line2, postal_code, city, egid, notes)`), each metering-point entry names its building by
archive `building_id`, and each party-role entry carries `building_id` (null without one). The
manifest counts `buildings` (`SUBCOUNT_SECTIONS` maps it to `metering_points`). Buildings are
imported right after the ZEV, before the participants, so landowner roles resolve theirs; a role
whose building is not in the import has none. An archive older than 6, or one whose metering
points are imported without buildings, gets the participant-address rule of the data migration
(`zev.buildings.assign_buildings_from_participants`); an import without the metering-points
section ends with `ensure_initial_building`. Version 5
(#761, SPEC-2026-10-zev-parties §9) carries the ZEV's parties and their dated
roles inside the `participants` section: `parties.json` (`{"id", <PARTY_FIELDS>}`,
every party of the ZEV, also those that are not participants) and
`party_roles.json` (`{"party_id", <PARTY_ROLE_FIELDS>}`), and each participant
names its party by archive `party_id` instead of carrying its name, contact and
address. `PARTY_FIELDS = (kind, title, first_name, last_name, organisation_name,
name_addition, email, phone, address_line1, address_line2, postal_code, city,
notes)`; `PARTY_ROLE_FIELDS = (role, valid_from, valid_to)`; `PARTICIPANT_FIELDS =
(anonymized_at, valid_from, valid_to, notes, allocation_weight)`. Importing versions 1–4 reads
`LEGACY_PARTICIPANT_FIELDS` (the party fields flat on each participant, `kind`,
`organisation_name`, `name_addition` optional) and gives every participant a
party of its own and no roles. The manifest counts `parties` and `party_roles`
alongside `participants`; `SUBCOUNT_SECTIONS` maps them (and `assignments`) to
the section they belong to for `_verify_manifest_counts`. Version 4
(SPEC-2026-percentage-tariff-bands §5.6) moves the percentage of a
`percentage_of_energy` tariff off the tariff itself and onto its periods:
`TARIFF_FIELDS` drops `percentage`, `TARIFF_PERIOD_FIELDS` gains it. Importing
an archive older than version 4, `_import_tariffs` reads the legacy top-level
`percentage` straight from the raw JSON (`_pick` only ever reads the
listed field names, so this one field is a deliberate exception) and creates
one flat `TariffPeriod` band from it; any periods the older archive carried
alongside a percentage tariff are dropped with a warning, because they were
never billed under that mode. Version 3 adds the opt-in `invoice_pdfs`
section (issued invoice documents — see below). Version 2 adds `enabled` and
the explicit `empty_on_not_found` setting to source descriptors, plus frozen
invoice-to-source evidence. The earlier provider-neutral fields
(`api_version`, `request_mode`, `query_tariff_type`, `supports_range`)
already existed in version 1. Older importers must reject a newer version
rather than lose configuration, provenance or documents.
The current importer continues to accept version 1 static archives and legacy
adapter-based dynamic descriptors. A version this instance does not read is
refused outright (`ArchiveError`, a `ValueError` subclass).

Sections (order = write and import order, a correctness constraint):

```python
SECTIONS = ("zev", "participants", "metering_points", "tariffs", "charges", "readings", "invoices", "invoice_pdfs", "delivered_documents")  # plus opt-in supplementary_data
SECTION_DEPENDENCIES = {
    "zev": (),
    "participants": (),
    "metering_points": ("participants",),   # assignments point at participants
    "tariffs": (),
    "charges": ("participants",),           # a charge may name its bearers
    "readings": ("metering_points",),
    "invoices": ("participants",),          # deliberately NOT tariffs
    "invoice_pdfs": ("invoices",),          # a PDF means nothing without its invoice
    "delivered_documents": ("participants",),  # addressed to a participant; NOT invoices
}
```

File layout:

```
openzev-export-<community>-<date>.zip
  manifest.json          format_version, exported_at, instance_name, sections, counts
  zev.json               {"id", <ZEV_FIELDS>}  (a single object, not a list)
  parties.json           [{"id", <PARTY_FIELDS>}]                    (format 5)
  party_roles.json       [{"party_id", "building_id", <PARTY_ROLE_FIELDS>}] (format 5; building_id from 6)
  participants.json      [{"id", "party_id", <PARTICIPANT_FIELDS>}]  (format 1–4: {"id", <LEGACY_PARTICIPANT_FIELDS>})
  buildings.json         [{"id", <BUILDING_FIELDS>}]                   (format 6)
  metering_points.json   [{"id", "building_id" (format 6), <METERING_POINT_FIELDS>,
                           "assignments": [{"id", "participant_id", <ASSIGNMENT_FIELDS>}]}]
  tariffs.json           [{"id", <TARIFF_FIELDS>,
                           "dynamic_source": {<DYNAMIC_SOURCE_FIELDS>} | null,
                           "rmp_source": {<DYNAMIC_SOURCE_FIELDS>} | null (format 12),
                           "periods": [{"id", <TARIFF_PERIOD_FIELDS>}]}]
  invoices.json          [{"id", "participant_id", <INVOICE_FIELDS>,
                           "items": [{"id", <INVOICE_ITEM_FIELDS>}],
                           "payments": [{"bank_transaction_id" (format 19), <PAYMENT_FIELDS>}],
                           "credits": [{<CREDIT_FIELDS>}],
                           "dynamic_evidence": [{"dynamic_source": {<DYNAMIC_SOURCE_FIELDS>},
                             "tariff_id_snapshot", "evidence_from", "evidence_to"}]}]
  bank_transactions.json {"transactions": [{"id", <BANK_TRANSACTION_FIELDS>}],
                          "itemised_entries": [[entry_key, detail_key], ...],
                          "covered_entries": [entry_key, ...],
                          "references": [[dedupe_key, reference], ...]}   (format 19, with invoices)
  readings/<meter>.csv   one file per meter
  quarantine/<meter>.csv   one file per meter with held observations (format 9+)
  boundary_config.json      grid meter IDs and internal point profiles (format 20+)
  boundary_readings.csv    grid register pairs and their revision history (format 20+)
  invoices/pdf/<invoice_number>.pdf   one file per invoice that has a rendered PDF
  invoices/pdf/credit-<credit_number>-<hash>.pdf   one per credit note that has one
  delivered_documents.json     [{"id", "participant_id", "invoice_number", "superseded_by_id", <DELIVERED_DOCUMENT_FIELDS>}]  (format 11)
  delivered_documents/<id>.pdf one file per delivered document, named by its archive id
```

Field lists (`ZEV_FIELDS`, `PARTY_FIELDS`, `PARTY_ROLE_FIELDS`, `PARTICIPANT_FIELDS`, `METERING_POINT_FIELDS`,
`ASSIGNMENT_FIELDS`, `TARIFF_FIELDS`, `TARIFF_PERIOD_FIELDS`, `INVOICE_FIELDS`,
`INVOICE_ITEM_FIELDS`, `PAYMENT_FIELDS`, `CREDIT_FIELDS`, `DYNAMIC_SOURCE_FIELDS`) are hand-written in `schema.py` — a file format with a
version, not a mirror of the serializers. `user` (Participant) is absent by
design (as `Zev.owner` was, before #761 removed it); imported participants arrive unlinked. `disabled_at`/
`disabled_by`/`disabled_reason` (Zev) are absent for the same reason plus one
more: `disabled_by` is an account reference, and an import always creates a
new, active ZEV, so disabled state has nothing to carry across to. `pdf_file`/
`pdf_status` are absent from `INVOICE_FIELDS` regardless of format version —
the document travels, when it does, through the separate `invoice_pdfs`
section as raw bytes keyed by `invoice_number`, not as fields on the JSON
record (see below). `INVOICE_FIELDS` carries the invoice's `issuer` /
`recipient` copy (#761, SPEC invoice-lifecycle §3.1a) as JSON objects; they are
optional on import, so an archive written before they existed still imports
(the copy is built at the next render) and needs no format-version bump.
`INVOICE_FIELDS` also carries `total_local_sold_kwh`, `local_sale_chf` and the nullable
`local_sale_feed_in_chf` (the annual report's producer uplift, `2026-09-annual-zev-report.md`):
additive, with model defaults, so an older archive imports with zero sales and an unknown
benchmark, and no format-version bump is needed.
Export invoices in ascending `period_start, created_at, id` order. Import assigns
fresh creation timestamps in file order, so a prefix change must not reorder
a replacement and its cancelled original. For archives written in invoice-number
order, the [period overview and PDF ZIP](2026-03-invoice-lifecycle-and-communication.md#55-period-overview)
use the live replacement first, then approval times for issued cancellations.

`INVOICE_FIELDS` carries the printed `invoice_date`, optional with no format-version bump: an older
archive gets `due_date` − `payment_term_days`, or the import day without a due date.
`INVOICE_FIELDS` carries `approved_at`, and each invoice nests its `payments`
(`PAYMENT_FIELDS = ("amount_chf", "paid_on", "note", "source")`; `created_by` is an
account and does not travel) — #388, SPEC payments-and-credits. Both are optional,
with no format-version bump: an archive without `approved_at` imports an
approved/sent/paid invoice, or one with `sent_at`, with `approved_at = sent_at` or
the import time (`_import_invoices`), and an archive without `payments` gives a
paid invoice with a non-zero total one `backfill` payment of `total_chf`, dated by
`sent_at` or else the period end (`_import_payments`) — the same rule as migration
`invoices/0023`.
Each invoice also nests its `credits` (#388 phase 2; `CREDIT_FIELDS = credit_number, kind, reason,
amount_chf, vat_mode, vat_rate, vat_chf, embedded_vat_chf, rounding_chf, issuer, recipient, created_at`; the
participant and source invoice are the enclosing invoice's, `created_by` does not travel), and
`ZEV_FIELDS` carries `credit_note_prefix`, `credit_note_counter` and `invoice_rounding`, and `INVOICE_FIELDS` carries `rounding_chf` and `due_rounding_chf` (5-Rappen rounding). All optional with no
format-version bump: an older archive has no credits and keeps the defaults. The importer
(`_import_credits`) recreates the credits with `pdf_status = none` and pushes `credit_note_counter`
past the highest imported credit number; the counts gain a `credits` sub-count of the invoices
section. A credit's PDF bytes go into the `invoice_pdfs` section under
`credit_pdf_member_name(credit_number)` (`invoices/pdf/credit-…pdf`) and are restored by
`_import_invoice_pdfs`. Transfer does not preserve local render names or
delivery audit receipts. The [participant ZIP](2026-12-participant-data-export.md)
withholds imported originals because source access tokens do not travel.

`READING_CSV_COLUMNS = ("meter_id", "timestamp",
"energy_kwh", "direction", "resolution", "import_source",
"source_creation", "source_document_id", "source_delivery_id",
"business_reason", "condition", "source_product", "source_unit",
"source_meter_id")` — the same layout the
normal CSV metering import reads, plus `resolution`/`import_source` so nothing is
lost in a round trip, plus the SDAT-CH replace provenance (format 9) so a
transferred ZEV keeps its freshness guards and a restored VNB delivery
selects exactly as it would have before the transfer. `QUARANTINE_CSV_COLUMNS`
is the same layout for `quarantine/` members. Rows from older archives omit
the trailing provenance columns and import with documented defaults.
Archive values already represent interval kWh. Restore them directly with
their stored resolution, including `30min`, without a wizard confirmation
or any power conversion.

`METERING_POINT_FIELDS` includes `has_behind_meter_generation`
(SPEC-2026-behind-the-meter-generation §5.7), an additive boolean field with
a model default of `False`: `_pick` (`importer.py`) omits a key whose raw
value is absent or JSON `null`, so `MeteringPoint(...)` falls back to the
model default and an archive written before this field existed still imports
every point as `False`. No format-version bump — the same "additive field
with a default" treatment as every other schema addition documented here.

**Invoice PDFs (`invoice_pdfs`, format version 3+).** Opt-in and dependent on
`invoices`: without a rendered document an invoice contributes no member (the
same "absence means absence" rule readings expresses with a header-only CSV —
a PDF has no header to write instead). The frontend export dialog excludes it
from the structure-only default selection alongside `readings` and `invoices`
— it is the bulk of a zip in bytes even when small in row count. On import,
each PDF is attached to its invoice with a targeted `pdf_file`/`pdf_status
= ready` update (the same narrow write `pdf.save_invoice_pdf` uses), not a
full `invoice.save()`. Importing an archive without this section leaves an
imported invoice reporting "not generated", same as version ≤2 always did — a
regenerated PDF uses today's template, which is why retaining the original
bytes needed its own section rather than letting the next render stand in.

**Delivered documents (`delivered_documents`, format version 11+).** The
participant inbox travels with its ZEV, depending on `participants` only.
`DELIVERED_DOCUMENT_FIELDS` are `kind`, `title`, `document_number`,
`period_start`, `period_end`, `file_name`, `content_type`, `sha256`,
`delivered_at`, `superseded_at` and `withdrawn_at`; a record also carries its
`id`, its `participant_id` (`null` when the participant was removed),
`invoice_number` and `superseded_by_id`. Every document travels, superseded and
withdrawn ones included, and arrives as it was: delivery time, supersession
and withdrawal are kept, nothing is audited, and `delivered_by`, `withdrawn_by`
and `batch_id` never travel (no account reference leaves the instance). The
bytes are `delivered_documents/<id>.pdf`, named by the document's own UUID, so
there is nothing to sanitise (`delivered_document_member_name()` in
`export.py`; the importer recomputes it from the record's `id`). A contract
held by reference to its `ContractIssue` is exported with the issued bytes and
arrives holding its own file, because `ContractIssue` is not in the archive
(`inbox_document_has_one_body` allows a document with no issue to carry a
file). Import (`_import_delivered_documents`, after the invoices and their
PDFs) rejects a record whose bytes are missing, are not `%PDF-`, or do not match
`sha256`; whose kind is unknown; or whose participant was not imported. It
links `invoice_number` to the imported invoice when the invoices section also
travels and leaves the link empty otherwise (the document holds its own
bytes). It always stores `application/pdf`, never the archive's content type,
and restores `superseded_by` in a second pass. The files are written outside
the transaction, so `import_archive` removes every file it wrote when the
import rolls back. The frontend export dialog treats it as a data section,
unticked in the structure-only default.

**PDF member names**: `invoices/pdf/<sanitised>-<digest>.pdf`, built by
`pdf_member_name()` with the exact same construction as reading member names
below (`invoice_number` in place of `meter_id`) and for the same reason —
legacy invoice prefixes can contain arbitrary characters, so two distinct
numbers can sanitise to the same string, and a binary PDF (unlike a reading CSV's self-describing rows)
has no internal field the importer could use to notice a collision. The
importer recomputes the member name from each imported invoice's own
`invoice_number` rather than reading a mapping from the manifest —
deterministic on both sides, so nothing needs to be stored twice.

Both the tariff's `dynamic_source` and its quarterly `rmp_source` match on
`(url, api_version, tariff_type, tariff_name)`. A premium tariff uses the
destination's existing, enabled BFE day-ahead source
([premium spec §7.1](2026-11-feed-in-spot-premium.md)). A disabled source
still supports invoice-only restoration. Until the official importer is
available, restoring an archive cannot create that source.
Existing sources retain their settings; descriptor mismatches are logged and
returned as nonfatal `warnings: string[]`. Disabled or failing reused sources
also produce warnings. The frontend keeps these visible in the import result
until it is closed, then navigates to the imported ZEV. Schema parity tests
cover source identity and operational settings; fetch status, extents and
recovery are intentionally excluded. V2 descriptors require a nonblank product.
An imported disabled source queues no backfill. Each newly created enabled
source queues an SSRF-guarded fetch after commit, so restoring an archive can
contact its operator URLs. Reused sources do not queue a duplicate backfill. Invoice evidence is validated
and stored with source-row locks, even when tariffs were not selected. Evidence
bounds are offset-bearing timestamps and the tariff UUID is a value snapshot,
not a foreign key to a tariff on the new instance. Legacy invoices without the
field infer evidence once from imported tariffs when available. An explicit
`dynamic_evidence: []` means no evidence and is not treated as an omitted field;
each nonempty entry requires a nested `dynamic_source` descriptor. Inference
uses current tariff overlap conservatively, including tariffs with no priced
quantity; previously removed links cannot be reconstructed. Price points
and recovery cursors still do not travel; a database backup is required to
retain the original fetched series, regardless of invoice totals/provenance.

**Reading member names**: `readings/<sanitised>-<digest>.csv` where `<sanitised>`
is the meter id with anything outside `[A-Za-z0-9_.-]` replaced by `_`, and
`<digest>` is `sha1(meter_id)[:8]`. The digest is what makes two meter ids that
sanitise to the same name (e.g. `A/B` and `A_B`) still get separate members — a
collision would otherwise silently merge one meter's readings into the other's
file (ZIP resolves duplicate member names to the last writer).

**Counts and verification**: the manifest's `counts` carry, per section, the
number of entries written (for readings: rows across all CSVs; for
`metering_points`: the point count *and* `assignments`). `counts` is
**required**: `read_manifest` rejects an archive without it, with a value that
is not a non-negative integer, or that fails to record a count for every declared
section except `zev` (the settings section is a single object and carries no
count). `source_zev` must also be an object when present. On import,
`_verify_manifest_counts` compares each imported section's produced count
against the manifest; a mismatch is a hard rejection (the archive is corrupt or
inconsistent), except that a section that already has per-entry errors is not
re-checked — the errors speak for themselves.

## 7. Export behavior (`backend/zev/transfer/export.py`)

`build_archive(zev, sections, fileobj, *, instance_name="")`:

1. `normalise_sections(sections)` + `check_dependencies(sections)` — an
   incomplete selection fails before writing (raised as `ValueError`).
2. Wraps `_write_archive` in `transaction.atomic(durable=True)`, and — when
   `connection.vendor == "postgresql"` — first executes
   `SET TRANSACTION ISOLATION LEVEL REPEATABLE READ` inside that transaction.
   Why: sections are read at different moments (readings can stream for
   minutes); READ COMMITTED (what `atomic()` alone buys on PostgreSQL) would
   let a concurrent edit leave an archive that never existed as a state, with
   manifest counts disagreeing with the CSVs. `durable=True` makes the block
   the outermost transaction: called inside an existing transaction it fails
   loudly with a `RuntimeError` instead of degrading to a savepoint where
   `SET TRANSACTION ISOLATION LEVEL` would raise Postgres 25001. The `vendor`
   guard keeps the SQLite test suite green (SQLite transactions are already
   serialised). The export endpoint also holds everything in
   `SpooledTemporaryFile(8 MiB)` so structure-only exports never touch the
   disk.
3. Writes members in `SECTIONS` order, manifest last (its counts are the ones
   actually produced; ZIP central directories are order-independent).
4. `_export_tariffs` uses `Prefetch("periods", queryset=TariffPeriod.objects
   .order_by("period_type", "id"))` — a plain `prefetch_related("periods")` is
   defeated by the per-tariff `order_by` in the loop, so the Prefetch pins the
   ordering and avoids one query per tariff (N+1).

Reading export streams `queryset.iterator()` in `_write_readings`, chunked rows
of `READING_CSV_COLUMNS`, one member per meter (header-only file when a meter
has no readings).

`_write_invoice_pdfs` (invoices with a non-empty `pdf_file`, ordered by
`invoice_number`) reads each stored file and writes its bytes to
`pdf_member_name(invoice.invoice_number)`, one at a time — individually small
compared to a reading CSV, so no chunked/streaming treatment is needed the
way readings require.

## 8. Import behavior (`backend/zev/transfer/importer.py`)

- `open_archive` → `read_manifest` (member read through `_read_member`, which
  turns `BadZipFile`/CRC failures into `ArchiveError` instead of a 500), then
  `check_format_version`, then per-section `_load_json`.
- The whole import runs in one transaction — nothing is created unless
  everything validates. Failures are collected in a `_Collector` (the first
  `MAX_REPORTED_ERRORS = 50` — shared with the metering importer via
  `metering/importers/limits.py` — stored, the true total counted alongside) and
  raised as `ImportFailed(errors, total_errors=...)`; the response lists every
  problem by section, entry and reason.
- `_preflight_meter_ids` rejects meter ids already on the instance, by name,
  before any creation.
- `read_manifest` validates the manifest structure up front: `counts` (dict of
  non-negative integers covering every declared section except `zev`) and
  `source_zev` (object when present) are each type-checked, so a malformed
  value is a readable `ArchiveError` (400), never an unhandled `AttributeError`
  (500).
- A non-object entry inside a point's `assignments` (e.g. `[null]` or a string)
  raises `ArchiveError` rather than crashing on `raw.get(...)`.
- A participant whose `valid_to` precedes `valid_from` fails model validation.
  The importer reports the `valid_to` error under `participants` and rolls back the import.
- Duplicate participant source ids are rejected (reported per entry) instead of
  silently rewiring every assignment and invoice to the last match.
- For a [flat/timed overlap](2026-03-tariffs-and-billing-engine.md#32c-tariffs-with-more-than-two-bands),
  the importer names the tariff, reports the shared months on `period_type`,
  and rolls back the import. Correct the source tariff and export the ZEV again.
- Format 5 (`_import_parties`, `_import_party_roles`, before the participants):
  a party without an `id` or with a duplicate one is rejected; each party is
  `full_clean()`ed; a role or participant naming an unknown `party_id` →
  `{"party_id": ["Unknown party."]}`; issuer and representative windows that
  share a day → `{"valid_from": ["Overlaps another holder of this role."]}` (the
  database only guards open-ended rows); a second open landowner row for one
  party and building (the `one_open_role_per_party_building` / `_without_building` constraints) →
  "The party already holds this role." All reported under the `participants` section.
- Duplicate invoice numbers — invisible to `full_clean(exclude=["zev", ...])`
  because the `(zev, invoice_number)` constraint spans the excluded `zev` — are
  caught at `save()` as an `IntegrityError` and reported per entry.
- Readings (`_import_readings`, batches of `READING_BATCH_SIZE = 2000` via
  `_bulk_create_readings`): duplicate rows — including duplicates spanning two
  CSV members — are rejected by name; a bad `direction`/`resolution`/`source`
  names the row and line; energy values beyond the column width
  (`MAX_ENERGY_KWH = Decimal("99999999.9999")`; rounding to 4 dp must stay
  within `max_digits=12`) are rejected per row rather than crashing the batch;
  unreadable members (`BadZipFile`, `UnicodeDecodeError`, `csv.Error` — e.g. a
  corrupt CRC or binary garbage) are reported as one "Unreadable readings file"
  error instead of a 500; a batch the database itself rejects (a future
  constraint, a value overflowing a column) is reported with a generic
  sentence — "The database rejected a batch of readings; the batch was
  skipped" — and the server logs the exception class. The raw database
  error stays private. Provenance columns missing from older archives default to no
  Creation and blank fields.
- Held observations (`_import_quarantine`, format 9+, same batch size and
  error reporting under the readings section): `quarantine/*.csv` members
  become `QuarantinedReading` rows on the same imported points with the same
  batch id; `source_meter_id` is stored verbatim and never resolved, so an
  alias can never rebind a row to another point. Metering-point creation runs
  the shared meter-identity validation, so colliding or malformed identities
  reject the whole import with nothing created.
- Both streams share the CSV writer, row builder and batched insert path.
  Provenance strings exceeding their model field lengths reject the archive
  with a field error; they are never silently truncated. Invalid Creation
  timestamps reject it too. Version 9 enforces the complete CSV header and
  quarantine manifest count before accepting the restored state.
- `_import_invoices` returns the highest numeric tail (`_trailing_number`) of
  imported invoice numbers; the ZEV counter is set past it.
- `_import_invoice_pdfs` runs as a second pass after `_import_invoices`, once
  every invoice row (and its now-known `invoice_number`) is committed — a PDF
  has no field of its own to validate against, so it is simply looked up by
  `pdf_member_name(invoice.invoice_number)` and attached, or skipped if that
  member is absent. An invoice that failed validation in the first pass is
  absent from this query entirely, so it is silently skipped here rather than
  double-reported. `_verify_manifest_counts` still catches a member the
  manifest declared but the archive does not actually contain (§6).
- The importing account becomes the new ZEV's manager (`zev.access.grant_manager`:
  an active `manager` grant); the ZEV has no owner field since #761 phase 2.
  Its parties and roles come from a format-5 archive; a format 1–4 archive gives
  each participant a party and sets no issuer, so its documents carry the ZEV's
  name until one is assigned.
  `name_override` renames it.

## 9. Frontend

The Export panel names the selected community. Audit and Export are sibling
tabs; tab switches retain the shared draft and Save bar.
Action emphasis follows the workflow-link guidance in
`2026-04-frontend-management-page-design.md`.
Admins, managers and viewers can read/export, including disabled communities. Viewers exporting
personal data is deliberate (a read-only role such as a trustee keeps a copy; every export is audited),
and the export dialog warns about the personal data before the download (decided in #1229).
The tab's first card is headed "Transfer archive" (the action is not repeated as a heading) and
says that an administrator imports an archive in the platform ZEV list, with a link for admins
(`/admin/zevs`; import is admin-only). The second card deactivates the ZEV with a quiet
(`button-secondary button-destructive`) action; its text and the confirmation are one composed
sentence — what happens, who can reactivate (only an admin; the admin's own wording says they can),
and the advice to download an archive first.
The route/history policy is described in `2026-03-community-and-access.md` §9.2.

### `frontend/src/features/zev/ZevExportModal.tsx`

- The settings page keeps the dialog mounted. Opening it from
  `/zev-settings/export` resets `selected` to `INITIAL_SELECTION` and enables
  `queryKeys.zev.transferSections()`. Without query data, `TransferSectionPicker`
  uses `DEFAULT_SECTIONS`, even after a failed request. Loading the server list
  preserves the selection.
- To keep archives small, only `zev`, `participants`, `metering_points`,
  `tariffs` and `charges` start selected. The user opts into `readings`,
  `supplementary_data`, `invoices`, `invoice_pdfs` and `delivered_documents`.
- `toggleSection` adds prerequisites and removes dependents. Selecting
  `supplementary_data` shows `zevTransfer.supplementaryNote`. Clearing either
  `metering_points` or `participants` clears and disables `supplementary_data`.
- `exportZevArchive(zevId, selected)` → blob download
  `t('zevTransfer.exportSuccess')` toast; 400 bodies arrive as blobs and are
  read with `readBlobError`.

### `frontend/src/features/zev/ZevImportModal.tsx`

- Opened from `/admin/zevs` (Platform → Overview → ZEVs).
- When inspection or import is [rate limited](2026-12-api-error-codes.md),
  the dialog shows a localized retry message with the delay when available.
  A 413 asks for a smaller file. Connection and server failures show a request
  failure even when inspection could not read the archive.
- Uploads the zip, calls `inspect-archive` first, shows per-section row counts
  and a name field, then submits `import-archive` with the chosen sections;
  per-entry errors are listed from the response body. Section, entry label and error
  text headings sort the shown errors; original entry positions remain visible.

### Types and API client

- No `frontend/src/types/api.ts` changes: the transfer endpoints consume
  `FormData` and return shapes typed inside the modal files / `zevTransfer.ts`.
- `frontend/src/lib/api/zevTransfer.ts`: `fetchTransferSections`,
  `exportZevArchive`, `inspectArchive`, `importZevArchive`.

## 10. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Large exports hold the request open / use memory | Medium | `SpooledTemporaryFile(8 MiB)` spills to disk; builder streams readings; offloading to a task + artefact URL is a documented future option |
| Concurrent edits during a long export | Medium | Repeatable-read transaction on PostgreSQL; manifest counts written last and verified on import |
| A long repeatable-read snapshot pins a connection and delays vacuum cleanup at the 2M-row scale | Low | Export is admin-triggered and bounded by the request; moving it to a Celery task with an artefact URL is the documented future option |
| Corrupt/foreign archives cause 500s | Medium | `_read_member` maps ZIP/CRC failures to `ArchiveError`; per-member and per-row handling in readings; manifest count verification rejects inconsistent archives |
| N+1 tariff-period queries on export | Low | `Prefetch` pins ordering, one query |
| Format drift vs models | Medium | `SchemaParityTests` equality test with maintained `FIELDS_EXCLUDED_FROM_ARCHIVE` set |

## 11. Test plan

### Backend — `backend/zev/test_transfer_boundary.py`

`BoundaryTransferTests` covers round trips with a meter change, profile links,
section selection, versions 17 and 19, bank payments with grid evidence in version 20, missing counts, invalid rows,
overlapping current readings, alias conflicts, release flags and reversed service dates.
The fixed-share transfer test verifies the tariff cap with formats 18, 19 and 20.

### Backend — `backend/zev/test_transfer.py`

**`SectionDependencyTests`**: readings require metering points, assignments
require participants, complete selections have no gaps, export refuses
incomplete selections, and export refuses to run inside an outer transaction
(the `durable=True` guard).

**`ArchiveShapeTests`**: manifest + one CSV per meter; manifest keeps source
ids; no account reference travels; one-section exports leave the others out; a
meter id with a path separator cannot escape `readings/`
(`test_a_meter_id_with_a_path_separator_cannot_escape_the_readings_folder`);
collision-safe member names (`test_two_meter_ids_that_sanitise_to_one_name_
still_get_separate_members`); `metering_points.json` carries
`has_behind_meter_generation` per point
(`test_export_contains_the_behind_meter_generation_field`).

**`RoundTripTests`**: every section arrives; assignments follow the right
participant; participants arrive unlinked; readings keep resolution and values;
tariff periods round-trip; invoice items travel (PDFs only when `invoice_pdfs`
is explicitly selected — see `test_transfer_invoice_pdfs.py`); payments and
`approved_at` round-trip (`test_payments_and_approval_round_trip`) and an archive
from before them settles its paid invoices
(`test_an_archive_from_before_payments_settles_its_paid_invoices`); an archive without
`invoice_date` counts back from the due date
(`test_an_archive_without_invoice_dates_counts_back_from_the_due_date`); the counter is
pushed past imported numbering; readings are recorded as an import log;
importing twice collides on meter ids; a structure-only archive can be imported
twice; a subset can be imported from a full archive;
`has_behind_meter_generation` round-trips true/false per point
(`test_behind_meter_generation_round_trips_and_defaults_false_when_absent`)
and imports `False` when the archive predates the field
(`test_metering_points_json_without_the_field_imports_as_false`); a name override renames the
imported ZEV; a structure-only archive still names the ZEV.

**`ProvenanceQuarantineTransferTests`** (format version 9,
`backend/zev/test_transfer.py`): the export carries format 10 with a
`quarantined_readings` manifest count and one `quarantine/` member per meter
with held rows; a round trip preserves every billable provenance field
(delivery identity, quality, product/unit, observed meter identity and
estimated condition), the meter alias and every held row with its own
provenance; a quarantine row naming another live meter is stored verbatim,
never rebound.
Missing v9 quarantine counts or provenance headers, malformed Creation
timestamps, and oversized delivery/meter identities in either stream are
rejected with nothing created.

**`SelectionParityTransferTests`**: the same stale/new/equal-Creation
deliveries run before the export and after the restore select identically
(replay → unchanged/duplicates, newer replace → accepted/overwritten,
equal-Creation conflict → rejected with both document identities, stale →
skipped, held update → held/quarantine_overwritten), with freshness
separation intact (a newer held row survives an older billable replace).

**`LegacyArchiveTransferTests`**: a format-9 export rewritten as format 7
(stripped provenance columns, dropped quarantine members) still imports —
billable rows keep their values and Creation, new fields default to blank,
zero held rows; an archive claiming an unknown version is rejected with
nothing created. `ChargeArchiveTests.test_format_8_charges_and_readings_import_without_sdat_state`
checks that version-8 charges and their participant selection still import alongside
legacy readings without quarantine counts or SDAT provenance columns.

**`UnsafeArchiveTransferTests`**: a malformed reading timestamp, a
colliding secondary alias inside the archive, and an alias taken by another
live community each reject the whole import with nothing created.

**Dynamic source compatibility**: current version-2 exports retain the
provider-neutral source descriptor; version-1 static archives remain importable,
and a version-1 legacy adapter descriptor is translated into the current source
capabilities.

**`RejectedArchiveTests`**: non-zip refused; missing manifest refused;
unknown format version fails loudly; manifest promising a missing file refused;
absent sections cannot be selected; colliding meter id reported by name; nothing
created when any entry fails, including a flat band sharing a month with a timed
band in a structure-only archive; every bad entry reported in one response;
assignment pointing at nothing reported; bad reading row names its line;
duplicated reading named rather than crashing the batch; readings file missing a
column reported once per file; corrupt manifest refused cleanly; corrupt
readings member reported, not crashed; binary-garbage member reported once;
energy beyond the column width rejected by row; duplicate across two members
rejected; archive with readings missing from the zip rejected; error list capped
at 50 but the total is not; non-object assignment refused, not a crash;
duplicate invoice numbers reported, not a crash; manifest missing counts
refused; manifest with a non-integer count refused; manifest missing a count
for a declared section refused; manifest with a non-object
`source_zev` refused. Duplicate participant source ids and reversed membership dates reject the archive.

**`BuildingTransferTests`** (format 6, `test_transfer.py`): buildings, the points' buildings and a
landowner's building survive a round trip; a format-5 rewrite applies the participant-address rule;
metering points not selected leave one default building; a landowner keeps no building when
buildings are not imported; a point naming an unknown building falls back to the default.
`SchemaParityTests` also checks `BUILDING_FIELDS` against `Building`.

**`PartyTransferTests`** (format 5): parties (a two-participation household with
a name addition, an organisation, a non-participant agency with notes) and five
dated roles survive a round trip, and the copy's issuer on a date is the
original's; a format-4 rewrite (`as_format_version`) gives each participant a
party and no roles; a participant naming an unknown party is rejected;
overlapping issuers are rejected and nothing is created. `as_format_version(raw,
version, *, replace=None)` rewrites a current export as an older format
(participants flattened, parties and roles files dropped) for the legacy tests.

**`SchemaParityTests`**: `test_field_lists_match_their_models_exactly` —
`assertEqual(set(<section fields>), {model._meta.fields names} -
FIELDS_EXCLUDED_FROM_ARCHIVE[section])` for every section/model pair, `PAYMENT_FIELDS`
against `Payment` included (exclusions: `id`, `user`, `created_by`, `zev`/parent FKs, `party` (travels as `party_id`),
`sort_name` (derived), `created_at`, `updated_at`, `pdf_file`); `test_reading_csv_columns_exist_on_the_reading_model`.
The equality test also covers `PV_PLANE_FIELDS`, `CHARGE_FIELDS` and `DELIVERED_DOCUMENT_FIELDS`.
`test_boundary_csv_includes_all_revision_fields` checks the grid reading columns
against all `BoundaryReading` field attributes except the generated primary key.
`test_every_field_list_is_checked_or_exempt` requires every `*_FIELDS` name in `schema.py` to be either in
`MODEL_BY_SECTION` or in `UNCHECKED_FIELD_LISTS`, never both; the only exempt list is `LEGACY_PARTICIPANT_FIELDS`
(the format 1–4 participant layout).

**`TransferEndpointTests`**: owner can export own ZEV; owner cannot export
another's; section selection accepted; incomplete selection rejected with a
reason; unknown section rejected; dependency graph served; admin can import;
zev_owner cannot import; import reports every failure in the body; import
without a file says so; import accepts repeated-sections fields; export accepts
repeated-sections query params; inspect returns the manifest without creating
anything; inspect refuses a non-archive.

**`PercentageBandArchiveTests`** (SPEC-2026-percentage-tariff-bands §5.6, format
version 4): a percentage tariff with two bands round-trips both bands'
percentages, with `price_chf_per_kwh` null on both; a format-version-3 archive
carrying a legacy top-level `percentage` imports as one flat band, with a
collector warning that any archived periods on it were dropped; a
format-version-3 percentage tariff with no `percentage` at all imports with no
band.

### Backend — `backend/zev/test_transfer_supplementary.py` (format version 7, 38 tests)

`OptInTests` (7: the section is known and opt-in; it needs metering points and participants; a default export
and a default endpoint call leave it out and an explicit request includes it; the section list offers it with
its prerequisites; it does not depend on the feature flag), `SecretsNeverTravelTests` (3: no member contains
the credential, its ciphertext, the push token, its prefix or hash, `last_error` or `reconciliation`; a source
entry has exactly the documented keys; no account reference), `RoundTripTests` (13: sources and readings come
back; a source arrives disconnected without any secret or live state; what describes the data is kept; sources
point at the imported participants and meters; readings are identical; the metering data and its import log
are untouched; a source can be reconnected afterwards; a second export matches; leaving the section out imports
none; importing without naming sections takes what the archive has; an empty source travels as an empty file;
invoices are the same with and without the section; the import warns that sources are disconnected) and
`RejectedSupplementaryArchiveTests` (15: unknown meter, participant and provider; an unflagged meter; an invalid
Solar Manager id; an external id on a push source; two sources for one meter; a negative, unaligned, duplicate,
garbled, missing-column and unknown-meter reading; a dropped readings file caught by the manifest counts; one
bad row rolls everything back). `SchemaParityTests` gains `SUPPLEMENTARY_SOURCE_FIELDS` against
`SupplementarySource` with its excluded set.

### Backend — `backend/zev/test_transfer_invoice_pdfs.py`

`FormatVersionTests` checks that exports use version 23, that imports support
only versions 1–20 and 23, and that `invoice_pdfs` is a known section depending on `invoices`.
`MemberNamingTests`: `pdf_member_name` is deterministic and collision-safe
(same construction as reading member names), stays under `invoices/pdf/`.
`RoundTripTests` checks replacement links, overview and ZIP bytes after
cancelling a transferred replacement. A PDF travels when `invoice_pdfs` is selected and does not
when it is not (with `pdf_status` reflecting each case); an invoice with no
PDF contributes no member and is unaffected; selecting `invoice_pdfs` without
`invoices` is refused by `check_dependencies`; a version-1/2-shaped archive
(no `invoices/pdf/` members) still imports cleanly — the backward-compatibility
case the whole opt-in design exists to preserve. `ManifestVerificationTests`:
a PDF member dropped from an otherwise-correct archive is caught by
`_verify_manifest_counts` as a declared-vs-produced mismatch, not silently
imported as zero. `TransferEndpointInvoicePdfTests`: `transfer-sections` lists
`invoice_pdfs`; a real export request with it selected contains the PDF
member, exercised through the view, not just the library functions.

### Backend — `backend/zev/test_transfer_delivered_documents.py` (format version 11)

`SectionContractTests`: the section depends on `participants` only; the member
name is per document. `RoundTripTests`: an operator document arrives with its
bytes, checksum, delivery time and file name; no account, batch or `delivered_by`
travels and a withdrawn document stays withdrawn; a superseded chain keeps its
`superseded_by` link; a contract arrives holding its own file; an invoice
document links to its imported invoice, and without the invoices section keeps
its bytes and no link; a document whose participant was removed still travels;
the section can be left out of an import; the default export carries it.
`OlderArchiveTests`: a version 10 archive imports with an empty inbox.
`RejectedArchiveTests`: a checksum mismatch, a missing member, a non-PDF, an
unknown kind, an unknown participant and a manifest count mismatch are
rejected; a rejected import and a row that fails validation leave no stored
files behind. `as_format_version(raw, 10)` drops the section from the manifest.

### Frontend

- Build and type checks: `npm run build`
- Unit tests: `npm run test:unit`
- `frontend/tests/zev-export-supplementary.test.ts` covers supplementary data
  opt-in and its notice, a server list without it and fallback rules on error.

### Acceptance criteria

- [x] All transfer tests pass; full backend suite green; ruff clean on changed files
- [x] Frontend `npm run build` and `npm run test:unit` green
- [x] Collision-safe reading member names verified by test
- [x] Corrupt archives yield 400s with readable errors, never 500s
- [x] Manifest counts verified on import
- [x] Export default is structure-only in the UI
