# ADR 0066 — Protect stored OAuth and link credentials by use

- Status: Accepted
- Date: 2026-12-27
- Amends [ADR 0024](0024-backup-encryption-key.md)

## Context

A database reader could previously use a pending login link, authorise a
session with a short-lived exchange code, read a provider secret, or reproduce
a participant link. An operator must still be able to resend an onboarding
link and reprint a QR already in someone's folder. A provider expects its
original secret during the server-side exchange.

## Decision

Store only SHA-256 digests of high-entropy, single-use random values, including
OAuth state. Encrypt reusable credentials with the existing `cryptography`
MultiFernet implementation and a dedicated `CREDENTIAL_ENCRYPTION_KEYS` list.
Authenticate the intended use and destination with each secret. Use an
independent key even when archive encryption is enabled. See the
[implementation and recovery specification](../specs/2026-12-stored-credentials.md).

This follows the separation and rotation patterns in
[ADR 0021](0021-mfa-secret-encryption-key.md) and
[ADR 0031](0031-integration-credentials-encrypted-under-a-dedicated-key.md).
The backend and worker both need the key for PDF rendering and restores.
Operators must protect key distribution and offline copies independently of
the database and archive store.

## Consequences

A database reader cannot use these credential columns directly. Application
processes, database writes and issued documents remain separate trust
boundaries. Context binding detects misplaced ciphertext. Provider admins
still control the token endpoint. A warning identifies when the next sign-in
will send the existing secret to an edited URL. Re-encryption preserves the
value of issued links, so exposure still requires revocation or replacement.

Restore is atomic. One unreadable credential, including a revoked link in a
safety copy, blocks the entire affected restore even if archive integrity
passes. This protects against silent loss of access or an unusable undo copy.
Keep keys separately recoverable, practise restores and retain a verified
database and media snapshot for rollback. Logical archives omit pending
invitations and registrations. On a recoverable database, an operator can
explicitly retire one irrecoverable link with an audit record. See the
[recovery procedure](../user-guide/18-backups.md#protecting-oauth-and-reusable-links).

## Alternatives considered

Hashing reusable secrets would make faithful reprints and provider exchange
impossible. Deriving them from a signing key would couple signing rotation to
long-lived paper documents. Reusing an archive, MFA or integration key would
give holders of that key access to unrelated credentials. A single dedicated
credential ring keeps the existing application key distribution model while
binding the three uses to separate authenticated contexts.
