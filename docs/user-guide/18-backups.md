# Backups

Back up the whole instance, or a single community, to a local directory or to
S3-compatible storage. Administrators manage backups under
**Platform → Settings → Backup** (`/admin/system-settings?tab=backup`).

> [Restore one community](#restoring-one-community) from the Backup tab.
> [Restore a whole instance](#restoring-an-instance) from the server’s command
> line. [Schedule regular backups](#scheduling-and-keeping-backups) and
> [verify your archives](#verifying-a-backup).

**System health** shows the current status. **System activity** opens the
platform audit log filtered to system events, including backups and restores.
If a section fails to load, choose **Retry** in that section.
A failed refresh leaves the last known status visible with a warning.

[Sort](01-getting-started.md#sorting-tables) by **Status** or, in Jobs,
**Integrity** to see failures first. Tables show up to 100 rows per page.
In History, **Backup taken** puts the newest backups first and undated
archives last.

## What a backup contains

A whole-instance backup includes every community’s data plus the shared
platform records.

| Platform records | Community records |
|---|---|
| Accounts, API keys, passkeys and two-factor devices | Settings, access grants, parties, roles, participants and onboarding links |
| Regional settings, feature flags, VAT rates, OAuth providers | Buildings, metering points, roof planes and assignments |
| PDF and email templates | Tariffs, price bands and one-off charges |
| Dynamic price series and sources | Meter readings, held values and import history |
| Audit events without a community | Supplementary sources and readings, analytics tokens |
| Issued contracts whose community was deleted | Invoices, payments, credits, PDFs, access links and email history |
| | Issued contracts, delivered documents and the community’s audit trail |

openZEV copies invoice PDFs, credit PDFs and delivered files into the archive.
A plain `pg_dump` omits files in the media volume.

Backups exclude sessions, short-lived login and verification tokens,
temporary export downloads, notifications, backup destinations, schedules
and encryption keys. Keep the keys separately so you can restore the archive.
After a restore, managers turn on [metering alert emails](06-metering-analysis.md#alerts-for-managers) again.

Backups include imported readings, grid meter revisions and comparison settings.
Restoring a backup from before grid meter check was available clears grid data
in the restored communities. Take a fresh backup first.

Backups exclude [SDAT inbox](05-metering-import.md#sdat-inbox)
files, receipts, routes, mandates and proofs. Before restoring, ask the operator to
check pending deliveries and keep any originals needed for recovery.

## Encrypt your backups

**A backup is the most sensitive file openZEV can produce.** Unencrypted, it holds
password hashes, participants' names, addresses and consumption profiles, every
invoice and any scannable access links in PDFs. Older backups can also contain
readable OAuth client secrets and links.

> **Upgrade note.** Production installations (`DEBUG=False`) now **require**
> encryption by default: without a backup key, no new backup is created.
> Existing archives are unchanged; a restore that needs a new safety backup
> still needs a key. Development installations (`DEBUG=True`) stay permissive
> unless explicitly configured.
>
> 1. Generate a backup key with the command below. Keep existing keys if any are
>    already configured; do not replace a key just to adopt this policy.
> 2. Save a protected copy outside this server, for example in the operator's
>    password manager. Keep the recovery instructions accessible if the server
>    is lost.
> 3. Configure the same key list and policy in backend, worker, beat and
>    administrative CLI environments. Recreate/restart affected processes through
>    the deployment's normal workflow; editing an env file does not update
>    running processes. Apply this to every place those environments are
>    defined (Compose files, Helm values) so a redeploy does not revert it.
> 4. Take a backup, confirm its recorded `encrypted` state, and verify it. Use the
>    existing restore-drill instructions to test recovery on a disposable instance
>    before relying on it.
> 5. Preserve old backups until a replacement is verified; switching the setting
>    does not encrypt earlier files.
>
> To deliberately allow plaintext, set `BACKUP_REQUIRE_ENCRYPTION=False`. For a
> one-off plaintext run without changing web or worker settings, scope it to
> that command (the directory must be one the operator has secured):
>
> ```bash
> BACKUP_REQUIRE_ENCRYPTION=False python manage.py openzev_backup --path /secure/backups
> ```
>
> The opt-out also permits plaintext safety backups in any process using it.
> Configured valid keys still encrypt; rejected keys still fail.

Encryption is switched on by setting `BACKUP_ENCRYPTION_KEYS` on the server. Generate
a key with:

```bash
python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

- When unencrypted backups are permitted, the page warns that backups are not
  encrypted, below any urgent stale-backup warning. Missing required or unusable
  keys remain blocking errors. Every backup records whether it was encrypted.
- Backups are encrypted with AES-256-GCM. Several keys can be listed, comma
  separated: the first encrypts, every one can decrypt. To rotate, add the new
  key **in front**, take fresh backups, and drop the old key only once no backup
  you still need was made with it — and no stored destination secret still
  needs it, since new backups do not re-encrypt stored credentials.
- **Keep a copy of the key somewhere other than the server.** Without it an
  encrypted backup cannot be opened — by anyone, including us. It is a separate
  secret from `MFA_ENCRYPTION_KEYS`, `INTEGRATION_ENCRYPTION_KEYS`, `SECRET_KEY`
  and `JWT_SIGNING_KEY`, and it is not stored in the
  backup.
- Keep the original `MFA_ENCRYPTION_KEYS` for authenticator apps and
  `INTEGRATION_ENCRYPTION_KEYS` for stored energy source credentials.
  An [instance restore](#restoring-an-instance) can finish without these keys.
  openZEV then cannot read the affected authenticator secrets or energy
  source credentials.

### Protecting OAuth and reusable links

**Save the keys separately from your backups.** A single unreadable OAuth
secret or link, even a revoked one, blocks rotation and the entire affected
restore, including invoices, contracts and readings. `--force` cannot bypass
this check. Ordinary backup and integrity checks can still succeed. Test
recovery with a dry run. Missing fingerprints in the error identify keys
worth retrieving. The list may omit older keys.

#### Upgrade

1. Block traffic, drain jobs and pause deliveries. Take an encrypted native
   database backup and copy the matching media. Verify both before proceeding.
2. Generate an independent key as shown in [Getting started](01-getting-started.md).
   Set the same `CREDENTIAL_ENCRYPTION_KEYS` for migration, backend and worker.
3. Stop the old processes. For the published Compose stack, run
   `docker compose stop app worker beat` with the old configuration.

On the first upgrade to separate PostgreSQL roles, follow the steps to
[adopt the existing database](12-troubleshooting.md#upgrade-an-existing-compose-database)
or [move to new volumes](12-troubleshooting.md#move-a-compose-database-and-its-media-to-fresh-volumes)
through `adopt`. **Pause before starting the app.**

##### Migrate and check credentials in Compose

If you ran `adopt`, stay in the same shell and target directory. Run
`export COMPOSE_PROJECT_NAME="$old"` for an in-place upgrade or
`export COMPOSE_PROJECT_NAME="$new"` after a move.

Use the new release’s Compose file and set `CREDENTIAL_ENCRYPTION_KEYS` in
its `.env`. The `migrate` job runs as the table owner. The next two commands
check that both the app and worker can read the stored credentials.
Stop on any error and correct the problem before retrying.

```bash
docker compose pull &&
docker compose up -d --wait --wait-timeout 120 db valkey &&
docker compose run --rm migrate &&
docker compose run --rm --no-deps app python manage.py rotate_credential_key --check-only &&
docker compose run --rm --no-deps worker python manage.py rotate_credential_key --check-only
```

Start the services only after **both checks pass**.

```bash
docker compose up -d app worker beat
```

##### Helm

For Helm, scale backend, worker and scheduler to zero. Run migration and
the two checks as one-off jobs with the new image and each workload’s
settings. Start the new pods only after both checks pass.

#### Rotation and restore

Review keys annually and rotate on suspected exposure. Replace exposed
credentials separately. Re-encryption preserves existing links.

1. Pause writes and restores. Put the new primary key first, followed by
   the required old keys, separated by commas. Recreate the processes.
2. Run `python manage.py rotate_credential_key` once on the backend.
   Failure rolls back all changes.
3. Set the final key list and recreate both workloads. Run
   `python manage.py rotate_credential_key --check-only` on each before
   resuming. Keep retired keys offline for retained archives.

Restores check the archived credentials and, before replacing a community,
its safety copy. They preserve the original ciphertext. **After restoring with
historical keys, repeat rotation before removing them.** This covers the whole
instance even after a single-community restore. Keep the keys configured
until that maintenance window. Review later revocations before reopening.
Restore a pre-upgrade archive on the original version in isolation, then
upgrade and take a new backup. Match accounts and price sources there for
a community restore.

#### Permanent key loss

Recover from a verified database and media copy. A new key cannot open old
links or repair a logical archive. On an isolated copy or with access paused
and a fresh snapshot, restore all available keys first. Run the read-only
check to locate unreadable rows and the affected invoices or participants.
Configure a new primary and replace affected OAuth secrets in the admin
console. **Only for confirmed loss**, replace `LINK_ID` with one unreadable
link’s UUID and choose the matching command.

```bash
python manage.py retire_unreadable_link invoice LINK_ID --confirm-key-loss
python manage.py retire_unreadable_link onboarding LINK_ID --confirm-key-loss
```

The command refuses readable links, preserves earlier revocations and
audits the permanent retirement. Re-render affected invoices and issue new
links. Repeat the check, create a new backup and test its restore.

#### Rollback

Use the previous version with the pre-upgrade database and media copy.
Logical backups omit pending signup and invitation records. Review later
writes, deliveries, link use and revocations. Securely dispose of the rollback
copy after the retention period. Keep storage encrypted. Old plaintext can
remain in files, logs, replicas and physical backups. PostgreSQL 19’s
[REPACK](https://www.postgresql.org/docs/19/sql-repack.html) replaces the
deprecated `VACUUM FULL`. A rewrite requires exclusive locks and extra disk
space and cannot guarantee erasure.

### Upgrading and rolling back

Before rolling back, check [public link compatibility](01-getting-started.md#6-back-up-and-update).
Regenerating an invoice cannot change an already delivered PDF. If the older
version cannot read the new QR, give the participant a separate replacement
and send fresh email links as needed.

**MFA recovery codes.** Restore a backup made before `accounts.0036_wrap_recovery_codes`
on a separate installation of the release that made it. Follow the
[maintenance procedure](../credential-provenance-upgrade.md) to upgrade that installation.
Do not downgrade the current database to load the archive. A restored snapshot can
make codes used or replaced since the backup valid again. Reconcile those changes
and [retire affected codes](../credential-provenance-upgrade.md#rollback-after-traffic-has-resumed)
before opening access.

For **one community**, first restore a matching instance backup on the isolated
installation or provide the required accounts and price sources there. Check the
community preview for missing links before restoring it. Upgrade the isolated
installation, make a new community backup and preview it on the live version
before restoring. An empty installation can lose optional account links.

New encrypted backups, including safety backups, use **OZBK2**. Each backup
gets its own encryption key derived from your existing backup key. The filename
still ends in `.zip.enc`. openZEV can also verify and restore older **OZBK1**
backups with their original keys. You can keep your key list and stored S3
credentials unchanged.

1. **Before upgrading**, make and verify a backup with the old release. Keep a
   protected copy outside automatic retention and keep its key separately until
   you no longer need to roll back. Releases that only read OZBK1 cannot verify or
   restore OZBK2 files.
2. Upgrade the backend, workers and any separate command-line or disaster
   recovery installation together. Avoid having an old worker check or restore
   backups written by an upgraded one.
3. **After upgrading**, take a fresh backup, [verify it](#verifying-a-backup)
   and practise restoring it. Keep the upgraded release available to restore
   newer backups. Restoring the pre-upgrade copy discards later changes.

## Destinations

Use the pencil to edit a destination, **Test** to check it, or the trash icon to delete it.

A destination is where finished backups are written. Add one with **Add
destination**.

**Local directory** — an absolute path on the server. It must be outside the
media directory (archives contain private data and the media directory is served
to browsers), and it is created if it does not exist. Files are readable by the
server's user only. In a container, mount a volume there or the backups vanish
with the container. The background worker writes the archive and later reads it
back to restore from it, and the web process serves the download, so the directory
must be the **same storage for the worker and the web process** — a shared volume,
not two containers each with their own copy of the path. If a restore fails with
*the backup file is no longer available*, this is the first thing to check.

**S3-compatible storage** — Amazon S3, MinIO, Garage, Wasabi, Backblaze B2 and
similar. Give a bucket, an optional key prefix and region, and, for anything other
than Amazon S3, the endpoint URL.

S3 credentials are taken from the first of these that applies:

1. **The server's environment** — `BACKUP_S3_ACCESS_KEY_ID` and
   `BACKUP_S3_SECRET_ACCESS_KEY`. These override everything, and keep the secret out
   of the database entirely.
2. **Stored on the destination** — the secret is encrypted with
   `BACKUP_ENCRYPTION_KEYS` and is never shown again. A secret can only be stored
   once that key is set.
3. **An instance role** — leave both credential fields empty (for example IAM roles
   for service accounts on Kubernetes).

Use **Test** on a destination to write and delete a small probe object before
relying on it. To move future backups, add a new destination and disable the old
one. Its archives stay readable, and retention and expiry still apply. To change
an S3 endpoint or region, the new connection must reach every stored backup.
Choose an enabled destination for any new safety backup.

## Taking a backup

In Jobs, choose **Back up now**, choose *Whole instance* or *One community*,
pick a destination, and confirm. The backup runs in the background and the
list updates as it progresses. **Details** shows what a finished backup contains, including any invoice
PDFs that were referenced but missing from storage. **Download** is offered for
archives in a local directory; archives in S3 are fetched from the bucket.

**From the command line** — this needs no background worker, so it also works from
cron:

```bash
python manage.py openzev_backup --destination nightly
python manage.py openzev_backup --path /var/backups/openzev
python manage.py openzev_backup --destination nightly --zev "Sonnenhof"
```

The command warns on standard error when the archive will not be encrypted, prints
the location, size and SHA-256 of the result, and exits non-zero on failure.

The backup uses a consistent database snapshot. Reserve enough space for one
archive in the server’s temporary directory or set `BACKUP_WORK_DIR` to use
another directory.

## Verifying a backup

Verify the archive after copying it to the storage you plan to restore from.

**From the app:** press **Check** on a backup. It reads the stored file again — from
the local directory, or by downloading it from S3 — and records the result on the
backup: *Intact* with the date, or *Check failed* with the reason. It checks that the
bytes are the ones written (against the checksum recorded at the time, which catches
a file that decayed on disk or was tampered with even if you cannot decrypt it),
then decrypts it and checks every part, that nothing has been added or removed, and
that every section a backup must contain is there. It changes nothing.

**From the command line**, for a copy of a file:

```bash
python manage.py openzev_backup_verify /var/backups/openzev/openzev-backup-….zip.enc
```

Run it on a copy that has been through the same path you would use in an emergency
(downloaded from the bucket, copied off the server) to catch problems in transit as
well as at rest.

## Scheduling and keeping backups

### The schedule

**Backup → Schedule** turns on automatic backups: every day or every week, at a time
of day in the server's time zone (shown next to the field). Each run backs up the
**whole instance to every enabled destination**; a destination that is still busy with
the previous backup is skipped, not queued up behind it.

Two things have to be true for it to run at all, and the page says both:

- **The scheduler (beat) has to be running** next to the worker. Without it the
  schedule is saved but nothing fires. The backup page and the *System health* tab go
  red if it stops working — see below.
- **Set `BACKUP_ENCRYPTION_KEYS` first.** Without a key, scheduled backups
  cannot run where encryption is required (they fail with a clear error), and
  are written unencrypted where plaintext is still permitted. The page says
  which while a schedule is on, and `python manage.py check --database default`
  reports it as `backups.W001`.

Changes take effect without a restart.

### Retention: how many to keep

Every destination has **Keep the latest**. Set it to `7` and, after each new backup
finishes, the destination keeps the seven newest backups of each kind — the whole
instance, and each community separately — and deletes the files of older ones.
Communities still count separately after permanent deletion.

- **The default is `0`: keep everything.** Nothing is ever deleted unless you turn
  this on.
- Deletion happens *after* a new backup has finished, never before, so a destination
  set to keep one backup is never left with none.
- The newest backup of each kind is never deleted, and neither is one that a restore
  or a check is reading right now.
- A deleted backup **stays in the list** as history ("File removed: beyond
  retention"), but can no longer be restored, downloaded or checked.
- Backups written with `--path` (no saved destination) are yours to manage: openZEV
  does not know that directory's bounds, so it never deletes from it.

To see what a setting *would* delete before trusting it:

```bash
python manage.py openzev_backup_sweep --dry-run
```

The same clean-up runs every hour on its own, and at the start and end of each backup.
Run `openzev_backup_sweep` from cron if you have no scheduler.

**Safety backups** — the backup of a community taken just before restoring it — are
not routine backups, so retention never counts them. They **expire after 30 days**
(`BACKUP_SAFETY_RETENTION_DAYS` set to `0` keeps them). A safety backup
recovers community data. It cannot bring back account credentials, API keys,
price feed tokens or sessions that the restore revoked.

### Deleting a file yourself

**Delete file** on a backup removes its file from the destination (after asking) and
keeps the entry. It refuses while a restore or a check is using the backup. A
destination that still holds backup files cannot be deleted — delete their files
first, or just disable it.

### Is it working? Staleness

The backup page and **Overview → System health** show whether the instance is
actually protected. With a schedule on, backups are **stale** when the last finished
whole-instance backup is older than **twice the schedule's interval** — one missed
run is tolerated, two are a problem — or when none has ever finished. The health card
is also red when the last run failed after the last success, or when a destination is
enabled but nothing has ever succeeded; it is grey ("not set up") when no destination
is enabled at all. With a destination enabled, the card distinguishes blocked
backup creation from backups that are permitted to be unencrypted.

Only whole-instance backups count. A community backup or safety backup
protects just one community.

## Restoring an instance

Restoring a whole instance rebuilds everything a backup holds — accounts, settings,
templates, price series, every community with its readings, invoices **and their
PDF files**, issued contracts, and the audit trail — with every identifier
unchanged. It is meant for two situations: **setting up a new installation from a
backup**, and **replacing an installation with an earlier state of itself**.

It is a command on the server, not a button, on purpose: it replaces every
account, including the administrator who would be pressing the button.

Use fresh [signing keys](01-getting-started.md#signing-key-upgrades-and-rotation)
after an instance restore. Keep the original encryption keys for decryption.
Restoring an earlier session version can make unexpired JWTs valid again if
you keep the old signing key.

### On a fresh installation

1. **Install openZEV and create an empty database.** Use the version that made the
   backup if possible. `openzev_backup_verify` prints that version. The restore
   command checks compatibility. If it requires a separate installation,
   restore there first and then upgrade it.
2. **Set the keys the backup needs** in the new installation's environment:
   - `BACKUP_ENCRYPTION_KEYS` — the key the backup was encrypted with, if it was.
   - `CREDENTIAL_ENCRYPTION_KEYS` — all original keys needed for OAuth and reusable links.
   - `MFA_ENCRYPTION_KEYS` — the original keys for members' authenticator apps.
     If you rotated keys, an older backup may still need an older key.
   - `INTEGRATION_ENCRYPTION_KEYS` — the original keys for connected energy
     sources. Without them, users must re-enter their API keys to resume syncing.
3. **Create the database structure**, and nothing else:

   ```bash
   python manage.py migrate
   ```

   With production Compose, configure [database secrets](01-getting-started.md#postgresql-secrets)
   and use `docker compose up -d valkey migrate` instead. Check `docker compose ps -a`
   for successful exits of `bootstrap` and `migrate`. Keep the web, worker
   and Beat services stopped. Use the runtime role for the backup, verify and
   restore commands. It can reconcile restored integer keys.

   Do not create users or communities. A superuser created for setup is fine; it
   is replaced by the backup's accounts.
4. **Get the archive onto the server** — copy the file, or read it straight from
   S3-compatible storage (step 6).

   With the Helm chart, copy it into the backend pod, the only one with the
   authenticator keys. Run a single backend pod until the restore is done.
   Restarting it deletes the copy. For release and namespace `openzev`:

   ```bash
   kubectl -n openzev exec -i deploy/openzev-backend -- \
       sh -c 'cat > /tmp/backup.zip.enc' < openzev-backup-….zip.enc
   ```
5. **Check it first.** A dry run does everything except write:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc --dry-run
   ```

   For example, mount a private, read-only archive directory accessible to
   UID 10001 for this command. Use `backend` in place of `app` in the split
   source build. Repeat without `--dry-run` in step 6.

   ```bash
   docker compose run --rm --no-deps -v "$PWD/recovery:/recovery:ro" app \
       python manage.py openzev_restore --mode instance --from /recovery/backup.zip.enc --dry-run
   ```

   It verifies the archive, checks it fits this installation, reads every record,
   and lists what would be restored. If anything is wrong it stops here and says
   what. On Kubernetes, run it in the backend pod:

   ```bash
   kubectl -n openzev exec -it deploy/openzev-backend -- python manage.py openzev_restore \
       --mode instance --from /tmp/backup.zip.enc --dry-run
   ```

   A warning tells you how many authenticator secrets cannot be read. It does not
   stop the restore. To make them readable, add the original keys to
   `MFA_ENCRYPTION_KEYS` and restart the backend, before or after restoring. If the
   keys are lost, those users need a recovery code or an administrator's reset.
6. **Restore.** Stop the web and worker processes first, then run the same
   command without `--dry-run`:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from /var/backups/openzev/openzev-backup-….zip.enc
   ```

   On Kubernetes, keep the backend pod running for the command. Block outside
   traffic and scale `openzev-beat` to zero. When running jobs have finished, scale
   `openzev-worker` to zero.

   From S3-compatible storage, give the object's address; credentials come from
   `BACKUP_S3_ACCESS_KEY_ID` / `BACKUP_S3_SECRET_ACCESS_KEY`, or from the server's
   role:

   ```bash
   python manage.py openzev_restore --mode instance \
       --from s3://my-bucket/openzev/openzev-backup-….zip.enc \
       --region eu-central-1 [--endpoint-url https://s3.example.com]
   ```
7. If the archive needs old keys, [rotate across the instance](#rotation-and-restore)
   before removing them. Review later revocations.
8. **Use fresh `SECRET_KEY` and `JWT_SIGNING_KEY` values.** Preserve all encryption
   keys. Recreate the application containers or pods and restore the replica
   counts. Sign in with a restored account. Before reopening traffic, check
   for API keys revoked since the backup and [revoke them again](16-api-keys.md#revoking-a-key).

The restore happens in a single step: if anything fails, nothing is changed, and
the invoice PDFs it had already written are removed again. When it finishes it
prints how many records of each kind it restored, and adds an entry to the audit
log recording that the instance was restored.

### What to expect

- **Everything is as it was when the backup was taken** — including the audit
  trail, so a restored instance carries its whole history. Anything created after
  that moment is not in the backup.
- **Invoice PDFs come back under the same names.** A PDF that was already missing
  when the backup was made cannot be restored; the command tells you how many, and
  regenerating the invoice recreates it.
- **New records after a restore work normally.** The restore moves the database's
  counters past the restored records so the next new user or rate does not clash
  with an old one.
- **[Price feed tokens](23-price-feed.md) are excluded.** Issue new tokens after restoring an installation.
- **A whole-instance restore clears the SDAT inbox and its routes.** Reconcile
  deliveries with the operator before setting up routes again.
- **Destinations and schedules are not restored.** Backup destinations are
  instance configuration (they may hold credentials that belong to the old
  environment); add them again under **Backup**.

### Replacing an installation that already has data

By default the command refuses to touch an installation that has communities or
accounts — a whole-instance restore replaces **everything**, and doing it to the
wrong server would be a very bad day. To do it on purpose, add `--force`. Use
`--dry-run --force` first: it reports how many existing records would be deleted.

Take a backup of the current state first if there is any chance you want it.

### When the command refuses

| Message says | What it means | What to do |
|---|---|---|
| *not a backup* | It is a community transfer archive, not a backup | Import it from the community's settings instead |
| *single community* | It is a backup of one community | Whole-instance restore needs an instance backup; restore that community from **Backup → Restore a community** instead |
| *newer version of openZEV* | The backup was taken by a newer release than this one | Upgrade openZEV, then restore |
| *has not applied migrations* | The database structure is older than the backup's | Run `python manage.py migrate` or the Compose `migrate` job |
| *lacks migrations required by stored credential protection* | The backup lacks a required credential migration or prerequisite | Restore it on the original release in isolation, then upgrade and take a new backup |
| *Cannot read stored provider or link credentials* | A credential is damaged or a key is missing | Check the original `CREDENTIAL_ENCRYPTION_KEYS` and [test recovery](#protecting-oauth-and-reusable-links) |
| *predates migrations required by SDAT reception* | Matching this backup would drop the SDAT inbox and routes | Restore in a separate installation of the openZEV version that made the backup, then upgrade that installation. |
| *predates migrations required by browser sessions* | Matching this backup would remove required login tables | Restore in a separate installation of the version that made the backup, then upgrade it. |
| *schema is newer than the backup* | The database structure is newer than the backup's | Prefer an isolated installation of the matching release. For Compose see below. |
| *predates the MFA recovery code upgrade* or *remove MFA recovery code storage* | The archive and database cannot safely use the same recovery code schema | [Restore with the original release](#upgrading-and-rolling-back), then upgrade during maintenance. |
| *already has data* | The installation is not empty | Restore into a fresh one, or add `--force` deliberately |
| *encrypted under a key this instance does not have* | `BACKUP_ENCRYPTION_KEYS` lacks the key | Add the key (its fingerprint is in the message) |
| *failed verification* | The file is damaged or incomplete | Use another copy; the problems are listed |

For an older schema, restore on isolated volumes with the release and Compose
file that made the backup. [Replace any fixed password](12-troubleshooting.md#upgrade-an-existing-compose-database)
in pre-split releases, then upgrade after restoring. Do not roll back tables
in place with `manage.py migrate APP NAME`. A reverse migration can lose data
or recreate tables without runtime grants. Never give the application ownership.

### Practise it

Practise restoring a recent backup on a disposable installation. Record how
long it takes, which keys you need and where to find them if the original
server is unavailable.

## Restoring one community

Restore one community after an import error, bulk edit or deletion.
The restore preserves audit history and leaves other communities’ records
in place. Check [how accounts are handled](#how-accounts-are-handled) before
restoring a community with an issuer or representative.

If the backup predates `invoices.0040`, use a separate installation of the
original version. Rolling back a shared database could disable other
communities’ printed links. Check the preview for missing or ambiguous
account matches and add missing price sources with their original IDs.
Resolve all matches before restoring the community, then upgrade and back
it up again. Check the matches on the destination too, so participants
keep access to **My documents**.

A community restore empties the community’s SDAT inbox and revokes its SDAT
mandates. Other communities keep theirs. Ask the operator to renew the mandates and
to request again any delivery that is missing from the restored readings.

It works from **Platform → Settings → Backup → Restore a
community**, and from the command line (below). You need a finished backup that
holds the community: an instance backup holds all of them, a single-community
backup one.

### Step by step

1. Choose the **backup** and the **community** in it, and press **Preview
   restore**. Nothing is changed. The preview is computed against the live data
   and shows, for each kind of data, how many records the backup has and how many
   there are now. The audit trail is listed as *never restored, only added to*.
2. **Read the problems.** They come in two kinds:
   - *needs your confirmation* — issued records the restore would lose: a **sent or
     paid invoice** it would delete or whose status it would change, or an
     **issued contract** or **delivered document** it would delete. Confirm only
     if you accept these losses.
   - *cannot be overridden* — going ahead would damage something else: a **meter
     id** in the backup that now belongs to another community, a **bank payment**
     that would be used twice on a shared account, a price source the
     backup refers to that no longer exists, or an **export or another restore**
     running for that community. Resolve these first, then preview again.
3. **Choose where the safety backup goes.** Before anything is changed, the
   community *as it is now* is backed up there. If that backup fails, nothing is
   restored. If backup creation is blocked by the encryption settings, the
   restore button stays disabled until the server configuration is fixed. A
   preview and recreation of a deleted community need no safety backup.
   The safety backup can recover community data, but account security
   changes described below persist.
4. **Type the community's name** and press **Restore now**. The whole restore is
   applied in one step. If anything fails, the community is exactly as it was.
5. If the archive needs old keys, [rotate across the instance](#rotation-and-restore)
   before removing them. Review later revocations.

### How accounts are handled

openZEV matches each person to an existing account by email, then by username
if no email matches. Check every missing or ambiguous match in the preview.
Optional links stay empty. If a required account is missing, such as the
creator of an analytics token, the restore can fail even after a successful
preview. Restoring one community never creates or deletes accounts.

Existing access grants and pending team offers stay in place. If the preview
lists an organisation linked to a team, unlink it under **Setup → Settings →
People & access** before restoring. Appoint a replacement manager first if
needed. Review roles and relink organisations after restoring. A full instance
restore includes teams, memberships, offers and organisation links.

A recreated community starts without explicit grants. A restored **issuer** or **representative**
role can give a linked account management access. Review the result under
**Setup → Settings → People & access**.

An account gaining management access needs an independent sign-in method or
a pending invitation. If the preview flags a missing login, resolve it first.
When openZEV first protects a managing account, it keeps independent sign-in
methods but removes credentials set up through participant links, including
passwords and two-factor devices. It ends sessions and revokes API keys,
[price feed tokens](23-price-feed.md) and participant sign-in links across
the account’s communities.

### What else to know

- **Review restored links and tokens.** The backup includes the revocation
  state of analytics tokens, onboarding links and invoice access links.
  A community restore revokes analytics tokens created after two-factor
  sign-in, so it cannot undo their revocation by an MFA reset. Replace these
  tokens in connected dashboards. Review all other restored credentials,
  especially after a full instance restore, and revoke any reactivated by it.
- **A deleted community is recreated** with everything the backup holds. Its old
  audit events stay in the trail as they are.
- **Invoice PDFs** are restored under their original names. Files for invoices
  that no longer exist are left in storage.
- **Do not run it while invoices are being generated in bulk** for that
  community: there is no job to detect that, so this is on you. A running annual
  export is detected and blocks the restore.
- The restore is recorded in **History** on the same page and in the audit trail
  (`restore.created`, `restore.started`, `zev.restored`, or `restore.failed`).
  A preview is recorded as `restore.previewed`.

### From the command line

```bash
# What would it do? (exits non-zero if it would be refused)
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --dry-run

# Do it, with the safety backup written to a directory you name
python manage.py openzev_restore --mode zev --from /var/backups/openzev/openzev-backup-….zip.enc \
    --zev "Sonnenhof" --path /var/backups/openzev/safety
```

`--zev` takes the community's name or id; a **deleted** community is named by id
(`openzev_backup_verify` lists the ids in a backup). Use `--destination NAME` for a
saved destination instead of `--path`. `--force` goes ahead past the
*needs your confirmation* problems. `--from` can also be an `s3://` address, as for
[restoring an instance](#restoring-an-instance).

### When it refuses

| Message says | What it means | What to do |
|---|---|---|
| *does not contain that community* | The backup was taken of other communities | Pick another backup |
| *predates invoice link cleanup* | Repeating cleanup could disable other communities’ printed links | [Upgrade the backup separately](#restoring-one-community) and verify account matches before re-exporting. |
| *would delete or roll back N issued record(s)* | Sent or paid invoices, issued contracts or delivered documents would be lost | Read them in the plan; go ahead only if you mean it |
| *cannot be overridden* | See step 2 above | Resolve it and preview again |
| *safety backup failed* | The safety backup could not be written | Fix the destination (**Test** it under Destinations); nothing was restored |
| *Backups require encryption* / *BACKUP_ENCRYPTION_KEYS entry is shorter* | The safety backup cannot be created with the current key settings | Configure a valid `BACKUP_ENCRYPTION_KEYS` value and restart the backend and workers; nothing was restored |
| *newer version* / *migrations* | The backup was made by a different version | As for [restoring an instance](#when-the-command-refuses) |

## What a backup does not do

- **Changes after the snapshot are lost** for records the restore replaces.
  More frequent backups reduce this gap. For finer recovery, add database point-in-time
  recovery with WAL archiving, for example with pgBackRest or wal-g.
- **Prove a restore will work.** An *Intact* result verifies the archive.
  [Practise restoring it](#practise-it) before relying on it.
- **Restore the backup schedule.** After a whole-instance restore, add the
  destinations and enable scheduling and retention again.

## Settings reference

| Setting | Purpose |
|---|---|
| `BACKUP_ENCRYPTION_KEYS` | Comma-separated keys, at least 32 characters each. First encrypts, all decrypt. Required for new backups in production by default (see above); without a key, creation is refused unless explicitly opted out. |
| `CREDENTIAL_ENCRYPTION_KEYS` | Keys for OAuth and reusable links, newest first. Keep historical keys for retained archives. |
| `BACKUP_REQUIRE_ENCRYPTION` | Refuse to create new backups when no usable key is configured. Default `True` in production (`DEBUG=False`), `False` in development; an explicit value wins in either environment. |
| `BACKUP_S3_ACCESS_KEY_ID`, `BACKUP_S3_SECRET_ACCESS_KEY` | S3 credentials from the environment; override any stored on a destination. |
| `BACKUP_WORK_DIR` | Where archives are assembled before being stored. Needs room for one full archive. |
| `BACKUP_RUNNER_TIMEOUT_S` | Time budget for one backup run. Default 10800 (3 hours). A job still `running` well past this is failed by the sweep. |
| `BACKUP_SAFETY_RETENTION_DAYS` | How long a safety backup (taken before restoring a community) is kept. Default 30; `0` keeps them until deleted. |
