# Feature Spec: One-off and variable charges (#924)

- Spec ID: SPEC-2026-10-variable-charges
- Status: Completed
- Scope: Major
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-10-16
- Target Release: —
- Related Issues: [#924](https://github.com/splattner/openzev/issues/924); related #727 (tariff audience, out of scope), #388 (credits, out of scope), #387 (shared metering points), #465 (shared fee under-recovery)
- Related ADRs: [0037](../adr/0037-issued-invoices-are-corrected-not-deleted.md), [0038](../adr/0038-invoice-generation-lock-order.md)
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

A ZEV owner sometimes has costs that are neither energy nor a standing fee: postage for the invoice
run, a one-off repair, a certificate fee. The amount is known only afterwards and differs every
period. Today:

- `SHARED_MONTHLY_FEE` / `SHARED_YEARLY_FEE` and the `MONTHLY_FEE` modes bill a *tariff*: an amount
  set up front, valid for a date range. Billing a one-off cost that way puts it in the tariff list,
  on the participation contract and in the tariff overview PDF, none of which it belongs on.
- A manual line on a draft invoice is lost: regeneration deletes the replaced drafts
  (`reading_impact.settle_regeneration`) and `generate_invoice` rebuilds every item.

**Outcome:** the owner records a **charge** once, says who bears it, and every invoice the charge
falls into carries it as a line item, including after regeneration. A charge is not a tariff: it
has no validity range, no billing mode, no series, and never shows on the contract or the tariff
overview.

### Decisions taken (issue open questions)

| # | Question | Decision |
|---|---|---|
| 1 | Manual-only or derived amounts | Manual amounts only. Per-document fees stay out of scope. |
| 2 | VAT | Explicit per-charge `vat_treatment`: `taxable` or `pass_through`. Never inferred. Amounts are billed as entered in every `vat_mode`; there is **no** inclusive-mode grossing (§4.4). |
| 3 | Period assignment | One `charge_date`. The invoice whose period contains it bills the charge. A late-found cost gets a date in the next period. |
| 4 | Participant with nothing else to bill | The charge still produces a line. `generate_invoices_for_zev` already invoices every participant active in the period, so such a participant gets an invoice consisting of the charge alone. A charge nobody can bear is a readiness warning (§4.5). |
| 5 | Mid-period membership | Bearers are determined on `charge_date` (§4.2). |
| 6 | Rounding | Same rule as shared fees: each share rounded half-up to the centime on its own. A share does not compensate for the others, so an uneven split can recover a centime or two less than the amount (CHF 10.00 over three: 3.33 each, CHF 9.99). This matches `SHARED_MONTHLY_FEE`; see #465. |
| 7 | Category | New `TariffCategory.OTHER` (`"other"`), rendered last on the invoice and PDF. It is not selectable on a tariff (§4.6). |

The issue's three `allocation` values are collapsed to two: `single_participant` is
`selected_participants` with exactly one participant, which gives that participant the whole amount
under either split key.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Data model | `invoices.Charge`, `Charge.participants` (M2M), migration, `TariffCategory.OTHER` |
| Engine | `generate_invoice` adds one `FEE` item per charge borne by the participant |
| VAT | `pass_through` charges stay out of `vat_base_chf` |
| API | `/api/v1/charges/` CRUD, ZEV-scoped; audit events |
| Readiness | A `charges` step on the period readiness payload |
| PDF / public invoice | `other` category group; `flat` unit label |
| Transfer archive | New `charges` section |
| Frontend | A Charges section on the period's invoice page, readiness hint, TypeScript types, i18n (de/fr/it/en) |
| Docs | Baseline spec updates, user-guide chapter |

### Out of scope

- Automatic or per-document fees (postage computed from the number of invoices sent).
- Crediting a participant, negative charges (#388). `amount_chf` must be greater than zero.
- Restricting which participants a *tariff* applies to (#727).
- Recurring charges. Those remain tariffs.
- Editing a charge once an invoice carrying it has been issued; that goes through the correction
  flow (#388, ADR 0037).

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Read and write charges of every ZEV |
| `zev_owner` | Read and write charges of their ZEVs |
| `manager` (ZEV grant) | Read and write charges of the ZEV |
| `viewer` (ZEV grant) | Read only |
| `participant` | 403 on the endpoint (`participant_path = None`). Sees the resulting invoice line like any other line. |
| `guest` | None |

The viewset uses `[IsAuthenticated, HasZevAccess]` and `ZevScopedQuerySetMixin`, as
`TariffViewSet` does. Writes on a disabled ZEV are refused the way tariff writes are
(`tariffs/test_disabled_zev.py`). The UI is a section of the Billing → Invoices page (§7.1), so it is visible to the same `ZEV_SCOPE` roles as that page.

## 4. Data model

### 4.1 `Charge` (`invoices/models.py`)

| Field | Type | Constraints / default |
|---|---|---|
| `id` | UUID PK | `default=uuid.uuid4`, not editable |
| `zev` | FK `Zev` | `on_delete=CASCADE`, `related_name="charges"` |
| `billing_revision` | UUID | Generated per charge, unique within its ZEV, non-editable |
| `description` | CharField(200) | required, non-blank after strip; printed on the invoice |
| `amount_chf` | Decimal(10, 2) | `> 0`; the **total** the ZEV passes on |
| `charge_date` | DateField | required |
| `allocation` | CharField(24) | `ChargeAllocation`: `all_participants` \| `selected_participants`; default `all_participants` |
| `split_key` | CharField(10) | `SplitKey` (`tariffs.models`); default `equal`; ignored when exactly one participant bears the charge |
| `vat_treatment` | CharField(12) | `ChargeVatTreatment`: `taxable` \| `pass_through`; default `taxable`; no inference |
| `participants` | M2M `Participant` | `related_name="charges"`; non-empty iff `allocation == selected_participants`, empty otherwise |
| `created_at` / `updated_at` | DateTime | `auto_now_add` / `auto_now` |

`Meta.ordering = ["-charge_date", "-created_at", "id"]`; index on `(zev, charge_date)`.
`CheckConstraint(amount_chf__gt=0)`.

The model has no `clean()`: the M2M cannot be validated in `Model.clean`, so `ChargeSerializer.validate`
carries the rules (§5): `description` stripped and non-empty; every selected participant belongs to
`zev`; the selection is empty for `all_participants` and non-empty for `selected_participants`. The
database enforces positive amounts and unique revisions within each ZEV.

### 4.2 Who bears a charge

`invoices/charges.py::bearers_among(participants, day, allocation, selected_ids)` (in memory) and its
wrappers `bearers_for(zev, day, allocation, selected)` and `charge_bearers(charge)`: participants of
the ZEV whose `[valid_from, valid_to]` contains `charge_date`, intersected with the selection when
`allocation == selected_participants`. Ordered by `pk` for determinism.

Membership is evaluated on `charge_date` alone, never on the invoice period. This is what makes a
single-participant and a batch generation agree: both call the same function, and the shares do not
depend on which other invoices exist (the lesson of `_count_active_participants_by_month`).

Shares come from `split_charge(amount, split_key, bearers)`. For participant *p*, `n` = number of bearers, `Σw` = sum of their `allocation_weight`:

- `split_key == equal` (or `n == 1`): `amount_chf / n`
- `split_key == weight`: `amount_chf × p.allocation_weight / Σw`; a bearer whose weight is 0 gets
  no line (as zero-weight members of a weight-split shared fee).

A share is quantized to `0.01` with `ROUND_HALF_UP`. Both billing and anonymisation
use `lines_for_charge`, which omits shares rounded to `0.00`.
No bearer (`n == 0`, or `Σw == 0`) yields no line for anybody and is reported by readiness.

### 4.3 Engine integration (`invoices/engine.py`, `invoices/pricing.py`)

1. After rounding tariff lines, `price_invoice` consumes
   `generation_context.charge_amounts(zev, participant.pk)`. The first iteration
   loads charges dated within the inclusive invoice period through
   `charge_lines_by_participant`. The context
   caches the resulting `ChargeLine(charge, total_chf, shared)` entries per participant.
2. Each `ChargeAmount(total_chf, pass_through)` adds its share to the subtotal.
   Registered ZEVs exclude pass-through shares from the VAT base (§4.4) and
   record their sum in `Invoice.pass_through_chf` (`Decimal(10,2)`, default 0,
   migration `0027_invoice_pass_through`).
3. `generate_invoice` uses the same cached `charge_lines(zev, participant.pk)`
   to append one `InvoiceItem` per charge after the tariff lines.

| `InvoiceItem` field | Value |
|---|---|
| `item_type` | `FEE` |
| `tariff_category` | `other` |
| `description` | charge description, plus a translated suffix when more than one participant bears it (`ChargeLine.description(lang)`) |
| `charge_revision` | Snapshot of `Charge.billing_revision`, null on tariff and legacy lines |
| `quantity_kwh` | `1` |
| `unit` | `flat` |
| `unit_price_chf` | the share (the column is `Decimal(13,5)`, migration `invoices.0028`, so a share of CHF 1,000 or more fits) |
| `total_chf` | the share |
| `sort_order` | `CHARGE_SORT_ORDER = 950` (after every `CATEGORY_SORT_ORDER` + type + mode sum); ties fall to `InvoiceItem.Meta.ordering` (description) |

`InvoiceItem` carries no foreign key to `Charge`. An invoice is a finished document (same stance as
`tariff_category` in `zev/transfer/schema.py`): later edits or deletion of the charge never alter
it.

### 4.4 VAT

`vat_treatment` decides only the VAT base, and only for `vat_mode == registered`:

| `vat_mode` | `taxable` | `pass_through` |
|---|---|---|
| `registered` | amount in `vat_base_chf`; VAT added on top | amount in `subtotal_chf` and `total_chf`, **not** in `vat_base_chf`; no VAT on it |
| `not_registered` | billed as entered | billed as entered |
| `inclusive` | billed as entered; **not** grossed | billed as entered; **not** grossed |

The `inclusive` rule differs from levies and grid fees on purpose: those are tariff prices stored
net, whereas the owner enters a charge from a receipt, so the figure is already what was paid.
`embedded_vat_chf` is therefore not affected by charges.

Credits allocate stored invoice VAT proportionally. See
[Payments and credits §4.4](2026-10-payments-and-credits.md#44-credit-phase-2).

**PDF totals.** `_build_template_context` derives `producer_credit_chf = subtotal − vat_base −
pass_through_chf` (or `None` when zero or the base is null) and exposes `pass_through_chf`
(or `None`). Feed-in excluded from VAT counts towards producer remuneration alone.
The totals block
shows the *Supplies subtotal* (`vat_base_chf`) whenever either is set, then the VAT, then an
*Expenses passed on (no VAT)* row (`tr.pass_through`), then the producer remuneration, then the
total. `pass_through_chf` is in the transfer archive (optional field) and in the PDF-template field
catalog (`admin.fields.passThrough`).

`pass_through` corresponds to an expense reimbursement billed in the participant's name and for
their account (Auslagenersatz). Whether a given cost qualifies is a tax question; the application
only records the owner's explicit choice and documents it in the user guide. **Confirm with the
Swiss VAT rules / the owner's tax adviser before release.**

### 4.5 Freezing, regeneration, readiness

**Regeneration.** Charges live outside the invoice, so `generate_invoice` reads them again and
`reading_impact.settle_regeneration` deletes the replaced drafts.

**Freezing without a link.** A charge is *locked* when **any** invoice of its ZEV covering
`charge_date` is approved, sent or paid (not `draft` or `cancelled`), whoever the invoice is for.
Once the first invoice is approved, the API prevents adding, editing or deleting
charges for the covered dates.
`charges.locked_invoice_for(zev, day)` answers it for a date, `charges.charge_lock(charge)` for one
charge and `charges.locked_charge_ids(charges)` for a list in one query. A locked charge refuses
`PATCH` and `DELETE` with 409, `{"code": "charge_locked", "detail", "invoice_number"}`, and a
`DENIED` audit event. The same predicate refuses a `POST`/`PATCH` that would put a charge on a locked
date (400 on `charge_date`, message naming the invoice number and telling the owner to pick a date in
a later period). The lock leaves existing draft lines untouched.

**Stale drafts.** A draft created before a charge was added can still be approved
without it. Both `compute_readiness` and `compute_readiness_many` include a `charges` step.

| Condition | `StepResult` |
|---|---|
| No charge dated in the period and no stale draft | `done`, count 0 |
| Every charge in the period has bearers and every draft bills exactly the charges that apply to it | `done`, count = charges |
| At least one draft invoice of the period is stale (below), counted once per draft | `todo`, `detail_data = {"stale_drafts": N}`, link to the invoice list |
| A charge in the period has no bearer | `warn` unless already `todo`. In either case add `unbilled_charges` (first three descriptions) and `more_unbilled` (remaining count) to `detail_data`. |

Readiness is advisory. It makes regeneration the next action before approval
when the earlier steps are clear. It does not change the approval permissions
or transition. Issued invoices never participate in the comparison.

`_load_bulk` loads the overlapping drafts and the charges over the span widened
to their own periods, prefetching selected participants. `_charge_review` runs
once for the span. It computes shares with `lines_for_charge` and reads the
drafts' `CHARGE_SORT_ORDER` items in one query. Compare the multiset of
`(charge_revision, total_chf, description)` with each participant's current lines
within the draft's own inclusive dates. Accept any supported invoice language for the shared
marker so a language change alone never invalidates a draft. A changed revision, membership swap or
redistributed share can leave the same line count and total. A title edit
keeps the revision but changes the rendered line. A timestamp change alone
does not invalidate a matching revision.

For legacy drafts with only null charge revisions, compare rendered lines and
amounts and also flag a due charge updated after draft creation. Such lines
cannot prove identity. On these legacy drafts a membership swap may change
only the pass-through amount, so also compare `pass_through_chf` when
`vat_base_chf` is set.
`_bulk_charges` counts overlapping drafts in `BulkData.stale_charge_drafts`
and reports charges dated in the requested period from `unbilled_charge_ids`.
The step follows `generated` and precedes `approved`. The API maps `charges` to `generate`. The period card links
stale drafts to **Review invoices** and names any charges without a bearer
alongside the stale count. Regenerate eligible drafts before approval.
If a membership edit excludes a draft from the batch, review the dates and
correct them or delete the obsolete draft.

### 4.6 `TariffCategory.OTHER`

`tariffs/models.py::TariffCategory` gains `OTHER = "other", "Other"`. Consequences, all of which
must be handled because unknown categories are silently dropped by the PDF grouping:

- `Tariff.category` must not accept `other`: `Tariff.clean()` rejects it (the choices stay on the
  field, since `InvoiceItem.tariff_category` shares the enum). The tariff serializer exposes only
  the four tariff categories in its schema documentation.
- `invoices/pdf.py::_group_items_by_category`: `other` is in `labels` and `ordered_categories`
  (last). New keys in `pdf_translations.py::INVOICE_TRANSLATIONS`: `cat_other` (de "Weitere Kosten",
  fr "Autres frais", it "Altri costi", en "Other charges") and `unit_flat` ("pauschal" / "forfait" /
  "forfait" / "flat"), the label of `unit == "flat"`.
- `CATEGORY_SORT_ORDER` is left untouched (charges use `CHARGE_SORT_ORDER`).
- `invoices/views_public.py` passes `tariff_category` through as a value; `financial_summary.py` only
  labels the column. `tariff_overview.py` labels tariff categories only, so charges never reach it.
- Frontend: `Tariff['category']` stays four values; `InvoiceItem['tariff_category']` and the
  invoice presentation get a fifth (§7).

Migrations: `tariffs/0020_variable_charges` altering the `choices` of `Tariff.category`;
`invoices/0026_variable_charges` creating `Charge` and altering the `InvoiceItem.tariff_category`
choices. No data
migration. Rollback: drop the `Charge` table; invoices that carry an `other` line keep it as a
plain value.

## 5. API contracts

All under `/api/v1/invoices/`, registered in `invoices/urls.py` (`router.register("charges", ...)`),
viewset `invoices/views_charges.py::ChargeViewSet(AuditedCreateDestroyMixin, AuditedUpdateMixin,
ZevScopedQuerySetMixin, ModelViewSet)`, `zev_lookup = "zev"`, `participant_path = None`,
`scope_parent_path = ("zev",)`.

| Method & path | Behaviour |
|---|---|
| `GET /charges/` | ZEV-scoped, paginated list; `is_locked` for the whole page is computed in two queries. Filters: `zev_id` (scoping mixin), `period_start` / `period_end` (charge date within), `participant` (charges for everyone plus those naming that participant). |
| `POST /charges/` | Create. 400 on validation errors (§4.1, §4.5). |
| `GET /charges/{id}/` | Detail. |
| `PATCH /charges/{id}/` | Update; 409 `charge_locked` when locked. |
| `DELETE /charges/{id}/` | Delete; 409 `charge_locked` when locked. Drafts that carried the line keep it until regenerated. |
| `POST /charges/preview/` | Read-only, nothing saved. Takes the create payload, validates it exactly like a create (a date an issued invoice covers is refused) and answers `{"bearers": [{"participant", "name", "share_chf"}], "total_billed_chf", "unrecovered_chf"}` for the dialog's "who pays what" table, using §4.2 and §4.3 unchanged. |

Omit `participant` or pass it empty to skip participant filtering on the charge list.
A malformed UUID returns 400 with `{"participant": ["Must be a valid UUID."]}`.

Validation order in `ChargeSerializer.validate`: the caller must manage the ZEV (before anything
names an invoice or participant of it), participants belong to the ZEV, participants are set only for
`selected_participants`, then the lock check on the date. `ChargeSerializer` fields: `id`, `zev`, `description`, `amount_chf`, `charge_date`, `allocation`,
`split_key`, `vat_treatment`, `participants` (list of participant ids; write), `is_locked`
(read-only), `created_at`, `updated_at`. `zev` is writable only on create and must be one the user
can access.

For [anonymised memberships](2026-12-participant-retention.md), preview,
create and update refuse an explicit selection or an all-participant split
covering the membership on the charge date (400 on `participants`). On write,
`ChargeSerializer.save` locks the ZEV and rechecks the effective selection,
including fields omitted from a PATCH. The form omits archived participants
from new selections and explains a blocked split. Deletion is blocked for a
named participant or a member included by date in an all-participant charge.
Existing splits include archived bearers. The recipient check still applies
when a share rounded to zero and no issued invoice locks the date.
Migration `0033_charge_billing_revision`
seeds existing charges from their IDs and leaves historical invoice items
unattributed. API changes to amount, date, allocation, selected bearers, split
key or VAT treatment generate a new UUID. A title change preserves it. Neither
revision field appears in the public API. Each generated or regenerated invoice
line records the applicable revision. A positive paid line proves settlement for the
same participant and revision if its period covers the charge date. Later weight or language changes
cannot alter that evidence.

Audit (`AuditActionCategory.INVOICE`): `charge.create`, `charge.update` (with the field diff),
`charge.delete`, and `charge.update_denied` / `charge.delete_denied` (status `denied`, locked). The
target display is the description; metadata carries `zev_id` and `charge_date`.

## 6. Async and integration behavior

The ZEV lock serialises contact removal with charge saves.
A batch shares one charge snapshot. The first invoice to finish tariff
pricing loads it, including edits committed while pricing its readings.
Later edits can miss the snapshot because charge writes do not take the
generation lock. Readiness compares the saved lines to the current shares
(§4.5), including a VAT-only revision made before the draft was saved.
Issued invoices require correction (ADR 0037).

**Transfer archive.** New section `charges` (`SECTION_CHARGES`, file `charges.json`), ordered after
`tariffs`, depending on `participants`. Row: `{"id", <CHARGE_FIELDS>, "participant_ids": [...]}`,
`CHARGE_FIELDS = (billing_revision, description, amount_chf, charge_date, allocation, split_key, vat_treatment)`.
`FORMAT_VERSION` 7 → 8 (7 and older stay readable; they simply lack the section). The importer
(`_import_charges`) maps `participant_ids` through the archive-id map, drops ids it did not import with a
warning (`collector.warn`) and resets the revision if a bearer is missing. A selected charge with no bearer rejects
the import as any section error does. Invoices stay independent of charges, so the invoices section
keeps its `("participants",)` dependency.

**Backups** (`2026-09-backup-and-restore.md`): `backups/registry.py` gets a `charges` section
(`ZevPart("invoices.Charge", "zev")`, after `tariffs`). Backup serialization skips many-to-many fields
(`backups.archive._serialized_fields`), so the `participants` selection is backed up as the auto-created
join table, a second part of the same section (`ZevPart("invoices.Charge_participants", "charge__zev")`,
written after the charges, loaded after the participants); without it a restored `selected_participants`
charge would bill nobody. The join table has an integer key, so restore resets its sequence like the other
integer-keyed tables. `backups.test_archive.CoverageTests` enforces that every model is registered or
excluded, and counts auto-created join tables when it checks for stale entries.

**MCP server** (`2026-09-mcp-server.md`): unchanged. Charges are not exposed; `explain_invoice`
already explains `FEE` lines from their description.

## 7. Frontend

### 7.1 `PeriodCharges` (`frontend/src/features/charges/PeriodCharges.tsx`)

There is no page of its own and no navigation entry. `InvoicesPage` (`/billing/invoices`) renders
`PeriodCharges` below the period's invoice table whenever the account manages the ZEV and the
period overview has loaded (also when the period has no invoice rows). Props: `zevId`,
`periodStart`, `periodEnd`, `periodLocked`.

- `periodLocked` is true when any overview row's invoice has a status other than `draft` or
  `cancelled`, the same rule as §4.5. The backend stays the authority (a stale page gets a 409/400).
- Single invoice approval refreshes the ZEV's charge lists and previews. In a containing period
  without an exact-period invoice, each charge's `is_locked` still controls its edit and delete actions.
- List (`DataTable`, oldest first), fetched with `period_start`/`period_end` (query key
  `charges.list(zevId, periodStart, periodEnd)`): date, description, amount, paid by ("All
  participants" / "N participants" / the single name), VAT treatment, and an `ActionMenu`
  (`faEllipsis`) with edit and delete. Writes are gated with `useWriteScope`.
  Paid-by sorting groups `all_participants` before `selected_participants`, then
  compares the sorted lists of raw participant names using `Intl.Collator` for
  the UI language. Missing names fall back to participant IDs. Display-only
  location/validity labels do not affect ordering; participant-name or language
  changes update the ordering. Covered by `frontend/tests/period-charges-sorting.test.ts`.
- Column headings wrap. Wide tables scroll horizontally without widening the
  page. Covered by `frontend/screenshots/period-layout.spec.ts`.
- Locked period: no *Add charge* button, no row actions, and a warning `Notice` ("An invoice of this
  period has been approved, so its charges can no longer change"). The table is rendered even when
  the period has no charges; its single row says so (`pages.charges.emptyPeriod`). The first load
  is a `table` `PageSkeleton`; a failed load is `Notice tone="error"` with **Retry**, and a failed
  refresh keeps the table under the catalogue's refresh warning (§10.2).
- Create/edit dialog (`ChargeFormModal`, `chargeForm.ts`): description, amount, date, "Who pays":
  *All participants* | *Selected participants*; participant multi-select when selected; split key
  (hidden for exactly one participant); a participation is named by `participantLabels`: its name, plus
  its meters' locations (as the invoice rows do) when its party holds several participations, plus its
  validity where the locations still do not tell them apart, in the picker, the preview and the list; VAT treatment with an explanatory hint. The **date is limited
  to the period** (`minDate`/`maxDate` on the date input, a field error otherwise, and the form is
  not submittable); it defaults to today clamped into the period (`clampDate`). The limit is a UI
  convenience: the API accepts any date that is not locked. The live "who pays what" table is the
  `POST /charges/preview/` response (debounced query) with notes for a nobody-bills date, and for
  rounding that leaves an amount `unrecovered` or `overbilled`. Field errors from a 400 are mapped
  onto the fields. The preview sorts by raw bearer name or numeric CHF share,
  retaining the bearer identity and totals.

### 7.2 Readiness and invoice cockpit

`readinessPresentation.ts` shows the number of drafts with outdated charges
(`detail_data.stale_drafts`) for `todo`. Both `warn` and `todo` name any
unbilled charges (`unbilled_charges`, `more_unbilled`). Keys
`pages.dashboard.cockpit.stepLabels.charges` and `stepDetails.chargesTodo/chargesWarn` in all four
locales. `BillingPeriodCard` hides a verified `charges` step whose count is 0.

### 7.3 Invoice presentation

The public invoice page (`features/publicInvoice/grouping.ts`) gains the `other` group (label
`pages.publicInvoice.categories.other`) and the `flat` unit label (`pages.publicInvoice.unitFlat`). No hardcoded text; keys added
to `frontend/src/i18n/locales/{de,fr,it,en}`.

### TypeScript types (`frontend/src/types/api.ts`)

```ts
export type InvoiceItemCategory = 'energy' | 'grid_fees' | 'levies' | 'metering' | 'other'

export interface Charge {
  id: string
  zev: string
  description: string
  amount_chf: string
  charge_date: string
  allocation: 'all_participants' | 'selected_participants'
  split_key: 'equal' | 'weight'
  vat_treatment: 'taxable' | 'pass_through'
  participants: string[]
  is_locked: boolean
  created_at: string
  updated_at: string
}

export interface ChargePreview {
  bearers: { participant: string; name: string; share_chf: string }[]
  total_billed_chf: string
  unrecovered_chf: string
}
```

`InvoiceItem.tariff_category` (api.ts:1321) widens to `InvoiceItemCategory`; `Tariff['category']`
stays the four values. `ReadinessStep` key union gains `'charges'`.

## 8. Risks and mitigations

| Risk | Mitigation |
|---|---|
| New category silently dropped from the PDF (`_group_items_by_category` ignores unknown categories) | Explicit `other` entry plus a test that fails if a `TariffCategory` value has no PDF group |
| Draft approved without a charge added after generation | Readiness `charges` step, `todo` on stale drafts (§4.5) |
| Wrong VAT treatment chosen by the owner | Explicit choice, no default inference beyond `taxable`, hint text in the dialog, user-guide explanation; tax review before release |
| Shared amount under-recovered by up to `n/2` centimes | Documented and shown in the dialog; identical to shared fees (#465) |
| Membership changes after the charge was entered change the shares | Bearers are computed at generation time from `charge_date`; the preview and the invoice use the same function; issued invoices are frozen |
| Archive round-trip loses charges | `charges` section, tested round-trip |
| Backup/restore loses a charge's selected participants | The join table is a registered part of the `charges` section; the backup round trip covers it |

## 9. Test plan

### Backend — `invoices/test_charges.py` (new)

- Bearers: all participants; selected; participant joining after / leaving before `charge_date`
  excluded; single participant gets the whole amount under either split key.
- Shares: equal, weight, zero-weight member skipped, rounding leaves CHF 9.99 on 10.00 over three,
  no bearer yields no line.
- Engine: line appears with `FEE` / `other` / `flat`; regeneration keeps it; a charge dated outside
  the period is not billed; single `generate_invoice` equals the batch run; a participant with no
  consumption gets an invoice holding only the charge.
- VAT: `registered` + `taxable` adds VAT; `pass_through` excluded from `vat_base_chf`;
  `not_registered` and `inclusive` bill as entered with `embedded_vat_chf` unchanged.
- `invoices/test_pricing_persistence.py` — `test_charge_vat_edit_during_reading_pricing_reaches_the_draft`
  checks that a concurrent PostgreSQL edit changes the VAT treatment before the first charge snapshot.
- Freeze: `PATCH`/`DELETE` of a locked charge → 409; create for a date any issued invoice of the ZEV covers →
  400, also when that invoice is not a bearer's; editing the charge after issue never changes the issued invoice.
- API: ZEV scoping, role matrix (owner/manager/participant/guest), disabled ZEV writes refused,
  audit events written, `preview` matches the engine, malformed participant filter returns 400.
- Readiness: stale draft → `todo`; a draft whose charge was deleted, re-dated out of the period or taken
  off its participant → `todo`; no bearer → `warn`; clean → `done`. Check equal-value
  swaps, legacy VAT, language changes and constant queries in `test_charges.py`.
- A share of CHF 1,000 or more is invoiced (the PostgreSQL leg of CI is what exercises the column width).
- `tariffs/tests.py`: `Tariff` rejects category `other`.
- PDF: `other` group rendered last with `flat` label in all four languages; guard test over all
  `TariffCategory` values.
- `zev/test_transfer*.py`: charges export/import round-trip with participant links.

### Frontend

- `tests/charges.test.ts`: form validation (selected participants required, amount > 0),
  input mapping, bearers label, `clampDate`, `participantLabels`.
- `tests/overview-period-cards.test.ts`: the stale-charges step is the card's primary step when `generated` is done.
- `tests/public-invoice.test.ts` renders the `other` group.
- i18n key parity across the four locales (existing check).

### Manual verification

Dev stack: create a shared charge, generate, confirm the line on the PDF, add a second charge,
see the readiness hint, regenerate, approve, confirm the charge is locked. Check a ~400px
viewport.

### Acceptance criteria

1. A charge recorded once appears on every bearer's invoice for the period containing its date,
   and again after any regeneration.
2. Shares follow §4.2 and match between single and batch generation.
3. `pass_through` never enters `vat_base_chf`.
4. An issued invoice can no longer be affected by editing or deleting the charge.
5. The invoice PDF, public invoice page and annual statements show the charge under its own group.
6. A whole-ZEV archive round-trips charges.
7. `ruff check .`, `python manage.py check`, `python -m pytest -q`, `npm run lint`,
   `npm run lint:style`, `node ../scripts/check-frontend-hex.mjs`, `npm run test:unit`,
   `npm run build` pass, and `mkdocs build --strict` passes with the new user-guide chapter.
