# Troubleshooting

## General Issues

### Application Won't Start

**Problem:** openZEV services don't start or crash on startup.

**Diagnosis:**
```bash
docker compose logs
```

**Common causes:**

| Symptom | Cause | Fix |
| --- | --- | --- |
| Port already in use | Another app on 8080 (dev stack: 5173, 8001, 5432, 6379) | `lsof -i :8080` and stop the conflicting process, or change the port mapping in the compose file |
| Migration or app log names `accounts.E0xx`, `SECRET_KEY` or `JWT_SIGNING_KEY` | A required production setting in `.env` (`backend/.env` when built from source) is missing or wrong | Check [production settings](01-getting-started.md#2-configure-env) and [signing key upgrades](01-getting-started.md#signing-key-upgrades-and-rotation). Replace any reused signing key and preserve the encryption keys. |
| Database connection error | PostgreSQL not running | `docker compose ps` to check db service |
| Database setup or access denied | Missing secret, wrong password or incomplete upgrade | Check [PostgreSQL startup](#database-wont-start) |

### Can't Access Frontend

**Problem:** http://localhost:8080 doesn't load.

**Checks:**
1. Is the application container running and `healthy`? `docker compose ps` — see
   [Restarts and health](01-getting-started.md#restarts-and-health)
2. Try restarting: `docker compose restart app`
3. Check logs: `docker compose logs app`
4. Port conflict? Is port 8080 in use? `lsof -i :8080`

### Can't Access API

**Problem:** Requests to the API return an error or no connection.

**Diagnosis:** Call an endpoint that needs no sign-in and reads the database:

```bash
curl -i https://your-openzev.example.com/api/v1/auth/privacy-notice/
```

If the backend and its database work, it returns `200` and one entry per language,
such as `{"en":"","de":"","fr":"","it":""}`. In production use the public address:
`localhost` returns `400` unless it is in `ALLOWED_HOSTS`. The demo stack answers at
`http://localhost:8080`, the development stack (`docker-compose.dev.yml`) at
`http://localhost:8001`.

**Checks** for any other answer:

1. Backend running? `docker compose ps`
2. Check logs: `docker compose logs app` (`backend` on the two-container source build)
3. Database connected? `docker compose logs db`
4. More troubleshooting: Check Valkey for celery

## Authentication & Access

### Can’t Sign In {#cant-login}

| Symptom | Likely Cause | Solution |
| --- | --- | --- |
| "Sign-in failed" | Incorrect details or a short pause after repeated attempts | Check your email address and password. After several attempts, wait 30 seconds even if your password is correct. Check the [demo accounts](01-getting-started.md#demo-accounts). On a new production instance, [create the first admin account](01-getting-started.md#creating-the-first-admin-account) |
| Participant never set a password | The onboarding link was not used, or has expired | For a participant-only account, a manager of the community sends a new onboarding link from the **⋯** menu on the participant's row. If manager/viewer access was added, use the access invitation instead |
| "Invoice link unavailable" or "This link is no longer valid" | The link may be incomplete or access may have ended. Onboarding links also expire after 30 days | Scan the access QR code on the invoice again or open the original onboarding email. If the link still fails, contact the issuer or community manager. Keep the full link private |
| Participant forgot a chosen password | The current password is unknown | Sign in through an onboarding or invoice sign-in link, complete any two-factor check, then open **Account → Security → Reset password** within 15 minutes. See [password recovery](03-participant-management.md#a-participant-forgot-their-password) |
| Password recovery expired | More than 15 minutes since completed link sign-in | Sign in through a participant link again and retry. Accounts with independent access must use their normal login |
| Password saved, but account details could not be refreshed | The password write succeeded, then the account page refresh failed | Reload the page. If prompted to sign in, use the new password |
| "Permission denied" | Your account has no access to that community, or only view access | Ask a manager of the ZEV (or an admin) for access under **ZEV settings → People & access** |
| Codes from your authenticator app can't be checked | The server cannot read authenticator setups, usually after a restore or key change | Use a recovery code or a passkey, or ask an administrator; see [Locked out?](11-roles-and-permissions.md#locked-out) |
| Signed out on every device without logging out | Your password or email was changed, your two-factor was reset, or someone chose **Sign out everywhere** for your account | Sign in again; if you did not expect it, change your password and check with your administrator |
| Email-change link says it "does not work" | The link was already used, is older than 24 hours, or your password or address changed after you asked | Request the change again under **My Account → Profile** |
| An invoice or email link fails after a refresh | The browser removed the private part of the address | Scan the QR again or reopen the original email. Copy the full link including the part after `#`. Request a new link if the original has expired or was already used. |
| A second link stays on “Signing you in” | A previous sign-in in the same tab is still waiting for a response | Check your connection. Close the tab, reopen the original email link and check which account opens. |
| Email verified but no password set | Setup was interrupted | If signed in, choose **Open my account** to set a password. Otherwise use **Forgot your password?**. |
| Password-reset link says it "does not work" | The link was already used, is older than one hour, or your password or address changed after you asked | Request a new one with **Forgot your password?** on the sign-in page |
| "Request failed. Try again." | A connection or server problem interrupted the request | Check your connection. If an email link has already been used, return to sign-in or request a new link |
| "Too many requests" (HTTP 429) | Too many attempts in a short time | Wait for the time shown, or try again later. For a sign-in or confirmation link, reopen the email link after the wait. If different accounts on different networks hit the same limit, ask the operator to [check the proxy settings](#shared-429-errors) |
| "Sign-in is temporarily unavailable" | Password checks are unavailable | Try again later or use a registered passkey |
| "Registration is temporarily unavailable" | The service that limits registration attempts is temporarily unavailable | Try registering again later |

After several failed password attempts, openZEV pauses password checks for
up to 30 seconds, even if you switch networks.
You can still use a registered passkey or **Forgot your password?**.
Resetting your password does not shorten the wait shown.
Separate network limits can last longer.

### Forgot Password

On the sign-in page, choose **Forgot your password?**, enter your account email
address and select **Send reset link**. The link works once and expires after
one hour. You can use it even if you activated your account through signup or
an access invitation and left before setting a password. This also works if
your temporary password expired. If your account has no email address, ask
the instance operator for [account recovery](11-roles-and-permissions.md#user-cannot-login).

If openZEV rejects the password, try another
passphrase with the same link before it expires.

Setting a new password signs you out on every device. Sign in again with the
new password and your usual second factor, if you use one.

The confirmation is the same for every address. If no email arrives within a few minutes, check
the address and your spam folder. If you already requested a link in the last
15 minutes, use that link or wait before requesting another. If you have yet
to activate the account, use the original verification or invitation email.

- **Participant-only accounts without a password:** ask a manager of the community to send the
  onboarding link again (**Participants → ⋯ → Send onboarding link**). It signs you in, and you
  choose a password. If your invoice has a participant QR code, you can also request a sign-in
  link from the page it opens.
- **Accounts that sign in with an external provider only:** use that provider.

### "Unauthorized" / "403 Forbidden" Errors

**Problem:** You cannot open a page or perform an action.

**Cause:** Your access to this community doesn't allow it (for example, you are a viewer).

**Fix:**
1. Ask a manager of the ZEV (or an admin) to check your access under **ZEV settings → People & access**
2. Ask for additional access if you need it
3. Ensure you're in correct ZEV (use ZEV selector if available)

### Can't See Other ZEVs

**Expected behavior:** you only see the communities you have access to or take part in.

**If you need access:** ask a manager of that ZEV (or an admin) to give you access.

### Shared 429 Errors

People behind the same office router often share a public IP address and
the same sign-in and registration limits. Password sign-ins also share a
network limit within each IPv6 /64. The `Retry-After` header, when present,
gives the wait in seconds. If different accounts on different networks hit
the limit together, openZEV may be counting requests against a proxy's address.

As a platform admin, compare `ip_address` on recent `auth.login` events
from different networks in the [audit API](14-admin-console.md#audit-logs).
A proxy address means the client address may be missing or unverified.
An invalid connection address appears as `null`.

Keep `NUM_PROXIES=0` for direct connections. For [production Compose](01-getting-started.md#4-put-https-in-front-of-it),
check the two trusted hops and `TRUSTED_PROXY_CIDRS` after network changes.
For [Kubernetes](../../charts/openzev/README.md#reverse-proxies-and-num_proxies),
check the actual ingress source and the number of retained addresses.

Look for `proxy-chain-rejected` in the backend's JSON logs. The warning
reports the reason in `error.code` and the hop counted from the backend in
`openzev.proxy_hop`, at most once per minute per middleware instance.
If redirects repeat without a warning, verify that the TLS edge sends
`X-Forwarded-Proto: https`. An explicit `http` triggers a redirect without
a warning. Keep rate limits enabled and avoid logging raw headers.

## Data Import & Metering

### "Metering point not found" on import

Import fails because a metering point ID in the file doesn't exist. See
[Metering Imports → Handling Import Errors](05-metering-import.md#handling-import-errors).

### Readings imported but not billed

Imports do not check assignment windows: a reading on a day when the meter has
no assignment holder is stored, but billed to nobody. **Metering → Data
Quality** shows an **Unassigned readings** warning for such meters. Fix the
assignment's validity dates — see
[Metering Points → Assignment Validity](04-metering-points.md#assignment-validity-periods) —
and regenerate affected draft invoices.

### An archive upload fails

If the file is too large, upload a smaller archive. If the request failed,
check your connection and try the preview again. If you already started
the import, check the ZEV list before submitting it again.

### Import hangs or times out

**Problem:** Large file upload gets stuck.

**Causes:**
- File too large (the limit is 50 MB per file)
- Network timeout
- Backend processing slow

**Fix:**
1. Break large files into monthly chunks
2. Ensure stable internet connection
3. Check backend logs: `docker compose logs backend`
4. Restart service: `docker compose restart backend`

### Data quality shows mostly "Missing"

Many meters show "Missing". Diagnose the gaps with
[Metering Analysis](06-metering-analysis.md) before re-importing.

## Billing & Invoices

### "Cannot generate invoices"

**Problem:** The generate action is missing or returns an error.

**Checks:**
1. Metering data imported? Check **Metering → Charts**
2. Tariffs configured? Check **Tariffs**
3. Participants active? Check **Participants**
4. Data quality OK? Check **Metering → Data Quality**
5. Does the row say an existing invoice covers or overlaps the period? Invoices
   from an earlier billing interval block generation — follow its link to the
   blocking invoice

### Invoice totals seem wrong

**Troubleshooting:**
1. Check [billing allocation model](08-billing-allocation-explained.md) to understand calculation
2. Verify tariff prices in **Tariffs**
3. Check data quality for gaps
4. Manually verify example row:
   - Energy (kWh) × Price (CHF/kWh) = Line total (CHF)
   - Compare with invoice

**If still wrong:**
- Share the invoice **number and billing period** with support or the developer for review
- Provide the raw readings and tariff configuration used for that period

### "Cannot send invoice" / Email failed

Check the recipient and error in [email history](09-invoice-management.md#email-history).
Follow the [recovery steps](10-email-configuration.md#email-failed-or-not-received)
to retry, send to a corrected address or deliver the PDF manually.

### Invoice appears but participant hasn't received email

**Problem:** Status shows **Sent** but participant hasn't received email.

**Check:**
1. Ask participant to check spam/junk folder
2. Verify email address is correct in **Participants**
3. Check **Billing → Emails** for the delivery status
4. If status = **Failed**, resend manually or correct email + resend

## Performance

### Application is slow

**Problem:** Pages load slowly or create operations time out.

**Checks:**
1. Database size too large? Check storage: `docker compose exec db du -sh /var/lib/postgresql/data`
2. Memory usage? `docker stats`
3. Restart services: `docker compose restart`

### Chart rendering is slow

**Problem:** Metering Data chart takes long time to render.

**Fix:**
1. Narrow date range (select 7 days instead of year)
2. Use a coarser resolution (daily instead of hourly)
3. Select a specific metering point instead of the whole-ZEV total

## Database

### Database won't start

```bash
docker compose ps -a
docker compose logs db bootstrap migrate
```

Use the installation's project name (`-p`) and Compose file for every command.
Never delete a volume or grant the runtime role administrator rights to fix startup.

- **Missing secret.** Check [permissions](01-getting-started.md#postgresql-secrets)
  and SELinux labels. Restore matching files. Recreate running containers after replacing mounts.
- **Cannot connect.** Check the PostgreSQL logs, network, readiness and SCRAM settings.
- **Cannot authenticate.** PostgreSQL sets the initial password only on an empty volume.
  For an old installation follow the [upgrade procedure](#upgrade-an-existing-compose-database).
  For lost credentials after adoption, [rotate the passwords](#rotate-postgresql-passwords).
  If a **new, empty** installation initialized with a malformed administrator file,
  correct the files, follow the rotation steps through the local `\password` command,
  then run `docker compose -p "$old" up -d`. Skip the community query and `rotate`
  when there are no tables or application roles yet. Confirm the empty database
  with `\dt` and the intended volume before resetting the password.
- **Unexpected roles, memberships or owners.** Inspect `\du` and `\dt+` with
  `docker compose exec db psql -X -U openzev`. If the database was recreated
  inside an existing cluster, [restore to fresh volumes](#move-a-compose-database-and-its-media-to-fresh-volumes).
- **Migration or grant failed.** Keep writers stopped, fix the error and rerun
  `docker compose up -d`. The migration job refreshes grants on every run.
- **Disk full or corruption.** Expand storage or [restore from backup](18-backups.md#restoring-an-instance).

### Upgrade an existing Compose database

**Changing PostgreSQL majors or mount paths?** [Move both volumes](#move-a-compose-database-and-its-media-to-fresh-volumes)
instead, including for PostgreSQL 18 to 19. In-place adoption is for the stock,
dedicated cluster with unchanged `PGDATA`. It transfers all public tables and
owned sequences to `openzev_migrate`.

Block traffic, drain jobs and follow [backup steps 1 and 2](#1-check-the-source-and-stop-writes)
with the old configuration. Verify the database and media together in isolation.
Keep the matching version, configuration and keys. Encrypt retained copies and
remove temporary plaintext after verification. **Stop on any error. Never run `down -v`.**

Stay in that shell with `old` set to the verified project. Install the matching
Compose file and [create three secrets](01-getting-started.md#postgresql-secrets).
Remove `OPENZEV_VERSION` from `.env`. Confirm the resolved images match the release
before pulling. For source builds set `COMPOSE_FILE` to the chosen file and
substitute `build` for `pull`. The last command checks the files without connecting.

```bash
unset OPENZEV_VERSION OPENZEV_DB_SECRETS_DIR
docker compose -p "$old" config --images
docker compose -p "$old" pull
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py check
```

Start only the database. Verify the mount is `${old}_postgres_data` at
`/var/lib/postgresql/data`, then check communities, databases, roles and grants.

```bash
docker compose -p "$old" up -d --wait db
docker inspect -f '{{range .Mounts}}{{.Name}} {{.Destination}}{{println}}{{end}}' "$(docker compose -p "$old" ps -q db)"
docker compose -p "$old" exec -T db psql -X -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
docker compose -p "$old" exec -T db psql -X -U openzev -c '\l' -c '\du' -c '\dn+' -c '\dp public.*'
```

A DBA must investigate and move unsupported customizations before adoption,
including extra roles, extensions, views and public or default grants.
If compromise is suspected, recover from a trusted backup on a clean cluster.

Reset the administrator over the stock local socket, then adopt. Keep shell
tracing off. The two lines answer the hidden password prompts. For custom
authentication use your DBA's recovery procedure.

```bash
awk '{print; print}' .db-secrets/openzev |
  docker compose -p "$old" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev -c '\password openzev'
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py adopt
```

If this upgrade also encrypts OAuth secrets and reusable links, return to
the [credential checks](18-backups.md#migrate-and-check-credentials-in-compose)
after `adopt`. Keep the app, worker and scheduler stopped until both checks pass.

Only after success run `docker compose -p "$old" up -d` and check
`docker compose -p "$old" ps -a`. Both jobs must exit with code 0.
Verify health, workers, sign-in, communities, invoice PDFs and a backup
before reopening traffic.

**Interruption.** Ownership and roles change atomically. Inspect `\du` and
`\dt+`. If ownership transferred, resume after `adopt`. Otherwise correct
the error and retry adoption. The administrator password changes separately.

**Rollback.** Before migration, an isolated old stack can reconnect using the
new administrator password in its configuration and connection URLs. After
migration restore the verified database, media and keys to separate volumes
with the previous release and a unique password. Never use the published password.
Reverting YAML alone leaves ownership, credentials and schema changes in place.

### Rotate PostgreSQL passwords

Schedule downtime for rotation or lost-file recovery. Keep a verified backup.
Select the actual project and file, then check the containers and volumes.

```bash
old=openzev
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
docker compose -p "$old" ps -a
docker volume inspect "${old}_postgres_data" "${old}_backend_media"
```

Block traffic, drain jobs and run `docker compose -p "$old" stop`. Protect and
move aside the current secret directory if available. [Generate three new files](01-getting-started.md#postgresql-secrets).
Use the same release throughout.

```bash
unset OPENZEV_DB_SECRETS_DIR
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py check
docker compose -p "$old" up -d --wait --force-recreate db
docker inspect -f '{{range .Mounts}}{{.Name}} {{.Destination}}{{println}}{{end}}' "$(docker compose -p "$old" ps -q db)"
docker compose -p "$old" exec -T db psql -X -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
docker compose -p "$old" exec -T db psql -X -U openzev -c '\du'
```

**Stop on any error or unexpected mount, community or role.** With tracing off,
reset the administrator over the stock local socket, then rotate both logins.

```bash
awk '{print; print}' .db-secrets/openzev |
  docker compose -p "$old" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev -c '\password openzev'
docker compose -p "$old" run --rm --no-deps bootstrap python compose_postgres.py rotate
```

After success run `docker compose -p "$old" up -d --force-recreate app worker beat`
(use `backend worker beat frontend` for the split build). Verify health and
a backup before resuming traffic. If interrupted, repeat with the same files.
To roll back, repeat with the protected previous set only if still trusted.
Retire superseded credentials securely.

### Database backup

Use the built-in backups: they cover the database **and** the invoice PDF files,
can be encrypted, and can be verified. See [Backups](18-backups.md). To recover
from one — on a fresh installation, over an existing one, or for one community
only — see [Restoring an instance](18-backups.md#restoring-an-instance) and
[Restoring one community](18-backups.md#restoring-one-community).

If the backup page says **backups have fallen behind**, check in this order: is the
Celery **worker** running (Overview → System health)? Is the **scheduler (beat)**
running? Did the last run fail (the reason is on the failed row)? Is the destination
reachable (**Test** it)? If a backup or restore fails with *the backup file is no
longer available*, the worker and the web process are not looking at the same local
directory: use a shared volume, or an S3 destination. See
[Scheduling and keeping backups](18-backups.md#scheduling-and-keeping-backups).

### Move a Compose database and its media to fresh volumes

Use this procedure to move an existing installation between Compose projects
on the same Docker host. A SQL dump alone leaves invoice PDFs behind. For a
backup made in openZEV, use the [instance restore](18-backups.md#restoring-an-instance)
instead.

These commands assume the stock database, user and named volumes. Run them
in one shell. **Stop on any error.** Keep the original Compose file, environment,
PostgreSQL version and mount path available. Carry the original application
secrets and encryption keys over to the new configuration.

#### 1. Check the source and stop writes

In the original project directory, select the file you used to run it.
Replace the example project names. Check `docker compose ls -a` and
`docker volume ls` first. The source volumes must exist and the new project
name and both target volumes must be unused.

For both projects set `COMPOSE_FILE` to the files actually used. With the network
override use `docker-compose.yml:docker-compose.override.yml` in the shell below.
The old network still exists after a stop. Choose a free subnet for the new project
and update its [trusted addresses](01-getting-started.md#reserve-proxy-addresses).

```bash
old=openzev
new=openzev-migrated
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
docker compose ls -a
docker volume ls
docker volume inspect "${old}_postgres_data" "${old}_backend_media"
docker compose -p "$old" ps -a
```

Block incoming traffic and stop any external writers. Stop the stack, then
start only the original database. Wait for `pg_isready` to report that it is
accepting connections.

```bash
docker compose -p "$old" stop
docker compose -p "$old" start db
docker compose -p "$old" exec -T db pg_isready -h 127.0.0.1 -U openzev -d openzev
```

#### 2. Back up both volumes

Check that the community names are the ones you expect before taking the
dump. Keep the SQL and media archive together in a private directory outside
the volumes.

```bash
docker compose -p "$old" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
umask 077
backup=$(mktemp -d "$HOME/openzev-move.XXXXXXXX")
docker compose -p "$old" exec -T db pg_dump --no-owner --no-privileges -U openzev openzev > "$backup/database.sql"
docker run --rm -v "${old}_backend_media:/media:ro" postgres:19-alpine \
  tar -C /media -cf - . > "$backup/media.tar"
ls -lh "$backup"
docker compose -p "$old" stop db
```

#### 3. Restore into the new project

Switch to the directory with the new configuration, generate fresh
[PostgreSQL secrets](01-getting-started.md#postgresql-secrets) and set `COMPOSE_FILE`
to its filename. Remove `OPENZEV_VERSION` from `.env`, verify the images
before pulling, and use `build` instead of `pull` for source builds.
Create the media volume with the project labels before starting workers.

```bash
export COMPOSE_FILE=docker-compose.yml
if [ -f docker-compose.override.yml ]; then
  COMPOSE_FILE="$COMPOSE_FILE:docker-compose.override.yml"
fi
unset OPENZEV_VERSION OPENZEV_DB_SECRETS_DIR
docker compose -p "$new" config --images
docker compose -p "$new" pull
docker compose -p "$new" run --rm --no-deps bootstrap python compose_postgres.py check
docker compose -p "$new" up -d --wait db
docker volume create --label "com.docker.compose.project=$new" \
  --label com.docker.compose.volume=backend_media "${new}_backend_media"
docker volume inspect "${new}_postgres_data" "${new}_backend_media"
```

Wait for the database to accept connections. Check that the volumes belong
to the new project, the database has no tables and the media volume is empty.

```bash
docker compose -p "$new" exec -T db psql -U openzev -c '\dt'
docker run --rm -v "${new}_backend_media:/media:ro" postgres:19-alpine ls -A /media
```

If either contains data, stop and choose a fresh project name. Otherwise
restore both backups and compare the community list with the original.

```bash
docker compose -p "$new" exec -T db psql -X -v ON_ERROR_STOP=1 -U openzev openzev < "$backup/database.sql"
docker run --rm -i -v "${new}_backend_media:/media" postgres:19-alpine \
  tar -C /media -xf - < "$backup/media.tar"
docker compose -p "$new" exec -T db psql -U openzev -c 'SELECT name FROM zev_zev ORDER BY name'
```

Only if the communities match, adopt the restored schema.

```bash
docker compose -p "$new" run --rm --no-deps bootstrap python compose_postgres.py adopt
```

If this upgrade also encrypts OAuth secrets and reusable links, return to
the [credential checks](18-backups.md#migrate-and-check-credentials-in-compose)
after `adopt`. Keep the app, worker and scheduler stopped until both checks pass.

The dump omits role ownership and permissions so it can load before the
application roles exist. Adoption assigns the restored tables to the
migration role. Startup then applies the matching application grants.

#### 4. Check the restored application

Start the new stack with `docker compose -p "$new" up -d`. Sign in, check
recent invoices and open several PDFs before admitting traffic. Keep using
the new project name for future Compose commands. Keep the old volumes
until the migration is verified. If checks fail, stop the new project and
restart the original with its original file, project name and environment.
Encrypt the recovery copies you retain and securely dispose of the temporary
plaintext dump, media archive and superseded configuration after verification.

## Email & Async Jobs

### Email not being sent

Invoices show **Pending**, **Failed** or **Delivery unknown**. See
[Email Configuration → Handling Email Failures](10-email-configuration.md#handling-email-failures).
A common cause is the Celery worker not running — check `docker compose logs worker`.

### Background jobs stuck

**Problem:** Import or invoice generation never completes.

If the worker was killed while it was working (often because the server ran out
of memory), openZEV notices by itself. Jobs that had started are marked after
about half an hour, waiting ones after four hours or longer. Nothing is repeated
automatically:

| You see | Do this |
| --- | --- |
| **PDF failed** on an invoice | **Generate PDF** on it, or **Regenerate all PDFs** for the period |
| **PDF failed** on a credit note | **Generate PDF** next to it on the invoice page |
| Notification that generating the invoices failed | Open the period and generate the missing invoices again |
| Email **Failed**, *Interrupted before sending* | **Retry** in **Billing → Emails** |
| Email **Delivery unknown** | [Ask before you send it again](10-email-configuration.md#delivery-unknown) |

This check needs the scheduler (beat).

**If nothing changes:**
1. Restart worker service: `docker compose restart worker`
2. Check Valkey: `docker compose logs valkey`
3. Check worker and scheduler status under **Platform → Overview → System health**

## Getting Help

### Logs

Most issues can be diagnosed from logs:

```bash
# All services
docker compose logs

# Specific service
docker compose logs backend
docker compose logs frontend
docker compose logs worker
docker compose logs db

# With timestamps
docker compose logs -t

# Follow live (tail)
docker compose logs -f backend
```

### Export Logs for Support

```bash
docker compose logs > openzev_logs.txt
```

Before sharing the file, remove credentials, personal billing data and
private links. Anyone with a valid
[participant invoice link](02-zev-setup.md#participant-access-from-the-invoice)
can open that invoice without signing in.
[Revoke an exposed link](09-invoice-management.md#revoking-a-link) on the
affected invoice.

### System Information

When reporting issues, include:
- Docker version: `docker --version`
- Docker compose version: `docker compose --version`
- OS: Linux, Mac, Windows
- Amount of data: # of participants, invoices, metering points
- Issue reproducibility: Always? Sometimes? After import?

## Next Steps

- Review specific guide for your issue (e.g., [Metering Imports](05-metering-import.md))
- Check [Email Configuration](10-email-configuration.md) for email issues
- Visit [GitHub Issues](https://github.com/splattner/openzev/issues) to search for your issue or report new ones
