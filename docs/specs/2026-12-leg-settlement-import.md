# Feature Spec: LEG phase 1 — Settlement import and reconciliation

- Spec ID: SPEC-2026-12-leg-settlement-import
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-30
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0001, 0013, 0026–0030, 0038, 0041–0042, 0049, 0056–0057, 0060, [0081](../adr/0081-leg-quantity-pilot-storage-and-approval.md) (proposed)
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. First implementation slice

A manager uploads one VNB's C40 files for one CT01 LEG and one Swiss month. Start with authenticated single-community upload, E66 member series and any required or supplied E31 aggregate. An external (v)ZEV counts as one member at its confirmed boundary. The output is read-only kWh. There is no financial processing.

| Step | Result | When to stop |
|---|---|---|
| Receive (§3) | Private, resumable intake with known origin, and a hold on the month | Reject the whole upload on any foreign block. |
| Inspect and adopt | Immutable source blocks and evidence | Pause for mapping or reject unsafe input. |
| Reconcile (§4) | Compare every expected slot with the full community | Show gaps and disputes with final totals withheld. |
| Approve (§5) | Manager confirms the reviewed revision | Unverified profiles stay diagnostic. Changed inputs require a fresh comparison. |

**Pilot partner pending.** Implementation proceeds with synthetic files and does not wait for a partner. Before the [pilot](2026-06-leg-billing-model.md#pilot-after-implementation), Product records the participating CT01 LEG, VNB, accountable manager, metering lead, agreed month, route and target date in the project plan. None is confirmed here. [Shared reception and linked communities](#8-independent-extensions), CT02 and automation can follow independently.

**First evidence.** After G3, as the first step with the partner and before importing real data, run one authorised monthly delivery through an isolated offline comparison against the VNB roster, totals and any aggregates. Record how to distinguish daily files, count unequal slots and measure directional differences, proportional errors and the CHF sensitivity of the proposed pricing basis. Keep identifiers and payloads private. Resolve unexplained differences with the sender before enabling a profile. This exercise alone cannot satisfy G5. No real delivery has been compared yet.

[ADR 0081](../adr/0081-leg-quantity-pilot-storage-and-approval.md) proposes the pilot G2 decision. §§2–7 follow it. Synthetic development can proceed. Require [acceptance](2026-06-leg-billing-model.md#open-project-decisions) before merging persistent handling.

### Offline check of one delivery

Run `python manage.py leg_delivery_check --roster roster.json FILE [FILE ...]` in `backend/` with the E66 files and any E31 files of one community and period, plain or gzip. It reads local files only and needs no database or network. It creates no records. Keep the files and the roster outside Git.

Supply one value per series and quarter-hour. If you include both an original and a partial correction (status 5), the offline check counts overlapping slots as repeated and withholds totals. The planned selection step in §4 applies replacements.

| Roster field (JSON) | Value |
|---|---|
| `community_id`, `community_type` | Identity from the VNB, `CT01` or `CT02` |
| `sender`, `receiver` | EIC-X of both parties |
| `first`, `last` | Inclusive Swiss dates, at most 31 days. Both the first midnight and the midnight after the last day must fit in UTC. |
| `grid_area` | EIC-Y, required only with E31 |
| `points` | List of `label`, 33-character `source`, `direction` (`consumption` or `production`) and optional `first` and `last`. Repeat a prosumer once per direction. Labels must be unique. Avoid names of persons, as the report prints labels. |

The report shows edition, roles, status, period, coverage, quality, totals, and the number and size of deviations for every §4 equation. It counts foreign communities and unknown points without naming them. It prints no XML and no series, only the first interval and deviation of each failed equation. A file error (including a refused E31) or an unknown point prevents the balance report and all period totals. Otherwise the check skips intervals missing any member or supplied aggregate value and withholds totals for an incomplete period. For a complete period it shows separate E66 and, if supplied, E31 sums. The command fails if it finds a problem and uses these codes:

| Code | Problem |
|---|---|
| `leg_format_invalid` | Unsafe XML, invalid schema, status, process, product, unit, resolution, bounds or position. Timestamp out of range in Swiss time. |
| `routing`, `wrong_route`, `wrong_edition` | Foreign community, type or grid area. Other parties. Edition not valid on the creation date. |
| `leg_document_conflict` | A second file with the same document ID |
| `leg_coverage_gap`, `leg_mapping_missing` | Missing, repeated or unexpected intervals. Points missing from the roster. |
| `leg_quality_unfit`, `leg_balance_mismatch` | Quality 21, unknown quality or E31 reporting better quality than a contributor. A deviation outside the bound in §4. |

A passing report states what it cannot establish: origin and transmission time, monthly purpose, correctness of the roster, the sender's rounding rule, E31 schema conformance and eligibility of the plants. It closes neither G4 nor a month.

`metering.settlement.profile` (block to quantities) and `metering.settlement.reconcile` (equations and deviations) have no database access. Reuse them for adoption and reconciliation.

**Isolation from first use.** Reject ordinary allocation, tariffs, billing, bank imports, contract issue and public invoice links for LEG. Exclude LEG from legacy reports, `savings-options`, `managed-savings`, `savings`, exports (including the period invoice-line CSV), MCP and indirect jobs. Apply the same checks to individual and bulk requests.

The [ordinary importer](2026-03-metering-import-and-quality.md#42-sdat-ch-ebix-xml-importer) at `metering/import/sdatch/` accepts E66 1p6 and 2p0 for E88/C38. It excludes LEG products and rejects C40, E31 and cancellation. Reuse offline schema selection, XML hardening and time parsing. Keep the LEG profile, transmission checks and settlement storage independent.

## 2. Community, roster and boundaries

Extend `ZevType` with `LEG = "leg"`. Reuse `grid_operator`, optional `grid_operator_elcom_id`, `Party`, `Participant`, `ZevPartyRole` and point services. Limit the single-building shortcut in `assign_buildings_from_participants` to ZEV. Permit multiple LEG sites and require `personal` assignments for direct points.

Allow type changes only before dependent history. Restrict LEG fields in ordinary, owner and self-setup serializers, including `ZevSerializer` (currently `fields = "__all__"`). Exclude route secrets, other tenant IDs and private evidence.

Extend `MeteringPoint.has_reading_history` and its `history_protected` query to LEG blocks. They refuse to delete the point or change its community or type (`leg_point_referenced`). Extend `deletion_blocker` in `zev.retention` to roster entries and batch segments.

### Effective records

Use the [shared identity and revision fields](2026-06-leg-billing-model.md#access-and-history). UUID references, dates and enum values are required unless marked `?` (default null). Only `Zev` additions belong in community responses.

| Record | Fields | Constraint |
|---|---|---|
| `Zev` | `leg_community_id` Char(13), default blank, `leg_activation_date?`, `leg_end_date?` and `leg_pilot_end?` Date | Full match `[0-9]{6}-[0-9A-Z]{6}`, unique when set, permanent through dissolution. Version effective changes. End ≥ start. Set the pilot end before provisioning (§7). |
| `metering.SdatRoute` | Existing record of [ADR 0060](../adr/0060-private-sdat-reception.md), one per document type. Add `monthly_evidence` Char(200), default blank. | The operator enters the reference to the [monthly evidence](#monthly-approval-rule). A blank value keeps the profile diagnostic. Approval requires this value on an unrevoked authorised route matching each source’s route digest (§3), including endpoint and edition. Renewing a route therefore needs the value again but keeps earlier months. |
| `metering.SdatMandate` | Existing record: `reference`, `source` (EIC-Y for E31), `direction`, `community_id`, `community_type`, supply dates, validity, `revoked_at` | Provisioned by the operator, one per point and direction. Any unrevoked E31 mandate overlapping the supply month makes all six series mandatory. |
| `zev.LegRosterEntry` | `zev_id`, `participant_id`, `point_id?`, `source_point` Char(33), `vnb_ref` Char(100), `roster_ref` Char(200), `member_kind` ordinary/zev/vzev, `flow` consumption/production, `supply` basic/market, `storage` outside/participating/unresolved, `evs` unknown/participating/outside (default unknown), `evs_ref` Char(200) default blank, `valid_from`, `valid_to?`, `supersedes?` (unique), `removed` boolean, actor and recorded instant | Independent VNB roster, append-only. A change or withdrawal supersedes one entry. Resolve the point before approval. Of the entries not superseded and not removed, exactly one covers each `source_point`, flow and day. |

There is no separate authority or asset record. `vnb_ref` identifies the site or plant across changes of holder and meter.

Keep external references opaque and access-controlled. The mandate identifies the authority document in the operator's register. The roster reference identifies the VNB list and version. Check community and validity on every use. Do not accept credentials or URLs as references.

For each production entry record `evs`, covering every plant behind the point, with its source in `evs_ref`. Use a new entry from the date the status changes. Exclude participating plants, in 2026 because they would lose their feed-in premium and from 1 January 2027 under [the phase 0 rule](2026-12-leg-supply-decision.md#2-legal-and-operational-boundaries). Unknown or conflicting status, or delivery from an excluded plant, blocks the affected month (`leg_asset_ineligible`). Resolve with the VNB and reassemble. Do not drop a row and rebalance the others.

Require separate confirmed boundaries for participation in different LEGs. A prosumer with two directions needs two point IDs and six series. Confirm storage rights and metering separately. Hold unresolved flows and dependent balances.

Resolve `meter_id` (globally unique) and `secondary_meter_id` with `zev.models.resolve_metering_point` in the chosen community. Protect historic identity (ADR 0042). For an authorised unknown ID, propose a local point for confirmation. A manager may create one separately. Reveal no foreign matches. Replay idempotently after confirmation.

Each expected slot needs one holder under `MeteringPointAssignment` or a dated link. Intersect mandate, roster, membership and assignment windows. Check moves, gaps, archived parties and retroactive changes. Require the VNB-confirmed community ID and activation date before approval. Only confirmed inactive days fall outside coverage. Recheck the effective dates on every use of an approval.

## 3. Settlement data

### Intake and recovery

[SDAT reception](2026-12-sdat-reception.md) receives, limits, inspects, routes and maps every file. Do not add a second upload. Settlement adds the hold and the consumer.

1. **Provision.** Let `sdat_route` accept C40 with `community_id`, `community_type` and, for E31, an EIC-Y source. For the pilot set `web_enabled` and refuse an endpoint listed in `SDAT_TRANSPORTS`. Accept `monthly_evidence` on creation.
2. **Reserve.** In `intake.reserve` take the capacity and route locks, then the ZEV key-share lock and the billing-input lock. Insert the C40 intake and a `LegHold` for the declared dates in one transaction. A refused reservation leaves neither.
3. **Consume.** `needs_mapping` waits for a manager, `stored` confirms receipt only. Let `jobs.consume`, `sweep`, `retry_consumer`, `can_retry_readings` and the `processing` status serve C40 as well. `consume_settlement(delivery_id, zev_id, prepare)` checks the original and supplies `(Block, point_id)` pairs.
4. **Adopt.** `prepare` uses the profile below outside the final transaction. For settlement, change `_publish` to take the ZEV key-share lock and call `recheck(lock=True)` before the callback. This locks the route, intake, delivery, ZEV and mandates in [ADR 0081 order](../adr/0081-leg-quantity-pilot-storage-and-approval.md#5-lock-order). Return the recorded ID on replay. Otherwise lock billing inputs, then call `commit()` to insert the message, blocks and audit event. Recheck and record the message ID in the same transaction.

`SettlementDelivery` needs the intake ID and revision, private original SHA-256 for single-community uploads, sender, document key and report period. A permanent profile error ends the delivery without retry or message. `consumer_error` is `leg_format_invalid`, `consumed_at` stays empty and the original remains for up to 30 days. Never equate the receipt revision with a batch revision.

**Holds.** A hold protects its dates until something closes it:

| Event | Effect on the hold of this upload |
|---|---|
| Identical document (`duplicate`) with stored values in use for every month | Close with a reference to the first receipt |
| Identical document with missing values or a month marked as daily information | Keep the new hold. Restore the blocks from the new upload and ask for the purpose again. Close the old hold only once the identical bytes have been adopted. |
| `stored`, purpose unknown | Keep |
| Purpose recorded for every month the message touches | Close. A monthly run or correction changes the source digest instead (§4). |
| `rejected`, `failed`, `cancelled`, `expired`, or refused by the consumer | Keep as a dispute until a manager closes it with a reason and a redelivery or VNB reference |

Reception and adoption both check [whether stored values are in use](../adr/0081-leg-quantity-pilot-storage-and-approval.md#2-the-reservation-takes-the-hold) under the billing-input lock. A replacement takes the document key. Keep the former evidence and any blocks referenced by a batch. Closing one hold leaves independent holds intact. Reveal only `leg_data_hold`. Recheck holds before approval and every dependent action.

**Limits.** The [reception limits](2026-12-sdat-transport.md#receipt-retry-and-capacity) apply: 50,000,000 bytes gzip and 500,000,000 bytes expanded, in line with SDAT §§4.11.1–4.12. On excess request point-wise redelivery. Load-test a month at the [scale target](#pilot-safeguards) before enabling a route.

### Profiles and block checks

Select exactly one parser by root QName in `http://www.strom.ch`. Ignore remote schema locations. Check validity separately against original transmission in Swiss civil time (2026 Annex 4 §4). Preserve the original edition and receipt for delayed upload and replay. Reception requires a `SdatReceiptProof` for an earlier receipt. A new transmission for an old delivery month, including a correction, uses the edition valid when newly sent. Hold missing or conflicting time evidence for clarification. No schema fallback or namespace rewriting.

| Transmission window | E66 member data, MDR → CEM | E31 aggregate, DEA → CEM |
|---|---|---|
| 24 March 2026 through 12 April 2027 | 1p6 `ValidatedMeteredData_16` | 1p3 `AggregatedMeteredData_13` |
| From 13 April 2027 | 2p0 `ValidatedMeteredData` | 2p0 `AggregatedMeteredData` |

Verify header `InstanceDocument/DocumentType/ebIXCode`, sender/receiver EIC-X and roles, `BusinessScopeProcess/BusinessReasonType/VSENationalCode=C40`, report bounds, creation and document ID. Accept `InstanceDocument/Status` 9 original or 5 replace only. Despite diagram status 1, both document-specific schema pairs exclude it. Reject purported cancellation and obtain clarification on affected data. Do not invent a cancellation process.

Check **every** `MeteringData` against that header and route, including E31 and the last block. Require exactly one `Community`, full-match `CommunityID` with `[0-9]{6}-[0-9A-Z]{6}` and effective `CommunityType/VSENationalCode`. CT01 covers local-share billing and CT02 consolidated billing (Annex 3, 2025 §5.7 and 2026 §3.19.7). Match each type to the confirmed arrangement. Neither authorises collection of external costs. For CT02 identify which internal supplies are already covered before financial use. Unknown, missing or contradictory identity prevents routing.

Reject a foreign block even if the uploader manages both communities. Reception erases rejected payloads and exposes only `routing`. For mixed central reception see §8.

| `Product/ID` child and code | E66 consumption (LGZ) | E66 production (EGZ) | E31 (LGS/EGS) |
|---|---|---|---|
| `ebIXCode` `8716867000030` (LEGT) | Boundary withdrawal | Boundary injection | Direction total |
| `VSENationalCode` `2404050010123` (LEGE) | `leg_purchase` | `leg_sale` | Local sum |
| `VSENationalCode` `2404050010124` (LEGR) | Residual supply | External surplus | Residual sum |

Only the two E66 LEGE cells supply internal billable energy. Validate the code element as well as the value. E66 requires exactly one `ConsumptionMeteringPoint` or `ProductionMeteringPoint` with `VSENationalID`. E31 requires the expected `MeteringGridArea` EIC and `AggregationCriteria/FlowCharacteristic` E17 consumption or E18 production. No aggregate can replace a member. Require all six E31 series where promised or supplied. Absence qualifies only on a verified E66-only route.

Require `KWH`, nonnegative volume, UTC instants conforming to the selected schema, 15/MIN, aligned bounds within `ReportPeriod` and complete Swiss days or months. For `n` quarter-hours require `Observation/Position/Sequence` in order from 1 through n (SDAT Annex 4 §3.1). Compute start as `Interval/StartDateTime + (Sequence − 1) × 15 minutes` in UTC. The measurement timestamp is the exclusive end. Expect 92, 96 or 100 slots on a Swiss day (fundamentals §4.10). Reject missing or duplicate positions. A missing block or day is a coverage gap.

### Source and replay records in `metering`

| Record | Fields and uniqueness |
|---|---|
| `LegSourceMessage` | `zev_id`, `delivery_id` UUID (unique), `intake_id` UUID, private `intake_revision` positive integer, `original_sha256` Char(64) and `route_digest` Char(64) over endpoint and `ROUTE_FIELDS`, `document_key` Char(64), `document_type`, `profile`, `sender`, `status`, `source_creation`, `transmitted_at?`, `received_at`, `period_start` and `period_end` Date, `sha256` (scoped digest), `rules` (profile rule version), `stored_at`. Unique (community, document key). `document_key` is null once a redelivery replaced the message, which then counts nowhere. Keep both IDs as plain UUIDs, since reception rows are neither backed up nor restored. |
| `LegSourceBlock` | `message_id`, local `ordinal` from 0, `point_id?`, `source` Char(33), `direction`, `product`, `start` and `end` instants, `sha256`, `xml` (zlib-compressed canonical block), `volumes` (JSON list of whole Wh by position) and `conditions` (JSON object from position to code). Unique (message, ordinal). A null point requires E31. |
| `LegDeliveryEvidence` | Append per message and month: `sequence`, `revision_id`, `purpose` information/monthly/correction, `method`, `reference`, `reason`, `source_digest`, unique `operation_id`, actor and instant. No row means unknown. The highest sequence counts. |
| `LegHold` | `zev_id`, `first` and `last` Date, `cause` intake/manual, `intake_id?` UUID (unique when set), `reason`, `reference`, `revision_id`, `operation_id?`, opened by and at, closed by, at, reason, reference and `close_operation_id?` (all null while open). |

For a single-community upload, retain the verified original file SHA-256 and intake revision privately with the message. Include both and the route digest in the private approval manifest. Hash the endpoint, sender and receiver EICs, their roles, document type, process and profile in that order. A parallel endpoint cannot qualify this delivery. The file digest lets the operator match a sender's receipt after deletion. The ordered block hashes reproduce the scoped digest without the original. `volumes` and `conditions` are derived from `xml`. A new document ID is a new message even for repeated content. Reception refuses changed content under a known ID.

The logical key is community, canonical point or aggregate discriminator, flow, product and UTC slot. Reject duplicate keys within a message, including aliases. Re-evaluate retained blocks against the original receipt after a rule change. Delete blocks only when every month is classified as `information` and no batch uses them.

## 4. Monthly qualification and reconciliation

### Monthly approval rule

For each VNB, route and edition record the following in G4. Published profiles are candidates only. G5 requires [independent field evidence](2026-06-leg-billing-model.md#open-project-decisions) before production use.

| Route and edition | Evidence required | Current status |
|---|---|---|
| Single-community upload, 2025 E66 1p6 / E31 1p3 | Sender, receipt, purpose (§4), expected parts, E31 obligation, replacement and cutoff examples | Unverified |
| Same transport, 2026 E66 / E31 2p0 | Repeat independently across cutover, including partial replacements | Unverified |

Record the accepted methods for identifying a monthly run, expected parts, E31 obligation, correction examples (status 5), rejected cancellation (status 1), tested edition and gaps. Bind separate E66 and E31 routes to the same community and month. Approve only after G4 and all checks below. C40 and an absent quality flag occur on daily data too.

1. **Purpose.** Identify each file and month by trusted run ID, sender manifest, channel record or the manual evidence below. Coverage alone works only if the VNB reserves that file shape for the plausibility-checked monthly run. Daily information (next day by 10:00, rolling five days) cannot fill gaps. Retain only short-lived diagnostics after classification.
2. **Completeness.** Compare the union of declared parts against the independent roster and §3 products in both directions. For a partial correction, replace only the identified keys and recheck the resulting whole month. Resolve missing parts, overlaps, unknown keys and ambiguous runs before approval.
3. **Quality.** Block `21`, unknown quality and invalid values. Report definitive replacement `56`. For each direction, product and quarter-hour, E31 must carry at least the worst E66 quality. A missing flag for a contributing `56` fails with `leg_quality_unfit` (Annex 3, 2025 §5.13 and 2026 §3.19.14). A newer disputed value prevents fallback.
4. **Timing.** Monthly E66 member series are due by the end of the fifth working day (process §1.12.2). For E31 aggregates the SDAT process (§1.13.2) also says the fifth, the [Metering Code](2026-12-leg-sources.md#industry-recommendations-and-standards) (§8.2, table 13) the eighth. Alert the metering manager on missing E66 files after the fifth and missing E31 files after the eighth, unless the VNB confirms another date. A missing required aggregate still blocks approval. Use a versioned ÜNB holiday calendar excluding weekends. Verified early delivery needs no wait.
5. **Corrections.** Require status 5 and a new ID. Distinguish creation, transmission, receipt and upload. Use timely receipt even after late upload. Verify skew, notification, three-month clearing and final dispatch in the following month with the VNB (2025 V2 §§1.2–1.2.2, 2026 §§1.2.5–7). The monthly deadline does not close corrections. Neither does the three-month window: later corrections remain possible (Metering Code §8.4(3)), so accept them through the same path.

**Manual monthly evidence.** Where the route lacks a machine-readable marker, a manager can record a VNB portal receipt labelled as the monthly settlement export or a sender confirmation identifying the file. Require an authenticated original created at or after the next Swiss month boundary, covering the entire supply month for its assigned points. Bind each part's identity and digest to the same monthly delivery. Record the reference and reason via §5 and audit `leg.monthly_evidence`. Reassemble before a separate approval.

A timestamp, concatenated daily series or manager assertion alone leaves the purpose unresolved. No confirmation overrides quality, coverage, timing, isolation, a disputed replacement or a hold. Changed bytes require fresh evidence. Partial replacements use the correction rule.

Keep unresolved or late messages for investigation. Append the VNB's determination for affected keys and reassemble. Clearing a hold cannot select a winner.

### Selection and checks

| Proposed record in `metering` | Stored fields | Invariant |
|---|---|---|
| `LegSettlementBatch` | `id`, `zev_id` UUID, `month_start` Date, `revision` positive integer, `effect_digest` Char(64), `current_approval` boolean, default false | Unique (community, month, revision) with increasing revision. At most one `current_approval` per community and month (partial unique constraint). Only that flag changes. |
| `LegBatchSegment` | `batch_id`, `block_id`, `first` and `last` position, `roster_entry_id?`, `participant_id?` | The winning range of positions of one block with frozen attribution. An aggregate has neither roster entry nor participant. Ranges with the same logical key must not overlap. Unique (batch, block, first). |
| `LegBatchDecision` | `batch_id`, `sequence` positive integer, `revision_id` UUID (unique), `review_state`, `source_manifest` JSON, `source_digest` Char(64), `findings` and `totals` JSON, `operation_id` UUID (unique, null only for the superseded predecessor), `superseded_by?` batch UUID, actor and instant | Append on creation and each transition. The highest sequence decides the state. Unique (batch, sequence). A successor must share the community and month. |

The **source digest** is a SHA-256 over canonical JSON of the manifest. The private manifest holds the intake ID and revision, document key, original, route and scoped digests, times, profile and status of every message classified as monthly run or correction for the month, its latest evidence revision, the effective roster entries, assignments and membership windows clipped to the month, point IDs with meter identities, direction and type, community ID, type and dates, the E31 obligation and the rule version. Adding or removing the obligation invalidates an earlier comparison. The **effect digest** covers quantity, quality and attribution (participant, member kind, supply, storage and EVS status) per logical key and nothing else.

Keep batch identity, snapshot sequence (`revision`) and decision version (`revision_id`) distinct. Compute live findings on read. Retain decision history through supersession.

Select the greatest admissible creation time per key across files. Preserve unaffected slots on partial replacements. Contradictory successive originals, ambiguous timing, missing parts or equal-time disagreement on value or quality leave disputed keys without a winner. Record all equivalent ties in the manifest and choose deterministically by sender, document key and block order. A later identical effect keeps both sources traceable. No upload-order precedence.

Reconcile **the complete community before filtering** for every quarter-hour. Keep consumption and production separate even for the same holder. Let `C` and `P` be sums of total withdrawals and injections and `X = min(C,P)`. Apply StromVV 19g(4)–(6) and the confirmed allocation level, including the VNB's split across multiple points of a member and proportional producer surplus (BD LEG §9).

- Require every expected direction, point and all three products, including zeros. Before rounding, each total equals local plus residual. Local cannot exceed total.
- Compare both local sums with each other **and** with `X`. Consumption 10/4/6 and production 8/4/4 in total/local/residual order balance with each other but deliver 4 instead of 8.
- For proportional allocation at the confirmed level compare local withdrawal `i` to `X × C_i / C` and local injection `j` to `X × P_j / P`. Zero denominator requires zero local on that side. For 6 and 4 withdrawn and 5 injected, 4 and 1 are wrong even though they sum to 5. Expect 3 and 2.
- Compare E31 against E66 by direction and product. Require all six series for one grid area if an E31 mandate overlaps the month or E31 is supplied. Report the precise failed equation, key, expected and actual values and contributing count.

**Period totals.** The supported XML profiles provide quarter-hours only. Sum the delivered E66 values and the E31 values separately by direction and product. The offline report compares their sums using the accumulated interval bounds. A match cannot clear a failed interval. Applying `min` to monthly flows could pair energy from different times. Only the quarter-hour comparisons establish the exchange. During G4, compare these results with any independent monthly statement from the VNB and investigate unexplained differences.

### Rounding and discrepancies

The [Metering Code, §6.1(3)–(5)](2026-12-leg-sources.md#industry-recommendations-and-standards) sends quarter-hour energy with three decimals, rounds the third half up from the fourth and rounds derived values only once they are formed. Rounding each share on its own can leave local purchases and sales unequal.

| Evidence | Decision |
|---|---|
| Exact agreement | Pass the equation. |
| Deviation inside the bound | Report `leg_rounding_difference` with actual value, expected value, signed delta and bound. Keep delivered kWh unchanged. Block neither approval nor [pricing](2026-12-leg-pricing-preview.md#quantity-basis). `compare_interval` and `compare_aggregate` apply this bound. |
| Excess, unexplained shortfall or wrong distribution | Block with `leg_balance_mismatch`. One balanced total cannot clear a failed member check. |

**Bound.** With exact input totals, check each member’s local share and residual independently. The expected residual equals the boundary total minus the **unrounded** proportional share. Both round half up, so each signed error must be greater than −0.0005 kWh and at most +0.0005 kWh. For 1,000 Wh split into 500.5 and 499.5 Wh, 501 and 500 Wh pass. For a fully local 1,000 Wh, a 1 Wh residual fails even though the sum differs by just 1 Wh.

Use a two-sided 0.0005 kWh allowance per share for aggregate checks. Sum the bounds of the contributing shares for a total and add both sides' bounds for a difference. Three equal shares of 1 kWh reported as 0.333 total 0.999 kWh. The 0.001 kWh gap is within the 0.0015 kWh sum bound. A 4/1 split instead of 3/2 fails per buyer.

The Metering Code is an industry recommendation. It does not mention LEG shares in this rule. G4 compares it with the first real delivery on each route. A VNB calculating from readings finer than the delivered totals can exceed the bound. Widen it only for a route with sender documentation or reproducible reference results. Record precision, sequence, sample scope and limits.

### Batch lifecycle

`assembled → reconciled → approved → superseded`. Retain frozen and live findings separately. Gaps leave a batch assembled with null final totals. Every state change rotates `revision_id`. Keep the batch ID immutable and its positive sequence human-readable.

Opening and closing holds, adoption, evidence, roster changes, assembly, reconciliation and approval take the community's billing-input lock after the parent and any reception locks in the [order of ADR 0081](../adr/0081-leg-quantity-pilot-storage-and-approval.md#5-lock-order). Recheck access after waiting. Parse and compare before taking the lock, then compare the source digest under it.

**An approval is usable** only when one function confirms all five conditions on every read, preview and dependent action.

1. The batch is the month's `current_approval`.
2. The source digest recomputed from current data matches the latest decision.
3. No open hold overlaps the month.
4. Every block has an unrevoked CT01 mandate for its source, direction, community, supply dates and original route digest. Renewal may replace the mandate on the same exchange. Expiry alone does not invalidate a past approval.
5. The VNB has confirmed the community ID and activation date, and the community's effective dates cover the approved supply.

Assignment, participant, point, transfer, admin and restore code needs no LEG call. An edit that commits beside an approval changes the digest and makes the approval unusable on the next read. Undoing the edit restores it.

If a recheck differs from the reviewed snapshot, refuse approval and assemble again. Do not silently substitute fresh rows.

- **Changed effect:** assembly creates a successor. Its approval sets `current_approval`, clears the predecessor's and appends `superseded` with `superseded_by` there, all in one transaction.
- **Unchanged effect:** assembly appends a decision with the same state and the new source digest to the latest batch and reports `leg_equivalent_source`. It creates no batch. On an approved batch this requires every approval check to pass and then needs no further approval. Otherwise the approval stays unusable.

Tariff changes affect pricing alone.

## 5. HTTP and job contract

Apply the [common request fields](2026-06-leg-billing-model.md#access-and-history). New LEG viewsets use the shared R/W permissions. The `sdat-intakes/` rows summarise the existing [reception contract](2026-12-sdat-reception.md#3-api-and-delivery), which stays unchanged. Scoped status and preview never return original URLs or central identifiers.

| Route relative to `/api/v1/` | Method, scope and result |
|---|---|
| `zev/zevs/`, `zev/zevs/create-with-owner/`, `zev/zevs/self-setup/` | POST accepts `zev_type=leg`. Preserve admin creation and self-setup (admin or `may_create_zev` and no enabled managed ZEV). GET/PATCH/PUT `zev/zevs/{id}/` uses existing scope. |
| `zev/leg-rosters/` | GET R by community. POST W with `zev_id`, the §2 fields and `supersedes` for a change, or `supersedes` and `removed` for a withdrawal → 201 entry and affected months. Use explicit parent checks and avoid the generic admin-only `ZevManagementPermission` POST rule. |
| `metering/sdat-intakes/` | Existing. GET R with `zev_id` → `{routes,items}`. Writers also see usable routes with process and document type. POST W `{zev_id,route_id,period_start,period_end,length,sha256,receipt_ref?}` → 201 status. `receipt_ref` is the UUID of an operator's proof. C40 additionally opens the hold. There is no `transmitted_at` or `operation_id`. |
| `metering/sdat-intakes/{id}/` with `chunks/`, `complete/`, `cancel/`, `resume/`, `mappings/` | Existing. Mapping takes `{proposal_id,point_id}`. `resume/` must also restart an exhausted settlement delivery. A viewer's write returns 404. |
| `metering/leg-source-messages/` | GET R scoped summaries and `{id}/` provenance. POST W `{id}/evidence/` with `month_start,purpose,method,reference` and shared revision fields. `purpose` is `information`, `monthly` or `correction`. Compare `expected_revision` against the current evidence revision for that file and month (null for first evidence). Manual confirmation also requires `reason,source_digest`. Bind to stored bytes, actor and time → 201 evidence revision and affected windows. |
| `metering/leg-holds/` | GET R open and resolved holds. POST W `{zev_id,period_start,period_end,action,reason,reference,hold_id?}` → 201. Require `hold_id` and its revision to clear a specific hold. Independent blockers persist. |
| `metering/leg-settlement-batches/` | GET R history. POST W `{zev_id,month_start}` → 201 assembled revision. GET R `{id}/` returns snapshot and live checks. POST W `{id}/reconcile/` or `{id}/approve/` → 200 batch. Reconciliation with findings can stay assembled. |
| `metering/leg-settlement-batches/{id}/preview/` | GET R → 200 `{batch,may_preview,coverage,totals,findings,live_findings}` with nullable totals in kWh. |
| `metering/leg-settlement-quantities/` | GET R with `batch` and either `point` or an aggregate `flow`, optionally dates. Computed from segments and blocks, not stored rows. Separate authenticated participant branch restricts to enabled community, current participation, own intervals, approved current attribution and undisputed windows. Scope before pagination. No aggregates or provenance. |

### Revision checks

| POST to the batch | Required body | Result under lock |
|---|---|---|
| `reconcile/` | `operation_id, expected_revision` | Compare the target's `revision_id`. Return its new revision and findings. |
| `approve/` | `operation_id, expected_revision, expected_approved_batch_id` | Match the reviewed target revision **and** the current approved batch ID (explicit null for first approval). Require reconciled state, current evidence and no hold. |

Return 409 `leg_revision_conflict` if either comparison fails. A distinct open hold gives `leg_data_hold`. Failed live checks give `leg_action_blocked`. The batch detail returns `current_approved_batch_id` so the client can supply the second comparison. Identical successful retries return the stored result without superseding again.

### Job status

Reception keeps its states `receiving`, `queued`, `inspecting`, `needs_mapping`, `stored`, `duplicate`, `failed`, `rejected`, `cancelled`, `expired` and `quarantined`. Adoption is a delivery outcome after `stored`: `processing` while pending, then `consumed_at` with the message ID in `result_id`, or `consumer_error`.

Reception reports its [own codes](2026-12-sdat-reception.md#3-api-and-delivery), such as `routing`, `wrong_route`, `xml_limit` and `consumer_failed`. The settlement consumer adds `leg_format_invalid`. Reconciliation reports `leg_coverage_gap`, `leg_mapping_missing`, `leg_quality_unfit`, `leg_source_unresolved`, `leg_asset_ineligible` or `leg_balance_mismatch`. Only authenticated evidence establishes transmission. A message of unknown purpose cannot enter selection.

## 6. Operator workflow

Extend `VerifyEmailPage` and `/admin/zevs` for creation, `/zev-settings/:tab` for the roster, `/metering/points` for boundary resolution. Keep participant views limited to their own projections. In `MeteringChartPage` at `/metering/imports` (`ProtectedRoute` with `ZEV_SCOPE`) keep `SdatInboxPanel` for upload, polling, resume and mapping of C40 files, and add a separate settlement view. Leave raw imports intact. Invalidate scoped queries on terminal or changed states.

Reuse the types `SdatIntake` and `SdatInbox` for receipts. Use these read-only response fields and the separate approval request type for settlement. Accept only the write fields in §5. Reject client-supplied states, counts and timestamps of decisions. The participant serializer omits `batch` and exposes only the participant's own point rows after G5.

```typescript
type LegApprovalRequest = {
  operation_id: string
  expected_revision: string
  expected_approved_batch_id: string | null
}

type LegSettlementBatch = {
  id: string
  revision_id: string
  zev: string
  month_start: string
  revision: number
  review_state: 'assembled' | 'reconciled' | 'approved' | 'superseded'
  findings: LegFinding[]
  live_findings: LegFinding[]
  approved_at: string | null
  current_approved_batch_id: string | null
  superseded_by: string | null
  may_preview: boolean // the approval is usable
}

type LegSettlementQuantity = {
  batch: string
  point: string | null
  flow: 'consumption' | 'production'
  product: '8716867000030' | '2404050010123' | '2404050010124'
  interval_start: string
  interval_end: string
  quantity_kwh: string
  condition: '' | '21' | '56'
  series: 'leg_purchase' | 'leg_sale' | 'reconcile_only'
}
```

Only aggregates have a null point. Represent unknown conditions in diagnostics outside the qualified quantity type. Group exceptions by route, month and cause. Show missing coverage, disputed values, delivery history and one next action. Managers confirm mappings or seek sender clarification, operations handles transport failures. Viewers inspect without mutation. Resume from the affected stage.

## 7. Acceptance

### Pilot safeguards

**Scale target.** Exercise 100 active participants with 100 points, each reporting one direction over 30 ordinary days. Three products × 96 slots × 30 days × 100 gives 864,000 E66 values in 300 blocks and at least 300 segments per complete snapshot. Add E31, both directions, DST and partial corrections to the load cases. Measure storage including indexes and backups, peak memory, reconciliation time, retry and restore. Reject a route exceeding its measured quotas. Reuse source blocks across revisions.

**Proposed pilot retention.** Agree the periods and deletion authority in G3 before receipt.

| Data | Period |
|---|---|
| Incomplete uploads and originals | As [reception](2026-12-sdat-reception.md#capacity-and-recovery) defines: 24 hours, and until successful adoption or at most 30 days. If an original expires before adoption, the hold stays and redelivery is needed. |
| Blocks of daily information | Deleted once all months are daily and no batch uses them |
| All other LEG rows | 90 days after `leg_pilot_end` |

The VNB supplies calculated LEG shares free of charge ([ElCom FAQ §9.8](2026-12-leg-sources.md#law-and-interpretation)). Under StromVV Art. 8(4), affected consumers, producers or storage operators can request additional or differently prepared metering and master data for third parties covering the last five years at cost. Neither provision guarantees recovery of the original file or message ID.

An operator command lists due communities and, after confirmation, deletes all LEG rows of one community. It refuses open holds. `zev.purge` deletes LEG rows before participants and points. Before production define the applicable schedule for financial evidence, including backups. Pilot expiry cannot erase linked financial history. The 90 days suit a kWh-only pilot. Once a month supports a real invoice, keep its evidence for the financial schedule, because corrections can arrive after three months.

Register the LEG models in `backups.registry` in the migration's PR. A restore keeps primary keys and digests but leaves no live mandate, so every approval stays unusable until the operator has reconciled later receipts and granted mandates again. Report lost or reverted approvals as overridable conflicts of a scoped restore. Refuse transfer export and import of a LEG community during the pilot.

Record intake, holds, changes, approvals, restore and purge with actor, window, outcome and predecessor. Exclude payloads and secrets. See [transfer and audit](2026-12-leg-delivery-and-recovery.md#3-transfer-restore-and-audit) for the later production mechanics.

Reception tests in `metering/test_sdat_*.py` already cover replayed chunks, limits, lost workers, cancellation races, foreign blocks, revocation, mapping, viewer access and handoff retries. These modules exist for the offline check:

| Module | Cases |
|---|---|
| `metering/test_leg_profile.py` | Both editions and directions, E31, product namespace, 92/96/100 positions with gaps, repeats and reordering, partial days, unsupported units |
| `metering/test_leg_reconciliation.py` | `test_exact_split`, `test_balanced_shortfall`, `test_wrong_proportion`, `test_three_thirds`, `test_half_watt_hour_rounds_up`, `test_full_exchange_leaves_no_residual`, `test_zero_flow`, `test_aggregate_gap`, `test_tally` |
| `metering/test_leg_delivery_check.py` | The command on synthetic files, from `test_clean_month` to `test_unsafe_xml` and `test_roster_refusal`. `test_creation_outside_swiss_calendar` refuses an instant that overflows in Swiss time. `test_aggregate_quality` compares flags by slot, direction and product. `test_aggregate_gap_withholds_totals` and `test_rejected_aggregate_withholds_totals` cover incomplete and refused E31 alongside complete E66. The command tests check that private source identifiers are absent. |

| Planned module | Separate cases and expected results |
|---|---|
| `metering/test_leg_intake.py` | `test_reserve_opens_hold` commits both or neither. `test_unresolved_upload` keeps the hold after rejection, failure, cancellation and expiry. `test_duplicate_closes_own_hold` leaves another hold open. `test_daily_information_by_mistake` restores deleted blocks under a fresh hold. `test_adoption_retry` returns one message. On PostgreSQL, `test_adoption_lock_order` races adoption against a reservation on the same route and, separately, a manual hold on the same community. Pause the other transaction after it locks the route or ZEV. Verify adoption waits before taking billing inputs, both transactions finish without deadlock and exactly one message is stored. `test_incomplete_block` refuses gaps and repeats. `test_original_expiry` reproduces the scoped digest from blocks. `test_c40_provisioning` requires a community and refuses a transport endpoint. |
| `metering/test_leg_selection.py` | `test_daily_never_promotes`, `test_monthly_manifest`, `test_split_run`, `test_quality_21`, `test_definitive_56`, `test_unknown_quality` separate purpose and quality. `test_fifth_workday` covers ÜNB holidays. `test_transition_table`, `test_final_dispatch`, `test_late_upload`, `test_late_receipt` separate time rules. `test_partial_replace` and `test_equal_time_dispute` are upload-order independent. |
| `metering/test_leg_settlement.py` | `test_clean_month` stores and reconciles synthetic CT01 files (repeat for CT02 when enabled) with complete E66 and E31. `test_unverified_rounding` stays diagnostic without modifying energy. `test_equivalent_source` appends a decision and creates no batch. `test_own_rows` denies disputed and former-holder windows. |
| `metering/test_leg_selection.py` | `test_portal_month` admits authenticated manual evidence. `test_date_only` and `test_daily_concat` remain diagnostic. `test_changed_part` invalidates earlier confirmation. `test_evs_cutover` checks both supply dates and the unknown case. |
| `metering/test_leg_approval.py` | `test_target_changed` and `test_other_approval` independently fail stale comparisons. `test_first_approval` checks explicit null, concurrent first approvals and retry. `test_one_approval` races successors. `test_hold_race` denies approval beside a new upload. `test_community_window` removes the confirmed ID or activation date or moves the approved supply outside the effective dates and expects the next read to refuse the approval. `test_later_edit` changes assignment, membership, point and roster through their ordinary writers and expects an unusable approval without a LEG call. `test_unverified_month` rejects evidence from another endpoint. `test_mandate_on_another_route_cannot_replace_a_revoked_one` checks the original route. `test_aggregates_promised_later` changes the E31 obligation before and after approval. |
| `zev/test_leg_pilot.py` | `test_restore` retains sources and digests and leaves approvals unusable until new mandates exist. `test_transfer_refused` covers export and import. `test_team_removal` denies approval when the actor managed only through that team and preserves independent grants. `test_purge` deletes one due community and refuses open holds. `test_audit` checks redaction. `test_legacy_guards` excludes LEG from allocation, savings, billing, exports and jobs, and checks that these modules never import the LEG models. |
| `frontend/tests/leg-intake.test.ts` | Hide manager actions for viewers, discard a late result after scope change and translate a delivery failure separately from HTTP errors. Hide invoice-line CSV export for LEG even with a cached ZEV period. |

**Conformance per edition.** Record four outcomes independently under controlled access. Run parser and offline XSD checks against the [original examples](2026-12-leg-sources.md#conformance-material). Verify business rejection of mixed files and isolate the repeated E66 total in a synthetic envelope. Demonstrate complete self-authored positives. Compare real deliveries under G5. Keep official bytes unchanged.

## 8. Independent extensions

### Shared reception

Add Swisseldex FTPES and separately agreed direct SFTP push/pull for ZEV, vZEV and LEG. A mailbox adapter may follow. Authenticate peers, restrict destinations and protect credentials. Bind a platform or dedicated EIC to the actual mandate. Require completed remote objects. Deduplicate before acknowledgement and resume only against unchanged remote identity. Hand ordinary imports to their existing preview and write checks. C40 always stays in settlement.

Only a controlled central receiver may split a schema-valid mixed file. Require exactly one authorised destination per block and rights over the original and derivatives. Quarantine the whole file privately on uncertainty. Publish all partitions atomically.

Store the original, hash, block ordinals, transformation version, alias map and derivative hashes privately. Expose only local bytes, scoped digests, opaque provenance and stable aliases. Suppress revealing headers, filenames, foreign IDs, counts, timing and offsets. Check each partition independently for completeness.

Add `test_central_split`, `test_unproven_block` and `test_shared_eic` in the routing suite to prove isolation, all-or-nothing publication and denial across tenants.

### ZEV and vZEV members

For a managed community add `LegBoundaryLink` with LEG participant, opaque peer, `vnb_ref`, direction, scope, window and two grants. The invited manager selects the existing point via single-use invitation. Keep its FK local. Extend roster entries with the link as an alternative to `point_id` and the mapping request with `boundary_link_id`. Use a link alias on the LEG side. Resolve it before direct points. Activate only intersecting grants. Either side can revoke immediately, including when disabled. Retain evidence and recheck dependencies.

| Route relative to `/api/v1/` | Method, scope and result |
|---|---|
| `zev/leg-boundary-links/` | GET R scoped side, POST W with participant, direction, `vnb_ref`, window and requested scope → 201 invitation. POST W `{id}/accept/` in the other scope with invitation, local point and window, or `{id}/revoke/` from either side → 200 scoped version. Check each grant on every use. |

Share only permitted boundary slots, direction, unchanged local and residual quantities, role and revision. A withdrawal grant cannot authorise injection. Return only the scoped outcome and revision.

**Inside the ZEV**, allocate own energy first, then LEG withdrawal pro rata to remaining positive demand, then external demand. Block excess including positive supply against zero demand. With demand 6 and 4 kWh, own 6, LEG 3 and external 1, the apartment splits are 3.6/1.8/0.6 and 2.4/1.2/0.4. [Downstream pricing](2026-12-leg-pricing-preview.md#linked-community-costs) uses this split. No household data enters the LEG.

In `zev/test_leg_boundaries.py` verify `test_two_grants`, `test_revoke_direction`, `test_alias_collision` and `test_apartment_split` against the scope and quantities above. `test_retroactive_change` rechecks downstream revisions without rewriting LEG values.
