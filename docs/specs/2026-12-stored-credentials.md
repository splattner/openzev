# Stored OAuth and link credentials

- Spec ID: SPEC-2026-12-stored-credentials
- Status: Completed
- Scope: Major
- Type: Change
- Created: 2026-12-27
- Related decision: [ADR 0066](../adr/0066-stored-credentials.md)
- Impacted areas: backend, worker, admin console, participants, backups, deployment and guides

## 1. Scope and threat model

Protect the database and logical credential records in backups against
read-only disclosure. Maintain the existing URL formats, sign-in, scope,
delivery, revocation and expiry rules. Signed password reset and email change
links have no stored bearer. Recovery codes and transient provider verifiers
are outside this change. Mail, printed copies and PDFs containing QR codes
remain sensitive. Restrict and encrypt document storage and backups. A party
with runtime or database write access can still affect authentication.

## 2. One-time credentials

| Model | Stored digest | Issued value | Validity |
|---|---|---|---|
| `accounts.EmailVerificationToken` | `token_hash` | `token_urlsafe(48)` | signup 24 hours, invitation 7 days |
| `accounts.MagicLinkToken` | `token_hash` | `token_urlsafe(32)` | 15 minutes |
| `accounts.OAuthState` | `state_hash` | `token_urlsafe(32)` | 10 minutes, separate browser binding required |
| `accounts.OAuthExchangeCode` | `code_hash` | `token_urlsafe(32)` | 60 seconds |

Each column is a non-editable, unique, indexed `CharField(64)`. Set the
`token`, `state` or `code` constructor property to retain the value only on the
issuing instance for immediate delivery. The setter stores the lowercase
SHA-256 hex digest of the UTF-8 value via `accounts.api_keys.hash_secret`.
Only random high-entropy inputs qualify for this fast lookup. Hash the
presented input for every lookup, including under the existing user lock.
Never accept the digest itself as a fallback. Reject non-ASCII OAuth states
and email tokens or inputs longer than 64 characters before hashing. Consume
the browser-bound OAuth attempt before provider I/O. Use the original
mail reservation, send, retirement and transaction boundaries. No one-time
credential enters a logical backup.

## 3. Reusable credentials

`accounts.stored_credentials` uses a comma-separated independent list of
canonical Fernet keys in `CREDENTIAL_ENCRYPTION_KEYS` (default empty).
Trim surrounding whitespace. Reject empty or malformed entries anywhere in
the list and exact reuse of configured
Django, JWT, MFA, integration or backup keys. The first key encrypts and
all can decrypt. Store the ASCII Fernet token in a non-editable `TextField`.
The authenticated plaintext is compact JSON `[1, model_label, target]` with
ASCII escapes, a NUL byte and the UTF-8 secret. Require an exact context
prefix after authentication. The property decrypts on demand.

| Model | Column | Target array | Use |
|---|---|---|---|
| `accounts.OAuthProvider` | `client_secret_encrypted`, blank allowed | name, client ID, token URL | `client_secret` for provider exchange |
| `zev.ParticipantOnboardingToken` | `secret_encrypted` | string PK, string participant ID, prefix | `secret` for copying, emailing and checking the same link |
| `invoices.InvoiceAccessToken` | `secret_encrypted` | string PK, string invoice ID, prefix | `secret` for QR reprints and checks |
| `installation_reporting.ReportingState` | `secret_ciphertext`, blank allowed | installation ID, destination | Collector credential and unconfirmed invitation ([reporting pilot §5.3](2026-12-installation-reporting-pilot.md#53-secret-storage)) |

Preserve blank provider rows. Admin create requires a nonblank secret (up to
500 characters). Lock the row during updates, retain a blank or omitted
secret and re-encrypt for a changed destination. The admin form warns when a
changed token URL will receive the saved secret. An omitted redirect URL on
PATCH preserves the current value. Allow explicit replacement
of an unreadable secret with a working key. Report presence from ciphertext
without decrypting and audit only the rotation flag for the secret.
For reusable links, look up by prefix and compare bytes in constant time.
Retain independent eligibility, expiry, revocation and usage checks.

## 4. Failures and recovery

- `accounts.W003` warns about missing or invalid configuration. The admin
  health probe reports `unknown` for missing, `degraded` for invalid and
  `ok` for valid configuration. Neither checks which rows the keys can open.
- Authenticated provider or onboarding operations that require an unavailable
  credential fail with HTTP 503 and `credentials_unavailable`. The OAuth
  callback redirects with `token_exchange_failed` before contacting the
  provider. Public links keep the usual invalid-link response. Revocation
  remains available. PDF delivery can omit the QR without replacing the token.
- A missing onboarding email address remains a validation error. If delivery
  fails after commit, return 503 and `onboarding_delivery_failed`. Refresh
  the participant’s link status without automatically sending again.
- Keep keys, hashes, ciphertext, bearer URLs and mail content out of logs
  and audit events. Runtime errors distinguish `credential_key_missing`,
  `credential_key_invalid` and `credential_unreadable`. Authorized copy
  and delivery responses retain their original values.
- `rotate_credential_key --check-only` validates configuration and reads
  every credential without row locks or writes. On failure exit nonzero.
  For a usable ring, list unreadable rows by model and PK on operator stderr
  with the parent ID for links. Emit one aggregate error event.
- Rotation locks rows by PK in provider, onboarding, invoice and installation
  reporting order and updates only ciphertext in batches of 500. Record model counts under
  `auth.credential_key_rotated` on `accounts.CredentialKeyring`. Commit all
  changes and the audit together. Never change printed or emailed values.
- `retire_unreadable_link` requires explicit confirmation, a valid keyring
  and one unreadable link UUID. Lock it, retain its prefix and existing
  revocation time or revoke now, then seal an empty unusable secret. Audit
  `auth.unreadable_link_retired` in the owning community with model, PK and
  invoice or participant ID. Roll back on audit failure.
- Instance and community restores, including previews, require all credential
  migrations and their prerequisites. Authenticate each included credential
  even if revoked. Check live links during community safety backup before
  publication and replacement. Any failure blocks restore even with `--force`.
  Report at most five missing manifest fingerprints as recovery hints.
  Ordinary archive creation and integrity verification can succeed without
  these keys. Restores preserve ciphertext and may require rotation afterwards.

## 5. Migration dependencies and integration

| Migration | Depends on |
|---|---|
| `accounts.0037_protect_login_credentials` | `accounts.0034_initial_password_deadline`, `invoices.0040_one_unrevoked_access_token_per_invoice`, `zev.0053_zev_tariff_overview_note` |
| `invoices.0041_encrypt_invoice_links` | `invoices.0040_one_unrevoked_access_token_per_invoice`, `accounts.0037_protect_login_credentials` |
| `zev.0054_encrypt_onboarding_links` | `zev.0053_zev_tariff_overview_note`, `accounts.0037_protect_login_credentials` |

The first migration checks the shared keyring before any credential schema
change if a nonblank provider secret or any reusable link exists. Each atomic
migration uses historical models and the stable `accounts.credential_v1`
format. Convert every row, including expired, consumed and revoked rows, in
PK order in batches of 500. Finish DDL before data writes. Keep the restore
prerequisites and migration tests in sync with the graph.

Stop all writers for the upgrade. Never mix old and new versions. Populated
tables refuse reverse migration. Roll back with a verified native database
and matching media copy because logical backups omit pending signup and
invitation records. Follow the [operator guide](../user-guide/18-backups.md#protecting-oauth-and-reusable-links)
for deployment, rotation, recovery and disposal of old plaintext copies.

## 6. Evidence and references

The tests in `accounts/test_stored_credentials.py` cover upgrades,
one-time use, failure modes, redaction, destination binding, revocation and
rotation. The account, invitation and invoice tests use outbound links.
`installation_reporting/test_recovery.py` covers the reporting secret.
Restore tests cover mixed keys, historical schemas and both scopes.

The storage and rotation controls relate to [ASVS 5.0.0 V13.3](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x22-V13-Configuration.md)
and [V14](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x23-V14-Data-Protection.md).
Full secret management also depends on the deployment’s key store and access
controls. See OWASP guidance on [cryptographic storage](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html),
[secret management](https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html)
and [single-use links](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html),
[MultiFernet](https://cryptography.io/en/latest/fernet/) and
[Django migration operations](https://docs.djangoproject.com/en/6.0/ref/migration-operations/).
