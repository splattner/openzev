# ADR 0048: Require PostgreSQL at production startup

- Status: Accepted
- Date: 2026-12-10
- Related: ADR 0038, ADR 0041, ADR 0042

## Context

The billing and meter-identity protocols rely on PostgreSQL row and advisory
locks. An instance could load production settings with the default SQLite
database and run without those concurrency guarantees.

## Decision

When `DEBUG=False`, require `DATABASE_URL` to select Django's standard
`django.db.backends.postgresql` engine as settings load. This is the backend
shipped and tested by OpenZEV. The dedicated `config.settings_test` module can
use SQLite with either debug value.

## Consequences

The same check applies to web, migrations, workers, and Beat. SQLite remains
available for local development with `DEBUG=True`.

## Alternatives considered

- A deployment system check requires an explicit `check --deploy` invocation.
