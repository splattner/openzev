# Feature Spec: Two-factor authentication — TOTP and passkeys

- Spec ID: SPEC-2026-09-two-factor-authentication
- Status: Implemented (all three PRs — see §10)
- Scope: Major
- Type: Feature
- Owners: @splattner
- Created: 2026-09-19
- Target Release: 1.16.0 (staged over three PRs)
- Related Issues: [#740](https://github.com/splattner/openzev/issues/740)
- Related ADRs: [ADR 0020](../adr/0020-passkeys-replace-the-password.md) (a verified passkey replaces the password), [ADR 0021](../adr/0021-mfa-secret-encryption-key.md) (the MFA encryption key is independent of `SECRET_KEY`)
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

A password is currently the only thing between an attacker and a full admin session. There is
no second factor of any kind: `grep -ril "webauthn\|passkey\|totp" backend/ frontend/src`
returns nothing, and `backend/requirements.txt` carries no MFA dependency.

For an instance holding metering data, IBANs, participant addresses and the authority to issue
invoices, a single stolen or reused password is the whole attack. When this spec was written, the
roadmap carried *"Two-factor authentication (TOTP)"* as `idea`/`medium`
([ROADMAP.md](../ROADMAP.md#access--auth)).

**Outcome.** A user can protect their account with a passkey (which replaces the password
entirely) or with TOTP (which is checked after it). An administrator can require either for
privileged roles, reset a locked-out user's factor, and read the whole enrolment and challenge
history out of the audit log.

### What the roadmap line understates

The password form is not the only door. `set_auth_cookies` — the call that turns a request into
an authenticated session — is reached from **seven** places that constitute authentication.
An eighth, `CookieTokenRefreshView` ([views.py:135](../../backend/accounts/views.py#L135)),
renews an existing session rather than creating one.

| # | Call site | Endpoint | Credential presented | §2 treatment |
|---|---|---|---|---|
| 1 | [views.py:75](../../backend/accounts/views.py#L75) | `POST /token/` | password | challenged |
| 2 | [views.py:610](../../backend/accounts/views.py#L610) | `POST /verify-email/` | emailed token | challenged if enrolled |
| 3 | [views.py:664](../../backend/accounts/views.py#L664) | `POST /me/set-initial-password/` | emailed token | unaffected |
| 4 | [views_oauth.py](../../backend/accounts/views_oauth.py) | `POST /oauth/token-exchange/` | IdP login | Plus local MFA for privileged access (§7.3b) |
| 5 | [invoices/views_public.py:273](../../backend/invoices/views_public.py#L273) | magic-link consume | emailed magic link | challenged |
| 6 | [zev/views_public.py:80](../../backend/zev/views_public.py#L80) | onboarding-link consume | emailed onboarding link | challenged |
| 7 | [views_impersonation.py:138](../../backend/accounts/views_impersonation.py#L138) | `POST /users/<id>/impersonate/` | an existing admin session | not challenged |

A second factor bolted onto (1) alone would be close to decorative: four of the remaining six
mint a session from **possession of an email**, which is exactly the factor an attacker who has
phished a password most plausibly also has.

### Already shipped

**Part 0 — `auth.*` audit events — is done** (PR #741, released in 1.15.0).
Completed password sign-ins record `auth.login`. Credential and validation failures
record `auth.login_failed`. Network and submitted-name limits return 429 without a login event.

---

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Data model | `TotpDevice`, `WebAuthnCredential`, `MfaRecoveryCode`; two `AppSettings` policy fields |
| Crypto | Fernet encryption of the TOTP secret under a dedicated, rotatable key set |
| Login flow | Two-step password login; passwordless passkey login |
| Enrolment | TOTP enrol/confirm/remove, passkey register/remove, recovery-code issue/regenerate |
| Policy | Per-role requirement with a grace period and a forced-enrolment interstitial |
| Admin | Reset another user's factors, audited |
| Audit | `auth.mfa.*` and `auth.passkey.*` action types; `method` metadata on `auth.login` |
| Throttling | A per-**account** budget on the challenge endpoint |
| Frontend | Enrolment UI, login challenge step, recovery-code display, admin policy control, 4 locales |
| Docs | User-guide chapter; update §5.1 of `2026-03-community-and-access.md`; flip the ROADMAP row |

### Out of scope

- **Step-up re-authentication** for high-consequence admin actions (impersonation, settings
  writes, destructive deletes). Related, and the natural follow-up, but a separate mechanism
  with its own decisions. Tracked separately.
- **SMS or email OTP as a factor.** Email is already a session-minting credential here (doors
  5 and 6); adding it as a "second" factor would be circular.
- **Per-ZEV MFA policy.** Authentication is account-scoped, not community-scoped (§3).
- **Hardware-attestation enforcement** (requiring a specific authenticator vendor).
- **Passkey autofill / conditional UI** (`mediation: "conditional"`). A deliberate v2 item.

---

## 3. Actors, permissions, and ZEV scope

MFA belongs to the **account**, not to a community. A user with memberships in three ZEVs has
one set of factors, and the audit events carry `zev = None` — so, exactly as with `auth.login`
today, they are visible only in the platform-wide log at **Platform administration → Overview →
Audit Logs**, never in a ZEV owner's community-scoped tab (`_base_queryset` filters non-admins
to the ZEVs they hold a grant for, [audit/views.py](../../backend/audit/views.py)).

| Actor | Capability |
|---|---|
| `admin` | Enrol own factors; set the policy; reset **any** user's factors; read all `auth.mfa.*` events |
| `zev_owner` | Enrol and remove own factors; cannot see or reset another user's |
| `participant` | Enrol and remove own factors |
| `guest` | Enrol and remove own factors |

Backend permission classes: `IsAuthenticated` for every `/me/mfa/**` route; `IsAdmin`
([accounts/permissions.py](../../backend/accounts/permissions.py)) for the reset route and the
policy fields on `AppSettings`. The challenge and passkey-authentication routes use
`SignInCsrf` to check anonymous JSON submissions (§5.1).

Frontend: enrolment lives on `/account` (`AccountProfilePage`, all roles); the policy control
lives on `/admin/system-settings` (`ProtectedRoute` role `admin`).

---

## 4. Data model

### 4.1 `TotpDevice`

**Model:** `accounts.models.TotpDevice`

One device per user — a second TOTP app is not a meaningfully different factor, and the
duplicate-secret handling is not worth the surface.

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | Primary key, non-editable |
| `user` | `OneToOneField(User, CASCADE)` | — | `related_name="totp_device"` |
| `from_participant_link` | `BooleanField` | `False` | Non-editable enrollment origin; onboarding spec §4 |
| `secret_encrypted` | `BinaryField` | — | Fernet token over the base32 secret (§4.5) |
| `confirmed_at` | `DateTimeField` | `null` | Null until a code is verified; an unconfirmed device never gates login |
| `last_used_step` | `BigIntegerField` | `null` | Replay guard: the TOTP step counter last accepted |
| `created_at` | `DateTimeField` | `auto_now_add` | |

**Key methods**

- `secret` (property) → `str`: decrypts `secret_encrypted` via `MultiFernet.decrypt`. Raises an
  `MfaCryptoError` (§4.5) when it cannot be read.
- `check_code(code: str) -> (bool, reason | None)` reads server time after locking the device for
  sign-in or enrolment. Accept the current 30-second step and, during its first five seconds
  (`TOTP_ROLLOVER_GRACE_SECONDS`), the previous step. Never accept the next step early.
  This allows a slightly slow phone or a submission in flight at rollover, within the delay
  guidance in [RFC 6238 §5.2](https://www.rfc-editor.org/rfc/rfc6238#section-5.2).
  The five seconds are a local policy choice. A fast phone can show a code before
  the server accepts it. Synchronise both clocks and retry after the step starts
  on the server ([RFC 6238 §6](https://www.rfc-editor.org/rfc/rfc6238#section-6)).
  Invalid-code messages for app setup and sign-in suggest automatic time on
  the phone without reporting whether the verifier detected clock drift.
  The maximum acceptance window is 35 seconds, an explicit exception to the strict 30-second
  limit in [ASVS 5.0.0 §6.5.5](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md).
  The matched step must be **strictly greater** than
  `last_used_step`, which is written in the same transaction under `SELECT … FOR UPDATE` — so a code
  cannot be replayed inside its own validity window. This mirrors the row-locking approach
  taken for invoice transitions (`2026-03-invoice-lifecycle-and-communication.md` §5.3).
  An `MfaCryptoError` fails the check with the error's `reason` and logs `totp-secret-unreadable` with
  that reason as `error.code`.
- `set_secret(value: str)`: encrypts with the **first** configured key.
- `verify(code: str) -> bool`: `check_code` without the reason.
- `is_active` (property) → `bool`: `confirmed_at is not None`.

**Serializer:** `TotpDeviceSerializer` — fields: `id`, `confirmed_at`, `created_at`
(all read-only). **The secret is never serialized**, in any form, on any route.

### 4.2 `WebAuthnCredential`

**Model:** `accounts.models.WebAuthnCredential`

Many per user, deliberately — a lost phone must not be a lockout.

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | Primary key |
| `user` | `ForeignKey(User, CASCADE)` | — | `related_name="webauthn_credentials"` |
| `from_participant_link` | `BooleanField` | `False` | Non-editable enrollment origin; login inherits it (onboarding spec §4) |
| `credential_id` | `BinaryField` | — | `unique=True`; the raw credential ID from the authenticator |
| `public_key` | `BinaryField` | — | COSE-encoded public key. **Public — not encrypted** |
| `sign_count` | `BigIntegerField` | `0` | Monotonic counter; a decrease signals a cloned authenticator |
| `transports` | `JSONField` | `list` | e.g. `["internal", "hybrid"]`, used to hint the browser |
| `aaguid` | `CharField(36)` | `""` | Authenticator model identifier, for display |
| `name` | `CharField(100)` | `""` | User-chosen nickname ("MacBook Touch ID") |
| `created_at` | `DateTimeField` | `auto_now_add` | |
| `last_used_at` | `DateTimeField` | `null` | |

**Validation.** On authentication, a `sign_count` that is **not greater than** the stored value,
when the stored value is non-zero, is rejected and recorded as
`auth.passkey.sign_count_regression` with status `DENIED`. Authenticators that always report `0`
(common, and permitted by the spec) skip the check.

**Meta:** `ordering = ["-created_at", "id"]`.

**Serializer:** `WebAuthnCredentialSerializer` — fields: `id`, `name`, `aaguid`, `transports`,
`created_at`, `last_used_at` (read-only except `name`). `credential_id` and `public_key` are
never exposed.

### 4.3 `MfaRecoveryCode`

**Model:** `accounts.models.MfaRecoveryCode`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | Primary key |
| `user` | `ForeignKey(User, CASCADE)` | — | `related_name="mfa_recovery_codes"` |
| `from_participant_link` | `BooleanField` | `False` | Non-editable issuance origin; onboarding spec §4 |
| `slot` | `PositiveSmallIntegerField` | — | Non-editable. Unique per user when positive (`unique_user_recovery_slot`). Zero identifies migrated codes |
| `code_hash` | `CharField(128)` | — | Non-editable Django password encoding. Cleared on consumption |
| `used_at` | `DateTimeField` | `null` | Single use |
| `created_at` | `DateTimeField` | `auto_now_add` | |

**Format and storage.** Issue ten codes. Each starts with its public two-digit slot
(`01`–`10`) followed by `secrets.token_hex(9)` (72 random bits). Display four groups of
five, e.g. `01abc-12345-def67-89abc`. Hash the full ungrouped lowercase string with
Django `make_password`, which supplies a fresh salt for each code and encodes the algorithm
and work factor (PBKDF2-SHA256 by default). Keep the configured verifier for outstanding
codes when changing hashers. This follows [ASVS §6.5.2](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md)
and the storage and minimum randomness rules in [NIST SP 800-63B-4 §§3.1.2 and 4.2.1.1](https://pages.nist.gov/800-63-4/sp800-63b.html).
The 256-bit API key secret keeps its separate SHA-256 verifier.

**Verification.** `verify_mfa_code` rejects inputs longer than 64 characters, trims outer
whitespace, removes hyphens and spaces and lowercases the input. Six ASCII digits select
TOTP. A numbered code selects one unused row by account and slot for `check_password`.
For a ten-hex-character legacy code, check its SHA-256 hex digest against up to ten
unused slot-zero password encodings. Only old printouts need this scan. Never store a
fast lookup digest. The per-account challenge throttle applies to both formats.

**Single use and replacement.** Challenge completion holds the user lock and locks the
candidate rows. A conditional update sets `used_at` and clears `code_hash` in the same
transaction as session issuance and audit. Regeneration replaces the whole set atomically
under the user lock. A failed replacement leaves the old set usable. Admin reset uses
that lock through factor and code deletion, session revocation and audit. TOTP confirmation,
passkey registration, regeneration and admin reset queue security notices after commit.
Setup secrets and code lists use `Cache-Control: no-store`. Only first enrolment and
explicit regeneration return codes. Using one reduces the remaining count without sending
or automatically replacing a code.

**Upgrade and rollback.** Use the [maintenance procedure](../credential-provenance-upgrade.md).
Stop old writers and take a protected backup before running
`migrate`. `accounts.0033_recovery_code_slots` follows `0032_appsettings_map_and_privacy`,
widens the hash field and assigns slot zero to existing rows only. Old binaries cannot
insert rows without the new required field. `0034_wrap_recovery_codes` follows 0033.
It clears spent hashes and [wraps](https://docs.djangoproject.com/en/6.0/topics/auth/passwords/#password-upgrading-without-requiring-a-login)
each unused digest with `make_password`, preserving identifiers, ownership, origin and
timestamps. Allow one password hash per unused row before serving traffic. This migration
commits per row and skips Django encodings on restart. Rerun `migrate` after interruption.
Wrapping cannot increase the original 40 bits or protect old backups. Encourage people to
regenerate. Downgrading past 0033 is blocked while numbered or wrapped codes exist.
Restore a pre-upgrade backup on its matching release for rollback. Reconcile later changes
and regenerate codes used or retired since the snapshot before reopening access.
When integrating another accounts branch based on 0032, add a merge migration depending
on both leaves. This branch needs no sibling migration to run.

First-factor recovery codes inherit enrollment origin; explicit regeneration
uses the caller's session. TOTP setup/confirmation uses sticky OR semantics.
[Onboarding spec §4](2026-09-participant-onboarding-link.md#no-link-signs-in-an-account-with-its-own-login)
defines promotion, mixed-origin credentials and upgrade behavior.

### 4.4 `AppSettings` additions

**Model:** `accounts.models.AppSettings` (existing singleton, `singleton_enforcer`)

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `mfa_required` | `BooleanField` | `False` | Every account must enrol. Replaced the per-role `mfa_required_roles` list in #761 (migration `accounts.0020`: a non-empty list became `True` and restarted the grace period), when roles became per ZEV and a per-role policy had nothing left to key on |
| `mfa_grace_period_days` | `PositiveIntegerField` | `14` | Days after the requirement is set, or after account creation, before enrolment is enforced |

`clean()` rejects `mfa_required=True` when `MFA_ENCRYPTION_KEYS` is unset or malformed (§4.5) — a policy that
cannot be honoured must not be saveable.

**Serializer:** `AppSettingsSerializer` gains both fields, readable and writable by `admin` only: a
non-admin `GET app-settings/` goes through `PublicAppSettingsSerializer` (date formats and `updated_at`);
see §5.3 for account-specific policy status from `me/mfa/`. Validation lives
in `AppSettings.validate_mfa_required`, shared by `clean()` and the serializer (DRF does not run
`clean()`), and switching the requirement off never needs a key. Policy changes are audited through the existing
`app_settings.update` diff.

**Addition beyond the table above: `mfa_policy_changed_at`** (`DateTimeField`, null, non-editable),
set by `AppSettings.save()` whenever either policy field changes. The grace deadline is
`max(user.date_joined, mfa_policy_changed_at) + mfa_grace_period_days`. Without it "days after the
requirement is set" is not computable, and an admin account older than the grace period would be
locked out the moment the policy was switched on — the failure §7.3 exists to prevent.

### 4.5 Secret encryption — the key, and why it is not `SECRET_KEY`

**Settings**

```python
# config/settings.py
# Fernet keys for the TOTP secret at rest. The FIRST key encrypts; every key is
# tried on decrypt, so a rotation is: prepend the new key, re-encrypt, drop the old.
MFA_ENCRYPTION_KEYS = env.list("MFA_ENCRYPTION_KEYS", default=[])
```

**This is deliberately not `SECRET_KEY`, and not derived from it.** `SECRET_KEY` is *designed*
to be rotatable — Django ships `SECRET_KEY_FALLBACKS` for exactly that purpose, and rotating it
is the standard response to a suspected leak. If the TOTP secrets were encrypted under it, that
routine hygiene action would silently become *"every user with 2FA is locked out of their
second factor"*, recoverable only through recovery codes or an admin reset. The incident you
rotate the key to contain would be made worse by containing it. A dedicated key decouples the
two lifecycles: `SECRET_KEY` can rotate freely, and `MFA_ENCRYPTION_KEYS` rotates only when
someone intends to re-encrypt.

**Implementation.** `accounts/mfa_crypto.py`, kept separate from `models.py` for the same
reason `api_keys.py` is:

- `_fernet() -> MultiFernet` — builds from `MFA_ENCRYPTION_KEYS`, cached per key tuple.
  `cryptography.fernet.MultiFernet` natively encrypts with the first key and decrypts with any,
  so rotation needs no bespoke logic.
- `encrypt_secret(value: str) -> bytes` / `decrypt_secret(token: bytes) -> str`.
- Errors share the base class `MfaCryptoError`, whose `reason` goes to logs and audit events:

  | Exception | `reason` | Cause |
  |---|---|---|
  | `MfaNotConfigured` | `mfa_key_missing` | `MFA_ENCRYPTION_KEYS` is empty |
  | `MfaKeyInvalid` (also a `ValueError`) | `mfa_key_invalid` | A key is malformed, which makes the whole list unusable |
  | `MfaKeyError` | `mfa_key_mismatch` | No configured key opens the secret: a key was dropped too early, the database came from another instance, or the row is damaged |

- `key_problem() -> str | None` returns the `reason` why the keys are unusable, or `None`. The system
  check, the health probe and the policy validation share it.

**When unset.** TOTP setup returns `503 totp_not_configured` and the optional policy
cannot be enabled (§4.4). Passkeys and the privileged requirement remain available.
A Django system check (`accounts.checks.mfa_key_configured`,
`accounts.W001`, severity `Warning`) surfaces it in `manage.py check`, which CI already runs, and
`SystemHealthView` reports it as a named condition.

**When malformed.** One malformed key makes the whole list unusable, so the same refusals apply. The
system check warns with `accounts.W010`, without showing the key. It is not an error, because recovery
codes and passkeys still work and the instance must start. The health probe is `degraded`.

**Rotation** is a management command, `manage.py rotate_mfa_key`, which re-encrypts every
`TotpDevice.secret_encrypted` with the first configured key inside one transaction. It is
idempotent and safe to re-run.

**Not encrypted:** recovery codes (hashed — one-way is sufficient and correct) and WebAuthn
public keys (public by construction). Exactly one field needs reversible encryption, because
TOTP verification requires the shared secret.

**As shipped in PR 1**, two small additions beyond the above, both natural fits for "the crypto
and audit substrate" rather than separate scope: `rotate_mfa_key` records `auth.mfa.key_rotated`
(`AuditEventSource.MANAGEMENT_COMMAND`, `metadata.devices_reencrypted`) — the one PR-1-scoped
action that actually happens, so it is the one PR-1-scoped audit event — and
`SystemHealthView`'s payload gains an `mfa` probe
(`{status, encryption_key_configured, encryption_key_problem}`, the last one true for a malformed key;
`"unknown"` rather than `"degraded"` when unset, matching how the existing Celery probe treats
"no broker in dev" as an expected state, not a fault), surfacing the same fact `manage.py check`
does, in the tab an admin actually looks at day to day.

---

## 5. API contracts

All paths are under `/api/v1/auth/`.

### 5.1 Login

All four POSTs use [JSON and pre-authentication CSRF](2026-03-community-and-access.md#51-jwt-authentication).
The password step retains the CSRF secret while MFA is pending. Successful
sign-in rotates it.

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `token/` | POST | `SignInCsrf` | Password step with [coded credential and rate-limit errors](2026-12-api-error-codes.md). Issues a session directly when the account has no factor. With one (TOTP or a passkey): returns `200` with `{"mfa_required": true, "mfa_token": "…", "methods": ["totp", "recovery_code"]}` (`["recovery_code"]` for a passkey-only account) and sets **no** auth cookies |
| `token/mfa/` | POST | `SignInCsrf` | `{mfa_token, code}` → sets auth cookies, returns `{"detail": "Login successful."}`. `code` accepts a TOTP code or a recovery code. Rate-limited requests return 429, a TOTP code for an unreadable secret 503. |
| `passkeys/authenticate/begin/` | POST | `SignInCsrf` | `{email?}` → WebAuthn `PublicKeyCredentialRequestOptions` with `userVerification: "required"`. A malformed `email` is ignored. Challenge cached 5 min |
| `passkeys/authenticate/complete/` | POST | `SignInCsrf` | Verifies the assertion, **refusing one whose `uv` flag is false**, → sets auth cookies. **No password involved** (D1, ADR 0020) |

Successful exchanges follow the
[sign-in audit contract](2026-10-account-creation-and-sign-in.md#6-audit-trail).
Invalid or expired challenges and rejected codes return `400` and record
`auth.mfa.challenge_failed` with the reason. A non-object JSON body
returns `400` without an event.

If the server cannot read the TOTP secret (§4.5), a six-digit code returns
[`503 totp_unavailable`](2026-12-api-error-codes.md) and records the cause as the reason. The response
does not name the cause. The attempt counts towards `auth_mfa` like any other, and the same challenge
still takes a recovery code.

`TimestampSigner` signs the account ID, session version, sign-in method, participant
origin and password-recovery proof using salt `accounts.mfa.challenge`. The challenge
can be reused with a fresh proof during its five-minute lifetime. TOTP rejects a
previously accepted step via `last_used_step`, and each recovery code can be used once.
JWT authentication does not accept this token format.

MFA completion rechecks expiry, activity, session version and any participant-link
restrictions under the user lock. Older signed objects default missing provenance and
recovery flags to false. A missing method uses the audit fallback in the sign-in spec.
Origin and recovery permission remain separate. Pending credentials are retired only
after successful link sign-in. See
[setup and recovery](2026-09-participant-onboarding-link.md#password-setup-and-explicit-recovery).

### 5.2 Self-service enrolment

Follow the [credential confirmation contract](2026-12-sensitive-action-reauthentication.md)
before starting TOTP or passkey enrolment, removing or renaming factors,
regenerating codes or resetting another account's MFA as an admin. Completion
is bound to the initiating session and deadline. Overdue enrolment permits
`POST /auth/me/reauth/` so users can complete this check.

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `me/mfa/` | GET | `IsAuthenticated` | `{totp: {...}\|null, passkeys: [...], recovery_codes_remaining: int, required: bool, grace_until: date\|null}` |
| `me/mfa/totp/` | POST | `IsAuthenticated` | Begin enrolment. Creates an **unconfirmed** device, returns `{provisioning_uri, secret, qr_svg}`. Replaces any existing unconfirmed device |
| `me/mfa/totp/confirm/` | POST | `IsAuthenticated` | `{code}` → sets `confirmed_at`, returns ten recovery codes **once** if this is the first factor |
| `me/mfa/totp/` | DELETE | `IsAuthenticated` | Removes the device and, if no factor remains, the recovery codes. Audited as `auth.mfa.removed`. Refused with `409` if the policy requires a factor from this user and no other factor (a passkey) would remain |
| `me/mfa/recovery-codes/` | POST | `IsAuthenticated` | Regenerates all ten, returns them once |
| `me/passkeys/` | GET | `IsAuthenticated` | List (`WebAuthnCredentialSerializer`) |
| `me/passkeys/register/begin/` | POST | `IsAuthenticated` | `PublicKeyCredentialCreationOptions`; `residentKey: "preferred"`, `userVerification: "required"` (ADR 0020) |
| `me/passkeys/register/complete/` | POST | `IsAuthenticated` | `{credential, name}` → verifies attestation (user verification required), stores the credential, returns `{passkey, recovery_codes}`. `409` if the credential ID is already registered anywhere |
| `me/passkeys/<uuid:pk>/` | PATCH, DELETE | `IsAuthenticated` | Rename or remove own credential. The TOTP removal guard also applies. Removing the last sign-in method returns `409 last_login_method` |

**As shipped.** `me/mfa/` returns `required` (the policy is on — for every account since #761) and
`grace_until` as an ISO **datetime** (a moment the gate compares with now, not a bare date), which is
`null` once the user has any factor or when no policy applies. `me/mfa/totp/` POST returns `409`
while an *active* device exists (remove it first) and
[`503 totp_not_configured`](2026-12-api-error-codes.md) when the key is unset or malformed, and logs the cause as `totp-setup-failed`. `me/mfa/totp/confirm/` returns
[`503 totp_setup_unavailable`](2026-12-api-error-codes.md) when the pending secret cannot be read, and
leaves the device unconfirmed. The cause is logged but, like a wrong code here, not audited.
`me/mfa/recovery-codes/` POST returns `400` when the user has no factor at all.
`me/mfa/totp/confirm/` audits `auth.mfa.enrolled` (`method=totp`). None of these endpoints is on
`ACCOUNTS_API_KEY_ALLOWLIST`, so API keys are refused by default (tested).

**Recovery codes belong to the account, not to a factor** (ADR 0020: they are the escape from both).
They are issued when the user's **first** factor is enrolled — a passkey or TOTP — and confirming a
second factor does not replace them (its response carries `recovery_codes: []`). Regeneration works
with any factor. They are deleted when the last factor is removed.

**What gates a password login.** Any factor does (`mfa.requires_challenge`, i.e. `has_any_factor`:
an active TOTP device **or** at least one passkey). A passkey signs in on its own, but an account that
has one must not keep a password-only way in — otherwise enrolling protects nothing against a stolen
password (ADR 0020). The password, magic-link and onboarding-link doors therefore all return the
challenge; only the passkey route never does. What the challenge accepts is `mfa.challenge_methods`:
`["totp", "recovery_code"]` when the account has an authenticator app, `["recovery_code"]` for a
passkey-only account, which has nothing to generate a code with. The login forms follow that list
(`lib/mfaChallenge.ts`) and, for a passkey-only account, also offer "Sign in with a passkey instead".
`has_any_factor` is also what the enrolment *policy* is satisfied by.

*Earlier in this feature's delivery (PR 3 as first merged) the challenge was TOTP-only, so a
passkey-only account still accepted a password-only login and the recovery codes issued with its
first passkey had nowhere to be entered. That was a gap, not a decision, and is closed here.*

**Passkey ceremony mechanics.** Challenges live in the Django cache for 5 minutes and are taken with
an atomic `cache.delete`, so a ceremony completes once. Registration keys the challenge on the user
(`mfa:webauthn:reg:{user_pk}`); authentication is unauthenticated, so it keys on the challenge itself
(`mfa:webauthn:auth:{challenge}`), read back out of the assertion's own `clientDataJSON` — the browser
still signs it, and py_webauthn still verifies it. `authenticate/begin/` returns the same shape
whether or not the optional `email` matches an account (an unknown one yields an empty
`allowCredentials`), so it cannot enumerate accounts. Every failure on `authenticate/complete/` is
the same generic `400`; the audit reason distinguishes `expired_challenge`, `unknown_credential`,
`invalid_assertion` (including malformed or excessively nested `clientDataJSON`, an authenticator
that did not verify the user, a wrong origin or a bad signature) and `inactive_user`.
The library's own counter check is neutralised so a
regression can be audited as `auth.passkey.sign_count_regression` (`DENIED`) rather than as a bare
failure.

`me/mfa/totp/` POST returns the secret in plain text **once**, because the user must be able to
type it into an authenticator that cannot scan a QR code. `qr_svg` is rendered server-side with
the already-installed `qrcode` dependency, so the secret never reaches a third-party QR service.

Passkey authentication rechecks the credential under its lock after assertion
verification. A credential deleted by removal or promotion returns the generic
400 authentication failure without issuing cookies.

### 5.3 Administration

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `users/<int:pk>/mfa/` | DELETE | `IsAdmin` | Removes **all** factors and recovery codes for that user. Audited as `auth.mfa.reset` (D3) |
| `app-settings/` | GET | `IsAuthenticated` | Includes `mfa_required`, `mfa_grace_period_days` for an admin only (§4.4) |
| `app-settings/` | PATCH | `IsAdmin` | Now also accepts `mfa_required`, `mfa_grace_period_days` |

An admin **cannot** enrol a factor *for* another user, and cannot read any secret — the reset is
a removal, mirroring the API-key rule that an admin may revoke but not create on someone's
behalf (`2026-03-community-and-access.md`).

### 5.4 The other six doors (D2)

| Door | Behaviour | Rationale |
|---|---|---|
| OAuth token-exchange (4) | Privileged accounts with factors must also complete a local challenge. Other accounts keep provider login. `OAuthProvider.require_mfa_claim` (default `False`) still requires an accepted UserInfo `amr` at callback when enabled | UserInfo alone cannot establish session proof (§7.3b) |
| Magic link (5) | If the account has any factor (TOTP or a passkey), the consume endpoint returns an MFA challenge instead of a session | MFA must not be bypassable by requesting an email |
| Onboarding link (6) | Same as (5) | Same |
| Email verification (2) | The verification page handles a challenge with `MfaChallengeForm` before loading the account or showing password setup | Normally reached before enrolment. A challenge response sets no session cookies. |
| Initial password (3) | `set_initial_password` requires a live initial setup or participant recovery grant, or [restricted credential confirmation](2026-12-sensitive-action-reauthentication.md) | The browser session alone cannot establish a password |
| Impersonation (7) | The target is **not** challenged; the administrator's live session must still satisfy the privileged MFA requirement, independently of the target's enrolment | The target cannot supply a factor for the administrator; separate step-up confirmation for impersonation is out of scope (§2) |

### 5.5 Throttling

New scope in `accounts/throttling.py` and `DEFAULT_THROTTLE_RATES`:

| Scope | Default | Keyed on | Purpose |
|---|---|---|---|
| `auth_mfa` | `10/hour` | The **user PK** from the challenge token | Independent second-factor budget. A correct password clears the [submitted name and account delays](2026-03-community-and-access.md#password-sign-in-limits), even when it issues a new challenge. |
| `mfa_setup` | `10/hour` | Authenticated user PK | Limit the cost of hashing ten credentials. Only POSTs to TOTP confirmation, passkey registration completion and code regeneration spend this budget. Like other DRF rate limits it is approximate under concurrency. TOTP and passkey setup also check it before creating a device credential, without charging or reserving an attempt. Completion checks again in case another request used the budget |
| `auth_passkey` | `30/hour` | Source IP | Bounds assertion-verification cost |

*The overrides are `AUTH_MFA_THROTTLE_RATE`, `MFA_SETUP_THROTTLE_RATE` and `AUTH_PASSKEY_THROTTLE_RATE`. `auth_passkey` covers `begin` and `complete` together, so 30/hour is about fifteen sign-ins per IP. A challenge token that cannot be resolved falls back to per-IP keying.*

`AuthMfaThrottle` keying on the account rather than the IP is the point: credential stuffing
spread across a botnet is invisible to a per-IP budget.

### 5.6 Audit events

All `AuditActionCategory.AUTH`, `target_type = "accounts.User"`, `zev = None` (§3).

| Action type | Status | Actor | Notes |
|---|---|---|---|
| `auth.login` | SUCCESS | the user | One per completed browser sign-in, with `metadata.method` and MFA details as applicable. See the [sign-in audit contract](2026-10-account-creation-and-sign-in.md#6-audit-trail) |
| `auth.login_failed` | FAILED | none | [Admin-only audit](2026-05-audit-log-and-operational-traceability.md) records `metadata_json.reason = password_throttled` for a private password delay |
| `auth.mfa.challenge_failed` | FAILED | none | The second step failed. `metadata.reason` ∈ `invalid_code` \| `replayed_code` \| `expired_challenge` \| `invalid_challenge` \| `mfa_key_missing` \| `mfa_key_invalid` \| `mfa_key_mismatch` (§4.5) |
| `auth.mfa.enrolled` | SUCCESS | the user | `metadata.method` ∈ `totp` \| `passkey` |
| `auth.mfa.removed` | SUCCESS | the user | Self-service removal |
| `auth.mfa.reset` | SUCCESS | the **admin** | Target is the affected user; `metadata.removed` counts what was deleted (D3) |
| `auth.mfa.recovery_used` | SUCCESS | the user | `metadata.remaining` — the count left |
| `auth.mfa.recovery_regenerated` | SUCCESS | the user | |
| `auth.passkey.registered` | SUCCESS | the user | `metadata.aaguid`, `metadata.name` |
| `auth.passkey.removed` | SUCCESS | the user | |
| `auth.passkey.sign_count_regression` | DENIED | none | Possible cloned authenticator (§4.2) |

---

## 6. Async and integration behavior

**No Celery work.** Every operation here is synchronous and sub-millisecond; queueing them would
add failure modes without removing latency.

**New dependencies** (`backend/requirements.txt`):

| Package | Purpose | Note |
|---|---|---|
| `pyotp` | TOTP generation and verification | Small, no transitive deps |
| `webauthn` (py_webauthn) | WebAuthn ceremonies | Brings `cryptography` transitively |
| `cryptography` | Fernet (§4.5) | Pinned explicitly rather than relied on transitively, since the encryption at rest depends on it |

`qrcode` is **already installed** and is reused for the enrolment QR — no new dependency.

**WebAuthn configuration.** Three settings, because the relying-party identity must match the
origin the browser sees:

```python
WEBAUTHN_RP_ID   = env("WEBAUTHN_RP_ID", default="localhost")        # e.g. "zev.example.ch"
WEBAUTHN_RP_NAME = env("WEBAUTHN_RP_NAME", default="openZEV")
WEBAUTHN_ORIGIN  = env("WEBAUTHN_ORIGIN", default="http://localhost:5173")
```

A mismatch between `WEBAUTHN_RP_ID` and the served domain makes every ceremony fail with an
opaque browser error. The system check in §4.5 warns when `DEBUG` is false and either setting
is empty, development-only, or not a public HTTPS origin; the production configuration check
also rejects those values with `accounts.E008`/`accounts.E009`. The Helm chart's values gain all three plus
`MFA_ENCRYPTION_KEYS`. **As shipped (PR 2):** `mfaEncryptionKeys.{value, existingSecret}`, wired
to the backend deployment only (workers never touch a TOTP secret), following the `secretKey`
pattern — a plain `value` is accepted for parity, but an `existingSecret` reference is the
documented production route. The three WebAuthn settings ship as `webauthn.{rpId, rpName, origin}` (each optional; the backend defaults to development values), and `manage.py check` gains `accounts.W002` when `DEBUG` is off and the RP ID/origin are not configured for a public HTTPS origin.

**Challenge storage.** WebAuthn ceremony challenges live in the Django cache (Valkey in
production) under `mfa:webauthn:{user_pk|session_key}` with a 5-minute TTL — they are
single-use by construction and must not outlive the ceremony.

---

## 7. Frontend

### 7.1 `LoginPage`

**File:** `frontend/src/pages/LoginPage.tsx` · Route `/login`

- Gains a second step. `login()` now resolves to `{ mfaRequired: true, mfaToken, methods }` or a
  completed session; on the former the form swaps to a 6-digit code input with a "Use a recovery
  code instead" toggle.
- Gains a **"Sign in with a passkey"** button, shown when `PublicKeyCredential` exists in the
  browser. It calls `passkeyAuthenticateBegin()` → `navigator.credentials.get()` →
  `passkeyAuthenticateComplete()`, and **never asks for a password** (D1).
- The code input uses `inputMode="numeric"`, `autoComplete="one-time-code"`, and
  `maxLength={6}`, so platform OTP autofill works.
- `LoginPage`, `MagicSignInPage` and `ParticipantOnboardingPage` show a
  [localized retry message](2026-12-api-error-codes.md) when throttled. For an unreadable secret they
  say that authenticator codes cannot be checked and point to a recovery code, a passkey or an
  administrator (`auth.mfa.totpUnavailable`). They do not suggest a reset, because restoring the key
  fixes every account without one. The form stays open for a recovery code.
  Rejected codes retain the authenticator or recovery-code message.
- `MagicSignInPage`, `ParticipantOnboardingPage` and `VerifyEmailPage` share
  `components/MfaChallengeForm.tsx`. Verification continues to password setup when required
  after the session loads. The other two pages continue to `/`. Once MFA succeeds,
  the form clears the code. For link and password MFA, `SignInProfile` offers
  Retry if the profile fails to load. Retry never resubmits the code or link.
  It accepts an authenticator or recovery code, or only a recovery code for a passkey-only account.
  **Back to sign-in** (`auth.oauth.backToLogin`) links to `/login` for passkey sign-in and replaces
  the current history entry so Back does not reopen the emailed link.

### 7.2 `AccountProfilePage`

**File:** `frontend/src/pages/AccountProfilePage.tsx` · Route `/account`

**As shipped:** the page is three tabs — Profile, **Security**, API keys — with the tab in `?tab=`
(`features/account/accountTabs.ts`). Security holds the password card, linked accounts and the
two-factor card (`TwoFactorSection`). Panels stay mounted while hidden, because recovery codes and a
new API key are shown once in component state and would otherwise be lost on a tab switch. The
enrolment gate links to `/account?tab=security`.

Until the MFA status has loaded, the card keeps its heading and shows a `lines` `PageSkeleton`;
if the request fails it shows `Notice tone="error"` (`account.mfa.loadError`) with **Retry** instead
of loading forever. During impersonation the status lookup can be retried,
while the loaded card's controls stay disabled.

The **Security** tab's two-factor card contains:

- **Passkeys** — list with nickname, created and last-used dates, a rename and a remove action,
  and an "Add a passkey" action. Add and Rename open a name dialog. Continuing
  from Add starts `navigator.credentials.create()`, and any new recovery codes
  appear in the existing one-time panel after the dialog closes.
- **Authenticator app** — status, a "Set up" flow showing the QR (`qr_svg`) alongside the
  typed secret, and a confirm field. If the pending secret cannot be read, the error says to cancel and
  start again (`account.mfa.setupUnavailable`) instead of calling the code invalid. If setup cannot
  start, the error suggests a passkey or an administrator (`account.mfa.notConfigured`).
- **Recovery codes** — remaining count, a regenerate action that asks first, because the codes the
  user saved stop working immediately (`ConfirmDialog`, `account.mfa.regenerateConfirmTitle` /
  `regenerateConfirmMessage`; the page owns it through `TwoFactorSection`'s `onRegenerateCodes`), and a one-time display at the top of
  the section (`RecoveryCodesNotice`, the shared `SecretReveal`) with copy and download actions and a
  warning that the codes will not be shown again. The controls wrap below the list when
  space is tight. **Saved, remove** clears the codes from the page.
- Queries: `useQuery({ queryKey: queryKeys.auth.mfa(), queryFn: fetchMfaStatus })`. Every
  mutation invalidates `queryKeys.auth.mfa()`.

### 7.3 `MfaEnrolmentGate`

**File:** `frontend/src/components/MfaEnrolmentGate.tsx`

Wraps the authenticated shell. When `/me/mfa/` reports `required && !enrolled`, it renders a
full-page interstitial rather than the app. Before `grace_until` the interstitial is
dismissible ("Set this up later"); after it, it is not. A hard lockout of existing admins on
upgrade is the failure mode this exists to prevent.

**As shipped.** The decision lives in `lib/mfaGate.ts` (`pass` / `grace` / `hard`) so it is testable
without a router. `/account`, including an optional trailing slash, always passes using the same
route matcher as `ProtectedRoute`, so the enrolment UI stays reachable. An impersonating admin is
never gated. **The gate withholds the app shell in the browser; it is not what makes the
policy binding** — `accounts.authentication.enforce_mfa_enrolment` (§7.3a) is, and applies regardless
of which client is calling.

### 7.3a Server-side enforcement (`enforce_mfa_enrolment`)

**File:** `backend/accounts/authentication.py`

The gate alone left a real gap: a required account past its grace period with no factor could keep
using the API forever through anything that did not run the gate's JavaScript — a script holding its
session cookie, or simply never opening the browser. This closes it, at the same choke point
`ApiKeyAuthentication`'s own scope check already uses (`check_api_key_scope` — an authentication
class, not `DEFAULT_PERMISSION_CLASSES`, because a view that declares its own permission classes
silently drops the default ones; an authentication class runs for every request that uses it).

`CookieJWTAuthentication.authenticate()` calls `enforce_mfa_enrolment(request, user, token)` after
resolving the caller, on both the cookie and the `Authorization: Bearer` paths. It raises
`exceptions.PermissionDenied({"detail": ..., "code": "mfa_enrolment_required"})` — a 403, not a 401:
the caller *is* authenticated, just not allowed to do this yet — and records
`auth.mfa.enrolment_required` (`AuditEventStatus.DENIED`) first. Skipped entirely, in order:

1. **Safe methods** (`GET`/`HEAD`/`OPTIONS`). The independent privileged requirement in §7.3b
   applies to these methods too.
2. **An active impersonation session** (`token[IMPERSONATOR_CLAIM]` set) — the same exemption
   `MfaEnrolmentGate` makes in the browser: an admin cannot enrol a factor on someone else's behalf,
   so the *impersonated* account's compliance state is not this request's to answer for.
3. **`MFA_ENROLMENT_EXEMPT_URL_NAMES`** — a URL-name allowlist (mirroring
   `ACCOUNTS_API_KEY_ALLOWLIST`'s shape: name → exempt methods, or `None` for all) covering exactly
   two kinds of route: the enrolment ceremony itself (`mfa-totp-device`, `mfa-totp-confirm`,
   `mfa-recovery-codes`, `passkey-register-{begin,complete}`, `passkey-detail`,
   `passkey-authenticate-{begin,complete}`, `oauth-link-initiate`, `social-account-delete`), and
   self-protective account actions with no capability to grant (`me`, `change-password`,
   `set-initial-password`, `reset-password`, `email-change-request`, `email-change-confirm`, `sessions-revoke-own`,
   `token_refresh`, `token-mfa`, `verify-email`, `oauth-login-initiate`, `oauth-token-exchange`,
   `logout`, and `api-key-detail` for `DELETE` only — revoking a key removes
   capability, renaming or minting one does not).
4. Otherwise: `not AppSettings.load().mfa_required`, or
   `mfa.compliance_status(...)` is not `"overdue"` (grace period still running, or the account
   already holds a factor). `AppSettings.load()` runs once regardless — a single indexed lookup on
   every unsafe request is the cost of the feature being usable at all; `mfa.has_any_factor` (two
   more queries) only runs once the policy is on, so an instance that has never
   turned the policy on pays exactly one query for this on every write and nothing more.

**Deliberately absent from the exemption list**, and so blocked once overdue like anything else:

- `api-key-list-create` (`POST`) — minting a *fresh* key. API keys are exempt from this check
  entirely (below), so leaving key creation open would make it the obvious way around the whole
  feature: create a key once, do everything through it forever.
- `app-settings` (`PATCH`) — an overdue admin cannot edit the very policy blocking them. Enrolling
  is the only way out, by design; the same "the escape hatch is always available, nothing else is"
  reasoning as `MFA_ENCRYPTION_KEYS` being unrecoverable (ADR 0021).
- Every admin action that targets *another* account: `admin-mfa-reset`, `admin-sessions-revoke`,
  `impersonate-participant`, `user-detail`, `user-list-create`, `admin-api-key-detail`. These are
  not the calling account protecting itself, and the admin being out of policy is reason enough to
  refuse them.

**API keys are not reached by this at all** — `ApiKeyAuthentication` does not call
`enforce_mfa_enrolment`. The policy is about proving a second factor at the *login* moment; a key
has none to prove and no login moment to prove it at, and cannot complete the enrolment ceremony
this check exists to push someone toward. A key is separately barred from ever touching the
MFA/login/key-management surface regardless of policy state (`ACCOUNTS_API_KEY_ALLOWLIST`,
default-deny) — the two mechanisms are independent and this one intentionally adds nothing to that.
The corollary: an account whose day-to-day access is entirely through a key it minted before the
policy applied to it is never actually forced to enrol by this alone — a known, accepted limit, not
an oversight; the policy is enforced against the browser/session login path, not against every
credential an account might hold.

The SPA gate prevents most users from reaching this response through normal
navigation. `formatApiError` displays `detail` for this code.

**Tests:** `accounts/test_mfa_enforcement.py` — a write refused once overdue (with the audit event);
reads never blocked; grace-period writes unaffected; an enrolled account never blocked; a role
outside the policy, or no policy at all, never blocked; every exempt self-service route stays
reachable (including that beginning TOTP enrolment still works); minting a new API key is blocked;
editing the policy itself is blocked; every admin action on another account is blocked while admin
reads still work; an active impersonation session is exempt regardless of the target's compliance;
an API key keeps working on an overdue account; the check fires on the cookie path too, and a token
refresh is never caught by it.

### 7.3b Privileged access

[ADR 0068](../adr/0068-privileged-mfa.md) adds a stronger requirement, independent
of `AppSettings`. `accounts.privileged_mfa.privileged` checks `is_admin` (including
superusers), `may_create_zev`, administration of a non-retired team and any
`zev.access.viewable_zev_ids`. This includes active direct and team viewer and
manager grants, plus issuer and representative roles via account, participation
or team. Participant-only relationships and future or expired grants alone do
not qualify. Use current authority on every request, including API keys, plus
the existing rechecks on locked account writes and community authority reloads.

**Proof and renewal.** Only a user-verified independent passkey sign-in or a
password or OAuth sign-in completed with local TOTP or a recovery code sets
`mfa_verified: true` on the refresh and access JWTs. Every newly issued challenge, including OAuth,
binds `must_change_password` and checks it again under the user lock before
spending a code. Legacy password challenges missing that state are accepted
only for non-privileged accounts with no required password change.
The one-time OAuth exchange can return the same HTTP 200
`{mfa_required: true, mfa_token, methods}` as a password login, without cookies.
This applies to enrolled privileged users even during rollout. An IdP that
lacks `amr` can still be used if its additional claim check is disabled.
Participant-link provenance excludes proof and keeps independent-login checks.
Impersonation requires the administrator's verified session and
`impersonator_sv` matching the active administrator without a pending password
change. Check both accounts on access and refresh, including issuer revocation
before cutover. Legacy impersonation without an issuer version must restart.
Refuse admin targets. Only stop permits a stale issuer for cookie cleanup,
without restoring a revoked or unverified session after cutover.

**Setup.** After cutover, a new privileged sign-in without proof or with a
required password change carries `mfa_setup_until`, an absolute Unix timestamp
15 minutes from sign-in. Activation marks an invitation without independent login credentials as
`must_change_password` under the account lock, including existing participants
promoted through an invitation. Refresh and credential replacement preserve proof
and that deadline without extending it. Existing sessions cannot acquire
either through renewal. `sv` revocation invalidates both. Registration alone
never grants proof. A weak setup cookie stays restricted after demotion.

The authentication class returns 403 `privileged_mfa_required` for restricted
requests including reads, subject to the following exceptions under `auth/`.

- Public sign-in ceremonies, recovery, refresh, logout and ending impersonation
  keep their own checks. No new permission to access community data follows.
- GET or HEAD `me/` returns the identity fields of `UserSerializer`,
  `preferred_zev: null`, `memberships: []`, `has_usable_password` and
  `privileged_mfa`. The last field is absent for unrestricted sessions.
- Both `password` and `enrol` allow POST `me/reauth/` to confirm the permitted
  setup operation. Confirmation does not upgrade the session.
- `password` permits the pending password step with proof or when no factor
  exists. Use POST `me/set-initial-password/` for a pending password, or
  `me/change-password/` with the current password.
- `enrol` means a live setup session with no pending password change or factor.
  Allow POST `me/mfa/totp/`, `me/mfa/totp/confirm/` and
  `me/passkeys/register/{begin,complete}/`. A user who signs in only through
  an external provider can confirm a first passkey by email when an enabled
  independent provider attests the account address. Email alone does not
  authorize TOTP setup or privileged access.
- `sign_in` requires a new sign-in,
  including after enrolment, on expiry or when an old weak session gains a grant.
  An activated passwordless invitee or creator whose setup expires can use
  the password reset flow from `/forgot-password`, then sign in and enrol.
  A denial during password entry switches to this recovery action. A denial
  during factor setup replaces stale controls with a link to sign in.

`MfaEnrolmentGate` renders `PrivilegedMfaSetup` before the shell or settings
queries, presents the recovery codes once, then directs the user to sign in
again via `/login`. The separate sign-out action ends all sessions. A mid-session denial clears cached queries even on a
download returning a JSON error as a blob. DRF records the denial
after the rejected view's atomic block rolls back, including a denial when a
lock wait crossed cutover. Authority reloads after lock waits check session
and key revocation even during preparation, including on participant data
downloads before opening the file. Impersonated writes recheck the originating
administrator's proof and both session versions at that boundary. The sign-in and verification
callbacks handle challenges. Self-registration resumes community creation after
authentication, with links to the account and sign-out. A creator with a
participant inbox can also use the Account link to `/?setup=zev` until
they manage an enabled community.

During preparation, GET `me/mfa/` reports `required: true` for privileged
accounts. Before enrolment, `grace_until` is the earlier of the configured
cutover and any instance-wide deadline. Enrolled privileged accounts must
retain a factor, including during preparation. When factor policy permits
removal, `reauth.has_other_login` still requires a usable password, another
passkey or an enabled independent provider. Otherwise DELETE returns 409
`last_login_method`. Participant links, TOTP and recovery codes do not count
as alternative sign-in methods.
`TwoFactorSection` disables removal of the only required factor. For
optional removal the confirmation explains the effect on sessions and keys.

**Other credentials and audit.** `accounts.0038_mfa_issuance` depends on
`0037_protect_login_credentials`. Both new noneditable Boolean fields default
to false in Django and the database so older processes can insert rows during
rollout or rollback. `ApiKey.issued_with_mfa` records issuance proof. REST and MCP return
401 for an unverified privileged key (even read-only or after a lock wait) or
pending password change. REST, MCP and analytics reload credentials and
check authority after a last-use update that could have waited for revocation.
`OAuthState.linked_with_mfa` records proof at link
initiation. Recheck it, password state and session version under lock at
callback. `analytics.0002_mfa_issuance` independently follows
`analytics.0001_initial` and adds `AnalyticsToken.issued_with_mfa` with the
same defaults. A whole-community or other-participant token requires proof
and no pending password change. Only current self-participation is exempt.
Existing price-only and supplementary push integrations keep their limited
reach (ADR 0068). A factor reset revokes MFA-issued API keys and analytics
tokens alongside sessions, as does
voluntary removal of an ordinary account's last factor. That DELETE returns
204, clears both session cookies and sends `X-OpenZEV-Session-Ended: true`.
The client clears its queries and identity and returns to login. Removing one
of several factors returns 204 without that header and keeps the session.
Rename and removal take the user lock before reading a passkey. Renaming
updates only its name so it cannot recreate a reset credential. Session logout alone
leaves keys independent. `auth.login` marks `privileged_setup` when applicable.
`auth.mfa.privileged_required` records method, URL name and step on denial.
The audit write uses a savepoint so its failure preserves the denial. The
administrator reset notification is scheduled only after commit.
`auth.mfa.reset` includes factor counts, `verified_keys_revoked` and
`analytics_tokens_revoked`. Revoked sessions and keys after a lock wait
return 401 without recording a misleading missing-MFA denial. Updating
another account or resetting its factors rechecks the acting administrator
after locking the target. A gated deletion records only the MFA denial.

**Upgrade and recovery.** Back up the database and encryption keys. Migrate
before starting the new code. Drain old nodes and deploy the same settings on
all replicas. An empty `PRIVILEGED_MFA_ENFORCE_AT` enforces immediately.
For preparation, set one future ISO 8601 instant with an offset (warning
`accounts.W068`). Invalid timestamps stop startup. Before that time run
`manage.py privileged_mfa_status`, test a second administrator, origin,
authenticator and recovery, and replace old API keys and privileged analytics
tokens after MFA. The inventory counts both, including tokens for currently
accessible data even when the integration feature is off.
The inventory reports aggregate counts only. The Django admin site returns
404 at enforcement even with a previous session (`accounts.W069` when enabled).
Missing TOTP keys do not disable enforcement. Configure passkeys or restore
the correct keys before proceeding.

Use a recovery code or another administrator's reset first. With independently
verified operator access, `manage.py recover_password USER --reset-mfa` is
limited to active admins. It records management-command password recovery
and MFA reset, sends a security notification and requires fresh enrolment.
It never issues a session. Record operator identity and approval outside
the affected account. Roll back by isolating privileged access, stopping
traffic, reverting code and migrating back to the parent if necessary. Old
code loses enforcement and dropping the fields loses proof history. Revoke
old keys and sessions before restoring traffic. Never undo resets by restoring
old credentials. Roll back both app migrations together. When integrating,
merge `accounts.0038_mfa_issuance` by full name with any parallel leaves.

`test_privileged_mfa.py` covers sign-in doors, grants, keys, rollout,
recovery and deadlines. `test_admin_route.py` covers the separate site.
`privileged-mfa.spec.ts` covers the identity dialog, retry with proof and
recovery codes at both viewport sizes with a mocked API.

### 7.4 `AdminSystemSettingsPage`

**File:** `frontend/src/pages/AdminSystemSettingsPage.tsx` · Route `/admin/system-settings`

The existing **Security** area (or a new tab alongside `regional`, `features`, `oauth`, `vat`)
gains a checkbox for `mfa_required` ("Require two-factor authentication for every account") and a
number input for `mfa_grace_period_days`.
Both are disabled, with an explanatory hint, when `/auth/system-health/` reports the encryption
key as unconfigured or malformed — mirroring the pattern PR #732 used for the dynamic-source picker — and while
the admin's settings have not loaded yet (`MfaPolicySection`). The explanation
(`mfaPolicy.keyMissing` or `mfaPolicy.keyMalformed`) is a plain dark-gold paragraph (`warning-text`, polite `status`),
above the disabled controls, without a warning banner.
A failed settings fetch shows a load-error notice only while the policy fields are unavailable.
Its Retry button refetches `/auth/app-settings/` in place and is disabled with busy feedback during the request.
After a failed refresh, cached policy values remain editable unless the encryption key is missing or malformed.

### 7.5 `AdminAccountsPage`

**File:** `frontend/src/pages/AdminAccountsPage.tsx`

Other accounts have a **Reset two-factor** action (admin only), behind a confirmation dialog
naming the user and what will be removed. The row also shows which factors the account has (from
`AdminUserSerializer.mfa_methods`) — see `2026-03-community-and-access.md` §6.4.
Self-reset returns 400 and the action is absent from the administrator's own row.
An admin reset also signs the account out of every session it holds (`revoke_sessions`, ADR 0022): whoever
was inside may have been let in by the factors that were just removed.
The row also shows a compliance badge under either policy — "2FA required · due
`<date>`" during the grace period, "2FA overdue" once it has passed, or "2FA required" for immediate privileged enforcement. There is a "Needs setup"
filter for exactly those accounts (`AdminUserSerializer.mfa_compliance`, `mfa.compliance_status`) —
see `2026-03-community-and-access.md` §6.1 and §6.4.

### TypeScript types

**File:** `frontend/src/types/api.ts`

```typescript
export interface TotpDevice {
    id: string
    confirmed_at: string | null
    created_at: string
}

export interface Passkey {
    id: string
    name: string
    aaguid: string
    transports: string[]
    created_at: string
    last_used_at: string | null
}

export interface MfaStatus {
    totp: TotpDevice | null
    passkeys: Passkey[]
    recovery_codes_remaining: number
    required: boolean
    grace_until: string | null
}

export interface MfaChallenge {
    mfa_required: true
    mfa_token: string
    methods: ('totp' | 'recovery_code')[]
}

export interface TotpEnrolment {
    provisioning_uri: string
    secret: string
    qr_svg: string
}
```

### API client functions

**File:** `frontend/src/lib/api/auth.ts`

| Function | Method | Endpoint |
|---|---|---|
| `fetchMfaStatus()` | GET | `/auth/me/mfa/` |
| `beginTotpEnrolment()` | POST | `/auth/me/mfa/totp/` |
| `confirmTotpEnrolment(code)` | POST | `/auth/me/mfa/totp/confirm/` |
| `removeTotp()` | DELETE | `/auth/me/mfa/totp/` |
| `regenerateRecoveryCodes()` | POST | `/auth/me/mfa/recovery-codes/` |
| `passkeyRegisterBegin()` | POST | `/auth/me/passkeys/register/begin/` |
| `passkeyRegisterComplete(credential, name)` | POST | `/auth/me/passkeys/register/complete/` |
| `renamePasskey(id, name)` | PATCH | `/auth/me/passkeys/<id>/` |
| `removePasskey(id)` | DELETE | `/auth/me/passkeys/<id>/` |
| `passkeyAuthenticateBegin(email?)` | POST | `/auth/passkeys/authenticate/begin/` |
| `passkeyAuthenticateComplete(credential)` | POST | `/auth/passkeys/authenticate/complete/` |
| `submitMfaChallenge(mfaToken, code)` | POST | `/auth/token/mfa/` |
| `resetUserMfa(userId)` | DELETE | `/auth/users/<id>/mfa/` |

### i18n

All strings under `auth.mfa.*` in `frontend/src/i18n/locales/{de,en,fr,it}.ts`. No hardcoded
user-facing text, per AGENTS.md.

---

## 8. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| `MFA_ENCRYPTION_KEYS` lost or not backed up | **High** — every TOTP secret becomes undecryptable | Enrolment refused when unset; system check + system-health warning; documented as a backup-critical secret; recovery codes and admin reset remain as escapes |
| Encrypting under `SECRET_KEY` instead | High — routine key rotation mass-locks users out | Rejected by design (§4.5); a dedicated, independently rotatable key set |
| Admins locked out on upgrade when policy is enabled | High | Grace period (default 14 days) plus a dismissible interstitial; enforcement only after `grace_until` |
| `WEBAUTHN_RP_ID` or `WEBAUTHN_ORIGIN` missing/misconfigured | Medium — all passkey ceremonies fail opaquely | System check warns and the production configuration check rejects empty/development values; documented in the Helm values |
| TOTP code replayed within its window | Medium | `last_used_step` written under a row lock (§4.1) |
| Cloned authenticator | Medium | `sign_count` regression detection, audited as `DENIED` (§4.2) |
| Audit log becomes an account-enumeration oracle | Medium | Public credential rejections are identical. Only admins can see the private delay reason (§5.6). |
| Recovery codes treated as a password | Low | Hashed, single-use, ten per issue, regeneration invalidates the old set |
| Users enrol then lose both factors | Medium | Admin reset (D3), audited |

---

## 9. Test plan

**Current recovery coverage.** `accounts/test_mfa_models.py` has nine device tests
including both rollover boundaries and four recovery tests for salted storage, bounded
verification, key rotation, ownership and replacement rollback. `accounts/test_recovery_codes.py`
covers interrupted migration and downgrade protection (one test), throttling, rollback and
legacy replacement (three), and PostgreSQL races between two logins, rotation and login, and
rotation and admin reset (three). The enrolment, passkey and notification suites check
one-time delivery, cache headers, link sign-in and post-commit notices.

**As shipped in PR 1**, ahead of the API-level tests below (which need the enrolment/login
endpoints landing in PR 2): `accounts/test_mfa_crypto.py` carries the spec's own
`MfaCryptoTests` (5) plus `RotateMfaKeyCommandTests` (3) and `MfaKeyConfiguredCheckTests` (2) —
10 total. `accounts/test_mfa_models.py` (not named above; added because the replay-protection
logic in `TotpDevice.verify()` ships now) carries `TotpDeviceTests` (9) and
`MfaRecoveryCodeTests` (2) — 11 total. `accounts/test_system_health.py` gains 2 tests for the
`mfa` probe. 23 tests, all passing alongside the full existing suite unchanged.

**As shipped in PR 2**: `accounts/test_mfa.py` carries `TotpEnrolmentTests` (14), `TotpLoginTests`
(7), `MfaDoorTests` (5, the OAuth doors moved out) and `MfaThrottleTests` (2) — 28 tests. Beyond
the tables below it also covers active-device re-enrolment refusal, DELETE, recovery-code
regeneration invalidating the old set, the status endpoint, and API-key refusal. OAuth's door
lives in `accounts/test_oauth.py` as `OAuthMfaClaimTests` (5: refused without an MFA `amr` value,
refused with no claim at all, accepted with one, accepted as a space-separated string, and a
provider without the requirement unaffected). TOTP tests pin the clock
with a `totp_step` helper so replay protection never collides with a real 30-second step. The
Passkeys, the policy, the removal guard and the admin reset shipped with PR 3 (below).

**Passkey coverage**: `accounts/test_passkeys.py`, 69 tests, driving py_webauthn end to end
through a small software authenticator (real `none` attestations, real ES256 assertions, nothing
about the library mocked): `PasskeyRegistrationTests` (14, including setup throttling), `PasskeyLoginTests` (18, including that a
successful login stamps `User.last_login`),
`PasskeyGatesThePasswordRouteTests` (7, the passkey-gated password / magic-link routes and the recovery-code second step), `PasskeyThrottleTests` (1), `MfaPolicyTests` (11), `MfaRemovalGuardTests` (6),
`MfaAdminResetTests` (7), `WebAuthnRpCheckTests` (4) and `PasskeyImpersonationTests` (1). These replace the illustrative
`PasskeyTests`, `MfaAdminTests`, `TotpEnrolmentTests` and `MfaDoorTests` tables below
(where such a table states a different count, the as-shipped list above is the shipped
one) and additionally cover replay of a spent ceremony,
wrong-origin and tampered-signature assertions, the zero-counter exemption, the grace-period
arithmetic (including an account far older than the policy), and recovery codes surviving a second
factor. Frontend: `tests/mfa.test.ts` covers the API client, the WebAuthn bridge and the gate's
decision table (`lib/mfaGate.ts`).

### Backend — `accounts/test_mfa.py` (new)

**`TotpEnrolmentTests`** (8 tests):

| Test | Asserts |
|---|---|
| `test_begin_enrolment_creates_unconfirmed_device` | Device exists, `confirmed_at` is null |
| `test_unconfirmed_device_does_not_gate_login` | `POST /token/` still returns a session |
| `test_confirm_with_valid_code_activates_and_issues_recovery_codes` | `confirmed_at` set, 10 `MfaRecoveryCode` rows, codes returned once |
| `test_confirm_with_invalid_code_is_refused` | 400, device stays unconfirmed |
| `test_begin_replaces_an_existing_unconfirmed_device` | Exactly one device row |
| `test_secret_is_never_serialized_after_enrolment` | No route returns `secret` once confirmed |
| `test_enrolment_refused_when_encryption_key_unset` | 503 `totp_not_configured` naming `MFA_ENCRYPTION_KEYS` |
| `test_removal_refused_when_policy_requires_a_factor` | 409 when no passkey remains |

**`TotpLoginTests`** (8 tests):

| Test | Asserts |
|---|---|
| `test_password_login_returns_a_challenge_not_a_session` | `mfa_required`, no auth cookies set |
| `test_challenge_exchange_sets_cookies` | Cookies present, `auth.login` with `method=password+totp` |
| `test_expired_challenge_is_refused` | 400 after `MFA_CHALLENGE_TTL`, `auth.mfa.challenge_failed` reason `expired_challenge` |
| `test_replayed_code_is_refused` | Second use of the same code fails, reason `replayed_code` |
| `test_recovery_code_completes_the_challenge_once` | First use succeeds and marks `used_at`; second fails |
| `test_a_code_with_a_lone_surrogate_is_refused_and_audited` | 400, `auth.mfa.challenge_failed` reason `invalid_code` |
| `test_account_without_a_factor_is_unaffected` | Response byte-identical to today's |
| `test_challenge_token_cannot_authenticate_a_request` | Presented as a bearer token → 401 |

**`UnreadableTotpSecretTests`** (4 tests), the first and third for a missing, wrong and malformed key:

| Test | Asserts |
|---|---|
| `test_sign_in_names_the_problem_and_still_takes_a_recovery_code` | A correct TOTP code → 503 `totp_unavailable`, no cookies, cause logged and audited; then a recovery code completes the same challenge |
| `test_a_request_without_a_valid_challenge_learns_nothing` | The usual 400 |
| `test_enrolment_confirmation_names_the_problem` | 503 `totp_setup_unavailable`, cause logged, device unconfirmed, no recovery codes |
| `test_enrolment_is_refused_with_a_malformed_key` | 503 `totp_not_configured` naming `MFA_ENCRYPTION_KEYS`, cause logged |

**`PasskeyTests`** (7 tests):

| Test | Asserts |
|---|---|
| `test_registration_stores_credential_and_audits` | Row created, `auth.passkey.registered` |
| `test_authentication_without_a_password_sets_cookies` | Session issued, `auth.login` with `method=passkey` (D1) |
| `test_sign_count_regression_is_refused_and_audited` | 400, `auth.passkey.sign_count_regression` with status `DENIED` |
| `test_multiple_credentials_per_user_are_allowed` | Two rows, both usable |
| `test_removing_one_leaves_the_other_usable` | Login still works |
| `test_credential_id_is_globally_unique` | `IntegrityError` on duplicate |
| `test_assertion_without_user_verification_is_refused` | An assertion with `uv=false` is rejected on the passwordless route — the guarantee ADR 0020 rests on |

Entry-point tests cover challenge-only credentials, successful MFA completion,
and direct issuance where local MFA does not apply. Provider MFA claim checks
are covered with the OAuth callback tests.

**`MfaAdminTests`** (4 tests):

| Test | Asserts |
|---|---|
| `test_admin_reset_removes_all_factors_and_audits` | TOTP, passkeys and codes gone; `auth.mfa.reset` with the admin as actor (D3) |
| `test_non_admin_cannot_reset_another_user` | 403 |
| `test_admin_cannot_read_any_secret` | No route exposes it |
| `test_policy_cannot_be_enabled_without_a_usable_encryption_key` | 400 and `ValidationError` from `AppSettings.clean()` for a missing and a malformed key |

**`MfaCryptoTests`** (6 tests) — `accounts/test_mfa_crypto.py`:

| Test | Asserts |
|---|---|
| `test_round_trip` | `decrypt(encrypt(x)) == x` |
| `test_second_key_still_decrypts_after_rotation` | A token from the old key decrypts when it is second in the list |
| `test_new_writes_use_the_first_key` | Re-encrypted token fails against the old key alone |
| `test_rotate_command_re_encrypts_every_device` | All rows decrypt under the new key alone |
| `test_missing_key_raises_mfa_not_configured` | Explicit exception, not a silent plaintext path |
| `test_malformed_key_raises_mfa_key_invalid_without_the_key` | Still a `ValueError`, even next to a good key, and the key is not in the message |

**`MfaThrottleTests`** (4 tests) covers the shared account limit across IPs on
`token/mfa/`, rejection of multipart uploads before charging that limit and the
per-IP fallback for invalid tokens and non-object bodies.

Expected new backend tests: **39**. Existing `accounts` and `audit` suites must pass unchanged —
an account with no factor must behave exactly as it does today.

### Frontend — `frontend/tests/mfa.test.ts` (new)

| Test | Asserts |
|---|---|
| `challenge response switches the login form to the code step` | State transition |
| `passkey button is hidden when PublicKeyCredential is absent` | Feature detection |
| `recovery-code toggle swaps the input and its validation` | 6-digit vs 10-char |
| `enrolment gate blocks after grace, is dismissible before` | Both branches |

`frontend/tests/account-recovery-codes.test.ts`: on the account page, regenerating after a cancelled
confirmation writes nothing; after an accepted one it writes once and shows the new codes.

Plus `npm run lint`, `npm run lint:style`, the hex sweep, `npm run test:unit`, `npm run build`.

### Acceptance criteria

- [x] A user can enrol a passkey and sign in with it **without entering a password** (D1).
- [x] A user can enrol TOTP, and a password login then requires a code.
- [x] A recovery code completes a challenge exactly once and is then dead.
- [x] Each of the seven doors behaves as §5.4 specifies, with a test naming it.
- [x] An admin can reset another user's factors, and `auth.mfa.reset` records who did it (D3).
- [x] The TOTP secret is never returned once the device is confirmed, and never stored in plain text.
- [x] `MFA_ENCRYPTION_KEYS` is independent of `SECRET_KEY`; rotating `SECRET_KEY` does not affect enrolled users (D4).
- [x] With the key unset, TOTP enrolment is refused with a message naming the setting, and `manage.py check` warns.
- [x] The optional `AppSettings.mfa_required` grace period is independent of mandatory privileged MFA for reads and writes.
- [x] Every enrolment, challenge failure, removal, reset and recovery use appears in the platform audit log.
- [x] Ordinary accounts with no factor keep the existing login path (`test_account_without_a_factor_is_unaffected`).
- [x] All new user-facing strings exist in de, en, fr and it.

---

## 10. Delivery plan

Three PRs, in order. Each is independently releasable.

| PR | Contents | Why this boundary |
|---|---|---|
| 1 ✅ | `mfa_crypto.py`, `MFA_ENCRYPTION_KEYS`, system check, `TotpDevice` + `MfaRecoveryCode` models and migrations, the `auth.mfa.*` audit types | The crypto and audit substrate, with no user-visible change — reviewable on its own merits |
| 2 ✅ | TOTP enrolment and the two-step login, the six other doors, throttling, `AccountProfilePage` security section, login challenge step | The first shippable factor |
| 3 ✅ | `WebAuthnCredential`, passkey registration and passwordless authentication, policy fields, enrolment gate, admin reset | The larger surface, once the flow it plugs into is proven |

ADR 0020 should be written alongside PR 1, recording two decisions a future maintainer will
otherwise re-litigate: that a user-verified passkey **replaces** the password rather than
supplementing it, and that the MFA key is deliberately independent of `SECRET_KEY`.
