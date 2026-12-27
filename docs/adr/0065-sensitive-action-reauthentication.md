# ADR 0065: Verify the existing account for one credential operation

- Status: Accepted
- Date: 2026-12-27

## Context

A signed-in browser could add new methods of access without presenting an
existing credential. Proof of a new passkey or a new TOTP secret demonstrates
control of the new device only. Similarly, matching a provider email to an
existing local account cannot establish the authority to link it.

[ASVS 5.0.0 V7.5.1](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x16-V7-Session-Management.md#v75-defenses-against-session-abuse)
calls for full reauthentication. The OWASP guidance on
[changing factors](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html#changing-mfa-factors)
also recommends notifying the owner.

## Decision

Use a signed, short-lived challenge and a single-use opaque proof for one
HTTP method and resource. Bind both to the account, access JWT and current
credential state. Under the account lock, recheck the session and atomically
consume the proof. A multi-step operation must finish in the same session
before the proof deadline. See the [contract and exceptions](../specs/2026-12-sensitive-action-reauthentication.md).

Verify an existing password with any required local second step, or an
existing passkey with [WebAuthn user verification](https://www.w3.org/TR/webauthn-2/#sctn-verifying-assertion).
Keep first-use and recovery grants separate and limited to their purpose.
An external-only account can bootstrap its first local method with a code
delivered to its established, provider-verified address. Linking an external
identity to an existing account requires explicit approval in the account.

## Consequences

A session refresh, sign-out, credential change or lost cache entry can
interrupt an operation. Start it again. There is no reusable account-wide
grace period, extra login or session extension. The shared cache must support
atomic conditional deletion. Existing Valkey/Redis deployments use the same
primitive as mail reservations.

Disabling a provider identity does not disable a local password or passkey.
Operators must also deactivate the openZEV account when withdrawing access.

## Alternatives considered

- A reusable five-minute grant scoped to one browser would also allow
  unrelated changes during that window. Each approval instead authorizes
  a single method and resource, including when an admin switches targets.
- Broadening password reset for federated accounts would change recovery
  outside an authenticated session. A setup code grants only the first
  local method while retaining any required local second factor.
- A fresh sign-in timestamp on the user would authorize unrelated sessions.
  A reusable JWT claim could authorize unrelated operations.
- An ordinary OAuth redirect can silently reuse a provider session. The
  existing userinfo flow does not verify the ID token and authentication
  time needed for [OpenID Connect max_age](https://openid.net/specs/openid-connect-core-1_0.html#AuthRequest).
  A provider login alone therefore cannot approve credential management.
- A password-only prompt would exclude passkey owners and weaken verification
  for accounts with a second factor.
