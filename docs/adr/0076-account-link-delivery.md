# ADR 0076: Queue signup and password reset requests by opaque ID

- Status: Accepted
- Date: 2026-12-28

## Context

The same HTTP status and message could arrive much later when openZEV sent
mail or created a pending account. [ASVS 5.0.0 V6.3.8 and V6.4.3](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md)
cover response timing and recovery with MFA. The [OWASP Forgot Password Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html#forgot-password-request)
recommends uniform processing and limits on submissions.

## Decision

Use the existing shared cache and Celery. Every valid, admitted request takes
the same path through reservation, a non-locking account snapshot and publication.
This includes repeated submissions because mail failures allow an immediate retry.
Only the worker decides eligibility. It checks that the account still matches
the keyed snapshot under the user lock and issues links at processing time.
The [account spec](../specs/2026-03-community-and-access.md#52a-signup-and-password-reset-mail)
defines the checks, deadlines and retry rules.

Cache the UUID, purpose, address, language, fingerprint and deadline under
`account-link:v1:<uuid>`. Reset also carries the original audit request ID,
normalized IP and bounded user agent. Encrypt and authenticate the JSON with
[Fernet](https://cryptography.io/en/latest/fernet/), deriving a 32-byte key from
`SECRET_KEY` with HKDF-SHA256, no explicit salt and info `accounts.link-mail.v1`.
The cache and encryption lifetime are five minutes. Rotation may discard this
temporary work, consistent with the distinction in [ADR 0021](0021-mfa-secret-encryption-key.md).
Keep existing address cooldown keys in the trusted cache. Restrict access to it,
including persistence and backups. Treat address hashes as personal data.

The broker receives a random UUID argument and ordinary task metadata with safe
request correlation. [Celery argument masking](https://docs.celeryq.dev/en/stable/userguide/tasks.html#hiding-sensitive-information-in-arguments)
alone would still expose message contents. Keep links, addresses and raw exceptions
out of task results and operational logging. An SMTP error can mean the message
was accepted. A worker makes one attempt and leaves resubmission to the person.

## Consequences

Deploy workers before API instances. If they roll out together, pause signup
and password reset requests until all workers understand the new task.
Old workers discard it. Both need the same private shared Django
RedisCache, secret key, database and broker. Workers also need the intended
`FRONTEND_URL`, registration flag overrides and SMTP settings. Keep eager
execution confined to tests. Monitor queue lag and worker failures, including
warnings for expired or missing requests. Unclaimed jobs hold a slot for five
minutes. Before checking eligibility the worker atomically extends its own
reservation to 15 minutes from submission. This uses the same Valkey Lua
permissions as release plus `EXPIRE`. Keep API and worker clocks synchronized.

No new service, setting, migration or token format is required. To roll back,
revert the API first, allow queued requests to finish or expire, then revert
workers. Existing links retain their lifetimes and rollback restores the
synchronous timing difference. Integrations must preserve IP and sign-in budgets,
`429` retry headers and bodies, and the existing verification, setup, MFA and
session-revocation checks. Update the snapshot fields if credential storage or
session invalidation changes.

## Alternatives considered

- A delay cannot cover an unbounded SMTP wait and occupies a web worker.
- Queueing only eligible requests leaves eligibility checks and conditional
  publication on the HTTP path.
- A durable outbox would retain addresses, including unregistered ones, in the
  database and backups. The time limit and explicit resubmission suit these links.
