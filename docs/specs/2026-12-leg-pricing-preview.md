# Feature Spec: LEG phase 2 — Pricing and preview

- Spec ID: SPEC-2026-12-leg-pricing-preview
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-25
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0016, 0018–0019, 0037–0038, 0041, 0046, 0049, 0056–0057
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. Outcome and inputs

Start with model A, fixed and time-band prices. Price [approved months](2026-12-leg-settlement-import.md#4-monthly-qualification-and-reconciliation) for the whole affected community before selecting accounts. Preview creates no rows, numbers, files or jobs. Add reservations only when preparing for phase 3.

Keep `invoices.pricing.price_invoice` for ordinary allocations (ADR 0046). Proposed `invoices.engine_leg` loads a consistent snapshot for pure `price_leg_period(inputs)`. Reuse tariff versions, periods and rounding primitives.

| Proposed record | Required inputs and constraints |
|---|---|
| `LegAgreement` | Dated external contract reference and version, asset and direction, parties, issuer, collector, payee, authority, tax by supplier, seller tariff group, buyer eligibility and prices, matching, costs, receipt allocation, default, due terms, cycles and set-off. Identify legal parties across participations. |
| `LegBillingRevision` | Unique period and increasing version, predecessor if any, batch IDs, sorted portable input manifest and hash. Freeze effective assignments, authority, matches, terms, price sources, rates, fee splits, credit balances and algorithm version. |
| `LegObligation` | Unique revision and stable claim key (parties, direction, contract, covered supplies). Keep quantities, exact lines, tax, source links and nonnegative gross CHF before credits. Null means pending. Preserve zero, own shares and external coverage including CT02. |

Include every producer, including departed and unpaid parties. Identify missing fields, responsible role, next action and due date. Hold all potentially affected totals until the impact is bounded.

**Origin and eligibility.** Freeze the production asset and effective roster version, EVS status and the contract's HKN allocation reference for the covered supply dates. Reconcile internal energy and external surplus separately. Missing coverage or conflicting claims on the same guarantees of origin block affected prices (`leg_terms_missing`). Keep a reference to any VNB discrepancy and recheck dependent months after resolution. VNB reporting and Pronovo cancellation stay external ([BD LEG §10](2026-06-leg-billing-model.md#industry-recommendations-and-standards)).

## 2. Matching and prices

### Financial matching

Keep the source quantities and the contractual matches in separate records. The VNB may supply only member totals. For **A**, use confirmed pairings if available and consistent with both margins within the rounding bound. Otherwise require a dated contractual key. The proposed proportional key for one slot is

`match(seller,buyer) = delivered_purchase × delivered_sale / sum(delivered_sales)`.

With producer sales of 8 and 2 kWh and purchases of 6 and 4, the first buyer receives 4.8 and 1.2, the second 3.2 and 0.8. Persist the rule version, source keys, exact ratios and counterparties. Buyer totals match delivered purchases exactly. Seller totals can differ from delivered sales by [rounding](#quantity-basis). Both margins zero yields no trade. Never net a different slot or month.

- If the first seller is also the first buyer, keep 4.8 kWh as own energy without a claim. The 3.2 sold and 1.2 bought from others remain billable. An agent acting for both parties does not merge them.
- Use one supplier price per pair. Reconcile buyer charges with seller claims. Exclude externally billed supplies from new claims. Model B would need independent purchase and resale prices and a principal's margin.

### Quantity basis

Charge each buyer for its delivered kWh and split them between sellers by `seller_sale / sum(delivered_sales)`. Each seller receives exactly what its buyers are charged. **Sellers bear the rounding difference in either direction.** V1 supports only this basis. The agreement must state it, otherwise report `leg_terms_missing`.

- Keep both delivered sums unchanged. Show delivered sales, billed kWh and the signed difference per seller and month in the preview and on the statement. The difference creates no claim, fee or payment.
- If rounding leaves one side of a slot at zero, no trade can be matched. Report the kWh without a claim.
- A deviation beyond the bound blocks [quantity approval](2026-12-leg-settlement-import.md#rounding-and-discrepancies) and never reaches pricing.

**Example.** In each of 100 slots three buyers each withdraw 1 kWh and one producer injects 1 kWh. Delivered internal purchases are 0.333 kWh each and the sale is 1.000 kWh. At CHF 0.30/kWh without VAT each buyer pays CHF 9.99. The producer receives CHF 29.97 instead of CHF 30.00 and bears CHF 0.03.

Suppose a replacement corrects withdrawals to 1.002, 0.999 and 0.999 kWh per slot. Internal purchases are now exactly 0.334, 0.333 and 0.333 kWh. The first charge rises to CHF 10.02 and the producer's entitlement to CHF 30.00. If already issued, correct both documents by CHF 0.03 and remit only on collection.

### Tariff selection

Extend `tariffs.models.EnergyType` (`local`, `grid`, `feed_in`) with `leg_purchase` and `leg_sale`. Add trimmed `tariff_group` Char(100), blank default, to `Tariff` and `MeteringPointAssignment`. Version linked groups too. Group changes reprice from their effective date without changing holders.

For A the seller's effective assignment (or authorised injection boundary) selects the `leg_sale` tariff group. Use its rate for both sides of the matched supply. The buyer's group controls eligibility under the agreement. A `leg_purchase` term may constrain eligibility or require the same rate. It cannot override the seller price. For example, an eligible buyer matched to sellers at CHF 0.20 and 0.25 keeps both rates. An incompatible purchase rate gives `leg_terms_missing`.

Require one effective seller version and band covering the entire slot. Blank matches blank. Use Swiss dates, seasons and bands with UTC for repeated hours. Validate direct, nested, version and import writes. Block ordinary tariffs, implicit VSE prices and unsupported `invoices/charges/` operations including preview.

**Later formulas.** Pin CHF/kWh inputs, units, conversion, publication, quarter, validity and finality (ADR 0019). Permit percentages, interval and quarterly references and benefit sharing, e.g. `sell + s × (buy − sell)` for `0 ≤ s ≤ 1`. Require agreed negative-spread handling and apply bounds last. Reject cycles, inverted bounds and unsupported direction changes.

Label provisional previews. Missing, ambiguous or provisional prices block release (`leg_price_incomplete`). No zero or previous-quarter fallback. [External feed-in rules](2026-11-feed-in-spot-premium.md) require explicit contractual use and a covered plant and date.

### Fees, tax and money

`invoices.engine._price_fixed_fees` already counts months where tariff and membership share an active day. For LEG intersect contract, group and assignment too. Charge each service and unit once per eligible month across all runs. Annual rates contribute one twelfth before rounding.

- Count each participant once. Per-point fees use the last eligible holder. Divide shared pots equally or by positive `allocation_weight` among all covered participants, including zero users and sellers outside the request. A missing denominator for a nonzero pot gives `leg_fee_basis_invalid`.
- Round the pot half-up to cents. Floor shares, then distribute residual cents by descending fractional remainder and stable portable party and participation IDs. Store numerator, denominator and zero shares. CHF 0.01 split equally three ways yields 0.01, 0.00, 0.00.
- Sum exact values per supplier, buyer, contract, rate and tax treatment. Round each line once and mirror its cents on the statement. Require dated supplier status and, for taxable supplies, VAT ID and one `accounts.VatRate` per date. Split at changes. Round tax once per supplier/rate on net or extract `gross × rate / (1 + rate)`. Allocate cents as above.
- Apply symmetric half-up document rounding (CHF 0.01 or 0.05), credits after tax, then due rounding. Show `rounding_chf`, its contractual bearer, `credit_applied_chf` and `due_rounding_chf`. Keep positive quantities worth zero. A zero target needs no new bill. Fully credited bills retain evidence. [Correct](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction) existing claims reduced to zero.

### Linked community costs

For the [linked ZEV extension](2026-12-leg-settlement-import.md#zev-and-vzev-members), start with a contracted pass-through of the incoming energy cost. Freeze the linked purchase revision and apartment split. Allocate each slot's seller costs by each apartment's share of LEG withdrawal. Use the ZEV's own agreed tax treatment. Stop downstream pricing if cost recovery, tax or holder terms are missing (`leg_terms_missing`).

Show residents a separate `leg_purchase_energy` line with kWh, effective rate and cost. At CHF 0.25/kWh with no additional tax, 1.8 and 1.2 kWh cost CHF 0.45 and 0.30. Apply the cent rule above, show separately agreed fees and reconcile the total to CHF 0.75. Exclude these kWh from grid charges. Keep exports separate.

A boundary correction suspends dependent bills and compares both revisions. A local move changes only the downstream allocation. Show the manager both totals and any difference. Keep apartment details inside the ZEV.

## 3. Revision and period contract

Persist one community match per month and input revision. `LegBillingPeriod` groups consecutive whole months. `LegBillingMonth` reserves each active (community, stream, account, month) once. Monthly producer statements and quarterly consumer invoices can reference the same matches. Recompute both streams after changes. Reuse exact periods and reject shifted overlaps (`leg_period_overlap`).

To replace January with Q1, a manager retires the reservation with a reason. Under [lock](2026-12-leg-delivery-and-recovery.md#lock-order), refuse if ever issued (including cancelled), financially binding, externally documented or still in dispatch (`leg_period_committed`). Invalidate jobs, retire drafts, release credits and months and audit atomically. Draft deletion alone releases nothing. Issued periods keep their boundaries.

## 4. API and operator view

Extend `zev/metering-point-assignments/` and `tariffs/tariffs/`, `tariffs/periods/` with dated group and price terms under existing scope. Proposed `zev/leg-agreements/` GET R and POST W accept versioned §1 terms. Keep financial authority separate from data reception.

| `invoices/leg-periods/` | Contract |
|---|---|
| GET R `preview/` | `zev_id,stream,period_start,period_end` → coverage, matches, inputs, fee splits, obligations, simulated credit releases/applications, deltas, findings, actions and `input_hash`. |
| GET R list or `{id}/` | Reservations, history and live blockers. |
| POST W collection | Selection, hash and shared revision fields → 201 frozen revision. Recheck all affected accounts and claim coverage under lock. Stale hash → 409 `leg_revision_conflict`. |
| POST W `{id}/retire/` | Reason and revision fields → 200 retained history. |

In `TariffsHubPage` and `/` (also via `/billing/periods`), show groups, sources, pending claims and retirement effects. Project claim ID, revision, parties, direction, nullable decimal target, pending fields, findings and actions.

## 5. Acceptance

| Planned module | Expected results |
|---|---|
| `invoices/test_leg_pricing.py` | `test_pair_margins` reproduces both axes. `test_same_legal_party` keeps own kWh, `test_agent_is_buyer` keeps real debts. `test_quantity_basis` charges delivered purchases and reports the CHF 0.03 difference and its correction. `test_basis_not_agreed` blocks release. `test_one_sided_rounding` creates no claim. `test_repeated_hour` prices both slots. `test_linked_cost` reconciles both levels after correction. |
| `invoices/test_leg_pricing.py` | `test_seller_group` preserves both seller prices. `test_incompatible_purchase_rate` rejects a conflicting price. `test_hkn_overlap` holds the affected claim. |
| `invoices/test_leg_periods.py` | `test_monthly_intersection` applies only common days. `test_shared_zero_cents` preserves all shares across subsets. `test_independent_cycles` avoids duplicates. `test_retire_january` fences old jobs. `test_cancelled_issued_blocks_retirement` retains the period. `test_stale_preview` refuses changed inputs. |
| Later formulas | `test_provisional_quarter` prevents generation. `test_formula_bounds` applies agreed limits last. |
