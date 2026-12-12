# ADR 0052: Emit operational JSON Lines using Elastic Common Schema

- Status: Accepted
- Date: 2026-12-13

## Context

The application, Celery workers and HTTP servers share the privacy boundary
in [ADR 0051](0051-operational-logs-and-metrics-boundary.md). Operators need
consistent field names, data types and units across these streams.

## Decision

Use one nested JSON object per line following
[Elastic Common Schema 9.6.0](https://github.com/elastic/ecs/releases/tag/v9.6.0).
Use standard fields where their meanings match and reserve `openzev.*` for
domain data and Celery identifiers. Request IDs identify HTTP requests.
Workflow IDs can span several tasks and do not imply a distributed trace.

Map fields after the existing allowlist and redaction steps. Keep readable
development output, broker metadata and audit storage independent of the
JSON schema. See the [field contract](../specs/2026-09-observability-logging-and-metrics.md).

## Consequences

One query can find a request across web and worker logs.
Keep the schema version and field types in sync across Python and nginx.

## Alternatives considered

- Collector-side mapping would require every deployment to configure its own
  transformations and unit conversions.
- Serializing entire log records with a generic formatter could expose
  unreviewed extras and exception text.
