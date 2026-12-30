# ADR 0079: Separate PostgreSQL roles in production Compose

- Status: Accepted
- Date: 2026-12-27
- Related: [ADR 0048](0048-require-postgresql-at-production-startup.md), [ADR 0023](0023-backup-archives-preserve-keys.md)

## Context

The production Compose stacks gave each network-facing workload the
PostgreSQL image's initial cluster administrator login. The database port
is private, but a workload can reach it. Django migrations require table
ownership. Backups and both restore modes require ordinary data access,
including sequence reconciliation.

## Decision

Scope each file secret to the services needing it. Keep the original
administrator name for existing clusters. A one-shot setup job creates or
checks the roles. A second job owns and migrates the tables and grants
runtime access to managed models after each successful migration.
Gate startup on both jobs. See the [production spec](../specs/2026-09-production-hardening.md#compose-database-roles).

## Consequences

A runtime compromise still grants access to application data across
communities. It does not confer ownership or administrative privileges.
Trust the host, Docker operators, PostgreSQL and the setup image. Protect
the private network and secret directory. Existing operators must
[adopt existing databases](../user-guide/12-troubleshooting.md#upgrade-an-existing-compose-database)
during maintenance. Later [password rotations](../user-guide/12-troubleshooting.md#rotate-postgresql-passwords)
also require stopping writers. If setup fails or is interrupted, a restart
policy cannot recover workloads that never started. Keep them offline until
an operator corrects the cause and reruns `docker compose up -d`.
The externally provisioned Helm database and development stack are unchanged.

## Alternatives considered

- Switching roles inside the web process leaves a privileged credential
  available to the running workload.
- PostgreSQL initialization scripts alone skip existing volumes.
- Default table privileges would also grant writes to migration history
  and tables outside Django's managed models.
