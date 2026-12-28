# Feature Specifications

This directory contains feature and change specifications used for spec-driven development in openZEV.

The process is inspired by GitHub Spec Kit and adapted to this repository.

## When a spec is required

Create or update a spec for changes that are large, risky, or cross-cutting, especially when they affect:

- API behavior or response shape
- Billing or tariff calculation logic
- Invoice workflow states or permissions
- Data model or migrations
- Async jobs, retries, or delivery guarantees
- Security, auditability, or role/ZEV-scope enforcement

You can usually skip a full spec for small bugfixes, copy updates, or isolated UI polish.

Exception: when refactoring or standardizing frontend CRUD / management-page UX,
use `2026-04-frontend-management-page-design.md` as the reference spec even if
the change is mostly presentational. For container choices and
component guidance and usability rules, also consult the accepted reference
`2026-10-ui-patterns-and-component-catalog.md`; it was validated on the tariff
screen first (`2026-10-tariff-split-view.md`, ADR 0040 accepted) and is rolled
out in phases.

## Quality standard

Specs should contain **implementation-grade detail** — enough that a developer could re-implement the described feature from the spec alone, without reading the existing code. This means:

- **Data models:** Field-level tables with types, defaults, constraints, and validation logic
- **API contracts:** Exact endpoint paths, HTTP methods, permission classes, request/response shapes
- **Serializers:** Field lists and read-only designations
- **Frontend:** Page component names, file paths, route paths, TanStack Query keys, mutation flows
- **TypeScript types:** Exact interface definitions matching backend response shapes
- **Test plan:** Test class names, individual test method names, what each test asserts, and test counts

The baseline specs serve as reference for the expected detail level.

## Workflow

1. Copy `TEMPLATE.md` into a new file named `YYYY-MM-short-title.md`
2. Fill in all sections — see the template's HTML comments for guidance
3. Link related ADRs and issues
4. Reference the spec in the pull request
5. Update the spec when implementation decisions change

## Updating baseline specs

Baseline specs describe the current implementation. They must be kept in sync:

- **When to update:** Any PR that changes behavior described in a baseline spec must update that spec in the same PR.
- **What to update:** Change only the affected sections. Don't rewrite unrelated parts.
- **How to validate:** After updating, verify every claim against the actual code (model fields, view logic, serializer shapes, frontend components, test counts). Fix any inaccuracies found.
- **Scope mapping:** Use the table below to identify which baseline spec to update.

| Change area | Baseline spec to update |
|---|---|
| User model, roles, auth, JWT, permissions | `2026-03-community-and-access.md` |
| Participant, MeteringPoint, MeteringPointAssignment models | `2026-03-metering-point-management.md` |
| MeteringData import, SDAT/Excel/CSV parsing, data quality | `2026-03-metering-import-and-quality.md` |
| Tariffs, TariffPeriod, billing engine, invoice generation | `2026-03-tariffs-and-billing-engine.md` |
| Invoice workflow, email sending, PDF rendering, EmailLog | `2026-03-invoice-lifecycle-and-communication.md` |
| AppSettings, VatRate, admin dashboard, PDF template, ZEV config | `2026-03-admin-governance-and-settings.md` |
| Audit events, scoped visibility, redaction | `2026-05-audit-log-and-operational-traceability.md` |
| Whole-ZEV export/import archive | `2026-08-zev-transfer-archive.md` |
| Contract PDF design, shared PDF design base | `2026-08-contract-pdf-redesign.md` |
| UI design system, shared tokens, print parity, PDF previews | `2026-08-ui-redesign-pdf-style.md` |
| Navigation regroup, canonical routes, scope-aware shell, workflow hubs | `2026-03-community-and-access.md` |
| Readiness/attention cockpit, period overview, generation eligibility | `2026-03-invoice-lifecycle-and-communication.md` |

Statuses below mirror each spec's `- Status:` header; when a spec ships, update both.

## Reference specs

Reference specs document cross-cutting implementation patterns that do not map
cleanly to a single product capability baseline but should still guide future
work.

| Change area | Reference spec |
|---|---|
| Frontend CRUD / management-page cleanup, action hierarchy, section-vs-tab decisions, icon usage, responsive CRUD layouts | `2026-04-frontend-management-page-design.md` |
| Which container a task opens in, the detail pane, component reuse, forms, labels, counts and the twelve usability rules (§10.3) | `2026-10-ui-patterns-and-component-catalog.md` (Accepted; implementation and existing-screen audit roll out in phases under ADR 0040; pilot: the tariff split view spec) |
| How accounts are created and how people sign in (invitation, OAuth/OIDC, first credentials) | `2026-10-account-creation-and-sign-in.md` |
| Coded REST API error responses and client-side localization | `2026-12-api-error-codes.md` |

## Conventions

- Keep specs concise and implementation-oriented
- Put exactly one coherent initiative in each spec
- Prefer explicit acceptance criteria over vague goals
- For architecture-level decisions, create or update an ADR in `docs/adr/`

## Baseline specs

These specs describe the current major product capabilities and should be updated when those capabilities are changed:

- `2026-03-community-and-access.md`
- `2026-03-metering-point-management.md`
- `2026-03-metering-import-and-quality.md`
- `2026-03-tariffs-and-billing-engine.md`
- `2026-03-invoice-lifecycle-and-communication.md`
- `2026-03-admin-governance-and-settings.md`
- `2026-05-audit-log-and-operational-traceability.md`
- `2026-08-zev-transfer-archive.md`
- `2026-08-contract-pdf-redesign.md`
- `2026-08-ui-redesign-pdf-style.md`

## Completed feature specs

Shipped capabilities with their own implementation spec. Update the linked spec
when the capability changes; do not treat them as baselines.

| Capability | Spec |
|---|---|
| Automatic SDAT reception | [Reception](2026-12-sdat-reception.md), [transport](2026-12-sdat-transport.md), [source and decision note](2026-12-sdat-reception-sources.md) |
| Shared metering points with allocation weights | `2026-08-shared-metering-points.md` |
| Grid-operator tariff import (VSE/AES) | `2026-09-vse-tariff-import.md` |
| Tariff overview PDF | `2026-09-tariff-overview-pdf.md` |
| Passwordless participant invoice access (QR + magic link) | `2026-09-participant-invoice-access.md` |
| Participant onboarding link | `2026-09-participant-onboarding-link.md` |
| Verified monthly connection demand | [Demand billing](2026-12-demand.md) |
| Dynamic tariffs (price series, remote import) | `2026-09-dynamic-tariffs.md` |
| BFE reference market price and minimum feed-in price | `2026-09-bfe-reference-market-price.md` |
| Time-of-use bands for percentage-of-energy tariffs | `2026-09-percentage-tariff-bands.md` |
| MCP server for AI assistants | `2026-09-mcp-server.md` |
| Annual ZEV report | `2026-09-annual-zev-report.md` |
| Two-factor authentication (TOTP + passkeys) | `2026-09-two-factor-authentication.md` |
| Stored OAuth and link credentials | `2026-12-stored-credentials.md` |
| Backup and restore | `2026-09-backup-and-restore.md` |
| Production hardening (HTTPS, proxy trust, non-root images, Helm guards) | `2026-09-production-hardening.md` |
| Container and release workflow permissions | [2026-12-workflow-permissions.md](2026-12-workflow-permissions.md) |
| Swiss civil time for billing, analytics and import | `2026-09-swiss-civil-time.md` |
| Metering points with generation behind the meter | `2026-09-behind-the-meter-generation.md` |
| Per-ZEV access grants | `2026-10-zev-access-grants.md` |
| Individual login lifetime and revocation | [2026-12-browser-sessions.md](2026-12-browser-sessions.md) |
| Team access and organisation links | [2026-12-access-teams.md](2026-12-access-teams.md) |
| Confirmation of credential operations | [2026-12-sensitive-action-reauthentication.md](2026-12-sensitive-action-reauthentication.md) |
| ZEV parties and dated roles | `2026-10-zev-parties.md` |
| Buildings and sites | `2026-10-buildings-and-sites.md` |
| Supplementary energy data | `2026-10-supplementary-energy-data.md` |
| Privacy retention sweep | `2026-10-privacy-retention-sweep.md` |
| Variable charges | `2026-10-variable-charges.md` |
| Audience-specific invoice labels | `2026-10-audience-specific-invoice-labels.md` |
| Payments, credit notes and corrections | `2026-10-payments-and-credits.md` |
| Bank payments from camt.054 files | [2026-12-bank-reconciliation-camt054.md](2026-12-bank-reconciliation-camt054.md) |
| Feasibility prefill aggregation | `2026-10-feasibility-prefill-aggregation.md` |
| Live energy data and production forecast | `2026-10-live-energy-data.md` |
| Analytics dataset API and analytics tokens | `2026-10-analytics-dataset-api.md` |
| Analysis tab, consumption comparisons and ZEV feed-in | [2026-12-analysis-page.md](2026-12-analysis-page.md) |
| Tokens and keys | `2026-10-tokens-and-keys.md` |
| Tariff split view (detail-pane pilot) | `2026-10-tariff-split-view.md` |
| Phase 9 usability audit, findings by screen and verification limits | [Usability audit](2026-12-usability-audit.md) |
| Fixed producer share for local energy | [2026-12-fixed-share-local.md](2026-12-fixed-share-local.md) |
| Read-only electricity price feed | [2026-12-price-feed.md](2026-12-price-feed.md) |
| Combined tariff progression | `2026-11-tariff-progression.md` |
| Notification center | `2026-11-notification-center.md` |
| Participant document inbox | `2026-11-participant-document-inbox.md` |
| Participant savings estimates | [2026-12-participant-savings.md](2026-12-participant-savings.md) |
| ElCom price comparison before issue | [2026-12-elcom-advisory.md](2026-12-elcom-advisory.md) |
| Participant data ZIP | [2026-12-participant-data-export.md](2026-12-participant-data-export.md) |
| Feasibility participant allocation | `2026-12-feasibility-participant-allocation.md` |
| Feasibility operating break-even | `2026-12-feasibility-operating-break-even.md` |
| Participant retention and anonymisation | `2026-12-participant-retention.md` |
| Physical ZEV grid balance | [2026-12-physical-zev-reconciliation.md](2026-12-physical-zev-reconciliation.md) |
| Operational logging and Prometheus metrics | [2026-09-observability-logging-and-metrics.md](2026-09-observability-logging-and-metrics.md) |
| Local installation statistics preview | [2026-12-installation-statistics.md](2026-12-installation-statistics.md) |

## Approved, not yet implemented

- [Voluntary installation reporting pilot](2026-12-installation-reporting-pilot.md) (Approved) — [#1034](https://github.com/splattner/openzev/issues/1034), consent, collection, deletion and analysis. [ADR 0083](../adr/0083-installation-reporting-pilot.md). Only the wire contract files exist.

## Drafts

- [Supply and demand pricing for local energy](2026-12-supply-demand-local.md) (Draft) — [#1317, step 2](https://github.com/splattner/openzev/issues/1317#issuecomment-7337446227). [Proposed ADR 0061](../adr/0061-supply-demand-local-pricing.md).
- [LEG billing model](2026-06-leg-billing-model.md) (Draft) — [changes since October](2026-06-leg-billing-model.md#what-changed-since-the-october-draft), open decisions and [sources](2026-12-leg-sources.md)
  - Phase 0 · [Supply, representation and tax](2026-12-leg-supply-decision.md) (Draft)
  - Phase 1 · [Monthly quantity pilot](2026-12-leg-settlement-import.md) and [independent extensions](2026-12-leg-settlement-import.md#8-independent-extensions) (Draft)
  - Phase 2 · [Pricing and preview](2026-12-leg-pricing-preview.md) (Draft)
  - Phase 3 · [Invoices and producer settlements](2026-12-leg-invoices-and-settlements.md) (Draft)
  - Phase 4 · [Delivery, recovery and production release](2026-12-leg-delivery-and-recovery.md) (Draft)
- [Participant load shifting](2026-12-load-shifting.md) (In Progress) — internal backend prototype, pending an authorised community pilot
- `2026-11-feed-in-spot-premium.md` (Draft) — statutory 2027 feed-in remuneration: spot price plus Minimalvergütungsprämie per interval, billed from BFE's quarterly CHF market prices and reference market price, with BKW's live feed as a DSO example and a worked example. See [#804](https://github.com/splattner/openzev/issues/804). ADRs 0018, 0019.

## Archived

- `2026-05-audit-log-implementation-tracker.md` — historical notes only; canonical doc is the audit-log baseline above.
