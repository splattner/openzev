# openZEV Helm Chart

Deploy the openZEV frontend, backend, Celery worker and Beat scheduler on
Kubernetes. See the [production install](#use-as-a-helm-repo) or the
[one-time Beat upgrade step](#celery-beat).

## Upgrading across `accounts.0040_browser_session`

Follow the [session maintenance and rollback procedure](../../docs/browser-session-upgrade.md).
Block ingress and drain old deployments before migrating. A rolling Helm update would
leave old replicas accepting expired sessions. Before rolling back, invalidate all
sessions and pending sign-ins with the new code while traffic is blocked.

## Included resources

- Frontend `Deployment` + `Service`
- Backend `Deployment` + `Service`
- Worker `Deployment`
- Single-replica Beat `Deployment` for periodic tasks
- Shared media `PersistentVolumeClaim` (for `/app/media`)
- `Ingress`
- Optional private Prometheus exporter, ClusterIP Service, ServiceMonitor and NetworkPolicy

## Not included

- PostgreSQL deployment
- Valkey (or Redis) deployment

## Production hardening

**MFA recovery code upgrade.** Follow the [maintenance procedure](../../docs/credential-provenance-upgrade.md).
Stop old replicas and complete one migration Job before starting new replicas.
A rolling upgrade would mix incompatible versions.

Production renders reject missing signing keys, database URLs and frontend
origins, along with their development defaults. Django checks the resolved
credentials at startup. See [Example values](#example-values).

Transport values render exactly as configured, including in debug and with
`numProxies: 0`. See [proxy configuration](#reverse-proxies-and-num_proxies)
before enabling redirects or HSTS. Booleans must be unquoted; HSTS seconds
must be a non-negative integer. Set chart-managed transport settings through
`debug` and `backend` values, not `backend.extraEnv`.

Every workload runs as UID 10001 with the RuntimeDefault seccomp profile,
privilege escalation disabled, dropped capabilities, and bounded CPU/memory
(the frontend container listens on 8080; its Service remains on port 80).

Partial security-context and resource overrides retain the other defaults;
`{}` does not clear them. To omit a context or resource map, explicitly set
that component's `podSecurityContext`, `securityContext`, or `resources` to
`null`. Size memory limits for representative PDF workloads, including
interactive invoice regeneration in the backend.

See the [hardening spec](../../docs/specs/2026-09-production-hardening.md) for logging boundaries and upgrade requirements.

## Participant inbox uploads

Allow an 11 MiB request at the ingress for a 10 MiB file plus multipart
fields. Each concurrent upload can add a short-lived reader with a 160 MiB
address space to a backend worker. Size `backend.resources` for the worker
count and other PDF workloads. The default upload throttle is six requests
per minute per account (`backend.extraEnv.INBOX_UPLOAD_THROTTLE_RATE`).

Optional ClamAV scanning requires a trusted local Unix socket accessible to
UID 10001 in every backend pod. This chart has no generic backend volume
mount setting. Supply the mount separately before setting
`backend.extraEnv.INBOX_CLAMD_SOCKET`, or leave scanning disabled.
An unreachable configured scanner blocks delivery.

## Application logs

Set `LOG_LEVEL` and `LOG_FORMAT` in each component’s `extraEnv` (backend,
worker, beat and metrics). Collect stdout and stderr and configure ingress logs
separately. See the [operator guide](../../docs/user-guide/01-getting-started.md#application-logs).

## Private Prometheus metrics

Metrics are off by default. Enabling the unauthenticated ClusterIP listener
requires setting `metrics.networkPolicy.enabled` to `true` or `false`.
**Keep the metrics path out of `ingress.hosts[].backendPaths` and never
route ingress to the metrics Service.** The chart routes ingress only to
application Services. Use `false` only if another policy restricts access.
This example allows matching Prometheus pods in `monitoring`.

```yaml
metrics:
  enabled: true
  port: 9100
  portName: metrics
  path: /metrics
  serviceMonitor:
    enabled: true
    interval: 30s
    labels:
      release: kube-prometheus-stack
  networkPolicy:
    enabled: true
    monitoringNamespace: monitoring
    podLabels:
      app.kubernetes.io/name: prometheus
```

Match `podLabels` to your scraper pods. An empty selector allows **every pod
in the namespace**. Verify [NetworkPolicy enforcement](https://kubernetes.io/docs/concepts/services-networking/network-policies/)
by testing the metrics port from allowed and denied pods. Other policies
can also grant access. If egress is restricted, you must allow DNS, database
and broker connections from the exporter and scraper traffic to the exporter.

The optional ServiceMonitor requires the Prometheus Operator CRD. Match
its labels and namespace to the [Prometheus selectors](https://prometheus-operator.dev/docs/api-reference/api/#prometheusspec).
Alternatively, use `metrics.podAnnotations` or scrape
`http://<fullname>-metrics.<namespace>:9100/metrics` directly.

One dedicated Deployment uses the shared database and broker settings and
`worker.extraEnv.EXPORT_RUNNER_TIMEOUT_S`. Remove per-component overrides of
`DATABASE_URL` and `CELERY_BROKER_URL`. Under `metrics`, set `resources`,
`nodeSelector`, `tolerations`, `affinity`, `podSecurityContext` or
`securityContext` independently. `extraEnv` accepts only `LOG_LEVEL` and
`LOG_FORMAT`. TCP probes check the listener without running a scrape. See
the [operator guide](../../docs/user-guide/01-getting-started.md#private-prometheus-metrics)
for alerts and troubleshooting.

### Workload metrics

Enable `metrics.workloads.enabled` with the instance exporter for one reader
per backend, worker and Beat pod. Size readers with `metrics.workloads.resources`.
The memory-backed volume counts toward writer memory and defaults to 64 MiB
per pod (`metrics.workloads.storageMiB`). Remove custom Beat `--scheduler`
overrides to record ticks.

**Enabling the chart's NetworkPolicy isolates application pods for ingress.**
Allow backend HTTP callers in `backendIngressFrom`. For example, add this to
the metrics configuration for an ingress controller in `ingress-nginx`:

```yaml
metrics:
  workloads:
    enabled: true
    backendIngressFrom:
      - namespaceSelector:
          matchLabels:
            kubernetes.io/metadata.name: ingress-nginx
```

For NodePort, LoadBalancer or host-network callers, check which source
addresses reach the pod. You may need an `ipBlock` peer. Other policies can
also grant access. Test API traffic and both allowed and denied scrapes.

The ServiceMonitor discovers one target per pod via the headless
`<fullname>-metrics-workloads` Service and copies the pod component label.
Names longer than 45 characters get a shortened prefix with a hash.
Without the operator, scrape each endpoint separately. See the
[operator guide](../../docs/user-guide/01-getting-started.md#request-task-and-scheduler-metrics)
for alerts and recovery.

## Install

Local HTTP experiments need debug mode and disabled transport settings:

```bash
helm upgrade --install openzev ./charts/openzev -n openzev --create-namespace \
  --set debug=true --set backend.secureSslRedirect=false --set backend.hstsSeconds=0
```

## Use as a Helm repo

Before upgrading an existing release, check the [one-time Beat migration](#celery-beat).
For a fresh production install, follow these steps.

1. Create the namespace if it does not exist. For a custom namespace, change
   the name here and in every `-n` argument.

   ```bash
   kubectl create namespace openzev
   ```

2. Copy the [example values](#example-values) to `values-prod.yaml`. Set your
   public HTTPS origin, services and ingress. Replace the example
   [trusted proxy address](#reverse-proxies-and-num_proxies) with your ingress
   source. The defaults fail closed outside debug mode.

3. Create each Secret in that namespace using the `existingSecret.name` and
   `existingSecret.key` from your values file. For example, use a file named
   `DATABASE_URL` containing just the database URL without a trailing newline
   (use `printf '%s'` instead of `echo`).

   ```bash
   kubectl -n openzev create secret generic openzev-db-secret --from-file=DATABASE_URL
   ```

4. Install in the same namespace and wait for the workloads to become ready.

   ```bash
   helm repo add openzev https://splattner.github.io/openzev
   helm repo update
   helm upgrade --install openzev openzev/openzev -n openzev --wait -f values-prod.yaml
   ```

## Database credentials via existing secret

With `debug: false`, set a PostgreSQL URL in `database.url` or in the
`DATABASE_URL` key of an existing secret.

```yaml
database:
  existingSecret:
    name: openzev-db-secret
    key: DATABASE_URL
```

This overrides `database.url`.

## Django and JWT signing keys

Generate each key independently with `python3 -c "import secrets; print(secrets.token_urlsafe(50))"`.
Use separate Kubernetes Secret entries as in [Example values](#example-values).
`existingSecret.name` takes precedence over inline `value` and keeps keys out of
rendered manifests and release history.

**Before upgrading**, add `jwtSigningKey` alongside `secretKey`. Remove `DEBUG`,
`FRONTEND_URL`, `SECRET_KEY` and `JWT_SIGNING_KEY` from component `extraEnv`.
Use `debug`, `frontendUrl`, `secretKey` and `jwtSigningKey` instead. Render the
target chart privately before stopping workloads. Rendering cannot check the
contents of existing Secrets. Run `python manage.py check` with the new image
and proposed environment before cutover.

The [first upgrade](../../docs/user-guide/01-getting-started.md#signing-key-upgrades-and-rotation)
ends all JWT sessions. For upgrades and rotations, recreate pods together.
Changing a Secret alone leaves running pods on the old environment.

For example, with release and namespace both named `openzev`, block traffic,
pause any automatic scaling and record the desired replica counts. Stop Beat
if enabled, drain requests and jobs, then stop the remaining Django workloads.

```bash
selector='app.kubernetes.io/instance=openzev,app.kubernetes.io/component in (backend,worker,beat,metrics)'
kubectl -n openzev get deployments -l "$selector"
kubectl -n openzev scale deployment openzev-beat --replicas=0  # if enabled
# Let in-flight work finish before continuing.
kubectl -n openzev scale deployment -l "$selector" --replicas=0
kubectl -n openzev get pods -l "$selector"
```

Wait until no matching pods remain. Apply the new Secrets and upgrade the
chart with the updated production values. Restore the recorded replica counts
if needed (one Beat replica when enabled) and resume automatic scaling.
Verify login and refresh before reopening traffic.

In debug mode, an empty JWT key generates a temporary key per settings load.
Set a shared development key to keep sessions across restarts or replicas.

## Privileged MFA upgrade

Privileged MFA takes effect immediately unless you set
`backend.extraEnv.PRIVILEGED_MFA_ENFORCE_AT` to a fixed future ISO 8601
instant with an offset. Apply the same setting to all backend replicas.
Single-factor access remains possible during preparation. Back up the
database and encryption keys, migrate, drain old replicas and run
`python manage.py privileged_mfa_status` in the updated backend. Test
passkeys or TOTP, a second administrator and recovery before cutover.
After signing in with MFA, replace privileged API keys (including MCP)
and analytics tokens for entire communities or other participants.
Older credentials lose that access. See the
[operator procedure](../../docs/specs/2026-09-two-factor-authentication.md#73b-privileged-access).

## Two-factor encryption key

Two-factor (TOTP) secrets are encrypted at rest with a Fernet key that is
deliberately independent of `SECRET_KEY` (ADR 0021). Until one is set, users
cannot enrol an authenticator app and the backend logs a system-check warning.
Passkeys remain available.

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set it as `mfaEncryptionKeys.value`, or load it from an existing secret:

```yaml
mfaEncryptionKeys:
  existingSecret:
    name: openzev-mfa-secret
    key: MFA_ENCRYPTION_KEYS
```

The value may hold several comma-separated keys, newest first: new secrets are
encrypted with the first, and all are tried on decrypt, so a key can be rotated
without locking anyone out. Losing every key makes enrolled authenticator apps
unusable — back it up like `SECRET_KEY`. The key is only needed by the backend.

## OAuth and reusable link encryption

Before upgrading, generate a separate Fernet key with the command above. Save
it outside the cluster and supply it to both backend and worker through a Secret.

```yaml
credentialEncryptionKeys:
  existingSecret:
    name: openzev-credential-keys
    key: CREDENTIAL_ENCRYPTION_KEYS
```

Use the [maintenance rollout and recovery steps](../../docs/user-guide/18-backups.md#protecting-oauth-and-reusable-links).
Stop old writers before migration. Rolling updates across the column renames
are unsafe. Run `python manage.py rotate_credential_key --check-only` with
the final Secret on both workloads before admitting traffic. Retain old keys
offline for older backups. Losing one key can block an entire restore.
See [ADR 0066](../../docs/adr/0066-stored-credentials.md).

## Integration encryption key

Credentials for third-party integrations, today a participant's Solar Manager
API key, are encrypted at rest with keys that are independent of `SECRET_KEY`,
the two-factor key and the backup key (ADR 0031). Until one is set, pull sources
cannot be connected (push and file import keep working). Both the backend and
the worker need it.

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Set it as `integrationEncryptionKeys.value`, or load it from an existing secret:

```yaml
integrationEncryptionKeys:
  existingSecret:
    name: openzev-integration-secret
    key: INTEGRATION_ENCRYPTION_KEYS
```

The value may hold several comma-separated keys, newest first: new credentials
are encrypted with the first and all are tried on decrypt. Rotate by prepending
the new key, running `python manage.py rotate_integration_key`, then dropping the
old one. A lost key costs a re-connect per participant, not an outage. Backups
carry the ciphertext, never the key.

## Backup encryption key

Backup archives and stored backup-destination secrets are encrypted with keys
that are independent of `SECRET_KEY` and the two-factor key (ADR 0024). A
backup holds password hashes, personal data and invoices, so set one. The
chart runs with `DEBUG` off, so `BACKUP_REQUIRE_ENCRYPTION` defaults to true:
with no key configured, backup creation is refused. Keys must be at least 32 characters:

```bash
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Set it as `backupEncryptionKeys.value`, or load it from an existing secret:

```yaml
backupEncryptionKeys:
  existingSecret:
    name: openzev-backup-secret
    key: BACKUP_ENCRYPTION_KEYS
```

If `backupEncryptionKeys.existingSecret.name` is set, it overrides
`backupEncryptionKeys.value`. The value may hold several comma-separated keys,
newest first: the first encrypts and all are tried on decrypt, so a key can be
rotated. Keep a copy off the cluster — without it an encrypted backup cannot be
opened. The key is passed to the backend and the worker (which runs backup
jobs), not to beat.

There is no dedicated value for the creation policy: to keep creating
unencrypted backups deliberately, set `BACKUP_REQUIRE_ENCRYPTION=False` through
`extraEnv` on the backend and the worker (and the same environment for
administrative CLI runs), then restart the affected processes:

```yaml
backend:
  extraEnv:
    BACKUP_REQUIRE_ENCRYPTION: "False"
worker:
  extraEnv:
    BACKUP_REQUIRE_ENCRYPTION: "False"
```

## Passkeys

Passkeys (WebAuthn) are bound to the domain users open openZEV on, so the
relying-party identity must match it:

```yaml
webauthn:
  rpId: zev.example.ch          # bare domain: no scheme, no port
  origin: https://zev.example.ch
  rpName: openZEV               # optional, shown by the authenticator
```

Left empty, the backend uses `localhost`, which only works for local
development; with `DEBUG` off, `manage.py check` fails (`accounts.E008` and
`accounts.E009`), so a production deployment must set both. A non-empty value
that is not a public HTTPS origin only warns (`accounts.W002`).
Changing `rpId` later orphans every passkey registered under the old one.
Passkeys need no encryption key — only TOTP does.

## Django admin

The separate Django admin site returns 404 once privileged MFA takes effect,
even when `DJANGO_ADMIN_ENABLED` is true. Keep it disabled during preparation.
Route public `/admin/...` requests to the frontend for the platform pages.

## API documentation pages

Swagger UI (`/api/docs/`) and ReDoc (`/api/redoc/`) default to `DEBUG`
(`API_DOCS_ENABLED`). To turn them on in production, set `API_DOCS_ENABLED: "True"`
under `backend.extraEnv`. This is potentially unsafe: both pages run the latest
scripts from a public CDN, which could act as any signed-in user who opens them.
The OpenAPI schema at `/api/schema/` is always available.

## Printed invoice links

When crossing `invoices.0040`, pause traffic and Beat, drain invoice jobs
and stop old backend and worker pods before the new backend runs migrations.
Follow the [upgrade guide](../../docs/user-guide/01-getting-started.md#6-back-up-and-update)
to identify invoices that need replacement QR codes.

## OAuth upgrades

The default [rolling update](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/#strategy)
can run both versions concurrently. Old Pods can complete attempts without
PKCE. Attempts that cross versions fail with `invalid_state` and need a restart.

1. Check [S256 support](../../docs/user-guide/14-admin-console.md#oauth) and
   verify that an administrator can sign in without OAuth.
2. Pause OAuth sign-in and linking. Drain and scale the backend Deployment to
   zero, then restore the replica count with the new image and shared `SECRET_KEY`.
3. In the upgraded admin console, remove any `code_verifier` from token URLs.
   Editing them on the old version can copy the previous value into the audit log.
4. If the provider can require PKCE for this client, enable that policy now.
   Resume sign-in and linking.

For rollback, pause OAuth again. An older client cannot meet a PKCE requirement.
Keep OAuth paused until the client and provider policies are compatible.

After upgrading, new OAuth accounts require `email_verified: true`. For a trusted
provider that verifies email ownership but omits the claim, an admin can enable
**Allow missing email-verification claim** under **Platform → Settings → OAuth**.
This exception applies only to new accounts with an absent claim; it never
permits false/null/non-boolean claims or email-based matching to existing accounts.
Already-linked identities do not need this provisioning exception.

Production token/userinfo endpoints must use HTTPS and their final URLs because
redirects are refused. Private endpoints need an explicit opt-in, available
through the existing environment passthrough:

```yaml
backend:
  extraEnv:
    OAUTH_ALLOW_PRIVATE_HOSTS: "True"
```

This setting applies to every provider and still requires HTTPS.

## Outbound proxies

**Before upgrading**, check direct access from the backend and worker.
OAuth and tariff requests fail when a scheme proxy or `ALL_PROXY` applies
unless `NO_PROXY` covers the destination. See [outbound proxies](../../docs/user-guide/01-getting-started.md#outbound-proxies).

Add OAuth token and userinfo hosts to the backend's `NO_PROXY` list.
Include tariff hosts and their redirect targets on both the backend and
worker. Keep existing entries because `extraEnv` sets the entire value.

```yaml
backend:
  extraEnv:
    NO_PROXY: "localhost,127.0.0.1,login.example.org,tariffs.example.org,cdn.example.org"
worker:
  extraEnv:
    NO_PROXY: "localhost,127.0.0.1,tariffs.example.org,cdn.example.org"
```

`NO_PROXY` only controls proxy selection. Network policy must also allow DNS
and direct access to the approved endpoints on their configured ports.

## SDAT pickup

Configure `worker.extraEnv.SDAT_TRANSPORTS` with the
[operator settings](../../docs/specs/2026-12-sdat-transport.md#operator-provisioning).
Keep passwords, SSH keys and known hosts in an existing Secret named by
`worker.sdat.credentialsSecret`. Reference the mounted files under
`/run/sdat/credentials`. For gateway pickup, `worker.sdat.gatewayClaim`
mounts an existing private PVC at `/run/sdat/gateway`. Both mounts are
optional, read-only and restricted to the worker. Use an owner-only
subdirectory per gateway endpoint and verify its owner and mode after
mounting. Keep the gateway separate from public media.

## Celery Beat

The chart runs one `django_celery_beat` scheduler by default. Keep
`beat.replicaCount: 1` to [avoid duplicate tasks](https://docs.celeryq.dev/en/stable/userguide/periodic-tasks.html#introduction).
For an external scheduler, set `beat.enabled: false` without quotes.

**Before upgrading an existing Beat Deployment from `RollingUpdate`**, switch
it to `Recreate` once. Skip this for fresh installs, external schedulers and
Deployments already using `Recreate`. Adjust the namespace and Deployment
name for your release.

```bash
kubectl -n openzev get deployment openzev-beat -o jsonpath='{.spec.strategy}'
kubectl -n openzev patch deployment openzev-beat --type=merge \
  -p '{"spec":{"strategy":{"type":"Recreate","rollingUpdate":null}}}'
```

The [merge patch](https://kubernetes.io/docs/tasks/manage-kubernetes-objects/update-api-object-kubectl-patch/#use-a-json-merge-patch-to-update-a-deployment)
removes the old rolling settings in the same request. Server-side apply can
retain them and Kubernetes rejects that combination. A connected Helm upgrade
stops before applying changes if Beat still uses `RollingUpdate`. Offline
renderers cannot check the live Deployment.

During a [`Recreate` rollout](https://kubernetes.io/docs/concepts/workloads/controllers/deployment/#recreate-deployment),
scheduling pauses until the old pod exits and its replacement starts. If the
replacement fails, scheduling stays paused. With workload metrics enabled,
check that `openzev_celery_beat_last_tick_timestamp_seconds` advances.
Manually deleting the pod can still cause overlap. A crash before Beat saves
its progress can cause a task to run again.

## Media PVC

By default, the chart creates a PVC and mounts it to `/app/media` in backend and worker.

Use an existing claim instead:

```yaml
media:
  pvc:
    existingClaim: openzev-media
```

When upgrading root-owned media, `fsGroup: 10001` grants group access on
storage drivers that support it. If the driver does not apply `fsGroup`, stop
the backend and worker and use a temporary maintenance pod mounting this
claim to run `chown -R 10001:10001 /app/media` as root before restarting them.

## Ingress

Default ingress routes:

- `/` to frontend
- `/api` to backend

Configure hosts/paths in `values.yaml` under `ingress.hosts`.

TLS can be enabled with `ingress.tls` (a standard list of Ingress TLS entries), e.g.:

```yaml
ingress:
  tls:
    - hosts:
        - openzev.example.com
      secretName: openzev-tls
```

When exposing openZEV via a domain, also set Django `ALLOWED_HOSTS`:

```yaml
backend:
  allowedHosts: "openzev.example.com"
```

If this is missing, Django may reject requests with `400 Bad Request`. With
`DEBUG` off it is mandatory: `manage.py check` fails (`accounts.E003`) unless
it names a non-development host.

### Trusted origins

The backend enforces CSRF on sign-in and cookie-authenticated writes.
Configure the browser's public origin so Django accepts sign-in, imports
and edits.

```yaml
backend:
  csrfTrustedOrigins: "https://openzev.example.com"
```

The value is the full origin — scheme and host, no path. When left empty it
falls back to `backend.corsAllowedOrigins`, so setting that alone is enough if
the frontend calls the API from the same origin. With `DEBUG` off, leave
neither empty: `manage.py check` fails (`accounts.E005`) unless the effective
origins are public HTTPS.

`accounts.W003` warns if the frontend URL has no matching trusted origin.
For a `csrf_failed` response, check the request log. `csrf_origin` and
`csrf_referer` point to the public host, forwarded HTTPS scheme or exact
browser origin. For `csrf_cookie` or `csrf_token`, check cookie settings
and reload the page before starting a new sign-in.
Deploy the UI and backend together. Mixed versions can briefly block sign-in
during a rolling update. Use a domain where all sibling subdomains that can
set parent-domain cookies are trusted, including for the OAuth binding cookies.

### Reverse proxies and NUM_PROXIES

Keep the defaults (`backend.numProxies: 0`, `backend.trustedProxyCidrs: []`)
for direct clients. The backend then uses the socket peer and ignores forwarded
identity and scheme. Older zero-hop releases can reuse values without a
`trustedProxyCidrs` key. The chart checks list structure, allowed characters
and prefix bounds (1–128). Django validates the IP family and network at startup.

Only enable forwarding on a private path with a consistent
number of proxies. Restrict backend access to the ingress using network policy.
The chart does not apply this restriction by default.

For an ingress terminating TLS and routing `/api` directly to the backend,
replace the example with the source IP or dedicated range seen by the backend.

```yaml
backend:
  numProxies: 1
  trustedProxyCidrs: ["192.0.2.10"]
```

- The public edge must **replace** incoming `X-Forwarded-For` with the
  client IP (no port or zone) and `X-Forwarded-Proto` with the external
  scheme. Preserve `Host` and `Authorization`. Keep headers out of access logs.
- Each additional internal proxy must append its actual peer to
  `X-Forwarded-For` and preserve one scheme. For example, with a TLS load
  balancer in front of an appending ingress, use `2` and list both proxy
  sources. Keep the count equal to the number of addresses retained.
  Compose uses the same two-hop model with [bundled nginx](../../docs/user-guide/01-getting-started.md#4-put-https-in-front-of-it).
- For rescheduled or scaled ingress pods, prefer a dedicated controller
  address pool. A shared pod range works for **one ingress hop** only if
  enforced network policies restrict backend TCP 8000 to the controller
  pods in their namespace. Check all additive policies and that the network
  plugin enforces them. A policy on the backend cannot validate another
  hop in the header. List only dedicated addresses for upstream proxies.
- With node NAT or host networking, verify the actual sources and isolate
  ingress on dedicated nodes or use a fixed proxy pool. Node traffic can
  bypass pod policies. Never trust shared NAT addresses that also admit
  untrusted callers. See [Kubernetes NetworkPolicy limits](https://kubernetes.io/docs/concepts/services-networking/network-policies/).

Django checks each sender from right to left, starting at the socket peer.
On missing, malformed or untrusted forwarding it stops at the last verified
address for audit and rate limits. It accepts forwarded HTTPS only after a
complete chain and a single `https` value. Incorrect settings can cause
redirect loops. Keep `backend.hstsSeconds: 0` until public HTTPS works.

Check the backend's JSON logs for `proxy-chain-rejected`. The warning gives
the reason in `error.code` and the hop from the backend in `openzev.proxy_hop`,
at most once per minute per middleware instance. If HTTPS redirects repeat
without a warning, check the scheme at the ingress. An explicit `http` is
valid and triggers a redirect when `backend.secureSslRedirect` is enabled.

**Upgrade the chart, values and backend together.** A positive count requires
a nonempty list, rendered as comma-separated `TRUSTED_PROXY_CIDRS` on the
backend only. Django rejects malformed networks, scoped addresses, mapped IPv6 proxy
entries and /0. List IPv4-mapped proxy addresses as plain IPv4.
Recheck the addresses after network changes. To roll back, restore the
previous chart, image and values together.

Before upgrading, check recent sign-in audit events for missing client IPs.
Password sign-in shares one fallback budget for unreadable or missing
addresses and logs `Password sign-in using shared fallback network limit`.
Ensure the selected entry contains a bare IP address. IPv4-mapped addresses
use the IPv4 budget. Each IPv6 /64 shares one password sign-in network budget.

The chart defaults to one year of HSTS from Django. Set `backend.hstsSeconds: 0`
**before deployment** when the ingress handles HSTS, as in the example below.
Check its defaults with the cluster operator first. A controller-wide change
can affect other hosts and their subdomains. Follow the
[staged rollout](../../docs/user-guide/01-getting-started.md#4-put-https-in-front-of-it)
and verify one header on HTTPS pages, assets, API responses and errors.

For the [cookie upgrade](../../docs/user-guide/01-getting-started.md#6-back-up-and-update),
switch both deployments together and drain old replicas before resuming sign-in.

## Email configuration

Set email-related values under `email` in `values.yaml`:

- `email.backend`
- `email.host`
- `email.port`
- `email.useTls`
- `email.hostUser`
- `email.defaultFromEmail`

Set frontend base URL used by backend-generated links and redirects at top-level:

- `frontendUrl` (with `DEBUG` off it must be a public HTTPS origin —
  `accounts.E004`)

The chart default email backend is the console backend, which only prints
mail to the container log: with `DEBUG` off, `manage.py check` fails
(`accounts.E006`) until a real delivery backend such as SMTP is configured.

`EMAIL_HOST_PASSWORD` can be loaded from an existing secret:

```yaml
email:
  existingSecret:
    name: openzev-mail-secret
    key: EMAIL_HOST_PASSWORD
```

For [operator alerts](../../docs/user-guide/10-email-configuration.md#operator-alerts),
roll out the address to all workers sharing the same `valkey.cacheUrl`.

```yaml
worker:
  extraEnv:
    JOB_FAILURE_ALERT_EMAIL: operations@example.org
```

## Valkey

Valkey is external to this chart (see [Not included](#not-included)).
Valkey uses the Redis protocol and `redis://` URLs. Point the Celery broker at `valkey.url`, and the
cache database (e.g. geocoding results — kept on a separate logical DB so
cache keys never collide with Celery's broker) at `valkey.cacheUrl`:

```yaml
valkey:
  url: redis://valkey.example.svc.cluster.local:6379/0
  cacheUrl: redis://valkey.example.svc.cluster.local:6379/1
```

Share one cache primary across backend replicas and keep their clocks and
secret keys consistent. In addition to ordinary cache access and `EVAL` for
registration, [password limits](../../docs/specs/2026-03-community-and-access.md#password-sign-in-limits)
need multi-key `WATCH` and `MGET`, `UNWATCH`, `MULTI`, `SET` with expiry,
`DEL` and `EXEC`. Check support in both the cache endpoint and its ACLs.

During a rolling upgrade, old replicas enforce only the previous IP limit.
New replicas start with an empty network history. If this overlap is
unacceptable, pause sign-in traffic at the ingress until all old replicas drain.

Verify a password sign-in after upgrading. Check logs for
`Password sign-in rate limit unavailable` even on success, since cleanup can
fail separately. Admission failures return HTTP 503. Restore cache access or
roll back the application. Monitor cache evictions and `auth_login` rejections.
Admins can identify private delays by the `password_throttled` audit reason.

All backend and Celery worker replicas need the same cache and `SECRET_KEY`
for encrypted signup and password reset requests. The cache also coordinates
reservations and throttles. Allow `EVAL` with `GET`, `DEL` and `EXPIRE` on the
cache keys. Keep capacity available during long jobs and alert on queue
delays approaching five minutes.

When upgrading to asynchronous signup and password reset, pause requests to
`/api/v1/auth/register/` and `/api/v1/auth/password-reset/` at the ingress
until any release migrations finish and all workers have rolled out. Old workers discard
the new task. Keep `FRONTEND_URL`, SMTP settings and the registration override
in sync between the backend and worker deployments.

### Upgrading from `redis.*`

Earlier chart versions configured this under `redis.url` and `redis.cacheUrl`.
Those values are deprecated but still honoured: when set they take precedence
over `valkey.*`, so an existing install that overrides them keeps pointing at
its current server (Redis or Valkey) with no change. Move the values to
`valkey.*` when convenient. The chart default now points at a host named
`valkey`; installs that relied on the old default host `redis` must set
`valkey.url` / `valkey.cacheUrl` (or keep `redis.*`).

## Example values

This example references the database, Django, JWT and SMTP Secrets. Production
[backups](#backup-encryption-key) require a key by default. Add the corresponding
`existingSecret` block for backups and, if used, for
[authenticator apps](#two-factor-encryption-key) and [pull integrations](#integration-encryption-key).

```yaml
frontendUrl: https://openzev.example.com

backend:
  allowedHosts: "openzev.example.com"
  csrfTrustedOrigins: "https://openzev.example.com"
  # See "Reverse proxies and NUM_PROXIES" above.
  numProxies: 1
  trustedProxyCidrs: ["192.0.2.10"]  # replace with the ingress source
  secureSslRedirect: true
  hstsSeconds: 0  # Set HSTS at the TLS ingress after verifying HTTPS.

webauthn:
  rpId: openzev.example.com
  origin: https://openzev.example.com

database:
  existingSecret:
    name: openzev-db-secret
    key: DATABASE_URL

valkey:
  url: redis://valkey.example.svc.cluster.local:6379/0
  cacheUrl: redis://valkey.example.svc.cluster.local:6379/1

secretKey:
  existingSecret:
    name: openzev-django-secret
    key: SECRET_KEY

jwtSigningKey:
  existingSecret:
    name: openzev-jwt-secret
    key: JWT_SIGNING_KEY

email:
  backend: django.core.mail.backends.smtp.EmailBackend
  host: smtp.example.com
  port: 587
  useTls: true
  hostUser: openzev@example.com
  defaultFromEmail: openzev@example.com
  existingSecret:
    name: openzev-mail-secret
    key: EMAIL_HOST_PASSWORD

ingress:
  enabled: true
  className: nginx
  hosts:
    - host: openzev.example.com
      frontendPaths:
        - /
      backendPaths:
        - /api
```
