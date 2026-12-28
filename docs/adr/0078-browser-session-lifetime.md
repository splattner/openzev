# ADR 0078: Bound each browser login and retire used refresh tokens

- Status: Accepted
- Date: 2026-12-28
- Amends [ADR 0022](0022-session-revocation-by-version-counter.md)

## Context

The account version ends every session after a security change. It cannot identify
one lost browser or establish how long the person has been away. With SimpleJWT
[rotation alone](https://django-rest-framework-simplejwt.readthedocs.io/en/latest/settings.html#rotate-refresh-tokens),
renewal moves the expiration date and leaves the previous refresh usable.
Billing data, participant details and admin access make unattended browsers
and copied credentials consequential. Live charts and queries can run unattended.

## Decision

Keep the version counter. Require a database row for each JWT login and check it
on every use. Give a person 30 minutes of inactivity and at most 12 hours
from login, including renewals and password changes that preserve the caller.
Both limits are shorter than the
[NIST SP 800-63B-4 AAL2 reauthentication guidance](https://pages.nist.gov/800-63-4/sp800-63b.html).
Admin impersonation also ends at the parked login’s remaining idle or absolute deadline.

Allow concurrent logins without a numeric limit. Throttling, deadlines and
pruning bound growth. Each sign-in issues a new token. Public sign-in is an
exception to ASVS 7.2.4. Some entry points accept credentials without verifying
an existing cookie or its CSRF proof. That prior login remains active until
expiry, session review or explicit logout.

Require a current password or verified passkey for inspection
and one termination operation. Retain immediate account-wide logout, explicit
admin revocation, and account-wide termination on credential recovery.
On logout during impersonation retain account-wide target logout and retire
the exact parked login. Never let the child end unrelated admin logins.
A target ending a child via its own session list cannot revoke the administrator’s
login. Parked cookies alone cannot restore the administrator through Stop.
Assurance on a child refers only to the issuer. Never use it to approve
target credential changes. Integration with privileged MFA must continue to
require both live accounts, the issuer version and its verified login.

Keep the database authoritative for activity and both deadlines, following
[OWASP session expiration guidance](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html#session-expiration)
and [ASVS 5.0.0 V7](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x16-V7-Session-Management.md).
A client can report interaction but never choose its timestamp. Someone with a
valid session can simulate activity. The hard deadline still applies.

Adapt the rotation pattern from [RFC 9700 §4.14](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.14)
to local refresh cookies. A short collision window for the immediate predecessor
avoids treating simultaneous tabs as a compromise. The losing request receives
no credentials. Older reuse retires the login. The window delays detection of
reuse and a lost winning response may require another sign-in.

## Alternatives and consequences

Keeping JWTs preserves bearer clients and the existing cookie and CSRF contract.
Moving every client to a single opaque cookie would require a separate migration.
A refresh blacklist alone would neither stop existing access tokens on individual
revocation nor track interaction. Client timers alone cannot enforce either limit.
A per-login row adds a lookup to authentication and writes on interaction and
rotation. Database unavailability fails closed. Store only a coarse browser family
and the lifecycle state needed to enforce the [contract](../specs/2026-12-browser-sessions.md).
All existing JWT users must sign in again on upgrade.

An OAuth/OIDC provider owns its separate session. An explicit local sign-in
initiates the provider flow, which can reuse provider authentication. Ending the
local login cannot sign out the provider or other relying parties. Deployments
requiring fresh provider credentials must enforce them at the provider.
Optional Django administration uses separate staff sessions. Machine credentials
retain their own expiry and revocation policies.

Drain older readers and follow the [upgrade and rollback procedure](../browser-session-upgrade.md).
