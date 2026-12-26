# ADR 0054: Scrape counters where the work runs

- Status: Accepted
- Date: 2026-12-17
- Builds on [ADR 0053](0053-instance-metrics-exporter.md)

## Context

HTTP requests, rate-limit decisions, task attempts and scheduler ticks
happen inside individual processes. One scrape of a load-balanced application
would alternate between unrelated counters. Repeating the instance queries
in every pod would multiply database and broker load.

## Decision

Keep the [instance exporter](0053-instance-metrics-exporter.md) and add an
opt-in for workload instrumentation. Use the Prometheus client's
multiprocess files within each backend, worker or Beat replica. Start fresh
when the workload starts and retain exited child counters until that restart.
Scrape each replica separately and calculate rates before summing them.

In Kubernetes, a sidecar reads a memory-backed volume mounted read-only.
It needs no application secrets. A headless Service gives Prometheus one
target per pod. Selecting backend pods with a NetworkPolicy also isolates
their HTTP port, so require explicit application peers when generating it.

In Compose, the web listener also reads local counters. Workers and Beat
get a workload-only listener in their containers. The foreground
service controls the lifetime of each container.

## Consequences

The request and task paths need no network calls for instrumentation.
Retaining files costs memory proportional to worker churn and observed
label combinations. Deleting exited workers' counters during a scrape
would make totals fall. Instead, reserve space before creating series and
stop publishing the replica's readings when storage runs low. A writer
lifetime lock prevents a surviving reader from serving stale counters.
Restarting the workload resets counters. Scraper access remains
a private network privilege. A Kubernetes reader that cannot start can
keep its pod unready.

## Alternatives considered

Updating a shared database or broker on every event would add latency and
make diagnostics depend on the services being observed. A shared volume
across replicas would complicate restarts and mix unrelated process IDs.
