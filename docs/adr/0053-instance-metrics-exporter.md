# ADR 0053: Collect instance metrics once per deployment

- Status: Accepted
- Date: 2026-12-14
- Amends: [ADR 0051](0051-operational-logs-and-metrics-boundary.md)

## Context

All business gauges in [phase 2a of #724](https://github.com/splattner/openzev/issues/724)
describe shared database or broker state. Each sidecar would repeat the same
queries and worker pings. A policy selecting the backend pods would also
affect application traffic, and their Service can be made public.

## Decision

Run one dedicated backend-image exporter per Helm release with its own
ClusterIP Service. Keep the API, worker and scheduler pods unchanged.
In Compose, start the exporter alongside the web processes on explicit
opt-in. Web availability must survive exporter failure. Keep the listener
separate from every application port, proxy and ingress. Network access grants
read access to all instance gauges, so require a Helm access policy decision.

Use the pinned Prometheus Python client with a private registry. Compute
aggregates in the database on each scrape, emit only fixed labels and reuse
the bounded Celery check. Isolate collection in a reusable worker so the
listener can terminate a stalled driver and accept the next scrape.

## Consequences

Scaling workloads does not multiply scrape load in Kubernetes. The exporter
can miss scrapes during upgrades. Deployments sharing a database should
choose a single target. HTTP and task counters and scheduler activity still
require per-workload data collection in a later phase.

## Alternatives considered

An extra Gunicorn bind consumes API workers and risks serving metrics on
public routes. Middleware instrumentation would also change the request
path. Per-pod sidecars without shared process state would measure only
themselves in addition to the same instance totals.
