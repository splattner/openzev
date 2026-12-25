# Feature Spec: LEG phase 4 — Delivery, recovery and production release

- Spec ID: SPEC-2026-12-leg-delivery-and-recovery
- Status: Draft
- Scope: Major
- Type: Feature
- Owners: Unassigned
- Created: 2026-12-23
- Updated: 2026-12-24
- Target Release: Unscheduled
- Related Issues: [#515](https://github.com/splattner/openzev/issues/515)
- Related ADRs: 0011, 0019, 0023, 0037–0038, 0041–0042, 0045–0046, 0049, 0056–0057
- Impacted Areas: backend | frontend | async jobs | docs

[Overview and sources](2026-06-leg-billing-model.md) · [Shared contracts](2026-06-leg-billing-model.md#shared-contracts) · [Errors and findings](2026-06-leg-billing-model.md#errors-and-findings)

## 1. Automation and consistency

Production issue requires [end-to-end acceptance](#4-production-acceptance). Use the [phase 3 lifecycle](2026-12-leg-invoices-and-settlements.md#3-release-rules) for every document. Start with manual approval and delivery. The [quantity pilot](2026-12-leg-settlement-import.md#7-acceptance) has its own safeguards and needs no financial automation.

### Staged automation

Introduce each mode only after proving its underlying manual actions.

| Community mode | Behaviour for eligible work |
|---|---|
| `manual` (default) | The manager starts each business step. Workers still process accepted jobs safely. |
| `assisted` | Prepare checks, group tasks and suggest the next action. The manager starts each proposed batch. |
| `draft` (opt-in) | Reconcile verified deliveries, approve eligible clean quantities, price and generate drafts. A manager approves financial documents and requests delivery. |
| `automatic` (later, explicit opt-in) | Also approve and dispatch eligible documents under a current, scoped instruction. No bank execution. |

Keep the pilot manual. Enabling automation requires an explicit instruction per community. Upgrades do not enrol communities. Restore requires fresh activation. A manually evidenced month still needs manual approval. Unresolved discrepancies block approval in every mode.

Once automation ships, GET R and POST W `invoices/leg-automation/` read and version mode, scope, responsible manager, schedule, channel and dates (201 on change). Bind jobs to that version and current authority. Opt-out, disablement or lost permission stops queued automatic work. Preserve historical reads, revocation and reconciliation. Resume at the first unfinished eligible action. Material issued changes require [human correction](2026-12-leg-invoices-and-settlements.md#4-changes-and-correction).

Use `invoices/invoices/` GET R `readiness/`, `attention/` and `period-overview/`. Group exceptions by party, period and cause with consequence, owner, next step and `allowed_actions`. Metering handles disputes, billing handles money and documents, operations handles transport and restore. Managers resolve uncertain handoffs from delivery evidence. Recheck actions server-side.

### Lock order

The pilot G2 ADR identifies affected writers and the race tests for phase 1. Extend that analysis for each later step before adopting the corresponding order below. Reuse ADRs 0038, 0041, 0042 and 0049. Apply only relevant steps to transactions touching LEG dependencies. Start with [pilot invalidation](2026-12-leg-settlement-import.md#batch-lifecycle).

| Order | Dependencies and writers |
|---|---|
| 1. Shared inputs | Installation generation (exclusive at restore), VAT schedule for priced work (exclusive for changes), meter identities and participant links. Include imports, revocation and anonymisation. |
| 2. Communities | Parent ZEV locks with required strength at entry, then parties, accounts, participants and existing import logs before `lock_billing_inputs`. Include manager changes, disablement, anonymisation, bank settings and purge. |
| 3. Quantity and price | Points, assignments, mandates, roster, holds, source rows and batches, period reservations, revisions, obligations and overlapping documents. Lock dynamic sources before reading prices (ADR 0019). |
| 4. Settlement and delivery | Payments, credits oldest first, applications, producer chains and dispatch. Include approval, correction, refund, recovery, PDF and inbox publication. Allocate numbers last. |

Include both sides of links, shared fees and old/new windows. Sort communities and rows by ID within each step. Admin, API and workers reuse the same outer transaction. Restart if the affected set grows. Recheck scope, generation, revisions, evidence and balances after waits. Enforce uniqueness independently of request IDs. Commit invalidation and audit with writes. Schedule jobs after commit. Keep rendering and network I/O outside locks.

## 2. Dispatch and recovery

Reuse `EmailLog` and existing email workers for transport. Require a dispatch token on every LEG worker entry, including `send_invoice_email_task`. An invoice ID and address alone cannot authorise sending.

| Proposed `LegDispatch` fields | Constraint |
|---|---|
| Document and revision IDs, digest, addressee, channel | One first handoff per document and addressee across manual and email paths. Keep addresses private. |
| Actor or instruction, operation UUID, plan and installation generations | Revalidate against the original instruction and issued bytes. |
| Revision UUID, state, transition times, private attempt token and expiry, outcome reference | One active attempt. Bound claim and sending leases. Preserve all outcomes. |

| Transition | Rule |
|---|---|
| `queued → claimed` | Reserve atomically, enqueue on commit. A single token wins. Invalidate expired claims before reassignment. Changed inputs stop unstarted work. |
| `claimed → sending` | Immediately before handoff, lock briefly. Recheck lease, authority, recipient, terms, holds, coverage, history and digest. Commit the sending lease, then call the provider with a shorter timeout. |
| `sending → delivered` | On confirmed handoff write original time, sent status where applicable and exact inbox copy atomically. Verified manual handover requires the same checks, reservation and evidence without email. |
| `sending → failed` | Require definitive non-delivery. |
| `sending → uncertain` | Timeout, crash, ambiguous response, expired sending lease or failed local commit after possible success. Sweep expired attempts. Late evidence cannot finalise a fenced claim. |

Accept revocations and edits even after `sending` commits. Flag subsequent changes for comparison. During sending or uncertainty block competing dispatch, replacement and cancellation (`leg_dispatch_unresolved`). No automatic retry.

Reconciliation records evidence without sending. Confirm delivery with original bytes and open any correction. Retry explicitly only after definitive non-delivery and stopping or fencing the previous sender. Intentional redelivery after confirmed success requires a new operation, reason and current eligibility. Preserve the first timestamp and copy.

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

Current `create_invoice_with_reference` uses the issuer's account. Validate the frozen authorised payee, structured address, account and reference for **every** positive consumer balance at approval and handoff. Require one usable slip, QRR for QR-IBAN or SCOR where enabled for eligible ordinary IBAN. Enforce reference uniqueness per creditor account and community. No QR for statements, producer adjustments or fully covered bills.

Label the parties, document and predecessor, period, seller amounts, VAT, fees, credits, rounding and payable or recoverable balance consistently. Identify who handles external supply, surplus, metering and network costs. Keep these outside internal charges. Exclude private references and apartment details.

## 3. Transfer, restore and audit

`zev.transfer.schema.FORMAT_VERSION` is 16. Use the next free version and preserve non-LEG defaults for versions 1–16. Register models and files in `backups.registry` from first persistence. Reject unsupported archives.

- Transfer configurations, withdrawals, scoped derivatives and hashes, roster, holds, approved and superseded batches, price inputs, matches, periods, obligations, documents, corrections, cash allocations, dispatch and unresolved tasks. Preserve historical actors. Exclude secrets, central originals and foreign data. Back up the controlled receiver separately.
- Remap transfer identities and self-links. Backups retain primary keys (ADR 0023). Validate files, references, chains, uniqueness, scope and totals before atomic activation. On `leg_archive_invalid` roll back and clear staging. Preserve subsequent revocations. Require fresh bilateral grants. A scoped restore must not reinstate team delegation from the archive.
- Fence source jobs and public tokens with a fresh generation outside restored state. Keep outbound work disabled until operations verifies a single active installation, mandates and intervening cash and deliveries. Restore possible sends as uncertain. Rebuild unstarted work from current inputs.

Use `audit.services.record_audit_event` with proposed actions `leg.intake`, `leg.monthly_evidence`, `leg.route_revoked`, `leg.boundary_changed`, `leg.hold`, `leg.batch_approved`, `leg.plan_frozen`, `leg.period_retired`, `leg.document_issued`, `leg.correction`, `leg.settlement`, `leg.dispatch`, `leg.reconciliation`, `leg.restore` and `leg.purge`. Record scoped IDs, actor, time, outcome, predecessor and safe cause. Keep private files, raw data, credentials, addresses, bank details and free text out of logs. Extend `zev.purge` to protect dependencies, apply retention, then delete only unshared files after commit. Preserve independent receiver and linked-community history.

## 4. Production acceptance

Before enabling real issue, complete the [pilot](2026-06-leg-billing-model.md#pilot-after-implementation), review G1–G5 evidence per enabled combination and run the synthetic scenario end to end with multiple suppliers. Verify scoped actions, translations, immutable PDFs and addressed copies on desktop and narrow screens.

| Planned module | Expected results |
|---|---|
| `invoices/test_leg_dispatch.py` | `test_revoke_before_handoff` prevents sending. `test_expired_claim` and `test_late_callback` reject stale workers. `test_crash_after_smtp` stays uncertain through restart. `test_manual_collision` permits one first handoff. `test_modes` defaults to manual, requires opt-in and stops automatic approval on manually evidenced months. |
| `invoices/test_leg_delivery_views.py` | `test_positive_qr` validates the account. `test_credit_covered_no_qr` suppresses the slip. `test_cancelled_inbox_copy` preserves original bytes. `test_public_link_denied` prevents access. `test_uncertain_list_scope` hides foreign cases. |
| `invoices/test_leg_concurrency.py` | On PostgreSQL race generation with input changes, approval with retirement, payout with recovery, VAT with pricing and boundary edits with recalculation. Require a consistent outcome or explicit conflict. |
| `zev/test_leg_transfer.py` and `backups/test_leg_restore.py` | `test_legacy_version` preserves version 16. `test_broken_link` rolls back. `test_generation_fence` rejects old jobs. `test_uncertain_restore` blocks repeat delivery. |
