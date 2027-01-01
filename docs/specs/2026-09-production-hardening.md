# Feature Spec: Production hardening

- Spec ID: SPEC-2026-09-production-hardening
- Status: Completed
- Scope: Minor
- Type: Change
- Owners: contributors
- Created: 2026-09-22
- Target Release: 1.25.0
- Related Issues: Helm chart maturity row in `docs/ROADMAP.md`
- Impacted Areas: backend | docs | infra

## 1. Outcome

Production deployments use HTTPS, omit query strings and Referer from access
logs, and run containers as UID/GID 10001. Compose stacks recover on their own
after a crash, a Docker restart or a host reboot. Helm rejects empty values and
known development defaults unless `debug: true`.

## 2. Transport settings and proxy trust

### Django (`backend/config/settings.py`)

| Setting | Default and behavior |
|---|---|
| `NUM_PROXIES` | Env integer, default `0`. Negative values fail startup. Counts proxy-added addresses retained in XFF. |
| `TRUSTED_PROXY_CIDRS` | Comma-separated IPs or strict networks, trimmed of spaces and tabs and parsed once with `ip_network`. Defaults to empty. Required for a positive count. Reject invalid entries, scoped addresses, IPv4-mapped IPv6 entries and /0. |
| `SECURE_PROXY_SSL_HEADER` | `("openzev.forwarded_proto", "https")` only for a positive count. The private marker comes from `TrustedProxyMiddleware`. |
| `SECURE_SSL_REDIRECT` | Env boolean, default `not DEBUG`. |
| `SECURE_HSTS_SECONDS` | Env integer, default `0` in debug, otherwise `31536000`. |
| `SECURE_HSTS_INCLUDE_SUBDOMAINS` | Env boolean, default `false`. |
| `SECURE_HSTS_PRELOAD` | `false`. |
| `SESSION_COOKIE_SECURE` / `CSRF_COOKIE_SECURE` | Both `not DEBUG`. Both use `SameSite=Lax`. Production names are `__Host-sessionid` and `__Host-csrftoken`. The session is HttpOnly, the CSRF secret is readable by Axios. |
| `DATABASE_URL` | Required with `DEBUG=False` and must use PostgreSQL. See [ADR 0048](../adr/0048-require-postgresql-at-production-startup.md) for the engine and test settings. |

### Signing keys

After loading the environment file, read `SECRET_KEY` and `JWT_SIGNING_KEY`
literally, including a leading dollar sign. With `DEBUG=True`, a missing or
empty Django key gets a development placeholder. An absent or empty JWT key
gets a fresh `secrets.token_urlsafe(50)` at settings load. Configure a separate
JWT key to keep development sessions across restarts or replicas.

With `DEBUG=False`, reject an empty normalized issuer or identical signing keys
at settings import. Each key needs at least 43 printable characters, five
distinct characters and no whitespace. Reject the prefixes `change-me` and
`django-insecure-` (case-insensitive) and exact repetitions of a shorter string.

Compare both keys against every configured MFA, integration and backup
encryption key visible to the process and the effective database password.
Use the URL authority password, then the `password` query option, then
`PGPASSWORD`. Reject multiple query passwords if they are the effective source.
Strip surrounding whitespace from these other credentials for comparison only.
Report conflicting setting names in `ImproperlyConfigured` without values.

Length cannot establish randomness. Generate each key independently from at
least 32 cryptographically random bytes. Unpadded Base64 (43 characters) and
hex (64) both fit. Django's `security.W009` can still warn below 50 characters.

Use [Simple JWT's signing settings](2026-03-community-and-access.md#51-jwt-authentication)
for the configured issuer and audience. The [upgrade](../user-guide/01-getting-started.md#signing-key-upgrades-and-rotation)
requires a coordinated restart and reauthentication, with no old-key fallback
or database migration ([ADR 0075](../adr/0075-independent-jwt-signing.md)).

### Deployment boundaries

[ADR 0069](../adr/0069-trusted-proxy-chain.md) defines one boundary.
`config.client_ip.TrustedProxyMiddleware` runs before audit and Django
security. Parse the socket peer, then walk `X-Forwarded-For` (XFF) right to
left, for at most `NUM_PROXIES` entries. Before each step require the current
sender to be in `TRUSTED_PROXY_CIDRS`. Parse the next bare IP, stripping spaces
and tabs. Reject zones, normalize IPv4-mapped IPv6 to IPv4 and stringify
canonically. Ignore earlier entries. A missing or invalid entry or untrusted
sender ends the walk at the last verified address. Store the canonical string
in `REMOTE_ADDR`. Omit the key for an invalid socket peer so audit and DRF
read `None`. DRF's own `NUM_PROXIES` is always zero. Clear any previous HTTPS
marker and remove XFF, `Forwarded`, `X-Real-IP` and `X-Forwarded-Proto`.
Set the private HTTPS marker only for a complete trusted walk and a single
`https` scheme. Otherwise Django uses the actual connection scheme.
See [bounded proxy diagnostics](2026-09-observability-logging-and-metrics.md#5-http-boundary).

- **Production Compose and fullstack** publish `127.0.0.1:8080:8080` for
  a host TLS proxy. A containerized proxy uses a private network without a
  published app port. The separate backend has no published port. The edge
  replaces XFF with the client IP and sets the external scheme. Bundled nginx
  appends its peer with `$proxy_add_x_forwarded_for` and forwards only a
  single `http` or `https` value. It omits a missing or ambiguous scheme.
  Compose sets `NUM_PROXIES=2`. Operators list loopback, the
  edge as seen by nginx and, in the split stack, the frontend container IP.
- **Helm** defaults to zero hops and an empty trust list. A sanitizing TLS
  ingress needs `backend.numProxies: 1` and its source address or dedicated
  range in `backend.trustedProxyCidrs`. Redirect and HSTS render as configured.
  Local HTTP needs explicit `secureSslRedirect: false` and `hstsSeconds: 0`.
- **Dev Compose and direct local use** keep `NUM_PROXIES=0`. Dev Compose binds PostgreSQL (`5432`) and Valkey (`6379`)
  to `127.0.0.1`. The backend, worker and Beat use `db:5432` and `valkey:6379`
  internally. The API (`8001:8000`) and Vite (`5173:5173`) still publish
  on all host interfaces by default.
- The demo launcher
  adds `docker/compose.demo.yml` to the split stack to set zero hops and
  clear the proxy list for the backend, migrate, worker and beat.

Both entrypoints load `/app/gunicorn.conf.py`, which disables Gunicorn's
independent scheme inference with `secure_scheme_headers = {}`. Django alone
decides forwarded HTTPS trust, even for loopback peers; legacy forwarded-scheme
headers have no effect. The shared file also holds access-log settings and
`GUNICORN_FORWARDED_ALLOW_IPS` (default `127.0.0.1`). This allowlist controls
Gunicorn's forwarded WSGI headers, not Django's acceptance of forwarded HTTPS.
Its control socket is `/tmp/gunicorn.ctl`, keeping runtime writes outside
root-owned `/app`. It starts `GUNICORN_WORKERS` sync workers (default `3`), so the
split backend image, the fullstack image and the Helm chart serve a page's
parallel API calls side by side instead of queueing them behind one worker.
It sets `preload_app = True`: the master imports `config.wsgi`, which runs
`django.setup()` and imports the URLconf and with it every view module, then
forks the workers. No worker pays that ~2 s on its first request after a
deploy or a worker restart, and the workers share the loaded code
copy-on-write. Loading the app opens no cache or broker connection and starts
no thread, and `config/wsgi.py` closes any database connection before the fork
(`config/test_worker_warmup.py`), so nothing is shared across it.

### HTTP response caching

The outermost Django middleware, `config.http.private_response_cache`, sets
`Cache-Control: private, no-store` when the first segment of `request.path_info`
is `api`, `admin` or `media` ([ASVS 5.0.0 §14.3.2](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x23-V14-Data-Protection.md#v143-client-side-data-protection)).
This covers anonymous requests, link access, redirects, errors and streams
without reading the body or changing `Vary`, cookies or download metadata.

The middleware replaces the policy because [`must-understand`](https://www.rfc-editor.org/rfc/rfc9111.html#section-5.2.2.3)
can override `no-store`. It removes `Expires`, [`CDN-Cache-Control`](https://www.rfc-editor.org/rfc/rfc9213.html#section-2.2),
`Surrogate-Control` and `X-Accel-Expires` to prevent conflicting cache instructions.

Fullstack and Compose nginx replace the upstream API `Cache-Control` header
and apply the policy to proxy errors. All three nginx configurations protect
the 413 JSON response and token entry pages listed under Logging, even on 404.
The default Helm ingress routes the API directly to Django. External proxies
must preserve the header and [bypass caching](../user-guide/01-getting-started.md#4-put-https-in-front-of-it)
on these routes, including errors they generate.

### Frontend asset delivery

All three nginx configurations use `docker/nginx-assets.conf`. JS, CSS and
WOFF2 files matching Vite's eight-character fingerprint convention under
`/assets/` are public and immutable for one year. Missing assets return 404.
Only static JS and CSS negotiate gzip, keeping authenticated responses out
of compression. Ordinary SPA entry HTML revalidates with `no-cache`.

### Browser policy

The standalone, Compose and fullstack servers include the same header
directives at server level and again wherever a location sets its own
`add_header` (see [ADR 0070](../adr/0070-browser-policy.md)). The JSON 413
handler also includes them explicitly. Use `always` for local files and
errors, including missing assets, missing token entry HTML and failed proxy
connections. Nginx supplies `X-Content-Type-Options: nosniff` and
`Referrer-Policy: no-referrer` for local responses and fills in either field
if missing upstream. Preserve Django's own CSP when present. Django's CSP
middleware disallows framing, base URLs and objects on all responses,
including redirects and opt-in API documentation pages. Both nginx proxies
reserve 8 KiB for response headers on the general API route to fit the
four JWT cookies and CSRF cookie returned during impersonation.

The Vite plugin in `frontend/scripts/browser-policy.ts` emits nginx maps and
the preview policy from the build's `VITE_API_BASE_URL`. Changing the
environment at preview time cannot change the policy. The CSP denies resources
by default, ancestors, base URLs, objects and workers. Scripts, fonts and
forms are restricted to the same origin. Zod runs with `jitless: true`
to avoid generating functions at runtime. Inline styles support Mantine,
Leaflet and charts. Only blob frames are allowed for authenticated PDF
previews. Images may use the same origin, data URLs and HTTPS, so changing
the validated tile provider needs no rebuild. Leaflet explicitly sends the
origin for tile attribution. WebAuthn uses the top-level app origin, and
OAuth uses a top-level navigation and a callback API exchange.

Connections allow the same origin. A separate absolute API build argument
adds only its canonical HTTPS origin (HTTP also allowed for localhost and
127.0.0.1). Use a DNS name or IPv4 address. Empty values, IPv6 literals,
wildcards and embedded credentials fail the build. The default is `/api/v1`. Cookie
sessions still need a shared host and the usual CORS and CSRF checks.
Never derive CSP sources from incoming host or forwarding headers.

Use a browser supporting HTTPS, CSP, cookie prefixes and HSTS. The
[production template](../../backend/.env.production.example) and Helm example
leave HSTS to the TLS proxy. See the [rollout guide](../user-guide/01-getting-started.md#4-put-https-in-front-of-it)
and [cookie contract](2026-03-community-and-access.md#5-authentication-and-account-lifecycle).

### API documentation pages

`config/urls.py` registers Swagger UI (`/api/docs/`) and ReDoc (`/api/redoc/`)
only with `API_DOCS_ENABLED` (env boolean, default `DEBUG`); otherwise both
return 404. Enabling them in production is potentially unsafe: their
drf-spectacular templates load scripts from jsDelivr at `@latest` without an
integrity check, on the origin that holds the auth cookies. The versions are
deliberately not pinned. The OpenAPI schema at `/api/schema/` does not depend
on the setting and is public (`AllowAny`): YAML by default, JSON with
`?format=json`.

### Outbound HTTP for tariffs and OAuth

Tariff downloads and OAuth token/userinfo calls share `config.net`'s direct
transport ([ADR 0055](../adr/0055-connect-to-checked-outbound-addresses.md)).
`resolve_destination` returns a `ResolvedHost` with the host, effective port and
TCP socket addresses from one lookup. Every address must be global and
non-multicast unless the OAuth private-provider option applies. The HTTP
connection's socket factory checks the authority and tries those addresses in
order, closing failed sockets. It never retries by hostname. urllib supplies
the original Host header and HTTPS verifies the certificate for the original
hostname. Each hop requires a checked destination and a finite positive
timeout. All TCP attempts for that hop share one monotonic deadline (10 s for
OAuth, 20 s for tariffs). Each attempt gets the remaining time divided by
the number of addresses still to try, including the current one. DNS precedes
this budget. The connected socket regains the full timeout for TLS and reads.

`build_pinned_opener` disables automatic proxy handling. Each request checks
`urllib.request.getproxies()` for the URL scheme and `all`. If either applies,
`proxy_bypass_environment` must match the authority against `NO_PROXY` or the
request fails before opening a socket. This also enforces `ALL_PROXY`, which
urllib's default HTTP handlers previously ignored. A refusal logs
`proxy_required` without the proxy address or credentials.
Tariffs repeat the checks on redirects. OAuth refuses redirects, including
when `OAUTH_ALLOW_PRIVATE_HOSTS` is enabled.

### Logging

The master, workers and Celery use the [logging contract](2026-09-observability-logging-and-metrics.md)
with UTC timestamps. Both Gunicorn entry points use `config.gunicorn.AccessLogger`
and `accesslog = "-"`. It bypasses Gunicorn's request atoms entirely.
Only approved methods, resolved view names, status, timing and safe context
reach the access stream. Raw paths, query strings and headers are excluded.

The three bundled nginx configurations share `safe_access` on stdout.
Proxies skip completed responses with a single matching upstream status and
headers. Preserve local, failed and incomplete responses. Suppress native
server errors that may include request lines or headers. This loses the
specific cause of proxy failures. Process startup errors remain separate. Token entry pages (`/i/`, `/join/`, `/signin/`,
`/verify-email`, `/reset-password`, `/confirm-email-change`, `/oauth/callback`)
still serve `index.html` directly, return 404 if it is missing and set
`Referrer-Policy: no-referrer`. External ingress and TLS-terminator logs
need separate configuration.

## 3. Containers

| Image | User and writable paths | Port |
|---|---|---|
| Backend (`backend/Dockerfile`) | UID/GID 10001; `/app/media` writable | 8000, optional private 9100 |
| Fullstack (`Dockerfile.fullstack`) | UID/GID 10001; media and nginx cache/log/lib directories writable | 8080, optional private 9100 |
| Frontend (`frontend/Dockerfile`) | UID/GID 10001; `/var/cache/nginx` and `/var/log/nginx` writable | 8080 |

Nginx uses `/tmp/nginx.pid`; fullstack removes the Debian default site. Code,
static assets, and nginx configuration stay root-owned. Python images use
`XDG_CACHE_HOME=/tmp/openzev-cache` for rendering caches. Direct-image SQLite development needs `DEBUG=True`
and a writable database path.

### Process lifetime

`docker/start-web.sh` checks for unapplied migrations in production Compose
and applies migrations elsewhere before starting the web processes. An explicit
command, as in the backend image and the Helm chart, controls the container on
its own. The fullstack image passes none. The script then supervises gunicorn,
nginx and, with `RUN_CELERY_IN_APP=1`, a Celery worker.

When one of these stops, with any status, the script logs
`<program> stopped with status <n>. Stopping the container.`, sends SIGTERM to
the others, kills what remains after 10 seconds and exits with 1. The worker
counts because requests still succeed without it, so nobody would notice that
emails and invoice batches stay queued. The metrics exporter does not count.
On SIGTERM the script forwards the signal, waits for its children and exits with 0.

### Compose database roles

The release, fullstack and split production stacks use a dedicated PostgreSQL
cluster ([ADR 0079](../adr/0079-compose-postgresql-roles.md)). File secrets
in `.db-secrets/` next to the Compose file mount under `/run/secrets/` by
login name. The demo launcher uses the split stack's `OPENZEV_DB_SECRETS_DIR`
override for its own `.db-secrets-demo` directory and a generated project name.
Each file holds 64 lowercase hex digits with an optional final LF.
Generate three independent values. Before initialization or a credential change,
`python compose_postgres.py check` validates all three files without connecting.
No password goes in the shared application
environment or the database URLs.

1. `db` receives only `openzev` via `POSTGRES_PASSWORD_FILE`. Preserve the
   database name, initial superuser name, volume and `PGDATA`. Use TCP
   `pg_isready` on loopback so the socket-only init server does not count.
2. `bootstrap` runs `python compose_postgres.py bootstrap` with all three
   secrets, no Django environment and no media. Require distinct files and
   SCRAM authentication. Before creating roles on an empty database or
   adopting a legacy schema, reject extra non-system roles, databases,
   schemas, extensions, public routines and custom types, event triggers,
   default grants, PUBLIC grants on public relations or columns, views and
   standalone sequences. In an empty cluster create two login roles with
   SCRAM verifiers. Remove public connect to `postgres` and `template1`,
   public database privileges on `openzev` and public privileges on schema
   `public`. Both logins get CONNECT and schema USAGE. Only `openzev_migrate`
   gets schema CREATE. Check both logins on subsequent runs without resetting
   their credentials. Refuse partial roles, memberships, administrative
   attributes or unexpected public table owners.
3. Explicit `adopt` requires unused role names, `django_migrations` and
   administrator-owned public tables. Create roles and transfer those tables with
   owned sequences in one transaction. Explicit `rotate` updates both existing
   logins atomically. The administrator password is rotated separately through
   local psql. See [operator recovery](../user-guide/12-troubleshooting.md#database).
4. `migrate` receives only the migration password. Run Django's noninteractive
   migration command with system checks under a session advisory lock, then
   grant runtime SELECT on `django_migrations` and SELECT, INSERT, UPDATE and
   DELETE on managed, non-proxy models including auto-created joins. Grant
   sequence USAGE for auto keys and UPDATE for keys in `backups.registry.backed_up_labels`
   so restore can use `setval`. Revoke direct UPDATE on other managed
   auto-key sequences. Refresh grants in one transaction on every run.
   Only the workloads depend on Valkey.
5. Web, worker and Beat receive only `openzev_runtime`. For those and
   `migrate`, `OPENZEV_COMPOSE_DB=true` selects the password file by the user
   in `DATABASE_URL` and requires SCRAM. Reject non-PostgreSQL URLs, other
   logins and embedded passwords. The setting defaults off, preserving
   direct-image and Helm behavior. Runtime commands never need a privileged
   login. The shared runtime role can read and change application data.
   Tenant authorization remains in Django.

### Compose recovery

The three production Compose files set:

| Setting | Services | Value and reason |
|---|---|---|
| `restart` | long-running services | `unless-stopped`. Docker skips `on-failure` containers after a daemon restart, and `always` would start a stack the operator had stopped. |
| `healthcheck` | `app` (port 8080, through nginx), `backend` (port 8000) | Every `1m`, timeout `10s`, `2` retries, start period `1m` for application startup after migrations. No `start_interval`: it needs Docker Engine 25. |
| `stop_grace_period` | `worker` | `5m` for a running invoice batch or backup. An idle worker stops at once. |

Compose waits for healthy PostgreSQL and each successful setup job before
starting workloads. After a failure, fix it and run `docker compose up -d`
again. Daemon restarts skip these checks, so web, worker and Beat run
`migrate --check` and restart on failure.

Use the Compose file and images from the same release. Older images lack
the setup commands. The inline Python probe needs no curl or wget. It requests the
public `/api/v1/auth/oauth/providers/` with the first `ALLOWED_HOSTS` entry as
`Host` and `X-Forwarded-Proto: https`. It supplies one loopback XFF entry
through nginx (which appends loopback) or two directly to the backend.
That view always queries the database,
unlike `registration-enabled/`, which a `FEATURE_` variable can short-circuit. Any
answer other than 200 fails. Docker only displays the result. Probes appear in the
access log and the HTTP request metrics.

A restarted backend can get a new address, so nginx in the two-container stack
looks `backend` up again after at most 10 seconds. The base image's entrypoint
renders `frontend/nginx.resolver.conf.template` to `/tmp/resolver.conf` with the
DNS server from `/etc/resolv.conf`. Only `nginx.compose.conf` includes it.

## 4. Helm chart

- Beat runs by default and requires one replica when enabled. Its
  [`Recreate` Deployment](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/#recreate-deployment)
  waits for the old pod to terminate before starting its replacement during
  rollouts. Scheduling pauses during replacement. Without leader election,
  manual deletion can still overlap pods. A crash before schedule sync can
  repeat a dispatch.
- On upgrade with Beat enabled, a live Helm `lookup` of the release's Beat
  Deployment stops rendering if it still uses `RollingUpdate`. The
  [one-time merge patch](../../charts/openzev/README.md#celery-beat) removes
  `rollingUpdate` while setting `Recreate`. Offline rendering skips this check.
- Backend, worker, Beat and the Django metrics exporter receive both keys
  from `secretKey` and `jwtSigningKey`, with `existingSecret.name` taking
  precedence over inline `value`. All receive `DEBUG` and `FRONTEND_URL`.
  Those four variables cannot be overridden via `extraEnv`.
- Outside debug, `templates/validation.yaml` rejects blank inline signing keys,
  development prefixes, invalid Secret references (missing key or whitespace)
  and reuse of an inline value or Secret entry. Django validates the strength
  of both resolved keys, including values supplied inline.
  Helm also rejects empty/whitespace or local-default `database.url` unless
  `database.existingSecret.name` is set; and empty/whitespace or
  `http://localhost:5173` frontend origins. Django checks the rest of the
  production configuration.
- `values.schema.json` checks that `debug`, `beat.enabled` and
  `backend.secureSslRedirect` are booleans and that `backend.numProxies`
  and `backend.hstsSeconds` are non-negative integers.
- A positive count requires a nonempty `backend.trustedProxyCidrs` list.
  Helm joins it with commas for the backend's `TRUSTED_PROXY_CIDRS`.
  Zero-hop upgrades with `--reuse-values` may omit the key and render an
  empty string. The schema checks characters and prefix bounds (1–128).
  Django validates the actual addresses and strict network boundaries.
  Backend also receives `DEBUG`, `FRONTEND_URL`, `NUM_PROXIES`,
  `SECURE_SSL_REDIRECT`, and `SECURE_HSTS_SECONDS`. Worker and beat receive
  `DEBUG` too. HSTS uses Helm's `int` filter to produce a decimal integer.
  Chart-managed transport names are rejected in `backend.extraEnv`, even in
  debug, to prevent duplicate environment entries.
- Every workload defaults to `runAsNonRoot`, `runAsUser: 10001`,
  `fsGroup: 10001`, `seccompProfile: RuntimeDefault`,
  `allowPrivilegeEscalation: false`, and dropped `ALL` capabilities.
  `readOnlyRootFilesystem: false` permits runtime caches. Partial overrides
  retain other defaults; `null` removes a security-context or resource map,
  while `{}` retains its defaults.
- Frontend Service port stays 80 and targets the named container port on 8080.
- CPU/memory requests → limits: backend `100m/256Mi` → `1/1Gi`;
  worker `100m/512Mi` → `1/2Gi`; beat and frontend `50m/128Mi` → `500m/512Mi`.
  Interactive PDF regeneration also runs in the backend; size for real workloads.

## 5. Upgrade and validation

Upgrade the Compose file, environment and images together. A positive count
now requires a trusted address list. Restore the previous deployment as a unit
for rollback. No schema change or historical backfill is involved. Existing
per-IP cache keys expire with their windows. The [Docker upgrade guide](../user-guide/01-getting-started.md#6-back-up-and-update)
covers container ports, loopback publication, ownership migration to
`10001:10001`, coordinated cookie migration and the previous template's one-year
HSTS setting. PVC guidance is in the
[chart README](../../charts/openzev/README.md#media-pvc).

Regression coverage:

- `config/test_settings_guards.py` covers signing key validation, separate debug
  defaults, key reuse and secret-free startup errors. `accounts/test_jwt_signing.py`
  exercises login, rotation on refresh and rejection of legacy or mismatched
  tokens. Backup tests cover key exclusion and restore with new signing keys.
- `config/test_settings_guards.py::test_database_configuration_at_startup` (11 cases)
  loads settings in fresh processes. Production rejects unset, empty, SQLite,
  MySQL, MariaDB, PostGIS and malformed-port URLs with the PostgreSQL setup hint.
  Both `postgres://` and `postgresql://` work. Debug defaults to SQLite and
  `config.settings_test` accepts it with debug off. Separate tests cover proxy trust.
- `config/test_transport_behavior.py`: redirects, HSTS and its omission in the
  production template, cookie middleware order and replacement, spoofed headers, and
  real Gunicorn parsing into Django middleware, including legacy conflicts.
- `config/test_http.py` covers cache header precedence, streamed responses,
  static assets, HTTPS redirects and unresolved routes. Endpoint tests cover
  session and API key issuance, private JSON, invoice links, PDFs, export
  downloads, backups and failures.
- `config/test_api_docs_routes.py` (5 cases): anonymous requests to both
  documentation pages return 404 with the setting off and 200 with it on.
  `/api/schema/` returns 200 in both cases. Settings loaded in fresh processes
  follow `DEBUG` unless `API_DOCS_ENABLED` is set.
- `config/test_worker_warmup.py`: Gunicorn preloads the app. With debug off and
  an unused PostgreSQL URL, importing `config.wsgi` loads the views and
  the compiled SDAT schemas without leaving a connection open or starting a thread.
- `config/test_proxy_trust_boundary.py` checks Compose port publication,
  internal database, broker and cache URLs in development, proxy headers,
  CORS precedence, and Helm proxy defaults/schema.
- `testing/test_compose_postgres_volume.py` checks that the four Compose stacks
  and backend CI pin the same PostgreSQL major. Variants may differ. Renovate
  groups major upgrades across Compose and CI.
- `config/test_compose_recovery.py` covers secret and URL validation, the first and
  repeated demo launches with a stub Compose command, per-service credentials
  and dependencies, restart policy, worker grace period and
  health checks against Django with production transport settings.
- `config/test_net.py`, `tariffs/test_vse_import.py` and `accounts/test_oauth.py`
  exercise destination checks, timed fallback, redirects, private IdP access
  and proxy policy with synthetic DNS and sockets. An in-memory TLS handshake
  accepts a trusted certificate for its host and refuses a different hostname.
- `scripts/check-helm-render.py`: structured routing/transport assertions,
  Beat replica limits and rendered rollout strategy, independent negative cases,
  debug/production, map override/removal, and which encryption keys each
  workload receives.
- `scripts/check-production-images.py` and `scripts/compose_postgres_smoke.py`
  exercise production backend and Celery on the PostgreSQL image from
  `deploy/docker-compose.yml`, fresh setup, migration,
  a PostgreSQL 18 dump adopted on 19 with a pending migration, refusal of
  custom grants, password rotation, privilege drift and encrypted instance
  and community restores. The image job requires Docker Compose and starts a
  temporary release project with local images to check failure gating and recovery.
  Before starting workloads it runs `docker compose run --rm migrate` and
  `rotate_credential_key --check-only` in one-off app and worker containers.
  Other coverage includes
  debug fullstack and Celery on SQLite, three images as UID/GID 10001,
  immutable code/config, fresh and migrated media/PDF writes, local inbox PDF
  validation in both Python images, buffered uploads with space for multipart fields,
  redirects/HSTS, and token-safe success/failure logs for canonical and mixed-case
  token routes. Each nginx variant checks compressed JS and CSS against their
  original bytes, entry and asset cache headers, and 404s for missing assets
  with and without a fingerprint. API responses, token pages and errors,
  including over-limit uploads, must carry one `Cache-Control: private, no-store`
  header. Browser headers are checked on SPA routes, JS and CSS, token pages,
  API success and method errors, rejected uploads (413) and proxy failures (502).
  For each nginx proxy, the smoke administrator signs in with a password and
  a one-time MFA recovery code before requesting impersonation. The proxy
  must serve the impersonation response with over 4 KiB of cookies.
  The image job runs `browser-policy.spec.ts`
  against the frontend image with intercepted test origins, Chromium's PDF
  viewer, a virtual passkey, mock tiles and a mock identity provider.
  Proxy checks cover distinct clients sharing nginx, ignored prefixes,
  malformed forwarding, connection refusal and
  a truncated body after a 200 header. Both Python images start worker and beat as UID/GID
  10001. A smoke-only task retries once and queues OAuth-token cleanup.
  A separate cleanup task checks that request context was cleared.
  The fullstack container exits with 1 when a required process stops, survives a
  stopped exporter and exits with 0 on `docker stop`. The Compose nginx follows a
  backend that returns with a new address.

The [private exporter](2026-09-observability-logging-and-metrics.md#72-deployment-and-lifetime)
requires a choice of ingress NetworkPolicy when enabled. Optional workload
readers mount only the metrics volume read-only and receive no application
credentials. A chart-managed policy also requires explicit backend HTTP
peers when workload metrics are enabled. General policies still
depend on the deployment's ingress, database/Valkey, SMTP and egress
requirements. Read-only root filesystems and object-store smoke tests
are outside this change.
