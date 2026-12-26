# Contributing to openZEV

[Open an issue](https://github.com/splattner/openzev/issues) before starting
large changes so we can agree on the direction. Check the [roadmap](docs/ROADMAP.md)
for planned work.

Report vulnerabilities privately using [SECURITY.md](SECURITY.md).

## Repository layout

- `backend/`: Django + Django REST Framework
- `frontend/`: React + TypeScript + Vite
- `docs/user-guide/`: end-user documentation, published at <https://www.openzev.ch/docs/>
- `docs/specs/`, `docs/adr/`: feature specs and architecture decisions
- `charts/openzev/`: Helm chart

## Development setup

### With containers (recommended)

The dev stack runs the backend with live reload, the Vite dev server with HMR, a
Celery worker and Beat scheduler, PostgreSQL and Valkey. It works with Docker or
Podman (`podman compose` instead of `docker compose`).

For local OAuth, onboarding and invoice QR links, generate one development-only
key before first start. Both backend and worker read the mounted `backend/.env`.
Keep the same key when reusing the database. If the setting is present but
empty, fill it in before starting the containers.

```bash
if ! grep -qs '^CREDENTIAL_ENCRYPTION_KEYS=' backend/.env; then
  (
    umask 077
    python3 -c 'import base64, secrets
print("CREDENTIAL_ENCRYPTION_KEYS=" + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())' >> backend/.env
  )
fi

docker compose -f docker-compose.dev.yml up -d --build
docker compose -f docker-compose.dev.yml exec backend python manage.py seed_demo
```

- Frontend: <http://localhost:5173>
- Backend API: <http://localhost:8001/api/v1/>, with Swagger UI at `/api/docs/` and ReDoc at `/api/redoc/`
- Demo admin: `admin@openzev.local` / `admin1234`. The other demo accounts and what the seed creates are listed in the [Getting Started guide](docs/user-guide/01-getting-started.md#demo-accounts).

Dev Compose binds PostgreSQL (`127.0.0.1:5432`) and Valkey (`127.0.0.1:6379`)
to IPv4 loopback. Rerun the `up` command above to update an existing stack.
From another machine, forward the ports over SSH, replacing `dev-host` with
the development host's SSH address.

```bash
ssh -N -L 127.0.0.1:5432:127.0.0.1:5432 -L 127.0.0.1:6379:127.0.0.1:6379 dev-host
```

To run the production-like stack (built frontend behind nginx, with demo data)
use `scripts/start-demo-environment.sh` instead.

### Without containers

Backend (SQLite by default, see `backend/.env.example`):

```bash
cd backend
cp .env.example .env
python -m venv ../.venv
source ../.venv/bin/activate
python -m pip install -r requirements-dev.txt
python manage.py migrate
python manage.py seed_demo   # optional
python manage.py runserver
```

`requirements-dev.txt` adds lint and test tools to `requirements.txt`.

On macOS and Windows, Python can detect system proxies. If OAuth sign-in or
tariff downloads log `proxy_required`, check [`NO_PROXY`](docs/user-guide/01-getting-started.md#outbound-proxies).
openZEV ignores the system bypass list for these requests.

Frontend, with the Node version pinned in `.node-version`:

```bash
cd frontend
cp .env.example .env
npm ci
VITE_DEV_PROXY_TARGET=http://localhost:8000 npm run dev
```

Vite normally proxies API requests to the Compose service `backend`. The
override above points it at the local Django server.

For signup and password reset emails, invoice emails, PDF generation and dynamic
tariff refreshes, run Valkey or Redis. Use the same `CACHE_URL` and `SECRET_KEY`
for Django and Celery to decrypt queued requests. Start the Celery
worker and a single Beat scheduler in separate terminals with the backend
environment active.

```bash
cd backend
celery -A config --quiet worker
celery -A config --quiet beat
```

`--quiet` hides the Celery banner. Use a fixed `config.logging.Event` and
reviewed, typed `extra` fields for application logs. See the
[logging contract](docs/specs/2026-09-observability-logging-and-metrics.md).

Prefer a same-origin proxy. A same-site split such as `localhost:5173` →
`localhost:8001` needs the exact frontend origin in both `CORS_ALLOWED_ORIGINS`
and `CSRF_TRUSTED_ORIGINS`. Cross-site requests cannot rely on the Lax cookies.

For direct cookie sign-in, first GET `/api/v1/auth/csrf/` with a cookie jar.
Keep the cookies, send the returned `csrfToken` in `X-CSRFToken`, and POST
`application/json` to `/api/v1/auth/token/`. On HTTPS, include the actual
`Origin` or a matching secure `Referer`. Successful sign-in rotates the token.
Read the new cookie or bootstrap again before the next write.

## Checks before you open a pull request

Run what CI runs for the side you touched.

Backend, from `backend/` with the venv active:

```bash
ruff check .
python manage.py check
python manage.py makemigrations --check --dry-run
python -m pytest -q          # -n 0 runs serially, -m "not slow" skips slow PDF tests
```

CI also runs the tests on PostgreSQL. To do the same locally, prefix the command
with `DATABASE_URL=postgres://openzev:openzev@127.0.0.1:5432/openzev` (the dev
stack's database).

Parallel tests build a migrated template when the first worker needs a database.
PostgreSQL test databases share a run-specific prefix so concurrent runs can use
the same server. With `--reuse-db`, pytest-django keeps its usual names instead.

If a run is killed, list its databases in `psql` with `\l test_openzev_*`.
Confirm the run has stopped before using `dropdb <exact-database-name>` for each
of its `test_openzev_<run>_*` databases. A live run can have an idle template.

Frontend, from `frontend/`:

```bash
npm run lint
npm run lint:style
node ../scripts/check-frontend-hex.mjs
node ../scripts/generate-tokens.mjs --check
node --test ../design/tokens.test.mjs
npm run test:unit
npm run build
```

Keep migrations in step with model changes (`python manage.py makemigrations`).
For user-facing frontend changes, also look at the result in the running dev
stack, including a narrow (~400 px) viewport. All user-facing text goes through
`react-i18next`; the language files are in `frontend/src/i18n/locales`.

### Measure page loading

From `frontend/`, set `SITE_URL`, `APP_URL`, or both. Serve the landing page
with HTML/CSS gzip and the production app through nginx with its same-origin
API. Use a loopback app seeded with `seed_demo` and Playwright Chromium.
Complete first sign-in and enrolment in that isolated demo. Supply a fresh
authenticator or recovery code via `MEASURE_ADMIN_MFA_CODE` and, if enrolled,
`MEASURE_PARTICIPANT_MFA_CODE`. Keep codes out of logs and source control.

```bash
SITE_URL=http://127.0.0.1:8081 APP_URL=http://127.0.0.1:8080 npm run measure:loading
```

Compare medians over the same data, servers and browser (`CHROMIUM_PATH`,
`RUNS=3`). Each JSON line reports milliseconds and transferred bytes through
500 ms of network quiet. Use `lcp` for the landing page and `ready` for the
first loaded app content, timed from navigation or the in-app click. The
admin journey revisits the overview warm, then opens Participants, Tariffs
and Energy Balance. Desktop uses 1440×900 at 20/10 Mbps and 30 ms latency.
Mobile uses 400×844 at 2×, 5/2 Mbps, 80 ms latency and 4× CPU slowdown.

## Specs and ADRs

Larger or riskier changes are documented before or with the code:

- **Specs** (`docs/specs/`) for changes to API behaviour, billing or tariff logic,
  invoice workflow, data models and migrations, async jobs, or security and
  role/ZEV-scope rules. If your change alters behaviour a baseline spec
  describes, update that spec in the same PR. Process and index:
  [`docs/specs/README.md`](docs/specs/README.md).
- **ADRs** (`docs/adr/`) for high-impact architecture decisions that future
  maintainers should understand. Process and index:
  [`docs/adr/README.md`](docs/adr/README.md).

Link any spec or ADR you touched in the pull request, using the template in
`.github/PULL_REQUEST_TEMPLATE.md`.

## Documentation

Update the matching chapter in `docs/user-guide/` and its German (`de/`), French (`fr/`) and
Italian (`it/`) editions in the same PR when a change makes the guide wrong or
users need to know something the screen doesn't tell them: prerequisites,
consequences, limits, reasons or the order of steps across pages. Don't describe
what a label, hint or message already says. Many UI changes need no guide text.
Shorten or remove text that the UI has made redundant.

A new feature — not a minor option or button — still needs a short entry (a
sentence or two): what it does, who it's for and when to use it. Name it in the
words people would search for.

Finish the English text before translating it. German uses "Sie" and Swiss
spelling (no "ß"); French uses "vous"; Italian uses the formal imperative ("Selezioni", "Apra").

Preview the guide with:

```bash
pip install -r scripts/site/requirements-docs.txt
mkdocs serve                    # English
mkdocs serve -f mkdocs.de.yml   # German
mkdocs serve -f mkdocs.fr.yml   # French
mkdocs serve -f mkdocs.it.yml   # Italian
```

`mkdocs build --strict` must pass for all four configurations; CI checks it.

The README collage is composed by `scripts/readme-collage.py`. Its docstring
lists the captures it needs.

The public landing pages in `docs/site/` use `scripts/site/template.html`
and plain text in `scripts/site/lang/*.json`. Run `python scripts/site/build.py`
and commit the four pages, robots file and sitemap. Publishing adds the handbook
and its own sitemap under `/docs/`. The strict MkDocs builds check the generated
pages’ handbook links against the rendered chapters and heading IDs. Regenerate
the landing pages before checking a changed link.

The overview and handbook share the masthead in `scripts/site/site_header.py`
and styles in `docs/site/assets/brand.css`. The MkDocs hook includes those
styles and local fonts in each edition. The home search form passes `q` to
Material’s search in the relevant handbook. When changing the theme or
upgrading Material, try a query from the overview and switch editions
on a chapter. The French overview links to the English handbook.

The pages self-host the Latin subsets of [Inter v21](https://fonts.google.com/specimen/Inter)
and [Newsreader v26](https://fonts.google.com/specimen/Newsreader) with their OFL
licences. After changing the headline, fonts or wordmark, rebuild the pages,
then run `python scripts/site/social.py` to capture the four 1200 × 630 link
previews. Only this capture needs `pip install playwright` and
`python -m playwright install chromium`.

The root favicon serves browsers opening a screenshot directly. After changing
the SVG, regenerate it with
`rsvg-convert docs/site/assets/favicon.svg | magick png:- -define icon:auto-resize=64,48,32,16 docs/site/favicon.ico`.

The product screenshots in `docs/site/assets/screens/` show the Sonnenhof
demo community with localised meter and tariff names. Use a billing period
without pending corrections. Pair the invoice list with the phone view
filtered to sent invoices, and the energy flow chart with the phone balance.
Capture the app at double pixel density. Check that the dates, figures and
captions match what visitors can see in each language and at both sizes.

The invoice previews link to three-page examples in `docs/site/assets/examples/`.
Generate them from the same seeded charging station invoice using the app’s
PDF renderer in an isolated demo. Use localised line items and a sample label,
mask the IBAN on both parts of the slip and replace the QR payload with a
plain-text warning in the invoice language before rendering. Keep participant
access links off. Check the page count, totals and charts, and scan each QR
code to confirm it contains only the warning. Render page one of each final
PDF at 1588 pixels wide for the matching preview.

### User-guide screenshots

Regenerate only images that would otherwise show outdated UI. Skip captures
for prose or backend changes with no visible effect. For a shared component,
check every guide screen that uses it, even across chapters.

From `frontend/` against the seeded dev stack, select a capture by its image
name without `.png`. For example, preview and then refresh the tariff overview.

```sh
export SCREENSHOT_BASE_URL=http://localhost:5173
export SCREENSHOT_API_URL=http://localhost:8001/api/v1
npm run screenshots -- --list --grep '07-tariffs$'
npm run screenshots -- --grep '07-tariffs$'
```

For the whole tariff chapter, use `--grep '07[a-z]?-'` instead.
Keep Playwright's sign-in and shared data setup enabled. Run the full
`npm run screenshots` suite for widespread changes such as navigation,
typography or design tokens, or when shared data or capture tooling affects
the whole suite. The [energy data captures](docs/specs/2026-10-supplementary-energy-data.md)
(`24-energy-data-*`) require a separate demo scenario.
See the [screenshot guide](frontend/screenshots/README.md) for setup,
other ports and troubleshooting.

Inspect the image diff before staging. Commit only intentional changes and
exclude unrelated date, demo data or rendering differences. Never retouch
generated images. Keep desktop and mobile review evidence out of Git and
leave published [release screenshots](docs/release-notes/README.md#screenshots) unchanged.

## API contract snapshot

The [contract URLconf](backend/config/openapi_contract.py) selects the covered
routes. Regenerate both outputs when a covered endpoint or serializer changes.

```bash
cd backend
DEBUG=True DATABASE_URL='sqlite:///:memory:' python manage.py spectacular \
  --urlconf config.openapi_contract --custom-settings config.openapi_contract.SCHEMA_SETTINGS \
  --lang en-us --validate --fail-on-warn --file openapi.yaml
cd ../frontend
npm run generate:api-types
```

Commit `backend/openapi.yaml` and `frontend/src/types/generated/openapi/`.
CI checks both for drift.

## Pull requests

- Branch off an up-to-date `main`; never commit to `main` directly.
- Keep changes small and targeted, and match the surrounding style. Do not
  reformat unrelated code.
- Titles follow [Conventional Commits](https://www.conventionalcommits.org/)
  (`feat(scope): ...`, `fix(scope): ...`). CI checks this, and Release Please
  builds the changelog from it. Never edit `CHANGELOG.md` by hand.
- Update backend tests and frontend consumers together when an API changes, and
  keep `frontend/src/types/api.ts` in step with the response shapes.
- Give the final diff a [quick review](REVIEW.md). In the pull request
  template, say what you checked, what could go wrong and how to undo it.
- If a bug slips through, add a regression test where possible. For a recurring
  mistake that tests cannot catch, improve the relevant review question.

## Using AI coding agents

AI-assisted contributions are welcome. Read and test what you submit.
Point coding agents to [AGENTS.md](AGENTS.md) for the project’s working
agreements and spec maintenance rules.

When changing the [review skill](.claude/skills/pr-review/SKILL.md), try
the [review examples](.claude/skills/pr-review/references/examples.md).

## How releases work

Releases are automated through GitHub Actions (see `.github/workflows/`):

- Pull requests run lint, checks and tests on PostgreSQL and Node 26, and build and
  start the production images without pushing. Frontend-only changes skip the backend
  tests; `scripts/ci_backend_needed.py` lists the frontend files those tests read.
- A nightly run repeats the tests on SQLite and Node 24. Start it by hand for a change
  that could affect them: `gh workflow run nightly.yml --ref <branch>`.
- Commits to `main` build, sign and push preview images (`main`, `main-<sha>`).
- Release Please manages SemVer tags and the changelog. A published release builds
  and pushes the versioned images to GHCR and attaches the deployment files.
- Renovate keeps npm, pip and GitHub Action dependencies up to date.

## Dependency updates and urgent patches

Renovate holds routine npm and Python updates until a release is three days old,
then merges minor and patch updates once CI passes. It opens, rebases and merges these
only from Sunday 22:00 to Monday 07:00 (Zurich), because each rebase runs CI again. To
take an update sooner, tick the pull request's rebase checkbox and merge it yourself.
Security fixes ignore the schedule.

`frontend/.npmrc` applies the same release-age wait to every `npm install` and
lockfile refresh; `npm ci` installs the lockfile as it is.

Renovate opens security fixes for direct dependencies without waiting, and a person
merges them. If no such pull request appears, patch by hand:

- **npm:** in `frontend/`, run
  `npm install <package>@<version> --min-release-age-exclude=<package>` (npm 11.17
  or newer). Repeat the flag for a dependency of the fix that is just as new. Add
  `--save-exact` or `--save-prefix='~'` to keep a pinned or `~` version. For an
  indirect dependency, update its parent or add an `overrides` entry instead.
- **Python:** change the pin in the requirements file, along with any pins that
  have to move with it.

Run the npm command on a Renovate security pull request too if the fix is less than
three days old. It raises the minimum in `package.json`. Without that, a lockfile
refresh in those three days can go back to the vulnerable version.

## Licence

By contributing you agree that your contribution is licensed under the
[AGPL-3.0](LICENCE.md), like the rest of the project.
