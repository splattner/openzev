# ADR 0024: Backup artifacts are encrypted under a dedicated key, required by default in production

- Status: Accepted
- Date: 2026-09-21
- Revised: 2026-09-23 — encryption is now required by default in production (see below); the opt-out remains.
- Revised: 2026-12-12 — new encrypted archives use a per-archive key (OZBK2). OZBK1 remains readable.
- Revised: 2026-12-24 — instance restore checks each archived authenticator secret.
- Amended by [ADR 0066](0066-stored-credentials.md) for OAuth and reusable links.

## Context

A backup archive ([ADR 0023](0023-backup-archives-preserve-keys.md)) is the most
sensitive artifact the platform produces. It contains, in one file:

- OAuth client secrets and reusable links, now encrypted under a separate key ([ADR 0066](0066-stored-credentials.md))
- Every `User` password hash, `ApiKey` hash and `MfaRecoveryCode` hash
- Every `TotpDevice.secret_encrypted` — Fernet ciphertext, safe only while
  `MFA_ENCRYPTION_KEYS` stays out of the archive ([ADR 0021](0021-mfa-secret-encryption-key.md))
- Full participant PII: names, postal addresses, email addresses, consumption
  profiles at 15-minute resolution
- Every generated invoice PDF and every issued participation contract

Unlike the artifacts the platform already writes, a backup is *designed to leave
the instance*: copied to an operator's laptop, pushed to an S3 bucket, retained
for months. Media-storage access control stops protecting it the moment it is
uploaded.

Two existing key mechanisms could plausibly be reused. `SECRET_KEY` is Django's
signing key, used for sessions and tokens; ADR 0021 already rejected overloading
it for encryption at rest, because rotating it signs everyone out and cannot be
staged. `MFA_ENCRYPTION_KEYS` is a purpose-built Fernet key list with
`MultiFernet` rotation — but it protects TOTP secrets *inside* the database, and
its ciphertext is one of the things a backup carries.

## Decision

Backup artifacts are encrypted under **`BACKUP_ENCRYPTION_KEYS`**: a dedicated,
rotatable key list, separate from both `SECRET_KEY` and
`MFA_ENCRYPTION_KEYS`.

- **Separate from `MFA_ENCRYPTION_KEYS`.** Different blast radius and different
  lifetime. A key that has been copied to a backup host, a CI runner and an
  operator's password manager must not also be the key that decrypts every TOTP
  secret in the live database. Rotating one must not force re-encrypting the
  other.
- **A list, like the MFA keys.** The first entry encrypts; every entry can
  decrypt. This gives the same staged rotation `accounts/mfa_crypto.py` already
  implements — add the new key, take fresh backups, retire the old key once no
  retained archive or stored destination secret still needs it.
- **Required by default in production, still escapable on purpose.**
  `BACKUP_REQUIRE_ENCRYPTION` defaults to `not DEBUG`: a production instance
  (`DEBUG=False`) refuses to create a new backup when no usable key is
  configured — through the app, the command line, scheduled jobs, direct runner
  calls and pre-restore safety backups. A development instance stays
  permissive by default, and an explicit environment value wins in either
  environment, so an operator who deliberately supplies protection elsewhere keeps
  one documented opt-out (`BACKUP_REQUIRE_ENCRYPTION=False`, scoping it to a
  single command for a one-off run).
- **The unencrypted path, where permitted, is loud, not quiet.** The management command prints a
  warning, the admin UI marks the destination as unencrypted, `BackupJob.encrypted`
  records it per artifact, and the user guide leads with what an unencrypted
  archive contains. "Optional" must never read as "fine by default".
- **The key is never in the archive, and neither is any other instance secret.**
  The manifest records **fingerprints** (the first 16 hex characters of SHA-256)
  for `SECRET_KEY` and the MFA and integration keys of the process that made the
  backup. The Helm worker has no `MFA_ENCRYPTION_KEYS`, so its backups list no MFA
  fingerprints, and after a partial rotation a match may cover only some devices.
  Instance restore therefore tries to decrypt each TOTP secret instead. A
  fingerprint identifies a key; it does not help recover one.
- **Chunked AES-256-GCM.** Fernet requires the entire message in memory to
  encrypt or decrypt, which is unusable for a multi-gigabyte archive. Encrypt
  the stream after ZIP assembly. Manifest checksums describe the plaintext
  members, so verification decrypts the archive first.
- **A fresh key per archive.** After about 77,000 OZBK1 backups under one key,
  independently sampled 32-bit prefixes have a roughly 50% chance of at least
  one collision. That repeats GCM nonces at matching chunk positions.
  OZBK2 draws a fresh 32-byte salt for each backup and
  derives its AES key with HKDF-SHA256 and the dedicated
  `openzev-backup-archive-v2` label. The nonce counter can then start at zero
  in each archive. Every chunk authenticates the version, framed header
  (including the salt), counter, final flag and frame length. The
  [envelope specification](../specs/2026-09-backup-and-restore.md#62-encryption-envelope)
  defines both versions. Only the OZBK1 reader uses the original archive key
  derivation and nonce prefix.

## Consequences

Positive:

- An archive that leaks from a bucket, a laptop or a retired disk is ciphertext,
  provided a key was configured.
- Rotation is staged and independent: a compromised backup key is replaced without
  touching logins, sessions or TOTP enrolment.
- Dry runs and restores warn how many TOTP secrets are unreadable. The restore
  proceeds because recovery codes and an administrator reset remain
  ([ADR 0021](0021-mfa-secret-encryption-key.md)).
- Chunked GCM means encryption costs bounded memory regardless of archive size,
  and a corrupted chunk is detected at that chunk rather than after streaming the
  whole file.

Trade-offs:

- **One more backup-critical secret.** Losing `BACKUP_ENCRYPTION_KEYS` makes every
  encrypted archive unrecoverable — a worse outcome than losing
  `MFA_ENCRYPTION_KEYS`, which costs TOTP enrolment but not the data. The user
  guide must treat it as a key to escrow, not a key to generate and forget.
- **Requiring by default can still leave an instance without new backups.**
  An operator who never provisions a key gets refused runs instead of plaintext
  ones. This is the intended trade: a refused backup is visible (a failed job,
  a 409, a UI banner saying backups cannot run, `backups.W001`) while a quiet
  plaintext archive in a bucket is not — and the documented opt-out covers the
  deliberate cases. What is *not* kept is the old silent default, where omitting
  a variable changed the security property of every future archive.
- **Hand-rolled chunk framing.** Small, but it is envelope code that must be got
  right: nonce uniqueness per chunk, authenticated chunk ordering, and a final
  chunk marker so truncation cannot pass verification.
- **Verification requires the key.** An operator cannot check an encrypted
  archive's integrity without being able to decrypt it.
- **Rollback requires planning.** An OZBK1-only release cannot verify or
  restore OZBK2. Keep a verified pre-upgrade backup outside automatic retention
  through the rollback window and upgrade recovery tooling with the writers.
  Existing archives keep their original protection. The configured keys,
  fingerprints and derivation for stored destination secrets stay unchanged.

## Alternatives considered

1. **Reuse `MFA_ENCRYPTION_KEYS`.**
   - No new secret to provision, and the `MultiFernet` plumbing already exists.
   - Rejected: it puts the key that protects live TOTP secrets onto every host
     that handles backups, and couples two rotation schedules that have nothing to
     do with each other. ADR 0021's reasoning against overloading `SECRET_KEY`
     applies again here.

2. **Mandatory encryption.**
   - Removes the insecure path entirely.
   - Rejected: a backup that refuses to run is not safer than an unencrypted one.
     The realistic outcome is an operator who postpones backups until "later",
     which is the failure this feature exists to prevent.
   - Update 2026-09-23: revisited and partly adopted — encryption is now required
     *by default* (`BACKUP_REQUIRE_ENCRYPTION`, default `not DEBUG`), which
     closed the remote-destination question the same way for every destination.
     The full alternative (no opt-out at all) stays rejected: a deliberate,
     documented plaintext run remains possible through the one setting, so an
     operator who protects the output elsewhere is not forced through key
     provisioning to get any backup at all.

3. **Delegate to storage-side encryption only (S3 SSE, encrypted volumes).**
   - Zero application code, and operators running on managed object storage get it
     free.
   - Rejected as the only mechanism: it protects the bytes at rest in *that* store
     and nowhere else — not the copy downloaded through the admin UI, not the file
     on the operator's laptop, not the artifact staged in `MEDIA_ROOT` before
     upload. SSE is still required for S3 destinations, as defence in depth.

4. **age or GPG as an external tool.**
   - Well-reviewed formats, streaming, standard key management and no envelope
     code to write.
   - Rejected for the default path: it adds a runtime binary to the backend and
     worker images and to every deployment shape, for an envelope this codebase
     can express in a few dozen lines against `cryptography`, which is already a
     direct dependency. Worth revisiting if key management grows beyond a key
     list — an `age` recipient per operator is a better story than a shared
     symmetric key.

## Notes

- Key generation for the docs: `python -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"`.
- `BACKUP_ENCRYPTION_KEYS` is read with `env.list(...)`, matching
  `MFA_ENCRYPTION_KEYS` in `backend/config/settings.py`.
- Destination credentials (S3 access keys) are a different secret with a different
  lifetime and are not covered here; their storage rules are in
  [SPEC-2026-09-backup-and-restore](../specs/2026-09-backup-and-restore.md) §4.2.
- A Django system check distinguishes an enabled schedule with missing required
  keys, missing optional keys, and rejected keys (`backups.W001`, in
  `backups/checks.py`). It is tagged `database`,
  since the schedule lives in the database, so it runs under `manage.py check
  --database default` and not in an ordinary `check`.
- Whether a *remote* destination should refuse to run without a key was closed
  2026-09-23: `BACKUP_REQUIRE_ENCRYPTION` (default `not DEBUG`) refuses creation
  for every destination kind unless explicitly opted out.
