# Feature Spec: LEG phase 2 — Pricing and preview

- Spec ID: SPEC-2026-12-leg-pricing-preview
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-27
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0016, 0018–0019, 0037–0038, 0041, 0046, 0049, 0056–0057
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. Outcome and inputs

For direct sales, price all [approved months](2026-12-leg-settlement-import.md#4-monthly-qualification-and-reconciliation) community-wide before selecting accounts. Start with fixed and time-band prices. Preview creates no records, numbers, files or jobs. Reserve periods only for phase 3.

Keep `invoices.pricing.price_invoice` for ordinary allocations (ADR 0046). Proposed `invoices.engine_leg` loads a consistent snapshot for pure `price_leg_period(inputs)`. Reuse tariff versions, periods and rounding primitives.

| Proposed record | Required inputs and constraints |
|---|---|
| `LegAgreement` | Dated external contract reference and version, asset and direction, parties, issuer, collector, payee, authority, supplier VAT periods (below), seller tariff group, buyer eligibility and prices, matching, costs, receipt allocation, default, due terms, cycles and set-off. Identify legal parties across participations. |
| `LegBillingRevision` | Unique period and increasing version, predecessor if any, batch IDs, sorted portable input manifest and hash. Freeze effective assignments, authority, matches, terms, supplier VAT periods and numbers, price sources, rates, fee splits, credit balances and algorithm version. |
| `LegObligation` | Unique revision and stable claim key (parties, direction, contract, covered supplies). Keep quantities, exact lines, tax, source links and nonnegative gross CHF before credits. Null means pending. Preserve zero, own shares and external coverage including CT02. |

Include departed and unpaid producers. Flag missing fields with owner, next action and due date. Hold totals until the affected claims are known.

**Origin.** Freeze asset, roster version, EVS status and contractual HKN allocation reference by supply date. Reconcile surplus separately. Missing or conflicting HKN coverage blocks affected prices (`leg_terms_missing`). Record VNB discrepancies and recheck dependent months after resolution. VNB reporting and Pronovo cancellation stay external ([BD LEG §10](2026-06-leg-billing-model.md#industry-recommendations-and-standards)).

**Supplier VAT.** `LegAgreement.vat_periods[]` records `valid_from`, nullable `valid_to`, `status` (`registered` or `unregistered`) and `vat_number` (nonblank if registered, null otherwise). Require one consistent status across agreements for every [supply date](2026-06-leg-billing-model.md#access-and-history), including services. Never infer registration from `accounts.VatRate`, agent or community.

Reject malformed entries on write. Gaps, overlaps, conflicts and missing required numbers or rates leave dependent amounts pending with `leg_terms_missing`. Recheck at freeze, [issue and handoff](2026-12-leg-invoices-and-settlements.md#3-release-rules). Retroactive edits invalidate dependent calculations and trigger comparison with issued evidence.

## 2. Matching and prices

### Financial matching

Store contractual matches separately from VNB quantities. Use confirmed pairings consistent with both margins within the [rounding bound](2026-12-leg-settlement-import.md#rounding-and-discrepancies). Otherwise require a dated allocation agreement. The proposed per-slot formula is

`match(seller,buyer) = delivered_purchase × delivered_sale / sum(delivered_sales)`.

For sales of 8 and 2 kWh and purchases of 6 and 4, buyer 1 gets 4.8 and 1.2, buyer 2 gets 3.2 and 0.8. Save rule version, source keys, exact ratios and counterparties. Never net across slots or months.

If seller 1 is buyer 1, the 4.8 kWh is own energy. Only the 3.2 sold and 1.2 bought from others create claims. A common agent leaves parties distinct. Exclude externally billed supplies.

### Quantity basis

Bill delivered purchases, excluding self-claims and external coverage. Each seller's claim equals its buyers' charges for that supply. **Sellers bear rounding differences in either direction.** Require this basis in the agreement (`leg_terms_missing`). [Payouts depend on collection](2026-12-leg-invoices-and-settlements.md#producer-balances).

- Preserve delivered sums. Preview and statement show each seller's monthly delivered sales, billed kWh and signed difference. The difference creates no claim, fee or payment.
- If either side is zero, including through rounding, report quantities without a claim.
- Excess deviations block [quantity approval](2026-12-leg-settlement-import.md#rounding-and-discrepancies).

**Example.** Over 100 slots, three buyers each withdraw 1 kWh per slot and one producer injects 1 kWh. Reported local purchases are 0.333 kWh each against 1.000 sold. At CHF 0.30/kWh without VAT each buyer owes CHF 9.99. The producer's claim is CHF 29.97, a CHF 0.03 shortfall.

A replacement changes withdrawals to 1.002, 0.999 and 0.999 kWh per slot and local purchases to 0.334, 0.333 and 0.333. Buyer 1 now owes CHF 10.02. The producer's claim reaches CHF 30.00. Correct both issued documents by CHF 0.03.

### Tariff selection

Extend `tariffs.models.EnergyType` (`local`, `grid`, `feed_in`) with `leg_purchase` and `leg_sale`. Add trimmed `tariff_group` Char(100), blank default, to `Tariff` and `MeteringPointAssignment`. Version linked groups too. Group changes reprice from their effective date without changing holders.

The seller's assignment or authorised injection boundary selects the `leg_sale` tariff for both parties. The buyer's group controls eligibility. A `leg_purchase` term may restrict eligibility or require the same price. A conflicting rate gives `leg_terms_missing`. A buyer matched at CHF 0.20 and 0.25 keeps both rates.

Require one effective seller version and band covering the entire slot. Blank matches blank. Use Swiss dates, seasons and bands with UTC for repeated hours. Validate direct, nested, version and import writes. Block ordinary tariffs, implicit VSE prices and unsupported `invoices/charges/` operations including preview.

**Later formulas.** Pin CHF/kWh inputs, units, conversion, publication, quarter, validity and finality (ADR 0019). Permit percentages, interval and quarterly references and benefit sharing, e.g. `sell + s × (buy − sell)` for `0 ≤ s ≤ 1`. Require agreed negative-spread handling and apply bounds last. Reject cycles, inverted bounds and unsupported direction changes.

Label provisional previews. Missing, ambiguous or provisional prices block release (`leg_price_incomplete`). No zero or previous-quarter fallback. [External feed-in rules](2026-11-feed-in-spot-premium.md) require explicit contractual use and a covered plant and date.

### Fees, tax and money

`invoices.engine._price_fixed_fees` counts months with a common active tariff and membership day. For LEG intersect contract, group and assignment too. Charge each service and unit once per eligible month across runs, using one twelfth of annual rates before rounding.

Identify each fee's provider, including an agent supplying services. Missing pricing, collection authority or §1 VAT evidence blocks the affected invoice. Never default to a producer.

- Count each participant once. Use the last eligible holder per point. Split shared pots equally or by positive `allocation_weight` across all covered participants including zero users and unselected sellers. Missing denominator for a nonzero pot gives `leg_fee_basis_invalid`.
- Round the pot half-up to cents. Floor shares, then distribute residual cents by descending fractional remainder and stable portable party and participation IDs. Store numerator, denominator and zero shares. CHF 0.01 split equally three ways yields 0.01, 0.00, 0.00.
- **Per buyer invoice**, split lines at registration, VAT number, price or tax rate changes. Sum by supplier, contract, VAT treatment and rate before rounding each line once. Taxable supplies require one effective `accounts.VatRate` per date. Round VAT half-up to cents once per supplier, VAT number and rate, using net × rate or `gross × rate / (1 + rate)`. Unregistered periods incur no tax.
- Allocate VAT cents to lines and months by largest remainder, breaking ties by stable claim ID then month. Statements sum these cents across buyers. Shorter cycles keep amounts pending until the invoice basis and split are frozen.
- Apply symmetric half-up document rounding (CHF 0.01 or 0.05), credits after tax, then due rounding. Show `rounding_chf`, its contractual bearer, `credit_applied_chf` and `due_rounding_chf`. Keep positive quantities worth zero. A zero target needs no new bill. Fully credited bills retain evidence. [Correct](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction) existing claims reduced to zero.

### Linked community costs

[Linked ZEVs](2026-12-leg-settlement-import.md#zev-and-vzev-members) pass through agreed energy costs. Freeze purchase revision and apartment split. Allocate each slot's seller costs by apartment share of LEG withdrawal under the ZEV's own tax terms. Missing recovery, tax or holder terms block downstream pricing (`leg_terms_missing`).

Show `leg_purchase_energy` with kWh, effective rate and cost. At CHF 0.25/kWh without further tax, 1.8 and 1.2 kWh cost CHF 0.45 and 0.30. Reconcile to CHF 0.75 using the cent rule above. Separate agreed fees and exports. Exclude LEG kWh from grid charges.

A boundary correction suspends dependent bills and compares both revisions. A local move changes only the downstream allocation. Show the manager both totals and any difference. Keep apartment details inside the ZEV.

## 3. Revision and period contract

Store one community match per month and revision. `LegBillingPeriod` groups consecutive whole months. `LegBillingMonth` reserves each (community, stream, account, month) once. Monthly statements and quarterly invoices share matches. Recompute both streams after changes. Reuse exact periods. Reject shifted overlaps (`leg_period_overlap`).

To regroup January into Q1, a manager retires January's reservation with a reason. Under [lock](2026-12-leg-delivery-and-recovery.md#lock-order), refuse if any document was issued (even if cancelled), is binding, externally documented or in dispatch (`leg_period_committed`). Atomically invalidate jobs, retire drafts, release credits and months and record the audit event. Draft deletion releases nothing.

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
| `invoices/test_leg_pricing.py` | `test_vat_registration_change` splits on the effective Swiss date. `test_vat_coverage` rejects missing, overlapping and inconsistent statuses and missing required numbers or rates. `test_unregistered_seller` needs neither a VAT number nor a tax rate. |
| `invoices/test_leg_pricing.py` | `test_fee_supplier_vat` uses the service provider's status independently. `test_vat_per_buyer` charges CHF 0.00 VAT on each of two separate CHF 0.06 net invoices at 8.1%. `test_vat_across_cycles` allocates CHF 0.01 once for the same two net amounts on a single quarterly invoice and reconciles the monthly statements. |
| `invoices/test_leg_periods.py` | `test_monthly_intersection` applies only common days. `test_shared_zero_cents` preserves all shares across subsets. `test_independent_cycles` avoids duplicates. `test_retire_january` fences old jobs. `test_cancelled_issued_blocks_retirement` retains the period. `test_stale_preview` refuses changed inputs. |
| Later formulas | `test_provisional_quarter` prevents generation. `test_formula_bounds` applies agreed limits last. |
