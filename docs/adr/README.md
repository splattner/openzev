# Architecture Decision Records (ADR)

This directory captures key architectural decisions for OpenZEV.

## Index

- [0001: Assignment-only validity model](0001-assignment-only-validity.md)
- [0002: Timestamp-level billing allocation model](0002-invoice-allocation-model.md)
- [0003: Role and ZEV-scope enforcement model](0003-role-and-zev-scope-enforcement.md) (superseded by 0027)
- [0004: Asynchronous invoice email delivery with audit logs](0004-async-invoice-email-delivery.md)
- [0005: Metering import with preview-first validation and safe write modes](0005-metering-import-preview-and-safe-write.md)
- [0006: Invoice lifecycle state machine and regeneration locking](0006-invoice-lifecycle-and-locking.md)
- [0007: Timezone policy for storage, queries, and display](0007-timezone-policy.md) (superseded by 0026)
- [0008: Security model and audit logging scope](0008-security-and-audit-logging.md)
- [0009: Remove direct MeteringPoint participant FK](0009-remove-direct-meteringpoint-participant-fk.md)
- [0010: Centralized audit event stream for high-risk operational workflows](0010-centralized-audit-event-stream.md)
- [0011: Asynchronous bulk invoice and PDF generation](0011-async-bulk-invoice-generation.md)
- [0012: Participant address geocoding via public Nominatim, cached not persisted](0012-participant-geocoding-via-nominatim.md)
- [0013: Extract shared local-pool allocation service](0013-shared-allocation-service.md)
- [0014: Print parity via shared tokens and real-PDF previews](0014-print-parity-and-ui-tokens.md)
- [0015: Retire MUI — TanStack Table and full Mantine consolidation](0015-retire-mui-tanstack-table.md)
- [0016: Explicit VAT mode, with an "inclusive" treatment for non-registered ZEVs](0016-vat-mode-inclusive.md)
- [0017: Async export jobs for whole-ZEV annual statements](0017-async-export-jobs.md) (supersedes the unmerged subprocess-pool experiment, recorded in its alternatives)
- [0018: Dynamic tariff prices are stored evidence, in globally shared series](0018-dynamic-tariff-price-series.md)
- [0019: Frozen invoice source provenance and serialized price mutations](0019-frozen-dynamic-price-evidence.md)
- [0020: A user-verified passkey replaces the password, rather than supplementing it](0020-passkeys-replace-the-password.md)
- [0021: MFA secrets are encrypted under a dedicated, rotatable key, not `SECRET_KEY`](0021-mfa-secret-encryption-key.md)
- [0022: Sessions are revoked with a per-account version counter, not a token blacklist](0022-session-revocation-by-version-counter.md)
- [0023: Backup archives preserve primary keys and restore in place, unlike transfer archives](0023-backup-archives-preserve-keys.md)
- [0024: Backup artifacts are encrypted under a dedicated, optional key](0024-backup-encryption-key.md)
- [0025: The MCP server runs inside Django and answers through the REST views](0025-mcp-server-in-process-over-rest.md)
- [0026: Readings are UTC instants; every calendar question is answered in Swiss civil time](0026-swiss-civil-time-for-billing.md) (supersedes 0007)
- [0027: Access is granted per ZEV; the platform role only says "admin or not"](0027-per-zev-access-grants.md) (supersedes 0003)
- [0028: Every person or organisation of a ZEV is a party; issuer, representative and landowner are dated roles](0028-zev-parties-and-dated-roles.md) (amends 0027)
- [0029: Buildings sit between a ZEV and its metering points](0029-buildings-between-zev-and-metering-points.md)
- [0030: Supplementary energy data lives in its own table and never reaches billing](0030-supplementary-energy-data-is-not-billing-input.md)
- [0031: Third-party integration credentials are encrypted under a dedicated, rotatable key](0031-integration-credentials-encrypted-under-a-dedicated-key.md)
- [0032: One visual language for screen and documents](0032-one-visual-language-for-screen-and-documents.md) (amends 0014)
- [0033: The energy data flag defaults to on once the integration key is configured](0033-energy-data-flag-follows-the-integration-key.md)
- [0034: Participant links never sign in an account with independent access](0034-participant-links-never-sign-in-independent-accounts.md)
- [0035: Participant-enrolled credentials cannot carry independent access](0035-fresh-independent-credentials-on-promotion.md) (amends 0034)
- [0036: Explicit participant-link password recovery](0036-explicit-participant-link-password-recovery.md)
- [0037: Issued invoices are corrected by credit note, never deleted](0037-issued-invoices-are-corrected-not-deleted.md) (amends 0006)
- [0038: Order invoice-generation locks with restore and approval](0038-invoice-generation-lock-order.md)
- [0039: Analytics goes through a scoped dataset API, never direct database access](0039-analytics-through-a-scoped-dataset-api.md)
- [0040: Choose containers by task; one detail pane; validate on tariffs, then roll out](0040-overlay-and-disclosure-pattern-rules.md)
- [0041: Serialize billing-input writes and generation with a per-ZEV advisory lock](0041-billing-input-advisory-lock.md)
- [0042: Serialize meter identities and protect historical reading configuration](0042-meter-identity-and-history-write-boundary.md)
- [0043: Aggregate annual-report energy in SQL](0043-annual-report-sql-aggregation.md)
- [0044: Live energy data is ephemeral, measured only, and shows a split only when it is exact](0044-live-energy-data-is-ephemeral-and-measured-only.md)
- [0045: Delivered documents are immutable, held as their own copy, and addressed to the participant](0045-delivered-documents-are-immutable-and-addressed-to-the-participant.md)
- [0046: Price invoices through a database-free function](0046-pure-invoice-pricing.md)
- [0047: Complete browser sign-ins in one module](0047-centralize-browser-sign-in.md)
- [0048: Require PostgreSQL at production startup](0048-require-postgresql-at-production-startup.md)
- [0049: Coordinate participant links and invoice numbering](0049-coordinate-participant-links-and-invoice-numbering.md)
- [0050: Bind a participant export to one membership and its requester](0050-participant-data-export.md)
- [0051: Separate correlated application logs from private aggregate metrics](0051-operational-logs-and-metrics-boundary.md)
- [0052: Emit operational JSON Lines using Elastic Common Schema](0052-ecs-json-lines.md)
- [0053: Collect instance metrics once per deployment](0053-instance-metrics-exporter.md) (amends 0051)
- [0054: Scrape counters where the work runs](0054-workload-metrics.md)

- [0055: Connect to the addresses checked for each outbound request](0055-connect-to-checked-outbound-addresses.md)

## Conventions

- IDs are incremental (`0001`, `0002`, ...).
- Keep one decision per ADR.
- New ADRs should include: context, decision, consequences, and alternatives considered.
- Use [TEMPLATE.md](TEMPLATE.md) when creating a new ADR.
