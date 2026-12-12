---
name: ui-review
description: Review an OpenZEV screen, issue, PR or stack for UI conformance and usability. Use for UI, UX and design reviews or questions about how a feature feels in the running app.
---

# UI/UX review

Walk through the task as each affected role. Use screenshots of the running
app to show what users see and code to explain the cause. Distinguish broken
UI rules from places where the screen follows the rules but still confuses
users.

## Target

| Argument | Target |
|---|---|
| `123` | Issue or PR #123. For a tracking issue, every PR in its stack (`gh pr list --state all --search "<n>"`) |
| *(none)* | The current branch against the requested base (default `origin/main`), including local edits |
| a route or area (`/tariffs`, "metering points") | That screen as it is now, no diff |

State the target, revision, screens and roles. For a PR, inspect its actual
diff. For [local changes](../pr-review/SKILL.md#local-changes), focus on
`frontend/src`, including untracked screens and strings. Start with
`components/AppRoutes.tsx`, `components/Layout.tsx` and `i18n/locales/en.ts`
under that directory to map new routes, navigation and labels.

Verify that the running app matches the requested state. Record any mismatch
as a gap in coverage.

## 1. Read the guidance

Start with the feature spec for each role's tasks and the
[UI checklist](../../../docs/specs/2026-10-ui-patterns-and-component-catalog.md#review-checklist-pr-template-and-the-pr-review-skill).
Consult the relevant sections as you inspect the screen.

| Source | What it decides |
|---|---|
| [Component catalogue](../../../docs/specs/2026-10-ui-patterns-and-component-catalog.md) | §§4–6 containers and interactions, §8 forms, §9 actions, §10 labels, feedback, usability and money |
| [Management pages](../../../docs/specs/2026-04-frontend-management-page-design.md) | §4.1 shared components, §§7.1–7.3 layout and actions, §§7.6–7.7 translation and responsive behaviour |
| [Screen design](../../../docs/specs/2026-08-ui-redesign-pdf-style.md) | §5.3 quality bar and §15.3 page anatomy |
| [Community and access](../../../docs/specs/2026-03-community-and-access.md) | §9 routing, visibility and community scope |
| [User guide](../../../docs/user-guide/README.md) and [glossary](../../../docs/user-guide/15-glossary.md) | Established terminology, task instructions and previous screenshots |

For borderline cases see [ADR 0040](../../../docs/adr/0040-overlay-and-disclosure-pattern-rules.md),
[ADR 0032](../../../docs/adr/0032-one-visual-language-for-screen-and-documents.md)
and the [tariff pane](../../../docs/specs/2026-10-tariff-split-view.md).
Relevant precedents include #1133 for badges, #1125 for button variants,
#1063 for forms and disclosures, and #1081 for split views.

## 2. Plan the scenarios

Choose scenarios by the risk to the user's task. For a small layout fix,
check the affected screen at desktop and phone widths. For changes to
permissions or workflows, cover the relevant roles and failure states.
Plan only captures you will inspect.

Choose [demo accounts](../../../docs/user-guide/01-getting-started.md#demo-accounts)
for the affected roles. When access varies, include a read-only account and
one that should have no access. Use `mixed` for role changes across communities
and `newcomer` for first use without a ZEV.

- **States** — Capture the typical task and relevant edge cases such as
  first use, long lists, stale data, errors, loading or a disabled feature.
- **Viewports** — Check 1440 and 400px. Add 1024px where panes collapse.
- **Languages** — Start with `de`. Check long `fr` or `it` labels on busy
  screens and include any language specific to the change.
- **Interactions** — Include affected dialogs, panes, disclosures,
  confirmations and form validation in the plan's `steps`.

## 3. Capture

Check the [dev stack](../../../AGENTS.md) is running and seeded. Verify
`node --version` against `.node-version`. Write a plan using the
[capture script's examples](capture.mjs). Set `outDir` to a temporary directory
outside the checkout and run from `frontend/`.

```sh
node ../.claude/skills/ui-review/capture.mjs <scratchpad>/ui-plan.json
```

Each persona, language and forced-colours combination costs one sign-in.
The default limit is 40 per hour per IP. Use selectors that survive translation.
A failed step can still produce a screenshot.

Check each flagged shot in `report.json` against the scenario. Investigate
console errors, request failures, horizontal overflow and leaked keys.
Rule out failed selectors and expected validation responses. For keyboard
and focus behaviour, capture the result of Tab or Escape or inspect the
behaviour tests.

## 4. Look at every screenshot

Before looking for the cause in code, check each screen.

1. **First impression** — Can the user tell in five seconds what the page
   is for and which fact matters most?
2. **First action** — Where would this persona click? Does the most prominent
   control lead there?
3. **Emphasis** — Do the badges, buttons, colours and type draw attention
   to the right information?

Compare with a similar screen, such as the tariff pane for a record opened
from a list. Compare against the previous guide image for lost information
or actions. Flag stale [guide screenshots](../../../CONTRIBUTING.md#user-guide-screenshots)
for selective regeneration. Keep review captures separate.

## 5. Check conformance

Use the checklist in §1 and cite the applicable rule. Cross-check screenshots
against changed controls. For a quick search of the current branch including
local edits, substitute the requested base for `origin/main`.

```sh
git diff "$(git merge-base origin/main HEAD)" -G 'badge-|className="button|style=\{\{|<Drawer|<Tabs|FormModal|maxWidth|window\.confirm' -- frontend/src
```

- **Containers (§§5–6)** — Check where create and edit open, nested
  confirmations, unsaved changes and return to the same list state.
- **Actions (§9)** — Check the primary action, row menus, destructive
  confirmations and explanations for disabled controls.
- **Labels and feedback (§10)** — Look for repeated badges, ambiguous
  counts, colour-only distinctions, leaked keys and hardcoded strings.
  Check the applicable usability rules in §10.3.
- **Page and forms (§8, management pages §7)** — Check hierarchy, loading,
  empty and error states. Try an invalid submission and verify that values
  survive and the user can locate and correct the error.
- **Responsive and accessible (§12)** — Check page overflow at 400px, long
  translations, forced colours, tab order and focus after closing a layer.

## 6. Judge the experience

Use the screenshots to answer five questions for each affected role.

1. Can they find and interpret the figure they need, including units, period,
   freshness and whether it is measured, estimated or forecast?
2. Can they complete the task from the sidebar? Count the steps and identify
   dead ends, hidden prerequisites and missing guidance on first use or failure.
3. What can be removed or deferred without losing information or actions
   needed for this visit?
4. Are consequences clear before consent or deletion? Can anyone see private
   data or controls outside their role or community?
5. Do names, navigation, Back, close and deep links match the task and the
   user guide?

## 7. Triage

Group symptoms by cause. For a PR, distinguish regressions from existing
problems by comparing with the base.

- **Must fix before merge** — A new blocked task, misleading value, privacy
  leak, broken interaction, unexpected console or request failure, 400px
  overflow, untranslated text or breach of an applicable UI rule. Cite the
  rule or precedent and show the consequence.
- **Worth doing in this PR / stack** — The task works but takes unnecessary
  effort, such as an extra step or a confusing label.
- **Spec questions** — Where a rule is missing or produces a worse result,
  propose a change to the relevant section and say whether it blocks the PR.
- **Follow-ups** — Separate unrelated existing defects and larger redesigns.

Give each finding a screenshot name, the relevant code location when known
and one concrete fix. Briefly note patterns worth reusing.

## 8. The report

Draft locally and show the report in full. Include the key sanitised
screenshots where supported, otherwise describe the evidence by shot name.
Omit empty optional sections. Use *Incomplete* if the app is unavailable,
the revision is wrong or a missing scenario prevents a verdict.

```markdown
## UI/UX review — <target and revision>

**Verdict:** <Ready | Ready after the must-fixes | Needs another iteration | Incomplete>

<Two or three sentences: who the feature serves, whether they can do their
job, and the single most important change.>

### Scope
- Screens: <routes>
- Personas: <…> · Viewports: <widths checked> · Languages: <…>
- Screenshots: <n> shots · <main evidence by name>

### Task walkthroughs
| Persona | Task | Steps | Result |
|---|---|---|---|
| anna | See how much of her consumption is local right now | 2 | ✅ / ⚠️ <why> |

### Must fix before merge
1. **<Claim>** — `<screenshot>` · `path/to/file.tsx:42` · <rule>
   <What the user experiences.> → <Proposal.>

### Worth doing in this PR / stack
- **<Claim>** — `<screenshot>` · <rule> → <proposal>

### Spec questions
- **<Spec §>** — <what the spec says, what happened, proposed change>

### Follow-ups
- <Issue and consequence>

### What works well
- <…>

### Validation
- Captured: <command, plan file> — <n> shots, <n> flagged by the report
- Looked at: <which shots were read>
- Not checked: <honest blind spots: personas, states or interactions not covered>
```

## 9. After the report

Restore changed demo data and settings and say what was restored. Posting,
opening issues and fixing findings each require permission. If asked to fix
a finding, change the appropriate layer of the stack, repeat the affected
scenarios and update the report with before and after evidence.
