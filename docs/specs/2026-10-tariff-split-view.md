# Feature Spec: Tariff split view (pilot for the detail pane)

- Spec ID: SPEC-2026-10-tariff-split-view
- Status: Implemented; ADR 0040 accepted 2026-10-28 (phase 9 accessibility follow-up in §11)
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-10-17
- Target Release: Phase 1 of the UI patterns rollout
- Related Issues: n/a
- Related ADRs: [0040](../adr/0040-overlay-and-disclosure-pattern-rules.md)
- Related specs: [UI patterns and component catalog](2026-10-ui-patterns-and-component-catalog.md) (§6.2 pane contract, §11 rollout), `2026-03-tariffs-and-billing-engine`, `2026-08-ui-redesign-pdf-style` §15.3, `2026-09-dynamic-tariffs`, `2026-09-percentage-tariff-bands`
- Impacted Areas: frontend, docs

---

This describes the tariff screen as implemented for phase 1 of the UI patterns
rollout. The overview hierarchy and the in-flow pane **replaced** the Valid /
Upcoming / All tabs and the overlay detail drawer (SPEC-2026-08 §15.3); the
baseline specs and the user guide were updated with the implementation (§9).
No backend behaviour changes. §1 records the observations the change started
from (commit `ecb0c962`); §11 records what the pilot decided.

The detail-pane contract (reserved layout, viewing and editing modes, narrow
behaviour, dirty guard, semantics) lives in the reference spec §6.2; this spec
applies it to tariffs and records what is specific to them. The tariff screen
is deliberately the first adopter: it validates the pattern on a hard case
before the rest of the app follows.

## 1. Problem and outcome

| Observation (commit `ecb0c962`) | Implication |
|---|---|
| `TariffDetailDrawer.tsx` is an overlay sized `clamp(720px, 60vw, 1080px)` | The list stays clickable but space is not reserved, so part of it is covered. |
| `TariffCategorySections.tsx` already shows prices, schedules, validity, notes and warnings per row | The pane adds version history, actions and, for dynamic tariffs, charts and price records; it does not repeat the row. |
| Editing varies in size: `TariffFormModal.tsx` branches during creation, an existing static-energy version can expose mainly dates and notes, rename is one field, new-version and period tasks have their own dialogs | One editing surface has to cover a one-field rename and a many-band creation. |
| `TariffsPage.tsx` stores `tariff` / `version` in the URL but uses `replace: true` on open and close; the validity filter is local state | Back does not return to the list; deep links already exist and are kept. |
| Tariff forms have no dirty-close guard; save errors are toasts or a shared banner; submit disables but fields stay editable | The reference spec §6.1 and §8.2 apply. |
| Participants and invoices share `.table-card.invoice-rows` and container-query reflow | The narrowed tariff list can reuse them. |

Outcome: a tariff is opened beside its list, inspected and edited in the same
place, and the list never disappears behind it.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Overview | Tariffs in force (no heading), Upcoming, collapsed Ended tariffs; plain validity dates; table treatment (§4) |
| Pane | Viewing and editing in one pane; narrow behaviour; navigation (§5) |
| Editing | Create, edit, rename, schedule a price change, periods (§6) |
| Labels | Counts and badges on the tariff screen (§4) |

### Out of scope

- Billing and tariff calculation, versioning semantics, API shapes and permissions.
- The tariff overview PDF and its scope choice at download. The separate
  [ElCom advisory](2026-12-elcom-advisory.md) sits below page actions and
  can also appear before download without changing the selected scope.
- Other drawers, wizards and dialogs (later phases of the rollout).
- Billing's layout. The tooltip rule in §4 should guide it when it is next revisited.

## 3. Actors, permissions, and ZEV scope

Unchanged. A viewer reads only: no Edit, version, rename, duplicate, delete or
band controls (#761), but the same pane and the same warnings. Scope and access
changes clear the selection, the pane and any draft immediately; an obsolete
completion must not select or reopen anything (`useWriteScope`, reference spec §3).

## 4. Overview

`TariffsPage` renders `TariffOverview` followed by `TariffTimeline` beside
`TariffDetailPane`. All three use the same `fetchTariffSeries` result.
The [management list rules](2026-04-frontend-management-page-design.md#41-shared-components)
apply. A rename or removal behind **New tariff** leaves the draft open.
The page reconciles the selection URL once the creation form closes.

- Show the tariffs in force (the first group carries no visible heading, only an accessible one), then **Upcoming**, with **Ended tariffs** (formerly History) collapsed by default,
  keeping the energy / grid fees / levies / metering category order inside each.
  This replaces the `FilterTabs` Valid / Upcoming / All view (`TariffListView`).
- Each series appears once in the list. A current row links to the nearest
  scheduled change. **Upcoming** shows the nearest scheduled version when
  none is in force. **Ended tariffs** shows the most recently ended version
  when none is current or scheduled. The pane gives access to older versions.
- In the pane, current information comes first, then future changes, then past
  versions. An explicitly selected past or future version stays selected and is
  clearly identified. Full history and technical source detail are on demand;
  important warnings stay visible.
- Historical rows are grey but readable, with explicit historical context. They
  stay accessible and can expose permitted corrections: past does not mean
  disabled, and a genuinely disabled record or action says why.
- Category tables offer raw-value header sorting while retaining category and
  current/upcoming/history groups. Multi-band price order uses the lowest known
  CHF rate (effective percentage prices and dynamic averages included), with
  missing prices last; its tooltip explains this choice. Unit sorts the actual
  `kWh`, `month` or `year` unit, independent of fee allocation; a bandless energy
  tariff has no unit and stays last. Applies is a plain heading because its
  multi-line schedules and percentage descriptions have no single ordering.
  Cards keep the category heading as plain text. A single **Sort by** selector
  orders each category by name, lowest rate, unit or validity start. Its
  accessible name includes the group (Current, Upcoming or Ended tariffs).
  Each group has its own order and shows the selector when any of its
  categories has at least two entries. Opening a row still selects its original version.
- Plain validity dates, not rounded validity pills. No tariff, fee, band or
  version totals unless they help a concrete task (reference spec §10.1).
  Warnings beside the name stay: a gap, a failed price fetch.
- Follow the participants/invoices table treatment: sheet header, aligned
  columns, row separators, action hierarchy. The list reflows by container
  width: a table where it fits, compact stacked rows where it does not.
  Prices, units and their bands or schedules stay together; add short visible
  labels only where the values are unclear once headers disappear.
- Tooltips explain ambiguous or truncated information but are supplementary:
  essential meaning is available on touch, and explanatory interactions also
  work with the keyboard.
- Rows have a named, keyboard-accessible control that opens the pane (the name
  button, as today); row click is an extra. The tariff overview PDF's scope
  (valid or all) stays chosen at download.
- The **Tariffs** page uses routed tabs: **Tariff components** (`/tariffs`)
  contains this list and pane; **Price progression** (`/tariffs/progression`)
  shows the read-only combined prices (SPEC-2026-tariff-progression §8.1).

### 4.1 Validity by billing period

When the community has tariffs, show the comparison directly below the
list and its legend. Give each series its own row so one levy cannot hide
a gap in another.

- Start with the community's whole billing period containing today in Zurich.
  Use the same date for recent periods and current tariff versions.
  The list, default and menu share the [Swiss date](2026-09-swiss-civil-time.md#period-defaults-and-shortcuts).
  Keep selected periods fixed. Stepping or
  selecting a period leaves the list and PDF unchanged. Opening and closing a version preserves the
  period. Reset to the current period when the account, community, write
  access or billing interval changes.
- Clip version dates (including open ends) and server-reported gaps to the
  period, including both endpoints. Show intersecting series in response order
  or an empty message with the selector. Hatch and date only interior gaps.
  Leave time before introduction and after retirement blank.
- Align all bars by civil day. Separate adjacent versions even in forced
  colours. Stack names above the bars on narrow screens. When a short segment
  needs more room, scroll the tracks together without widening the page.
- The name opens a single full-period version and includes the period in its
  accessible name. Otherwise each dated button opens that exact version.
  A whole-period gap links to the latest preceding version.
- Viewers and writers use the guarded pane. Every activation focuses its title.
  Browsing history preserves the opener. Closing returns focus there, or to
  the comparison heading if the button disappeared.
- Compare dates only. Price bands and fetched prices stay in the pane.
  Billing and readiness are unchanged.

## 5. The pane

### 5.1 Layout

- On a suitable desktop width, selecting a tariff opens its pane in viewing mode
  beside the list, reserving space. Both scroll independently; the heading and X
  stay reachable.
- When two usable panes do not fit, including phones around 400px, the selected
  detail takes the tariff content area and the list is hidden from the
  accessibility tree and tab order until shown again. Same screen, same detail
  body, X to return; no new route. The viewing and editing modes work at both
  widths and an active draft survives a change of layout.
- Exact widths and the breakpoint are pilot outputs, validated on a normal
  laptop and a phone. Do not require a squeezed two-pane layout.
- In price bands, version summaries, and overview cards, emphasize the CHF
  figures and keep the currency prefix, separators, and unit in regular weight.
  Use `—` for an unavailable fee or band price. In a list of band prices
  with a shared currency, put CHF before the first available price. Omit
  both currency and unit if every band price is missing.

### 5.2 Navigation

- Keep the `tariff` / `version` query parameters and unrelated parameters.
  `tariff` uses the existing `seriesKeyOf` value (ZEV and name).
- Opening detail from the list creates one history step. Switching tariff in the
  open pane or changing the displayed version replaces that step. Browser Back
  returns to the list. Viewing/editing mode adds no history entry.
- X returns to the originating list state. Direct entry has an explicit
  same-screen list fallback; never navigate to an unrelated external origin.
  Back, Forward, X and reload agree about the selection.
- Preserve filters, ordering, list scroll and selection through inspection and
  editing; closing the pane lets the list expand without losing its position. Do
  not add sorting or filter features just to satisfy this.
- Reload with a dirty form warns, then returns to the linked saved data in
  viewing mode. No draft recovery and no editing route.

## 6. Editing in the pane

- Selecting a tariff starts in viewing mode. **Edit** replaces the body with
  prefilled fields; the title and selected tariff stay recognisable. Only
  fields the API already permits are editable; the identity fields (name,
  category, billing mode, energy type) are not in the form at all (no read-only
  identity box: the header already names the tariff), and still reach the
  payload from the seeded form state.
- Rename, **Schedule price change** and period changes use the pane's focused
  editing mode, seeded from the selected record and version. **New tariff** opens
  the pane with a blank creation form. Reuse the existing form logic
  (`useTariffForms.ts`) independently of the dialog shell; there is no extra edit
  dialog. Every tariff pane, viewing or editing (and **New tariff**), has the brand's
  dark-green header (`DetailPane` `tone="brand"`, `.detail-pane-header--brand`).
  In editing mode the heading is the task ("Correct this version", "Schedule
  price change", ...) and the line under it the tariff name and the version's
  validity window (for a band, the window of the version it belongs to); in
  viewing mode it is the tariff name and its facts line. The version and band
  edit forms open with the hint `pages.tariffs.form.correctionHint` (existing
  invoices are not recalculated; use Schedule price change for future prices),
  and both delete confirmations (`confirmDeleteTariff`, `confirmDeletePeriod`)
  append `pages.tariffs.deleteHint` (the same message). Drafts are untouched
  by a correction until they are regenerated from the tariffs in force.
  Notes is a three-row textarea, and `useFocusFirstField` focuses the first
  enabled field, counting a date picker (`button[data-dates-input]`) as one. The band
  form's Time from / Time to use `CivilTimeInput` (`components/CivilTimeInput.tsx`,
  a Mantine `TimePicker`, always 24-hour, value `HH:mm`) rather than a native
  `<input type="time">`, which follows the browser's 12/24-hour setting; and the
  pane forms share the [form grid layout](2026-04-frontend-management-page-design.md)
  so inputs stay aligned when labels wrap or one field has a hint or error.
- Each date label isolates its clear button below the sticky heading and footer
  while scrolling. The calendar opens separately in a portal. On keyboard
  focus, `DetailPane` measures the sticky bars and scrolls the pane (wide) or
  page (narrow) to reveal the field. If the whole label cannot fit, it
  prioritizes the focused control.
- **Save** returns to viewing on the saved tariff or version. **Cancel** returns
  to the original viewing context, asking before discarding changed values.
  Cancelling creation restores the previous selection, or the list if there was
  none.
- The dirty guard (reference spec §6.2) covers X, Cancel, Escape, browser Back,
  navigation and selecting another tariff or version. Staying keeps the draft
  and the original selection. Confirmations use the modal manager; the pane
  itself stays non-modal.
- The list tooltip and pane warning explain that a gap can omit charges or
  credits for this tariff while other tariffs may still apply. Everyone sees
  the gap dates. Only writers see guidance and **Edit previous version** for
  each gap, which opens the version immediately preceding its actual start.
- **Schedule price change** starts on today's Zurich date. Preview the effective
  date and resulting prices. Use the chosen date to identify the predecessor,
  even when copying another version's prices. Show its new end date for an
  overlap, the remaining gap dates for an earlier end, or a warning for an
  existing start date. An adjacent version needs no warning. Each price is
  labelled as in the list (`formatBandApplies`), with only the season for flat
  bands and applicable hours, weekdays and season for other types.
- After a create or a scheduled change, select the resulting tariff or version.
  Rename keeps the selection and updates the name-derived series key in the URL.
  No billing or versioning semantics change.
- **Go/no-go for creation.** Test realistic creation before committing: a simple
  fixed fee, a many-band tariff, and a dynamic tariff that needs a dynamic
  source (today `TariffFormModal` opens `DynamicSourceFormModal` over itself;
  the pane has no second dialog, so the source becomes an inline section). If a
  creation task does not fit a pane, that task alone moves to a page; it is not a
  reason to keep the overlay for everything.

## 7. Forms, saving and errors

[Fixed producer share](2026-12-fixed-share-local.md) appears under Energy.
The creation form sets local automatically and suggests 50 %. Correction,
scheduling and duplication use the same share, add-on and floor controls.
Clearing the share in the scheduling preview shows `—` for the percentage
and keeps the selected floor, cap and add-ons visible.
The add-on checkbox defaults to off and covers all active feed-in supplements.
Forms submit only changed pricing fields so omitted settings follow
the locked source. Native range and precision errors use the same translated
message as form validation. In inclusive mode, when there is a fixed-share
series, the page explains that its daily mean uses input VAT on grid costs.
Version cards show the share, add-ons and floor when enabled, and the representative
day’s price or its unavailability. History and price changes track the
configured share in percent and percentage points. For ordinary feed-in
energy, the role selector remains available without a premium source.

Reference spec §8 applies: validate on submit then on correction, field errors by
the field, a persistent `Notice` for non-field failures, visible pending state
with values readable, no duplicate submission, retained form on failure. A
pending save that outlives the pane applies only to its originating scope and
editing instance.

Tariff errors follow the [shared contract](2026-03-tariffs-and-billing-engine.md#tariff-api-error-contract),
with localized field labels, configured dates and nested band indexes.

## 8. Pilot acceptance

Use realistic data: a simple fixed fee, current plus scheduled prices, a
historical entry, a genuinely disabled action, multiple bands, and an extensive
dynamic tariff. Check ordinary laptop widths, about 400px, and the chosen layout
boundary.

| Scenario | Required observation |
|---|---|
| Overview hierarchy | In force, then Upcoming, collapsed Ended tariffs; correct price and version in each; no gratuitous counts |
| Validity comparison | One-day gaps beside short versions on a phone, visible forced-colour dividers, exact selection and focus return, viewer access, cancelled switches and Zurich period boundaries |
| Historical / disabled | Grey but readable history; a separate explicit reason for true disablement |
| Wide layout | List fully visible, reflows by container width, scrolls independently of the pane |
| Narrow layout | One usable pane, X returns to the list, no horizontal page overflow, no detached price, unit or schedule |
| Comprehension | Short labels only where needed; touch- and focus-accessible explanations; long translations wrap |
| Selection | Direct links and reload show the intended series and version; Back, Forward and X keep the list state |
| Editing | Prefilled fields in the same pane; Save and Cancel return to viewing, the table stays available; a layout change keeps the draft |
| Save / failure | Visible pending state, no duplicate submit or lost late edits, result selected; values and error stay on failure |
| Dirty dismissal | X, Cancel, Escape, Back, navigation and tariff/version selection are guarded; staying keeps draft and selection; reload warns; explicit discard resets |
| Scope / async | Old-scope data cleared; late completions cannot select or reopen unrelated detail or replace a newer edit; rename keeps selection |
| Creation | The three creation cases of §6 fit, or the exception is recorded |
| Keyboard | Named row controls, correct focus targets, no pane focus trap, picker Escape before parent, modal manager ownership intact |

Screenshots serve human review; browser assertions prove keyboard operation,
inertness and restoration. Add focused tests near the tariff and dialog tests
(this document does not claim they exist). Run the frontend CI commands listed
in the reference spec §12.

## 9. Documentation to update with the implementation

- `2026-03-tariffs-and-billing-engine` (screen behaviour),
  `2026-04-frontend-management-page-design` (pane, shared components),
  `2026-08-ui-redesign-pdf-style` §15.3 (the tariff list and its filter tabs),
  and `2026-03-community-and-access` if URL or history behaviour is documented
  there.
- The matching user-guide chapter and [affected screenshots](../../CONTRIBUTING.md#user-guide-screenshots).
- ADR 0040 moved to Accepted on 2026-10-28. Section 11 records the later accessibility follow-up.

## 10. Risks

| Risk | Mitigation |
|---|---|
| The split view is cramped on a laptop | Real-width validation; one visible pane when two cannot be useful |
| Back or X loses the user's place | Test X, Back, Forward and reload; list state preserved |
| Grey history reads as disabled | Readable text, explicit context, accessible corrections; disablement explained separately |
| Creating a many-band or dynamic tariff does not fit a pane | Go/no-go in §6; page for that task only |
| A late save lands in the wrong scope | `useWriteScope`; clear on scope change |

## 11. Implementation record

Values and decisions the pilot produced (reference spec §13, open question 3).

| Item | Outcome |
|---|---|
| Pane breakpoint | The list and the pane sit side by side when the **tariff content area is at least 62rem (992px) wide** (`SPLIT_MIN_REM` in `TariffsPage.tsx`, measured on the area itself by `useMinWidth`, not the viewport). Below it the pane takes the whole area. Checked with the shell's sidebar open at viewports 1440 (content 1152px: list about 640px, pane 28–34rem), 1280 (content 992px: two panes, list in card mode at about 424px), 1200 (one pane) and 400. |
| Pane width | `minmax(28rem, 34rem)` beside a flexible list. |
| Dialog sizes | Not confirmed here: the pilot removed three tariff dialogs (create/edit, version, band) rather than sizing them. The provisional `FormModal` sizes stay provisional until phase 4. |
| Table treatment | `.table-card.invoice-rows.tariff-list` uses the [shared card sorting control](2026-04-frontend-management-page-design.md#72-information-architecture-rules) at list widths up to 56rem. Only the category heading remains visible in cards. Full headings and sort buttons return above 56rem with the selected order. |
| Pane navigation | Opening from the list pushes one entry marked `state.tariffPane`; X takes it back with `navigate(-1)`. A direct link has no such entry, so X removes the parameters in place. Switching tariff or version replaces the entry and keeps the marker. A link to a tariff that no longer exists clears the parameters. A renamed tariff is found by the version in the URL, which the page then rewrites to the new name. |
| Escape | Escape closes an open calendar first, then cancels an edit subject to the discard prompt, then closes the pane. An action label does not consume Escape. X cancels an open edit with the same guard and otherwise closes the pane. |
| Dirty guard | `useDraftGuard`: pane actions (`run`), the router blocker for Back/Forward and links, `beforeunload` for reload. A save in flight counts as unsaved and the prompt says it may still complete. Scope, permission and account changes clear the selection and every draft; the community switcher asks first, through `zevUnsavedGuard`, when a form holds a draft or a save is in flight (SPEC-2026-03 community and access). Phase 2 moved the pane-independent part into `components/useDraftGuard.ts` (`useDraftConfirm`, `useRouterDraftBlock`), which `FormModal` also uses; `useDraftGuard` stays the pane's combination of both. Delete is not a way around it: the open form replaces the version cards, so no delete control exists while a form holds a draft or a save is in flight, and a save let go by a discard cannot reopen a form or move the selection (session counter, below). Import is not guarded because it cannot touch the draft: its dialog opens over the form, the refetch behind it does not reseed the form, and Save still writes to the tariff the form was opened on. `tariffs-page-guard.test.ts` pins these with the real page. |
| Saving | Each form is a `<form>` seeded once on mount; a refetch behind it does not overwrite the draft. While saving the fields are in a disabled `fieldset` (`display: contents`), the form is `aria-busy` and the button says "Saving…". A failure stays in the form as a `Notice` (the toast is no longer used for it); validation problems show next to the field in the user's language. A completion applies only to its scope **and** editing session (`session` counter in `useTariffCrud` / `useTariffVersions`); the result is selected only after the series refetch has landed (`invalidateTariffQueries` now resolves when it has). |
| After a save | Create and duplicate select the new tariff (a history step when no tariff was open), schedule price change and rename keep the pane on the saved version, an edit stays on its version; focus moves to the pane title. Cancel returns focus to the control that opened the form (`data-action-key`). |
| Go/no-go for creation | **Go, with one case not exercised.** A simple fixed fee was created, renamed and deleted in the pane on the dev stack; the dynamic source form opened and was dirty-guarded as an inline section of the tariff form (`DynamicSourceForm`, the body of the former dialog, shared with the admin page), outside the tariff `<form>` so forms do not nest; a many-band tariff was created as one tariff and its bands added through the band form in the pane, which was opened but not run with many bands. Since #1113 the create form takes the bands of an energy tariff itself (see tariffs-and-billing-engine §3.2e). No task moved to a page. |
| Duplicate | The spec did not name it; it follows rule A and is a pane form like rename and schedule price change. |
| Pane content | The tariff price history chart sits in a lazily mounted disclosure (the shared `Disclosure`, `lazy`, since phase 2). A dynamic source's price chart is visible by default (only its statistics and interval table are in a lazy disclosure), see the dynamic-tariffs spec §10.4. Counts and validity pills are gone from the pane. |
| Pane layout | The pane has two levels. Header actions are tariff-level and visible: Schedule price change, Rename, Duplicate. Under them every version in force or scheduled has its own card (`versionCard`, `.tariff-version-card`), the one in force first, nearest scheduled next. A card leads with its standing as plain words (Current / Upcoming in `.tariff-version-card-state`, replacing the "Viewing an …" banner) in front of the validity window in muted text (`Current · 01.07.2026 – 26.11.2026`), then its own labelled **Edit**; neither is a pill, and the state is the word, never the colour. A past version opened from the history shows only its window, with no "Ended" marker, since the history heading says it. A band's name (pane, draft bands, price-change form) is plain text, `.tariff-band-name`, as in the list. The body holds the price of a tariff without bands, the dynamic source or the bands (a pencil per band, a quiet **Add price band** under them), and the band coverage notice. Notes appear only when they differ from the notes of the version the overview row shows (`listedVersion`). For a series with multiple versions, the selected card and the Schedule price change and Duplicate buttons name the selected version and its dates for screen readers. Both actions start from that version (`version` parameter or list default) even when another card is expanded. |
| VAT note | When `vat_mode` is `inclusive`, the list's `pages.tariffs.vatInclusiveNotice` text appears as a muted paragraph in the action strip, to the left of the page actions (above them, which stay at the right, when the page is too narrow for both), without a banner or pill. |
| Scheduled cards | A scheduled version is **folded** to a line by default: a toggle button (`aria-expanded`, with `aria-controls` only while the body is mounted) over status and window, then its price summary, the relative change against the version before it (`deltaSummary`) and an **Hours without a band** issue text when `bandCoverage` finds uncovered hours, so a problem is not hidden by the fold. It is open by default when it is the shown version; opening or folding is remembered per version id for the life of the pane. The current version is never folded. |
| History | `History` (no count) is a disclosure under the cards, present only when versions have ended. It holds the price-history chart (when the series has more than one version) and a list of the ended versions (window and price, `aria-pressed`); picking one shows its card below the list. It opens when an ended version is selected. Its summary keeps the selected dates visible even when folded. |
| Draft price bands | See [creating a tariff with its bands](2026-03-tariffs-and-billing-engine.md#32e-creating-a-tariff-together-with-its-bands-1113) for the edit guard, switching pricing and keyboard focus. |
| Change against the previous version | Show comparable changes beside the price and summarize them on the folded card and overview (below). A visually hidden prefix names the change for screen readers. |
| Deleting | Delete sits on the record, not in the forms. A version's card shows a **Delete this version** trash icon named for its validity window, with the danger treatment beside **Edit**; a band row has a quiet icon-only trash button (`button-danger button-compact`, red icon on an outlined button before hover as well) beside its pencil. Both call `onDeleteVersion` / `onDeletePeriod` on `TariffDetailPane`, which the page wires to `useTariffCrud`'s `confirmDeleteTariff` / `confirmDeletePeriod` (the shared confirmation; read-only users get neither control). `TariffForm` and `TariffPeriodForm` carry no delete button, so editing stays fields plus Cancel/Save. `useTariffCrud` still closes a form whose record is deleted; deleting from the card leaves the pane on the series (or closes it when the last version goes). Deleting a whole tariff in one step is not offered; it is a follow-up. |
| Dynamic source | `DynamicSourceSummary` shows the label, status badges, the admin link (admins only) and the last successful fetch, then the URL, protocol/type/product, stored coverage and platform-wide usage, all in view. A failed fetch's error stays visible, and so does a notice naming past dates without a price. |
| Overview rows | One row per series. `tariffOverview` puts a series in **Current** when a version is in force (the row carries `upcomingVersion`, the nearest scheduled one), else in **Upcoming** (nearest scheduled), else in **Ended tariffs** (the `history` group; most recently ended version). The group is a disclosure styled as a heading like the others, folded by default, and opens by itself for a linked past version; opening a row there gives the normal pane, with Edit, Schedule price change and delete. The row's validity cell links to the next version: `nextChange` compares the two versions' rate lines; the same bands (same `applies` text and unit) give `From {date}: {prices} {unit}`, different bands give "Prices and schedule change from {date}", and a next version with no prices to show gives "New version from {date}". When the prices are comparable the line adds the relative change per price in brackets (`From 01.11.2026: CHF 0.290 / 0.220 per kWh (−1.7 % / −2.2 %)`, `deltaSummary`), left out when nothing moved. The row is highlighted for either version. |
| Band coverage | `bandCoverage` (`bandCoverage.ts`) mirrors `tariffs.periods.resolve_band` for the hours of a version's bands: month first, flat prices its months outright, a windowed band needs both ends and its weekday, windows are `[start, end)` and wrap past midnight (equal ends are the whole day), a non-flat band without a window is the catch-all that prices every hour on its weekdays no windowed band matches (not counted as an overlap with them; two on one month and day count as one), and hours still unmatched are priced by the first band of the season in model order (type, start, id). It reports uncovered stretches (months, weekdays, hours), the fallback band and overlaps. If an unsaved band ties for first place, the fallback price is unknown until the database assigns IDs. For a version with an end date it checks only the month/weekday pairs inside it. Shown as **Hours without a band** issue text (`IssueText`) on current and upcoming rows, as a warning under the bands in the pane, and as a live preview in the band form (`showCovered`; hidden while exactly one of the two times is set; both empty means "all other hours"). No API change. For readers who can add bands, the warning in the pane and in the create form offers **Add a band for these hours** (usability rule 1), beside its live region rather than in it. It opens the band form prefilled by `bandForGaps`: no times (all other hours), every weekday and every month that has a gap, typed as the high or low the version lacks (else `band`); the user sets the price. Months and weekdays are independent selectors, so where that band would share a month and weekday with another band without times (which the backend rejects) there is no offer, and the ordinary Add band remains. Cancelling returns focus to the button that opened the form. The overlap warning has no button, and the band form's own preview none, since a band is already being edited there. |
| Terminology (usability rule 9) | A price band has one name per language: **price band** (EN), **Tarifperiode** (DE), **période tarifaire** (FR), **fascia tariffaria** (IT). A short form (band, fascia) is fine where the context is clear, but never a bare *période*, which reads as a billing period. Not used for it: tariff period, Preisband, plage, tranche or bande tarifaire, fascia di prezzo, periodo tariffario. A band's time window is **time window** / **Zeitfenster** / **fenêtre horaire** / **finestra oraria**; **Zeitband** / **Plage horaire** / **Fascia oraria** name the *Time band* type. A billing period is another concept. Identifiers (`tariff_period`, API fields, translation keys), backend errors and backend audit summaries keep *period*; localized labels, including those of the `tariff_period.*` audit actions, use the band term. The guide's section keeps the anchor `#tariff-periods`. |
| Energy type icon | The second line under a tariff name (its energy type as text) is replaced by `TariffTypeIcon` before the name: a plug for grid, a solar panel for local, an arrow out of a box for feed-in, with the type name as `aria-label` and tooltip (`role="img"`). A tariff without an energy type (fees) has no icon. The detail pane's meta line still says it in words. |
| Page actions | Import, overview PDF and New tariff sit below the shared tabs, on the components tab only. The empty list keeps the toolbar opener (`new-tariff`) and omits the duplicate action and description (rule 12). |

**Comparing prices** (`priceDelta.ts`)

- `versionDeltas` matches flat bands by month set. A flat band sharing even
  one month with another flat band in either version has no comparison,
  because the first match can change. A blank month list covers the year.
  An unreadable flat season suppresses all flat comparisons for that pair
  of versions. Other bands match on type, label, hours, weekdays and months.
  Duplicate keys are ambiguous.
- `formatDelta` shows the amount and relative change, or percentage points
  for percentage prices and producer shares. Fixed fees compare directly.
  Dynamic versions have no comparison.
- `deltaSummary` lists changes in display order, with ±0 for unchanged
  prices. It omits the summary if any new price lacks a comparison or
  nothing changed.

Browser checks of the acceptance table (laptop and phone widths, navigation,
dirty guard, create/rename/delete round trip) were run by hand against the dev
stack. The draft guard, pane, overview, write scope, price change and band
coverage logic are covered by `tariff-draft-guard.test.ts`, `tariffs-page-guard.test.ts`,
`tariff-detail-pane.test.ts`, `tariff-overview-list.test.ts`,
`tariff-write-scope.test.ts`, `tariff-price-delta.test.ts`,
`tariff-band-coverage.test.ts` and `tariff-draft-bands.test.ts` (jsdom). The Playwright specs
`tariff-presentation.spec.ts` and `hub-workflow-links.spec.ts` run in a real
browser; `tariff-presentation.spec.ts` asserts, against mocked data:

- at 400px the list is `hidden` while the pane is open, no Tab stop lands in it,
  it is not in the accessibility tree, and X brings it back and clears the URL;
- the pane is not modal: nothing is `inert`, `<body>` is not scroll-locked,
  there is no `aria-modal`, and Tab leaves the pane;
- a band action has no repeated accessible description. Hover temporarily
  replaces the focused label. F2 hides it in place. At 400 and 320 px, forced
  colours preserve the border of a long label with the version dates.
- the empty list gives only writers a creation button. Cancel and Escape
  return to that button.
- Escape closes an open calendar and returns focus to the date field.
- In the scheduled price change form, Tab reveals the date above a wrapped
  action bar on a phone. Shift+Tab reveals its clear button below a long
  heading on desktop. In the create form, both bars intercept clicks over
  the clear button at 1440 and 400 px. Keyboard focus reveals the button,
  and clearing the date keeps the draft price.
- Escape on an untouched form and Cancel return to viewing with focus back on
  the control that opened the form; on a dirty form Escape asks, Keep editing
  keeps the draft, Discard returns to viewing, and a further Escape closes the
  pane.

Browser CI runs the tariff specs against the production preview with the API mocked.

`tariff-draft-bands.spec.ts` checks seasonal drafts across billing modes
and the narrow Italian weekday and month controls.

The category-header regression in `tariff-presentation.spec.ts` checks English,
German and French at a narrow card width and immediately either side of the
56rem container breakpoint. It covers category-only card headings, the card selector, restored table sorting controls,
card/table mode, sorting, keyboard focus recovery and forced-colours emulation.

**Phase 9.** In forced colours the selected row uses a 3px solid
`Highlight` outline offset by −3px. The 4px leading border on the selected
version card and history row uses `Highlight` in forced colours and
`--brand-mid` otherwise. See the [screen audit](2026-12-usability-audit.md)
for keyboard and screen-reader evidence and limitations.

### 11.1 Usability audit of the tariff screens (§10.3, rollout phase 9)

The tariff list, pane and create form were checked against the twelve rules by
reading the code. Rules 4, 11 and 12 were also reviewed from screenshots of the
list, the pane and each tariff form at 1440 px and 400 px, and the one link was
checked with forced colours emulated. Changes the audit made:

| Rule | Finding | Change |
| --- | --- | --- |
| 2 Field order | **Energy type** came before **Dynamic source**, which sets it (`impliedEnergyType`) | Source and **Create dynamic source** first, then energy type, then the minimum price and double-counting warning that depend on both |
| 3 Visible information | **Source details** folded four short lines | Shown under the status; the `sourceDetails` key is gone |
| 4 Consistent typography | Each section had the same text-style count at both widths; no one-off size, weight or casing was seen | No change |
| 5 Icon names | Matching band names can identify different records | `bandDisplayRows` gives saved and draft Edit and Delete buttons the band name, adding the effective schedule, rate and finally display position only as needed to resolve ties. Comparisons collapse whitespace, but displayed percentage rates retain their nonbreaking space. `IconActionButton` shows the same text on hover and focus. For multiple versions the pane appends the validity window, also in hidden text on both add-band actions. Confirmation repeats the delete target. Narrow cards wrap both icons together and break long names in coverage warnings. |
| 7 Icon usage | The grid, local and feed-in icons replace the energy type's name | `TariffTypeLegend` below the lists names the types of the rows in view. The same key includes the warning triangle when the visible rows contain an issue. Folded history is excluded. |
| 10 Keyboard operation | The name and next-price buttons open different versions of one series | `TariffsPage` reacts to a new location key even when the series remains the same. Closing or going Back returns to the original name or scheduled change, even after switching versions. A direct link uses its initial selection. Fall back to the series name, folded history summary or labelled list when needed. |
| 11 Forced colours | Selection relied on two colour effects lost together | Inset system-colour outline in forced colours (§11) |
| 11 Visible links | The one link, **Manage source in platform admin**, stays underlined at both widths, also with forced colours emulated; the next-change control is a button with underlined text | No change |
| 12 No redundant text | An open dynamic card named its source in the price line and again in the source section below it | The open card's price line leaves the name out. Folded cards keep it, since versions can use different sources (ADR 0018); `tariff-detail-pane.test.ts` covers both |

Rules 1 and 9 are no longer open: the coverage warning offers **Add a band for
these hours** (§11) and the band has one term per locale (terminology row above).
The [screen audit](2026-12-usability-audit.md) lists the open checks.
