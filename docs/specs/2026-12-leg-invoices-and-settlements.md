# Feature Spec: LEG phase 3 — Invoices and producer settlements

- Spec ID: SPEC-2026-12-leg-invoices-and-settlements
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-27
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0006 amended by 0037, 0011, 0016, 0038, 0041, 0045–0046, 0049, 0056–0057
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. Document responsibilities

Use the [frozen revision](2026-12-leg-pricing-preview.md#3-revision-and-period-contract). Retain own quantities without self-claims across roles. Agents buying another producer's energy still owe that producer.

**One invoice per buyer and period.** Every supplier needs joint billing and collection authority and [dated VAT coverage](2026-12-leg-pricing-preview.md#1-outcome-and-inputs). Missing terms block the entire affected invoice (`leg_terms_missing` in preview, 409 `leg_action_blocked` on single generation or approval). [Other invoices can proceed](#5-integration-and-acceptance). Check participant-period overlaps and duplicate claims.

Identify sellers, creditors, agent, collector and payee. Add `leg_purchase_energy` to `InvoiceItem.ItemType`. Keep LEG kWh separate from legacy totals. Use `fee` under the service provider. Combine amounts payable into one QR for positive debt.

**Mixed invoices.** Split supplier sections at registration changes. Show VAT number, basis, rate and tax only for registered taxable supplies. Omit even a zero-rate label for unregistered periods. Preserve attribution on statements, credits and corrections.

| Proposed record | Required evidence and constraints |
|---|---|
| `InvoiceLegSettlementEvidence` | Immutable supplier sections with monthly sources, matches, quantities, prices, party copies, obligations, dated registration status, VAT number where required, taxable basis, rates, VAT, gross, fees, credits and rounding. Use section totals throughout rendering, correction and reporting. No blended rate. |
| `LegProducerStatement` | Unique producer, period and revision. Number separately. Freeze counterparties, tax, delivered and billed kWh, gross claims, external references, receipts, maturity, settlements and balance at issue. No QR or negative consumer invoice. |
| `LegExternalSettlement` | Append-only transfer or recovery. Community and bank reference unique. Record signed CHF, date, proof, actor and allocations to producer claim chains and exact revisions. One parent per movement. Count only allocations, summing to the parent. |

Statements account for collections for all producers. Accept one effective document per claim and revision. Verify external issuer, unique reference, coverage, net, VAT and gross. Missing payout paperwork suspends only that payout. Missing seller, price or tax facts block the dependent invoice.

## 2. Entitlement, collection and payment

Record nonnegative claims, amounts due and receipts with payer and payee. Entitlement changes carry their sign. Transfers to producers are positive, recoveries negative. Reverse signs for counterentries. No cash event at CHF 0.00.

### Consumer receipts

1. Record confirmed cash once, with date, actor and unique community receipt reference. Honour valid designations. For undesignated receipts under the [example agreement](2026-12-leg-supply-decision.md#4-worked-contract-example), use remaining gross claims including separate fees and rounding.
2. Floor proportional shares to cents. Distribute leftover cents by descending remainder and stable claim ID, capped by outstanding share. Allocations must sum to the receipt and identify supplier, obligation and revision. Leave unmatched cash unresolved.
3. Track default and later recoveries by claim. Record authorised set-off and applied credit separately. Neither creates new cash. A payment from another consumer cannot fund this debt.

Use W under `invoices/invoices/{id}/` with shared revision fields. Positive postings require `paid_on`, unique `receipt_ref` and `proof_ref` alongside `Payment`. Preserve currency precision. Enforce one reversal per payment independently of operation ID.

| Manager operation on an invoice | Accounting effect |
|---|---|
| POST `payments/` | Record a verified positive `amount_chf` up to the outstanding balance and its allocations atomically. |
| POST `mark-paid/` | Confirm verified cash for the exact remaining debt using the same evidence. Reject a changed `expected_outstanding_chf` under lock. Zero outstanding changes status only. |
| DELETE `payments/{payment_id}/` | All posted LEG receipts are confirmed. Return 409 `leg_settlement_conflict`. Use `reverse/` instead. Ordinary invoice rules remain unchanged. |
| POST `payments/{payment_id}/reverse/` | Require `reason`, `reversed_on` and `proof_ref`. Append one full compensating entry per original and its exact inverse splits. Return 201 with reversal ID, effective balance and resulting recovery tasks. |

Use reversal for cash errors and [document correction](#4-changes-and-correction) for price or VAT changes. Reject conflicting proof or repeat reversals. If an allocation backs a credit or refund, preserve the receipt and return 409 `leg_settlement_conflict`. Block competing payouts until reconciliation.

Lock invoice, receipt, applications and affected claims together. Use net confirmed LEG receipts for `paid_chf`, correction caps, cancellation, summaries and status. Reopen underpaid invoices from paid to `sent`. Retain both entries and issue history. Rebook corrections as new receipts.

Recompute funding. Release only confirmed unexecuted reservations. Reconcile in-flight transfers before payout. Unresolved recourse suspends the affected settlement.

**Example.** Reversing C1's CHF 92.43 reopens that debt without changing seller claims. Recover CHF 60.00 from P1 under agreed terms if remitted. P2's CHF 32.43 loses funding.

### Producer balances

Track entitlement, documentary coverage, collection, maturity and outgoing cash separately. Consumer bills, statements and payouts can have independent cycles.

**Payout destination.** `Party` has no payout IBAN. The agent verifies the holder and IBAN from dated producer instructions in the external payment register. Store a restricted, versioned reference, producer ID and validity window. Never default to the collection account.

Bind reservations and confirmed transfers to the instruction version. Match proof to that version. At release, missing, expired or changed instructions block only the affected payout (`leg_document_pending`). Recheck reservations after changes and investigate possible execution before retry. Preserve settled history.

- `balance = documented target − net settled`. Count confirmed transfers, recoveries and authorised set-offs once. Retain the original claim chain across revisions.
- Reserve only documented, collected and due amounts less net settled and active reservations, floored at zero. Consume against proof or release on definitive non-execution. Investigate ambiguous movements. Correct booking errors with one proof-linked opposite entry.
- Recover excess against corrected entitlement or reversed funding under the agreed terms. A later due date alone causes no recovery. Hold disputed or superseded amounts. Bank execution is separate.

## 3. Release rules

At each transition [lock and revalidate](2026-12-leg-delivery-and-recovery.md#lock-order) actor, authority, holds, exact period, document coverage, current balances and frozen inputs. Replace draft applications atomically. Block stale revisions and pending dependent documents.

| Milestone | Number, evidence and visibility |
|---|---|
| Preview | No number or persisted document. |
| Draft | Assign invoice number via `Zev.next_invoice_number()` at generation. Reserve a unique payment reference. Watermarked preview for operators only. |
| Approved and issued | Approval is the issue event for retention and correction. Stamp `approved_at` and freeze parties, tax, credits, payee, reference, evidence and rendered bytes together. No separate issued state or recipient access yet. |
| Delivered | Confirmed provider handoff or verified manual handover publishes the exact issued bytes to the addressed inbox. Uncertain handoff awaits reconciliation. |
| Cancelled after issue | Preserve approval, number and immutable copies. Cancellation never restores draft eligibility. |

Test phase 3 in isolation. Live generation, approval and handoff require [phase 4 acceptance and per-LEG activation](2026-12-leg-delivery-and-recovery.md#invoicing-activation) across manual actions, batches and workers. Later VAT changes follow §4.

## 4. Changes and correction

Apply [ADR 0037](../adr/0037-issued-invoices-are-corrected-not-deleted.md) and [Payments and credits](2026-10-payments-and-credits.md). Preserve `approved_at` through cancellation. Reapprove changed quantities before repricing. Financial-only changes can reprice directly.

Recheck affected claims across billing cycles, including departed sellers, shared denominators, VAT, credit ownership and linked apartments. Keep periods fixed. Link equivalent revisions without reissue. Party or tax changes can be material at equal gross. **A person decides every material correction after issue.**

| Case | Action |
|---|---|
| Never issued | Replace draft atomically. |
| Approved or sent, unpaid without payments | Cancel and retain. Replace if due, rolling back both on failure. |
| Positive paid or sent with partial payment | Use `correct_invoice` with reason. Reversal cancels, credits eligible receipts less prior credits and releases applied credit. Regenerate where due. Adjustment keeps the invoice live and requires an exact reconciliation within remaining creditable cash. Preserve zero-note outcomes. |
| Seller splits | Extend `Credit` and `apply_open_credits` to frozen supplier allocations. Reverse net splits less prior credits. Cap adjustments per supplier, preserve tax and reconcile each correction. Restrict applications and refunds to entitled parties and compatible claims. Recover prior remittances explicitly. |
| Producer | Append `LegProducerAdjustment` unique by claim and effective revision, one successor per claim and predecessor. Freeze old statement, revised lines and tax, totals, signed delta, reason, actor and time. Number separately or verify corrected external evidence. Close changed payees to zero and open new claims separately. No payout through `correct_invoice`. |

**CHF 100 → 110 → 104.** Use the last documented target even if unpaid. Book +10 then −6. Recover 6 if 110 was transferred, or pay at most 4 when due if 100 was transferred. If 110 was never booked, record +4 directly. Preserve zero-delta factual corrections.

## 5. Integration and acceptance

Under `invoices/invoices/` retain authenticated R reads and W actions. Branch before ordinary allocation in `generate_invoice`, preview, replacement and `generate_invoices_for_zev`. Recheck coverage in overlap, regeneration, sibling links, readiness and period views. Map LEG conflicts before generic generation errors.

- POST `generate/` with participant, period and frozen revision → 201. Bind operation, actor, revision and generation. Recheck each transaction. Resume only unfinished eligible work.
- POST `generate-all/` checks each buyer against the frozen community and period revision. A common blocker or no eligible buyer gives 409 `leg_action_blocked` with scoped findings unless a more specific conflict applies. Otherwise return 202 with `queued: true`, `participant_count` (eligible buyers queued), `operation_id` and `blocked[]` (participant ID, code, findings).
- GET R `period-overview/` by community, period and `operation_id` reports each buyer as `queued`, `generated`, `blocked` or `failed`. Lost eligibility after enqueue blocks that buyer with a code and no draft. A stale shared revision stops remaining work but preserves completed results.
- POST `approve-all/` rechecks drafts synchronously. If all are blocked, return 409 with scoped findings. Otherwise return 200 with `approved` count and per-invoice `blocked[]`.
- Guard calculation preview, replacement, draft removal, single/bulk approval, cancellation, correction, §2 payments and credit refunds. Delete only unreferenced, unissued drafts.
- `invoices/leg-obligations/{id}/` exposes `statements/`, `adjustments/` and `settlements/` (GET R history, POST W §1–4 evidence and predecessor → 201 with ID and balance). POST W `invoices/leg-statements/{id}/approve/` → 200 frozen statement. Distinguish consumer and producer records and actions at `/billing/invoices` and its detail view.

| Planned module | Expected results |
|---|---|
| `invoices/test_leg_documents.py` | `test_joint_invoice` renders the [mixed example](2026-12-leg-supply-decision.md#4-worked-contract-example) with VAT only under P2, one payee and QR. `test_missing_mandate` blocks both generation paths. `test_mixed_supplier_credit` credits P2 by CHF 4.32 including CHF 0.32 VAT and preserves P1. `test_phase_three_isolation` denies live issue and inbox publication including bulk and workers. `test_same_effect` avoids reissue. |
| `invoices/test_leg_documents.py` | `test_missing_seller_vat` blocks the full affected bill in single and bulk generation and approval, leaving unrelated bills eligible. `test_vat_change_after_issue` stops pending delivery and requests comparison even at equal gross. `test_p2_statement` reconciles CHF 75.67 collected and CHF 32.43 open before correction. |
| `invoices/test_leg_documents.py` | `test_mixed_batch` queues eligible buyers only (202) and reports partial approvals (200). `test_all_blocked` returns 409 without side effects. `test_vat_gap_after_enqueue` records the block without issuing a number or silently skipping the buyer. |
| `invoices/test_leg_settlements.py` | `test_partial_receipt` matches the example. `test_mark_paid_zero` posts no cash. `test_delete_allocated` refuses deletion. `test_receipt_reversal` reopens debt and recovery once under concurrent retries. `test_paid_vs_unpaid_delta` verifies both correction balances. |
| `invoices/test_leg_settlements.py` | `test_missing_destination` preserves consumer billing. `test_changed_destination` prevents release against a superseded instruction and retains the old transfer evidence. |
