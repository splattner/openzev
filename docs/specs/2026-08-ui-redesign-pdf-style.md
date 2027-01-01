# Baseline Spec: UI redesign — print-parity design system

- Spec ID: SPEC-2026-08-ui-redesign-pdf-style
- Status: Implemented in [#470](https://github.com/splattner/openzev/pull/470). See [changes to the rollout plan](#14-deviations-from-the-phased-plan) and §15 for subsequent design changes.
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-08-23
- Target Release: post-1.8.0
- Related Issues: n/a
- Related ADRs: 0014, 0015, 0032 (one typeface and shared document anatomy, §15)
- Impacted Areas: backend | frontend | docs
- Source audit: `b7a1b75` (2026-08-22)

---

## 1. Problem and outcome

The app used a sky-blue theme while invoices and contracts shared a forest,
ink and paper palette. The browser's HTML preview could not reproduce
WeasyPrint pagination or the Swiss QR payment section.

The app and PDFs now share design tokens and chart colours. The template
editor previews draft PDFs and invoice detail embeds the stored file.
[ADR 0014](../adr/0014-print-parity-and-ui-tokens.md) records the decisions.
[ADR 0032](../adr/0032-one-visual-language-for-screen-and-documents.md)
later aligned typography and document layout elements (§15).

---

## 2. Scope

| Area | Scope |
|---|---|
| Tokens | One source for screen and print, five generated files, CI checks and shared chart colours (§4). |
| PDFs | Admin draft previews, stored invoice PDFs and delivered participant documents (§6). |
| UI | Forest sidebar, keyboard focus, tables, cards, forms, dialogs, status pills and notices (§§5, 7, 15). |
| Components | Mantine replaces MUI widgets and date pickers. TanStack Table replaces both MUI grids (ADR 0015). |
| Visual review | Regenerate the guide screenshots and check the rendered PDFs (§12). |

React, WeasyPrint PDF/A-3b and standalone `PdfTemplate` overrides remain
in place. Dark mode, per-ZEV branding and a separate HTML invoice view
are out of scope.

---

## 3. Actors, permissions, and ZEV scope

The redesign added no roles. Access to live documents follows the
[ZEV access model](../adr/0027-per-zev-access-grants.md). Delivered copies
follow the [participant inbox spec](2026-11-participant-document-inbox.md).

| Access | PDF template preview and administration | Invoice and contract PDFs |
|---|---|---|
| Platform admin | Yes, across the platform | All ZEVs |
| ZEV manager or viewer | No | Read within the ZEV. Only managers and admins can generate invoice PDFs or issue contracts. |
| Participant without a grant | No | Delivered invoices in My documents. The contract endpoint can also serve the latest issued version for the caller's own in-scope participation. |
| Anonymous | No | No access to these authenticated endpoints |

`_AdminTemplateView` requires `IsAdmin` for preview and for
`GET/PATCH/DELETE` under `/api/v1/invoices/invoices/` at `pdf-template/`,
`contract-pdf-template/`, `annual-statement-pdf-template/` and
`credit-note-pdf-template/`. Preview uses synthetic sample data (§6.1).

---

## 4. Data model and file model

The redesign required no Django model changes or migrations.

### 4.1 `design/tokens.json` (single source of truth)

The [token source](../../design/tokens.json) uses these top-level keys.

| Key | Value | Notes |
|---|---|---|
| `primitives` | `object` | Named hex colours shared by the frontend and PDF stylesheets. The chart palette has its own hex values in `charts`. |
| `semantics` | `object` | Each semantic name refers to a primitive, e.g. `"--app-bg": "var(--canvas)"`. |
| `themes` | `object<string, object>` | Currently empty. The generator emits `semantics` on `:root`. Each alternate `[data-theme]` map can override existing semantic names with references to existing primitives. |
| `fields` | `object` | Frontend-only `--field-*` values for height, typography, radius, insets and gaps. Dimension or unitless literals only. |
| `spacing` | `object` | Frontend-only layout lengths (`--space-8/12/16/24` → `0.5/0.75/1/1.5rem`). Suffixes give the pixel equivalent at a 16px root; the generator rejects a value that does not match its suffix. |
| `fontSize` | `object` | Frontend font sizes. `--font-size-N` equals `N / 16` rem, where `N` is a positive integer. |
| `radius` | `object` | `--radius-xs/sm/md/lg/xl` (`0.375rem` → `1rem`) + `--radius-pill` `999px`. Dimension literals; frontend-only, like `fields` |
| `shadow` | `object` | `--shadow-sheet` (hairline lift), `--shadow-raised`, `--shadow-overlay`. Each value is offsets plus `rgba()` layers (no hex, no `var()`); frontend-only |
| `charts` | `object` | Resolved colours and series palettes for screen charts and PDF SVGs. Each output takes the entries it needs (§4.3). |
| `type` | `object` | `fontFamily.screen` starts with `'Inter Variable', Inter`. `fontFamily.print` is `Inter, "Helvetica Neue", Helvetica, Arial, sans-serif` (ADR 0032). Both stacks must be nonempty strings without `;{}<>`. The generator emits `--font-sans`, `--font-print` and `_CHART_FONT_FAMILY`. |

[Section 8](#8-shared-pdf-design-language-binding-reference) maps primitives
to their hex values, PDF uses and screen aliases. The generator writes
primitives to both stylesheets. Only the screen gets semantic aliases.

Stylelint bans hex in frontend CSS outside `tokens.css`. The
[colour sweep](../../scripts/check-frontend-hex.mjs) checks hex and colour
functions in frontend CSS/TS/TSX, backend HTML/CSS templates and invoice
Python. It skips generated files, invoice `test_*.py` files and migrations.
A [`path@alpha` entry](../../scripts/hex-migration-allowlist.json) permits
`rgba()` and `hsla()` for neutral scrims and shadows. It still blocks hex,
`rgb()` and `hsl()`.

### 4.2 Generated outputs (committed, produced by `scripts/generate-tokens.mjs`)

Regenerate all five files after a token change.

| File | Consumes | Consumed by |
|---|---|---|
| `frontend/src/styles/tokens.css` | `primitives + semantics + fields + spacing + fontSize + radius + shadow` → `:root` map, plus `--font-sans` from `type.fontFamily.screen`. `themes` supplies alternate `[data-theme]` maps when a second theme ships. | Imported by `frontend/src/styles/index.css` in the `tokens` layer. |
| `frontend/src/styles/generatedTheme.ts` | Ten brand primitives from `--brand-pale` to `--brand-ink`, including `--brand-step-5` at index 5. Mantine uses `primaryColor: 'brand'`, `primaryShade: 6` (`--brand-mid`) and `type.fontFamily.screen`. | `frontend/src/lib/mantineTheme.ts` extends `generatedTheme` for `MantineProvider` in `main.tsx`. |
| `frontend/src/lib/chartTokens.ts` | Screen colours and series palettes from `charts` as resolved literals | Dashboard and metering charts, tariff history, annual reports, feasibility charts, energy flow, raw metering and building footprints in `BuildingMapLayer` |
| `backend/invoices/generated_chart_tokens.py` | PDF chart colours from `charts` and `_CHART_FONT_FAMILY` from `type.fontFamily.print` | `invoices/pdf_charts.py` and `invoices/annual_statement.py` set the font on their SVG roots. |
| `backend/templates/pdf/_tokens.css` | `primitives` and `--font-print` from `type.fontFamily.print` | `shared_pdf_base.html` includes `pdf/_tokens.css` inside its `<style>` block. Body and page metadata use `var(--font-print)`. |

Run `node scripts/generate-tokens.mjs` from the repository root after editing
the source. Both generation and `--check` validate the schema and require
strictly decreasing relative luminance across the ten brand shades.
`--check` compares the five expected files with the committed outputs
without writing them. [Token tests](../../design/tokens.test.mjs) cover
inverted shades in both modes and equal adjacent shades in `--check`.

### 4.3 Chart token parity

Chart colours are literals. TypeScript drops the leading underscore from
the Python names below. Only Python exports `_CHART_BG` and
`_CHART_LABEL_ON_FILL`. Each series palette requires at least six
colours. Recharts defaults live in `frontend/src/lib/chartTheme.tsx`.

```python
_CHART_LOCAL = "#a58640"   # local energy and production
_CHART_GRID  = "#164557"   # slate-blue: grid
_CHART_INK   = "#0f172a"   # = --ink
_CHART_MUTED = "#64748b"   # = --muted
_CHART_GRIDLINE = "#e8edeb"
_CHART_AXIS  = "#94a3b8"
_CHART_BG    = "#fbfcfb"   # = --chart-surface
_CHART_LABEL = "#334155"   # = --ink-soft
_FLOW_LOCAL_CONS = "#5c4718"   # own-use lines over local bars
_FLOW_GRID_EXP   = "#132b1a"   # deep forest: feed-in
PROD_COLORS  = ["#a58640", "#7d6229", "#b0893a", "#8c6f2f", "#957637", "#5f4a1d"]   # each ≥3.2:1 on white
CONS_COLORS  = ["#a4553a", "#6a5a8c", "#8c4f6b", "#2f8a83", "#3b5b92", "#2e6f8e"]   # bluish hues last, away from grid
_OTHERS_COLOR = "#64776d"   # energy-flow "Others" node
NEGATIVE_COLOR = "#dc2626"
_DIVERGING_POSITIVE = "#1f5c3a"   # positive half of the forest/red diverging pair
_CHART_LABEL_ON_FILL = "#fff"   # white labels on grid bars
# CHART_RATIO = "#0f172a" (TS only)
# AXIS_COLOR = "#9ca3af", ANNOTATION_COLOR = "#6b7280" (TS only)
# CHART_CONSUMPTION = "#1f5c3a" (TS only)
```

| Use | Key in `charts` |
|---|---|
| Local energy, production, metering OUT and HT tariffs | `local` |
| Grid and NT tariffs | `grid` |
| Metering IN and consumption | `consumption` |
| Energy flow | Cycle `prodColors` and `consColors` by index. Use `local` for local consumption and `othersColor` for grouped consumers. |
| Feed-in, own use and percentage lines | `flowGridExp`, `flowLocalCons` and `ratio` respectively |
| Metering data quality | `divergingPositive`, `local`, `negativeColor` |
| Fair-price band | `muted` at 12% opacity |

Series need 3:1 contrast on white. `local` reaches 3.45:1 on white,
3.01:1 against `grid` and 4.38:1 against `flowGridExp`. Dashboard lines over bars
use `.chart-line-halo`. Default Recharts legends and tooltip items use
`--text-body`. The cash-flow tooltip colours the amount by sign.

Annual statements use `local` and `grid` bars, `muted` ticks, `label` text
and `gridline` rules. Invoices use `ink` labels on local bars and
`labelOnFill` on grid bars.

### 4.4 `frontend/src/styles/` contracts retained

The [management-page CSS contracts](2026-04-frontend-management-page-design.md#42-css-contracts) define the shared layout, cards, buttons and actions. Use `Badge` for status pills and `IssueText` for actionable problems.

---

## 5. Design philosophy (binding constraints on the implementation)

### 5.1 Shared and print-specific design

The app and documents share Inter, the palette, chart colours, header
rules, forest headings, figure tiles, status pills and table labels
([ADR 0032](../adr/0032-one-visual-language-for-screen-and-documents.md),
§15). Screen typography and interactions follow §7. Page geometry, running
headers and footers, and the Swiss QR payment section stay in the PDFs.

### 5.2 Gold usage (WCAG AA)

`--gold` (`#bfa05a`) has 2.5:1 contrast on white, below the AA thresholds
of 4.5:1 for normal text and 3:1 for large text.

- Use gold for decoration or behind dark text. Convey state in words.
  Use `--warning-800` for warning text on light backgrounds.
- Gold meets AA for normal text on `--brand-deep` (6.08:1) and
  `--brand-ink` (7.18:1). The screen design reserves gold text for dark
  surfaces at 16pt or larger, or 14pt or larger at weight 700.
- In `invoice_pdf.html`, the savings bar uses gold fill and
  `.savings-row.highlight .numeric` uses gold text at 9pt/900
  on the `--brand-deep` amount card.

### 5.3 Screen quality bar (review checklist on every PR)

- Put filters on the left and the primary action on the right below
  the page title and description.
- Use sage sidebar text on the forest gradient. The active row uses
  `--sidebar-active` and `--brand-deep` text at weight 600 (§15.2).
- End the page header with a hairline and short `--accent-rule` segment.
  On tabbed pages the tab strip carries the rule. Use plain forest headings
  for sheet titles.
- Check keyboard focus on native and Mantine controls. The global
  `:focus-visible` rule uses `2px solid var(--focus-ring)` with a default
  2px offset. Sidebar links and tabs draw the ring inside their scrolling
  area.
  The programmatically focused `.content-main` and `.page-header h1`
  suppress the outline.

---

## 6. API contracts

### 6.1 PDF template preview — PDF output (admin-only)

`POST /api/v1/invoices/invoices/preview-pdf-template/` maps to
[`PdfTemplatePreviewView`](../../backend/invoices/views_templates.py).
It inherits `permission_classes = [IsAdmin]` from `_AdminTemplateView`.
Preview writes no `PdfTemplate` row and records no success or denial audit
event. `PdfTemplateView` audits updates, resets and authenticated denials.

| Field | Type | Behaviour |
|---|---|---|
| `content` | string | Required. Missing, non-string or blank input returns 400 with `Template content is required.` Preview and PATCH both enforce `MAX_TEMPLATE_CHARS` (500,000). Oversized input returns 400 with `Template content exceeds the 500000-character preview cap.` for preview or `Template content exceeds the 500000-character cap.` for PATCH. |
| `template_type` | string | Defaults to `invoice`. Also accepts `contract`, `annual_statement` and `credit_note`. Other values return 400 with `Unsupported template type.` |
| `output` | string | The first nonempty value wins in this order — request body, `?output=` query parameter, default `html`. Accepts `html` and `pdf`. Other values return 400 with `Unsupported output format.` |

**Rendering and validation**

- `_render_with_sample_context` takes its builder from `PDF_SAMPLE_CONTEXTS`
  in `field_catalog.py`. The builders in
  [`template_context.py`](../../backend/invoices/template_context.py) are
  `build_sample_invoice_context`, `build_sample_contract_context`,
  `build_sample_annual_statement_context` and
  `build_sample_credit_note_context`. The invoice sample supplies
  `unit_label` and `invoice.zev.invoice_language`. The
  [contract sample](2026-08-contract-pdf-redesign.md#9-sample-preview-context)
  supplies `tr.payment_terms_unit` and sets `is_preview` so missing notes
  can display `local_tariff_note_placeholder` and `additional_placeholder`.
- Preview renders the submitted Django `Template` against the sample
  `Context`. Unknown output variables render empty. A template exception
  returns `400 {"error": "Template rendering error: …"}`. PATCH uses the
  `strict-validation` engine and rejects unknown output variables via
  `string_if_invalid`. Variables used only in control flow can escape that
  check. PATCH does not run WeasyPrint.
- HTML returns `200 {"html": "…"}`. PDF passes the rendered HTML to
  [`render_pdf`](../../backend/invoices/pdf_render.py) and returns
  `200 application/pdf` with `Content-Disposition: inline; filename="preview-{template_type}.pdf"`.
  The view falls back to the default DRF renderer when `Accept: application/pdf`
  would otherwise cause a 406. A renderer exception returns
  `500 {"error": "PDF rendering failed."}`. The server log records the
  exception class and bounded frame locations.
- Preview and issued documents share the WeasyPrint PDF/A-3b pipeline,
  including XMP, sRGB OutputIntent and font subsets. Content depends on the
  submitted draft, data, timestamps and IDs. `ALLOWED_URL_PROTOCOLS` limits
  WeasyPrint's `URLFetcher` to `data:` URIs on both paths. Local files,
  relative file references and network resources cannot load. WeasyPrint
  logs a rejected resource and renders without it.

See [§7.7](#77-pdfpreview-component-and-object-url-lifecycle) for preview refreshes and error handling.

### 6.2 Invoice detail — embed the real PDF

[`InvoiceDetailPage`](../../frontend/src/pages/InvoiceDetailPage.tsx) loads
`GET /api/v1/invoices/invoices/{id}/`. The header identifies the invoice,
status, participant and period. Totals in CHF and local, grid and feed-in
quantities in kWh sit above the document. The PDF supplies the line items.

- When `InvoiceSerializer.pdf_url` is present, `fetchInvoicePdfBlob` fetches
  the authenticated file (§6.3). `usePdfObjectUrl` supplies a local URL to
  `PdfPreview` (§7.7). A failed fetch offers Retry. Opening a new tab fetches
  the file independently. The iframe uses the blob URL because it cannot
  attach an authorization header to a navigation.
- When the file is missing, `canWriteInvoice` shows Generate PDF for admins
  and for managers whose ZEV is enabled. The action calls
  `POST /api/v1/invoices/invoices/{id}/generate-pdf/` (`IsAuthenticated` and
  `HasZevAccess`). On success the server returns `{ pdf_url }` and the page
  refetches invoice detail. On failure it shows a translated error.

**Participant annual documents**

`ReportsPage` mounts [`ParticipantYearDocuments`](../../frontend/src/features/reports/ParticipantYearDocuments.tsx)
for issued copies from the inbox (§7.11). See [inbox §7.3](2026-11-participant-document-inbox.md#73-participant-pages-on-the-inbox-phase-6b)
for the year and document choices. `YearPreview` resets on user, ZEV or
year change. It keeps the same panel mounted when a second type arrives.
A single preview is a labelled group. With both types, the panels belong
to a tab list. Each `AnnualDocumentPanel` keeps its own `usePdfObjectUrl`
state above `AppTabs.Panel`. First selection loads the PDF, revisits and
download actions reuse it, and retry reloads only the failed document.
Admins, managers and viewers have the [annual ZEV report](2026-09-annual-zev-report.md),
tax overview, [billed electricity costs workbook](2026-03-invoice-lifecycle-and-communication.md#billed-electricity-costs-workbook) and whole-ZEV ZIP export.

The participation contract remains a separate download through
`GET /api/v1/zev/participants/{pk}/contract-pdf/`. Embedding it is deferred.

### 6.3 Authenticated invoice PDF download

`GET /api/v1/invoices/invoices/{id}/pdf/` maps to
[`InvoiceViewSet.download_pdf`](../../backend/invoices/views.py).
It requires `IsAuthenticated` and streams `Invoice.pdf_file` as
`application/pdf` via `FileResponse`. Anonymous requests return 401.
An empty `pdf_file` or an out-of-scope invoice returns 404. The scoped
queryset allows admins and callers with view access to the invoice's ZEV.
`participant_path = None` means a participant link alone grants no access,
even after sending. Participants download the delivered copy from My documents.

---

## 7. Frontend

### 7.1 Approach

Extend the shared [management-page components](2026-04-frontend-management-page-design.md#41-shared-components) and CSS contracts (§4.4). Mantine provides date pickers, comboboxes and overlays. TanStack Table powers the shared `DataTable`.

### 7.2 Token sweep

The [original redesign](https://github.com/splattner/openzev/commit/a26a27ac82be3d6fe5afa607c1b94b9547b50e6c)
replaced the sky theme, gradients and slate sidebar with generated tokens.
Today `styles/index.css` loads the token layer before base, layout and
component styles. The page uses `--app-bg`, the sidebar a forest gradient
through `--sidebar-bg` (§15.2) and primary buttons `--brand-deep`. See §5.3
for keyboard focus.

### 7.3 Typography

The app loads Inter Variable with optical sizing from
`@fontsource-variable/inter/opsz.css` (`--font-sans`). Documents use
Inter from Debian's `fonts-inter` (`--font-print`). The Swiss QR payment
section keeps Liberation Sans via `qrbill` (§15.1).

| Role | Size | Treatment |
|---|---|---|
| Page title | `--font-size-28`, `--font-size-24` at ≤640px | 700, `-0.025em` tracking, `--text-heading` |
| Page description | `--font-size-15` | `--text-body`, up to 76ch |
| Page kicker | `--font-size-11` | 650, `0.1em` tracking, uppercase, `--accent-rule` |
| Form dialog title | `--font-size-18` | 650 |
| Sheet title | `--font-size-16` | 650, `--text-heading` |
| Body | `--font-size-15` | 400 |
| Field label | `--field-label-size` | 550, `--text-body` |
| KPI and table label | `--font-size-11` | 650, uppercase |

- Use shared sizes where they fit the role. Field tokens define form typography.
  Glyphs, fluid figures, dense grid labels, and public invoice documents can
  use dedicated sizes.
- Use `tabular-nums` for quantities and money. Identifiers use proportional
  numerals to avoid widening Inter's hyphen.
- In the app and default PDFs, use `MWST` for German VAT labels. Join a displayed
  percentage to its sign with a nonbreaking space (U+00A0) in every language.
  In PDF tiles this space replaces the usual unit margin. `formatPercent`
  preserves trailing zeros on decimal strings unless the caller specifies
  precision. `formatPercentFigure` leaves the sign to `StatCard`.
- Show missing non-monetary figures as an em dash (`—`) alone. Zero remains a
  value, including `0 %` and `0 B`. Keep signs, ranges, input placeholders,
  user text, stored line descriptions and machine-readable exports intact.
- Management page titles use `PageHeader` (`h1`), outside data/scope state
  branches. Embedded views inherit the host title; see the management-page
  reference spec for the shell contract.

### 7.4 Tables

Plain tables (`.page-stack table`) and `frontend/src/components/DataTable.tsx`
(TanStack Table) share the rules in `table.css`.

- **Header:** sticky cells on a `--brand-deep` band, with matching bottom border and white uppercase labels (`--font-size-11 / 650 / 0.05em`). Sort buttons inherit the label styling and use a white focus ring on dark headers. Document line-item tables and `.participant-table` use the same band; the raw metering grid keeps its light header. Fractional-pixel seam handling lives in `table.css`.
- **Rows:** `2.75rem` (44px), `--font-size-14`, `--border-default` separators
  except under the last row. Hover and keyboard focus within a row use
  `--surface`. The participant table
  also uses `--surface` for selection with a 3px `--brand-mid` inset on the
  first cell. Right-align quantities and money with tabular numerals.
  DataTable uses `0.75rem` horizontal cell padding and keeps `td code` on one line.
- **Sheet alignment:** tables meet the sheet's sides, and its top/bottom edges when they open/close the sheet. Outer-cell text aligns with sheet headings. Corners match the sheet at its outer edges and remain square within it. A nested final table opts into bottom alignment with `.sheet-table-body`; do not infer that intent from an unclassed wrapper. Document scrollbars meet the panel's bottom above the hidden phone cards. The margin and corner rules live in `sheet.css` and `DocumentCards.css`.
- **Scrolling:** wide tables stay inside `.table-scroll`. Its height is bounded; headers stick within that scrollport, while page scrolling moves the panel as a whole. ZEV, account, VAT and feature lists use this shared wrapper.
- **Card sorting** follows the [responsive-table contract](2026-04-frontend-management-page-design.md#72-information-architecture-rules). A native selector replaces header buttons above the cards and preserves the active order. Tariff category headings stay visible. Card dividers span the sheet and content keeps the sheet inset.
- Row actions (`td > .button`, `.actions-cell-content > .button`): a primary action renders as a forest outline, a destructive one quiet (paper, `--danger-700` text, red tint on hover); only the page's own primary action is solid (§15).

### 7.5 Cards and chrome

[`StatCard`](../../frontend/src/components/StatCard.tsx) mirrors a PDF
`.kpi-card`. The uppercase label hyphenates. The figure and optional hint
align across a row.

- **Value** — Put `currency` before the figure and `unit` after it, separated
  by nonbreaking spaces. A null value or an em dash from a unit or currency formatter
  shows an em dash alone. Only strings without either affix wrap
  (`.stat-figure--text`).
- **Interaction** — A static tile can show supplementary `info` on hover,
  focus or tap. With `onPress`, use a native button with `aria-pressed`,
  inline content, a selection outline and the shared focus ring. Hover adds
  `--shadow-raised` to unselected buttons without moving them. Omit the
  info button.
- **Emphasis** — Use at most one flat forest `accent` tile per view, with
  white figures and `--brand-accent` labels. It excludes `tone` and `flat`.
  Severity tones colour the value. The PDF accent, invoice amount and
  contract tariff cards avoid gradients and shadows to prevent print seams.
- **Layout** — `.stat-grid` uses `repeat(auto-fill, minmax(min(100%, 150px), 1fr))`
  (220px for `.stat-grid--wide`). In `.stat-grid`, `.kpi-row` and `.grid`,
  each tile spans three subgrid rows. The value line is the size container
  for `clamp(1.125rem, 16cqi, 1.625rem)`.

`LoginPage` places the sign-in or MFA form beside the logo, optional
registration action and decorative solar village. Recovery sits beside the
password label. Tab moves from email to password to recovery. At 45rem and
below the logo moves above the form and the lower panel appears only when
registration is enabled. Forced colours hide the illustration. The footer
follows the sheet in document flow.

Verification, password recovery, email change, OAuth callback, sign-in links
and participant onboarding share a centred `.card.verify-card` inside `main`.
Titled steps use one 24px `h1`. Pending link and callback messages use
`role="status"`. When a link resolves in place, focus the next heading or
MFA input unless an alert announces the error.

### 7.6 Date pickers

`CivilDateInput` wraps Mantine's `DatePickerInput` and passes plain `YYYY-MM-DD` dates without a JavaScript `Date` round trip. `DateLocaleProvider` passes the active language to Mantine's `DatesProvider`. The five original conversions are listed in §10. See [ADR 0026](../adr/0026-swiss-civil-time-for-billing.md) for civil dates.

`PeriodSelector` stays in the viewport and scrolls internally without moving
the page. On narrow screens, presets stack above the calendar. Keyboard focus
stays visible on opening and resizing. Escape closes the picker and returns
focus to the trigger. Covered by `frontend/screenshots/period-layout.spec.ts`.

### 7.7 PdfPreview component and object-URL lifecycle

**Files:** `frontend/src/components/PdfPreview.tsx` (presentational iframe/link + opt-in action row) and `frontend/src/lib/usePdfObjectUrl.ts` (authenticated blob lifecycle used by invoice detail and the participant annual documents).

```tsx
interface PdfPreviewProps {
  src: string | null        // object URL — all callers blob-fetch (auth- and disposition-safe)
  title?: string
  height?: string           // default "72vh"
  openInNewTabFetcher?: () => Promise<Blob>  // blob supplier for the new tab (fetch or already-loaded)
  actions?: ReactNode       // opt-in row above the viewer beside the new-tab link
}
```

- `PdfPreview` renders an object-URL iframe in `.pdf-frame`. With `actions`, Download and Open in new tab appear above it; otherwise Open stays below. The caller owns fetching and URL cleanup.
- `usePdfObjectUrl(fetcher, enabled)` returns `{url, blob, loading, error}`. It rejects declared non-PDF types, clears stale state when the fetcher changes, aborts superseded browser requests, and revokes URLs on replacement, disable, or unmount.
- `openInNewTabFetcher` supplies a fresh or cached blob. `PdfPreview` reserves the tab during the click, then navigates it to a separate object URL, revoked after 60 seconds. A failed fetch falls back to `src`.

**Editor**

[`AdminPdfTemplatesPage`](../../frontend/src/pages/AdminPdfTemplatesPage.tsx)
uses `previewPdfTemplateBlob(content, templateType, signal?)` (§7.11).
The first nonblank preview renders immediately. Later automatic renders
wait 700 ms and run only in PDF preview mode. Editing and viewing source
make no preview requests. Source shows the draft as escaped text in a
`<pre>`. A manual render button uses the same `renderPreview` callback.

Each request aborts its predecessor and increments a revision counter.
Only the latest response can replace the frame. Errors recheck cancellation
and revision after decoding the response blob. During a refresh the last
successful PDF stays visible with a rendering indicator. The editor revokes
the previous object URL ten seconds after replacement. On unmount it aborts
pending work and revokes the active URL.

### 7.8 Visual review

Review the working pages with the [guide screenshots](../../frontend/screenshots/README.md).
The planned mockup routes never shipped (§14).

### 7.9 Routes and query keys

| Page | File | Route | Query key | Behaviour and mutations |
|---|---|---|---|---|
| Dashboard | `frontend/src/pages/DashboardPage.tsx` with role views in `frontend/src/features/dashboard/` and cards in `frontend/src/components/dashboard/` | `/dashboard` for active roles (Energy balance for ZEV roles), also `/` for participants | `queryKeys.metering.dashboardSummary({…})` and `queryKeys.metering.hourlyProfile(…)` | Read-only. See [Dashboard](#dashboard). |
| [Analysis](2026-12-analysis-page.md) | `frontend/src/features/analysis/AnalysisPanel.tsx` inside `DashboardViews` | `?tab=analysis` on Energy balance or Dashboard | `queryKeys.metering.analysis(zevId, …)` per scope, period and granularity | Read-only comparisons, recorded ZEV feed-in or personal source mix, heatmap and monthly trend |
| [Savings](2026-12-participant-savings.md) | `SavingsPanel` inside `DashboardViews` | `/dashboard?tab=savings` with a live personal link or management access | `queryKeys.metering.savingsOptions(userId, managed, range)` and `queryKeys.metering.savings(userId, params)` | Load choices on entry, estimate on submit |
| Reports | `frontend/src/pages/ReportsPage.tsx` | `/reports` (`/billing/statements` redirects here) | `queryKeys.invoices.annualReport(zevId, year)` and `['annualStatementExport', 'latest', zevId, year]` for the ZEV view | `ScopeGuard` wraps both views. The ZEV view shows `AnnualReportSection` with [section CSV downloads](2026-09-annual-zev-report.md#section-csv-downloads), the `downloadFinancialSummary` card, `AncillaryCostsCard` and `AnnualStatementsExportCard`. The year selector is disabled during the tax download or while the ZIP job is queued or running. |
| Participant statement | `frontend/src/features/reports/ParticipantYearDocuments.tsx` in `ReportsPage` | `/me/statement` and the participant view of `/reports` | `queryKeys.inbox.list('mine', { kinds: ['annual_statement', 'financial_summary'] })` | Read-only. The selected year and community determine the available documents. Tabs appear only for two document types (§6.2). |
| Invoices list | `frontend/src/pages/InvoicesPage.tsx` (`InvoicesContent` shared with Billing hub) | `/billing/invoices` | `queryKeys.invoices.periodOverview(...)` = `['invoices', 'period-overview', zevId, periodStart, periodEnd]` (`lib/api/queryKeys.ts`) | `generate/approve-all/send-all` invalidates period-overview. `useAncillaryCostsDownload` uses the selected range independently of the CSV. |
| Invoice detail | `frontend/src/pages/InvoiceDetailPage.tsx` | `/billing/invoices/:invoiceId` | `queryKeys.invoices.detail(invoiceId)` = `['invoices', 'detail', invoiceId]` | `generate-pdf` → refresh `pdf_url`. `fetchInvoicePdfBlob` → `usePdfObjectUrl` → `PdfPreview`. |
| Template editor | `frontend/src/pages/AdminPdfTemplatesPage.tsx` | `/admin/templates/pdf` (alias `/admin/pdf-templates`) | `queryKeys.admin.invoicePdfTemplate()`, `.contractPdfTemplate()`, `.annualStatementPdfTemplate()`, `.creditNotePdfTemplate()` → `['admin', 'pdf-template', key]` with `invoice`, `contract`, `annual-statement`, `credit-note` respectively | `previewPdfTemplateBlob` → object URL (§6.1) |

Dashboard, Metering and invoice period URL state share `useBillingPeriodParams`
(consumer policies are documented in the management-page reference §4.1).
Dashboard accepts canonical period deep links. Community or interval changes
reset to the current billing period on Balance / Overview and to the last 28
closed Swiss days on Analysis. Savings defaults to the previous billing period.
Managed period requests wait for the ZEV record.
Metering preserves custom and legacy ranges, and resolves the URL meter against
the loaded current-scope list before querying it. Invoice URLs accept historical
ranges from community start; their default remains the previous complete period
bounded by the first aligned period. Shared URL navigation retains unrelated
query parameters/hash and the hubs' existing history/mounting contracts.
Invoice lists reuse `InvoicePresentation` cells and links, translated
missing-day plurals and labelled PDF controls. The period and admin tables
name the currency in the amount header (`Total (CHF)`) and show the bare
amount (`114.94`); the period rows set CHF inline only in card mode, where
that header is hidden. The documents list also uses bare amounts in the
table and inline currency on cards. Missing or invalid amounts show `—`
in both layouts.
Row models, permissions, workflow eligibility and pagination stay with each
list.

#### Dashboard

`DashboardPage` is read-only. The period selector and analytics wait for
the selected ZEV's `billing_interval` or the membership's `zev_billing_interval`.
`ScopeGuard` shows a KPI skeleton while resolving the role. The header
names the selected community and identifies viewers.

[`DashboardViews`](../../frontend/src/features/dashboard/DashboardViews.tsx)
shares the period and any participant filter between the default tab and
[Analysis](2026-12-analysis-page.md). Analysis replaces the hour, day
(default) or month resolution selector with a comparison filter.

Savings shares the explicit period and identifies the account's live
participations by consumption site. Admins and managers see names alongside
sites and can select another current participant for an official-only
comparison, independent of the balance filter. Both bodies suspend
balance and hourly requests on Savings. The price picker shows each year's
CHF/kWh rate alongside a description, profile code and annual consumption
for ElCom examples. Savings flags incomplete months and shows monthly costs
and savings with a total for multi-month periods. Disclosures reveal kWh,
solar details and, on narrow screens, the higher local share comparison.

- [`ManagementDashboardBody`](../../frontend/src/features/dashboard/ManagementDashboardBody.tsx)
  shows Energy balance. The five KPIs always cover the whole ZEV. Selecting
  a participant highlights their flow, filters the balance timeline and
  enables the hourly profile. The filter defaults to everyone and resets
  when the community changes. Repeated names use the same
  [meter details](2026-12-analysis-page.md) in the filter, table and charts.
  The energy flow chart makes room for wrapped names and kWh values on
  adjacent small bars by increasing their spacing and the chart height as
  needed, keeping a common scale for flow thickness.
  The filter and Savings share `WrappingSelect`, a native select with a
  wrapping display of the selected label hidden from assistive technology.
  The participant table supports keyboard
  selection by name and preserves selection across sorting and pagination.
- [`ParticipantDashboardBody`](../../frontend/src/features/dashboard/ParticipantDashboardBody.tsx)
  shows Overview without a participant filter. Personal readings and weighted
  community shares feed the four consumption KPIs and `ConsumptionSplitCard`.
  Behind-meter generation replaces the from-ZEV percentage with a dash and
  a hint. `EnergyFlowCard` groups the account's consuming participations.
  Summary and profile requests specify a ZEV only for multi-community accounts.

Both views offer a retry when the summary fails. `HourlyProfileSection`
loads independently, hides empty results and retains cached data on refresh
failure. Retry refetches only the profile and keeps focus in the section.

### 7.10 TypeScript types

In `frontend/src/types/api.ts`, `PdfTemplateResponse` includes `template_name: string`, `content: string`, `is_customized: boolean`, `is_stale?: boolean`, `detail?: string` and `fields: TemplateFieldGroup[]`. `PdfTemplateMutationResponse` omits `fields` and requires `detail`. The editor retains the field catalog across mutations. `PdfPreviewProps` lives in `frontend/src/components/PdfPreview.tsx` (§7.7).

### 7.11 API client

The [invoice client](../../frontend/src/lib/api/invoices.ts) and [inbox client](../../frontend/src/lib/api/inbox.ts) use paths relative to `/api/v1`.

| Function | Method | Endpoint | Behaviour |
|---|---|---|---|
| `previewPdfTemplateBlob(content, templateType, signal?)` | POST | `/invoices/invoices/preview-pdf-template/` | Sends `output: "pdf"`, requests a blob with `Accept: application/pdf` (§6.1). |
| `fetchInvoicePdfBlob(invoiceId, signal?)` | GET | `/invoices/invoices/{id}/pdf/` | Authenticated blob. The signal cancels superseded requests. |
| `generateInvoicePdf(invoiceId)` | POST | `/invoices/invoices/{id}/generate-pdf/` | Used when `pdf_url` is null. |
| `downloadAnnualStatement({year, participant_id?, zev_id?}, signal?)` | GET | `/invoices/invoices/annual-statement/` | Live PDF for callers with ZEV view access. Pass `{year, participant_id, zev_id}`. The client marks both IDs optional, but omitting either returns 400 for management callers. |
| `downloadAncillaryCosts(params, signal)` | GET | `/invoices/invoices/ancillary-costs/` | Community viewers, managers and admins download the [workbook](2026-03-invoice-lifecycle-and-communication.md#billed-electricity-costs-workbook) by `zev_id` and either `year` or `period_start` and `period_end`. |
| `downloadFinancialSummary({year, zev_id?, participant_id?}, signal?)` | GET | `/invoices/invoices/financial-summary/` | The management card sends the required `year` and `zev_id` and saves the PDF via `downloadBlob`. Without `participant_id`, the server tries the caller’s participation, then the year-end issuer’s, and returns 400 if neither exists. |
| `listInboxDocuments(filters = {})` | GET | `/inbox/documents/` | Fetches all pages with `kind=annual_statement,financial_summary` for the participant tabs. |
| `downloadInboxDocument(id, signal?)` | GET | `/inbox/documents/{id}/file/` | Returns the delivered PDF as a blob. |

---

## 8. Shared PDF design language (binding reference)

The [contract PDF spec](2026-08-contract-pdf-redesign.md) describes print
layout. See [`primitives`](../../design/tokens.json) for the colour values.
Each screen alias below resolves to `var(--primitive-name)` (§4.1).
The ten forest shades appear in Mantine order, lightest first. Chart
colours are defined separately (§4.3).

| Primitive | PDF use | Screen alias or use |
|---|---|---|
| `--brand-pale` | Status fills | `--sidebar-active`, badges |
| `--brand-light` | Labels and units on dark amount, tariff and KPI cards, plus the contract tariff hint | Mantine shade 1 |
| `--brand-glow` | Categories and totals | Notice and badge borders |
| `--brand-muted` | Grid cost comparison and dark KPI hints | Mantine shade 3 |
| `--brand-accent` | — | `--sidebar-text`, secondary text on accent tiles, hover borders on secondary buttons and interactive tiles |
| `--brand-step-5` | — | Mantine shade 5 |
| `--brand-mid` | Header rule and labels | `--interactive`, `--focus-ring`, `--accent-rule`, `--sidebar-line`, `--sidebar-hover` |
| `--brand` | — | `--interactive-hover`, sidebar gradient bottom |
| `--brand-deep` | Headings, table headers and dark tiles | `--text-heading`, `--sidebar-bg`, primary buttons |
| `--brand-ink` | — | Dialog scrim, sidebar gradient top and text on gold |
| `--gold` | Savings amount and bar | Decorative rules, tinted fills and display text on dark (§5.2) |
| `--ink` | Primary text | `--text-primary` |
| `--ink-soft` | Table text, shared captions and running headers and footers | `--text-body` |
| `--muted` | Fact captions, chart descriptions, units and notes | `--text-muted` |
| `--line` | Borders | `--border-default` |
| `--line-subtle` | Fine separators | `--border-subtle` |
| `--line-strong` | — | `--border-strong` |
| `--white` | Text on dark backgrounds | `--surface-card` |
| `--surface` | Figure tiles | Row hover |
| `--canvas` | — | `--app-bg` |
| `--zebra` | Alternating rows | `--surface-sunken` |
| `--chart-surface` | Chart background | — |
| `--subtotal-color` | Subtotal text | — |

The status palette uses neutral, info, success, danger, warning and violet
shades. `--status-neutral` maps to `--neutral-100` and `--status-danger`
to `--danger-100` for public invoice cancellation. See §15.3 for badges.

### Document layout

The invoice, credit note, contract, tariff overview, annual statement and
tax overview defaults include [`shared_pdf_base.html`](../../backend/templates/pdf/shared_pdf_base.html).

- **Base** — `_tokens.css`, 9.5pt `var(--font-print)` body text, `.eyebrow`
  and `.visually-hidden`.
- **First page** — `.document-header` has a hairline and a 40mm
  `--brand-mid` rule. The issuer column uses `flex: 1 1 auto` and a block
  `.brand-row` so long names wrap only after using the space left by the
  document label, number and status. The number has a light prefix and
  bold suffix. `.doc-summary` places `.recipient-block` opposite right-aligned
  `.facts`. The invoice uses `.invoice-summary` with an `.amount-card`.
- **Running headers and footers** — Each template positions `.page-meta`
  in its `@page` margins and supplies its own page numbering.
- **Components** — `.page-heading`, `.page-intro`, `.kpi-row` and `.kpi-card`
  with label, figure, unit and hint (§7.5), `.chart-section` with a top
  rule and forest heading, `.doc-table` with a dark header, zebra rows and
  right-aligned figures, and `.summary-box` with a grand total and
  `.summary-note`.
- **Invoice and credit note amounts.** The default totals tables and
  invoice savings card use `.chf-breakdown`. A separate CHF column leaves
  the 9 pt tabular figures right-aligned. Total rows keep the same size,
  letter spacing and horizontal padding as the other amounts. Their bold
  text, green background and top rule distinguish them in `.summary-box`.

The invoice amount card, line-item category panels and the contract's
masked section rule are specific to print.

**A4 print labels.** The shared print stylesheet defines `--print-caption-size`
at 7.5 pt for captions, document status, table headings and running metadata.
This is the minimum for ordinary text in the default contract and tariff
overview, including notes and superscript references.
Fact captions stay muted so dates stand out. Savings labels may wrap to
keep CHF amounts on one line. Running headers and footers shorten
community names to 40 characters to fit the 12 mm margin. The first page
shows the full name. The QR payment slip keeps its own typography and geometry.

---

## 9. Phased rollout

The redesign shipped in [#470](https://github.com/splattner/openzev/pull/470)
as one change. [§14](#14-deviations-from-the-phased-plan) records deviations
from the six-phase plan. §15 covers the later design update.

---

## 10. Change inventory (file-level)

| Area | Implementation |
|---|---|
| App shell | `frontend/src/main.tsx` loads [layered stylesheets](../../frontend/src/styles/README.md) through `styles/index.css` and passes `mantineTheme` to `MantineProvider`. |
| Date pickers | `DateLocaleProvider` uses Mantine. The original conversions were `ZevGeneralSettingsFields`, `AdminVatSettingsPage`, `TariffFormModal`, `MeteringAssignmentFormModal` and `TariffVersionModal` (§7.6). |
| Tables and overlays | `ImportsPage` and `AdminInvoicesPage` moved to `DataTable` (`@tanstack/react-table`). `ActionMenu` uses Mantine. The audit view now uses `AuditEventPane` inside `DetailPane`. Metering gaps use `FormModal`. ESLint disallows Mantine `Drawer` imports. |

`ZevEmailTemplateFields` and the admin email and PDF editors share
`FieldReference`. The ZEV editor uses the `invoice_email` catalog, including
`{due_date}`, `{amount_due_chf}` and `{inbox_url}`. The panel accepts keyboard
focus. Group titles use `<th scope="colgroup">`. Counts and highlighting use
`tokenMatchKey`. Insertion updates the controlled value before restoring the caret.

---

## 11. Risks and guardrails

| Risk | Impact | Mitigation |
|---|---|---|
| Hard-coded colours return | Medium | Run the colour sweep and Stylelint in CI (§4.1). |
| Management-page contract drift | Medium | Update the [CSS contracts](2026-04-frontend-management-page-design.md#42-css-contracts) alongside changes to shared classes. |
| Divergent styling systems | Medium | Keep Mantine and the shared CSS on the generated tokens. Use `DataTable` for grids. |
| Date-picker locale and value regressions | Low | Check date display, keyboard use and submitted civil dates in the five workflows listed in §10. |
| Table behaviour changes | Medium | Check sorting, filtering, pagination, selection and density on both migrated grids. |
| WeasyPrint preview latency | Medium | Debounce refreshes, retain the last frame and display errors. The source toggle shows the draft locally (§6.1). |
| PDF/A-3b in object-URL `<iframe>` | Low | Check the viewer and Open in new tab in desktop Chrome, Firefox and Safari. |
| Low contrast in dense tables | Medium | Check gold usage against §5.2 and test status text against each background. |
| Customised `PdfTemplate` overrides | Low | Inspect standalone styles separately. The default digest covers the top-level template file (§12). |
| Long DE/FR/IT uppercase labels overflow | Low | Apply uppercase via CSS and check wrapping in all four languages. |
| Loss of readability in dense views | Medium | Review the working pages against §5 and the guide screenshots. |

---

## 12. Test plan

### Backend — `invoices/test_template_admin.py` / `invoices/test_pdf.py`

[Template administration tests](../../backend/invoices/test_template_admin.py)
cover previews, fetch restrictions and invoice downloads.
`InvoicePdfRenderingTests` in `test_pdf.py` covers the issued invoice.

**`PdfTemplatePreviewTests`** covers 11 cases in `test_template_admin.py`.

| Test | Asserts |
|---|---|
| `test_each_template_type_renders_its_own_sample_context` | Smoke test only. A fixed HTML fragment returns unchanged for `invoice`, `contract` and `annual_statement`. |
| `test_unknown_template_type_is_rejected` | body `template_type: "nonsense"` → `400 {"error": "Unsupported template type."}` (PATCH save path keeps the invoice fallback) |
| `test_broken_template_returns_400_not_500` | broken Django syntax without template_type → `400 {error}` |
| `test_blank_content_is_rejected` | blank/whitespace content → `400` |
| `test_preview_pdf_output_returns_pdf_bytes` | `output:"pdf"` in body and `?output=pdf` in query → `200`, `Content-Type: application/pdf`, `Content-Disposition: inline`, body starts `%PDF-` |
| `test_preview_pdf_rejects_broken_template_with_400` | broken syntax → `400 {error}` for both `html` and `pdf` modes; nothing stored |
| `test_preview_rejects_oversized_content` | content above `MAX_TEMPLATE_CHARS` (500 000) → `400` mentioning the preview cap |
| `test_preview_rejects_unknown_output` | `output:"docx"` → `400` |
| `test_preview_ignores_external_resource_references` | template with `file:///etc/passwd` and `http://…` `<img>` references still renders `200 application/pdf` — the restricted fetcher degrades them like missing resources |
| `test_preview_denials_are_not_audit_logged` | participant `POST` → `403` with no DENIED audit event (no `denial_audit` override — DENIED events exist only on the mutation views) |
| `test_accept_pdf_header_does_not_fail_content_negotiation` | With `Accept: application/pdf`, a valid PDF request returns 200 and blank content returns 400. |

**`PdfRenderFetchPolicyTests`** covers two cases. `test_rejects_file_http_and_ftp_urls` checks that the fetcher rejects `file:`, `http:`, `https:` and `ftp:`. `test_allows_data_uris` reads the embedded bytes. `TemplateAdminPermissionTests` includes preview in its `ALL_ENDPOINTS` permission checks.

**Credit notes.** `CreditPdfTests.test_the_template_is_editable_and_previewable_by_admins` in `test_credits.py` checks the field catalog, sample credit number and VAT details in the HTML preview, and saving the template.

**`InvoicePdfDownloadTests`** covers six cases for `GET /api/v1/invoices/invoices/{id}/pdf/`.

| Test | Asserts |
|---|---|
| `test_pdf_returns_200_pdf_for_owner` | ZEV manager → 200 `application/pdf`, streaming body starts `%PDF` |
| `test_pdf_returns_404_for_own_participant_after_sending` | A participant with no ZEV grant gets 404 on the live PDF even after the invoice is sent (§6.3). |
| `test_pdf_returns_404_for_own_participant_before_sending` | participant assigned to a draft invoice with a stored PDF → 404 (#861) |
| `test_pdf_returns_404_when_no_pdf_file` | invoice with no stored `pdf_file` → 404 |
| `test_pdf_returns_404_for_out_of_scope` | user not in the invoice's ZEV scope → 404 (not 403) |
| `test_pdf_returns_401_for_anonymous` | unauthenticated → 401 |

**Template staleness.** `test_get_flags_override_saved_against_an_older_default_as_stale` checks that a mismatched digest flags an override. `_default_digest` hashes the UTF-8 content of the default template itself with SHA-256. A change confined to an included file such as `shared_pdf_base.html` or `_tokens.css` leaves that digest unchanged. A missing override or blank digest yields `is_stale: false`.

**Save limit.** `test_oversized_override_is_rejected_and_nothing_is_stored` checks that PATCH rejects drafts above `MAX_TEMPLATE_CHARS` without saving them.

### Frontend

- Run `npm run test:unit`, `npm run build` and `npm run lint:style` from `frontend/`.
- `design/tokens.test.mjs` checks generated output with `--check`, rejects
  inverted or tied brand ramps and malformed field, spacing, font-size,
  radius and shadow entries. It checks frontend references to the spacing,
  font-size, radius and shadow scales.
- Review the [Playwright guide captures](../../frontend/screenshots/README.md)
  against seeded demo data, including the invoice, template editor and
  participant statement. Check the rendered pages inside each PDF viewer.
- `npm run test:pdf-helpers` (`screenshots/pdf-helpers.spec.ts`) covers native PDF loading, sidebar closing, and failure cases without the demo stack. `tests/screenshots-pdf.test.ts` covers transient-frame retries.
- `admin-pdf-template-source.test.ts` checks immediate first render and the revision guard when a stale error finishes decoding.
- `use-pdf-object-url.test.ts`, `participant-documents.test.ts`, `pdf-preview.test.ts`, `api-reports.test.ts`, and `invoice-pdf-preview.test.ts` cover blob lifecycle, participant tabs, actions, routing, and invoice embeds. Existing report and export tests remain separate.
- Verify that the workflows in §10 preserve civil dates without a timezone shift (§7.6).

### Tooling — `pr-quality.yml`

The frontend CI job runs these checks from `frontend/`.

| Check | Command | Gate |
|---|---|---|
| Styles and colour literals | `npm run lint:style` and `node ../scripts/check-frontend-hex.mjs` | Colour policy in §4.1 |
| Types and production build | `npm run build` | TypeScript and Vite complete successfully |
| Generated files and token tests | `node ../scripts/generate-tokens.mjs --check` and `node --test ../design/tokens.test.mjs` | Output parity, schema checks and brand luminance order |

### Manual verification

- Preview all four template types (§6.1). Check pagination, running footers, the single 106 mm QR payment section on payable invoices and the intact contract signature block.
- `InvoiceDetailPage` with and without existing `pdf_file`: embed shows shipped bytes, generate-if-missing reuses `generate-pdf/` and then embeds.
- Check contrast with axe across page families. Keep gold text off light surfaces and use `--ink-soft` for normal text on `--brand-pale`.
- Check keyboard access to the sidebar, `PeriodSelector`, template tabs and scrollable field references. Verify modal focus traps and the focus ring (§5.3).
- All 4 locales: long DE compounds wrap without overflow in invoice lists / metering cards / tariff names.
- Embeds: object-URL iframes render on Chrome, Firefox and Safari. Invoice and annual-document URLs are revoked on replacement or unmount; the template editor keeps its last successful frame during rendering. CSP is deferred until a deployment has a defined policy and reporting destination.
- PDF accessibility (PDF/UA, tagged PDF, native-viewer a11y) is explicitly out of scope — axe covers the React app only; PDF/UA would be its own requirement.

### Acceptance criteria

- [x] The admin editor previews draft PDFs through the shared renderer. Invoice detail embeds the stored file and participant annual tabs load delivered copies using `usePdfObjectUrl`. Contract embedding remains deferred (§6.2).
- [x] The forest brand replaced the sky-blue theme. Stylelint and the colour sweep enforce the policy in §4.1.
- [x] The five generated files match the outputs derived from `design/tokens.json` (§4.2).
- [x] Regenerated guide screenshots replaced the mockups for design review (§14).
- [x] Screen and PDF charts use the shared palette and the output-specific entries in §4.3.
- [x] The original redesign included a keyboard and contrast review in German, French, Italian and English.
- [x] The preview endpoint and invoice download have regression coverage in `test_template_admin.py`.
- [x] The redesign removed MUI and Emotion and added `@tanstack/react-table` as its only new runtime dependency.

---

## 13. Rejected alternatives

[ADR 0014](../adr/0014-print-parity-and-ui-tokens.md#alternatives-considered)
records why the team kept React and WeasyPrint, reused existing components
and chose to embed PDFs and use one brand across ZEVs.

---

## 14. Deviations from the phased plan

| Planned | Actual | Reason |
|---|---|---|
| Review three mockup routes before changing live pages. | Reviewers used the regenerated guide screenshots of the working pages (§7.8). | The team applied the tokens directly to the existing components. |
| Merge the phases separately and theme MUI Data Grid during the transition. | [#470](https://github.com/splattner/openzev/pull/470) removed MUI and Emotion in the same branch as the redesign. | Moving both grids to TanStack Table eliminated the need for an interim Data Grid theme ([ADR 0015](../adr/0015-retire-mui-tanstack-table.md)). |
| Select PDF output with `?format=pdf`. | Send `output: "pdf"` in the body or `?output=pdf` (§6.1). | DRF reserves `format` for renderer selection and can return 404 before the view runs. |
| Require manual preview above 20,000 characters. | All nonblank drafts can auto-render up to the shared 500,000-character server limit. | The original invoice and contract defaults exceeded the cutoff. Editing and preview are separate views, so typing does not trigger a render. |
| Check for raw hex in frontend code. | The colour sweep also checks colour functions, backend templates and invoice Python (§4.1). | A legacy `rgba()` colour passed the hex-only check. |
| Shrink `index.css` by removing unused selectors. | The stylesheet grew from 43,592 to 50,385 bytes in #470. The unused `App.css` was removed. | New shared rules for tables, badges and PDF previews outweighed the deletions. |

---

## 15. One language — screen and documents (2026-10, ADR 0032)

[ADR 0032](../adr/0032-one-visual-language-for-screen-and-documents.md)
aligned screen and PDF typography, header rules, headings, figure tiles,
status pills and labels. That visual update left routes, permissions and
API contracts unchanged.

### 15.1 Tokens and type

- `design/tokens.json`: primitive `--line-strong`; semantics
  `--text-heading`, `--border-strong`, `--surface-sunken`, `--accent-rule`,
  `--sidebar-text`, `--sidebar-hover`, `--sidebar-line` (§4.1); field tokens
  `--field-radius`, `--field-label-size`, `--field-label-weight`,
  `--field-help-size` and `--field-height`. Standard buttons use the field
  height as their minimum height to align with fields. Square icon buttons
  also use it for their width. `type.fontFamily.print` leads with `Inter`.
- Page tone: primitive `--canvas` (screen only) and `--app-bg` →
  `var(--canvas)`. The page sits one step darker than the documents' paper
  (`--surface`, which stays for row hover and inset panels), so white sheets
  and fields stand off it without heavier borders.
- `scripts/generate-tokens.mjs` validates both font stacks (non-empty, no
  `;{}<>`) and emits `--font-sans`, `--font-print` and `_CHART_FONT_FAMILY`
  (§4.2).
- `backend/Dockerfile` and `Dockerfile.fullstack` install `fonts-inter` and
  fail the build when `fc-match Inter` resolves to another face.
- Both images install `libharfbuzz-subset0` and fail the build without it:
  WeasyPrint otherwise subsets embedded fonts with fontTools, an order of
  magnitude slower (template previews took 1.8–5 s instead of 0.1–0.4 s).
  `frontend/src/main.tsx` imports `@fontsource-variable/inter/opsz.css`.
- `design/tokens.json` defines the spacing, font-size, radius and shadow scales (§4.1).
  Spacing tokens supply gaps for page and form-section stacks, shared grids
  and toolbars. Sheet padding aliases also align table edges (§7.4).
  Set `--compact-sheet-pad-block` and `--compact-sheet-pad-inline` on a sheet
  to override its insets at all widths. Nested sheets keep their defaults.
  `--radius-pill` rounds every fully rounded shape. Tinted translucency (the dialog
  and drawer scrims) uses `color-mix()` over `var(--brand-ink)` — no new raw
  colour literal. `h1–h4` use `--text-heading`; `hr` is a hairline.
  `mantineTheme.ts` sets `shadows.sm/md` to the raised/overlay shadows, the
  default input border to `--border-strong` and labels to `--text-body`.

### 15.2 Shell (`frontend/src/components/Layout.tsx`)

- The 14rem sidebar uses “Punti di misura” in Italian, matching the page heading. Its forest
  gradient uses `--brand-ink` at the top, `--sidebar-bg` at 40% and
  `--brand` at the bottom. It collapses to an icon rail. Hairlines
  and the scrollbar use `--sidebar-line`. The sidebar sets `--focus-ring` to
  white, so the global ring shows on the forest; its account panel, a white
  sheet, sets it back to `--brand-mid`. Brand row: a horizontal lockup of the
  logo for dark backgrounds — `public/brand/openzev-mark-light.svg` (two homes
  parted by a lightning bolt under one sun, `alt=""`) and `public/brand/openzev-wordmark-light.svg`
  (white wordmark, `alt` = `app.title`), the bottom of its “p” level with
  the base of the homes; collapsed, the mark stacks above the
  expand button and the wordmark hides. The phone app bar carries the same
  dark-background lockup, as does the login page (§7.5).
- Navigation: compact rows (tighter on short viewports) in `--sidebar-text`
  (sage) with icons in the same colour, group labels as muted sage kickers;
  hover `--sidebar-hover` with white text. Current page: pale
  `--sidebar-active` row, `--brand-deep` semibold text. The
  collapse button is sage, white on a `--sidebar-hover` fill when hovered. The
  whole platform group fits a 1440×900 viewport. On desktop the sidebar
  transitions between 4.5rem and 14rem in 200ms. The mark stays fixed as
  the toggle slides. The wordmark keeps its proportions and labels retain
  their expanded wrapping. Grouped links fit their section at every width
  so the highlight and focus ring stay visible. With reduced motion the
  switch is immediate.
- The sidebar names no scope: no community switcher, no platform chip. The
  community is named and chosen in the page's scope line (§15.3).
- Account: the trigger (`.sidebar-footer .sidebar-user .user-menu-trigger`)
  is the sidebar's last control, a plain row below the footer's
  `--sidebar-line` hairline: no border or card fill, `--radius-md`; hover/open
  `--sidebar-hover`; on `/account` `.is-current` (`--sidebar-active`, name and
  mark in `--brand-deep`). It holds the name (white, ellipsized) and the sage
  up/down selector mark (`.user-menu-caret`, `SelectorIcon`). Its panel
  (`#user-menu-list`) opens upwards over the navigation, starts with the
  login's email (`.user-menu-email`, muted, ellipsized, hairline below), lists
  Account, Privacy notice, Language and Logout, and ends with the version
  and source link. The collapsed rail centres decorative round initials
  (`.user-initials`). See [community and access](2026-03-community-and-access.md)
  for the fallback, accessible name and focus behaviour.
- `header.top-nav` is the banner outside `main`. It holds the sticky phone app
  bar (`.mobile-bar`), with the menu button, brand and bell.
  It uses the sidebar's colours (`--sidebar-*`, white focus ring); the bell's
  panel stays a white sheet.
  On desktop pages with a scope line, the bell is in the page header inside `main`.
  Tab reaches it after the switcher when both are present. For placement on
  other pages, see the [notification-center spec](2026-11-notification-center.md#71-notificationbell).
  During impersonation, `.shell > .impersonation-banner` is a sticky, full-width
  gold strip above both sidebar and content (`--gold` background, `--brand-ink`
  text, 3rem high), with its stop button on the right. The sidebar and mobile
  app bar sit below it; long account names truncate visually but remain
  available as text and a tooltip. Like the content, the strip is inert and
  dimmed by the full-viewport scrim while the mobile navigation drawer is open.
  The shell and content use `100dvh`;
  `.content-main` and its focused descendants use `scroll-margin-top` to clear
  sticky chrome: the strip height plus 0.75rem on desktop, and an additional
  3.5rem for the mobile app bar on phones. Browser regressions in
  `screenshots/layout-overflow.spec.ts` cover focus clearance with and without
  impersonation, full-width positioning with either sidebar width, and the inert
  strip under the drawer scrim.
- `.content-main` has a maximum width and is centred. Language selection is a
  segmented control (`.language-selector-options`).
- In the app shell, `scrollbar-gutter: stable` on the document reserves space for
  classic scrollbars as panels load or change height. When a dialog or drawer
  opens, the document paints the gutter to match the dimmed background.

### 15.3 Page anatomy

- Form section headings and native checkbox, radio and range accents use `--interactive`.
- Forms, lists, table rows and select-all controls use the [shared checkbox sizes and label targets](2026-04-frontend-management-page-design.md).
- Single-item unordered lists in `.content-main` have no marker or indent.
  Component and multi-item spacing is unchanged. Edited response lists retain
  explicit list roles.
- `PageHeader`: `.page-header-scope > .eyebrow` is the scope kicker in
  `--accent-rule`; `h1` per §7.3; description `p.muted`; actions
  bottom-aligned. The header closes with the documents' rule: a
  `--border-default` hairline and a short `--accent-rule` segment
  (`::after`). On a tabbed page — any later `.app-tabs`, also nested in the
  page body (scope guard, year picker), or `.template-tabs-rows` — the header
  draws neither, so the page shows one line: the tab strip's hairline with
  the active tab's `--accent-rule` underline. The templates hub keeps its two
  tab rows.
- For contrast on the canvas, use `--text-body` for header descriptions, scope
  notes, `.content-main > .page-stack > .muted`, inactive tabs, invoice review
  evidence and the progress, issue and meter-type legends.
- Scope line as community switch: with `communitySwitch`, `PageHeader`
  renders the eyebrow through `CommunitySwitcher`. With more than one
  community it is a button (`.community-switch`) with a building icon,
  the original case of the name at 14px/600 and a down caret. It uses the
  shared field height and radius, a white surface, `--border-default`
  and `--shadow-sheet`. The background changes to `--brand-pale` on hover
  or open. Long names ellipsize. Its
  menu (`.community-menu`, Mantine `Menu`, bottom-start, height capped to the
  viewport and scrolling) lists the communities: name, the relation below for
  non-admins (`.community-menu-relation`, muted), and on the current one
  `--text-heading` semibold plus an `--interactive` check. Otherwise the
  eyebrow is plain text (behaviour: `2026-03-community-and-access.md` §9.3).
- Sheets (`.card`, `.table-card`): white, hairline, `--radius-lg`,
  `--shadow-sheet`, padding `var(--sheet-pad-block) var(--sheet-pad-inline)`
  (smaller on phones). Sheet titles — the first `h2/h3` of a sheet, the
  `h2/h3` of a sheet-leading unclassed `div` title block or of a leading
  `.toolbar`, `.card-header > h2/h3`, and `.section-title` — are set in
  `--text-heading`, without decoration. Health probes pair a dot with the
  status text below the title. `.card-header` lays out a title and a control
  on one line. A `form` directly in a sheet stacks its fields. Empty states
  are dashed blank sheets with centred text.
- Filter bar (`.filter-bar`, `.filter-bar-fields`, `.filter-bar-note`): the
  period selector and the view's filters on one line, set on the page (no
  sheet). The fields wrap as one group: it either shares the period's line
  whole or moves below it whole. Fields share the width equally by default.
  On Analysis, allow room for the translated comparison choices alongside
  the participant filter. Without a period the fields start the line. Used
  by `DashboardViews`, `MyEnergyView`,
  `AdminAccountsPage`, `AdminCredentialsPage` and `BillingEmailsPage` (no period),
  and `MeteringChartPage`. For a whole-community total with available meters,
  the meter selector links to the raw-readings hint below the row
  (`.filter-bar-note`) with `aria-describedby`. `PeriodSelector` step buttons show only their arrow in
  both variants; the label is a visually-hidden span (non-compact) or
  `aria-label` (compact), plus `title`. The arrows stay on either side
  of the trigger. From 769px the non-compact trigger sets the range and its
  interval on one line at the shared control height; the interval shows only
  its name (`Vierteljährlich`), its label (`.period-selector-interval-label`,
  "Abrechnungsintervall:") stays for screen readers. Phones stack the
  trigger's two lines with the label. At 640px and below, the non-compact
  selector wraps dates and the interval to keep the range legible.
- Management toolbars use `.page-toolbar`, without `.card` (participants,
  metering points, which also keep `.metering-toolbar`, and the dynamic price
  sources): a baseline-aligned `.toolbar` row with the main filter tabs (the
  dynamic price sources: the heading) on the left and the page's actions on the
  right (also when wrapped), then, where the page has further filters, a
  `.list-filters` row with search and those filters. My documents and both invoice
  lists use the same shared toolbar above their results. Audit uses its main
  row for search, compact selects and a paired date range, with Clear filters
  and Refresh in the toolbar's actions. The tariff summary chips are gone.
- Filter tabs (`FilterTabs`, `frontend/src/components/FilterTabs.tsx`;
  `.filter-tabs`, `.filter-tab`, `.filter-tab-count`,
  `.filter-tab--attention`): one segmented group of counted, mutually
  exclusive views of a list, used by invoices (`InvoiceRowToolbar`),
  participants, metering points, My documents and account tokens. The first
  tab is the default. Press the selected tab again to reset. Zero-count tabs are
  hidden. A nonempty alternative with the default count is hidden unless selected,
  `attention` or `distinct`. A default tab on its own appears only when it can clear an active
  filter. An active filter with no visible selected or default tab offers **Clear
  filter**. Refreshes keep the selection even when its tab disappears. If a focused
  filter button disappears, focus moves to the remaining reset control or another
  button in the group, then to the main content if the group disappears. An
  `attention` tab defaults to red count text. Metering points use a gold circle
  and invoice Problems use a pale red count background (§15 below).
  Visibility, selection and focus are covered by `frontend/tests/filter-tabs.test.ts`.
  The group is as tall as a field
  (`--field-height`). The wrapping `.list-filters` row contains a search
  field (full width at 700px and below), further tab groups and compact selects
  with accessible names. Participants, metering points and billing invoices
  use `SearchInput`, a native search field with a decorative magnifier.
  See [search and empty lists](2026-03-metering-point-management.md#88-search-and-empty-lists)
  and [invoice filters](2026-03-invoice-lifecycle-and-communication.md#frontend).
  Participants: Current & upcoming (default) · Needs attention · No metering
  point · Ended (`distinct`), with the search in the same `.list-filters` row
  (nothing else narrows them). Ended participations show only under Ended;
  the attention and metering counts cover current and upcoming ones.
  Metering points: All · Active · Inactive · Needs attention · Unassigned (managers only);
  below, search, type tabs (All types · Consumption ·
  Production · Bidirectional, shown when more than one type is present or a
  type is selected), a sort select (§15.4: meter ID by default) and, with
  more than one building, the building select. Needs attention includes active points
  with confirmed yellow/red/no-data health or readings without a current assignment,
  combining with other filters; inactive points are excluded even if still billable.
  Unknown quality is neutral. Assignment absence requires a loaded response.
  Loading/incomplete notices and retryable errors explain partial status information;
  cached results remain usable. Supplementary-source warnings are separate.
  A nonempty attention tab is never hidden.
  The view is stored in the `view` query param (an unknown value reads as
  All); the type keeps `type`. Filters derive from the URL on every render, including
  same-page and back/forward navigation. **Clear filters** is available when
  a filtered list is empty, including in a community with no metering points.
  The Tariff components tab groups the list into Current, Upcoming and
  Ended tariffs without counts (SPEC-2026-10-tariff-split-view §4).
  Choose the tariff overview PDF's scope (valid or all) at download
  (SPEC-2026-09-tariff-overview-pdf §11).
- Participant list (`ParticipantCardsSection`): the billing period's row
  table, reusing its classes (`.table-card.invoice-rows.participant-rows`);
  the legend sits below the sheet, so the sheet's bottom padding is 0.5rem.
  - Columns: Participant (organisation icon and name, name addition, optional
    [meter label for repeated parties](2026-03-metering-point-management.md#88-search-and-empty-lists), a muted
    line with role tags, an Upcoming/Ended pill, email and phone; the missing
    details in the red issues line), Address (street, then postcode and
    place), Validity (from, then "– to" or "– Open"), Status, Allocation
    weight (today's share over `weight / total`; §8.2 of
    SPEC-2026-08-shared-metering-points) and an unlabelled actions column:
    Contract PDF and, for a writer, the icon-only ⋯ menu (Edit, contract
    delivery, [participant data export](2026-12-participant-data-export.md),
    onboarding links, account linking, remove contact details for ended
    memberships, delete). Archived rows have no menu or export action.
    They show the archive date and allow reading an existing issued contract.
  - The row or its arrow opens [assignment and contract history](2026-03-metering-point-management.md#89-participant-history).
    A writer opens the edit dialog from the name (`.participant-name-button`) on unarchived rows.
  - Status: four `ProgressIcon`s (`frontend/src/components/ProgressIcon.tsx`,
    shared with the invoice progress column; it takes a rendered icon).
    Email, address and metering point (the sidebar's `PlugIcon`,
    `frontend/src/components/IconSvg.tsx`) are done or an issue, from the
    entry's `issues` (`participantIssues`). Invitation is done once the
    onboarding link has been used (`onboarding_status` `active`) and open
    otherwise; its tooltip is `status.invitationState.<onboarding_status>`.
    It shows the link, not portal access: every participant has an account
    from creation, and setting a password revokes the link. The account's
    generated username is not shown (participants sign in by email); the
    unlink confirmation names it. A `ProgressLegend` below the sheet names the icons and
    the done/missing marks.
  - Fixing an issue (writers only, `.participant-fix`): the red text is the
    control, a missing email or address opening the edit dialog and a
    missing metering point linking to `/metering/points`. The underlined warning gives
    the issue and action in its accessible name and tooltip. The status icon
    repeats the state without adding a second tab stop. Viewers see static text.
  - Empty states: no participants at all offers New participant; when the
    default tab is empty only because every participation has ended,
    "Show ended" selects the Ended tab; otherwise "Clear filters".
  - At up to 56rem a row is a card (who and share, address and validity,
    status beside the actions). With two or more filtered participants, sort by name,
    address, validity start, issue count or allocation weight. At up to 28rem
    the status icons and the actions each take a full line.
- Metering point list: one-line rows inside one sheet per building that open in
  place to their assignments (§15.4); Assign is `button-outline`.
- **Tariff list.** `TariffOverview` uses `TariffCategorySections` to show
  each series once. Current rows link to the next scheduled change.
  If no version is in force, show the nearest upcoming version or, if none
  is scheduled, the most recently ended version. The Ended tariffs group
  is collapsed by default and opens when a link selects a version shown there.
  Each category keeps its heading, even when the container is 56rem wide
  or narrower and rows become cards. Keep each band's hours, price and
  unit together. Flag uncovered hours beside
  current and upcoming banded rates. Open the pane with the name button
  (`aria-expanded`) or a row click. Editing and version actions belong in the pane.
  [Validity by billing period](2026-10-tariff-split-view.md#41-validity-by-billing-period)
  appears directly below the list and its legend.
- **Prices.** `buildRateLines` formats stored energy prices with three to
  five decimals, dynamic averages and percentage estimates with three, and
  fees with two. Show an average rounded to zero as `0.000`. A missing
  price or fee shows `—` without a currency prefix or approximation sign.
  A catch-all band reads “all other hours” once, retaining weekday and season limits
  on screen and in PDFs. See the [money rule](2026-10-ui-patterns-and-component-catalog.md#104-money)
  and [tariff split view](2026-10-tariff-split-view.md) for pricing and editing.
- **Detail pane.** `TariffDetailPane` and `AuditEventPane` use `DetailPane`.
  On wide screens the pane scrolls beside the list. On narrow screens it
  replaces the list. Its heading names the section. The pane has no scrim,
  scroll lock or focus trap.
- The branded detail pane header uses a white focus ring for **Close**.
  Action labels wrap within the viewport and have a visible border in forced colours.
- The primary `.button` is flat `--brand-deep` with a small forest
  drop shadow; hover lightens it to `--brand`.
  Secondary, outline, ghost and row-level buttons replace the background and
  draw no shadow of their own except the secondary's `--shadow-sheet`.
- Delete/Remove icons use `--danger-700` before hover as well as on hover;
  tariff bands and wizard removal have no neutral-colour exception.
- Row actions: see §7.4. `.button-secondary.button-destructive` and compact
  danger buttons are the quiet destructive style (imports' "Delete imports",
  admin invoice/ZEV rows); confirm dialogs keep the solid red.
- Status labels use sentence case and the shared rounded `.badge` shape.
  Choose the base class by meaning; add `.badge-quiet` when an outlined status
  is sufficient in context. The modifier changes emphasis, not severity: danger
  remains red. Attributes use `.badge-tag`; actionable problems use `IssueText`.
  In React, render badges with `Badge` (`tone`/`quiet`, or `status` + `domain`
  looked up in `badgeTones.ts`), never with raw `badge-*` class strings.

  | Treatment | Fill / border / text | Use |
  |---|---|---|
  | `.badge-neutral`, `.badge-info` | `--status-neutral` / `--border-default` / `--ink-soft` | Neutral or informational status |
  | `.badge-success`, `.badge-brand` | `--brand-pale` / `--brand-glow` / `--brand-mid` | Positive status |
  | `.badge-warning` | 15% `--gold` mixed with card / 55% `--gold` mixed with default border / `--warning-800` | Review or caution status |
  | `.badge-danger` | 35% `--danger-100` mixed with card / 35% `--danger-700` mixed with default border / `--danger-700` | Failed, cancelled or missing status |
  | `.badge-warning.badge-quiet` | Card / `--border-strong` / `--text-primary`, weight 650 | Outlined review status |
  | `.badge-danger.badge-quiet` | Card / `--danger-700` / `--danger-700`, weight 650 | Outlined failure status |
  | `.badge-tag` | Card / `--border-strong` / `--text-body`, weight 500 | Attributes, not states |

  Neutral/info and success/brand remain aliases for existing consumers.
  Inactive accounts and metering points use neutral pills and grey rows with
  readable supporting text; controls and details remain usable. Metering-point
  inventory deactivation does not stop billing.
  Data Quality rows show Complete, Some gaps or Major gaps as plain text.
  Severity filter cards use color on the count.
  Staff invoice tables use success for paid, danger for cancelled and a neutral tag
  for other workflow states; Data review is separate. Plain detail labels retain
  their existing colours. Participants see their payment state; issued PDFs omit workflow status.
- Attention counts retain page-specific emphasis: invoices use a 70% `--danger-100`
  card mix and `--danger-700` text; metering uses an 80% `--gold` card mix and
  `--brand-ink` text, including while selected. All error red is `--danger-700`.
- Error notices, toasts and log blocks have a red left rule on a card surface;
  warnings mix `--gold` into the card surface (10%) and default border (55%).
  Info notices use the sunken surface and success uses sage. Optional
  configuration guidance uses plain `.warning-text` (`--warning-800`).

- Dialogs (`FormModal`): `--radius-xl`, `--shadow-overlay`, forest scrim;
  the header is sticky and closes with the documents' rule.
- Charts: Recharts legend text in `--text-body` beside the swatch (the PDF
  convention) and tooltips as small raised sheets.

### 15.4 Pages

- Invoice detail: the status label (plain text) joins the recipient and period in the page
  header (`.invoice-detail-meta`, with a visually-hidden "Status:" label);
  below it `.invoice-figures` holds two `.stat-grid` rows of figure tiles —
  Total (accent), Subtotal, VAT; Local, Grid, Feed-in (`aria-label` =
  `pages.invoiceDetail.energyTotals`) — then the embedded PDF. The back link is
  secondary. The PDF frame's bars (`.pdf-preview-actions`,
  `.pdf-preview-link`) are paper strips around the document.
- Metering points (`features/meteringPoints/*`): buildings are sheets, meters
  are rows. Named issues sit beside the affected facts. Only management readers get links to Data quality.
  - [Inventory actions](2026-03-metering-point-management.md#71-filtered-inventory-actions-626)
    are in the `ActionMenu` after **New Metering Point**: **Select** and **Export CSV**.
    Selection mode adds a row below the filters with select all, the count and the batch
    action at the left and **Cancel** at the right. Each row shows a checkbox before its
    type icon until the user cancels, presses Escape or completes the batch.
  - Above 700px the search field is as wide as its placeholder in the current language.
  - **Building sheet** (`.metering-sheet` + `.building-group`; one per building, for one
    building as for several): a plain header on the sheet with a hairline below it
    (`BuildingHeader`) with the name, address, EGID and landowners, without a decorative icon.
    Managers can edit the building, add a metering point or delete an empty building.
    The header is not a toggle: buildings do not fold. A role that has no buildings loaded
    (participants), or a community whose buildings have not arrived yet, gets one plain sheet
    of rows without a header.
  - **Rows** (`MeteringPointRow`) use a semantic table named by the building
    heading, or the page title without buildings. The dark green band and rows
    share a grid. Meter ID, type icon, location and secondary ID form the first
    cell. Inactive and surplus indicators stay with the meter. A legend names
    the displayed types and explains the issue triangle when present.
    Each row shows last and first reading dates with times below, then quality
    with any reading count below. A named Chart link and the writer's menu
    finish the row.
  - **Assignment and validity** share a two-column cell for management readers.
    Each current and upcoming holder aligns with its own dates. Upcoming and
    Community badges appear beside the name. One previous holder and date
    range appear inline in muted text with a separate menu for writers.
    For two or more, a compact **History (count)** button opens
    [earlier assignments](2026-10-ui-patterns-and-component-catalog.md#62-detail-pane).
    On phones the button fits beside a single holder or wraps below.
    The selected meter has a sage tint and a green left rule. A branded
    `DetailPane` shows meter ID and location, search and dated entries. Each
    editable entry has Edit and Remove icons. A narrow pane replaces the list
    below 58rem of available space. Beside the pane, a sheet narrower than
    57rem drops First reading and the row actions. Below 48rem it also drops
    Last reading and Data quality. Closing the pane restores them.
    Participants see measurements without assignments or history.
  - **Actions and issues** follow the [metering point rules](2026-03-metering-point-management.md#frontend).
    Missing-current-assignment warnings appear under Assignment. Quality
    warnings are amber for gaps or missing data and red for data at risk.
    Healthy, unavailable and inactive meters have no warning tint.
  - **Sort** (`MeteringPointSort` in the `sort` query param, `readMeteringPointSort`,
    `sortMeteringPoints`; not cleared by "Clear filters"): meter ID (default,
    numbers by value), location (unset last) and oldest reading first (a meter that
    never reported leads); an unknown value in the URL reads as meter ID.
    Applied after filtering; the groups keep the order within each building.
  - Below 57rem of sheet width the full row puts the assignment and labelled
    readings under the meter and actions. Below 32rem, validity follows the
    holder and quality spans the row below both readings. Sortable headings
    stay visible and other headers remain available to assistive technology.
- Import history uses a single filter and action toolbar above the table.
  **Delete imports** is the quiet destructive button. An empty history
  offers **New Import** once, in the empty state, to writers.
- Repeated warning indicators have a visible **Needs attention** key.
  Put the list and its key in one `.issue-scope`. The scope sets
  `--issue-legend-display` to `inline-flex` when it contains `.issue-text`
  outside hidden elements and closed disclosures, otherwise `none`.
  `IssueLegend` and the metering type key use this same visibility rule.
  Each message names the specific problem.
- Feasibility: the system sheet's mode select moved out of the `h3` into a
  `.card-header` (`select.select-compact`, labelled by the new
  `pages.feasibility.form.energyInputModeLabel` key in all four locales); chart
  titles use `.section-title`.
- Admin accounts use inline filters. The admin credentials list hides filters
  when the unfiltered inventory is empty. The admin invoice delete control
  is a compact danger icon with the invoice number and community in its name and tooltip.
- Overview cards use the width of `.billing-periods`. The grid grows from one
  column to two at 39rem and to three at 59rem when there are at least three
  cards. Four shared rows align headers, summaries, actions and disclosures.
  A single card spans the grid. From 59rem its header, summary and action
  sit side by side, vertically centred, with disclosures below. Actions keep
  their natural width. The current period sits below open work in a sage band
  (`--brand-pale`). The setup checklist uses as many 24rem columns as fit,
  shrinking to one column on narrow screens. Warning colours
  follow the [invoice lifecycle severity rules](2026-03-invoice-lifecycle-and-communication.md#94-manager-overview-and-billing-email-delivery).
  Routine and resolved workflow steps stay neutral; warning links stay underlined.
- Login: §7.5.

### 15.5 Documents

- `annual_statement_pdf.html` and `financial_summary_pdf.html` include
  `pdf/shared_pdf_base.html` and follow the invoice's anatomy: document header
  (ZEV name, issuer address, document label + the year as
  `document-number`), summary band (recipient left; facts right), figure tiles
  (annual statement: consumption, from ZEV, from grid, self-sufficiency as the
  accent tile), sections with forest headings, `.doc-table` tables with a total row,
  `.summary-box` for savings and net energy proceeds, and the running footer
  (`N / M`). The annual statement keeps its page break before the ledger
  (invoices and savings). The field-catalog coverage tests pin the annual
  statement's output variables.
- The tax overview shows signed CHF amounts to two decimals and average
  CHF/kWh to five, without negative zeros. Quantities use two decimals,
  or four if a nonzero quantity would round to zero. A `.summary-note` flags
  nonzero tariff quantities on invoices with zero exports. Without tariff
  rows, recorded local sales, purchases and grid exports appear in the
  summary alone.
  See [invoice lifecycle §5.4](2026-03-invoice-lifecycle-and-communication.md#54-pdf-and-email).
- The invoice's tile/section styles and its recipient/facts styles moved into
  the shared base (§8); `invoice_pdf.html` markup is unchanged.

### 15.6 Tests and verification

| Area | Coverage |
|---|---|
| Navigation | [Layout](../../frontend/tests/layout-nav.test.ts) and [community switcher](../../frontend/tests/community-switcher.test.ts) cover account access, the current community and unsaved changes. [Layout overflow](../../frontend/screenshots/layout-overflow.spec.ts) checks menu scrolling, the account panel on short screens and focus recovery across breakpoints. |
| Desktop sidebar | [Sidebar transition](../../frontend/screenshots/sidebar-transition.spec.ts) samples expansion and collapse at 769×620 with a mocked admin in CI. It checks the mark position, wordmark width, single and wrapped rows, grouped links for clipping, keyboard focus, a scoped link name and reduced motion. |
| Figures and fields | [Page primitives](../../frontend/tests/page-primitives.test.ts) check currency and unit placement, missing values and wrapping. [Field geometry](../../frontend/screenshots/field-geometry.spec.ts) checks 40px controls, 8px radii, 16px values, 14px labels and 13px help text. [Form grids](../../frontend/screenshots/admin-form-grid.spec.ts) check wrapped labels, unequal hints, validation errors and stacking at 400px. |
| Metering points | [List tests](../../frontend/tests/metering-points-list.test.ts) cover sorting, assignment actions by role and accessible table headings. [Draft scope](../../frontend/tests/metering-draft-scope.test.ts) covers community changes and failed requests. [Browser tests](../../frontend/screenshots/metering-points.spec.ts) check keyboard editing, focus return and layout with long names and IDs at desktop and phone widths. |

Run the backend suite against PostgreSQL with Inter installed to verify PDF
layout, PDF/A output, template administration and the field catalogue.
Use the manual checks in §12 to review the rendered documents.
