# ADR 0077: Screen new passwords offline and verify the exact input

- Status: Accepted
- Date: 2026-12-28

## Context

An openZEV installation may allow password-only access. Factor requirements and
enrolment can change after setup. Password creation happens through the API,
the Django admin and operator commands. An installation must also support
recovery while disconnected from external screening services.

## Decision

Use one Django policy for new passwords, regardless of current MFA status.
Allow 15 to 1024 Unicode code points, with no character-class requirements.
Compare against local common, breach-derived and account-specific values.
Confirm, hash and verify the exact
input, including spaces. Require single-line values because [HTML password controls](https://html.spec.whatwg.org/multipage/input.html#password-state-(type=password))
remove line breaks. Keep password verification independent of the policy.
Match complete sequences of service and account words. Fuzzy letter similarity
can reject unrelated phrases that happen to share letters with an email address.

This follows [ASVS 5.0.0 V6.2](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md#v62-password-security)
and the OWASP [authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
and [reset](https://cheatsheetseries.owasp.org/cheatsheets/Forgot_Password_Cheat_Sheet.html) guidance.
We use the [NIST single-factor minimum and whole-password screening](https://pages.nist.gov/800-63-4/sp800-63b.html#passwordver).
NIST recommends NFC normalization before hashing. To preserve existing hashes and
exact input, we keep the original Unicode sequence. Visually identical strings
with different code points can therefore be different passwords. The extra
context check considers only letters, so adding digits to a known name, even a
long number, does not make it an acceptable password.

## Consequences

Screening sends no secret, digest, prefix or account information to a third
party. A bundled snapshot has limited coverage and needs review when the policy
or the corpus changes. It cannot tell whether a particular account was breached.
The [access spec](../specs/2026-03-community-and-access.md#password-policy)
defines the data, tests and rollout. Existing accounts need no migration.

## Alternatives considered

- A remote range lookup exposes a digest prefix and introduces a network
  dependency during recovery.
- Django's common list alone includes many entries below the new minimum.
- Requiring digits or symbols rules out long passphrases and does little to
  discourage predictable choices.
