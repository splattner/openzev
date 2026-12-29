# Feature Spec: LEG phase 4 — Delivery, recovery and production release

- Spec ID: SPEC-2026-12-leg-delivery-and-recovery
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-28
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0011, 0019, 0023, 0037–0038, 0041–0042, 0045–0046, 0049, 0056–0057
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. Automation and consistency

The [quantity pilot](2026-12-leg-settlement-import.md#7-acceptance) runs manually. Invoicing and automation require separate opt-ins.

### Invoicing activation

**Invoicing is off by default per LEG.** Show the [phase 0 notice](2026-12-leg-supply-decision.md#financial-release-check) in the guide and above the enable action in every supported language. Record only the manager's operational choice.

| Action | Rule |
|---|---|
| Enable | An authorised manager may opt in after [production acceptance](#4-production-acceptance). Require an active LEG, at least one G5-qualified VNB, route and edition configured together, and no restore hold. Start in manual mode. |
| Generate, approve or hand off | Require invoicing on. At each step recheck the activation revision, eligibility and G5 for every source month's VNB, route and edition. Check again immediately before dispatch. |
| Switch off | Always available to authorised managers. Warn that new statements and corrections require reactivation. End automatic instructions and invalidate queued and claimed work. Handle attempts already `sending` under §2. |
| While off | Allow quantities, read-only pricing, history, revocation, pending correction tasks, late receipts and reconciliation. Flag and hold undocumented payouts. Block live drafts, issue and new handoffs for all document types. |
| Community disabled | Switch invoicing off atomically. |
| Upgrade, transfer or restore | Upgrades preserve the choice. Transfer and restore reset invoicing to off (§3). |

These rules cover manual, automatic and [bulk work](2026-12-leg-invoices-and-settlements.md#5-integration-and-acceptance). Failed checks block affected items (409 `leg_action_blocked` for single writes). Re-enabling never revives stale jobs (409 `leg_revision_conflict`). Rebuild eligible work explicitly. Isolated pilot simulations use watermarks without live numbers, addressed copies or payment requests.

Proposed `invoices/leg-invoicing/` follows the [shared contract](2026-06-leg-billing-model.md#access-and-history).

- GET R with `zev_id` → 200 `{zev_id,enabled,revision_id,allowed_actions}`. Initially `enabled=false`, `revision_id=null`.
- POST W with `zev_id,enabled,operation_id,expected_revision` → 201, same shape. Under community lock recheck authority and applicable conditions, record actor and time and invalidate superseded jobs.

### Staged automation

| Community mode | Behaviour for eligible work |
|---|---|
| `manual` (default) | Manager starts each step. Verify manual actions before automation. |
| `assisted` | Group checks and suggest batches for manager approval. |
| `draft` (opt-in) | Reconcile verified deliveries, approve eligible quantities, price and draft if invoicing is enabled. Managers approve documents and request delivery. |
| `automatic` (later, explicit opt-in) | With invoicing enabled, also approve and dispatch eligible documents under a current, scoped instruction. No bank execution. |

Automation cannot enable invoicing. Manual evidence requires manual month approval. Unresolved discrepancies block every mode.

GET R and POST W `invoices/leg-automation/` read and version mode, scope, manager, schedule, channel and dates (201 on change). Bind jobs to that version and current authority. Opt-out, disablement or lost permission stops queued automation. Resume at the first unfinished eligible action. Material changes after issue require [human correction](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction).

GET R `readiness/`, `attention/` and `period-overview/` under `invoices/invoices/` group issues by party, period and cause. Show impact, owner, next step and server-checked `allowed_actions`. Metering owns disputes, billing owns money and documents, operations owns transport and restore. Managers resolve uncertain deliveries from evidence.

### Lock order

[ADR 0081](../adr/0081-leg-quantity-pilot-storage-and-approval.md#5-lock-order) proposes the pilot lock order and invalidates stale approvals by digest. Extend the G2 analysis of writers and race tests before each phase. Starting with [pilot invalidation](2026-12-leg-settlement-import.md#batch-lifecycle), apply the relevant steps in order (ADRs 0038, 0041, 0042, 0049).

| Order | Dependencies and writers |
|---|---|
| 1. Shared inputs | Installation generation (exclusive at restore), VAT schedule for priced work (exclusive for changes), meter identities and participant links. Include imports, revocation and anonymisation. |
| 2. Communities | Parent ZEV locks with required strength at entry, then parties, accounts, participants and existing import logs before `lock_billing_inputs`. Include invoicing decisions, manager changes, disablement, anonymisation, bank settings and purge. |
| 3. Quantity and price | Points, assignments, mandates, roster, holds, source rows and batches, period reservations, revisions, obligations and overlapping documents. Lock dynamic sources before reading prices (ADR 0019). |
| 4. Settlement and delivery | Payments, credits oldest first, applications, producer chains and dispatch. Include approval, correction, refund, recovery, PDF and inbox publication. Allocate numbers last. |

Include linked communities, shared fees and old/new windows. Sort communities and rows by ID per step. Admin, API and workers share transaction boundaries. Restart if scope grows. After waits recheck scope, generation, revisions, evidence and balances. Enforce uniqueness independently of request IDs. Commit invalidation and audit with writes. Enqueue after commit. Render and communicate outside locks.

## 2. Dispatch and recovery

Reuse `EmailLog` and email workers. Require a dispatch token on every LEG entry, including `send_invoice_email_task`.

| Proposed `LegDispatch` fields | Constraint |
|---|---|
| Document and revision IDs, digest, addressee, channel | One first handoff per document and addressee across manual and email paths. Keep addresses private. |
| Actor or instruction, operation UUID, activation revision, plan and installation generations | Revalidate against the original instruction and issued bytes. |
| Revision UUID, state, transition times, private attempt token and expiry, outcome reference | One active attempt. Bound claim and sending leases. Preserve all outcomes. |

| Transition | Rule |
|---|---|
| `queued → claimed` | Reserve atomically, enqueue on commit. A single token wins. Invalidate expired claims before reassignment. Changed inputs stop unstarted work. |
| `queued` or `claimed` → `superseded` | Switch-off or invalidation atomically revokes the token and releases the reservation. No handoff occurred. A fresh eligible request can reserve it. |
| `claimed → sending` | Just before handoff, briefly lock and recheck lease, §1 eligibility, authority, recipient, supplier VAT, terms, holds, coverage, history and digest. Commit the sending lease before calling the provider with a shorter timeout. |
| `sending → delivered` | On confirmation, atomically record original time, applicable sent status and exact inbox copy. Manual handover requires equivalent checks, reservation and evidence. |
| `sending → failed` | Require definitive non-delivery. |
| `sending → uncertain` | Timeout, crash, ambiguous response, expired sending lease or failed local commit after possible success. Sweep expired attempts. Late evidence cannot finalise a fenced claim. |

Accept edits and revocations during dispatch and flag changes for comparison. While sending or uncertain, block competing dispatch, replacement and cancellation (`leg_dispatch_unresolved`). Never retry automatically.

Reconcile without sending. Confirm delivery with original bytes and flag corrections. Retry only after definitive non-delivery and stopping or fencing the previous sender. Intentional redelivery requires a new operation, reason and current eligibility. Preserve first timestamp and copy.

### Routes and documents

| Surface | Required checks |
|---|---|
| `invoices/leg-dispatches/` | GET R list by community, state, document and period, newest first. Open includes queued, claimed, sending and uncertain. Scope before pagination. GET R detail adds history, expiry, proof status and actions. |
| Manager resolution | POST W collection with document ID, kind, digest, handover time, reference and reason → 201 uncertain for unverifiable prior handover. POST W `{id}/reconcile/` with revision, outcome (`delivered` or `not_delivered`), reference and reason → 200 state. Reject stale or incompatible attempts. |
| Invoice dispatch | POST W `send-email/`, `retry-email/{email_log_id}/`, `mark-sent/` and bulk `send-all/`. Include consumer corrections and `deliver/` on LEG statements and adjustments (202 email, 200 manual). Exclude external supplier files. |
| Invoice and credit PDFs | Protect `pdf/`, `generate-pdf/`, `generate-pdfs-all/`, `download-pdfs/`, ZIP, background and template previews. Use R for reading and W for generation. Watermark drafts. Serve issued bytes unchanged with cancellation metadata. |
| Public access | Issue no allocation token. Return ordinary unknown-link responses for `public/invoices/{prefix}/`, PDF and charts. Keep manager `revoke-access/` available while disabled. No reactivation on restore. |
| Inbox and contracts | Restrict `inbox/documents/`, detail and files to addressed copies. Only operator uploads allow withdrawal. Block generic issuance, `contract-pdf/` and `deliver-contract/` for LEG. |
| Reports | Apply [phase 1 exclusions](2026-12-leg-settlement-import.md#1-first-implementation-slice) to `inbox/issue/`, annual, tariff and financial reports, the period invoice-line CSV and analytics. Keep `invoices/invoices/dashboard/` admin-only and separate claims, receipts and legacy revenue. |

Today `create_invoice_with_reference` uses the issuer's account. For positive consumer balances, validate frozen payee, structured address, account and reference at approval and handoff. Require one slip with QRR for QR-IBAN or SCOR for eligible ordinary IBAN where enabled. References are unique per creditor account and community. No QR for statements, producer adjustments or covered bills.

Show parties, document and predecessor, period, supplier amounts, VAT, fees, credits, rounding and balance. Identify parties handling external supply, surplus, metering and network costs separately from internal charges. Omit private references and apartment details.

## 3. Transfer, restore and audit

The pilot excludes LEG communities from transfer. Add them before production. [Archive format](2026-08-zev-transfer-archive.md) `zev.transfer.schema.FORMAT_VERSION` is 19. Use the next free version and preserve non-LEG defaults for 1–19. Register models and files in `backups.registry` from first persistence. Reject unsupported archives.

- Transfer configurations, withdrawals, scoped derivatives and hashes, roster, holds, approved and superseded batches, price inputs, matches, periods, obligations, documents, corrections, cash allocations, dispatch and unresolved tasks. Preserve historical actors. Exclude secrets, central originals and foreign data. Back up the controlled receiver separately.
- Remap transfer identities and self-links. Backups retain primary keys (ADR 0023). Validate files, references, chains, uniqueness, scope and totals before atomic activation. On `leg_archive_invalid` roll back and clear staging. Preserve subsequent revocations. Require fresh bilateral grants. A scoped restore must not reinstate team delegation from the archive.
- Fence source jobs and public tokens with a fresh generation outside restored state. Retain prior choices as history and reset automation to manual. Hold reactivation until operations verifies a single active installation, mandates and intervening cash and deliveries. Restore possible sends as uncertain. Rebuild unstarted work from current inputs.

Use `audit.services.record_audit_event` with proposed actions `leg.invoicing_changed`, `leg.intake`, `leg.monthly_evidence`, `leg.route_revoked`, `leg.boundary_changed`, `leg.hold`, `leg.batch_approved`, `leg.plan_frozen`, `leg.period_retired`, `leg.document_issued`, `leg.correction`, `leg.settlement`, `leg.dispatch`, `leg.reconciliation`, `leg.restore` and `leg.purge`. Record scoped IDs, actor, time, outcome, predecessor and safe cause. Keep private files, raw data, credentials, addresses, bank details and free text out of logs. Extend `zev.purge` to protect dependencies, apply retention, then delete only unshared files after commit. Preserve independent receiver and linked-community history.

## 4. Production acceptance

Before activation, verify [G1–G5](2026-06-leg-billing-model.md#open-project-decisions) for the release and enabled routes. Run the [mixed-seller example](2026-12-leg-supply-decision.md#4-worked-contract-example) end to end. Check the guide and activation notice, scoped actions, translations, immutable PDFs and addressed copies on desktop and narrow screens.

| Planned module | Expected results |
|---|---|
| `invoices/test_leg_activation.py` | `test_default_off` covers creation and upgrades with and without an existing choice. `test_manager_opt_in` denies viewers and cross-community changes. `test_premature_activation` rejects enablement before release or during a restore hold. `test_g4_only_month` blocks generation, approval and handoff on an unqualified route even after opt-in. |
| `invoices/test_leg_activation.py` | `test_disabled_paths` covers manual, bulk and workers. `test_reactivation` supersedes queued and claimed attempts and permits a fresh reservation. `test_community_disabled` requires a new opt-in. `test_disable_during_send` reconciles the original handoff once. `test_late_receipt` records cash and flags undocumented payouts. |
| `invoices/test_leg_dispatch.py` | `test_revoke_before_handoff` prevents sending. `test_expired_claim` and `test_late_callback` reject stale workers. `test_crash_after_smtp` stays uncertain through restart. `test_manual_collision` permits one first handoff. `test_modes` defaults to manual, requires opt-in and stops automatic approval on manually evidenced months. |
| `invoices/test_leg_delivery_views.py` | `test_positive_qr` validates the account. `test_credit_covered_no_qr` suppresses the slip. `test_cancelled_inbox_copy` preserves original bytes. `test_public_link_denied` prevents access. `test_uncertain_list_scope` hides foreign cases. |
| `invoices/test_leg_concurrency.py` | On PostgreSQL race generation with input changes, approval with retirement, payout with recovery, VAT with pricing and boundary edits with recalculation. Require a consistent outcome or explicit conflict. |
| `zev/test_leg_transfer.py` and `backups/test_leg_restore.py` | `test_invoicing_reset` requires fresh opt-in. `test_legacy_version` checks non-LEG defaults through version 19. `test_broken_link` rolls back. `test_generation_fence` rejects old jobs. `test_uncertain_restore` blocks repeat delivery. |
