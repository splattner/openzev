# ADR 0073: Limit password checks across sign-in aliases

- Status: Accepted
- Date: 2026-12-28

## Context

The password endpoint accepts a username or an email address. A network
limit alone leaves one account exposed to guesses from many networks.
Reporting an account-wide delay on both names would let an observer link
the two by comparing responses.

## Decision

Keep the network limit. On the shared cache primary, reserve the submitted
name and, for a unique match, the account in one transaction before hashing.
Base the public wait on the submitted name because database and application
case rules can differ. Bound memory for arbitrary names to 65,536 slots.
A collision can shorten a public wait but cannot affect the private account
limit. During a private delay, perform dummy password work and return the
usual credential rejection.

Cap each password delay at 30 seconds. A verified password clears earlier
attempts for that name and account. Keep the other name's schedule intact
to avoid linking aliases. MFA has an independent budget. An emailed reset
starts a new private budget with the new session version. Public waits
survive session revocation. See [access §5.9](../specs/2026-03-community-and-access.md#59-auth-endpoint-throttling).

## Consequences

A correct password can receive a generic rejection during a private delay.
Blocked requests never extend that delay. However, repeated attempts at
each opening can prevent password sign-in for as long as they continue.
At the cap, 120 checks per hour fit within three default network budgets.
A reset issues no session and cannot guarantee access during sustained
attempts. Registered passkeys remain available. Clearing a name on success
can reveal activity to someone observing its schedule.

Cache outages prevent password checks. Eviction or flushing loses limits.

## Alternatives considered

Separate alias budgets allow extra checks. Disabling the password after a
fixed number of failures, as in [NIST SP 800-63B-4 §3.2.2](https://pages.nist.gov/800-63-4/sp800-63b.html#throttle),
lets strangers force an account through recovery even after attempts stop.
We accept a higher sustained rate to restore access automatically.
[Device cookies](https://owasp.org/www-community/Slow_Down_Online_Guessing_Attacks_with_Device_Cookies)
could reserve capacity for returning browsers but would add another
persistent identifier with its own issuance and revocation rules.

DRF's built-in read/modify/write can lose increments across workers.
Database counters add persistent writes and contention to a public endpoint.

## References

- [OWASP ASVS 5.0.0, V6.1.1, V6.3.1 and V6.3.8](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md)
- [OWASP Authentication Cheat Sheet, login throttling](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html#login-throttling)
- [OWASP Credential Stuffing Prevention Cheat Sheet, IP mitigation](https://cheatsheetseries.owasp.org/cheatsheets/Credential_Stuffing_Prevention_Cheat_Sheet.html#ip-mitigation-and-intelligence)
- [DRF throttling and concurrency](https://www.django-rest-framework.org/api-guide/throttling/#a-note-on-concurrency)
- [Redis optimistic transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/#watch-keys-for-changes)
