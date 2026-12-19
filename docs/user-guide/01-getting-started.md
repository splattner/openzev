# Getting Started with OpenZEV

This guide covers installing OpenZEV — as a demo, for development, or for
production with Docker Compose or Kubernetes — creating the first admin
account, and a first tour of the interface.

## Choose an Installation

| You want to… | Use | Section |
|---|---|---|
| Try OpenZEV with sample data | `scripts/start-demo-environment.sh` | [Demo and local development](#demo-and-local-development) |
| Work on the code | `docker-compose.dev.yml` | [Demo and local development](#demo-and-local-development) |
| Run it for a real community on one server | `docker-compose.yml` from the release | [Production with Docker Compose](#production-with-docker-compose) |
| Run it on a Synology NAS | Release `docker-compose.yml` in Container Manager | [Synology NAS](#synology-nas-container-manager) |
| Build the production stack from source | `docker-compose.yml` or `docker-compose.fullstack.yml` | [Building from source](#building-from-source) |
| Run it on Kubernetes | Helm chart `charts/openzev` | [Production on Kubernetes (Helm)](#production-on-kubernetes-helm) |

A production instance starts empty: no accounts, no communities. After
installing, [create the first admin account](#creating-the-first-admin-account).

## Prerequisites

- For Docker Compose: Docker with the Compose plugin (or Podman with
  `podman compose`). Building from source also needs a copy of this repository
  (`git clone https://github.com/splattner/openzev.git`)
- For Kubernetes: a cluster, `helm`, `kubectl`, and a PostgreSQL (14 or newer) database and
  Valkey (or Redis) instance the cluster can reach
- For a public instance: a domain name, TLS termination (a reverse proxy or
  ingress with a certificate), and an SMTP account for outgoing mail
- Basic familiarity with the terminal
- A modern web browser

## Demo and local development

Keep frontend, backend, and worker separated for cleaner scaling and easier operations. To start the stack and seed the full demo dataset in one step:

```bash
scripts/start-demo-environment.sh
```

The script creates `backend/.env` from `backend/.env.example` (development
defaults) when it does not exist yet, and refuses to run when `backend/.env`
disables `DEBUG` (a production configuration) instead of seeding it.
For day-to-day development with live
reload, use the dev stack instead:

```bash
cd /path/to/openzev
docker compose -f docker-compose.dev.yml up -d --build
```

Wait a few seconds for services to start, then access:

- **Frontend (UI):** http://localhost:8080 (dev stack: http://localhost:5173)
- **Backend API:** http://localhost:8080/api/v1/ (dev stack: http://localhost:8001)
- **Database:** localhost:5432 (PostgreSQL, dev stack only)
- **Message Broker:** localhost:6379 (Valkey, dev stack only)

To stop the dev stack:

```bash
docker compose -f docker-compose.dev.yml down
```

Never use either of these for real data: they run with `DEBUG=True`, and the
demo seed ships well-known passwords.

## Production with Docker Compose

Each release ships a ready-made `docker-compose.yml` that runs the published
OpenZEV images — nothing is built on your server. It starts the application
(`app`: nginx serving the frontend and proxying `/api/` to Django/gunicorn in
the same container), a Celery worker, one Celery Beat scheduler, PostgreSQL and
Valkey on one host. Only the loopback-bound port `127.0.0.1:8080` is published;
PostgreSQL and Valkey are reachable only on the compose network. The images are
signed with cosign and come with an SBOM.
Keep the shared Valkey cache supplied by Compose: registration reservations and
throttles must be shared across backend workers; an in-memory cache is local to
each process.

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

The compose file pulls the image of the release it was published with, so the
version is pinned by the file you download. To run a different version without
changing the file, add `OPENZEV_VERSION=vX.Y.Z` to `.env`.

### 2. Configure `.env`

```bash
cp env.production.example .env
```

Fill in every value. The examples below assume the instance is reached at
`https://zev.example.ch`. By default the frontend port is published on loopback
(`127.0.0.1:8080`) for a TLS proxy on the same host.
[Step 4](#4-put-https-in-front-of-it) also covers a private container network.

| Setting | Example | Notes |
|---|---|---|
| `SECRET_KEY` | *(generated, see below)* | The backend refuses to start without it |
| `DJANGO_ADMIN_ENABLED` | `False` | Keeps Django's separate `/admin/` login disabled. Use the platform pages for normal administration; enable Django admin only behind a private network or ingress/nginx allowlist. |
| `ALLOWED_HOSTS` | `zev.example.ch` | Bare hostname(s), comma-separated, no scheme or port |
| `CSRF_TRUSTED_ORIGINS` | `https://zev.example.ch` | Full public origin — set it even though CORS stays empty |
| `CORS_ALLOWED_ORIGINS` | *(empty)* | Leave empty: nginx serves the UI and the API from the same origin |
| `FRONTEND_URL` | `https://zev.example.ch` | Used for links in emails and for redirects |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_USE_TLS`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` | your SMTP account | Needed for invitations, password resets and invoice emails — see [Email Configuration](10-email-configuration.md) |
| `WEBAUTHN_RP_ID` | `zev.example.ch` | Bare domain for passkeys; changing it later invalidates every registered passkey |
| `WEBAUTHN_ORIGIN` | `https://zev.example.ch` | Full origin for passkeys |
| `MFA_ENCRYPTION_KEYS` | *(generated, see below)* | Encrypts two-factor secrets; without it nobody can enrol an authenticator app |
| `BACKUP_ENCRYPTION_KEYS` | *(generated, see below)* | Encrypts backup archives; without it backups are written unencrypted — see [Backups](18-backups.md) |
| `INTEGRATION_ENCRYPTION_KEYS` | *(optional, a Fernet key as for `MFA_ENCRYPTION_KEYS`)* | Encrypts the API keys participants enter to connect Solar Manager. Setting it also switches the [own energy data](20-energy-data.md) feature on (an admin can still switch it off); without it only push and file sources work |

**OAuth upgrades:** new accounts need `email_verified: true` unless an admin
enables **Allow missing email-verification claim** for a trusted provider that
omits it. Review the [OAuth upgrade requirements](14-admin-console.md#oauth)
before upgrading an existing deployment.

Generate the three keys with Python (any machine with Python 3; the
`cryptography` package is only needed for the second line):

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(50))"                               # SECRET_KEY
python3 -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"  # MFA_ENCRYPTION_KEYS
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"    # BACKUP_ENCRYPTION_KEYS
```

Store a copy of all three keys outside the server. Losing
`MFA_ENCRYPTION_KEYS` makes enrolled authenticator apps unusable, and losing
`BACKUP_ENCRYPTION_KEYS` makes encrypted backups unreadable.

What each key protects, and what losing it costs:

| Key | Protects | If lost |
|---|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Backup archives **and stored destination credentials** | Encrypted backups and stored S3 secrets needing that key cannot be opened. Keep old keys while retained archives or stored secrets still depend on them; new backups alone do not re-encrypt stored credentials. See [Backups](18-backups.md). |
| `INTEGRATION_ENCRYPTION_KEYS` | Participants' Solar Manager API keys | Those connections cannot be read and show *Reconnect needed*; each participant enters their key again. Nothing else is affected. Keep old keys in the list while you rotate (`manage.py rotate_integration_key`). |
| `MFA_ENCRYPTION_KEYS` | Two-factor (TOTP) secrets | Authenticator access is affected; it is not the key that opens a backup archive. It is needed when recovering those devices. |
| `SECRET_KEY` | Signing and authentication state | Replacing it can invalidate sessions and tokens; it does not make the backed-up business data undecryptable. |

The backend checks this configuration every time it starts. If a required
value is missing or still points at a development host, the database
migration step stops with an error such as `accounts.E003` (hosts),
`accounts.E005` (trusted origins) or `accounts.E006` (email backend), and the
`app` container exits — read it with `docker compose logs app`.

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

#### Application logs

The API, worker and scheduler share two optional environment settings.
Recreate the containers after changing them.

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
successful retry clears that invoice's failure. See the
[metric reference](../specs/2026-09-observability-logging-and-metrics.md#7-private-prometheus-exporter-phase-2a).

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

### 3. Start the stack

```bash
docker compose up -d
docker compose ps
```

The first start pulls the images. The application applies database migrations on every start. The `beat` container
may exit once on the very first start, before those migrations have created
its tables; it restarts on its own.

### 4. Put HTTPS in front of it

With `DEBUG=False` the login and CSRF cookies are marked `Secure`, so browsers
only send them over HTTPS — and the production template redirects HTTP to
HTTPS (`SECURE_SSL_REDIRECT=True`). A public instance therefore needs TLS
termination. A host-installed proxy reaches `http://127.0.0.1:8080`; a
containerized proxy reaches `app:8080` on a private container network, with
the application's host port publication removed. Only trusted proxies may
reach this nginx endpoint: they must overwrite `X-Forwarded-Proto` with the
external scheme (`https` for HTTPS requests), or redirects can loop.
Open the app at the public `https://` URL. Only an explicitly isolated local
smoke test should set `SECURE_SSL_REDIRECT=False`.

Initially set `SECURE_HSTS_SECONDS=0`. After verifying the public HTTPS origin,
set it to `31536000`: browsers then require HTTPS for one year after receiving
the header over a valid HTTPS connection.

**Caddy** obtains and renews the certificate on its own. With Caddy installed
on the same host, this is the whole `Caddyfile`:

```caddyfile
zev.example.ch {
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
      - traefik.http.services.openzev.loadbalancer.server.port=8080

networks:
  proxy:
    external: true              # the network Traefik is attached to
```

Replace `proxy`, `websecure` and `letsencrypt` with the network, entry point
and resolver names from your Traefik setup, and `zev.example.ch` with your
domain. On older Compose versions, delete the `ports` line and remove the
`127.0.0.1:8080:8080` mapping from `docker-compose.yml` by hand.

The shipped nginx sanitizes `X-Forwarded-For` and the production stack keeps
`NUM_PROXIES=1`. The outer TLS terminator is therefore part of the trust
boundary: users share its audit address and per-IP throttle bucket. Increasing
`NUM_PROXIES` cannot recover client addresses that nginx discarded; see the
[proxy reference](../../charts/openzev/README.md#reverse-proxies-and-num_proxies)
before changing this topology.

> **Keep media private.** The supplied production configuration does not serve
> `/media/`. Custom proxies and storage must also prevent direct access to
> invoice files and export ZIPs. Use the authenticated API for downloads.

### 5. Create the first admin account

See [Creating the first admin account](#creating-the-first-admin-account) below.

### 6. Back up and update

Before upgrading, check [outbound proxy settings](#outbound-proxies) and
retain a [verified backup for rollback](18-backups.md#upgrading-and-rolling-back).

**Production requires PostgreSQL.** With `DEBUG=False`, set `DATABASE_URL` to
a `postgres://` or `postgresql://` URL before upgrading. Compose sets this
automatically. For Helm, use `database.url` or the existing database secret.
Both application images now omit the MySQL driver.

> **Credential-provenance upgrade:** when upgrading across `accounts.0028`/`0029`,
> use the [maintenance rollout](../credential-provenance-upgrade.md) instead of
> the ordinary restart commands below. Old and new authentication workers must not overlap.

- Set up backups of the database **and** the `backend_media` volume (invoice
  PDFs) before billing real participants — see [Backups](18-backups.md).
- To update, download `docker-compose.yml` of the new release over the old
  one (or set `OPENZEV_VERSION=vX.Y.Z` in `.env`), then pull and restart;
  migrations run automatically when the application starts. Read the release
  notes first, and make a backup before upgrading:

  ```bash
  docker compose pull
  docker compose up -d
  ```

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
HTTP now redirects by default, and HSTS defaults to one year. Verify HTTPS
with `SECURE_HSTS_SECONDS=0` before enabling HSTS.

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
   File Station hides names that start with a dot; the file is still there.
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
  to send `X-Forwarded-Proto: https` for HTTPS requests, as required by
  [step 4](#4-put-https-in-front-of-it).
- **Updating.** Follow the [upgrade warning](#6-back-up-and-update) before restarting.
  Replace `docker-compose.yml` with the new release's file (or
  set `OPENZEV_VERSION` in `.env`), then over SSH run `sudo docker compose pull`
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
cp backend/.env.production.example backend/.env   # then fill it in as in step 2
docker compose -f docker-compose.fullstack.yml up -d --build
```

`docker-compose.fullstack.yml` is the same single-application-container stack
as the release file, built locally and reading `backend/.env`. The repository
also contains `docker-compose.yml`, which builds the frontend (nginx) and the
backend as two containers. Both use the [HTTPS proxy setup](#4-put-https-in-front-of-it)
above. Pass `-f docker-compose.fullstack.yml` to every `docker compose` command
for the fullstack stack. To update, back up the database and media, check out
the new tag, then rebuild and restart, subject to the
[upgrade warning](#6-back-up-and-update).

On the first upgrade from root-running images, migrate ownership while writers
are stopped. For source-built fullstack:

```bash
docker compose -f docker-compose.fullstack.yml stop app worker beat
docker compose -f docker-compose.fullstack.yml build
docker compose -f docker-compose.fullstack.yml run --rm --no-deps --user root app chown -R 10001:10001 /app/media
docker compose -f docker-compose.fullstack.yml up -d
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

1. Create secrets for the database URL, Django `SECRET_KEY`, the SMTP password
   and the encryption keys (generate the keys as shown in
   [step 2](#2-configure-env) above).
2. Write a `values-prod.yaml` with your domain, trusted origins, passkey
   domain, database and Valkey endpoints, SMTP settings and ingress. The
   [chart README](../../charts/openzev/README.md#example-values) has a
   complete example — start from it.
3. Install:

   ```bash
   helm repo add openzev https://splattner.github.io/openzev
   helm repo update
   helm upgrade --install openzev openzev/openzev -n openzev --create-namespace -f values-prod.yaml
   ```

4. [Create the first admin account](#creating-the-first-admin-account).

For an existing installation crossing the credential-provenance boundary, follow
the [maintenance rollout](../credential-provenance-upgrade.md); a normal rolling
Helm upgrade is insufficient.

The ingress needs TLS for the same reason as above (`Secure` cookies), and the
backend runs the same configuration check on start. For every chart value,
including TLS, existing secrets and `NUM_PROXIES` behind an ingress, see the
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
not the username. The password must pass the usual strength checks (at least
8 characters, not entirely numeric, not a common password).

To create the account from a script instead of interactively, pass the
password through the environment:

```bash
docker compose exec -e DJANGO_SUPERUSER_PASSWORD='choose-a-strong-password' app \
  python manage.py createsuperuser --noinput --username admin --email admin@example.ch
```

Then:

1. Open the instance in the browser and sign in with that email address and
   password.
2. Under **Account → Security**, turn on two-factor authentication or add a
   passkey for the admin account.
3. Create the other people's accounts in **Platform → Accounts → Users**, or
   create a community and its first manager with the wizard in **Platform → ZEVs** —
   see [Platform Administration](14-admin-console.md).
4. Decide whether strangers may sign up. **Self-registration is on by
   default**: anyone who can reach the login page can register an account
   and create a community, which makes them its issuer and manager. On a public instance you run only for your
   own community, turn it off under **Platform → Settings → Functions**,
   or set `FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false` in `.env`.

Use `createsuperuser` again whenever you need another admin and cannot sign in
— for example, if the only admin account was locked out.

## Demo Accounts

A demo dataset is available for testing. It is loaded by starting the stack
with `scripts/start-demo-environment.sh`, or by running `seed_demo` on an
already-running stack (see below). It contains two communities with the
same issuer — the flagship **ZEV STWEG Sonnenhof** and the smaller
**ZEV Sonnenfirma AG** — so both sides of the community choice have real
data to show. It also has a viewer of the flagship community and a property
manager who manages both, to show per-community access.

Seeded demo users:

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

The seed command creates two communities owned by the same demo owner, so the community switcher can be exercised:

- **ZEV STWEG Sonnenhof** — the flagship, a single-building condominium (`zev`) with quarterly billing, German invoices and VAT folded into its prices. Carries participants, metering points, tariffs and hourly readings from 1 January of the previous year through the seed window, with 15-minute readings only for its latest 14 days. The previous year is billed quarter by quarter as paid invoices, except when its final quarter overlaps the open prior quarter; that prior quarter has draft, approved and sent invoices.
- **ZEV Sonnenfirma AG** — a smaller property-company (`vzev`) with monthly billing, English invoices, VAT-registered with a UID, shared grid-connection and per-metering-point fees, and itemized tariff bands. Carries its own participants, metering points, tariffs and readings, plus two invoice periods: the prior complete month in draft/approved/sent and the month before it closed (paid/cancelled).

The standard Swiss VAT ranges (7.7 % from 2018 and 8.1 % from 2024) are added only when no existing rate overlaps each range; existing VAT timelines are preserved. The operational/log pages are seeded too — metering import logs (CSV + SDAT-CH, with CSV provenance on a real meter month), invoice email logs, two issued contract snapshots (Anna and Clara), stored PDFs for Anna's sent and paid invoices, and audit events (including one denied) — and one meter on the flagship carries an intentional ~12-day reading gap in the current quarter so the data-quality page has a real issue to show.

The flagship also carries **Netznutzung dynamisch**, linked to a synthetic price
source with quarter-hourly prices from the start of the quarter containing
`--end-date` through the following day. The tariff starts after all seeded
invoice periods, so their totals are unchanged. Fetching is disabled and the
source URL is a reserved `.invalid` host, so seeding never calls a tariff API.
Re-seeding keeps the stored prices.

The sample SDAT correction changes two actual billed readings after invoicing and
records their before/after values. Affected invoices are flagged for review, so
replacement invoices can show the recalculated amounts; issued originals keep
their original totals.

Re-running `seed_demo` refreshes the demo readings, invoices and Anna's PDFs, import/email logs and audit events, while retaining contract snapshots. If the seed transaction rolls back, existing invoice rows and PDFs remain unchanged. PDF generation and cleanup run after commit and are best-effort. Screenshot captures explicitly select ZEV STWEG Sonnenhof so they consistently show the same community.

### Resetting Demo Data

To reload the demo dataset:

```bash
docker compose exec backend python manage.py seed_demo
```

This refreshes demo readings, invoices, import/email logs and audit events for
both communities, and fills the synthetic dynamic-price series through tomorrow.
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
   Unlinked guest accounts see an explanation and a link to **Account settings**.

To set up your own community, select **Create account** if
[self-registration](02-zev-setup.md#option-a-self-registration) is enabled.
If you received an invitation, open the emailed link and set your password
to go directly to your start page.

When signing in or linking an account with an OAuth provider, complete the flow
in the same browser, one attempt at a time. Starting a second login or link
attempt in another tab replaces the previous pending attempt in that browser;
if that happens, restart sign-in from the login page. An attempt whose callback
has already been accepted can still finish.

The interface follows your browser's language (German, French, Italian or
English). Select your name or initials at the foot of the sidebar to change
the **Language**, open **Account** or choose **Logout**. The menu also shows
the OpenZEV version and links to the source code. This browser remembers
your choice of language. Invoice and contract PDFs use the community’s
**Invoice language**.

![Login page](screenshots/01-login.png)

The community name above the page title shows where you're working. If you
have access to several communities, select the name to switch. A check mark
identifies the current community. A viewer sees **Viewer (read only)** beside
the name. The [notification bell](22-notifications.md) sits on the right
of this row, or in the top bar on a phone.

If the tabs don’t fit, swipe sideways or use the scrollbar. With a tab
focused, use **Left** and **Right** to move between tabs. In Reports,
press **Enter** or **Space** to open the focused document.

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
- Once signed in, the first Tab on a page reaches **Skip to main content**, which jumps past the navigation. After you open another page, focus starts at its title; switching tabs or changing filters keeps focus where it was. The browser tab shows the page and the community, e.g. *Billing · Muster ZEV – OpenZEV*.

### 3. Explore as a Manager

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
- Go to **Reports** for the annual report (self-consumption, self-sufficiency, participant savings), annual statements, and tax overviews
- Go to **Documents** to see what has been delivered to participants, and to issue or upload documents
- If you are also a participant (or hold a metering point yourself), the **Personal** block of the menu has **My metering points** and **My documents**

![Manager Overview](screenshots/02-dashboard.png)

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

Login as a participant (Anna or Ben):
- **Dashboard** shows your selected community's energy overview
- [**Dashboard → Analysis**](06-metering-analysis.md#analysis) shows when you used electricity and how much came from the ZEV
- [**Dashboard → Savings**](06-metering-analysis.md#estimate-your-savings) compares your electricity costs with and without the ZEV
- **My documents** lists everything delivered to you: invoices with their amounts and payment state, credit notes, statements, the contract and notices
- **Annual statement** shows the yearly statement and financial summary your community issued to you

Anna's demo account includes invoice PDFs and so lists her invoices; Ben's
invoices were never given a PDF, so nothing was delivered to him and his list is
empty. The consumption profile loads separately; use **Retry** if it
fails.

![Participant Dashboard](screenshots/02b-participant-dashboard.png)

Your consumption cards, chart and energy flow include personal-meter
consumption and your weighted community-meter share, even without a personal
meter. When several current records have consumption, the flow combines them
into a **Total consumption** node. Disabled communities contribute no consumption.

Choose **Account** from the user menu. **Profile** opens directly on your
personal details. Use **Security** to manage sign-in and **Tokens & keys**
to manage your credentials.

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
one row preserves the selected order for when more rows return. In narrower
windows, participant and billing rows become cards and hide their heading bar
and sorting controls. Tariff cards keep only their category heading.
The current order is kept; widen the window to sort again. Calculation layouts such as
invoice line items and the hour/minute readings grid keep their fixed order.

Wide admin tables scroll horizontally inside their panel, with the scrollbar
at its bottom edge.

Use the arrows below a table to move one page at a time. Where the page
number is editable, type a number and press Enter or **Go** to jump there.
Escape cancels the edit.

## API Access

OpenZEV provides a complete REST API for programmatic access:

- **Swagger UI:** http://localhost:8080/api/docs/
- **ReDoc:** http://localhost:8080/api/redoc/
- **API Base URL:** http://localhost:8080/api/v1/

Development stack (`docker-compose.dev.yml`) serves the API directly on port 8001.

The API is protected by JWT authentication. Demo credentials work for API access too.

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

Images tagged `main` are rebuilt on every commit to `main` and may contain
unfinished changes or breaking behaviour. Use them for previews only; for a
reproducible deployment pin a release tag such as `v1.2.3`.

### SBOMs and signatures

Release images and `main` images are published with signed container manifests
and signed SBOM attestations. Release SBOM files are attached to the GitHub
release; `main` SBOMs are uploaded as artifacts of the `Container Build Check`
workflow run. An SBOM is verified through the signed attestation bound to the
image, not through a detached signature on the raw `.spdx.json` file.

With [`cosign`](https://docs.sigstore.dev/cosign/) installed, verify an image's
GitHub OIDC keyless signature (for a release image, replace `:main` with the
release tag, for example `:v1.2.3`):

```bash
cosign verify \
  --certificate-identity-regexp "https://github.com/splattner/openzev/.github/workflows/.*" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  ghcr.io/splattner/openzev-backend:main
```

Verify the signed SBOM attestation the same way:

```bash
cosign verify-attestation \
  --certificate-identity-regexp "https://github.com/splattner/openzev/.github/workflows/.*" \
  --certificate-oidc-issuer "https://token.actions.githubusercontent.com" \
  --type spdxjson \
  ghcr.io/splattner/openzev-backend:main
```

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
so switching between them keeps one database.

Older revisions mounted that volume at different paths in different files, which
gave each stack a cluster the others could not see: starting one, then the
other, looked like the database had been wiped. If you are coming from such a
setup, the first start after upgrading initialises an empty cluster. Dump
anything you want to keep from the old volume first, then restore it into the
new one:

```bash
docker compose up -d db
docker compose exec db pg_dump -U openzev openzev > backup.sql
docker compose down -v          # discards the old volume
docker compose up -d --build
docker compose exec -T db psql -U openzev openzev < backup.sql
```

For demo data, `scripts/start-demo-environment.sh` reseeds from scratch and no
dump is needed.

See [Troubleshooting](12-troubleshooting.md) for more help.

## Disclaimer

OpenZEV is built for personal use and self-hosting by tinkerers who enjoy running their own stack. **Please double-check your data and billing outputs**—we do not take responsibility for incorrect imports, calculations, invoices, or invoicing workflows.

Before using in production:
- Test thoroughly with sample data
- Verify all calculations match your tariff agreements
- Set up regular backups of your database **and** the invoice PDF files — see [Backups](18-backups.md)
- Review user roles and access controls
