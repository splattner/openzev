# Browser login lifetime and individual revocation

- Spec ID: SPEC-2026-browser-sessions
- Status: Completed
- Created: 2026-12-28
- Scope: Major
- Type: Change
- Related ADR: [0078](../adr/0078-browser-session-lifetime.md)
- Impacted areas: accounts, account security, maintenance, backups

## Scope and state

Every completed local, link, passkey or provider sign-in creates one
`accounts.BrowserSession`. A pending MFA challenge creates none.
All roles use the same account-scoped policy. Concurrent logins are unlimited.
API keys, analytics, push and price feed tokens remain outside it.
Django admin and upstream provider sessions are separate.

| Field | Storage and meaning |
| --- | --- |
| id, handle | Separate random UUIDs, primary key in signed `sid` and unique display selector respectively |
| user, version | Cascading User FK and positive integer copy of `session_version` |
| parent | Nullable self FK with cascade, only for an impersonated login |
| started_at | Original login timestamp |
| last_active_at | Indexed server timestamp, initially the login time |
| expires_at | Indexed immutable absolute timestamp, normally start plus 12 hours |
| device | String up to 32 characters, Chrome, Edge, Safari, Firefox or empty |
| refresh_digest, previous_digest | SHA-256 hex of current and immediately preceding refresh JTI, 64 characters, previous initially empty |
| rotated_at | Nullable timestamp of the latest successful rotation |

No raw agent, location, IP, JWT or refresh secret is stored in this table.
The existing five-minute OAuth maintenance task also prunes up to 1,000
expired logins per run and returns the count as `deleted_sessions`. Expiration
checks do not depend on the worker.
Backups exclude this ephemeral state. A nullable UUID on `OAuthState.login_id`
records which login authorized linking. Under the account lock, after provider I/O,
the callback requires the original active row and matching version. A login flow
without a linking account needs no local login.

## Authentication, renewal and termination

- Require a signed, unexpired access JWT (cookie or bearer) or refresh JWT
  (cookie only), active user, matching `sv`, `sid`, owner and row version, and
  continuing participant eligibility. A session ends at the earlier of
  `last_active_at + BROWSER_SESSION_IDLE` (30 minutes) and `expires_at`.
  `BROWSER_SESSION_ABSOLUTE` is 12 hours. Access JWTs last at most 60 minutes,
  refresh JWTs at most 12 hours, both capped by absolute expiry. Cookie max-age
  is transport cleanup only. Unsolicited dead cookies remain anonymous on public views.
- Serialize security writes on the user, then the login. For impersonation lock
  both users in primary key order. Require an active, non-admin target and an
  active admin issuer who does not need a password change. Check the original
  parent login and `impersonator_sv` on both access and refresh. The child’s
  absolute cap includes the parent deadline at issuance. The parked session
  ages independently. Only stop can clean up a stale issuer. It requires a valid
  child and the exact current parent refresh to restore, rotates it once and retires
  the child. The same collision and reuse rules apply to the parked refresh.
  Failed restoration clears the browser. Unrelated logins remain untouched.
- `POST /api/v1/auth/token/refresh/` retains CSRF and the refresh throttle.
  Recheck after waiting for locks, consume one digest, renew JTI, issue time and
  expiration, and recompute account fields. Retain signed origin, recovery deadline
  and assurance. Refresh never records activity. A collision with the immediately
  preceding digest within ten seconds returns 409 `refresh_conflict` without cookies.
  Other reuse ends this login and records a best-effort denied `auth.refresh.reuse`.
  Invalid or expired credentials return 401 without overwriting cookies in case
  a newer login has completed. Logout still revokes all sessions of the current
  main account and clears all four cookies. In impersonation it additionally
  retires the exact parked login without changing the admin’s account version.
  The logout audit includes the issuer. Stale credentials alone revoke nothing.
- A version bump also deletes login rows and pending OAuth codes. Self-service
  password writes and termination of other devices replace the locked current
  login under the new version, preserving handle, device, original start,
  activity, absolute cap and participant origin. Never renew recovery authority.
  Admin status changes and deactivation through the user API revoke all sessions.

## Self-service API

All paths below are relative to `/api/v1/auth/`. The new views require
`IsAuthenticated` under the default authentication classes. API keys are
default-denied. Cookie writes require CSRF. Overdue MFA enrolment permits
these protective operations. Impersonation permits activity only. Pending
password changes preclude inspection and revocation.

| Method and path | Body and response |
| --- | --- |
| GET `me/` | JWT sessions, including restricted setup profiles, add `session_context` (public UUID handle) and `session_remaining_seconds` (integer). Successful PATCH responses include both fields. API keys receive neither. |
| GET or POST `me/sessions/activity/` | Return `{remaining_seconds}`. Only POST advances last activity, using server time after revalidation. |
| POST `me/sessions/inspect/` | `InspectionInput` takes `{password}`, or `{begin_passkey:true}` for WebAuthn options then `{credential}`. Successful verification returns `{proof, sessions}`. |
| POST `me/sessions/{handle}/revoke/` | `RevokeInput` takes `{proof}`. End one owned login and its children. Clear cookies when ending the current login. Return 200 detail or 404 `session_not_found`. |
| POST `me/sessions/revoke/` | Same proof. Increment version, replace this session and end all others. Return 200 detail and cookies. |

Inspection has a 20/hour account throttle. Both revocation paths share a
separate 20/hour budget per login. Logout remains available if throttled. GET `me/mfa/` includes `session_verification`
with `password` and `passkey` flags indicating eligible credentials for this login.
Use a current password or a user-verified assertion with a separate five-minute
WebAuthn challenge namespace and counter checks. Independent sessions refuse
participant-derived credentials. No implicit approval from OAuth, link recovery,
sign-in time or earlier MFA. Passwordless users can use a passkey. Users with
neither can establish a local method under existing setup rules or use Logout.
A denial returns 403 `session_verification_failed` and audits
`auth.sessions.inspect_denied`. For five minutes the existing shared cache
holds a hash-keyed random approval bound to account, version, login, access JTI, refresh digest,
password state and passkey set. Atomic conditional deletion authorizes one
termination. Missing, stale, spent or mismatched approval returns 403
`session_proof_expired`. Successful termination audits `auth.sessions.revoked`
with scope `single`, `current` or `others`. No handles or proofs in audit metadata.

## Browser

`SessionInspection` contains a string proof and `BrowserSession[]` ordered by
descending last activity. Each item has string `id` (handle), `device`, booleans
`current` and `impersonation`, and ISO timestamps `started_at`, `last_active_at`
and `expires_at` (effective deadline at inspection). `SessionsCard` holds this
in component state only. The list and confirmation close together on action,
leaving Security, changing password or passkeys, or five minutes after inspection.

`AuthProvider` reports trusted foreground input at most once per 30 seconds.
Stop and sign-out controls send no activity for the outgoing login.
An interaction during a visibility check queues one update. Reads on visibility
and ten seconds before expiry have a five-second timeout and never extend idle
time. Subtract network time from each answer. Warn with two minutes left.
During required password or privileged MFA setup, use the deadline from
`me/` without sending activity requests. Both setup screens show the warning
before the application shell mounts.
At the last confirmed deadline, hide private content even offline or with a
request pending. A suspended tab can require a reload after another tab extends
the login.

The API wrappers mark cookie writes with `sessionWrite`. A switch binds the
new handle, while a replacement retains the existing page binding.
Axios shares one refresh per tab and serializes cookie writers via Web Locks
or a 30-second IndexedDB lease containing only a timestamp. Allow 15 seconds
each for acquisition and transport, then two seconds for lease cleanup. With
both mechanisms unavailable, simultaneous successful writes can race. After
a 409, replay only after a successful activity read for the same login.
The optional `X-OpenZEV-Session` header restricts cookie requests to the loaded
login. It cannot authenticate a request. Public views that authenticate
ambient cookies still reject a bound page after another tab switches logins.
Successful sign-in, impersonation and restoration return this handle for the
first identity read.

- Link, provider and invitation completion retire pending reads and clear queries.
  Verification waits for any MFA challenge. Both setup forms close on loss of
  the verified login.
- A login change or terminal refresh failure clears local identity and cached
  queries. Login explains why, and after a reload shows the current account if
  another tab signed in.
- Logout hides private content and waits for a same-tab impersonation switch
  before using its resulting handle. Defer the login page until logout settles.
  A failed request offers a retry bound to that handle. A login change removes it.

## Deployment and integration

Apply `accounts.0040_browser_session` after `0039_merge_login_credentials_and_recovery_codes`.
The table starts empty. Legacy access, refresh and parked cookies have no
trusted start time or rotation history and require fresh login. Drain stateless
readers before upgrading. Follow the [maintenance and rollback steps](../browser-session-upgrade.md)
including `retire_browser_sessions --confirm` before reverting.

Independent accounts migrations for privileged MFA and first use share the same
base. Merge all leaves in a separate dependency-only migration at integration.
Keep password-state-specific signed challenges and setup restrictions. Only a
verified independent login can supply `mfa_verified`. Preserve `mfa_setup_until`
and, while password setup is pending, `independent_setup`. The earliest of
`setup_until`, `initial_setup_until` and the MFA deadline caps the login even
after setup finishes, including through rotation and replacement.
Preserve independent-login provenance, overdue enrolment, privileged enforcement
under lock and MFA reset’s separate API and analytics credential retirement.
Keep the sensitive-action branch’s full proof checks on credential operations.
Its proof must never be interchangeable with a session inspection. Retain CSRF
bootstrap and rotation on sign-in, exact host-only cookie lookup and legacy
cookie retirement on both main and parked pairs when merging browser policy.
The JWT signing configuration is unchanged.

## Verification

`BrowserSessionTests` has 24 cases covering expiry, rotation, migration, page
binding, revocation scope, privacy, approval, CSRF, keys, setup and impersonation.
`ConcurrentRefreshTests` checks competing transactions on PostgreSQL. OAuth
coverage includes revocation during provider I/O. The Axios unit tests exercise
tab collisions and account changes. The mocked browser spec checks confirmation,
narrow and desktop layouts and console errors.
