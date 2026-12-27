# Feature Spec: Participant onboarding link (phase 1)

- Spec ID: SPEC-2026-participant-onboarding-link
- Status: Completed
- Scope: Major
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-09-12
- Related Issues: [#712](https://github.com/splattner/openzev/issues/712)
- Related ADRs: [ADR 0034](../adr/0034-participant-links-never-sign-in-independent-accounts.md)
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

The roadmap carries *"Participant self-service onboarding via email auto-link"*
(PVshare model: an owner adds a participant, the participant visits a link and
is in — no admin invite flow). Issue #712 found that the mechanism for this
already existed in `accounts.magic_links` (tier 2 of the invoice-access
feature), but its only door was an invoice token — a participant could not get
in before their first bill existed, which is precisely the onboarding moment
this item is about.

It also found something #712 didn't originally scope: three separate places
minted a real, transmitted temporary password for a participant —
`send_participant_invitation` (emailed), `ParticipantSerializer.create()`
(shown once in the UI on every participant creation, unconditionally), and the
admin console's `create-account` action (shown once, admin-only). All three
have the same failure mode `docs/specs/2026-09-participant-invoice-access.md`
§1 already diagnosed for the invitation mail: a password chosen under duress,
for an account most participants activate once a year, is a password nobody
remembers by the next billing period.

**Outcome:** a participant account is never issued a real password by any of
these three paths any more. Instead, each produces (or reuses) a per-participant
bearer link — clicking it signs the participant in, creating the account
lazily if needed. The link is reusable within a 30-day lifetime
(`zev.onboarding.ONBOARDING_LINK_LIFETIME`) and revocable rather than one-shot, so
it doubles as the participant's ordinary way back in, not just their first one,
without leaving an immortal credential behind.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Backend — model | `zev.ParticipantOnboardingToken`: per-participant, reusable bearer link with a 30-day expiry |
| Backend — service | `zev.onboarding`: generate/resolve/revoke, mirrors `invoices.access_tokens` |
| Backend — service | `zev.services.ensure_participant_account` rewritten to never mint a usable password for a participant-role account |
| Backend — service | `send_participant_onboarding_link` (emails), `get_participant_onboarding_link` (does not) |
| Backend — API | `POST /zev/participants/<id>/send-onboarding-link/`, `.../onboarding-link/`, `.../revoke-onboarding-link/` |
| Backend — API | `POST /api/v1/public/onboarding/consume/` — unauthenticated, signs in |
| Backend — removed | `send-invitation` and `create-account`'s password-minting behaviour; the `participant_invitation` email template |
| Backend — audit | `AuditEventSource.ONBOARDING_LINK`; `participant.send_onboarding_link`, `participant.onboarding_link_created`, `participant.revoke_onboarding_link`, `participant_onboarding.consumed` |
| Frontend | `ParticipantOnboardingPage` at `/join/:prefix`, outside `ProtectedRoute` |
| Frontend | Participants page: send/copy/revoke actions, an Invitation status icon |
| Docs | This spec; `docs/ROADMAP.md` updated to reference it |

### Out of scope (phase 2, not built here)

- **Self-service `/join` with an email field.** Phase 1 only emails a link to
  an address the operator already put on the participant's record. A form
  where a stranger types an email and a link goes out on a match is a
  different trust model — it downgrades the invoice-access spec's "no address
  field to probe" property from *removed* to *mitigated* — and needs its own
  flag, separate from anything phase 1 touches.
- **A per-community `/join/<zev-slug>` variant.** Considered as a middle
  ground for phase 2, not needed for phase 1.
- **Custom username on account creation.** The removed `create-account`
  action accepted an operator-chosen username. `ensure_participant_account`
  always derives one from the participant's name/email now; preserving the
  override was judged not worth threading through a function used by every
  participant save. An operator who needs a specific username can still
  rename the account afterwards via the existing edit-user action.
- **Existing participant accounts.** Passwords and pending-change flags survive
  synchronization and link generation. Origin marking and its one-time session
  revocation are defined in §4. Only completed link authentication retires pending
  credentials when `must_change_password=True`; that flag does not establish origin.

## 3. What this replaces, and why it is a removal rather than a new door

`docs/specs/2026-09-participant-invoice-access.md` §2 lists "replacing the
password invitation" as out of scope for that spec, because tier 2 there was a
genuinely different entry point (from paper already in hand). Phase 1 here is
not that: it occupies the *same* workflow slot as `send-invitation` and
`create-account` — operator-triggered, per-participant, reachable from the
same pages. Shipping both would leave two ways to onboard a participant with
different security properties and two audit trails, with the weaker one still
wired to the default button. So this phase removes them outright rather than
adding a third option:

- `POST /zev/participants/<id>/send-invitation/` and its
  `{username, temporary_password}` response — **gone**, replaced by
  `send-onboarding-link`.
- `POST .../create-account/` — **gone**, replaced by `onboarding-link`, which
  returns a link and also works when an eligible account is already linked (see §5).
- The `participant_invitation` email template — **gone**, including any
  operator customisation of it (data migration deletes the row). The
  replacement, `participant_onboarding`, is templatable again from its own
  shipped default, with `{link_url}` instead of `{username}`/`{temporary_password}`.

This is a breaking API change and a template reset; both must be called out
explicitly as removals when this ships in a release.

## 4. Data model

### `ParticipantOnboardingToken`

```python
class ParticipantOnboardingToken(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    participant = models.ForeignKey(Participant, on_delete=models.CASCADE,
                                     related_name="onboarding_tokens")
    prefix = models.CharField(max_length=32, unique=True, db_index=True)
    secret_encrypted = models.TextField(editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ["-created_at", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["participant"],
                condition=models.Q(revoked_at__isnull=True),
                name="one_unrevoked_onboarding_token_per_participant",
            ),
        ]
```

**Lifetime.** A freshly minted token expires 30 days out
(`zev.onboarding.ONBOARDING_LINK_LIFETIME`). Migration `0028` backfills
outstanding rows with `created_at + 30d` in one statement and then makes the
column non-nullable, so every row carries an expiry and no code path can mint
an immortal link. Migration `0029` adds a partial unique constraint (one
unrevoked link per participant) after revoking older duplicates, so rows
minted by the earlier race-prone implementation cannot fail the upgrade.

**Standards exception.** This revocable 30-day invitation is an explicit exception
to the single-use and ten-minute out-of-band limits in
[ASVS 5.0.0 §§6.5.1 and 6.5.5](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md).
It supports repeat access before a participant has a password or an invoice.
Issuance and redemption refuse accounts for which `requires_independent_login`
is true. Enrolled second factors still apply. The separate on-demand invoice
sign-in link is single-use and expires ten minutes from issue.

Shaped after `invoices.InvoiceAccessToken`, not `accounts.MagicLinkToken`:
**reusable within its lifetime**, rather than one-shot and 10 minutes. A one-shot
token solves "get the participant in once" and reopens "get them in the
second time" a step later — on their next visit they have no password and no
invoice to scan, exactly where they started. A reusable link, killed by
explicit revocation, by expiry, or once the participant sets their own
password (`POST /auth/me/set-initial-password/` revokes the account's links),
is what lets the same emailed link double as the participant's ordinary way
back in. The indexed prefix selects the row. The `secret` property decrypts
the [stored credential](2026-12-stored-credentials.md) for copy, resend or
constant-time verification. An unreadable secret gives the same public
refusal as an invalid link. Copy and send report 503 and retain the row.

### `ensure_participant_account` (rewritten)

The single function every account-creating path now goes through
(`ParticipantSerializer`, the onboarding actions, `accounts.magic_links`).
New participant-only accounts are passwordless with `must_change_password=False`.
Existing accounts preserve their password, origin and pending-change flag through
participant edits, onboarding copy/send and invoice sign-in-link requests.

**Leaves an account with its own login untouched** when it also happens to be
linked as a participant (eligibility below). Its password, email and name are unchanged: participant edits
must not alter its authentication identity. Only an account without its own
login follows its participant record (`sync_participant_user_fields`).

### No link signs in an account with its own login

`requires_independent_login(user)` is true for an admin, `may_create_zev`,
`independent_login_required`, any grant row, any current team membership,
or any issuer/representative role
linked through a party or participation, including ended and future rows.
`link_account_for` raises `LinkRefused` before issuing a link for these accounts.
An unlinked managing party instead raises `login_setup_required`: it needs an
access invitation. Onboarding and invoice consumption recheck eligibility;
rejected magic tokens are spent. Public requests keep their non-enumerating
responses (invoice request 202, bad onboarding link 404, bad magic link 400).

Independent authentication remains required after accepted access is revoked,
including same-day grants that leave no history row. `User.independent_login_required`
(default false, not editable) records promotion, invitation acceptance and admin/
self-setup privileges. Demotion does not clear it. It has no application reset:
recovery establishes independent credentials rather than restoring participant links.
The relationship checks also cover pending invitations and unsupported legacy writes;
the flag preserves policy after those relationships disappear.

**Upgrade.** `accounts.0025_backfill_independent_login_required` uses historical
models to set the flag for existing admins, superusers, `may_create_zev` accounts,
all grant holders (including pending invitations), and accounts linked through
`Party.user` or `Participant.user` to an issuer/representative party. Ended and
future grants and roles count; landowner roles and participant-only accounts do
not. It depends on `accounts.0024` and `zev.0038`, uses the migration connection's
database alias, and updates only the flag without changing passwords, revoking
sessions or API keys, or consuming onboarding/magic tokens. Subsequent profile
saves also preserve existing credentials and sessions. Passwordless legacy
accounts are included without credential validation. Reversing the data migration
is a no-op, so rolling back the backfill alone does not clear protection.

| Account state | Participant links | Permanent flag |
|---|---|---|
| Participant only | Allowed | False |
| Pending access invitation | Refused through grant/role relationships | False unless already protected or backfilled on upgrade |
| Accepted access, admin or self-setup privileges | Refused | True |
| Independent access subsequently revoked | Refused | Remains true |
| Unaccepted invitation cancelled, no other protected relationship | Allowed again | Remains false |

**Credential ownership.** Link holders may enroll credentials for participant
access; these credentials never establish independent access (ADR 0035).
Origin fields below are non-editable booleans, default false, excluded from API serializers:

| Credential/state | Origin field | Recorded from |
|---|---|---|
| Password | `User.password_from_participant_link` | Password-writing session |
| TOTP | `TotpDevice.from_participant_link` | Setup OR confirmation session |
| Passkey | `WebAuthnCredential.from_participant_link` | Registration session |
| Recovery code | `MfaRecoveryCode.from_participant_link` | First factor's origin, or explicit regeneration session |
| OAuth linking state | `OAuthState.from_participant_link` | Initiating session |
| Legacy social identity | `SocialAccount.from_participant_link` | Backfill's missing mailbox proof |

Link-issued access/refresh JWTs carry `src=participant_link`. Password/passkey
login inherits the credential's origin; MFA challenges carry `participant_link`.
Refresh and replacement sessions retain it. Access and refresh reject this source
whenever `requires_independent_login` is true. Normal profile saves cannot restore
retired password state; trusted recovery is specified in the community spec §5.6b.

Credential origin and recovery authority are separate. Only a completed onboarding
or invoice-link login grants the fixed 15-minute recovery permission defined in §5.
Password/passkey login and session renewal preserve `src=participant_link` without
granting or renewing that permission. Recovery writes a participant-derived password,
retires sessions and links, and never supplies independent proof for promotion.

`has_independent_login_credentials` accepts an unmarked, unexpired usable password, unmarked
passkey, or unmarked social identity on an enabled provider. TOTP and recovery
codes alone do not qualify. Otherwise access creation uses an inactive-account
invitation; direct promotion fails until an invitation exists. Verification
establishes an independent session for fresh enrollment.

OAuth linking also requires the initiating browser's binding cookie;
see [account creation §5.7](2026-10-account-creation-and-sign-in.md#57-oauth).

OAuth linking records `OAuthState.session_version` (`PositiveIntegerField`, nullable,
non-editable) from the locked initiating account. Login states leave it null. After
provider I/O, the callback locks the active account and requires the recorded version
to match before writing an identity; missing versions and revoked sessions are refused
with `session_revoked`. It checks ownership of the row returned by `get_or_create`
before changing trust. Deleted linking accounts cannot become login flows.
Both link flows also require the [fresh credential proof](2026-12-sensitive-action-reauthentication.md)
and the initiating access JWT at callback. Independent linking accepts a different provider email.
Participant-origin linking and marked legacy social login require a
nonempty provider email, `email_verified is True`, and a case-insensitive match to
the current account email. Proof clears the social marker; failure uses
`email_not_verified` and audits refusal. A deleted account is refused normally.
Manager-maintained participant addresses cannot be changed (`403 managed_email`);
other accounts with participant-derived passwords also fail reauthentication (`403 no_password`).
Confirmation rechecks password origin, hash, active state and email under the lock.

**Legacy credential origins.** `accounts.0029_mark_legacy_participant_credentials`
marks local credentials on unprotected accounts linked through
`Participant.user` or `Participant.party.user`. It increments session versions and
deletes pending OAuth exchange codes. All legacy account-linking states expire because
they lack session binding; ordinary OAuth login states remain. Social identities remain
independent only when stored claims verify the account email (trimmed, case-insensitive).
Other identities must prove it at login or are removed on promotion. Passwords/factors
remain usable for participant access. API keys and credentials on protected or unattached
accounts are unchanged.
Unknown legacy origins may require an invitation despite an originally independent
password. Reversing the migration restores neither trust nor sessions.
Deployment must drain old code before migration; see the
[maintenance rollout](../credential-provenance-upgrade.md).

`protect_account_login` locks the user. Already-protected accounts are unchanged,
including between invitation acceptance and password enrollment. Otherwise it requires
an independent login
or pending invitation (else `ValidationError` on `credential_field`) before changing
credentials. It clears a marked password with `set_unusable_password`, resets
`password_from_participant_link` and `must_change_password`, deletes marked TOTP devices,
passkeys and recovery codes, then retires sessions, API keys, onboarding links and magic
tokens. Marked legacy social identities are also deleted; independent local
credentials and proven social accounts survive. Pending
invitations can repeat retirement until acceptance. MFA challenges carry the
session version, so revocation also retires them. API-key creation, initial password
setup, password changes, signing out other devices, TOTP setup/confirmation/removal,
recovery-code regeneration and passkey registration/removal use
`accounts.session_revocation.lock_current_session(request)` inside a transaction.
It reloads and locks the account, then rejects deleted/inactive accounts or a stale
session version with 401 before writing credentials or issuing fresh cookies.
The lock remains held through credential writes and JWT issuance, so a request
authenticated before promotion cannot renew its retired session.
User locks use `User.objects.locked()`, which requests `no_key` when supported by
the backend.
Lock order is parties ordered by id → users ordered by id → participant → token/grant.
`lock_participant_account` requires an outer transaction that holds the locks through
the writes. It locks old and new links, then rechecks them under the participant lock;
a change raises `ValidationError`; callers can refresh and retry.
Lookup reloads both related objects. With `for_save=True`, links outside `update_fields`
are refreshed, while unchanged cached objects are preserved. Empty saves do nothing;
partial saves limited to notes, dates and allocation weight without pending
party edits use an update conditional on `anonymized_at IS NULL`. They skip
link locking and invalidate the access cache directly. `Participant.clean()`
is advisory.
[Anonymisation](2026-12-participant-retention.md) revokes the participant's
onboarding tokens and unlinks the account. Both minting and resolution exclude
anonymised participants. Other memberships' links remain independent.

Full saves refuse to recreate deleted participants. Link-writing saves enforce promotion
checks under the locks. Participant updates repeat the immutable-party and protected-account
admin checks after locking. Grant creation locks an existing account before its duplicate-grant
check, so a concurrent grant for the same account is refused with 400.
Onboarding consumption locks and rechecks the token after locking the participant,
before creating an account, and holds the user and token locks through JWT issuance.
Invoice JWTs use the version read under
that lock, so concurrent promotion invalidates them. Onboarding email delivery
runs after the service transaction; delivery failure leaves the token available
for retry through the same send action.

Account-link saves accept field names and attnames (`user_id`, `party_id`).
Managing role identity and grant recipient/ZEV are immutable: end/revoke and
create instead. Saving a role or grant deleted in the meantime raises `ValidationError`. Grant creation, managing links and promotion of existing accounts to admin or
self-setup privileges require credentials or a pending invitation, with model
`clean()` validation for admin forms. Supported
writes use services or guarded `save()` paths; bulk updates, raw SQL and fixtures
bypass these hooks. Archive import leaves accounts unlinked; ZEV restore explicitly
protects newly managing accounts before committing, and its plan reports a
`login_setup_required` conflict for one without a login. Whole-instance restore restores
account policy from its schema-compatible snapshot.

## 5. API contracts

| Endpoint | Method | Auth | Requires email | Effect |
|---|---|---|---|---|
| `/zev/participants/<id>/send-onboarding-link/` | POST | manager/admin, zev-scoped | Yes (400 otherwise) | Ensure account + token, email after the service transaction; 400 refusal for protected accounts (audited `DENIED`) |
| `/zev/participants/<id>/onboarding-link/` | POST | manager/admin, zev-scoped | No | Ensure account + token, return the link; same 400 refusal as send |
| `/zev/participants/<id>/revoke-onboarding-link/` | POST | manager/admin, zev-scoped | — | Revoke the active token; account untouched |
| `/zev/participants/<id>/unlink-account/` | POST | **admin only** (unchanged) | — | Detach the account **and** revoke the active token |
| `/api/v1/public/onboarding/consume/` | POST | [SignInCsrf](2026-03-community-and-access.md#51-jwt-authentication), no session required | — | Check JSON and CSRF before resolving `{prefix, s}`, ensuring the account and signing in. Protected accounts return 404 like any bad link (audited `participant_onboarding.consumed`, `DENIED`) |

Send and copy return 503 `credentials_unavailable` when credential storage is
unavailable. A missing email remains a 400. If delivery fails after issuance,
send returns 503 `onboarding_delivery_failed` and audits a failed attempt.
The account and link remain in place. Refresh the submitted community’s
participant lists and show a translated error only in the current scope.
Never retry automatically because the email might have arrived.

Send/copy return 400 `{"code": "own_login_required", "error": "This account must use its existing login."}` for protected accounts, or 400 `{"code": "login_setup_required", "error": "Give this party an access invitation before creating a participant login."}` for an unlinked managing party. Both refusals are audited `DENIED` with the code in `metadata.reason`.

If links change during locking, copy/send/link/unlink and participant edits return
a 400 validation error; a participant removed after lookup returns 404. The caller
can refresh and try again. Public onboarding
consumption keeps its generic 404, and magic-link requests keep their non-enumerating
response. Missing target parties/accounts produce field validation errors on saves.

`onboarding-link` is available to managers for participant-only accounts;
`link-account` remains admin-only. The Participants page's "copy onboarding
link" action calls `onboarding-link`.

`unlink-account` locks and rereads the participant's links before refreshing admin
authority. Detachment, token revocation and the success audit share one transaction.
A consume request that resolved the token before unlink must recheck it under lock;
it cannot recreate an account or issue a session after revocation commits.

Authenticated password writes (`set-initial-password`, `change-password`, `reset-password`)
retire the account's onboarding and outstanding magic links. Audit metadata records
`onboarding_links_revoked` and `magic_links_revoked`; the caller keeps fresh cookies
without recovery permission, and `password_changed` is scheduled after commit.
The emailed `password-reset/confirm` door also retires both kinds of link, with the
same audit counts, but signs out every session and schedules `password_reset` after
commit without issuing cookies. Its signed token is fully revalidated under the user lock.

`zev.onboarding.resolve(prefix, secret)` uses the same
[credential checks as invoice links](2026-09-participant-invoice-access.md#5-api-contracts)
before lookup and comparison. It then checks expiry and ZEV status.
The consume endpoint returns 429 at the per-IP limit and 400 for invalid JSON.
After parsing and throttling, malformed credentials, non-object JSON bodies
and unknown, revoked or expired links all return 404 with
`{"detail": "This link is not valid."}`. These failures create no account,
issue no cookies and leave `last_used_at` unchanged.

`get_or_create_for_participant`
revokes an expired active token and mints a fresh one (new secret, never an
extension), so "copy onboarding link" / "resend" always hands out a live link.
Concurrent copy/send requests serialize on the participant row; the loser returns
the winner's link. The partial unique constraint is the backstop.

### Password setup and explicit recovery

Decision and alternatives: [ADR 0036](../adr/0036-explicit-participant-link-password-recovery.md).

Valid onboarding consumption locks party → user → participant, then re-resolves
the token's secret, expiry, revocation and disabled-ZEV status before synchronizing
the current account. A request waiting behind password recovery cannot use a
token read before its revocation. Both onboarding and magic-link consumption
use `accounts.magic_links.retire_pending_password` to clear the password and flag
only when `must_change_password=True`, after full authentication, including MFA.
Retirement also clears the temporary deadline, revokes previous sessions and
discards OAuth exchange codes before issuing the participant session. The
issued first password remains ineligible for reuse. Issuing a challenge,
failing it, or abandoning it leaves credentials unchanged.
An unflagged chosen password survives sign-in. Inactive accounts are refused by
both link doors without changing pending credentials.

After completed eligible link authentication (including any MFA), JWTs carry
`password_recovery_until`, an absolute Unix deadline from `PASSWORD_RECOVERY_WINDOW`
(15 minutes). Refresh preserves it; `/auth/me/` exposes it as
`password_recovery_expires_at: ISO datetime | null`. Sessions without a future
integer claim skip account-eligibility queries.
Ordinary password/OAuth/passkey sessions, API keys and impersonation have no recovery permission.

`POST /auth/me/reset-password/` takes `{new_password}`. Under the user lock it
checks the JWT's account id, current session version, live deadline and independent
login boundary. Missing/expired/ineligible authority returns 403 with
`code=password_recovery_required`; stale sessions return 401. [Password policy](2026-03-community-and-access.md#password-policy)
failures return 400 with `code` and `detail` without changing credentials or spending permission.
Success validates and stores the password, clears `must_change_password`, bumps
the session version, revokes all unrevoked onboarding links and outstanding magic
tokens across the account's communities, and reissues caller cookies without
recovery authority. API keys keep their separate semantics. Cookie requests require
CSRF; API keys are denied; MFA-enrolment policy exempts this self-protective endpoint.
No browser throttle is added: this authenticated action does not guess a credential,
and success invalidates its permission through the session-version bump.
Audit `password.reset` records success/denial, with success counts
`onboarding_links_revoked` and `magic_links_revoked`; successful recovery schedules
the existing `password_changed` notification after commit. All three password
endpoints share `_finish_password_change` for retirement, cookies and notification.
Session revocation also discards pending OAuth exchange codes; callback issuance and
exchange serialize with it under the user lock. Profile updates save only supplied
fields, and ordinary model saves/hash upgrades cannot restore a replaced password
(community-and-access spec §5.6b).
These authenticated password audits share their credential-write transaction; a failed insert rolls
back the password, session version and retired links. No password or bearer secret
is recorded. Magic-link issuance uses the same user lock, so tokens cannot be inserted
inside an uncommitted retirement; later authorized issuance remains possible.

Account → Security offers first-time setup without an old password via
`set-initial-password` when `has_usable_password=False`. Existing passwords use
the ordinary change form, with an explicit recovery action while link authority
is live. Expiry disables recovery and asks for fresh link sign-in. Selection is tied
to the displayed deadline; a changed/removed permission returns to ordinary change
without clearing entered fields. Successful writes show success even if the subsequent
profile refresh fails; refresh errors separately ask the user to reload. Signup,
invitation and passwordless independent-account setup retain their existing gate.
Participant-only email addresses remain manager-maintained even after password setup
(`can_change_email=False`); both email-change request and confirmation enforce this.
Passwords already wiped cannot be restored; the participant chooses a new one.

`ParticipantSerializer` gains a computed `onboarding_status` field —
`not_sent` / `sent` / `active` / `revoked` / `expired` — read from the participant's most
recent token, not from whether an account exists (one is created eagerly by
every save regardless of whether anyone has been invited yet, so its mere
existence says nothing about progress).
It also carries `onboarding_link_expires_at` (ISO datetime of the latest
non-revoked link — present even when that link has already expired, so the
operator sees *when* it died — `null` only when no link was ever sent or the
latest was revoked), and the `onboarding-link` /
`send-onboarding-link` responses carry a top-level `onboarding_expires_at`
alongside `onboarding_url`, which the Participants page shows under the link
(`pages.participants.onboardingLinkExpires`).

## 6. Frontend

- `ParticipantOnboardingPage` (`/join/:prefix#s=`) accepts reusable invitations.
  `LinkEntry` also reads legacy `?s=` links and removes the credential before
  mounting the page. Only the POST body carries it to the API.
  Only a missing or rejected link shows the invalid-link message. As on
  `MagicSignInPage`, [rate limits and temporary failures](2026-12-api-error-codes.md)
  show a retry message and a link back to sign-in. The page never retries automatically.
- All states show the [localized notice](2026-03-admin-governance-and-settings.md#94-adminsystemsettingspage) inline. Sign-in waits for startup and earlier sign-ins in this document, independently of notice loading. Direct success sets an `onboardingComplete: true` history marker and shows **Open my account**. Reopening that marked history entry redirects to the protected `/` route. MFA success goes directly to `/`. Both paths replace the invitation entry so Back cannot replay it.
- Participants page: the single "Send Invitation" action is replaced by three
  — send, copy, and revoke (shown only for `sent` or `active` links). The
  actions live in each row's **⋯** menu. Without an email address, send stays
  in the menu, unavailable, with the reason under its label
  (`pages.participants.sendOnboardingLinkNeedsEmail`). Revoke is a `danger`
  item and asks first, on the page's shared confirmation: it names the
  participant and says that their link stops working immediately while their
  account is not affected (`pages.participants.revokeOnboardingTitle`,
  `revokeOnboardingMessage`, `revokeOnboardingConfirm`). A scope change
  cancels an open confirmation, like any other on the page. The
  **Invitation** icon in the Status column exposes `onboarding_status`
  in its tooltip and visually hidden text: `active` carries a done mark;
  other states carry no mark. The `sent` and `expired` tooltips include
  `onboarding_link_expires_at`, formatted as a short date. The icon describes
  the link's state, not portal access; setting a password revokes the link.
  Send/copy/revoke operations capture
  the submitting account/community/write-capability scope and recheck it before
  dispatch. Refresh that community’s participant list after success or failed
  delivery. Only the original session and scope may show a link. A scope change
  clears it. Successful revocation, unlinking or removal clears that participation’s
  notice even if refresh fails. A read started after issuance also clears it for a
  missing or anonymised row, absent, expired or revoked link, or different expiry.
  Delayed success/error
  and notice-reset coverage is in `frontend/tests/participant-write-scope.test.ts`.
  Send/copy map `own_login_required` and `login_setup_required` to localized
  instructions; revoke uses its ordinary failure handler.
- `ParticipantOnboardingNotice` replaces `ParticipantCredentialsNotice`
  (deleted): shows the link with a copy button instead of a
  username/password pair on the Participants page.
- Admin console email templates: `participant_invitation` tab replaced by
  `participant_onboarding`, with `{link_url}` instead of
  `{username}`/`{temporary_password}`. The default uses Italian for an Italian
  request and English otherwise. A saved global override takes precedence
  regardless of the sender’s language or the community’s invoice language.

## 7. Audit

New `AuditEventSource.ONBOARDING_LINK`, mirroring `INVOICE_LINK` — the log
must say the actor was a bearer link, not a session, the same way an API key
or a printed invoice link already does.

New action types: `participant.send_onboarding_link`,
`participant.onboarding_link_created`, `participant.revoke_onboarding_link`,
`participant_onboarding.consumed`. `participant.send_invitation` and
`participant.create_account` stop being emitted; existing rows are untouched.
A link refused because the account has its own login (§4) is recorded under
the same action type with status `DENIED`.

Successful link use keeps the existing `participant_onboarding.consumed`
throttling. Each issued session also records `auth.login` after any required
MFA, including repeat uses of the link.

## 8. Security model

Unauthenticated by design, for the same reason `invoices.views_public` is:
the link **is** the credential, sent only to the address already on the
participant's record — the caller never supplies one, which is what removes
account-enumeration risk rather than merely mitigating it (same property
`docs/specs/2026-09-participant-invoice-access.md` §9 relies on for tier 2).

The reusability trade-off is deliberate and stated plainly rather than
glossed over: unlike a magic link, this credential is not spent by use. Its
kill switches are explicit revocation (`revoke-onboarding-link`, or implicitly
via `unlink-account`), a 30-day expiry, and
setting a password (both password doors revoke the account's links). This is judged
acceptable because:

- it is scoped to exactly one participant's data, same ceiling an ordinary
  participant session already has — which holds only because no link signs in
  an account with its own login (§4): an account that manages a ZEV, or may set
  one up, is never reachable through a link;
- the account behind it can never authenticate with a password unless the
  participant sets one themselves; and
- an operator who suspects a link has leaked has an explicit way to kill it,
  one confirmed menu action on the same row that shows its status.

A stolen participant link can also establish a durable password during recovery,
subject to any required MFA. The 15-minute deadline limits the interval after login,
not a stolen link's own lifetime. Password writes retire old sign-in links and
sessions, and notify the account address. These limits do not eliminate mailbox or
link compromise; accounts with independent access remain unreachable through this door.

A disabled ZEV is one more kill switch, not one this spec originally
anticipated: `onboarding.resolve()` returns `None` for a disabled ZEV's
token, same as an unknown prefix or a wrong secret, so `onboarding_consume`
answers `404` indistinguishably from every other failure (ZEV lifecycle
phase 2 — see `2026-03-community-and-access.md` §7.1a).

## 9. Deferred / open

- **Invoice email entry.** A "view online" link in the ordinary invoice email
  remains deferred. Password setup and explicit link-authorized recovery are
  offered in Account → Security.
- **Empty landing state.** A participant onboarded at founding, before any
  invoice exists, lands on `/me/invoices` with nothing in it. Not addressed
  here.
- **Readiness integration.** "N participants have no email on file" is not
  yet surfaced in the attention cockpit, though the data (`onboarding_status`
  plus `Participant.email`) is now available to compute it from.
- Phase 2 (self-service `/join` with an email field) is a separate issue,
  deliberately not started here — see §2.

## 10. Test plan

`zev/test_onboarding.py` covers token creation, reuse, expiry, revocation, public
consumption, audit source, unlinking and onboarding-status transitions.
For participant-only sign-in, the audit records the account and ZEV without `via_teams`.
`OnboardingTokenServiceTests` covers malformed input and stored secrets.
`OnboardingConsumeViewTests` checks the generic 404 and absence of side effects.
`OwnLoginLinkTests` checks that independent accounts cannot receive or consume
participant links, while participant-only accounts can still sign in.

`LinkPromotionLockTests` (6 tests, requiring database row locks; PostgreSQL lock and
statement timeouts bound blocked workers):

| Method | Assertion |
|---|---|
| `test_user_save_during_party_move_is_refused` | Reject a user-only save when a party move commits between the snapshot and locking |
| `test_lookup_during_party_move_is_refused` | Reject link lookup on the same interleaving |
| `test_lookup_during_account_relink_is_refused` | Reject a committed account relink during locking; preserve its credentials and create no token |
| `test_resolved_token_cannot_sign_in_after_unlink` | Resolve before unlink commits; refuse afterward without a replacement account or cookies |
| `test_edit_and_copy_of_the_same_participant_complete_without_deadlock` | Hold party and participant locks through copying; a concurrent edit completes |
| `test_sign_in_holds_the_user_lock_and_promotion_retires_its_session` | Hold user and token locks through JWT issuance; promotion invalidates that session |

`RevokeAndUnlinkTests.test_unlink_conflict_leaves_account_and_token_unchanged`
checks HTTP 400, preserved links and no success audit.
`test_revocation_failure_rolls_back_unlink` verifies detachment rolls back if revocation fails.

`zev/tests.py` covers create/send/link actions, including credential preservation
for independent accounts in `test_onboarding_link_leaves_roles_alone_and_keeps_privileged_logins`.

`OnboardingConstraintUpgradeTests.test_upgrade_revokes_older_duplicates_then_constrains`
checks the real constraint upgrade on a disposable database copy. It then
creates an invoice on the worker database with the current models to catch leaked
historical schemas (including the invoice VAT-base column) regardless of test order.

Frontend: `tests/participant-onboarding.test.ts` for the three API client
functions; existing suite (`dead-i18n-keys`, `email-template-parity`) guards
the locale and template-key changes.

`zev/test_login_protection.py` — `LoginProtectionTests` (65 tests):

| Method | Assertion |
|---|---|
| `test_another_zevs_manager_cannot_deactivate_a_participant` | 403; account and session stay active |
| `test_cancelling_yesterdays_invitation_restores_login_and_only_spends_invitation_tokens` | Restore login; spend invitation, preserve signup token |
| `test_accepted_access_keeps_its_login_after_same_day_revocation` | Preserve password; refuse links after grant deletion |
| `test_raw_id_saves_cannot_link_a_passwordless_account_to_a_managing_party` | Reject all three attnames, string foreign-key IDs, and reconstructed Party saves |
| `test_user_only_save_checks_the_current_party` | Refuse linking a passwordless account after a party move hidden by the stale instance |
| `test_party_only_save_checks_the_current_account` | Refuse moving the persisted passwordless account even when the instance caches a different account with credentials |
| `test_link_lookup_refreshes_a_stale_party` | Report `login_setup_required` for the current managing party without an account |
| `test_link_lookup_refuses_a_removed_participant` | Raise `Participant.DoesNotExist` when the participant was deleted after lookup |
| `test_full_save_refuses_a_removed_participant` | Refuse to recreate a deleted participant |
| `test_empty_saves_preserve_pending_fields_and_cached_objects` | Zero queries for empty lists/tuples; preserve staged facade writes and cached objects |
| `test_unrelated_saves_do_not_query_or_reload_links` | Notes, validity and allocation saves use only their update and transaction statements |
| `test_failed_link_save_preserves_pending_party_fields` | Preserve staged party fields across a locking failure and retry |
| `test_user_only_save_does_not_write_a_staged_party` | Persist only the user; discard the staged managing-party link |
| `test_link_saves_preserve_unchanged_cached_objects` | Preserve unchanged cached party/user objects and their unsaved attributes |
| `test_missing_link_targets_return_field_errors` | Missing user/party IDs raise field validation errors |
| `test_link_lock_requires_an_outer_transaction` | Refuse calls without an existing transaction |
| `test_link_actions_return_404_after_a_participant_is_removed` | Copy/send return 404 for deletion during lookup |
| `test_link_actions_return_400_on_a_locking_conflict` | Copy/send translate concurrency validation errors to 400 |
| `test_public_links_conceal_removed_or_changed_participants` | Public consumption returns generic 404 without cookies; magic-link lookup returns no account |
| `test_participant_edit_returns_404_for_a_removed_participant` | Serializer updates return 404 after concurrent deletion |
| `test_participant_edit_rechecks_unchanged_party_after_locking` | Refuse a stale party payload accepted before a committed move |
| `test_accepted_access_remains_protected_after_an_older_grant_is_revoked` | Retain history; refuse onboarding |
| `test_raw_id_saves_linking_a_managing_party_retire_participant_credentials` | Retire session, onboarding and magic credentials |
| `test_saving_a_removed_grant_or_role_is_refused` | `ValidationError` instead of a missing-row error |
| `test_role_identity_cannot_be_changed_in_place` | Reject kind/party changes |
| `test_grant_recipient_cannot_be_changed_in_place` | Reject recipient reassignment |
| `test_managing_party_without_an_account_reports_setup_required` | Copy 400 setup code; public consume 404 without cookie |
| `test_account_sync_errors_on_participant_edit_return_400` | Convert non-dict validation safely |
| `test_admin_form_rejects_passwordless_managing_party_link` | Show form error on user |
| `test_rejected_valid_magic_token_is_spent` | Set consumed_at on refusal |
| `test_failed_existing_participant_invitation_can_be_resent` | Retain pending grant; resend succeeds |
| `test_stale_user_save_cannot_clear_independent_login_protection` | Preserve permanent flag |
| `test_a_manager_cannot_deactivate_a_participant_shared_with_another_zev` | 403; shared account stays active |
| `test_participant_api_key_is_retired_before_it_can_inherit_grants` | Retained key receives 401 after promotion |
| `test_key_creation_rechecks_a_session_authenticated_before_promotion` | Reject key creation after authenticated request loses its session |
| `test_key_creation_refuses_an_account_deleted_after_authentication` | 401; no key for a deleted account |
| `test_session_writes_refuse_a_request_authenticated_before_promotion` | Password setup/change, signing out other devices, TOTP, recovery-code and passkey writes return 401 without credential writes or fresh cookies |
| `test_participant_edit_rechecks_admin_rule_after_locking` | Manager edit refused with 400 when the account is promoted after validation |
| `test_concurrent_grant_for_the_same_account_is_refused_after_the_lock` | Grant created while waiting for the user lock gives 400, not a uniqueness error |
| `test_login_paths_use_supported_row_locks` | Copy, magic consumption, API-key creation, grant creation and revocation work without `no_key` support |
| `test_participant_can_recover_a_forgotten_password_through_a_fresh_link` | New link permits marked replacement without old password; retires other sessions; promotion still requires invitation |
| `test_credential_origin_alone_does_not_authorize_password_recovery` | Credential/session provenance without a fresh-link deadline cannot replace a password |
| `test_a_password_enrolled_through_a_participant_link_requires_a_fresh_invitation` | Refuse direct promotion; invite, retire old password, verify email and enroll an independent replacement; refuse email redirection |
| `test_password_login_refresh_and_changes_cannot_clear_participant_origin` | Preserve source through password login, refresh and password change; refuse promotion |
| `test_link_enrolled_totp_and_recovery_codes_are_removed_but_an_independent_password_survives` | Retire link-enrolled factors/codes while preserving the independent password |
| `test_link_enrolled_passkeys_and_their_descendants_are_removed_on_invitation` | Passkey login cannot establish an independent replacement password; invitation removes marked credentials |
| `test_independent_passkeys_survive_promotion_alongside_link_enrolled_credentials` | Keep the independently enrolled passkey usable; remove marked passkeys |
| `test_participant_origin_survives_each_mfa_login_door` | All three challenged login doors preserve source |
| `test_link_regenerated_codes_are_retired_but_independent_totp_survives` | Retire link-issued codes; retain independent TOTP and allow owner regeneration |
| `test_totp_confirmation_refuses_a_different_session` | Both mixed-origin ceremony directions are refused and leave the device unconfirmed |
| `test_admin_promotion_does_not_restore_a_retired_password_from_its_loaded_instance` | Preserve verified social login and clear the marked password on a plain admin-promotion save |
| `test_stale_profile_save_does_not_restore_retired_password` | Retired hash remains unusable; password login fails without issuing cookies |
| `test_promotion_retires_an_outstanding_mfa_challenge` | Reject challenge with an old session version |
| `test_direct_grants_and_admin_forms_require_login_setup` | Reject passwordless grant; show user form error |
| `test_foreign_manager_cannot_rotate_an_already_pending_invitation` | 403; existing invitation remains usable |
| `test_acceptance_between_cancellation_lookup_and_lock_preserves_history` | Retain ended grant after acceptance |
| `test_acceptance_between_resend_lookup_and_lock_refuses_a_new_token` | 400; no fresh invitation |
| `test_cancellation_between_resend_lookup_and_lock_refuses_a_new_token` | 404; no fresh invitation |
| `test_cancelling_a_reinvitation_restores_a_protected_accounts_active_state` | Reactivate; consume invitation; retain protection |
| `test_admin_and_self_setup_protection_survives_demotion` | Keep permanent flag after privilege removal |
| `test_passwordless_privilege_promotion_requires_login_setup` | Reject passwordless admin/superuser/self-setup promotion without retiring sessions |
| `test_passwordless_admin_promotion_returns_api_and_form_errors` | Return role error through API and Django admin form |
| `test_party_account_selection_uses_the_state_under_the_party_lock` | Grant to the refreshed party account |
| `test_onboarding_email_runs_after_the_service_transaction` | Release service transaction before delivery |
| `test_access_validation_failure_rolls_back_pending_invitation_changes` | 400 on request field; restore active state and discard invitation/grant |

`frontend/tests/participant-write-scope.test.ts` covers localized send/copy
refusals and ordinary failures for send, copy and revoke, and that revoke
writes nothing until its confirmation is accepted (cancel revokes nothing), and that
a scope change drops an open revoke confirmation without a request.
`frontend/tests/participant-row-menu.test.ts` covers the row menu: send unavailable
with its reason and copy available without an email address, and revoke marked
`danger`.

`LoginProtectionUpgradeTests` (4 tests) migrates real pre-0024 rows forward
on a fresh database copy for each test.

- `test_upgrade_backfills_independent_accounts_only`: admin, superuser, self-setup,
  manager/viewer grants, and issuer/representative roles through both account-link
  paths, with current, ended and future windows; landowners and participant-only
  accounts remain unprotected.
- `test_upgrade_profile_save_preserves_existing_credentials`: a profile save after
  upgrade preserves the password, session version, working JWT and API key.
- `test_upgrade_passwordless_admin_can_be_edited_and_stays_protected_after_demotion`:
  a passwordless legacy admin can save its profile and remains protected after
  demotion without session revocation.
- `test_upgrade_marks_only_legacy_participant_credentials_and_retires_their_sessions`:
  mark participant-only passwords, factors, codes and unproven social identities;
  expire legacy linking states while preserving ordinary OAuth login states;
  preserve passwords until promotion and verified social identities; leave
  promoted and unattached accounts unchanged.
