# ADR 0067: Bind OAuth authorization codes to one browser transaction with S256 PKCE

- Status: Accepted
- Date: 2026-12-27

## Context

The callback checks state, provider and a browser cookie. The provider also
needs to bind its authorization code to the particular login or account
linking attempt. A client secret authenticates the deployment across attempts.
[RFC 9700 §2.1.1](https://www.rfc-editor.org/rfc/rfc9700.html#section-2.1.1)
recommends PKCE for confidential clients.

## Decision

Use [RFC 7636 S256](https://www.rfc-editor.org/rfc/rfc7636.html#section-4)
for both flows. Use two separately salted Django HMAC-SHA256 operations
under the existing server secret. The first binds fresh random state and
cookie values to the provider, client and endpoint URLs. The second derives
the verifier from that versioned binding. See the
[transaction format](../specs/2026-10-account-creation-and-sign-in.md#57-oauth).

Store only the binding alongside the state. Send the challenge on the
authorization redirect. Only the callback that consumes the row and passes
the expiry, browser and provider checks can recreate the verifier for the
token POST. Keep the existing client authentication, redirect URI, pinned
transport and linking-session checks. Never retry with weaker parameters.

## Consequences

No additional database field, cache, cookie or key is needed. All replicas
must share `SECRET_KEY`. A key rotation or a change to bound provider fields
invalidates pending attempts. The ten-minute expiry and cleanup job cover
abandoned transactions. The verifier never enters application storage.

Verify S256 support before rollout.
An authorization server that ignores PKCE can return a successful response
indistinguishable from one that checked it. Require the provider to reject
missing or wrong verifiers and verifiers for codes issued without a challenge
([RFC 9700 §4.8.2](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.8.2)).

Switch all callback and initiation workers together. The binding prefix
distinguishes new rows from the previous hex digests in both directions.
Users restart interrupted attempts after an upgrade or rollback. Old workers
can still complete old flows. Drain them before making PKCE mandatory for the client.
A rollback removes PKCE support. Keep an independent administrator login
and pause OAuth while the provider requires a challenge the client cannot send.

## Alternatives considered

Storing a random verifier directly would put a redeemable value in database
rows and potentially SQL logs. Encrypting it would add key and storage
management for a ten-minute transaction. Deriving it from public state alone
would let anyone with the authorization URL compute it.

Deriving the verifier from state and cookie alone would leave the old
cookie digest usable across versions. It would also allow a provider edit
to change the token destination during a pending attempt.
