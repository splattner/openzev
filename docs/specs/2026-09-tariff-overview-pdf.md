# Feature Spec: Tariff overview PDF

- Spec ID: SPEC-2026-tariff-overview-pdf
- Status: Completed
- Scope: Minor
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-09-05
- Target Release: 1.10.0
- Related Issues: [#566](https://github.com/splattner/openzev/issues/566), [#1628](https://github.com/splattner/openzev/issues/1628)
- Related ADRs: —
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

A ZEV's tariffs exist only as rows on the Tariffs page, behind a login. Every
other piece of participant-facing data a ZEV produces has a printable form —
invoice, annual statement, financial summary, participation contract — and the
prices do not.

That matters in four recurring situations: a participants' meeting where prices
are the thing people ask about; a price change that has to be communicated
after an Art. 7b import; the archive, where a ZEV should be able to state what
its prices were on a given date; and a participant checking a bill, for whom
the contract covers only *local* energy tariffs and nothing else.

**Outcome of this iteration:** a ZEV owner clicks one button on the Tariffs page
and gets a PDF listing every tariff in force on a chosen date (today by default), grouped by
category, with each price band named exactly as the contract and the invoice
name it, and the ZEV's VAT treatment stated on the face of the document.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Backend — context | `invoices/tariff_overview.py`: tariffs → grouped display rows |
| Backend — wording | `invoices/tariff_overview_translations.py`: de/fr/it/en |
| Backend — template | `templates/invoices/tariff_overview_pdf.html`, on `pdf/shared_pdf_base.html` |
| Backend — API | `GET /api/v1/invoices/invoices/tariff-overview/` |
| Backend — shared helpers | `tariffs.display_pricing.display_grid_base_summary()` supplies the representative grid base. `invoices.tariff_pricing.percentage_band_rows()` and `invoices.band_labels.band_recurrence()` build the document rows and labels. |
| Frontend | Download button in `TariffToolbar`; a scope menu while any version is out of force |
| Docs | `docs/user-guide/07-tariff-configuration.md` |

### Out of scope

- **Participant access.** The `/tariffs` route is `admin | zev_owner` only, so
  there is no UI a participant could reach this from, and the participation
  contract already states the tariffs a participant signed up to. Opening the
  endpoint would mean a Reports-page card as well; see §10.
- **Customisable `PdfTemplate`.** The financial summary is not customisable
  either. Adding it means a sample-context builder, preview endpoint and admin
  card; see §10.
- **A per-kWh summary line** totalling the components a grid consumer pays. It
  is the most comparable number on the page but is separable; see §10.
- **Price history.** The Tariffs page has a history chart; reproducing it in
  print is a separate document.

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Any ZEV, by naming `zev_id` |
| `zev_owner` | Own ZEVs only, by naming `zev_id` |
| `participant` | None (403) |
| `guest` | None (401) |

**Backend:** `permission_classes = [IsAuthenticated, HasZevAccess]`, plus
`_get_authorised_zev()` from `views_reports.py`, which already returns 403 for
another owner's ZEV and 404 for an unknown or malformed id.

**Frontend:** the button lives inside `TariffsPage`, already wrapped in
`<ProtectedRoute allowedRoles={['admin', 'zev_owner']}>`
(`frontend/src/App.tsx:170`).

## 4. Data model

The document is a projection of `Tariff` and `TariffPeriod`, plus one field:

| Field | Type | Notes |
|---|---|---|
| `Zev.tariff_overview_note` | `TextField(blank=True, max_length=1000)` | The owner's explanation for what the prices cannot say, such as tariffs merged by the grid operator (#1628). Migration `zev/0053`. Writable through `ZevSerializer`; travels in the transfer archive (`ZEV_FIELDS`), absent from older archives |

### 4.1 In-memory display shapes

Built by `invoices/tariff_overview.py`; never serialised over the API.

**`TariffRow`** — one tariff (one series version).

| Key | Type | Notes |
|---|---|---|
| `name` | `str` | `Tariff.name` |
| `validity` | `str` | `"01.01.2026 – 31.12.2026"`, or `tr["valid_open"]` formatted with `valid_from` |
| `billing_mode_label` | `str` | Localised `BillingMode` label, from this document's own translations |
| `is_current` | `bool` | In force on `as_of`. Always `True` when `scope="valid"` |
| `grid_base_note` | `str` | Localised note for expired and future percentage versions. Labels a numeric amount as illustrative and gives the grid reference date. Other rows have an empty note. |
| `notes` | `str` | `Tariff.notes` when non-empty. For supply and demand the full-width note starts with the input definitions and worked example |
| `price_rows` | `list[PriceRow]` | At least one; a static tariff with no configured price is skipped, while a dynamic tariff with no fetched price gets an explicit unavailable row |
| `inline_price` | `PriceRow \| None` | `price_rows[0]` when the tariff has exactly one price (its label blanked when redundant, §8.1), else `None`; the template renders it on the tariff's own row |

**`PriceRow`** — one printed price line under a tariff.

| Key | Type | Notes |
|---|---|---|
| `label` | `str` | `band_description(period, tr)`, or the fee/percentage wording |
| `recurrence` | `str` | `band_recurrence(period, tr)`; `""` when unrestricted |
| `amount` | `str` | Already formatted to the unit's precision |
| `unit` | `str` | `"Rp./kWh"`, `"CHF/Mt."`, `"CHF/Jahr"`, `"%"` |
| `footnote` | `str \| None` | Marker key into the footnote list, e.g. `"multiband_base"` |

**`CategoryGroup`**

| Key | Type | Notes |
|---|---|---|
| `key` | `TariffCategory` | |
| `label` | `str` | Reused from `INVOICE_TRANSLATIONS` so the overview and the invoice name categories identically |
| `tariffs` | `list[TariffRow]` | |

## 5. Selection and ordering

```python
def _select_tariffs(zev, as_of: date, scope: str) -> list[Tariff]
```

- Base queryset: `zev.tariffs.prefetch_related("periods")`.
- `scope="valid"` (default): `valid_from <= as_of` and (`valid_to` is null or
  `valid_to >= as_of`). This is the same predicate as
  `contract_pdf._active()`.
- `scope="all"`: every tariff, with `is_current` computed per row.
- Ordering: category in the invoice's canonical order (`ENERGY`, `GRID_FEES`,
  `LEVIES`, `METERING` — matching `pdf._group_items_by_category`), then
  `name`, then `-valid_from` so the newest version of a series leads.
- Categories with no tariffs are omitted entirely, not printed empty.

Bands within a tariff keep `TariffPeriod.Meta.ordering` (period type, then
start time, then id), which is what makes a multi-band tariff read down the day.

## 6. Price rendering by billing mode

| `billing_mode` | Rows produced | Unit | Precision |
|---|---|---|---|
| `supply_demand` | [Formula and configured limits](2026-12-supply-demand-local.md#7-outside-settlement) with a dash for the unknown settlement price | — | — |
| `fixed_share` | One [formula](2026-12-fixed-share-local.md) with optional add-ons and zero floor, and complete daily mean on the reference date, or a dash and unavailable note | `Rp./kWh` | 3 dp |
| `energy` | One per `TariffPeriod` | `Rp./kWh` | 2 dp (`price × 100`) |
| `percentage_of_energy` | One per `TariffPeriod` band (SPEC-2026-percentage-tariff-bands §5.4; a single flat band prints exactly the pre-band single row) | `Rp./kWh`, or `%` when no grid base exists | 2 dp |
| `monthly_fee` | One | `CHF/Mt.` | 2 dp |
| `yearly_fee` | One | `CHF/Jahr` | 2 dp |
| `per_metering_point_monthly_fee` | One | `CHF/Mt.` | 2 dp, label names *per metering point* |
| `per_metering_point_yearly_fee` | One | `CHF/Jahr` | 2 dp, same |
| `shared_monthly_fee` | One | `CHF/Mt.` | 2 dp, label names the split key |
| `shared_yearly_fee` | One | `CHF/Jahr` | 2 dp, same |

**Rappen, not CHF/kWh.** `Rp./kWh` is the convention on the participation
contract (`tr["tariff_rp_unit"]`) and on every Swiss tariff sheet. Printing
five decimals of CHF/kWh — the invoice's precision, which it needs because it
multiplies by kWh — reads as noise on a document meant for comparison.

**Shared fees name their denominator.** For `SHARED_*`, `fixed_price_chf` is
what the *community* pays, divided across participants active in the billed
month. The row label states that and names the `split_key` (headcount or
weight), otherwise the printed number reads as a per-participant amount and is
wrong by the size of the ZEV.

### 6.1 Percentage-of-energy tariffs

The contract and overview derive static grid display prices as flat → HT → NT
→ first remaining band, through `tariffs.display_pricing`.
The engine's `_price_energy` instead sums `_get_tariff_price(t, ts)` over the
active grid tariffs, resolved per reading timestamp. On a single-band grid
tariff the two agree; on a multi-band one they do not.

Both documents use the grid tariffs in force on the document date. Under
`scope="all"`, rows for expired and future percentage versions give the grid
reference date beside the version's validity and label any numeric price as
illustrative.

The overview and contract join percentages to `%` with a nonbreaking
space in formulas, including producer shares and price caps. The overview
keeps separate amount and unit columns for bare percentages.

A static base at or below zero prints a bare percentage. An available dynamic
base prints a numeric price, including zero or negative amounts. Dynamic status
selects the translated footnote, and unavailable amounts use the contract
vocabulary's `tariff_none` placeholder in both documents.

**Which tariffs make up the base:** `energy_type == GRID` and
`billing_mode == ENERGY`, active on the reference date. **Category is not part
of the predicate.** A percentage-of-grid tariff is a percentage of the whole
grid price a participant would otherwise pay, and a Swiss operator files that
across three categories — Arbeitspreis under `ENERGY`, Netznutzung under
`GRID_FEES`, and each levy under `LEVIES`. Filtering to `ENERGY` keeps only the
Arbeitspreis; on a real ZEV that is roughly 47% of the base, so the document
prints less than half the rate the engine bills.

Sharing the helper is therefore necessary but not sufficient: the *input* to it
has to be selected the same way too. Both `contract_pdf` and
`engine.TariffResolver` select without a category filter, and the overview must
match. This was shipped wrong in 1.10.0 (#568) and fixed in #583; the test that
was supposed to catch it used a single grid tariff, which agrees under either
predicate — see §14.

The engine is *not* refactored onto it. It resolves a price per timestamp
because it has to; a static display figure is a different question with a
different right answer. Where a grid tariff contributing to the base has more
than one band, the row carries the `multiband_base` footnote:

> The base price shown is the tariff in force outside time-band restrictions.
> The effective price follows the band that applies at the time of consumption.

Row wording, matching the contract:

```
18.00 % × 29.50 Rp./kWh        5.31   Rp./kWh
```

With no active grid tariff the amount degrades to `18.00` with unit `%`, as
the contract already does.

### 6.2 Dynamic display prices

A document cannot choose one live interval without a consumption timestamp.
`tariffs.dynamic.pricing.summarize_dynamic_tariff` therefore intersects the
tariff validity with the trailing 30 days ending on `as_of`, computes a
duration-weighted average, and returns its coverage as `complete`, `partial`,
or `unavailable`. The reference dates appear in the row label.

**A future `as_of`** (after `timezone.localdate()`) has no complete price data,
so no dynamic price is quoted ([#1627](https://github.com/splattner/openzev/issues/1627)):

- A dynamic energy tariff prints one row labelled `dynamic_future_label`, with
  a dash and no reference dates; its minimum or premium formula still follows.
  Footnote `footnote_dynamic_future` explains how dynamic pricing works
  (`footnote_premium_future` for a `statutory_premium` tariff).
- A percentage tariff whose grid base has any dynamic component prints the
  percentage only, a dash and `footnote_dynamic_future`.
- A fixed-share tariff, when any grid, local or feed-in tariff in force on
  `as_of` is priced from a dynamic or reference-price source, prints its
  formula, a dash and `footnote_dynamic_future`.

Static prices print as usual.

Complete and partial results use distinct localized footnotes. An unavailable
series remains visible with an em dash and an explanation. A dynamic feed-in
tariff with a `minimum_price_chf_per_kwh` states it after the dates: in `floor`
mode as `dynamic_minimum` (", mindestens 8.00 Rp./kWh"), in `statutory_premium`
mode as the formula `premium_formula` (", Marktpreis + max(0, 6.00 Rp./kWh −
Referenzmarktpreis des Quartals)"), also when no price is available.

A `statutory_premium` tariff's summary covers part of one Zurich quarter
([feed-in premium spec](2026-11-feed-in-spot-premium.md) §11 D), so its average
already includes that quarter's premium. Its dates read
`premium_reference_dates` with the quarter named by `quarter`
(" (Q1 2027: 01.01.2027 – 31.03.2027)"; `T1 2027` in French and Italian). Its
footnotes are `footnote_premium_average` ("Time-weighted average for the dates
shown, including the quarter's premium."), `footnote_premium_partial` and
`footnote_premium_unavailable` (market prices or the quarter's reference
price missing). If any dynamic
component of a percentage tariff's grid base is unavailable, the effective
amount is also unavailable; summing only the remaining static components would
understate the base. The participation contract calls the same grid-base helper
and prints the corresponding dynamic coverage note.

## 7. VAT

`Zev.vat_mode` (`backend/zev/models.py:114`) decides
what the printed prices mean, and the document must say so. Under `inclusive` the stored grid prices are net. For fixed share the
daily mean already uses the grid price including applicable input VAT.
The document batches dynamic prices and fixed-share days across its
versions and uses the supplied versions to render both formulas and prices.

| `vat_mode` | Meta band | Note beside it |
|---|---|---|
| `not_registered` | "Nicht MWST-pflichtig" | none |
| `registered` | "MWST-pflichtig" + `vat_number` | "Alle Preise exkl. MWST." |
| `inclusive` | "MWST inklusive" | Use `supply_vat` for supply and demand (inclusive grid price, net grid components). Otherwise use `fixed_share_vat` for a fixed-share daily mean or the default `vat_note_inclusive`. |

The note sits **beside the mode in the meta band**, not in a callout below the
table. It qualifies what every price on the page means, and a reader who meets
that caveat only after the prices has already read them as the billed figure.
It is also the one line on this document whose absence does harm, so it goes
where the eye lands before the table, separated from the mode by a
`--brand-mid` rule.

The footnote is unconditional for the two registered modes. A tariff document
handed to participants that silently omits it is the one way this feature does
harm.

## 8. Layout

Template: `backend/templates/invoices/tariff_overview_pdf.html`, opening with
`{% include "pdf/shared_pdf_base.html" %}` — the first *new* document on that
base (the financial summary and annual statement moved onto it later, ADR 0032).
From it the overview inherits `document-header`, `.eyebrow`,
`.document-status`, and the running `.page-meta` furniture; the issuer's name
stands alone (ADR 0032).

```
                                                  TARIFÜBERSICHT
ZEV Sonnenhof                                         01.01.2026
  Anna Muster, Dorfstrasse 12, 8000 Zürich       [ GÜLTIG AM … ]
════════════════════════════════════════════════════════════▂▂

ERSTELLT AM        TARIFE        MWST
05.09.2026         7             Inklusive (Preise netto)

┌─────────┬──────────────────────────────┬─────────┬──────────┐
│         │ Solarstrom ZEV               │         │          │
│ Energie │   Nach Energie · ab 01.01.26 │         │          │
│         │   Hochtarif      Mo–Fr 07–20 │   22.50 │ Rp./kWh  │
│(rowspan)│   Niedertarif    übrige Zeit │   18.00 │ Rp./kWh  │
│         ├──────────────────────────────┼─────────┼──────────┤
│         │ Netzstrom · Einheitstarif    │   29.50 │ Rp./kWh  │
├─────────┼──────────────────────────────┼─────────┼──────────┤
│ Abgaben │ Netzzuschlag                 │         │          │
│         │   18.00 % × 29.50 Rp./kWh ¹  │    5.31 │ Rp./kWh  │
├─────────┼──────────────────────────────┼─────────┼──────────┤
│ Messung │ Zählermiete · pro Monat      │    8.00 │ CHF/Mt.  │
└─────────┴──────────────────────────────┴─────────┴──────────┘

¹ Der gezeigte Basispreis …
```

| Element | Detail |
|---|---|
| Document label | `tr["document_label"]` — "TARIFÜBERSICHT" |
| Document number | The `as_of` date in `.document-number` style: light 22 pt with the year in `<strong>`, matching the invoice number's prefix/suffix split |
| Status chip | `.document-status` — "Alle Versionen", **only** under `scope="all"`. Under `scope="valid"` the document number already says what date the prices are true on, and a chip restating it made the document look like it was about dates |
| Meta band | One `.eyebrow`-labelled cell — VAT mode — with the VAT note beside it (§7). Generated-on and the tariff count were dropped: the first repeated a date the reader does not act on, the second is a fact they can see |
| Category column | `rowspan` label cell, the same construction as the invoice's `.category-label-cell` (`backend/templates/invoices/invoice_pdf.html:786`) |
| Tariff row | Name in `600` weight; second line, muted 7.5 pt: billing mode · validity. **A tariff with exactly one price puts it on this row** and emits no band row — see §8.1 |
| Band rows | Indented under the tariff; label left, recurrence in muted text right of it, amount right-aligned `tabular-nums` |
| Superseded rows | `scope="all"` only — `--muted` ink, validity span in place of "ab" |
| Footnotes | Numbered, below the table, only those actually referenced |
| Page furniture | Running footer: ZEV name · document label · `N / M`. No date: it is the fourth printing of the same one |
| `@page` | A4, the invoice's margins; no QR reservation, no named pages |

A **category** may break across pages; a **tariff** may not. `break-inside:
avoid` on `.category-group` meant a six-levy block moved as one unit and left a
third of a page blank, which is the opposite of compact. The unit that must
stay whole is a tariff and its bands (`.tariff-table tr`, plus the inline form
below), and `.category-title { break-after: avoid }` keeps a category header
from stranding at the foot of a page.

### 8.1 One price folds onto the tariff row

Most tariffs have exactly one price — a levy, a monthly fee, a flat energy
rate. Printing a header row and then a band row for a single number cost 20 mm
per tariff and pushed a real 14-tariff ZEV onto two pages.

`_build_tariff_row` therefore sets `inline_price` when `len(price_rows) == 1`,
and the template renders the amount on the tariff's own row. `price_rows` is
still populated, so nothing that reads the context loses a price.

The lone row's label is dropped **only** when it is the flat band's name
(`_label_is_redundant`): "Einheitstarif" distinguishes a band from HT/NT, and a
tariff with no other band has nothing to distinguish. A fee's label names its
split key and a percentage row's label carries its formula, so both are kept
and render on the subtitle line — in the wide description column, where a
formula does not wrap mid-unit.

`Tariff.notes` moves to its own full-width row beneath, for the same reason.

Measured on a production ZEV (14 active tariffs, 3 carrying notes): 378 mm of
content over two pages became 263 mm on one.

### 8.2 Owner's note

`_build_template_context` sets `note` to the stripped `Zev.tariff_overview_note`
under `scope="valid"`, and to `""` under `scope="all"`. It is one note per ZEV,
whatever `as_of` is chosen. The template prints it in `.overview-note`, between
the meta band and the first category (or the empty state), escaped, without a
heading, untranslated, with line breaks kept (`white-space: pre-wrap`). It may
break across pages. An empty note renders nothing.

## 9. API contracts

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/invoices/invoices/tariff-overview/` | GET | `IsAuthenticated`, `HasZevAccess` | Returns `application/pdf` |

**View:** `TariffOverviewView(APIView)` in
`invoices/views_reports.py`, routed
in `invoices/urls.py` ahead of `router.urls` alongside the other report paths.

**Query parameters**

| Name | Required | Default | Validation |
|---|---|---|---|
| `zev_id` | yes | — | 400 when absent; 404 when unknown or malformed (`_get_authorised_zev`) |
| `as_of` | no | today | `date.fromisoformat`; 400 with `"as_of must be YYYY-MM-DD."` |
| `scope` | no | `valid` | One of `valid`, `all`; 400 otherwise |

**Responses**

| Status | When |
|---|---|
| 200 | `Content-Type: application/pdf`, `Content-Disposition: attachment; filename="tariff-overview-<as_of>.pdf"` |
| 400 | Missing `zev_id`, unparseable `as_of`, unknown `scope` |
| 401 | Anonymous |
| 403 | An owner naming another owner's ZEV |
| 404 | Unknown or malformed `zev_id` |

A ZEV with no tariffs in scope renders successfully with an empty-state line
rather than 404 — "no tariffs are configured" is a true and useful statement
about a ZEV, and a 404 would be indistinguishable from a bad id.

Reuses `_pdf_response(..., disposition="attachment")`.

## 10. Deferred decisions

| Decision | Taken | Revisit when |
|---|---|---|
| Participant access | Excluded — no reachable UI, contract covers their own tariffs | A participant-facing tariff view is asked for; would need a Reports-page card |
| Customisable `PdfTemplate` | No — consistent with the financial summary | An operator asks to rebrand it |
| Per-kWh summary total | No | After the first version ships; it is the number people compare and deserves its own thought |
| Audit event | No — like single-PDF annual statements and financial summaries; only the whole-ZEV annual-statement ZIP is audited (export-job events, ADR 0017) | Report downloads become auditable as a class |

## 11. Frontend

### 11.1 TariffActions

**File:** `frontend/src/features/tariffs/TariffActions.tsx` (the page header's actions; it was the toolbar beside the list's tabs)

- Optional props `onDownloadOverview?: (scope: TariffValidityFilter) => void`
  and `overviewBusy: boolean`.
- Renders a full-size `ActionMenu` (`compact={false}`) with `faFilePdf`,
  labelled `pages.tariffs.overviewPdf.action`, between the import and create
  buttons. Its items `pages.tariffs.overviewPdf.scope.valid` / `.scope.all`
  call `onDownloadOverview('valid' | 'all')`.
  `TariffsPage` asks for the date before downloading the valid one (§11.2).
- Present only when `onDownloadOverview` is passed — the same convention the
  import button already uses for "no single ZEV selected"
  (`frontend/src/pages/TariffsPage.tsx:240`).
- While busy, disabled (the menu's items) and labelled
  `pages.tariffs.overviewPdf.busy`.

### 11.2 TariffsPage

**File:** `frontend/src/pages/TariffsPage.tsx`

- `useMutation` over `downloadTariffOverview`, `onSuccess` → `downloadBlob`.
- The valid-date dialog shows the [ElCom comparison](2026-12-elcom-advisory.md)
  for its selected date at configured sites. The page comparison date is
  independent. No profile enters the PDF request. Choosing **All versions**
  downloads directly without a comparison or date parameter.
- The mutation takes the scope chosen at the download. It is not taken from
  the list: it is grouped Current · Upcoming · History rather than filtered, and
  "all" is what also adds every superseded version to the PDF.
- The "valid" item opens `OverviewDateDialog`
  (`frontend/src/features/tariffs/OverviewDateDialog.tsx`): a `CivilDateInput`
  preselected with the Swiss business date, whose value is sent as `as_of`, and
  an `OverviewNoteField` prefilled with the ZEV's note. On submit
  `saveOverviewNote` (`overviewNote.ts`) PATCHes `/zev/zevs/{id}/` only when the
  trimmed note changed, refreshes the ZEV list, and then the download starts. A
  failed save keeps the dialog open with the error and downloads nothing. For a
  read-only role the field is disabled, and hidden when there is no note.
  *Issue documents* on the Documents page shows the same field for a tariff
  overview and saves it the same way before issuing.
  "All versions" downloads directly and sends no `as_of`.
- On failure, `pushToast` with the existing error handling used by the import
  flow.

### API client functions

**File:** `frontend/src/lib/api/invoices.ts`

| Function | Method | Endpoint |
|---|---|---|
| `downloadTariffOverview()` | GET | `/invoices/invoices/tariff-overview/` |

The client returns `{ blob: Blob, filename: string }`. Use the server's
`Content-Disposition` filename so a request spanning Swiss midnight keeps
the PDF's effective date. If absent, use the requested `as_of` date or
the Swiss date when the request started.

No TanStack Query key: this is a download, not cached state.

### i18n

`pages.tariffs.overviewPdf.{action,busy,error,scope.valid,scope.all,note.label,note.hint,note.saveError,dialog.title,dialog.asOf,dialog.submit}` in all four locales
(`frontend/src/i18n/locales/{de,fr,it,en}.ts`). The existing dead-key guard
test covers them.

## 12. Backend translations

**File:** `invoices/tariff_overview_translations.py` —
`TARIFF_OVERVIEW_TRANSLATIONS: dict[str, dict]` keyed `de` / `fr` / `it` / `en`,
selected by `zev.invoice_language` with a German fallback, exactly as
`FINANCIAL_SUMMARY_TRANSLATIONS`.

Keys: `document_label`, `all_versions`, `vat_label`, `vat_not_registered`, `vat_registered`,
`vat_inclusive`, `vat_note_registered`, `vat_note_inclusive`, `valid_open`,
`valid_span`, `no_tariffs`, `unit_rp`, `unit_chf_month`, `unit_chf_year`,
`unit_percent`, `fee_per_metering_point`, `fee_shared_equal`,
`fee_shared_weight`, `footnote_multiband_base`, the dynamic-tariff keys
(`dynamic_average_label`, `dynamic_partial_label`, `dynamic_unavailable_label`,
`dynamic_future_label`, `footnote_dynamic_future`, `footnote_premium_future`,
`dynamic_reference_dates`, `dynamic_minimum`, `footnote_dynamic_average`,
`footnote_dynamic_partial`, `footnote_dynamic_unavailable`), the statutory
premium keys (`premium_reference_dates`, `premium_formula`, `quarter`,
`footnote_premium_average`, `footnote_premium_partial`,
`footnote_premium_unavailable`), and
`billing_modes` (a sub-dict over every `BillingMode` value, mirroring the
frontend's `billingModes` block).

Category labels are **not** duplicated here — they are read from
`INVOICE_TRANSLATIONS` so the overview and the invoice cannot drift.

### New shared band vocabulary

**File:** `invoices/band_labels.py`

```python
def band_recurrence(period, tr: dict) -> str:
    """``Mo–Fr, 07:00–20:00``. Empty when the band is unrestricted."""
```

Flat bands always return `""` here, including older bands with saved times
or weekdays. Their season stays in `band_description`.
For other bands, weekdays collapse into contiguous runs the way `month_ranges` collapses months,
and are omitted when the band covers all seven. A timed band shows its window.
A catch-all shows “all other hours” unless an unlabelled `band` already has
that name. An empty recurrence prints no parentheses.

Requires three new keys in `CONTRACT_TRANSLATIONS` (its docstring already says
the band vocabulary lives there because the contract needed it first):
`tariff_weekdays_short` (a 7-element list, Monday first),
`tariff_weekday_range` (`"{first}–{last}"`), `tariff_recurrence_join`
(`"{days}, {hours}"`). The existing
`ContractPdfTranslationParityTests.test_all_locales_have_identical_keys_and_structure`
enforces them across all four locales.

## 13. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Net prices printed without a VAT note under `inclusive` mode | High — participants compare against a bill and conclude they were overcharged | The note is unconditional, and `test_inclusive_net_note_reaches_the_rendered_page` extracts the text of a rendered PDF and asserts both that the string is present and that it precedes the first price. The other VAT tests read the context, which cannot see the note dropped from or moved within the template |
| Overview, contract and invoice name the same band differently | Medium — three documents describing one tariff in three vocabularies | All three go through `band_description()`; a test renders a contract and an overview for the same tariff and compares the labels |
| Percentage base disagrees with the contract | Medium | One extracted helper, called by both; the engine's per-timestamp resolution is documented as deliberate and footnoted |
| A missing or partial dynamic series is mistaken for a complete static rate | High | Bounded duration-weighted summary with explicit coverage status; unavailable tariffs and bases remain visible without a numeric claim |
| A ZEV with many tariffs produces an unreadably long table | Low | `break-inside: avoid` per tariff group and a repeating `thead`; no page cap |
| Shared fee read as a per-participant amount | Medium — off by the size of the ZEV | Row label states the split and names the `split_key` |
| Lifting the grid-base helper changes contract output | Low | Verbatim move; existing contract tests are the net |

## 14. Test plan

### Backend — `backend/invoices/test_tariff_overview.py`

**`TariffOverviewAccessTests`** (7 tests):

| Test | Asserts |
|---|---|
| `test_owner_downloads_own_zev` | 200, `Content-Type: application/pdf` |
| `test_admin_downloads_any_zev` | 200 for a ZEV the admin does not own |
| `test_owner_cannot_read_another_owners_zev` | 403 |
| `test_participant_is_refused` | 403 |
| `test_anonymous_is_rejected` | 401 |
| `test_zev_id_is_required` | 400 |
| `test_malformed_zev_id_is_404` | 404, not a 500 from the UUID field |

**`TariffOverviewParameterTests`** (5 tests):

| Test | Asserts |
|---|---|
| `test_as_of_defaults_to_today` | A tariff starting tomorrow is absent |
| `test_as_of_selects_the_version_in_force` | The 2025 version's price appears for `as_of=2025-06-01`, the 2026 one does not |
| `test_unparseable_as_of_is_400` | Error message names the expected format |
| `test_scope_all_includes_superseded_versions` | Both versions' prices in the text |
| `test_unknown_scope_is_400` | |

**`TariffOverviewContentTests`** (18 tests)

| Test | Asserts |
|---|---|
| `test_categories_appear_in_invoice_order` | Energy before grid fees before levies before metering |
| `test_empty_category_is_omitted` | A category with no tariffs prints no header |
| `test_every_band_of_a_multi_band_tariff_is_listed` | Three bands → three prices, none averaged |
| `test_band_labels_match_the_contract` | Same tariff rendered into both documents yields the same band label strings |
| `test_single_band_tariff_folds_onto_one_row` | `inline_price` set with amount `22.50` and an empty label (§8.1) |
| `test_multi_band_tariff_keeps_its_band_rows` | HT/NT tariff: `inline_price` is `None`, two `price_rows` |
| `test_inline_form_keeps_a_label_that_carries_information` | Folding drops only the flat band's name: a shared fee keeps its split wording and a percentage row keeps its formula |
| `test_context_carries_exactly_one_date` | `as_of_display` present; `generated_on_display`, `valid_at_display` and `tariff_count` absent |
| `test_seasonal_band_carries_its_season` | `Hochtarif (Okt–Mär)` |
| `test_prices_are_printed_in_rappen` | `22.50`, not `0.22500` |
| `test_shared_fee_names_its_split` | Split wording and `split_key` present |
| `test_percentage_row_matches_the_contract_figure` | Identical effective price in both documents |
| `test_all_versions_labels_expired_percentage_price_as_illustrative` | The expired row labels the amount as illustrative and shows the grid reference date. A future row without a grid base shows just the reference date note. |
| `test_percentage_base_spans_every_grid_category` | A grid sheet split across `ENERGY`/`GRID_FEES`/`LEVIES` gives 18.78, not the 8.84 an `ENERGY`-only base yields |
| `test_percentage_row_matches_the_contract_across_grid_categories` | The parity above, on that same multi-category sheet — the single-tariff case agrees under either predicate and cannot see the divergence |
| `test_multiband_grid_base_adds_the_footnote` | Footnote text present; absent for a single-band base |
| `test_a_two_band_percentage_tariff_prints_one_row_per_band` | An HT/NT-shaped pair of percentage bands (90%/60%) prints two rows, each at that band's own effective rate, not an average (SPEC-2026-percentage-tariff-bands §5.4) |
| `test_a_single_flat_band_percentage_row_matches_the_pre_band_row` | A single flat percentage band still prints exactly the pre-band formula row, with no band-label prefix |

**`TariffOverviewVatTests`** (4 tests):

| Test | Asserts |
|---|---|
| `test_inclusive_states_prices_are_net` | Net-price footnote present |
| `test_registered_states_prices_exclude_vat` | Excl.-VAT footnote and the VAT number |
| `test_not_registered_has_no_vat_footnote` | Neither footnote |
| `test_inclusive_net_note_reaches_the_rendered_page` | The `inclusive` net-price note is in the extracted PDF text and precedes the first price (§13's top risk) |

**`TariffOverviewDynamicTariffTests`** (11 tests): future date, unfetched, fetched-average,
floored and unfloored feed-in, statutory premium (formula instead of a floor,
the quarter named in every language, the partial footnote, no rate without the
quarter's reference price), and dynamic-base percentage cases; listed in
`2026-09-dynamic-tariffs.md` §12.

**`TariffOverviewEdgeTests`** (3 tests):

| Test | Asserts |
|---|---|
| `test_zev_without_tariffs_renders_an_empty_state` | 200 and the empty-state string, not 404 |
| `test_energy_tariff_without_periods_is_skipped` | No blank row, no crash |
| `test_output_is_pdfa` | XMP identification present, as `test_pdfa.py` checks |

**`TariffOverviewNoteTests`** (3 tests): the note is printed before the prices
with its line break and markup as text; `scope="all"` omits it; an owner can
save up to 1000 characters and no more. `zev/test_transfer.py` covers the archive
round trip, and `frontend/tests/tariff-overview-note.test.ts` (2 tests) that
only a changed note is saved.

**`TariffOverviewTranslationParityTests`** (1 test): all four locales carry
identical keys and identical `billing_modes` subkeys, mirroring
`ContractPdfTranslationParityTests`.

**Regression:** `backend/invoices/test_contract_context.py` must pass unchanged
after the grid-base helper is lifted out — that is the assertion that the move
was verbatim.

### Frontend — `frontend/tests/tariff-overview.test.ts` (4 tests)

Check both scope values, that the date goes with the valid overview only, and that the client uses the server filename when
the download crosses Swiss midnight.

### Frontend — `frontend/tests/tariff-actions.test.ts` (3 tests)

The actions carry no validity filter and offer the one primary action to a
writer and none to a viewer; the download is a full-size scope menu
(`aria-haspopup="menu"`, no `button-compact`) whose All item calls
`onDownloadOverview('all')`.

- Build and type checks: `npm run build`

### Acceptance criteria

- [x] An owner downloads a tariff overview from the Tariffs page after choosing the scope and, where shown, confirming the download
- [x] The PDF lists every tariff in force today, grouped by category in the
      invoice's order, with one row per price band
- [x] Band labels are byte-identical to the participation contract's for the
      same tariff
- [x] A percentage-of-energy tariff prints the same effective price as the
      contract
- [x] The ZEV's VAT treatment is stated on the document, and under `inclusive`
      the prices are explicitly marked net
- [x] Switching the page's validity filter to "all" produces a PDF including
      superseded versions
- [x] The document is PDF/A-3b and visually a sibling of the invoice
- [x] An owner's saved note is printed on the overview of valid tariffs only

## 15. Open questions

- **Does `as_of` need a picker?** The validity filter already answers "current
  or everything", and an arbitrary historical date is a rarer need than it
  sounds. The endpoint takes the parameter from day one, so a picker is a
  frontend-only addition if it turns out to be wanted.
- **Should the empty-state PDF exist at all**, or should the button be disabled
  when the ZEV has no tariffs? Rendering it is more honest for an archive
  ("on this date, none were configured") and costs one template branch.
