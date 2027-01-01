# Feature Spec: Bank payments from camt.054 files

- Spec ID: SPEC-2026-12-bank-reconciliation-camt054
- Status: Completed
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-12-24
- Related ADRs: 0037, 0038, [0062](../adr/0062-shared-bank-credits.md)
- Related specs: [Payments, credit notes and corrections](2026-10-payments-and-credits.md), [ZEV transfer archive](2026-08-zev-transfer-archive.md)
- Impacted areas: backend | frontend | docs

## 1. Problem and outcome

Every QR-bill carries a reference that is unique within its community, but
managers still had to look up each incoming payment in e-banking and type it in.

A manager uploads the bank's `camt.054` file. openZEV books eligible CHF
payments against sent invoices by reference and explains why other payments
need review. Importing the same file again books nothing twice.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| File | ISO 20022 `camt.054.001.08` and `camt.054.001.04`, one or many bookings, single or batch |
| Matching | QR reference (QRR) or Creditor Reference (SCOR) → invoice, in part, in full or overpaid |
| Exceptions | No or unknown reference, foreign currency, batch without details, settled or cancelled invoice, reversal |
| Decisions | Book a payment on a chosen invoice, or close it without an invoice |

### Out of scope

- Fetching files from the bank (EBICS, API), ZIP archives and `camt.053` statements.
- Payments the bank leaves out of its `camt.054` file (section 3, last row).
- Outgoing payments: payouts to producers and refunds are not matched.
- Matching by amount or name without a person.
- Keeping the uploaded file.

## 3. Format rules and sources

| Rule | Source |
|---|---|
| Version 08 is the current Swiss version (since November 2022). PostFinance still delivers version 04 after the Swiss transition period ended in November 2026, so both are read. They differ in the status element (`Sts` or `Sts/Cd`) and in the party wrapper (`Pty`). | [SPS 2026 Implementation Guidelines Cash Management](https://www.six-group.com/dam/download/banking-services/standardization/sps/ig-cash-management-sps-2026-en.pdf), [SPS 2021 guidelines (version 04)](https://www.six-group.com/dam/download/banking-services/standardization/sps/ig-cash-management-sps2021-en.pdf), [PostFinance 460.403](https://postfinance.ch/content/dam/pfch/doc/460_479/460_403_de.pdf) |
| Only entries with status `BOOK` are money. `PDNG` entries are announced and may still change. | SPS 2026 guidelines, `Ntry/Sts` |
| The payments of a batch are the `TxDtls` of the entry. `TxDtls/Refs/AcctSvcrRef` must always be delivered and exists to recognise duplicates. | SPS 2026 guidelines, D level |
| A reversal of a credit is a debit with `RvslInd=true`. | SPS 2026 guidelines, `Ntry/RvslInd` |
| A slip payment returned by the bank has code `RCDT/CAJT`. The example for `RRTN` is an issued transfer (`ICDT`). | SPS 2021 guidelines, appendices A and B |
| With a QR-IBAN, `Acct/Id/IBAN` names the ordinary IBAN of the account. `Ntry/NtryRef` can contain the QR-IBAN alone or followed by `/` and six digits. | SPS 2026 guidelines, `Ntry/NtryRef` |
| A payment from abroad to a QR-IBAN can arrive without a valid reference, with the reference in the free text. | [SPS 2026 Business Rules](https://www.six-group.com/dam/download/banking-services/standardization/sps/business-rules-sps-2026-en.pdf), 4.3.3 |
| **A file need not contain every payment.** Many banks list only payments with a payment slip reference. Transfers typed in by hand are then on the account statement alone. | the same section 4.3.3; [Raiffeisen fact sheet](https://www.raiffeisen.ch/content/dam/www/rch/pdf/firmenkunden/liquiditaetsmanagement/downloads/merkblatt-camt-054-de.pdf) |
| `GrpHdr/AddtlInf` says `SPS/<version>/TEST` for a test file. | SPS 2026 guidelines, group header |

## 4. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Everything, in every community |
| Manager of the community (own or through a grant or team) | Import, book, close |
| Read-only access | See payments and imports |
| `participant` | None |

Both viewsets use `IsAuthenticated, HasZevAccess` and `ZevScopedQuerySetMixin`
with `participant_path = None`. Only admins may import or decide payments in a disabled community. The upload is limited by `ImportThrottle`, the list is not.

A file can contain payments for several communities on one bank account.
Skip references owned by other communities. The answer counts
them per community if the importer manages it. The others are part of
`skipped_count`, without a name. A payment with several candidate references
is skipped without naming a community if any candidate belongs elsewhere.
All candidates count for access checks. A later short copy without references
cannot reintroduce a payment already identified as foreign. An empty reference
never contributes to another community's count. A later ownership claim clears
payer details from existing foreign copies, hides copies without local bookings
and blocks further spending on them.

## 5. Data model

Migration `invoices/0039_bank_payments`.

### 5.1 BankImport

**Model:** `invoices.models.BankImport`, newest first.

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | |
| `zev` | FK, `CASCADE` | related name `bank_imports` |
| `file_name` | CharField(255) | |
| `file_sha256` | CharField(64) | for support; does not decide on duplicates |
| `booked_count`, `review_count`, `reversed_count`, `duplicate_count`, `skipped_count` | PositiveIntegerField | what this import did |
| `created_by` | FK user, `SET_NULL` | |
| `created_at` | DateTimeField | |

`booked_count` counts credits booked in this run, including earlier files.
`review_count` counts newly open rows and new remainders. An overpayment
counts in both. `reversed_count` counts applied reversals. `duplicate_count`
counts repeated or superseded movements in the file, excluding earlier
payments this run booked or reversed. `skipped_count` are pending entries, outgoing payments,
payments for other accounts and payments of communities the importer does not
manage.

### 5.2 BankTransaction

**Model:** `invoices.models.BankTransaction`. One credit, or one reversal of a credit.

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | |
| `zev` | FK, `CASCADE` | related name `bank_transactions` |
| `bank_import` | FK, `SET_NULL`, null | |
| `dedupe_key` | CharField(64) | SHA-256 of the payment, unique with `zev` |
| `transferred_total_chf` | Decimal(10,2), default 0 | Spending on all copies at export, or the whole amount for a reversed credit |
| `transferred_local_chf` | Decimal(10,2), default 0 | Part of that total represented by local bookings in the archive |
| `purged_shares` | JSONField, default `dict` | Original bank row UUID to decimal CHF string, for restoring a purged share on this instance |
| `account` | CharField(34) | the account of the file |
| `amount` | Decimal(10,2) | always positive |
| `currency` | CharField(3) | |
| `is_reversal` | BooleanField | |
| `is_entry_total` | BooleanField, default false | Missing or inconsistent details. Can be closed or replaced, never assigned |
| `has_transaction_id` | BooleanField, default false | Identified by a usable transaction-level bank number |
| `booked_on` | DateField | `BookgDt`, falling back to `ValDt` |
| `value_date` | DateField, null | `ValDt` |
| `reference` | CharField(35) | normalised |
| `debtor_name` | CharField(140) | |
| `remittance` | CharField(500) | free text of the payer |
| `status` | `open`, `booked`, `reversed`, `dismissed` | |
| `reason` | CharField(30) | why an open payment waits |
| `reverses` | OneToOne self, `SET_NULL`, null | a reversal points at the credit it took back; related name `reversed_by` |
| `note` | CharField(500) | entered when closing |
| `resolved_by`, `resolved_at` | FK user / DateTimeField, null | |
| `created_at` | DateTimeField | |

`ItemisedBankEntry` links each numbered entry to its distinct payments, including
those already seen separately. The unique constraint `unique_itemised_entry_per_zev`
covers (`entry_key`, `detail_key`, `zev`). Index `detail_key` for standalone reports.
`transferred_cover` (BooleanField, default false) blocks a detail when its
spent total has yet to arrive from the other community's transfer archive.

`BankPaymentReference` keeps an invoice reference per local candidate for
anonymisation, even on ambiguous payments. For a foreign payment store only its
opaque key with an empty reference. `unique_bank_payment_reference` covers
(`dedupe_key`, `zev`, `reference`), with key length 64 and reference length 35.
Both models use UUID primary keys and cascading `zev` foreign keys.

`BankTransaction` has index `bank_tx_zev_status_idx` on (`zev`, `status`). Constraints
`unique_bank_transaction_per_zev` (`dedupe_key`, `zev`; the key comes first
because the same payment is looked up across communities) and
`bank_transaction_amount_positive`, plus `bank_reservation_within_amount`.

`remaining()` subtracts bookings on every copy of the same `dedupe_key`
and any transferred spending still unaccounted for. The reservation is
`max(0, max(transferred_total_chf) − sum(transferred_local_chf))` across
copies. When a second community arrives from the same snapshot, its live
payments take the place of its share of the reservation. Enforce
`0 ≤ transferred_local_chf ≤ transferred_total_chf ≤ amount`.
It returns zero for foreign copies, reversals, closed payments, credits reversed in any
community, unused itemised totals and details covered by a spent total.
A previously used total can have a remaining balance but cannot accept
new assignments. `with_usage()` annotates the list without returning other communities' invoices.

### 5.3 Payment

`Payment.source` has the new value `bank_file`. `Payment.bank_transaction` is a
nullable FK (`SET_NULL`, related name `payments`). One bank payment can settle
several invoices, and one invoice can receive several. The Django admin
payment inline makes the bank link read-only. `Payment.paid_notice_pending`
defaults to false in both Django and the database. Transfer archives omit it.

## 6. Reading the file

`invoices/camt054.py`, `parse_camt054(content) -> BankNotification`. The module
knows nothing about invoices.

- Limit 8 MB (8 × 1024² bytes), leaving room for multipart headers below the proxy limit. The parser resolves no entities, loads no DTD and opens no
  network connection. A document with a `DOCTYPE` is refused.
- The root `Document` must contain `BkToCstmrDbtCdtNtfctn` in namespace
  `camt.054.001.04` or `.08`.
- One unreadable entry refuses the whole file, so no payment is lost unnoticed.
- One movement per `TxDtls`. The entry amount is used when the entry has exactly
  one, because a detail amount can be in the payer's currency. Keep just the
  total for review (`batch_without_details`) if details are missing or
  `Btch/NbOfTxs` differs from the number of details in its `NtryDtls` block.
  For one detail, an omitted amount inherits the entry amount and
  directions must agree. For any number of same-currency details, the
  signed sum must equal the signed entry amount before or
  after deducting `Chrgs/TtlChrgsAndTaxAmt` in that currency. Otherwise keep
  the total for review. Compare counts numerically, accepting leading zeros.
  Hold a mixed-currency batch as a total. Validate every detail amount as an
  ASCII decimal without exponents or separators and with no fractional cents.
  Require one message wrapper, allowing multiple notifications within it.
- Require `Sts`. Skip non-`BOOK` entries. Ignore zero movements. Refuse a booked entry without an account identifier.
- `DBIT` with `RvslInd=true` or the code `PMNT/RCDT/CAJT` or
  `PMNT/RCDT/RRTN` is a reversal. Skip other debits and `CRDT` with
  `RvslInd=true`.
- Require a complete ISO calendar date in `Dt`. Read timestamps as the Swiss day.
- Reference: `RmtInf/Strd/CdtrRefInf/Ref`. Without one, the free text is
  searched for a QR reference (27 digits) or a Creditor Reference in the form
  openZEV prints (`RF` and exactly 22 digits) with valid check digits. A longer
  identifier cannot match by substring. Two different
  references prevent automatic booking. Recognise complete numbers before
  joining formatted groups and keep structured candidates out of the payer text.
  Restore missing QR leading zeros only when the result passes the check digit.
- Read the payer from `Dbtr`, even when `UltmtDbtr` is present. Exclude
  [PostFinance processing codes](https://www.postfinance.ch/content/dam/pfch/doc/480_499/499_78_en_2.pdf#page=71)
  (`?REJECT?0`, `1`, `5` and `?ERROR?` plus three digits) from `Strd/AddtlRmtInf`.
- `BankMovement.slip_iban` takes the CH or LI IBAN from `NtryRef`, stripping
  an optional slash and six alphanumeric reference characters.
- Identity (`dedupe_key`): the bank's `AcctSvcrRef` of the payment, with
  account and direction. It stays the same whether the bank
  reports the payment alone or in a batch. The reference is not part of it,
  because a short credit advice can leave it out. A number unique among the
  details still counts when it equals the entry number. A single detail
  without a transaction number uses the numbered entry's key. Otherwise,
  missing, placeholder (`NOTPROVIDED` or `NONREF`) or repeated numbers fall back to the content of the entry (`AcctSvcrRef`, `NtryRef`), booking date, payer, account, amount,
  currency, direction, reference and `EndToEndId`, with a counter for equal
  payments in one file. That identity holds when the same file, or the same
  entry, is imported again. Copies of one payment in the same file share
  its reference before community selection. Reject conflicting amounts,
  currencies or non-empty references on the same key. Report `AcctSvcrRef`
  within a file and `camt_transaction_conflict` across imports.
- Identity of the entry (`entry_key`): its `AcctSvcrRef` with account, amount,
  currency, direction and booking date.

### Error codes

All answers are `400` with `code`, `detail` and `params`
([error codes](2026-12-api-error-codes.md)).

| Code | Params | Meaning |
|---|---|---|
| `camt_too_large` | `limit_mb` | |
| `camt_invalid_xml` | | not well-formed, or with a `DOCTYPE` |
| `camt_unknown_document` | | XML, but no ISO 20022 message with bank notifications |
| `camt_wrong_message` | `found` | another message, for example `camt.053` |
| `camt_unsupported_version` | `found` | `camt.054` in another version |
| `camt_test_file` | | |
| `camt_invalid_content` | `field`, `entry` | unreadable or conflicting data, entries numbered from 1 across the file |
| `camt_transaction_conflict` | | inconsistent reports of the same payment. Keep the original booking and reject the new file |
| `camt_booking_conflict` | | the newly identified total and a detail are both in use. Correct the duplicate before retrying |
| `camt_account_unknown` | `account` | no payment of the file concerns this community |

## 7. Matching

`invoices/bank_import.py` stores movements. `invoices/bank_reconciliation.py` applies them.

**Scope.** Match the file account to the community IBAN or an invoice IBAN.
A QR-IBAN in `NtryRef` identifies the slip account for that entry only.
A different ordinary slip IBAN is acceptable only if both accounts belong to
this community. An exact account and reference match takes precedence. If
only the local reference matches after an account change, keep the payment
for review on a known account. Neither a reference nor
an earlier upload authorises unrelated entries. Look up owners and counts
by creditor account and reference. Ignore unrelated accounts. Refuse a
file with movements but no local or identifiable foreign payments.

**Overlap.** During storage, take the shared participant-link lock before
checking anonymisation. Take transaction-scoped PostgreSQL advisory locks for
the file's accounts in sorted key order (namespace 1641416). This covers first
imports where there are no rows to lock yet.

- Lock all affected copies in primary-key order before updating them.
  When one real detail gains a transaction number, update its key in place.
  Preserve its ID, decision, closing note, bookings and retention date.
  Details replace an unused local total, even a dismissed one. Any booking
  against the total blocks its details even when reported under other entries.
  Removing the last booking releases the details and blocks the unused total.
  Refuse the whole file before storing a new link if both sides are already
  used.
- Remove unused open local rows a fuller report identifies as foreign.
- Fill missing references on known payments. Only enrich open rows awaiting
  a reference within the retention window. A reference to an anonymised participant
  suppresses payer data on both new and existing payments. A new reference
  clears `no_reference`.

**Possible duplicates.** Leave a non-total CHF movement for review if
a previous report contains the same account, booking day, currency, amount
and direction, the earlier reference matches or was blank, and either
movement lacks a reliable transaction number. A copy marked `COPY`, `DUPL`
or `CODU` without that number also needs review. Existing keys still deduplicate.
Under the invoice lock, hold a credit matching the amount of a payment
recorded outside the importer on that sent invoice. The manager can assign
a genuinely separate credit or close a duplicate.

**Booking.** Commit the import, rows and initial counts together. Process in
booking-date order, credits before reversals on the same day. Future credits
and reversals wait for a later import. Each booking locks all copies by primary
key before the invoice and commits with its audit and counts. Recheck eligibility
after locking. Re-importing after interruption resumes outstanding work.
A settling payment records a pending notification in its booking transaction.
After processing the file, drain pending notices for this community, including
earlier interrupted imports. Notify only invoices that are still paid. Removing
a payment also removes its pending notice.
Only an exact local `Invoice.payment_reference` authorises automatic booking
through `workflow.record_payment`, dated on the bank's booking day.

| Situation | Result |
|---|---|
| Less than what is open | Payment booked, invoice stays `sent` |
| Exactly what is open | Invoice becomes `paid` |
| More than what is open | Open amount booked, invoice `paid`, the rest stays open: `overpaid` |
| A manager booked a part of it | the rest stays open: `partly_assigned` |
| No balance available on the shared account | open: `used_elsewhere` |
| No reference | open: `no_reference` |
| No invoice matches reference and account | open: `unknown_reference` |
| Invoice is a draft or approved | open: `invoice_not_sent` |
| Invoice paid or cancelled | open: `invoice_paid`, `invoice_cancelled` |
| Credits cover the invoice | open: `nothing_to_collect` |
| Not in CHF | open: `foreign_currency` |
| Missing or inconsistent details | open: `batch_without_details`, no assignment |
| Potential repeat | open: `possible_duplicate`, no automatic booking or reversal |
| Booking date in the future | open: `future_dated` |
| Any other refusal of the workflow | open: `not_bookable` |

Each import retries earlier open payments marked
`unknown_reference`, `invoice_not_sent`, `future_dated`,
`used_elsewhere`, `reversal_unmatched`, `reversal_blocked` and `reversal_manual`.
Skip future rows until their booking date and unknown references until a matching invoice exists. After each applied reversal,
retry earlier and same-day `invoice_paid` credits with the same reference
before later days. On restart include these credits in date order if the
invoice is sent again and has a booked reversal.

**Removing a payment** of a bank file on the invoice reopens the bank payment
with the reason `payment_removed`, also one whose rest had been closed. It is
not booked again automatically, because a person removed it.

**Reversal.** Match the same community, account, valid non-placeholder reference,
amount and currency, with a booking day no later than the reversal. Prefer
unused credits, then the most recent. Remove their invoice payments atomically
and reopen affected paid invoices. Mark the credit `reversed` and the reversal
`booked`. Leave the reversal open in these cases.

- `reversal_unmatched` when no credit matches.
- `reversal_manual` when an unused credit may correspond to a manual payment.
- `reversal_blocked` when removal fails, another community used the credit,
  a candidate is a suspected duplicate, a spent total covers the detail,
  several credits match and one was closed, or all candidates are used and
  their allocations differ by invoice or amount.

**Decisions.** Assign only to a sent invoice in the same community. Cap
automatic or unspecified amounts at the locked invoice balance. Explicit
amounts must fit both balances. When supplied, `expected_remaining` must
match the shared balance under lock. Dismissal requires that check.
A manual assignment takes the shared participant-link lock and clears payer
details if the participant is already anonymised. Dismissal clears payer name and text, keeps
the optional note and closes any unassigned rest.

| Code (`409`) | Meaning |
|---|---|
| `bank_transaction_closed` | already booked, reversed or closed, or replaced by a fuller message |
| `bank_transaction_not_assignable` | a reversal, a foreign currency or an entry total |
| `bank_transaction_used_elsewhere` | no available balance across communities |
| `bank_transaction_changed` | the available balance changed since the dialog opened |
| `bank_transaction_amount_exceeded` | more than what is left of the payment |
| `invoice_takes_no_payment` | the invoice is not sent, or needs less |

## 8. API contracts

| Endpoint | Method | Behaviour |
|---|---|---|
| `/api/v1/invoices/bank-imports/` | GET | Imports, filter `zev_id`, paginated |
| `/api/v1/invoices/bank-imports/` | POST | Multipart `zev`, `file` → `201` with the import and `other_zevs: [{id, name, count}]` |
| `/api/v1/invoices/bank-transactions/` | GET | Payments, filters `zev_id` and `status`, paginated. Optional `ordering` of `payer` or signed `amount`, prefix `-` for descending. Ties use primary key |
| `/api/v1/invoices/bank-transactions/{id}/assign/` | POST | `{invoice, amount_chf?, expected_remaining?}` → the payment. Without an amount, as much as fits |
| `/api/v1/invoices/bank-transactions/{id}/dismiss/` | POST | `{expected_remaining, note?}` → the payment |

Import responses contain `id`, `zev`, `file_name`, the five counts,
`created_by_name` and `created_at`. Transaction responses contain `id`, `zev`,
`booked_on`, `amount`, `currency`, `is_reversal`, `remaining`, `reference`,
`debtor_name`, `remittance`, `status`, `reason`, `note`, `resolved_by_name`,
`created_at`, local `payments: [{invoice_id, invoice_number, amount_chf}]`
and nullable `invoice_number` for the reference in this community.
Unknown and out-of-scope invoice UUIDs both return 404. Open credits without
available funds report `used_elsewhere`, except itemised totals which prompt
for the detailed file.

### Audit

| Action | When |
|---|---|
| `bank_import.accept` | stored atomically with the initial rows, hash and new count, even if matching is interrupted |
| `bank_import.create` | completed or rejected upload, `success` with the counts and the file hash, or `failed` with the code |
| `invoice.payment_record` | each booked payment, like a manual one |
| `invoice.payment_delete` | each payment a reversal removed |
| `bank_transaction.assign` | `denied` only; a success is `invoice.payment_record` |
| `bank_transaction.dismiss` | closed, or `denied` |

Manual decisions and their audit events commit together. Events omit payer
fields and closure notes. Import events include the supplied filename.

## 9. Personal data, transfer, purge and backup

- The file is not stored, only its hash and name.
- Closing a payment erases payer name and text. Anonymising a participant does
  the same for the payments booked on their invoices and for those that carry a
  reference of them, such as reversed ones (`zev/retention.py`).
- The [privacy sweep](2026-10-privacy-retention-sweep.md) erases both after
  `PRIVACY_BANK_PAYER_RETENTION_DAYS` (default 730).
- The [participant data export](2026-12-participant-data-export.md) contains the
  payments for the participant's invoices. It names the payer only if that is
  exactly the participant. Withhold the name and message if any known candidate
  or recognised reference in the text falls outside the membership.
- Transfer archive format 19 carries `bank_transactions.json`, and each invoice
  payment names its `bank_transaction_id`. Without them, importing a bank file
  again after a move would book the money twice. Import history and the link to
  the reversed credit do not travel. Preserve the original creation date,
  entry-to-detail links, reference decisions and spending outside the
  transferred community. Reject missing or duplicate transaction IDs and
  unresolved payment links. Each allocation must be positive and come from
  an individual CHF credit.
- Purging a community deletes all four bank models and reports `bank_transactions`.
  Surviving copies retain reversed status, shared reservations for spent
  amounts and entry links, including coverage by a deleted total. Keep
  `purged_shares` on surviving copies. On a scoped restore match the original
  UUID and apply its share as `transferred_local_chf` on the returning row.
  Its live payments replace the reserved amount. Transfer omits the UUID map.
- Backups include all four models. Both single-community restore and transfer
  check shared balances against live copies (`invoices/bank_balances.py`).
  Require copies to agree on account, amount, currency and direction.
  Reject overspending, use of a reversed credit, losing a shared reversal,
  reservation or batch link, and using both sides of a batch. Recheck under lock.

## 10. Frontend

**File:** `frontend/src/pages/BillingPaymentsPage.tsx`, tab "Zahlungseingänge"
of the billing hub, route `/billing/payments`.

- Queries `queryKeys.bankPayments.imports(zevId, page)` and `.transactions(zevId, status, page, ordering)`.
  Request 50 rows at a time. Changing status or sort restarts at page one.
  Keep the filter visible for transferred history. A history error leaves the queue usable.
  Show first-import help to managers when both history and the open queue are empty.
- With at least two matching payments across all pages, `PaymentRows` offers
  payer and signed amount sorting. At container widths up to 56rem the
  [card selector](2026-04-frontend-management-page-design.md#72-information-architecture-rules)
  replaces the header buttons. Both use `PaymentOrder` and the same server
  query. **Default order** clears `ordering`, restoring newest booking date
  first. Sorting returns to page one. Switching layouts preserves the order
  and page. While a new order loads, keep the sort controls mounted for
  keyboard input and hide the previous rows and actions.
- Status filter, open payments first. Each row shows payer, date, text,
  reference, reason or invoice, and amount. Cards below the table breakpoint.
  Show the bank currency and reversal sign only for a valid amount. Missing
  or invalid amounts display `—`.
  The filter stays in place while a list loads or is empty.
- `ImportBankFilesDialog` takes several files, uploads them one after another
  and sums the booking, reversal, duplicate and skipped counts. Fetch the
  final community-wide open count after the last file. Name each refused file
  with its reason and continue. If access changes, stop and retain the results so far. Refresh imports, payments and invoice views even after a failed
  upload, since some bookings may have committed.
- Only `AssignPaymentDialog` loads sent invoices and filters to positive
  balances. List the named invoice, up to three suggestions, then the rest.
  Whole invoice numbers in free text rank ahead of exact outstanding amounts.
  Break ties by payer name (ignoring titles), due date and invoice number.
  Preselect a sole match. Show the outstanding amount below the selected
  invoice. Accept a comma or point, reject fractional cents and guard against
  double clicks. An offline assignment fails immediately. Only an explicit
  retry resubmits the original balance after a lost response. Report any remainder.
- Only writers see actions on open payments. Left-align the buttons under
  the actions heading in tables and on a full-width line below the outcome
  in cards. **Assign** comes first with a compact outline and lines up across
  rows even when the closing label changes. It requires a CHF credit with a
  positive balance on or after the Swiss booking date. Batch totals without
  details cannot be assigned.
- **Close without an invoice** or **Close remainder** stays visible in red
  even when assignment is unavailable. Confirmation warns that the payer's
  name and message will be permanently deleted. Closing a remainder names
  the amount and keeps existing bookings. Submit the displayed balance with
  an optional note and refuse stale balances.
- Cancelling either dialog returns focus to its opener. If a decision removes
  the focused row, `useListFocus` moves focus to the list.
- `ImportHistory` shows all five counts in a disclosure below the list.

Types `BankImport`, `BankImportResult`, `BankTransaction`,
`BankTransactionStatus` and `BankTransactionReason` live in `src/types/api.ts`.
Requests use `src/lib/api/bankPayments.ts`. Components, the focus hook and
`bankPayments.ts` (including `BankInvoiceChoice`) live in `src/features/bankPayments/`.

## 11. Remaining risks

- Banks can omit payments. Managers must compare the account statement.
- Without bank identifiers, a differently grouped report may not match
  the original entry. Check possible duplicates against the statement.
- Large imports may time out. Retry the same file to finish matching.
- Shared balances are snapshots at export. Transfers between installations
  do not synchronise later bookings. Move communities sharing an account
  together and reconcile transactions made between exports.

## 12. Test plan

- `backend/invoices/test_camt054.py` (53 test functions): both versions, batches,
  incomplete batches, currencies, reversals, references, identity, refusals
  including DTD and entity attacks.
- `backend/invoices/tests_bank/` (112 test functions): the table in
  section 7, repeated and fuller files, reversals in either order, several
  communities on one account, concurrent imports, retries, decisions, permissions and audit.
- `backend/testing/camt.py` builds the synthetic files. No real bank data is used.
- `backend/zev/test_transfer.py`, `test_purge.py`, `test_participant_retention.py`,
  `backend/privacy/test_sweep.py`, `backend/exports/test_participant_data.py` and
  `backend/backups/` cover section 9.
- `frontend/tests/bank-payments.test.ts` (34 tests) covers paging, header and card sorting,
  choices, amount display and default amounts, several files with one failure, empty state,
  booking in full and in part, double click, explicit retry after reconnect,
  refusal, row action visibility
  and order, focus after Escape, Cancel and row removal, warnings about
  deleting payer details, closing with a note and read-only access.
- `frontend/screenshots/billing-presentation.spec.ts` checks that **Assign**
  lines up on payment cards with different closing labels.

### Acceptance criteria

- [x] A matching CHF payment without a duplicate warning is booked on a sent invoice.
- [x] Importing a file twice, or a payment alone and in a batch, books it once.
- [x] Partial, over- and double payments and reversals leave correct balances.
- [x] Every payment that is not booked is listed with its reason.
- [x] Another community's payments are not stored or named to people without access.
