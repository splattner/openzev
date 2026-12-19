# Baseline Spec: UI redesign — print-parity design system

- Spec ID: SPEC-2026-08-ui-redesign-pdf-style
- Status: Implemented (see §14 implementation notes; Phase 0's mockup gate was dropped, §7.8)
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

The app and its printable documents drifted into two product languages. The web UI uses a sky-blue Mantine ramp (`#0284c7` / `#f0f9ff`→`#0c4a6e` in `frontend/src/main.tsx:29-42`) plus a hand-rolled `frontend/src/index.css` (≈43 KB, ≈211 hardcoded hexes) and a slate `#0f172a` sidebar (`index.css:92`). The PDF system in `backend/templates/pdf/shared_pdf_base.html:23-42` already had a coherent forest/ink/paper system (`--brand-deep #0d2b1d`, `--brand #143828`, `--brand-mid #1f5c3a`, `--gold #bfa05a`, etc.) shared by invoice, contract, annual statement and financial summary via a single `<style>` partial. Three styling systems (hand-rolled CSS + Mantine v9 + MUI Data Grid on two pages) coexist; chart colors live in a 2-constant `frontend/src/lib/chartTokens.ts`.

The PDF preview is structurally wrong: `POST /api/v1/invoices/invoices/preview-pdf-template/` returns HTML and `frontend/src/pages/AdminPdfTemplatesPage.tsx` does `iframe.contentDocument.write(html)`. Browsers ignore `@page`, margin boxes, `position: running(...)`, mm geometry and PDF/A XMP — the preview can never match the shipped bytes. `frontend/src/pages/InvoiceDetailPage.tsx` has no document preview at all even though `Invoice.pdf_file` / `pdf_url` stores the artifact.

**Outcome:** the app and its documents read as one family. The web UI becomes a calm, scannable operating tool (readable hierarchy, disciplined density). Tokens and brand are shared between screen and print by construction, layout grammar is not copied 1:1, and previews embed the real PDF bytes. No per-ZEV branding; one product brand for every ZEV.

The redesign is also a **simplification, not a re-theme of the same complexity**: one date-picker system (`@mui/x-date-pickers` removed in Phase 2), zero `@mui/*`/`@emotion/*` packages after Phase 5 (TanStack Table replaces the Data Grid, Mantine replaces the last MUI widgets), and a dead-rule sweep that shrinks `index.css` — the frontend ends with less styling code than it started with.

---

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Design tokens | Single source `design/tokens.json` → generated `frontend/src/styles/tokens.css`, `styles/generatedTheme.ts` (Mantine), `lib/chartTokens.ts`, `backend/invoices/generated_chart_tokens.py` and `backend/templates/pdf/_tokens.css`; `shared_pdf_base.html` includes the generated PDF token file |
| Token semantics | Primitive layer = PDF names verbatim; semantic layer (`--app-bg`, `--surface-card`, `--border-default`, `--text-*`, `--interactive`, `--focus-ring`, `--status-*`) is what components reference; themes are maps of the same semantic names |
| Sidebar + chrome | Sidebar `#0f172a` → `--brand-deep`; active item = `--brand-pale` pill + 3px `--brand-mid` leading bar; `body` radials removed, `background: var(--surface)`; `.button` sky→green gradient removed |
| Preview fix | `preview-pdf-template` can return `application/pdf` (real WeasyPrint bytes); admin editor shows it in an `<iframe>` via object URL; invoice detail uses `pdf_url` only as the stored-artifact signal, then embeds the authenticated `/pdf/` blob in a paper frame; this branch adds the participant annual documents (Annual Statement + Tax Overview tabs) on `ReportsPage` (contract embed deferred) |
| Component hygiene | Tables (sticky header, tabular-nums, right-aligned money/kWh, 36–40px rows, hover, selected=`--brand-pale`); KPI cards (≤1 dark-accent variant per view); status pills (filled desaturated, never gold-on-white, never raw text); forms/modals/toasts/empty states; standardise date pickers on Mantine |
| Page pass | Dashboard → invoices list → participants → metering/imports → tariffs → settings → admin; login = quiet paper+mark; charts everywhere consume generated chart tokens |
| Tooling | `stylelint` `color-no-hex` + `scripts/check-frontend-hex.mjs` color sweep (hex + rgb/hsl functions) in `pr-quality.yml`; Playwright before-screenshot freeze + mockups gating |
| Dependency & code reduction | Five MUI `DatePicker` call sites → Mantine and `@mui/x-date-pickers` removed (Phase 2, incl. dropping the MUI half of `DateLocaleProvider`); MUI Data Grid → TanStack Table and the last MUI widgets → Mantine, removing all `@mui/*` + `@emotion/*` packages (Phase 5, own ADR); dead-CSS sweep of `index.css` with before/after size reported |

### Out of scope

- Framework rewrite (React 19 stays).
- PDF compiler swap (WeasyPrint + PDF/A-3b `invoices/pdf_render.py` stays; Typst revisit trigger = dropping free-form HTML overrides).
- HTML facsimile of the invoice — the detail page embeds the real PDF, not a second maintained HTML view.
- Dark mode (deferred; semantic layer makes it cheap later).
- `PdfTemplate` DB override behaviour — stored full standalone HTML keeps working; overrides that inlined old hexes are flagged stale via the existing `default_digest` mechanism.
- Per-ZEV branding — no per-ZEV logo/color, no ramp derivation, no tenant theme switcher. One brand for every ZEV (explicit follow-up if ever wanted).
- New UI library. No new MUI outside the two Data Grid pages.

---

## 3. Actors, permissions, and ZEV scope

No new roles. The redesign is visual and does not change authorization.

| Actor | Preview (HTML or PDF) | Template write/reset | Invoice/contract PDF embed |
|---|---|---|---|
| `admin` | `POST /invoices/invoices/preview-pdf-template/` (sample data, no tenant scope) | `GET/PATCH/DELETE /invoices/invoices/{pdf,contract-pdf,annual-statement-pdf}-template/` — `IsAdmin` (`views_templates.py:_AdminTemplateView`) | Can open any invoice/contract PDF (`pdf_url` / `contract-pdf/` stream) across all ZEVs |
| `zev_owner` | No | No (403) | Own ZEV invoices/contracts only (existing `HasZevAccess` + object checks) |
| `participant` | No | No | Own invoices/contracts only |
| `guest` | No | No | No |

`preview-pdf-template` is intentionally tenant-free: it renders the three sample contexts from `invoices/template_context.py` (`build_sample_invoice_context`, `build_sample_contract_context`, `build_sample_annual_statement_context`) so there is no ZEV scoping to enforce.

---

## 4. Data model and file model

No Django model or DB migration. The "model" is the token source file and its generated outputs.

### 4.1 `design/tokens.json` (single source of truth)

**File:** `design/tokens.json` (new; JSON; committed).

Top-level keys:

| Key | Value | Notes |
|---|---|---|
| `primitives` | `object` | PDF names verbatim, plus `--white` and the desaturated status fills (`--neutral-100` `#e2e8f0`, `--info-100` `#e0f2fe`, `--success-100` `#dcfce7`, `--danger-100` `#fee2e2`, `--warning-100` `#fef9c3` — the existing `.badge-*` families) — the only place hex literals may live |
| `semantics` | `object` | Alias map `semanticName → primitiveName` (e.g. `"--app-bg": "var(--surface)"`). Components reference semantics only. |
| `themes` | `object<string, object>` | The default theme is expressed by `semantics` directly (emitted as `:root`). `themes` holds only *alternate* maps (`paper-light`, `high-contrast`, etc.) once one ships — deferred until a tested use case exists. Adding a theme is a token-file change only (pure data: reassignment of the same semantic names to primitives/ramp steps; no component code branches). |
| `fields` | `object` | Frontend-only form-field dimensions (`--field-*`: height, type, radius, insets, label/help sizes, gaps). Dimension literals only — never hex, never `var()`; emitted to the frontend stylesheet only, so chart/PDF outputs stay color-only |
| `spacing` | `object` | Frontend-only layout lengths (`--space-8/12/16/24` → `0.5/0.75/1/1.5rem`). Suffixes give the pixel equivalent at a 16px root; the generator rejects a value that does not match its suffix. |
| `fontSize` | `object` | Frontend font sizes. `--font-size-N` equals `N / 16` rem, where `N` is a positive integer. |
| `radius` | `object` | `--radius-xs/sm/md/lg/xl` (`0.375rem` → `1rem`) + `--radius-pill` `999px`. Dimension literals; frontend-only, like `fields` |
| `shadow` | `object` | `--shadow-sheet` (hairline lift), `--shadow-raised`, `--shadow-overlay`. Each value is offsets plus `rgba()` layers (no hex, no `var()`); frontend-only |
| `charts` | `object` | Mirrors `invoices/pdf_charts.py:7-18` 1:1 (see §4.3) |
| `type` | `object` | Font families for screen (`'Inter Variable', Inter, …`) and print (`Inter, "Helvetica Neue", Helvetica, Arial, sans-serif` — Inter installed in the backend image, ADR 0032). Both stacks are validated as plain font-family lists (no `;{}<>`) and emitted: screen as `--font-sans` (`tokens.css`), print as `--font-print` (`pdf/_tokens.css`) and `_CHART_FONT_FAMILY` (`generated_chart_tokens.py`). Screen font sizes live in `fontSize`; tracking and numeric-policy properties are deferred until they are consumed by generated outputs.

The schema is purpose-built (no external token framework). DTCG 2025.10 (`.tokens.json`, `$value`/`$type` groups) is the recognized standard and the migration target **if** a design-tool pipeline (Figma Variables, Style Dictionary) ever enters the workflow — not adopted now: there is no design-tool consumer today and the generator stays dependency-free. The primitive → semantic-alias → theme structure already maps 1:1 onto DTCG concepts.

`primitives` verbatim (from `shared_pdf_base.html:23-42`):

```json
{
  "primitives": {
    "--brand": "#143828",
    "--brand-accent": "#9ec3ac",
    "--brand-deep": "#0d2b1d",
    "--brand-glow": "#d4e0d7",
    "--brand-ink": "#091a14",
    "--brand-light": "#d6ead9",
    "--brand-mid": "#1f5c3a",
    "--brand-muted": "#c8dccf",
    "--brand-pale": "#e8f0ec",
    "--chart-surface": "#fbfcfb",
    "--danger-100": "#fee2e2",
    "--danger-300": "#fecaca",
    "--danger-600": "#dc2626",
    "--danger-700": "#b91c1c",
    "--gold": "#bfa05a",
    "--info-100": "#e0f2fe",
    "--info-200": "#bae6fd",
    "--ink": "#0f172a",
    "--ink-soft": "#334155",
    "--line": "#e2e8f0",
    "--line-subtle": "#f1f5f9",
    "--line-strong": "#cbd5e1",
    "--muted": "#64748b",
    "--neutral-100": "#e2e8f0",
    "--subtotal-color": "#24352c",
    "--success-100": "#dcfce7",
    "--success-200": "#bbf7d0",
    "--success-600": "#15803d",
    "--success-700": "#166534",
    "--surface": "#f8faf7",
    "--canvas": "#f2f5f0",
    "--violet-200": "#ddd6fe",
    "--warning-100": "#fef9c3",
    "--warning-200": "#fde68a",
    "--warning-300": "#fde047",
    "--warning-800": "#854d0e",
    "--white": "#ffffff",
    "--zebra": "#f3f6f2"
  }
}
```

Semantic examples (final map decided in Phase 0; names below are normative):

- `--app-bg` → `var(--canvas)` (`#f2f5f0`, one step darker than the documents' `--surface` paper so white sheets stand off the page; replaces `index.css:4 #f8fafc` + sky radials `index.css:25-28`)
- `--surface-card` → `var(--white)` with `border: var(--line)` (replaces `card`/`table-card` `rgba(255,255,255,0.9)` / `rgba(148,163,184,0.2)`); semantics always alias primitives — never raw hex
- `--text-primary` → `var(--ink)`; `--text-body` → `var(--ink-soft)`; `--text-muted` → `var(--muted)`
- `--border-default` → `var(--line)`; `--border-subtle` → `var(--line-subtle)`
- `--interactive` → `var(--brand-mid)`; `--interactive-hover` → `var(--brand)`; `--focus-ring` → `var(--brand-mid)` 2px / 2px offset
- `--status-neutral` supplies neutral status fills; `--status-danger` remains for the public invoice cancellation notice. Badge treatments use the shared classes in §15; the unused info/success/warning status aliases are removed.
- `--sidebar-bg` → `var(--brand-deep)` (§15.2); `--sidebar-active` → `var(--brand-pale)`; `--sidebar-hover` → `var(--brand-mid)`; `--sidebar-line` → `var(--brand-mid)` (hairlines and scrollbar on the sidebar)
- §15 additions: `--text-heading` → `var(--brand-deep)` (h1–h4, as the documents set headings), `--border-strong` → `var(--line-strong)` (control borders: inputs, secondary buttons), `--surface-sunken` → `var(--zebra)` (table header band, hover, segmented tracks), `--accent-rule` → `var(--brand-mid)` (the header rule, active tab), `--sidebar-text` → `var(--brand-accent)` (sage, 7.9:1 on `--brand-deep`)

No raw hex may appear outside `design/tokens.json` and its generated outputs, and neither may raw `rgb()/rgba()/hsl()/hsla()` function literals — the original hex-only sweep missed an `rgba(0, 102, 204, …)` legacy sky-blue in the template editor, so the sweep now covers color functions too. Enforcement is split by surface: `stylelint` `color-no-hex` covers `frontend/src/**/*.css` (only the generated `frontend/src/styles/tokens.css` is allowlisted); hand-written TSX is enforced by the `scripts/check-frontend-hex.mjs` color sweep, which also walks the backend PDF/HTML templates and `invoices` Python (generated outputs, tests, and migrations exempt). The sweep's allowlist (`scripts/hex-migration-allowlist.json`) supports per-file `"path@alpha"` entries that sanction *neutral alpha scrims/shadows only* (`rgba()`/`hsla()` white/black/slate fades in `index.css`, the overlay modals, and the invoice/contract dark headers); hex and opaque `rgb()`/`hsl()` are never allowlistable. The JSON source is enforced by `node scripts/generate-tokens.mjs --check` + the idempotence test — JSON is not CSS and never sits in a stylelint allowlist.

### 4.2 Generated outputs (committed, produced by `scripts/generate-tokens.mjs`)

All five are pure derivations; hand-editing them is a lint/test error.

| File | Consumes | Consumed by |
|---|---|---|
| `frontend/src/styles/tokens.css` | `primitives + semantics + fields + spacing + fontSize + radius + shadow` → `:root` map, plus `--font-sans` from `type.fontFamily.screen`. `themes` supplies alternate `[data-theme]` maps when a second theme ships. | Imported by `frontend/src/styles/index.css` in the `tokens` layer. |
| `frontend/src/styles/generatedTheme.ts` | Mantine theme object: `primitives.brand` ramp + semantics (`primaryColor: "brand"`, `primaryShade: 6`, `fontFamily` sync with `index.css:2`) — replaces sky ramp `#f0f9ff … #0c4a6e` | Imported by `MantineProvider` in `main.tsx`; the entrypoint stays hand-written — generated code lives only in visibly generated files |
| `frontend/src/lib/chartTokens.ts` | `charts` block, emitted as **resolved literal strings** (Recharts props and SVG `fill="…"` need real color values; they do not resolve `var(--…)`) | dashboard cards (`components/dashboard/`), `MeteringChartPage`, `MeteringChart`, `TariffPriceHistoryChart`, `DynamicPriceHistoryModal`, `AnnualReportSection`, feasibility charts, `EnergyFlowChart`, `RawMeteringTable` (recharts); `BuildingsMap` (building footprints, Leaflet) |
| `backend/invoices/generated_chart_tokens.py` | `charts` block as plain Python constants (same literals as `chartTokens.ts`), plus `_CHART_FONT_FAMILY` from `type.fontFamily.print` | imported by `invoices/pdf_charts.py` and `invoices/annual_statement.py` (its SVG chart) — no duplicated color literals in Python; every chart `<svg>` root sets `font-family='{_CHART_FONT_FAMILY}'` because inline SVG does not inherit the document font |
| `backend/templates/pdf/_tokens.css` | `primitives` (same block as `shared_pdf_base.html:23-42`), plus `--font-print` from `type.fontFamily.print` (body and page-meta use `font-family: var(--font-print)`) | `{% include "pdf/_tokens.css" %}` from `shared_pdf_base.html` (or an equivalent `_tokens.html` partial) — the PDF stays the source of the same hex values; no hex drift between screen and print |

`scripts/generate-tokens.mjs` (new, no deps): reads `tokens.json`, validates its schema (required keys; semantics reference existing primitives; hex literals only inside `primitives`; `fields` holds only `--field-*` dimension literals), enforces strictly decreasing WCAG 2.1 relative luminance across the 10-step brand ramp (`--brand-pale` → `--brand-ink`) in both generate and `--check` modes, and emits the five files deterministically. A unit test `design/tokens.test.mjs` asserts that regenerating and diffing produces no changes (parity by construction), and a negative test runs the generator against a temp tree with the historical `--brand-glow` ↔ `--brand-muted` inversion (plus an equal-luminance tie) and asserts non-zero exit with the actionable inversion message in both generate and `--check` modes.

### 4.3 Chart token parity

`design/tokens.json:charts` defines the chart palette. `scripts/generate-tokens.mjs` emits it as resolved literals to `frontend/src/lib/chartTokens.ts` (Recharts props) and `backend/invoices/generated_chart_tokens.py` (PDF SVG), both of which take literal colour values; `--check` fails on drift. `frontend/src/lib/chartTheme.tsx` holds the shared Recharts config shapes (axis ticks, tooltip card, legend swatch) and no colours. Current values (Python names; TS uses the same names without the leading underscore, plus the screen-only `CHART_RATIO` and `CHART_CONSUMPTION`):

```python
_CHART_LOCAL = "#a58640"   # --gold darkened to 3:1 on white: local energy and production
_CHART_GRID  = "#164557"   # slate-blue: grid
_CHART_INK   = "#0f172a"   # = --ink; also CHART_RATIO (percentage lines)
_CHART_MUTED = "#64748b"   # = --muted
_CHART_GRIDLINE = "#e8edeb"
_CHART_AXIS  = "#94a3b8"
_CHART_BG    = "#fbfcfb"   # = --chart-surface
_CHART_LABEL = "#334155"   # = --ink-soft
_FLOW_LOCAL_CONS = "#5c4718"   # dark gold: own-use lines over local bars (screen only)
_FLOW_GRID_EXP   = "#132b1a"   # deep forest: feed-in
PROD_COLORS  = ["#a58640", "#7d6229", "#b0893a", "#8c6f2f", "#957637", "#5f4a1d"]   # each ≥3.2:1 on white
CONS_COLORS  = ["#a4553a", "#6a5a8c", "#8c4f6b", "#2f8a83", "#3b5b92", "#2e6f8e"]   # bluish hues last, away from grid
_OTHERS_COLOR = "#64776d"   # energy-flow "Others" node
_DIVERGING_POSITIVE = "#1f5c3a"   # positive half of the forest/red diverging pair
_CHART_LABEL_ON_FILL = "#fff"   # white labels on grid bars
# CHART_CONSUMPTION = "#1f5c3a" (TS only): metering IN series, price lines, self-sufficiency
```

Roles, the same on screen and in the PDFs (ADR 0032):

| Role | Token |
|---|---|
| Local energy and production; HT band | `local`, `prodColors` (producers) |
| Grid; NT band | `grid` |
| Consumption | `consumption` |
| One identity colour per consumer node in the energy flow | `consColors`, plain modulo |
| Feed-in | `flowGridExp` |
| Own-use lines drawn over `local` bars | `flowLocalCons` |
| Percentage lines | `ratio` |

The energy flow's local-consumption node and links use `local`, like the "used locally" bars. The metering charts colour IN (Bezug) `consumption` and OUT (feed-in or production) `local`, with the legend in series order. The metering data-quality bar is `DIVERGING_POSITIVE` / `local` / `NEGATIVE_COLOR`, and the feasibility fair-price band is a `muted` wash.

Readability rules. Every series colour is at least 3:1 on white (`local` 3.45:1; raw `--gold` would be 2.50:1, so charts never use it). `local` is 3.01:1 against `grid` and 4.38:1 against `flowGridExp`, so the stacked local/grid and local/feed-in segments, and the HT/NT lines, separate by colour alone. `grid` and `flowGridExp` are both dark and differ in hue and lightness. Lines that cross bars (`ratio`, `flowLocalCons`) carry a surface-coloured halo (`.chart-line-halo` in `charts.css`). Invoice bar labels use ink on local gold and white (`labelOnFill`) on grid blue. Text never takes a series colour (§5.2): tooltip items and legend text use `--text-body` (`charts.css`); energy-flow percentages and the feasibility tooltip use ink beside a swatch.

The annual-statement SVG chart and two `pdf_charts.py` accents previously carried pre-redesign literals (`#4caf50`, `#90a4ae`, `#888`, `#eee`, `#666`, `#fff`, `#eef5f0`). Nothing is in production, so they were remapped onto the shared palette instead of being frozen: ZEV/grid bar portions use `_CHART_LOCAL`/`_CHART_GRID` (the same local/grid pair as every other PDF chart), y-axis ticks `_CHART_MUTED`, month/legend labels `_CHART_LABEL`, gridlines and the metering daylight band `_CHART_GRIDLINE`, and on-bar labels on grid segments the `charts.labelOnFill` entry (`#fff`, emitted to the Python module; the screen-side TS emitter omits it — no screen chart currently paints on-bar labels). The legacy HTML templates were swept in the same pass: `annual_statement_pdf.html` and `financial_summary_pdf.html` now include `pdf/_tokens.css` and reference `var(--…)` — their `#2c5f2e` chrome became `--brand-mid` accents on `--brand-deep` dark table headers (white header text, matching the invoice's line-items treatment), the grey ladder collapsed onto `--ink`/`--ink-soft`/`--muted`/`--line`/`--line-subtle`, and `#f0f9f0` highlight washes became `--brand-pale`; the invoice/contract white fills use `var(--white)`. No pre-redesign colour value is retained anywhere outside `design/tokens.json` and its five generated outputs. The one sanctioned exception: neutral alpha scrims/shadows (white/black/slate `rgba()` fades in `frontend/src/styles/`, the overlay modals, and the invoice/contract dark headers) stay raw, allowlisted per file via `"path@alpha"` entries in `scripts/hex-migration-allowlist.json` — the sweep still rejects hex and opaque `rgb()`/`hsl()` in those files (see §5.1 enforcement).

### 4.4 `frontend/src/styles/` contracts retained

The existing management-page contracts from `2026-04-frontend-management-page-design.md:100-112` (`.page-stack`, `.card/.table-card/.stat-card`, `.button*`, `.badge-*`, `.actions-row*`, `.participant-*/.metering-*/.tariff-*/.invoice-*`) remain the design system. This change re-skins them (values → `var(--semantic)`) and does not introduce a second component library.

### 4.5 Deleted

- `frontend/src/App.css` — unreferenced Vite scaffolding (git-tracked but imported nowhere in the bundle); deleted.

---

## 5. Design philosophy (binding constraints on the implementation)

### 5.1 The PDF is a sibling, not the parent

The PDF language is an excellent print system and a mediocre spec for a dense billing app. Copying it verbatim onto CRUD pages produces worse scanability (uppercase + tracking everywhere), a flat brochure-like admin, motif overuse (gradient cards on every button), and drift between two maintained "invoice views".

**Share tokens, brand and chart palette. Do not share layout grammar 1:1.**

> **Amended by ADR 0032 (§15).** The typeface is now shared (Inter on screen
> and in every document), and so are the documents' meaning-carrying elements:
> the header rule, the forest headings, the figure tile, the sage status
> pill and the kicker table labels. Page geometry, `@page` machinery and
> print-specific gradients stay in documents. The screen sidebar uses a
> subtle forest gradient (§15.2). The table
> below is kept as the historical baseline; where it disagrees, §15 wins.

| Keep from the PDF | Do NOT copy to screen | Improve on both |
|---|---|---|
| Forest/ink/paper palette (`--brand*`, `--ink*`, `--surface`, `--zebra`) | 9.5pt / Helvetica print scale — screen stays `Inter Variable` (`index.css:2`, `main.tsx:25`) at functional sizes | Type hierarchy: page title 1.5–1.75rem/650/−0.02em + one-line description; labels 0.75–0.8125rem/500; uppercase only for true section kickers via `text-transform`, never in translation strings |
| Tabular numerals for CHF/kWh (`font-variant-numeric: tabular-nums`) | Uppercase `.eyebrow` on every field label | Fewer boxes: one card surface, more whitespace, radius 8/10px, shadows only on overlays |
| One accent (gold *or* mid-green), once per view | `.amount-card` gradient + `.amount-card-shine` circle repeated as button chrome (`invoice_pdf.html:91-113`; the contract analogue is `.tariff-card`/`.tariff-card-shine` at `contract_pdf.html:122-144` — the contract template has no `.amount-card`) | Tables: sticky header, right-aligned quantities/money, 36–40px rows, hover, selected = `var(--brand-pale)` |
| Dark-header hairline tables (`line-items thead th` `var(--brand-deep)`) | `document-header` anatomy as page chrome for Imports/Tariffs/Admin | Status: small filled desaturated pills (`.badge-*` remapped), never raw text |
| Shared chart palette (PDF ≡ dashboard) | Brand dots / accent bars / shine circles as recurring chrome | Dashboard: one hero number + 3–4 KPIs + one energy-flow + short exception list |
| Paper + ink calm (`--surface #f8faf7`, `--ink #0f172a`) | | Login: quiet paper + brand mark (no gradient circus) |

### 5.2 Gold usage (WCAG AA)

`--gold #bfa05a` on white `#fff` is contrast `~2.5:1`. WCAG AA requires `4.5:1` for normal text (`3:1` for large/bold ≥18pt/14pt-bold) — gold-on-white **fails** and would block the Phase 4 contrast audit. The PDF already obeys this: gold is only `savings-row.highlight .savings-value` on `var(--brand-deep)` at `9pt/900` inside `.amount-card` (`invoice_pdf.html:180-184`). Binding rule:

- `--gold` may be a background behind contrasting dark text or a decorative rule
  or dot; words must also convey any state. On dark brand surfaces it may be
  display text at `≥16pt` or `≥14pt/700`. The sidebar uses its pale active row,
  without a gold mark.
- Never use raw `--gold` as text on white or other light surfaces. Dark-gold
  warning text uses `--warning-800`; gold fills use a contrasting dark foreground.
  Status, count and notice treatments are defined in §15, including these uses.
- Manual axe-core / browser contrast check in Phase 4 must pass at AA+ (see §9).

### 5.3 Screen quality bar (review checklist on every PR)

- Page title + description; toolbar = filters left, primary action right, no second card wrapper.
- Sidebar: forest gradient (§15.2), sage text; active item = pale row (`--sidebar-active`, `--brand-deep`, 600) (§15).
- Page header ends in the documents' rule (hairline + short `--accent-rule` segment) unless the page has tabs, whose strip carries it; sheet titles are plain forest headings (no dot).
- Focus uses `2px solid var(--focus-ring)` with a default 2px offset. Sidebar links and tabs draw the ring inside their scrolling area. The ring covers Mantine widgets (`DatePickerInput`, `Menu`, `Switch`) via global `:focus-visible` + Mantine `focusRing`. Exception: programmatic focus targets that are not tab stops (the shell's `main` and the page `h1`, focused by the skip link and after navigation) show no outline.
- Readability > "premium": for a Swiss billing tool, clear > ornamental.

---

## 6. API contracts

### 6.1 PDF template preview — PDF output (admin-only)

**Endpoint:** `POST /api/v1/invoices/invoices/preview-pdf-template/` — `PdfTemplatePreviewView` (`invoices/views_templates.py:229`, `permission_classes=[IsAdmin]` via `_AdminTemplateView`). Audit behaviour: the mutation endpoints (`PdfTemplateView` PATCH/DELETE) are audit-logged and DENIED-log non-admin 403s via `denial_audit`; the preview endpoint is stateless and does not override `denial_audit`, so neither its successes nor its 403s are audit-logged — unchanged by this spec.

Today the view renders the submitted `content` with a sample context and returns `{ html }`. This change keeps HTML as a debug toggle and adds real PDF output:

| Field | Type | Notes |
|---|---|---|
| `content` | `string` | Required, non-blank — blank/whitespace → `400 {"error": "Template content is required."}`. Capped at `MAX_TEMPLATE_CHARS` (500 000 chars) on **both** the preview and the `PATCH` save path — oversized → `400 {"error": "Template content exceeds the …-character cap."}` — so a pasted megabyte-scale document cannot pin a WeasyPrint worker at preview time, or later at document/email render time once stored. Preview renders **non-strict** (`views_templates.py:81` — "preview stays non-strict so admins can type in progress"): syntax errors reject with `400 {"error": "Template rendering error: …"}`, unknown *output* variables render empty. The `strict-validation` engine + `string_if_invalid` sentinel rejection (with its documented limitation that variables consulted only in `{% if %}/{% for %}` control flow are not detected) applies at `PATCH` save time only. |
| `template_type` | `"invoice" \| "contract" \| "annual_statement"` | Default `invoice`. Selects the sample context builder in `invoices/template_context.py`: `build_sample_invoice_context()` / `build_sample_contract_context()` / `build_sample_annual_statement_context()`. Unknown values → `400 {"error": "Unsupported template type."}` — the preview validates the body-supplied type; the PATCH save path keeps the helper's invoice fallback (its `template_type` arrives from fixed URL routes). |
| `output` | `"html" \| "pdf"` | Default `html` for backwards compat; `pdf` requests real bytes. Also accepted as `?output=pdf` query param — either form selects PDF output. (The specced-elsewhere `?format=pdf` spelling is unavailable here: DRF's `URL_FORMAT_OVERRIDE` content negotiation intercepts unknown `format` values with a 404 before the view dispatches.) |

**Behaviour:**

- Resolve sample context for `template_type` (same helpers the existing preview and `PdfTemplateView` validation already use; invoice sample already gained `unit_label` and `zev.invoice_language`, contract sample `payment_terms_unit` so no variable is falsely flagged unknown — see `2026-08-contract-pdf-redesign.md:604`).
- Render: `Template(content).render(Context(sampleContext))` via `_render_with_sample_context` (`views_templates.py:68`, non-strict). Unlike `invoices/pdf.py:_render_template` there is no `render_to_string` fallback — preview content is a complete template body, not an include-bearing partial. The contract sample context sets `is_preview: True` (`template_context.py:191`) so `{% if is_preview %}` placeholder prose (`local_tariff_note_placeholder`, `additional_placeholder`) renders in contract preview but never on issued documents; the invoice and annual-statement sample contexts do not set the flag today.
- If `output == "html"`: return existing shape `200 { html }` (unchanged; debug mode). The frontend renders debug HTML as **escaped source text** — it is never written into an iframe or executed. (`iframe.contentDocument.write` of server-rendered admin HTML is a same-origin script-execution footgun even admin-only: a template pasted from elsewhere could run script in the app origin.) Render errors → `400 { error: "Template rendering error: …" }`; blank content → `400`.
- If `output == "pdf"`: pipe the rendered HTML through the existing `invoices/pdf_render.py:render_pdf(html)` (WeasyPrint → PDF/A-3b, XMP `pdfaid` + sRGB OutputIntent + font subsets, same helper contract/financial-summary already use). Return `200` with `Content-Type: application/pdf`, `Content-Disposition: inline; filename="preview-{template_type}.pdf"`. Template-level failures (syntax errors, unrenderable input) → `400 { error }` (same error surface as HTML mode); unexpected renderer/infrastructure failures → `500 {"error": "PDF rendering failed."}` — deliberately generic (WeasyPrint exceptions can carry server paths); the server log records the exception class and bounded frame locations. Preview content is capped at a documented maximum size (oversized → `400`) to bound WeasyPrint work. No `PdfTemplate` row is written — preview is stateless.
- No tenant or ZEV scoping — sample data is synthetic.
- Parity ≠ byte-equality: sample contexts, timestamps and generated IDs differ from issued documents. The guarantee is the same rendering pipeline, template version, token output and PDF profile — the preview is visually and structurally representative of the issued document.
- Server-side fetch policy: `render_pdf` passes WeasyPrint a `URLFetcher` restricted to `data:` URIs (`invoices/pdf_render.py:ALLOWED_URL_PROTOCOLS`). Every shipped template is fully inline (inline CSS, inline SVG, zero external references; the PDF/A ICC profile ships inside the weasyprint package and bypasses the fetcher), so document rendering needs no other protocol. Local-file reads (explicit `file:` URLs, and relative URLs resolved against `base_url`) and outbound http/https/ftp from admin-editable template content are denied on **both** the preview and the issued-document paths — WeasyPrint fetching is an SSRF/local-file-exposure consideration even on an admin-only surface. A rejected resource degrades like a missing one: WeasyPrint logs it and renders without it.

**Frontend consumer:** `frontend/src/lib/api/invoices.ts:previewPdfTemplateBlob(content, templateType, signal?)` — blob fetch posting `output:"pdf"` with `Accept: application/pdf` (when a client sends `Accept: application/pdf`, the view falls back to its default renderer instead of answering 406, since the success payload is opaque bytes produced outside DRF renderers); `AdminPdfTemplatesPage.tsx` renders the blob as an object-URL `<iframe title="PDF preview">` (native viewer gives A4 pagination/fidelity for free). The loaded template renders at once; later content changes are debounced 700 ms. Both go through one shared `renderPreview(source)` callback that owns the revision counter (discards out-of-order responses) and the `AbortController` (cancels superseded requests — a slow WeasyPrint render can otherwise finish after a newer one). Error handling rechecks both guards after asynchronously decoding an error body, so an older failure cannot overwrite a newer preview result. Auto-render fires whenever the preview view is visible and content changes; because editor and preview are mutually exclusive views, typing never renders — in practice this is one render on entering the preview and one after each editor round-trip, and it applies to every template size (the backend preview cap bounds pathological content). The last object URL stays visible with a transient "re-rendering…" state; after a replacement URL is installed, the previous URL is scheduled for revocation after 10 seconds, and the active URL is revoked on unmount. An HTML/source toggle stays for debugging pasted snippets — displayed as escaped text, never executed; an explicit render button remains for manual re-renders.

**View name:** `PdfTemplatePreviewView` (existing). Permission and audit behaviour unchanged. No new URL — same path, new output mode.

### 6.2 Invoice detail — embed the real PDF

No new backend endpoint required, but the frontend behaviour is specified here because it is the "looks like the PDF" guarantee:

- `frontend/src/pages/InvoiceDetailPage.tsx` — after loading `GET /api/v1/invoices/invoices/{id}/`, read `invoice.pdf_url` (from `InvoiceSerializer.pdf_url` / `Invoice.pdf_file` [storage](2026-03-invoice-lifecycle-and-communication.md#81-pipeline)). If `pdf_url` is present, render:
  - operational chrome **above** a paper-style frame: page header (invoice number title, participant/period subtitle, back link), a `grid-4` card row (status pill from the `invoice.status.*` i18n namespace — there is no `status_display` field on `InvoiceSerializer` or the `Invoice` TS type — plus total/subtotal/VAT CHF cards), and an energy-totals card (local/grid/feed-in kWh), then
  - the blob-fetched artifact in an `<iframe src={objectUrl}>` inside `class="pdf-frame"` (`border: 1px solid var(--line)`, `border-radius: 8px`, `background: var(--surface)`), with `PdfPreview`'s open-in-new-tab fallback. The invoice and participant annual-statement embeds both fetch authenticated blobs and render object URLs, so they work with cookie- and token-based auth and across `Content-Disposition` values; an iframe `src` cannot attach an `Authorization` header, and the iframe never navigates to an API URL directly. `usePdfObjectUrl` associates state with the active request identity, removes a superseded document immediately, ignores out-of-order completions, and revokes object URLs on replacement, disable, and unmount.
- If `pdf_url` is null (rare — invoice created but `generate_pdf` not yet run), show a "Generate PDF" affordance that calls the existing `POST /api/v1/invoices/invoices/{id}/generate-pdf/` (`HasZevAccess`, returns `{ pdf_url }`) and then embeds the result. No new generate-if-missing endpoint — reuse the existing action.
- This is a restructure, not a facsimile: no second HTML rendering of line items in the detail page that would drift from the PDF (rejected alternative §11).

`ReportsPage` mounts `ParticipantYearDocuments` for participants. Both report
views render `components/YearPicker.tsx`; range, previous-year default and
rollover reconciliation stay in ReportsPage, management pending disabling
stays with its mutations, and the participant control retains its visible
associated label. Annual Statement
generates on entry; Tax Overview generates on first selection. The shared year
label sits beside its selector. Each tab keeps its PDF for Download, Open in new
tab, and revisits. Retry refetches only that tab. Changing year or participant
resets the relevant PDFs. Admins and owners use the whole-ZEV ZIP export.

Contract embedding (`GET /api/v1/zev/participants/{pk}/contract-pdf/`) remains
deferred until a participant detail surface can host the viewer.

### 6.3 New endpoint: authenticated PDF download

`GET /api/v1/invoices/invoices/{id}/pdf/` (``InvoiceViewSet.download_pdf``).
Returns the stored PDF artifact via ``FileResponse`` (``Content-Type: application/pdf``).
Permission: ``IsAuthenticated``; scoping is enforced by the invoice's queryset
(owner/participant only, via ``scope_queryset``). Returns 404 if no ``pdf_file``
is stored or the user is out of scope; 401 for anonymous.

See also: ``frontend/src/lib/api/invoices.ts`` ``fetchInvoicePdfBlob()``.

`PdfTemplate` CRUD (`GET/PATCH/DELETE` per template name), `valid_from/valid_to` ZEV settings, and `AppSettings.load().date_format_short` (used by both `_build_template_context` and the contract context via `invoices/dates.py:format_date_value`) are unchanged. Template save-time validation and `is_stale` (`default_digest` sha256, migration `invoices/0009`) already shipped and stay as-is.

---

## 7. Frontend

### 7.1 Approach

Re-skin in place; no new UI library; one token sweep. Existing contracts from `2026-04-frontend-management-page-design.md` (`.button`, `.badge-*`, `.card`, `.page-stack`, `StatCard`, `ActionMenu`, `FormModal`) are extended, not duplicated. No new MUI outside the two Data Grid pages; dates/comboboxes/overlays = Mantine (`DatePickerInput`, `Popover`, `DatesProvider`).

### 7.2 Token sweep

**Files first touched (Phase 1):**

- `frontend/src/main.tsx:24-43` — replace sky ramp (`#f0f9ff`→`#0c4a6e`, `primaryShade:6`, `primaryColor:"brand"` sky) with brand ramp derived from tokens (`--brand-deep` base, `--brand-mid` interactive, `--brand-pale` hover). Update sync comment re `fontFamily` (superseded: ADR 0032 sets Inter on screen and in the PDFs, §5).
- `frontend/src/index.css` — full tokenisation (the rules were later split into topic stylesheets under `frontend/src/styles/`, imported in cascade order from `frontend/src/styles/index.css`, #1016):
  - `:root` `background: #f8fafc` (`index.css:4`) + `body` radials (`index.css:25-28` sky+green) → `background: var(--app-bg)` (`--surface #f8faf7`).
  - `.sidebar` `background #0f172a` (`index.css:92`) → `var(--sidebar-bg)` (`--brand-deep #0d2b1d`).
  - `.eyebrow #38bdf8` (`index.css:186`) → `var(--text-muted)` (`--muted #64748b`) or brand-mid where on-dark needs it; uppercase + `0.08em` only on true section kickers, not every form label.
  - `.button` sky→green gradient (`index.css:1041` `#0284c7→#16a34a`) → `background: var(--interactive)` flat (with hover `var(--interactive-hover)`); retain `.button-secondary/.button-danger/.button-compact` as semantic but remapped to tokens.
  - `.card/.table-card/.stat-card` `rgba(255,255,255,0.9)` + `rgba(148,163,184,0.2)` → `var(--surface-card)` + `var(--border-default)`; collapse double border+shadow on section cards.
  - `.badge-*` remap (`index.css:979-1019` `#e2e8f0`/`#e0f2fe`/`#dcfce7`/`#fee2e2`/`#fef9c3` families) → `--brand-pale`/`--status-*` semantics (filled desaturated, `font-weight:700`, never gold-on-white).
  - `.page-stack th` / `.raw-metering-*` header treatments → `var(--surface-card)` / `var(--border-default)` / `--brand-deep` dark-header variant only for document-like tables.
  - Global `:focus-visible { outline: 2px solid var(--focus-ring); outline-offset: 2px }` (covers Mantine + MUI).
  - Inputs/selects `border #cbd5e1` / `background #fff` → `var(--border-default)` / `var(--surface-card)`; errors stay `#fee2e2/#991b1b` but derived via semantics.

A `rg --pcre2 '#[0-9a-fA-F]{3,8}\b' frontend/src` inventory is committed as a Phase 0 grep table in this spec's PR description, mapping each hex → semantic (not as a repo file). `stylelint` (next) prevents new hexes from Phase 1 onward.

### 7.3 Typography

- One typeface (ADR 0032): the app sets `var(--font-sans)` (`'Inter Variable'`, loaded from `@fontsource-variable/inter/opsz.css` so display sizes use Inter's optical-size axis); every document sets `var(--font-print)` (Inter, installed in the backend images as Debian `fonts-inter`, falling back to the former Helvetica/Arial chain). The Swiss QR payment part keeps its standard's fonts (Liberation Sans via `qrbill`).
| Role | Size | Treatment |
|---|---|---|
| Page title | `--font-size-28`, `--font-size-24` at ≤640px | 700, `-0.025em` tracking, `--text-heading` |
| Page description | `--font-size-15` | Muted, up to 76ch |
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
- Management page titles use `PageHeader` (`h1`), outside data/scope state
  branches. Embedded views inherit the host title; see the management-page
  reference spec for the shell contract.

### 7.4 Tables

- Plain tables (`.page-stack table`) + the shared `frontend/src/components/DataTable.tsx` (TanStack) styled by the `.data-table` CSS contract (sticky header, `td.numeric`, hover). The planned bridging module `frontend/src/lib/dataGridTheme.ts` was never needed — MUI was retired in one sweep rather than re-themed first.
- **Header:** sticky cells on a `--brand-deep` band, with matching bottom border and white uppercase labels (`--font-size-11 / 650 / 0.05em`). Sort buttons inherit the label styling and use a white focus ring on dark headers. Document line-item tables and `.participant-table` use the same band; the raw metering grid keeps its light header. Fractional-pixel seam handling lives in `table.css`.
- **Rows:** `44px` (`2.75rem`) at `--font-size-14`, `--border-default` separators except under the last row, hover and keyboard focus within a row use `--surface`, selection `--brand-pale`. Quantities and money align right with tabular numerals. DataTable cells have `0.75rem` horizontal padding; `td code` identifiers do not wrap. Optional zebra rows use `--zebra`.
- **Sheet alignment:** tables meet the sheet's sides, and its top/bottom edges when they open/close the sheet. Outer-cell text aligns with sheet headings. Corners match the sheet at its outer edges and remain square within it. A nested final table opts into bottom alignment with `.sheet-table-body`; do not infer that intent from an unclassed wrapper. Document scrollbars meet the panel's bottom above the hidden phone cards. The margin and corner rules live in `sheet.css` and `DocumentCards.css`.
- **Scrolling:** wide tables stay inside `.table-scroll`. Its height is bounded; headers stick within that scrollport, while page scrolling moves the panel as a whole. ZEV, account, VAT and feature lists use this shared wrapper.
- **Cards and sorting:** follow the approved [responsive-table contract](2026-04-frontend-management-page-design.md#72-information-architecture-rules), including category-only tariff headings, retained order and focus recovery. Card dividers still span the sheet; content keeps the sheet inset.
- Row actions (`td > .button`, `.actions-cell-content > .button`): a primary action renders as a forest outline, a destructive one quiet (paper, `--danger-700` text, red tint on hover); only the page's own primary action is solid (§15).

### 7.5 Cards and chrome

- KPI cards: `StatCard` (`frontend/src/components/StatCard.tsx`) mirrors the documents' `.kpi-card` — uppercase kicker label (`.stat-label`, hyphenated), the figure with its unit set apart (`.stat-figure` + `.stat-unit`: the caller passes the figure as `value` and the unit as `unit`, set after it, or `currency`, set before it, joined by a no-break space; `value={null}` shows a dash without the unit). A figure never wraps (`white-space: nowrap`); a string value with neither unit nor currency (a date and time, a label) is `.stat-figure--text` and wraps (`overflow-wrap: anywhere`), optional hint, and an optional `info` note (a small info mark beside the label that shows the text in a bubble on hover, keyboard focus and tap; `.stat-info*`; never the only route to what a figure means, UI patterns §10.3 rule 8; not on a pressable tile) — one dark accent variant max per view (`stat-card--accent` `var(--brand-deep)`/`--brand-accent` on dark). `.stat-grid` is `repeat(auto-fill, minmax(min(100%, 150px), 1fr))` (`.stat-grid--wide`: 220px): `auto-fill` keeps the empty columns, so a tile is as wide as in a full row and one or two tiles do not stretch over the card, while a narrow screen still shares the row from the minimum up. In `.stat-grid`, `.kpi-row` and `.grid`, tiles are subgrids spanning three rows, so label, figure and hint align across a row; the value line is the size container and figures scale with `clamp(1.125rem, 16cqi, 1.625rem)` (the tile itself cannot be a container: layout containment disables subgrid). The accent tile is flat `var(--brand-deep)`, like the documents' dark cards: the PDF's `.kpi-card--accent`, the invoice `.amount-card` and the contract `.tariff-card` carry no gradient, glow or shadow, because transparency prints unevenly (WeasyPrint draws a blurred `box-shadow` in tiles that leave hairline seams).
- Interactive `StatCard` severity filters use value tones, a selection outline
  and the shared focus ring. Hover adds `--shadow-raised` to unselected buttons without moving them. Labels, values and hints remain phrasing content
  inside the native button; `aria-pressed` always exposes the toggle state.
- Login (`frontend/src/pages/LoginPage.tsx`) places the sign-in or MFA form
  beside the logo, optional registration action and decorative solar village.
  Recovery sits beside the password label. Tab moves from email to password
  to recovery. At 45rem and below the logo moves above the form and the
  lower panel appears only when registration is enabled. Forced colours hide
  the illustration. The footer follows the sheet in document flow.
- Verification, password recovery, email change, OAuth callback, sign-in links
  and participant onboarding share a centred `.card.verify-card` inside `main`.
  Titled steps use one 24px `h1`. Pending link and callback messages use
  `role="status"`. When a link resolves in place, focus the next heading or
  MFA input unless an alert announces the error.

### 7.6 Date pickers

Standardise on Mantine (`DatePickerInput` + `DatesProvider`). In Phase 2, cut over the five existing `@mui/x-date-pickers:DatePicker` call sites (`ZevGeneralSettingsFields`, `AdminVatSettingsPage`, `TariffFormModal`, `MeteringAssignmentFormModal`, `TariffVersionModal`) to Mantine `DatePickerInput`; reduce `DateLocaleProvider` to its Mantine `DatesProvider` half (drop `LocalizationProvider`, `AdapterDayjs`, and the MUI `localeText` maps); and remove the `@mui/x-date-pickers` dependency — one date-picker system instead of two, net dependency reduction. This is a data-contract migration, not a cosmetic swap: every picker must keep submitting and displaying the same plain civil dates in the existing format (ADR 0007 UTC-storage/civil-display) with no `Date`-object round-trip that shifts timezones; per-picker tests assert the submitted format is unchanged.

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
- `usePdfObjectUrl(fetcher, enabled)` returns `{url, blob, loading, error}`. It rejects declared non-PDF types, clears stale state when the fetcher changes, aborts superseded browser requests, and revokes URLs on replacement, disable, or unmount. `AdminPdfTemplatesPage` retains its separate debounce and last-successful-frame behavior.
- `openInNewTabFetcher` supplies a fresh or cached blob. `PdfPreview` reserves the tab during the click, then navigates it to a separate object URL, revoked after 60 seconds. A failed fetch falls back to `src`.

### 7.8 Code-only mockups (Phase 0 gate — dropped in practice)

The planned dev-only mockup routes `frontend/src/pages/design/PreviewDashboard.tsx` / `PreviewInvoiceDetail.tsx` / `PreviewCrudPage.tsx` were never created: the token sweep went straight onto the live pages, and the regenerated user-guide screenshots (Phase 4) served as the acceptance artefacts instead. The remaining Phase 0 references in this spec read as history, not inventory.

### 7.9 Routes and query keys

| Page | File | Route | Query key | Mutation |
|---|---|---|---|---|
| Dashboard | `frontend/src/pages/DashboardPage.tsx`; role bodies in `frontend/src/features/dashboard/`; cards in `frontend/src/components/dashboard/` | manager `/dashboard` (Energy balance) + participant `/` | `queryKeys.metering.dashboardSummary({…})` + `queryKeys.metering.hourlyProfile(…)`; participant also `queryKeys.invoices.mine()` | none — read-only; layout in [Dashboard](#dashboard) below |
| [Analysis](2026-12-analysis-page.md) | `frontend/src/features/analysis/AnalysisPanel.tsx` inside `DashboardViews` | `?tab=analysis` on Energy balance or Dashboard | `queryKeys.metering.analysis(zevId, …)` per scope, period and granularity | Read-only comparisons, recorded ZEV feed-in or personal source mix, heatmap and monthly trend |
| [Savings](2026-12-participant-savings.md) | `SavingsPanel` inside `DashboardViews` | `/dashboard?tab=savings` with a live personal link | `queryKeys.metering.savings(userId, params)` | Read-only estimate on submit |
| Reports | `frontend/src/pages/ReportsPage.tsx` + `frontend/src/features/reports/ParticipantYearDocuments.tsx` | `/reports` (participant branch also served at `/me/statement`) | none (manager mutation + local `usePdfObjectUrl` state) | `downloadAnnualStatement({year, zev_id?}, signal?)` behind the participant Annual Statement tab; `downloadFinancialSummary({year, zev_id?}, signal?)` — management requests use the selected ZEV; participant tabs supply it when there are multiple community entries. ScopeGuard gates the management content. Managers get the annual ZEV report (`AnnualReportSection`, spec `2026-09-annual-zev-report.md`), then an **Annual documents** grid with the tax-overview mutation card and the whole-ZEV ZIP card (`AnnualStatementsExportCard`; `/billing/statements` redirects here); participants get the document tabs (shared year selector above, per-document description + Download/new-tab row above one full-width viewer). Each tab's hook sits above its `Tabs.Panel` so inactive documents keep their state; panels are keyed by document/user/year, the feature by user id, and the fetcher identity changes with year, document descriptor, or retry attempt. |
| Participant statement | `frontend/src/pages/ReportsPage.tsx` + `frontend/src/features/reports/ParticipantYearDocuments.tsx` | `/me/statement` (participant-only canonical host; `/reports` serves all three roles) | none (local `usePdfObjectUrl` state per document) | Statement generates on entry, tax overview on first selection; revisits, Download, and Open-in-new-tab reuse the loaded blob; per-document Retry; year change preserves the tab and fetches only the active document; user change/unmount disposes all participant document state. |
| Invoices list | `frontend/src/pages/InvoicesPage.tsx` (`InvoicesContent` shared with Billing hub) | `/billing/invoices` | `queryKeys.invoices.periodOverview(...)` = `['invoices', 'period-overview', zevId, periodStart, periodEnd]` (`lib/api/queryKeys.ts`) | `generate/approve-all/send-all` invalidates period-overview |
| Invoice detail | `frontend/src/pages/InvoiceDetailPage.tsx` | `/billing/invoices/:invoiceId` (`AppRoutes.tsx:242`) | `queryKeys.invoices.detail(invoiceId)` = `['invoices', 'detail', invoiceId]` (`queryKeys.ts:48`) | `generate-pdf` → refresh `pdf_url`; `fetchInvoicePdfBlob` → `usePdfObjectUrl` → `PdfPreview` object URL |
| Template editor | `frontend/src/pages/AdminPdfTemplatesPage.tsx` | `/admin/pdf-templates` | `queryKeys.admin.invoicePdfTemplate()` / `.contractPdfTemplate()` / `.annualStatementPdfTemplate()` = `['admin', 'pdf-template', <type>]` (`queryKeys.ts`) | `previewPdfTemplateBlob` debounced → object URL |
| Participants etc. | existing | existing | existing | existing — re-skin only |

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
that header is hidden. The documents list keeps `CHF 114.94` in each cell.
Row models, permissions, workflow eligibility and pagination stay with each
list.

#### Dashboard

`DashboardPage` owns the header and the billing period (above). Its interval is
the selected ZEV record's `billing_interval`, else the selected membership's
`zev_billing_interval`. Without either interval, the selector and analytics
requests wait; invoice loading remains independent. Inside a
`ScopeGuard` with the `kpiRow` skeleton, it renders `ManagementDashboardBody` for
ZEV-scoped roles or `ParticipantDashboardBody` for participants. Both bodies use
`DashboardViews` with `AppTabs` for Balance (Overview for participants) and
[Analysis](2026-12-analysis-page.md). Both tabs share one `PeriodSelector` and
the manager's participant filter. Two choices use a visible `ChoiceFilter` radio
group. Analysis swaps resolution for a comparison filter and uses the descriptions
`pages.analysis.community` and `pages.analysis.personal` respectively.
Savings shares the explicit period and offers only the account's own live
participations, independent of the manager's filter. Both bodies suspend
balance and hourly requests on Savings. The monthly disclosure uses a
`ChoiceFilter` to switch measures in one table with a row per month.
The following describes the default tab. Each body
starts with the period selector and a resolution select (hour / day / month,
default day) and shows a retryable notice when the summary fails. Summary KPIs
and charts depend on the summary query. Hourly profiles and participant invoices
render independently of summary loading or failure; manager profiles require a
participant selection. Both bodies use `HourlyProfileSection` in
`frontend/src/components/dashboard/` for profile loading, errors and retry.
Profile loading uses a card skeleton and a live status.
Profile Retry refetches only the profile and retains keyboard focus in its
section. Failed refreshes keep cached data visible with a refresh-specific
notice. Empty/null profiles are hidden. The page is read-only: report exports
live on Reports; participant invoice PDF actions remain on the dashboard.

The balance, consumption split and hourly profile charts fit the kWh axis to
its labels (`width="auto"`) and disable alphabetical legend sorting
(`itemSorter={null}`). Balance and consumption split favour the first and last
dates with a 12 px minimum tick gap.

- **Header.** The title is the Energy balance title for ZEV-scoped roles and the
  dashboard title for participants. The description is
  `pages.energyBalancePage.description` for ZEV-scoped roles and
  `dashboard.participantDescription` for participants. The eyebrow is the scope line,
  `selectedCommunityName` (`frontend/src/lib/membership.ts`): the readable ZEV
  record's name, else the selected switcher entry's name, for every role;
  blank when no community is selected. Viewers get the `nav.relation.viewer`
  note after it (`useScopeNote()` → `PageHeader` `scopeNote`). The
  participant body's energy-flow card takes the same name.
- **Manager body.** A participant filter (default all participants) sits next
  to the resolution select. Selection resets on community changes. The selected
  participant remains named in the filter and profile when summary data is
  unavailable. Other participant options come from the summary. Cards, in order:
  1. KPI row: five `StatCard`s from `zev_totals`, ZEV-wide whatever the
     participant filter: self-consumption rate (accent; (produced − exported) ÷
     produced, with both kWh as hint), produced, consumed, imported from grid,
     exported to grid. A muted note follows when the ZEV has behind-meter
     generation.
  2. `EnergyFlowCard` (when there are participant stats), highlighting the
     selected participant.
  3. `BalanceChart`, on the filtered timeline: production first, then
     consumption, in the energy flow's left-to-right order. The production
     chart stacks used-locally over exported, with the self-consumption-rate
     line on a right-hand 0–100 % axis. The consumption chart stacks from-ZEV
     (consumed − imported) over from-grid kWh, with the same kind of axis
     carrying the `from_zev_rate` line (locally consumed ÷ consumed; empty
     when the selected participant has behind-meter generation).
  4. `ParticipantTableCard` (sortable raw-value headers, with row selection retained): consumption, production/export, from ZEV, from
     grid and from-ZEV % per participant (reported gross-energy rates for
     behind-meter participants, or — when withheld). Under each positive metered
     consumption value, a decorative bar (`aria-hidden`) shows ZEV and grid kWh
     scaled to the largest consumer across all pages. The colour key follows
     the table only when there is consumption.
     A row click sets the participant filter, the name button makes that
     keyboard-reachable, and the table scrolls with a sticky header and name
     column. It uses `DataTable` with 100 rows per page and sort controls for
     at least two rows. Names use locale-aware natural ordering; energy values
     and the displayed from-ZEV share sort numerically, descending on the first
     click, with withheld rates last. Selection is identified
     by `participant_id` across sorting and pagination.
  5. `HourlyProfileCard`, only when a participant is selected and the profile
     has data (the hourly-profile query runs only with a selection).
- **Participant body.** No participant filter; the summary and hourly-profile
  requests pass the ZEV only when the account has several communities. Cards, in
  order:
  1. Four `StatCard`s: consumed from ZEV, imported from grid, total consumption,
     and the from-ZEV share `consumed_from_zev_kwh / total_consumed_kwh` (— with
     a behind-meter hint when the participant has behind-meter generation). The
     same behind-meter ZEV note follows. Cards and the consumption timeline
     include personal readings and weighted community shares.
  2. `EnergyFlowCard` (shown only when the summary carries
     `current_participant_id`), combining consumption rows for all live
     participant records in `user.memberships` into one node. It uses the
     participant name for one consuming row and the total-consumption label
     for several; its total matches the cards and timeline. If membership IDs
     are unavailable, it highlights `current_participant_id` instead.
     Zero-consumption records have no consumption node; if none of the
     account's records consume, consuming records appear as Others.
  3. `ConsumptionSplitCard`: stacked from-ZEV / from-grid kWh bars plus a
     right-hand 0–100 % axis with the `from_zev_rate` line.
  4. `HourlyProfileCard` when the profile has data.
  There is no invoice list on the participant dashboard (removed with the document inbox, #862): *My documents* is the place for invoices, so the dashboard keeps to energy.
Invoice actions, email retries and admin deletion invalidate the shared cache.

### 7.10 TypeScript types

No new API response shape besides the `output` param and the authenticated ``GET …/pdf/`` blob endpoint (see §6.3). The existing `frontend/src/types/api.ts` types `PdfTemplateResponse` (`template_name`, `content`, `is_customized`, `is_stale`, `detail?`) and `InvoiceSerializer.pdf_url` are unchanged. `PdfPreviewProps` (above) lives in `frontend/src/components/PdfPreview.tsx`, not in `types/api.ts`.

### 7.11 API client

**File:** `frontend/src/lib/api/invoices.ts`

| Function | Method | Endpoint | Change |
|---|---|---|---|
| `previewPdfTemplateBlob(content, templateType, signal?)` | POST | `/invoices/invoices/preview-pdf-template/` | Posts `output:"pdf"` in the body with `responseType:"blob"` + `Accept: application/pdf`; the endpoint itself also accepts `output:"html"` (JSON `{html}`) and `?output=pdf` |
| `fetchInvoicePdfBlob(invoiceId, signal?)` | GET | ``/invoices/invoices/{id}/pdf/`` | Authenticated blob fetch via axios client (auth + 401 refresh); replaces same-origin ``/media/`` fetches that break when ``DEBUG=False`` drops ``static()`` media serving; the signal aborts superseded preview fetches |
| `generateInvoicePdf(id)` | POST | `/invoices/invoices/{id}/generate-pdf/` | reused by detail page when `pdf_url` is null |
| `downloadAnnualStatement({year, participant_id?, zev_id?}, signal?)` | GET | `/invoices/invoices/annual-statement/` | Returns the generated PDF blob. The participant Annual Statement tab loads it on entry and reuses it for Download/Open; the function never triggers a browser download itself. |
| `downloadFinancialSummary({year, zev_id?, participant_id?}, signal?)` | GET | `/invoices/invoices/financial-summary/` | Returns the generated PDF blob. The participant Tax Overview tab loads it on first selection the same way; the manager card saves it via `downloadBlob`. |

---

## 8. Shared PDF design language (binding reference)

This is the anchor the UI shares, not a spec to copy verbatim (see §5.1). The PDF tokens and anatomy already shipped in `2026-08-contract-pdf-redesign.md`; this spec makes the UI stay in family with them.

**Source of tokens:** `design/tokens.json` (SSOT). The PDF side consumes the generated `backend/templates/pdf/_tokens.css` (included by `shared_pdf_base.html`), the chart palette via `backend/invoices/generated_chart_tokens.py`; the UI side via `frontend/src/styles/tokens.css` and `lib/chartTokens.ts` — all five outputs come from `scripts/generate-tokens.mjs`.

**Primitives (verbatim, the only allowed hex literals; core subset shown — the full committed set, including `--white`, `--brand-ink`, `--neutral-100`, the `--info/--success/--danger/--warning/--violet` badge fills and their text pairs, lives in `design/tokens.json` → `backend/templates/pdf/_tokens.css`):**

| Token | Hex | Role (PDF) | UI role |
|---|---|---|---|
| `--ink` | `#0f172a` | primary text | `--text-primary` (already matches UI `:root` `color` `index.css:3`) |
| `--ink-soft` | `#334155` | table text, shared captions and running headers/footers | `--text-body` |
| `--muted` | `#64748b` | fact captions, chart descriptions, units and notes | `--text-muted` |
| `--line` | `#e2e8f0` | borders, row seps | `--border-default` |
| `--line-subtle` | `#f1f5f9` | subtle seps | `--border-subtle` |
| `--surface` | `#f8faf7` | warm paper | row hover, sunken panels inside sheets |
| `--canvas` | `#f2f5f0` | screen-only page tone | `--app-bg` (replaces `#f8fafc` + sky radials) |
| `--brand` | `#143828` | forest mid-dark | `--interactive-hover` |
| `--brand-deep` | `#0d2b1d` | darkest forest | dark table headers, accent tiles, headings |
| `--brand-mid` | `#1f5c3a` | interactive green | `--interactive`, `--focus-ring`, selection accent |
| `--brand-pale` | `#e8f0ec` | pale fill | `--sidebar-active`, pill/selected-row bg |
| `--brand-glow` | `#d4e0d7` | stronger pale | category panels |
| `--gold` | `#bfa05a` | single decorative accent | decorative rules, tinted fills and display text on dark (§5.2) |
| `--brand-accent` | `#9ec3ac` | sage | secondary text on dark, hover borders on secondary buttons and interactive tiles |
| `--brand-light` | `#d6ead9` | labels on dark amount and KPI cards | chart fills |
| `--brand-muted` | `#c8dccf` | grid cost comparison and dark KPI hint | chart fills |
| `--zebra` | `#f3f6f2` | zebra rows | zebra rows (docs keep; UI optional) |
| `--chart-surface` | `#fbfcfb` | chart card bg | chart card bg |
| `--subtotal-color` | `#24352c` | subtotal text | totals text |

**Document anatomy (shared by every document; mirrored on screen where it carries meaning — ADR 0032):**

`pdf/shared_pdf_base.html` is included by every default document template — invoice, contract, tariff overview, and (since §15) the annual statement and the tax overview (financial summary). Its sections:

1. Tokens & base — `_tokens.css`, `body { font-family: var(--font-print); font-size: 9.5pt }`.
2. Utilities — `.eyebrow`, `.visually-hidden`.
3. Document header (page 1) — `.document-header` flex + hairline + `brand-mid` 40mm rule (`::after`), `.brand-row`/`.company-name`/`.company-address` (the issuer's name stands alone and wraps when long; the `.facts` values wrap too). The issuer column (`.document-header > div:first-child`, `flex: 1 1 auto`) takes all the width the document number leaves, and `.brand-row` is a plain block: sized to its own max-content, WeasyPrint makes a name with negative letter-spacing ~0.1mm too narrow for itself and breaks it with half the header empty, `.document-label`/`.document-number` (light prefix, bold suffix)/`.document-status`. On screen the same rule closes `PageHeader` and dialog headers. Then the summary band: `.doc-summary` (flex), `.recipient-block` (`.eyebrow` in brand-mid, `.recipient-name`, `.recipient-address`, `.recipient-email`) and `.facts` (`.facts .fact dt/dd`, right-aligned; scoped so the contract's own `.facts-grid .fact` keeps its layout). The invoice keeps `.invoice-summary` as its band container (layout tests measure `recipient-block`, `facts`, `amount-card`).
4. Page furniture — `.page-meta` running header/footer (`position: running(footer-meta)` + `@page @bottom-center {content: element(footer-meta)}`). PDF-only.
5. Shared document components — `.page-heading`, `.page-intro`; figure tiles `.kpi-row`/`.kpi-card` (`.kpi-label`, `.kpi-value`, `.kpi-unit`, `.kpi-hint`, `--accent`); `.chart-section` (top rule, forest `h3`), `.chart-description`, `.chart`; `.doc-table` (dark header with rounded top corners, zebra rows, `td.numeric` nowrap, headers wrap, `tr.total-row` in the grand-total treatment); `.summary-box` (the invoice's totals box at full width: rows, `.quantity`, `.grand-total`) and `.summary-note`. On screen: `StatCard` (figure tiles), `.section-title` and sheet titles (forest, no decoration), status pills.

Kept document-only: the invoice `amount-card` itself (at most one dark KPI tile per screen view instead — the same flat forest — never a button skin), the contract `section-heading` masked rule, the line-items category panel, `@page` geometry and the QR slip.

**A4 print labels.** Shared captions, table headings and running metadata
use 7.5 pt. Fact captions stay muted so dates stand out. Savings labels may
wrap to keep CHF amounts on one line. Running headers and footers shorten
community names to 40 characters to fit the 12 mm margin. The first page
shows the full name. The QR payment slip keeps its own typography and geometry.

---

## 9. Phased rollout (every phase = independently mergeable PRs)

- **Phase 0 — Decide, instrument, picture it** (mockup gate waived; regenerated user-guide screenshots served as the acceptance artefacts — see §7.8)

- Merge this spec + ADR 0014 (D1–D9 incl. rejected alternatives).
- `design/tokens.json` + `scripts/generate-tokens.mjs` (schema-validated, deterministic, raw-literal chart outputs for TS + Python) + committed `frontend/src/styles/tokens.css` with semantics wired but **no visual sweep yet** (import added, values still resolve to current hexes where possible) — no user-visible change. The source policy lands here, before mockups: hex only in `primitives`; stylelint scope = frontend CSS/TSX; JSON + Python enforced by the generator `--check`.
- Freeze "before" screenshot set: `npm run screenshots` via `screenshots.config.ts` (de-CH, 1440×900) → `docs/user-guide/screenshots/` baseline copy.
- Code-only mockups `frontend/src/pages/design/Preview*.tsx` → PNG acceptance set (dashboard + invoice detail with embedded PDF + one dense CRUD). Review on PR; one accepted picture gates Phase 1.

### Phase 1 — Tokens + chrome + real preview

- Sweep `index.css` + `main.tsx` from semantics; drop sky radials; `body → var(--app-bg)`; `sidebar → var(--brand-deep)` (+ functional active state: `var(--brand-pale)` pill, 3px `var(--brand-mid)` bar).
- Buttons / focus rings / inputs / modals / toasts / `.badge-*` remapped; global `:focus-visible`.
- `PdfTemplatePreviewView` gains `?output=pdf` / `output:"pdf"` path; `AdminPdfTemplatesPage` shows object-URL `<iframe>` (debounced 700 ms, revision guard + `AbortController`, "re-rendering…" retention; HTML debug toggle = escaped source view, never executed). Preview render failures surface as a `400` banner in the editor; unexpected renderer failures return a generic `500` and log the exception class.
- `InvoiceDetailPage` restructured: operational chrome + embedded `pdf_url` via `PdfPreview` (+ generate-if-missing).
- Exit: no `#0ea5e9` sky family remains; template preview runs the same pipeline/template/tokens/PDF profile as issued documents and the invoice embed serves the stored artifact itself; `stylelint color-no-hex` is live in `pr-quality.yml` with a migration-aware allowlist (not-yet-swept files temporarily allowed, generated `tokens.css` allowed, JSON never in a CSS lint list).

### Phase 2 — Components for operations, not stationery

- Tables (plain + `DataTable`): sticky header, `tabular-nums`, right-aligned money/quantities, `36–40px` rows, hover/secondaries as §7.4.
- KPI/Stat cards (≤1 dark-accent per view), status pills (filled desaturated, never gold-on-white), forms/modals/toasts/empty states; `.badge-*` family migration.
- Delete `src/App.css`; cut over the five MUI `DatePicker` call sites to Mantine and remove `@mui/x-date-pickers` (§7.6).
- Uppercase eyebrows only as section kickers (CSS `text-transform`); form/filter labels stay `500` sentence-case.

### Phase 3 — Pages by operator frequency

Order: Dashboard → invoices list → participants → metering/imports → tariffs → settings → admin; login as quiet paper showcase. Follows `2026-04-frontend-management-page-design.md` shell `header → toolbar → filters → card/table → modals`. Every chart path (`DashboardPage`, `MeteringChartPage`, `TariffPriceHistoryChart`, `EnergyFlowChart`, `RawMeteringTable` grids) consumes generated chart tokens.

### Phase 4 — QA & rollout

- Regenerate `docs/user-guide/screenshots/*`; diff vs Phase 0.
- Contrast audit (axe or manual): AA+ everywhere — gold rule, `muted` on `brand-pale`/`zebra`, text on `brand-deep` all checked. Focus-visible pass, keyboard pass, locale check EN/DE/FR/IT (uppercase via CSS only; never in translation strings; long German compounds wrapping).
- Tighten the Phase 1 stylelint allowlist to the generated token outputs only (the sweep is done by now). Link this spec in `AGENTS.md`.
- Dead-CSS sweep of `index.css`: delete selectors no longer matched after Phases 1–3 (report before/after bytes + selector count in the PR).
- File the Phase 5 ADR: MUI Data Grid → TanStack Table and full MUI retirement — executed once Phase 4 acceptance confirms the visual language is stable (D7).

### Phase 5 — Retire MUI (simplification payoff; own ADR, gated on Phase 4 acceptance)

- Replace `DataGrid` on `ImportsPage` + `AdminInvoicesPage` with TanStack Table + the shared table CSS (§7.4). Parity checklist per page before deleting the `DataGrid` import: sorting, filtering, pagination, row selection, density, locale (`dataGridLocale.ts`), loading/empty states.
- Replace the remaining MUI widgets with Mantine equivalents: `Menu`/`MenuItem` (`ActionMenu`), `Drawer` (`AuditEventDrawer`), `Switch` (`MeteringPointFormModal`), `Tab`/`Tabs`/`Switch` (`AdminSystemSettingsPage`).
- Remove `@mui/material`, `@mui/x-data-grid`, `@emotion/react`, `@emotion/styled` from `package.json`; delete `lib/dataGridLocale.ts`.
- Exit: zero `@mui/*`/`@emotion/*` imports in `src/`; one date system (Mantine), one styling system (tokens + hand-rolled contracts); bundle measurably smaller (report before/after).

---

## 10. Change inventory (file-level)

**New:**

- `design/tokens.json` + `scripts/generate-tokens.mjs` + `design/tokens.test.mjs`
- `frontend/src/styles/tokens.css` (generated, committed)
- `frontend/src/styles/generatedTheme.ts` (generated Mantine theme, committed)
- `backend/invoices/generated_chart_tokens.py` (generated chart constants, committed)
- `frontend/src/components/DataTable.tsx` (TanStack-backed shared table, `.data-table` CSS contract)
- `@tanstack/react-table` dependency (Phase 5 only)
- `frontend/src/components/PdfPreview.tsx`
- `frontend/src/lib/usePdfObjectUrl.ts`
- (dropped — see §7.8)
- `backend/templates/pdf/_tokens.css` (generated primitives include)
- `docs/specs/2026-08-ui-redesign-pdf-style.md` (this spec) + `docs/adr/0014-*.md`
- stylelint config (`.stylelintrc.json` or `frontend/.stylelintrc.json`); the hex→semantic grep inventory lives in the spec PR's description, not in the repo

**Backend changed (minimal):**

- `invoices/views_templates.py` — `PdfTemplatePreviewView.post` adds `output` branch, calls `render_pdf()` for `application/pdf` response; no permission or audit change.
- `backend/invoices/pdf_charts.py` — palette constants imported from `generated_chart_tokens.py` (duplicated literals removed).
- `backend/templates/pdf/shared_pdf_base.html` — replace the literal `:root` block (lines 23-42, inside the file's single `<style>` partial) with `{% include "pdf/_tokens.css" %}` so `_tokens.css` becomes the hex source. The include belongs inside the `<style>` block (consumers already include the base, e.g. `invoice_pdf.html:11`; the base's lines 1-20 are an inert `{% comment %}` usage note). No change to `PdfTemplate` override resolution (DB HTML stays standalone, keeps working without the include).

**Frontend changed:**

- `frontend/src/main.tsx` — imports generated `styles/tokens.css` + `styles/generatedTheme.ts` (forest ramp replaces sky `#f0f9ff … #0c4a6e`; the entrypoint itself stays hand-written).
- `frontend/src/index.css` (since split into topic stylesheets under `frontend/src/styles/`, #1016) — full token sweep (§7.2): shell/sidebar/buttons/stat-card/page-stack/badge-*/inputs/modals/toasts/mobile-menu/impersonation-banner/login.
- `ReportsPage.tsx` and `ParticipantYearDocuments.tsx` — participants see annual document tabs at `/me/statement` and `/reports`; managers get the annual report, the tax overview card, and the annual-statement ZIP card at `/reports`. `AppRoutes.tsx` guards both routes. Report labels live in all four locale files.
- `AnnualStatementsExportCard.tsx` — admin/owner ZIP preparation, polling, download, and recovery after reload or selection changes, on `/reports` (formerly the `/billing/statements` tab, now a redirect).
- `frontend/src/components/DateLocaleProvider.tsx` — drop the MUI `LocalizationProvider`/`AdapterDayjs` half; Mantine `DatesProvider` only (Phase 2).
- The five date-picker call sites (`ZevGeneralSettingsFields`, `AdminVatSettingsPage`, `TariffFormModal`, `MeteringAssignmentFormModal`, `TariffVersionModal`) — MUI `DatePicker` → Mantine `DatePickerInput` (Phase 2).
- Phase 5: `ImportsPage`/`AdminInvoicesPage` to TanStack Table; `ActionMenu`, `AuditEventDrawer`, `MeteringPointFormModal`, `AdminSystemSettingsPage` MUI widgets → Mantine; delete `lib/dataGridLocale.ts`.
- `package.json`: remove `@mui/x-date-pickers` (Phase 2); Phase 5 adds `@tanstack/react-table` and removes `@mui/material`, `@mui/x-data-grid`, `@emotion/react`, `@emotion/styled`.
- Pages: `DashboardPage` (slimmed, role bodies; card order in §7.9 [Dashboard](#dashboard); no downloads; scope-line eyebrow), `ReportsPage` (`/reports`, manager `YearDownloadCard`, tabbed participant annual documents).
- `frontend/src/features/dashboard/` — `ManagementDashboardBody` / `ParticipantDashboardBody` (the role bodies `DashboardPage` renders), `DashboardViews`, `ResolutionSelect`, `dashboardShared.ts` (body props, bucket label formatters, hourly-profile rows); cards in `frontend/src/components/dashboard/`.
- `frontend/src/lib/api/invoices.ts` — `previewPdfTemplateBlob(content, templateType, signal?)` (always posts `output:"pdf"`).

**Deleted:** `frontend/src/App.css`; `@mui/x-date-pickers` (Phase 2); `@mui/material` + `@mui/x-data-grid` + `@emotion/*` (Phase 5).

**Regenerated:** `docs/user-guide/screenshots/*` (and `README.md` screenshot references for free).

---

## 11. Risks and guardrails

| Risk | Impact | Mitigation |
|---|---|---|
| 43 KB hand-rolled CSS with ≈211 hardcoded hexes | Medium | Phase 0 grep inventory `rg --pcre2 '#[0-9a-f]{3,8}\b'` + hex→semantic map; tokenise per-file; `stylelint color-no-hex` in CI from Phase 1 |
| `management-page-design` contract drift | Medium | Phase 2–3 PRs update `2026-04-frontend-management-page-design.md:100-112` (`.badge-*`/`.button*`/`.card`) in the same commit; CI checks import of `tokens.css` |
| Three styling systems drift again | Medium | D4/D7: tokens generated into all three; Mantine is a consumer; one Data Grid `sx` module; no new MUI; `@mui/x-date-pickers` removed in Phase 2 and all MUI retired in Phase 5 — the trajectory ends at one styling system |
| MUI → Mantine date-picker cutover regressions (locale text, value handling) | Low | Five call sites only; `DatesProvider` already localises Mantine; per-site visual + keyboard check in Phase 2 |
| Data Grid → TanStack Table feature parity (sorting/filter/pagination/selection/density) | Medium | Phase 5 gated on Phase 4 acceptance; per-page port with the parity checklist before the `DataGrid` import is deleted |
| WeasyPrint preview latency | Medium | Debounce + keep-last-render; "re-rendering…" state; render only on demand; error banner on `400`; source toggle shows the raw template markup (no server round-trip) |
| PDF/A-3b in object-URL `<iframe>` | Low | Native viewers handle PDF/A; verify Chrome/Firefox/Safari desktop in Phase 1 exit; fallback link "Open in new tab" |
| Gold/green contrast in dense tables | Medium | Gold = display-on-dark only (§5.2); tables use desaturated status pills; Phase 4 axe AA+ gate |
| Customised `PdfTemplate` DB overrides | Low | Untouched; overrides that inlined old hexes are flagged `is_stale` via existing `default_digest` (digest compares generated default) — by design |
| Long DE/FR/IT uppercase labels overflow | Low | `text-transform` in CSS only; wrap + check all 4 locales in Phase 4 |
| Scope creep into "luxury stationery" | Medium | §5.1 + §5.2 + §5.3 as review checklist on every PR; one accepted mockup per page |

---

## 12. Test plan

### Backend — `invoices/test_template_admin.py` / `invoices/test_pdf.py` delta

Existing suites stay green (contract: 59 tests in `test_contract_context.py`; template admin: 50 in `test_template_admin.py`, 15 of them added or rewritten by this spec's preview/fetch/PDF-download work; invoice: `InvoicePdfRenderingTests` etc.).

**`PdfTemplatePreviewTests`** ( `invoices/test_template_admin.py`) — 11 tests:

| Test | Asserts |
|---|---|
| `test_each_template_type_renders_its_own_sample_context` | each of invoice/contract/annual_statement → `200 {html}` with its own sample context |
| `test_unknown_template_type_is_rejected` | body `template_type: "nonsense"` → `400 {"error": "Unsupported template type."}` (PATCH save path keeps the invoice fallback) |
| `test_broken_template_returns_400_not_500` | broken Django syntax without template_type → `400 {error}` |
| `test_blank_content_is_rejected` | blank/whitespace content → `400` |
| `test_preview_pdf_output_returns_pdf_bytes` | `output:"pdf"` in body and `?output=pdf` in query → `200`, `Content-Type: application/pdf`, `Content-Disposition: inline`, body starts `%PDF-` |
| `test_preview_pdf_rejects_broken_template_with_400` | broken syntax → `400 {error}` for both `html` and `pdf` modes; nothing stored |
| `test_preview_rejects_oversized_content` | content above `MAX_PREVIEW_CHARS` (500 000) → `400` mentioning the preview cap |
| `test_preview_rejects_unknown_output` | `output:"docx"` → `400` |
| `test_preview_ignores_external_resource_references` | template with `file:///etc/passwd` and `http://…` `<img>` references still renders `200 application/pdf` — the restricted fetcher degrades them like missing resources |
| `test_preview_denials_are_not_audit_logged` | participant `POST` → `403` with no DENIED audit event (no `denial_audit` override — DENIED events exist only on the mutation views) |
| `test_accept_pdf_header_does_not_fail_content_negotiation` | `Accept: application/pdf` on the JSON path falls back to the default renderer instead of answering 406 |

**`PdfRenderFetchPolicyTests`** (same module) — pins the `render_pdf` protocol boundary at the fetcher itself: `file:`/`http:`/`https:`/`ftp:` URLs raise, `data:` URIs fetch. Non-admin denial on the preview is additionally covered by the `ALL_ENDPOINTS` permission loops at the top of the module.

**`InvoicePdfDownloadTests`** (same module, 6 tests) — authenticated `GET /invoices/{id}/pdf/` endpoint:

| Test | Asserts |
|---|---|
| `test_pdf_returns_200_pdf_for_owner` | ZEV owner → 200 `application/pdf`, streaming body starts `%PDF-` |
| `test_pdf_returns_200_for_own_participant` | participant assigned to that invoice, once sent → 200 |
| `test_pdf_returns_404_for_own_participant_before_sending` | participant assigned to a draft invoice with a stored PDF → 404 (#861) |
| `test_pdf_returns_404_when_no_pdf_file` | invoice with no stored `pdf_file` → 404 |
| `test_pdf_returns_404_for_out_of_scope` | user not in the invoice's ZEV scope → 404 (not 403) |
| `test_pdf_returns_401_for_anonymous` | unauthenticated → 401 |

**Staleness after token move** — `test_get_flags_override_saved_against_an_older_default_as_stale` now covers the post-move default (digest over `shared_pdf_base.html` + `_tokens.css`), so a release that changes a token file flags stale overrides.

**Save-path cap** — `test_oversized_override_is_rejected_and_nothing_is_stored` pins that `PATCH` enforces the same `MAX_TEMPLATE_CHARS` cap as the preview (a stored override renders through the same WeasyPrint pipeline, so the "bound renderer work" invariant has one size limit in both places).

### Frontend

- `npm run test:unit` (if present) + `npm run build` green; `stylelint` step green ( `pr-quality.yml`).
- `design/tokens.test.mjs` checks generated output with `--check`, rejects
  inverted or tied brand ramps and malformed field, spacing, font-size,
  radius and shadow entries. It checks that frontend references to those
  four scales are defined.
- Playwright `npm run screenshots` captures the guide against seeded demo data with reduced motion, so charts render without animating. The `capture-data` project (`capture.setup.ts`) prepares the data the captures share (the 08b invoice PDF) before any of them runs. Each capture is rewritten in place as a 256-colour palette PNG (`quantizePng` in `screenshots/helpers.ts`, via `sharp`), which keeps the set at about a third of its raw size; the output is deterministic, so an unchanged screen yields an unchanged file.
- Participant captures impersonate the seeded Anna (`anna@openzev.local`) and fail unless she is a plain user with a live participation in the flagship ZEV and no management access; the dynamic-source capture additionally requires the configured demo tariff described in `capture.spec.ts`.
- `npm run test:pdf-helpers` (`screenshots/pdf-helpers.spec.ts`) covers native PDF loading, sidebar closing, and failure cases without the demo stack. `tests/screenshots-pdf.test.ts` covers transient-frame retries.
- Preview editor: revision guard ignores out-of-order responses; superseded requests are aborted (`AbortController`).
- `use-pdf-object-url.test.ts`, `participant-documents.test.ts`, `pdf-preview.test.ts`, `api-reports.test.ts`, and `invoice-pdf-preview.test.ts` cover blob lifecycle, participant tabs, actions, routing, and invoice embeds. Existing report and export tests remain separate.
- Date-picker cutover matrix: each of the five converted pickers displays and submits the same plain civil-date format as before (no local-time shift, ADR 0007).

### Tooling — `pr-quality.yml`

| Job | Command | Gate |
|---|---|---|
| `lint:style` + color sweep | `npm run lint:style` (stylelint `color-no-hex` on `src/**/*.css`; only the generated `tokens.css` is allowlisted) and `node ../scripts/check-frontend-hex.mjs` (hex **and** `rgb()/rgba()/hsl()/hsla()` sweep across TSX/CSS/backend templates/Python; `@alpha` allowlist entries sanction neutral scrims only) | No new raw color literals in hand-written source |
| `lint:types` | `npm run build` | No TS regressions |
| `tokens` | `node scripts/generate-tokens.mjs --check` | No drift between `tokens.json` and generated outputs and no brand-ramp luminance inversion |

### Manual verification

- Preview each template type (invoice / contract / annual statement) in de/fr/it/en: rendered PDF paginates as expected (invoice 2–3pp, contract 3–7pp), running footer on every page, QR 106mm `@page` not duplicated (existing `_count_qr_slips` guard still holds), signature block never split.
- `InvoiceDetailPage` with and without existing `pdf_file`: embed shows shipped bytes, generate-if-missing reuses `generate-pdf/` and then embeds.
- Contrast: sample each page family with axe — gold on white absent, `muted` on `brand-pale` ≥4.5:1, text on `brand-deep` ≥7:1.
- Keyboard/focus-visible: tab through `Layout`, `PeriodSelector`, `AdminPdfTemplatesPage` tabs (roving tabindex + arrow keys), modal traps, header/Data Grid pickers show `2px` `--focus-ring`.
- All 4 locales: long DE compounds wrap without overflow in invoice lists / metering cards / tariff names.
- Embeds: object-URL iframes render on Chrome, Firefox and Safari. Invoice and annual-document URLs are revoked on replacement or unmount; the template editor keeps its last successful frame during rendering. CSP is deferred until a deployment has a defined policy and reporting destination.
- PDF accessibility (PDF/UA, tagged PDF, native-viewer a11y) is explicitly out of scope — axe covers the React app only; PDF/UA would be its own requirement.

### Acceptance criteria

- [x] Template preview uses the same rendering pipeline, template version, token output and PDF profile as issued documents (no HTML facsimile; parity, not byte-equality); invoice detail embeds its stored artifact via authenticated blob fetch; participant annual documents generate on entry/first-selection through the shared `usePdfObjectUrl` lifecycle (contract embed deferred — §§2,6.2).
- [x] No `#0ea5e9` sky-blue family remains and the sidebar is `--brand-deep`, not slate (`#0f172a` survives only as the `--ink`/`CHART_INK` token *value* — a different role); zero raw hex — and zero raw `rgb()/rgba()/hsl()/hsla()` outside the sanctioned neutral alpha scrims — in hand-written frontend source, backend templates, and `invoices` Python outside `design/tokens.json` and its five generated outputs (lint + color-sweep gates green; the sweep covers color functions and the backend surfaces too, with per-file `@alpha` allowlist entries for scrims/shadows). Hex literals inside `test_pdf.py` assert generated values and are exempt.
- [x] Token names identical across `tokens.json` and its five generated outputs (`tokens.css`, `generatedTheme.ts`, `chartTokens.ts`, `generated_chart_tokens.py`, `pdf/_tokens.css`) — a design change lands in one file and all five regenerate without hand edits.
- N/A: "clear, calm, scannable" review against Phase 0 code-only mockups — the mockups were dropped (§7.8); the regenerated user-guide screenshots served as the review artefacts instead.
- [x] Charts on screen (recharts) and in PDFs (SVG) share the same hexes from `charts` block — verified by token-idempotence test.
- [x] Screenshots regenerated (`docs/user-guide/screenshots/*`), contrast AA+ (gold rule satisfied, axe green), focus-visible everywhere, spec + ADR 0014 linked in `AGENTS.md`.
- [x] This spec's file names, token hexes, `@page`/`running()` mechanics, endpoint shapes and query keys verified against code (§5–§7).
- [x] No new UI library or styling dependency during the redesign (and MUI was retired entirely rather than added to).
- [x] Dependency reduction: zero `@mui/*`/`@emotion/*` packages remain (retired in one sweep, not phased); sole new runtime dependency is `@tanstack/react-table`. `index.css` did **not** shrink (43.6 KB → 50.1 KB): it absorbed the design-system rules formerly spread across hand-rolled page CSS; `App.css` (-184 lines) was deleted with it.

---

## 13. Rejected alternatives (see ADR 0014)

- Svelte rewrite — wrong problem (design quality orthogonal to framework); large-scale churn, and the same token work still has to be done afterwards.
- Typst compiler — severs HTML/CSS bridge that makes print↔web parity cheap; revisit only if free-form HTML overrides are dropped for a closed document system.
- Consolidate fully on Mantine — large-scale churn for a styling change.
- HTML facsimile of the invoice detail — two sources of truth that drift; superseded by embedding the real PDF (§6.2).

---

## 14. Implementation notes (Phases 0–5, this branch)

- **Phase 0** — `design/tokens.json`, `scripts/generate-tokens.mjs` (+ `--check`),
  `design/tokens.test.mjs`, five committed generated outputs. The generator holds
  zero hex literals: the 10-step Mantine ramp derives from primitives plus
  `charts.prodColors[1]`; `--brand-ink` was added for the darkest step. Chart
  tokens gained `positiveColor`/`negativeColor` during Phase 3 (`positiveColor` was later dropped: its only consumer was a legend swatch that did not match its bars), plus `divergingPositive` (forest since ADR 0032, §4.3) during review follow-up. The generator also asserts WCAG 2.1 relative-luminance monotonicity (strictly decreasing) across the 10-step ramp (`--brand-pale` → `--brand-ink`) in both generate and `--check` modes, failing on any `--brand-glow` ↔ `--brand-muted` inversion (CI gate via `pr-quality.yml` `--check`).
- **Phase 1** — full `index.css` token sweep (zero raw hex), sidebar/nav active
  pill + leading bar, flat `.button`, desaturated badges incl. invoice workflow
  variants, global `:focus-visible`. `preview-pdf-template` accepts body
  `output:"pdf"` or query `?output=pdf` — **not** the originally specced
  `?format=pdf`: DRF's `URL_FORMAT_OVERRIDE` content negotiation intercepts
  unknown `format` values with a 404 before the view dispatches (see §6.1).
  Gates live in CI: stylelint `color-no-hex`, hex sweep
  (`scripts/check-frontend-hex.mjs`), token check + idempotence test.
- **Phase 2** — `CivilDateInput` wraps Mantine's `DatePickerInput`; Mantine
  natively emits `YYYY-MM-DD` strings (`toDateString` via local dayjs), so the
  ADR 0007 contract passes through unchanged with no Date round-trip.
  `@mui/x-date-pickers` removed; `DateLocaleProvider` reduced to `DatesProvider`.
  Operational table contract (sticky header, 36px rows, hover, tabular numerals).
  `src/App.css` deleted.
- **Phase 3** — all chart paths consume `lib/chartTokens.ts` literals
  (Recharts/SVG cannot resolve `var()`); remaining inline-style hexes remapped to
  semantic vars; login register panel flattened to brand-pale paper. The
  hand-written frontend is hex-free, so the Phase 1 migration allowlist ships
  empty (Phase 4 tightening done early).
- **Phase 4 partial** — dead-CSS sweep applied (index.css 46,676 → 44,953 B in
  the sweep itself; follow-up phases grew it again, and the dead-selector
  cleanup after MUI retirement (`.factstrip`, the unused `pdf-frame` viewer-bar
  rules, duplicated `.page-stack`/`.data-table` blocks) brought it back down
  to ≈49 KB);
  dead selectors removed incl. unused nav-info/nav-zev-selector blocks,
  `bullet-list`, card-meta/badges leftovers, and the pre-redesign datepicker
  overrides whose hashed-class selectors matched nothing — selected-day styling
  now comes from the generated theme's `primaryColor`). Scripted WCAG AA ratio
  audit of the shipped semantic pairs passes; the one failure found
  (muted-on-brand-pale) was fixed by using `--ink-soft` on pale surfaces.
- **Screenshot authentication** — the `setup` project logs in once per
  invocation and saves the session to the gitignored
  `frontend/screenshots/.auth/admin.json`; the `capture` project and the
  one-off shot reuse it, API helpers reuse the access cookie, and the
  login-page capture opts out to stay signed out.
- **Screenshot regeneration** — `docs/user-guide/screenshots/*` re-captured
  against the redesigned UI (22/22 Playwright captures, de-CH, base viewport
  1440×900; `screenshots.config.ts` defaults to the full `chromium` channel
  so embedded PDFs render). The 08b/14/23b captures wait for a nonempty PDF
  to finish loading, then close its thumbnail sidebar. Missing or invalid
  viewer controls fail the capture. This verifies loading state, not rendered
  pixels. Every
  capture goes through `screenshotFull` (`capture.spec.ts`): the viewport is
  grown to the content height instead of using `fullPage`, which captures
  beyond the viewport without re-resolving `100dvh` — the sticky sidebar
  would stop at 900 px while the main column continues — and in which
  Chromium's PDF plugin (viewport-only painting) leaves embedded viewers
  blank. Because the PDF embeds are 70–72 vh, the helper re-measures after
  resizing and solves the linear content-height model to its fixed point in
  one step; only the 04b assign modal keeps a plain viewport shot. The helper
  resets to the 1440×900 base viewport and lifts the `.table-scroll` height
  cap while measuring and capturing, so its `100dvh`-relative cap cannot feed
  a ~1:1 slope into the solver (the 17-admin-invoices capture once came out
  1440×4024, half of it blank). A measured slope above 0.9 fails the run with
  the measured heights. The
  data-dependent captures pin the global ZEV selection to the seeded demo
  ZEV, because the app's fallback otherwise lands on an arbitrary empty
  tenant of this database. Bare-metal capture must set
  `VITE_DEV_PROXY_TARGET=http://127.0.0.1:8000` (otherwise `/media` proxies
  to `backend:8000` and `08b-invoice-detail` shows `pdfError`);
  `capture.spec.ts` resets hover (`page.mouse.move(0,0)` + 250 ms) before
  every shot, and the `capture-data` project renders the PDF of the invoice
  `08b` opens first (reseeds wipe stored artifacts). The `setup` project logs
  in once and every other test reuses its storage state, so a run stays far
  below the `auth_login` throttle (40/hour). Screenshots ship unblurred: the demo
  seed carries fictional data, so the former PII blur CSS and its selector
  test were removed. **A11y pass completed** (see "Four-locale keyboard/a11y
  pass" below).

- **Phase 5** — MUI fully retired per ADR 0015: `ImportsPage` and
  `AdminInvoicesPage` moved to a shared TanStack-based `DataTable`
  (`@tanstack/react-table`, now v9), `ActionMenu` → Mantine `Menu`,
  `AuditEventDrawer` → Mantine `Drawer`, remaining `Switch`/`Tabs` → Mantine.
  Removed: `@mui/material`, `@mui/x-data-grid`, `@emotion/react`,
  `@emotion/styled`, `lib/dataGridLocale.ts`. The bundle's dedicated MUI
  vendor chunk is gone.
  (Superseded by UI patterns phase 3: `AuditEventDrawer` is now `AuditEventPane`
  on the shared `DetailPane`, the metering-gaps drawer is a `FormModal`, and
  `no-restricted-imports` bans Mantine `Drawer`.)

- **Follow-up fixes (post-Phase-5 review)** — the preview editor's debounced
  effect depended on its own output state (`rendering`/`previewUrl`), so every
  successful render re-triggered another fetch and the explicit Render button's
  request was always aborted; one shared `renderPreview(source)` path now owns
  revision/abort/object-URL lifecycle. `InvoiceDetailPage` PDF-generation
  failures surface a translated error instead of rejecting unhandled;
  `.text-error`/`.app-route-loading` were referenced but undefined since the
  `App.css` deletion and are now defined. The preview endpoint validates
  `template_type` (400 on unknown), returns a generic 500 body (detail via
  `logger.exception`), and its docstring no longer advertises the dead
  `?format=pdf` spelling. `render_pdf` restricts WeasyPrint fetching to
  `data:` URIs on all paths (§6.1). The token generator's hex-containment
  regex lost its stateful `g` flag, stale MUI chunk-split config was removed,
  and the pre-redesign chart colours in `annual_statement.py`/`pdf_charts.py`
  were remapped onto the shared chart palette (§4.3) — nothing is in
  production, so no frozen values remain. The legacy
  annual-statement/financial-summary templates followed in the same pass:
  both now include `pdf/_tokens.css` and reference `var(--…)` (dark
  `--brand-deep` table headers with white text, `--brand-mid` accents,
  ink/muted/line grey ladder, `--brand-pale` highlight washes), and the
  invoice/contract white fills became `var(--white)`; the hex sweep was
  extended to the backend surfaces so the state is enforced, not just
  reached. The per-ZEV email-template editor (`ZevEmailTemplateFields`) was
  aligned post-review too: its "Verfügbare Felder" list had drifted from the
  admin E-Mail-Vorlagen page (missing `{due_date}`, which the backend render
  context and model help text always supported) and still used pre-redesign
  table styling. The current editor reads all 7 variables from the backend
  `invoice_email` field catalog and renders them through the shared
  `FieldReference` component used by the admin email and PDF editors. The
  component's panel is explicitly keyboard-focusable, its occurrence matcher
  follows the same whitespace/filter normalization as highlighting, and its
  insertion helpers update controlled state before restoring the caret. Each
  catalog group renders as a sheet table whose title rides in the dark
  `thead` band (`<th scope="colgroup">`), meeting the card's sides like every
  other card table. The
  four-locale keyboard/a11y pass is complete (below).

- **Four-locale keyboard/a11y pass** — executed in two steps. Static WCAG
  audit computed from `design/tokens.json` found five failing pairs, all
  fixed token-side: period-selector active preset label (`--muted` on
  `--brand-pale` 4.10:1 → `--ink-soft` 8.9:1), admin pending-emails KPI and
  data-quality yellow label (gold on light 2.50/2.33:1 → `--warning-800`,
  matching the green/red sibling pattern), email-log pending pill (white on
  gold 2.50:1 → `warning-800` fill ~6.4:1), and the former impersonation banner's
  gold border (2.33:1 < 3:1 non-text → `--warning-300`). A live axe-core
  sweep (WCAG 2.0/2.1 A+AA, 11 pages × EN/DE/FR/IT) then found two serious
  issues: the scrollable field-reference asides on both admin template
  editors were not keyboard-reachable (`scrollable-region-focusable`; now
  focusable and labelled via a new `admin.fieldReference` key in all four
  locales) and the sidebar GitHub footer failed contrast (`--muted` on
  `--brand-deep` 3.20:1 → `--brand-accent` 7.86:1; version span opacity
  0.65 → 0.8 = 5.59:1). Re-sweep reports zero violations; keyboard tab-
  through (sidebar, `PeriodSelector`, template tabs with roving tabindex +
  Arrow/Home/End, modal traps), DE compound wrapping, uppercase-via-CSS,
  and object-URL iframe behaviour verified manually across browsers.
  User-guide screenshots regenerated afterwards.

- **Template-preview auto-render gate removed** — the Phase-5 size gate
  (>20 000 characters → render button only) sat below the shipped invoice
  (31k) and contract (34k) defaults, so those two tabs never auto-rendered
  and landed on a stale or empty preview. Editor and preview are mutually
  exclusive views (typing never triggers a render), so the gate only decided
  whether the single render on preview entry fires; it now fires for every
  template size (debounced 700 ms), bounded server-side by the 500 000-
  character preview cap, with the explicit Render button kept for manual
  re-renders. The same pass fixed the browser preview 406ing on its own
  `Accept: application/pdf` header: `PdfTemplatePreviewView` now falls back
  to the default renderer instead of raising `NotAcceptable` (regression
  test `test_accept_pdf_header_does_not_fail_content_negotiation`).

## 15. One language — screen and documents (2026-10, ADR 0032)

The first redesign shared tokens; this pass shares the language. Screens and
documents now use one typeface and the same meaning-carrying elements (header
rule, forest headings, figure tile, sage status pill, kicker labels), and the shell
was made quieter so the content leads. Behaviour, routes, permissions and API
contracts are unchanged.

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

- The 14rem sidebar fits the Italian “Punti di misurazione” label. Its forest
  gradient uses `--brand-ink` at the top, `--sidebar-bg` at 40% and
  `--brand` at the bottom. It collapses to an icon rail. Hairlines
  and the scrollbar use `--sidebar-line`. The sidebar sets `--focus-ring` to
  white, so the global ring shows on the forest; its account panel, a white
  sheet, sets it back to `--brand-mid`. Brand row: a horizontal lockup of the
  logo for dark backgrounds — `public/brand/openzev-mark-light.png` (the mark
  with its white halo, `alt=""`) and `public/brand/openzev-wordmark-light.png`
  (white wordmark, `alt` = `app.title`); collapsed, the mark stacks above the
  expand button and the wordmark hides. The phone app bar carries the same
  dark-background lockup, as does the login page (§7.5).
- Navigation: compact rows (tighter on short viewports) in `--sidebar-text`
  (sage) with icons in the same colour, group labels as muted sage kickers;
  hover `--sidebar-hover` with white text. Current page: pale
  `--sidebar-active` row, `--brand-deep` semibold text. The
  collapse button is sage, white on a `--sidebar-hover` fill when hovered. The
  whole platform group fits a 1440×900 viewport. Sidebar transitions respect
  reduced motion.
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
  `--text-heading`, without decoration (a title may still carry its own status
  `.dot`, e.g. health probes). `.card-header` lays out a title and a control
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
  A nonempty attention tab is never hidden. Health details remain in the expanded measurement card.
  The view is stored in the `view` query param (an unknown value reads as
  All); the type keeps `type`. Filters derive from the URL on every render, including
  same-page and back/forward navigation. **Clear filters** is available when
  a filtered list is empty, including in a community with no metering points.
  Tariffs have no tabs: the list is
  grouped Current · Upcoming · History, without counts (§15.3 below,
  SPEC-2026-10-tariff-split-view §4); the tariff overview PDF's scope (valid or
  all) is chosen at its download (SPEC-2026-09-tariff-overview-pdf §11).
- Participant list (`ParticipantCardsSection`): the billing period's row
  table, reusing its classes (`.table-card.invoice-rows.participant-rows`);
  the legend sits below the sheet, so the sheet's bottom padding is 0.5rem.
  - Columns: Participant (organisation icon and name, name addition; a muted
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
  - A writer opens the edit dialog from the name (`.participant-name-button`)
    on unarchived rows.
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
    missing metering point linking to `/metering/points`. The red icon does
    the same for the mouse but is out of the tab order and hidden from
    assistive technology (`.participant-fix--icon`). A viewer reads both as
    plain text.
  - Empty states: no participants at all offers New participant; when the
    default tab is empty only because every participation has ended,
    "Show ended" selects the Ended tab; otherwise "Clear filters".
  - Below 56rem a row is a card (who and share, address and validity,
    status beside the actions); below 28rem the status icons and the
    actions each take a full line.
- Metering point list: one-line rows inside one sheet per building that open in
  place to their assignments (§15.4); Assign is `button-outline`.
- Tariff list (`TariffOverview` → `TariffCategorySections`): a rate card like the tariff overview PDF.
  - Groups: **Current** (the version in force), **Upcoming** (the nearest version still to start) and a folded **History** (`details`, the most recently ended version), each a sheet (`.table-card.invoice-rows.tariff-list`) with a `.tariff-table` per category inside; the group is named by an `h2`, so rows carry no status of their own. A series has one row, in Current when a version is in force (with a link to its next version under the validity), else in Upcoming, else in History; History unfolds on its own when the linked version is a past one. No tariff, fee, band or version totals.
  - List contents: the header shows the category. One row per series and group with its name, energy type, note first line, applicability, CHF price, unit, and validity as plain text (`since`/`until` in Current, `from` with the date emphasised in Upcoming, the date range in History), the next version's change under a Current row, and a danger **Hours without a band** badge when the shown version leaves hours uncovered. One line per band.
  - Pricing and coverage: `buildRateLines` in `rateLines.ts` (tested in `tariff-rate-lines.test.ts`). Stored per-kWh prices (band prices, the dynamic minimum) show three to five decimals, including in the version summary, the saved-band history tooltip, the dynamic minimum note and the scheduled-price preview. The rate card rounds dynamic averages, the percentage base and the approximate share of it to three decimals. The version summary also rounds dynamic averages to three. Both displays show averages that round to zero as `0.000`. Rate-card fees use two. The rate card has separate price and unit columns and gives the next version's prices with the CHF prefix and a trailing unit. Standalone rates use `CHF …/kWh`. See the [Money rule](2026-10-ui-patterns-and-component-catalog.md#104-money). Fetched interval tooltip values and calculated percentage tariff tooltip values show five decimals. Applies names the band, weekdays (`formatWeekdays`), window and season; a dynamic average reads "Dynamic, average" or "Dynamic, incomplete average". A statutory premium average names its premium and quarter ("Market price + premium CHF 0.0179/kWh, average Q1 2027"). A percentage names its share and base with the approximate price; fees name their basis. Applies lines carry their full text as tooltip; the price column carries the pricing explanation; a shown (non-upcoming) validity keeps the full range as tooltip.
  - Band windows: an unnamed `band` uses its window as its name and prints that window once. Non-flat bands without both time bounds are the catch-all of their months and weekdays and say "all other hours" (`pages.tariffs.rateCard.allOtherHours`), preserving any weekday/season text, for energy and percentage rates alike; an unlabelled `band` catch-all is named "all other hours" once instead of repeating it. Tariffs without a catch-all keep the first-band fallback (§3.2 of the billing-engine spec). The PDFs use the same wording (`tariff_other_hours` in `invoices/contract_translations.py`).
  - Interaction and permissions: the name button owns the open action (`aria-expanded`, row click stays for the row); the row for the series and version shown in the pane is `.is-selected`. The row has no write actions: Edit and version actions live in the detail pane. Warnings beside the name only (gap count, "Price fetch failed"). History rows read greyed (`.is-ended`).
  - Responsive: the list measures its own container. Below 56rem a row is a small card with one block per band, each with its own CHF, so wrapping cannot detach a price from its hours; validity last. The shared `.invoice-rows` header hiding is overridden for `.tariff-list`, so the category band stays on cards.
- Detail pane (`DetailPane` in `components/DetailPane.tsx`, styles in `styles/components/detail-pane.css`; used by `TariffDetailPane` and the audit log's `AuditEventPane`, SPEC-2026-10-tariff-split-view §5, §6): in flow beside the list on a wide page (`.detail-split[data-layout='wide']`, sticky, scrolling on its own), the whole area on a narrow one with the list `hidden`. A `section` named by its `h2`, without `aria-modal`; no scrim, scroll lock or focus trap. The header shows the name, one muted facts line and only the fetch-failure issue text; the body shows the version block (validity window, status badge, Edit, the price of a tariff without bands, notes), the gap warning, the dynamic source (details in a disclosure), the bands (icon-only edit/delete), then the version cards and the history disclosure. Editable cards show a named **Delete this version** trash icon beside the edit pencil.
- The primary `.button` is flat `--brand-deep` with a small forest
  drop shadow; hover lightens it to `--brand`.
  Secondary, outline, ghost and row-level buttons replace the background and
  draw no shadow of their own except the secondary's `--shadow-sheet`.
- Delete/Remove icons use `--danger-700` before hover as well as on hover;
  tariff bands and wizard removal have no neutral-color exception.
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
  Data-quality labels use success for Complete, quiet warning for Partial and danger for Missing.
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
  are rows. Named issues sit beside the affected facts. Expanded rows show
  data-health details. Only management readers get links to Data quality.
  - [Inventory actions](2026-03-metering-point-management.md#71-filtered-inventory-actions-626)
    sit below the filters. Row checkboxes precede the type icon in the first cell.
  - **Building sheet** (`.metering-sheet` + `.building-group`; one per building, for one
    building as for several): a plain header on the sheet with a hairline below it
    (`BuildingHeader`) with the name, address, EGID and landowners, without a decorative icon.
    Managers can edit the building, add a metering point or delete an empty building.
    The header is not a toggle: buildings do not fold. A role that has no buildings loaded
    (participants), or a community whose buildings have not arrived yet, gets one plain sheet
    of rows without a header.
  - **Row** (`MeteringPointRow`, grid `.metering-point-row` inside a semantic table; columns Metering point,
    Assignment (managers), Last reading, actions, all fixed or fractional so the
    column heads stay over their columns; the heads are the tables' band —
    `--brand-deep`, white 11px small caps — in the one rule `.data-table thead th`
    shares with `.metering-point-columns`): the meter ID with labels only for the unusual (Inactive as a grey pill, No current assignment,
    Surplus metering, a supplementary source in `error` / `reconnect_required`),
    the location (or "No location set"), the
    meter type only as a muted icon before the ID (`.metering-point-type`; its
    name is the tooltip and the `aria-label`; one quiet legend line below the
    sheets, `MeteringPointTypeLegend`, pairs each icon with its name for the types
    on the page and explains the triangle when an issue appears,
    `pages.meteringPoints.typeLegend` labelling the list), the holder (name, "+N" for further current
    holders, "since", Community badge, "N earlier"; an upcoming-only holder
    shows its Upcoming badge), the last reading's date ("Never") and a compact
    action cluster of standard outlined square secondary controls: Chart link, `⋯` menu (Assign participant, Edit, Delete data,
    Delete) and the expand button. A
    meter with no holder today that is active shows the one primary
    action inline in the holder column: **Assign participant**
    (`button-primary button-outline`), once assignment history is available.
    Point IDs and participant names are selectable text. Managers edit points
    through the row menu and assignments through the menu or expanded details.
    Labelled edit actions retain their pencil icons, including building editing.
    The menu separates assignment actions
    from point actions; generic assignment edit/remove actions require exactly one
    current assignment. Multiple current assignments are inconsistent with normal
    backend validation; details retain individually targeted actions for recovery. Read-only roles have no editing controls.
    Tables are named by the building `h2`, with `scope="col"` headers and an accessible
    actions header. Expanded details fill the sheet width; their cell spans all three/four columns. Chart and
    menu labels include the point ID. Attention points show the data-quality reason
    in Last reading as a named link (amber for gaps/no readings, red for data at risk).
    Missing-current-assignment warnings appear in Assignment. Healthy, unknown-only
    and inactive points carry no data-quality warning. Inactive rows use the
    neutral grey treatment described above; active rows and the header carry
    no health tint. The row opens on a click anywhere outside its controls, except one that ends a
    text selection (copying the meter ID).
  - **Details** (`.metering-point-detail`, two `.metering-detail-card`s, the
    assignments twice as wide as the measurement; the Measurement card alone for a
    role that has no assignment data): Assignments (every assignment, current
    first, with state badge, dates, Edit and Remove icons, and "Add
    assignment") and Measurement (last and first reading, reading count, data
    quality link with the health badge, and the supplementary source chip unless
    it already sits on the row). The building, the location, the type and
    behind-the-meter are not repeated: the header, the row and its badges show them.
  - **Sort** (`MeteringPointSort` in the `sort` query param, `readMeteringPointSort`,
    `sortMeteringPoints`; not cleared by "Clear filters"): meter ID (default,
    numbers by value), location (unset last) and oldest reading first (a meter that
    never reported leads); an unknown value in the URL reads as meter ID.
    Applied after filtering; the groups keep the order within each building.
  - Narrow sheets (container width ≤43rem, independent of viewport/sidebar width): the row is two columns (title, actions) with
    the holder and last reading beneath; the details stack. Sortable headings stay
    visible; the Actions header remains visually hidden and available to assistive technology.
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
  `.summary-box` for savings and taxable income, and the running footer
  (`N / M`). The annual statement keeps its page break before the ledger
  (invoices and savings). Both use exactly the translation keys and output
  variables they used before (the field-catalog coverage tests pin this for the
  annual statement).
- The invoice's tile/section styles and its recipient/facts styles moved into
  the shared base (§8); `invoice_pdf.html` markup is unchanged.

### 15.6 Tests and verification

- `tests/layout-nav.test.ts`: account-menu selectors point at
  `.sidebar-user`; "expands the collapsed sidebar before opening the account
  panel at its foot", "ends the sidebar with the account, and the account
  panel with the source link", "marks the account card as the current place
  on the account page only" and "names no scope in the sidebar" (community
  and platform routes). The sidebar-switcher cases moved to
  `tests/community-switcher.test.ts` (10: list and current mark, switching,
  relation labels, plain text with one or no community and without the
  provider or the prop, title and description intact, the dirty-draft
  confirm/cancel flow with the dialog outside the paragraph, no prompt for the
  current community, and fixed selection).
- `screenshots/layout-overflow.spec.ts`: "a long community list scrolls
  inside its menu and stays on screen" (1440×600 to 390×600) replaces the
  sidebar-eviction case; "the account panel opens on screen, inside the
  sidebar, at short viewports" (1280×400, 740×390, 390×600 through the
  drawer) checks the panel starts and ends inside the viewport and the
  sidebar and its last entry is in view; focus recovery across the
  breakpoint lands on the collapse button. `page-anatomy` and `shared-page-behavior` switch
  communities through `main .community-switch` and its menu items.
- `tests/page-primitives.test.ts`: `StatCard` sets `unit` (`kWh`, `%`) after
  and `currency` (`CHF`) before the figure, read as one phrase; `null` shows
  a dash without the unit; only string values without a unit
  (`05.10.2026 14:32`, `1 von 8`) may wrap, a number does not. The page-anatomy
  narrow-tile fixture (`screenshots/fixtures/page-layout.tsx`) includes a
  date-and-time tile, so a tile that spills fails the `.stat-grid` overflow
  check.
- `tests/metering-points-list.test.ts`: the sorts (meter ID with numbers by
  value, unset locations last, stalest reading first, the unknown or removed URL
  value), and the list itself: "Assign participant" only on
  a meter nobody holds, a holder with "+1", rows opening from their button and
  from their blank area but not from a control or the end of a text selection,
  every building, one or several, getting the same header, which is not a toggle,
  attention-only named issues in their relevant columns and no building health summary, an upcoming-only
  holder, the "N earlier" count, no prompt for an inactive meter nobody holds,
  a viewer's list without Assign, menu or assignment controls, no building
  named under the rows, no holder column for a role without assignments, and
  the type legend: once below the sheets, only the types on the page, none for an
  empty list; named tables, scoped headers, three/four-column detail spans,
  selectable IDs/names, labelled editing with pencil icons and removal confirmations identifying the
  selected assignment's point and dates, including repeated historical participants.
- `tests/metering-draft-scope.test.ts`: unavailable status data, cached refresh
  failures, independent assignment issues, community switching, removal failure/retry
  and URL navigation; existing
  scope/session safeguards remain covered.
- `screenshots/metering-points.spec.ts`: Chromium smoke tests of table
  rows/cells, three/four-column views, keyboard editor targets and focus return,
  attention results and sort preservation. Geometry checks cover desktop,
  intermediate/sidebar widths and phones with distinct long IDs and unbroken names,
  including expanded controls. Captured screenshots
  are artifacts, not baseline comparisons or screen-reader certification.
- `screenshots/field-geometry.spec.ts`: the field contract is now 16px values,
  14px/550 labels, 13px helpers, 8px radius, 40px height (the buttons').
- Backend: the full suite passes against PostgreSQL with Inter installed
  (PDF layout, PDF/A, template-admin and field-catalog tests included).
