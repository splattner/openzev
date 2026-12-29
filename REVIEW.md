# Reviewing openZEV changes

Start with the problem the change should solve. Before handoff, look at the
final diff and try to make the changed behaviour fail. For a bug fix, check
that the original case fails before the fix and works afterwards. Look for
the same mistake in other paths the change affects.

## How much review does this need?

Choose by the worst credible outcome.

- **Routine** — For prose or copy, verify the claim, links and translations.
  Check generated output against its source. A correction to a production
  configuration example can still affect a deployment.
- **Product change** — Follow one real user task through the affected layers.
  Check a failure or boundary case and the test that would catch a regression.
- **High impact** — For changes to billing, access, stored data, message
  delivery, CI or releases, trace a failure through to its consequences.
  Show the maintainer which decision needs human judgement, what evidence
  supports it and what a revert would leave behind.

## Where mistakes have consequences

Use only the questions relevant to the diff.

- **Billing and metering** — Do preview and generation agree? What happens
  when a price changes [during one reading](backend/invoices/test_dynamic_reading_coverage.py)
  or a Swiss clock change repeats an hour? Do rounding and partial credits
  reconcile with the issued invoice?
- **Accounts and ZEVs** — Check both an allowed and a denied request at the
  API. Can a participant see another participant's data? When someone switches
  community or signs out during a request, where does the result end up?
- **API and UI** — Follow the response through the serializer, TypeScript
  type, query cache and screen. After a write, do lists and details agree?
  Does invoice action visibility match the backend's role and state checks?
  For UI changes use the [UI checklist](docs/specs/2026-10-ui-patterns-and-component-catalog.md#review-checklist-pr-template-and-the-pr-review-skill).
  Does every changed guide screenshot illustrate a change in this PR?
  Apart from a new feature's short entry, does each added or edited user guide
  sentence tell readers something they can't see on the screen? If not, remove it.
- **Jobs and stored data** — Can a retry duplicate a write or
  [resend mail after an audit failure](backend/inbox/test_document_email.py)?
  Can a migration run on both an empty database and one with several ZEVs?
  How would an operator recover changed records or reconcile a sent invoice?
- **Build and deployment** — Check what runs for a fork, which credentials
  it can use and which image or configuration reaches a live installation.

## What to report

Lead with the number of blockers, including zero. Give each finding a changed
line, the input or state that triggers it, and the observed or traceable
consequence. Group instances with the same cause. Skip style preferences,
duplicate lint output and unrelated cleanup. Keep suspected vulnerabilities
[private](SECURITY.md).
