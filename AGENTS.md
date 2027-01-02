# AGENTS.md

## Purpose

This file gives coding agents the minimum project-specific context needed to work safely and efficiently in this repository.

## Repository Layout

- `backend/` — Django + Django REST Framework backend
- `frontend/` — React + TypeScript + Vite frontend
- `docker-compose.dev.yml` — the development stack (backend with live reload, Vite dev server with HMR, Celery worker + beat, Postgres, Valkey); this is the one used day to day
- `docker-compose.yml` — production-like local stack (built frontend behind nginx)
- `deploy/docker-compose.yml` — the production stack from the published fullstack image; attached to every release (release-please bumps its default image tag, so don't edit that tag by hand)
- `docs/specs/`, `docs/adr/` — feature specs and architecture decisions
- `docs/user-guide/` — end-user documentation, also published at https://www.openzev.ch/docs/ (MkDocs Material, `mkdocs.yml`), in German at https://www.openzev.ch/docs/de/, in French at https://www.openzev.ch/docs/fr/ and in Italian at https://www.openzev.ch/docs/it/; preview with `pip install -r scripts/site/requirements-docs.txt && mkdocs serve` (add `-f mkdocs.de.yml`, `-f mkdocs.fr.yml` or `-f mkdocs.it.yml` for translations), and `mkdocs build --strict` must pass for all four editions (CI checks it)
- `docs/release-notes/` — hand-written release notes for minor/major releases
- `docs/site/` — the public landing page (German at the root, plus `fr/`, `it/`, `en/`), **generated**: edit `scripts/site/template.html` and `scripts/site/lang/*.json`, run `python scripts/site/build.py`, and commit the output (the publish workflow checks it is current)

## Key Stack

- Backend: Django, DRF, pytest
- Frontend: React, TypeScript, TanStack Query, Vite
- Async jobs: Celery + Valkey
- DB: PostgreSQL
- Use the Node version pinned in `.node-version` for frontend commands and tests; verify with `node --version` before running them

## Local Development Commands

### Full stack (dev)

The container runtime may be Docker or Podman — check which is available (`command -v docker podman`) and use `docker compose` or `podman compose` accordingly. Before starting anything, check whether the stack is already running (`docker ps` / `podman ps`); it often is.

- Start: `docker compose -f docker-compose.dev.yml up -d --build` (or `podman compose ...`)
- Frontend (Vite, HMR): http://localhost:5173 — source is bind-mounted, so edits apply without a restart
- Backend API: http://localhost:8001/api/v1
- Seed demo data: `docker compose -f docker-compose.dev.yml exec backend python manage.py seed_demo` — demo admin is `admin@openzev.local` / `admin1234`

### Backend

From `backend/`:

- Activate venv: `source ../.venv/bin/activate`
- Install dev dependencies: `python -m pip install -r requirements-dev.txt`
- Lint: `ruff check .`
- Run tests: `python -m pytest -q` (parallel; `-n 0` = serial, `-m "not slow"` = skip slow PDF tests; counts: `pytest -v | tail -2`, pipe masks exit code)
- Run invoice tests only: `python -m pytest invoices -q`
- Run tests on PostgreSQL, as CI does on pull requests (SQLite and Node 24 run in `nightly.yml`): prefix with `DATABASE_URL=postgres://openzev:openzev@127.0.0.1:5432/openzev` (the dev stack's database; the runner creates its own `test_*` databases)

### Frontend

From `frontend/`:

- Lint: `npm run lint` and `npm run lint:style`
- Color-literal sweep: `node ../scripts/check-frontend-hex.mjs` — raw hex/rgb()/rgba() is rejected outside the design tokens; an alpha shadow/scrim needs its file added to `scripts/hex-migration-allowlist.json` with an `@alpha` suffix
- Unit tests: `npm run test:unit`
- Build: `npm run build`
- For [guide screenshots](CONTRIBUTING.md#user-guide-screenshots), use `npm run screenshots -- --grep '<pattern>'`. Against the dev stack set `SCREENSHOT_BASE_URL=http://localhost:5173 SCREENSHOT_API_URL=http://localhost:8001/api/v1`. Guide captures use `de-CH`. One-off `npm run shot` captures default to English (`SHOT_LANG`).

## Working Agreements

- Prefer small, targeted changes.
- Preserve existing style and naming.
- Write the product name as **openZEV** everywhere, also at the start of a sentence. Identifiers and paths stay `openzev`.
- Do not reformat unrelated code.
- Update TypeScript types when backend response shapes change.
- When changing API behavior, update backend tests and frontend consumers together.
- For invoice workflow changes, verify both backend permissions/workflow rules and frontend action visibility.

## Spec-Driven Development

For larger or risky changes, consult or create specs and ADRs:

- **Specs** (`docs/specs/`) document feature changes and should be created for:
  - API behavior or response shape changes
  - Billing or tariff calculation logic changes
  - Invoice workflow state changes
  - Data model or migration changes
  - Async job, retry, or delivery guarantees
  - Security, auditability, or role/ZEV-scope changes

- **ADRs** (`docs/adr/`) document architecture decisions and should be created for:
  - High-impact decisions affecting multiple systems
  - Important decisions future maintainers should understand
  - Decisions worth revisiting during refactors

- **Baseline specs** describe the current implementation at field-level detail (models, API endpoints, serializers, frontend components, TypeScript types, test counts). They should be updated when those features change:
  - `2026-03-community-and-access.md` — users, roles, auth, JWT, permissions, ZEV scoping, navigation regroup, canonical routes + aliases, scope-aware shell, hubs and admin consolidation
  - `2026-03-metering-point-management.md` — participants, metering points, assignments
  - `2026-03-metering-import-and-quality.md` — SDAT/Excel/CSV import, data quality
  - `2026-03-tariffs-and-billing-engine.md` — tariffs, billing modes, invoice generation
  - `2026-03-invoice-lifecycle-and-communication.md` — invoice workflow, email, PDF rendering, readiness/attention cockpit, period overview, generation eligibility
  - `2026-03-admin-governance-and-settings.md` — AppSettings, VAT, admin dashboard, ZEV config
  - `2026-05-audit-log-and-operational-traceability.md` — audit event stream, scoped visibility, redaction
  - `2026-08-zev-transfer-archive.md` — whole-ZEV export/import archive
  - `2026-08-contract-pdf-redesign.md` — contract PDF design, context, shared PDF design base
  - `2026-08-ui-redesign-pdf-style.md` — UI design system, print parity, shared tokens, PDF previews

- **Reference specs** document reusable cross-cutting patterns that should guide future work even when no baseline feature spec changes directly:
  - `2026-04-frontend-management-page-design.md` — reference spec for frontend CRUD / management-page cleanup, action hierarchy, page grouping, icons, i18n discipline, and responsive layouts
  - `2026-10-account-creation-and-sign-in.md` — how accounts are created and how people sign in (invitation, OAuth/OIDC, first credentials)
  - `2026-12-api-error-codes.md` — coded REST errors, retry delays and client translations
  - `2026-10-ui-patterns-and-component-catalog.md` — accepted reference for which container to use (dialog, detail pane, page, disclosure), the component catalogue, form/action/label standards, the twelve usability rules (§10.3) and the rollout phases; consult before adding or changing UI (ADR 0040; acceptance does not imply full rollout; baseline specs still describe shipped behaviour until each phase lands). Its pilot, `2026-10-tariff-split-view.md`, and `2026-10-audience-specific-invoice-labels.md` have shipped

- **Completed feature specs** describe shipped capabilities with their own implementation spec. See [docs/specs/README.md](docs/specs/README.md) for the current list. Update the linked spec when the capability changes; they are not baselines.

- When you create or modify a spec, link it in your PR using `.github/PULL_REQUEST_TEMPLATE.md`.

### Spec maintenance rules

When making code changes, follow these rules to keep specs accurate:

1. **Before coding:** Read the relevant baseline spec(s) to understand documented behavior.
  For frontend CRUD / management-page cleanup work, also read `2026-04-frontend-management-page-design.md` before making layout or interaction changes.
2. **After coding:** If your change modifies behavior described in a baseline spec, update the affected sections of that spec in the same commit/PR.
3. **What to update:** Only the sections that changed — don't rewrite unrelated parts. Common updates include: adding/removing model fields, changing API endpoints or permissions, adding tests, modifying frontend components.
4. **Validation:** After updating a spec, verify every claim in the changed sections against the actual code. Check field names, types, defaults, permission classes, endpoint paths, serializer fields, test method names, and test counts. The [spec-validate skill](.claude/skills/spec-validate/SKILL.md) does this pass and reports the drift.
5. **New features:** If a new feature doesn't fit any existing baseline spec, create a new spec using `docs/specs/TEMPLATE.md`. Use the same implementation-grade detail level as the baseline specs.
6. **Quality bar:** A spec is correct when someone could re-implement the described feature from the spec alone, without reading existing code.

For detailed guidance, see `docs/specs/README.md` and `docs/adr/README.md`.

## Validation Expectations

After relevant changes, run what CI runs for the side you touched:

- Backend: `ruff check .`, `python manage.py check`, `python -m pytest -q`
- Frontend: `npm run lint`, `npm run lint:style`, `node ../scripts/check-frontend-hex.mjs`, `npm run test:unit`, `npm run build`
- CI discovers `frontend/screenshots/*.spec.ts` by default. Mock the API. List seeded exceptions and source-module tests in `frontend/browser-ci.config.ts`. Run `npm run build`, then `npm run test:browser:ci`.
  For one spec against your own Vite server, use `SCREENSHOT_BASE_URL=http://localhost:5173 npm run test:browser -- --no-deps --workers=2 screenshots/tariff-tabs.spec.ts`.
- For user-facing frontend changes, check the running dev stack at desktop and ~400px widths, capture screenshots and check the console. Keep review captures out of Git. For `npm run shot`, set `SHOT_DIR` to a temporary directory to avoid writing into the release notes.
- For a UI/UX review of a feature (spec conformance plus whether each role can see and do what it needs, from screenshots), use the [ui-review skill](.claude/skills/ui-review/SKILL.md).
- Before handing off a change, check the final diff against the relevant questions in [REVIEW.md](REVIEW.md). Report the evidence and any gaps. A routine change needs only a short self-check.

## Documentation

- **User guide** (`docs/user-guide/`): update the matching chapter in all editions (English, `de/`, `fr/` and `it/`) only when a change makes the guide wrong or users need to know [something the screen doesn't tell them](CONTRIBUTING.md#documentation). Many UI changes need no guide text, but a new feature still needs a short entry. German, French and Italian headings carry no `{ #id }`: link to the heading's own slug, so links also work on GitHub. Regenerate only affected screenshots. Reserve the full set for broad visual changes. Inspect each image and commit only intentional changes. Never edit generated images by hand.
- **Release notes** (`docs/release-notes/`): written for minor and major releases only, using the [release-notes skill](.claude/skills/release-notes/SKILL.md). Don't write them per PR, and never hand-edit `CHANGELOG.md` — release-please regenerates it on every merge.

## Git and Pull Requests

- Never commit to `main`; branch off an up-to-date `origin/main`.
- PR titles follow Conventional Commits (`feat(scope): ...`, `fix(scope): ...`) — CI checks this.
- For PR and branch reviews, read the repository's [pr-review skill](.claude/skills/pr-review/SKILL.md) for scope, verification and the review format.
- Fill in `.github/PULL_REQUEST_TEMPLATE.md` (linked spec, risk, recovery and validation results).
- **Before pushing follow-up commits to an existing PR branch, check the PR is still open** (`gh pr view <number> --json state`). If it was merged or closed in the meantime, do not push to that branch: create a new branch from `origin/main`, cherry-pick the new commits, and open a new PR.
- After pushing, check CI (`gh pr checks <number>`) rather than assuming it passes.

## Safe Editing Guidance

- Check for unstaged local changes before assuming previous behavior came from git history.
- If restoring behavior, compare against current diff and existing UI components first.
- Reuse existing shared components and CSS utilities where possible.
- The frontend is translated with `react-i18next`. All language files are in `frontend/src/i18n/locales`. Make sure to use and extend it if necessary. No hardcoded user facing text in any language in the frontend, always use i18n.

## File Placement

- Put new backend tests near the affected app test module.
- Put shared frontend UI in `frontend/src/components/`.
- Put API contract types in `frontend/src/types/api.ts`.
