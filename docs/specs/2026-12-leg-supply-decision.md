# Feature Spec: LEG phase 0 — Supply, representation and tax

- Spec ID: SPEC-2026-12-leg-supply-decision
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-27
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0013, 0016, 0037, 0046. New ADR pending G2
- Impacted Areas: docs | billing policy

[Overview](2026-06-leg-billing-model.md) · [Sources](2026-12-leg-sources.md) · [Operator examples](2026-12-leg-sources.md#operator-practice)

## 1. Working answers for the first offer

**A · Direct sales.** Producers sell their own renewable generation through a disclosed billing and collection agent. Network charges, metering, external supply and surplus sales stay separate.

| Question | Direct supply (A) | Own-account trading (B, later) |
|---|---|---|
| Seller and VAT party | Each producer for its share | Producer on purchase, principal on resale |
| Debtor and default | Consumer owes each producer. Each bears its own loss. | Principal owes producers at maturity and bears consumer default. |
| Issuer and payee | Agent acting in each seller's name, one mandated account holder | Producer or authorised self-billing buyer on purchase, principal on resale |
| Documents | One consumer invoice with seller sections and a collection statement per producer | Separate purchase evidence and resale invoice |

**First release.** Each seller must authorise joint invoicing, correction, collection and remittance by dated mandate (OR Arts. 32–33, 400). Agree how payment to the named account discharges each debt. Missing authority blocks the invoice. Separate invoices are deferred.

Agree [matching](2026-12-leg-pricing-preview.md#financial-matching), [quantity basis](2026-12-leg-pricing-preview.md#quantity-basis), prices and [partial payments](2026-12-leg-invoices-and-settlements.md#2-entitlement-collection-and-payment). Honour payment designations. OR Arts. 86–87 give no general allocation across creditors. openZEV records payments without holding or forwarding funds.

**Pricing.** V1 uses one price per seller–buyer pair. [Operator examples](2026-12-leg-sources.md#operator-practice) illustrate deductions, guarantees and price spreads outside v1. Two prices alone do not establish resale. A future spread requires agreement on who earns or funds it, VAT, default risk and corrections.

**Why defer B?** The basis for reselling another member's generation to basic-supply customers remains unclear. Before offering B, establish eligible parties and markets, title, HKN terms, contracts and tax treatment for both sales.

<a id="financial-release-check"></a>

### G1 · Financial release check for direct sales

The [27 December decision](https://github.com/splattner/openzev/pull/1536#issuecomment-8120240358) replaces October's requirement with an internal check for A. The [quantity pilot](2026-12-leg-settlement-import.md) proceeds independently under G2–G5.

Maintainers compare rendered versions of the [worked example](#4-worked-contract-example) and proposed mandates with the [published sources](2026-12-leg-sources.md#law-and-interpretation). Record build, date, reviewer, source editions, evidence, uncertainties and supported cases. Resolve discrepancies or exclude affected cases before release.

| Evidence for A | What to compare | What the sources leave open |
|---|---|---|
| Mixed invoice to C2 | The agent names both producers as sellers of their own generation. Only P2 shows VAT. Compare ElCom FAQ §§9.1, 9.5, ESTV MBI 17 §§8.4.1–3 and MWSTG Arts. 20, 26–27. | ElCom covers supply and metering. ESTV's ZEV examples leave the combined LEG invoice and common payee unconfirmed. |
| P2 statement | Trace claims, receipts, balances and remittances to P2 (MBI 17 §8.4.3, OR Art. 400). | Supplier identity depends on agreements and actual conduct. |
| P2 correction | Reference C2's invoice, isolate P2's net, VAT and gross changes, preserve P1 and reconcile refund and recovery (MWSTG Arts. 27, 41). | Distinguish price reductions from incorrect VAT. The combined correction format remains unconfirmed. |
| Mandates | Check §1 terms against StromVV Art. 19f, ElCom FAQ §9.1, MBI 17 §8.4.3, MWSTG Art. 20 and OR Arts. 32–33, 86–87, 400. | Each LEG must establish collection authority and allocation among creditors separately from VNB representation. |

**Notice for the guide and [activation screen](2026-12-leg-delivery-and-recovery.md#invoicing-activation)**

> The direct-sale model and combined invoice format have not been professionally reviewed or confirmed by ESTV. Each LEG is responsible for its agreements, tax status and documents, including each supplier's VAT status.

| Who | What each LEG must establish |
|---|---|
| Members and representative | Parties, dated mandates, payment destination, matching, prices, billing and payout cycles, fees, partial payments, defaults, set-off and corrections after exit. |
| Metering lead with the VNB | Eligible assets, boundaries, storage and HKN, effective membership, data authority, allocation level and services already billed or collected. For a linked (v)ZEV identify the withdrawal party and each producer's rights. |
| Suppliers and billing operator | Supplier identity, VAT evidence (§3), issuer and external coverage for each supply. |

**Participation contract.** Record the dated reference and effective terms of an external LEG agreement. Data access confers no financial authority. V1 neither generates LEG contracts nor sends the ZEV contract PDF to LEG members.

## 2. Legal and operational boundaries

Under StromVG Arts. 17d–17e and StromVV Arts. 19e–19h (effective 1 January 2026), the VNB supplies residual basic demand. Market customers choose a residual supplier. The VNB or another buyer may take surplus. For basic-supply limits see ElCom FAQ §9.1 and the federal explanatory report, p. 9.

| Check with the VNB and parties | Consequence for the arrangement |
|---|---|
| Allocation and collective bill (19g, BD LEG §7.1) | VNB allocates the smaller quarter-hour flow proportionally. VNB or LEG may request an itemised collective network and basic-supply bill. Members remain debtors. Agree any different internal split. Metering is separate (FAQ §9.5). |
| Eligibility (19e, FAQ §§9.2–3) | Same municipality and network area, qualifying proximity and connection levels, no exchange above 36 kV. Different upstream NE5 owners alone need not exclude NE7 members. VNB provides smart metering. For planning, the VNB discloses the necessary network topology within 15 working days of the request and provides connection information (19g(3)). |
| Capacity | At least 5% of participating consumers' connection capacity, excluding plants operating ≤500 hours/year from generation capacity. VNB ceases LEG treatment on failure of 19e(1), (3) or (4). |
| Roles (FAQ §§2.22–23, 9.7) | One LEG per site, plant or storage unit. Distinct confirmed boundaries can separate withdrawal and generation. A (v)ZEV participates as one consumer. Individual producers retain EnG Art. 15 rights absent another agreement. |
| Written terms (19f) | Specify representation, internal prices, entry/exit, data, administration, billing, network, metering and supply cost allocation. Avoid importing ZEV joint liability. |
| Notices to the VNB (19g(1)) | The representative must notify formation/dissolution three months ahead and member changes one month ahead for month-end. Report representation, plant/storage details and capacity shortfalls. Confirm effective dates and data mandates separately. |
| Discount (19h, BD LEG §6.1) | VNB reduces eligible network use by 40%, or 20% for everyone if any path requires transformation. Exclude metering, system services, reserve, grid surcharge and public charges/services. |
| Storage (FAQ §9.1, BD LEG §§8–9) | Internal sales may not exceed internal purchases per billing period for the discount. Exclude systematic grid arbitrage. Check topology, grid charging, metering, refunds and offtake. The §8.2 production/consumption case without refund dispenses with a separate balance check while retaining operator responsibility. |

**Guarantees of origin (HKN).** Couple HKN to internal supply and prevent double sale (19f, BD LEG §10). Exclude EVS plants already in 2026 under [Pronovo guidance](2026-12-leg-sources.md#operator-practice). Participation forfeits the feed-in premium, retroactively for any applicable assessment period.

**From 1 January 2027**, AS 2026 765 explicitly excludes EVS plants and requires internal sale with HKN as far as possible. Art. 12a covers VNB formation, operation and termination through network costs without individual billing. Check ongoing metering, competitive services and BFE 12915 exceptions separately. Existing calculated shares are transmitted free (FAQ §9.8). No default VNB fee.

## 3. Tax and documents

- **Attribution.** Disclose representation, mandate and each principal consistently (MWSTG Arts. 3, 20). Own-name trading can change both supplies.
- **Platform.** The service records existing agreements. Reassess Art. 20a if it begins arranging contracts or orders.
- **VAT status.** Require dated registration or non-registration throughout supply and a VAT number if registered. Missing or ambiguous evidence blocks the whole affected invoice. Check voluntary registration and enterprise-wide turnover (Arts. 10–11). Assess fees by service provider.
- **Seller sections.** Identify buyer, supplier, locations, agent, date, period, kWh, price and total. Show VAT number, basis, rate (standard 8.1% in 2026) and tax only for registered sellers' taxable supplies (Arts. 25–27).
- **Corrections.** Identify and revoke an incorrect tax invoice in the recipient's correction. Preserve supplier amounts, original evidence, refunds and recoveries (Arts. 27, 41). Check VAT on buyer-issued credit notes too.

## 4. Worked contract example

In November 2026, four distinct parties repeat the [8/2 and 6/4 kWh split](2026-12-leg-pricing-preview.md#financial-matching) over 100 slots. P1 (unregistered) charges CHF 0.25/kWh. P2 (registered) charges CHF 0.50/kWh net plus 8.1% VAT. The agent invoices in both names and directs payment to one mandated account. Amounts in CHF, rounded to cents.

| A · Consumer summary | P1 | P2 net + VAT | Single payment |
|---|---|---|---|
| C1 · 600 kWh | 480 × 0.25 = 120.00 | 120 × 0.50 + 4.86 = 64.86 | 184.86 |
| C2 · 400 kWh | 320 × 0.25 = 80.00 | 80 × 0.50 + 3.24 = 43.24 | 123.24 |

**P2 statement before remittance.** C1 pays 92.43 without designation, split 60.00 to P1 and 32.43 to P2. C2 pays in full. Of P2's 108.10 billed (100.00 + 8.10 VAT), 75.67 is collected (32.43 + 43.24). P2 bears the remaining 32.43 if C1 defaults.

**Correction to C2.** At 0.45 net, P2's 80 kWh cost 36.00 + 2.92 VAT = 38.92. Credit 4.00 net and 0.32 VAT against the original P2 section. P1's 80.00 stands. C2's corrected total is 118.92. Refund 4.32 and recover it from P2 if remitted. P2's revised claim is 103.78, with 71.35 funded.

A separate 2.00 service fee to P1 changes neither buyer's debt. No automatic deduction.

If P1 and C1 are the same PV owner, retain 480 kWh for reconciliation. Only P2's 64.86 is due from C1. P1 still sells 320 kWh to C2.
