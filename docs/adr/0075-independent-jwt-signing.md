# ADR 0075: Sign session JWTs with an independent key

- Status: Accepted
- Date: 2026-12-27

## Context

Simple JWT defaulted to the Django signing key. One key therefore authorized
both Django signatures and session JWTs. Production rejected only an absent
key and the development placeholder. JWTs had no issuer or audience.

## Decision

Require independent production signing keys at settings import, including
for migrations and background processes. Use [Simple JWT settings](https://django-rest-framework-simplejwt.readthedocs.io/en/stable/settings.html#signing-key)
to fix HS256, sign and verify with `JWT_SIGNING_KEY`, identify the installation
by its configured public origin, and restrict the audience to `openzev-api`.
The issuer prevents accidental acceptance of another installation's tokens
when origins differ. It never depends on request headers. Keep Simple JWT's type and
expiry checks and [per-account session versions](0022-session-revocation-by-version-counter.md).

The [startup checks](../specs/2026-09-production-hardening.md#signing-keys)
catch configuration mistakes. Generate each key from at least 32 random bytes
per installation and purpose.

## Consequences

The [cutover](../user-guide/01-getting-started.md#signing-key-upgrades-and-rotation)
ends all JWT sessions and requires coordinated deployment. Subsequent Django
key rotation alone leaves JWTs valid. Restoring old account state can restore
an earlier session version, so replace signing keys on disaster recovery.
No schema, backup format or durable encryption key changes are required.
All processes with access to the shared Django settings must be trusted with
both keys.

## Alternatives considered

Accepting legacy JWTs during a grace period would keep the previous Django
key authorized to sign sessions and require a second validation path for
tokens missing issuer and audience. Deriving the JWT key from the Django key
would couple rotation and compromise of both keys.
