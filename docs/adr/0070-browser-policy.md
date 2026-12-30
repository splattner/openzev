# ADR 0070: Bind browser policy to the frontend build and cookie scope

- Status: Accepted
- Date: 2026-12-27

## Context

Three nginx configurations deliver one static app. Its API origin is a build
argument, while administrators can change map providers at runtime. The PDF
viewer loads an authenticated blob in an iframe. The TLS terminator sits
outside the shipped containers. Production and local HTTP development share
the frontend build.

## Decision

Generate the [SPA policy](../specs/2026-09-production-hardening.md#browser-policy)
alongside the app. Trust same-origin scripts and explicitly allow just the
configured API origin for additional connections. Allow inline styles for
runtime layout and HTTPS images for tile providers. Keep the app out of
frames, allow blob previews, and leave top-level OAuth navigation and
WebAuthn available. Use no-referrer throughout the SPA, with Leaflet's
existing origin-only tile requests. Keep HSTS coverage of the whole host
at the TLS terminator. Subdomain ownership is an operator decision. Django
sets the same frame, base and object restrictions for API and admin pages.

Use `__Host-` for all production authentication cookies. Reject ambiguous
prefixed names before Django session and CSRF processing. The ten-minute
OAuth binding also uses `Path=/`, so every request to this host can carry
it. Use a dedicated host with trusted services only. Development keeps
unprefixed names and the callback path. Production requires fresh sign-in
and clears legacy cookies during refresh or replacement.

## Consequences

Ambiguous names invalidate the affected cookie, even if a valid copy
exists. The user may need to clear cookies and sign in again. A change
of names does not revoke JWTs or Django sessions. See the
[upgrade and rollback instructions](../user-guide/01-getting-started.md#6-back-up-and-update).

## Alternatives considered

- A response nonce would require rewriting static HTML on each request.
  The built app already uses external same-origin script modules.
- Broad script exceptions to support optional API documentation would
  weaken every SPA entry point. Django retains control of upstream pages.
- A legacy credential fallback would preserve a less constrained input
  indefinitely. Expiring the old names and requiring fresh credentials
  gives the upgrade a clear boundary.
- Keeping the old OAuth path with `__Secure-` would still allow sibling
  HTTPS services to set a parent-domain cookie. A dedicated application
  host lets the browser enforce the stronger host restriction.

See [OWASP ASVS 5.0.0 V3](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x12-V3-Web-Frontend-Security.md),
[nginx header inheritance](https://nginx.org/en/docs/http/ngx_http_headers_module.html#add_header)
and [RFC 6797](https://www.rfc-editor.org/rfc/rfc6797#section-8.1).
