# Feature Spec: Operational logging and the metrics boundary

- Spec ID: SPEC-2026-observability-logging-and-metrics
- Status: Completed
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-12-12
- Target Release: Phased
- Related Issues: [#724](https://github.com/splattner/openzev/issues/724)
- Related ADRs: 0008, 0010, [0051](../adr/0051-operational-logs-and-metrics-boundary.md), [0052](../adr/0052-ecs-json-lines.md), [0053](../adr/0053-instance-metrics-exporter.md), [0054](../adr/0054-workload-metrics.md)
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
| `error.type`, `error.code` | Exception class and reviewed reason from `ERROR_CODES` when available. OAuth and tariff requests log `proxy_required` when proxy policy prevents a direct connection. `totp-secret-unreadable` and `totp-setup-failed` log `mfa_key_missing`, `mfa_key_invalid` or `mfa_key_mismatch`. `credential-unreadable` logs `credential_key_missing`, `credential_key_invalid` or `credential_unreadable` for provider and link failures. Registration, onboarding, access and magic-link delivery failures can report the exception class without attaching its message or traceback. CSRF rejections log only `csrf_origin`, `csrf_referer`, `csrf_cookie` or `csrf_token` on `request-rejected` (fallback `csrf_failed`). Never log tokens, origins or referrers. |
| `error.stack_trace` | Innermost six module, function and line locations from `exc_info`, without exception text, chains, paths, locals or source |
| `openzev.view`, `openzev.zev_id` | Resolved Django URL name and explicit community UUID |
| `openzev.task_name`, `openzev.task_id`, `openzev.correlation_id` | Registered name, invocation ID and workflow ID during task execution |
| `openzev.document_id` | UUID of the delivered document for a per-recipient email event |
| Other UUIDs under `openzev` | `invoice_id`, `credit_id`, `job_id`, `source_id`, `email_log_id` |
| Non-negative integers under `openzev` | `generated`, `failed`, `omitted`, `pdf_failed`, `size_bytes`, `proxy_hop` |
| Skipped reading counts under `openzev` | `personal_consumption`, `personal_production`, `community_consumption`, `community_production` |
| Booleans under `openzev` | `dry_run` for restores and `completed` for nginx requests |

Only `config.logging.Event` supplies application text and typed extras.
OAuth exchange failures log the stage as `oauth_token_request` (including URL
validation, transport and JSON decoding), `oauth_token_response` (error or
unusable access token) or `oauth_userinfo` (request or profile validation).
For an OAuth `HTTPError`, `http.response.status_code` records the provider's
status (integer 100–599). Proxy refusals keep `proxy_required`.
Other OAuth exchange failures, geocoding warnings and document email
diagnostics set `exception_class` to the exception class itself so
`error.type` remains available without attaching an exception or traceback.
The formatter ignores strings and instances supplied in this field.
Batch events report broker connection errors or the number of skipped
document emails (`omitted`).
Account link failures use the same class-only reporting. Before a job reaches
the worker, `link-queue-failed` identifies the stage with `error.code` set to
`link_throttle`, `link_cache`, `link_prepare` (snapshot or encryption) or `link_publish`.
Share `audit.constants.SENSITIVE_KEYS` and reject all nested extras.
Recognize Django request and security diagnostics and Celery trace templates.
Never interpolate arguments or copy preformatted text. Exclude names, email,
amounts, document numbers, headers, URLs, storage locations and task payloads.
On formatter or stream failure attempt one fixed `pipeline_error` line on
stderr per handler, without referencing the original record.

For operator uploads, `inbox-scan-blocked` records a detection and
`inbox-check-failed` distinguishes `pdf_checker_failed`, `pdf_checker_timeout`,
`pdf_scan_failed`, `pdf_scan_timeout` and `pdf_scan_reply`. Use normal request
context, the ZEV UUID and, when available, the exception class. Omit document
details, parser output, socket paths, scanner replies and exception messages.

## 5. HTTP boundary

With proxy trust enabled, `TrustedProxyMiddleware` logs at most one
`proxy-chain-rejected` warning per middleware instance per 60 seconds.
`openzev.proxy_hop` counts from one at the backend peer. `error.code` is
`proxy_untrusted`, `proxy_chain_short`, `proxy_address_invalid`, or
`proxy_scheme_invalid` (missing or ambiguous scheme with HTTPS redirects
enabled after successful address validation). No IPs or raw headers enter the record.

Run `AuditRequestContextMiddleware` after proxy validation, inside the
[response cache middleware](2026-09-production-hardening.md#http-response-caching)
and before `SecurityMiddleware`. Keep generated UUIDs. Fingerprint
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
For public signup and recovery, publish with only the safe request ID in
context so no account ID follows an authenticated browser into the job.

On `task_prerun`, use the explicit workflow `correlation_id` (dynamic
tariffs), then inherited workflow ID, originating request ID or task ID.
Keep HTTP identity separate. Eager tasks inherit from the caller when
publication is bypassed. Workers start from the message alone.
`task_postrun` restores the prior context on success, failure or retry.

### 6.1 Critical job alerts

Only deployment operators set `JOB_FAILURE_ALERT_EMAIL` on every worker to one
mailbox. Empty disables alerts by default. Workers warn at startup about invalid syntax
without logging the address or blocking jobs.

For these tasks, `task_postrun` observes terminal exceptions and explicitly
marked failures on normal return. Ignore retries and ordinary skips. A surviving
prefork parent also reports child loss and hard timeouts via `task_failure`.

| App | Tasks | Handled failures that also count on normal return |
|---|---|---|
| `backups` | `run_backup_job`, `run_restore_job`, `scheduled_backup`, `run_verify_job`, `sweep_backup_artifacts` | Failed scheduling, negative verification, stalled jobs or verification claims, or failed file deletion during expiry or retention |
| `invoices` | `generate_zev_invoices_task`, `generate_zev_pdfs_task`, `generate_invoice_pdf_task`, `generate_credit_pdf_task`, `send_invoice_email_task` | Unexpected shared or participant calculation errors, isolated PDF failures, unknown email delivery or bookkeeping failure after successful SMTP |
| `inbox` | `send_document_email_task` | Document notification gave up after its final attempt |
| `accounts` | `send_security_notification`, `deliver_account_link` | None |
| `exports` | `run_export_job`, `sweep_export_jobs` | Stalled export or failed deletion of an expired file |
| `notifications` | `check_metering_coverage` | A community that could not be checked |
| `privacy` | `sweep_personal_data` | None |
| `tariffs` | `fetch_dynamic_prices`, `refresh_dynamic_tariff_sources` | None |
| `metering` | `sync_supplementary_source`, `refresh_supplementary_sources` | None |
| `metering` | `poll_sdat_route`, `process_sdat_intake`, `consume_sdat_readings` | Second failed [SDAT pickup](2026-12-sdat-reception.md#capacity-and-recovery) in a row, quarantined or failed receipt, or readings that failed for a reason other than missing authority or size |

Exclude restore and export refusals and invoice input errors involving
allocation, dynamic tariffs, replacement, participants or payment details.
Tariff refreshes stay quiet if every failure protects already billed prices.
Malformed intervals and mixed failures alert.
Alert if shared calculation or all annual statement PDFs fail.
Skip partial ZIPs and exports with no eligible participants.
A job's own unexpected failure takes precedence over incidental recovery.
Otherwise report cleanup failures under the sweep name with the executing task ID,
even if the new job ends in an expected refusal.

For `deliver_account_link`, include SMTP recipient refusals. A relay configuration
error can produce the same refusal as an invalid mailbox. Public submissions can
therefore trigger an opt-in operator alert, subject to the shared 15-minute
suppression below. Keep addresses and transport details out of these alerts.
A missing cached request (including an already consumed duplicate) or expiry
detected by Celery or during processing emits a fixed warning without an alert.
Warn when an extended reservation disappears before delivery. A competing
owner is an ordinary skip. Unreadable ciphertext, including a key mismatch,
is a task failure. Authenticated expiry is checked against the request deadline.
For delivery or post-send failures log the fixed event and only the exception
class to distinguish a transport error from a recording failure.

Use a shared cache across workers. Reserve each task name across all communities
for one minute before publishing. On success extend suppression to 15 minutes
(24 hours for the four tariff and metering source tasks and SDAT pickup). Queued alerts do not
expire with this window. Reserve each task name and log reference for 24 hours
before one mail attempt, including uncertain SMTP outcomes. Eviction resets limits.

Recheck the address, allowed name and opaque log reference at delivery. Use the
configured mail backend and only fixed guidance, task name, reference and UTC
time. Log failures without error text. Delivery failures count as failed alert
attempts and never retry, alert recursively or change the original job.
API and CLI errors and whole-worker outages have no direct coverage. Monitor
workers, cache, broker and mail independently.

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
See §7.3 for local workload metrics.

### 7.1 Metric contract

Use a private `CollectorRegistry`. Linux `process_*` samples describe the
exporter's collection worker. The following gauges span all communities.

| Gauge | Source and semantics |
|---|---|
| `openzev_invoice_emails{status}` | Latest `EmailLog` per invoice by `created_at`, then ID, excluding paid and cancelled invoices. Count `pending`, `sent`, `failed`, `unknown` (may have arrived, needs a decision) as in invoice readiness. A successful retry clears the earlier failure |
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
| `openzev_security_events_last_10m{signal}` | Ten rolling audit counts from the same query, defined in §7.4 |
| `openzev_security_events_last_hour{signal}` | Same predicates over one hour for `login_failure` and `mfa_failure` only |
| `openzev_celery_workers_responding`, `openzev_celery_queue_depth` | Ping replies and messages waiting across the default Redis/Valkey queue's priority buckets from `config.broker_health.probe_celery` |
| `openzev_metrics_collection_success{collector}` | 1 if collection succeeded, 0 otherwise, for `database`, `workers_responding`, `queue_depth` and, on combined web targets, `workload` |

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
checks migrations in production Compose and applies them before starting
web processes elsewhere. With metrics enabled, it also starts
the exporter. An exporter bind failure or exit leaves the site up. The
[required web processes](2026-09-production-hardening.md#process-lifetime) control
container lifetime in both modes.
The wrapper forwards shutdown and reaps children. In production Compose,
web, worker and Beat use the [runtime database role](2026-09-production-hardening.md#compose-database-roles)
and run `migrate --check`. Otherwise both the default `web` command and
direct invocations of the original web scripts run migrations and the
bundled Celery worker and Beat commands skip them. Other command
overrides pass through. The standalone listener closes on SIGTERM or interrupt.

Helm `metrics.enabled` defaults to false. Use one `Recreate` Deployment with
TCP probes and a ClusterIP Service. Apply `metrics.port`, `metrics.portName`
(default `metrics`) and `metrics.path` to the listener and discovery resources. Share database
and broker settings and the worker's `EXPORT_RUNNER_TIMEOUT_S`. Reject
conflicting per-component overrides. Allow independent scheduling, resources
and logging. Require an explicit choice for the ingress NetworkPolicy when
enabling metrics. Support namespace and optional pod selection. ServiceMonitor
discovery defaults off with a 30s interval. See the [chart guide](../../charts/openzev/README.md#private-prometheus-metrics)
and [ADR 0053](../adr/0053-instance-metrics-exporter.md).

### 7.3 Workload metrics (phase 2b)

Each backend, worker and Beat replica has its own counters. No path, query,
header, token prefix, IP, task argument, account, tenant or process ID may
be a label. Only observed combinations are present. A recording exception
emits a safe diagnostic and leaves application behavior unchanged.

| Series | Semantics |
|---|---|
| `openzev_http_request_duration_seconds{method,status,view}` | Time for the inner middleware and view to return a response to `AuditRequestContextMiddleware`, including handled errors and excluding streaming body transfer. Use `_count` for request volume. Boundaries in seconds are 0.01, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30 and +Inf. |
| `openzev_throttle_rejections_total{scope}` | Count each DRF throttle failure for a configured scope before DRF combines decisions. One request can exhaust multiple budgets. `auth_login` also counts [submitted-name delays (429) and private password delays (401)](2026-03-community-and-access.md#password-sign-in-limits). Cache errors and other 429 responses do not increment this counter. |
| `openzev_celery_task_attempts_total{task,outcome}` | From `task_postrun` alone, count one attempt per registered task with outcome `success`, `failure` or `retry`. A retry followed by success counts once in each category. A killed process may miss postrun. |
| `openzev_celery_beat_last_tick_timestamp_seconds` | Unix time after the database scheduler returns from a tick, including an idle tick. Omit until the first completion. Use the most recent writer. This measures scheduler activity, not delivery. |

Use the same HTTP method allowlist as logging with fallback `OTHER`.
Use decimal status 100–599 or `other`. Read Django's resolved view name,
using `unresolved` on an early response, unmatched path or unsafe name.
View and task names must pass the log context's code-name check.

Set `PROMETHEUS_MULTIPROC_DIR` before Python starts. Use the client's mmap
storage with unregistered instruments and a fresh registry per scrape.
Retain exited child counters until the writer restarts. Never share a
directory across replicas. Serialize first writes and reserve 1 MiB for
new series to avoid exhausting the memory-backed filesystem. A writer
holds a lock for its lifetime. Failed setup disables instrumentation
before application startup. A recording error invalidates the marker
and logs once per process. Without an active writer, workload-only
scrapes return 503 and the combined exporter reports `workload` failure.
Both readers use the route checks in §7.2. Workload-only listeners merge
local files directly. Only the instance exporter spawns a collection process.

- In Compose, require both `METRICS_ENABLED` and `METRICS_WORKLOADS_ENABLED`.
  Each writer uses a private directory in shared memory. The web listener
  includes its own workload readings. Worker and Beat listeners read only
  local files. Foreground exits and termination stop the reader.
- In Helm, `metrics.workloads.enabled` requires `metrics.enabled`. Only the
  existing instance exporter queries the database and broker. A sidecar
  per workload reads a bounded memory-backed `emptyDir` without Django setup.
  The headless Service and optional ServiceMonitor discover every pod.
  With the chart policy enabled, require `backendIngressFrom` in a separate
  HTTP policy selecting only backend pods.
  See [ADR 0054](../adr/0054-workload-metrics.md).

### 7.4 Security alerts

The instance exporter adds twelve filtered counts to the hourly audit query.
Use `created_at` in (scrape time minus the window, scrape time] for these
counts. Preserve the existing hourly status totals. Evaluate the predicates
below in SQL. Export only counts and the fixed `signal` keys from
`config.metrics._SECURITY_SIGNALS`. Emit zero for empty classes and omit the
whole database snapshot on collection failure. Thresholds apply across the
installation over ten minutes unless specified.

| Signal | Audit predicate (category `auth` unless stated) | Alert at |
|---|---|---:|
| `login_failure` | Failed `auth.login_failed` | 10 or 30 in one hour |
| `oauth_failure` | Failed or denied `oauth.login_failed` | 10 |
| `mfa_failure` | Failed `auth.mfa.challenge_failed` with nonempty `target_id`, including unavailable TOTP keys | 5 in ten minutes or 8 in one hour |
| `unresolved_challenge` | Failed `auth.mfa.challenge_failed` with empty `target_id`, including rejected passkey assertions without an account | 5 |
| `reauth_failure` | Failed `auth.email_change.failed` with `metadata_json.reason` equal to `bad_password` | 3 |
| `passkey_regression` | Denied `auth.passkey.sign_count_regression` | 1 |
| `account_recovery` | Successful `auth.mfa.reset`, `auth.mfa.recovery_used` or `auth.password.recovered` | 1 |
| `credential_change` | Successful `auth.mfa.enrolled`, `auth.mfa.removed`, `auth.passkey.removed`, `auth.mfa.recovery_regenerated`, `password.change`, `password.reset`, `password.set_initial`, `auth.email_change.confirmed`, `oauth.link`, `oauth.unlink` or either `.create` or `.revoke` on `api_key`, `analytics_token` or `price_feed_token` | 4 |
| `privileged_change` | Successful `user.create` with `metadata_json.role=admin` or `user.update` with `changes_json.role.after=admin`. Also successful `governance` actions for provider or MFA policy changes below | 1 |
| `access_denied` | Status must be `denied`. Include `governance` events, `participant` actions `participant.link_account` and `participant.unlink_account`, `import` actions `import.upload` and `import.preview_csv`, `system` action `mcp.tool.call`, and `auth` events except `oauth.login_failed`, `auth.passkey.sign_count_regression`, `auth.mfa.enrolment_required`, `user.delete` and `auth.email_change.failed` | 5 |

Count `oauth_provider.create`, `oauth_provider.delete` and `oauth_provider.update`
with a nonempty diff or `metadata_json.client_secret_rotated=true`. Count
`app_settings.update` only when `changes_json` contains `mfa_required` or
`mfa_grace_period_days`.

Include denied participant onboarding and successful participant password
resets. Passkey registration emits both
`auth.passkey.registered` and `auth.mfa.enrolled`. Count only the latter.
Do not infer the number of distinct accounts, IPs, requests or changed factors.
Ordinary workflow refusals such as denied invoice transitions are outside these
classes. Review the mapping when authentication, links or credential events change.

The [opt-in rule group](../../deploy/prometheus/security.rules.yml) evaluates
every 30 seconds. Use one exact job per installation, max by job for each
signal, inclusive thresholds and `keep_firing_for: 2m`. For password and MFA
failures combine the two windows with `or` after aggregation to keep one alert
per signal. Passkey regression is critical. Other event alerts are warnings.
If any expected series is absent for two minutes, fire one critical alert
per job. See [ADR 0074](../adr/0074-security-alerting.md) and the
[operator runbook](../../deploy/prometheus/README.md) for routing and recovery.

## 8. Regression coverage

Job alert tests use the local outbox and a prefork worker with isolated Valkey
keys and file-only mail when `TEST_VALKEY_URL` is set.

`config/test_metrics.py::test_security_gauges_classify_only_recent_audit_decisions`
checks the action mapping, time bounds, redaction and six-query budget.
`test_security_gauges_follow_account_audit_writers` checks the login, MFA,
email change and promotion endpoints and the operator recovery command.
The empty and partial-failure tests also check zero, omission and recovery.
The image job checks rule syntax and runs [synthetic promtool tests](../../deploy/prometheus/security.test.yml)
offline for thresholds, both windows, duplicate targets, label projection,
missing data, signal substitution, brief dips and independent recovery.

`config/test_logging.py` covers projection, error handling and process
configuration (7 cases), request context, publication and cleanup (6 cases).
Application cases cover invoice, document email, backup and tariff failures. The production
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

`config/test_workload_metrics.py` verifies merged samples from separate
interpreters, label privacy, eager retries and recording failures. The image
checks exercise real retries, Beat activity, the combined web listener,
a read-only reader across writer restarts, legacy startup, failed cleanup
and storage pressure under worker churn. Helm render checks cover discovery,
policy selectors, long Service names and custom commands.
