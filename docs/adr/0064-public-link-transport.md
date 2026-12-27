# ADR 0064: Keep public link credentials out of HTTP request URLs

- Status: Accepted
- Date: 2026-12-27

## Context

Printed invoice codes must keep working across reprints. A participant can
also sign in through an invitation or a separate email. Request targets can
reach access logs at every proxy, including those outside openZEV's control.

## Decision

Generate links with a [fragment](https://www.rfc-editor.org/rfc/rfc3986#section-3.5)
on the trusted HTTPS frontend origin. The page receives the fragment locally.
`LinkEntry` takes the credential into memory and replaces the browser history
entry before rendering the consumer. The SPA document sets `no-referrer`.
The browser can also read the old query and sign-in path forms, subject to
the same server checks. Their first page request still exposes the old URL.

Keep [sign-in](0047-centralize-browser-sign-in.md), onboarding and account
confirmation exchanges in POST bodies. Keep the invoice prefix in the path
and present the secret in the Authorization header on **every** detail, chart
and PDF GET. The API rejects the old query form. See
[the invoice contract](../specs/2026-09-participant-invoice-access.md#51-tier-1--read-one-invoice)
and [ASVS 5.0.0 §14.2.1](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x23-V14-Data-Protection.md).

## Consequences

- Storage, reissue and [lifetimes](../specs/2026-10-account-creation-and-sign-in.md#4-ways-to-authenticate)
  stay unchanged. Reprints share the current credential. Printed codes have
  no cutoff date and remain subject to revocation and access checks.
- Refreshing a cleaned page loses its credential. A phone may reload the tab
  after a switch to a banking app. Rescan the invoice or reopen an invitation.
  Spent one-time links need replacement. Keeping credentials in `sessionStorage`
  would extend access on shared devices.
- Sign-in exchanges wait for startup cookie refresh. An abandoned sign-in
  can still set a cookie. Reconcile the account before the next sign-in
  in this document, but never redirect or save a file for a departed visit.
  Other tabs can still change cookies. History replacement cannot erase
  earlier copies, including in browser sync. Disable link rewriting and click tracking.
- Deploy frontend, API, mail and PDF workers together. Drain older instances,
  invalidate cached entry pages and public API responses, and reload open tabs.
  Forward Authorization and bypass shared caches. Exclude request targets,
  referrers, authorization headers, bodies and full client URLs from diagnostics.
  Use synthetic links to verify ingress logging and failures.
- For rollback retain fragment support and the corresponding API reader.
  A full application downgrade cannot read newly distributed fragment links.
  If unavoidable, send replacement links and supply replacement paper under
  the downgraded release. Immutable delivered PDFs still contain the newer QR
  and take precedence over a regenerated PDF on the public download route.
  A downgrade also restores query exposure.

## Alternatives considered

A redirect from a credential-bearing request still exposes that request to the
server. A second invoice session would
need independent expiry and revocation checks.
