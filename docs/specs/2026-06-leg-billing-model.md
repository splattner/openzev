# Feature Spec: LEG (Lokale Elektrizitätsgemeinschaft) Billing Model

- Spec ID: SPEC-2026-06-leg-billing-model
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-06-09
- Updated: 2026-12-27
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515) (tracking issue)
- Related ADRs: 0001, 0006 as amended by 0037, 0011, 0013, 0016, 0018–0019, 0023, 0026–0030, 0038, 0041–0042, 0045–0046, 0049, 0056–0058, 0060, [0081](../adr/0081-leg-quantity-pilot-storage-and-approval.md) (proposed).
- Impacted Areas: backend | frontend | async jobs | docs

Start with a [read-only pilot](#pilot-after-implementation) that checks the grid operator's monthly allocations. Billing would follow separately, with each producer selling directly to buyers through a collection agent. [Release decisions](#open-project-decisions) · [Sources and edition hashes](2026-12-leg-sources.md)

## What changed since the October draft

| Decision | Previous draft | Proposed direction and reason |
|---|---|---|
| Seller | The community bought and resold electricity. | Producers sell directly (A). Defer resale (B) pending clarification for basic-supply customers. |
| Debt and documents | Buyers owed the community, which owed producers. | An agent invoices for named producers. Each retains its claim and default risk and receives a collection statement. |
| Money and corrections | Central settlement, no paid-bill corrections in v1. | Allocate receipts, VAT and credits by seller. Correct paid bills and track producer adjustments and recoveries separately. |
| Tax and contract review | External sign-off required. | [27 December decision](https://github.com/splattner/openzev/pull/1536#issuecomment-8120240358) for direct sales. The project checks mixed VAT documents and mandates. External sign-off is optional. |
| Reach | Excluded collective billing, (v)ZEV members and VAT-registered producers. | Support multiple sellers, prices and VAT treatments from launch. Qualify each profile separately. Add linked communities and automation in stages. |

[#515](https://github.com/splattner/openzev/issues/515) tracks the work. The VNB (network operator) supplies quarter-hour shares and a permanent community ID. The issue's `exchange_pool` and registration-number requirements are obsolete.

In SDAT messages the community representative (CEM) receives member series from the metering data responsible (MDR) and aggregates from the data aggregator (DEA). The transmission system operator (ÜNB) supplies the working-day calendar. Plants in the feed-in remuneration system (EVS) and guarantees of origin (HKN) have [separate eligibility rules](2026-12-leg-supply-decision.md#2-legal-and-operational-boundaries).

## Outcome and implementation order

<a id="43-settlement-data-new"></a>

**Settlement data** → [Phase 1 · Receive and reconcile VNB shares](2026-12-leg-settlement-import.md#3-settlement-data)

| Phase and lead | Deliverable and boundary |
|---|---|
| 0 · Product, [supply and tax](2026-12-leg-supply-decision.md) | Verify direct sales and agency terms alongside the pilot. |
| 1 · Metering, [settlement import](2026-12-leg-settlement-import.md) | One upload channel, one VNB, one LEG and one Swiss month. Provision E66 and any E31 separately. Approve kWh manually. |
| 2 · Billing, [pricing and preview](2026-12-leg-pricing-preview.md) | Price the entire community. Reserve periods before generation. |
| 3 · Billing, [invoices and settlements](2026-12-leg-invoices-and-settlements.md) | Consolidated consumer invoices, producer statements, separate collection and payment histories. ADR 0037's historical §4.5.2 maps to [changes and correction](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction). |
| 4 · Operations, [delivery and recovery](2026-12-leg-delivery-and-recovery.md) | Verify billing, handoff and recovery before live issue. Apply locking, access, audit, backup and restore safeguards from first persistence. |

### Ownership and interfaces

- `zev` owns communities, parties, grants, points, assignments and links. `metering` owns [SDAT reception](2026-12-sdat-reception.md), C40 intake, immutable sources and approved months. Keep [ordinary imports](2026-12-leg-settlement-import.md#1-first-implementation-slice) separate.
- Keep VNB allocations out of `MeterReading`, live series and the ZEV pool. Only the linked ZEV uses `allocation` for its own energy before distributing its LEG share.
- `tariffs` supplies prices. `invoices` handles matching, obligations, documents and [payments](2026-10-payments-and-credits.md). `inbox` holds addressed copies. `audit`, Celery, `zev.transfer` and `backups` support history and recovery.
- Bank reconciliation, payment orders and negotiated deductions for operator services are separate projects. No implicit administrator share.

## Open project decisions

Maintainers document these [release decisions](../ROADMAP.md) outside openZEV.

| Milestone | Required evidence |
|---|---|
| G1 · Before financial release of A | Maintainers complete the [internal comparison](2026-12-leg-supply-decision.md#financial-release-check) against ESTV and ElCom guidance, document uncertainties and verify mixed VAT, blocking, notice and [opt-in](2026-12-leg-delivery-and-recovery.md#invoicing-activation). Evidence pending. |
| G2 · Before merging persistent phase 1 handling | Engineering requires acceptance of [ADR 0081](../adr/0081-leg-quantity-pilot-storage-and-approval.md) covering intake, storage, uniqueness, lock order, invalidation, retention and restore. Address ADR 0030 and retain ADR 0013 for ZEV own energy. |
| G2 · Before each extension | Extend the ADR for shared reception, linked communities and financial processing as applicable. Cover cross-community locks, matching, seller claims, credits and recovery. |
| G3 · Before restricted material or live data | Data protection and metering leads verify mandates, routes, sender/recipient access, permitted use, retention, archiving and onward processing. Check publication rights separately. |
| G4 · Before approving any real month | Metering verifies [each route and edition](2026-12-leg-settlement-import.md#monthly-approval-rule) against real data, including schemas, monthly purpose, splits, E31, timing, cutover, holidays, allocation level and precision. Qualify E66 and E31 separately. Publish tested rounding limits. |
| G5 · Before production or participant access to real results | Operations compares two or more independent authorised deliveries from different VNBs or independently verified routes with sender series, applicable aggregates and settlement statements. The paired E66 and E31 of one delivery count once. Document gaps and verify real replacements for **every enabled route and edition**. |

<a id="pilot-after-implementation"></a>

**Pilot after implementation.** Start with synthetic files covering clean, faulty, corrected and rounded months. They cannot satisfy G4 or G5. The pilot permits no document issue, publication or collection.

1. Agree G3 with a partner. Product records the LEG, VNB, responsible manager, metering lead, month, route and target date.
2. Compare an authorised delivery [offline](2026-12-leg-settlement-import.md#offline-check-of-one-delivery) against the VNB roster and totals, without application records. Resolve G4.
3. After G4, import that month in isolation, approve its kWh manually and compare with the VNB.
4. Run pricing and document previews alongside the partner's billing. Explain every difference.
5. Complete G5 with independent and replacement deliveries. Financial release also requires G1, the financial G2 decision and phase 4 acceptance.

**Pilot risk.** Real data may change parsing, monthly evidence, rounding or storage. Version these rules centrally and resolve discrepancies before enabling a profile.

**G3 publication rights.** Check PDF use, schema licences and XML redistribution separately, including [existing test material](2026-12-leg-sources.md#conformance-material). Restrict official examples and customer files to controlled access outside Git. Ship only self-authored examples.

## Shared contracts

### Access and history

Today `zev.models.ZevType` supports `zev|vzev`. Apply `zev.access` per community (ADRs 0027–0028, [0058](../adr/0058-team-access.md)). Admins have platform scope. Managers and viewers derive access directly or through current teams. Active issuers and representatives can manage via party account, linked participation or team. Land ownership alone grants nothing.

Recheck team membership without revoking independent access. Log the actor and applicable `via_teams`. Receiving SDAT or collecting money requires separate authority.

- **R** requires `IsAuthenticated` and `can_view`. **W** requires `IsAuthenticated` and `can_manage`. Recheck actor and disabled state under lock. Resolve parents and nested IDs with `ZevScopedQuerySetMixin` and `BaseZevScopedPermission`. Check scope before counts, filters and creation. `HasZevAccess` alone is insufficient. Managers and viewers can read disabled communities. Preserve protective revocation, including [switch-off](2026-12-leg-delivery-and-recovery.md#invoicing-activation). Mandates and financial safeguards apply to admins too.
- Central reception uses a dedicated route identity. Expose only authorised derivatives. Exclude originals, credentials and cross-tenant metadata from tenant projections, tenant jobs, audit, exports, analytics, MCP and errors.
- Participants see only their permitted quantities and addressed copies (ADR 0045). Preserve inbox history including cancelled bills for linked former members and disabled communities. Exclude live invoices, credits, findings, other members' points and community totals.

Use UUIDs and scoped parents, including a private route for central intake. Convert inclusive Swiss dates (null end open) to half-open UTC intervals (ADR 0026). Transmit exact decimals as strings. Append revisions with predecessor, effective and recorded times, durable actor reference and nullable user FK. Protect referenced evidence. Recheck old and new windows together under [lock](2026-12-leg-delivery-and-recovery.md#lock-order).

API paths are relative to `/api/v1/`. New community lists require `zev_id` and return `{count,next,previous,results}`. GET is read-only.

- Decisions and retriable writes require UUIDs `operation_id` and `expected_revision` (current `revision_id`, null on creation). Identify other replaced objects separately.
- Reauthorise identical retries and return the recorded outcome. Atomically reject stale revisions and ID reuse with changed action or payload (409 `leg_revision_conflict`). Files and cash retain independent identities.
- The server assigns actor, timestamps, computed values, state, `revision_id` and `allowed_actions`.

### Errors and findings

Follow [ADR 0057](../adr/0057-api-error-codes.md) and the [API error contract](2026-12-api-error-codes.md). `ApiErrorSerializer` returns `{code,detail,params?}` with safe English fallback. Preserve field errors, headers, throttling and legacy responses. Check scope, input, revision then live conditions. Return the first conflict with scoped findings. Never auto-retry financial writes.

| Phase | Kind and HTTP status | Code and trigger |
|---|---|---|
| All | Access 403 | `leg_forbidden` for denied actions including non-admin writes to disabled detail objects except protective revocation. Scoped misses return 404. |
| All | Input 400 | `leg_disabled` for otherwise authorised non-admin collection writes to disabled communities except protective revocation. `leg_invalid_request` for invalid range, configuration, operation or unsupported legacy action. |
| All | Conflict 409 | `leg_revision_conflict` for stale revision, fenced job or conflicting operation ID. `leg_action_blocked` for other failed preconditions including ineligible activation, inactive invoicing, unqualified route, unapproved month or blocking finding. |
| 1 | Conflict 409 | `leg_data_hold` for a relevant open intake or data dispute. `leg_point_referenced` for breaking a retained identity. |
| 1 | Job failure | Use [reception codes](2026-12-sdat-reception.md#3-api-and-delivery) for intake, routing, limits and retries. Settlement adds `leg_format_invalid` for invalid product, unit, resolution, period or slot. The offline check uses it for unsafe XML and schema errors and reports `leg_document_conflict` for changed content under one ID. |
| 1 | Blocking finding | `leg_mapping_missing` for an unresolved point, `leg_coverage_gap` for roster, assignment or series gaps, `leg_source_unresolved` for unclear timing, purpose or contradictory versions, `leg_quality_unfit` for temporary or unknown quality, `leg_asset_ineligible` for unresolved or excluded production assets. |
| 1–2 | Blocking finding | `leg_balance_mismatch` for allocation errors beyond the rounding bound. |
| 1 | Information | `leg_substitute` for 56, `leg_rounding_difference` within the bound, `leg_equivalent_source` for a later equivalent delivery. |
| 2–4 | Blocking finding | `leg_terms_missing` for missing or conflicting parties, mandates, HKN coverage, rates, matching, quantity basis or supplier VAT evidence, `leg_price_incomplete` for unavailable, provisional or ambiguous prices, `leg_fee_basis_invalid` for an unallocatable fee. |
| 2 | Conflict 409 | `leg_period_overlap` for colliding reservations, `leg_period_committed` for retiring a binding period. |
| 3 | Blocking finding | `leg_document_pending` for missing producer documentation or payout instructions on a dependent action, `leg_material_change` for changed issued facts awaiting correction. |
| 3 | Conflict 409 | `leg_settlement_conflict` for duplicate, excessive, disputed or wrong-direction cash, deletion of confirmed receipts or an invalid adjustment chain. |
| 4 | Conflict 409 | `leg_dispatch_unresolved` for competing handoff or unresolved delivery. |
| 4 | Input 400 | `leg_archive_invalid` for a corrupt, incomplete or unsupported archive. |

Report findings and job failures in the response body. Failed jobs poll as 200 with safe error, stage and retryability. Reads and reconciliation return `LegFinding {code,kind: 'blocking' | 'informational',params: {check,actions,window?,expected?,actual?}}`. Include next actions. Check block authority before revealing format details. Log permission changes, conflicts and uncertain delivery.

### Client and implementation handoff

Today `config.openapi_contract` selects inbox, notifications and selected tariff operations. Extend the selection, annotate DRF responses and refresh OpenAPI and generated Hey API types (ADR 0056). Expose them through `frontend/src/types/api.ts`. Update its three `zev_type` unions and `VerifyEmailPage` cast. Preserve `approved_at`, `replaces?: InvoiceRef[]`, `replaced_by?: InvoiceRef | null` and distinguish invoice purpose from inbox `DocumentKind`.

Follow the [UI patterns](2026-10-ui-patterns-and-component-catalog.md) and [management reference](2026-04-frontend-management-page-design.md). Key TanStack queries by `['leg',accountId,zevId,scope,resource,filters,revision]`. Discard late responses after scope changes, clear private caches on sign-out and invalidate affected list, detail, readiness, attention and dependent views after writes. Refetch on conflict. Translate codes via `lib/api/errors.ts`, findings, actions and documents in de/fr/it/en. Check permission parity, desktop and 400 px, keyboard, console and PDFs with implementation.

Update baselines at delivery. Phase 1 covers community/access, points, import/quality, audit and transfer. Billing adds tariffs, admin/VAT, invoice lifecycle, payments, inbox, PDF and user guide. Preserve ZEV/vZEV behaviour. Demo with synthetic data only, two sellers, two buyers, a linked boundary, correction, partial payment and uncertain delivery.
