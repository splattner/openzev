# ADR 0057: API error codes with client-side localization

- Status: Accepted
- Date: 2026-12-10

## Context

API clients need stable error identifiers. OpenZEV has clients that read DRF's
`detail` and field-level validation responses.

## Decision

Return stable error codes and translate them in the client. Keep DRF in charge
of status and headers. Add codes incrementally where clients use them. See the
[API error codes spec](../specs/2026-12-api-error-codes.md).

## Consequences

Clients can translate or branch on codes. During migration, clients also need
to read legacy error responses.

## Alternatives considered

- Translated messages alone give clients no stable identifier. Client translation also avoids server-side locale negotiation.
- [RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html) and [DRF Standardized Errors](https://drf-standardized-errors.readthedocs.io/en/stable/error_response.html) offer broader formats. Adding codes to existing JSON keeps the current media type and field errors.
