# ADR 0051: Separate correlated application logs from private aggregate metrics

- Status: Accepted, exporter placement amended by [ADR 0053](0053-instance-metrics-exporter.md)
- Date: 2026-12-12

## Context

[ADR 0008](0008-security-and-audit-logging.md) calls for structured diagnostics.
The [audit stream](0010-centralized-audit-event-stream.md) records high-risk
business events, with permissions and tenant scoping. Container logs have
different readers and retention. They can also contain data from dependencies
such as SMTP errors, signed URLs, Celery arguments and HTTP request lines.
Several processes can handle one request and the work it queues.

## Decision

Use Python logging and context variables. Keep generated audit request IDs
and fingerprint client values before forwarding them to logs or the broker.
Allowlist messages, fields and exception locations in both output formats.
Suppress duplicate proxy access rows only for complete, matching responses.

Reserve a **dedicated, opt-in, internal listener** for aggregate Prometheus
metrics. Keep it off application ports and ingress. In a separate phase,
use a dedicated `prometheus_client` exporter process alongside each workload
(a sidecar in Kubernetes). Compute database gauges on scrape and report
broker depth and worker liveness from the backend alone. Worker, scheduler
and HTTP counters will require shared multiprocess state. Exclude user,
participant and community identifiers from all metrics.

## Consequences

No new dependency, database write, endpoint or port is needed for logging.
Application log access remains an operator responsibility. Opaque IDs still
allow correlation across tenants, so logs require controlled access and
retention. Unreviewed messages lose detail. New events need an explicit
choice of safe fields. External proxies need their own log configuration.

## Alternatives considered

- Regex replacement after formatting cannot reliably recognize names, arbitrary
  secrets, exception chains or unlabelled arguments.
- Adopting a separate logging framework would still require a safe boundary for
  Django, Gunicorn and Celery's existing Python loggers.
- An application metrics route or second Gunicorn bind would share the worker
  pool with scrapes and leave worker and beat deployments without a listener.

See [the observability spec](../specs/2026-09-observability-logging-and-metrics.md)
and [#724](https://github.com/splattner/openzev/issues/724).
