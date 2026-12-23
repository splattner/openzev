# Feature Spec: LEG phase 1 — Settlement import and reconciliation

- Spec ID: SPEC-2026-12-leg-settlement-import
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-27
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0001, 0013, 0026–0030, 0038, 0041–0042, 0049, 0056–0057, [0060](../adr/0060-private-sdat-reception.md)
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. First implementation slice

An authenticated manager uploads one VNB's C40 files for one CT01 LEG and one Swiss month. Include E66 member series and any required or supplied E31 aggregate. An external (v)ZEV counts as one member at its confirmed boundary. The manager reviews and approves read-only kWh.

Obtain [G2](2026-06-leg-billing-model.md#open-project-decisions) before implementing §§2–7. CT02, [shared reception and linked communities](#8-independent-extensions) and automation can follow independently.

During the [offline G4 comparison](2026-06-leg-billing-model.md#pilot-after-implementation), distinguish daily files, verify aggregates, count unequal slots and measure directional and proportional errors and their CHF impact. Keep identifiers and payloads private. Resolve discrepancies with the sender.

**Isolation from first use.** Reject ordinary allocation, tariffs, billing, contract issue and public invoice links for LEG. Exclude LEG from legacy reports, `savings-options`, `managed-savings`, `savings`, exports (including the period invoice-line CSV), MCP and indirect jobs. Apply the same checks to individual and bulk requests.

[SDAT reception](2026-12-sdat-reception.md) already provides `SdatRoute`, `SdatIntake` and resumable upload. C40 provisioning awaits a settlement consumer. The [ordinary importer](2026-03-metering-import-and-quality.md#42-sdat-ch-ebix-xml-importer) at `metering/import/sdatch/` accepts E66 1p6 and 2p0 for E88/C38 only. Reuse offline schemas, XML safeguards and time parsing. Keep LEG profiles, transmission checks and storage separate.

## 2. Community, roster and boundaries

Extend `ZevType` with `LEG = "leg"`. Reuse `grid_operator`, optional `grid_operator_elcom_id`, `Party`, `Participant`, `ZevPartyRole` and point services. Limit the single-building shortcut in `assign_buildings_from_participants` to ZEV. Permit multiple LEG sites and require `personal` assignments for direct points.

Allow type changes only before dependent history. Restrict LEG fields in ordinary, owner and self-setup serializers, including `ZevSerializer` (currently `fields = "__all__"`). Exclude route secrets, other tenant IDs and private evidence.

### Effective records

Use the [shared identity and revision fields](2026-06-leg-billing-model.md#access-and-history). UUID references, dates and enum values are required unless marked `?` (default null). Only `Zev` additions belong in community responses.

| Record | Fields | Constraint |
|---|---|---|
| `Zev` | `leg_community_id` Char(13), default blank, `leg_activation_date?` and `leg_end_date?` Date | Full match `[0-9]{6}-[0-9A-Z]{6}`, unique when set, permanent through dissolution. Version effective changes. End ≥ start. |
| `metering.SdatRoute` | `transport` enum (upload initially), `sender_eic`, `receiver_eic` Char(16), `process` C40, `document_type` E66/E31, `edition` and `profile` strings, `grid_area_eic?` Char(16), `valid_from`, `valid_to?` | The authenticated upload uses the route ID directly. Require grid area for E31. Pin the §4 rules and schema hashes. Keep credentials separate. |
| `zev.LegAuthority` | `zev_id`, `route_id` UUID, `mandate_ref` Char(200), `community_type` CT01/CT02, `member_scope` nonempty list of local `LegAsset` IDs, `valid_from`, `valid_to?`, `supply_from`, `supply_to?`, `revoked_at?` instant | Bind sender and receiver roles and CommunityID. Require a unique destination at transmission, covered supply dates and current access on replay. |
| `zev.LegAsset` | `id` UUID, `zev_id` UUID, `kind` site/plant/storage, `vnb_ref` Char(100) | Unique (community, kind, VNB reference). A stable identity across holder and meter changes. |
| `zev.LegRosterEntry` | `zev_id`, `participant_id`, `asset_id` (local `LegAsset`), `point_id?`, `boundary_link_id?` UUID, `source_point` and `roster_ref` Char(200), `member_kind` ordinary/ZEV/vZEV, `flow` consumption/production, `supply` basic/market, `storage` outside/participating/unresolved, `valid_from`, `valid_to?` | Independent VNB roster. Exactly one resolved target before approval. One effective attribution per asset, point, direction and slot. |

Use access-controlled opaque references to the operator's mandate and versioned VNB roster. Reject URLs and credentials. Recheck community, asset membership and validity on every use.

Record each plant's dated `evs` status (unknown by default, participating or outside) and source on its roster entry. [Exclude EVS plants](2026-12-leg-supply-decision.md#2-legal-and-operational-boundaries). Unknown or conflicting status or excluded production blocks the month (`leg_asset_ineligible`). Resolve with the VNB and reassemble without dropping rows.

Participation in different LEGs requires distinct confirmed boundaries. A two-way prosumer needs two point IDs and six series. Verify storage rights and metering. Hold unresolved flows and dependent balances.

Resolve `meter_id` (globally unique) and `secondary_meter_id` with `zev.models.resolve_metering_point` in the chosen community. Protect historic identity (ADR 0042). For an authorised unknown ID, propose a local point for confirmation. A manager may create one separately. Reveal no foreign matches. Replay idempotently after confirmation.

Each expected slot needs one holder under `MeteringPointAssignment` or a dated link. Intersect mandate, asset, membership and assignment windows. Check moves, gaps, archived parties and retroactive changes. Only confirmed inactive days fall outside coverage.

## 3. Settlement data

### Intake and recovery

1. **Receive.** Reserve intake and hold atomically before upload. Record §5 request, actor, offset (initially 0), expiry, receipt time and private storage key. Seal on exact length and SHA-256. Publish to Celery after commit. A scanner recovers missed jobs.
2. **Inspect.** An expiring attempt token guards isolated staging. Stream decompression and offline validation. Persist verified bytes, counts and stage. Resume completed stages against the sealed digest. Restart interrupted gzip/XML passes into fresh staging. Bound retries to transient faults.
3. **Adopt.** Recheck token, installation generation, authority, every block, mappings, digest and revisions under lock. Publish scoped evidence, holds, invalidations and audit atomically. Keep parsing and transport outside locks.

`stored` confirms receipt only. Use `consume_settlement(delivery_id, zev_id, prepare)` with the sealed digest and receipt revision. Retry by delivery ID. Hold until settlement records scoped evidence or a dispute. Receipt and batch revisions are independent.

**Holds.** Until coverage is known, protect all dates and destinations possible under the trusted route. A tenant upload can hold only its own authorised window. Reveal only `leg_data_hold`. Narrow to actual coverage atomically. Track missing parts and independent disputes separately.

Release on proven duplicate, unrelated input or daily information. Failed, rejected, cancelled or expired replacements leave a dispute until redelivery or VNB clarification. Recheck holds before approval and every dependent financial or delivery action.

**Limits.** SDAT §§4.11.1–4.12 allow 50,000,000 bytes gzip and 500,000,000 bytes expanded or plain. Count streamed bytes, allow one gzip member, stop at first excess and request point-wise redelivery. Preserve originals.

Fullstack nginx allows `50m` at existing import exceptions and `10m` by default. Frontend nginx uses `10m`, Helm ingress `50m`. Ordinary import caps expansion at 100 MiB. Negotiate bounded web chunks (initial ceiling 4 MiB). Load-test buffering, concurrency, disk, timeouts and memory before enabling a route.

Limit staging globally and per route. Cap concurrency, XML depth, text, elements and findings. Reject DTDs, entities and external resolution. Pin offline schemas and log digest, parser version and compatibility treatment. Stage bounded batches privately. Sweep expired and superseded attempts. Exclude staging from logs, public media and transfers.

### Profiles and block checks

Select one parser by root QName in `http://www.strom.ch`. Ignore remote schemas. Never rewrite namespaces or try another schema. Verify edition by transmission time in Switzerland (2026 Annex 4 §4). Delayed uploads and replays retain the original edition and receipt. Retransmissions and corrections use the new transmission date. Hold missing or conflicting evidence.

| Transmission window | E66 member data, MDR → CEM | E31 aggregate, DEA → CEM |
|---|---|---|
| 24 March 2026 through 12 April 2027 | 1p6 `ValidatedMeteredData_16` | 1p3 `AggregatedMeteredData_13` |
| From 13 April 2027 | 2p0 `ValidatedMeteredData` | 2p0 `AggregatedMeteredData` |

Verify `InstanceDocument/DocumentType/ebIXCode`, sender/receiver EIC-X and roles, `BusinessScopeProcess/BusinessReasonType/VSENationalCode=C40`, report bounds, creation and document ID. Both editions allow only `InstanceDocument/Status` 9 (original) and 5 (replacement). Reject cancellation (1) despite the diagrams and seek clarification.

For every `MeteringData` block including E31, verify header, route and exactly one `Community`. Require `CommunityID` matching §2 and the agreed `CommunityType/VSENationalCode`. Reject missing, unknown or conflicting identity.

CT01 covers local-share billing, CT02 consolidated billing (Annex 3, 2025 §5.7 and 2026 §3.19.7). Neither authorises external collections. For CT02 identify internal supplies already billed before pricing.

Reject a foreign block even if the uploader manages both communities. Erase rejected payloads and expose only the scoped refusal. For mixed central reception see §8.

| `Product/ID` child and code | E66 consumption (LGZ) | E66 production (EGZ) | E31 (LGS/EGS) |
|---|---|---|---|
| `ebIXCode` `8716867000030` (LEGT) | Boundary withdrawal | Boundary injection | Direction total |
| `VSENationalCode` `2404050010123` (LEGE) | `leg_purchase` | `leg_sale` | Local sum |
| `VSENationalCode` `2404050010124` (LEGR) | Residual supply | External surplus | Residual sum |

Validate both code element and value. Only E66 LEGE supplies billable kWh. Require one `ConsumptionMeteringPoint` or `ProductionMeteringPoint` with `VSENationalID`. E31 requires the expected `MeteringGridArea` EIC and `AggregationCriteria/FlowCharacteristic` E17 (consumption) or E18 (production). Require all six aggregate series if promised or supplied. Only verified E66-only routes may omit E31. Aggregates cannot replace members.

Require nonnegative `KWH`, schema-valid UTC instants, 15/MIN and aligned bounds within `ReportPeriod` covering complete Swiss days or months. For n slots require `Observation/Position/Sequence` 1…n exactly once each, in any order. Compute UTC start as `Interval/StartDateTime + (Sequence − 1) × 15 minutes`. The measurement timestamp is the exclusive end. Expect 92, 96 or 100 slots per Swiss day (§4.10). Missing blocks or days are coverage gaps.

### Source and replay records in `metering`

| Record | Evidence and uniqueness |
|---|---|
| `SdatIntake` | State and progress per §5, private token UUID and lease expiry (nullable), safe error. Bind sender, receiver and document ID to one sealed digest within the exchange. Same bytes return the original result after reauthorisation. Different bytes conflict. Preserve attempt times. |
| `LegSourceMessage` | Immutable scoped file reference, authority and profile revisions, schema hash, document ID, type/status, creation, report bounds and upload instant. A new ID goes through selection even for repeated content. |
| `LegSourceBlock` | Unique message and ordinal. Store source ID, community/type, direction, product, unit, resolution, interval and original point plus resolved identity or grid area. |
| `LegSourceValue` | Unique block and positive position, UTC bounds, original decimal text, `quantity_kwh` Decimal(18,3), exact condition. Reject lossy conversion. |
| `LegDeliveryEvidence` | Append per message and month. Store purpose (unknown by default, information/monthly/correction), transmission and receipt instants (nullable), route version, cutoff, calendar, evidence method, reference and sender decision. For manual evidence retain confirming manager, time, reason and covered digest. |
| `LegHold` | Scoped window, cause, source/job reference, opened instant and nullable clearance referencing the hold. Clearing one leaves all others intact. |

The logical key is community, canonical point or aggregate discriminator, flow, product and UTC slot. Reject duplicate keys within a message, including aliases. Index by key and creation. Re-evaluate retained bytes against the original receipt after a rule change. Keep known daily runs out of `LegSourceValue`.

## 4. Monthly qualification and reconciliation

### Monthly approval rule

[G4](2026-06-leg-billing-model.md#open-project-decisions) requires evidence for each VNB, route and edition before real approval. Both upload profiles remain unverified and diagnostic only.

| Profile | Evidence to record |
|---|---|
| 2025 E66 1p6 / E31 1p3 | Sender, receipt, monthly marker, expected parts, E31 obligation, replacement (5), rejected cancellation (1), cutoffs and gaps. |
| 2026 E66 / E31 2p0 | Repeat all checks across cutover, including partial replacements. |

Bind E66 and E31 routes to the same LEG and month.

1. **Purpose.** Identify each file and month by trusted run ID, sender manifest, channel record or manual evidence. Coverage suffices only if the VNB reserves that file shape for its plausibility-checked monthly run. Daily files (next day by 10:00, rolling five days) can also carry C40 without a quality flag. They never fill gaps. Retain diagnostics only.
2. **Completeness.** Match all declared parts to the independent roster and §3 products in both directions. Replace only corrected keys, then recheck the whole month. Resolve missing parts, overlaps, unknown keys and ambiguous runs before approval.
3. **Quality.** Block `21`, unknown quality and invalid values. Report definitive replacement `56`. Check worst contributing quality on E31 (Annex 3, 2025 §5.13 and 2026 §3.19.14). A newer disputed value prevents fallback.
4. **Timing.** SDAT §§1.12.2 and 1.13.2 specify the fifth working day for E66 and E31. The [Metering Code](2026-06-leg-billing-model.md#industry-recommendations-and-standards) §8.2 table 13 gives E31 the eighth. Unless the VNB confirms other dates, alert the metering manager after the fifth working day for missing E66 and the eighth for missing E31. Use a versioned ÜNB calendar excluding weekends and holidays. Missing required aggregates block approval. Verified early delivery needs no wait.
5. **Corrections.** Require status 5 and a new ID. Distinguish creation, transmission, receipt and upload. Late upload preserves timely receipt. Verify skew, notification, three-month clearing and final dispatch the following month with the VNB (2025 V2 §§1.2–1.2.2, 2026 §§1.2.5–7). Accept later corrections through the same process, even after clearing (Metering Code §8.4(3)).

**Manual evidence.** Without a machine-readable marker, use a VNB portal receipt labelled monthly settlement or sender confirmation identifying the file. Require an authenticated original covering the full month for its points, created at or after the next Swiss month boundary. Bind each part's ID and digest to that run. Managers record reason and reference (§5). Audit `leg.monthly_evidence` and reassemble before separate approval.

Timestamps, concatenated daily files or manager assertions alone cannot prove purpose. Confirmation overrides no other check. Changed bytes require fresh evidence. Partial replacements follow rule 5.

Keep unresolved or late messages for investigation. Append the VNB's determination for affected keys and reassemble. Clearing a hold cannot select a winner.

**Historical replay only.** The indexed 2025 V2 §1.2.2 table lists 31 March 2026 for September–December 2025, then 30 April, 31 May, 30 June and 31 July 2026 for January–April respectively. These calendar cases confer no C40 eligibility. Resolve the [V2 evidence gap](2026-06-leg-billing-model.md#sdat-ch-editions-and-hashes) before applying them.

### Selection and checks

| Proposed record in `metering` | Stored fields | Invariant |
|---|---|---|
| `LegSettlementBatch` | `id`, `zev_id` UUID, `month_start` Date, `revision` positive integer, `source_manifest` and `roster_snapshot` JSON, `source_digest` and `effect_digest` Char(64) | Unique (community, first day of Swiss month, increasing revision). Freeze ordered file hashes, profile and rule versions, evidence IDs, roster and holder revisions. Hash values, quality and attribution separately from provenance. |
| `LegBatchDecision` | `batch_id`, `revision_id` UUID (unique), `sequence` positive integer, `review_state` enum (initially assembled), `findings` JSON list (default empty), actor and recorded instant, `superseded_by?` batch UUID | Append on creation and each transition. Highest sequence per batch determines state. Enforce unique (batch, sequence). Derive `approved_at` from approval. A successor must share the community and month. |
| `LegSettlementQuantity` | `batch_id`, `source_value_id` UUID, `point?` UUID, `grid_area?` Char(16), `flow`, `product` (§3), `interval_start` UTC instant, `roster_entry_id?` UUID | Unique by batch and logical key. Require either a scoped point with frozen roster entry or an aggregate area without a holder. Derive quantity, quality and interval end from the immutable winning value. |

Select the latest admissible creation time per key, regardless of upload order. Preserve unaffected slots. Conflicting originals, ambiguous timing, missing parts or equal-time disagreement on value or quality leave disputed keys unresolved. Record equivalent ties and select by sender, document ID and block order. Retain both sources for identical effects.

Reconcile **the whole community before filtering** each quarter-hour. Separate both directions even for one holder. Sum withdrawals `C` and injections `P`. Expected exchange is `X = min(C,P)`. Apply StromVV 19g(4)–(6) at the confirmed allocation level, including the VNB's multi-point split and proportional producer surplus (BD LEG §9).

- Require every expected direction, point and all three products, including zeros. Each total equals local plus residual. Local cannot exceed total.
- Compare both local sums with each other **and** with `X`. Consumption 10/4/6 and production 8/4/4 in total/local/residual order balance with each other but deliver 4 instead of 8.
- For proportional allocation at the confirmed level compare local withdrawal `i` to `X × C_i / C` and local injection `j` to `X × P_j / P`. Zero denominator requires zero local on that side. For 6 and 4 withdrawn and 5 injected, 4 and 1 are wrong even though they sum to 5. Expect 3 and 2.
- Compare E31 against E66 by direction and product. Check interval and month totals independently. Report the precise failed equation, key, expected and actual values and contributing count.

### Rounding and discrepancies

The [Metering Code, §6.1(3)–(5)](2026-06-leg-billing-model.md#industry-recommendations-and-standards) sends quarter-hour energy with three decimals, rounds the third half up from the fourth and rounds derived values only once they are formed. Rounding each share on its own can leave local purchases and sales unequal.

| Evidence | Decision |
|---|---|
| Exact agreement | Pass the equation. |
| Deviation inside the bound | Report `leg_rounding_difference` with actual value, expected value, signed delta and bound. Keep delivered kWh unchanged. Block neither approval nor [pricing](2026-12-leg-pricing-preview.md#quantity-basis). |
| Excess, unexplained shortfall or wrong distribution | Block with `leg_balance_mismatch`. One balanced total cannot clear a failed member check. |

**Bound.** Allow 0.0005 kWh per rounded share. Sum bounds for totals and across both sides of a difference. Three equal shares of 1 kWh reported as 0.333 total 0.999. The 0.001 kWh gap is within the 0.0015 kWh bound.

The Metering Code recommendation does not specifically address LEG shares. Verify this bound in G4 on each route. Finer VNB inputs may require a wider bound. Require sender documentation or reproducible reference results for that route and record precision, sequence, sample scope and limits.

### Batch lifecycle

`assembled → reconciled → approved → superseded`. Each transition rotates `revision_id`. Batch ID and sequence (`revision`) stay fixed. Retain frozen findings and decision history. Compute live findings on read. Gaps leave the batch assembled with null totals.

Under the billing-input lock, serialise changes to intake, holds, routes, mandates, membership, points, roster, revocations, disablement and approval. Lock communities by ID before months and batches. Coordinate restore by installation generation. After waits recheck access, coverage, selection and attribution.

Create or lock a unique `LegMonth` (`zev_id`, `month_start`) even on first approval. Its nullable `approved_batch_id` references the same month. Link predecessor and successor atomically. New uploads must establish holds before dependent reads or jobs. Suspend dependent use in the LEG and linked ZEV until rechecked. Changed quantities, quality or holders require a successor and fresh approval. Equivalent evidence adds provenance only. Tariff changes affect pricing alone.

## 5. HTTP and job contract

Apply [shared fields and permissions](2026-06-leg-billing-model.md#access-and-history). The proposed C40 changes extend the [existing intake API](2026-12-sdat-reception.md#3-api-and-delivery). Preserve uploader-only append and seal. Hide original URLs and central IDs.

| Route relative to `/api/v1/` | Method, scope and result |
|---|---|
| `zev/zevs/`, `zev/zevs/create-with-owner/`, `zev/zevs/self-setup/` | POST accepts `zev_type=leg`. Preserve admin creation and self-setup (admin or `may_create_zev` and no enabled managed ZEV). GET/PATCH/PUT `zev/zevs/{id}/` uses existing scope. |
| `zev/leg-assets/` | GET R by community. POST W with `zev_id,kind,vnb_ref` → 201 stable asset ID. Reject duplicate identities and changes to referenced keys. |
| `zev/leg-rosters/`, `zev/leg-authorities/` | GET R by community, POST W with `zev_id` and §2 fields or a dated withdrawal against predecessor. 201 version and affected windows. Use explicit parent checks and avoid the generic admin-only `ZevManagementPermission` POST rule for these resources. |
| `metering/sdat-routes/` | GET R scoped route choices and effective profiles. Provision endpoints and credentials centrally. A tenant manager may reference only a route bound to that tenant. |
| `metering/sdat-intakes/` | GET R lists local receipts. POST W `{zev_id,route_id,period_start,period_end,length,sha256,transmitted_at?,receipt_ref?}` → 201 session with ID, revision, chunk limit, offset and expiry. Bind version to the session. |
| `metering/sdat-intakes/{id}/chunks/` | PUT W binary with `Content-Range` and digest → 200 next offset. Only here, session ID, offset and digest replace operation and revision fields. Identical retries succeed. Conflicting bytes or offset → 409 `leg_revision_conflict`. |
| `metering/sdat-intakes/{id}/complete/` | POST W seals → 202 `{id,state,status_url}` with Location. GET R `metering/sdat-intakes/{id}/` → 200 current status including resumable offset, revision, stage, retryable flag, scoped result, findings and allowed actions. |
| `metering/sdat-intakes/{id}/cancel/`, `metering/sdat-intakes/{id}/resume/` | POST W stops uncommitted work and invalidates the token → 200, or resumes retryable work → 202. Refuse cancellation after adoption. A completed adoption wins a race only under the same lock. |
| `metering/sdat-intakes/{id}/mappings/` | GET R authorised local proposals, POST W `{proposal_id,point_id?,boundary_link_id?}` with exactly one confirmed target (link only in §8) → 202 reprocessing. Check independent roster, scope and direction again. |
| `metering/leg-source-messages/` | GET R summaries and `{id}/` provenance. POST W `{id}/evidence/` with `month_start,purpose,method,reference` and shared fields. Match `expected_revision` per file and month (initially null). Manual confirmation adds `reason,source_digest`. Bind bytes, actor and time → 201 evidence revision and affected windows. |
| `metering/leg-holds/` | GET R open and resolved holds. POST W `{zev_id,period_start,period_end,action,reason,reference,hold_id?}` → 201. Require `hold_id` and its revision to clear a specific hold. Independent blockers persist. |
| `metering/leg-settlement-batches/` | GET R history. POST W `{zev_id,month_start}` → 201 assembled revision. GET R `{id}/` returns snapshot and live checks. POST W `{id}/reconcile/` or `{id}/approve/` → 200 batch. Reconciliation with findings can stay assembled. |
| `metering/leg-settlement-batches/{id}/preview/` | GET R → 200 `{batch,may_preview,coverage,totals,findings,live_findings}` with nullable totals in kWh. |
| `metering/leg-settlement-quantities/` | GET R by batch, point, direction and dates. Separate authenticated participant branch restricts to enabled community, current participation, own intervals, approved current attribution and undisputed windows. Scope before pagination. No aggregates or provenance. |

### Revision checks

| POST to the batch | Required body | Result under lock |
|---|---|---|
| `reconcile/` | `operation_id, expected_revision` | Compare the target's `revision_id`. Return its new revision and findings. |
| `approve/` | `operation_id, expected_revision, expected_approved_batch_id` | Match the reviewed target revision **and** the current approved batch ID (explicit null for first approval). Require reconciled state, current evidence and no hold. |

Use batch detail's `current_approved_batch_id` for the second comparison. Either mismatch gives 409 `leg_revision_conflict`, an open hold `leg_data_hold`, other failed checks `leg_action_blocked`. Identical retries replay the stored result.

### Job status

Extend `metering.tasks.process_sdat_intake(intake_id, revision)` to check attempt and installation generation against the sealed revision. `receiving → queued → inspecting → adopting → stored` or `duplicate`. Confirm mappings from `needs_mapping` before resuming. Retry exhaustion gives `failed`, permanent input errors `rejected` and pre-adoption abort or upload expiry `cancelled`. Restart expired uploads in new sessions.

Apply the [shared errors](2026-06-leg-billing-model.md#errors-and-findings), checking route authority before disclosing format errors. Require authenticated transmission evidence. Exclude stored diagnostics from selection.

## 6. Operator workflow

Extend `VerifyEmailPage` and `/admin/zevs` for creation, `/zev-settings/:tab` for the roster and mandates, `/metering/points` for boundary resolution. In `MeteringChartPage` at `/metering/imports` (`ProtectedRoute` with `ZEV_SCOPE`) expose separate receipt and settlement views, leaving raw imports intact. Use `lib/api/metering.ts` for upload, polling, resume, mapping and reconciliation. Invalidate scoped queries on terminal or changed states.

Accept only §5 write fields. Reject client-supplied states, counts and decision timestamps. After G5 the participant serializer returns only own point rows and omits `batch`.

```typescript
type SdatIntakeStatus = {
  id: string
  revision_id: string
  state: 'receiving' | 'queued' | 'inspecting' | 'needs_mapping' | 'adopting'
    | 'stored' | 'duplicate' | 'failed' | 'rejected' | 'cancelled'
  offset: number
  stage: string
  retryable: boolean
  error: ApiErrorResponse | null
  result: { message_id: string | null, stored_slots: number } | null
  findings: LegFinding[]
  allowed_actions: string[]
}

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
  may_preview: boolean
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

Only aggregates have null points. Unknown conditions stay diagnostic. Group gaps, disputes and delivery history by route, month and cause with one next action. Managers confirm mappings or contact senders. Operations handles transport failures. Viewers have read access. Resume at the affected stage.

## 7. Acceptance

**Scale.** 100 participants with one point and direction each × 30 ordinary days × 96 slots × three products = 864,000 E66 values and as many references per snapshot. Reuse source rows. Add E31, both directions, DST and partial corrections. Measure storage including indexes and backups, peak memory, reconciliation, retry and restore times. Reject over-quota routes.

**Proposed pilot retention.** Agree access, retention and deletion authority under G3 before receipt. Set pilot end and expiry dates at setup.

- Expire abandoned staging after 24 hours, daily diagnostics after seven days and private transport originals 30 days after receipt. Preserve scoped evidence first. Incomplete handoff requires redelivery and keeps the month disputed.
- Keep pilot-only files, decisions, values, audit references and manifests for 90 days after pilot end, subject to agreed obligations. Resolve disputes and dependencies before purge. Before production define financial retention including backups. It applies to every month supporting a real invoice.
- Apply [backup, restore and audit](2026-12-leg-delivery-and-recovery.md#3-transfer-restore-and-audit) from first persistence. Exclude transport originals. Audit intake, holds, changes, approvals, restore and purge with the affected window.

StromVV Art. 8(4) requires the VNB to provide five years of data to third parties at a member's request against cost-covering payment. This cannot guarantee recovery of original files or message IDs.

| Planned module | Separate cases and expected results |
|---|---|
| `metering/test_sdat_intake.py` | `test_chunk_replay` resumes without duplicate writes. `test_expansion_limit` exercises exact limits and first excess, including valid expansion beyond 100 MiB. `test_worker_loss` fences expired staging. `test_cancel_vs_commit` leaves one outcome. `test_open_import` blocks stale approval. `test_lost_broker` resumes the persisted job. `test_rejected_replacement` keeps the dispute open. |
| `metering/test_sdat_routing.py` | `test_foreign_last_block` rejects the whole file. `test_revoked_route` denies replay. `test_confirm_mapping` reuses one intake. `test_disabled_upload`, `test_disabled_detail` and `test_viewer_write` expect 400, 403 and 403. `test_admin_scope` requires a route mandate. |
| `metering/test_leg_profile.py` | `test_cutover` distinguishes delayed upload from retransmission at midnight. `test_status` accepts 9/5 only. `test_block_scope` varies C40, CEM, sender, ID pattern, type and E31 area. `test_product_namespace` checks child choice. `test_repeated_total` rejects duplicated producer keys. `test_positions` covers reordered, missing and duplicate slots on 92/96/100-slot days. `test_unsafe_xml` rejects DTDs and malformed streams. |
| `metering/test_leg_selection.py` | `test_daily_never_promotes`, `test_monthly_manifest`, `test_split_run`, `test_quality_21`, `test_definitive_56`, `test_unknown_quality` separate purpose and quality. `test_fifth_workday` covers ÜNB holidays. `test_transition_table`, `test_final_dispatch`, `test_late_upload`, `test_late_receipt` separate time rules. `test_same_id_conflict`, `test_partial_replace` and `test_equal_time_dispute` are upload-order independent. |
| `metering/test_leg_reconciliation.py` | `test_clean_month` uses synthetic single-community files for CT01 (repeat for CT02 when enabled) with complete E66 and E31. `test_balanced_shortfall`, `test_wrong_proportion`, `test_zero_flow`, `test_aggregate_gap` isolate equations. `test_three_thirds` checks per-share bounds and the unverified case without modifying energy. `test_one_approval` races successors. `test_own_rows` denies disputed and former-holder windows. |
| `metering/test_leg_selection.py` | `test_portal_month` admits authenticated manual evidence. `test_date_only` and `test_daily_concat` remain diagnostic. `test_changed_part` invalidates earlier confirmation. `test_evs_cutover` checks both supply dates and the unknown case. |
| `metering/test_sdat_intake.py` | `test_handoff_retry` preserves the hold and one source. `test_transport_expiry` retains scoped evidence. `test_pilot_expiry` preserves disputed data. |
| `metering/test_leg_approval.py` | `test_target_changed` and `test_other_approval` independently fail stale comparisons. `test_first_approval` checks explicit null, concurrent first approvals and retry. `test_hold_race` and `test_assignment_race` deny stale approval. `test_unverified_month` stays diagnostic. |
| `zev/test_leg_pilot.py` | `test_round_trip` retains sources and digests. `test_revoked_restore` blocks access and old jobs. `test_team_removal` denies approval when the actor managed only through that team and preserves independent grants. `test_purge` protects linked evidence. `test_audit` checks redaction. `test_legacy_guards` excludes LEG from allocation, savings, billing, exports and jobs. |
| `frontend/tests/leg-intake.test.ts` | Resume by offset after reload, hide manager actions for viewers, discard a late result after scope change and translate a job failure separately from HTTP errors. Hide invoice-line CSV export for LEG even with a cached ZEV period. |

**Controlled conformance per edition.** Record parser and offline XSD results on [unchanged originals](2026-06-leg-billing-model.md#conformance-material), expected business rejections (mixed files and the repeated E66 total isolated in a synthetic envelope), successful self-authored fixtures and independent G5 comparisons separately.

## 8. Independent extensions

### Shared reception

Extend [existing FTPES and SFTP reception](2026-12-sdat-transport.md) to LEG settlement. Bind the platform or dedicated EIC to the mandate. Require complete objects, deduplicate before acknowledgement and resume only unchanged objects. Preserve ordinary import checks. Route C40 exclusively to settlement. Mailboxes may follow.

Only a controlled central receiver may split a schema-valid mixed file. Require exactly one authorised destination per block and rights over the original and derivatives. Quarantine the whole file privately on uncertainty. Publish all partitions atomically.

Store the original, hash, block ordinals, transformation version, alias map and derivative hashes privately. Expose only local bytes, scoped digests, opaque provenance and stable aliases. Suppress revealing headers, filenames, foreign IDs, counts, timing and offsets. Check each partition independently for completeness.

Add `test_central_split`, `test_unproven_block` and `test_shared_eic` in the routing suite to prove isolation, all-or-nothing publication and denial across tenants.

### ZEV and vZEV members

For managed communities, `LegBoundaryLink` records LEG participant, opaque peer, asset, direction, scope, window and two grants. A single-use invitation lets the peer manager select a local point. Keep its FK private. Resolve the LEG alias before direct points. Intersect grants. Either side can revoke immediately even when disabled. Retain evidence and recheck dependencies.

| Route relative to `/api/v1/` | Method, scope and result |
|---|---|
| `zev/leg-boundary-links/` | GET R scoped side, POST W with participant, direction, asset, window and requested scope → 201 invitation. POST W `{id}/accept/` in the other scope with invitation, local point and window, or `{id}/revoke/` from either side → 200 scoped version. Check each grant on every use. |

Share only permitted boundary slots, direction, unchanged local and residual quantities, role and revision. A withdrawal grant cannot authorise injection. Return only the scoped outcome and revision.

**Inside the ZEV**, allocate own energy first, then LEG withdrawal pro rata to remaining positive demand, then external demand. Block excess including positive supply against zero demand. With demand 6 and 4 kWh, own 6, LEG 3 and external 1, the apartment splits are 3.6/1.8/0.6 and 2.4/1.2/0.4. [Downstream pricing](2026-12-leg-pricing-preview.md#linked-community-costs) uses this split. No household data enters the LEG.

In `zev/test_leg_boundaries.py` verify `test_two_grants`, `test_revoke_direction`, `test_alias_collision` and `test_apartment_split` against the scope and quantities above. `test_retroactive_change` rechecks downstream revisions without rewriting LEG values.
