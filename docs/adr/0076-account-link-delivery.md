# ADR 0076: Queue signup and password reset requests by opaque ID

- Status: Accepted
- Date: 2026-12-28

## Context

Creating an account or sending email delayed some otherwise identical responses.
[ASVS 5.0.0 V6.3.8 and V6.4.3](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md)
cover response timing and recovery with MFA. The [OWASP Forgot Password Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html#forgot-password-request)
recommends uniform processing and submission limits.

## Decision

Every valid, admitted request takes the same path through reservation, account
snapshot and publication. This includes repeats because failed delivery can free
a reservation early. A broker error may follow successful publication, so the
public response stays neutral. Only the worker checks eligibility and issues
links. The [account spec](../specs/2026-03-community-and-access.md#52a-signup-and-password-reset-mail)
defines the snapshot, deadlines and cooldowns. Update the snapshot when credential
storage or session invalidation changes.

The broker receives a UUID and safe correlation metadata. [Argument masking](https://docs.celeryq.dev/en/stable/userguide/tasks.html#hiding-sensitive-information-in-arguments)
alone would expose message contents. Store the request as authenticated
[Fernet](https://cryptography.io/en/latest/fernet/) ciphertext for five minutes
under `account-link:v1:<uuid>`. The JSON contains the UUID, purpose, email,
language, snapshot digest and deadline. Reset also retains the audit request
ID, normalized IP and up to 500 characters of user agent.
Derive the key from `SECRET_KEY` with HKDF-SHA256
and context `accounts.link-mail.v1`. Key rotation can discard pending work.
Protect the cache and backups, including address hashes.

## Consequences

Pause these endpoints until any release migrations finish and all workers
support the task. Old workers discard it. Upgrade workers first only when the
schema already supports both versions. Share the database, broker, Django
RedisCache and secret key. Keep clocks, registration overrides, `FRONTEND_URL`
and SMTP settings in sync. Permit `EVAL` with `GET`, `DEL` and `EXPIRE`.
Ownership checks inside the user lock require short cache timeouts.

The shared queue avoids another service. Reserve capacity during backups and
alert before queue delay reaches five minutes. A lost worker or an uncertain
SMTP acknowledgement can mean a missed email. A duplicate cannot take over.
Users can resubmit after the cooldown.

No migration is needed here. Roll back the API first, let requests finish or
expire, then revert workers. Preserve the shared cooldown keys for their
remaining lifetime. Issued links retain their lifetimes and synchronous
delivery restores the timing difference.

## Alternatives considered

- A fixed delay cannot cover an unbounded SMTP wait.
- Queueing only eligible accounts leaves conditional work on the HTTP path.
- A durable outbox would retain unregistered addresses in database backups.
