# ADR 0061: Keep public link credentials out of HTTP request URLs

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

- No schema, storage, reissue or lifetime changes. Invoices stay usable until
  revoked or otherwise blocked. Reprints share the live credential. Onboarding
  lasts up to 30 days to support repeated sign-in. Magic links last 15 minutes,
  reset links one hour, email changes and signup 24 hours, invitations to a
  team or community seven days. Existing single-use checks still apply.
- Refreshing a cleaned page loses its credential. Reopen the original link.
  Anyone with the original link may still use it within its existing scope.
  Treat email, paper, clipboard, QR readers and browser history sync as sensitive.
  Session exchanges wait for the initial identity check and any pending
  sign-in exchange in the same document. Other tabs can still change cookies.
  Leaving a page prevents late redirects and file saves. It cannot undo a
  session cookie or a one-time credential already consumed by the server.
  History replacement cannot erase earlier copies or protect against scripts
  running on the page. Disable link rewriting and click tracking.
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
server. A persistent browser credential would let a refresh reopen the invoice
but would also extend access on shared devices. A second invoice session would
need independent expiry and revocation checks.
