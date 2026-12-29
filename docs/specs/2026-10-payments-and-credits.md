# Feature Spec: Payments, credit notes and corrections of paid invoices (#388)

- Spec ID: SPEC-2026-10-payments-and-credits
- Status: Implemented (phase 1, payments and `approved_at`; phase 2, credit notes and corrections; phase 3, credit application and refunds)
- Scope: Major
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-10-15
- Target Release: —
- Related Issues: [#388](https://github.com/splattner/openzev/issues/388), #382 (batch mark-paid and QR-reference matching build on `Payment`), #515 (LEG)
- Related ADRs: 0006 (amended), [0037](../adr/0037-issued-invoices-are-corrected-not-deleted.md)
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

An invoice can turn out wrong after it has been sent and paid: bad meter readings, a tariff
corrected retroactively, the wrong participant. Today:

- `workflow.cancel_invoice` refuses paid invoices ("Paid invoices cannot be cancelled."). `paid` is
  final (ADR 0006).
- `engine._discard_replaceable_invoices` deletes every overlapping `draft` or `cancelled` invoice on
  regeneration, but `Zev.next_invoice_number()` has already used up its number. The reissued
  invoice leaves an unexplained gap in the number sequence.
- No payment is recorded. `mark_invoice_paid` changes the status and stores no amount or date.
- The aggregations disagree. `financial_summary.py` counts only `PAID` invoices, while
  `annual_statement.py` and `annual_report.py` count every invoice that isn't `CANCELLED`, drafts
  included.

**Outcome:** a paid invoice can be corrected without losing the audit trail, and what the
participant paid moves onto their next invoice:

1. **Payments** record what was received: amount and date, partial payments included.
2. **Credit notes** (Gutschriften) document money owed back. A full reversal cancels the original. A
   partial credit corrects an overcharge and leaves the invoice in place.
3. **Applying credits:** the next invoice deducts open credits after VAT, and a participant who
   leaves can be refunded.
4. **Retention:** an invoice that was ever approved is never deleted by regeneration (ADR 0037).

### 1.1 Changes to #388 since it was written (2026-08-03)

| Issue text | This spec |
|---|---|
| Retention marker `sent_at` | `approved_at`. A PDF can be downloaded once the invoice is approved (`download_pdf` checks no status), and the [LEG draft](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction) also bases retention on approval. |
| "Never let an invoice go negative" | Invoices *are* already negative: a producer whose feed-in credit is larger than their consumption gets a negative `total_chf` (`test_engine_vat_producer_credit.py`, `test_engine_edge_cases.py`), and the QR bill then fails to build and is left off. v1 corrects only invoices with `total_chf > 0` (§2, out of scope). |
| Credit copies `vat_rate` | Copies `vat_rate` **and** the source invoice's VAT mode (worked out from its fields, §4.4), because there are now three modes (`not_registered`, `inclusive`, `registered`, ADR 0016) and the invoice has `vat_base_chf` and `embedded_vat_chf` (#957). §4.4 gives the VAT split. |
| `Credit.remaining_chf` stored | Derived from the applications and refunds (§4.4). A stored balance drifts when a draft that consumed credit is deleted by cascade. |
| Permissions open | ZEV managers (`access.can_manage`) record payments and correct invoices. Every correction is audited. |
| #382 as a partner | #382 has shipped (`f687104c`), but it only reordered the batch actions. Batch mark-paid and QR-reference matching still don't exist. The QR bill carries no QRR/SCOR reference, only the invoice number in `additional_information`. Both remain follow-ups. |
| — | New since the issue: the ZEV transfer archive (`zev/transfer/schema.py`), the backup registry (`backups/registry.py`) and the ZEV purge (`zev/purge.py`) have to carry the new tables. |

## 2. Scope

### In scope

| Phase | PR | Area | Details |
|---|---|---|---|
| 0 | this spec | docs | This spec, ADR 0037 |
| 1 | Payments | model | `Payment`. `Invoice.approved_at`. Data migration creating payments for existing paid invoices and filling `approved_at`. |
| 1 | Payments | workflow | `record_payment`, `delete_payment`. `mark_invoice_paid` records one full payment. `cancel_invoice` and invoice deletion refuse invoices that have payments. |
| 1 | Payments | retention | Regeneration and `can_delete_invoice` spare issued invoices |
| 1 | Payments | reports | One aggregation rule, "issued and not cancelled", for the financial summary, annual statement and annual report (§4.6) |
| 1 | Payments | frontend | Record-payment dialog. Payments card on the invoice detail page. "Partly paid" badge. |
| 2 | Credits | model | `Credit`, the credit-note number sequence on `Zev`, the credit-note PDF |
| 2 | Credits | workflow | `correct_invoice` (full reversal / partial credit) |
| 2 | Credits | integration | Transfer archive, backup registry, ZEV purge, participant visibility, audit |
| 2 | Credits | frontend | Correct-invoice dialog. Credits on the invoice detail page and on the participant's invoices page. |
| 3 | Application | model | `CreditApplication`. `Invoice.credit_applied_chf`, `Invoice.amount_due_chf`. Credit refund. |
| 3 | Application | engine | Generation uses up open credits. Regeneration and cancellation give them back. |
| 3 | Application | consumers | QR bill, invoice PDF, email `{total_chf}`/`{amount_due_chf}`, period overview, dashboard, MCP (§4.7) |

### Out of scope

- Correcting invoices with `total_chf <= 0` (net payouts to producers). `correct_invoice` refuses
  them with a clear error, and payments on them are kept as they are today (§4.2). This needs
  negative credits, i.e. a balance the participant owes, which then raise the next invoice. Every
  credit rule would have to handle both signs.
- Goodwill or deposit credits without a source invoice. `Credit.source_invoice` is nullable so they
  can come later.
- Emailing a credit note on its own. In v1 it can be downloaded, appears in the participant portal,
  and is referenced on the invoice that uses it.
- Overpayment. `record_payment` refuses more than the outstanding amount. A follow-up could turn an
  overpayment into a credit.
- Bank-statement import, QRR/SCOR reference on the QR bill, batch mark-paid (#382 follow-ups).
- Filing VAT corrections automatically with the ESTV.
- [Participant retention](2026-12-participant-retention.md) covers deletion and anonymisation.
- LEG documents. The [direct supply proposal](2026-12-leg-supply-decision.md#1-working-answers-for-the-first-offer)
  keeps each producer's claim. Extend consumer `Credit` with frozen seller and tax
  allocations before joint issue. [Receipt reversal](2026-12-leg-invoices-and-settlements.md#consumer-receipts)
  compensates confirmed cash. [Document correction](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction)
  retains `approved_at`. Producer adjustments and `LegExternalSettlement` track
  producer obligations and transfers separately. `correct_invoice` excludes payouts.

## 3. Actors, permissions, and ZEV scope

| Actor | Payments | Correct (`correct`) | Credits | Refund |
|---|---|---|---|---|
| `admin` | read, record, delete | yes | read, PDF | yes |
| manager (`access.can_manage`) | read, record, delete | yes | read, PDF | yes |
| viewer (`access.can_view`) | read | no (404 via the write-scoped queryset) | read, PDF | no |
| `participant` | no (invoice shows `paid_chf` / `outstanding_chf` only) | no | read own, PDF | no |

The action endpoints use `IsAuthenticated, HasZevAccess` and resolve the invoice through the
existing write-scoped `InvoiceViewSet` queryset, like `mark-paid`. A disabled ZEV refuses the write
actions for non-admins through `_deny_if_zev_disabled`. `CreditViewSet` scopes its queryset the way
`InvoiceViewSet.get_queryset` does: managers and viewers see their ZEVs' credits. A participant has no
live access (#862); the participant reads their credit notes from the document inbox (kind `credit_note`,
delivered when the PDF first exists, with the balance read live: `credit_figures`).

## 4. Data model and rules

### 4.1 `Invoice` additions

| Field | Phase | Type | Default | Notes |
|---|---|---|---|---|
| `approved_at` | 1 | `DateTimeField(null=True, blank=True)` | `None` | Stamped by `approve_invoice` and by the batch approval. Never cleared. Read-only in the serializer. |
| `credit_applied_chf` | 3 | `DecimalField(10, 2)` | `0` | What the engine set against the invoice at generation. **Frozen as issued**: releasing the applications on a cancellation does not change it, so a cancelled invoice keeps showing what it said. |
| `amount_due_chf` | 3 | derived property, no column | — | `max(total_chf - credit_applied_chf, 0) + due_rounding_chf` when `total_chf > 0`, otherwise `total_chf`. `due_rounding_chf` (`DecimalField(10, 2)`, default `0`) is the 5-Rappen rounding of what remains after credit, set by `apply_open_credits` and frozen as issued. Derived because many code paths write `total_chf` directly and a stored column would drift. No data migration. |

Serializer additions: `approved_at`, `paid_chf` (sum of payments), `outstanding_chf` (amount due
minus `paid_chf`. Before phase 3 the amount due is `total_chf`), and, on the detail serializer, a
nested `payments` list for callers with `zev.access.can_view` on the invoice's ZEV (`null` for any other
caller; a participant has no live access to the invoice since #862 and reads `paid_chf`, `outstanding_chf` and
the amount due from the inbox row's `invoice_figures`). Phase 2 adds `credits` (credit notes whose source is this invoice). Phase 3
adds `credit_applied_chf`, `amount_due_chf` and `credit_applications`. In the list serializer,
`paid_chf` comes from a `paid_sum` `Subquery` annotation so the list query count doesn't grow; detail
reads and the period overview prefetch `payments`. `outstanding_chf` is `"0.00"` for a cancelled
invoice.

**Issued:** `invoices.models.issued()` returns
`Q(approved_at__isnull=False) | Q(status__in=(approved, sent, paid))`, next to
`sent_to_participant()`. The status clause covers rows written without the workflow (seed data,
direct status writes), the same way `sent_to_participant()` covers a missing `sent_at`.

### 4.2 `Payment` (phase 1)

**Model:** `invoices.models.Payment`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` pk | `uuid4` | |
| `invoice` | `ForeignKey(Invoice, CASCADE, related_name="payments")` | — | CASCADE so the ZEV purge and an admin delete of a never-issued invoice still work. The API refuses to delete an invoice that has payments (§4.5). |
| `amount_chf` | `DecimalField(10, 2)` | — | Not zero. Same sign as the invoice's amount due. |
| `paid_on` | `DateField` | today (Swiss civil date) | Not in the future |
| `note` | `CharField(500, blank=True)` | `""` | e.g. a bank reference |
| `source` | `CharField(20)`, choices `manual` \| `mark_paid` \| `backfill` \| `bank_file` | `manual` | How the row was created |
| `paid_notice_pending` | `BooleanField(editable=False, db_default=False)` | `False` | Internal flag until a bank import finishes checking reversals |
| `bank_transaction` | `ForeignKey(BankTransaction, SET_NULL, null=True, related_name="payments")` | — | The bank payment this row was booked from ([bank payments](2026-12-bank-reconciliation-camt054.md)) |
| `created_by` | `ForeignKey(User, SET_NULL, null=True)` | — | |
| `created_at` | `DateTimeField(auto_now_add=True)` | — | |

Ordering `["paid_on", "created_at", "id"]`. Check constraint `amount_chf <> 0`.

The amount due is `total_chf` until phase 3 (`workflow.amount_due`); `workflow.paid_chf(pk)` sums
the payments. Every function below locks the invoice row (`select_for_update`) and decides against
its committed state, like `_lock_and_transition`. Each returns the `before` diff dict
(`{"status": …}`), with the booked payment under `"payment"` where there is one.

**`record_payment(invoice, *, amount_chf, paid_on, note="", user=None, bank_transaction=None, cap_at_outstanding=False, notify_paid=True, expected_outstanding_chf=None, expected_updated_at=None)`**, in order:

- If supplied, compare the reviewed balance and modification time under lock (§5.1). Removing another payment can restore the same balance.
- The invoice must be `sent`: "Invoice is already fully paid." for `paid`, "Only sent invoices can
  receive payments." otherwise. An approved invoice has to be marked sent first. That keeps today's
  order (`sent → paid`) and avoids a new `approved → paid` transition.
- An amount due of zero or less (a producer payout) is refused: "This invoice has nothing to
  collect. Mark it as paid instead." Payouts are settled in full through `mark_invoice_paid`.
- `amount_chf > 0` ("The payment amount must be positive."), `paid_on` not after today ("The
  payment date cannot be in the future."), and `amount_chf ≤ outstanding` ("The payment exceeds
  the outstanding amount of CHF {x}.").
- For automatic bank bookings and assignments without an amount, `cap_at_outstanding=True`
  limits the amount to the locked outstanding balance before validation. An explicit amount
  above that balance is refused.
- Creates a `manual` payment, or `bank_file` with the supplied `bank_transaction`.
  When it covers the outstanding amount, the status moves
  `sent → paid`. Otherwise it stays `sent`, and "partly paid" is shown from `paid_chf ≠ 0`. There is
  no new status.
- Automatic imports pass `notify_paid=False` and notify participants only
  after checking the final invoice status following all reversals.

**`mark_invoice_paid(invoice, *, paid_on=None, user=None)`** keeps its endpoint and response. The
invoice must be `sent` ("Only sent invoices can be marked as paid."), `paid_on` defaults to today
and must not be in the future. It books the outstanding amount (negative for a payout) as one
`mark_paid` payment, or none when nothing is outstanding (a zero total), and moves to `paid`.

**`delete_payment(payment)`** removes a payment entered by mistake. If a concurrent request
already removed it, refuse without reopening the bank payment or clearing a closing note.
A payment from a bank file returns to the
open bank payments with the reason `payment_removed`, also when somebody had closed the rest of it. It is refused when the invoice is
not `sent`/`paid` ("Payments of a cancelled invoice cannot be removed."), and from phase 2 also
when a credit was derived from the invoice. When the invoice was `paid` and the rest no longer
equals the amount due, the status moves back `paid → sent`. That is a new transition, reachable only
here.

**`cancel_invoice`** gets a `guard` (new optional argument of `_lock_and_transition`, evaluated
under the row lock) that refuses an invoice with payments: "Invoices with recorded payments cannot
be cancelled."

**Backfill (migration `invoices/0023`):** every invoice with `status = paid` and a non-zero total
gets one `Payment` with `amount_chf = total_chf` and `source = backfill`. `paid_on` is the Swiss
civil date of the newest successful `AuditEvent` with `action_type = "invoice.mark_paid"` and
`target_id = invoice.pk`, falling back to `updated_at`. The reverse migration is a no-op.

### 4.3 `approved_at` (phase 1)

- Stamped with `timezone.now()` by `approve_invoice`, inside the locked `approval_fields` that also
  freeze the party copy. `approve-all` approves each draft through `approve_invoice` (#1022), so
  both paths stamp it.
- Backfill (migration `invoices/0023`), for any status: the newest successful `invoice.approve`
  audit event, else `sent_at`. Both prove the invoice was approved or went out, so a cancelled
  invoice with either is issued too. An approved/sent/paid invoice with neither (approved through
  `approve-all`, which audits per ZEV, not per invoice) takes `updated_at`. Any other invoice keeps
  `NULL` and behaves as it does today.
- Transfer archive: added to `INVOICE_FIELDS` as an optional field. An older archive's
  approved/sent/paid invoice, or one with `sent_at`, imports with `approved_at = sent_at` or the
  import time. Backup: covered by the `Invoice` model dump.

### 4.4 `Credit` (phase 2)

**Model:** `invoices.models.Credit`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` pk | `uuid4` | |
| `credit_number` | `CharField(50)` | — | `UniqueConstraint(zev, credit_number)` |
| `zev` | `ForeignKey(Zev, PROTECT, related_name="credits")` | — | Deleted explicitly by `zev/purge.py` before invoices, like `Invoice` |
| `participant` | `ForeignKey(Participant, PROTECT, related_name="credits")` | — | Same as `Invoice.participant` |
| `kind` | `CharField(20)`, choices `reversal` \| `adjustment` | — | Full reversal or partial credit |
| `source_invoice` | `ForeignKey(Invoice, PROTECT, null=True, related_name="credits")` | — | Required in v1. Nullable for later goodwill credits. |
| `reason` | `TextField` | — | Required, printed on the credit note |
| `amount_chf` | `DecimalField(10, 2)` | — | Gross, `> 0` (check constraint). Includes `rounding_chf` |
| `rounding_chf` | `DecimalField(10, 2)` | `0` | The 5-Rappen rounding (`Zev.invoice_rounding`) added to the exact credited amount. The VAT split and the creditable cap use `amount_chf − rounding_chf` (tariffs spec §5.1) |
| `vat_mode` | `CharField(20)` | — | The source invoice's VAT mode. `Invoice` doesn't store it, so it is worked out from the invoice: `embedded_vat_chf` set → `inclusive`, `vat_base_chf` set or `vat_chf ≠ 0` → `registered`, otherwise `not_registered`. Not `Zev.vat_mode`, which may have changed since. |
| `vat_rate` | `DecimalField(5, 4)` | — | Copied from `source_invoice.vat_rate` |
| `vat_chf` | `DecimalField(10, 2)` | `0` | VAT contained in `amount_chf`, see below |
| `embedded_vat_chf` | `DecimalField(10, 2, null=True)` | — | For `inclusive` only |
| `refunded_chf` | `DecimalField(10, 2)` | `0` | Cumulative refunds. |
| `refunded_on` | `DateField(null=True, blank=True)` | — | Latest refund date |
| `refund_note` | `CharField(500, blank=True)` | `""` | Latest refund note |
| `pdf_file`, `pdf_status` | as on `Invoice` | | Same render pipeline and status semantics as `InvoicePdfStatus` |
| `issuer`, `recipient` | `JSONField` | | Copied from `source_invoice` (frozen since approval, #761) |
| `created_by` | `ForeignKey(User, SET_NULL, null=True)` | | |
| `created_at` | `DateTimeField(auto_now_add=True)` | | |

**Number sequence:** new `Zev.credit_note_prefix` (`CharField(10)`, default `"CN"`) and
`Zev.credit_note_counter` (`PositiveIntegerField`, default `1`). `Zev.next_credit_note_number()`
uses the same locked allocator as invoice numbers (#1021). Both fields go into the ZEV
settings serializer and the transfer archive (the counter is pushed past the imported credits, the
same way `invoice_counter` is in `zev/transfer/importer.py`).

**VAT split:**

The correction accepts a gross amount, so it treats a partial credit as an invoice-wide reduction.
On a mixed invoice, the operator can reverse and regenerate the invoice to correct specific lines.
Use the original invoice's stored VAT for reversals. Apply current rules only
when generating the replacement (tariffs spec §4.8).

- Under the invoice lock, sum exact credit amounts (`amount_chf − rounding_chf`) before and after
  the new note. For each sum, divide by the source's issued payable `total_chf`, cap the share at 1,
  multiply by the magnitude of its stored VAT, and round half up to cents. These are the previous
  and current targets.
- Subtract the greater of the previous target and the VAT already issued in the source VAT's
  direction from the current target. Floor the result at zero and give it the source VAT's sign.
  Earlier excess reduces later allocations. Earlier shortfalls stay on the historical record for
  manual reconciliation. A single full credit or a sequence of credits issued under this rule
  allocates exactly the source VAT when the full payable amount is credited.
- Registered credits use `vat_chf`. Inclusive credits allocate `embedded_vat_chf` and carry zero
  charged VAT. Nonregistered credits carry zero charged VAT and a null embedded amount.

**Derived balance:** `remaining_chf = amount_chf - Σ active applications - refunded_chf`, exposed as
a queryset annotation (`Credit.objects.with_balance()`, a correlated `Subquery`/`Coalesce`, not a join) and a serializer field (computed from the prefetched applications). `with_status()` filters by it. A derived status is shown in the UI: `open`
(remaining > 0), `used` (remaining = 0 and no refund), `refunded` (`refunded_chf > 0` and
remaining = 0). The query rounds the difference to two decimal places so
SQLite's floating-point arithmetic cannot leave a fraction of a centime open.

**`correct_invoice(invoice, *, kind, reason, amount_chf=None, user=None, expected_credit_count=None) -> dict`** in
`invoices/workflow.py` returns the previous status, `credit` and `released_chf`.
On PostgreSQL it takes the shared participant-link lock for the ZEV before locking
the invoice row. [Contact removal](2026-12-participant-retention.md) takes the
exclusive lock before locking the ZEV and its invoices, so the correction can
allocate a credit number without waiting for a removal that needs its invoice.

**Phase 3 rules (decision 8).** The creditable amount stays *cash only*: payments less earlier exact credits.
A reversal credits the remaining cash subject to rounding and releases any applied credit.
The new note allocates VAT
only to the cash credited, using the issued invoice total as the denominator. Releasing an application
restores the earlier note's balance. Billed totals exclude the cancelled invoice's entire VAT.
If all settlement came from applied credit, or the cash remainder rounds to zero, the reversal cancels the invoice and
releases the applications **without** a credit note: `correct_invoice` returns `credit: None` and
`released_chf`, and the endpoint answers `201 {"invoice": …, "credit": null}`. With neither cash nor
applications the "already been credited" refusal stays. An adjustment is capped by cash, so an invoice
settled only by credit cannot be partially credited; it is reversed and regenerated. The audit metadata
gains `released_chf` (and null `credit_id`/`credit_number` for the credit-less case). The guard "sent
with no payments: cancel instead" stays.

1. Guards. The invoice is `paid`, or `sent` with `paid_chf > 0`. A `sent` invoice with no payments
   is simply cancelled. `total_chf > 0`. `reason` is not blank.
2. For `kind = reversal`, subtract earlier exact credits from cash received, then apply
   the ZEV rounding rule. Issue no note when no positive credit remains after rounding.
   The status moves to `cancelled`. This is the only cancellation of an invoice with payments.
3. For an adjustment, count all notes for this invoice in a separate query after locking it.
   Compare with the count the manager reviewed (§5.2). This also stops a retry after a lost response.
   Require `0 < amount_chf ≤ paid_chf − Σ (amount_chf − rounding_chf)` across earlier notes.
   Each note rounds independently. Five entries of CHF 20.03 exhaust CHF 100.15 of receipts
   even when the rounded notes total CHF 100.25. The invoice keeps its status and amounts.
4. For a positive rounded credit, allocate a number, issue the note and queue its PDF on commit.
5. Commit the correction and `invoice.correct` (§5.3) together. A rollback also discards
   the PDF callback and restores the number and any released applications.

Once a reversal has cancelled the invoice, the period can be regenerated as usual. The cancelled
original is kept (§4.5).

### 4.5 Retention and deletion (phase 1)

| Situation | Today | New |
|---|---|---|
| Regeneration finds a `draft`, never approved | deleted | deleted |
| Regeneration finds `cancelled` with `approved_at IS NULL` | deleted | deleted |
| Regeneration finds `cancelled` with `approved_at` set | deleted | **kept**. The new invoice is created next to it. |
| Regeneration finds `approved`/`sent`/`paid` | blocked (409) | blocked (unchanged, `replacement_blocker`) |
| Non-admin `DELETE` | draft or cancelled | draft or cancelled **and** `approved_at IS NULL` |
| Admin `DELETE` | any | any invoice **without payments**, and from phase 2 without credits. An admin can still remove an issued invoice that never received money. |
| `cancel` with payments | — | refused: "Invoices with recorded payments cannot be cancelled." (phase 2 points to `correct`) |

Regeneration selects replacements with
`status__in=[DRAFT, CANCELLED], approved_at__isnull=True` and deletes them through
`reading_impact.settle_regeneration` only after creating the replacement. `can_delete_invoice` uses the same
condition. ADR 0006's "regeneration may replace only draft/cancelled invoices" becomes "only never
issued draft/cancelled invoices".

**Several invoices for one participant/period.** These queries are checked against kept cancelled
invoices:

- The period overview and period ZIP use `period_invoice_order()`. A live replacement wins
  even if a legacy transfer imported the cancellation last. With only cancellations, show
  a cancelled draft first, then the latest approval and its generation eligibility.
  Break ties by newest creation time, then highest ID.
- `readiness._bulk_invoice_steps` / `_load_bulk` use the same order within each participant
  and skip cancelled rows in the counts.
- `readiness.resolve_cockpit_period` (`status == CANCELLED: continue`) and `_bulk_generation_steps`: skip
  cancelled already.
- `financial_summary` overlap deduplication ("newest wins"): it must ignore cancelled invoices
  before deduplicating. This falls out of §4.6.
- `mcp_server/tools/explain_invoice.py` already skips `cancelled` rows when it looks for the
  previous invoice.

### 4.6 One aggregation rule (phase 1)

`uncancelled_issued_invoices(zev, participant=None)` scopes issued, uncancelled
invoices. `billed_invoices` restricts these to whole periods within the inclusive
window. For the annual report and both annual PDFs, `annual_invoices` reads
overlapping invoices once, separates crossing periods for disclosure and
prefetches items only for whole periods. The inbox statement applies
`sent_only` to both groups. The dashboard's all-time revenue has no period filter.

From phase 2, adjustment credits (`kind = adjustment`) inside the window are listed as negative rows
in the annual statement's invoice table and subtracted from its totals. Reversal credits are not,
because their source invoice is already excluded as cancelled. kWh figures in the annual statement
come from readings, not invoices, so a correction caused by readings changes them when the readings
change. That is intended and is noted in the user guide.

### 4.7 `CreditApplication` and `amount_due_chf` (phase 3)

**Model:** `invoices.models.CreditApplication`

| Field | Type | Notes |
|---|---|---|
| `id` | `UUIDField` pk | |
| `credit` | `ForeignKey(Credit, PROTECT, related_name="applications")` | |
| `invoice` | `ForeignKey(Invoice, CASCADE, related_name="credit_applications")` | CASCADE: deleting a never-issued draft gives the credit back automatically |
| `amount_chf` | `DecimalField(10, 2)` | `> 0` |
| `released_at` | `DateTimeField(null=True)` | Set when an issued invoice using the credit is cancelled. A released application no longer counts. |
| `created_at` | `DateTimeField(auto_now_add=True)` | |

**Engine:** after the invoice row is created, when `total_chf > 0`, `generate_invoice` calls
`workflow.apply_open_credits`. It locks the participant's credits in the ZEV (`select_for_update`,
`created_at, id`), then works out each balance in a separate query (PostgreSQL cannot lock rows under
an aggregate) and creates applications until `total_chf` is covered or the credits run out. Then
`credit_applied_chf = Σ`. `CreditApplication` has `ordering ["created_at", "id"]` and a check
constraint `amount_chf > 0`; *active* means `released_at IS NULL`. Line items, `subtotal_chf`, `vat_chf` and
`total_chf` are untouched, so tariff grouping and the allocation reconciliation tests keep holding.
When `total_chf <= 0`, no credit is applied.

**Release:** `cancel_invoice` (through the `on_transition` hook of `_lock_and_transition`) and the
reversal in `correct_invoice` set `released_at` on the invoice's active applications inside the same
locked transaction. Regeneration deletes drafts, and the cascade removes their
applications.

**Refund.** `refund_credit` locks the note before reading active applications. A draft
can hold credit, then release it after a refund and restore the same remainder.
Check both the remainder and cumulative refunds (§5.2). Book the whole remainder
and the `credit.refund` audit together. Only the latest date and note are stored on the credit.

**Payments:** `record_payment`, `mark_invoice_paid`, `delete_payment` and `outstanding_chf` use
`amount_due`. With an amount due of 0 on an invoice with a positive total, `mark_invoice_paid` books no
payment and moves to `paid`, and `record_payment` refuses ("The credit applied covers this invoice. Mark
it as paid instead."); payouts keep their message.

**Consumers of `total_chf` → decision:**

| Consumer | Uses |
|---|---|
| QR bill amount (`pdf._build_qr_svg`) | `amount_due_chf`. No slip when it is 0 (as today for ≤ 0). |
| Invoice PDF totals block and summary box | `total_chf`, then one "Credit note CN-… applied" line per application and "Amount due" (`credit_application_rows`, translated in de/fr/it/en); the summary box shows the amount due |
| Public invoice page | Shows the issued amount after credits and rounding, before any payments. See [participant access §5.1](2026-09-participant-invoice-access.md#51-tier-1--read-one-invoice) |
| Email variables (`email_context`, `Zev` email template help text) | `{total_chf}` unchanged, new `{amount_due_chf}`. The default template switches to `{amount_due_chf}`. |
| `outstanding_chf`, `record_payment` limit | `amount_due_chf` |
| Period overview, batch toolbar, `InvoicePeriodRowsTable` | Shows `amount_due_chf` when it differs from `total_chf` |
| `views_dashboard` revenue | `total_chf` of issued, non-cancelled invoices (all-time, `billed_invoices` without a window) minus adjustment credits whose source is one of them |
| Annual statement / report / financial summary | `total_chf` (the value billed). Credits listed separately (§4.6). |
| MCP `find_invoices` / `explain_invoice` | Adds `amount_due_chf`, `paid_chf`, and credits |
| `field_catalog_data` (template field catalogue) | Adds `amount_due_chf`, `credit_applied_chf`, `paid_chf` |

## 5. API contracts

All paths are under `/api/v1/invoices/`. On PostgreSQL, payment confirmations,
corrections and refunds take a ZEV key-share lock before locking the invoice
or credit. This keeps restore and purge from replacing the parent while the
booking and audit commit. If the target disappeared first, the API returns `404`.

### 5.1 Payments (phase 1)

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `invoices/{id}/payments/` | GET | `IsAuthenticated, HasZevAccess` (viewer and up) | Payments of the invoice |
| `invoices/{id}/payments/` | POST | `IsAuthenticated, HasZevAccess`, manager | Body `{amount_chf, paid_on?, note?}` → `201` with the updated `Invoice` (detail shape). Guard failures → `400 {"error": …}`. |
| `invoices/{id}/confirm-payment/` | POST | as POST above | Same payment with required positive `expected_outstanding_chf` (Decimal(10,2)) and `expected_updated_at` (invoice timestamp including microseconds). Either mismatch gives an audited `409 invoice_balance_changed`. |
| `invoices/{id}/payments/{payment_id}/` | DELETE | as POST | → `200` with the updated `Invoice`. `400` when the guard refuses. |
| `invoices/{id}/mark-paid/` | POST | unchanged | Optional body `{paid_on}`. Records the outstanding amount. Response unchanged. |
| `invoices/{id}/cancel/` | POST | unchanged | New `400` when payments exist |
| `invoices/{id}/` | DELETE | unchanged | New `400` when payments exist or (non-admin) the invoice was issued |

**`PaymentSerializer`** — fields `id, invoice, amount_chf, paid_on, note, source, created_by_name,
created_at` (all read-only). The POST serializers accept the fields listed above.

### 5.2 Corrections and credits (phase 2/3)

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `invoices/{id}/confirm-correction/` or `invoices/{id}/correct/` | POST | `IsAuthenticated, HasZevAccess`, manager | Body `{kind, reason}` plus `{amount_chf, expected_credit_count}` for adjustments → `201 {invoice, credit}` (nullable credit). Require a nonnegative integer count. A mismatch gives `409 invoice_credits_changed`. An adjustment rounded to zero gives `400 credit_rounds_to_zero`. |
| `credits/` | GET | `IsAuthenticated` (scoped queryset) | Filters `zev_id`, `participant_id`, `source_invoice_id`, `status` (`open`, `used`, `refunded`; anything else `400`) |
| `credits/{id}/` | GET | as list | |
| `credits/{id}/pdf/` | GET | as list | Like `invoices/{id}/pdf/`, `404` before the render |
| `credits/{id}/generate-pdf/` | POST | manager | Queue a render. `202 {pdf_status: "pending"}`, `400` for a disabled ZEV (non-admin), `503` if it could not be queued. The UI offers it while there is no document and none is pending |
| `credits/{id}/confirm-refund/` or `credits/{id}/refund/` | POST | manager (`IsAuthenticated, HasZevAccess`, write-scoped: viewer and participant get 403 or 404) | Body `{expected_remaining_chf, expected_refunded_chf, refunded_on, note?}` → `200 Credit`. Require two Decimal(10,2) fields matching the locked positive remainder and nonnegative cumulative refund. A mismatch gives `409 credit_balance_changed`. Invalid body, future date or disabled ZEV (non-admin) gives `400`. Workflow denials are audited. |

The browser uses only the `confirm-*` routes. Older servers lack these routes.
Missing confirmation fields give `400` on either route for adjustments and refunds.

**`CreditSerializer`** — fields `id, credit_number, zev, participant, participant_name, kind,
source_invoice, source_invoice_number, reason, amount_chf, vat_mode, vat_rate, vat_chf,
embedded_vat_chf, rounding_chf, remaining_chf, refunded_chf, refunded_on, refund_note, status, applications,
pdf_url, pdf_status, created_by_name, created_at, allowed_actions` (`generate_pdf`, `refund`; [invoice spec §6.3](2026-03-invoice-lifecycle-and-communication.md#63-allowed-actions-per-invoice)). All read-only. `applications` is a nested list
`[{id, invoice, invoice_number, amount_chf, released_at}]`.

### 5.3 Audit events

| `action_type` | Target | Changes / metadata |
|---|---|---|
| `invoice.payment_record` | `invoices.Invoice` | `{"status": before/after}`, metadata `{amount_chf, paid_on, payment_id}` |
| `invoice.payment_delete` | `invoices.Invoice` | same. Also written when a bank file [reverses the payment](2026-12-bank-reconciliation-camt054.md#7-matching) |
| `invoice.mark_paid` | unchanged | metadata adds `{amount_chf, payment_id}` |
| `invoice.correct` | `invoices.Invoice` | `{"status": …}`, metadata `{kind, credit_id, credit_number, amount_chf, released_chf, reason}` |
| `credit.refund` | `invoices.Credit` | metadata `{amount_chf, refunded_on}` |

Denied attempts are recorded with `AuditEventStatus.DENIED`, the same way
`_perform_status_transition` does it.

## 6. Async and integration behavior

- **Credit-note PDF:** rendered the same way as invoices (`pdf_status` pending → ready/failed,
  [failed by the sweep](2026-03-invoice-lifecycle-and-communication.md#81a-interrupted-jobs) if the worker was killed,
  conditional update when the file is stored). Local files follow the
  [invoice render naming rule](2026-03-invoice-lifecycle-and-communication.md#81-pipeline)
  using the credit UUID and PDF bytes. Template `templates/invoices/credit_note_pdf.html`
  on the shared PDF design base (SPEC-2026-08-contract-pdf-redesign), admin-editable like the other
  `PdfTemplate`s. The content: issuer, recipient, credit number and date, "Credit note for invoice
  INV-… dated …", the reason, the credit total and any rounding, and a
  note that the amount is set against the next invoice or refunded. There is no QR bill.
  The default template uses `tr.vat` for the issuer's VAT number in the invoice language.
  It labels any charged VAT as included in the credit total and identifies
  the nominal rate as the original invoice's rate. German uses `MWST` in all
  three labels. The rate keeps Django's `floatformat:"-2"` precision and a
  nonbreaking space before `%` (e.g. `8.10 %`). Rounding, the credit total and
  included VAT share a CHF column and right-aligned 9 pt tabular figures.
  The original invoice's rate follows its label in parentheses on a
  left-aligned, regular-weight row spanning all three columns.
  The template context still exposes `net_chf` and
  `vat_rate_percent` for custom templates.
  After a successful render `generate_credit_pdf_task` hands the bytes to the participant inbox once, under the
  credit number (`inbox.producers.deliver_credit_note`, SPEC-2026-11-participant-document-inbox §6.2); a later
  re-render does not change the delivered copy.
- **Transfer archive:** payments, credits and `credit_applications` travel nested under their invoice
  (an application names its credit by `credit_number` and is imported once every credit exists), plus
  `Zev.credit_note_prefix` and `credit_note_counter`. The credit PDF bytes go into the same optional
  PDF section as invoice PDFs. Older archives import without these sections.
- **Backups:** `ZevPart("invoices.Payment", "invoice__zev")`, `ZevPart("invoices.Credit", "zev")`,
  `ZevPart("invoices.CreditApplication", "credit__zev")`, and a `MEDIA_FIELDS` entry for
  `Credit.pdf_file`.
- **ZEV purge:** deletes `CreditApplication`, then `Credit`, then invoices (whose cascade removes
  payments). The Django admin registers `CreditApplication` read-only.
- **Participant deletion** raises `ProtectedError` for any invoice or credit, including
  an adjustment with no source invoice. The participant API refuses the operation with
  HTTP 400 (`accounting_history`). Payment rows stay attached to their invoices.
  Removing contact details returns HTTP 400 (`open_credits`) while any credit has
  a positive balance. Invoice detail refreshes the community's participant list
  after a correction or refund so that the removal action reflects that balance.
- **Seed demo:** one partly paid invoice, one reversal with its regenerated replacement (which uses the
  reversal's credit), one adjustment credit applied to the following period. The corrections are seeded
  before the open period is billed so its invoices pick the credit up.

## 7. Frontend

Container choices follow the UI patterns spec from open PR #1015 if it has landed, otherwise
SPEC-2026-04. All text goes through i18n (de, fr, it, en).

### 7.1 Phase 1

- **Billing period table.** A sent row offers "Mark paid", labelled "Mark rest as paid" once
  `paid_chf ≠ 0`. It books the outstanding amount. The overflow menu offers "Record payment"
  when `allowed_actions` includes `record_payment` and opens the same dialog as invoice detail.
  A booking refreshes the submitting period, the invoice lists (including mine), and that
  community's readiness, readiness list and attention views.
- **Payments card.** Managers can record and settle payments from detail when allowed.
  A partly paid invoice uses the label "Mark rest as paid". The card shows the received and
  outstanding amounts (or the cancelled status) and each payment's date, amount, note or
  source, and recorder. Balances follow the [money rule](2026-10-ui-patterns-and-component-catalog.md#104-money).
  Managers can confirm removal on a
  sent or paid invoice without credit notes. The card is hidden for participants and when there are no payments or
  settlement actions. A change refreshes the invoice lists (including mine), credits,
  period overviews, readiness, readiness list and attention views.
- **Payment updates.** Recording, settling or removing a payment applies the full returned invoice
  to detail immediately. Earlier reads or payment responses cannot overwrite a newer balance.
  Payment actions in the submitting table or card stay disabled while saving, even if its dialog
  closes. The server checks the live balance under the invoice lock. After navigation, success
  still refreshes the original billing views. Feedback stays in the submitting view, and results
  from an ended session are ignored.
- **Record payment dialog** (`RecordPaymentModal.tsx`). A `FormModal` (480px) with amount
  (defaults to `outstanding_chf`, validated `> 0` and `≤ outstanding` inline), paid on
  (`CivilDateInput`, defaults to today, `maxDate` today) and an optional note, submitted through
  `FormModalFooter`. Mounted by the detail Payments card and by `InvoicesPage` for the row menu,
  which passes the optional `invoiceNumber` for a line naming the invoice.
  Without a valid outstanding amount the dialog blocks submission and asks the
  operator to reload. An unknown balance never implies payment. Keep the balance
  and modification time seen on opening for retries. Payment, bank assignment and
  adjustment inputs accept a point or comma and compare integer cents. Distinguish
  invalid formats, fractional cents and nonpositive amounts. A trailing separator
  blocks submission but shows an error only after focus leaves the input.
- **Partly paid** (`invoiceStatus.ts` `isPartlyPaid`): a `sent` invoice with a valid, nonzero `paid_chf`.
  `InvoiceStatusBadge` takes an optional `paidChf` and then reads "Partly paid" (detail page, admin
  invoice list, My documents). In the period table's progress
  (`invoiceRowState.ts`), the paid step is `active` with reason `partlyPaid`.
- API client (`lib/api/invoices.ts`): `recordPayment(invoiceId, body)`,
  `deletePayment(invoiceId, paymentId)`, `markInvoicePaid(invoiceId, paidOn?)`.
- i18n: `invoice.status.partlyPaid`, `pages.invoices.progress.reasons.partlyPaid`,
  `pages.invoices.markRestPaid` (the shared "rest as paid" label of the period row and the detail
  card), `pages.invoiceDetail.payments.*` in de, fr, it, en.

```typescript
export interface Payment {
    id: string
    invoice: string
    amount_chf: string
    paid_on: string
    note: string
    source: 'manual' | 'mark_paid' | 'backfill' | 'bank_file'
    created_by_name: string | null
    created_at: string
}
// Invoice gains:
//   approved_at?: string | null
//   paid_chf?: string
//   outstanding_chf?: string
//   payments?: Payment[] | null     // detail only; null for a participant
```

### 7.2 Phase 2

- **`CorrectInvoiceModal.tsx`** chooses a reversal or an adjustment and requires a reason.
  `InvoiceCorrectionButton` follows `allowed_actions` (`correct`, `adjust`). For an adjustment,
  cap the input at cash received less previous exact credits, computed in cents (§4.4).
  Keep the note count seen on opening across retries. If it changes on refresh, block
  submission and ask the manager to review the notes. Name the selected action on the submit
  button. A reversal quotes the amount before any rounding and can issue no note.
- Credit submissions disable edits and never queue offline. On uncertain outcomes, warn the
  manager to check existing bookings even when a refresh removes the dialog. Keep inputs
  while the dialog remains available. Only a conflict matching the confirmation closes it.
  Refresh the invoice, billing views, participants and inbox after success, conflict or an
  unconfirmed response. Adjustments need a fresh read because `updated_at` can stay unchanged.
- **`InvoiceDetailPage.tsx`**: a "Credit notes" card (`InvoiceCreditsCard`: number, date, kind, amount,
  reason, PDF) that also carries the "Correct invoice" action. The original lists its own credit notes;
  the cancelled original and its replacement link to each other (`replaced_by` / `replaces`, phase 3). Removing a payment is hidden once
  credits exist.
- **`DocumentsList.tsx`** (My documents): the participant's credit notes with PDF download, amount and what is left.
- `Credit` type and `listCredits`, `getCredit`, `correctInvoice`, `downloadCreditPdf`.

### 7.3 Phase 3

- Invoice totals in `InvoicePresentation.tsx`, `InvoicePeriodRowsTable.tsx` and `DocumentsList.tsx`
  show "Amount due" when it differs from the total. Public links label the issued amount (§4.7).
- **`InvoiceDetailPage.tsx`**: the accent "Total" tile carries "Amount due after credit: CHF x" as its
  hint, and a "Credit applied" card (`InvoiceAppliedCreditsCard`, below the figures, above the payments)
  sets out the invoice as the PDF prints it: a two-column table (item, amount in CHF) with the invoice
  total, one negative row per unreleased application ("Credit note CN-…", with "from invoice" and a link
  to the credit's source invoice), any nonzero signed `due_rounding_chf` and an "Amount due" footer.
  Show the card on a non-cancelled invoice with positive `credit_applied_chf`, even if rounding
  brings the amount due back to the total.
- `RefundCreditModal` shows the remaining amount and, for repeat refunds, the cumulative
  amount and latest refund date. Submit the values seen on opening (§5.2).
- `Invoice` gains `credit_applied_chf`, `amount_due_chf`, `credit_applications`. Each application carries
  `credit_source_invoice` and `credit_source_invoice_number` (null for a credit without a source invoice).
- A corrected invoice no longer drops out of sight once the period is regenerated: the invoice gains
  `replaces` and `replaced_by` (see the lifecycle baseline), the Billing row shows "Replaces INV-x
  (Cancelled)" and the detail pages link the cancelled original and its replacement both ways.

## 8. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| A consumer keeps reading `total_chf` as the amount owed | High | The §4.7 table. The QR bill and `outstanding_chf` switch in the same PR as `amount_due_chf`. Tests on the QR amount. |
| Backfilled `paid_on` is imprecise | Low | Taken from the audit event where one exists. `source = backfill` marks it. |
| Two drafts for one participant use up the same credit | Medium | Credits are locked with `select_for_update` during generation. The balance is derived, not stored. |
| Retained cancelled invoices confuse the period views | Medium | Ordering checked (§4.5) and pinned by tests |
| VAT on a credit for a VAT-registered ZEV that has already filed the quarter | Medium | The credit note carries the original `vat_rate` and VAT amount. The user guide explains booking it in the current period. No automation. |
| Correcting payouts (`total_chf <= 0`) is still impossible | Medium | Refused with a clear error. Out of scope, named in ADR 0037. |
| Accidental loss of invoices and payments through participant deletion | High | Both participant foreign keys use `PROTECT` (§2). |
| Overlap with #1021 (numbering) and #1022 (approval) | Low | Both merged before phase 1; it builds on them. The credit sequence reuses #1021's allocator. |

## 9. Test plan

Phase 3 lists the intended tests; their names and counts are filled in when they land.

### Phase 1 — `invoices/test_payments.py` (33 tests)

**`PaymentWorkflowTests`** (10): `test_record_partial_payment_keeps_invoice_sent`,
`test_payments_covering_total_mark_invoice_paid`, `test_payment_above_outstanding_is_refused`,
`test_payment_on_approved_or_draft_is_refused` (draft, approved, cancelled),
`test_payment_in_the_future_or_not_positive_is_refused`,
`test_mark_paid_records_the_outstanding_amount` (rest after a partial payment, dated, `mark_paid`),
`test_mark_paid_on_payout_invoice_records_negative_payment` (and `record_payment` refuses it),
`test_mark_paid_zero_total_has_no_payment`, `test_delete_payment_reverts_paid_to_sent`,
`test_approve_stamps_approved_at`.

**`PaymentApiTests`** (14): `test_confirm_payment_requires_review_after_a_lost_response`,
`test_failed_confirmation_audit_rolls_back_payment_and_revision`,
`test_record_payment_returns_updated_invoice` (`201`, `paid_chf`,
`outstanding_chf`, nested payments), `test_record_payment_above_outstanding_returns_400`,
`test_mark_paid_accepts_a_date` (and audit metadata), `test_list_shows_paid_and_outstanding`
(annotation), `test_remove_payment` (status back to `sent`, audit), `test_remove_unknown_payment_returns_404`,
`test_payment_audit_event`, `test_cancel_refuses_invoice_with_payments`,
`test_viewer_cannot_record_payment` (reads, cannot write),
`test_participant_reaches_neither_the_invoice_nor_its_payments` (detail `404`, list `403`),
`test_disabled_zev_refuses_payment_for_non_admin`, `test_approve_all_stamps_approved_at`.

**`RetentionTests`** (7): `test_regeneration_keeps_issued_cancelled_invoice`,
`test_regeneration_deletes_never_issued_cancelled_invoice`,
`test_owner_cannot_delete_issued_cancelled_invoice`,
`test_owner_can_delete_never_issued_cancelled_invoice`,
`test_admin_cannot_delete_invoice_with_payments`,
`test_period_overview_prefers_replacement_over_cancelled_original`,
`test_readiness_ignores_retained_cancelled_invoice`.

**`BillingRuleTests`** (1): `test_billed_invoices_excludes_drafts_and_cancelled`.

**`BackfillMigrationTests`** (1): `test_backfill_payments_and_approved_at` (payment amount, audit-dated
`paid_on` across midnight UTC, none for a zero total, `approved_at` from `sent_at` for paid and
sent-then-cancelled, `NULL` for draft and never-sent cancelled).

Also changed: `test_participant_invoice_visibility.py::ParticipantAnnualStatementSentOnlyTests::test_default_keeps_every_issued_invoice`
(was `test_default_keeps_every_uncancelled_invoice`: the draft no longer counts).
`zev/test_transfer.py`: `RoundTripTests::test_payments_and_approval_round_trip`,
`RoundTripTests::test_an_archive_from_before_payments_settles_its_paid_invoices`, and
`SchemaParityTests` covers `PAYMENT_FIELDS`.

### Phase 1 — frontend, `frontend/tests/invoice-payments.test.ts` (14 tests)

The card tests cover payment progress, action visibility, the dialog, entry, conflicts,
the saved balance and the distinction between missing and zero amounts.
`api-invoice-confirmations.test.ts` covers older servers rejecting all three confirmation routes.
`invoice-actions-hook.test.ts` covers row eligibility and write access.
`invoices-page-writes.test.ts` covers both entry points, response ordering, navigation and session changes.

### Phase 2 — `invoices/test_credits.py` (58 tests, 1 PostgreSQL-only)

**`CreditWorkflowTests`** (24): `test_reversal_of_paid_invoice_cancels_it_and_credits_what_was_paid`,
`test_credit_numbers_use_their_own_sequence`, `test_credit_note_prefix_is_configurable`,
`test_reversal_of_underpaid_sent_invoice_credits_the_payments_and_scales_vat`,
`test_full_reversal_copies_the_vat_exactly`, `test_full_reversal_copies_the_embedded_vat_of_an_inclusive_invoice`,
`test_the_vat_mode_comes_from_the_invoice_not_from_the_zev`,
`test_adjustment_within_the_cap_keeps_the_invoice`,
`test_adjustments_are_capped_by_what_was_paid_less_earlier_credits`,
`test_adjustment_needs_a_positive_amount`, `test_reversal_after_an_adjustment_credits_the_rest`,
`test_inclusive_adjustments_and_reversal_allocate_embedded_vat_once`,
`test_nothing_left_to_reverse_is_refused`, `test_payout_invoices_are_refused`,
`test_sent_invoice_without_payments_is_refused`, `test_other_statuses_are_refused`,
`test_a_reason_is_required`, `test_a_correction_is_not_repeatable_after_a_reversal`,
`test_delete_payment_is_refused_once_a_credit_exists`, `test_cancel_points_to_the_correction`,
`test_the_credit_amount_must_be_positive_in_the_database`, plus legacy overage, shortfall and
negative-VAT coverage.

**`CreditApiTests`** (21): `test_correct_returns_the_invoice_and_the_credit` (`201`),
`test_italian_invoice_and_credit_label_the_issuer_vat_number`,
generated pass-through-only and mixed invoice adjustments with PDF assertions,
`test_adjustment_retry_requires_review_even_if_another_payment_restores_the_cap`,
`test_failed_adjustment_audit_rolls_back_the_note_number_and_pdf`,
`test_correct_validates_the_body`, `test_guard_failure_returns_400_and_audits_the_denial`,
`test_audit_event_carries_the_credit`, `test_viewer_cannot_correct` (`403` or `404`),
`test_participant_cannot_correct`, `test_disabled_zev_refuses_non_admins_but_not_admins`,
`test_admin_delete_is_refused_once_a_credit_exists`, `test_removing_a_payment_is_refused_once_a_credit_exists`,
`test_regeneration_after_a_reversal_keeps_the_cancelled_original`,
`test_credit_list_is_scoped_and_filterable`, `test_participant_reaches_no_live_credit_note`,
`test_participant_gets_no_live_invoice_with_its_credits`,
`test_credit_pdf_is_404_before_the_render_and_served_after`,
`test_generate_pdf_queues_a_render_for_managers_only`, `test_credits_are_read_only`.

**`ConcurrentAdjustmentTests`** (1, PostgreSQL only) covers
`test_concurrent_retries_issue_one_note_and_queue_one_pdf`.

**`CreditPdfTests`** (8): `test_task_renders_and_stores_the_pdf`,
`test_rendering_again_replaces_the_stored_file`, `test_a_failed_render_is_recorded`,
`test_the_context_names_the_invoice_the_reason_and_the_vat`,
`test_missing_invoice_date_uses_the_swiss_creation_day_of_the_source`,
`test_no_vat_breakdown_unless_the_invoice_was_registered`, `test_the_document_is_in_the_invoice_language`,
`test_the_template_is_editable_and_previewable_by_admins`.

**`AnnualStatementCreditTests`** (4): `test_an_adjustment_is_a_negative_row_and_reduces_the_totals`,
`test_a_reversal_is_not_listed_and_leaves_no_trace_in_the_totals`,
`test_an_adjustment_on_an_invoice_reversed_later_is_dropped_with_it`,
`test_an_adjustment_outside_the_year_is_not_listed`.

Also changed: `zev/test_transfer.py` (`RoundTripTests::test_credits_round_trip_and_push_the_counter`;
`SchemaParityTests` covers `CREDIT_FIELDS`), `zev/test_purge.py` (the credit is deleted before its
invoice and counted), `zev/tests.py` seed tests (the closed month now holds one reversal and one
adjustment), the `backups` restore tests (credits are removed before their invoices), and
`invoices/test_field_catalog.py` (the `credit_note` template).

### Phase 2 — frontend, `frontend/tests/invoice-credits.test.ts` (13 cases)

`creditableChf` (received less exact credits, both rounding signs), action visibility
from `allowed_actions`, duplicate submission, offline failure, late responses and stale retries.
`InvoiceCreditsCard` lists the credit notes with a PDF icon named for the credit
note and a visible **Refund credit note** button when refunding is allowed.
The accessible name starts with the visible label and includes the credit number.
It offers **Generate PDF** where the
server allows it, stays hidden with nothing to show or
do, and issues a partial credit through the dialog (reason trimmed, amount capped, `correctInvoice`
called); `InvoicePaymentsCard` offers removing a payment only while no credit note exists.

### Phase 3 — `invoices/test_credit_application.py` (57 tests, 3 PostgreSQL-only)

**`EngineCreditTests`** (10): `test_credit_is_applied_after_vat_and_the_lines_stay_unchanged`,
`test_the_amount_due_floors_at_zero_and_the_remainder_carries_forward`,
`test_several_credits_are_used_oldest_first`, `test_only_the_participants_own_credit_is_used`,
`test_regeneration_releases_the_credit_and_the_replacement_reuses_it`,
`test_cancellation_releases_the_credit_and_the_next_invoice_reuses_it`,
`test_a_draft_holds_its_credit_until_it_is_cancelled`,
`test_nothing_is_applied_to_an_invoice_with_nothing_to_collect`,
`test_the_participant_with_a_reversed_invoice_gets_the_cash_back_on_the_replacement`, plus a
registered reversal settled with both cash and applied credit.

**`CorrectionWithAppliedCreditTests`** (7): `test_failed_reversal_audit_restores_invoice_application_and_note_number`,
`test_a_reversal_releases_the_applications_and_credits_the_cash_only`,
`test_the_reversal_of_a_credit_only_invoice_issues_no_credit_note`,
`test_an_adjustment_is_capped_by_the_cash_paid`,
`test_an_invoice_settled_by_credit_alone_cannot_be_partially_credited`,
`test_a_reversal_with_nothing_to_give_back_is_still_refused`, `test_the_audit_metadata_names_the_released_credit`.

**`PaymentWithAppliedCreditTests`** (5): `test_record_payment_is_limited_to_the_amount_due`,
`test_a_credit_covered_invoice_takes_no_payment_but_can_be_marked_paid`,
`test_mark_paid_books_the_rest_of_the_amount_due`, `test_a_payout_keeps_the_existing_message`,
`test_the_amount_due_is_derived_from_the_total`.

**`RefundWorkflowTests`** (5): `test_refunding_books_the_remainder`, `test_nothing_remains_to_refund_twice`,
`test_the_refund_date_cannot_be_in_the_future`,
`test_credit_held_by_a_draft_is_not_refundable_until_the_draft_is_gone`,
`test_a_partly_used_credit_reads_open_until_refunded`.

**`RefundAndCreditApiTests`** (11): `test_a_manager_refunds_the_remainder` (response, audit event),
`test_repeated_refund_conflicts_and_audits_the_denial`,
`test_refund_requires_the_reviewed_remainder_even_after_a_draft_releases_credit`,
`test_a_released_draft_cannot_make_a_lost_refund_repeatable`,
`test_a_failed_refund_audit_rolls_back_the_booking`, `test_the_body_is_validated`,
`test_a_viewer_cannot_refund`, `test_a_participant_cannot_refund_their_own_credit`,
`test_a_disabled_zev_refuses_non_admins_but_not_admins`, `test_the_credit_list_filters_by_status`,
`test_the_credit_shows_where_it_was_applied`.

**`InvoiceSerializerTests`** (7): `test_list_and_detail_carry_the_amount_due`,
`test_the_participant_has_no_live_view_of_the_invoice_but_sees_its_figures_in_the_inbox`,
`test_a_released_application_stays_visible_as_released`,
`test_the_list_query_count_does_not_grow_with_invoices`, `test_the_public_payload_carries_the_amount_due`,
and application references with and without source invoices.

**`AmountDueDocumentTests`** (7): `test_the_qr_amount_is_the_amount_due`,
`test_there_is_no_qr_slip_when_the_credit_covers_the_invoice`, `test_the_pdf_lists_the_credit_and_the_amount_due`,
`test_the_pdf_has_no_credit_lines_without_credit`, `test_the_credit_lines_are_translated`,
`test_the_email_variable_is_the_amount_due`, `test_the_default_email_asks_for_the_amount_due`.

**Others** (5): `DashboardRevenueTests::test_revenue_is_billed_less_partial_credits`,
`ParticipantDeletionTests::test_a_participant_with_credit_notes_cannot_be_deleted`,
`ConcurrentApplicationTests::test_two_generations_do_not_use_one_credit_twice`,
`test_refund_waits_for_draft_and_checks_the_committed_reservation` and
`test_confirmations_wait_for_restore_before_locking_invoice_or_credit` (last three PostgreSQL only).

Also changed: `zev/test_transfer.py` (`RoundTripTests::test_credit_applications_and_refunds_round_trip`;
`SchemaParityTests` covers `CREDIT_APPLICATION_FIELDS`; `export_and_clear` deletes applications first),
`zev/test_purge.py` (applications deleted and counted), `zev/tests.py` seed test (the adjustment is applied
to the open month), `invoices/test_readiness.py` (query budget 10 to 11 for the credit applications),
`invoices/test_credits.py` (`released_chf` in the audit metadata), `mcp_server/tests/test_tools.py`
(`find_invoices` amount due, `explain_invoice` credits applied and issued), `invoices/test_field_catalog.py`
(unchanged, green with the new tokens).

### Frontend

`frontend/tests/invoice-credit-application.test.ts` (12 cases): amount-due helpers and rendering, the
"Credit applied" card (rows, source-invoice link, amount-due footer, hidden on a cancelled invoice), reversal availability with applications only, the dialog without a partial credit for a
credit-only invoice, record-payment visibility by amount due, refund visibility and the refund dialog.
`invoice-row-layout.test.ts` gains 2 (the "Replaces" line and its link, nothing when nothing was replaced) and
`invoice-detail-replacement.test.ts` (3 tests) covers the header links both ways. The card cases include both signs of due rounding and stale refund recovery.

### Acceptance criteria

- [x] A partly paid invoice shows what was received and what is outstanding. Mark-paid still works
      in one click.
- [x] No invoice that was ever approved is deleted by regeneration or by a non-admin.
- [x] A paid invoice can be reversed. The original stays as cancelled with its number, a credit note
      PDF references it, and the period can be regenerated.
- [x] An overcharge can be credited partially without cancelling the invoice.
- [x] The next invoice deducts the credit after VAT. The QR bill asks for the amount due, never less
      than zero. The remainder is carried forward.
- [x] A remaining credit can be marked as refunded.
- [x] The financial summary, annual statement and annual report agree on which invoices count.
- [x] Payments, credits and applications survive the transfer archive and a backup/restore.
