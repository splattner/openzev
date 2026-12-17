# Feature Spec: Operational logging and the metrics boundary

- Spec ID: SPEC-2026-observability-logging-and-metrics
- Status: In Progress
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-12-12
- Target Release: Phased
- Related Issues: [#724](https://github.com/splattner/openzev/issues/724)
- Related ADRs: 0008, 0010, [0051](../adr/0051-operational-logs-and-metrics-boundary.md), [0052](../adr/0052-ecs-json-lines.md), [0053](../adr/0053-instance-metrics-exporter.md)
- Impacted Areas: backend, async jobs, infra, docs

## 1. Problem and outcome

Operators need to connect an HTTP request, an invoice generation or delivery
event and the task that ran it. Previously the root logger discarded INFO
events. Even when available, free text can include a recipient, a private
address, a token or an exception containing a broker password.

## 2. Scope and access

Phase 1 covers records handled by the configured Python handlers and bundled
nginx access streams. Direct console writes (including development email),
independent handlers and external proxies require separate controls.
Operators manage access and retention. No new role, API, model, response
header or permission is added. The [audit service](2026-05-audit-log-and-operational-traceability.md)
retains its own transactions, visibility and metadata redaction.

## 3. Output

`config.settings.LOGGING` sends application logs to stderr and HTTP access
to stdout. `LOG_LEVEL` accepts DEBUG, INFO (default), WARNING, ERROR or
CRITICAL. `LOG_FORMAT` accepts `plain` (default with `DEBUG=True`) and `json`
(default otherwise). Reject invalid settings without echoing the input.
Both formats emit the same allowed data, one record per line. Plain text
shows time, level, logger, message and key/value pairs with `duration_ms`.

## 4. JSON Lines field contract

Emit [nested ECS objects](https://www.elastic.co/docs/reference/ecs/ecs-guidelines).
Omit unavailable fields and empty objects, except the nginx duration fallback.

| Field | Value |
|---|---|
| `@timestamp`, `ecs.version`, `service.name` | ISO 8601 with offset (UTC in Python), `9.6.0`, `openzev` |
| `log.level`, `log.logger`, `message` | Severity, logger name and reviewed message or diagnostic location |
| `log.origin.function`, `log.origin.file.line` | Function and line of the logging call for fallback diagnostics |
| `event.kind`, `event.action` | `event` and, for reviewed events, the lower-case enum name with hyphens, e.g. `invoice-generated` or `access` |
| `event.outcome` | `success` for `task-succeeded`, `failure` for `task-failed`, omitted for retries and other events |
| `event.duration` | Integer nanoseconds for HTTP and successful task runtime. nginx has millisecond precision and emits null if its time is malformed |
| `http.request.id`, `http.request.method` | Server UUID or client fingerprint, allowlisted method |
| `http.response.status_code`, `http.response.body.bytes` | Integer status when known, response body size for nginx |
| `user.id` | Authenticated account ID as a string |
| `error.type`, `error.code` | Exception class and reviewed reason from `ERROR_CODES` when available. OAuth and tariff requests log `proxy_required` when proxy policy prevents a direct connection. |
| `error.stack_trace` | Innermost six module, function and line locations from `exc_info`, without exception text, chains, paths, locals or source |
| `openzev.view`, `openzev.zev_id` | Resolved Django URL name and explicit community UUID |
| `openzev.task_name`, `openzev.task_id`, `openzev.correlation_id` | Registered name, invocation ID and workflow ID during task execution |
| Other UUIDs under `openzev` | `invoice_id`, `credit_id`, `job_id`, `source_id`, `email_log_id` |
| Non-negative integers under `openzev` | `generated`, `failed`, `omitted`, `pdf_failed`, `size_bytes` |
| Skipped reading counts under `openzev` | `personal_consumption`, `personal_production`, `community_consumption`, `community_production` |
| Booleans under `openzev` | `dry_run` for restores and `completed` for nginx requests |

Only `config.logging.Event` supplies application text and typed extras.
Geocoding warnings set `exception_class` to the exception class itself so
`error.type` remains available without attaching an exception or traceback.
The formatter ignores strings and instances supplied in this field.
Share `audit.constants.SENSITIVE_KEYS` and reject all nested extras.
Recognize Django request and security diagnostics and Celery trace templates.
Never interpolate arguments or copy preformatted text. Exclude names, email,
amounts, document numbers, headers, URLs, storage locations and task payloads.
On formatter or stream failure attempt one fixed `pipeline_error` line on
stderr per handler, without referencing the original record.

## 5. HTTP boundary

Run `AuditRequestContextMiddleware` first. Keep generated UUIDs. Fingerprint
every accepted `X-Request-ID`, including UUIDs, using `sha256-` followed by
the first 32 lowercase hex digits of the SHA-256 of its ASCII bytes. This
unkeyed fingerprint supports correlation and provides no anonymity or
authentication. Leave the original audit ID intact. Bind a `ContextVar`
until response or exception and restore it in `finally`. Use an already
authenticated user only. Never resolve lazy users, load relations, parse
bodies or infer community IDs from requests.

Gunicorn consumes safe fields from the WSGI `openzev.access` key after
middleware cleanup. Otherwise middleware emits the access event directly.
Bypass request atoms, suppress `django.server` and duplicate Django response
messages, and retain exception diagnostics. Log INFO for success and
redirects, WARNING for 4xx, incomplete or unknown responses, ERROR for 5xx.

Bundled nginx always emits ECS JSON Lines. Suppress only completed requests
with a single matching upstream status and headers. Require nginx completion
and, when a body length was declared, a matching byte count. HEAD, 204 and
304 can omit the body. For responses without a declared length, nginx
completion is the only signal. Keep local responses, connection failures,
status changes and detectable truncation even after a 200 header.
Disable server-level native errors because they can expose
request lines and headers. Proxy failure causes such as errno are lost.

## 6. Celery

Apply Django logging via `setup_logging`. Emit fixed `worker_ready` and
`beat_init` messages. On `before_task_publish`, replace or clear
`openzev_request_id`, `openzev_correlation_id` and `openzev_user_id`,
including on retries and child dispatch. Propagate fingerprints unchanged.
Leave broker properties, task arguments and delivery semantics alone.

On `task_prerun`, use the explicit workflow `correlation_id` (dynamic
tariffs), then inherited workflow ID, originating request ID or task ID.
Keep HTTP identity separate. Eager tasks inherit from the caller when
publication is bypassed. Workers start from the message alone.
`task_postrun` restores the prior context on success, failure or retry.

## 7. Private Prometheus exporter (phase 2a)

Run `python manage.py run_metrics_server` in a separate process. Require
`METRICS_ENABLED` (off by default) before binding. Serve only GET on
`METRICS_PATH` (default `/metrics`) over HTTP on `0.0.0.0:METRICS_PORT`
(default 9100). Never register an application route, publish a host port,
proxy the listener, or route ingress to it. Restrict access at the network
boundary. No token, application authentication, audit writes or tenant scope
apply to this listener.

Accept `1`, `true`, `yes` or `on` case-insensitively. Any other value
disables the listener. The explicit command fails before binding when
disabled, when the port is outside 1024–65535 or is 8000 or 8080, or when
the path fails `/[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*` (full match). Ignore
query parameters. Return 404 on other paths and 503 on exposition errors.
Do not log request lines or reflect input in errors. Use the same safe
logging configuration as the application.

Collect one aggregate query per model on each scrape. Construct all status
labels from model choices, include zeroes for absent states and omit unknown
values. Never emit stored text, identifiers, URLs, headers, exception details
or broker names. Collect worker and default queue gauges once per scrape.
Keep HTTP, throttle and task counters and Beat activity for phase 2b.

### 7.1 Metric contract

Use a private `CollectorRegistry`. Linux `process_*` samples describe the
exporter's collection worker. The following gauges span all communities.

| Gauge | Source and semantics |
|---|---|
| `openzev_invoice_emails{status}` | Latest `EmailLog` per invoice by `created_at`, then ID, excluding paid and cancelled invoices. Count `pending`, `sent`, `failed` as in invoice readiness. A successful retry clears the earlier failure |
| `openzev_invoice_pdfs{status}` | `Invoice.pdf_status` counts by `none`, `pending`, `ready`, `failed` |
| `openzev_export_jobs{status}` | `ExportJob.status` counts by `queued`, `running`, `completed`, `failed` |
| `openzev_export_jobs_overdue{status}` | Early warning after more than `EXPORT_RUNNER_TIMEOUT_S` (default 1800 seconds) since `created_at` for queued jobs or `started_at` for running jobs. Recovery uses separate cutoffs of four hours queued or the runner timeout plus 1800 seconds running |
| `openzev_dynamic_tariff_sources{status}` | Enabled `DynamicTariffSource` rows by `last_fetch_status` (`pending`, `ok`, `failed`) |
| `openzev_dynamic_tariff_sources_never_succeeded` | Enabled sources with null `last_success_at` |
| `openzev_dynamic_tariff_oldest_fetch_reference_timestamp_seconds` | Earliest Unix timestamp among enabled sources, using each source's `last_success_at` or its `created_at` before first success. Omit when none are enabled |
| `openzev_imports_last_24h` | `ImportLog` rows created in the past 24 hours |
| `openzev_imports_with_errors_last_24h` | Rows in that window with nonempty `errors` or SDAT `result_status=rejected`, counted once |
| `openzev_import_error_entries_last_24h` | Sum of stored `errors` array lengths in the window. Includes CSV truncation notices. Excludes warnings and separate SDAT issues |
| `openzev_audit_events_last_hour{status}` | `AuditEvent` counts since scrape time minus one hour by `started`, `queued`, `success`, `failed`, `denied` |
| `openzev_celery_workers_responding`, `openzev_celery_queue_depth` | Ping replies and messages waiting across the default Redis/Valkey queue's priority buckets from `config.broker_health.probe_celery` |
| `openzev_metrics_collection_success{collector}` | 1 if collection succeeded, 0 otherwise, separately for `database`, `workers_responding` and `queue_depth` |

Compute source age and the audit failure fraction in PromQL. The fraction
is undefined when there are no successes or failures.

```promql
time() - openzev_dynamic_tariff_oldest_fetch_reference_timestamp_seconds

sum without (status) (openzev_audit_events_last_hour{status="failed"})
/ sum without (status) (openzev_audit_events_last_hour{status=~"success|failed"})
```

Run six uncached SQL aggregates and close connections after each scrape.
A query failure omits the entire database snapshot. Broker values fail
independently. Passive queue inspection creates no task queue. Redis deletes
empty lists, so a confirmed absence of all buckets means zero. A timeout,
denied read or unsupported transport leaves depth unknown. Omit unavailable
samples and return HTTP 200 with the availability gauges.

### 7.2 Deployment and lifetime

Serve serially with a five-second socket timeout. Reuse one spawned collection
process (Python 3.14+). Give collection eight seconds, including worker startup.
On timeout kill the worker, return an empty 503 and start fresh on the next
scrape. Production requires PostgreSQL. Default connect and statement timeouts
to two and three seconds in that process alone. For SQLite in development,
use a two-second lock wait. The shared broker probe limits connection, socket
and ping waits to one second each with retries disabled.

The backend and fullstack images expose only web ports. `docker/start-web.sh`
migrates before starting web processes. With metrics enabled, it also starts
the exporter. The foreground web command controls container lifetime in both
modes. An exporter bind failure or optional worker exit leaves the site up.
The wrapper forwards shutdown and reaps children. Worker, beat and standalone
commands bypass it. The standalone listener closes on SIGTERM or interrupt.

Helm `metrics.enabled` defaults to false. Use one `Recreate` Deployment with
TCP probes and a ClusterIP Service. Apply `metrics.port`, `metrics.portName`
(default `metrics`) and `metrics.path` to the listener and discovery resources. Share database
and broker settings and the worker's `EXPORT_RUNNER_TIMEOUT_S`. Reject
conflicting per-component overrides. Allow independent scheduling, resources
and logging. Require an explicit choice for the ingress NetworkPolicy when
enabling metrics. Support namespace and optional pod selection. ServiceMonitor
discovery defaults off with a 30s interval. See the [chart guide](../../charts/openzev/README.md#private-prometheus-metrics)
and [ADR 0053](../adr/0053-instance-metrics-exporter.md).

## 8. Regression coverage

`config/test_logging.py` covers projection, error handling and process
configuration (7 cases), request context, publication and cleanup (6 cases).
Application cases cover invoice, backup and tariff failures. The production
image smoke check covers both Python images, all three nginx configurations,
secret canaries on both streams, upstream refusal, truncated responses and
a worker retry followed by a child and unrelated task.

`config/test_metrics.py` covers the six-query budget with empty and growing
datasets, allowed labels and values, partial failures, recovery after a stall,
disabled and invalid configurations, absence of application routes and the
private HTTP handler. `scripts/check-helm-render.py` checks
defaults, selectors, overrides, policy and ingress isolation even with a
LoadBalancer backend. `scripts/check-production-images.py` exercises the
disabled listener, both web images, the standalone command, peer scrapes,
the public ports, bind conflicts, child exits and shutdown. It checks fresh,
queued, drained and unreachable Valkey states with a real worker.
