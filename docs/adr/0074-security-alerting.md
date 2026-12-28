# ADR 0074: Evaluate security alerts outside the application

- Status: Accepted
- Date: 2026-12-28
- Builds on [ADR 0010](0010-centralized-audit-event-stream.md) and [ADR 0053](0053-instance-metrics-exporter.md)

## Context

An hourly total of failed audit events mixes authentication decisions with
business failures. Credential changes often succeed. Operators need to detect
these patterns without giving monitoring systems access to individual events.

## Decision

Add ten-minute counts and hourly password and MFA failure counts to the
private instance exporter's audit query. Keep overlapping windows in separate
gauges so summing a gauge across signals cannot count the same event twice.
Ship optional [Prometheus rules and an operator runbook](../../deploy/prometheus/README.md).
Keep threshold evaluation, routing, deduplication and notification history
in operator-controlled monitoring outside the instance. Keep investigation
details in the scoped audit system and separately protected evidence stores.

## Consequences

Monitoring outages cannot block a request or a worker on alert delivery.
The exporter does more work per scrape within its existing timeouts. Counts
only cover recorded decisions. Long outages need manual review. Operators
must configure and verify monitoring, protected retention and escalation.

## Alternatives considered

- Sending mail from the audit writer would couple transactions to an
  additional delivery path and give bursts of requests control over mail volume.
- Reusing the terminal job failure mailbox would miss successful changes and
  share operational routing with security incidents without explicit opt-in.
- Grouping by user, IP or request would expose identifiable data and allow
  unbounded series growth.

[OWASP ASVS 5.0.0 V16](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x25-V16-Security-Logging-and-Error-Handling.md)
assigns alerting to operational monitoring. The [Logging Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
covers evidence retention and [A09:2025](https://top10.owasp.org/2025/A09_2025-Security_Logging_and_Alerting_Failures/)
calls for response playbooks.
