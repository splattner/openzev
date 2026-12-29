# Feature Spec: Integrated Backup and Restore

- Spec ID: SPEC-2026-09-backup-and-restore
- Status: Implemented (phases 1–4)
- Scope: Major
- Type: Feature
- Owners: splattner
- Created: 2026-09-21
- Target Release: —
- Related Issues: #767
- Related ADRs: [0023](../adr/0023-backup-archives-preserve-keys.md), [0024](../adr/0024-backup-encryption-key.md), [0038](../adr/0038-invoice-generation-lock-order.md); builds on [0017](../adr/0017-async-export-jobs.md), [0010](../adr/0010-centralized-audit-event-stream.md), [0021](../adr/0021-mfa-secret-encryption-key.md)
- Impacted Areas: backend | frontend | async jobs | docs | infra

---

## Implementation status

| Phase | Status | Notes |
|---|---|---|
| 1 — back up | **Implemented** | Archive writer, encryption, checksums, destinations, `BackupJob`, `openzev_backup`, `openzev_backup_verify`, admin API and `backup` tab. Sections 4.1, 4.2, 5, 6.1–6.3, 7 and 9 describe what shipped. |
| 2 — restore the instance | **Implemented** | `restore.py`, `openzev_restore --mode instance`, `storage.fetch_archive`. §6.5 describes what shipped; deviations 10–15 below. CLI only, as designed. |
| 3 — restore one ZEV | **Implemented** | `RestoreJob`, `restore_zev.py`, `execute_restore_job`, `/api/v1/backups/restores/`, `openzev_restore --mode zev`, the *Restore a community* section. §4.3, §5 and §6.6 describe what shipped; deviations 16–23 below. |
| 4 — operate | **Implemented** | `schedule.py`, `retention.py`, `health.py`, `scheduled_backup` / `sweep_backup_artifacts` / `run_verify_job`, `openzev_backup_sweep`, `backups.W001`, the schedule, verify, delete-file and retention UI, and the health-panel card. §4.1, §4.2, §5, §6.4 and §7.7 describe what shipped; deviations 24–32 below. |

Sections describing later phases are the design to build against. **Where phase 1
differs from the design first written here, this document has been corrected to
match the code**; the differences and their reasons are listed in
[Deviations from the first design](#deviations-from-the-first-design).

### SDAT reception exclusion

The [private SDAT inbox](2026-12-sdat-reception.md) excludes `SdatRoute`, `SdatMandate`,
`SdatReceiptProof`, `SdatIntake`, `SdatChunk` and `SdatDelivery` from all application archives.
Whole-instance restore clears existing intake and route records. A live community restore
deletes this community's web receipts, deliveries and receipt proofs and revokes its
mandates in the replacement transaction. It leaves routes and other communities'
deliveries alone. A document received for this community alone can then be accepted again.
Reconcile previously accepted messages before provisioning new mandates. A stored reading or ordinary import log follows the
usual backup policy.

Both modes require the database to have applied `metering` migration
`0014_sdat_reception`. It creates only excluded tables, so it may be absent from the archive.
The archive must include its prerequisites in every backed-up app. The restore
checks the migration graph, including `metering.0013_production_forecast` and
its dependency on `zev.0048_production_forecast`. Rolling back either would also
drop the inbox. For such archives the command directs the operator to restore
in a separate installation of the original release and then upgrade it.

Both modes also require `metering.0015_csv_units`,
`metering.0016_importlog_timestamp_position` and `metering.0017_grid_boundary`
in the database. The first adds `ImportLog.csv_decision`, which defaults to an
empty object for older archives as it did for existing rows, and a receipt table
that is never archived. The second adds `ImportLog.timestamp_position`, which
defaults to an empty string for older archives. The grid migration
only adds tables, so older archives restore with no grid rows in the target
scope. Rolling back this migration would drop other communities' grid history
and leave the restore without tables it must clear and verify.

Both modes also require `accounts.0040_browser_session` on the destination.
It affects only excluded login state. It may be absent from the archive if its
prerequisites are present. Restoring users deletes any existing browser sessions
via cascade, so never recommend rolling back the table or its prerequisites.
Use a separate matching installation for an older archive.

### Invoice email log compatibility

Both restore modes accept otherwise compatible backups predating
`invoices.0042_email_delivery` on a database with that migration. Its wider
subject column and additional error codes accept all earlier rows. A backup
containing 0042 requires that migration. The credential migration requirements
still apply, including `invoices.0041_encrypt_invoice_links`.

Other schema mismatches still receive the usual migration instructions.

### Deviations from the first design

Made while implementing phases 1 to 4; each is reflected in the sections below.

1. **Sections are JSON Lines written by Django's serializer, not hand-written field
   lists, and readings are JSON Lines too, not per-meter CSV.** Every concrete
   column is serialized (`{"model", "pk", "fields"}`), so a new field is backed up the
   moment it exists and cannot be forgotten, and restore is Django's own
   `deserialize` — including `Decimal`, UUID, timestamp and binary columns. The
   guard that mattered moved up a level: a model can still be forgotten, so a
   coverage test fails when an installed model is neither in a section nor in
   `EXCLUDED_MODELS` with a reason (and another when a `FileField` is not copied).
   This replaces `BackupSchemaParityTests` and `FIELDS_EXCLUDED_FROM_BACKUP`.
2. **`ExportJob` is not backed up** (the first design said its rows travel). Its
   artifact is deleted after 24 h, so a restored row would point at nothing.
3. **`django_celery_beat` schedules are not backed up, and the backup schedule is
   deliberately one of them.** Settings-defined schedules are recreated by beat
   itself. The admin-editable backup schedule (phase 4) is instance configuration like
   `BackupDestination`: it describes this installation's environment, so after a
   whole-instance restore the destinations are added and the schedule switched on
   again (the user guide says so).
4. **Retention (`retention_count`), expiry (`file_expires_at`, `expired`), the
   sweep, and the `409` when deleting a used destination are phase 4** *(shipped
   there; see deviations 24–32)*. Nothing in
   phase 1 deletes an archive, so there is nothing to retain or expire, and
   deleting a destination never touches archives already written.
5. **Destination changes are audited as `GOVERNANCE`**, not `SYSTEM`, matching
   OAuth provider changes: repointing a destination decides where the instance's
   data goes. Backup runs remain `SYSTEM`.
6. **Every archive carries `zevs/<id>/account_refs.json`.** A ZEV-scoped archive —
   which is what a pre-restore safety backup is — otherwise has no way to say who
   a referenced user id was, and per-ZEV restore relinks accounts by natural key.
7. **Rows with a null ZEV are written to `instance/unscoped_*.jsonl`.**
   `ContractIssue`, `AuditEvent` and `ImportLog` survive their ZEV's deletion on
   purpose; without these sections an instance backup would drop them.
8. **`GET /status/` ships in phase 1**, in the shape of §5, because the admin UI
   needs to know whether a key is configured before anyone has run a backup.
9. **The manifest's `members` carry `records` and per-model counts** for JSON Lines
   members, so verification can check counts without the manifest having to be
   cross-referenced.
10. **Instance restore requires the database schema to equal the archive's, and does
    not migrate for you.** The first design said the restore would `migrate` to the
    archive's state. Rows are loaded through the *current* models, so a code-newer
    schema would silently drop or default columns the archive does not have. The
    restore instead compares the applied migrations of the apps that own backed-up
    tables (`accounts`, `audit`, `invoices`, `metering`, `tariffs`, `zev`) with the
    manifest, allowing the [SDAT and grid additions](#sdat-reception-exclusion) and
     [invoice email log extensions](#invoice-email-log-compatibility).
    It reports any other mismatch and gives recovery instructions. Other apps (a library
    upgrading its own tables) do not block a restore. Restoring across a schema
    change is therefore "restore into the old schema, then `migrate`".
11. **`RestoreJob` is phase 3.** Instance restore is a CLI action with no row; it
    reports on stdout and records one audit event. The model exists for the API-driven
    per-ZEV restore.
12. **Verification also requires every section a backup of that scope must carry**
    (`archive.expected_sections`). Per-member checksums prove an archive is what its
    manifest says; they cannot notice a manifest that omits `instance/accounts.jsonl`
    together with the member. A new registry section must therefore bump
    `FORMAT_VERSION` or be read as optional.
13. **`--from` accepts `s3://bucket/key`** with `--endpoint-url` and `--region`,
    authenticated from `BACKUP_S3_*` or the environment's own credentials. A fresh
    installation has no saved destinations to name (they are not backed up).
14. **`--dry-run` refuses exactly when the real run would**, including on a non-empty
    instance; `--dry-run --force` reports what would be replaced. It reads and
    deserializes every record, so a schema mismatch is found before any write.
15. **Datetimes are serialized with full microsecond precision**
    (`archive._ExactJSONEncoder`). Django's own JSON encoder trims to milliseconds,
    which a round-trip test against the stored rows caught: a restored row must equal
    the stored one. Found by the phase 2 tests, fixed in the phase 1 writer.
16. **`RestoreJob` has no `mode` and gains `safety_destination`.** Every row is a
    per-ZEV restore (whole-instance restore leaves an audit event, not a row —
    deviation 11), so a discriminator would only ever hold one value. Only a real restore of an existing
    community defaults to the source destination and requires an enabled target.
17. **The plan reports `{backup, current}` counts per section, not
    create/replace/delete.** Meter readings run to millions of rows; holding their
    keys in memory to classify each one buys nothing over "the backup has 63,264,
    there are 0 now". What the operator needs to *decide* — which issued records
    would be lost — is reported exactly, as conflicts.
18. **The audit trail is not restored at all in per-ZEV mode**, rather than "restored
    but never deleted". It is append-only, already holds everything the backup's
    copy does, and inserting archive events into a live trail would collide with
    them (or, for a deleted community, with the orphaned copies that survive with
    a null community). The plan shows the section as *kept*.
18a. **Per-ZEV restore keeps current access grants.** A recreated community
    starts without explicit grants. Restored issuer and representative roles
    can still give linked accounts management access. An instance restore
    loads grants from the backup.
18b. **Teams and memberships** are instance data in the accounts section
    after users. `TeamAccessOffer` precedes grants in `access_grants`. Scoped
    restore keeps both. Any live organisation link is a non-overridable
    `team_link` conflict in preview and under lock. Unlink first using the
    normal last-manager checks. Restored parties always clear `team`.
19. **The community's own row is updated in place, never deleted and recreated.**
    Deleting it runs `SET NULL` on every audit event that names it and on every
    account whose `preferred_zev` it is — rewriting exactly what §6.6 promises not
    to touch. A community that does not exist is inserted.
20. **Orphaned issued contracts are replaced by the backup's copy.** When a community
    is deleted its `ContractIssue` rows survive with a null community; recreating it
    would collide with them on primary key, so those the backup also holds are
    deleted and reloaded, which relinks them. Nothing the backup lacks is touched.
21. **Only the losses listed in §6.6 can be forced.** These include deleting
    or changing the status of sent or paid invoices and deleting issued contracts
    or delivered documents. A missing former manager can leave a party unlinked.
    A relinked managing account without the required sign-in setup blocks restore.
    Bulk invoice generation has no job row to check, so the guide warns operators.
22. **Conflicts are evaluated twice**: for the plan, and again inside the transaction
    under `select_for_update()` on the community row, after the safety backup. The
    safety backup can take minutes, and the world can change in them. SQLite ignores
    row locks, so the test asserts that the lock is taken on the community row (and
    not for a dry run).
23. **API additions.** `GET /restores/` (a list, filterable by `zev_id`), an optional
    `safety_destination_id`, `409` when the community already has a queued or running
    restore, and a refused restore is a `failed` job that carries its `plan_json`, so
    the UI can show *why*. A failed verification stores its failures in `plan_json`
    the same way. Storage rollback is also stronger than designed: a file the restore
    overwrites is copied aside and put back on failure (`MediaUndo`), for instance
    restore too.
24. **The schedule is created when it is first saved, not by a migration.** It is
    beat's own `PeriodicTask` (`openzev-scheduled-backup`) with a `CrontabSchedule`, as
    designed, but a fresh installation has nothing to create, and a disabled task gives
    beat nothing to run. Reading it before then returns the defaults, switched off.
    It is exposed as *daily or weekly, at a time of day* (in `settings.TIME_ZONE`)
    through `GET`/`PUT /api/v1/backups/schedule/`, audited `backup_schedule.update`
    (`GOVERNANCE`, with a diff), and saved through `save()` so beat notices without a
    restart. Beat's database scheduler loads a crontab task only shortly before it is
    due, so it is absent from the scheduler's list most of the day — not a fault.
25. **Verification is asynchronous.** `POST /jobs/{id}/verify/` returns `202` and the
    result lands on the job (`verified_at`, `verification_ok`, `verification_message`,
    with `verify_started_at` as the claim and `verifying` in the serializer), rather
    than the request streaming a multi-gigabyte archive to answer `200`/`400`. It first
    compares the stored bytes with the SHA-256 recorded when they were written — which
    catches rot even where the archive cannot be decrypted — then runs
    `verify_archive`. A second request while one runs is `409`.
26. **Retention is opt-in and shaped to fail towards keeping a file.**
    `retention_count` defaults to `0` (keep everything). It counts the newest N
    *finished, undeleted* backups per destination **per kind** (whole instance, or each
    community) and never counts safety backups. It runs *after* a backup completes,
    never before — otherwise a destination set to keep one backup is empty while its
    replacement is being written — and never deletes a backup a queued or running
    restore, or a verification, is reading. Only a safety backup expires by date
    (`BACKUP_SAFETY_RETENTION_DAYS`, default 30, sets `file_expires_at` when it
    completes), and only when written to a saved destination: one written with
    `--path` has no destination bounding where a delete may reach, so it is left for
    its operator. A destination that cannot be reached is logged and counted; the
    others are still swept.
27. **A deleted file is `artifact_deleted_at` + `artifact_deleted_reason`
    (`retention`, `expired`, `manual`), not an `expired` property**, plus
    `artifact_available` (a finished backup whose file is not deleted). `DELETE
    /jobs/{id}/artifact/` was added so an administrator can remove a file — without it
    the `409` on deleting a destination that still holds files would be a dead end.
    Download, verify, delete and restore-from all refuse a deleted file.
    `storage.delete_from_destination` follows a location only inside the destination
    it names, exactly as `fetch_from_destination` does.
28. **"Last backup" means the last finished whole-instance backup that was not a safety
    backup** (`health.routine_backups`). A community-only backup does not protect the
    instance and a safety backup is the way back from a restore; letting either
    freshen it would be the failure this exists to prevent. This narrows phase 1's
    `last_successful` and `age_hours`, which counted any finished job. `GET /status/`
    gains `stale`, `schedule_enabled` and `schedule_interval_hours`.
29. **The health probe reports `unknown` for "no destination enabled"** (not set up is
    a state, not a fault), **`degraded`** for a stale schedule, a failure after the last
    success, or nothing ever having succeeded, and `ok` otherwise. Its payload names no
    destination and no path.
30. **`backups.W001` is a database-tagged system check** (it runs under `manage.py
    check --database default`, since an ordinary check must not need a database),
    distinguishing an enabled schedule with missing required keys (cannot run),
    missing optional keys (writes unencrypted), and rejected keys (cannot be used).
    It reuses key validation and safe messages, and stays silent with a valid key,
    a disabled schedule, without `--database`, or on an unmigrated database.
31. **`manage.py openzev_backup_sweep [--dry-run]`** applies retention, expiry and
    stalled-job recovery from cron where there is no beat, and previews what a
    retention setting would delete. The sweep runs hourly on beat, `expired` +
    `stalled` at the start of each backup, and `retention` at its end. A job left
    `queued` for four hours, or `running` past `BACKUP_RUNNER_TIMEOUT_S` plus 15
    minutes, is failed with a safe message; the same goes for restores and for a
    verification claim nobody released.
32. **The open question of ADR 0024 is closed**: a *remote* destination no longer
    runs without an encryption key by default either. `BACKUP_REQUIRE_ENCRYPTION`
    (default `not DEBUG`) governs creation for whole-instance and per-community
    backups, local and S3 destinations, API and CLI requests, scheduled jobs,
    direct runner calls and pre-restore safety backups. Encryption is required by
    default in production and loud where plaintext is still permitted (the schedule
    warning, `backups.W001`, the health card's unencrypted note, the gold-text note and
    the per-job badge); an explicit `BACKUP_REQUIRE_ENCRYPTION=False` remains as
    the one documented opt-out.

## 1. Problem and outcome

The platform has no backup or restore capability. The only documented procedure
is a two-line snippet in
[`docs/user-guide/12-troubleshooting.md`](../user-guide/12-troubleshooting.md):

```bash
docker compose exec db pg_dump -U openzev openzev > backup_$(date +%Y%m%d).sql
```

That snippet loses data. Every generated invoice PDF lives in
`Invoice.pdf_file` (`upload_to="invoices/pdf/"`) on the filesystem — the
`backend_media` volume in compose, the media PVC in Helm. A restore from that
dump produces an instance where every invoice row claims a document that is not
there. There is also no schedule, no off-site destination, no integrity check,
no restore tooling, and no way to answer *"when did this instance last back up?"*.

Two outcomes are wanted:

1. **Whole-instance recovery.** A fresh installation is pointed at a backup and
   comes up as the instance that was backed up: accounts, settings, templates,
   dynamic price series, invoice PDFs, issued contracts, audit trail.
2. **Per-ZEV rollback.** Restore one community while keeping its current access
   grants and audit trail. Relinking a managing account can retire participant
   credentials across that account’s communities (§6.6).

[ADR 0023](../adr/0023-backup-archives-preserve-keys.md) records why this is a
new key-preserving archive rather than the existing transfer archive or a
`pg_dump`; [ADR 0024](../adr/0024-backup-encryption-key.md) records the
encryption key decision.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Backend — new `backups` app | `BackupDestination`, `BackupJob`, `RestoreJob` models; archive writer and reader; instance and per-ZEV restore runners; chunked AES-256-GCM envelope; Celery tasks; retention sweep; audit events |
| Backend — destinations | Local filesystem and S3-compatible (`endpoint_url`, so MinIO/Garage/Wasabi/B2 work), via `boto3` |
| Backend — CLI | `manage.py openzev_backup`, `manage.py openzev_restore`, `manage.py openzev_backup_verify` |
| Backend — scheduling | `django_celery_beat` periodic task, admin-configurable |
| API | `/api/v1/backups/…` — destinations CRUD, jobs, verify, download, per-ZEV restore, status summary |
| Frontend | `backup` tab on the System Settings hub: destinations, schedule, job list, per-ZEV restore dialog; `AdminSystemHealthPanel` staleness card |
| Docs | New user-guide chapter; `12-troubleshooting.md` snippet replaced; `ROADMAP.md` line updated |

### Out of scope

- **Point-in-time recovery.** A restore returns state as of the backup instant;
  recovery granularity equals the backup interval. PostgreSQL WAL archiving
  (pgBackRest, wal-g) is the complement and is named as such in the user guide.
- **Whole-instance restore through the API or UI** — CLI only
  ([ADR 0023](../adr/0023-backup-archives-preserve-keys.md), *Why instance
  restore is CLI-only*).
- **Cross-version restore onto older code.** A backup restores onto its own
  migration state or a newer one, never an older one.
- **Moving `MEDIA_ROOT` to object storage.** Orthogonal; this spec copies media
  into the archive and does not change how the app stores files.
- **Backing up the Celery broker, Valkey cache, or in-flight tasks.**
- **Per-participant or per-invoice restore granularity.** The unit is the ZEV.

### Phasing

| Phase | Delivers |
|---|---|
| 1 | Archive writer, destinations, `BackupJob`, `manage.py openzev_backup`, encryption, checksums, admin UI for destinations + job list |
| 2 | `manage.py openzev_restore --mode instance`, preflight, media restore, sequence reconciliation, fresh-install bootstrap docs |
| 3 | Per-ZEV restore: preflight plan, safety backup, locking, API + UI |
| 4 | Scheduling, retention/rotation, health staleness, verify action |

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Everything: destinations CRUD, run/list/verify/download backups, per-ZEV restore |
| `zev_owner` | Nothing. A backup spans the instance; an owner restoring "their" ZEV would act on rows from a snapshot containing every other community |
| `participant` | Nothing |
| `guest` | Nothing |
| Operator at the shell | Whole-instance restore, via management command; authenticated by host access, not by a session |

Backend: every view uses `permission_classes = [IsAuthenticated, IsAdmin]`
(`accounts.permissions.IsAdmin`). There is **no** `ZevScopedQuerySetMixin` usage
— these are not ZEV-scoped resources, and the per-ZEV restore endpoint takes the
ZEV as a parameter after an explicit admin check rather than through scoping.

Frontend: the `backup` tab lives inside `AdminSystemSettingsPage`, already behind
`<ProtectedRoute allowedRoles={['admin']}>`.

Audit: every operation records an event with
`action_category = AuditActionCategory.SYSTEM`, `source = AuditEventSource.API`
for HTTP-triggered work and `AuditEventSource.MANAGEMENT_COMMAND` for CLI work.

## 4. Data model

New app `backups`, added to `INSTALLED_APPS` after `exports`.

### 4.1 `BackupDestination`

**Model:** `backups.models.BackupDestination`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | primary key |
| `name` | `CharField(100)` | — | `unique=True`; shown in the UI and accepted by `--destination` |
| `kind` | `CharField(10)` | `local` | choices `BackupDestinationKind`: `local`, `s3` |
| `enabled` | `BooleanField` | `True` | a disabled destination remains readable. Scheduled, manual and pre-restore backups cannot start writing there |
| `path` | `CharField(500)` | `""` | `local` only; absolute |
| `bucket` | `CharField(255)` | `""` | `s3` only |
| `prefix` | `CharField(255)` | `""` | `s3`; key prefix, no leading slash |
| `region` | `CharField(64)` | `""` | `s3` |
| `endpoint_url` | `URLField(500)` | `""` | `s3`; empty = AWS. Set for MinIO/Garage/Wasabi/B2 |
| `access_key_id` | `CharField(128)` | `""` | `s3`; not a secret, stored in clear |
| `secret_access_key_encrypted` | `BinaryField` | `b""` | `s3`; Fernet ciphertext under `BACKUP_ENCRYPTION_KEYS`. Never serialized |
| `server_side_encryption` | `CharField(20)` | `AES256` | `s3`; `""` disables, `aws:kms` supported |
| `retention_count` | `PositiveIntegerField` | `0` | how many finished backups of each kind to keep here; `0` keeps everything (§6.4). Serializer: 0–10000 |
| `created_at` / `updated_at` | `DateTimeField` | auto | |

**Properties and methods**

- `credential_mode` → `"environment" | "stored" | "instance_role"`.
  `environment` when `settings.BACKUP_S3_ACCESS_KEY_ID` and
  `BACKUP_S3_SECRET_ACCESS_KEY` are both set — those win over anything stored, so
  a hardened deployment keeps credentials out of the database entirely.
  `stored` when the row carries an encrypted secret. `instance_role` when
  neither, deferring to boto3's default chain (IRSA, instance profile).
- `secret_access_key` (property) — decrypts on access, never cached on the
  instance; mirrors `TotpDevice.secret`.
- `set_secret_access_key(value)` — encrypts; raises `ValidationError` when
  `BACKUP_ENCRYPTION_KEYS` is unset, because a secret that cannot be encrypted
  must not be storable.
- `clean()` enforces:
  - `local` requires `path`; every `s3` field must be empty.
  - `s3` requires `bucket`; `path` must be empty.
  - `path` must be absolute, must exist or be creatable, and **must not resolve
    inside `MEDIA_ROOT`** — media is web-reachable in several deployment shapes,
    and an archive is the one artifact that must never be.

**Serializer:** `BackupDestinationSerializer` — fields: `id`, `name`, `kind`,
`enabled`, `path`, `bucket`, `prefix`, `region`, `endpoint_url`,
`access_key_id`, `server_side_encryption`, `credential_mode`,
`has_secret_access_key`, `created_at`, `updated_at`
(read-only: `id`, `credential_mode`, `has_secret_access_key`, `created_at`,
`updated_at`). `secret_access_key` is **write-only** and absent from responses;
`has_secret_access_key` is a `SerializerMethodField`. This mirrors
`accounts.serializers.OAuthProviderSerializer`, which already exposes
`has_client_secret` instead of the secret.

### 4.2 `BackupJob`

**Model:** `backups.models.BackupJob`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | primary key |
| `scope` | `CharField(10)` | `instance` | choices: `instance`, `zev` |
| `zev` | `FK(zev.Zev, SET_NULL)` | `null` | set only when `scope="zev"`; `SET_NULL` so a safety backup outlives the ZEV it protected |
| `trigger` | `CharField(12)` | `manual` | choices: `manual`, `scheduled`, `pre_restore` |
| `destination` | `FK(BackupDestination, SET_NULL)` | `null` | |
| `requester` | `FK(User, SET_NULL)` | `null` | `null` for scheduled runs |
| `status` | `CharField(20)` | `queued` | `queued`, `running`, `completed`, `failed` — same vocabulary as `ExportJob` |
| `created_at` | `DateTimeField` | `auto_now_add` | `db_index=True` |
| `started_at` / `completed_at` | `DateTimeField` | `null` | |
| `archive_name` | `CharField(255)` | `""` | `openzev-backup-<instance>-<YYYYMMDD-HHMMSS>.zip[.enc]` |
| `archive_location` | `CharField(1000)` | `""` | absolute path, or `s3://bucket/key` |
| `archive_bytes` | `BigIntegerField` | `null` | size as stored |
| `archive_sha256` | `CharField(64)` | `""` | of the stored bytes, encrypted or not |
| `encrypted` | `BooleanField` | `False` | |
| `encryption_key_fingerprint` | `CharField(16)` | `""` | first 16 hex of SHA-256 of the active key |
| `manifest_json` | `JSONField` | `dict` | the manifest, so the UI reports contents without fetching the archive. `GET /backups/jobs/{id}/` returns all of it; every other response leaves out `members`, one entry per archived file |
| `error_message` | `CharField(500)` | `""` | user-safe summary only |
| `file_expires_at` | `DateTimeField` | `null` | set at completion for a safety backup on a saved destination only |
| `artifact_deleted_at` | `DateTimeField` | `null` | the row outlives its file |
| `artifact_deleted_reason` | `CharField(10)` | `""` | `retention`, `expired`, `manual` |
| `verify_started_at` | `DateTimeField` | `null` | the claim while a check runs |
| `verified_at` | `DateTimeField` | `null` | latest check with a verdict |
| `verification_ok` | `BooleanField` | `null` | `null`: never checked |
| `verification_message` | `CharField(500)` | `""` | user-safe |

`Meta.ordering = ["-created_at", "-id"]`; indexes on `("status", "started_at")`
and `("scope", "created_at")`. Property `artifact_available`: `status == completed`
and `artifact_deleted_at is None`.

**Serializer:** `BackupJobSerializer` — all fields above except `destination`,
`requester` and `trigger`'s display, plus `zev_id`, `zev_name` and
`destination_name`, all read-only. `requester` is deliberately not exposed.

### 4.3 `RestoreJob`

**Model:** `backups.models.RestoreJob` (migration `0002_restorejob`; listed in
`EXCLUDED_MODELS`: it describes archives, it is not part of one).

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | primary key |
| `target_zev_id` | `UUIDField` | | indexed. **Not** a foreign key: a restore may recreate a community that was deleted, so the target need not exist when the job is created |
| `target_zev_name` | `CharField(200)` | `""` | snapshot, for a readable log after deletion |
| `source_backup` | `FK(BackupJob, SET_NULL)` | `null` | |
| `source_description` | `CharField(500)` | `""` | for a CLI-supplied path or URI with no `BackupJob` row |
| `dry_run` | `BooleanField` | `True` | defaults to the safe value |
| `force` | `BooleanField` | `False` | override for the *overridable* conflicts of §6.6 |
| `status` | `CharField(20)` | `queued` | `BackupJobStatus` |
| `plan_json` | `JSONField` | `dict` | An apply initially stores the confirmed `preview` (community and loss digest). The API omits both `preview` and `loss_digest`. The result is the plan (§6.6), a refusal plan or `{"verification_failures": [...]}` for a damaged archive. |
| `safety_backup` | `FK(BackupJob, SET_NULL, related_name="+")` | `null` | the pre-restore backup |
| `safety_destination` | `FK(BackupDestination, SET_NULL, related_name="+")` | `null` | where it is written |
| `requester` | `FK(User, SET_NULL)` | `null` | `null` for the command line |
| `created_at` / `started_at` / `completed_at` | `DateTimeField` | | |
| `error_message` | `CharField(500)` | `""` | user-safe |

**Serializer:** `RestoreJobSerializer`, read-only: the fields above plus
`source_archive_name` and `source_created_at` (from the source backup's manifest).
`RestoreJobCreateSerializer` validates the input (§5).

### 4.4 Settings

Added to `backend/config/settings.py`:

| Setting | Env | Default | Purpose |
|---|---|---|---|
| `BACKUP_ENCRYPTION_KEYS` | `env.list` | `[]` | Artifact encryption and destination-secret encryption (ADR 0024) |
| `BACKUP_REQUIRE_ENCRYPTION` | `env.bool` | `not DEBUG` (required in production, permissive in development) | Fail closed: refuse to create a new backup when no usable key is configured. An explicit value wins in either environment; scoped to one command for a deliberate plaintext run |
| `BACKUP_S3_ACCESS_KEY_ID` | `env` | `""` | Overrides every stored S3 credential |
| `BACKUP_S3_SECRET_ACCESS_KEY` | `env` | `""` | Overrides every stored S3 credential |
| `BACKUP_WORK_DIR` | `env` | `""` (the system temp directory) | Where archives are assembled. Must have room for one full archive, and for a second copy while encrypting (the plaintext is deleted before the upload) |
| `BACKUP_RUNNER_TIMEOUT_S` | `env.int` | `10800` | Soft limit; hard limit a grace above, as `EXPORT_RUNNER_TIMEOUT_S` |
| `BACKUP_SAFETY_RETENTION_DAYS` | `env.int` | `30` | How long a safety backup (taken before a per-ZEV restore) is kept; `0` keeps it until deleted |
| `OPENZEV_VERSION` | `env` | `""` | Release version recorded in manifests for humans; compatibility is decided by the migration state, so leaving it unset is fine |

## 5. API contracts

Registered as `path("api/v1/backups/", include("backups.urls"))` in
`config/urls.py`. Every endpoint is `[IsAdmin]` (`accounts.permissions.IsAdmin`).
All responses, including streamed local archives and errors, use
[`Cache-Control: private, no-store`](2026-09-production-hardening.md#http-response-caching).

Phase 1:

| Endpoint | Method | Behaviour |
|---|---|---|
| `/api/v1/backups/destinations/` | GET | Destinations by `name`, in the project's standard `PageNumberPagination` envelope (the frontend reads it with `fetchAllPages`) |
| `/api/v1/backups/destinations/` | POST | Create. 400 with per-field errors from `clean()` — including "a secret cannot be stored without `BACKUP_ENCRYPTION_KEYS`" and "path resolves inside MEDIA_ROOT". Audited `backup_destination.create` (GOVERNANCE) |
| `/api/v1/backups/destinations/{id}/` | GET, PUT, PATCH | An absent `secret_access_key` leaves the stored one intact; `""` clears it. Audited `backup_destination.update` with a diff over the tracked fields (never the secret) and `secret_changed` in metadata |
| `/api/v1/backups/destinations/{id}/` | DELETE | 204 when unused. Jobs keep their recorded location. The same 409 guard applies to deletion and location edits (below). Audited `backup_destination.delete` |
| `/api/v1/backups/destinations/{id}/test/` | POST | Writes and deletes a small probe object. `{"ok": true}` or 400 `{"detail"}` with a safe message; never echoes credentials or a raw provider response |
| `/api/v1/backups/jobs/` | GET | Newest first, a plain list. Filters `?scope=`, `?status=`, `?limit=` (1–100, default 25) |
| `/api/v1/backups/jobs/` | POST | `{scope, zev_id?, destination_id}` → 202 with the job. Enqueue on commit (ADR 0017). Return 503 on rejection. 400 for an unknown or disabled destination, a `zev` scope without a ZEV, an `instance` scope with one, or an unknown ZEV. **409** when creation is refused by encryption policy — `backup_encryption_required` (no usable key while `BACKUP_REQUIRE_ENCRYPTION` is true) or `backup_encryption_invalid` (a rejected key) — with the safe message as `detail`; no job is created, nothing is enqueued and no `backup.created` event is emitted |
| `/api/v1/backups/jobs/{id}/` | GET | One job, with the whole manifest |
| `/api/v1/backups/jobs/{id}/download/` | GET | `FileResponse` for a completed job in a **local** destination. 409 when there is no artifact or the archive is in S3 (fetch it from the bucket); 410 when the file, or its destination, no longer exists, or when the recorded location does not resolve inside the destination's directory |
| `/api/v1/backups/status/` | GET | `{encrypted, encryption_required, encryption_key_fingerprint, encryption_key_problem, environment_credentials, destinations_enabled, last_successful, last_failed, age_hours}`. `encrypted` is whether a *usable key is configured*; a configured-but-unusable key sets `encryption_key_problem` instead, so it is not read as "no key". `encryption_required` is whether the server refuses unencrypted creation. Key value never appears |

Phase 3:

| Endpoint | Method | Behaviour |
|---|---|---|
| `/api/v1/backups/restores/` | GET | Newest first, a plain list. Filters `?zev_id=<uuid>` and `?limit=` (1–100, default 25) |
| `/api/v1/backups/restores/` | POST | `{source_backup_id, target_zev_id, dry_run (default true), force (default false), safety_destination_id?, preview_id?}` → 202. Enqueue on commit. Return 503 `backup_restore_enqueue_failed` on rejection. **400** for: `mode: "instance"` ("Whole-instance restore is only available as a management command."), an unknown or unfinished backup, a community the backup's manifest does not hold, an explicitly supplied unknown or disabled safety destination, and a real restore of an existing community without an enabled safety destination. Only this last operation defaults to the source destination. Previews and recreations can read a disabled source without selecting a safety destination. **409** for a mismatched preview (`backup_restore_preview_stale`), when that community already has a queued or running restore (`backup_restore_active`), or when a real restore of an existing community needs a safety backup that current encryption settings refuse (`backup_encryption_required` or `backup_encryption_invalid`, with a safe `detail`). Dry runs and recreations of deleted communities bypass this creation check. Refusal creates no restore job or `restore.created` event. Audited `restore.created` on accepted requests |
| `/api/v1/backups/restores/{id}/` | GET | Status and `plan_json`, for polling |

A broker error fails only a still-queued backup or restore. If a worker already
claimed it, return 202 with the job's actual status.

The UI supplies `preview_id` on apply. Direct API clients may omit it. It must
identify the same administrator's completed dry run for this backup and community,
with the current name and existence and a loss digest (§6.6). Record the preview
UUID in `restore.created`. Use the preview's archived row name even if an older
manifest reports a different one. New archives read both in the same snapshot.

During admission, lock the source and recheck availability. API and CLI use the
same PostgreSQL transaction advisory lock per target UUID, including purged
communities, to check for competing jobs before insertion. Lock the selected
destination too. API backup and restore jobs reject a deleted, disabled or
relocated destination with 400 before inserting the job.

Omit `zev_id` or pass it empty to skip ZEV filtering on the restore list.
A malformed UUID returns 400 with `{"zev_id": ["Must be a valid UUID."]}`.

Phase 4:

| Endpoint | Method | Behaviour |
|---|---|---|
| `/api/v1/backups/schedule/` | GET | The schedule: `{enabled, frequency (daily/weekly), hour, minute, day_of_week (0 = Sunday), timezone, interval_hours, last_run_at}`; the defaults, off, until one is saved |
| `/api/v1/backups/schedule/` | PUT | Save it. 400 for an hour outside 0–23, a minute outside 0–59, an unknown frequency, a day outside 0–6. Audited `backup_schedule.update` (`GOVERNANCE`, with a diff) |
| `/api/v1/backups/jobs/{id}/verify/` | POST | 202 with the job (`verifying: true`); the result appears on the row (deviation 25). **409** when the backup has no file or is already being checked; 503 (claim released) on a broker outage |
| `/api/v1/backups/jobs/{id}/artifact/` | DELETE | Delete the file, keep the row. 204; **409** when there is no file or a restore or check is using it; 502 with a safe message when the destination is unreachable. Audited `backup.artifact_deleted` (reason `manual`, the acting user) |

Lock the destination during updates and deletion. Return 409
`backup_destination_busy` for deletion or an address change during a queued or
running backup or a real restore reserving its safety destination. Stored files
prevent deletion and changes to kind, local directory, S3 bucket or prefix
(ignoring outer slashes), with 409 `backup_destination_in_use`. To repair the
S3 endpoint or region, check every retained key (including safety copies) with
HEAD before locking. Missing keys or size mismatches when size is known return
409 `backup_destination_unverified`. Under lock, reject concurrent edits and
new unverified keys with 409 `backup_destination_changed`. Credentials, server-side
encryption, name, enabled state and retention remain editable.

`GET /jobs/` and `/jobs/{id}/` gain `file_expires_at`,
`artifact_deleted_at`, `artifact_deleted_reason`, `artifact_available`, `verifying`,
`verified_at`, `verification_ok`, `verification_message`; destinations gain
`retention_count`. `GET /download/` is `410` for a deleted file; creating a restore
from one is `400`. `GET /status/` gains `stale`, `schedule_enabled`,
`schedule_interval_hours`, and narrows `last_successful` / `age_hours` (deviation 28).
`GET /api/v1/auth/system-health/` gains a `backups` probe (deviation 29).

Superseded design (kept for the record):

| Endpoint | Method | Phase | Behaviour |
|---|---|---|---|
| `/api/v1/backups/jobs/{id}/verify/` | POST | 4 | Streams the artifact, decrypts if needed, checks every manifest checksum and count. 200 `{"ok": true, "members": n}` or 400 `{"detail", "failures": [...]}`. Creates nothing (the CLI `openzev_backup_verify` ships in phase 1) |

`status` gains `stale` in phase 4: `age_hours > 2 × the configured schedule
interval`, or `true` when a schedule exists and no backup has ever succeeded
(implemented as designed; see `backups.health`).

## 6. Async and integration behavior

### 6.1 Archive format

`kind: "backup"`, `format_version: 1`, independent of the transfer archive's
version sequence (ADR 0023). A ZIP of JSON Lines sections
(`backend/backups/archive.py`):

```
manifest.json
instance/<section>.jsonl           app_settings, oauth_providers, templates,
                                   dynamic_sources, dynamic_prices, accounts
instance/unscoped_*.jsonl          audit_events, contract_issues, import_logs
                                   whose ZEV is null
zevs/<zev id>/<section>.jsonl      zev, access_grants, participants,
                                   metering_points, tariffs, readings,
                                   import_logs, invoices, contract_issues,
                                   audit_events
zevs/<zev id>/account_refs.json    {"users": [{"id", "username", "email"}]}
zevs/<zev id>/media/<name>         that community's invoice PDFs
```

The `metering_points` section includes `metering.BoundaryMeter` through its
ZEV and `metering.ReconciliationProfile` through its internal point. The
`readings` section holds `metering.MeterReading`, `metering.QuarantinedReading`
and every revision of `metering.BoundaryReading` through its grid meter.
On both instance and scoped writes, `validate_inventory` checks the restored
physical ZEV type for reserved IDs and profiles, identity collisions, profile windows, signed-series rules,
grid quarter-hours and quality, and the single current pair per ZEV and
instant. Only meters with active pairs may reserve IDs. Invalid data rolls back the transaction before media restoration.

Every line is Django's own row
serialization, so SDAT-CH provenance (`source_creation`,
`source_document_id`, `source_delivery_id`, `business_reason`,
`condition`, `source_product`, `source_unit`, `source_meter_id`), meter
aliases and the import logs' `result_counts`/`issues`/`reading_changes`/
`source_delivery` survive backup and per-ZEV restore with no per-field
work, and a restored community selects subsequent VNB deliveries exactly
as before the restore. Invoice-impact state for the correction workflow
rides the same property: new columns are backed up the moment they exist;
only a whole new model needs a registry entry (enforced by the coverage
test).

The section → model mapping is `backend/backups/registry.py` (`INSTANCE_SECTIONS`,
`UNSCOPED_SECTIONS`, `ZEV_SECTIONS`, each `ZevPart` naming its ORM lookup to the
ZEV and its write order). Section order is a correctness constraint for restore:
parents before the rows that point at them.

**Every line is Django's own serialization of one row** —
`{"model": "zev.participant", "pk": "<uuid>", "fields": {...}}` — written with
`serializers.serialize("jsonl", ...)` and an explicit `fields=` list of every
concrete column (`_serialized_fields`). Primary keys and foreign keys are the real
values. This is the property that separates a backup from a transfer archive. Many
to many fields (`User.groups`, `User.user_permissions`) are deliberately not
serialized: nothing in the application uses them and their target ids are not
stable across instances. `BinaryField`s (`ContractIssue.pdf`,
`TotpDevice.secret_encrypted`) travel base64-encoded inside the row.

Sections stream through `QuerySet.iterator(chunk_size=2000)` into a compressing
zip member (`force_zip64=True`, since the size is unknown when the header is
written); a `_HashingWriter` digests and counts bytes as they pass. Nothing holds a
whole section in memory.

**Media.** For each `MEDIA_FIELDS` entry — today `invoices.Invoice.pdf_file`, `invoices.Credit.pdf_file` and `inbox.DeliveredDocument.file` — the
file is copied from `default_storage` into the ZEV's `media/` directory under its
storage name. A name that is absolute or contains `..` is refused (it is read from
the database, and an archive member must not be able to name a place outside its
own directory); a file the database references but storage no longer has is
recorded, not fatal — refusing to back up because an old PDF is already gone would
make the instance's other data less safe. A file named by two rows is stored once.
Both cases appear in the ZEV's `media` summary in the manifest.

**`manifest.json`:**

```json
{
  "kind": "backup",
  "format_version": 1,
  "created_at": "2026-09-21T14:24:49+02:00",
  "instance_name": "openzev-prod",
  "openzev_version": "1.16.0",
  "scope": "instance",
  "zev_id": null,
  "migrations": {"zev": ["0001_initial", "..."], "invoices": ["..."]},
  "counts": {"instance/accounts": 42, "zevs/<id>/readings": 1051200},
  "members": {
    "instance/accounts.jsonl": {"sha256": "…", "bytes": 18422, "records": 42,
                                "models": {"accounts.User": 3, "accounts.ApiKey": 1}},
    "zevs/<id>/media/invoices/pdf/a.pdf": {"sha256": "…", "bytes": 91230}
  },
  "zevs": [{"id": "…", "name": "Sonnenhof",
            "counts": {"invoices": 96},
            "media": {"files": 96, "bytes": 8765432, "missing": [], "unsafe": []}}],
  "encryption": {"algorithm": "AES-256-GCM", "key_fingerprint": "a1b2c3d4e5f60718"},
  "secret_fingerprints": {"credential_encryption_keys": ["8e283326ceb2337a"], "integration_encryption_keys": [], "mfa_encryption_keys": ["9f8e7d6c5b4a3928"], "secret_key": "1122334455667788"}
}
```

`openzev_version` comes from the optional `OPENZEV_VERSION` setting and is
informational and may be empty. `migrations` is the authoritative compatibility
signal. `encryption` records the fingerprint the caller *will* encrypt under: the
envelope wraps the finished ZIP, so the manifest inside cannot learn it afterwards.
The manifest is written last so `counts` and `members` are what was actually
produced.

The import log preserves CSV and Excel unit decisions. The temporary
`metering.CsvConfirmation` retry receipts stay on the original instance
and are excluded from archives. Load a new preview after a restore.

The Django `secret_key` fingerprint is informational. The archive contains
neither signing key and has no JWT key fingerprint. Whole-instance restore
accepts a different signing pair, including for archives made before
[ADR 0075](../adr/0075-independent-jwt-signing.md). Restoring account rows
also restores session versions. Deploy fresh signing keys before reopening
traffic to prevent old signatures becoming valid again.

**Excluded by design** (`EXCLUDED_MODELS`, each with a reason): the short-lived
`EmailVerificationToken`, `MagicLinkToken`, `OAuthState`, `OAuthExchangeCode`, `BrowserSession`;
`tariffs.PriceFeedToken` (a restore must not reactivate a revoked [price feed](2026-12-price-feed.md) credential);
`exports.ExportJob` (its artifact expires after a day) and the `backups` models
themselves; `django_celery_beat` scheduler state; and framework tables
(`admin.LogEntry`, `auth.Permission`, `auth.Group`, `contenttypes.ContentType`,
`sessions.Session`).

**Completeness is enforced by tests, not by field lists.** `CoverageTests` fail
when an installed model is neither backed up nor excluded with a reason, when a
listed model no longer exists, when a model is both, when a backed-up model gains
a `FileField` that is not in `MEDIA_FIELDS`, and when a ZEV lookup does not resolve.

**Verification (`verify_archive`).** Opens the archive (decrypting to a temporary
file first when it is encrypted), then checks that every manifest member exists
with the recorded SHA-256 and size, that every JSON Lines member holds the recorded
number of records, that `counts` agrees with the members, and that nothing is
present that the manifest does not vouch for. Failures are collected (first
`MAX_REPORTED_ERRORS` = 50, true total counted alongside) and raised as
`ArchiveError`. `read_manifest` structurally validates the manifest first and
refuses a transfer archive by `kind`, naming where transfer archives belong.

### 6.2 Encryption envelope

The writer in `backend/backups/crypto.py` encrypts the finished ZIP as a stream
(ADR 0024). The envelope version is independent of the ZIP's `format_version`.
All integers in the envelope framing are unsigned and big-endian.

```
b"OZBK2"                            5-byte magic for new encrypted backups
<uint32 header length><header>      UTF-8 JSON
(<uint32 frame length><frame>)+     ciphertext followed by a 16-byte GCM tag
```

Both versions store `algorithm` (`AES-256-GCM`), `key_fingerprint` and
`chunk_size` (maximum plaintext bytes per frame, default 1 MiB) in the header. The fingerprint is
the first 16 lowercase hex characters of SHA-256 of the configured key's UTF-8
bytes, as in the manifest and job. Each configured key must have at least 32
characters (`MIN_KEY_LENGTH`) or validation raises `BackupKeyRejected`. The
first key encrypts. Decryption selects the key matching the fingerprint or
raises `BackupKeyMissing` naming the required fingerprint.

HKDF-SHA256 derives 32 bytes from that key's UTF-8 bytes. The chunk counter is
a zero-based uint64. The final flag is one byte, 1 for the last frame and 0
otherwise. Digests cover the exact stored bytes.

| | OZBK2 (write and read) | OZBK1 (read only) |
|---|---|---|
| Additional header field | `salt`, 32 fresh bytes from `os.urandom`, encoded as hex | `nonce_prefix`, 4 bytes encoded as hex |
| HKDF salt | Decoded `salt` | `None` |
| HKDF info | `openzev-backup-archive-v2` | `openzev-backup-archive-v1` |
| GCM nonce | 4 zero bytes ‖ counter | Decoded `nonce_prefix` ‖ counter |
| GCM associated data | SHA-256(magic ‖ uint32 header length ‖ header) ‖ counter ‖ final flag ‖ uint32 frame length | SHA-256(header) ‖ counter ‖ final flag |

Both directions read one chunk ahead. A short plaintext read creates a shorter
frame. Only EOF marks the last frame. Empty input produces one frame holding
only a tag. The reader infers finality from EOF, so dropping or appending
whole frames, reordering them, or changing the header fails verification.
Before reading variable-length data the reader enforces a header of 1–65536
bytes, a chunk size of 1 byte to 64 MiB and a frame length of 16 to
`chunk_size + 16` bytes. Malformed framing and failed authentication raise
`BackupEnvelopeError`.

`is_encrypted` checks the magic without moving the cursor. `open_archive` uses
it for verification and both restore modes, including files with no extension.
Unknown `OZBK` versions are rejected. There is no retry with a different version
or as a plain ZIP after an envelope error. Plain ZIP backups remain readable
regardless of creation policy. Stored destination secrets keep their independent
Fernet derivation (HKDF salt `None`, info `openzev-backup-destination-secret-v1`).

OZBK1-only releases cannot read new encrypted backups. Upgrade workers and
recovery tools together and retain a verified pre-upgrade backup and its key
for rollback. Existing files are never rewritten by the upgrade.

### 6.3 Backup runner — `backups.tasks`

`execute_backup_job(job_id, *, source, destination=None)` does the work and is
called by the Celery task `run_backup_job` (soft time limit
`BACKUP_RUNNER_TIMEOUT_S`, hard limit a 900 s grace above, as for exports) and
directly by `manage.py openzev_backup`, which must work with no broker.

1. **Claim** with a single `UPDATE … WHERE status='queued'`; a lost claim returns
   `None` (duplicate delivery runs the job once). Audit `backup.started`.
2. Enforce creation policy first with `crypto.ensure_backup_creation_allowed()`:
   a rejected key always refuses, and an empty key list refuses while
   `BACKUP_REQUIRE_ENCRYPTION` is true — before any archive is built or stored,
   so a refused backup builds no archive. A job queued before the configuration
   changed, or created directly, is still refused here. Then resolve the
   destination (`destination` override, then the job's) and the active key
   fingerprint. Reject disabled destinations before building.
3. In a `TemporaryDirectory(dir=BACKUP_WORK_DIR)`, call
   `archive.build_archive` into a file — **never a buffer**. It runs in one
   `atomic(durable=True)` block, with `SET TRANSACTION ISOLATION LEVEL REPEATABLE
   READ` on PostgreSQL: sections are read over minutes, and READ COMMITTED would
   produce an archive of a state that never existed. `durable=True` makes it the
   outermost transaction, so called inside another it fails loudly. The level is
   set only when the block opens the transaction (`not connection.in_atomic_block`
   beforehand, the same guard as the ZEV transfer export): Django's `TestCase`
   may nest a durable block, and its transaction has already run queries.
4. When a key is set, encrypt to a second file and delete the plaintext (the
   peak-disk moment), then digest the stored file (SHA-256 and size).
5. Before upload, require the same running claim (ID and start time) and
   the same enabled destination and storage address. Reload credentials.
   `storage.store_archive` — local: copy to a `.partial` name, `chmod 0600`, atomic
   rename; S3: boto3 `upload_file` (multipart above 64 MiB) with the configured
   `ServerSideEncryption`. The archive name is
   `openzev-backup-<label>-<YYYYMMDD-HHMMSS>-<job id[:8]>.zip[.enc]`.
6. **Publish** only while the same claim is running. A sweep during upload
   can leave an orphaned file at the original address. Log it and report failure. Audit `backup.completed` with
   counts, size, destination, location and whether it was encrypted — never
   contents.
7. **Failure.** `SoftTimeLimitExceeded` → `failed` with a time-limit message, then
   re-raised. `DestinationError` and `BackupCryptoError` carry messages written to
   be shown and are stored as the row's `error_message`. Anything else stores a
   generic message. Operational logs record the job ID, exception class
   and frame locations. Known failures carry a reviewed code such as
   `destination_unavailable` or `encryption_failed`. A restore refusal distinguishes
   `restore_blocked` from `restore_requires_review` without logging conflict details.
   The raw error stays out of the job row, audit event and log stream.
   The temporary directory is removed on every path.

Audit is best-effort (`_audit_best_effort`): a failed audit write neither fails a
completed backup nor masks the exception a failed one is about to raise.

[Operator alerts](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
exclude restore conflicts, lost claims and direct CLI runs.

**CLI.** `openzev_backup (--destination NAME | --path DIR) [--zev ID|NAME]`
checks the same creation policy after resolving destination/scope but before
creating a job (a crypto refusal becomes `CommandError` with no job row), then
creates a `BackupJob` under the saved destination lock, runs it in-process with
`source=MANAGEMENT_COMMAND`, prints
the location, size, SHA-256 and encryption status, warns on standard error before
starting when plaintext is permitted but no key is set, and exits non-zero (`CommandError`) on refusal or failure with the
row's safe message. `--path` writes to an ad-hoc local directory with no saved
destination. A deliberate one-off plaintext run scopes `BACKUP_REQUIRE_ENCRYPTION=False`
to that command without changing web or worker settings. `openzev_backup_verify FILE` runs `verify_archive`.

### 6.4 Scheduling and retention

- **Schedule** (`backups.schedule`): beat's `PeriodicTask` `openzev-scheduled-backup`
  → `backups.tasks.scheduled_backup`, created on first save (deviation 24).
  `run_scheduled_backup` creates one whole-instance `BackupJob` per **enabled
  destination** with `trigger="scheduled"`. Under the destination lock, skip
  removed, disabled or relocated destinations and those with a queued or running
  instance job. Return destination names grouped under
  `queued`, `skipped` and `failed`. A broker rejection that fails the queued row
  counts as `failed`. The runner records a safe failure and audit event when policy
  refuses a queued job. A missing worker remains a queued/stalled-job problem handled by
  the existing recovery mechanism.
- **Sweep** (`backups.retention.sweep(steps, dry_run)`), as the beat task
  `sweep_backup_artifacts` every hour (`CELERY_BEAT_SCHEDULE`), at the start of
  every backup (`expired`, `stalled` — never `retention`), at the end of every
  completed backup (`retention`), and from `openzev_backup_sweep`:
  - **expired** — finished backups past `file_expires_at`, with a saved destination;
  - **retention** — for each destination with `retention_count > 0`, the newest N
    finished, undeleted, non-safety backups per (scope, community) are kept and older
    ones deleted (deviation 26). Order by completion time, creation time and job
    UUID, all descending. For a community use its UUID across purge and recreation.
    Count only `backup` manifests of scope `zev` with one named entry whose
    canonical UUID matches `zev_id` and any live foreign key. Leave incomplete
    or conflicting rows untouched. Stream candidates without instance manifests.
  - **stalled** — `queued` for over four hours or `running` past
    `BACKUP_RUNNER_TIMEOUT_S` + 15 minutes → `failed`, for backups and restores, and a
    verification claim nobody released is cleared with a failed result.
  Deleting is `retention.delete_artifact`: remove the file inside its destination
  (`storage.delete_from_destination`), set `artifact_deleted_at`/`_reason` (the row
  stays), audit `backup.artifact_deleted` (`SYSTEM`, with the reason and location).
  The sweep skips verification claims and both the source and safety backup of
  queued or running restores. Before manual or automatic deletion, lock the
  backup and destination, then recheck availability and claims. For retention,
  skip deletion if the limit changed or any retained file was removed.
  Hold the locks through removal and recording. S3 HEAD and delete requests
  allow two attempts with 3 s connect and 5 s read timeouts. A file already gone
  still marks the row deleted. Failures are per row and counted, never
  raised. A worker can alert once for the sweep and retry deletion on a later run.
  The report is `{expired, retention, stalled, errors, dry_run}`.
- **Verification** (`tasks.claim_verification`, `execute_verify`, `run_verify_job`):
  claim with a guarded update, copy the artifact to `BACKUP_WORK_DIR`, compare its
  SHA-256 with `archive_sha256`, then `verify_archive`; publish only if the claim is
  still the one taken. Audited `backup.verified` / `backup.verify_failed`.
- **Health** (`backups.health`): `backup_health()` is the one answer behind the
  backup tab's *stale* banner and the health panel's card (deviations 28, 29).

### 6.5 Instance restore — `manage.py openzev_restore --mode instance`

```
manage.py openzev_restore --mode instance --from <path|s3://bucket/key>
                          [--endpoint-url URL] [--region R] [--dry-run] [--force]
```

`backups.restore.restore_instance(source, dry_run, force, progress)` does the work;
the command adds argument handling, the S3 download (to `BACKUP_WORK_DIR`, removed
afterwards) and the report. Compatibility checks precede the first write, and every
write is one transaction.

1. **Open and verify.** Decrypt once (to a temporary file) and run
   `archive.verify_open_archive` on that handle: every member's SHA-256, size and
   record count, the manifest's counts, no unvouched member, every section the scope
   requires. Any failure aborts before a write.
2. **Compatibility preflight** (`RestoreError`, `ArchiveError`):
   - `kind` must be `backup` (a transfer archive is refused by name) and
     `format_version` supported.
   - `scope` must be `instance`; a single-community backup is refused.
   - **Migrations** (`restore.check_migrations`): for the apps that own backed-up
     tables, the applied set must equal the archive's after accounting for the
     [SDAT and grid additions](#sdat-reception-exclusion) and
     [invoice email log extensions](#invoice-email-log-compatibility). A migration the code does not
     know → *newer version of openZEV* (unsafe direction, refused). One the archive
     has but the database has not applied → *run `migrate`*. One the database has and
     the archive lacks → *schema is newer than the backup*, naming the steps
     back. Backups missing a [credential migration](2026-12-stored-credentials.md) or one of its prerequisites
     require an isolated original-version restore and upgrade instead. See deviation 10.
     In production Compose, direct operators to the `migrate` job for pending
     migrations. For any older schema, require the matching release on isolated
     volumes. Reversing migrations in place can recreate tables without runtime grants.
     Both restore modes first refuse an archive missing
     `accounts.0035_recovery_code_slots` or `accounts.0036_wrap_recovery_codes`,
     even if the target database was downgraded. The current models require the
     slot column and recovery code hashes cannot be reversed. Restore the archive
     separately on the release that created it, then follow the
     [maintenance procedure](../credential-provenance-upgrade.md).
3. **Empty-instance guard.** Refuse when any `Zev` or any non-superuser `User` exists,
   unless `--force`. A bootstrap superuser does not count and is replaced with the
   backup's accounts.
4. **Load**, in one `transaction.atomic()`:
   1. Delete every backed-up table's rows, dependants first (and `ExportJob`, whose
      `PROTECT` foreign key to a community would otherwise block it). Rows outside
      the backup that cascade from a deleted user or provider (tokens, `OAuthState`)
      go with them; `BackupJob` references are nulled by their `SET_NULL`.
   2. For each member in load order — instance sections, then each community's
      sections in registry order, then the `unscoped_*` sections — deserialize with
      Django's `jsonl` deserializer and insert with `bulk_create` in batches of 1000.
      **A section may only create the models the registry assigns to it** (the
      allow-list is the security boundary: an archive cannot write to
      `sessions.Session` or anything else outside the registry). Each member's
      per-model counts must equal the manifest's.

      **Provider and link keys.** Both scopes, including dry runs, decrypt
      every encrypted OAuth client secret and reusable link in scope under
      `CREDENTIAL_ENCRYPTION_KEYS`. A failure refuses the restore, including
      with `--force`. The manifest's `secret_fingerprints.credential_encryption_keys`
      lists configured key fingerprints for reference only. A decryption error
      reports up to five of those absent locally, restricted to lowercase
      16-digit hexadecimal values. They are recovery candidates. A successful
      integrity check alone does not guarantee that credentials are readable.

      **MFA keys.** In both modes, `_load_member` tries
      `accounts.mfa_crypto.decrypt_secret` on each `accounts.TotpDevice`.
      `MfaNotConfigured`, `MfaKeyError` and `ValueError` (a malformed key) count as
      unreadable. If any are, one warning gives the unreadable and total counts, says
      when `MFA_ENCRYPTION_KEYS` is unset, and names the ways out (ADR 0021). The
      restore proceeds. The manifest's MFA fingerprints are not used: worker backups
      list none.
   3. `bulk_create` runs `pre_save`, which would overwrite every `auto_now` /
      `auto_now_add` value with the time of the restore; those flags are switched off
      per model for the insert and put back in `finally` (`_stored_timestamps`).
   4. Cross-check: each table holds exactly the number of rows loaded into it;
      `connection.check_constraints()` so a dangling reference fails here, inside the
      transaction, not at commit.
   5. **Restore media** into storage under the exact name the `Invoice` row holds
      (`_restore_media`): only names some restored `Invoice.pdf_file` references, each
      re-checked as a safe relative path, an existing file at that name deleted first
      (storage would otherwise pick a fresh name), size and SHA-256 checked while
      copying. Files written are removed again if anything later fails.
   6. **Reconcile sequences** for every integer-keyed model
      (`connection.ops.sequence_reset_sql`), so the next ordinary insert cannot reuse
      a restored id.
5. **Audit** (after commit, best effort — a failed audit write cannot undo a finished
   restore): `backup.instance_restored`, category `SYSTEM`, source
   `MANAGEMENT_COMMAND`, metadata with the backup's time, instance name and version,
   record and PDF counts, whether `--force` was used, and how many existing rows were
   replaced. The archive's own audit trail is restored first, so this entry follows
   it.
6. **Report** per-model counts, rows replaced, PDFs restored and sequences
   advanced on stdout. Warnings, including PDFs already missing at backup time,
   go to stderr. After a completed restore, remind the operator to use fresh
   `SECRET_KEY` and `JWT_SIGNING_KEY` values while preserving encryption keys.
   Omit this reminder in a dry run.

Errors are user-safe: a record the schema cannot read names its section and never
quotes a field value (those are participant names and addresses); a database
rejection is one generic sentence, and the server logs the exception class.

`--dry-run` performs steps 1–3 and reads every record of step 4.2 (allow-list, counts,
schema fit) without writing.

### 6.6 Per-ZEV restore — API and `--mode zev`

The destructive one, and the one that runs next to live data it must not disturb.
`backups.restore_zev.restore_zev(source, zev_id, dry_run, force, preview,
safety_backup, exclude_job, publish, progress)` does the work; `backups.tasks.execute_restore_job` is its job runner
(claim, audit, safe messages, guarded publish — as for backups), called by the Celery
task `run_restore_job` and directly by the command. Restored managing roles can
promote a relinked account: before commit, the restore applies the
[account protection policy](2026-09-participant-onboarding-link.md#no-link-signs-in-an-account-with-its-own-login),
including credential prerequisites and session/API-key/token retirement. Existing
protected accounts remain unchanged. Restoring the safety backup recovers
community data but cannot reinstate account credentials, API keys, price feed
tokens or sessions retired by login protection. Missing login setup raises
`RestoreError` and rolls the restore back. After loading the community, revoke
its restored active analytics tokens issued with MFA. This prevents a backup
from undoing a later MFA reset. Other communities are unchanged. A dry run
does not promote accounts or revoke tokens.
Rules, in the order enforced:

1. **Open and verify** the archive (`verify_open_archive`), find the community in the
   manifest (else "does not contain that community"), and check migrations exactly
   as §6.5 does. An instance backup and a single-community backup both work.
   For archives predating [invoice link cleanup](2026-09-participant-invoice-access.md#41-invoiceaccesstoken)
   (`invoices.0040`), `check_migrations(single_community=True)` recommends an
   isolated upgrade. Scoped restores omit the original audit events, so repeating
   cleanup on a shared database could disable links in other communities.
2. **Plan** (`plan_json`), always computed, and the whole result of a dry run. Facts
   are read from the archive without loading rows (`read_facts`: invoice statuses,
   issued-contract ids, meter ids, referenced price sources, the `account_refs`),
   then compared with the database (`evaluate`):

   ```json
   {
     "zev": {"id": "…", "name": "Sonnenhof", "exists_now": true, "current_name": "Sonnenhof (renamed)"},
     "backup": {"created_at": "…", "scope": "instance", "instance_name": "", "openzev_version": "…"},
     "sections": {"readings": {"backup": 63264, "current": 0, "kept": false},
                  "audit_events": {"backup": 8, "current": 8, "kept": true}},
     "accounts": {"relink": 3, "missing": ["neu@example.com"]},
     "media": {"files": 12, "missing": 0},
     "conflicts": [{"kind": "sent_invoice_deleted", "detail": "TRF-00041 (paid)", "overridable": true}],
     "blocked": true,
     "safety_backup_id": null,
     "restored": null
   }
   ```

3. **Refuse on conflicts.** Compare the preview's archived and current names,
   UUID and existence before copying and again under the write lock. For
   `force`, compare a SHA-256 digest of all affected record IDs by kind,
   invoice status transitions and contract versions, before truncating the
   display lists. A changed plan raises `RestoreRefused` with the blocked plan,
   outside the operational alert cooldown. Without a supplied preview, compare
   to the plan made before the safety backup.
   *Overridable* (need `force`): `sent_invoice_deleted`,
   `sent_invoice_reverted` (a sent/paid invoice whose backed-up status differs),
   `contract_issue_deleted` (an issued contract the backup lacks — documented as *"an
   immutable archive"*), `delivered_document_deleted` (a document already delivered to a
   participant that the backup lacks, SPEC-2026-11-participant-document-inbox §6.4). *Hard* (never forceable): `meter_id_owned_by_other_zev`
   (checks reserved grid meter IDs and internal primary and secondary IDs in both directions),
   `bank_payment_conflict` (the combined [bank payments](2026-12-bank-reconciliation-camt054.md)
   would disagree on the credit, overspend, spend a reversed credit, lose a
   shared reversal, reservation or batch link, or use both a total and its details),
   `referenced_row_missing` (a price source the backup points at that is gone),
   `export_in_progress` (a queued or running annual statement or
   [participant data export](2026-12-participant-data-export.md) in this community),
   `restore_in_progress`, `login_setup_required` (a relinked issuer
   or representative account without permanent protection lacks both independent
   sign-in credentials and a pending invitation). The write transaction repeats
   the check. Lock affected bank accounts and copies of the same payments
   before comparing live bookings with the proposed replacement, including
   spending reserved by transfer archives. When restoring a purged community,
   count its original bank row's reserved share as local to the restored row
   in both preview and commit. Surviving communities remain unchanged.
   Each kind lists up to 20
   details and then "and N more". A dry run returns the plan with `blocked: true`
   instead of failing; a real run raises `RestoreRefused` and the job fails with the
   plan attached. See deviation 21.
4. **Safety backup**, only for a real run of a community that exists: a `BackupJob`
   with `scope="zev"`, `trigger="pre_restore"`, run to completion in-process before
   any write and linked as `RestoreJob.safety_backup`, to
   `safety_destination` (default: the source backup's). Authenticate every
   reusable link in the safety snapshot as it is written, including revoked
   links. An unreadable row stops publication and replacement even with
   `--force`. Ordinary backups copy ciphertext without requiring these keys.
   A lost claim or unpublished safety backup also counts as failure.
   If the safety backup fails, the restore
   fails with "The safety backup failed, so nothing was restored" and nothing was
   written. It is the way back: a restore from it returns the community to the moment
   before.
5. **Lock and re-check.** In one transaction: take the instance-wide meter
   identity lock (ADR 0042), then `select_for_update()` on the `Zev` row
   (serialising with contract issuance, which locks it too), then `evaluate` again
   (deviation 22). Lock the running restore job and stop if it timed out
   or the community now exists without a safety backup.
   Invoice generation takes a conflicting ZEV key-share lock
   before locking its participant, preventing an inverted lock order with restore
   ([ADR 0038](../adr/0038-invoice-generation-lock-order.md)). This coordinates each
   invoice transaction; it does not detect or pause an entire bulk job.
6. **Replace**, in that transaction: delete the community's rows dependants-first —
   **not the `Zev` row, not `AuditEvent`** — plus any orphaned issued contract the
   backup also holds; update the `Zev` row in place or insert it; load every other
   section with original primary keys through the same allow-list, count check and
   timestamp handling as §6.5; `check_constraints()`; verify per-table counts; restore
   the community's invoice PDFs under their exact names (`MediaUndo`); reconcile the
   sequence of the one integer-keyed model in scope
   (`InvoiceDynamicSourceEvidence`).
7. **Relink accounts by natural key** (`resolve_accounts`, applied to every user
   foreign key of the community's rows while loading). Each backed-up user id is
   looked up through `account_refs.json` and matched to today's account by `email`
   (case-insensitive). Only if no email matches does the restore try `username`.
   Missing or ambiguous matches appear in `plan.accounts.missing` and map to
   `None`. Optional links stay empty. A required link such as
   `AnalyticsToken.created_by` instead fails on insert and rolls back the
   restore. The preview skips inserts, so it can report the missing account
   without blocking the restore. The restore never creates or deletes accounts.
   It applies the protection policy above to relinked managing accounts.
   Publish the real job's completed plan in the same transaction as the
   replacement. A publication failure rolls back the data and media changes.
8. **Audit, never rewrite.** `restore.created` (API), `restore.started`, then
   `zev.restored` with metadata naming the source backup and its time, rows written
   per model, accounts relinked and missing, the kinds of conflict overridden and the
   safety backup; or `restore.failed` with the reason; a preview records
   `restore.previewed`. Category `SYSTEM`; source `API`/`CELERY` or
   `MANAGEMENT_COMMAND`. No existing event is touched (asserted by test, and by an
   audit-row checksum on real PostgreSQL).

**Command:**

```
manage.py openzev_restore --mode zev --from <path|s3://bucket/key> --zev <id|name>
                          [--destination NAME | --path DIR] [--dry-run] [--force]
```

Creates a `RestoreJob` (`requester` null, `source_description` the path or URL) and
runs it in-process. `--zev` is an id, or the exact name of an existing community
(a deleted one is named by id; `openzev_backup_verify` now lists ids). A real run of
an existing community requires `--destination` or `--path`, checked before anything
starts. A dry run that would be refused exits non-zero; `--force` marks overridden
conflicts as such in the output.

## 7. Frontend

Destination, job, restore-history and manifest-community tables provide column sorting via the shared [management-page contract](2026-04-frontend-management-page-design.md#72-information-architecture-rules). Numeric sizes/counts and raw timestamps are sortable; actions and the restore plan’s deliberately ordered section summary are not reordered.

### 7.1 System Settings — `backup` tab

**File:** `frontend/src/pages/AdminSystemSettingsPage.tsx`

`SystemSettingsTab` is
`'regional' | 'features' | 'oauth' | 'security' | 'vat' | 'backup'`, appended to
`TAB_ORDER`; `?tab=backup` selects it. The panel renders `BackupSettingsSection`,
as `vat` renders `VatSettingsSection`. The route is already behind
`ProtectedRoute allowedRoles={['admin']}`.

`BackupSettingsSection` links to `/admin/health` and to the platform audit
view at `/admin/audit?action_category=system`, labelled “System activity” because
it includes other system operations. `PageState` wraps only the status card and
stat grid; Destinations, Schedule, Jobs and Restore load independently and stay
available during initial status loading or failure. Initial status loading uses a skeleton;
initial failure offers retry and avoids presenting unknown values as "never"
or zero. Failed status refetches retain the cached status with a
retry warning that identifies the last known status. Initial errors identify
the backup status request rather than showing a generic failure message.

Destinations, Schedule, Jobs and Restore each own their load states inside their
card, keeping the heading, as the catalogue describes
(SPEC-2026-ui-patterns-and-component-catalog §10.2). Their skeletons follow the
content: `tableRows` for the Destinations and Jobs tables, `lines` for the
Schedule and Restore forms. A failed first request names what failed, with
**Retry**: `pages.backups.destinations.loadError`, `schedule.loadError`,
`jobs.loadError` (Jobs and the Restore form, which read the same jobs query)
and `restore.historyLoadError` (past restores; the table is otherwise hidden
while it loads or is empty). Destinations and Jobs keep a loaded list under the
refresh warning when a refresh fails. Empty lists are `EmptyState`s:
Destinations (*No destination yet*, with **Add destination**, which replaces
the header button while the list is empty), Jobs (*No backups yet*, title only;
the **Back up now** form above it is the action) and Restore (*No restorable
backups*, with a description, because backups can exist whose file is gone; no
action). The encryption, stale and blocked banners of this tab describe a
standing configuration and render as `Notice tone="error" role="status"`, so
they keep the `error-banner` styling without interrupting as an alert when the
page opens; a failed restore's outcome and a refused plan are alerts.

### 7.2 Components (phase 1)

All under `frontend/src/features/backups/`.

Jobs uses `.form-grid.form-grid--fit`, Schedule adds `.form-grid--fit-compact`,
and Restore adds `.form-grid--fit-wide` for its longer backup labels.

The destination, backup-job and restore-history tables use the shared `DataTable`:
100 rows per page, pagination controls only for multiple pages, and sort controls
only with at least two rows. Destinations initially sort by name ascending;
backup jobs and restore history sort by `started_at ?? created_at` descending,
comparing timestamps so different UTC offsets across daylight-saving changes
remain chronological.
Action columns are not sortable. Status sorts by rank (failed, queued, running,
completed) on the first click; backup integrity sorts failed, checking, never,
ok, then rows without an applicable check. Numeric columns sort descending on
the first click. Unlimited retention (zero) sorts above finite retention counts.
The restore-history Backup column compares `source_created_at` as timestamps,
newest first on the first click, with undated sources last in either direction.

| Component | Contents |
|---|---|
| `BackupSettingsSection` | Composes the tab. An intro; the **encryption banner** — `error-banner` with the specific problem when `encryption_key_problem` is set (evaluated first), `error-banner` ("Backups cannot run" with a server-configuration remedy) when no key is configured while `encryption_required` is true, configuration guidance (`warning-text`, polite `status`) when no key is configured while plaintext is permitted, `info-banner` (with the key fingerprint) when one is; urgent stale-backup errors precede the optional encryption note; the note remains before destinations and schedules; server restore/verification guidance sits immediately before the restore section; `StatCard`s for last successful / last failed backup and enabled destinations |
| `BackupDestinationsSection` | Destination table (name, type, target, credential mode, status) with **Edit**, **Test**, **Delete** (`ConfirmDialog`) in that order, and a `FormModal` form. The secret input is disabled, with the reason, when no encryption key is configured; blank on edit; a "remove the stored secret" switch appears only when one is stored; an info banner notes when environment credentials override the form. Kind is fixed on edit; Delete remains disabled while its operation is pending, including after confirmation dismissal |
| `BackupJobsSection` | **Back up now** opens an `xs` `FormModal` for scope, community and destination. Queueing the job closes the dialog and refreshes the Jobs list. The opener is disabled with a visible reason when the loaded status says creation is blocked (`isBackupCreationBlocked`: a rejected key, or no key while `encryption_required`); the API stays authoritative when the page is stale and its 409 `detail` stays visible in the form. The job table carries status and encryption badges, **Details** (completed) and **Download** (completed, local archives only); existing archive actions stay usable when creation is blocked. Polls every 3 s only while a job is queued or running, and refreshes the status query when work finishes. Delete-file actions remain disabled until their submitted operation settles |
| `BackupJobDetailsModal` | Archive name, location, size, SHA-256, encryption, timestamps, record count, per-community table, a warning when invoice PDFs were missing from storage, and a note when the archive is in object storage |
| `backupHelpers.ts` | Pure logic: `buildDestinationPayload`, `destinationTarget`, `readManifest`, `hasActiveJob`, `isBackupCreationBlocked`, `isDownloadable`, … |

`buildDestinationPayload` follows the API's secret contract: absent leaves a stored
secret alone, a typed value replaces it, `''` clears it (only on the explicit
switch, or when an S3 destination is switched to local). Fields belonging to the
other kind are sent empty.

Phase 3 adds `BackupRestoreSection` and `RestorePlanView` (§7.6). Phase 4 adds the
schedule editor and the health-panel card.

### 7.6 Restore a community (phase 3)

`BackupRestoreSection` is the last card of the `backup` tab.

| Part | Behaviour |
|---|---|
| Form | Pin the backup and community when requesting a preview. Any selection change, including automatic fallback, discards it permanently. Ignore late responses. Check the returned source, target, mode, job ID and plan community before offering confirmation. |
| `RestorePlanView` | Backup time and version; a table of each kind of data (`backup` vs `now`, the audit trail marked *never restored, only added to*); accounts relinked; a `warning-banner` naming accounts that would be left unlinked and one for PDFs already missing; the conflicts, each a `warning-banner` (*needs your confirmation*) or `error-banner` (*cannot be overridden*) |
| Confirm | Require a matching completed preview, no hard conflicts, consent to overridable losses and the current name (archived name for recreation). Replacement requires working backup encryption settings and an enabled safety destination, defaulting to the source or first enabled option. A fresh preview or automatic destination fallback resets consent. A definite rejection keeps the form unless the preview is stale. A lost response clears consent and directs the administrator to history before previewing again. |
| Outcome | Poll active jobs every 3 seconds, including across settings tabs after submission. Lock the selectors during a real restore. On a status error keep the accepted job and offer Retry for the same read. Show refusals and verification failures without claiming success. Refresh backups on failure with a safety job. On success refresh all queries and report the record count and safety copy even if the source leaves the list. |
| History | Refresh after each submission, including a discarded preview. Show when, community, backup taken, preview or restore (*forced* badge), status and failure reason. |

Pure logic in `backupHelpers.ts`: `canStartRestore`, `hardConflicts`,
`forceableConflicts`, `confirmationName`, `readPlan`, `restorableBackups`,
`communitiesIn`, `hasActiveRestore`. Types `RestoreJob`, `RestorePlan`,
`RestoreConflict`, `RestoreJobInput` in `types/api.ts`; `fetchRestoreJobs`,
`fetchRestoreJob`, `createRestoreJob` in `lib/api/backups.ts`; query keys
`backups.restores()` and `backups.restore(id)`. Strings under
`pages.backups.restore.*`, in all four locales. Restoring the whole instance is not
offered; the section says where it is done.

### 7.3 TypeScript types

**File:** `frontend/src/types/api.ts`

```typescript
export type BackupDestinationKind = 'local' | 's3'
/** Where an S3 destination's credentials come from, in order of precedence. */
export type BackupCredentialMode = 'environment' | 'stored' | 'instance_role'
export type BackupJobScope = 'instance' | 'zev'
export type BackupJobTrigger = 'manual' | 'scheduled' | 'pre_restore'
export type BackupJobStatus = 'queued' | 'running' | 'completed' | 'failed'

export interface BackupDestination {
    id: string
    name: string
    kind: BackupDestinationKind
    enabled: boolean
    path: string
    bucket: string
    prefix: string
    region: string
    endpoint_url: string
    access_key_id: string
    /** `''` disables server-side encryption for stores that lack it. */
    server_side_encryption: string
    credential_mode: BackupCredentialMode
    /** The secret is never returned; this reports whether one is stored. */
    has_secret_access_key: boolean
    created_at: string
    updated_at: string
}

export interface BackupDestinationInput {
    name: string
    kind: BackupDestinationKind
    enabled: boolean
    path: string
    bucket: string
    prefix: string
    region: string
    endpoint_url: string
    access_key_id: string
    server_side_encryption: string
    /** Absent leaves a stored secret untouched; `''` clears it. */
    secret_access_key?: string
}

export interface BackupManifestMedia {
    files: number
    bytes: number
    /** Referenced by the database but absent from storage, so not in the archive. */
    missing: string[]
    unsafe: string[]
}

export interface BackupManifestZev {
    id: string
    name: string
    counts: Record<string, number>
    media: BackupManifestMedia
}

export interface BackupManifest {
    kind: 'backup'
    format_version: number
    created_at: string
    instance_name: string
    openzev_version: string
    scope: BackupJobScope
    zev_id: string | null
    counts: Record<string, number>
    zevs: BackupManifestZev[]
    encryption: { algorithm: string; key_fingerprint: string } | null
    secret_fingerprints?: {
        credential_encryption_keys?: string[]
        mfa_encryption_keys?: string[]
        integration_encryption_keys?: string[]
        secret_key?: string
    }
}

export interface BackupJob {
    id: string
    scope: BackupJobScope
    zev_id: string | null
    zev_name: string
    trigger: BackupJobTrigger
    destination_id: string | null
    destination_name: string
    status: BackupJobStatus
    created_at: string
    started_at: string | null
    completed_at: string | null
    archive_name: string
    /** An absolute path, or `s3://bucket/key`. */
    archive_location: string
    archive_bytes: number | null
    archive_sha256: string
    encrypted: boolean
    encryption_key_fingerprint: string
    /** Empty until the job completes. */
    manifest_json: BackupManifest | Record<string, never>
    error_message: string
}

export interface BackupJobInput {
    scope: BackupJobScope
    zev_id?: string
    destination_id: string
}

export interface BackupStatus {
    /** Whether a usable encryption key is configured (not whether the last archive used it). */
    encrypted: boolean
    /** Whether the server refuses to create unencrypted backups. */
    encryption_required: boolean
    encryption_key_fingerprint: string
    /** Set when a key is configured but unusable, so it is not mistaken for "no key". */
    encryption_key_problem: string
    /** S3 credentials come from the server environment and override any stored ones. */
    environment_credentials: boolean
    destinations_enabled: number
    last_successful: BackupJob | null
    last_failed: BackupJob | null
    age_hours: number | null
}
```

Restore types (`RestoreJob`, `RestorePlan…`) arrive with phase 3.

### 7.4 API client and query keys

**File:** `frontend/src/lib/api/backups.ts`

| Function | Method | Endpoint |
|---|---|---|
| `fetchBackupDestinations()` | GET (all pages) | `/backups/destinations/` |
| `createBackupDestination(input)` | POST | `/backups/destinations/` |
| `updateBackupDestination(id, input)` | PATCH | `/backups/destinations/{id}/` |
| `deleteBackupDestination(id)` | DELETE | `/backups/destinations/{id}/` |
| `testBackupDestination(id)` | POST | `/backups/destinations/{id}/test/` |
| `fetchBackupJobs()` | GET | `/backups/jobs/` |
| `createBackupJob(input)` | POST | `/backups/jobs/` |
| `downloadBackupArtifact(id)` | GET (blob) | `/backups/jobs/{id}/download/` |
| `fetchBackupStatus()` | GET | `/backups/status/` |

**File:** `frontend/src/lib/api/queryKeys.ts`

```typescript
backups: {
    destinations: () => ['backups', 'destinations'] as const,
    jobs: () => ['backups', 'jobs'] as const,
    status: () => ['backups', 'status'] as const,
},
```

### 7.5 i18n

All strings under `pages.backups.*` (plus `adminSystemSettings.tabs.backup.label`) in
`frontend/src/i18n/locales/{de,en,fr,it}.ts`; no hardcoded user-facing text. Command
names are passed as a `{{command}}` placeholder so they are never translated.

### 7.7 Operating backups (phase 4)

| Part | Behaviour |
|---|---|
| `BackupScheduleSection` | Enable switch; *daily* / *weekly* (with a weekday); a 24-hour time (`CivilTimeInput`, not clearable, labelled with the server's time zone); the last run. **Save** is enabled only when the form is valid and differs from what is saved. While enabled: an `error-banner` naming the problem when the key is unusable, an `error-banner` that scheduled backups are blocked when no key is configured while `encryption_required` (never claiming it "will write unencrypted backups"), a `warning-banner` when no key is configured while plaintext is permitted, and another when no destination is enabled; a note that nothing runs unless the scheduler is |
| Stale banner (`BackupSettingsSection`) | An `error-banner` when `status.stale`: how many hours ago the last backup finished against the schedule's interval, or that none has yet |
| Destination form and table | *Keep the latest* (a number; blank or `0` keeps everything) and a *Keeps* column |
| Job list | A *Scheduled* / *Safety backup* badge; **Check** (disabled while a check runs; polling continues while `verifying`); an *Integrity* column (*Not checked*, *Checking…*, *Intact* + date, *Check failed* + reason); **Delete file** behind a `ConfirmDialog`; for a backup with no file, "File removed: beyond retention / expired" and no actions; the expiry of a safety backup |
| Restore section | Only backups whose file still exists are offered. A preview stays available; after a preview of an existing community, `isBackupCreationBlocked(status)` disables **Restore now** and shows an error when its required safety backup cannot be created. A deleted community can still be recreated without a safety backup. `openzev_restore --mode zev` checks the same creation policy before creating a job for a real restore of an existing community |
| `AdminSystemHealthPanel` | A *Backups* card: not set up (`unknown`), the last backup's time, *the schedule has fallen behind*, a blocked-creation message when a required key is absent or any configured key is rejected, the unencrypted note when plaintext creation is permitted, and a link to the backup tab; the grid is three columns wide. `backup_health()` and `/api/v1/auth/system-health/` expose `encrypted`, `encryption_required`, and boolean `encryption_key_problem` for this distinction |

Pure logic in `backupHelpers.ts`: `buildSchedulePayload` (a valid `HH:MM`; the weekday
only for weekly), `scheduleChanged`, `scheduleToForm`, `parseRetention`,
`verificationState`, `fileGone`, `hasFile`. Types `BackupSchedule`,
`BackupScheduleInput`, the new `BackupJob` and `BackupStatus` fields and
`SystemHealth.backups`; API `fetchBackupSchedule`, `updateBackupSchedule`,
`verifyBackupJob`, `deleteBackupArtifact`; query key `backups.schedule()`.

## 8. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Archives carry encrypted credentials, password hashes, participant addresses and invoice PDFs with scannable links | Critical | `BACKUP_ENCRYPTION_KEYS` (ADR 0024), required by default in production (`BACKUP_REQUIRE_ENCRYPTION`, default `not DEBUG`): a missing key refuses creation with a clear error, a rejected key always refuses; where plaintext is still permitted it is loud in CLI and UI, recorded per artifact, led with in the docs. TLS + SSE for S3. `clean()` forbids a local path inside `MEDIA_ROOT` |
| `BACKUP_ENCRYPTION_KEYS` lost | High — every encrypted archive is unrecoverable | Documented as a key to escrow; key list allows staged rotation; `backups.W001` distinguishes a schedule that cannot run (missing required key, rejected key) from one that would write unencrypted |
| Missing or unusable `MFA_ENCRYPTION_KEYS` on restore | High — some or all authenticator apps may stop working | Both modes try each TOTP secret and warn with a count. The secrets are restored unchanged, so setting the original keys later makes them readable |
| Per-ZEV restore destroys issued documents | High — `sent`/`paid` invoices and `ContractIssue` rows have legal retention | Refused by default, `force` required, recorded on the job and in the audit event |
| Restore interleaves with an invoice run | High | `select_for_update()` on the ZEV; refusal while a generation or export job for it is active |
| A backup nobody has restored | High | `verify` action; `--dry-run` on both restore modes; documented restore drill; staleness surfaced in health |
| Scale — millions of readings, multi-GB archives | High | Temp-file assembly, `iterator()` streaming, multipart upload; never `bytes` in memory |
| A long repeatable-read snapshot pins a connection and delays vacuum | Medium | Already flagged for the transfer exporter at the 2M-row scale; the backup runs off-request on a worker, and the schedule should target quiet hours |
| Corrupt or truncated archive passes as valid | Medium | Per-member SHA-256 in the manifest — ZIP CRC32 alone is too weak for an artifact that crosses a network and sits in a bucket for months — plus authenticated chunk ordering and a final-chunk flag |
| A model is added, or a model gains a file field, and silently stops being backed up | Medium | Fields cannot be forgotten (every concrete column is serialized). Whole models and file fields can, so `CoverageTests` fail until each is backed up or excluded with a reason |
| Restoring a backup can reinstate credentials and access links | Critical | Only a CLI instance restore imports account sign-in credentials. A per-ZEV restore protects relinked managing accounts but restores community tokens, links and encrypted source credentials. Review revocations made after the backup. |
| Sequence collision after an instance restore | Medium | Explicit sequence reconciliation for every integer-keyed model (§6.5 step 6), asserted by test |

## 9. Test plan

### Backend — `backend/backups/` (645 tests in the modules listed below)

| Module | Tests | Covers |
|---|---|---|
| `test_crypto.py` | 44 | Frozen OZBK1 and destination-secret fixtures, independent OZBK2 derivation and authentication, bounded reads, empty and short input, rejection of tampering and truncation, key rotation, creation policy and settings defaults. |
| `test_archive.py` | 57 | Snapshot names. `ArchiveShapeTests` — manifest, every section present, **timestamps keep their microseconds**, every line a serialized row, **primary keys preserved** (UUID and integer), FKs are real keys, a ZEV holds only its own rows, PDFs travel byte-exact under their own ZEV, contract PDFs base64 in-row, **rows whose ZEV was deleted are in the instance scope**, account refs, credentials travel, M2M excluded, no row of an excluded model, counts match rows, **no key material in the archive**. `ZevScopeTests`. `MediaTests` — missing PDF recorded not fatal, `..` and absolute names refused, a shared file stored once. `CoverageTests` — the registry closure. `DurabilityTests`. `SnapshotIsolationTests` (PostgreSQL only, a `TransactionTestCase`) — the build runs at REPEATABLE READ, and an import log a second connection renames mid-backup keeps its old name in the archive. `VerifyTests` — tampered member, missing member, injected member, disagreeing count, **transfer archive refused by kind**, unknown version, malformed manifest, not a zip, failure cap. `EncryptedArchiveTests`. `RoundTripTests` — deserializing the sections reproduces the rows with their keys |
| `test_destinations.py` | 45 | Local and S3 validation (**path inside `MEDIA_ROOT` refused**, `..` resolved first, half a credential pair); credential precedence; boto client construction (custom endpoint → path-style and relaxed checksums; instance role passes no keys); local storage (0600, no partial file on failure, atomic); S3 upload key/SSE/location; **provider errors become safe messages that never echo the response, and an unrecognised error code is named only if it is shaped like one**; persistence |
| `test_runner.py` | 37 | Recheck the destination before storage. Disable a destination while the archive is built. Completed job records location/size/checksum/manifest; stored archive verifies; encryption on/off; a rejected key fails the job with the reason; **required policy refuses a directly created job and one queued while valid without building or storing an archive** (failed status, timestamp, safe message, `backup.failed` audit, zero build/store calls); a valid key still succeeds when required; failures (missing destination, unwritable, **unexpected errors give a generic job message and logs preserve only the class and identifiers**, soft time limit); **a job runs once if delivered twice; a late completion does not resurrect a failed job**; audit events; **a broken audit write does not fail a completed backup**; S3 runner; the builder is handed a file, not a buffer; the work directory is empty afterwards |
| `test_api.py` | 61 | Lost broker acknowledgements. Verify S3 connection repairs. Read PUT metadata via OPTIONS without write locks. Protect local and S3 addresses, active safety destinations and downloads. Allow credential and policy changes. (phase 4: **a destination that still holds a backup file, or a running backup, cannot be deleted**; failed backups do not hold one; a safety or community backup does not make the instance look backed up.) **Every endpoint refuses anonymous, owner and participant callers**; destination CRUD; **the secret is never returned, never in the audit log**; absent/empty/new secret semantics; 202 with enqueue after commit; **broker outage → 503 and a failed job**; validation matrix; **creation refused by policy → 409** (`backup_encryption_required` for a missing required key, `backup_encryption_invalid` for a rejected key, both with useful detail and no job, enqueue or `backup.created`; valid key + required → 202; explicit optional plaintext → 202); list filters and limit; download streams, 409/410 cases, **a location outside the destination is never served**; status (including `encryption_required`) |
| `test_commands.py` | 26 | Stalled CLI job with a repurposed destination. `openzev_backup` (path, destination, zev by id or name, ambiguous name, refusal cases, warning on stderr when unencrypted, non-zero exit with a safe message on failure, needs no broker, audited as a management command; **a missing required key refuses both destination modes before a job exists; valid keys encrypt with the flag true; the unencrypted, encrypted and rejected-key cases pin the policy flag explicitly**) and `openzev_backup_verify` (good, encrypted, wrong key, corrupted, missing file) |
| `test_restore_instance.py` | 73 | Verify one-way email log compatibility and cover login cleanup and migration compatibility. Check recovery code use after restore and refuse unsafe recovery storage rollbacks. Check mixed credential keys. Restore rows, documents and audit history with new signing keys. Verify OZBK1 and restore both versions after key rotation. Verify plaintext under required encryption. Restore archives predating SDAT reception, require the current custody tables and refuse incompatible archives without recommending a downgrade that drops them. Reject unknown envelopes, incompatible schemas and corrupt archives before writes. Cover dry runs, `--force`, atomicity and post-restore inserts. Warn about unreadable authenticator secrets after a worker backup, a partial key rotation or with an unset or malformed key, and read them again once the original key is back. |
| `test_restore_zev.py` | 68 | Preserve other communities’ long email subjects. Refuse archives predating recovery code protection. Missing link key and retry. Rollback on publication failure. Recheck all forced losses including unlisted records. Recheck the preview target and need for a safety backup under lock. Scoped planning, shared bank balances, conflicts, rollback, account mapping and media. Recommend an isolated upgrade for backups predating invoice link cleanup. Preserve inbox access and revoked links across two scoped restores. Revoke restored MFA-issued analytics tokens. Restore a pre-reception archive and revoke the current SDAT mandate. Keep current grants, block live team links and discard archived links. |
| `test_restore_runner.py` | 34 | Refuse safety copies with unreadable revoked links. Timeout during the safety copy. Stop on an unpublished safety backup. The job lifecycle. A restore records its plan; **a safety backup of the damaged state is taken first, linked, and can undo the restore**; a dry run writes and backs up nothing; audited started/completed with what it did; **every earlier audit event unchanged**; a broken audit write does not undo a restore. A refused restore fails with its plan and takes no safety backup; `force` recorded and lets an overridable conflict through. A failing or missing safety destination stops before any write; **a safety backup refused by encryption policy stops the restore before any write** (safety job failed with no archive, community/database/media unchanged, bookkeeping kept); **a dry run needs no safety backup and gains no new key requirement, and neither does a real restore of a deleted community**; an explicit destination is used; **an unexpected error is generic on the row**; soft time limit; a missing file or deleted source row; **damaged-archive failures stored in the plan**; delivered twice runs once; **a late completion does not resurrect a failed job**. Sources: encrypted with and without its key, **S3 round trip through a fake client**, a local file standing in for the job. `fetch_from_destination`: **a location outside its destination is never followed** (local, traversal, other bucket or prefix), a provider error is a safe message |
| `test_boundary_backup.py` | 6 | Both modes restore pre-grid backups and clear grid data added later. Scoped restore keeps other communities intact. Reject merged deliveries and repeated batch timestamps. Purge and recover grid meter identities, profiles and both revisions. Refuse cross-ZEV identity conflicts in both directions. An off-grid timestamp rolls back scoped and instance writes. |
| `test_restore_api.py` | 35 | Concurrent deletion and admission. Lost broker acknowledgements. Concurrent admission from different archives, destination races and an older manifest name. Recheck source availability after validation. Bind previews to their requester, backup, target, name and existence. Read a disabled source, require an enabled safety target for replacement and stop if it is disabled after submission. **Every endpoint refuses anonymous, owner and participant callers**; dry run by default. Only replacement defaults to the source destination. Audited on the community; **naming the whole instance is a 400, not a downgrade**; validation matrix; another community's backup cannot restore this one; a missing safety destination is a 400 for a real restore only; **409 while a restore of that community is active or safety backup encryption is blocked**, with code and detail but no job, enqueue or audit event; previews and recreations still accepted without a key; broker outage → 503 and a failed job; list order, filter, limit; detail carries the plan; an API-created job runs end to end |
| `test_restore_zev_command.py` | 24 | Lost claim. Refuse a busy target. `--mode zev`: restore by id and by name with a safety backup written where told; recorded as a job and audited as a management command; a saved destination; **refused up front without a place for the safety backup or with a blocked encryption setting**, before creating a job; a deleted community named by id and a dry run need no safety backup key; unknown and ambiguous names; a safety path inside `MEDIA_ROOT` refused; S3 source; dry run prints the plan and changes nothing; **a dry run that would be refused exits non-zero**; each problem listed with whether `force` helps, and `--force` says it overrode; missing accounts warned; argument checks |
| `test_retention.py` | 49 | Purged communities, partial metadata, late policy changes, manual deletion, reader claims and active safety copies. **Retention:** nothing deleted unless switched on; the newest N kept per destination; the row outlives its file and says why; **the newest is never deleted, even at one**; **each kind counted separately** so a community backup cannot evict the instance backup; **safety backups never counted**; failed/running jobs ignored; destinations independent; **a backup a restore or a check is reading is not deleted**; dry run deletes nothing; audited with reason and location. **Expiry:** a safety backup gets one, no other does, `0` days disables it, an expired one goes and an unexpired one does not, **one on an ad-hoc `--path` or with its destination deleted is left alone without an error**. **Robustness:** a file already gone is recorded as deleted; a missing destination raises and leaves the row; **one unreachable destination does not stop the others**; an unexpected error is contained and counted; a broken audit write does not undo a deletion. **Storage guards:** a location outside its destination, a traversal, another bucket or prefix are never followed; S3 delete; provider errors are safe messages. **With backups:** **retention runs after the new backup exists, never before**; the start-of-run sweep only expires and recovers; a failing sweep never fails the backup. **Stalled jobs:** running past the limit, queued for hours, restores too, dead verification claims, dry run. The `openzev_backup_sweep` command |
| `test_schedule.py` | 32 | Destination changes during scheduling. Reads as off before anything is saved; saving creates the periodic task; weekly and its interval; a second save edits the one task; shared crontabs; **a save notifies beat**. Scheduled run: one instance backup per enabled destination, **a busy destination skipped**, a community backup in flight does not block, nowhere to write, **a broker outage fails the row visibly**; **a scheduled job reaches the guarded runner and fails safely without an artifact when required keys are missing**. API: **every endpoint refuses anonymous, owner and participant callers**, defaults, save, validation, **audited as governance with a diff**, the status reports the schedule and staleness. **`backups.W001`:** missing required keys / missing optional keys / rejected keys each worded to match, silent with a key / disabled / without `--database`, wired into `check`, tolerant of an unmigrated database |
| `test_verify.py` | 33 | An intact backup is recorded; **a file that rotted at rest fails on the recorded checksum**; a right-checksum, wrong-content file lists what is wrong (capped, "and N more"); not a zip; missing file; encrypted with and without the key; **an unexpected error is generic on the row**; no claim, nothing runs; **a result never overwrites a claim someone else holds**; no copy left behind; audited either way. Claim: one check at a time, none for an unfinished backup or a deleted file. API: 202, 409 while running / without a file, 503 releases the claim, the result on the job, 404. **Delete file:** deletes, keeps the row, audits who; a deleted backup can no longer be downloaded, verified, deleted or restored from; **not while a restore or a check uses it**; 502 with a safe message; **a destination can be deleted only once its files are gone**; owners and participants refused. Retention setting: default, set and audited, bounds, on create |
| `test_health.py` | 21 | **Staleness:** never without a schedule, fresh within twice the interval, **one missed run tolerated and two not**, the weekly yardstick, never-run is stale, disabled is not, **a safety or community backup does not freshen it**. **Status mapping:** not set up is `unknown`, unused is `degraded`, recent success `ok`, **a failure after the last success `degraded`**, an old failure forgiven, encryption policy and invalid-key state reported. The health endpoint carries the probe, **names no destination or path**, and a failing probe degrades to `unknown` |

The mutation checks run while building this (removing the traversal guard, the
final-chunk flag, the admin permission, the `MEDIA_ROOT` guard) each turned the
suite red.

Mutation checks run while building phase 4 — each turned the suite red: retention keeping
one fewer, restores not protecting their source backup, kinds not counted separately,
safety backups counted, retention running before the backup, the storage delete guard
removed, staleness measured against one interval instead of two, the destination-delete
refusal removed, dead verification claims not cleared, a failure after a success
ignored, the safety-backup expiry not set, the checksum comparison skipped in verify; on
the frontend a deleted file still downloadable or restorable, the weekday sent for a
daily schedule, the stale banner, deleting without asking, the health card ignoring
staleness.

Mutation checks run while building phase 3 — each turned the suite red: the community
row deleted instead of updated, the audit trail restored too, accounts not relinked,
no re-check under the lock, hard conflicts overridable by `force`, sent invoices not
protected, orphaned contracts not replaced, the constraint check removed, the row lock
removed (caught only by the lock test, since SQLite ignores locks); on the frontend the
hard-conflict guard, the `force` requirement, the typed-name requirement, the cache
refresh after a restore and the blocked state.

Mutation checks run while building phase 2 — each turned the suite red: timestamps not
preserved, the section allow-list off, files not removed on rollback, an existing file
not replaced, unreferenced media allowed, the empty-instance guard off, the constraint
check removed.

#### Verification notes (phase 2, real PostgreSQL)

When phase 2 was built, the test suite ran on SQLite only, which has no sequences to
reset, and PostgreSQL refused the archive writer's `SET TRANSACTION ISOLATION LEVEL`
inside a `TestCase` transaction. CI now runs the whole suite on PostgreSQL too: the
writer leaves the level alone inside a `TestCase` (§6.3 step 3), and
`SnapshotIsolationTests` covers the snapshot. The parts that only PostgreSQL could show
were verified end to end on two scratch
databases in the dev stack: `seed_demo` (2 communities, 84,000 readings, 21 invoices,
5 PDFs attached), an **encrypted** `openzev_backup` (3.0 MB), then `migrate` on an
empty database and `openzev_restore`.

- 84,271 records restored in about 11 s including decryption; a wrong key is refused
  naming the fingerprint.
- An `md5` over every row of every backed-up table matched between the two databases
  — the only difference being the audit events the two commands themselves add, and
  the non-backup events matched too. The 5 PDFs matched by SHA-256.
- **Without** the sequence reset, the first `User.objects.create_user` after the
  restore raised `duplicate key value violates unique constraint "accounts_user_pkey"`;
  with it, the new user got id 6 after a restored maximum of 5.
- A populated instance was refused without `--force`; `--dry-run --force` reported the
  84,272 rows it would replace; `--force` replaced them in about 12 s and removed a
  user the backup did not contain.
- Not verified against a real object store: the S3 source is tested with a fake client
  only (as is the S3 destination from phase 1).

#### Verification notes (phase 3, real PostgreSQL)

Two scratch databases again (dev data untouched, dropped afterwards): `seed_demo`,
an **encrypted** instance backup, then damage to one community — renamed, its
63,264 readings deleted, and a **paid** invoice added that the backup never saw.
A checksum was taken of that community's rows, of every other backed-up row, and of
the audit rows that existed before, so the comparison is exact.

- **Preview** listed the plan and the paid invoice as *needs `--force`*, and exited
  non-zero. A real run without a safety destination was refused up front; with one
  but without `--force`, refused with the same problem, and **no safety backup was
  written**.
- **`--force` restore**: 63,428 records in about 22 s including verification and the
  safety backup. The community's rows were **checksum-identical to before the
  damage**, **every other table identical**, and **the 12 audit rows that existed
  before identical** (the trail then only grew).
- **Undo**: restoring from the safety backup returned the damaged state — the paid
  invoice, the rename and the missing readings.
- **Recreation**: with the community deleted outright (22 audit events and one
  issued contract left orphaned with no community), a restore by id needed no safety
  backup, recreated it **checksum-identical**, relinked the orphaned contract, and
  left the 22 audit events as they were.
- Not verified against a real object store, as before; not measured beyond ~63k rows
  per community; the row lock itself is taken (asserted) but no *concurrent* writer
  was tried against it.

#### Verification notes (phase 4, real PostgreSQL)

A scratch database again (dev data untouched apart from what is listed under the UI
check below), `seed_demo`, and `.delay()` mocked so the shared broker handed nothing to
the dev worker.

- **The schedule** saved as a `PeriodicTask` and `CrontabSchedule` in `Europe/Zurich`;
  **beat was notified** (`PeriodicTasks.last_change` moved); a real `DatabaseScheduler`
  **loaded the entry** when it was due within the coming minute, showed the right task
  and next run, and **dropped it when the schedule was disabled**. (It does not list a
  daily 02:00 task at other times: the scheduler loads crontab tasks only shortly
  before they are due — the same reason `celery.backend_cleanup` is absent then.)
- **Retention 2, four scheduled runs**: the files on disk went 1, 2, 2, 2; the four rows
  stayed, two marked `retention`.
- **Verify** returned *Intact: 29 files, 84,278 records*; after a byte-level corruption
  it failed on *the stored file does not match the checksum recorded when it was
  written*. **Health** was `ok` and fresh, then `degraded` and stale at 60 h on a daily
  schedule. A `running` job started five hours earlier was failed by the sweep.
- **A per-ZEV restore's safety backup expired**: 30 days ahead; forced into the past,
  `openzev_backup_sweep --dry-run` named it and left the file, the real sweep deleted
  it, and the row stayed (`completed`, reason `expired`, `artifact_available: false`).
- **`manage.py check --database default`** reported `backups.W001` for a schedule with
  no key (worded for the policy/key state: cannot-run when required, unencrypted
  otherwise, unusable key called out).
- **A bug found by doing this**: a safety backup written with `--path` has no saved
  destination, so the sweep could not resolve where its file may live and errored on it
  every hour. Such a backup now gets no expiry and the sweep skips anything without a
  destination (deviation 26). Regression tests cover both.
- **UI in the dev stack** at 1280 px and 400 px, driven through the worker: the
  schedule card, the job list with **Check** (a real check ran, and its result appeared
  on the row), the file-removed history row, and the health card; no console errors,
  no horizontal overflow. The throwaway admin, destination, jobs, audit events and
  periodic task were removed afterwards. Two of my clicks and one snippet landed on a
  backup that belonged to someone else on that instance (a real S3 destination): a
  read-only check was run against it and recorded on its row; the row and the two audit
  events were reset.
- Not verified against a real object store, as before; the beat process itself was not
  left running to watch a schedule fire.

### Frontend (148 dedicated backup tests, phases 1, 3 and 4 plus fail-closed encryption policy and status recovery)

- `tests/backup-helpers.test.ts` (17) — the payload contract: a blank edit never
  wipes a secret, a clear is explicit, switching kind clears the other kind's
  fields; target formatting; manifest reading; polling and download rules.
- `tests/backup-settings-section.test.ts` (44) — action focus during pending destination tests and backup checks; natural destination-name and unlimited-retention sorting; chronological start-time sorting across daylight-saving changes; status and integrity priority sorting; independent destination,
  schedule, job and restore access during status loading/failure; status retry,
  cached refetch failure, and the encryption banner in its four states
  (encrypted; plaintext warning where permitted, including non-stale and stale ordering cases; "cannot run"
  where required; rejected key evaluated first); the restore notice (server command for an instance, single-community restore not yet in the app); destination list and empty state;
  secret field disabled without a key; environment-credentials notice; create
  payload; server validation shown inside the form; start-backup rules (blocked
  create disabled with a visible reason, rejected key keeps archive actions
  (download, check, details) enabled and working, stale-page 409 detail shown); job list
  (download only for local archives, unencrypted badge, failed reason, details);
  failed section loads (jobs and destinations, the schedule, past restores) say
  what failed with a retry instead of an empty list or a lasting skeleton, and
  recover on retry.
- `tests/backup-restore-helpers.test.ts` (10) — `canStartRestore` (clean, needs `force`, **never past a hard conflict**), the name to type, reading a plan, choosing a backup and community, polling.
- `tests/backup-restore-section.test.ts` (41) — lost responses, rejected submissions and stale confirmations, late and mismatched responses, refreshed lists, preview detail failures, automatic polling and manual retry after an accepted restore, immediate completion or refusal, results after list rollover, confirmation resets and disabled sources. Covers no backup, communities follow the chosen backup, the whole instance never offered; **a preview is a dry run** and remains available when safety-backup encryption blocks a real restore; a deleted community can still be recreated; unlinked accounts named; a refusal shows the reason, the conflicts and no way forward; damaged-archive failures listed; **apply needs the exact name** (case matters); the request carries the safety destination, no `force` unless asked; a chosen destination; none for a community that no longer exists; **`force` required for overridable conflicts and absent for hard ones**; a finished restore reports and refreshes every cache; changing the community resets the flow; history with failed-first status sorting and chronological start-time and source-backup sorting across UTC offsets, undated sources last.
- `tests/backup-operate-helpers.test.ts` (12) — the schedule form (HH:MM with leading zeros, the request, **the weekday only for weekly**, invalid times refused, a change reported only when the server would store a difference), retention parsing (blank/zero/negative/junk keep everything) and its place in the payload, the four verification states, a finished backup without a file, polling while a check runs.
- `tests/backup-operate.test.ts` (24) — the schedule (shows what is saved, **Save disabled until something changes**, the request and status refresh, the weekday only when weekly, an invalid time cannot be saved, the unencrypted / blocked / key-problem warnings each honest — a blocked schedule never claims unencrypted writes — and the no-destination warning, the server's error); the stale banner (and the never-run wording, and absent when current); **Check** (queued, disabled while running, results and the reason a check failed); **Delete file asks first and does nothing on no**; a deleted backup is history with no actions; trigger badges and expiry; a deleted backup is not offered for restore; retention listed and sent.

- `tests/system-health-backups.test.ts` (7 backup cases) — the health card: not set up is a state, the last backup and the link, **degraded when the schedule has fallen behind**, never-run, the unencrypted note only when set up, and blocked-creation wording for a missing required key or rejected key.
- `tests/system-settings-tabs.test.ts` — `?tab=backup` opens the section.
  Keep a submitted restore mounted across tab switches.
- Checks: `npm run build`, `npm run lint`, `npm run lint:style`,
  `node ../scripts/check-frontend-hex.mjs`, and the dead-i18n-key and locale-parity
  tests.
- Verified in the running dev stack at 1280 px and 400 px against a real backup on
  PostgreSQL: no console errors, no horizontal overflow.

### Acceptance criteria

- [x] A backup runs to local and/or S3-compatible storage, with a SHA-256 manifest, encrypted whenever `BACKUP_ENCRYPTION_KEYS` is set *(manually, from cron, and from the built-in schedule)*; with no usable key while `BACKUP_REQUIRE_ENCRYPTION` is true (the production default) creation is refused before any archive is built, through every path including scheduled jobs and safety backups
- [x] With no key set and `BACKUP_REQUIRE_ENCRYPTION=False`, the backup still runs and both the CLI and the admin UI say the archive is unencrypted; where required, the CLI, API (409), runner and UI say backups cannot run and how to fix it
- [x] A destination secret stored in the database is encrypted at rest, never serialized, and overridden by environment credentials
- [x] A fresh install restores to a working instance from a backup alone — accounts, settings, templates, dynamic price series, invoice PDFs, issued contracts and the audit trail all present and linked, with primary keys preserved
- [x] An existing install restores one ZEV to its backed-up state without touching other ZEVs, any account row, or any existing audit row — and the restore itself appears in the log
- [x] Both restore modes support `--dry-run` / `dry_run` reporting exactly what would change
- [x] Restore refuses on schema mismatch, checksum failure, wrong archive `kind`, and (without `force`) on dropping `sent`/`paid` invoices or contract issues
- [x] Instance restore warns about unreadable authenticator secrets even when the backup lists no MFA key fingerprints
- [x] "Last successful backup" is visible to admins and goes stale loudly
- [x] The registry coverage tests pass, so a new model or file field cannot silently stop being backed up (this replaces the field-level parity test; see *Deviations*)
- [x] User-guide chapter written, including a restore drill; the `12-troubleshooting.md` snippet is replaced 
- [x] `ROADMAP.md` updated

## Supplementary energy data (2026-10)

The ZEV registry section `supplementary` holds `SupplementarySource` (before) and
`SupplementaryReading`. Sources travel as they are, with the credential as ciphertext under
`INTEGRATION_ENCRYPTION_KEYS`; the key never enters an archive. The manifest records
`secret_fingerprints.integration_encryption_keys`, and a restore warns when a source was encrypted
under a key the target lacks: those sources become `reconnect_required` at their first sync
([2026-10-supplementary-energy-data.md](2026-10-supplementary-energy-data.md) §6.6, ADR 0031).

Meter conflict preflight compares the restored primary and secondary identities
against both columns in other communities. The commit path repeats preflight
under the identity lock, then revalidates restored points after raw
serialization writes. A cross-column collision cannot be forced; the restore
rolls back. `ConflictTests.test_a_restored_primary_cannot_collide_with_another_zevs_secondary`
covers dry-run refusal and unchanged live data.
