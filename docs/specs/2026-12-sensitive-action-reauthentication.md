# Feature Spec: Confirmation of credential operations

- Spec ID: SPEC-2026-sensitive-action-reauthentication
- Status: Completed
- Scope: Major
- Type: Change
- Created: 2026-12-27
- Related ADRs: [0065](../adr/0065-sensitive-action-reauthentication.md), 0020, 0022, 0034
- Impacted Areas: backend, frontend, docs

## 1. Outcome and scope

A browser session alone cannot enrol or remove credentials, replace recovery
codes or issue a new API key. Session lifecycle, bulk sign-out, global MFA
policy, impersonation, account deletion, existing key revocation and controlled recovery retain
their own rules. Analytics, price feed and energy push tokens retain their
separate domain-specific permissions. This contract covers the REST API,
excluding the separate Django staff site.

## 2. Protected operations

Under `/api/v1/auth/`, authenticated writes retain all existing checks,
including CSRF for cookies, role, ownership, participant provenance and MFA
enrolment policy. Require fresh proof before the following writes.

| Resource | Operation |
| --- | --- |
| `me/mfa/totp/` | POST starts enrolment, DELETE removes the device |
| `me/mfa/recovery-codes/` | POST replaces the set |
| `me/passkeys/register/begin/`, `me/passkeys/{id}/` | POST starts registration, PATCH renames, DELETE removes |
| `oauth/link/{provider}/`, `me/social-accounts/{id}/` | POST initiates linking, DELETE unlinks |
| `me/api-keys/` | POST issues a key |
| `me/change-password/`, `me/email-change/` | POST retains current password validation and adds verification when local factors exist |
| `users/`, `users/{id}/mfa/`, `users/{id}/` | Verify the acting admin for POST account creation, DELETE MFA reset and PUT/PATCH changing email, username, role, forced password setup or reactivating an account |
| `oauth/providers/config/`, `oauth/providers/config/{id}/` | Admin POST, PUT, PATCH and DELETE verify the acting administrator |

The same admin check applies to `POST /api/v1/zev/zevs/create-with-owner/`
when the wizard creates a new account and issues a temporary password.
Using an existing account leaves the credential unchanged.

Refuse removal of the last passkey or external login with 409
`last_login_method` when there is no password, other passkey or enabled
independent social account left. MFA policy may also refuse removal.

## 3. Wire protocol

1. A protected write without proof returns 403 `reauth_required` before
   mutation. Its `params` contain string `user_id`, `methods` (strings) and
   `challenge` (timestamp-signed, including a random nonce).
2. POST `me/reauth/` (`ReauthenticateView`, `IsAuthenticated`, account
   throttle `auth_reauth` at 20 requests per hour by default, configurable
   via `AUTH_REAUTH_THROTTLE_RATE`) with `challenge` and
   `method` within five minutes. It is available during overdue MFA setup.
   API keys and impersonation cannot verify. A pending account may only
   verify a signed challenge to set its first password or change its existing
   password, depending on whether it has a usable password. Password changes
   share the verification budget. Starting a passkey check has a separate
   per-account counter with the same limit. Both requests to change an email count toward its separate limit.
   - `password` requires `password` and, when the account has a local
     factor, `code` from the authenticator or a single-use recovery code.
     The existing verifier handles format, replay and key availability.
   - `begin_passkey` returns WebAuthn request options (200). Submit the
     assertion as `credential` with `passkey`. Scope challenges separately
     from login, require user verification, verify origin, RP, owner and
     counter, and advance the counter under lock. Participant-derived
     passwords and passkeys cannot authorize an independent session.
   - For the restricted bootstrap below, `send_email` sends a random
     single-use code (202). Submit `email` with `email_code` and any
     required local `code`. A failed check leaves the email code usable. A resend
     replaces it without extending the original deadline. Queue no secret in a
     background job. Send the code after releasing the account lock.
3. Success returns 200 `{proof: string}` with `Cache-Control: no-store`.
   This never signs in, extends a session, changes cookies or updates
   `last_login`. Verification failure returns 400 `reauth_failed`, invalid
   or expired proof returns 403 `reauth_expired`, missing eligible credentials
   return 403 `reauth_unavailable`. With no remaining method after a setup
   window, 403 `reauth_setup_expired` directs the user to password recovery
   and `reauth_link_expired` to participant sign-in. Delivery and TOTP key
   failures return 503 `reauth_mail_failed` or `totp_unavailable`.
4. Repeat the same write with `X-Reauth-Token`. The random 32-byte proof
   is indexed by its SHA-256 digest in the default cache. Its value holds
   the session binding, HTTP method and path, and a five-minute absolute
   deadline. The scope excludes the request body. Compare and delete the
   value atomically after checking the binding under the account row lock.
   Even a later transaction rollback requires fresh confirmation.

The session binding is a keyed digest covering user ID, session version,
access token JTI, password hash and origin, email, active TOTP ID, passkeys,
recovery set and linked identities with provider revisions and provenance.
Revocation, account switch, refresh and credential replacement invalidate
outstanding authority. Successful verification emits `auth.reauthenticate`
with the method. Failed verification records a reason distinguishing invalid
credentials, invalid or replayed codes and unavailable authenticator keys. A counter
regression also emits `auth.passkey.sign_count_regression`. Never
log challenges, codes, assertions, proofs, passwords or key secrets.

## 4. Multi-step changes and first use

- TOTP confirmation requires the pending device and its cached session
  binding. Passkey completion requires the session-scoped registration
  challenge and binding. A missing or expired continuation fails closed
  (TOTP 403, registration 400). A new enrolment replaces an abandoned one.
- OAuth link state carries the account, session version and participant
  origin. Keep the browser binding and require a cached continuation for
  this state and provider revision before the exchange. Recheck the live access token, user,
  enabled provider and any required MFA claim after provider I/O. Keep
  linking refusals for changed provider policy or missing MFA on the account page. No
  continuation outlives the original proof. A new identity matching an
  existing verified address redirects with `link_required`. The user signs
  in through an existing method and explicitly links it. New-account
  provisioning and established identity sign-in remain separate.
- `me/set-initial-password/` keeps its eligibility check. Completed signup,
  invitation and temporary-password sign-in can carry `initial_setup_until`
  (Unix seconds, 15 minutes, no renewal on refresh). It authorizes only
  initial password setup. A completed participant link gives the existing
  timed password recovery permission. A credentialless participant may
  begin a first passkey within that window and must finish within the
  lesser of five minutes and the remaining window. Preserve participant
  origin on all derived credentials. Otherwise require fresh proof.
- Only a passwordless account without passkeys and with an enabled,
  independent linked provider attesting the same mailbox may use email
  confirmation to establish a first password or passkey. Honor an omitted
  verification claim only under the provider's explicit trust setting.
  When a migrated provider identity proves the account's verified mailbox
  at login, retain that email and its verification flag for first use. Preserve
  an omitted claim as absent. A participant-derived identity must supply
  an explicit true claim to upgrade through provider sign-in.
  Participant sessions cannot use this route. Email alone never authorizes
  arbitrary changes. Keep mailbox reset, participant recovery and operator
  recovery available under their existing eligibility checks.

## 5. Client, notifications and tests

`ReauthenticationDialog` handles the coded 403 on the auth client using
`ReauthChallenge`. Hold one request in memory, verify the current account and
session before retry, refresh cached MFA status even if the write subsequently
fails, and retry once with a per-request header. Cancel on
navigation, session change or dismissal. An expired verification or a 401
during confirmation closes the dialog and tells the user to start again. Do not store the proof in shared defaults,
URLs or browser storage. Reuse the existing current-password input for
password and email changes. After a failed check let the user correct that
password in the dialog and use the correction for the retry.

Send owner notices for `login_linked`, `login_unlinked` and `api_key_created`
with the provider or key name. Omit secrets. Queue admin reset notices after
commit. Security notices and setup codes follow the request language
(Italian for `it` and `it-CH`, English otherwise).

## 6. Deployment and recovery

No schema migration. Deploy matching backend and SPA together, drain old
application instances and allow the custom header through the proxy without
logging it. Keep signing keys and the default Valkey/Redis cache shared by
all instances. Local-memory cache is suitable only for a single process.
Verify outbound email before rollout. Tell SSO operators that users matching
an existing address must explicitly link their provider. Restart in-flight setup, linking or
WebAuthn ceremonies after deployment. Previously established identities
remain linked. Old clients will receive a challenge until reloaded.
Rolling back requires replacing both builds and restores the previous,
weaker checks. Local credentials survive provider deactivation. Disable the
openZEV account too when removing someone’s access.
