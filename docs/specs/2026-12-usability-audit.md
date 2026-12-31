# Usability audit by screen

- Spec ID: SPEC-2026-12-usability-audit
- Status: Reviewed on desktop and narrow screens. See §1 for coverage limits.
- Scope: Existing screens, phase 9 of the UI patterns rollout
- Owners: Core maintainers
- Created: 2026-12-12
- Related issue: [#1200](https://github.com/splattner/openzev/issues/1200)
- Decision: [ADR 0040](../adr/0040-overlay-and-disclosure-pattern-rules.md)
- Reference: [Component catalogue §10.3 and §11](2026-10-ui-patterns-and-component-catalog.md#103-usability-rules)

## 1. Verification and limits

| Area | Evidence | Limits |
| --- | --- | --- |
| Screen inventory | Initial Chromium review of 60 seeded route and role combinations at 1440 × 900 and 400 × 900, mainly in German. Follow-up captures of changed screens covered owner, viewer, participant and administrator. There were no console errors in the follow-up captures. | The guide captures are separate. Only images illustrating a changed control, label or layout are updated. |
| Warning keys | At both widths, keys appeared on documents, emails, accounts, communities, people, energy sources, personal connections and metering points. Filtering emails and folding tariff history hid the last warning and its key. Reversing each action restored both. | Browser fixtures supplied warning states absent from the demo. |
| Import wizard | Writers had one start action and viewers had none, including on empty history. The original six CSV columns fit the 1080 px dialog. See §1.2 for the interval column. At 400 px the preview scrolled internally. | Import submission was outside the sizing check. |
| Tariffs | After a version change, Escape and Back returned focus to the scheduled change. Cancel and Escape returned to Rename. On desktop, closing after folding history focused its summary. Forced-colours emulation preserved selection at 1440 px. At 1024 and 400 px the pane replaced the list. | See §1.1 for removal of the original row and §1.3 for the remaining native contrast check. |
| Assistive technology | The initial GNOME Orca speech log distinguished version dates and band names but repeated action names. The tooltip also consumed Escape. Both were reproduced and rechecked in §1.1. | Scripted keyboard input and speech logs only. |

The review covered main tasks, relevant empty states, access denials and
missing links. Valid bearer links, external sign-in, live provider connections,
email delivery, destructive submissions, restores, full cross-browser coverage and all
role, membership and locale permutations remain outside this evidence.

### 1.1 Action tooltips and Escape (2026-12-19)

Follow-up to [#1448](https://github.com/splattner/openzev/pull/1448) for
rules 5, 10, 11 and 12. Targeted browser walkthroughs used fixtures at 1440 and 400 px.

- **Chromium with GNOME Orca 46.1 (English speech logs).** Version and band
  actions went from two announcements to one. On return, Orca initially logged
  only “collapsed” on desktop and no tariff name at 400 px. Separating focus
  return from pane removal by 100 ms produced “Grid collapsed push button”
  after switching versions and closing with either Escape or Back at both widths.
  When the opener was a scheduled change, focus returned in all 12 trials.
  Orca named the change in 11 and missed it once after Escape at 400 px.
- **Chromium, Firefox and WebKit.** Hovering a neighbour temporarily replaced
  the focused label. Escape returned focus to the tariff name. Closing an import
  protocol returned focus to the eye button.
- **Chromium.** Escape closed the calendar, unchanged editor and pane in turn.
  Removing the open series focused the labelled list. A 60-character band name
  and its label fit at 400 px. Forced-colours emulation showed the focus ring,
  label border and desktop selection outline.

### 1.2 Keyboard and naming review (2026-12-29–30)

Targeted checks used Chromium 161.0.8219.4 with synthetic API responses.
The December 30 recheck used [59d008ecb](https://github.com/splattner/openzev/commit/59d008ecbba30968c8b93437a142c3bdf4a7e2e9) as the baseline.

| Finding | Decision and evidence |
| --- | --- |
| Edit and Delete could identify several bands. A flat band can retain hours and weekdays that billing ignores. | Use the effective schedule and distinguish remaining ties by rate or position. Two “Peak” actions identified 07:00–12:00 and 17:00–21:00. The confirmation named the selected band and tariff. Multi-version actions included the dates once in the accessibility tree. |
| A scheduled price change crowded its actions at 320 px. A 60-character name in the German coverage warning pushed the page 188 px beyond the viewport. | Let both actions wrap together and break the long name. The 320 px page then fit, including the warning. [Forced-colours emulation](https://developer.chrome.com/docs/devtools/rendering/emulate-css) showed the focus outline and tooltip border. |
| The empty list repeated **New Tariff**. Cancelling creation lost focus. | Keep one toolbar opener for writers. Cancel on desktop and Escape at 400 px returned to it. Clear old return targets on a scope change. |
| Loading lost focus and Tab skipped the one-row preview in the dialog. | Keep the loading button focusable and each table a named keyboard stop. Rapid Enter presses sent two preview requests before the pending state rendered. A synchronous guard reduced this to one and allowed a later retry. Moving to Back retained focus. Tab reached both same-named files in order. |

At 1440 px the 1080 px dialog fit seven standard columns including **Interval
(Swiss time)** and six daily-profile columns. At 400 and 320 px arrow keys
reached **Existing data** inside the table. No import was submitted.
Escape and browser Back returned to the scheduled change at all three widths.
The historical miss in §1.1 did not justify another announcement or delay.

On 2026-12-30, a check on the running application with synthetic data
confirmed a 7.92:1 selection marker on white and 6.83:1 on the history
row. At 1440 and 400 px, Tab reached all 16 Edit and Delete actions.
Escape and Back restored focus to both openers. The marker and Close
ring remained visible in forced-colours emulation.

### 1.3 Screen-reader evidence and outstanding human checks

On 2026-12-29 an English combined build including #529 and #690 (exact revision
unrecorded) ran on Debian 13 with Chromium 156.0.8078.159, GNOME Orca 48.1
and AT-SPI 2.56.2. The silent speech log recorded one name per Edit and
Delete action (12 per width) and the correct opener on all eight returns.
This was before the latest changes and does not establish what a listener heard.

On 2026-12-30, GNOME Orca 48.1 recordings from Chrome for Testing
161.0.8219.4 on Debian 13 identified each action once. One desktop Escape
returned focus to the tariff name without speaking it. This was before the
selected dates were added to the price actions. Human listening remains open.

Use a test manager at **1440 and 400 CSS px**. Give the current and scheduled
versions the same three bands. Use `Solarspitzenstromtarif_2026_Sonnenstunden_Montag_bis_Freitag`
for 00:00–07:00 and “Peak” for both 07:00–12:00 and 17:00–21:00.
Change one price in the scheduled version. Add an expired version with
distinct rates for the history check.

1. **Listen with a screen reader.** Record OS, browser, reader version and
   [mode](https://help.gnome.org/orca/commands_reading.html). Open the name
   with Enter, expand the next version and Tab through both versions and bands.
   Check each Edit and Delete is spoken once with its dates and, for the
   repeated band name, its hours. Check that Schedule price change and
   Duplicate identify the selected dates. Exit with Escape, repeat with
   Back, then repeat both from the scheduled change. Record focus
   and spoken words separately, especially after Escape at 400 px.
2. **Use a native [Windows contrast theme](https://support.microsoft.com/en-us/accessibility/windows/change-color-contrast-in-windows).**
   Open the change. Check desktop row selection and the hidden phone list.
   Check the thicker edge on the scheduled card and a selected history row
   at both widths. Tab from the title to Close and check its ring.
   Focus the long band's pencil,
   check the wrapped label and border, then press F2 and check focus remains
   visible. Repeat wrapping at 320 px and restore the previous theme.

## 2. Reading the inventory

Rules 1–12 of [§10.3](2026-10-ui-patterns-and-component-catalog.md#103-usability-rules)
apply to each screen below. Rule 2 requires dependent inputs, so it does
not apply to either overview, personal home with or without membership,
invoice detail, denied tariff access, Profile, system health or the guest
routes other than sign-in. Numbers identify findings or decisions that need
an explanation. Aliases share the destination's entry.

## 3. Community work

| Screen | Audience | Finding or justified exception |
| --- | --- | --- |
| Import history and wizard | Manager, viewer | 1, 8, 10, 12. Writers get one **New Import** in the empty state or beside filters. A filtered miss retains the toolbar. Tab reaches each file’s preview even with one row. Viewers can read protocols. Closing a protocol returns focus to its eye button when present. Keep **Delete imports** explicit to distinguish bulk deletion (5). |
| Tariff components | Manager, viewer | 5, 7, 10, 11, 12. One creation button for writers. Identify band actions by version and distinguish repeated names by schedule. Explain visible symbols, outline selection in forced colours and return focus to the opener. History can fold because it contains past prices and a chart (3). **Schedule price change** creates a version (5). See the [pilot](2026-10-tariff-split-view.md). |
| Overview | Manager | 9. Pluralize the invoice shortfall by billable population, assignment warnings by readings and conflicts by affected participants. Completed checks can fold to prioritize open work (3). |
| Energy balance | Manager | 12. Repeat the participant identity beside results so a previous selection remains identifiable while loading. |
| Participants | Manager, viewer | 5. Distinguish assigning a point from editing a person. Keep readiness explanations available to viewers. |
| Metering points | Manager, viewer, participant link | 1, 7, 10, 11. Remove decorative building icons and add the warning key. Keep the menu at least 5 px inside the viewport. Only management readers get quality links and hints, including in expanded rows. Assignment history can be long (3). |
| Metering chart | Manager, participant | 1, 2, 8. Label a sole participant meter as a value. Retain the selector for multiple meters or a community total. Associate the individual-readings hint with it. |
| Data quality and gaps | Manager | 4, 9. Localize absent assignments consistently in sorting, rows and gap details. A single gap uses the same dialog because it still needs the meter, holder, dates and next action (3). |
| Invoices | Manager, viewer | 5, 7. Approve, send and settle have distinct consequences. Keep action names and a step key on desktop, with words on narrow cards. |
| Invoice detail | Admin | 3, 12. Fold long calculation histories and repeat identity before confirmation to avoid acting on the wrong invoice. |
| Billing emails | Manager | 5, 7. Explain failures for visible deliveries only. Label retries because they can send mail. Attempt logs are secondary history (3). |
| Delivered documents and personal inbox | Manager, participant | 5, 7, 12. Keep document icons as a rule 7 exception to help readers scan mixed lists. The type and year remain visible because similar icons and document numbers can be ambiguous. Explain review and overdue symbols. **Download** distinguishes retrieval from issuing or notifying. |
| Reports | Manager, participant | 5. Name report actions because outputs serve different recipients. |
| Feasibility and price progression | Manager | 2, 3, 7. Filters precede results. Keep units and chart keys in view. Detailed assumptions can fold because they support the calculation. |

## 4. Community settings

| Tab | Audience | Finding or justified exception |
| --- | --- | --- |
| General | Manager | 12. A dirty marker locates pending edits on another tab. |
| People and access | Manager, viewer | 5, 7. Explain pending invitations. Name access grants explicitly because a contact need not have a login. |
| Billing and payment | Manager | 9. Preserve identifiers such as IBAN for exact copying. |
| Documents and emails | Manager | 3. Fold the long field reference and keep form labels visible. |
| Energy data | Manager | 7, 8. Explain capability warnings once per list. An unavailable connection action needs an adjacent reason. |
| Audit | Manager | 3. Technical filters and event payloads are lengthy diagnostic material. |
| Export and transfer | Manager | 5, 12. Name each operation and repeat the restore target and consequences to prevent data loss. |

## 5. Personal and public screens

| Screen | Audience | Finding or justified exception |
| --- | --- | --- |
| Home, My energy, restricted tariff link | Participant | 1, 3. Route to personal tasks. Keep diagnostics with the source. A denied link offers no management actions. |
| Home without membership | Account holder | 1. Explain who can grant access and offer the account destination. |
| My metering points | Participant | 7, 8. Show the keyed connection overview only for multiple sources. One source is already described on its meter. |
| Profile and Tokens & keys | Participant | 12. The selected tab names its panel. Keep credential types in creation actions (5) and the one-time secret visible until dismissed (3). Explain who can change a restricted email address (1). |
| Security | Participant | 5, 12. Name security operations and repeat the affected sign-in method before removal. |
| Sign-in and OAuth return | Guest | 1, 9. Keep registered provider names and protocol identifiers. Offer sign-in again after a missing code. |
| Forgot password, reset password, verify email, confirm email change, unknown route | Guest | 1, 8. Offer recovery or return navigation. A missing token cannot authorize submission. |

## 6. Platform administration

| Admin screen | Finding or justified exception |
| --- | --- |
| Overview and system health | 9, 12. Recent records identify individual invoices behind totals. Technical service names support diagnosis. |
| ZEVs and accounts | 5, 7. Explain IBAN and MFA symbols. Keep suspension and impersonation explicit because they change access. |
| All invoices | 5, 8, 12. Only deletable invoices get a named trash icon. Confirm the number, community and participant because numbers can repeat across communities. |
| Dynamic prices | 1, 8, 12. One heading and one creation action. Retain filter recovery and distinguish clearing prices from deleting a source (5). |
| Tokens & keys | 1, 8. Hide counts and filters until results exist. Keep active filters and **Clear filters** on a miss. Owners create credentials in their own account. |
| Audit, PDF templates, email templates | 3, 9. Fold long payloads and variable references. Preserve executable placeholder names. |
| Regional settings, features, OAuth | 9. Preserve literal formats, configuration keys and callback URLs for copying. Six English feature descriptions remain on main. See the recheck below. |
| Security, VAT and backups | 5, 12. Name policy changes, destination tests and backup runs. Effective dates distinguish identical rates. Repeat destructive targets for confirmation. |

Draft [#1584](https://github.com/splattner/openzev/pull/1584) still supplied
the six mappings on 2026-12-30. After integration, check all eight descriptions
on `/admin/system-settings?tab=features` as an administrator in each enabled
locale at 1440 and 400 px.

## 7. Shared behaviour

Use one [warning key](2026-08-ui-redesign-pdf-style.md) per affected list.
Filtering out the last issue or folding its disclosure hides the key.
The [metering contract](2026-03-metering-import-and-quality.md) adds
`has_period_assignment` to quality rows so a real holder named “Unassigned”
retains their name. Permissions, billing calculations and persistence are unchanged.
