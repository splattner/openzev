# Feature Spec: Operational logging and the metrics boundary

- Spec ID: SPEC-2026-observability-logging-and-metrics
- Status: In Progress
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-12-12
- Target Release: Phased
- Related Issues: [#724](https://github.com/splattner/openzev/issues/724)
- Related ADRs: 0008, 0010, [0051](../adr/0051-operational-logs-and-metrics-boundary.md), [0052](../adr/0052-ecs-json-lines.md)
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
| `error.type`, `error.code` | Exception class and optional reviewed reason from `ERROR_CODES` such as `timeout`, `host_unresolved` or `http_status` |
| `error.stack_trace` | Innermost six module, function and line locations from `exc_info`, without exception text, chains, paths, locals or source |
| `openzev.view`, `openzev.zev_id` | Resolved Django URL name and explicit community UUID |
| `openzev.task_name`, `openzev.task_id`, `openzev.correlation_id` | Registered name, invocation ID and workflow ID during task execution |
| Other UUIDs under `openzev` | `invoice_id`, `credit_id`, `job_id`, `source_id`, `email_log_id` |
| Non-negative integers under `openzev` | `generated`, `failed`, `omitted`, `pdf_failed`, `size_bytes` |
| Skipped reading counts under `openzev` | `personal_consumption`, `personal_production`, `community_consumption`, `community_production` |
| Booleans under `openzev` | `dry_run` for restores and `completed` for nginx requests |

Only `config.logging.Event` supplies application text and typed extras.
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

## 7. Follow-up

[#724](https://github.com/splattner/openzev/issues/724) remains open for an
opt-in aggregate Prometheus exporter on a private listener and its deployment.
Phase 1 adds no metrics dependency, endpoint, port or probes.

## 8. Regression coverage

`config/test_logging.py` covers projection, error handling and process
configuration (7 cases), request context, publication and cleanup (6 cases).
Application cases cover invoice, backup and tariff failures. The production
image smoke check covers both Python images, all three nginx configurations,
secret canaries on both streams, upstream refusal, truncated responses and
a worker retry followed by a child and unrelated task.
