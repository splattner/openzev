# Feature Spec: Participant access from the invoice

- Spec ID: SPEC-2026-participant-invoice-access
- Status: Completed (extended — see Increments)
- Scope: Major
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-09-06
- Target Release: 1.11.0
- Related Issues: [#589](https://github.com/splattner/openzev/issues/589)
- Related ADRs: —
- Impacted Areas: backend | frontend | docs

### Increments

| # | Delivered | PRs |
|---|---|---|
| 1 | Tier 1 endpoint, QR, public page, tier 2 magic link, opt-in setting | #591, #593, #594, #595 |
| 2 | The insights-page charts on the public page. **Reopened §9**: its limit moved from a list of forbidden fields to a principle, because the flow diagram is both a "neighbour's figure" and a "ZEV-wide total" and is printed on the same sheet as the QR | #596 |
| 3 | Gaps found reviewing the delivered feature: revocation made reachable (§3 and §8 promised it and nothing called `revoke()`), the admin console tab for the sign-in mail, the default-template fallback, the public page rendered in the invoice's language, and user-guide coverage | #602, #603, #604, #605, #606 |

A spec marked Completed and then extended should say so in one place, rather
than leaving a reader to infer it from a section that postdates the status.

---

## 1. Problem and outcome

Before invoice and onboarding links, `send_participant_invitation()` was the only door
in: it generated a temporary password, set `must_change_password`, and emailed a
username and that password. Before seeing a single number a participant must
find the email, log in with a generated password, then invent and store a new
one.

That is a poor trade for what they get. A resident checks their electricity
twice a year — when the bill arrives, and when it looks wrong. The account
outlives their interest in it by months, and the password chosen under duress is
forgotten by the next billing period. So most participants never activate, and
the consumption data that would explain the bill stays behind a login they never
passed.

A participant can scan the QR on their invoice to see that invoice and
what drove it without signing in. They can request a separate sign-in
link for an eligible account at the address on file.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Backend — model | `invoices.InvoiceAccessToken`: per-invoice bearer token, revocable |
| Backend — model | `accounts.MagicLinkToken`: one-time, short-lived, issues a session |
| Backend — API | `GET /api/v1/public/invoices/<prefix>/` — tier 1, unauthenticated |
| Backend — API | `POST /api/v1/public/magic-link/request/`, `POST /api/v1/public/magic-link/consume/` — tier 2 |
| Backend — PDF | Second QR on the insights page, separate from the QR-Rechnung |
| Backend — settings | `Zev.participant_invoice_access` opt-in flag |
| Backend — audit | `AuditEventSource.INVOICE_LINK`; issuance and consumption events |
| Frontend | `PublicInvoicePage` at `/i/:prefix`, outside `ProtectedRoute` |
| Docs | `docs/user-guide/` — operator-facing description of the opt-in |

### Out of scope

- **Replacing the password invitation.** It stays for participants who want a
  conventional account, and for owners and admins, who are unaffected by all of
  this. This spec adds a door; it does not close one.
- ~~A consumption chart on the public page.~~ **Delivered.** All three figures
  from the insights page — energy comparison, average daily profile and the
  energy-flow diagram — are served verbatim from `pdf_charts`, on their own
  cached route (§5.5).
- **A QR on the annual statement or contract.** Same mechanism would apply, but
  each document carries its own disclosure question. See §10.
- **Passwordless login for owners and admins.** A management account is not a
  document-bearer credential and should not become one.

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Unchanged. Can revoke the token on any invoice they can reach |
| ZEV manager | Can enable invoice access for an active ZEV they manage. Can revoke its invoice links even after the ZEV is disabled |
| `participant` | Unchanged when logged in; gains the two public paths below |
| `guest` (bearer of an invoice) | Tier 1: read that one invoice. Tier 2: request a link to the address on file — never chooses the address |

The five public views in `invoices.views_public` use `authentication_classes = []`.
Four use `AllowAny`. Session creation in `magic_link_consume` uses
`SignInCsrf`. The invoice credential and the one-time
sign-in token have separate scopes (§9).

**Frontend:** `/i/:prefix` sits outside `ProtectedRoute` entirely, like the
login route.

## 4. Data model

### 4.1 `InvoiceAccessToken`

**Model:** `invoices.models.InvoiceAccessToken`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | PK |
| `invoice` | `FK(Invoice, CASCADE)` | — | `related_name="access_tokens"` |
| `prefix` | `CharField(32)` | — | `unique`, `db_index`. Generated as 16 hex characters in the URL |
| `secret_encrypted` | `TextField` | — | Non-editable Fernet ciphertext of `secrets.token_urlsafe(32)` bound to the token ID, invoice ID and prefix |
| `created_at` | `DateTimeField` | `auto_now_add` | |
| `revoked_at` | `DateTimeField` | `null=True` | Set on explicit revocation, participant anonymisation (§5.6) or legacy duplicate cleanup |
| `last_used_at` | `DateTimeField` | `null=True` | Written at most once per hour |

The `secret` property decrypts the [stored credential](2026-12-stored-credentials.md)
under `CREDENTIAL_ENCRYPTION_KEYS` to reproduce the same QR when regenerating a
PDF. With no usable key the renderer skips the access QR, leaves any existing
token in place and still delivers the invoice.

**No automatic expiry.** Disabling the ZEV or turning off participant
invoice access suspends its invoice links. Revoke an exposed link (§5.6)
before re-enabling access.

**Stability across regeneration.** The partial unique constraint
`one_unrevoked_access_token_per_invoice` allows at most one token per
`invoice` with `revoked_at IS NULL`. Reprints reuse its prefix and secret.
`get_or_create_for_invoice` refuses anonymised participants (`ValueError`)
and mints only when no unrevoked token remains (§5.6).

**Upgrade.** Earlier versions revoked only the newest link. A reprint could
then reuse an older duplicate. Migration `invoices.0040_one_unrevoked_access_token_per_invoice`
keeps the newest live link (lowest UUID on ties) only if issued after any
prior revocation. This also retires links minted during a revocation.

PostgreSQL holds an exclusive token table lock through cleanup and index
creation. The scoped audit log (§8) identifies affected invoices. Prior
revocation dates and PDFs stay unchanged. **Some printed QRs stop working.** See the
[maintenance steps](../user-guide/01-getting-started.md#6-back-up-and-update)
and [scoped restore guidance](../user-guide/18-backups.md#restoring-one-community).

Rollback drops the index without reactivating links. On reapplication,
the system event must match the ZEV, invoice, surviving token UUID and
latest revocation timestamp to identify a previous cleanup. Without that
evidence the revocation cutoff applies.

**The printed URL** is `{FRONTEND_URL}/i/<prefix>#s=<secret>`, built by
`access_tokens.public_url()`. It points at the SPA rather than the API because
it is a page a person opens; the route resolves the token through the API
itself.

### 4.2 `MagicLinkToken`

**Model:** `accounts.models.MagicLinkToken`

Like `EmailVerificationToken`, this token can be used only once.

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `user` | `FK(User, CASCADE)` | — | `related_name="magic_link_tokens"` |
| `token_hash` | `CharField(64)` | — | Non-editable, unique, indexed SHA-256 hex digest of `secrets.token_urlsafe(32)` |
| `created_at` | `DateTimeField` | `auto_now_add` | |
| `consumed_at` | `DateTimeField` | `null=True` | |

`is_valid()` requires an unconsumed token less than **10 minutes** old, measured
from creation even for links already in mailboxes at upgrade. This bounds a requested
sign-in link under [ASVS 5.0.0 §6.5.5](https://github.com/OWASP/ASVS/blob/v5.0.0/5.0/en/0x15-V6-Authentication.md).
Email remains a sign-in method and cannot satisfy the local second-factor challenge.
Issuing a new link consumes any earlier unconsumed links for that account.

### 4.3 `Zev.participant_invoice_access`

| Field | Type | Default | Notes |
|---|---|---|---|
| `participant_invoice_access` | `BooleanField` | `False` | Opt-in per ZEV |

Default `False`, and the migration opts nobody in — the same rule
`zev.0023_zev_itemize_tariff_bands` followed in 1.9.0. This changes a document
participants receive and exposes data without a login; that is an operator's
decision to take, not one to inherit on upgrade.

With the flag off, new renders omit the participant QR and do not mint a
token. The public invoice, charts and PDF endpoints return 404. A sign-in
link request still returns 202 unless throttled, but sends no mail (§5.3).

## 5. API contracts

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/public/invoices/<prefix>/` | GET | `AllowAny` | Tier 1: one invoice |
| `/api/v1/public/invoices/<prefix>/pdf/` | GET | `AllowAny` | Tier 1: its stored PDF |
| `/api/v1/public/invoices/<prefix>/charts/` | GET | `AllowAny` | Tier 1: its three figures |
| `/api/v1/public/magic-link/request/` | POST | `AllowAny` | Tier 2: email a link |
| `/api/v1/public/magic-link/consume/` | POST | `SignInCsrf` | Tier 2 sign-in |

Routed under a new `public/` prefix so that "unauthenticated by design" is
visible in the URL and greppable in the router, rather than a property you learn
by reading a permission class.

All these responses and the `/i/` and `/signin/` entry pages use
[`Cache-Control: private, no-store`](2026-09-production-hardening.md#http-response-caching),
including failures.

### 5.1 Tier 1 — read one invoice

`GET /api/v1/public/invoices/<prefix>/`

For this GET and both attachment GETs (§§5.2 and 5.5), require
`Authorization: Bearer <secret>`. The three views have no session
authentication. Reject an `s` query parameter even with a valid header.
Resolve the token on every request before reading any file or cached data.

Invoice, PDF and chart reads and sign-in link requests use `access_tokens.resolve()`.
Before lookup, the prefix must match `[0-9a-f]{16}` and the secret must match
`[A-Za-z0-9_-]{43}`. Both must be strings that match in full, without trimming
or coercion. The resolver also validates the decrypted secret before comparing
the two with `hmac.compare_digest`.

**Response 200:**

```json
{
  "invoice_number": "SON-00014",
  "zev_name": "ZEV Sonnenhof",
  "participant_name": "Anna Muster",
  "period_start": "2026-01-01",
  "period_end": "2026-03-31",
  "status": "paid",
  "is_paid": true,
  "due_date": "2026-04-30",
  "total_chf": "238.87",
  "credit_applied_chf": "0.00",
  "amount_due_chf": "238.87",
  "currency": "CHF",
  "energy_summary": {
    "local_kwh": "320.5",
    "grid_kwh": "180.0",
    "total_kwh": "500.5",
    "local_share_pct": "64"
  },
  "items": [
    {"category": "energy", "description": "Solarstrom ZEV",
     "quantity": "412.500", "unit": "kWh", "total_chf": "92.81"}
  ],
  "language": "de",
  "has_pdf": true
}
```

| Status | When |
|---|---|
| 200 | Token found, not revoked, secret matches, ZEV opted in, ZEV enabled, participant not anonymised |
| 404 | Unknown prefix, revoked token, anonymised participant, missing or wrong secret, ZEV opted out or disabled |
| 429 | Throttled |

`language` is the ZEV's `invoice_language`, and it is **not a reader
preference**: the line items were written in it by the billing engine and the
chart labels are baked into the SVGs in it, so the page renders itself in it
rather than in the visitor's browser locale. The frontend binds it with
`getFixedT` — calling `changeLanguage` would persist the ZEV's language as the
visitor's own app language.

`has_pdf` tells the page whether to show the download button (§5.2).
The response omits the URL to avoid repeating the secret.

After routing and throttling, all three reads return 404 with
`{"detail": "This link is not valid."}` for malformed credentials or any other
failed token lookup. They leave `last_used_at` unchanged and record no view.

`energy_summary` is `pdf_stats._build_energy_summary(invoice)` verbatim — the
same four figures the insights page prints, read off `Invoice.total_local_kwh`
and `total_grid_kwh` rather than recomputed, so the page and the paper cannot
disagree. It is `null` when the invoice has no consumption, which is the same
condition that suppresses the insights page and the QR (§6).

`is_paid` reflects whether the current `status` is `paid`. The issued `amount_due_chf`
already includes applied credits and rounding. The public response remains identical
after a partial payment. Payment records, amounts received and live balances stay private.

Use `paymentState` with the Swiss civil date and `due_date` for **Payment due** and
**Overdue**. Label the issued `amount_due_chf` as **Invoice amount before payments**
or **After credit, before payments** when `credit_applied_chf` is positive.
**Paid** shows the issued amount after credit.
**Cancelled** shows zero even if the frozen amount due is positive. A zero amount
due says **No payment required**. A negative amount is a payout to the participant,
shown as a positive magnitude and marked as paid out once settled. Keep the original
positive invoice total as secondary information when it differs from the headline.
All labels use the invoice language.

The invoice JSON omits participant contact and bank details, other invoices,
other participants and ZEV-wide totals. The PDF and charts are separate
responses (§§5.2 and 5.5).

All five public views share the per-IP `InvoiceLinkThrottle` limit
(default 60/hour, configured by `INVOICE_LINK_THROTTLE_RATE`).

### 5.2 Tier 1 — the PDF

`GET /api/v1/public/invoices/<prefix>/pdf/`

After the same token checks, both endpoints try the delivered PDF first,
then `Invoice.pdf_file`. The detail response is 200 with `has_pdf: true` if
either copy opens and `has_pdf: false` otherwise. The download checks again
and streams the PDF with `Content-Disposition: inline` or returns the generic
404 if neither opens. Neither endpoint generates or queues a PDF.

### 5.3 Tier 2 — request a link

`POST /api/v1/public/magic-link/request/` with `{"prefix": "...", "s": "..."}`.

The invoice token identifies the participant. The server uses
`participant.email` and ignores any address supplied by the caller.

Invalid JSON returns 400. **Parsed, unthrottled requests return 202** with
`{"detail": "If the account can be reached, a link has been sent."}`.
The response is the same for an invalid invoice link, a participant without
an email address or an account that requires independent authentication.
Malformed credentials and non-object JSON bodies get the same 202 without a token or email.
`account_for_participant`
catches `LinkRefused` from `link_account_for` and returns `None`; nothing is
issued or sent. Eligibility, promotion and cancellation follow the canonical
[onboarding account policy](2026-09-participant-onboarding-link.md#no-link-signs-in-an-account-with-its-own-login).
Eligible accounts are created passwordless by `ensure_participant_account`,
with `must_change_password=False`. Requests preserve existing passwords and flags.
Eligibility resolution and issuance share a transaction; `magic_links.issue` locks
the user before token writes, serializing issuance with recovery and promotion.
Email delivery occurs after that transaction. Issuance ordered after a password
write may create a new link; a promoted account cannot consume participant links.

`MagicLinkRequestThrottle` also limits requests per well-formed invoice prefix
(default 5/hour, configured by `MAGIC_LINK_THROTTLE_RATE`), across IP addresses
and regardless of the secret. A missing or malformed prefix uses only the
per-IP limit. Exceeding either limit returns 429.

### 5.4 Tier 2 — consume

`POST /api/v1/public/magic-link/consume/` with `{"token": "..."}`.
The [JSON and pre-authentication CSRF checks](2026-03-community-and-access.md#51-jwt-authentication)
run before spending the link, including in a new browser.

Marks `consumed_at`, issues the normal auth cookies via the same helper
`verify_email` uses, and returns `{"detail": "Signed in."}` or an MFA challenge.
Subsequent requests use participant scoping and `src=participant_link` provenance.
After full authentication, including required MFA, pending credentials are retired
and a separate fixed recovery deadline is issued; unflagged passwords are preserved.
Session renewal retains provenance without renewing recovery permission. See
[setup and recovery](2026-09-participant-onboarding-link.md#password-setup-and-explicit-recovery).

A link whose account gained its own login after it was issued is spent without
signing in (`magic_links.consume` returns `None`): such an account signs in with
its own login (§5.3).

Consumption locks the user before the token, matching access promotion's lock
order. The view holds that lock through challenge/session issuance; credentials
remain unchanged while MFA is pending. First independent access retires participant
credentials and sessions (onboarding spec §4).

| Status | When |
|---|---|
| 400 | Malformed, unknown, consumed, expired, or the account now has its own login |
| 200 | Valid, unconsumed, less than 10 minutes old |
| 429 | Throttled |

### 5.5 Tier 1 — the charts

`GET /api/v1/public/invoices/<prefix>/charts/` returns the insights page as
data: `{title, intro, charts: [{key, title, description, svg}]}`, laid out on
the page the way the PDF lays it out — a section heading and intro, then each
figure under its own title and description.

**The copy travels with the pictures**, rather than being looked up in the
frontend's locale. A chart's embedded labels are rendered in the ZEV's
`invoice_language`, so a reader whose browser is English opening an invoice a
ZEV issues in German must not get an English heading over a German diagram. The
document has one language and the server knows which.

A chart that cannot be drawn is **absent**, not null: a fee-only invoice has no
consumption to profile, and the page should not have to filter holes.

**Its own route, not part of the invoice payload.** Building these runs
`build_invoice_pdf_period_context`, which reads every meter reading in the
period via `community_totals_by_timestamp`. The invoice figures are a few
indexed reads; the pictures are a full period of allocation work, and the
former must not wait behind the latter.

**Cached for an hour**, keyed on the payload version, invoice ID and `updated_at`. The
cache is what stops an unauthenticated caller making the server redo that work
per request; the `updated_at` component is what stops a regenerated invoice
serving the previous period's picture.

The chart endpoint calls the same `pdf_charts` builders as the PDF. If a
builder fails, the view logs the error and returns an empty `charts` list.

**Escaping is load-bearing here.** The flow diagram labels nodes with
`participant_name`, which an operator types, and the page injects the SVG with
`dangerouslySetInnerHTML`. Everything reaching the SVG goes through
`pdf_charts._esc`, and `test_a_hostile_participant_name_cannot_inject_markup`
asserts it — the cost of being wrong is script execution on a page served
without a session.

### 5.6 Revoking a printed link

[Participant anonymisation](2026-12-participant-retention.md) revokes active
invoice links for that membership. Stored PDFs retain their original QR bytes.
The link stops resolving, and a new render omits the participant-access QR.

`POST /api/v1/invoices/invoices/<id>/revoke-access/` requires
`IsAuthenticated` and `HasZevAccess`. Only admins and managers of the
invoice's ZEV can revoke.

Revocation disables every live token on this invoice, including legacy
duplicates and suspended links. Other invoices are unaffected. Re-enabling
access cannot revive revoked links. After commit, old QRs return 404 for
details, PDFs and cached charts. Sign-in requests return 202 without
sending email. Reads authorised before commit may finish unless they
lose the visit lock (§8).
Authorised users retain access to the stored PDF and delivered
[inbox copy](2026-11-participant-document-inbox.md).

Mint and revoke serialize on the participant, even before the first mint.
PostgreSQL takes ZEV key-share first, then participant `FOR NO KEY UPDATE`
to allow credit note foreign-key checks. A render already underway may
publish a revoked QR but cannot overwrite a newer
[replacement PDF](2026-03-invoice-lifecycle-and-communication.md#81-pipeline).

After waiting, revocation rechecks management access before auditing (§8).
Loss of invoice scope rolls the update back and returns 404.

Restoring a backup also restores `revoked_at` as of the backup date.
After a [community restore](../user-guide/18-backups.md#what-else-to-know),
review links that may have become active again.

| Status | When |
|---|---|
| 200 | Revoked; body is the updated invoice, whose `access_link` is now `null` |
| 404 | No active link on this invoice, or the caller cannot reach the invoice |
| 403 | Authenticated but lacks management access to any ZEV and is not an admin |

The invoice **detail** payload carries `access_link` — `prefix`, `created_at`,
`last_used_at`, or `null` — so the UI can show the state and offer the control.
Never the secret: the prefix identifies the row but cannot open anything without
it, and it is what ties the card to the `invoice_link.*` audit events.

`InvoiceAccessLinkCard` owns revocation and follows the
[dialog contract](2026-04-frontend-management-page-design.md#dialog-behavior).
The dialog warns that all copies lose QR access and a new code requires
regenerating the PDF. A successful revocation refetches the invoice.

## 6. Async and integration behavior

**Email.** A new `EMAIL_TEMPLATE_DEFAULTS` entry `participant_magic_link`,
overridable through the existing `EmailTemplate` admin like
`participant_invitation`. Context: `participant_name`, `zev_name`, `link_url`,
`valid_minutes`. Both the email and field catalogue sample derive `valid_minutes`
from `MAGIC_LINK_LIFETIME`. Update any custom text that hardcodes an older lifetime.

The API served it from the start, but the admin page rendered a hardcoded
three-tab list, so it was editable by API only until #604 — a template nobody
could reach through the UI, with nothing failing to say so.
`tests/email-template-parity.test.ts` now reads `EMAIL_TEMPLATE_DEFAULTS` out of
the backend source and asserts the UI covers every key.

A template whose placeholders cannot be rendered falls back to the shipped
**default**, not to the raw template (#603): this mail exists to carry one URL,
and sending it raw delivers a body reading `{link_url}` — a sign-in email with
no way to sign in.

**QR rendering.** `qrcode==8.2` is already a dependency, distinct from
`qrbill==1.2.0`. The Swiss QR-Rechnung payload is regulated and cannot carry a
portal URL, so this is a **second, separate** QR.

**It goes on the insights page** (`.insights-page`, `invoice_pdf.html:850`),
never on the payment page and never on a page carrying the QR-Rechnung. Three
reasons, in order of weight:

1. **It cannot be confused with the payment code.** `.payment-page` and
   `.insights-page` both carry `break-before: page`, so the two QRs are never
   on the same sheet — including under `inline_qr_payment`, where the slip
   sits on page 1 and the insights page is still its own.
2. **It is already the consumption page.** The link leads to the same figures
   the page prints, so the QR is an invitation to see more of what the reader
   is looking at rather than an unrelated marketing square.
3. **It costs no page.** 1.7.0 brought a typical invoice to one page plus
   insights; this adds nothing to that count.

**No insights page means no QR.** `pdf._build_access_qr()` takes
`energy_summary` as an argument rather than re-deriving the condition, so the
page and the code are decided by the same value. A fee-only invoice with no
consumption has nothing to show online and gets no QR.

**A QR failure must not cost the invoice.** `_build_access_qr` catches and logs,
returning `None`. A document that fails to render because a convenience link
could not be built would be a bad trade.

**Rendered size 24 mm**, against the QR-Rechnung's standard-fixed 46 mm, and
captioned "This is not a payment code" in all four locales. A second QR on an
invoice that did not say so would be read as the one people already expect, and
paying the wrong thing is the only failure here that costs money.

## 7. Frontend

### 7.1 `PublicInvoicePage`

**File:** `frontend/src/pages/PublicInvoicePage.tsx`

- Route: `/i/:prefix`, `#s=` in the fragment (§9.1). Registered **outside**
  `ProtectedRoute`, alongside the login route.
- The query keys are `['public-invoice', prefix, visit]` and
  `['public-invoice-charts', prefix, visit]`. A per-mount React `useId()`
  isolates visits. Both queries set `gcTime: 0` and disable retries.
- `invoiceRequest` uses Fetch with the bearer header, omits session cookies
  and referrers, and disables redirects and HTTP caching. Join the API base and
  path with one slash. Each PDF button press fetches a fresh blob and rejects
  a declared non-PDF media type. `downloadBlob` revokes the temporary object URL
  after the click. Discard late downloads after leaving the visit. Strip
  controls and replace path separators with underscores in the download name.
  A PDF 404 can mean the file alone is missing, so show the translated
  download error and leave the invoice visible. A PDF 429 shows the rate
  limit in the invoice language, including the wait time when available.
  A request for a sign-in email
  queued while offline also checks that the visit is still active before dispatch.
  Both mutations use a 30-second collection interval so a pending action without
  observers cannot trigger repeated zero-delay timers.
- Renders: ZEV name, participant name, period, status, line items grouped by
  category, total, and a PDF download when `has_pdf` is true.
- Money uses the document's Swiss locale. Missing or malformed totals and
  line amounts show `—` alone. The currency appears only with a valid total.
- The operator's [privacy notice](2026-03-admin-governance-and-settings.md#94-adminsystemsettingspage) appears before the sign-in link action. The notice and its retry button use the invoice language. Loading and invalid-link cards use the app language. Notice requests omit the invoice credential.
- **Send me a sign-in link** shows the same confirmation for every 202. After a
  network failure or rate limit, show the translated error and allow a manual retry.
- A connection failure, rate limit or server error during a refresh keeps the
  loaded invoice visible with a warning and **Retry** in the document language.
  Initial failures offer **Retry** in the app language. A rate limit includes
  the server’s wait time when available. A paused request shows an offline
  notice until reconnection. A failed manual retry restores lost button focus.
- On an HTTP error, the Fetch readers throw `InvoiceRequestError` with the
  status and, for a coded 429, the numeric wait in seconds. They never retain
  the request headers or raw response body. Empty or non-JSON responses
  still carry their status.
- A 404 from either the invoice or charts request replaces the cached invoice
  with `null`. A chart 404 cancels any pending detail query for that link.
  Other chart errors leave the invoice readable. Missing credentials and
  unavailable links show **Invoice link unavailable** without invoice details
  or an invoice retry, even if the next refresh fails.

**No app chrome.** The page must not mount the authenticated `Layout`: a reader
here has no ZEV switcher, no nav, and no session, and showing the shell of an
app they cannot enter is worse than a plain document.

### TypeScript types

**File:** `frontend/src/types/api.ts`

```typescript
export interface PublicInvoiceItem {
  category: InvoiceItemCategory
  description: string
  quantity: string
  unit: string
  total_chf: string
}

export interface PublicInvoice {
  invoice_number: string
  zev_name: string
  /** The language the invoice was issued in — not a reader preference. */
  language: string
  participant_name: string
  period_start: string
  period_end: string
  status: string
  is_paid: boolean
  due_date: string | null
  total_chf: string
  credit_applied_chf: string
  amount_due_chf: string
  currency: string
  energy_summary: {
    local_kwh: string
    grid_kwh: string
    total_kwh: string
    local_share_pct: string
  } | null
  items: PublicInvoiceItem[]
  has_pdf: boolean
}
```

## 8. Audit

A new `AuditEventSource.INVOICE_LINK`, alongside `API_KEY` — which exists for
exactly this reason, so an action is traceable to the credential that took it
and not only to the person it belongs to.

| Event | When | Notes |
|---|---|---|
| `invoice_link.viewed` | Invoice detail GET succeeds (§5.1) | At most once per token per hour. Metadata records `token_prefix`. Chart and PDF requests do not trigger this event |
| `invoice_link.magic_link_requested` | Sign-in email sent without an exception | Targets the account, names the invoice and records `token_prefix` |
| `invoice_link.magic_link_consumed` | Tier 2 consume | The link is spent even when the response is an MFA challenge |
| `auth.login` | Tier 2 session issuance | After any required MFA, with invoice-link source and no ZEV scope |
| `invoice_link.revoked` | Manager or admin revokes an invoice's links | One event in the same transaction with actor, ZEV, invoice and `token_prefix` of the newest live link. No secret |
| `invoice_link.legacy_retired` | Upgrade cleanup (§4.1) retires links | One system event per affected invoice and ZEV, with `count`, `retired_at` and nullable `retained_id` (token UUID). No prefix or secret |

Audit failure rolls back revocation. No active link means 404 without a
success event.

The public view prepares its response before locking, including any file
access. A visit due for recording locks the unrevoked token after ZEV
key-share. The hourly stamp and view event commit together. Concurrent
readers record one visit. If revocation wins the lock, discard the prepared
response and return 404 without a stamp or event.

## 9. Security model

**Tier 1 grants read access to one invoice.** Anyone with the complete, valid
link can view that invoice, its current payment status, its charts and its
stored PDF. Possession of the link does not prove the reader received the
paper invoice or is the participant.

1. **Keep the scope of the printed document.** The energy-flow diagram can
   name other producers and show community totals because it is printed on
   the same sheet as the QR. This does not authorize a separate ZEV report
   or access to another participant's invoice.
2. **Resolve the token to a single `Invoice`.** A participant-wide lookup
   would expose other invoices and depend on assignment dates. Missing
   date checks previously exposed adjacent holders' readings (#579).

Tier 2 requires a separate one-time link sent to the address on file.
The invoice link lets the reader request that email but grants no session
and gives them no choice of recipient (§§5.3–5.4).

### 9.1 Invoice links in logs

Keep the complete link private. For new links the browser sends only the
path and prefix to the page server. The SPA accepts both the new fragment
and original `/i/<prefix>?s=<secret>` paper links. The first request for
old paper inevitably contains the query. Only the page supports this
compatibility path. The API requires the header (§5.1). The sign-in link
request sends `prefix` and `s` in the POST body and sends the separate
`/signin/#token=…` link to the address on file (§5.3).

Reprinting changes the encoding of an older QR while retaining the same
credential. Revoking that credential blocks both forms on future requests,
including downloads from an already open page. It cannot recall bytes
already returned or requests already authorized. Old printed codes have no cutoff date.
See [ADR 0064](../adr/0064-public-link-transport.md) for release and rollback.

The [bundled nginx and Gunicorn access logs](2026-09-production-hardening.md#logging)
omit raw paths, query strings and `Referer`. Audit events that identify
the invoice token use its prefix (§8). Audit redaction does not filter
HTTP logs.

If a stored PDF fails to open, the warning identifies the copy, invoice ID,
ZEV ID and exception type. It omits the link, filename and exception text.

Before issuing real links, use a dummy invoice and a controlled mailbox
to exercise the page, API requests and sign-in link request. Include
failed requests. Check the edge proxy, ingress, application logs, error
reports and telemetry for captured URLs, headers, bodies and query keys. Omit or
redact the secret at each layer. Revoke any exposed link (§5.6).

## 10. Deferred decisions

| Decision | Taken | Revisit when |
|---|---|---|
| ~~Consumption chart on the public page~~ | Delivered — all three, verbatim (§5.5) | — |
| QR on annual statement and contract | No | Each document needs its own disclosure argument |
| Token expiry | No — revocation instead | If a leaked-invoice incident ever happens |
| Second factor on tier 1 | No | If tier 1 ever widens beyond one invoice |
| Replacing the password invitation | No | If magic-link uptake makes the password path vestigial |
| Per-participant opt-out | No — per-ZEV only | If a participant asks not to have a QR on their bill |

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| QR mistaken for the payment code | High — a misdirected payment | Separate placement, distinct size, explicit caption; never adjacent to the QR-Rechnung slip |
| Tier 1 widened later "just a little" | High — invalidates §9 | §9 states the constraint; a test asserts the response contains no other invoice's number |
| Leaked invoice used to spam a mailbox | Medium | Per-prefix and per-IP throttles (§5.3) |
| Operator opted in without realising | Medium — data exposed without a login | Default off, migration opts nobody in, and the setting names the consequence rather than the mechanism |
| Magic-link user trapped in a password form | Medium — no password to change | New passwordless accounts have `must_change_password=False` (§5.3) |
| Invoice regenerated, printed QR dies | Medium — support burden | `get_or_create_for_invoice` reuses the unrevoked token (§4.1) |
| Public endpoint triggers a render | Medium — unauthenticated CPU | The PDF route streams stored bytes only and 404s when absent |
| Invoice link captured in logs | Medium — a log reader can open the invoice | Verify deployed logging (§9.1) and revoke any exposed link (§5.6) |

## 12. Test plan

### Backend — `invoices/test_public_invoice_access.py`

The module has 115 tests. In addition to the selection below,
`test_private_reads_reject_url_secrets_even_with_a_valid_header` checks all
three GETs. `test_reprints_share_access_until_revoked_including_cached_charts_and_delivered_pdf`
checks old and new QR credentials through reissue.

**`PublicInvoiceAccessTests`**

| Test | Asserts |
|---|---|
| `test_valid_token_returns_the_invoice` | 200, invoice number and total match |
| `test_wrong_secret_is_indistinguishable_from_unknown_prefix` | Same 404 status and JSON for either failure |
| `test_malformed_links_get_the_same_404_on_all_reads` | Invoice, PDF and charts return the same 404 without stamping use or recording a view |
| `test_missing_secret_is_404` | A prefix alone grants no access |
| `test_revoked_token_is_404` | 404 |
| `test_zev_not_opted_in_is_404` | 404 even with a valid token |
| `test_disabled_zev_is_404_indistinguishable_from_not_opted_in` | Disabling a ZEV and opting out give the same 404 response |
| `test_no_session_is_created` | Opening the invoice sets no session cookie |

**Related public views**

| Test | Asserts |
|---|---|
| `PublicInvoicePayloadTests.test_carries_no_other_invoice` | Another invoice for the same participant cannot supply its number or PDF |
| `PublicInvoicePayloadTests.test_partial_payment_does_not_change_the_public_invoice` | The manager sees the updated balance after a partial payment. The entire public response stays the same, including the rounded amount after credit |
| `PublicInvoicePayloadTests.test_omits_contact_detail` | The participant's email is absent |
| `PublicInvoicePdfTests` (11 tests) | §5.2, including snapshot-only access, missing or unreadable files, safe warnings, no rendering and rejection of invalid secrets before file access |
| `PublicInvoiceChartsTests.test_a_bad_link_gets_nothing` | Wrong chart secret returns 404 |

**`InvoiceAccessTokenTests`**

| Test | Asserts |
|---|---|
| `test_malformed_credentials_are_rejected_before_lookup` | Invalid types, lengths and characters require no query |
| `test_malformed_stored_secret_is_rejected` | A non-ASCII stored value fails closed |
| `test_token_is_stable_across_regeneration` | Same token and secret on a second lookup |
| `test_revoke_then_mint_produces_a_new_token` | New prefix and secret, old link returns 404 |
| `test_public_url_carries_prefix_and_secret` | The URL contains the prefix and its `s` fragment resolves the token |

**`MagicLinkTests`**

| Test | Asserts |
|---|---|
| `test_sends_to_the_address_on_file` | Mail goes to the participant address |
| `test_the_caller_cannot_choose_the_destination` | An address supplied by the caller is ignored |
| `test_a_bad_link_is_still_202` | Wrong secret gives the same 202 response and sends nothing |
| `test_malformed_requests_are_accepted_without_issuing_or_sending_a_link` | Generic 202 with no token, email or request event |
| `test_numeric_prefix_does_not_consume_string_prefix_budget` | An integer cannot request mail or consume the matching string prefix's budget |
| `test_malformed_prefixes_count_only_against_the_ip_limit` | Malformed prefixes share the caller's IP limit and leave other IPs unaffected |
| `test_bad_secrets_count_per_prefix_across_ips` | Each well-formed prefix has its own limit across IPs, even for malformed or incorrect secrets |
| `test_a_participant_without_an_address_is_still_202` | 202 without sending mail |
| `test_no_link_for_an_account_with_its_own_login` | 202, nothing sent, no token for an account that manages another ZEV |
| `test_an_outstanding_link_stops_once_the_account_requires_independent_login` | 400 and no session once the account gained independent access |
| `test_consume_issues_a_session` | Auth cookies set and `auth.login` recorded with invoice-link source |
| `test_consume_is_one_time` | Second attempt 400 |
| `test_malformed_sign_in_tokens_are_rejected` | Non-object bodies and malformed tokens return the same 400 |
| `test_expired_link_is_rejected` | Valid immediately before ten minutes, 400 without an access cookie at the deadline |
| `test_the_user_is_not_trapped_in_a_password_form` | `must_change_password` false |
| `test_consume_stamps_last_login` | `User.last_login` set after a successful consume |

**`PublicInvoiceAuditTests`**

| Test | Asserts |
|---|---|
| `test_opening_records_an_event` | Records the invoice and `AuditEventSource.INVOICE_LINK` |
| `test_refreshing_does_not_flood_the_log` | Four consecutive views record one event |
| `test_a_later_visit_records_again` | A later visit after the one-hour window records a second event |
| `test_failed_view_audit_rolls_back_visit_stamp` | A failed audit leaves no visit stamp and the next request can record its visit |

For revocation, migration and PostgreSQL concurrency tests see the
[invoice lifecycle coverage](2026-03-invoice-lifecycle-and-communication.md#13-test-plan).

### Frontend

All three readers send the secret only in the header and reject 404.
`frontend/screenshots/public-links.spec.ts` checks actual browser requests,
history, storage, legacy links, the PDF download and a subsequent refusal.
It also covers consecutive sign-in and reset links, including navigation
while a sign-in is pending. Page tests cover PDF button visibility,
filenames, discarded late downloads, offline email requests and manual retry
after a rate limit.
Page tests use the real readers with mocked Fetch responses for PDF errors,
retry focus, reconnect and revocation during concurrent invoice and chart requests.
The page tests also check the amount and label for applied credit, zero amounts,
overdue and settled invoices, cancellations and payouts, including the caption
for amounts before payments.

### Production images

The [image smoke check](../../scripts/check-production-images.py) uses a
dummy marker in the Authorization header for all three invoice GETs, in a
sign-in link request body, on legacy page requests and on public API upstream errors. It
checks that the marker stays out of container logs. External proxies and
telemetry still need the deployment check in §9.1.

### Acceptance criteria

- [x] A participant opens the link printed on their invoice and sees that
      invoice, with no login
- [x] The link stays scoped to that invoice, including its current payment status and printed charts (§9)
- [x] Regenerating the invoice PDF does not break a QR already in the post
- [x] Revoking access invalidates all printed links for only the selected invoice
- [x] "Send me a sign-in link" delivers a link to the address on file, and the
      requester never names that address
- [x] A magic-link user reaches the participant portal without ever setting a password
- [x] A ZEV that has not opted in prints no participant QR
- [x] An opted-out or disabled ZEV returns 404 for invoice, chart and PDF
      lookups and sends no sign-in email from an invoice link
- [x] No migration opts an existing ZEV in
- [x] A manager or admin can revoke a printed link from the UI (#602)
- [x] The sign-in mail is editable where operators look for it, and a bad edit
      still delivers a working link (#603, #604)
- [x] The public page renders in the language the invoice was issued in (#605)
- [x] The user guide describes the setting, the QR and revocation (#606)
- [ ] **Verified end to end against a running instance**: a phone camera opens
      a printed QR, the page renders on that screen, the sign-in mail arrives,
      and the link lands in the portal

The last criterion is deliberately unticked. Every step has tests and the parts
have been exercised in isolation, but the chain has not been walked on real
hardware — and the one time this code met a browser it crashed on a stale cache
payload that no test had reason to construct.

## 13. Resolved in review

| Question | Decision |
|---|---|
| Where the second QR goes | The **insights page** — never a sheet carrying the QR-Rechnung. §6 |
| Consumption figures on tier 1 | **Yes**, `energy_summary` verbatim from the insights page. §5.1 |
| `status` in the payload | **Yes** — whether it is paid is the second question a reader has. §5.1 |
| Audit event on a QR open | **Yes** — `invoice_link.viewed`, throttled to one per token per hour. §8 |

## 14. Open questions

- **Should the operator *see* the view events?** Partly answered: the invoice
  detail page now shows `last_used_at` as "Last opened" on the access-link card
  (#602), which covers "did they ever look at it?" — the question that actually
  comes up before chasing a payment. Whether the audit log's UI should gain a
  filter for `invoice_link.viewed` is still open, and is a different question
  from recording them, which it already does.
- **Does the savings callout belong on the public page?** `savings_data` is
  computed for the invoice already and is the most persuasive number a ZEV
  produces. It is also a claim rather than a measurement, and wants its own
  wording review.
