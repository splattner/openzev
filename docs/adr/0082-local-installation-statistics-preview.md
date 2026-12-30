# ADR 0082: Keep the installation statistics preview local

- Status: Proposed
- Date: 2026-12-29
- Issue: [#1034](https://github.com/splattner/openzev/issues/1034)

## Context

Maintainers want to understand release adoption and installation sizes.
Exact counts and a stable identifier can distinguish small installations
over time. Even a collector that discards IP addresses receives them on
connection. Operators need to see what openZEV can measure before deciding
whether to participate.

## Decision

Provide a [local, read-only preview](../specs/2026-12-installation-statistics.md)
on demand to signed-in platform admins and backend shell operators. Share one
closed payload definition with fixed non-UUID examples, a sanitized image
version and installation totals. Count billing relationships individually.

Keep consent, persistent identity, delivery and collection outside the preview.
The [pilot proposal](../specs/2026-12-installation-reporting-pilot.md) requires
a separate decision before implementation.

## Consequences

Operators can assess exact counts and their disclosure risk. Opening the
preview tells the project nothing about adoption. There is no migration,
change to transfers or backups, or remote cleanup on revert.

## Alternatives considered

- Shared settings would expose totals to more consumers or require another
  permission-dependent response and extra work during sign-in.
- System health runs service probes. The [private exporter](0053-instance-metrics-exporter.md)
  exposes more data and would require inbound connectivity to scrape remotely.
- A durable ID would enter backups before consent. A sample UUID could be
  mistaken for a real reporting identity.
