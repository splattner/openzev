# Invoice Management

## Billing Work by Period (Overview)

The manager **Overview** lists open billing periods oldest first. Each card
shows the next action and any warnings.

With read-only access, follow the period card’s link to inspect the records
that need attention. Generating or sending invoices requires write access.

![Manager Overview](screenshots/02-dashboard.png)

- **Gold** flags corrected readings, data gaps, outdated drafts, charges
  without a recipient, overdue payments and participant validity issues.
- **Red** flags failed deliveries, tariff or pricing issues, unassigned readings and
  generation conflicts.

Open **Period details** to see what’s missing.

- **Readings** — Up to three metering point IDs with separate counts of missing
  and partial days. Each entry shows the first and last dates with gaps.
  Days in between can be complete.
  Choose **Fix metering gaps** to check the exact days.
- **Tariffs** — Up to four date ranges with missing coverage or incomplete pricing.
- **Invoices** — Up to three participants who still need an invoice.

Longer lists show how many more entries there are. Use the card’s action or
warning link. Other available actions are linked in **Period details**.
Expand **Checked and complete** to review passed checks.

Metering warnings show separate counts for **missing days** (no readings)
and **partial days** (too few readings or mixed intervals). Open
[Data Quality](06-metering-analysis.md#how-gaps-are-detected) to check the dates.
Missing readings alone do not prevent generation. **Mixed intervals block
billing** until all consumption and production readings used for the period
have the same interval.

**Current billing period** appears below the cards unless an invoice alert
puts that period among the open tasks. Meter, tariff and missing invoice
details appear only after the period ends. **Completed periods** lists past
periods newest first. Choose **Open invoices** beside the relevant dates.

Generation stops if a required dynamic price is missing. Check static tariff
coverage before generating invoices. A static energy tariff with no price bands
bills zero.

If locked invoices overlap the period, the card links to them. Paid monthly invoices
can block a new quarterly bill. If a draft extends beyond the period,
regenerate its full period or delete it.

For [statutory feed-in premiums](07-tariff-configuration.md#feed-in-with-a-statutory-premium),
the card lists the problems it finds. If readings and prices both need attention,
the button opens reading imports first.

- A finished month may belong to an open quarter. Missing prices block billing for the affected exports.
- If both prices are missing, check the [BFE publication page](https://www.bfe.admin.ch/de/referenz-marktpreise) after quarter-end. If an announced target has passed, check for delays. Without a confirmed time, openZEV lists both missing prices at quarter close.
- If one price is missing or an import failed, ask an administrator to check that source. The last failure may concern an earlier quarter. Stored prices remain available.
- While billing with BFE quarter-hour prices is disabled, you cannot generate or approve invoices that use them.
- If readings are too coarse, open **Import meter readings** and obtain the original 15-minute values for consumption and production across the ZEV. Include meters with no participant assignment. Splitting hourly values cannot recover actual quarter-hour exports.
- If settlement is unconfirmed, check the payment agreement and allocation with the producers before [confirming the tariff](07-tariff-configuration.md).

A period stays open while it has draft or approved invoices, or while a
participant who was a member for even one day still needs an invoice.
For example, sending the meter holder's invoice leaves generation open for
another member who receives a share of that meter. A cancelled invoice can
also leave its participant needing a replacement. Approval, sending and payment
track the period's existing invoices, so a fully sent period can still show an
outstanding payment or a failed delivery.

A community created mid-period has no partial first period: billing periods
align to the calendar, so the first billable one starts at the next aligned
boundary after the community's start date.

Three "nothing to do right now" states look similar but behave differently:

- **First run** — a community without participants or meters sees a setup
  checklist or, if invoices need work, a setup link alongside the period.
  Overview keeps payment links and unbilled charges visible even after a
  change of billing interval.
- **Awaiting first period** — participants and meters exist, but the first
  billing period has not ended yet. Missing meter assignments, a blank
  IBAN and a missing issuer (or an issuer without a full address) still show
  as warnings above the waiting message.
- **Caught up** — no ended period needs you right now (nothing waiting at
  draft/approved, every eligible participant invoiced); Overview shows a quiet
  **No billing work needs attention** message and keeps completed periods collapsed below it.

If the community has meters but no active participant holds a current meter
assignment, Overview links to meter assignment. Without meters, it links to
adding one. You can still generate invoices. A missing IBAN, and a missing
issuer or an issuer without a full address, stay visible beside normal period
work without blocking generation. The setup warning links to
[ZEV settings → People & access](02-zev-setup.md#people-and-access-tab).

The approval step flags missing issuers and addresses that need correction.
It shows up to three recipient names and counts any others. It also counts
drafts that still use a previous bank account. Regenerate them to use the new one.

The period card tells you how many billable participants still need an invoice.
Invoice alerts appear in the matching period card: unresolved failed invoice
emails (a later successful retry clears the item) and overdue sent invoices.
Alerts without a billing period, including participant validity endings that
still hold meter assignments, appear under **Community notices**. Tariff
coverage, metering gaps, unassigned readings and setup state are already
covered by readiness steps or setup guidance.

### Charges section and step

Below the invoice table, the **Charges** section lists the period's one-off
charges and, until an invoice of the period is approved, offers **Add charge**.
Scroll the charges table sideways to see more columns.
With at least two charges, click a column header to sort. **Paid by** groups
all-participant charges first, then orders selected bearers alphabetically by
name in the current language. Missing participant names use their IDs.

When the community has [one-off charges](07-tariff-configuration.md#one-off-charges)
in a period, the period card gains a **Charges** step between generating and
approving. It flags drafts with outdated charges and names charges nobody can
be billed for. Choose **Review invoices** to check stale drafts. Regenerate
them if the membership dates still apply.

## Participant View: My Documents

**My documents** (`/me/documents`) is where a participant finds everything the
community has delivered to them, invoices included, newest first, in the same
table as the other lists: sent invoices, credit notes, annual statements,
tax overviews, tariff overviews, the participation contract, and notices
from the operator. Each row shows the type, the year, the delivery date and a
**Download** button. Use the type tabs, the year filter when documents span
several years, and the community filter when you take part in more than one.
Switching communities clears an unavailable year. If the selected type has no
matches, use **All** or **Clear filter** to show all types. On a phone the tabs
wrap above the document cards.

![Participant My documents](screenshots/08l-my-documents.png)

An **invoice** row shows its total and, where a credit note was set against it,
the amount due beneath it, and whether payment is **due**, **overdue** or
**paid**. A **credit note** row shows its amount, what is left of it, and where it
was set against an invoice. These figures are read from the invoice or credit
note, so they stay current; the PDF is the copy that was sent and does not
change. An invoice appears once it has been sent (drafts and approved invoices
that haven't gone out yet stay with the operator), a credit note once its PDF
exists. There is no separate page for one invoice: the PDF carries the details,
and an old link to an invoice or to the former **My invoices** page takes a participant here.

- A document is a **copy of what was delivered**. Opening an invoice here shows
  the document you were sent, even if the invoice PDF was regenerated later.
- Documents do not expire and are not removed when you leave a community: a
  former participant can still open what was delivered to them.
- A **document delivered before your account was linked** appears as soon as it
  is linked.
- A document that was replaced by a newer one (an annual statement issued again)
  stays listed, marked **Superseded**. A sent invoice that was cancelled stays
  listed, marked **Cancelled**. A notice the operator **withdrew** disappears from
  your list.

## Checking supply and demand prices

Multiply the local kWh by the weighted price on each line. Display rounding
can cause small differences. Ask a manager to check a date or total privately.
Managers can open the invoice, expand **Verify local prices by quarter hour**
and choose a day. The check uses the saved calculation, even after a tariff
change. An empty day has no local trades.

Review buyers and producers together after corrections. Replace eligible
unpaid invoices or regenerate drafts. A settled payout stays unchanged.
Compare the issued and recalculated totals, including exports. For example,
CHF −1.78 minus CHF −2.27 leaves CHF 0.49 with the ZEV until you reconcile
it manually. Keep the review open. Delivered copies stay unchanged.

## Invoice Lifecycle

Invoices progress through a controlled workflow:

```
Draft → Approved → Sent → Paid
```

- **Draft** — just generated; can be reviewed, approved, regenerated or deleted.
- **Approved** — locked; can be emailed or marked as sent. Its amounts can no
  longer change.
- **Sent** — emailed (or marked as sent); can be resent, receive payments and
  be marked paid. A sent invoice that has received part of its total shows
  **Partly paid**.
- **Paid** — the payments cover the total; only its PDF can still be
  regenerated.
- **Cancelled** — removed from the active workflow. A cancelled invoice does
  not count as generated for its period: its period card still asks you to
  generate a replacement. Cancelling is available through the API only — there
  is no cancel button in the UI, and an invoice with payments cannot be
  cancelled.

The platform invoice list shows **Data review** separately from the invoice status:
it flags a review need.

Once an invoice has been approved it keeps its number for good: if it is
cancelled later, generating the period again creates a new invoice next to it
instead of replacing it, so no invoice number ever goes missing. Only a draft,
or a cancelled invoice that was never approved, is replaced or can be deleted
by a manager. Admins can delete other invoices too, except one that has
received payments or has a credit note issued for it.

Approval freezes the issuer and recipient details and discards the draft PDF.
Use **Generate PDF** to view the approved document. Emailing generates a
missing PDF automatically. **Mark sent** records manual delivery without
generating a PDF; you can generate it afterwards. Later address or bank-detail
changes do not change the approved document.

## Billing Hub (Invoices · Payments · Emails)

The sidebar entry **Billing** (`/billing/invoices`) opens the invoice-first
billing hub. Its tabs are routes — each is directly linkable:

- **Invoices** (`/billing/invoices`) — the period-based invoice view (below).
- **Payments received** (`/billing/payments`) — import bank files and
  [assign the payments](#importing-payments-from-the-bank) that could not be
  booked automatically.
- **Emails** (`/billing/emails`) — filter approved, sent and paid invoices by
  delivery status, [view attempts](#email-history) and retry failed deliveries.

![Email delivery and retries](screenshots/08e-billing-emails.png)

What the community has delivered to its participants has its own sidebar entry,
**Documents** (see [Delivered documents](#delivered-documents)).

The yearly whole-ZEV annual-statement ZIP is on **Reports** (see
[Reports: Annual Report, Statements and Tax Overviews](#reports-annual-report-statements-and-tax-overviews)).
The former `/billing/statements` address redirects there.

The per-period work cards live on **Overview**. The running period is separated
as **Current billing period**, with a note that it is still open, and never exposes readiness actions. Ended periods with
open work remain visible as cards; fully completed ended periods are collapsed.
The primary action follows the backend-selected next step. **Open invoices**
deep-links into Billing with that exact period preselected
(`/billing/invoices?period_start=…&period_end=…`). Periods from an earlier
billing interval keep their exact entries after a switch, so a January monthly
invoice stays reachable next to its Jan–Mar quarter.

The former `/billing/periods` bookmark redirects to Overview (see the
[screenshot above](#billing-work-by-period-overview)).

The card action opens the workflow that needs attention, such as metering
quality or tariffs. **Open invoices** opens that period's invoices.

If an approved invoice shows **Delivery unknown**, choose **Review delivery**
and [check whether it arrived](10-email-configuration.md#delivery-unknown)
before sending it again.

## Delivered documents

The **Documents** page (`/documents`, in the sidebar right after **Billing**) answers "did Anna get her statement?". It lists
every document delivered to the selected community's participants — with the
participant, the type, the delivery date, who delivered it, and a **No account
yet** badge for a participant who has no linked account (they will see the
document once an account is linked). Filter by participant, type and year;
**Download** opens the exact delivered file.

![Delivered documents](screenshots/08k-delivered-documents.png)

Invoices arrive here by themselves when they are sent, by email or by
**Mark as sent**. Everything else you deliver on purpose:

- **Upload document** — send a static `.pdf` to all or selected current participants.
  People who join later do not receive it. The default limit is 10 MiB and 500 pages.
  Export an unsigned copy without encryption, forms, scripts, multimedia or attachments.
  Use direct page links, absolute HTTP or HTTPS addresses or email links.
  If delivery is unconfirmed, clear the filters and wait for **Documents** to refresh.
  Check again before retrying. Sending the same file twice creates two deliveries.
- **Issue documents** — issue an **annual statement** to each participant with
  a sent, uncancelled invoice whose billing period falls entirely within the
  selected year. Producers with feed-in or local energy credits that year can
  receive a **tax overview**. The **tariff overview** shows the tariffs valid on
  the date you choose (today by default) for current participants. Wait until
  billing is final before issuing annual documents. Issuing a statement or
  summary again for the same year, or an overview for the same date, marks the
  previous copy as **Superseded**. Overviews for different dates stay current
  side by side, so you can issue next year's prices without replacing this
  year's.

Retrying a failed recipient lookup keeps your draft and sends nothing.
**Remove unavailable recipients** keeps everyone else selected.

The year and recipients in an open form stay selected overnight.

Participants with an account always get a notification in the app. Both dialogs
also offer **Also notify participants by email**, off by default: it sends a short
email with a link to **My documents** and no attachment, and the result says how
many emails were queued and how many participants were skipped because they have
no email address. The text of that email is edited by admins under **Platform →
Templates → Email templates**.

Even if an email is skipped or its queue status is unknown, the document is
already in **My documents**. Repeating the upload or issue can create a duplicate.

- **Withdraw**, beside **Download**, takes an uploaded notice back from participants (for example sent
  to the wrong person). The record and the file are kept and the row stays here,
  marked as withdrawn. Invoices, statements and the other issued documents are
  corrected by issuing again, never withdrawn.
- **Deliver contract to inbox** — in the action menu of a participant on the
  **Participants** page. It delivers the participant's latest issued contract; it
  is never automatic, because the contract is also issued whenever you download
  it to preview or print it. If no contract has been issued yet, download it
  first.

Viewers can review delivered documents and download the files. Only users with
write access can upload, issue, withdraw or deliver documents.

## Period-Based Invoice View

The **Invoices** tab shows one billing period at a time. You move between
periods, and within a period you can narrow the list to one workflow stage or
to the rows that need attention.

### Period Navigation

The command bar at the top of the tab shows:

- The **period name** — `September 2026` for a monthly period,
  `July – September 2026` for a quarter. Hover it to see the exact dates; click
  it to pick one of the recent periods, each listed with its dates.
- **‹** and **›** buttons on either side to step to the previous and next
  period.
- On the right, the period's **batch actions** (see
  [Row and Batch Actions](#row-and-batch-actions)).

![Invoice period overview](screenshots/08-invoices.png)

A range that is not one whole billing period of the community (for example
from an old bookmark, or an invoice's month after the community switched to
quarterly billing) shows its dates with a warning badge, **Not a billing
period**, and a notice above the table. Its invoices can still be approved,
sent and paid, and their PDFs regenerated, but this page creates no invoices for such a range: the notice's button
(for example **Show July – September 2026**) opens the whole billing period
around it, and **‹** / **›** step to the nearest whole periods.

The period is automatically set based on the selected ZEV's billing interval.

**How the period is chosen and kept consistent:**

- By default, openZEV shows the most recent **completed** billing period in Swiss time.
  Selected periods stay fixed. If you are entering
  a payment or editing a charge, the default waits until you close the form.
- **New community:** with no completed period yet, the page opens on the
  community's **first aligned period** instead of an empty one.
- **Deep links:** opening a link that carries a period (`?period_start=…&
  period_end=…` — from an Overview period card, an attention item, or your own
  bookmark) shows that **exact period**, including historical periods from an
  earlier billing interval after a switch. Ranges that would start before the
  community existed are ignored: the page opens the default period and puts
  it in the address bar.
- **Boundary:** **Prev** stops at the community's earliest billable period;
  the preset menu offers nothing older. After switching billing intervals,
  already settled periods (fully paid under the previous interval) stay
  closed and link to the invoice that already settles them instead of
  offering Generate, while partly overlapping locked invoices surface as a
  generation conflict with a link to the blocking invoices.

Changing period, community or account clears both search and the workflow filter.
Choosing a period preserves unrelated URL parameters. Reload and browser Back
read the period from that URL. Switching community keeps the period you were
looking at where it can. If the billing interval differs, you land on the period that
contains the end of the previous one (September in a monthly community becomes
July – September in a quarterly one, and back), and a period before the
community's start falls back to the default. A failed refresh retains the loaded period rows with
**Retry**.

### Period Overview Table

The table shows everyone who was a member during the period. Members without
meters can receive shared energy or fees, or a zero-amount draft if no charges apply.
If membership dates later move outside the period, you can still open the existing
invoice and manage delivery or payment. A draft outside membership dates
appears under **Issues**. Choose **Review draft**, then correct the membership
dates or delete the obsolete draft. **Approve all** stays hidden until you
resolve these drafts.

| Column | Description |
|---|---|
| **Participant** | Current participant name, invoice link and relevant participation dates. Meter locations distinguish several participations held by the same party. Problems appear below the name. |
| **Progress** | Metering data → Invoice → Approved → Sent → Paid. Checks show completed steps, spinners show pending work, and red warning marks show problems. |
| **Amount (CHF)** | The invoice amount; *-* without a live invoice. |
| **Actions** | The next step and **More**. Viewers and managers of disabled communities retain **Review conflict**, **Open PDF** and **View email history**. |

- The table shows current participant names. The PDF keeps the recipient as
  billed. **Joined** and **Left** indicate changes during the period.
- The invoice number opens details and retains the period for return navigation.
  Rows without an invoice show **Not created** or **Creating invoice…**;
  cancelled invoices retain their link and show no billed amount. When an
  invoice was cancelled and the period generated again, the row shows the new
  invoice and **Replaces OZV-00014 (Cancelled)** beneath it, linking to the
  cancelled one.
- Problems list each affected meter with its missing and partial days,
  an overlapping invoice that blocks
  generation (an issued one, or a draft reaching past the period),
  a failed PDF, a failed email, an email whose delivery is unknown, or an approved invoice whose participant has no
  email address (deliver it yourself, then **Mark as Sent**). The metering step
  shows when a participant has no assigned meters in the period. Only the holder's
  row lists a shared meter and its gaps. If the meter switches
  from **Personal** to **Community**, the row counts it once and adds up the
  gaps from both assignments. After a transfer, each holder's row
  checks only their assigned days.
- **Already billed** means one or more sent/paid invoices cover the period,
  for example monthly invoices collectively covering a quarter. No new invoice
  is needed. The link opens one related invoice.

On narrow screens each row becomes a card: name and amount (with *CHF*)
first, then the progress and the actions.

### Empty State

When the period has neither active participants nor existing invoices, the page links to:

- **Participants** — to add or check participant records.
- **Metering Points** — to check metering-point assignments.
- **Tariffs** — to configure pricing.

## Row and Batch Actions

Each row shows its next step as an outlined button — **Generate invoice**,
**Approve**, **Send Email** or **Mark Paid**, depending on the status. If one
other action is available it appears as a button. If several are available they
appear under **More**.

| Status | Next step | Other actions |
| --- | --- | --- |
| *(none)* / Cancelled | **Generate invoice** / **Generate again** | Delete invoice (cancelled), Open PDF, Generate/Regenerate PDF |
| Draft | **Approve** | Regenerate invoice (or Review conflict / View covering invoice, see below), Delete invoice, Open PDF, Generate/Regenerate PDF |
| Approved | **Send Email**, or **Review delivery** while it is unknown whether an email arrived | Mark as Sent, Open PDF, Generate/Regenerate PDF |
| Sent | **Mark Paid** / **Mark rest as paid** | Record payment, Open PDF, Generate/Regenerate PDF, Resend Email |
| Paid | — | Open PDF, Generate/Regenerate PDF |

**More** groups invoice actions first, then PDF and email actions. **Open PDF**
appears once the invoice has a stored document.

Admins also see **Delete invoice** for approved, sent and paid invoices without
payments or credit notes. A cancelled invoice that had been approved offers no **Delete
invoice** to managers: it stays on record with its number.

When a period has several rows, search by name, invoice number or missing
meter ID. For participants with several rows, you can also search by meter
location. Words can be in any order. For example, `muller 014` finds
Müller’s invoice `OZV-00014`.

Combine search with **Drafts**, **Approved**, **Sent** or **Issues**.
**Issues** lists rows with problems, including approved invoices without an
email address and paid invoices with corrected readings. Its count stays
visible while problems remain, even when selected.
Choose **All** or select the active filter again to keep only your search.
If the filter hides every match, **Show matching rows** does the same.
**Show all rows** clears both.

Counts and **batch actions** cover the whole period, including hidden rows.
The filled button shows the recommended action and its scope, such as
*Approve 4 invoices*. Other actions appear beside it or under **More batch
actions**. **Send all** counts approved invoices with an email address.
It stays disabled while any delivery is in progress or being checked.
The row’s **Send Email** stays disabled during its own delivery check.

**Download all PDFs** includes the available PDF for each period row. If a
replacement has no PDF yet, the ZIP skips that row. Open the original invoice
from the replacement row to download its PDF separately.

### Export invoice lines as CSV

In **Billing → Invoices**, choose a period and select **Invoice lines (CSV)**.
The file covers each participant’s latest invoice for those dates, including
drafts, regardless of filters. It uses current participant names, which may
differ from the PDF. Cancelled invoices, earlier versions and separate credit
notes are excluded. Credits on the invoice keep their sign.

This snapshot excludes payments and invoice-level rounding. Registered VAT
is added to the invoice separately. Inclusive VAT is already in the relevant
lines. Line amounts may therefore add up to a different sum than the invoice total.

Import as UTF-8 with commas and decimal points. Set identifiers and invoice
numbers to **Text** to keep leading zeros. Text that resembles a formula may
start with a protective apostrophe.

Select **Retry** if invoice generation times out or the overview reports
incomplete data. Once the refreshed overview has complete line data, you can
export the period’s current invoices even if some replacements never arrived.

### Export billed electricity costs as Excel

Admins, managers and viewers can download **Electricity costs (XLSX)** under
**Reports → Annual documents**. Use the selected year or choose **Custom period**
for dates such as 1 July to 30 June. For the current billing period, use
**Billing → Invoices**. Look under **More batch actions** if the button is hidden.
The workbook covers the whole community regardless of filters.

- **Billed electricity costs** includes sales, feed-in and one-off charges.
  Do not bill amounts collected separately a second time. Match assignments
  and current meter labels to your tenancy records. Review overlapping bills
  and **Of which unallocated** before using totals. Several consumption meters,
  a meter replaced during the billing period, gaps or conflicting assignments
  leave the full amount together for manual matching. A separate production
  meter does not: its revenue and fees are part of the consumption meter's row.
- Filter **Periods** by billing dates. Only whole issued, uncancelled bills count.
  A bill spanning two years is excluded from both annual totals. Choose a range
  containing the entire bill to include it. Filters leave totals unchanged.
- Check **Reconciliation** for excluded bills and credits. A CHF 15 credit reduces
  the original CHF 100 bill to CHF 85 even if issued later. It appears in the
  later period at zero. Credits change CHF only. Payments and refunds do not
  change billed costs. Keep your closing copy to compare later corrections
  and cancellations against it.

## Generating Invoices

1. Navigate to the desired billing period.
2. Check the **Issues** filter (shown only while there are issues) — ensure metering data is complete for the participants you want to invoice.
3. Click **Generate invoice** on one row or use the batch action. Check both
   counts first. *Generate 1 invoice and replace 2 drafts* recalculates both
   drafts and assigns new invoice numbers. To keep the drafts, generate the
   missing invoice individually.

Each queued row shows *Creating invoice…* until its new invoice arrives.
During that time you cannot approve or delete that draft from the list,
and batch generation and approval are disabled.

The page watches for queued invoices and their PDFs for up to 90 seconds,
including while the worker has not created any invoices yet. If processing
takes longer, select **Retry** to check the result before generating again.
Changing period or community stops watching the previous period.

The system calculates energy allocation and applies tariffs, creating a **Draft** invoice.

Consumption and production readings in a community must use the same interval
for the whole billing period. Statutory feed-in premium billing requires
quarter-hour readings. Daily totals match production and consumption across
the whole day, even if they occurred at different times. Static tariffs use
the rate at the reading start for the entire interval. Use finer readings
to distinguish time bands or match simultaneous use.

For older hourly imports, see
[Repairing older hourly imports](05-metering-import.md#repairing-older-hourly-imports).

Concurrent generation requests for the same participant run in sequence.
The regeneration rules below apply to overlapping billing periods.

Price-source and settlement errors offer **Review tariffs**. Incompatible
premium readings offer **Import meter readings**. Processing timeouts offer a status
refresh. A batch with a known [dynamic pricing problem](07-tariff-configuration.md#reading-a-dynamic-tariffs-price)
is stopped before it is queued.

### Regenerating an Existing Invoice

While an invoice is a **Draft**, **More → Regenerate invoice** replaces it with a
freshly calculated one. Use this after correcting metering data or tariff
configuration. Approved, sent and paid invoices are locked and cannot be
regenerated. When another invoice blocks the regeneration (an issued one, or a
draft reaching past the period), the menu offers **Review conflict** instead;
when sent or paid invoices of other periods already cover the period, it offers
**View covering invoice**.

Regeneration keeps one-off [charges](07-tariff-configuration.md#one-off-charges):
they are stored separately and added to the new draft again.

> **Tip:** You can generate invoices even when metering data is incomplete, but totals may be inaccurate. It is best to resolve missing data first.

### Metering corrections on issued invoices

A committed metering correction (or an import deletion) never rewrites an
invoice — amounts, PDFs and delivery records stay as issued. Instead the
affected invoices stay in the **Issues** filter. Their metering step under
**Progress** shows a red exclamation mark. **Review corrections** under **Actions** opens the invoice's evidence and
available resolution action. Managers and viewers see source evidence (delivery
ID or CSV filename, changed intervals) on the detail page. The **Overview** readiness
check gains a **Data corrections** step linking to the period's billing page.

The arrow-marked **Open import protocol** link opens the source import's
[recorded reading changes](05-metering-import.md#recorded-reading-changes),
with the affected dates as context. It still shows the whole import's retained
history. Reviewing it does not clear the invoice's flag.

| Invoice status | What to do |
| --- | --- |
| **Draft** | **Regenerate invoice** creates a new draft using the corrected values, after confirmation. |
| **Approved / Sent** | With no payments, **Create replacement invoice** cancels the original and creates a new draft in one confirmed operation. A sent invoice with payments needs **Correct invoice → Reverse the invoice** first. |
| **Paid** | Use **Correct invoice → Reverse the invoice**, then **Create replacement invoice**. Payments and partial credits leave the review flag open. |

Finish corrections before [removing a departed participant’s contact details](03-participant-management.md#removing-contact-details-after-departure).
Afterwards you can still view the original invoice, but you cannot preview
a new calculation, regenerate the invoice or create a replacement.

Before **Regenerate invoice** or **Create replacement invoice**, the detail page
shows the expected total and energy changes using current readings and tariffs,
beside the button on wide screens and above it on phones. The current amount,
expected amount and signed difference are plain text; an unchanged amount is
shown only once. A shift between local and grid energy
is shown in one line; other energy changes show old and new quantities. The source
import link remains below the action. Loading or failed calculation prevents
submission; a failed preview offers **Retry**, with **Review tariffs** for price-source
errors. This preview changes no invoice or invoice number. Confirmation calculates
again, so changes made in the meantime can affect the final result.

A flagged draft's stored PDF is labelled **Stored PDF – changes not yet included**.
An issued invoice's PDF is labelled **Issued invoice – original**: it remains
the document that was issued. Cancelling or failing a recalculation keeps that
context visible; the successfully recalculated draft no longer has the pending-changes label.

The issued original stays in the records with its original amount and PDF. For an
unpaid replacement, a calculation failure leaves it valid. The replacement opens
for review before approval or sending. Its result message compares the old and
new amounts as plain text, explicitly notes an unchanged amount, and lists changed energy
totals. Viewers
and managers of disabled communities can inspect the evidence without write actions.

Full reversal is available for a positive invoice with uncredited payments
or applied credit. If neither remains, the flag stays open for review.
Zero invoices and payouts cannot be reversed.

Participants see the review flag on their own sent and paid invoices,
without internal import evidence or management actions.

## Reviewing Invoices

Click the underlined invoice number in the **Participant** column to view the invoice detail page.

### Invoice Detail Page

Use **Copy** beside **Payment reference** to match a payment. It removes spaces
and keeps leading zeros. In the PDF, the reference appears only on the QR slip.

![Invoice detail page](screenshots/08b-invoice-detail.png)

The detail page also offers the next invoice action: **Approve** for a draft,
then **Send email** for an approved invoice. Only one workflow step is offered
at a time, aligned to the right like the correction action; sent invoices keep **Mark Paid** in the payments card. While email
is queued the send button stays busy; a failed delivery leaves it available
again with a visible error. Open corrections take priority over these ordinary
actions. Read-only users and managers of disabled communities receive no write
actions; opening the PDF remains available.

If a stored PDF cannot be loaded, **Retry** loads it again without regenerating
the invoice. Read-only users receive no instruction to generate a document.

The page header names the invoice and, next to the recipient and the billing
period, its current **status** as plain text: draft and **Partly paid** in dark
gold, approved, sent and paid in green, and **Cancelled** in red error text
(a participant sees whether payment is due, overdue or paid
instead). The invoice PDF itself no longer prints
a status line; only a draft or cancelled document carries a plain **Draft** or
**Cancelled** marking. Below it, two rows of figure tiles summarise the invoice the way its
PDF does:

- **Total CHF** (the dark tile) — the final invoiced amount.
- **Subtotal CHF** — amount before VAT.
- **VAT CHF** — the VAT recorded on the invoice. For a VAT-registered ZEV,
  the PDF shows a supplies subtotal when it lists a producer settlement or
  pass-through expense separately after VAT. This breakdown follows the VAT
  base stored on that invoice. Credit notes also use the original VAT.

If your registered ZEV has drafts from before the feed-in VAT change,
regenerate those with feed-in before individual or bulk approval. Approval
alone does not apply the current [billing rules](08-billing-allocation-explained.md#rounding-and-vat).

When the ZEV rounds to 5 Rappen ([setup](02-zev-setup.md#rounding-to-5-rappen)),
the total tile notes the rounding it contains, for example *incl. rounding
CHF -0.01*.

**Payments** (managers and viewers) — what has been received for the invoice:
the amount received and still outstanding, and one row per payment with its
date, amount, note and who recorded it. On a sent invoice, managers see
**Record payment** and **Mark Paid** here (see
[Recording payments](#recording-payments)). Participants see the invoice's
status, not the payment rows.

**Energy totals:**

| Metric | Description |
|---|---|
| Local kWh | Energy consumed from local (solar) production. |
| Grid kWh | Energy drawn from the external grid. |
| Feed-in kWh | Energy fed back into the grid. |

**The invoice document** — the stored PDF itself is embedded below the figure tiles in a full document viewer (the same file the participant receives by email). It contains the line items, grouped by **tariff category** (e.g. Energy, Fee),
with each line's type, description, quantity, unit price (CHF), and
total, plus a subtotal per group. If no PDF has been generated yet, the page shows a **Generate PDF** button instead (managers and admins only — a participant sees a plain document-unavailable message, since the API rejects their generation attempt); the viewer appears once the document exists.

> **Note:** Invoices cannot be edited directly. Correct any underlying data
> and regenerate the draft. If a participant joined or left during the period,
> check older drafts for [monthly or yearly fees](07-tariff-configuration.md#fixed-fee-tariff)
> covering extra months. Regenerate affected drafts before approval.
> Issued invoices keep their original amounts.

## Approving Invoices

Approval locks an invoice and signals that it has been reviewed.

1. Find the draft invoice in the period overview.
2. Click **Approve** on the row or invoice detail page. Click **Approve all**
   to approve the period's drafts.

You can switch views while a single approval finishes. You’ll see a confirmation
or error only if you stay on the same invoice or period.

The day of approval becomes the invoice date and starts the payment term, so send
the invoice soon afterwards. The dates on a draft are provisional.

**Approve all** shows how many invoices were approved and explains each
blocked draft. You can still open a draft with incomplete payment details.
Its PDF shows a warning in place of the QR slip.

- Correct missing or invalid addresses and approve again.
- Regenerate the draft if the issuer or account behind its reference changed,
  or if the draft has a QR-IBAN without a QR reference.

## Generating and Managing PDFs

PDF generation is a separate step from invoice creation.

- **Generate PDF** — creates the PDF for an invoice that does not yet have one.
- **Regenerate** — replaces an existing PDF (e.g. after the HTML template was updated).
- **Open PDF** — opens the generated PDF in a new browser tab.

These actions are available on the invoice row when applicable. **Download all
PDFs** in the command bar downloads the period's documents together.

If document details keep changing during rendering, generation can stop with
**PDF missing**. Use **Generate PDF** again once those changes are finished.
Email delivery retries these conflicts automatically; if retries run out,
the failure appears in the audit log.

For custom templates that omit the second address line, ask an admin to
[update the PDF template](14-admin-console.md#invoice-pdf-templates), then regenerate the affected PDFs.

## Participant Access Links

The optional [participant QR code](02-zev-setup.md#participant-access-from-the-invoice)
opens one invoice without signing in. The public page includes the
[operator's privacy notice](14-admin-console.md#privacy) in the invoice
language when available.

For an invoice with an unrevoked link, managers and admins see a
**Participant access link** card on the invoice detail page.

- **Printed since** shows when openZEV created the link.
- **Last opened** shows the last recorded visit or **Never opened**.
  openZEV records at most one visit per hour, including when you open the
  link yourself. Opening a chart or PDF alone does not count.
- **Revoke link** disables the QR on every printed copy of this invoice,
  even if the community later switches participant access back on.

### Revoking a link

The link has no automatic expiry. Choose **Revoke link** if the invoice
went to the wrong address, a copy went missing or the link appeared in a
shared log. Other invoices keep their links. openZEV records the revocation
in the [audit log](14-admin-console.md#audit-logs). You can still download
the stored PDF. Participants can still open their delivered copy in
**My documents** after signing in.

After [restoring a community](18-backups.md#what-else-to-know), check for
links that were active when the backup was taken. Revoke any exposed links
again.

Resending the stored PDF sends the old code. If the participant should
still have access, generate the PDF again with participant access enabled
and send the new copy.

## Sending Invoices by Email

Once an invoice is approved, you can email it to the participant.

1. Click **Send Email** on an approved invoice's row (or **Send all**).
2. openZEV queues the email and checks the result for up to five minutes,
   including the wait between automatic retries. **Send all** tracks each
   email it queued.
3. While it waits, the button shows **Sending…** and is disabled.
4. The row's **Sent** step updates automatically when the email is delivered or
   fails; a failure also appears in red under the participant.

For a `Sent` invoice, **More → Resend Email** sends another copy.

Cancelling or replacing an invoice stops an email that is still waiting in the
queue. Once openZEV starts handing it to the mail server, the email may still
arrive. If in doubt, check with the recipient before sending a replacement.

If you delivered the invoice some other way (printed, handed over), use
**More → Mark as Sent** on the approved invoice instead: it moves to `Sent`
without an email.

### Email History

After an email attempt, choose **View email history** on the invoice row
or under **More** to check the recipient, time, status and any error.

**Go to Emails** opens just that invoice. Choose **View history** there to
[retry a failed attempt](10-email-configuration.md#email-history).
**Clear invoice filter** restores the delivery list. Returning to
**Invoices** keeps your billing period.

## Recording payments

When a participant has paid the whole invoice, click **Mark Paid** on the row
(shown for `Sent` invoices). It records one payment for the outstanding amount,
dated today, and the status changes to `Paid`. It is a single-click action.
Once part of the money has been recorded, the same row action reads **Mark rest
as paid** and books only what is still open.

To record an amount or a payment date, choose **Record payment** from the row's
**More** menu or from the invoice's **Payments** card:

![Record payment dialog](screenshots/08h-record-payment-dialog.png)

1. Enter the amount (it starts at the outstanding amount and can't exceed it),
   the date it was paid (not in the future) and, optionally, a note such as the
   bank reference.
2. Click **Record payment**.

While a payment saves, payment actions are disabled in the table or card you used,
even if you close the dialog. After saving, invoice detail shows the updated payments,
balance and status.

A payment short of the total leaves the invoice **Partly paid**: its status
label says so, and the payment step in the period table shows it as under way.
Once the payments cover the total, the invoice becomes `Paid`. **Mark rest as
paid** records whatever is still outstanding in one go.

![Payments card of a partly paid invoice](screenshots/08f-invoice-payments.png)

An invoice that pays a producer out (a negative total) has no **Record
payment**: **Mark Paid** records the payout in full.

To correct a payment entered by mistake, remove it with the bin icon on its
row in the **Payments** card. A paid invoice whose remaining payments no longer
cover the total goes back to `Sent`. Payments of a cancelled invoice can't be
removed.

Invoices that were marked paid before payments were recorded have one payment
for their total, dated when they were marked paid.

## Importing payments from the bank

Instead of recording each payment by hand, import the file your bank provides
under **Billing → Payments received**. openZEV books matching CHF payments
on sent invoices. Possible duplicates wait for you to check them.

> **Before importing**, check who has access to this community. Even read-only
> users can see payer names and messages. A private or shared account can
> include unrelated payments, especially when the reference is missing.

### Before your first import

If you already recorded payments by hand, start with files covering the period
after your last manual entry. Earlier payments may need individual review.

- **A reference for automatic matching.** With a QR-IBAN it is always there. With an
  ordinary IBAN, switch on **Add a payment reference to new invoices** in the
  [billing settings](02-zev-setup.md#payment-recipient).
- **The file.** In your e-banking, download the detailed notification of
  incoming payments as **camt.054** (XML, version 04 or 08, up to 8 MB per file). Some banks deliver
  it only after you have ordered it for the account. Choose the variant with
  single payments, not just the total of a batch. PostFinance calls it
  *Detailavisierung*, Raiffeisen *Sammelbuchungsauflösung*. An account statement
  (**camt.053**) cannot be imported. Unpack a ZIP file first.

### Import a file

1. Click **Import bank file** and choose one or more files.
2. Check how many payments were booked. The open count includes all payments
   still waiting for a decision in this community after the last file.

![Payments that need a decision](screenshots/08n-bank-payments.png)

openZEV skips known payments and checks earlier unresolved references again.
If the import stops partway through, you can import the same file again.
openZEV does not keep the file.

Use the account on your invoices. Skipped entries include pending payments,
ordinary debits and payments for other communities.

> **Important:** Many banks list only payments made with the payment slip. If
> someone types in your account number and leaves out the reference, the payment
> may appear on the account statement alone. Compare with the statement and
> [record such a payment by hand](#recording-payments).

### What happens to a payment

| Payment | Result |
|---|---|
| Matches the open amount | The invoice becomes `Paid` |
| Less than the open amount | The invoice is **Partly paid** |
| More than the open amount | The invoice becomes `Paid`, the rest stays under **To review** |
| Missing reference or a reference for a different account | **To review** |
| Possible duplicate, including an equal payment entered by hand | Check the statement. Close a duplicate or assign a separate payment. |
| Invoice already paid, cancelled or not sent yet | **To review** |
| Not in CHF | **To review**. Record the credited amount on the invoice by hand. |
| Taken back by the bank | A matching payment is removed and the invoice reopens. Check unresolved reversals against the bank statement and any refunds. |

### Deciding on open payments

Each payment under **To review** says what needs checking. If the bank
supplied only a total, mixed currencies in a batch or details that do not add up,
you can close the entry
but cannot assign it. Import the detailed file to see the individual payments,
even after closing the total. If the bank later links two entries you have
already booked, check both invoices and the statement. Remove the duplicate
booking before importing again. If the bank reports conflicting amounts,
currencies or references for the same payment, openZEV refuses the whole file.
Ask your bank for a corrected file.

- **Assign** books it on an invoice. The list puts invoices named in the
  payment message first, followed by those with a matching balance.
  Lower the amount if one payment covers several invoices, then assign the rest.
  **Assign** appears on the bank's booking date. If the balance changes while
  the dialog is open, close it and check the bookings before trying again.
- **Close without an invoice** is for money that has nothing to do with an
  invoice. **Close remainder** keeps existing bookings. Both actions permanently
  delete the payer's name and message.

If you remove a booked payment from an invoice, it returns to this list. It is not
booked again automatically.

If several communities share a bank account, import the file in each of them. The
result names the other communities for which it contains payments, if you manage
them. A payment without a reference can appear in several communities.
Each shows the balance left after all bookings. **Assign** disappears when
nothing is left. See [moving communities on a shared account](17-zev-transfer.md#bank-payments-on-a-shared-account).

By default, the payer's name and message are deleted after 730 days, or earlier when a
participant's personal data is removed. Avoid personal information in closing
notes and file names, which stay in the history.

## Correcting a paid invoice with a credit note

A paid invoice (or a sent one that has received payments) is not cancelled or
deleted; it is corrected with a **credit note** (Gutschrift). Open the invoice
and click **Correct invoice** in the **Credit notes** card, then choose:

- **Reverse the invoice** - credits everything received for the invoice and
  cancels it. The cancelled invoice stays, with its number. Afterwards generate
  the period again to issue a replacement. The two invoices link to each other:
  the replacement says **Replaces …** under its title, the cancelled one
  **Replaced by …**.
- **Credit part of it** - credits an amount you enter (at most what was
  received and not yet credited) and leaves the invoice as it is. Use it for a
  reduction that applies to the whole invoice.

![Correct invoice dialog](screenshots/08i-correct-invoice-dialog.png)

Partial credits allocate VAT across the whole invoice. A pass-through-only
invoice yields a credit with no VAT. To correct particular charges on a mixed
invoice, reverse it, correct the billing inputs and generate a replacement.

Enter a **reason**; it is printed on the credit note. Credit notes have their
own numbers (prefix **CN** by default, changeable in the community settings
under *Billing & payment*) and a PDF you can open from the card, based on the
**Credit Note PDF Template** that admins can edit under *Templates*. Participants find their
credit notes in **My documents** (type *Credit note*) as soon as the PDF exists,
and are notified. That copy is fixed: rendering the credit note's PDF again later
does not change what they were given. If the card shows **PDF failed**, click
**Generate PDF** next to it.

![Credit note on a reversed invoice](screenshots/08g-invoice-credit-note.png)

Once a credit note exists, the invoice's payments can no longer be removed and
the invoice can no longer be deleted. Invoices with nothing to collect (a
producer payout) can't be corrected this way. An adjustment credit also shows
as a negative row in the participant's annual statement.

To review VAT on earlier corrections, open the original invoice and its credit
notes. Compare the VAT on those notes with the share of the original VAT
represented by their combined credit amounts before rounding. If you find a
discrepancy, give your bookkeeper the invoice number, credit note numbers and
VAT amounts for reconciliation. The issued notes retain their recorded figures.

### Credit on the next invoice

A credit note is not paid out by default: **the next invoice the participant
gets deducts it.** When an invoice is generated, openZEV sets the participant's
open credit notes against the total, oldest first, **after VAT**. The line
items, the subtotal, the VAT and the total stay as calculated. The invoice shows
the credit note ("Credit note CN-00001 applied") and an **Amount due**, which
is what the QR bill, the email and **Record payment** use:

| | |
| --- | --- |
| Total | CHF 108.10 |
| Credit note CN-00001 applied | CHF -50.00 |
| **Amount due** | **CHF 58.10** |

If the credit is larger than the invoice, the amount due is CHF 0.00 (the QR
bill is left off) and the rest carries over to the next invoice. An invoice the
credit covers in full still has to be moved on: click **Mark Paid**, which
records no payment.

- **Drafts hold credit.** Credit set against a draft is used up while the draft
  exists. Regenerating the draft, deleting it or cancelling it gives the credit
  back, and the replacement invoice uses it again.
- **Cancelling releases credit.** Cancelling an invoice, or reversing it, frees
  the credit it used so the next invoice can use it. The cancelled invoice keeps
  showing what it said.
- **Reversing an invoice that used credit** credits the payments received
  minus any earlier partial credits. The applied credit becomes available
  again. Reversing an invoice settled **by credit alone** releases that
  credit without issuing a new credit note.
- **Partial credits** cannot exceed the payments received minus any earlier
  partial credits. If the invoice was settled by credit alone, reverse it
  and generate it again instead.

### Refunding a credit note

Pay out the remaining balance outside openZEV. On the original invoice,
choose **Credit notes → Refund credit note**. Enter the payout date and an
optional note, then confirm. openZEV records the full **remaining balance**
as refunded.

Credit set against a draft counts as used, so it can be refunded only after
that draft is deleted or cancelled. A
credit note shows its status (**Open**, **Used** or **Refunded**), what remains,
and which invoices it was applied to.

An open credit balance prevents you from [removing a former participant’s
contact details](03-participant-management.md#removing-contact-details-after-departure),
even if their last invoice is paid.

## Deleting Invoices

Invoices can be deleted to clean up incorrect or test data.

1. Open **More** on the row and click **Delete invoice**.
2. Confirm in the deletion dialog.

**Delete visibility rules:**

- **Draft** invoices, and **Cancelled** invoices that were never approved —
  **More → Delete invoice** is available to managers.
- **Any status** — admins can delete, as long as the invoice has no payments or credit notes.

Deletion is permanent; the invoice is removed from the database.

## Reports: Annual Report, Statements and Tax Overviews

Open **Reports** (`/reports`) and select a year at the top of the page. The
default is the last completed Swiss calendar year. A year you select stays selected.

![Reports page](screenshots/23-reports.png)

**Admins, managers and viewers** see the selected ZEV's annual report first:

- **Key figures** — the year's **self-consumption rate** (share of the ZEV's
  production used inside the ZEV), **self-sufficiency rate** (share of the
  ZEV's consumption covered by its own production), total production and
  consumption, the participants' total savings, and the producers' total uplift
  over the feed-in tariff. When the previous year has
  metering data, its rates are shown below this year's for comparison.
- **Over the year** — both rates month by month. The previous year is drawn
  as dashed lines; months without data are left empty.
- **Benefit per participant** — each participant's consumption, how much of it
  came from the ZEV, their self-sufficiency rate, and their savings: what their
  ZEV electricity was billed at, what the same kWh would have cost at the
  average grid rate on their invoices, and the difference. The report and ZIP
  include approved, uncancelled invoices. Statements issued to participants
  use the same calculation but include only invoices already sent to them.
  Savings can therefore differ.
- **Local sales vs. feed-in tariff** — for producers: what selling electricity
  inside the ZEV earned, what the same kWh would have earned as grid feed-in,
  and the difference (the **uplift**). The comparison uses all applicable
  feed-in rates for each interval, including percentage bands based on the
  grid price, contractual minimums and fetched prices. A negative
  uplift means the ZEV price was below the feed-in tariff. A **—** means the
  comparison is not available for that producer: an invoice for the year was
  issued before this figure was stored (regenerate draft invoices to add it),
  or a required tariff, percentage band or price was missing. Missing prices
  needed only for the comparison do not block billing.

The rates use the same definitions as **Energy balance**, so the figures
match. A year without metering data shows a short notice instead.

Select the download icon beside a chart or table heading to save that
section as a CSV. **Over the year** exports monthly kWh and both years'
rates. Months without readings have zero kWh and blank rates. Table
downloads include names and participant IDs in the order shown, without
totals. Missing comparisons are blank.

In Excel, use **Data → From Text/CSV** with **UTF-8** and **Comma**.
Keep names as text. If Excel expects decimal commas, turn off automatic
type detection and choose **Transform Data**. The CSV uses decimal points.
For numeric columns, use [**Change Type → Using Locale**](https://learn.microsoft.com/en-us/power-query/data-types#document-or-project-locale)
with **Decimal Number** and **English (United States)**.

If a metering point is marked **Generation behind the meter** (see
[Metering points](04-metering-points.md#generation-behind-the-meter)), the
participant's self-sufficiency rate comes from their own system when it has
enough data. The CSV identifies this source as `own_system`. Otherwise the
table shows **—** and the CSV leaves the rate blank. Their consumption and
production kWh are unaffected.
For these meters, the ZEV key figures count only surplus production fed
into the community. The rates describe energy exchanged at the connection
point and exclude electricity used directly behind the meter.

Below the report, under **Annual documents**:

- **Tax Overview** — download a fresh PDF for the year. It shows local sales,
  purchases and grid exports without a tariff in kWh at CHF 0.00. These
  quantities alone do not qualify a producer for delivery to **My documents**.
  Reissue the overview to deliver a corrected copy.
- **Billed electricity costs** — download the [Excel workbook](#export-billed-electricity-costs-as-excel)
  for a year or a custom period.
- **Annual Statement** — prepare a ZIP of the selected ZEV's annual statements
  for all participants. Download it when ready. After a reload, select the
  same year to resume checking the ZIP. Links expire after 24 hours. Partial exports include an
  `omitted.txt` listing statements that could not be generated.

Invoices spanning calendar years and their credits are excluded from each
year’s invoice totals. Meter readings still count in their own year. To check
a bill, download **Billed electricity costs** for a custom period covering
the whole bill. New default PDFs list excluded periods. Existing copies
and custom templates may omit this notice.

Under **Annual statement** (`/me/statement`), participants see the latest
statement and tax overview issued to them for the selected year. Earlier
copies remain in **My documents** marked **Superseded**.

The issued statement includes sent, uncancelled invoices even if still unpaid.
The annual report, statements in the ZIP archive and the
tax overview also include approved invoices awaiting delivery, so totals may
differ.

The tax overview shows producers' net local-energy revenue and feed-in
compensation from approved, uncancelled invoices, paid or unpaid. Charges at
negative export rates reduce monthly and annual proceeds. If an add-on covers
100 of 150 exported kWh, the tariff rows show 150 and 100 kWh. Total exports
stay at 150 kWh. Each row's average price uses the amounts rounded on the invoices.

The overview uses stored export totals. Early invoices can include local sales
in this figure. A missing export total on import counts as zero, even if the
tariff rows show quantities.

New invoices keep local sales and purchases apart in the tax overview even at a
zero or negative rate. At a negative rate the producer pays the buyer.

![Participant annual documents with embedded statement](screenshots/23b-participant-annual-statement.png)

## Troubleshooting

### No participants appear in the period overview

**Causes:**
- No participant's membership dates overlap the selected period and there are no invoices for those exact dates.
- The wrong ZEV is selected (check the community name above the page title).

**Fix:**
1. Check the community name above the page title (click it to choose another).
2. Check that the participant's start and end dates include at least one day in the period. See [Participant Management](03-participant-management.md).

### Invoice totals look wrong

1. Verify [tariff prices](07-tariff-configuration.md) are correct for the period.
2. Check [metering data](06-metering-analysis.md) completeness — missing readings lead to under-counted energy.
3. Review the [billing allocation logic](08-billing-allocation-explained.md) to understand how local vs. grid energy is split.
4. If needed, fix the data and regenerate the invoice while it is still a draft.

### Email not received by participant

Check the [email history](#email-history), then follow the
[delivery recovery steps](10-email-configuration.md#email-failed-or-not-received).

## Best Practices

- **Check metering completeness** before generating invoices — the **Issues** filter lists every participant with missing data, and each row names the affected meters and how many days are missing.
- **Approve after review** — open the invoice detail page and check the embedded invoice document (line items and totals) before approving.
- **Generate PDFs before sending** — while not strictly required, generating the PDF first lets you review the document before emailing.
- **Approve only when final** — once approved, an invoice can no longer be
  regenerated. Correct data and tariffs while it is still a draft.

## Next Steps

- **Configure email delivery:** [Email Configuration](10-email-configuration.md)
- **Understand billing logic:** [Billing & Allocation Explained](08-billing-allocation-explained.md)
- **Manage tariffs:** [Tariff Configuration](07-tariff-configuration.md)

Legacy CSV timestamp repairs also flag invoices for review, including periods
on either side of a Swiss date boundary. Their evidence identifies a CSV
timestamp correction rather than an SDAT delivery or an import deletion.

The Data review notice initially lists the newest 20 corrections. Open the
invoice detail and choose **Show all** to inspect a longer open history;
**Show newest 20** collapses it again. Period overview keeps the complete count
while returning only the newest 20 evidence entries per invoice.
