# ADR 0047: Complete browser sign-ins in one module

- Status: Accepted
- Date: 2026-12-10

## Context

Browser sign-in views duplicated MFA, session issuance and audit logic.
An event for accepting a credential could precede session issuance.

## Decision

- Views verify credentials and own credential transactions and locks.
- `complete_sign_in` enforces local MFA and records session issuance with the
  last-login update.
- Impersonation and token renewal use their dedicated entry points.

## Consequences

Filter `auth.login` for completed browser sessions. Credential-use events keep
their existing scope, and historical coverage stays as recorded.

## Alternatives considered

The JWT helper also serves session replacement, which has different semantics.
Sharing only the audit call would leave the MFA decision in each view.

See the [sign-in audit contract](../specs/2026-10-account-creation-and-sign-in.md#6-audit-trail).
