# openZEV

[![Release](https://img.shields.io/github/v/release/splattner/openzev?filter=v*&label=release&color=2f7a4d)](https://github.com/splattner/openzev/releases)
[![Build](https://img.shields.io/github/actions/workflow/status/splattner/openzev/container-build.yml?branch=main&label=build)](https://github.com/splattner/openzev/actions/workflows/container-build.yml)
[![Licence](https://img.shields.io/github/license/splattner/openzev?color=2f7a4d)](LICENCE.md)

**Open-source billing software for Swiss ZEV and vZEV energy communities.**

![openZEV: overview, energy balance, billing and tariffs](docs/readme-collage.png)

openZEV calculates each household’s share of local solar energy and grid electricity. I built it to bill my own ZEV and published it under AGPL-3.0.

## Features

- **Community access** — Give managers, viewers and participants access per ZEV. Dated meter assignments account for tenant changes.
- **Meter readings** — Import CSV, Excel and SDAT-CH files. Preview spreadsheet imports and check for gaps and duplicates.
- **Billing** — Split consumption between solar and grid power for each interval. Apply seasonal, time-of-use or dynamic tariffs, or import tariffs from your grid operator.
- **Documents** — Generate PDF/A-3b invoices with Swiss QR-bills, annual statements and participation contracts.
- **Invoice tracking** — Approve invoices, send them by email and record payments. Check delivery history and retry failed sends.
- **Planning** — Estimate savings, payback and return on investment before starting a community.
- **Administration** — Use openZEV in German, French, Italian or English. Review the audit log, back up your instance, transfer a ZEV or connect scripts and AI assistants through API keys and MCP.

## Quick start

### Try the demo

Run these commands with Docker Compose. For Podman, prefix the last command with `COMPOSE_CMD="podman compose"`.

```bash
git clone https://github.com/splattner/openzev.git
cd openzev
scripts/start-demo-environment.sh
```

Open <http://localhost:8080> and sign in with `admin@openzev.local` / `admin1234`.
Select **Set this up later** to continue with just a password in the local demo.
After enrolment, password sign-ins require a second factor.

The launcher creates an authenticator encryption key for new installations.
Existing installations without a key can use passkeys.

> [!WARNING]
> The demo uses `DEBUG=True` and public credentials. Keep it on localhost. Never use real billing data.

### Run in production

Every release includes a ready-made `docker-compose.yml` for the published container images, and a Helm chart is available in [`charts/openzev`](charts/openzev/README.md) for Kubernetes.

Follow the [Getting Started guide](docs/user-guide/01-getting-started.md) to configure HTTPS, email delivery, your initial admin account, backups, and updates.

Production requires PostgreSQL. The production Compose files set `DATABASE_URL`
and require [three password files](docs/user-guide/01-getting-started.md#postgresql-secrets).
For existing volumes, [upgrade the database roles](docs/user-guide/12-troubleshooting.md#upgrade-an-existing-compose-database)
before starting the new stack.

## Documentation

- **User guide:** [openzev.ch/docs](https://www.openzev.ch/docs/), also in [German](https://www.openzev.ch/docs/de/), [French](https://www.openzev.ch/docs/fr/) and [Italian](https://www.openzev.ch/docs/it/) (sources in [`docs/user-guide/`](docs/user-guide/README.md)) — setup, imports, tariffs, billing, and administration.
- **Releases:** [Roadmap](docs/ROADMAP.md) and [release notes](https://github.com/splattner/openzev/releases).
- **API reference:** OpenAPI schema at `/api/schema/` on a running instance ([how to use it](docs/user-guide/16-api-keys.md#finding-endpoints)). The demo and development stacks also serve Swagger UI at `/api/docs/` and ReDoc at `/api/redoc/`.
- **Architecture:** [Specs](docs/specs/README.md) and [architecture decision records (ADRs)](docs/adr/README.md).

## Tech stack

- **Backend:** Django, Django REST Framework, SimpleJWT.
- **Frontend:** React, TypeScript, Vite, TanStack Query, i18next.
- **Background jobs:** Celery worker and Beat with Valkey (Redis-compatible).
- **Database:** PostgreSQL 14+ for production, SQLite for development and tests.
- **Deployment:** Docker Compose or Kubernetes (Helm); GHCR images are signed and include an SBOM.

## Disclaimer

openZEV comes without warranty. You are responsible for checking imports, calculations and invoices before sending them to participants.

I use AI to help write the code, specifications, architecture decisions and user guide. The project lets me learn and experiment while running my own ZEV.

## Contributing & security

- **Contributing:** Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for development setup, CI checks, and the spec-driven process for larger changes.
- **Security:** Please report vulnerabilities privately as described in [SECURITY.md](SECURITY.md).

## Licence

[AGPL-3.0](LICENCE.md)
