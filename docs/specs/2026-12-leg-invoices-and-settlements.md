# Feature Spec: LEG phase 3 — Invoices and producer settlements

- Spec ID: SPEC-2026-12-leg-invoices-and-settlements
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-25
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0006 amended by 0037, 0011, 0016, 0038, 0041, 0045–0046, 0049, 0056–0057
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. Document responsibilities

Use the [frozen revision](2026-12-leg-pricing-preview.md#3-revision-and-period-contract) for model A from the first financial release. Identify actual parties across roles. Own quantities stay in the balance without self-claims. An agent buying a producer's energy still owes that producer. The [later resale option](2026-12-leg-supply-decision.md#1-working-answers-for-the-first-offer) requires separate purchase evidence and maturity independent of consumer receipts.

**Consumer invoice.** Generate one `Invoice` per consumer and period only with authority from every seller for joint invoicing and collection. Otherwise report `leg_terms_missing` in preview and block generation (409 `leg_action_blocked`). No separate seller invoices or model switch in v1. Keep participant-period overlap checks and prevent duplicate coverage by claim.

Identify each seller and creditor, the agent, collector and payee. Add `leg_purchase_energy` to `InvoiceItem.ItemType`, use `fee` for agreed services and store LEG kWh separately from legacy totals. Include one QR for positive debt.

| Proposed record | Required evidence and constraints |
|---|---|
| `InvoiceLegSettlementEvidence` | Immutable supplier sections with monthly sources, matches, quantities, prices, party copies, obligations, taxable basis, rates, VAT, gross, fees, credits and rounding. Use section totals throughout rendering, correction and reporting. No blended rate. |
| `LegProducerStatement` | Unique producer, period and revision. Number separately. Freeze counterparties, tax, delivered and billed kWh, gross claims, external references, receipts, maturity, settlements and balance at issue. No QR or negative consumer invoice. |
| `LegExternalSettlement` | Append-only transfer or recovery. Community and bank reference unique. Record signed CHF, date, proof, actor and allocations to producer claim chains and exact revisions. One parent per movement. Count only allocations, summing to the parent. |

A producer statement accounts for collections without creating a sale to the agent. Include VAT-registered and externally documented producers. Verify external issuer, unique reference, coverage, net, VAT and gross. Accept one effective document per claim and revision. Missing payout paperwork suspends that payout. Missing seller, price or tax facts block the dependent invoice. Independent work continues.

## 2. Entitlement, collection and payment

Store nonnegative claims, due amounts and receipts with payer and payee explicit. Producer changes increase (+) or reduce (−) entitlement. Transfers are positive to producers and recoveries negative. Counterentries carry opposite signs. No cash event at CHF 0.00.

### Consumer receipts

1. Record confirmed cash once, with date, actor and unique community receipt reference. Honour valid designations. For undesignated receipts under the [example agreement](2026-12-leg-supply-decision.md#4-worked-contract-example), use remaining gross claims including separate fees and rounding.
2. Floor proportional shares to cents. Distribute leftover cents by descending remainder and stable claim ID, capped by outstanding share. Allocations must sum to the receipt and identify supplier, obligation and revision. Leave unmatched cash unresolved.
3. Track default and later recoveries by claim. Record authorised set-off and applied credit separately. Neither creates new cash. A payment from another consumer cannot fund this debt.

Use W under `invoices/invoices/{id}/` with shared revision fields. Positive postings require `paid_on`, `receipt_ref` and `proof_ref`. Preserve the invoice's original currency precision. Store the unique receipt reference and proof alongside the `Payment`. Link reversals one-to-one to that payment and enforce uniqueness in storage as well as by operation ID.

| Manager operation on an invoice | Accounting effect |
|---|---|
| POST `payments/` | Record a verified positive `amount_chf` up to the outstanding balance and its allocations atomically. |
| POST `mark-paid/` | Confirm verified cash for the exact remaining debt using the same evidence. Reject a changed `expected_outstanding_chf` under lock. Zero outstanding changes status only. |
| DELETE `payments/{payment_id}/` | Reject any confirmed, allocated, credited or reversed receipt with 409 `leg_settlement_conflict`. All posted LEG payments are confirmed. Ordinary invoice rules remain unchanged. |
| POST `payments/{payment_id}/reverse/` | Require `reason`, `reversed_on` and `proof_ref`. Append one full compensating entry per original and its exact inverse splits. Return 201 with reversal ID, effective balance and resulting recovery tasks. |

A receipt reversal corrects a cash record. A price or VAT change follows [document correction](#4-changes-and-correction). Refuse conflicting proof or a second reversal. If any allocation backs a credit or refund, return 409 `leg_settlement_conflict` and preserve the receipt. Reconcile the linked credit or refund before retrying. Keep the dispute open and block competing payouts.

Lock the invoice, receipt, applications and affected claims together. Replace raw payment sums and existence checks on LEG paths with net confirmed receipts in `paid_chf`, correction caps, cancellation eligibility, summaries and status. Reopen a paid invoice to `sent` if underpaid. Retain both entries and the history of issue. Rebook a corrected amount as a new receipt.

Recompute seller funding and release only definitely unexecuted reservations. Reconcile in-flight transfers before further payout. If recourse is unresolved, suspend that producer's affected settlement for investigation.

**Example.** Reversing the CHF 92.43 receipt removes CHF 60.00 and CHF 32.43 of funding. If the first share was already remitted, record CHF 60.00 recoverable under the agreed recourse terms. The second share ceases to be payable. Buyer debt reopens by CHF 92.43. Seller entitlement for the electricity is unchanged.

### Producer balances

Track entitlement, documentary coverage, collection, maturity and outgoing cash separately. Consumer bills, statements and payouts can have independent cycles.

**Payout destination.** `Party` has no payout IBAN. In v1 the producer supplies a dated instruction to the collection agent, who verifies the holder and IBAN in the external payment register. Store a restricted, versioned instruction reference, producer ID and validity window. Never default to the community's collection account. The bank executes transfers outside openZEV.

Bind the instruction version to each reservation and confirmed transfer. Recheck the current instruction before release and match actual transfer proof to its historical version. A missing, expired or changed instruction blocks only the affected payout (`leg_document_pending`). Recheck outstanding reservations after changes and investigate possible execution before retry. Preserve previous instructions on settled entries.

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

Phase 3 exercises these transitions in isolated test data. Until [phase 4 acceptance](2026-12-leg-delivery-and-recovery.md#4-production-acceptance), block live LEG issue, dispatch and recipient publication on every path. No legal approval workflow is involved.

## 4. Changes and correction

Apply [ADR 0037](../adr/0037-issued-invoices-are-corrected-not-deleted.md) and [Payments and credits](2026-10-payments-and-credits.md). Preserve `approved_at` through cancellation. Reapprove changed quantities before repricing. Financial-only changes can reprice directly.

Compare each affected claim, including withdrawn sellers, shared denominators, VAT, credit ownership and linked apartment bills. A February change can affect a quarterly bill and a monthly statement. Keep periods fixed. Link equivalent revisions without reissue. Changed parties or tax can be material even at equal gross. **A person decides every material correction of issued documents.**

| Case | Action |
|---|---|
| Never issued | Replace draft atomically. |
| Approved or sent, unpaid without payments | Cancel and retain. Replace if due, rolling back both on failure. |
| Positive paid or sent with partial payment | Use `correct_invoice` with reason. Reversal cancels, credits eligible receipts less prior credits and releases applied credit. Regenerate where due. Adjustment keeps the invoice live and requires an exact reconciliation within remaining creditable cash. Preserve zero-note outcomes. |
| Seller splits | Extend `Credit` and `apply_open_credits` beyond the current single VAT basis and participant/community selection. Freeze allocations. Reverse actual net splits less prior credits. Cap adjustments per affected supplier. Preserve tax, reconcile one correction and restrict application or refund to entitled parties and compatible claims. Recover prior remittances explicitly. |
| Producer | Append `LegProducerAdjustment` unique by claim and effective revision, one successor per claim and predecessor. Freeze old statement, revised lines and tax, totals, signed delta, reason, actor and time. Number separately or verify corrected external evidence. Close changed payees to zero and open new claims separately. No payout through `correct_invoice`. |

**CHF 100 → 110 → 104.** Compute each delta from the last documented target, including unpaid adjustments. Book +10 then −6. If CHF 110 was transferred, recover 6. If only 100 was transferred, pay at most another 4 once due. If 110 was never booked, the document delta is +4. Never send another full CHF 104. Preserve zero-delta factual corrections.

## 5. Integration and acceptance

Under `invoices/invoices/` retain authenticated R reads and W actions. Branch before ordinary allocation in `generate_invoice`, preview, replacement and `generate_invoices_for_zev`. Recheck coverage in overlap, regeneration, sibling links, readiness and period views. Map LEG conflicts before generic generation errors.

- POST `generate/` with participant, period and frozen revision → 201. POST `generate-all/` with community instead → 202 job and participant count. Bind operation, actor, revision and generation. Recheck each transaction. Resume only unfinished eligible work.
- Guard calculation preview, replacement, draft removal, single/bulk approval, cancellation, correction, §2 payments and credit refunds. Delete only unreferenced, unissued drafts.
- `invoices/leg-obligations/{id}/` exposes `statements/`, `adjustments/` and `settlements/` (GET R history, POST W §1–4 evidence and predecessor → 201 with ID and balance). POST W `invoices/leg-statements/{id}/approve/` → 200 frozen statement. Distinguish consumer and producer records and actions at `/billing/invoices` and its detail view.

| Planned module | Expected results |
|---|---|
| `invoices/test_leg_documents.py` | `test_joint_invoice` renders two VAT treatments, one payee and QR. `test_missing_mandate` blocks both generation paths. `test_mixed_supplier_credit` corrects one seller only. `test_phase_three_isolation` denies live issue and inbox publication including bulk and workers. `test_same_effect` avoids reissue. |
| `invoices/test_leg_settlements.py` | `test_partial_receipt` matches the example. `test_mark_paid_zero` posts no cash. `test_delete_allocated` refuses deletion. `test_receipt_reversal` reopens debt and recovery once under concurrent retries. `test_paid_vs_unpaid_delta` verifies both correction balances. |
| `invoices/test_leg_settlements.py` | `test_missing_destination` preserves consumer billing. `test_changed_destination` prevents release against a superseded instruction and retains the old transfer evidence. |
