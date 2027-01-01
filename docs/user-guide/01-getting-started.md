# Getting Started with openZEV

## Choose an Installation

| Task | Instructions |
|---|---|
| Try openZEV with sample data | [Local demo](#demo-and-local-development) |
| Work on the code | [Development environment](#demo-and-local-development) |
| Run a community on one server | [Docker Compose](#production-with-docker-compose) |
| Install on a Synology NAS | [Container Manager](#synology-nas-container-manager) |
| Build your own images | [Build from source](#building-from-source) |
| Run on Kubernetes | [Helm](#production-on-kubernetes-helm) |

A production instance starts empty: no accounts, no communities. After
installing, [create the first admin account](#creating-the-first-admin-account).

## Prerequisites

- For production Compose, use a current Docker Compose plugin or a Podman
  Compose provider supporting file secrets, `--wait` and `service_completed_successfully`.
  Building from source also needs a copy of this repository
  (`git clone https://github.com/splattner/openzev.git`)
- For Kubernetes: a cluster, `helm`, `kubectl`, and a PostgreSQL (14 or newer) database and
  Valkey (or Redis) instance the cluster can reach
- For a public instance: a domain name, TLS termination (a reverse proxy or
  ingress with a certificate), and an SMTP account for outgoing mail
- Basic familiarity with the terminal
- A modern web browser

## Demo and local development

From the repository root, start the demo and load the sample data.
For Podman, prefix the command with `COMPOSE_CMD="podman compose"`.

```bash
scripts/start-demo-environment.sh
```

The script creates `backend/.env` from the development example if needed.
It refuses to seed a configuration with `DEBUG=False`. The local HTTP demo
uses a Compose override with `NUM_PROXIES=0` and ignores forwarded headers.
It uses OpenSSL to
generate passwords and a unique project name once in `.db-secrets-demo`.
Stop any earlier demo using port 8080 first. Previous project volumes
remain intact. To stop this demo, clear inherited project settings for the
command so they cannot select a different installation.

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml -f docker/compose.demo.yml stop
)
```

For development with live reload, use the dev stack.

```bash
cd /path/to/openzev
docker compose -f docker-compose.dev.yml up -d --build
```

Wait a few seconds for services to start, then access:

- **Frontend (UI):** http://localhost:8080 (dev stack: http://localhost:5173)
- **Backend API:** http://localhost:8080/api/v1/ (dev stack: http://localhost:8001/api/v1/)
- **Database:** `127.0.0.1:5432` (PostgreSQL, dev stack only)
- **Message Broker:** `127.0.0.1:6379` (Valkey, dev stack only)

Both data ports bind to loopback. Use an SSH tunnel to reach them from another machine.

To stop the dev stack:

```bash
docker compose -f docker-compose.dev.yml down
```

Never use either of these for real data: they run with `DEBUG=True`, and the
demo seed ships well-known passwords.

## Production with Docker Compose

**Already have data?** [Upgrade the existing database](12-troubleshooting.md#upgrade-an-existing-compose-database)
before starting a release with separate PostgreSQL roles.

Each release ships a ready-made `docker-compose.yml` that runs the published
openZEV images — nothing is built on your server. It starts the application
(`app`: nginx serving the frontend and proxying `/api/` to Django/gunicorn in
the same container), a Celery worker, one Celery Beat scheduler, PostgreSQL and
Valkey on one host. Only the loopback-bound port `127.0.0.1:8080` is published;
PostgreSQL and Valkey are reachable only on the compose network. The images are
signed with cosign and come with an SBOM.

Keep the shared Valkey cache supplied by Compose. The API and Celery workers
use it for signup and password reset requests, reservations and rate limits.
They need the same `CACHE_URL` and `SECRET_KEY`.

### 1. Download the release files

Pick the newest release on the
[releases page](https://github.com/splattner/openzev/releases) and download
`docker-compose.yml` and `env.production.example` into an empty directory:

```bash
mkdir openzev && cd openzev
VERSION=vX.Y.Z   # the newest release tag
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/docker-compose.yml
curl -LO https://github.com/splattner/openzev/releases/download/$VERSION/env.production.example
```

Use the Compose file from the release you want to run. It pins the matching image.
Clear `OPENZEV_VERSION` in both the shell and `.env`. Older images lack the
database setup commands.

### 2. Configure `.env`

```bash
umask 077
cp env.production.example .env
```

Fill in every value. The examples below assume the instance is reached at
`https://zev.example.ch`. By default the frontend port is published on loopback
(`127.0.0.1:8080`) for a TLS proxy on the same host.
[Step 4](#4-put-https-in-front-of-it) also covers a private container network.

| Setting | Example | Notes |
|---|---|---|
| `SECRET_KEY` | *(generated, see below)* | Required for Django signatures |
| `JWT_SIGNING_KEY` | *(generate separately)* | Required for access and refresh tokens. [Upgrade instructions](#signing-key-upgrades-and-rotation) |
| `DJANGO_ADMIN_ENABLED` | `False` | Keep it disabled during preparation. The separate Django site returns 404 once privileged MFA takes effect. Use the platform pages in openZEV. |
| `API_DOCS_ENABLED` | `False` | Keeps Swagger UI and ReDoc off. Turning them on is **potentially unsafe**: both pages run the latest scripts from a public CDN, which could act as any signed-in user who opens them. |
| `ALLOWED_HOSTS` | `zev.example.ch` | Bare hostname(s), comma-separated, no scheme or port |
| `CSRF_TRUSTED_ORIGINS` | `https://zev.example.ch` | Full public origin — set it even though CORS stays empty |
| `TRUSTED_PROXY_CIDRS` | See [proxy addresses](#reserve-proxy-addresses) | Required for Compose. List only the actual proxy addresses and loopback. |
| `CORS_ALLOWED_ORIGINS` | *(empty)* | Leave empty: nginx serves the UI and the API from the same origin |
| `FRONTEND_URL` | `https://zev.example.ch` | JWT issuer, email links and redirects |
| `SECURE_HSTS_SECONDS` | `0` | Set this before first start and keep HSTS off at the proxy until Step 4. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | your SMTP account | Needed for invitations, password resets and invoice emails — see [Email Configuration](10-email-configuration.md) |
| `JOB_FAILURE_ALERT_EMAIL` | *(empty)* | Optional [critical job alerts](10-email-configuration.md#operator-alerts) to one operator mailbox |
| `SDAT_TRANSPORTS` | `{}` | Optional automatic pickup for the [SDAT inbox](05-metering-import.md#sdat-inbox). See the [operator settings](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-sdat-transport.md#operator-contract) |
| `WEBAUTHN_RP_ID` | `zev.example.ch` | Bare domain for passkeys; changing it later invalidates every registered passkey |
| `WEBAUTHN_ORIGIN` | `https://zev.example.ch` | Full origin for passkeys |
| `CREDENTIAL_ENCRYPTION_KEYS` | *(generate separately below)* | Set before upgrading for OAuth, onboarding links and invoice access QR codes |
| `MFA_ENCRYPTION_KEYS` | *(generated, see below)* | Encrypts two-factor secrets; without it nobody can enrol an authenticator app |
| `PRIVILEGED_MFA_ENFORCE_AT` | *(empty for immediate enforcement)* | Optional fixed cutover for upgrades. See [privileged access](11-roles-and-permissions.md#privileged-access) before upgrading |
| `BACKUP_ENCRYPTION_KEYS` | *(generated, see below)* | Encrypts backup archives. In production, openZEV refuses to create backups without a key unless you explicitly set `BACKUP_REQUIRE_ENCRYPTION=False` to allow unencrypted backups. See [Backups](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | *(optional, a Fernet key as for `MFA_ENCRYPTION_KEYS`)* | Encrypts the API keys participants enter to connect Solar Manager. Setting it also switches the [own energy data](20-energy-data.md) feature on (an admin can still switch it off); without it only push and file sources work |

Before **OAuth upgrades**, check that your provider supports PKCE with `S256`.
New accounts need `email_verified: true` unless an admin
enables **Allow missing email-verification claim** for a trusted provider that
omits it. Review the [OAuth upgrade requirements](14-admin-console.md#oauth)
before upgrading an existing deployment.

Generate each key separately in a private terminal with Python 3. The authenticator
and credential key commands need the `cryptography` package. Keep the output out
of logs, tickets and source control.

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # JWT_SIGNING_KEY
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # MFA_ENCRYPTION_KEYS
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # CREDENTIAL_ENCRYPTION_KEYS
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"    # BACKUP_ENCRYPTION_KEYS
```

Use fresh random values per installation. Never reuse a database password or
an encryption key for signing. Save the keys in a secure store outside the server. Losing
`MFA_ENCRYPTION_KEYS` makes enrolled authenticator apps unusable, and losing
`BACKUP_ENCRYPTION_KEYS` makes encrypted backups unreadable.

What each key protects, and what losing it costs:

| Key | Protects | If lost |
|---|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Backup archives **and stored destination credentials** | Encrypted backups and stored S3 secrets needing that key cannot be opened. Keep old keys while retained archives or stored secrets still depend on them; new backups alone do not re-encrypt stored credentials. See [Backups](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | Participants' Solar Manager API keys | Those connections cannot be read and show *Reconnect needed*; each participant enters their key again. Nothing else is affected. Keep old keys in the list while you rotate (`manage.py rotate_integration_key`). |
| `MFA_ENCRYPTION_KEYS` | Two-factor (TOTP) secrets | Authenticator access is affected; it is not the key that opens a backup archive. It is needed when recovering those devices. |
| `CREDENTIAL_ENCRYPTION_KEYS` | OAuth client secrets, onboarding and invoice links | A lost key blocks affected sign-ins, links, rotation and the entire [restore](18-backups.md#protecting-oauth-and-reusable-links) of an affected backup. |
| `SECRET_KEY` | Django admin sessions and short-lived signatures, including reset links | Replacing it invalidates those signatures. Once upgraded, changing this key alone leaves JWT sessions intact. |
| `JWT_SIGNING_KEY` | Access and refresh tokens, including impersonation | All JWT sessions end. Users must sign in again. No stored data needs re-encryption. |

The backend checks this configuration every time it starts. If a required
value is missing or still points at a development host, the database
migration step stops with an error such as `accounts.E003` (hosts),
`accounts.E005` (trusted origins) or `accounts.E006` (email backend). Read
`docker compose logs migrate`, fix `.env` and run `docker compose up -d`.

#### PostgreSQL secrets

For a **new** installation, run this once beside the production Compose file
(the repository root for source builds). Use a separate project and volumes
for development. These commands stop if the directory already exists.

```bash
(
  set -e
  umask 077
  mkdir .db-secrets
  for role in openzev openzev_migrate openzev_runtime; do
    openssl rand -hex 32 > ".db-secrets/$role"
    chmod 0444 ".db-secrets/$role"
  done
)
```

Keep the directory private (mode `0700`, no additional ACLs). Individual
files must be readable when mounted separately into non-root containers.
Protect Docker access and back up the directory securely. Each file contains
a different 64-character lowercase hex password. Keep passwords out of
`.env`, which is shared with the workloads, and out of version control.
Use the [rotation procedure](12-troubleshooting.md#rotate-postgresql-passwords)
to replace them later.

| File and role | Access |
|---|---|
| `openzev` | Cluster administrator for PostgreSQL initialization, role setup and operator recovery |
| `openzev_migrate` | Owns Django tables and applies schema changes |
| `openzev_runtime` | Application, Celery, health checks, backup and restore commands. Can change application data and reset restored counters |

#### Outbound proxies

OAuth sign-in and tariff downloads require direct connections. A matching
`HTTP_PROXY` or `HTTPS_PROXY`, or any `ALL_PROXY`, blocks a request unless
`NO_PROXY` covers its host. A blocked request logs `proxy_required`.
Lowercase variables take precedence, so if Docker sets `no_proxy`, update
that list too.

Where network policy permits direct access, extend the app's `NO_PROXY`
list with token, userinfo and tariff hosts. Include tariff redirect targets
and give the worker the same tariff exceptions for scheduled updates.

Use comma-separated hostnames. Each entry also matches subdomains, so
`example.org` covers `login.example.org`. Python does not support CIDR
ranges or wildcard domains such as `*.example.org` here.

#### Participant inbox uploads

openZEV checks the structure of each new operator PDF locally. The default
file limit is 10 MiB. Use `INBOX_MAX_UPLOAD_BYTES` to lower the server limit.
The upload form always stops at 10 MiB. Allow 11 MiB at the reverse
proxy for the file and form fields. Each account can submit six uploads per
minute by default (`INBOX_UPLOAD_THROTTLE_RATE=6/minute`).

To require a malware scan, mount a trusted local ClamAV daemon's Unix socket
directory in every web container. Give the web user access, set
`INBOX_CLAMD_SOCKET` to the absolute socket path inside the container and
recreate the web containers. Keep signatures current, allow scans up to the
upload limit and keep files, logs and scan results private. Disable external
submissions. A failed scan prevents delivery. Leave the setting empty to
use only the built-in PDF checks.

#### Application logs

Recreate the API, worker and scheduler after changing either log setting.

| Setting | Default | Accepted values |
|---|---|---|
| `LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL` |
| `LOG_FORMAT` | `json` in production, `plain` with `DEBUG=True` | `json`, `plain` |

Run `docker compose logs --no-log-prefix app worker beat` on a release
installation. Collect both stderr (application logs) and stdout (access).
Configure your collector for nested Elastic Common Schema JSON Lines (JSONL).
Startup commands may also print text. Keep `INFO` to see successful requests,
invoice generation and deliveries.

Find an invoice by `openzev.invoice_id`, then follow `http.request.id` into
the worker. Use `openzev.task_id` for retries. Server-generated IDs match
audit directly. Client IDs, including UUIDs, appear as `sha256-` plus the
first 32 hex digits of the SHA-256 fingerprint of the original ID.

Bundled nginx always uses JSONL. Check `nginx.access` for proxy failures
and `openzev.completed=false` for incomplete transfers. Native server
errors are suppressed to protect request data, so socket errors and other
proxy failure details are unavailable. Configure external proxies separately
to exclude paths, queries and headers. Restrict access and retention because
logs can contain account and community IDs. Keep console mail off in production.

#### Private Prometheus metrics

Metrics are off by default. **Anyone who can reach the listener can read
instance totals across all communities.** Restrict access to scrapers.
Keep the port out of host mappings, public proxies and ingress.

Set `METRICS_ENABLED=true` in the environment file and recreate the web
container. In development set it in the shell running Compose. Scrape one
exporter per installation over the private network. Use `backend:9100` in
the split stack or this job for the release stack. Match any overrides of
`METRICS_PORT` or `METRICS_PATH` (default `/metrics`) in Prometheus.

```yaml
scrape_configs:
  - job_name: openzev
    scrape_interval: 30s
    scrape_timeout: 10s
    static_configs:
      - targets: ["app:9100"]
```

Alert on both `up{job="openzev"} == 0` and
`openzev_metrics_collection_success{job="openzev"} == 0`. The first detects
failed scrapes. The second detects missing readings even with HTTP 200.
For delivery failures use `openzev_invoice_emails{status="failed"}`. A
successful retry clears that invoice's failure. `status="unknown"` counts
emails that were interrupted and may have arrived. See the
[metric reference](../specs/2026-09-observability-logging-and-metrics.md#7-private-prometheus-exporter-phase-2a).

#### Security alerts

Load the optional [security rules](https://github.com/splattner/openzev/blob/main/deploy/prometheus/README.md)
in Prometheus and configure Alertmanager. Test with synthetic data and an
isolated receiver. Investigate alerts in the [platform audit log](14-admin-console.md#audit-logs).
Escalate critical alerts to the incident lead immediately. Set an expiry for
protected external copies separately. The local privacy sweep cannot erase them.

#### Request, task and scheduler metrics

To include [workload metrics](../specs/2026-09-observability-logging-and-metrics.md#73-workload-metrics-phase-2b),
also set `METRICS_WORKLOADS_ENABLED=true` and recreate the web, worker and
Beat containers. The web listener includes HTTP latency, request counts
and throttle rejections. Add `worker:9100` and `beat:9100` to the private
targets for task attempts and scheduler activity. Scrape each replica.
Only the web target includes instance-wide gauges.

Compose stores counters in shared memory. If storage fails or runs low,
the web exporter reports `openzev_metrics_collection_success{collector="workload"} 0`.
Workload-only targets fail their scrapes. Check permissions and available
memory, increase the shared memory budget if needed, then restart the affected
workload. A restart resets that replica's counters.

Calculate the rate for each target before adding replicas. For example,
to find views returning server errors per second over the last five minutes:

```promql
sum by (view) (rate(openzev_http_request_duration_seconds_count{status=~"5.."}[5m]))
```

Monitor target availability and alert when
`time() - openzev_celery_beat_last_tick_timestamp_seconds > 60` or
`absent(openzev_celery_beat_last_tick_timestamp_seconds)` persists beyond
startup. Adjust the threshold if you customize the scheduler interval.

#### Reserve proxy addresses

Choose stable addresses **before the first start**. For a host TLS proxy
on a dedicated server, put the following in `docker-compose.override.yml`
next to the release Compose file. Use an unused subnet. With this example
the host proxy reaches nginx through gateway `172.20.0.1`. Set
`TRUSTED_PROXY_CIDRS=127.0.0.1,172.20.0.1` in `.env`.

```yaml
networks:
  default:
    ipam:
      config:
        - subnet: 172.20.0.0/24
          gateway: 172.20.0.1
          ip_range: 172.20.0.128/25
```

For the **split source build**, add this block to that override. The
frontend address stays outside the dynamic allocation range. Use
`TRUSTED_PROXY_CIDRS=127.0.0.1,172.20.0.1,172.20.0.5` in `backend/.env`.

```yaml
services:
  frontend:
    networks:
      default:
        ipv4_address: 172.20.0.5
```

Run `docker compose create` to prepare the network and containers without
starting them. Check the gateway with `docker network inspect openzev_default`
(replace `openzev` with your project name).
When using this override with explicit `-f` flags, include
`-f docker-compose.override.yml` last on every command. For a containerized
TLS proxy, reserve its address on its
private network in the proxy's own Compose file and trust that address
instead of the host gateway. See [step 4](#4-put-https-in-front-of-it)
before publishing the service.

### 3. Start the stack

```bash
docker compose config --images
docker compose run --rm --no-deps bootstrap python compose_postgres.py check
docker compose up -d
docker compose ps -a
```

Check the image list against the release and stop on any error. The `check`
command validates all three files before database initialization. Compose waits for PostgreSQL, runs `bootstrap` to create or verify the two
application roles, then runs `migrate` to apply Django migrations and grant
access. Both jobs must exit successfully before the application, worker
and scheduler start. Inspect `docker compose ps -a` and
`docker compose logs bootstrap migrate` if startup stops. Fix the cause and
rerun `docker compose up -d`. See [database recovery](12-troubleshooting.md#database).

#### Restarts and health

Long-running services restart after crashes and reboots. A stack you stopped with `docker compose stop` stays
stopped until you run `docker compose up -d`. For this to work after a reboot,
Docker itself must start at boot (`sudo systemctl enable docker` on most Linux
servers). With Podman, enable its `podman-restart` service and check that your
version supports the `unless-stopped` policy.
On a reboot the workloads check for pending migrations. Run
`docker compose up -d` to repeat the two setup jobs after an interrupted upgrade.

`docker compose ps` shows the state of `app`:

| Status | Meaning |
|---|---|
| `Up … (healthy)` | The local probe reaches openZEV and its database. Verify the public HTTPS proxy separately. |
| `Up … (health: starting)` | Waiting for the first successful application probe. Migrations have finished |
| `Up … (unhealthy)` | Running, but requests fail. Check `docker compose logs app db`. Docker does not restart a container for being unhealthy |
| `Restarting` | The container keeps exiting, usually because of a configuration error. Check `docker compose logs app` |

The check runs once a minute and appears in the access log as
`oauth-providers-public`.

Stopping or updating the stack can take up to five minutes, because the worker
first finishes the invoice batch, email or backup it is working on.

### 4. Put HTTPS in front of it

With `DEBUG=False` the login and CSRF cookies are marked `Secure`, so browsers
only send them over HTTPS — and the production template redirects HTTP to
HTTPS (`SECURE_SSL_REDIRECT=True`). A public instance therefore needs TLS
termination. A host-installed proxy reaches `http://127.0.0.1:8080`; a
containerized proxy reaches `app:8080` on a private container network, with
the application's host port publication removed. For the split build use
`frontend:8080`. Restrict access to this port to the TLS proxy. It must
replace incoming `X-Forwarded-For` with the connecting client's IP (no port)
and `X-Forwarded-Proto` with the external scheme (`https` for HTTPS).
Forward `Host` and `Authorization` unchanged.

**Set `TRUSTED_PROXY_CIDRS` before starting Compose.** All production
stacks set `NUM_PROXIES=2`. Bundled nginx appends its peer to the client
address. openZEV checks both proxies before using the client IP for audit
and rate limits or accepting forwarded HTTPS. Use comma-separated IPs or
dedicated proxy CIDRs. Write mapped addresses as plain IPv4. Include
`127.0.0.1` for the local health check and fullstack nginx.

| Deployment | Example `TRUSTED_PROXY_CIDRS` |
|---|---|
| Release or source fullstack, host proxy reaching nginx as bridge gateway `172.20.0.1` | `127.0.0.1,172.20.0.1` |
| Fullstack, private TLS proxy container at `172.21.0.5` | `127.0.0.1,172.21.0.5` |
| Split source build with the host proxy above and frontend nginx at `172.20.0.5` | `127.0.0.1,172.20.0.1,172.20.0.5` |
| Split build with the private proxy and frontend nginx above | `127.0.0.1,172.21.0.5,172.20.0.5` |

Verify the actual peer at each hop. The gateway in `docker network inspect`
can differ from the source seen by nginx, especially with rootless networking.
Every listed address is trusted at every hop. Trust a host gateway only
on a dedicated host where no untrusted process can reach the port through
it. Otherwise isolate the proxy on a private network.
Never trust the whole shared network. A missing list stops startup. A wrong
address or missing header can cause an HTTPS redirect loop.

Open the app at the public `https://` URL. Only an explicitly isolated local
smoke test should set `SECURE_SSL_REDIRECT=False`.

Deploy the frontend and API together. Preserve the browser’s `Origin` header.
After an upgrade, reload old tabs and restart pending OAuth sign-ins.

Use a domain where you trust every site that can set cookies for the parent
domain. For `accounts.W003`, compare `FRONTEND_URL` with `CSRF_TRUSTED_ORIGINS`.
Omit spaces, paths, trailing slashes and port 443. For `csrf_origin` or
`csrf_referer` in the logs, also check the browser’s origin and forwarded
HTTPS scheme. For `csrf_cookie` or `csrf_token`, check cookie settings.

**HSTS at the HTTPS proxy.** Leave `SECURE_HSTS_SECONDS=0` in Django.
If you change `.env`, recreate the app with `docker compose up -d`.
Check redirects, certificate renewal and sign-in, then uncomment the
HSTS lines for your proxy below. Verify exactly one `Strict-Transport-Security`
header with `max-age=300` on HTTPS pages, assets, API responses and errors
before raising it to `31536000` (one year).

Leave preload off. Enable `includeSubDomains` only if every current and
future subdomain supports HTTPS. To withdraw HSTS, send `max-age=0` over
HTTPS. Removing the header leaves the policy in browsers until expiry.
A parent domain's policy can still apply.

**Caddy** obtains and renews the certificate on its own. With Caddy installed
on the same host, this is the whole `Caddyfile`:

```caddyfile
zev.example.ch {
    # header Strict-Transport-Security "max-age=300"
    reverse_proxy 127.0.0.1:8080
}
```

If Caddy runs as a container in this compose project instead, put it on the
same private network, remove the application's `ports` mapping, and point it
at the service: `reverse_proxy app:8080`.

**Traefik** (v2 or v3, with the Docker provider, an HTTPS entry point and a
certificate resolver you already run) routes by container labels. Add a
`docker-compose.override.yml` next to `docker-compose.yml`; Compose merges it
automatically. It joins `app` to Traefik's network and stops publishing port
`8080`, so the only way in is through Traefik:

```yaml
services:
  app:
    ports: !reset []            # needs Docker Compose 2.24 or later
    networks:
      - default
      - proxy
    labels:
      - traefik.enable=true
      - traefik.docker.network=proxy
      - traefik.http.routers.openzev.rule=Host(`zev.example.ch`)
      - traefik.http.routers.openzev.entrypoints=websecure
      - traefik.http.routers.openzev.tls.certresolver=letsencrypt
      # - traefik.http.middlewares.openzev-hsts.headers.stsseconds=300
      # - traefik.http.routers.openzev.middlewares=openzev-hsts
      - traefik.http.services.openzev.loadbalancer.server.port=8080

networks:
  proxy:
    external: true              # the network Traefik is attached to
```

Replace `proxy`, `websecure` and `letsencrypt` with the network, entry point
and resolver names from your Traefik setup, and `zev.example.ch` with your
domain. On older Compose versions, delete the `ports` line and remove the
`127.0.0.1:8080:8080` mapping from `docker-compose.yml` by hand.

Reserve Traefik's IP on the external `proxy` network in Traefik's own
configuration. Keep `forwardedHeaders.insecure` off and exclude untrusted
sources from `forwardedHeaders.trustedIPs`. After setup, compare recent
`auth.login` audit addresses for sign-ins from two different networks.
A shared public IP still shares a rate limit. In an isolated staging
configuration, check that a synthetic request carrying a different
`X-Forwarded-For` through the TLS edge still records the known source IP.
For [redirect loops or shared limits](12-troubleshooting.md#shared-429-errors),
check the backend's `proxy-chain-rejected` warnings. For custom chains see the
[proxy reference](../../charts/openzev/README.md#reverse-proxies-and-num_proxies).

Preserve openZEV's `Cache-Control: private, no-store` header. If your proxy or
CDN caches responses, bypass the cache for the API (`/api/`), the optional
admin site (`/admin/`) and token pages, including redirects and errors.
Match token pages case-insensitively (`/i/`, `/join/`, `/signin/`, `/verify-email`,
`/reset-password`, `/confirm-email-change` and `/oauth/callback`).
Fingerprinted files under `/assets/` can still be cached for a year.

> **Keep media private.** The supplied production configuration does not serve
> `/media/`. Custom proxies and storage must also prevent direct access to
> invoice files and export ZIPs. openZEV serves downloads through the API.
> A valid [participant invoice link](02-zev-setup.md#participant-access-from-the-invoice)
> also lets its holder download that invoice without signing in.

### 5. Create the first admin account

See [Creating the first admin account](#creating-the-first-admin-account) below.

### 6. Back up and update

**Privileged accounts require two factors immediately by default.** Before deploying, [check the sign-in methods, recovery and credential rotation](11-roles-and-permissions.md#privileged-access). To stage the change, set the same fixed `PRIVILEGED_MFA_ENFORCE_AT` on every server before the first restart.

Before upgrading, check [outbound proxy settings](#outbound-proxies) and
retain a [verified backup for rollback](18-backups.md#upgrading-and-rolling-back).
If you use a shared HTTP cache, enable the [cache bypass rules](#4-put-https-in-front-of-it)
before starting the upgrade.

#### Signing key upgrades and rotation

**Before upgrading**, add a fresh `JWT_SIGNING_KEY` using [step 2](#2-configure-env).
Keep a strong `SECRET_KEY` if you know how it was generated. Each signing key
needs at least 32 random bytes. Existing Base64 or hex encodings of 32 random
bytes work. Keep your database password and encryption keys unchanged.

Supply literal values instead of django-environ `$VARIABLE` references. In
Compose `.env` files, single-quote values containing `$` to prevent interpolation.

1. Schedule downtime. Ask users to save their work, drain traffic and stop all
   old application processes. This first upgrade ends all JWT sessions, including
   Bearer access and saved admin tokens during impersonation.
2. Give every Django process the same keys and `FRONTEND_URL`, including workers,
   Beat and the optional metrics exporter. Recreate them together.
   - **Compose** — run `docker compose up -d`. `docker compose restart` keeps the old environment.
   - **Kubernetes** — follow the [chart upgrade steps](../../charts/openzev/README.md#django-and-jwt-signing-keys).
3. Verify sign-in and token refresh before reopening traffic.

Use the same procedure for rotation. Changing `JWT_SIGNING_KEY` or the issuer
ends JWT sessions immediately. Rotate `SECRET_KEY` separately for Django
signatures. If both may have leaked, replace both. API keys survive rotation,
so [review and revoke unfamiliar keys](16-api-keys.md#revoking-a-key).

**Rollback.** This change adds no database migration. Before starting a compatible
older version that signs JWTs with `SECRET_KEY`, generate a fresh `SECRET_KEY`.
Reusing the previous key can make unexpired tokens valid again.

#### Other upgrade requirements

**Upgrading from one-hop Compose.** Before deploying, make the TLS edge
overwrite **both** `X-Forwarded-For` and `X-Forwarded-Proto`. Passing through a
client-supplied address now lets the client choose its audit and rate-limit
identity. Set [`TRUSTED_PROXY_CIDRS`](#4-put-https-in-front-of-it) and
`NUM_PROXIES=2` in the environment file. Update the Compose file and images
together. The service definition overrides the hop count and supplies the
new health check. For rollback restore the old files and images together.
Existing audit entries retain their original addresses.

If the existing Compose-managed network needs a different subnet, schedule
downtime. After backing up and draining jobs, run `docker compose down` with
the old files **without `-v`** to keep the volumes. Keep the project name
and volume names. [Reserve proxy addresses](#reserve-proxy-addresses) in
the new configuration, pull or build the new images, run `docker compose create`
and verify the gateway and proxy addresses before `docker compose up -d`.
Use the same procedure if you need to restore the old subnet.

Review audit access and retention. New events can show client IPs where
readers previously saw a proxy. Admins see all events. Managers and viewers
can read addresses on events in their communities. Audit exports omit IPs.
The privacy sweep clears them after `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS`
(default 365 days, zero retains them).

**When upgrading public links**, update the frontend, API and all workers
together. Forward the `Authorization` header, bypass shared caches and purge
cached entry pages and public API responses. Reload open tabs. Old printed
codes still work. To keep newly issued links usable, roll back only to a
version that can open links containing `#` and accepts the matching API requests.
Delivered copies retain their original QR.

If your reverse proxy requires HTTP Basic authentication, check its rules for
`/api/v1/public/invoices/` before upgrading. Invoice, chart and PDF requests
already use `Authorization` for the invoice link. They cannot send Basic
credentials in the same header.

**Password upgrade.** Scripted `createsuperuser` passwords now need at least 15
characters. Older versions sometimes removed outer spaces. If a saved login
fails, try it without those spaces. After a rollback, passwords newly created
with outer spaces may require an email reset. Reverting cannot restore revoked
sessions or sign-in links.

**Production requires PostgreSQL.** With `DEBUG=False`, set `DATABASE_URL` to
a `postgres://` or `postgresql://` URL before upgrading. Compose sets this
automatically. For Helm, use `database.url` or the existing database secret.
Both application images now omit the MySQL driver.

**First upgrade to separate PostgreSQL roles requires downtime.** For PostgreSQL
18 (including openZEV v1.32.0) to 19, [move the database and media to fresh volumes](12-troubleshooting.md#move-a-compose-database-and-its-media-to-fresh-volumes).
If the PostgreSQL major version and mount are unchanged, [adopt the existing database](12-troubleshooting.md#upgrade-an-existing-compose-database).
Changing `OPENZEV_VERSION` alone leaves old stacks using the administrator.

**Signup and password reset emails.** Older Celery workers discard the new
delivery task. Pause requests to `/api/v1/auth/register/` and
`/api/v1/auth/password-reset/` at the proxy during the Compose or Helm update.
Resume once migrations have finished and all workers are current. Check the
workers' SMTP settings, `FRONTEND_URL` and registration override against the
API configuration.

**Invoice email recovery.** Before upgrading across `invoices.0036`, let queued
invoice jobs finish. The first recovery check also looks at older invoices.
If the latest email log shows a send at or after approval at least 30 minutes
ago, openZEV marks the approved invoice as sent unless the participant is
archived. On first delivery this can add the stored PDF to the participant's
inbox and notify them. The check never emails the invoice again.

**Printed invoice links.** Before `invoices.0040`, pause traffic and scheduled
jobs, let invoice jobs finish and stop the old web and worker processes.
An old worker could overwrite a new PDF with a revoked code.
The upgrade can disable codes even on reprints. A rollback leaves them disabled.
Search the [audit log](14-admin-console.md#audit-logs) for `invoice_link.legacy_retired`
to find invoices that may need [replacement PDFs](09-invoice-management.md#revoking-a-link).

> **Maintenance required.** Stop old writers and workers before automatic
> Compose migration. Follow the [credential provenance steps](../credential-provenance-upgrade.md)
> for `accounts.0028`, `0029`, `0034` and `0035`–`0036` (MFA recovery codes) and the
> [OAuth and link upgrade](18-backups.md#protecting-oauth-and-reusable-links)
> for `accounts.0037_protect_login_credentials`. Skip the ordinary restart below.
> Keep PostgreSQL on its current major version.
> Switching from 18 to 19 requires a separate [database upgrade](https://www.postgresql.org/docs/current/upgrading.html).

> **Browser sessions.** For `accounts.0040_browser_session`, [drain all old workers
> before upgrading and retire sessions before rollback](../browser-session-upgrade.md).
> Everyone must sign in again.

- Set up backups of the database **and** the `backend_media` volume (invoice
  PDFs) before billing real participants — see [Backups](18-backups.md).
- For subsequent upgrades, block traffic, drain jobs and stop the application
  processes with `docker compose stop app worker beat`. Download the new
  release's `docker-compose.yml`. Remove version overrides and verify the
  images with `docker compose config --images`. Read the release notes and
  make a backup before upgrading.
  Reapply local network settings and port restrictions.

  ```bash
  docker compose pull
  docker compose up -d
  ```

If your proxy or CDN cached private responses, purge them once all old
backend and nginx instances have stopped.

**If you maintain your own copy of the compose file**, `OPENZEV_VERSION` updates
only the images. Take these settings over from the new release's
`docker-compose.yml`, then run `docker compose up -d`:

- Set `NUM_PROXIES: 2` under `app.environment` (`backend.environment` for
  the split source build). This overrides the value in the environment file.
  Set `TRUSTED_PROXY_CIDRS` in the environment file as described in [step 4](#4-put-https-in-front-of-it).
- The database secrets, setup jobs, environment and dependencies as a unit.
- `restart: unless-stopped` on long-running services, including `db` and `valkey`.
- The `healthcheck` block of `app`. If you changed the container port, change it
  there too.
- `stop_grace_period: 5m` on `worker`.

The `app` container now stops when its web server or application process stops.
Without a restart policy it then stays down.

When upgrading from a release that shipped Redis, the message broker and cache
service is now Valkey, a Redis-compatible server, and the compose service is
called `valkey` instead of `redis`. Nothing needs to be migrated: the broker
and cache hold no data you need to keep (queued tasks are short-lived and the
cache refills itself), and the connection URLs keep the `redis://` scheme.
Run `docker compose up -d --remove-orphans` once to remove the old `redis`
container. If you run your own Redis instead of the bundled one, you do not
have to replace it. On Kubernetes, `valkey.url` / `valkey.cacheUrl` replace
`redis.url` / `redis.cacheUrl` in the Helm values; the old keys keep working
when set (see the [chart README](../../charts/openzev/README.md#upgrading-from-redis)).

When upgrading to the participant-link protection, existing independent accounts
keep their passwords, sessions and API keys. If the update happens between the
password and two-factor steps, restart sign-in; the old challenge is no longer
accepted.

**First upgrade to the hardened images:** the container's HTTP port changes
from 80 to 8080, host publication becomes loopback-only, and processes run as
UID/GID 10001. Replace the release Compose file and update custom proxy ports;
direct LAN access to `http://server:8080` is replaced by the HTTPS proxy above.
HTTP redirects by default. Check the HSTS settings in [Step 4](#4-put-https-in-front-of-it)
before exposing the site. Older templates enable one year of HSTS.

**Upgrading to prefixed cookies.** Drain old instances and deploy both
tiers together. Reload open tabs, sign in again and restart pending OAuth
flows. After rollback, unexpired legacy cookies may work again. Clear site
data and revoke earlier sessions if they must stay signed out.

Give openZEV a dedicated hostname. Browsers send sign-in cookies to every
path on that host. Keep cookies out of logs.

Back up the database and media, then stop every application writer before
migrating existing media ownership. For the downloaded release stack:

```bash
docker compose stop app worker beat
docker compose pull
docker compose run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose up -d
docker compose ps
```

Confirm that sign-in works over HTTPS and that an upload and invoice PDF
generation succeed. See [Building from source](#building-from-source) for
source-stack migration commands; Kubernetes operators should also read the
[chart upgrade guidance](../../charts/openzev/README.md#production-hardening).

### Synology NAS (Container Manager)

On a Synology NAS the release file runs as a *Project* in **Container Manager**
(called *Docker* before DSM 7.2). You need DSM 7.2 or later on a model that
supports Container Manager.

1. In **File Station**, create a folder for the stack, for example
   `docker/openzev`, and copy `docker-compose.yml` into it (download it as in
   [step 1](#1-download-the-release-files)).
2. Fill in the settings from [step 2](#2-configure-env) and save them as a file
   named `.env` in the same folder — for example by editing
   `env.production.example` on your computer and uploading it as `.env`.
   File Station hides names that start with a dot. Also create the
   [PostgreSQL secrets](#postgresql-secrets) in that folder over SSH. Verify
   that the project supports file secrets and successful-completion dependencies.
   Before creating the project, put the [network settings](#reserve-proxy-addresses)
   directly in the project Compose file. Any local process reaching the port
   through the trusted gateway could assert a client IP. Use DSM as the edge
   only if you can isolate access and replace both headers. Otherwise use a
   private proxy container with a reserved IP and remove the host port.
3. Open **Container Manager → Project → Create**, enter a name such as
   `openzev`, choose the folder as the **Path**, and pick **Use existing
   docker-compose.yml**. Click through the remaining pages and finish with
   **Done**. DSM pulls the images and starts the stack.
4. Create the first admin account as in
   [Creating the first admin account](#creating-the-first-admin-account). Use
   the project's `app` container: SSH into the NAS and run
   `sudo docker compose exec app …` from the project folder, or open a
   terminal on the `app` container under **Container Manager → Container**.

Things that differ from a plain Linux server:

- **Port.** The stack publishes `8080`. If another package already uses it,
  change the host port in `"127.0.0.1:8080:8080"` in `docker-compose.yml`, for
  example `"127.0.0.1:8088:8080"`, and use that port below.
- **HTTPS.** Let DSM terminate TLS: get a certificate under **Control Panel →
  Security → Certificate**, then add a rule under **Control Panel → Login
  Portal → Advanced → Reverse Proxy** from `https://zev.example.ch` (port 443)
  to `http://localhost:8080`. Set `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`,
  `FRONTEND_URL` and the passkey settings in `.env` to that address as in
  step 2, and forward the name and ports from your router. Configure the proxy
  to replace both forwarded headers and set the trusted addresses as in
  [step 4](#4-put-https-in-front-of-it).
- **Restarts.** The project uses the same
  [restart settings](#restarts-and-health) as on any other server. After a NAS
  reboot, check it once under **Container Manager → Project**.
- **Updating.** Follow the [upgrade warning](#6-back-up-and-update) before restarting.
  Use the new release's `docker-compose.yml` and clear `OPENZEV_VERSION`.
  Reapply local network settings and port restrictions.
  For subsequent upgrades run `sudo docker compose pull` over SSH
  followed by `sudo docker compose up -d` in the project folder. Make a backup
  first. On the first upgrade to UID 10001, also follow the
  [media ownership migration](#6-back-up-and-update).
- **Backups.** The database and invoice files live in Docker volumes, which
  DSM's own backup tools do not include by default. Set up the backups
  described in [Backups](18-backups.md), and send them to a location outside
  the NAS.

### Building from source

To build the images yourself — for a patched checkout, or a platform the
published images do not cover — use a copy of the repository instead:

```bash
git clone https://github.com/splattner/openzev.git
cd openzev
git checkout vX.Y.Z   # pick the newest release tag; main may be unstable
umask 077
cp backend/.env.production.example backend/.env   # fill in and create the network override as in step 2
# Create the PostgreSQL secrets from step 2 here, beside the Compose files.
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml build
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml run --rm --no-deps bootstrap python compose_postgres.py check
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d
```

`docker-compose.fullstack.yml` is the same single-application-container stack
as the release file, built locally and reading `backend/.env`. The repository
also contains `docker-compose.yml`, which builds the frontend (nginx) and the
backend as two containers. Both use the [HTTPS proxy setup](#4-put-https-in-front-of-it)
and [restart settings](#restarts-and-health) above. In the two-container stack,
`backend` shows the health status instead of `app`. Pass
`-f docker-compose.fullstack.yml -f docker-compose.override.yml` to every
`docker compose` command for the fullstack stack with the network override.
Omit `-f docker-compose.override.yml` if you keep all settings in the base file.
To update, back up the database and media, check out
the new tag, then rebuild and restart, subject to the
[upgrade warning](#6-back-up-and-update).

On the first upgrade from root-running images, migrate ownership while writers
are stopped. For source-built fullstack:

```bash
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml stop app worker beat
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml build
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d
```

For the split frontend/backend source stack:

```bash
docker compose stop backend worker beat
docker compose build
docker compose run --rm --no-deps --user root backend chown -R 10001:10001 /app/media
docker compose up -d
```

Verify uploads and invoice PDF generation after either migration.

## Production on Kubernetes (Helm)

The Helm chart deploys the frontend, backend, a Celery worker, one Celery Beat
scheduler, an Ingress and a volume for invoice files. It does **not** deploy
PostgreSQL or Valkey (Redis works too) — provide both yourself (a managed service or a separate
chart).

Before upgrading an existing release, check the [one-time Beat migration](../../charts/openzev/README.md#celery-beat).

1. If the namespace does not exist, run `kubectl create namespace openzev`.
   For a different namespace, change its name here and after each `-n`.
2. Copy the [chart example](../../charts/openzev/README.md#example-values) to `values-prod.yaml`.
   Set your domain, trusted origins, passkey domain, database and Valkey endpoints,
   SMTP settings and ingress. Production [backups](../../charts/openzev/README.md#backup-encryption-key)
   require a key by default. Add its Secret reference and those for
   [authenticator apps](../../charts/openzev/README.md#two-factor-encryption-key) and
   [pull integrations](../../charts/openzev/README.md#integration-encryption-key) if you use them.
3. [Generate the keys](#2-configure-env) and [create the Secrets](../../charts/openzev/README.md#use-as-a-helm-repo)
   for the database URL, `SECRET_KEY`, `JWT_SIGNING_KEY`, SMTP password and configured keys
   in the `openzev` namespace.
4. Install the chart in the same namespace.

   ```bash
   helm repo add openzev \
     https://splattner.github.io/openzev
   helm repo update
   helm upgrade --install openzev \
     openzev/openzev -n openzev \
     --wait -f values-prod.yaml
   ```

5. [Create the first admin account](#creating-the-first-admin-account).

For an existing installation, check [signing key upgrades and rotation](#signing-key-upgrades-and-rotation)
before deploying.
Stop old pods before migrating across these credential changes. Rolling
updates can leave old pods reading renamed columns. Follow the
[credential provenance rollout](../credential-provenance-upgrade.md) for
`accounts.0028`, `0029`, `0034` and `0035`–`0036` (MFA recovery codes). For `accounts.0037_protect_login_credentials`,
configure the same Secret for migration, backend and worker and follow
the [OAuth and link upgrade](18-backups.md#protecting-oauth-and-reusable-links).

Helm also requires the [browser session maintenance procedure](../browser-session-upgrade.md)
when crossing `accounts.0040_browser_session`.

The ingress needs TLS for the same reason as above (`Secure` cookies), and the
backend runs the same configuration check on start. For every chart value,
including TLS, existing secrets, `backend.numProxies` and `backend.trustedProxyCidrs`, see the
[chart README](../../charts/openzev/README.md).

To enable [private Prometheus metrics](#private-prometheus-metrics), use
the [chart's metrics settings](../../charts/openzev/README.md#private-prometheus-metrics).
The exporter has its own internal Service.

For an existing media PVC, see the chart's [media upgrade guidance](../../charts/openzev/README.md#media-pvc)
before switching from root-owned files to UID 10001.

## Creating the First Admin Account

A fresh production instance has no accounts, and the login page has no way to
create an admin. Create the first one from the command line with Django's
`createsuperuser` command, run inside the backend container. It asks for a
username, an email address and a password:

```bash
# Docker Compose (release docker-compose.yml)
docker compose exec app python manage.py createsuperuser

# Built from source with the two-container docker-compose.yml
docker compose exec backend python manage.py createsuperuser

# Kubernetes (release "openzev" in namespace "openzev")
kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py createsuperuser
```

The account gets the **admin** role. You sign in with the **email address**,
not the username. Choose a unique password of 15 to 1024 characters.
openZEV also checks scripted setup. A weak password stops account creation
even if you accept Django’s bypass prompt. See [passwords](11-roles-and-permissions.md#passwords).

To create the account from a script instead of interactively, pass the
password from your secret manager through the exported `DJANGO_SUPERUSER_PASSWORD` variable.

```bash
: "${DJANGO_SUPERUSER_PASSWORD:?Set and export DJANGO_SUPERUSER_PASSWORD}"
export DJANGO_SUPERUSER_PASSWORD
docker compose exec -e DJANGO_SUPERUSER_PASSWORD app \
  python manage.py createsuperuser --noinput --username admin --email admin@example.ch
```

Then:

1. Open the instance in the browser and sign in with that email address and
   password.
2. Follow the setup prompt to register a passkey or authenticator app, save the
   recovery codes securely, then sign in again with two factors.
   During a staged upgrade, start under **Account → Security**.
3. Create the other people's accounts in **Platform → Accounts → Users**, or
   create a community and its first manager with the wizard in **Platform → ZEVs** —
   see [Platform Administration](14-admin-console.md).
4. **Self-registration is on by default.** Anyone who can reach the sign-in page
   can register, verify their email and create a community as its issuer and manager.
   To limit sign-up, turn it off under **Platform → Settings → Functions**,
   or set `FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false` in `.env` and recreate
   the application and worker containers.

Before opening access to others, check a second administrator can sign in.
For lost credentials, follow the [recovery procedure](11-roles-and-permissions.md#locked-out).

## Demo Accounts

In the localhost demo, select **Set this up later** to continue with just a password.
Never expose the demo publicly.

Run `scripts/start-demo-environment.sh` or [reload the demo data](#resetting-demo-data)
to try these accounts. ZEV 1 is **ZEV STWEG Sonnenhof** and ZEV 2 is
**ZEV Sonnenfirma AG**. Sign in as the issuer or property manager to switch
between them.

- Admin: `admin@openzev.local` / `admin1234`
- Issuer and manager: `owner@openzev.local` / `owner1234`
- Participant (ZEV 1): `anna@openzev.local` / `anna1234`
- Participant (ZEV 1, flat 2 + parking space with charger): `ben@openzev.local` / `ben1234`
- Participant (ZEV 2): `clara@openzev.local` / `clara1234`
- Viewer (ZEV 1, read-only): `viewer@openzev.local` / `viewer1234`
- Property manager (both ZEVs): `manager@openzev.local` / `manager1234`
- Former participant (ZEV 1, moved out): `former@openzev.local` / `former1234`
- Joint household (ZEV 1): `household@openzev.local` / `household1234`
- Organisation participant (ZEV 1): `organisation@openzev.local` / `organisation1234`
- Manager of ZEV 1 by grant + participant of ZEV 2: `mixed@openzev.local` / `mixed1234`
- Viewer of ZEV 1 until 31 March next year (Treuhand): `treuhand@openzev.local` / `treuhand1234`
- No ZEV yet, may set one up: `newcomer@openzev.local` / `newcomer1234`
- Pending invitation (ZEV 2 viewer, no password yet): `invitee@openzev.local`

"Last year" below means the year before `--end-date`.

- **Dated issuer:** Otto Vorbesitzer (no login) issued the flagship's invoices until
  30 June last year, Paula Producer from 1 July.
- **Tenant change:** Maria left flat 3 after Q1 last year and the Musters took over the
  same meter. Maria's login shows only her one invoice; she has moved away since, and
  that invoice keeps her old address.
- **Parties that are not participants:** the Verwaltung Muster AG represents the
  flagship and manages it through that role; Hans Hauswart is a contact without access.
- **Landowners:** each house of the second ZEV has its own (Paula, Clara, Lukas). The
  role grants no access.

### Exploring the demo

- Compare **ZEV STWEG Sonnenhof** (quarterly billing, VAT included) with
  **ZEV Sonnenfirma AG** (monthly billing, itemised tariff bands and shared fees).
- In Sonnenhof, open **Metering Points** as a manager. Flat 3
  (`CH-DEMO-CONS-0004`) shows its previous tenant in the row. Choose
  **History (20)** on the workshop meter (`CH-DEMO-CONS-0006`) to search
  its earlier rentals.
- Open **Data quality** to find a 12-day gap on a Sonnenhof meter. The demo
  skips the gap if those days would overlap a billed period.
- Sign in as Anna and open **My documents** to see her invoices and annual statement.

Sonnenhof also has **Netznutzung dynamisch**, linked to a synthetic price
source with quarter-hourly prices from the start of the quarter containing
`--end-date` through the following day. The tariff starts after all seeded
invoice periods, so their totals are unchanged. Fetching is disabled and the
source URL is a reserved `.invalid` host, so seeding never calls a tariff API.
Re-seeding keeps the stored prices.

The sample SDAT correction changes two actual billed readings after invoicing and
records their before/after values. Affected invoices are flagged for review, so
replacement invoices can show the recalculated amounts; issued originals keep
their original totals.

If the seed transaction fails, existing invoices and PDFs remain unchanged.
PDF generation and cleanup run separately after the database commit.

### Resetting Demo Data

To reload the demo dataset:

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml -f docker/compose.demo.yml \
    exec backend python manage.py seed_demo
)
```

This refreshes readings, invoices, Anna’s PDFs, import and email logs and audit events.
It extends the synthetic price series through the day after `--end-date`.
Its stored price history and issued contract snapshots are retained.

By default, `--end-date` is today and `--start-date` is the start of the
complete quarter before that end date. Both dates accept `YYYY-MM-DD`; use
`--end-date` to reproduce a historical window and `--start-date` to override
its default start.


## First-Time Setup

This tour uses the demo accounts. On a production instance, sign in with the
admin account you [created above](#creating-the-first-admin-account); the
pages look the same, just without data.

### 1. Login

1. Navigate to http://localhost:8080 (or your instance's `https://` URL)
2. Sign in with your email address and password. If you forgot your password, select [**Forgot your password?**](12-troubleshooting.md#forgot-password).
3. Managers land on **Overview** and participants on their personal dashboard.
   Self-registrants without a community can set up their ZEV. Other unlinked accounts see a link to **Account settings**.

![Login page](screenshots/01-login.png)

A temporary password expires 24 hours after the account was created. Complete
any two-factor challenge and choose a different password before opening your
account or community. If the password expires, [request a reset link](12-troubleshooting.md#forgot-password).
You can also sign out during setup.

To set up your own community, select **Create account** if
[self-registration](02-zev-setup.md#option-a-self-registration) is enabled.
If you received an invitation, open the emailed link, complete any two-factor
prompt and set your password.
For [privileged access](11-roles-and-permissions.md#privileged-access), add a
passkey or authenticator app when prompted, save your recovery codes, then sign
in again. If the setup period ends before you set a password,
use **Forgot your password?** to request a new link.

If the security check fails during sign-in from an email, retry at the code
prompt if it’s open. Otherwise
reopen the original email link in the same browser. If the problem persists,
ask the operator to check the configured frontend origin.

After successful sign-in, **Retry** reloads only your account. A link or code
may already be spent. If **Check sign-out** reopens your account, sign out
again before leaving the device.

When signing in or linking an account with an OAuth provider, complete the flow
in the same browser, one attempt at a time. Starting a second login or link
attempt in another tab replaces the previous pending attempt in that browser;
if that happens, restart sign-in from the login page. An attempt whose callback
has already been accepted can still finish.

The interface follows your browser's language (German, French, Italian or
English). Select your name or initials at the foot of the sidebar to change
the **Language**, open **Account** or choose **Logout**. The menu also shows
the openZEV version and links to the source code. This browser remembers
your choice of language. Invoice and contract PDFs use the community’s
**Invoice language**.

Select the community name above the page title to switch communities.
A check mark identifies the current community. **Viewer (read only)** indicates limited
access. The [notification bell](22-notifications.md) appears on the right
or in the top bar on phones.

After a participation ends, use **Switch community** on **My documents**
to return to another community. Your document filters stay the same.

Scroll or swipe to reveal hidden tabs. Use **Left** and **Right** between
tabs. In Reports, **Enter** or **Space** opens the focused document.

Overview, Energy balance (including Analysis), Reports, Billing, community
Settings and Metering offer **Retry** if the community list fails to load.
A failed refresh keeps the previous community and its content visible with
a warning.

If no community is available, an admin can open **ZEVs** to create one; an
account without community access should ask an administrator to grant it.

### 2. Explore as Admin

If logged in as admin:
- Go to **Platform → Overview** to see system-wide KPIs
- View **ZEVs**, **Accounts**, **Invoices**, and **Settings** (regional/VAT)
- To work inside a community: open **Platform → Overview → ZEVs** and click **Manage** on a row — this selects the ZEV and takes you to its operational Overview. (Under `/admin` pages show **Platform administration** above the title instead of a community.)
- For keyboard access, open the community name or the account button with Enter or Space, move through the options with the arrow keys (community list) or Tab (account menu), and press Escape to close it. After choosing a community, focus returns to its name. On mobile, Escape closes the navigation drawer and returns focus to its menu button.
- Once signed in, the first Tab on a page reaches **Skip to main content**, which jumps past the navigation. After you open another page, focus starts at its title; switching tabs or changing filters keeps focus where it was. The browser tab shows the page and the community, e.g. *Billing · Muster ZEV – openZEV*.

### 3. Explore as a Manager

![Manager Overview](screenshots/02-dashboard.png)

If logged in as a community's manager:
- Go to **Overview** for setup guidance and billing work grouped by period
- Go to **Energy balance** to analyse production, consumption, self-consumption, and grid exchange for a period
- Open [**Energy balance → Analysis**](06-metering-analysis.md#analysis) to investigate changes in grid use and see when the ZEV exported energy
- Go to **Settings** to configure your community parameters (General · People & access · Billing & payment · Documents & emails · Audit log · Export/transfer)
- Go to **Participants** to view member list
- Go to **Metering Points** to see participant meters
- Go to **Metering** for consumption charts, data quality, and import history
- Go to **Tariffs** to configure energy pricing
- Go to **Billing** to generate and manage invoices and inspect/retry email delivery
- Go to **Reports** for the annual report (self-consumption, self-sufficiency, participant savings), [billed electricity costs](09-invoice-management.md#export-billed-electricity-costs-as-excel), annual statements and tax overviews
- Go to **Documents** to see what has been delivered to participants, and to issue or upload documents
- If you are also a participant (or hold a metering point yourself), the **Personal** block of the menu has **My metering points** and **My documents**

**Overview** lists [billing work by period](09-invoice-management.md#billing-work-by-period-overview),
oldest first.
Expand **Checked and complete** to see which checks have passed.

![Completed billing checks expanded](screenshots/02d-dashboard-completed-checks.png)

![Manager Energy balance](screenshots/02c-energy-balance.png)

Energy-flow cards name the selected community in both Energy balance and the
participant dashboard.

In **Per Participant**, longer bars mean higher metered consumption. The
colours show the split between **From ZEV** and **From Grid**. Both columns
give the amounts in kWh.

Consumption and production charts in **Energy balance** stack when the panel
is narrow.

The **Energy balance** and participant dashboard date selectors update the
page URL. Bookmark or share a link with `period_start` and `period_end` to
return to that exact range, including a custom range, after reload or browser
Back. The overview defaults to the current billing period, **Analysis**
to the last 28 complete days and **Savings** to the previous billing period.
Changing community or billing interval resets the active tab to its default.
Switching community also clears any selected participant.

In the participant table, Tab to a name and press Enter or Space to filter the
charts; swipe the table horizontally on narrow screens to see every column.
With at least two rows, click a column header to sort; numeric columns start
with the highest value. Tables with more than 100 participants offer page
controls below the table.
The selected participant’s name stays visible while the energy overview loads
or cannot load. Use **Retry** if the consumption profile fails.

### 4. View as Participant

Sign in as Anna or Ben.

- **Dashboard** shows your selected community's energy overview
- [**Dashboard → Analysis**](06-metering-analysis.md#analysis) shows when you used electricity and how much came from the ZEV
- [**Dashboard → Savings**](06-metering-analysis.md#estimate-your-savings) compares your electricity costs with and without the ZEV
- **My documents** lists delivered documents, including invoices with their amounts and payment status.
- **Annual statement** shows the yearly statement and financial summary your community issued to you

![Participant Dashboard](screenshots/02b-participant-dashboard.png)

Both receive a tariff overview and a notice. Anna also receives invoice
PDFs and an annual statement. Ben’s invoices have no PDFs, so they do
not appear in **My documents**.

If the consumption profile fails to load, select **Retry**.

Your consumption cards, chart and energy flow include personal-meter
consumption and your weighted community-meter share, even without a personal
meter. When several current records have consumption, the flow combines them
into a **Total consumption** node. Disabled communities contribute no consumption.

Choose **Account** from the user menu. **Profile** opens directly on your
personal details. Use **Security** to manage sign-in and **Tokens & keys**
to manage your credentials. The [Teams tab](11-roles-and-permissions.md#teams)
shows your teams and lets team admins manage members.

![Account profile](screenshots/16-account-profile.png)

When a list shows warning triangles, the **Needs attention** key explains
the symbol. The message beside each triangle identifies the issue. An
underlined message opens the place where you can address it.

## Dialogs and actions

Use Tab or Shift+Tab to move between dialog controls. Escape closes an open
dropdown or calendar first; otherwise Escape or **Close** dismisses the dialog. Background controls are unavailable until the top dialog
closes. If a form holds changes you have not saved, **Close**, **Cancel**,
**Escape**, a click outside the dialog and the browser's **Back** button ask
whether to discard them; **Keep editing** returns to the form with your input
intact, and reloading the page shows the browser's own warning. Before submitting a confirmation, choose **Cancel** to
leave without starting the action. While it is processing, **Close** dismisses
the dialog and the action continues; failures are still reported. If an action
fails, reopen its confirmation to retry.

## Sorting tables

Most record tables let you sort by clicking a column heading—for example,
**Participant** in Energy balance or Billing, and **Document** in Documents.
Click again to reverse the direction, and once more to restore the original
order. Sorts use the underlying values, so amounts are ordered numerically.
An arrow shows the selected sort direction.
Action columns cannot be sorted.

Sort controls appear only with at least two filtered rows. Filtering down to
one row preserves the selected order for when more rows return.

Cards and tables keep the same sort order. Sorting bank payments applies to
all pages and takes you back to page one.

Calculation layouts such as invoice line items and the hour/minute readings
grid keep their fixed order.

Wide admin tables scroll horizontally inside their panel, with the scrollbar
at its bottom edge.

Use the arrows to change pages. To jump to a page, edit its number where
available and press **Enter** or **Go**. **Escape** cancels.

## API Access

openZEV provides a complete REST API for programmatic access. The demo stack
serves it at `http://localhost:8080`, the development stack
(`docker-compose.dev.yml`) at `http://localhost:8001`, and a production instance
at your own domain:

- **API base path:** `/api/v1/`
- **OpenAPI schema:** `/api/schema/`, see [Finding endpoints](16-api-keys.md#finding-endpoints)
- **Swagger UI and ReDoc:** `/api/docs/` and `/api/redoc/`, on in the demo and development
  stacks. In production they return 404 unless you set `API_DOCS_ENABLED=True`, which is
  [potentially unsafe](#2-configure-env).

Authenticate with your normal sign-in (JWT) or an [API key](16-api-keys.md). Demo
credentials work for API access too.

## Prebuilt Container Images

If you prefer not to build locally, prebuilt images are available on GitHub Container Registry:

- `ghcr.io/splattner/openzev-backend` — the Django API
- `ghcr.io/splattner/openzev-frontend` — the static frontend served by nginx
- `ghcr.io/splattner/openzev-fullstack` — frontend and backend in one container, which the release `docker-compose.yml` uses

Tag variants:
- `latest` — newest published release
- `vX.Y.Z` — specific release version
- `main` — latest build from the `main` branch
- `main-<short-sha>` — the build of one specific `main` commit

Images tagged `main` skip documentation-only changes and may contain
unfinished changes or breaking behaviour. Use them for previews only.
For a specific release, pin a tag such as `v1.2.3`.

### SBOMs and signatures

Release images and `main` images are published with signed container manifests
and signed SBOM attestations. Release SBOM files are attached to the GitHub
release; `main` SBOMs are uploaded as artifacts of the `Container Build Check`
workflow run. An SBOM is verified through the signed attestation bound to the
image, not through a detached signature on the raw `.spdx.json` file.

With [`cosign`](https://docs.sigstore.dev/cosign/verifying/verify/) installed,
verify the image signature and the SBOM attestation against the exact GitHub
workflow and ref that signed them. For the backend preview, run

```bash
image=ghcr.io/splattner/openzev-backend:main
identity=https://github.com/splattner/openzev/.github/workflows/container-build.yml@refs/heads/main
issuer=https://token.actions.githubusercontent.com

cosign verify \
  --certificate-identity "$identity" \
  --certificate-oidc-issuer "$issuer" "$image"
cosign verify-attestation \
  --certificate-identity "$identity" \
  --certificate-oidc-issuer "$issuer" --type spdxjson "$image"
```

For a release, change `:main` in `image` to the version tag (for example
`:v1.2.3`) and replace `container-build.yml@refs/heads/main` in `identity`
according to the workflow run that published the image.

- For Release Please, use `release-images.yml@refs/heads/main`.
- For a directly published GitHub release, use `release-images.yml@refs/tags/v1.2.3`
  with the matching release tag.

To inspect the attested predicate, append `| jq '.payload | @base64d | fromjson'`,
or download the `.spdx.json` file from the release or workflow run.

### Reverse proxies and NUM_PROXIES

Follow [step 4](#4-put-https-in-front-of-it) for the production Compose
topologies, or the [proxy reference](../../charts/openzev/README.md#reverse-proxies-and-num_proxies)
for custom proxies and Kubernetes. Development keeps `NUM_PROXIES=0` because
its backend is directly accessible; requests through Vite may share a
rate-limit bucket.

## What's Next?

- **Operators:** See [ZEV Setup and Configuration](02-zev-setup.md)
- **Data Management:** See [Metering Imports](05-metering-import.md)
- **Billing:** See [Tariff Configuration](07-tariff-configuration.md)
- **Understanding Roles:** See [Roles and Permissions](11-roles-and-permissions.md)

## Troubleshooting

### Prometheus cannot scrape or some readings are missing

Test the target from the scraper network. HTML means you reached the web
port. Check `docker compose logs app` or the Kubernetes metrics Deployment.
A bind failure leaves the web app running. Correct the port and recreate
the affected container. A 503 can indicate the eight-second collection limit.

For a failed `database` reading check migrations, access and slow queries.
For `workers_responding` or `queue_depth` check broker access and permissions.
Zero means no ping replies or an empty queue. Unavailable readings are omitted.

### Services won't start

Check Docker logs:

```bash
docker compose logs
```

### Can't access frontend

- Ensure port 8080 is not in use: `lsof -i :8080`
- Check Docker container is running: `docker compose ps`

### Database connection errors

Verify PostgreSQL container is healthy:

```bash
docker compose logs db
```

### The database looks empty after switching compose files

All three compose files (`docker-compose.yml`, `docker-compose.dev.yml`,
`docker-compose.fullstack.yml`) share the `postgres_data` volume and mount it at
`/var/lib/postgresql/data`, with `PGDATA` pinned to the `pgdata` subdirectory —
so switching within the same project can expose the same database. Keep
development in a separate project. Its credentials differ and its database
port is published.

Older revisions used different mount paths. On first start with a new path,
PostgreSQL can initialise an empty cluster while the original data still exists.

1. Stop writes and return to the original Compose project, mount path and
   PostgreSQL version. Check that you can see the expected records.
2. Follow [Move a Compose database and its media to fresh volumes](12-troubleshooting.md#move-a-compose-database-and-its-media-to-fresh-volumes)
   to save a matching SQL dump and media archive outside the old volumes.
3. Restore both into a new project before starting the application and workers.
4. Check community records and open a few invoice PDFs. Keep the original
   volumes until you have verified the migration.

For a disposable demo, run `scripts/start-demo-environment.sh` to reload the sample data.

See [Troubleshooting](12-troubleshooting.md) for more help.

## Disclaimer

openZEV is self-hosted and comes without warranty. You are responsible for checking imports, calculations and invoices before sending them to participants.

Before using in production:
- Test thoroughly with sample data
- Verify all calculations match your tariff agreements
- Set up regular backups of your database **and** the invoice PDF files — see [Backups](18-backups.md)
- Review user roles and access controls
