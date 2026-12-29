# Feature Spec: Frontend management page design and interaction patterns

- Spec ID: SPEC-2026-frontend-management-design
- Status: Approved
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-04-05
- Updated: 2026-12-19
- Target Release: Ongoing baseline
- Related Issues: n/a
- Related ADRs: n/a
- Impacted Areas: frontend, docs

---

## 1. Problem and outcome

The openZEV frontend had started to drift across management pages: similar CRUD
surfaces used different action hierarchies, some pages overloaded dense tables,
icon usage was inconsistent, and translated labels sometimes encoded visual
symbols such as leading `+` characters.

Recent cleanup work on invoices, participants, metering points, imports, and
tariffs converged on a clearer design direction. That direction should be
documented so future page work does not regress into one-off layouts.

**Outcome:** management pages use a consistent information hierarchy, action
model, icon treatment, confirmation flow, and responsive layout, while still
allowing page-specific structure such as tables, card lists, category sections,
or period selectors where the data shape requires it.

This spec is the reference spec for future CRUD and management-page cleanup work
in the frontend. The accepted `2026-10-ui-patterns-and-component-catalog` §10.3
is the canonical usability contract for new and changed UI and supersedes the
former blanket icon-and-label requirement. Acceptance does not claim that every
existing screen has migrated; its phase 9 tracks that audit. Feature descriptions
below continue to record shipped behaviour until their implementation changes.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Page shell | Page header, summary toolbar, filters, card/table containers |
| Action hierarchy | Primary, secondary, overflow, destructive, modal footer actions |
| Icon treatment | Font Awesome action icons; icon-only for self-explanatory actions, visible labels for ambiguous actions; fixed-width alignment |
| Page grouping patterns | When to use sections, nested cards, tables (`DataTable`), or tabs |
| Shared primitives | `PageHeader`, `Notice`, `PageState`, `ScopeGuard`, `Toolbar`, `ActionMenu`, `ConfirmDialog`, `FormModal`, `BillingPeriodSelector`, `StatCard` |
| I18n constraints | User-facing text in locale files only; translated labels must not encode visual symbols |
| Responsive behaviour | Management pages must remain usable on mobile and reduced-width layouts |
| Reference pages | `ParticipantsPage`, `MeteringPointsPage`, `InvoicesPage`, `ImportsPage`, `TariffsPage` |

### Out of scope

- Marketing or public-auth screens (`LoginPage`, verification, OAuth callback)
- Admin settings/editor screens that are document-like rather than CRUD management lists (the template picker and admin system settings tabs are covered in §7.2)
- Backend API, serializer, permission, or data model changes
- A separate component library extraction or token system split from `index.css`

## 3. Actors, permissions, and ZEV scope

This spec does not introduce new roles. It standardizes the design of pages that
already rely on role-aware access and ZEV scoping.

| Actor | Capability |
|---|---|
| `admin` | Can access all management pages and uses the global ZEV selector when applicable |
| Community manager | Can read and manage communities with a manager grant |
| Community viewer | Can read communities with a viewer grant; write actions are hidden |
| `participant` | May see read-only or limited management surfaces such as metering data; CRUD-heavy pages remain hidden by route protection |

**Route guards currently covered by this spec:**

| Route | File | ProtectedRoute |
|---|---|---|
| `/participants` | `frontend/src/pages/ParticipantsPage.tsx` | `allowedRoles={['admin', 'manager', 'viewer']}` |
| `/metering/points` (`/metering-points` alias) | `frontend/src/pages/MeteringPointsPage.tsx` | `allowedRoles={['admin', 'manager', 'viewer', 'participant']}`; page logic further limits available actions |
| `/tariffs` | `frontend/src/pages/TariffsPage.tsx` | `allowedRoles={['admin', 'manager', 'viewer']}` |
| `/billing/invoices` | `frontend/src/pages/InvoicesPage.tsx` | `allowedRoles={['admin', 'manager', 'viewer']}` (`/invoices` stays as alias) |
| `/metering/imports` | `frontend/src/pages/ImportsPage.tsx` | `allowedRoles={['admin', 'manager', 'viewer']}` (`/imports` stays as alias) |

**ZEV scoping rule:** when a page works on tenant-owned data, it must render
from already-scoped data in query results and additionally narrow to
`selectedZevId` where required. Frontend scoping is a UX guardrail and does not
replace backend permission enforcement.

## 4. Frontend design primitives

There is no backend data-model change for this spec. The design surface is
defined by shared frontend primitives and CSS contracts.

### 4.1 Shared components

| File | Export | Contract |
|---|---|---|
| `frontend/src/components/ActionMenu.tsx` | `ActionMenu` | Use an ellipsis for multiple secondary actions. In icon-only overflow, a single entry becomes a button. Show its label unless it has a named icon. Labelled task menus stay menus. Use the same viewport inset for menu positioning and sizing so long hints wrap on phones. Keep long menus scrollable and restore focus after dialogs. A disabled item that the user can make available carries a `hint`, shown under its label, with the reason and the remedy; it stays reachable by keyboard (`aria-disabled`, not activated) with only its label dimmed, and a menu, or lone item, with such a reason stays openable. An item that can never run for the record is left out. |
| `frontend/src/components/ConfirmDialog.tsx` | `useConfirmDialog`, `ConfirmDialog` | Required wrapper for destructive or high-impact actions. Supports `title`, `message`, `isDangerous`, `confirmDisabled`, optional children, and async confirm handlers. `confirmText` and `cancelText` default to `common.confirm` / `common.cancel`. Uses the [dialog behavior](#dialog-behavior) below. |
| `frontend/src/components/FormModal.tsx` | `FormModal`, `useFormModalGuard` | Modal shell with named sizes and [shared dialog behavior](#dialog-behavior). |
| `frontend/src/components/FormModalFooter.tsx` | `FormModalFooter`, `FormModalCancelButton` | Cancel (`button-secondary`, `type="button"`) then the primary submit (`formId` when the footer sits outside its form); `compact`, icons and labels optional. Cancel goes through the surrounding `FormModal`'s dirty guard; in the tariff pane the page's own guard wraps `onCancel`. |
| `frontend/src/components/Disclosure.tsx` | `Disclosure` | Native `details/summary` with `.disclosure` styling (+/− marker, muted summary, focus ring): props `summary`, `children`, `defaultOpen`, controlled `open`/`onOpenChange` (fired only on a real change), `lazy` (body mounted only while open) and a host `className` modifier (`overview-period-details`, `tariff-overview-history`, `disclosure-sm`). Used by the billing period cards and history, the tariff list history and pane sections, and the import protocol's technical details. |
| `.disclosure-toggle` (+ `.disclosure-toggle-icon`) | show-more and row-expansion buttons | The chevron turns over when `aria-expanded` is true. Participants uses `RowExpansionButton`. Its rows and Metering Points in selection mode share `toggleOnRowClick`. Other uses include `HeldReadingsPanel`, `ZevEmailTemplateFields` and the tariff pane's folded versions. |
| `frontend/src/components/EmailLogsModal.tsx` | `EmailLogsModal` | Uses `FormModal` for read-only invoice history or delivery history with permitted retries on Emails. |
| `frontend/src/components/PeriodSelector.tsx` | `PeriodSelector` | Billing-interval navigation and optional custom ranges. Callers own period URL state and the aligned navigation floor. `compact` (whole periods) renders labelled chevron buttons around a one-line trigger naming the period via `billingPeriodName` (`lib/billingPeriod.ts`), with the exact dates in its tooltip and menu. The year's other names sit invisibly in the same cell so the trigger keeps a stable width. A whole-period selector (`allowCustomRange={false}`) steps from any range to the nearest whole periods (`adjacentBillingPeriod`); in `compact` mode a range that is not a whole period keeps its dates under a warning badge (`common.periodSelector.notBillingPeriod`), elsewhere under the **Custom** info badge. A calendar can take `shortcuts` with optional `activeShortcut` and `onShortcut` for shortcuts sharing the same dates. `stepRange` overrides the default shift, including on aligned dates. `onStep` defaults to `onChange` and can preserve the shortcut when stepping. |
| `frontend/src/components/YearPicker.tsx` | `YearPicker` | Native year control with `years`, `value`, `onChange`, optional `disabled`, required translated `label`, optional `id`, `visibleLabel` (default true), and `className`. It generates an associated id when omitted; hidden labels use `aria-label`. Range/default/rollover policy stays with the caller. |
| `frontend/src/components/tableSorting.tsx` | `SortableHeader`, `ResponsiveTableSheet`, `ResponsiveTableHead`, `useTableSorting` | Shared headings, card order selector and raw-value TanStack sorting for record tables with custom row/card markup. See §7.2. |
| `frontend/src/components/TablePaginationFooter.tsx` | `TablePaginationFooter` | Shared by `DataTable`, `RawMeteringTable`, `HeldReadingsPanel` and `CorrectionHistory`. Props are `pageIndex` (zero-based), `pageSize`, `rowCount`, `onPageChange(index)` and optional `loading` (default false). Held readings convert between zero-based indices and one-based server pages. See §7.2. |
| `frontend/src/components/ListFilterFeedback.tsx` | `FilterSummary`, `NoMatches` | `FilterSummary` pairs a live result summary with a reset. `NoMatches` uses `EmptyState` for filtered lists, with an optional action that keeps a search and relaxes other filters when doing so reveals a match. |
| `frontend/src/components/InvoicePresentation.tsx` | `InvoiceLink`, `InvoiceStatusBadge`, `InvoiceAmount`, `InvoicePdfCell`, `InvoiceActionButton`, `InvoiceRowActions` | Typed invoice cells/actions shared by period rows, own invoices, and the admin DataTable. `InvoiceStatusBadge` supports `variant="plain"` for the detail header; its default badge presentation remains for tables. `InvoiceActionButton` defaults to `primary` on detail pages. `InvoiceRowActions` uses `outline` for ordinary actions and `danger` for destructive ones. `InvoiceAmount` takes `currency` (default true); `false` drops "CHF" for a column whose header names it. Callers own row models, eligibility and permission checks, and page state. |
| `frontend/src/components/PageHeader.tsx` | `PageHeader` | Page title (`h1`, `tabIndex={-1}`: the focus target after navigation, not a tab stop), a plain-text `title`, optional `eyebrow`, `scopeNote` (access label after the eyebrow, e.g. a viewer's read-only access; not in the tab title), `description` and `actions`. Sets `document.title` through `useDocumentTitle` (`frontend/src/lib/useDocumentTitle.ts`): `app.documentTitleScoped` ("Billing · Muster ZEV – openZEV") when the eyebrow is text, else `app.documentTitle`. Keep it outside data/scope state branches. Embedded pages use the host page title. |
| `frontend/src/components/Notice.tsx` | `Notice`, `QueryErrorNotice` | Errors use `alert` and warnings use `status`. Query failures offer Retry with busy feedback. Use a warning when cached content remains visible. |
| `frontend/src/components/PageState.tsx` | `PageState` | Blocking error → skeleton → content, with translated fallback error text and optional retry. |
| `frontend/src/components/ScopeGuard.tsx` | `ScopeGuard` | Community state handling for management views; see the scope rules below. |
| `frontend/src/components/Toolbar.tsx` | `Toolbar` | Context and optional action row. `children` supplies the context; `actions` supplies buttons. Wraps below 700px. |
| `frontend/src/components/StatCard.tsx` | `StatCard` | Summary metric with label, value and optional hint. Supports semantic `tone`, nested `flat` and dark `accent` variants; `onPress` with required `pressed` renders a native toggle button. |
| `frontend/src/components/AppTabs.tsx` | `AppTabs`, `AppTabs.List`, `AppTabs.Tab`, `AppTabs.Panel` | Mantine `Tabs` with the app class mapping applied once (`root` `app-tabs`, `list` `app-tabs-list`, `tab` `app-tabs-tab`, `panel` `app-tabs-panel`; Mantine v9 emits hashed classes only). A caller's `classNames` (object or function) are merged after the shared classes, never replacing them; Mantine's props, `ref`, keyboard behaviour and parts pass through. All tab content renders as `AppTabs.Panel` inside the same root (`keepMounted={false}` when inactive content must unmount; shared controls may sit between list and panels) so every tab's `aria-controls` resolves to a real `tabpanel`. ESLint (`no-restricted-imports`) rejects `Tabs` from `@mantine/core` outside this file. No hand-rolled strips. |
| `frontend/src/components/PageSkeleton.tsx` | `PageSkeleton` | Loading placeholder using Mantine `Skeleton`. Variants: `page` (eyebrow + title + KPI row + 2 cards for full-page `isLoading`), `kpiRow` (4 stat blocks for stats/fact rows), `table` (5 fading rows inside `.card` for `DataTable` pages), `tableRows` (same rows without outer `.card` for nested contexts), `cardList` (3 card blocks for card-list pages), `card` (single `.card` for inline sections), `lines` (3 text lines in `.skeleton-lines`, without a card, for a form, detail or status line inside a card). Every `isLoading` return must render a skeleton — no `t('common.loading')` text cards. Preserves page `header` on loading where possible (e.g. `AdminDashboardPage` pattern). Wraps Mantine shimmer via `useReducedMotion() → animate={false}` + `@media (prefers-reduced-motion: reduce) → .skeleton-block`. |
| `frontend/src/components/EmptyState.tsx` | `EmptyState` | Factory for list empty states. Props `titleKey`, `titleOptions?`, `descriptionKey?` (omitted when the title and the actions already say everything: no `p` and no `aria-describedby` then), `descriptionOptions?`, `note?`, `actions?: ({ labelKey, variant?: 'primary'\|'secondary', icon? } & ({ to: string } \| { onClick: () => void }))[]`. Renders `<section className="card empty-state" aria-labelledby aria-describedby>` with `h3`, muted `p`, `.actions-row.actions-row-wrap`. CRUD lists offer a next-step CTA when results are empty and an action is available. Read-only inventories, filtered results and missing-access guidance may omit a CTA. A toolbar action can serve the adjacent empty state. Thin wrappers `InvoicesEmptyState`, `MeteringPointsEmptyState` (and participant no-results) delegate to `EmptyState`. |

Use a spaced en dash between dates in period selectors, invoice details and email history.

<a id="dialog-behavior"></a>

#### Dialog behavior

- `FormModal` sizes are `xs` (480px), `sm` (600px, default), `md` (760px),
  `lg` (960px), and `xl` (1080px), within the responsive bounds below.
- Close, Escape, scrim click, Cancel, and in-app navigation under a data router
  ask before discarding unsaved input. The browser handles reload and tab close.
  `useUnsavedInput` snapshots controls on the first interaction and compares them
  on dismissal. Use `dirty` to override the snapshot when a draft lives outside
  the controls. A successful save calls `onClose` directly.
- Under a data router, `DraftNavigationBlock` registers the form with its host's
  `DraftNavigationContext` (Settings → People) or supplies its own blocker.
- `saving` marks the dialog busy, blocks dismissal, and warns before in-app
  navigation. The footer shows the saving label and accepts a `pendingLabel`
  override. A custom Cancel control uses `FormModalCancelButton` or
  `useFormModalGuard`.


Usage rules:

- `ConfirmDialog` and `FormModal` label dialogs and focus the active root on opening.
  Closing restores a usable opener, the remaining top dialog, or the page
  heading, unless focus has moved to a live control. Stacking and dismissal
  follow opening order; a simultaneously opened child stays above its parent.
  Tab cycles through dialog controls, then linked popup controls; do not use
  positive `tabindex`. Linked widgets must handle Escape to close their popup
  before the dialog; cover new popup families with browser tests.
  Hidden, inert, disabled and negative-tabindex controls are
  excluded. `returnFocusRef` supplies an explicit opener without restarting
  focus management on rerender.
  Only the top dialog is modal. Background branches are inert; toast feedback
  remains available for announcements. The dialog manager exclusively owns
  the inert attributes it changes while a branch is inactive and restores its
  prior value when releasing that branch. Responsive shell branches use
  `setBackgroundInert` to update the value to restore while the branch remains
  inert. Other components must not change those attributes directly.
- Each `useConfirmDialog` opening has independent async state. Duplicate
  submissions and stale handlers are ignored. Dismissal clears the dialog
  before `onCancel`, which may open a replacement. Stale completions cannot
  alter a replacement or show the hook's error toast. While processing,
  **Close** dismisses the dialog without stopping the action; the status region
  explains this. Callers prevent repeat requests and consume rejections they
  already report with `consumeReportedError`; otherwise the active hook shows
  a generic error. After dismissal, the hook does not report failures: callers
  must own error feedback for operations that can outlive their dialog (for
  example, mutation-level `onError`). Failed actions require reopening the
  confirmation to retry.
  Validate current typed input in the submission callback as well as disabling
  the button; returning `false` leaves the confirmation open without a request.
- Keep page titles outside data/scope branches; embedded views use the host
  title. Render tab roots below the header.
- Repeatable content-query failures on migrated state surfaces offer retry. Scope retries reload the
  community list; content retries reload their own query.
- Callers decide whether `PageState` replaces content on failure or leaves
  cached data visible alongside a warning.
- Participants and Tariff components use `useManagementList`, keyed by community,
  account, shell role and write access. Initial errors block content. Refresh
  failures keep loaded rows (including empty results) and drafts with **Retry**.
  HTTP 401, 403 or 404 clears the rows and blocks content until a successful read.
  Participant creation, edits, deletion, anonymisation, account linking or
  unlinking, confirmed CSV imports and tariff writes set `needsRefresh` for
  the affected community. Keep controls mounted during the reload so focus
  returns to the participant name after saving. Only a failed reload after
  such a write makes cached rows read-only until that scope reloads successfully.
  If removing the edit controls leaves focus on the document body, focus **Retry**.
- `ScopeGuard` requires a matching selected ID and ZEV record. Initial
  loading/failure and confirmed empty results replace management content;
  failed refreshes retain usable cached scope with a retry warning.
  Participants and former participants pass through. Admins without a ZEV
  get a create link; other accounts get access guidance without a CTA
  as described by the empty-state rule. Keep the guard mounted through
  child-query states. The non-admin guidance reuses the `GuestHomePage`
  copy (`pages.guest.*`) with the account link on purpose: the inner
  `ProtectedRoute` redirects shell role `none` to `/` before guarded
  pages mount, so the router owns the primary guest experience and the
  guard branch is defense-in-depth for revoke races and routes mounted
  outside the layout — one shared wording, no diverging explanations.
  Dashboard, Overview, Reports, Invoices, BillingEmails,
  ZevSettings, MeteringChart, MeteringPoints, Participants and Tariffs use this
  policy; BillingPeriods inherits Overview's guard. Other pages retain their local query-state policy.
- Parent queries still need scoped keys and `enabled` conditions; backend
  permissions enforce access.
- Use `StatCard` for KPI tiles. Interactive contents use phrasing elements;
  other values remain `h3`. Tones color values and selection uses an outline.
  Both `StatCard` and `InvoiceAmount` omit the currency for an unavailable
  figure, following the [money rule](2026-10-ui-patterns-and-component-catalog.md#104-money).
  Tile rows use `.stat-grid` plus optional `.stat-grid--wide`; form grids,
  legends and compact pill counters retain their feature layouts.

#### Shared period and navigation behavior

`frontend/src/lib/useBillingPeriodParams.ts` derives `{ period: { from, to },
setPeriod, isReady }` from the URL and explicit consumer policy. `ready: false`
or an unresolved `interval` (`undefined`)
returns empty dates and makes selector edits inert until necessary scope and
interval data exists. Canonical parameters are `period_start`/`period_end`;
`legacyParams: true` also reads `from`/`to` only if neither canonical key is
present. Dates must be real ISO calendar days with `from <= to`. The optional
second argument of `setPeriod` stores a shortcut under `presetParam` alongside
the dates. Omitting it clears the marker. `resetPreset` sets the marker when
the community or billing interval changes.

The [Swiss period defaults](2026-09-swiss-civil-time.md#period-defaults-and-shortcuts)
refresh without rewriting the URL. Calendar drafts and valid URL ranges stay fixed, even when equal to the old default.

- `InvoicesContent`: `fallback: 'previous-complete'`, `minimumRangeStart`
  equals community start, `minimumFallback` is the first aligned period,
  `scopeChange: 'align'`. Set `holdDefault` while a payment or charge form
  is open. Only the implicit default for that community and interval is
  held. On close use the latest Swiss date again without changing the URL.
  Historical/custom URL ranges from community
  start remain valid even before today's aligned floor. A scope/interval change
  revalidates the URL before querying the new scope, and a range that is not a
  whole period of the new community becomes the whole period holding its last
  day (`alignedPeriodEndingWith`), or the default period when that predates the
  community; the corrected range is returned until its URL commits, so no
  query pairs the old range with the new community. Under `align`, a URL range the page
  rejects (malformed, or before `minimumRangeStart`) is also replaced by the
  fallback it shows.
- `MeteringChartPage`: `fallback: 'current'`, no minimum URL range,
  legacy reads enabled, `scopeChange: 'preserve-url'`. Valid custom ranges
  survive scope and interval changes; absent/invalid dates use the new current
  period. The selected meter is resolved from the URL against the current
  scope's loaded list before chart/quality requests; unavailable selections
  are cleared after resolution. Cached meter lists remain usable on refetch
  failure. Unfiltered quality does not depend on the meter-list request. The
  `__zev_total__` sentinel resolves from community scope alone; initial scope
  loading or failure preserves it until scope resolves. Confirmed participant
  scope or confirmed absence of a community clears it.
- `DashboardPage` defaults to the current billing period on Balance / Overview.
  Analysis supplies a fallback function of the Swiss date for 28 complete days ending yesterday.
  Savings defaults to the previous complete billing period.
  All three tabs use the same explicit dates, no legacy reads or minimum range,
  `scopeChange: 'reset'`. Deep links are honoured on entry, reload and history
  navigation. A community/interval change resets to the active tab’s default and
  replaces the URL. The reset remains in effect until that URL update commits,
  preventing a transient old-range request in the new scope. Participant
  selection clears before a new-scope request. Consumers combining reset with
  `minimumRangeStart` must supply a fallback that passes that minimum, otherwise
  the reset URL update cannot settle.

`frontend/src/lib/usePageNavigation.ts` provides `searchParams`, `updateParams`
and `navigateTab`. URL edits start from the latest committed location even
when called by an older async callback. They retain unrelated parameters, hash
and location state, including settings/account query parameters such as `focus`.
A caller can clear its own fragment with `clearHash` without removing unrelated
fragments. Period edits
and routed hub tabs replace history; Account and System
query-tab changes push history. Callers retain their tab resolution, route
guards and mounting policy: Account keeps hidden panels mounted for one-time
secrets, while the other audited hubs keep their existing active-panel model.
Templates retains its combined PDF/email strip and template query parameter;
ZEV Settings retains its shared draft, Access tab and dirty-navigation guard.
Mantine tab lists and panels stay under the same root.

Billing, admin invoices and Metering imports consume `InvoicesContent`,
`AdminInvoicesContent` and `ImportsContent` directly; standalone page wrappers
render `PageHeader` plus the same body. These bodies have no header-hiding
`embedded` prop and keep their independent fetch states and feature toolbars.

### 4.2 CSS contracts

**File:** `frontend/src/styles/` (entry `index.css` declares the cascade layers once — `native, vendor, tokens, base, layout, components, pages, responsive, utilities` — and imports every file into its layer; see README there)

**Where CSS goes.** Pick the layer by what the rule is: a later layer beats an earlier one whatever the selector specificity, and within a layer specificity and then import order decide as usual. So a page override needs no `:where()`, doubled class or `:not()` trick — put it in the `pages` layer; a media-query override of a component or page goes in `layout/responsive.css`. A page rule that names a bare class shared with a styled element (a `th` that the table band owns) must be scoped to the element it means (`td.x`), since it now beats the band. Third-party CSS (Mantine, Leaflet) is imported into `vendor` from `index.css`; never import a stylesheet bare from a component, because unlayered CSS beats every layer. Native element defaults that a Mantine class must win over go in `native-controls.css` (layer `native`, below `vendor`).

**Where the file lives.** CSS used by exactly one page or component sits next to it, named after it (`features/tariffs/TariffDetailPane.css`, `pages/LoginPage.css`); rules shared by a component and the one page that renders it go in the page's file. `styles/pages/` holds only page-level rules shared by several pages (the sign-in shell, `.form-grid`, the invoice rows of the billing period and the participant list), and `styles/components/` the shared primitives (sheet, table, buttons, badges, dialogs, stat tiles). A co-located file keeps the global class names — no CSS Modules, except `*.module.css` for a new, genuinely local component — and is imported from `styles/index.css` into the `pages` layer, never from the component: routes are lazy, so a component import would load its CSS with the route chunk, and the order inside the layer would then depend on navigation. A component's stylesheet is deleted with it, and the build fails on the leftover `@import` until that goes too, so no orphaned rules stay behind.

Inline links have a persistent non-colour cue. Use an underline for text links
and a bottom border only when text decoration does not reach the label. Preserve
visible keyboard focus.

The following utility and shared classes define the current management-page
language and should be reused instead of ad hoc page-local CSS when possible:

| Class / group | Purpose |
|---|---|
| `.page-stack` | Vertical page layout spacing |
| `.page-header`, `.page-header-main`, `.page-header-text`, `.page-header-actions` (with `.page-header h1`) | Shrinking title/actions row with wrapping for long text; `.eyebrow` also serves card/section overlines |
| `.stat-grid`, `.stat-grid--wide` | Auto-fit tiles with 1rem gap and 150px/220px minimums capped at container width; wide modifier requires the base class |
| `.toolbar`, `.toolbar-main`, `.toolbar-actions` | Toolbar layout owned by `Toolbar` (space-between, wraps below 700px) |
| `.card`, `.table-card`, `.stat-card` | Primary container surfaces (white sheet, hairline, `--shadow-sheet`); sheet titles are plain forest headings (`.section-title`, `.card-header`) — SPEC-2026-08 §15 |
| `.filter-bar`, `.filter-bar-fields`, `.filter-bar-note` | Period selector and view filters on one line, set on the page without a sheet; the fields wrap below the period as one group, never split around it |
| `.stat-card--interactive` | `StatCard` with `onPress`: real button semantics, `[aria-pressed='true']` shows the selected state with `var(--interactive)`; focus styling comes from the global `:focus-visible` ring |
| `.stat-card--accent`, `.stat-card--success`, `.stat-card--warning`, `.stat-card--danger`, `.stat-card--flat` | Dark accent (≤1 per view); semantic tones color the value (`h3` or span); `flat` removes card chrome for nested tiles |
| `.button`, `.button-secondary`, `.button-outline`, `.button-danger`, `.button-compact` | Shared button system (flat `var(--interactive)` fill; see SPEC-2026-08-ui-redesign-pdf-style; hover `var(--interactive-hover)`). Inside rows the main action is a forest outline (`button-outline`); destructive row actions use danger-colored text on a neutral background. Confirm dialogs use a solid danger button — SPEC-2026-08 §7.4 |
| `Badge` (`components/Badge.tsx`, `.badge-*` classes) | Use `Badge` for pill-shaped labels instead of writing `badge-*` classes. Pass `tone` (optional `quiet` for warning/danger) for one-off labels and attributes (`tag`), or `status` and `domain` for a workflow state; `components/badgeTones.ts` holds the per-workflow treatments, checked against each status union, and renders an unknown value neutral. Use `IssueText` for actionable problems. Staff invoices use `InvoiceStatusBadge`; participant invoices use `InvoicePaymentState`. See SPEC-2026-08 §15. |
| `IssueText` (`components/IssueText.tsx`, `.issue-text--error`/`--warning`) | A concrete problem as short red or amber text with a warning icon and no capsule (interaction treatment: ui-patterns §10.1). With `to` it is a link, with `onClick` a button, with neither plain text: a read-only user gets the same words without a click affordance. Use it instead of `.badge-danger`/`.badge-warning` for something the user can act on; a `.badge` stays for a state (failed job, running work, classification). |
| `.error-banner`, `.warning-banner`, `.info-banner`, `.success-banner` | Notice surfaces used by `Notice`; toasts and log blocks follow the shared treatments in SPEC-2026-08 §15. Import and invoice containers use `.plain-feedback` without changing roles or recovery actions. |
| `.actions-row`, `.actions-row-wrap`, `.actions-row-end`, `.actions-row-gap-lg` | Inline action layouts; the large gap preserves 1rem between confirmation buttons |
| `.app-tabs`, `.app-tabs-list`, `.app-tabs-tab`, `.app-tabs-panel` | The root grid gap is 1.5rem (1rem at ≤640px). Panels use a 1rem gap. The default tab gap is 1rem (0.5rem at ≤40rem). Labels stay at weight 550, or 500 in the wrapping templates hub. The active tab uses `--text-heading` and a 2px `--accent-rule` underline. |
| `.disclosure`, `.disclosure-sm`, `.disclosure-toggle`, `.disclosure-toggle-icon` | `components/disclosure.css`: the +/− section disclosure and the shared show-more / row-expansion toggle (see `Disclosure`). |
| `.empty-state` | Empty-state layout (`display:grid; gap:0.75rem` inside `.card`); retired inline-style version from `InvoicesEmptyState` |
| `.skeleton-block` | Skeleton item radius/spacing bound to tokens, capped at `max-width: 100%` so fixed-width placeholders shrink with the page; `prefers-reduced-motion: reduce` disables Mantine shimmer via `useReducedMotion() → animate={false}` + `.skeleton-block` CSS |
| `.skeleton-table-rows` | Grid for `PageSkeleton` table rows (`display:grid; gap:0.6rem`); shared by `table` and `tableRows` variants |
| `.skeleton-lines` | Grid for the `PageSkeleton` `lines` variant (`display:grid; gap:0.5rem`) |
| `.checkbox-row` | Clickable label at least 1.5rem high, with the checkbox aligned to the first text line |
| `.checkbox-row-text` | Stacked text and hint beside the checkbox |
| `.checkbox-target` | 1.5rem square label around a centred table checkbox whose accessible name identifies the row |
| `.form-grid` | Two columns with a `1rem` gap. Stacks at viewport widths up to `768px`. |
| `.form-grid.form-grid--fit` | Fields wrap to fit the form. Other items start at the top. Minimum column width is `12.5rem` (`11.25rem` with `.form-grid--fit-compact`, `13.75rem` with `.form-grid--fit-wide`), capped at the form width. |
| `.inline-form--narrow` | Caps an `.inline-form` holding one short control at 320px |
| `.grid-span-full` | Full-width row inside `.form-grid` and other grids |
| `.m-0`, `.mt-0`, `.mt-05`, `.mt-1`, `.mb-1`, `.mb-15` | Margin utilities; suffix is rem (`05` = 0.5, `15` = 1.5) |
| `.flex-1` | Flexible spacer in a flex row |
| `.dialog-actions` | Right-aligned form-footer buttons with a 1rem gap |
| `.data-table-footer` | Shared range and paging controls for tables and correction history |
| `.visually-hidden` | Text for assistive technology only (clipped 1px box), e.g. per-step state text in icon rows |
| `.participant-*`, `.metering-*`, `.tariff-*`, `.invoice-*` | Page-family-specific structural patterns that are already in active use |
| `.dialog-scrim`, `.form-modal`, `.card.confirm-dialog` | Above 768px, scrollable panels use 90% width and at most 90dvh, with 1.75rem horizontal padding in forms and 2rem in confirmations. At ≤768px they fill the space inside the scrim’s 1rem gutter up to their width cap, use 1rem horizontal padding and wrap actions. Form widths follow `.form-modal-<size>` (default `sm`, 600px). Confirmations cap at 400px. Components set stack z-index. |
| `.email-log*` | Delivery history cards with wrapping text and status rows. |
| `.balance-chart-grid` | Dashboard consumption/production pair, independent of form layout. Auto-fit columns require 24rem each plus a 2rem gap; panels with less space stack, and the minimum track width is capped at 100% of the panel. |

**Inline styles.** Put static presentation in `frontend/src/styles/`, reusing existing
classes where practical. Keep `style` props for runtime values,
component-provided dimensions, and tokens owned by TypeScript constants
(`lib/zLayers.ts`, `lib/chartTokens.ts`). Use modifier classes for fixed visual
states. When extracting a style, preserve its effective value: an inline style
out-ranks normal declarations, so the replacement rule must match or out-rank
any contextual rule that sets the same property, including in media queries.

Form controls: native text-like inputs and single-value selects share one
default presentation with Mantine field controls (`TextInput`,
`Autocomplete`, `DatePickerInput`). Both implementations consume the same
field tokens (`design/tokens.json` → `fields`): 2.5rem (40px) height — the
buttons' height, so fields and buttons on one line align — 1rem value
type at 1.5 line height (native selects retain platform line-height behavior),
0.5rem radius, 0.95rem base inline padding, 0.875rem/550 labels in
`--text-body`, 0.8125rem helpers, and 0.4rem label/control/helper gaps. Native rules live in `styles/base.css` and
`styles/native-controls.css`; the text-field rule in `base.css` skips Mantine's own inputs
(`[class*='mantine-']`, plus the input-type exclusions in `:where()`) so their state and section rules keep working. Native helpers (`label > small.muted`) use the shared
helper size and line height.

Adjacent single-line fields share rows for the label, control and messages.
Wrap label text in a `span` and group multiple hints or errors in one
`.field-messages` span. Use `.aligned-fields` on custom grids. Checkboxes,
actions and multiline fields keep their own layout.

Mantine defaults live in `frontend/src/lib/mantineTheme.ts`: `Input` box vars
and `InputWrapper` label → input → description → error order, label/help type,
label bottom margin, and conditional input offsets for descriptions/errors.
Left/right section insets continue to reserve space for icons and clear buttons.
The neutral default border uses `--border-strong`; the theme omits that override
when an error/success border is enabled, leaving Mantine's state colors intact.
Focus changes the border on the control itself and disabled backgrounds remain
Mantine-owned. Filled/unstyled variants retain their own border behavior. Mantine
`size` still drives calendars, dropdown options, and section icons — field
height must never be solved with per-field `size` props, and multiline
textareas keep growing (the theme skips `Textarea`). Intentional exceptions
to the default (e.g. compact toolbar/filter density) must be explicit and
narrowly scoped; do not build a speculative size/variant framework.

The base field rule sets `width: 100%`, which is written for text fields.
Checkboxes, radios, file/range/color inputs, hidden inputs, input buttons, and
multiple selects are excluded. Radios retain `width: auto`. Native checkboxes
are 1.125rem squares with zero default margin and `flex: none` so the label
cannot resize them (#490). Mantine inputs keep their own sizing. Preserve
native states, keyboard operation and the global focus ring. Clicking anywhere
in a row's `.checkbox-target` toggles only the checkbox.

Tables additionally follow the operational contract introduced by the UI
redesign: sticky `thead` with uppercase white kicker labels on `--brand-deep`, 44px row rhythm, row-hover on `var(--surface)`, and
right-aligned tabular numerals for quantities/money. All values resolve through
the design tokens (`design/tokens.json` → `frontend/src/styles/tokens.css`);
raw hex colors are lint-barred (stylelint `color-no-hex` + hex sweep).

The single-column `.page-stack` and `.app-tabs` grids use
`grid-template-columns: minmax(0, 1fr)`. This lets embedded tables scroll
inside `.table-scroll` without their minimum content width expanding the
hub or the whole page on mobile. The Billing email
delivery table and the participant documents table use `.billing-workflow-table` (48rem
minimum width) inside `.table-scroll`,
with `.billing-period-cell` preventing date-range wrapping. Narrow screens
scroll the table instead of squeezing its dates into tall rows.

### 4.3 Icon contract

- Use `FontAwesomeIcon` from `@fortawesome/react-fontawesome`.
- Follow UI patterns §10.3 rules 5 and 7: self-explanatory actions (such as the
  edit pencil) use icon-only controls; ambiguous or task-specific actions keep
  visible text. Icon-only controls retain translated accessible names, tooltips
  on hover and keyboard focus, visible focus and adequate target sizes.
- Main-content icons belong on action controls or replace repetitive text;
  information encoded as icons has a nearby visible legend. Do not add
  decorative icons to headings or ordinary prose. Sidebar navigation is outside
  this restriction.
- Use `fixedWidth` on action icons to align labels vertically.
- Familiar Edit and Delete controls use a pencil or trash icon. The tooltip and
  accessible name match and identify the record when needed. Task-specific actions
  such as Test, Manage and Add metering point keep visible text.
- Keep the translated name on the button or link. `ActionTooltip` shows a
  visual copy on visible focus or non-touch hover without duplicating the
  name or replacing a separate accessible description. The pointer can move
  onto the label. Hovering a neighbour temporarily replaces the focused
  label. F2 dismisses the label in place. Escape also dismisses it and stays
  available to the enclosing control. Open menus suppress their trigger label.
  In a dialog the label stays inside the active scrim. Hold for 450 ms to see
  the label. Release to hide it without activating. Tap to activate.
  Scrolling cancels the hold. Only the initiating touch controls it.
- Do not embed symbols such as `+` in translated button labels when the button already renders an icon.
- Enabled Delete/Remove controls use the shared danger color in both rows and
  menus.
  Disabled controls retain their disabled treatment.
- Destructive actions use the trash icon; edit uses pen; create/add uses plus; import/export use upload/download; cancel/close uses x-mark; approval/save uses check when a stronger visual cue is useful.

## 5. API contracts

No backend API contract is introduced or modified by this spec.

This spec standardizes the presentation of existing TanStack Query-backed pages.
Each page continues to use its existing query keys and mutation functions.

## 6. Async and integration behavior

No Celery, integration, or backend workflow changes are introduced here.

Frontend interaction rules relevant to async work:

- `frontend/src/lib/useWriteScope.ts` owns the shared write lifetime for
  Participants, Imports, tariff CRUD/versioning, metering-point actions,
  community enable/disable in Settings and billing-period invoice actions.
  `scope` identity changes with account ID, selected community, write capability
  or the optional `scopeKey` (the billing period or the available Settings action).
  Layout-effect cleanup revokes it on replacement/unmount.
  `isCurrent(scope)` gates local completion effects and retained callbacks;
  `assertWritable(scope)` rejects obsolete, read-only or unresolved-community
  writes immediately before API dispatch, including queued mutations. Guarded
  writes carry the submitting scope in their variables. Dispatch and error
  callbacks use that scope because React Query can replace pending mutation
  options on re-render. Only import deletion and unscoped metering management
  use `assertWritable(scope, false)` to allow an all-community context. Page-specific
  dialog resets and successful cache invalidation remain in the consumers.
  Viewers can download invoice ZIPs. Within the same session, downloads keep
  the original community and period and use the period start in the filename.
  Download errors still surface after navigation.

- A mutation must invalidate the page’s canonical query key(s) after success.
  Metering mutations retain their submitting community in mutation context:
  community switches and ordinary page navigation preserve cache maintenance,
  while the mutation-cache reset at account/session boundaries suppresses it.
  Local dialogs and notifications require current UI ownership.
- Destructive or long-running flows should display a confirmation or modal before execution.
- Buttons must reflect pending state through disabled state and, when already implemented by the page, pending labels.
- Disabled is reserved for transient unavailability (a mutation in flight).
  Actions that are permanently unavailable in the current context (zero
  eligible records, single-page result sets, future billing periods) are
  hidden instead of rendered as dead disabled buttons — a greyed button reads
  to users as a stuck loading state. Disabled buttons use the
  `cursor: not-allowed` affordance (`styles/components/button.css` `.button:disabled`), never
  `cursor: wait`.

## 7. Frontend

### 7.1 Management page shell

Management pages should follow this high-level order:

1. Page header (`PageHeader`): eyebrow for the scope, `h1` title, one-sentence description, optional right-aligned page actions. Tab roots follow the header.
2. Summary/action toolbar (`Toolbar`) for counts, current context, and top-level create/import/export actions.
3. Filters when the page supports narrowing or searching records.
4. Main content using either a structured table (shared `frontend/src/components/DataTable.tsx`) or a card list, depending on record complexity.
5. Modals and confirm dialogs rendered at the end of the component tree.

The app shell (`Layout`) supplies what surrounds every page: a skip link
(`nav.skipToContent`) as the first tab stop, the top bar as its own `header`
banner, and `<main id="main-content" tabIndex={-1}>` holding only the routed
page. The skip link focuses `main` directly (`preventDefault`, no hash change:
URL edits preserve the hash). After a pathname change, `useRouteFocus`
(`frontend/src/lib/useRouteFocus.ts`) moves focus to the new page's `h1` —
`main` when there is none — except when:

- focus is still on a connected element inside `main` (a routed hub tab, which
  persists across its sibling tab routes, or focus the page set itself);
- focus is inside an open dialog (`dialog`, `role="dialog"`/`"alertdialog"`, `aria-modal`);
- only the search or hash changed (filters, query tabs), or this is the first
  render;
- it is a `REPLACE` before any user input or other navigation — a redirect while
  loading, such as a former participant's `/` → `/me/documents`.

Route focus runs after the page's own effects and waits for the mobile drawer
to close. Navigations run as transitions, so a lazy page's `h1` is present in
the same commit. The `h1` is described by the eyebrow (`aria-describedby`), so focus also announces the
community and any scope note. The skip link also closes an open mobile drawer, then focuses `main`.
`main` and the page `h1` show no outline when focused programmatically.

Every routed page names the browser tab: shell pages through `PageHeader`,
`GuestHomePage` and the public/authentication pages (sign-in, email
verification and change, OAuth callback, magic-link and onboarding sign-in,
public invoice, not found) by calling `useDocumentTitle` with the heading of
their current state. The title is not reset on unmount; `index.html` keeps
`openZEV` as the initial value.

### 7.2 Information architecture rules

#### A. When to use tables (DataTable)

Use a `DataTable` when records are flat and users scan across repeated dense
columns. Pages default to 100 rows (`PAGE_SIZE`); a caller can pass a
shorter `pageSize` (the compact dynamic-price table uses 12), and users get no
rows-per-page choice. `DataTable` hides the footer until the current page has
rows. `TablePaginationFooter` hides itself when the result fits one page.

The footer announces the row range in a polite, atomic live region. Previous
and next are disabled at the ends. Two pages use a static count. With three or
more pages, type a page number and press Enter or **Go**. Escape or leaving the
controls cancels the edit. The text field requests a numeric keyboard with a
Go key. Trim surrounding whitespace and accept only digits forming a number
from 1 to the page count.
After an invalid attempt, mark the field `aria-invalid` and link it via
`aria-describedby` to the persistent status message. Use `common.pagination`
keys `range`, `previous`, `next`, `pageNumber`, `go` and `invalidPage`.

`DataTable` and `CorrectionHistory` scroll to the top on page changes and
retain their horizontal position.

Show sort controls only when the filtered result contains at least two rows,
regardless of pagination. Otherwise render plain headers without `aria-sort`,
retaining the sort state for when more rows return. If a focused sort button
disappears, focus moves to its header; focus outside the button is unchanged.
Only the primary sorted column has `aria-sort`, including during Shift-click
multi-sort. Data columns should normally be sortable, using meaningful accessor
values rather than formatted labels. Disable sorting for action and selection columns.

`meta.numeric` applies the `numeric` class to header and body cells; headers
use `scope="col"`. Interactive cells preserve focus and local state across rerenders.

Custom record tables use `components/tableSorting.tsx` for the same header,
ARIA and focus behavior. `useTableSorting(data, accessors)` sorts raw numbers
numerically and text with the UI locale's `Intl.Collator`, including natural
number order (`Group 2` before `Group 10`); `DataTable` columns use the same
order by default (`useColumnSort`). In custom tables, missing/non-finite values stay last
in either direction. Directional arrows appear only for active sorts and are
hidden from accessible names; unsorted headings have no icon.
Custom tables cycle through both directions and source order, one column at a
time; `DataTable` also supports Shift-click multi-sort. Lookup-backed accessors
refresh when their names or other dependencies change.

Sort the complete loaded result before client-side pagination and within
existing groups. Apply the two-row threshold to each rendered table. Sorting
preserves selection, group membership, source-row labels, actions, downloads
and permissions. Client-side sorting leaves API queries unchanged.

Participant, period invoice, bank payment and tariff lists switch to cards at
a container width of 56rem or less, including when a pane narrows the list.
`ResponsiveTableSheet` reads `--table-card-layout` on the first
`ResponsiveTableHead` at mount and on container resize. Without
`ResizeObserver`, only mount and viewport resizes update the mode.

In card mode the sheet replaces the header buttons with one labelled native
**Sort by** select before the tables. Its label stacks above the field at
28rem or less. Offer **Default order** and both directions for each sortable
column (`common.sort.by`, `default`, `ascending`, `descending`). The semantic
headers and active `aria-sort` remain accessible. Only the tariff category
heading remains visible. In table mode only the header buttons are present.
On collapse, move focus from a focused sort button to the selector. On
expansion, move it from the selector to the active sort button, falling
back to the first table (`tabIndex={-1}`) for default order. Leave focus
elsewhere undisturbed.

`useTableSorting` supplies `cardSort(labels)` from the same single-column
state as `header`. Resizing preserves the order.
Each tariff group shares one selector across its categories if at least one
category has two or more rows. [Bank payments](2026-12-bank-reconciliation-camt054.md#10-frontend)
use the server's filtered count and order across all pages.

Page-specific keys are documented with their features: [tariff overview](2026-10-tariff-split-view.md),
[metering points](2026-03-metering-point-management.md),
[documents](2026-11-participant-document-inbox.md) and
[credentials](2026-10-tokens-and-keys.md).

Exceptions: the hour/minute readings grid is a time matrix; tariff composition
tables, public invoice lines, applied-credit statements, restore-plan
sections and field/feature reference tables keep their explanatory order.
Server-paginated audit and held-reading histories keep chronological order rather
than offering a misleading sort over only the loaded page. Those two record
tables require API ordering before sortable headings can be enabled.

Current examples:

- `frontend/src/pages/ImportsPage.tsx`
- `frontend/src/pages/InvoicesPage.tsx` (table remains, but cell density and action hierarchy are improved)

#### B. When to use card lists

Use cards when each record has multiple semantic sections, nested child records,
or badges and action groupings that do not fit well in fixed columns.

Current examples:

- `frontend/src/pages/ParticipantsPage.tsx`
- `frontend/src/pages/MeteringPointsPage.tsx`
- `frontend/src/pages/TariffsPage.tsx`

#### C. Sections versus tabs

Default rule:

- Use **sections** when categories are stable, low in count, and users benefit
  from scanning all groups on one page.
- Use **tabs** only when content is mutually exclusive, document-like, or too
  large to display simultaneously without harming comprehension.

Current application:

- Overview uses period cards for open billing work, a quiet current-period row,
  and collapsed completed history. Each card owns its readiness and invoice
  alerts; no separate cockpit or open-invoices list repeats them. Period-card
  actions use text labels without decorative arrows.
- `TariffsPage` uses category sections for `energy`, `grid_fees`, `levies`, and `metering`.
- `MeteringChartPage` uses routed Chart, Quality and Import history tabs sharing one page instance (`/metering/chart`, `/metering/quality`, `/metering/imports`). Chart and Quality share the period selection; Imports hides these controls and does not request chart data. See `2026-03-community-and-access.md` §9.2.
- The Templates hub renders the template editors as one standard tab strip with two labelled rows: PDF on one line, Email on the next, both left-bound via a fixed tag column — with no icons and no nested category/document tab bars. The active tab identifies the document; the editor does not repeat it as a heading.
- Template editors use a shared source/status presentation. The persisted source badge and local unsaved cue are separate; platform resets require confirmation and ZEV email inheritance changes wait for the settings save.
- Tab strips use `AppTabs` (the `.app-tabs` contract) and render their content as `AppTabs.Panel` inside the same root; hand-rolled tab strips and a raw Mantine `Tabs` import are not permitted.
- `AdminSystemSettingsPage` uses the standard tab strip with panels in the same root; its tab remains query-based.

#### Contextual workflow links within existing hubs

Hub descriptions name their platform or community scope. Secondary workflow
links use canonical destinations and the history/context policy in
`2026-03-community-and-access.md` §9.2. Shared-source metadata distinguishes
global totals from the linked tariff's validity/history (§10.4 of
`2026-09-dynamic-tariffs.md`). Export is primary with a clean settings draft
and secondary while the Save bar owns the primary action; draft retention and
eligibility are described in `2026-08-zev-transfer-archive.md` §9.

`hub-workflow-links.spec.ts` checks navigation, controls, URL state, headings and
document overflow at desktop/400px widths. Captured screenshots are inspection
artifacts, not visual regression assertions or proof of internal drawer clipping.

### 7.3 Action hierarchy

Each record or page should distinguish actions by priority:

| Level | Placement | Typical usage |
|---|---|---|
| Primary | Visible button in toolbar or card header | Create, assign, generate, open high-frequency workflow |
| Secondary | Visible compact button near primary | Edit, export, open chart, open protocol |
| Overflow | `ActionMenu` | Lower-frequency or contextual actions |
| Destructive | Direct button or overflow, with confirmation for persisted records | Delete, clear data, remove assignment |

Rules:

- Within a horizontal record row or header action group, place Edit first
  (leftmost, including keyboard/DOM order), then the other visible actions,
  with an overflow menu last. Icon-only Edit uses the neutral secondary style.
  Table action groups stay on one line; narrow tables scroll horizontally.
- Avoid rendering many equal-weight buttons in every row.
- Use `ConfirmDialog` for destructive actions on persisted records. Removing an
  unsaved draft row, such as a meter in the ZEV wizard, takes effect immediately.
- If a record only has one frequent action and one destructive action, both may remain visible as compact buttons.
- If a page accumulates more than two non-destructive row actions, move lower-priority actions into `ActionMenu`.

### 7.4 Tariff page rules

**File:** `frontend/src/pages/TariffsPage.tsx`

- Route: `/tariffs`
- The scoped series key starts with `queryKeys.tariffs.series(selectedZevId)`. Versions and periods are nested in the series response. Sources use `queryKeys.tariffs.dynamicSources()`.
- Structure:
  - the page actions in the header (`TariffActions`: import, overview PDF, the one primary New tariff)
  - Current, Upcoming and a folded Ended tariffs, each a sheet with a table per category, in the order `energy`, `grid_fees`, `levies`, `metering`, the category named in the table's band
  - a rate card like the tariff overview PDF: one row per tariff series with the name, energy type and note, a line per price band (applicability, price and unit) and its validity; narrow cards repeat each band as one unit with its own CHF; pricing explanations remain on the narrow bands, and partial percentage bases visibly say “incomplete base average”; the combined band column has a visually hidden header associated through `headers`; the row opens the detail pane on its displayed version
  - [Validity by billing period](2026-10-tariff-split-view.md#41-validity-by-billing-period) below the tariff list
  - tariff periods, versions and actions (Edit included) in the detail pane, which also holds the forms: create, edit a version, schedule a price change, rename, duplicate, add or edit a band (no dialog opens over it; the dynamic source form is an inline section). Unsaved input is guarded for X, Cancel, Escape, Back, selecting another tariff or version, and reload (`useDraftGuard`)
- Badges beside a tariff name are reserved for warnings (a gap, a failed price fetch); validity is plain text in the Valid column, and in the pane a version's standing and a band's name are plain text too, and a row whose version has ended sits on a grey ground. `tariffOverview` groups the series (the version in force; the nearest upcoming one; the newest ended one). `listedVersion` consumes the API’s newest-first order, choosing the current version, otherwise the nearest upcoming version, otherwise the newest expired version; the pane uses the same default when the URL has no explicit version. The `tariff` and `version` query parameters select the pane: opening from the list adds one history step, switching tariff or version replaces it, X takes the step back (or returns in place for a direct link), and a link to a tariff that no longer exists opens the list. A tariff's billing mode is told by its Applies and Unit cells rather than named (SPEC-2026-08 §15.3).
- Tariff periods remain nested under the parent tariff rather than in a separate global table.
- Tariff periods are shown only as an active workflow for energy tariffs. Fixed-fee tariffs show a hint instead of a period list CTA.

### 7.5 Shared page references

These pages define the current management-page reference set.

#### `ParticipantsPage`

- File: `frontend/src/pages/ParticipantsPage.tsx`
- Route: `/participants`
- The scoped list key starts with `queryKeys.zev.participants(selectedZevId)`. The map uses `queryKeys.zev.buildingMapTiles()` and scope comes from `queryKeys.zev.list()`.
- Pattern: counted tabs, [search and empty lists](2026-03-metering-point-management.md#88-search-and-empty-lists),
  participant rows, badges, invitation and overflow actions.

#### `MeteringPointsPage`

- File: `frontend/src/pages/MeteringPointsPage.tsx`
- Route: `/metering/points` (`/metering-points` stays as alias)
- Query keys: `queryKeys.zev.participants(selectedZevId)`, `queryKeys.metering.points(selectedZevId)`, `queryKeys.metering.pointAssignments({ zev_id: selectedZevId })` and `queryKeys.metering.qualityStatus(...)`.
- Pattern: `ScopeGuard` mounts the query-owning view. `PageState` handles initial
  loading and errors. Cached list failures show a warning. The toolbar filters
  a table of meters with inline readings. A single earlier assignment stays
  inline. Two or more use a searchable detail pane. See [search and empty lists](2026-03-metering-point-management.md#88-search-and-empty-lists).

#### `InvoicesPage`

- File: `frontend/src/pages/InvoicesPage.tsx`
- Route: `/billing/invoices` (`/invoices` stays as alias)
- Query key: `['invoices', 'period-overview', selectedZevId, period.period_start, period.period_end]`
- Pattern: compact period navigation and whole-period batch actions, followed
  by search, counted workflow filters and four-column rows. Narrow containers
  use cards. Row actions are outlined; billing overflow triggers opt into
  icon-only presentation. Shared billing behavior, URL reconciliation, async
  lifetime and read-only contracts are defined in
  [Invoice lifecycle §Frontend](2026-03-invoice-lifecycle-and-communication.md#frontend).

#### `OverviewPage`

- File: `frontend/src/pages/OverviewPage.tsx`
- Route: `/` for `admin` and `zev_owner` (role-dispatched by `HomePage`)
- Query keys: readiness, readiness list, and attention
- Pattern: setup guidance followed by period cards with primary actions and
  invoice alerts. Running periods are informational (`ended: false`). Native
  disclosures show [period details](2026-03-invoice-lifecycle-and-communication.md#94-manager-overview-and-billing-email-delivery)
  without repeating actions from the summary. A separate, initially collapsed
  **Checked and complete** disclosure holds the compact vertical OK/done checklist.
  Completed history uses exact-date rows with explicit
  **Open invoices** buttons, without repeated completed labels.

#### `BillingEmailsPage`

- File: `frontend/src/pages/BillingEmailsPage.tsx`
- Route: `/billing/emails`
- Query key: `queryKeys.invoices.list(selectedZevId, filters)` with
  `{ status: 'approved,sent,paid' }` or `{ invoice_id }` for one invoice.
- **View history** opens delivery attempts and offers **Retry** under the
  [invoice retry rules](2026-03-invoice-lifecycle-and-communication.md#73-email-retry).
  Hide the status select on an empty list and offer **Show all** for no
  matches. For a single invoice show **Clear invoice filter** instead of
  the select, even if the invoice is unavailable.

#### `ImportsPage`

- File: `frontend/src/pages/ImportsPage.tsx`
- Route: `/metering/imports` (`/imports` stays as alias)
- Query key: `queryKeys.metering.importLogs()`; history is filtered by selected community.
- Pattern: header-free `ImportsContent` is mounted in the Metering hub beneath its scope guard; the standalone `ImportsPage` wrapper adds `PageHeader`. The body owns the import wizard, protocol and deletion dialogs. `ImportHistoryTable` groups filters and writer actions in a `Toolbar` above the `DataTable`. The empty state replaces the toolbar and offers only **New Import** to a writer.

### 7.6 I18n rules

- All visible user-facing copy in management pages must come from `react-i18next` locale files in `frontend/src/i18n/locales`.
- Strings must not include presentational prefixes or suffixes that belong to icons or layout.
- New sections, badges, empty states, and filter labels must be translated in all active locales: `en`, `de`, `fr`, `it`.
- Count-bearing strings use i18next `_one`/`_other` suffix keys (e.g. `previewFound_one`, `previewFound_other`) rather than pseudo-plurals like `(s)`.
- Frozen terms (`ZEV`, `vZEV`, `SDAT-CH`, `CSV / Excel`, format specifiers, unit symbols) are never translated. Each locale file documents them in a header comment block.
- `frontend/src/@types/i18next.d.ts` sets `CustomTypeOptions.defaultNS` for future compile-time key checking. Strict `resources` typing is deferred until computed-key patterns are migrated.
- `frontend/tests/locale-parity.test.ts` enforces exact leaf-key structure across all four locales, rejects empty/whitespace-only values, verifies interpolation placeholder names match, and asserts every leaf is a string.
- The dead-key guard includes source, tests, screenshot specs and dynamic key prefixes. Consolidate into `common.*` only when meaning, grammar and interpolation match in all locales; identical values alone are informational. Invoice PDF controls share `common.openPdf`; missing-meter day counts use translated plural keys.

### 7.7 Responsive rules

- Summary stats must wrap rather than overflow.
- Card headers wrap on narrow screens; table action groups stay together within
  the horizontally scrolling table.
- Multi-column detail grids must collapse cleanly to a single column where necessary.
- Apply the same icon-label rule on mobile as on desktop (UI patterns §10.3
  rule 5): obvious icons need no visible label; ambiguous actions keep theirs.
  Do not remove a necessary label merely to fit a narrow screen.

## 8. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| New pages revert to dense equal-weight row buttons | Medium | Reuse `ActionMenu`, compact buttons, and this spec’s action hierarchy |
| Tabs are overused for simple category groupings | Medium | Default to sections unless categories are truly mutually exclusive working contexts |
| Locale files encode icons or punctuation | Low | Keep strings semantic only; render visuals in components |
| Shared styling drifts into page-local one-offs | Medium | Extend the `styles/` page-family files before inventing new local structures |
| Destructive actions ship without confirmation | High | Require `useConfirmDialog` + `ConfirmDialog` for delete/remove/clear workflows |

## 9. Test plan

### Frontend

- Browser CI runs mocked regressions against the production preview and
  source fixtures against Vite dev. Seeded tests run separately.
- Build and type checks: `npm run build`
- Lint: `npm run lint`
- `frontend/tests/data-table.test.ts`: zero/one-row headers, accessor sorting,
  action columns, primary-column ARIA state during multi-sort, retained sorting
  through filtering, pagination-independent controls, table sorting opt-out,
  focus when a sort button disappears and scroll position after a jump.
- `frontend/tests/table-pagination-footer.test.ts`: hidden on a single page,
  two-page indicator, live range, disabled ends, arrow navigation, direct
  jumps, focus after **Go**, validation on commit and Escape/blur cancellation.
- `frontend/tests/table-sorting.test.ts`: numeric/locale/natural-name sorting,
  indicators, missing values, source-order restoration, live lookups and filtered focus.
  `responsive-table-head.test.ts` covers the card selector, CSS mode changes,
  keyboard focus, filtering and resetting the shared order.
  Dashboard, invoice-row and participant-document tests cover the actual columns;
  `screenshots/table-sorting.spec.ts` exercises dashboard, invoice, document and
  numeric tariff sorting, plus metering-point URL sorting within the first building
  at 1440px and 400px, including console errors and page overflow.
- `frontend/tests/form-control-widths.test.ts` checks native sizing and Mantine exclusions.
- Browser checks cover read-only checkbox alignment (`page-anatomy.spec.ts`),
  row selection and select-all (`metering-points.spec.ts`), and tariff import
  targets (`import-language.spec.ts`).
- `frontend/screenshots/field-geometry.spec.ts` checks native and Mantine field
  geometry, neutral borders, label and helper spacing, checkbox sizing, VAT and
  modal fields, calendar and autocomplete interactions, and 400px layouts in
  English and German. It needs a seeded development stack.
- Browser CI runs `field-states.spec.ts` against Vite with a mocked API.
  The `fixtures/field-states.tsx` fixture mounts real native and Mantine controls
  to check keyboard focus, validation and disabled states, icon spacing,
  multiline sizing and field dimensions while saving.
- Locale parity: `npx vitest run tests/locale-parity.test.ts` — en/de/fr/it key-structure equality, no empty values, all leaves are strings, interpolation placeholders match
- Dead i18n keys: `npx vitest run tests/dead-i18n-keys.test.ts` — every locale leaf is still referenced by source or tests
- Retired scope copy: `npx vitest run tests/retired-scope-copy.test.ts` — prevents retired selection advice from returning.
- Page primitives: `npx vitest run tests/page-primitives.test.ts` — notice roles, loading/error precedence and fallback text, initial/cached scope failures and retry, toolbar clusters, and toggle markup.
- Browser behavior: `frontend/screenshots/page-anatomy.spec.ts` covers page states, scope transitions, retained drafts, keyboard filtering and narrow layouts. Fixtures validate scoped requests; removal scenarios explicitly allow old-scope requests during reconciliation, then require the remaining scope. `page-layout.spec.ts` checks long German headers and narrow tile containers. Captures support manual review.
- Shared pieces (UI patterns phase 2): `frontend/tests/form-modal.test.ts` (size classes, the dirty guard on X, Escape, scrim and footer Cancel, keep/discard, undone change, explicit `dirty`, `beforeunload`, router blocker), `tariff-draft-guard.test.ts` (the router-free and router halves of `useDraftGuard`), `disclosure.test.ts` and `app-tabs.test.ts` (class mapping, keyboard, refs, scrolling and observer cleanup); browser: `screenshots/app-shell.spec.ts` covers tab scrolling, template rows, bell placement and backdrop gutters. `screenshots/dialog-modality.spec.ts` asserts the guard over Mantine select and calendar controls.
- Meter drafts: `frontend/tests/metering-draft-scope.test.ts` — dialog retention/reset, original-community cache invalidation after remount or navigation, and suppression after account/session cache resets.
- `frontend/tests/billing-email-history.test.ts` covers scope changes, stale responses, invoice filters, empty states and delayed retries.
- Dialogs and paired charts: unit tests cover ownership and focus; browser tests cover inertness, popups, operation feedback, and chart sizing (`confirm-dialog`, `modal-stack`, `form-modal`, `typed-confirmation`, `dialog-behavior`, `dialog-modality`, `confirmation-operations`, `balance-chart-layout`).
- Write lifetime: `frontend/tests/write-scope.test.ts` covers stable identity, StrictMode replay, account/community/capability changes and return transitions, unmount and explicit all-community writes. Consumer tests retain coverage for dialog resets and delayed completions; `imports-wizard.test.ts` also rejects queued upload/single-delete/bulk-delete dispatch after scope replacement.
- Shared behavior: `billing-period-params.test.ts` covers calendar validation, canonical/legacy precedence, page defaults/minima, readiness, scope/interval reconciliation (including `align`: a carried-over range becomes the new community's whole period, a deep link within one community stays, a rejected link is replaced by the period shown), reload/back navigation, query/hash preservation and history policy. `invoice-presentation.test.ts` covers PDF states, missing-invoice rows, delivery annotation precedence, read-only rows, return context, cached failures and admin sorting/filtering/pagination. `screenshots/shared-page-behavior.spec.ts` checks period deep links, reload/back navigation, delayed interval data, routed tabs, Participants/Tariffs scope loading/failure/empty and cached-refresh states, console errors and desktop/400px layouts through the real app.
- Invoice states: `frontend/tests/invoices-page.test.ts` — standalone titles during scope loading/error/empty states, embedded heading ownership, and a skeleton before initial period/query resolution.
- Invoice presentation coverage:

  | Test | Contract |
  |---|---|
  | `invoice-row-filters.test.ts` | Shared issues, progress, local work, searchable fields and filter populations |
  | `invoice-batch-bar.test.ts`, `invoices-page-filters.test.ts` | Search and filter resets, focus, allowed recommendations and whole-period requests |
  | `invoice-row-layout.test.ts`, `invoice-actions-hook.test.ts` | Billing identity, navigation, menu and workflow actions; stale acceptance after period, community, account, write-access and A→B→A changes in one hook instance; queued-generation locking and Send all delivery polling |
  | `invoice-actions-offline.test.ts` | Offline batch dispatch, pending row locks, approval feedback and cache refreshes, viewer ZIP downloads across period and session changes |
  | `invoice-email-lock.test.ts` | Real mutations with held-open requests: row and batch sends lock each other; a row send is followed through the overview, announced once, and dropped on a period change |
  | `billing-period-params.test.ts`, `billing-period-alignment.test.ts` | URL rejection, historical ranges and interval reconciliation |
  | `period-selector-compact.test.ts` | Named periods, accessible chevrons and exact dates |
  | `screenshots/billing-email-history.spec.ts` | Focus, navigation, retry completion and read-only access with a mocked API in CI |
  | `screenshots/billing-presentation.spec.ts` | Four-language desktop/400px geometry, permissions, batch approval during search, Issues filtering during a PDF retry, long identities with every issue, queued lifetimes, polling and the unfinished-work deadline notice (test-driven fake timers). |

- Route accessibility: `npx vitest run tests/route-accessibility.test.ts` — skip link first and focusing `main` without a location change, one `main` without the top bar, no focus move on first render, query edits or a loading redirect, focus to the new `h1` after sidebar/in-page navigation, a first navigation that replaces history, Back and alias redirects, and retained focus on routed hub tabs, page-placed focus and open dialogs.
- Document titles: `npx vitest run tests/document-title.test.ts` — page and scope format from the English templates, the scope note kept out of the title, no reset between pages. `tests/page-anatomy.test.ts` requires every routed page outside the embedded bodies and the `HomePage` dispatcher to render `PageHeader` or call `useDocumentTitle`.
- Defaults and navigation accessibility in the browser: `frontend/screenshots/defaults-accessibility.spec.ts` — skip link as the first tab stop (also from an open 400px drawer), focus and browser title after sidebar, lazy-page and Back navigation, routed Billing tabs keeping focus, 400px drawer navigation and focus return on Escape, the metering default (viewer total; participant with one, several or no meters) and the selected-community eyebrow for a multi-membership participant; the lazy-page case holds the page module until released. The shared fixture's `meterCount` sets metering points per community.
- Raw readings access: `npx vitest run tests/raw-metering-table-access.test.ts` — without assignment access the table neither requests nor uses (cached) assignments, so no holder-dependent zero-consumption flag appears.
- Retired CSS classes: `npx vitest run tests/retired-css-classes.test.ts` — classes with no rule must not survive in markup
- Manual verification on the reference pages:
  - page header and description are present
  - top-level create/import/export actions use icon + label buttons
  - destructive actions require confirmation
  - translated labels do not render duplicated `+` signs or icon text artifacts
  - mobile-width layouts keep table action groups on one line within horizontal
    table scrolling; card actions and summary stats wrap without overflow

### Acceptance criteria

- [x] Management pages use a documented default shell: header, summary/actions, filters when needed, main content, modals.
- [ ] New and changed actions follow UI patterns §10.3 rules 5 and 7; migration
  of remaining icon-and-label controls is tracked in its phase 9.
- [x] The tariff page uses category sections instead of tabs for the four tariff categories.
- [x] The tariff list is a rate card: a line per price band with when it applies, a bare price under a "Price (CHF)" header and its unit; badges beside the name mark only problems.
- [x] New page work can reference this spec to choose between sections, tabs, tables, and cards without inventing a new pattern.
- [x] Shared management-page shells keep one `PageHeader` title across data and scope states; embedded views inherit the host title. Authentication gates and route suspense are outside this contract.
- [x] Migrated state UI reuses `PageSkeleton`, `Notice`, `EmptyState`, and the `ScopeGuard` contract.
- [x] Migrated context/action rows reuse `Toolbar`; tile rows combine the base `.stat-grid` with any modifier.
- [x] Interactive tiles are keyboard-reachable and expose `aria-pressed`.
