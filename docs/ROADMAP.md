# openZEV Roadmap

This document tracks shipped features, active work, planned ideas, and deferred items across all parts of the platform. It is the single strategic view of where openZEV has been and where it is going.

## How to use this

- **Before starting work on a new feature**, check if it already appears here. If it does, read the linked spec or ADR before coding.
- **When a feature lands on `main`**, mark its entry `shipped` and link the spec or PR. See the [release notes](https://github.com/splattner/openzev/releases) for what each release includes.
- **When a new idea surfaces**, add it as `idea` with a short description. Add a spec when you commit to it.
- This file does **not** replace specs or ADRs. It is the high-level index; specs carry implementation-grade detail.

## Status tags

| Tag | Meaning |
|---|---|
| `shipped` | Implemented on `main` |
| `in-progress` | Design or implementation is active on a branch or PR |
| `planned` | Spec or ADR exists and implementation has yet to start |
| `idea` | No spec yet; worth exploring |
| `deferred` | Considered and explicitly postponed |
| `removed` | Was implemented, then superseded/removed; see notes for the replacement |

## Priority (open work only)

| Level | Meaning |
|---|---|
| `high` | Blocking or nearly blocking real users |
| `medium` | Meaningful value, reasonable effort |
| `low` | Nice to have; effort may exceed value |

---

## Themes

- [Invoicing & Billing](#invoicing--billing)
- [Metering & Data Quality](#metering--data-quality)
- [Participants & Community](#participants--community)
- [Audit & Traceability](#audit--traceability)
- [Access & Auth](#access--auth)
- [Admin & Governance](#admin--governance)
- [Participant Self-Service](#participant-self-service)
- [Platform & Ops](#platform--ops)

---

## Invoicing & Billing

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| Invoice lifecycle (draft → approved → sent → paid, with guarded cancellation and full credit-note reversal for paid invoices) | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Per-participant invoice generation for a billing period | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Bulk `generate-all` invoices for an entire ZEV (async via Celery) | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md), [ADR 0011](adr/0011-async-bulk-invoice-generation.md) |
| Batch invoice approval, email sending, and PDF generation | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Invoice PDF generation with Swiss QR-Rechnung, savings chart, and hourly profile | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| DB-stored PDF template with admin editor and revert-to-default | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Invoice bulk export — ZIP download of available stored period PDFs (`POST /invoices/invoices/download-pdfs/`) | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Asynchronous invoice email delivery via Celery (3 retries, `EmailLog`) | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Email retry for failed `EmailLog` entries | `shipped` | — | — |
| Recovery of invoice PDFs, emails and batches after a worker was killed, without resending emails that may have arrived | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md#81a-interrupted-jobs), [ADR 0059](adr/0059-recover-interrupted-invoice-jobs.md) |
| Per-ZEV customizable email subject/body templates with nine variables and defaults in four languages | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Timestamp-level energy allocation billing engine (local vs. grid split) | `shipped` | — | [spec](specs/2026-03-tariffs-and-billing-engine.md) |
| Producer credit allocation (local-consumption credit + feed-in compensation) | `shipped` | — | [spec](specs/2026-03-tariffs-and-billing-engine.md) |
| Eight billing modes (six base + two shared community-fee modes) | `shipped` | — | [spec](specs/2026-03-tariffs-and-billing-engine.md) |
| Per-band invoice lines for multi-band tariffs (`Zev.itemize_tariff_bands`, off by default) | `shipped` | — | [release notes 1.9.0](release-notes/1.9.0.md) |
| Time-band pricing with time-of-day, weekday, and month windows | `shipped` | — | HT/NT plus seasonal bands (#527) and three-or-more bands per tariff (#528) — [spec](specs/2026-03-tariffs-and-billing-engine.md) |
| Tariff split view with category list and tariff detail pane | `shipped` | — | [spec](specs/2026-10-tariff-split-view.md) |
| Time-of-use bands for percentage-of-energy tariffs | `shipped` | — | [spec](specs/2026-09-percentage-tariff-bands.md) |
| Four tariff categories (energy, grid fees, levies, metering) | `shipped` | — | [spec](specs/2026-03-tariffs-and-billing-engine.md) |
| Tariff-only JSON export/import (tariff preset) | `removed` | — | Superseded by whole-ZEV transfer — [spec](specs/2026-08-zev-transfer-archive.md), [guide](user-guide/17-zev-transfer.md) |
| Tariff import from the grid operator's Art. 7b publication (VSE/AES standard, URL fetch, previewed and per-entry selected) | `shipped` | — | [spec](specs/2026-09-vse-tariff-import.md), #507 |
| VAT application with validity-windowed VAT rate table | `shipped` | — | [spec](specs/2026-03-tariffs-and-billing-engine.md) |
| Annual tax overview for producers | `shipped` | — | [guide](user-guide/09-invoice-management.md#reports-annual-report-statements-and-tax-overviews) |
| Annual ZEV report | `shipped` | — | [spec](specs/2026-09-annual-zev-report.md) |
| Producer uplift over the feed-in tariff | `shipped` | — | Reports show the additional revenue from selling production within the community. [release notes 1.25.0](release-notes/1.25.0.md#producers-uplift-over-the-feed-in-tariff) |
| Combined tariff progression (Preisverlauf) across every tariff category of a ZEV | `shipped` | — | [spec](specs/2026-11-tariff-progression.md), #1117 |
| Period overview with strict daily completeness checking | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) |
| Invoice readiness + attention cockpit | `shipped` | — | [spec](specs/2026-03-invoice-lifecycle-and-communication.md) §5.6a |
| Billing readiness details | `in-progress` | `medium` | Show missing readings by metering point, dates with tariff or pricing issues and participants without invoices in manager Overview period details. [spec](specs/2026-03-invoice-lifecycle-and-communication.md#94-manager-overview-and-billing-email-delivery), [guide](user-guide/09-invoice-management.md) |
| Tariff overview PDF | `shipped` | — | [spec](specs/2026-09-tariff-overview-pdf.md), #566 |
| Audience-specific invoice status labels | `shipped` | — | [spec](specs/2026-10-audience-specific-invoice-labels.md) |
| Invoice and credit-note actions based on server workflow rules | `shipped` | — | The UI uses the actions offered for the current user and document. [PR #1336](https://github.com/splattner/openzev/pull/1336) |
| Invoice PDF status tracking (`Generating…` / `Failed`, self-refreshing list) | `shipped` | — | [release notes 1.11.0](release-notes/1.11.0.md) |
| ZEV `vat_mode` (not registered / registered / inclusive) | `shipped` | — | [ADR 0016](adr/0016-vat-mode-inclusive.md) |
| Whole-ZEV transfer archive (export / inspect / import) | `shipped` | — | [spec](specs/2026-08-zev-transfer-archive.md), [guide](user-guide/17-zev-transfer.md) |
| Async annual-statement ZIP export | `shipped` | — | [ADR 0017](adr/0017-async-export-jobs.md) |
| vZEV feasibility / profitability calculator (aggregate or per-participant, energy-flow topology, self-consumption & internal-price sensitivity, payback/ROI/NPV, prefill of a real ZEV's participants, measured self-consumption, and all-in tariffs) | `shipped` | — | [guide](user-guide/13-feasibility-calculator.md) |
| Scheduled invoice auto-generation (cron-triggered, per-ZEV billing interval) | `idea` | `medium` | Would remove the manual "generate all" step each billing period |
| Bank payments from `camt.054` files matched by payment reference | `shipped` | — | Partial, over- and double payments, reversals and a list for manual decisions. [spec](specs/2026-12-bank-reconciliation-camt054.md), [guide](user-guide/09-invoice-management.md#importing-payments-from-the-bank) |
| Fetching bank files automatically (EBICS) and `camt.053` statements | `idea` | `low` | Bank files are uploaded by hand today |
| Payment reference number (QRR / SCOR) on the invoice QR bill | `shipped` | — | QRR for QR-IBANs and optional SCOR for ordinary CH/LI accounts. [Spec](specs/2026-03-invoice-lifecycle-and-communication.md#structured-payment-references-536), #536 |
| Dynamic tariffs — fetched quarter-hourly price series (VSE-compatible v1.0.5/v2.0.0, provider-neutral capability discovery), engine resolution with a hard refusal on gaps, category-agnostic readiness coverage, VSE import and a manual two-step creation wizard, fetched-price history (chart/stats/gaps), and a global admin operations console (refresh/backfill/recheck/edit/clear/delete, guarded and audited) | `shipped` | — | [spec](specs/2026-09-dynamic-tariffs.md), [ADR 0018](adr/0018-dynamic-tariff-price-series.md), [guide](user-guide/07-tariff-configuration.md#dynamic-tariffs), #530, #702, #703 |
| BFE reference market price auto-fetch | `shipped` | — | Quarterly and monthly federal reference prices are available as shared price sources, with an optional guaranteed minimum on the feed-in tariff. [spec](specs/2026-09-bfe-reference-market-price.md), #720 |
| Invoice lines CSV | `shipped` | — | [Period line-item snapshot](specs/2026-03-invoice-lifecycle-and-communication.md#invoice-lines-csv) · [PR #1529](https://github.com/splattner/openzev/pull/1529) |
| Mark invoice as disputed / on-hold state | `idea` | `low` | Would require an extra lifecycle state and guard |
| One-off and variable charges assigned to participants, with grouped invoice lines | `shipped` | — | [spec](specs/2026-10-variable-charges.md) |
| Late meter-data correction review, calculation preview, and invoice regeneration or replacement | `shipped` | — | Paid invoices require a full reversal before replacement. [release notes 1.32.0](release-notes/1.32.0.md) |
| Credit note / corrective invoice generation, payments and refunds | `shipped` | — | [spec](specs/2026-10-payments-and-credits.md), [ADR 0037](adr/0037-issued-invoices-are-corrected-not-deleted.md) |
| Send invoice email from custom SMTP sender per ZEV | `idea` | `low` | Currently uses system-wide SMTP settings |
| Invoice run reject + auto-recalculate workflow | `idea` | `medium` | Would rebuild a whole run after an operator corrects its configuration. Individual invoice review and replacement are available for late meter-data corrections. |
| Vacant unit auto-billing to ZEV responsible | `idea` | `medium` | When no participant assignment exists for a unit in a period, bill the ZEV owner automatically (PVshare parity) |
| 2027 feed-in remuneration with spot price and minimum-remuneration premium | `in-progress` | `high` | Calculation, tariff forms and safeguards are in place. Activation requires the official BFE market-price importer and a reconciled sample settlement. [Issue #804](https://github.com/splattner/openzev/issues/804), [release criteria](specs/2026-11-feed-in-spot-premium.md#53-release-gate) |
| LEG (Lokale Elektrizitätsgemeinschaft) billing model | `planned` | `high` | Start with synthetic data. Verify each route before real approvals (G4) and compare independent deliveries before production (G5). For direct sales, the [internal G1 check](specs/2026-12-leg-supply-decision.md#financial-release-check) replaces October's mandatory external review. Invoicing is opt-in. [spec](specs/2026-06-leg-billing-model.md) |

---

## Metering & Data Quality

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| `MeterReading` model with kWh, direction, resolution, import source, batch UUID | `shipped` | — | [spec](specs/2026-03-metering-import-and-quality.md) |
| CSV / Excel import with two format profiles and configurable column mapping | `shipped` | — | [spec](specs/2026-03-metering-import-and-quality.md) |
| Manual SDAT-CH E66 1p6 and 2p0 import (15-minute active energy, replacement deliveries, and held observations) | `shipped` | — | [spec](specs/2026-03-metering-import-and-quality.md) |
| Preview / dry-run workflow for CSV imports | `shipped` | — | [spec](specs/2026-03-metering-import-and-quality.md) |
| Skip-existing and overwrite write modes | `shipped` | — | — |
| Import protocol with row counts, errors, and reading changes | `shipped` | — | Shows old and new kWh per changed interval and localized SDAT diagnostics. [release notes 1.32.0](release-notes/1.32.0.md) |
| Import log deletion (single and bulk) with linked reading removal | `shipped` | — | Imports that replaced billable or held readings are protected. One protected import blocks the bulk operation. [spec](specs/2026-03-metering-import-and-quality.md) |
| Chart data endpoint (aggregated energy by direction, bucketed day/hour/month) | `shipped` | — | — |
| Data quality status (green/yellow/red gap detection with gap spans) | `shipped` | — | [spec](specs/2026-03-metering-import-and-quality.md) |
| Energy flow Sankey chart (ZEV-level production/consumption overview) | `shipped` | — | — |
| Metering screens rebuilt around problem-finding (whole-ZEV total, raw-data warnings for missing energy, negative values, and duplicate timestamps, severity filters) | `shipped` | — | [release notes 1.12.0](release-notes/1.12.0.md) |
| Data completeness alerts for ZEV managers | `in-progress` | `high` | [Daily gap checks and optional email](specs/2026-11-notification-center.md#61-missing-metering-days) |
| Flag holder-less readings in data-quality status | `shipped` | — | PR #396; unassigned readings surfaced per metering point |
| Automatic SDAT-CH reception over FTPES, SFTP or resumable upload | `shipped` | — | LEG settlement (C40) has no consumer yet. [spec](specs/2026-12-sdat-reception.md) |
| Per-meter daily totals CSV for the selected period | `shipped` | — | Raw Data by Day exports all loaded daily totals for the selected meter and period. The export follows the table's access scope. [PR #1357](https://github.com/splattner/openzev/pull/1357) |
| Per-meter CSV of individual readings | `shipped` | — | Raw Data by Day exports accepted readings at their original resolution with source and condition. [Spec](specs/2026-03-metering-import-and-quality.md#53-raw-data), [#649](https://github.com/splattner/openzev/issues/649) |
| Bulk raw meter-reading export (CSV/Excel) for a period and ZEV | `deferred` | — | A single download across meters remains deferred. [Analytics](user-guide/21-analytics-and-grafana.md) offers scoped, bucketed CSV. |
| Statistical outlier detection on imported readings | `in-progress` | `low` | Raw Data by Day flags unusually high or low totals for each direction of the selected meter. Advisory only. [Spec](specs/2026-03-metering-import-and-quality.md#53-raw-data), [guide](user-guide/06-metering-analysis.md#raw-readings-table) |
| Supplementary energy data (push, Solar Manager pull, and file import) | `shipped` | — | Supports statistics such as self-sufficiency for a PV system behind the meter. Billing uses imported meter readings. [spec](specs/2026-10-supplementary-energy-data.md) |
| Live view, My energy system, and PV production forecast | `shipped` | — | Experimental energy monitoring, off by default. [spec](specs/2026-10-live-energy-data.md), [guide](user-guide/20-energy-data.md) |
| Billing-grade near-real-time metering ingestion (MQTT, push into `MeterReading`) | `deferred` | — | Significant infrastructure change; billing reads only imported readings ([ADR 0030](adr/0030-supplementary-energy-data-is-not-billing-input.md)) |
| Demand tariff (Leistungstarif) support | `in-progress` | `high` | Reconcile the monthly 15-minute connection peak and any minimum with the operator bill. Allocate the verified charge by each participant’s monthly grid kWh. [Spec](specs/2026-12-demand.md), [issue #529](https://github.com/splattner/openzev/issues/529) |

---

## Participants & Community

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| ZEV creation, scoped management, and read-only viewer access | `shipped` | — | [spec](specs/2026-03-community-and-access.md) |
| Admin ZEV creation wizard | `shipped` | — | Sets up the ZEV, owner participation, issuer, and assigned meters in one transaction, using a new or existing account. [spec](specs/2026-03-metering-point-management.md) |
| Self-setup for self-registered ZEV owners | `shipped` | — | — |
| Grid operator (VNB) picked from the official ElCom list instead of typed | `shipped` | — | PR #519 |
| Participant CRUD with validity window | `shipped` | — | [spec](specs/2026-03-metering-point-management.md) |
| Participant invitation (reset password + email with temporary credentials) | `removed` | — | Replaced by the onboarding link (#712) — no path mints a participant password any more |
| Participant account linking / unlinking | `shipped` | — | [spec](specs/2026-03-metering-point-management.md) |
| Participant account setup from email | `shipped` | — | Links a matching existing account or creates an active account with an unusable password. Participants can sign in through an onboarding or invoice magic link. [sign-in spec](specs/2026-10-account-creation-and-sign-in.md) |
| Versioned participant contract PDF (metering points, tariffs, billing interval, notes) | `shipped` | — | Issuing freezes a snapshot. Managers can deliver the PDF to My documents. [spec](specs/2026-08-contract-pdf-redesign.md), [inbox spec](specs/2026-11-participant-document-inbox.md) |
| Participant status indicator | `shipped` | — | — |
| Participant location map (OpenStreetMap building outlines, geocoded from address) | `shipped` | — | [ADR 0012](adr/0012-participant-geocoding-via-nominatim.md); geocoding is opt-in (`FeatureFlag.PARTICIPANT_GEOCODING_ENABLED`, default off), #796 |
| Configurable map tiles and public privacy notice | `in-progress` | `medium` | #796 adds [provider and attribution settings](specs/2026-10-buildings-and-sites.md#77-map-participants-page-adr-0012-amended) and a [localized operator notice](specs/2026-03-admin-governance-and-settings.md#94-adminsystemsettingspage) on invitation and invoice pages and in the footer. |
| Metering point management (consumption, production, bidirectional types) | `shipped` | — | Once readings exist, retire the meter by ending its assignment or deactivating it. [spec](specs/2026-03-metering-point-management.md) |
| Assignment-only validity model (`MeteringPointAssignment` with date range) | `shipped` | — | [ADR 0009](adr/0009-remove-direct-meteringpoint-participant-fk.md) |
| Operator-prepared participant data ZIP | `shipped` | — | One membership including personal readings, billing and documents. [Spec](specs/2026-12-participant-data-export.md), #794 |
| Buildings and sites between a ZEV and its metering points (owner link, geocoded outlines) | `shipped` | — | [spec](specs/2026-10-buildings-and-sites.md), [ADR 0029](adr/0029-buildings-between-zev-and-metering-points.md), #761 |
| Generation behind the meter on bidirectional / production metering points (excluded from local share) | `shipped` | — | [spec](specs/2026-09-behind-the-meter-generation.md) |
| Community-allocated metering points (common-area meter split by `allocation_weight`) | `shipped` | — | [spec](specs/2026-08-shared-metering-points.md), #387 |
| `MeteringPointAssignment` CRUD with overlap/containment validation | `shipped` | — | [spec](specs/2026-03-metering-point-management.md) |
| Bulk participant import from CSV | `shipped` | — | [Create-only CSV preview and confirmation](specs/2026-03-community-and-access.md#821-participant-csv-import) |
| Participant move between ZEVs | `idea` | `low` | Complex; requires data migration of assignments and readings |
| ZEV merge (combine two ZEVs into one) | `idea` | `low` | Rare edge case; needs dedicated spec |
| Participant onboarding through an operator-sent sign-in link | `shipped` | — | The link signs the participant in without an initial password. [spec](specs/2026-09-participant-onboarding-link.md), #712 |
| Participant-requested onboarding link | `idea` | `medium` | A participant would request an onboarding link by entering their email. [spec](specs/2026-09-participant-onboarding-link.md) |
| ZEV parties and dated issuer, representative, and landowner roles | `shipped` | — | Issuers and representatives can manage the ZEV while their roles are active. [spec](specs/2026-10-zev-parties.md), [ADR 0028](adr/0028-zev-parties-and-dated-roles.md), #761 |
| Guided ZEV founding wizard with grid-operator document templates | `idea` | `medium` | Step-by-step process for new ZEV setup including document templates for VNB correspondence; PVshare key differentiator |
| External partner access through per-ZEV invitations | `shipped` | — | Invite an outside account as a manager or viewer. [spec](specs/2026-10-zev-access-grants.md) |
| Dedicated billing-only delegation role | `idea` | `low` | Would grant a partner a narrower remit than the current manager role. |

---

## Audit & Traceability

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| Centralized `AuditEvent` model (append-only, 6 indexes, actor/target/ZEV/status snapshots) | `shipped` | — | [spec](specs/2026-05-audit-log-and-operational-traceability.md), [ADR 0010](adr/0010-centralized-audit-event-stream.md) |
| Request attribution middleware (request ID, IP, user agent) | `shipped` | — | — |
| ZEV resolution from heterogeneous target objects | `shipped` | — | — |
| Payload hardening (string cap 500 chars, list cap 20, reason cap 2000, IBAN masking, secret omission) | `shipped` | — | — |
| Field diff capture (`build_diff` with whitelisted fields) | `shipped` | — | — |
| Workflow coverage: invoice lifecycle, email, account/user, ZEV, participant, metering, tariff, import, templates | `shipped` | — | — |
| Async audit events from Celery tasks (`queued`/`success`/`failed`, linked by `correlation_id`) | `shipped` | — | — |
| Audit read-only API (paginated list + detail, global for admins and scoped for ZEV managers and viewers) | `shipped` | — | — |
| Audit list filters (actor, ZEV, category, action type, target type/id, status, date range, text search) | `shipped` | — | — |
| Frontend audit log (global and community scope, localized paginated event list, filters, and detail pane with diffs) | `shipped` | — | — |
| Audit log export (JSON) for a filtered time range | `in-progress` | `medium` | [Spec](specs/2026-05-audit-log-and-operational-traceability.md#57-filtered-json-export) · All matching pages, up to 5,000 events |
| Participant-scoped audit view (show own actions to participant role) | `deferred` | — | Explicitly deferred to v2 in spec |
| Configurable retention / automated archival job | `idea` | `low` | Retention of the `AuditEvent` rows themselves is not implemented; the IP/user-agent slice is, see the privacy sweep below |
| Privacy retention sweep — audit IP/user agent, invoice email recipients and spent one-time tokens, daily or via `openzev_privacy_sweep` | `shipped` | — | [spec](specs/2026-10-privacy-retention-sweep.md), #795 |
| SIEM / webhook / streaming export of audit events | `deferred` | — | Out of scope for v1 |
| Audit historical backfill (pre-feature changes) | `deferred` | — | Explicitly out of scope |

---

## Access & Auth

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| Navigation regroup (task-based sidebar, Setup/Platform hubs, tab URLs with aliases) | `shipped` | — | [release notes 1.12.0](release-notes/1.12.0.md) |
| JWT authentication (SimpleJWT; email or username login) | `shipped` | — | [spec](specs/2026-03-community-and-access.md) |
| Platform role is `admin` or `user`; managing a ZEV is a per-ZEV grant (manager / viewer) | `shipped` | — | [spec](specs/2026-10-zev-access-grants.md), [ADR 0027](adr/0027-per-zev-access-grants.md), #761 |
| ZEV-scoped permission classes enforced at object level | `shipped` | — | [ADR 0003](adr/0003-role-and-zev-scope-enforcement.md), superseded by [ADR 0027](adr/0027-per-zev-access-grants.md) |
| Self-registration for ZEV owners with email verification | `shipped` | — | [spec](specs/2026-03-community-and-access.md) |
| Email verification (24h token, auto-issues JWT on success) | `shipped` | — | — |
| Forced password change redirect on first login | `shipped` | — | — |
| Password change (authenticated, old-password verification) | `shipped` | — | — |
| Initial password set for admin-created accounts | `shipped` | — | — |
| Admin impersonation (with impersonator identity preserved in token) | `shipped` | — | [spec](specs/2026-03-community-and-access.md) |
| Configurable OAuth/OIDC providers | `shipped` | — | Client secret write-only (PR #432); CSRF enforcement for cookie JWT sessions (PR #446) |
| Feature flag to disable self-registration globally | `shipped` | — | — |
| Admin-only restriction on `/auth/users/` endpoint | `shipped` | — | PR #430 |
| Upload parsing hardening (zip bombs, parse loops, size caps) | `shipped` | — | PR #449; [spec](specs/2026-03-metering-import-and-quality.md) §4.4 |
| Frontend authentication and access guards on protected routes | `shipped` | — | — |
| Two-factor authentication (TOTP and passkeys) | `shipped` | — | [spec](specs/2026-09-two-factor-authentication.md), ADR [0020](adr/0020-passkeys-replace-the-password.md) / [0021](adr/0021-mfa-secret-encryption-key.md); #740 |
| Sign out other sessions and admin session revocation | `shipped` | — | [spec](specs/2026-03-community-and-access.md) |
| List sessions and revoke individual sessions | `idea` | `low` | Current account controls revoke sessions in bulk. |
| Password recovery for eligible active accounts | `shipped` | — | Covers accounts with a password and accounts required to sign in independently, including accepted ZEV invitees setting their first password. [PR #1183](https://github.com/splattner/openzev/pull/1183) |
| Per-user API keys for automated integrations | `shipped` | — | Owner-managed keys with revoke; backend key auth + throttling — [guide](user-guide/16-api-keys.md) |
| Admin console for API key management | `shipped` | — | PR #409 |
| MCP server for AI assistants (read-only, in-process over the REST views) | `shipped` | — | [spec](specs/2026-09-mcp-server.md), [ADR 0025](adr/0025-mcp-server-in-process-over-rest.md) |
| Analytics dataset API and analytics tokens (beta) | `shipped` | — | [spec](specs/2026-10-analytics-dataset-api.md), [ADR 0039](adr/0039-analytics-through-a-scoped-dataset-api.md), #1058. See also the [Analysis tab](specs/2026-12-analysis-page.md) for hourly consumption, period comparisons and ZEV feed-in. |
| Tokens & keys: one page for API keys, analytics tokens and energy data tokens | `shipped` | — | [spec](specs/2026-10-tokens-and-keys.md) |
| External SSO / enterprise IdP (SAML, OIDC beyond current OAuth) | `deferred` | — | Out of scope; requires significant auth infrastructure work |

---

## Admin & Governance

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| Global `AppSettings` singleton (regional formats, platform MFA policy, and analytics privacy threshold) | `shipped` | — | [spec](specs/2026-03-admin-governance-and-settings.md) |
| VAT rate table with validity windows and `active_for_day()` lookup | `shipped` | — | [spec](specs/2026-03-admin-governance-and-settings.md) |
| ZEV billing settings (interval, invoice prefix/counter/language, bank IBAN, VAT number) | `shipped` | — | [spec](specs/2026-03-admin-governance-and-settings.md) |
| Admin revenue dashboard (ZEV/participant/invoice counts, revenue totals, recent invoices) | `shipped` | — | [spec](specs/2026-03-admin-governance-and-settings.md) |
| Feature flag management (admin toggle via API and UI) | `shipped` | — | [spec](specs/2026-03-admin-governance-and-settings.md) |
| User account management by admin (CRUD, safety block on linked participant delete) | `shipped` | — | — |
| Platform template editor for invoice, contract, annual-statement and credit-note PDFs, and email defaults | `shipped` | — | [spec](specs/2026-03-admin-governance-and-settings.md) |
| Community deactivation, admin reactivation, and admin-only permanent purge | `shipped` | — | [spec](specs/2026-03-community-and-access.md) |
| Sample data generator management command | `shipped` | — | — |
| ZEV-level contract notes for contract PDF | `shipped` | — | — |
| System health dashboard (database, Celery workers and queue depth, email, MFA, backups, and energy data) | `shipped` | — | Point-in-time infrastructure snapshot. [admin guide](user-guide/14-admin-console.md#system-health), [spec](specs/2026-03-admin-governance-and-settings.md) |
| Platform-wide scheduled job status and retry history | `idea` | `medium` | Backup schedules and runs already have a dedicated UI. |
| Admin notification for critical errors (email on job failure) | `shipped` | — | [Opt-in operator alerts](specs/2026-09-observability-logging-and-metrics.md#61-critical-job-alerts) |
| Multi-country tax engines (beyond Swiss model) | `deferred` | — | Requires significant billing engine redesign |

---

## Participant Self-Service

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| Participant dashboard (own energy split: local vs. grid, daily timeline, key totals) | `shipped` | — | — |
| Average consumption chart | `shipped` | — | — |
| Own metering point data view and energy charts | `shipped` | — | — |
| Direct participant invoice pages and live invoice endpoints | `removed` | — | `/me/invoices` redirects to My documents. The inbox lists delivered PDFs and shows live payment status and amounts. [release notes 1.31.0](release-notes/1.31.0.md) |
| Passwordless participant invoice access (QR + magic link) | `shipped` | — | [spec](specs/2026-09-participant-invoice-access.md), #589 |
| Profile self-management (name and verified email changes) | `shipped` | — | — |
| Password self-service (initial set + change) | `shipped` | — | — |
| Notification center (in-app bell) | `shipped` | — | [spec](specs/2026-11-notification-center.md), #989 |
| Participant document inbox | `shipped` | — | Download delivered invoices, credits, contracts, annual statements, financial summaries, and other PDFs. Managers can issue, upload, and withdraw documents. [spec](specs/2026-11-participant-document-inbox.md), #862 |
| Participant raw-reading download | `shipped` | — | Participants can [download readings](user-guide/06-metering-analysis.md#raw-readings-table) for their meter assignment periods. Operators can also provide a [membership ZIP](specs/2026-12-participant-data-export.md). |
| Participant invoice dispute / comment channel | `idea` | `low` | Would require a messaging/comment thread model |
| Participant notification preferences (email opt-in/out per event type) | `idea` | `low` | Currently no per-participant notification settings |
| CO₂ savings display in participant dashboard | `idea` | `low` | Show estimated CO₂ avoided from local solar consumption; engagement feature seen in German EaaS platforms |

---

## Platform & Ops

| Feature | Status | Priority | Notes / Spec |
|---|---|---|---|
| Async job processing with Celery + Valkey (email delivery, retries, correlation) | `shipped` | — | [ADR 0004](adr/0004-async-invoice-email-delivery.md) |
| UTC storage and explicit timezone handling | `shipped` | — | [ADR 0007](adr/0007-timezone-policy.md), superseded by ADR 0026 |
| Swiss civil time for billing, analytics and import (UTC instants, Europe/Zurich days and hours, import timezone setting, legacy re-anchoring) | `shipped` | — | [ADR 0026](adr/0026-swiss-civil-time-for-billing.md), [spec](specs/2026-09-swiss-civil-time.md) |
| Docker Compose local development setup (backend, frontend, DB, Valkey, Celery) | `shipped` | — | — |
| Helm chart for Kubernetes deployment | `shipped` | — | — |
| Single-container fullstack Dockerfile with nginx | `shipped` | — | — |
| Automated release pipeline with SBOM attachment | `shipped` | — | — |
| 4-locale i18n (English, German, French, Italian) across all frontend text | `shipped` | — | — |
| Frontend management page design system (documented conventions, shared components) | `shipped` | — | [spec](specs/2026-04-frontend-management-page-design.md) |
| UI redesign + print parity | `shipped` | — | [spec](specs/2026-08-ui-redesign-pdf-style.md), [ADR 0014](adr/0014-print-parity-and-ui-tokens.md) |
| Backend test suite (pytest, per-app test modules) | `shipped` | — | — |
| Integrated backup and restore — scheduled, encrypted, verifiable backups to local/S3 with retention, whole-instance recovery from the command line, per-ZEV rollback with a safety backup | `shipped` | — | [spec](specs/2026-09-backup-and-restore.md), [ADR 0023](adr/0023-backup-archives-preserve-keys.md), [ADR 0024](adr/0024-backup-encryption-key.md), #767. Replaces the `pg_dump`-only guidance, which omits `MEDIA_ROOT`. Not built: real-object-store (S3) smoke test, Helm provisioning of a shared local destination volume |
| Helm chart maturity (resource limits, liveness probes, secrets management) | `shipped` | — | Non-root images, fail-closed secrets, resource bounds, and transport hardening — [spec](specs/2026-09-production-hardening.md). NetworkPolicy remains deployment-specific follow-up |
| Observability — structured application logging and metrics endpoint | `shipped` | — | [#724](https://github.com/splattner/openzev/issues/724) · [Structured logs, instance gauges and workload metrics](specs/2026-09-observability-logging-and-metrics.md) |
| Interactive Playwright browser tests | `shipped` | — | CI runs backend-free regression specs by default. Seeded-stack checks and user-guide screenshots run separately. |
| Broad end-to-end CI coverage against the real stack | `idea` | `medium` | Would exercise integrated frontend and backend workflows. |
| Frontend component-level unit tests | `shipped` | — | `npm run test:unit` (Vitest) covers API helpers, reducers and page-level logic |
| Rate limiting on sensitive API endpoints | `shipped` | — | Auth per IP, imports + transfer-import per user, invoice links per IP/link, API keys budgeted — `DEFAULT_THROTTLE_RATES` in `backend/config/settings.py` |
| Automated security dependency scanning (Dependabot / Snyk) | `shipped` | — | [#1526](https://github.com/splattner/openzev/issues/1526) · Dependabot alerts cover Python and npm dependencies, including indirect ones. Renovate opens fixes for direct dependencies with known vulnerabilities ([OSV](https://osv.dev)). Container images are not scanned |
| Multi-region and independent-instance deployment guidance | `deferred` | — | The [Helm chart](../charts/openzev/README.md) documents shared cache across backend replicas and one Celery Beat scheduler. |
