# ADR 0068: Require session proof of MFA for privileged access

- Status: Accepted
- Date: 2026-12-28

## Context

Community access can start on a date, through a team or through a billing
party. Both managers and viewers can see sensitive records. The optional
installation-wide enrolment policy allows reads during and after its grace
period. Merely finding a factor on the account says nothing about the
credential presented on this request.

## Decision

Check effective authority when authenticating a request. Protect the whole
privileged account, including reads, personal credential management and the
creation of API keys. Preserve all ordinary authorisation checks. A user
who also participates in a community uses the stronger sign-in for that account.

Accept an independent user-verified WebAuthn assertion or a password or
OAuth login completed with local TOTP or a single-use recovery code.
The current OAuth client reads UserInfo. It cannot establish which factors
were used in this login from a signed, validated authentication context.
Keep any provider-specific requirement as an additional check. Participant
links carry no privileged proof.

A new privileged account can set its required password and register a first
factor during a short setup session. It must then sign in again. Block the
separate password-only Django admin site. Keep automation possible by recording
proof at API key and analytics token creation, with no backfill. A credential
is independent until revoked or expired. An MFA reset revokes credentials
issued with that proof. Require analytics proof for whole communities and
other participants. A person's own active participation retains its scope.

Existing electricity price feeds expose only unit prices. Existing push
tokens accept supplementary energy data outside billing (ADR 0030). Neither
credential grants a session, billing access or management rights. Retain these
narrow integrations, including community-held devices. Their administration
by a privileged account still requires MFA.

## Consequences

Default to immediate enforcement. An operator can set one fixed cutover instant
to prepare authenticators, test independent administrator access and rotate
keys. That interval retains single-factor risk. Control access to initial
credentials and the operator shell, verify identity outside the affected
account before resets and retain audit records. Use the
[rollout and recovery procedure](../specs/2026-09-two-factor-authentication.md#73b-privileged-access).
The install-wide switch still governs ordinary accounts.

This covers the privileged subset of [ASVS 5.0.0 V6](https://github.com/OWASP/ASVS/blob/master/5.0/en/0x15-V6-Authentication.md)
6.3.3, 6.3.4 and 6.8.4. It makes no claim of universal MFA or hardware-only
authentication. See OWASP's [MFA](https://cheatsheetseries.owasp.org/cheatsheets/Multifactor_Authentication_Cheat_Sheet.html)
and [authorization](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html)
guidance, [WebAuthn user verification](https://www.w3.org/TR/webauthn-3/#user-verification),
[OpenID Connect Core](https://openid.net/specs/openid-connect-core-1_0.html#IDToken)
and the [AMR registry](https://www.rfc-editor.org/rfc/rfc8176.html).
