# Reference Spec: UI patterns and component catalog

- Spec ID: SPEC-2026-10-ui-patterns
- Status: Accepted
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-10-15
- Updated: 2026-12-24
- Target Release: Ongoing reference; tariff pilot first, then the phases in §11
- Related Issues: n/a
- Related ADRs: [0040](../adr/0040-overlay-and-disclosure-pattern-rules.md), [0032](../adr/0032-one-visual-language-for-screen-and-documents.md)
- Related specs: [tariff split view (pilot)](2026-10-tariff-split-view.md), [audience-specific invoice labels](2026-10-audience-specific-invoice-labels.md)
- Impacted Areas: frontend, docs

---

This document is the accepted reference for UI patterns and usability rules.
Acceptance establishes the design contract; it does not mean every existing
screen already complies. The usability rules in §10.3 apply to new and changed
UI. The [phase 9 audit](2026-12-usability-audit.md) records the existing
screens reviewed, applicable rules, exceptions and outstanding checks. The rules
supersede conflicting general guidance in the management-page reference spec.
Baseline specs and the user guide continue to describe shipped behaviour until
the relevant implementation changes land.

Phase 1 (the tariff pilot) is
implemented (see [tariff split view](2026-10-tariff-split-view.md) §11 for the
values it recorded). Phase 2 (the shared `FormModal` `size` and dirty guard,
`Disclosure`, `AppTabs`) is implemented and described in
[SPEC-2026-04](2026-04-frontend-management-page-design.md); the `DetailPane`
extraction landed with its second consumer in phase 3. Phase 3 (the audit-log pane, the metering-gaps dialog, the `Drawer` import ban) is
implemented and described in
[SPEC-2026-05](2026-05-audit-log-and-operational-traceability.md) and
[SPEC-2026-03 metering](2026-03-metering-import-and-quality.md). Until a later rollout phase
(§11) lands, the baseline specs and the user guide stay authoritative for the
screens that phase covers.

## 1. Problem and outcome

The primary audience is an occasional, non-technical community manager. The
goal is a UI that is **consistent, intuitive, clean and free of unnecessary
information**: understandable tasks, a useful overview, and reliable return
navigation. Consistency is a goal in itself. Someone who has learned how
opening and editing a record works on one list should find it works the same
on every list, and a contributor adding a page should have one default to
follow instead of re-deciding.

`2026-08-ui-redesign-pdf-style` §15 defines how the app *looks*;
`2026-04-frontend-management-page-design` defines the shared primitives and a
CRUD page's structure. Neither says which container to use for a given job, and
the code shows it.

### Current observations (2026-10-17)

| Observation | Evidence |
|---|---|
| Detail views cover the list they belong to | `TariffDetailDrawer` (`clamp(720px, 60vw, 1080px)`) and `AuditEventDrawer` (`min(100vw, 560px)`) are overlays on top of their list. The list stays clickable but no space is reserved for it. |
| Three drawers, three behaviours | The tariff and audit drawers share copy-pasted non-modal overrides (`trapFocus={false}`, `lockScroll={false}`, a hand-written shadow, a manual Escape handler). `MeteringGapsDrawer` uses Mantine's modal defaults. Headings, widths and header markup differ. |
| View and edit live in different places | A tariff is viewed in the drawer and edited in `TariffFormModal` / `TariffVersionModal` / `TariffPeriodFormModal`, which open on top of it. |
| Dialog widths have no scale | `FormModal` is used in 38 files. 24 call sites set `maxWidth` to one of twelve values (480 ×2, 520, 560 ×2, 600, 620, 640 ×7, 720, 760 ×2, 900, 960 ×3, 1000 ×2, 1080px); the rest take the 600px default. |
| Unsaved input is rarely guarded | Only `ZevSettingsPage` guards it (`useBlocker`, `zevUnsavedGuard`). Tariff and other dialogs close without asking. |
| Wizards sit in dialogs | `ZevListPage` creation (4 steps plus a done screen, 960px) and `ImportWizardModal` (1080px). |
| Three disclosure mechanisms | Native `<details>` (`BillingPeriodCard`, `BillingPeriodsPage`), hand-rolled `aria-expanded` buttons (`ZevEmailTemplateFields`, `RawMeteringTable`, `MeteringGapsDrawer`, `MeteringPointRow`, `TariffCategorySections`). |
| Information without a use | Counts and decoration that explain nothing (tariff, fee and version totals; a coloured "In Bearbeitung" on the overview). The participants "Kein Messpunkt" fix link is the model to follow. |
| Repeated library configuration | `Tabs` with the same `app-tabs` class mapping is configured in nine files; `Drawer` three times. (Both resolved: `AppTabs` in phase 2; the drawers in phase 3, with `no-restricted-imports` for `Drawer` and raw `Tabs`.) |
| Existing responsive tables are reusable | Participants and invoices share `.table-card.invoice-rows`, whose rules are container queries (`@container (max-width: 56rem)` and `28rem`, `frontend/src/styles/pages/invoice-rows.css`). A list narrowed by a pane can reuse them. |

These are inputs to the rules below. A difference is a defect when it makes a
task harder to understand or to repeat; the rollout (§11) removes them in a
planned order.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Container choice | Dialog, detail pane, page, disclosure, confirmation: defaults, exceptions, limits on stacking (§5, §6) |
| Shared components | What exists, what to reuse, what to extract once it has consumers (§4, §7) |
| Standards | Forms, actions, feedback, labels and counts (§8–§10) |
| Rollout | Committed phases with exit criteria (§11) |
| Checks | Review checklist, tests, TypeScript and lint rules (§12) |

### Out of scope

- Visual styling: palette, type, badge shapes, shadows, brand tokens (SPEC-2026-08 §15 stays authoritative).
- The tariff screen's own behaviour: [tariff split view](2026-10-tariff-split-view.md).
- Invoice and document labels: [audience-specific invoice labels](2026-10-audience-specific-invoice-labels.md).
- Backend behaviour, API shapes, billing calculations, permissions, data models.
- Wrapping every Mantine control, or a custom pattern-checking script (ADR 0040 decision 8).

Illustrative labels below must use translation keys in implementation.
Count-bearing messages use locale-aware pluralisation.

## 3. Actors, permissions, and ZEV scope

Existing role and ZEV access rules are unchanged. A read-only user sees the
same container with the write controls absent, not a disabled form. Important
issues stay visible even to a reader who cannot fix them; a fix is offered only
when authorised and available.

Account, community or capability changes clear unauthorised selections, detail
data and drafts. Keep the `useWriteScope` protections: an obsolete mutation
completion must not reopen detail, move focus, announce success or select data
in a replacement scope. Invalidate the originating community's queries as today.

## 4. Component catalogue

Contracts of existing components are in SPEC-2026-04 §4.1–§4.3; this table says
when to reach for each. **new** marks a component defined in §7.

### 4.1 Page structure

| Need | Use | Do not |
|---|---|---|
| Title, scope kicker, description, page actions | `PageHeader` | hand-written `<h1>` / `.page-header` |
| Loading, error, content | `PageState` + `PageSkeleton` | a "Loading…" text card |
| Community scope handling | `ScopeGuard` | re-implementing "no community" branches |
| Mutually exclusive document-like views | `AppTabs` (**new**, §7.4) | hand-rolled tab strips; tabs for filters |
| Counted, mutually exclusive list filters | `FilterTabs`; tabs wrap with no cap, and zero-count tabs are hidden (§10.1) | `AppTabs` |
| Period or interval | `PeriodSelector`, `YearPicker` | bare date inputs for billing periods |
| Period with view filters, or labelled filters without a toolbar | `.filter-bar` + `.filter-bar-fields` | ad hoc flex rows or grids |
| List toolbar: filter tabs, filters, page actions | `Toolbar` inside a `.page-toolbar` (no `.card`) above the list; compact controls in `.list-filters`, each with an accessible name; labelled fields directly in the toolbar | a page-specific filter row |
| KPI tiles | `StatCard` in `.stat-grid`, no totals added to fill space | custom tiles |
| Tabular records | `DataTable`, or the `.table-card.invoice-rows` row-table classes. Use [`ResponsiveTableSheet`](2026-04-frontend-management-page-design.md#72-information-architecture-rules) for sortable tables that become cards. | bare `<table>` without table classes |
| Filtered results | `FilterSummary` for the live count and reset, `NoMatches` for empty results with an optional shortcut to hidden matches | instructions that require retyping a query |
| Paging loaded or server-paged rows | `TablePaginationFooter` with caller-owned state | separate page controls with different shortcuts |
| Empty list | `EmptyState` with an authorised corrective action inside or alongside it | free text in a `.card` |

Rows need a named, keyboard-accessible activation control: a link for routed
navigation, a button for an in-place preview. Row click is an extra
convenience. Do not expose navigation as `role="button"`.

### 4.2 Containers and actions

| Need | Use |
|---|---|
| Grouped page content | `.card` / `.table-card` sheet |
| Named group of fields | `.form-section` + `.form-section-header` |
| Record shown or edited beside its list | **Detail pane** (**new**, §6.2) |
| Short self-contained task | `FormModal` with a `size` (§6.1, §7.1) |
| Confirmation, discard, destructive step | `ConfirmDialog` / `useConfirmDialog`. For typed confirmation pass `confirmation: { expected, label }`. The hook resets input on opening, checks a nonblank trimmed match on dispatch and passes the entered value to `onConfirm`. |
| Secondary content in a view | `Disclosure` (**new**) or row expansion (§6.3) |
| Row/page overflow actions | `ActionMenu` |
| Inline message about state | `Notice` |
| Transient result of an action | `useToast`; never the only record of a failure |
| Form footer | `FormModalFooter`, generalised for the pane (§7.6) |
| Fields | native or Mantine controls as themed by `mantineTheme.ts` |

Menus and pickers belong to their owning surface. Overlay z-indices come from
`lib/zLayers.ts` (`Z_MODAL` < `Z_POPOVER` < `Z_TOAST`); the in-flow pane needs
no overlay layer.

## 5. Decision rule: where does it open?

Take the first row that fits. These are defaults: use them unless there is a
reason, and when there is, say so in a code comment naming the rule.

| # | The user is… | Default container |
|---|---|---|
| 1 | Confirming, discarding or taking a destructive step | `ConfirmDialog` |
| 2 | Looking at or editing a record they opened from a list | **Detail pane**, viewing and editing in the same place |
| 3 | Doing a short, self-contained task, or creating a record that has no detail view | `FormModal` |
| 4 | Reading something short that belongs to a row | Row expansion |
| 5 | Reading secondary material most visits do not need | Disclosure |
| 6 | Working on something that outgrows a dialog (§6.4) | Routed page |

Rules that cut across the table:

- **A. One home per record.** Detail and form for the same record live in the
  same place. A record with a detail pane is created and edited in it; there is
  no separate edit dialog over a pane.
- **B. Only a confirmation opens over a pane or dialog.** Discard and destructive
  confirmations may. A sub-form is an inline section, not a second dialog.
  Popovers, menus and pickers inside a surface are fine. At most two layers.
- **C. No overlay drawers.** A detail that belongs to a list uses the pane. A
  detail with no list beside it (for example one opened from a chart) is a
  dialog or an inline section. The existing overlay drawers are retired in
  phase 3 (§11).
- **D. Size or steps alone do not make a page.** Several sections, several
  steps, a chart or a wide layout are reasons to *check* usability (§6.4), not
  to move to a page automatically.
- **E. A narrow screen shows one surface at a time.** Two panes that cannot both
  be useful become one: the detail replaces the list, with X and Back to return.
- **F. Create opens the same container as edit.** "New tariff" opens the pane
  with a blank form. The exception is a task that *creates* the record through
  steps of its own (what, how, consent, a secret shown once): connecting an
  energy source is a dialog, and the new record then opens in its pane.

A settings section can host its editor when viewing and editing the settings
are the section's main task. Use `FormModal` for short actions launched from
a section. The backup restore tab keeps job status and the restore plan together.

## 6. Interaction standards

### 6.1 Dialog (`FormModal`)

- Header `h2`, divider and close button as today. Footer: Cancel
  (`button-secondary`, `type="button"`) then the primary action
  (`type="submit"` of the dialog's native `<form onSubmit>`). Preserve Enter in
  multiline and composite controls.
- **Sizes.** A few named sizes, chosen for content, with a compact one
  preserved. Provisional values, confirmed by screenshots before they become a
  contract: `xs` 480px (one to three fields: record a payment, refund, correct an
  invoice), `sm` 600px (the current default, so default callers do not change),
  `md` 760px, `lg` 960px, `xl` 1080px (wide read-mostly content such as price
  history or import review). `ConfirmDialog` stays 400px. At widths above 768px, panels use
  90% width and at most 90dvh. At 768px and below the scrim leaves 1rem on
  each edge and panels can use the remaining area up to their size limit.
  Content must fit without horizontal overflow. Existing
  widths map to the nearest size in phase 4 (480/520 → `xs`; 560–640 → `sm`;
  720/760 → `md`; 900/960 → `lg`; 1000/1080 → `xl`); a width change is checked
  visually.
- **Dirty guard (universal).** X, Cancel, Escape, scrim click and in-app
  navigation ask **Discard changes?** when the form has unsaved changes, and
  close immediately when it has none or is read-only. Browser reload or tab
  close uses `beforeunload`. The guard is implemented once in `FormModal` (a
  `dirty` signal from the form) and reused by the pane, not written per form.
  A page can share one router blocker across panes and dialogs, with or without a page draft.
  The most recently registered form that blocks the navigation handles the
  prompt. Opening and closing a clean dialog leaves an edited pane protected.
  Explicit discard resets the draft; reopening starts from saved data. A reload
  warning does not imply recovery after reload.
  A page-owned navigation that saves or preserves the draft can share a
  `navigationBypassRef` with `FormModal` and use `allowNavigation` for that
  update; other departures retain the guard.
  Read-only dialogs pass `dirty={false}` and register no router blocker, so a
  stacked read-only dialog cannot mask its parent's unsaved draft.
  The new push token screen sets `dirty` and supplies `discardPrompt` with
  its own title, message and button labels. The guard still includes any
  warning about unsaved page edits.
  The explicit **Done** action closes the result directly.
- Focus, stacking, inertness and restoration: SPEC-2026-04 §4.1
  ([dialog behavior](2026-04-frontend-management-page-design.md#dialog-behavior)),
  owned by `useDialogBehavior.ts` / `dialogInertness.ts`. Escape closes the
  topmost picker or confirmation before its parent.

### 6.2 Detail pane

The pane is the one pattern for a record opened from a list. The tariff screen
is its first implementation and defines its details
([tariff split view](2026-10-tariff-split-view.md)); the contract below is what
every adopter shares.

- **In flow, not an overlay.** On a wide screen the pane sits beside the list and
  reserves its space: no dimming scrim, no scroll lock, no focus trap, and it
  never covers or cuts off the list. List and pane scroll independently; the
  pane's heading and X stay easy to reach.
- **Narrow screens** (phones, or whenever two usable panes do not fit): the
  selected detail takes the content area and the list is hidden from the
  accessibility tree and tab sequence until shown again. X and browser Back
  return to the list with its filters, ordering and scroll intact. It is the
  same screen and the same detail body, not a new route. Exact widths and the
  breakpoint are pilot outputs.
- **Viewing is the default.** Edit replaces the body with prefilled fields in the
  same pane; the title and selected record stay recognisable. Save returns to
  viewing the saved result; Cancel returns to the original context. Read-only
  users have no editing mode.
- **Semantics.** A region labelled by its `h2` title, without `aria-modal`.
  An optional muted facts line; no default status or count badge. Focus moves
  to the title on an intentional open, to the first editable field on entering
  edit mode, and back to the invoking control on close or Cancel (or to the
  list heading if that control is gone).
- **Dirty guard.** Before closing, navigating (including Back), or selecting
  another record while the form is dirty, ask to discard. Choosing to stay keeps
  both the draft and the selection. Scope or access changes clear drafts and
  selections immediately (§3).
- **A confirmation** makes the pane, the list and their unrelated popovers inert
  through the existing modal manager; the pane never sets those attributes itself.
- **Exit animation.** If content is retained through a closing animation, retain
  it only through that exit, clear it on scope or access change, and ignore a
  stale exit callback after reopening. Do not add an animation just for this.
- **Deep links.** The selection lives in the URL where one exists today.
  Opening from the list adds one history step; switching record or version in
  the open pane replaces it; viewing/editing mode adds none.

**Metering Points** shows one ended assignment in the row and opens the pane
for two or more ([rules](2026-03-metering-point-management.md#frontend)).

### 6.3 Disclosure

| Shape | Use | Implementation |
|---|---|---|
| Section disclosure | Substantial secondary content in a sheet or form: history, technical detail, a field reference; short content that fits stays visible (§10.3 rule 3) | `Disclosure` (native `details/summary`), usually closed |
| Row expansion | Supplementary information best read beneath its row (such as a substantial assignment history); not short content that fits inline (§10.3 rule 3) | A named button with `aria-expanded` and `aria-controls`; independent state per row (`ParticipantCardsSection` is the reference) |
| Show more | A deliberately shortened list | A `button-ghost` toggle that says what it reveals, with a count only if useful |

Actions alone do not force a row expansion into a pane: assignment rows already
carry several. Choose a **tab** when the content replaces the working view;
choose a **disclosure** when it supplements it.

### 6.4 Pages and longer workflows

A task becomes a page when it needs its own navigation or a URL worth sharing,
needs substantial recovery (a draft, a file, a running job), or genuinely needs
more room than a dialog at `lg` gives. Use the management-page shell
(SPEC-2026-04 §7.1); long forms group fields in `.form-section`s with a
reachable save action.

Several steps do **not** make a page by themselves. A short two-part flow can
stay a dialog. A step in the URL is not recovery: it retains no `File`, preview,
entered values or upload/import job. If a flow needs recovery, specify what
survives close, Back, reload and a later visit, and decide the storage; do not
persist every form by default.

**Phase 5 outcome: both wizards stay dialogs.** `ZevListPage` creation and
`ImportWizardModal` were checked against each criterion; neither meets one.

| Flow | Own URL | Recovery | Room | Outcome |
|---|---|---|---|---|
| ZEV creation (`ZevListPage`, 4 steps plus a done screen, `lg`) | No route and no inbound link; it is admin-only and opens from a button or the empty state. A step URL would not hold the entered values. | None needed. State is local to the page and nothing exists on the server until the final submit, a single request. The dirty guard covers the typed draft. The done screen's one-time owner credentials are shown once by design and are not persisted. | `lg` fits. Steps 1 and 2 are label/input grids; step 3 stacks metering-point cards that scroll inside the dialog. | Dialog, `lg` |
| Import wizard (`ImportWizardModal`, `xl`) | Opens from the `/metering/imports` tab, which has its URL. Nothing links to "start an import". | None needed. The `File`s, previews and detected settings are re-derived by picking the files again. The import is one upload request, not a background job (the Celery tasks in `metering/tasks.py` cover supplementary, live and forecast sources). Finished imports are in the history list. | `xl` is the size §6.1 reserves for import review. The preview table (6 columns, 7 for standard files) scrolls in its own box. | Dialog, `xl` |

Reopen the decision when a caller needs to deep-link into "start an import", or
when a flow gains state that outlives one request (a queued import job, a
retained file). That case needs the recovery specification this section asks
for, and a page only if the storage or the URL calls for one.

## 7. Shared components

Extract a component when repeated behaviour or configuration has real
consumers and a concrete maintenance payoff. Keep intermediate builds valid.

### 7.1 `FormModal` `size`

A `size` prop replaces `maxWidth` (values in §6.1). Phase 2 shipped it with `maxWidth` kept as a deprecated override; phase 4 mapped the last caller and removed `maxWidth` from the type, so the old API is a compile error.

### 7.2 Detail pane

Start in the tariff feature code (`TariffDetailDrawer` becomes the pane) and the
existing responsive row styles. Extract a shared `DetailPane` layout, focus and
dismissal behaviour when the second consumer (the audit log) adopts it.
Consolidate the existing overlay drawers by assessing each one's modal
semantics, focus, Escape ownership and retained data; do not silently change
metering gaps' current modal interaction.

**Shipped (phase 3).** `components/DetailPane.tsx` is the pane's chrome (a
region named by its title, the close button, Escape while focus is inside, no
`aria-modal`, trap or inertness; `tone="brand"` gives its header the brand's dark
green, as the tariff pane has it) and `styles/components/detail-pane.css` holds
`.detail-split` (the list and pane grid, `data-layout` wide/narrow and
`data-pane` open/closed) and `.detail-pane*`. The tariff pane, the audit
event pane (`AuditEventPane`), energy source pane (`SourcePane`, below) and
earlier assignments pane (`MeteringAssignmentHistory`) all use them. Each page measures its own split
with `useMinWidth` and chooses its breakpoint (tariffs 62rem, the audit log
72rem, because its table needs more room, assignment history 58rem). Focus placement, return and scroll
restoration stay in each page, since what to return to differs; extract them if
a third consumer repeats them. The audit log drops its ZEV, category and action
columns while the pane is open beside it. **Energy source pane.** On `/me/metering-points` the metering point cards are the
list and a source opens beside them in `SourcePane` (the body of the former
dialog, `SourceDetails`). It is the third adopter, and the first whose list is
cards. The selection is `?source=<id>` (one history step in, replaced when
switching, X takes it back); the pane sits beside the cards from 60rem of content
and replaces them below; focus goes to the title and back to the control that
opened it; the open card and button are marked; a typed and unsaved key is a
draft the guard asks about. Focus, history and scroll handling is now repeated
in three pages, now one hook for the sources (`useSourcePane`). The managers' dialogs
The managers' **Energy data** tab of the ZEV settings is the fourth adopter (a list of
sources with the same pane; `useSourcePane` is the extracted hook): the community's
sources moved there from the metering-point list, which no longer carries energy data.
Assignment history keeps its own `useAssignmentHistory`: a removal can close the pane, and focus
then goes to the assignment that is left in the row. Sharing the remaining URL and scroll handling
with `useSourcePane` is open.

The metering-gaps drawer became a
`FormModal` (`MeteringGapsModal`, size `xs`): it opens from a table row with no
list of its own beside it, a dialog keeps the modal interaction the drawer had
(focus trap, Escape, focus return), and an inline section would have pushed
the table down on a page whose point is the table.

### 7.3 `Disclosure`

A small component over native `details/summary` with one `.disclosure` style,
when the repeated styling pays for it. Existing `.overview-period-details` /
`.overview-period-history` become modifiers or go. Show-more and row-expansion
buttons share one `.disclosure-toggle` style.

### 7.4 `AppTabs`

`AppTabs` applies the shared classes to Mantine `Tabs`, wraps `List` and
re-exports `Tab` and `Panel`. Preserve props, refs and keyboard behaviour.
Merge caller classes with the shared ones. All panels share one root.

- Keep one horizontally scrolling row with a thin scrollbar below the underline.
  Selection must preserve label widths. The [templates hub](2026-03-admin-governance-and-settings.md)
  has two labelled lists that wrap independently.
- On mount, selection, tab insertion or removal, or row or label resize, reveal
  a clipped active tab by scrolling only its row to the nearest edge. Preserve
  manual scrolling and the page’s vertical position.
- Draw the keyboard focus outline inside the tab to avoid clipping.

Under `forced-colors: active` the
current tab is underlined (a colour alone must not mark it) and an inactive tab's transparent
border is set to `Canvas` so it does not turn into a bar. A tab that holds unsaved edits may
carry `.app-tabs-dot` with a visually hidden text (§8.4).

### 7.5 What stays direct

`ActionMenu`, `PeriodSelector`, `CommunitySwitcher` and `PageSkeleton` own their
library use. Themed form controls (`TextInput`, `Autocomplete`,
`DatePickerInput`, `Switch`, `Chip`) stay importable from Mantine in pages:
`mantineTheme.ts` already makes them consistent. Add a wrapper for a control
only if two screens begin to configure it differently.

### 7.6 Footer

`FormModalFooter` becomes the Cancel/Save footer for the pane as well. Generalise
its name and API only as the pane needs (the pane owns placement and sticky
positioning); do not rename every dialog caller as a prerequisite, and do not add
a general container-detection API.

## 8. Forms

### 8.1 Layout

Use `.form-grid`, `.grid-span-full` and `.form-section`. Short forms are one
column; larger layouts use two when they fit. No nested cards around field
groups. Label above the control, helper below it, error below that; required
fields use the shared marker. Never solve a layout problem with a per-field
`size` (SPEC-2026-04 §4.2).

Place a field that influences another field before it in reading and keyboard
order: above it, or to its left in a multi-column layout (§10.3 rule 2).
Keep that dependency order when the layout collapses to one column.

### 8.2 Validation, saving and drafts

- Validate on submit first; after that, update affected errors as the user
  corrects them. Do not show errors during first entry into a field. Native
  constraints and server validation still apply.
- Show field errors by the field, and map server field errors there. A
  non-field failure is a persistent `Notice` inside the form; a toast alone is
  not enough. A failed save keeps values, focuses the first invalid field, and
  keeps a general error readable when no field is invalid.
- While saving: visible progress, no duplicate submission, further edits
  temporarily prevented with values still readable, the form marked busy. On
  success the pane returns to viewing the result (or a dialog closes); on
  failure the form, values and error stay for retry.
- Closing a form does not cancel a request already sent. If dismissal is offered
  during a pending save, say the save may still complete, and apply its
  completion only to the originating scope and the current editing instance.
- Short forms need a discard guard, not persistent drafts (§6.1).

### 8.3 Actions

Cancel is `type="button"`, then the primary `type="submit"`. Use task-oriented
labels (Save changes, Create tariff, Schedule price change). Destructive
operations stay out of the footer and use `ConfirmDialog`.

### 8.4 A hub with one shared draft

When several tabs of a hub edit one record through one draft and one save (the ZEV settings:
General, Billing, Documents), the user must be able to tell where the unsaved edits are and
what is saved at once (#1222):

- A tab that holds unsaved fields carries a dot (`.app-tabs-dot`, with visually hidden text for
  screen readers); tabs that save by their own actions (People, Energy) and tabs without a form
  (Audit, Export) never do.
- The save bar names the tabs ("Unsaved changes in General, Billing & payment"), on every tab,
  so it is understood on a tab that does not hold the edits.
- The bar's actions are short, task-named labels (*Save*, *Discard*), so that the bar is two
  rows at most on a phone.
- Leaving the hub or switching the community asks with the standard discard dialog
  (`common.unsavedChanges.*`: *Discard changes?*, *Keep editing* / *Discard*, danger style).
- A tab's name is the hub's own navigation: its sheet does not repeat it as a heading, and the
  browser tab title names it ("Billing & payment · Settings · Community – openZEV"). Captions
  (`.form-section-header`) are for named groups of fields inside a sheet.

### 8.5 Read-only forms

A role that may not change a form reads it. The fields stay as fields but flat and legible
(`.zev-general-settings-fields`, `.zev-email-field`: sunken background, full-contrast text, no
opacity, default cursor) — the same for native and Mantine controls — not greyed out. Write
controls that have no use are absent, not disabled (§9). Where a screen can show a value as
plain text instead of a field, it should.

## 9. Actions

SPEC-2026-04 §7.3 stays the reference: primary, secondary, overflow, destructive.

- One clear primary action per header, toolbar or task context.
- Frequent row actions use the compact outlined treatment (`button-outline
  button-compact`). For secondary actions and destructive controls, follow
  [the management-page action rules](2026-04-frontend-management-page-design.md#73-action-hierarchy).
- The `button` base class plus one variant is required on every visible action
  (`button-primary`, `-secondary`, `-outline`, `-ghost`, `-danger`; `-compact`
  in rows). The two stray forms (`button danger`, `button button-primary
  button-outline`) are errors. Component-owned controls (tab, menu item,
  switch) are not reformatted into action buttons.
- Use icon-only controls for self-explanatory actions, including on mobile;
  task-specific or ambiguous actions keep visible labels (§10.3 rule 5).
  Omit controls that cannot have an effect. An action that is temporarily
  unavailable but useful to discover may remain disabled with an explanation
  near the control; a tooltip may supplement but is never the only route
  (§10.3 rule 8). In an `ActionMenu` that explanation is the item's `hint`,
  shown under its label; the item stays reachable by keyboard and is announced
  as unavailable (the participant row's *Send onboarding link* without an
  email address).

**Shipped (phase 7).** The invoice access-link revoke button and the
confirm dialog's dangerous confirm use `button button-danger`; the metering-point
"assign" row action is `button button-outline button-compact`; the 17 bare
`className="button"` actions (sign-in and onboarding forms, template save, the
back links) carry `button-primary`; the data-review "show all" toggle gained the
missing `button` base class (`button button-secondary button-compact`), and the
PDF template preview toggle names both states (`button-primary` active,
`button-secondary` otherwise). The `.button.danger` and `.danger` rules are gone
from `button.css` and `row-actions.css`, and `tests/retired-css-classes.test.ts`
fails on a reintroduced `button danger`, `button-primary button-outline` or bare
`button`. Static `style={{}}` presentation that an existing class covers moved to
the class: `m-0`, `mt-0`, `mt-05`, `mt-1`, `mb-1`, `mb-15` (utilities),
`grid-span-full`, and `actions-row` / `actions-row-wrap` for the flex-centred
rows. What remains inline is either dynamic (a computed width, colour or
position) or has no class yet (`display: block`, `textAlign`, the table cell
padding, one-off font sizes); those stay until a class earns its place.

### Manage surfaces

A pane or dialog whose body is the status of one connection or record, followed by
what its owner can do to it (an energy source is the example), has this shape:

- A header that names the record and one facts line (the tariff pane's shape), then
  status and facts as short blocks, one per thing it provides; a problem as
  `IssueText` or a banner, never a row of state pills, and nothing at all for what
  works. Substantial technical details (ids, token prefixes, endpoints) are
  secondary material in one closed `Disclosure`; short facts that fit stay
  visible (§10.3 rule 3).
- **Actions:** a visible button for the action that keeps the connection working
  (sync or reconnect) when available. Other actions use a labelled button when
  there is one, or an ellipsis menu with connection, data and end sections. Ending it (disconnect,
  delete data, remove) is the last section, the destructive items marked `danger`;
  every one of them confirms through `ConfirmDialog`. A foldable is for reading,
  never a place for buttons. A choice that depends on the state is absent from the
  menu, not disabled; while impersonating the menu says why it is disabled.
- No footer of Cancel and Save: nothing here is a form. A sub-form (a new key) is an
  inline section with its own Save then Cancel, and counts as a draft for the
  dirty guard.

## 10. Feedback, labels and states

### 10.1 Usefulness before decoration

A label or count earns its place by helping its audience understand, compare or
act. Being in the data model is not enough.

| Information | Treatment |
|---|---|
| Counts | Omit by default. Show them for a concrete task, such as a filtered population or affected records; not as tariff, fee, band or version totals. |
| Classification (participant roles, meter type) | A quiet neutral `.badge-tag`, or plain metadata text. |
| Ordinary dates and validity | Plain, readable text; history visibly muted but readable. |
| A useful workflow distinction | A precise neutral label, not repeating a state the section heading already gives. |
| Generic normal state | No decoration (a coloured "In Bearbeitung" that tells nothing). |
| Connection or freshness state (a source is live, synced, current) | Text, never a pill. A working source says nothing; one that has gone quiet or failed is a concrete problem (`IssueText`, with its fix where the user may act); "no data yet" is muted text. A capability the source provides is a `.badge-tag` or plain text, and a problem is named next to the capability it concerns, once. |
| A concrete problem | Short warning or error text with a link to its fix when one exists and the user may use it. |
| Success | A transient confirmation; do not mark every healthy record green. |

The participants **Kein Messpunkt** treatment is the reference for a problem:
red issue text, a real link for authorised users, no filled capsule; a read-only
user sees the same text without a click affordance. Routine state does not earn
colour, colour never carries meaning alone, and neutral tags stay valid. This is
usage guidance. Shared badge and notice treatments are defined in SPEC-2026-08 §15;
`.badge-quiet` changes emphasis while the warning/danger class keeps its meaning.

**Shipped (phase 6).** `components/IssueText` is the shared form of the
reference treatment: coloured text with a warning icon and no capsule. It is
a link (`to`), a button (`onClick`) or plain text when the user may not act.
Interactive forms underline the label at rest and keep their visible keyboard
focus ring; static labels stay undecorated. Warning and error colours remain
stable on hover and focus. The sweep applied §10.1 to
the Overview period cards (no status pills; warning colours follow the
[invoice lifecycle severity rules](2026-03-invoice-lifecycle-and-communication.md#94-manager-overview-and-billing-email-delivery);
routine and resolved steps stay neutral; warning links stay underlined;
the running period and the caught-up card carry no badge; the
completed-periods disclosure carries no count), the metering-point list ("No
current assignment" opens the assignment dialog for writers; data-quality
issues link to the quality view; a healthy point is not green), the tariff list
and pane (gaps, uncovered hours, failed price fetch; no version count on the
history disclosure), invoices (no green "PDF ready", a failed or missing PDF as
text, only a failed or running email send marked, the data-review badge
repeating the notice removed), the ZEV list IBAN warning, the MFA compliance
mark, the period selector's "not a billing period", and the decorative stat
tiles on VAT rates (the applicable row says "Valid today") and dynamic sources
(only failed sources remain, only when there are any). Billing rows in the card
layout name the next step in words beside the icons. Kept as state, because the
state is the information: job and delivery statuses (backups, restore, imports,
audit log), current/upcoming/
ended versions and assignments, and counts that describe a filtered population
(list filter tabs). The admin invoice Data review flag is shown separately from
the workflow status.

### 10.2 Feedback and wording

| Situation | Component / behaviour |
|---|---|
| Initial structured loading | `PageSkeleton` |
| Bounded operation | Local progress, content kept visible |
| Background refresh failed | Keep cached content, show a warning beside it |
| Content query failed | `PageState` / `Notice` with retry |
| Empty content | `EmptyState` with an authorised action inside or alongside it |
| Form failure | Inline field errors or `Notice`; keep values |
| Action completed | Brief `useToast`, not duplicating permanent page information |

Queries repeat a request without a response or with a server error (5xx) up to
three times before they fail; a refusal (4xx) fails at once
(`retryTransient`, the default set in `main.tsx`).

A section that loads on its own inside a page (a card with its own query)
keeps its heading and owns these states in place of its content. While loading
it shows a `PageSkeleton` of the content's shape: `tableRows` for a table
inside the card (`table` when the section has no card of its own), `lines` for
a form, a detail or a status line. On an initial failure (`isError` without
data) it shows `Notice tone="error"` naming what failed, with a retry that
calls the query's `refetch`. A failed refresh keeps the loaded content with
`Notice tone="warning"` (`common.refreshError`, with the same retry) above it.
A successful empty list shows `EmptyState`; its description is left out when
the title and the action already say everything. If an adjacent toolbar
already offers the action, avoid repeating it (rule 12). A failed load never falls
through to the empty state or to a skeleton that never ends. Counts, "none"
values and other summaries derived from a list render only once the list has
loaded. Form, save and other action errors use `Notice tone="error"` too, so
they are announced; a banner that describes a standing configuration state
rather than something that just happened passes `role="status"`.

Prefer the concrete condition or next step over vague workflow text:
"Processing…" only for work that is running, not as a stand-in for "Awaiting
review". Keep important explanations visible and add an action when one exists.

### 10.3 Usability rules

These rules govern user-facing UI content and interaction, not the formatting
of specifications or other contributor documentation. Use existing shared
components and design tokens. A justified exception follows ADR 0040's rule:
record the rule and the reason, rather than silently departing from it.

1. **Actionable prompts.** Never instruct the user to do something without a
   direct way to do it. Offer a button that performs or starts the task; when
   the task belongs elsewhere, offer a link to that destination. Keep the
   control beside the instruction. When the user lacks permission or the task
   cannot be offered in the app, explain the condition or who can resolve it
   rather than presenting an instruction the user cannot carry out.
2. **Dependency-based field order.** Put fields that influence other fields
   before them: above, or to the left. Visual, DOM and keyboard order must agree,
   including at narrow widths. For example, choose the tariff type before its
   type-specific price fields, not after them.
3. **Keep short information visible.** Do not hide short content in dropdowns,
   disclosures or behind buttons when it fits legibly in the available layout.
   Show it inline. Disclosure remains appropriate for substantial history,
   technical detail or other secondary content that would crowd the task
   (§6.3); it is not a default wrapper for a sentence or a few facts. This rule
   concerns information, not the lower-frequency actions assigned to overflow
   menus in §9.
4. **Consistent typography.** Use the established type hierarchy
   (`2026-08-ui-redesign-pdf-style` §7.3). Keep the number of distinct text styles
   in a page or section to the minimum needed to distinguish heading, body,
   label and supporting information. Do not introduce one-off sizes, weights,
   casing or colours to differentiate content that has the same role.
5. **No labels on obvious icons.** A self-explanatory action, such as the edit
   pencil, is an icon-only button or link, without a redundant visible label.
   Judge clarity for the intended audience and context; ambiguous or
   task-specific actions retain visible text. Every icon-only control still
   has a translated accessible name, a tooltip available on hover and keyboard
   focus, a visible focus indicator and an adequate target size. Do not rely on
   the tooltip to make an ambiguous action understandable. Responsive layouts
   follow the same rule rather than removing labels solely to save space.
6. **Lists only for real lists.** Do not use a bullet for a single item or for
   ordinary body text. Use a paragraph for an explanation and a semantic list
   for multiple related items that benefit from scanning. Use an ordered list
   when sequence matters.
7. **Purposeful icons and legends.** On main content pages, outside the sidebar,
   use icons only on action controls (buttons or action links) or in place of
   repetitive text, not as decoration beside headings or ordinary prose. When
   icons replace repetitive information, provide one visible legend mapping
   each displayed icon to its meaning, near the affected content; accessible
   names or tooltips do not replace that legend. The legend requirement applies
   to information encoded as icons, not to action icons, whose names follow
   rule 5. Shared warning indicators such as `IssueText` qualify when they
   replace a repeated warning label; use one legend for those indicators too.
8. **No dead controls.** Do not render controls that cannot produce a meaningful
   change: no sorting for a list with fewer than two items, pagination for a
   single page, or expansion for content that is absent. Hide state-inapplicable
   actions. A temporarily unavailable action may remain disabled only when its
   presence helps the user understand the workflow, with the reason and any
   available remedy visible nearby. Loading and in-flight submission guards
   remain necessary; they are not dead controls.
9. **One term per concept.** Choose one user-facing term for each concept in
   each locale and reuse it across headings, fields, actions, help text and
   documents. Do not alternate synonyms such as “Freigabe” / “Genehmigung” or
   “Preisbänder” / “Tarifperioden” for the same concept. Distinct concepts may
   need distinct terms; do not merge them just because their labels are similar.
   Record the chosen wording in the relevant feature spec when introducing or
   resolving terminology, and reuse translation keys when meaning and grammar
   match. API field names need not mirror user-facing wording.
10. **Honest cursor feedback.** Use a pointer cursor only on elements that are
    actually clickable. Static text, non-interactive rows and disabled controls
    must not suggest a click action. Clickable elements also need correct
    semantics and keyboard operation; a pointer alone is not an affordance.
11. **Visible links.** Do not distinguish links from surrounding text by colour
    alone. Provide a persistent non-colour cue, such as an underline, border or
    accompanying arrow, not only a hover effect. Links styled as buttons already
    have an action-control affordance. Preserve visible keyboard focus and
    recognisability in forced-colour modes.
12. **No redundant text.** State each fact or instruction once within a screen's
    working context. Do not repeat a heading as a badge, the same status in
    multiple blocks, or helper text that only restates the label. A tab panel
    does not repeat its tab label as a heading, and a placeholder and a helper
    text do not say the same thing. Reference the
    existing information or combine the presentation instead. Repeated labels
    needed to identify separate records, accessible names and destructive-action
    confirmations are not redundant: keep the context needed to act safely.

### 10.4 Money

Use `formatChf` from `frontend/src/lib/numbers.ts` for standalone amounts with
the `CHF ` prefix. Use `formatChfAmount` for cells under headers that name CHF
and for `StatCard` figures with `currency="CHF"` or a label that names the rate
unit. Align figures separately from unit and schedule text in comparison tables.
Pass formatted values to translations. Default to two decimals, specify
precision for rates, and preserve source precision when quoting imported prices.

Pass the raw number or decimal string to the formatter. Both helpers return
an em dash (`—`) alone for null, undefined, blank, malformed or non-finite
input. Keep separately rendered currency prefixes and rate units off that
placeholder. Zero is a valid figure (`0.00` by default). Use the typographic
minus (`−`) for negative figures and drop it when rounding gives zero.
Use `parseChf` before reversing a sign or comparing amounts and preserve
its `null` result. Import diagnostics quote validated source prices directly
to retain all digits and exponent notation.

## 11. Rollout

Each phase is independently mergeable and has an exit criterion. The sequence is
committed work, not a backlog of optional migrations. With each phase, update
the affected baseline specs (`2026-03-tariffs-and-billing-engine`,
`2026-04-frontend-management-page-design`, `2026-08-ui-redesign-pdf-style`, and
`2026-03-community-and-access` if URL or history behaviour changes) and the
matching user-guide chapter. Regenerate [affected guide screenshots](../../CONTRIBUTING.md#user-guide-screenshots)
across chapters. Reserve a full run for widespread visual changes.

| Phase | Work | Exit criterion |
|---|---|---|
| 0 | This documentation | Spec and ADR 0040 reviewed |
| 1 | **Tariff pilot** ([tariff split view](2026-10-tariff-split-view.md)): list treatment, pane with viewing and editing, phone behaviour, the dirty guard | Pilot acceptance passes on a laptop and a phone; widths and breakpoint recorded; ADR 0040 accepted |
| 2 | **Shared pieces:** `FormModal` `size` and universal dirty guard; `Disclosure`; `AppTabs`; the pane's shared parts once a second consumer exists | Components exist with tests; all `FormModal`s guarded |
| 3 | **Retire overlay drawers (shipped):** audit log to the pane; metering gaps to a dialog or inline section (decided with screenshots); remove raw `Drawer` use and add the `no-restricted-imports` rule | No page or feature imports `Drawer` from Mantine |
| 4 | **Dialog sizes:** map each explicit `maxWidth` to a size with screenshots; remove `maxWidth` from the type | `maxWidth` no longer compiles |
| 5 | **Wizards (decided: both stay dialogs, no code change; §6.4):** decide ZEV creation and the import wizard against §6.4 | Each flow's outcome recorded; changes implemented |
| 6 | **Label and count sweep:** overview status decoration, decorative counts, generic pills, actionable issues, billing's narrow labels | §10.1 holds on every screen audited |
| 7 | **Buttons and inline styles:** stray variants, missing `button` class, static `style={{}}` into CSS | Two stray forms gone; no static presentation in `style` where a class exists |
| 8 | **Invoice labels** ([spec](2026-10-audience-specific-invoice-labels.md)) | Per that spec |
| 9 | [Usability audit](2026-12-usability-audit.md) across all twelve rules in §10.3. The audit records desktop, narrow-layout and keyboard evidence and remaining limits. | Each audited screen records applicable rules and any justified exception; affected baseline specs and user-guide chapters reflect the shipped changes; desktop, narrow-layout and keyboard checks pass |

### Risks

| Risk | Mitigation |
|---|---|
| The split view is cramped on ordinary laptops | Validate real widths and reflow; switch to one visible pane when two cannot be useful |
| Navigation loses place or leaves the app | Preserve list state; distinguish in-app open from direct entry; test X, Back, Forward, reload |
| Non-modal editing lets the user walk away from a draft | Universal dirty guard before selection changes and navigation |
| Many-band or dynamic tariff creation does not fit a pane | Make "does creation fit?" an explicit pilot go/no-go; the fallback is a page for that task only |
| A shared abstraction precedes useful behaviour | Start in feature code, extract at the second consumer |
| Old data or a delayed save affects a new scope | Keep the `useWriteScope` guards; clear selection and drafts on scope change |
| Rules harden into dogma where a case really differs | A deviation is allowed with a comment naming the rule and the reason |

## 12. Validation and enforcement

- **Per phase:** `npm run lint`, `npm run lint:style`,
  `node ../scripts/check-frontend-hex.mjs`, `npm run test:unit`,
  `npm run build`, on the pinned Node version. Check the running dev stack at
  desktop and phone (~400px) widths, read the console, exercise the keyboard, and
  use long translated labels.
- **Screenshots** are for human design review; behaviour (keyboard operation,
  inertness, restoration) is asserted in browser or unit tests near the affected
  components. Extend `form-modal.test.ts` (size, dirty guard) and add tests for
  the pane and `Disclosure` when they land. This document does not claim they
  exist.
- **Accessibility baseline:** WCAG 2.2 AA: semantics, visible focus, focus not
  obscured, target size, forced colours, text alongside colour; announce progress
  and results once.
- **Enforcement uses the compiler and ordinary lint.** Remove a prop from the type
  when its replacement lands (`maxWidth`); add `no-restricted-imports` for
  Mantine `Drawer` (phase 3) and for the raw `Tabs` mapping once `AppTabs` covers
  its consumers, with narrowly scoped, explained exceptions. No custom
  pattern-checking script. Container choice and label usefulness are reviewed in
  context.

### Review checklist (PR template and the `pr-review` skill)

- [ ] The container follows §5, or a deviation is commented with the rule and reason.
- [ ] A record opened from a list uses the pane; nothing but a confirmation opens over a pane or dialog.
- [ ] Forms protect unsaved work and show actionable errors.
- [ ] Existing components and styles are reused; a new abstraction has real consumers.
- [ ] Labels and counts help their audience; problems link to a fix where one is available.
- [ ] The changed UI meets all applicable §10.3 rules: actionable prompts, dependency order, visible short content, typography, icon labels, real lists, purposeful icons and legends, effective controls, terminology, cursors, visible links and no redundant text.
- [ ] Permissions, scope changes, keyboard access and translated text stay correct.
- [ ] The changed workflow has automated checks and visual review at desktop and phone width.

### Acceptance criteria for this documentation change

- [ ] Reference spec, tariff pilot spec, invoice-labels spec and ADR 0040 agree.
- [ ] Proposed behaviour is clearly separated from what is shipped.
- [ ] The rollout phases have exit criteria.
- [ ] Every catalogue entry and observation resolves to code.
- [ ] No UI, route, wrapper or lint rule is claimed as shipped.

## 13. Open questions

1. Audit-log detail: pane beside the log, as the tariff list? **Yes (phase 3):** screenshots at 1600px and 1920px, a phone and a narrow laptop width show it reads well with the secondary columns hidden; below 72rem it replaces the log.
2. Metering gaps: dialog or inline section? It opens from the quality table with no list beside it. **Dialog (phase 3):** it keeps the modal interaction, and the content (a short list and one action) fits `xs`.
3. Dialog size values and the pane's breakpoint: confirmed by pilot screenshots.
4. ZEV creation and the import wizard: dialog or page, against §6.4? **Dialog for both (phase 5):** neither needs its own URL or recovery, and `lg` and `xl` give them the room; the criteria and the conditions to reopen are in §6.4.
5. Row click: open the pane everywhere, or only through a named control so text selection and copy keep working?
