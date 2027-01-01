# Credential upgrades during maintenance

Use this procedure when crossing any of these accounts migration boundaries.
An installation crossing multiple boundaries can use one maintenance window.

- **Credential provenance** (`0028_participant_link_provenance` and
  `0029_mark_legacy_participant_credentials`). Old processes can issue credentials
  without recording their participant origin.
- **Initial password setup** in `accounts.0034_initial_password_deadline`.
  Review the [account recovery steps](#initial-password-setup) before starting.
- **MFA recovery codes** (`0035_recovery_code_slots` and `0036_wrap_recovery_codes`).
  Old processes cannot supply the required slot or verify wrapped codes. Allow one
  password hash per unused code, up to ten per account. Estimate the maintenance
  window on a protected copy with the production password hasher before upgrading.

1. Put the application behind a maintenance response.
2. Stop accepting requests and drain in-flight requests, including OAuth callbacks.
   Stop all old web, worker and scheduler processes. Prevent automatic restarts.
   Take and verify a protected backup of the database and media on the old release.
3. Run the Compose migration job below or, outside Compose, run
   `python manage.py migrate` with the new application code. If
   interrupted, keep traffic blocked and rerun the command. Do not take a backup
   from a partially migrated database.
4. Complete the credential review below. Start only the new application processes. Check login and participant-link access,
   then remove the maintenance response.

For the published release stack (`deploy/docker-compose.yml`, downloaded as
`docker-compose.yml`), **keep the old Compose file and image version** through
backup verification. Block traffic and stop the old processes. Keep the database
and broker running.

```bash
docker compose stop app worker beat
```

Take your database and media snapshots now. For a verified openZEV archive,
set `BACKUP_DIR` to a protected absolute host directory writable by the old
image's application user, outside media storage. Keep the backup keys separately.

```bash
docker compose run --rm --no-deps -v "${BACKUP_DIR:?}:/backup" app \
  python manage.py openzev_backup --path /backup
```

Set `BACKUP_FILE` to the filename from the reported location. Check that the
archive is encrypted and complete, including the expected media.

```bash
docker compose run --rm --no-deps -v "${BACKUP_DIR:?}:/backup:ro" app \
  python manage.py openzev_backup_verify "/backup/${BACKUP_FILE:?}"
```

After successful verification, keep the old file, image and configuration for rollback.
Keep PostgreSQL on its current major version. Switching from 18 to 19 requires
a separate [database upgrade](https://www.postgresql.org/docs/current/upgrading.html).
Clear `OPENZEV_VERSION` overrides in the shell and `.env`. With writers stopped,
[upgrade any legacy PostgreSQL roles](user-guide/12-troubleshooting.md#upgrade-an-existing-compose-database)
through `adopt`. Keep the application stopped. After `adopt`, select the target
project with `export COMPOSE_PROJECT_NAME="$old"` for an in-place upgrade or
`export COMPOSE_PROJECT_NAME="$new"` after moving volumes. Set
`CREDENTIAL_ENCRYPTION_KEYS` before migrating across `accounts.0037`.
Follow the [Compose upgrade instructions](user-guide/01-getting-started.md#6-back-up-and-update)
for proxy settings and matching images. Keep traffic blocked and run the following commands.

```bash
docker compose pull
docker compose stop app worker beat
docker compose up -d db valkey
docker compose run --rm migrate
```

If the command fails, leave the processes stopped, correct the cause and rerun
the migration. After it succeeds, check the migration list.

```bash
docker compose run --rm --no-deps app python manage.py showmigrations accounts
```

Start the new processes only when the expected migrations are marked `[X]`.

**Pause here.** Check affected accounts against the pre-upgrade review below.
Disable accounts with unconfirmed credentials before restarting. If the upgrade
also includes `accounts.0037`, run both [OAuth and link checks](user-guide/18-backups.md#migrate-and-check-credentials-in-compose)
before starting the services.

```bash
docker compose up -d app worker beat
```

Compose waits for successful role setup and migration before starting the
workloads. Repeating the migration job refreshes runtime grants.

For source builds, stay on the old checkout and images until the backup is
verified. Then update the source, keep the database image on its current major
version, build the new application images and migrate. The fullstack file uses
`app`. Pass `-f docker-compose.fullstack.yml` and, if using the proxy network override,
`-f docker-compose.override.yml` to every Compose command. The
split `docker-compose.yml` uses `backend` instead of `app` and requires stopping
and starting `frontend` too. Keep database and broker services running.

On Kubernetes, drain and scale old web, worker and scheduler deployments to zero. Suspend autoscaling and
reconciliation that would restart them. Run a single Job with the new backend
image, configuration and secrets, overriding the container command with
`python manage.py migrate`. Wait for success before rolling out only new replicas
and restoring scaling. An ordinary Helm rolling upgrade does not enforce this sequence.

## MFA recovery codes

Existing printouts still work once per unused code. The upgrade cannot increase
their original randomness or protect earlier copies of the database. Encourage users to regenerate their codes and save the
new list. Take and verify a new protected backup after upgrading.

The ten-minute expiry applies to outstanding invoice sign-in links, even if
an earlier email promised 15 minutes. Users can request another link. Check
that server clocks are synchronised before reopening sign-in.

### Rollback after traffic has resumed

The hashes cannot be converted back. Block traffic and drain writers again.
Preserve the newer database and its audit history before restoring anything.
Record the target account IDs of successful `auth.mfa.recovery_used` and
`auth.mfa.recovery_regenerated` events since the snapshot. Also reconcile
factor removals, admin resets, account changes and access promotions that
retired codes. Treat the ID list as private. A restored snapshot alone cannot
tell you which codes were used later.

Restore the pre-upgrade backup on a separate installation running its matching
release. Keep it offline. Reconcile later changes there, including credentials
and session revocations. In the **isolated restored installation**, verify the
affected account IDs against the restored users. Retire their entire unused
lists without removing their other factors. The command prompts for the
comma-separated numeric IDs and confirmation.

```bash
docker compose run --rm --no-deps app python manage.py shell -c '
from django.contrib.auth import get_user_model
from accounts.models import MfaRecoveryCode
ids = {int(value) for value in input("Verified account IDs: ").split(",")}
if get_user_model().objects.filter(pk__in=ids).count() != len(ids):
    raise SystemExit("Unknown account ID. No codes were retired.")
rows = MfaRecoveryCode.objects.filter(user_id__in=ids, used_at__isnull=True)
print("Unused codes to retire:", rows.count())
if input("Type RETIRE to delete those codes: ") == "RETIRE":
    print("Retired:", rows.delete()[0])
'
```

Confirm the counts and arrange regeneration using each person's remaining
factor. Keep access closed until reconciliation is complete. If you cannot
establish which lists were affected, fix the upgraded installation in place
or retire all potentially affected lists under your incident recovery process.

## Credential provenance upgrade

Do not roll application code back across this boundary while serving traffic.

## Participant credentials

The participant backfill signs existing participant-only accounts out once and marks local
credentials whose origin is unknown. Those credentials remain usable for participant
access but cannot establish manager/viewer or issuer/representative access. An
access invitation is needed unless an independent identity qualifies. Existing
protected accounts keep their credentials. The backfill also discards pending OAuth
exchange codes for affected accounts and expires all pending OAuth account-linking
requests, including protected accounts. Users can start linking again after signing in.
Ordinary OAuth login states are preserved.

Reversing the data migration does not undo these trust decisions or restore sessions.
For account recovery after verifying the person's identity, use the documented
[`recover_password` operation](user-guide/11-roles-and-permissions.md#user-cannot-login).

## Initial password setup

Before upgrading, identify accounts that still require a password change and have
a usable local password. In a private Django shell on the old version, list
their IDs and creation times. Keep the output confidential.

```python
from accounts.models import User

pending = User.objects.filter(must_change_password=True).exclude(password="").exclude(password__startswith="!")
list(pending.values_list("pk", "date_joined"))
```

Verify that they can receive recovery mail. Arrange
[verified operator recovery](user-guide/11-roles-and-permissions.md#user-cannot-login)
with shell access for people without a working mailbox. Advise them
that credentials issued more than 24 hours ago will no longer work, including
older passwords flagged manually. Affected integrations need replacement
tokens after setup.

Review existing passkeys, linked identities and second factors with the
account holder before maintenance. Recheck changes while traffic is stopped. An earlier session could
have added them before setup. They remain usable by design, including for
independent sign-in after a password expires. Disable accounts with unconfirmed
credentials until an operator can verify the owner and remove those credentials.
Review supplementary data sources created or maintained by affected accounts.
Rotate any unconfirmed push tokens. These tokens remain bound to a single
source and are independent of browser sessions.
Treat backups as sensitive. They include a salted verifier for reuse prevention.

Migration `0034` follows `accounts.0032`, `analytics.0001` and `tariffs.0025`.
It expires affected passwords 24 hours after account creation at the latest.
It revokes their browser sessions, OAuth exchange codes, API keys, analytics
tokens and price feed tokens. Existing impersonation sessions across the
installation require a fresh start. Unflagged account passwords and
passwordless sign-ins remain unchanged.

An older process can still accept expired passwords and cannot reliably
create accounts after migration. Keep traffic blocked throughout the change.
To roll back, disable accounts with pending passwords or finish recovery
before downgrading the schema and restarting older processes. Reversing the
migration discards deadlines and reuse verifiers. Revocations remain in effect.
