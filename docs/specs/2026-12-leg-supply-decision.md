# Feature Spec: LEG phase 0 — Supply, representation and tax

- Spec ID: SPEC-2026-12-leg-supply-decision
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-25
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0013, 0016, 0037, 0046. New ADR pending G2
- Impacted Areas: docs | billing policy

[Overview and sources](2026-06-leg-billing-model.md#validation-register) · [Operator examples](2026-06-leg-billing-model.md#operator-practice)

## 1. Working answers for the first offer

**A · Direct sales.** Each producer sells its own renewable generation to participating buyers. A disclosed agent invoices and collects for them. Keep network charges, metering, external supply and surplus sales separate.

| Question | Direct supply (A) | Own-account trading (B, later) |
|---|---|---|
| Seller and VAT party | Each producer for its share | Producer on purchase, principal on resale |
| Debtor and default | Consumer owes each producer. Each bears its own loss. | Principal owes producers at maturity and bears consumer default. |
| Issuer and payee | Agent acting in each seller's name, one mandated account holder | Producer or authorised self-billing buyer on purchase, principal on resale |
| Documents | One consumer invoice with seller sections and a collection statement per producer | Separate purchase evidence and resale invoice |

**First release.** Require every seller's dated mandate to invoice, correct, collect and remit (OR Arts. 32–33, 400). Agree how payment to the named account discharges each debt. VNB representation alone is insufficient. Without joint billing and collection authority, block the affected invoice. Separate seller invoices are deferred.

Agree [matching](2026-12-leg-pricing-preview.md#financial-matching), the [quantity basis](2026-12-leg-pricing-preview.md#quantity-basis), prices and [partial receipts](2026-12-leg-invoices-and-settlements.md#2-entitlement-collection-and-payment). Honour payment designations. OR Arts. 86–87 give no general cross-creditor key. openZEV records payments. Holding or forwarding client funds as platform operator is outside this offer.

UpGrid illustrates agency. Its per-kWh deduction, EKZ's price spread and ewb's guarantee are outside v1. The matching rule and combined layout are product proposals.

**Partnership with two price schedules.** The [lokalerstrom template](2026-06-leg-billing-model.md#operator-practice) allows distinct prices for energy supplied to and drawn from the partnership while buyers remain liable to producers. It does not establish a resale by a principal. V1 covers only a single agreed energy price per seller–buyer pair. Defer a spread under direct liability until the parties identify who earns or funds it, its tax treatment, default allocation and correction rules.

**Why defer B?** For customers in basic supply, the sources support member sales of own generation. They leave resale of another member's energy unresolved. Before offering B, Product needs a basis for the parties and market segment, title and HKN terms, contracts and tax treatment for both legs. An agency mandate cannot establish resale rights.

### G1 · Human decisions

**Maintainer decision pending.** October required written adviser sign-off for a different supply chain and producer credit. Decide whether to retain that requirement for A and what evidence the new arrangement needs. This draft does not waive the earlier requirement. Financial release remains open. The [quantity pilot](2026-12-leg-settlement-import.md) proceeds independently.

Product and the parties compare actual terms with a two-seller specimen, mixed VAT, one agent and payee, payment instructions, a partial receipt and a supplier-specific credit. Keep the decision outside the application.

| Who | What remains to establish |
|---|---|
| Members and representative | Actual parties, mandates and dates, payment destination, matching, prices, billing and payout cycles, fees, partial payments, defaults, any set-off and corrections after exit. |
| Metering lead with the VNB | Eligible assets, boundaries, storage and HKN, effective membership, data authority, allocation level and services already billed or collected. For a linked (v)ZEV identify the withdrawal party and each producer's rights. |
| Each supplier and billing operator | Actual outward identity, dated tax status and VAT number where applicable, document issuer and external coverage. Apply §3 only to the covered supplies. |

**Participation contract.** V1 uses an externally concluded LEG agreement. Keep its dated reference and the parties' effective terms. A data mandate alone establishes no financial authority. Do not adapt the ZEV contract PDF or deliver it to LEG members. Generating a dedicated LEG contract is outside this release.

## 2. Legal and operational boundaries

Under StromVG Arts. 17d–17e and StromVV Arts. 19e–19h (effective 1 January 2026), the VNB supplies residual basic demand. Market customers choose a residual supplier. The VNB or another buyer may take surplus. For basic-supply limits see ElCom FAQ §9.1 and the federal explanatory report, p. 9.

| Check with the VNB and parties | Consequence for the arrangement |
|---|---|
| Allocation and collective bill (19g, BD LEG §7.1) | VNB allocates the smaller quarter-hour flow proportionally. VNB or LEG may request an itemised collective network and basic-supply bill. Members remain debtors. Agree any different internal split. Metering is separate (FAQ §9.5). |
| Eligibility (19e, FAQ §§9.2–3) | Same municipality and network area, qualifying proximity and connection levels, no exchange above 36 kV. Different upstream NE5 owners alone need not exclude NE7 members. VNB provides smart metering, topology within 15 working days of a planning request and connection information. |
| Capacity | At least 5% of participating consumers' connection capacity, excluding plants operating ≤500 hours/year from generation capacity. VNB ceases LEG treatment on failure of 19e(1), (3) or (4). |
| Roles (FAQ §§2.22–23, 9.7) | One LEG per site, plant or storage unit. Distinct confirmed boundaries can separate withdrawal and generation. A (v)ZEV participates as one consumer. Individual producers retain EnG Art. 15 rights absent another agreement. |
| Written terms (19f) | Specify representation, internal prices, entry/exit, data, administration, billing, network, metering and supply cost allocation. Avoid importing ZEV joint liability. Notify formation/dissolution three months ahead and member changes one month ahead for month-end. Report representation, plant/storage details and capacity shortfalls. Confirm effective dates and data mandates separately. |
| Discount (19h, BD LEG §6.1) | VNB reduces eligible network use by 40%, or 20% for everyone if any path requires transformation. Exclude metering, system services, reserve, grid surcharge and public charges/services. |
| Storage (FAQ §9.1, BD LEG §§8–9) | Internal sales may not exceed internal purchases per billing period for the discount. Exclude systematic grid arbitrage. Check topology, grid charging, metering, refunds and offtake. The §8.2 production/consumption case without refund dispenses with a separate balance check while retaining operator responsibility. |

**HKN and changes from 1 January 2027.** Couple internal supply with guarantees of origin and prevent double sale (19f, BD LEG §10). Exclude EVS plants in 2026 too: the [Pronovo factsheet](2026-06-leg-billing-model.md#operator-practice) rules out their participation and says a participating plant forfeits the feed-in premium, retroactively for a whole assessment period where one applies. AS 2026 765 explicitly excludes them from 2027 and requires internal sale with HKN as far as possible.

From that date Art. 12a covers VNB formation, operation and termination through network costs without individual billing. Distinguish mandatory work from ongoing metering, competitive services and the exceptions in BFE 12915. FAQ §9.8 covers free transmission of existing calculated shares. Do not add a default VNB fee.

## 3. Tax and documents

- **Attribution.** Disclose representation, mandate and each principal consistently (MWSTG Arts. 3, 20). Own-name trading can change both supplies. ESTV MBI 17 §§8.4.1–3 provides ZEV examples. It establishes no LEG-specific approval for one combined invoice.
- **Platform.** The service records existing agreements. Reassess Art. 20a if it begins arranging contracts or orders.
- **Each seller section.** Identify buyer, supplier, locations, agent, date, period, kWh, price and total. Include VAT number, basis, rate (standard 8.1% in 2026) and tax for taxable registered sales. Show no VAT for confirmed unregistered sellers. Check actual status including voluntary registration and enterprise-wide turnover (Arts. 10–11, 25–27). Assess service fees separately.
- **Corrections.** Identify and revoke an incorrect tax invoice in the recipient's correction. Preserve supplier amounts, original evidence, refunds and recoveries (Arts. 27, 41). Check VAT on buyer-issued credit notes too.

## 4. Worked contract example

Repeat the [8/2 and 6/4 kWh split](2026-12-leg-pricing-preview.md#financial-matching) over 100 identical slots. P1 is unregistered at CHF 0.25/kWh. P2 charges CHF 0.50 net plus 8.1% VAT. All four parties are distinct. Amounts are CHF.

| A · Consumer summary | P1 | P2 net + VAT | Single payment |
|---|---|---|---|
| C1 · 600 kWh | 480 × 0.25 = 120.00 | 120 × 0.50 + 4.86 = 64.86 | 184.86 |
| C2 · 400 kWh | 320 × 0.25 = 80.00 | 80 × 0.50 + 3.24 = 43.24 | 123.24 |

C1 pays 92.43 without designation. P1 receives a collection allocation of 60.00 and P2 of 32.43. If C1 defaults on the balance, the same amounts remain uncollected. C2 pays in full. A correction of P2's C2 price to 0.45 net reduces its gross claim to 38.92 (36.00 + 2.92). Return 4.32 to C2 and recover it from P2 if already remitted. An agreed 2.00 service charge billed separately to P1 changes neither buyer's debt. Deduct nothing automatically.

If P1 and C1 are the same PV owner, retain 480 kWh for reconciliation. Only P2's 64.86 is due from C1. P1 still sells 320 kWh to C2.

Under a hypothetical B a distinct principal buying the original quantities at those producer prices owes 200.00 and 108.10 regardless of C1's payment. A resale correction alone leaves both amounts intact. Only if the purchase terms also reduce the price of 80 kWh to 0.45 net does the second debt fall to 103.78. If the principal is P1 or C1, omit only its self-transaction.
