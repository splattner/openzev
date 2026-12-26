# Platform Administration

Admins can open **Platform** in the sidebar. These pages apply across communities.
To resume work in a community, choose **Overview → ZEVs → Manage**.
openZEV remembers your previous selection.

![Admin dashboard](screenshots/10-admin-dashboard.png)

- **Overview** (`/admin`) — Overview · ZEVs · Invoices · Dynamic prices · Audit Logs · System health
- **Accounts** (`/admin/accounts`) — Users · Tokens & keys
- **Templates** (`/admin/templates`) — PDF · Email
- **Settings** (`/admin/system-settings`) — Regional Settings · Functions · OAuth · Security · Privacy · VAT · Backup

The existing `/admin/zevs` and `/admin/invoices` addresses open their matching
Overview tabs. Legacy routes (`/admin/audit-logs`, `/admin/api-keys`,
`/admin/pdf-templates`, `/admin/email-templates`) redirect to the matching hub tab.

For general role information, see [Roles and Permissions](11-roles-and-permissions.md).

**Overview** shows totals across all communities. Each invoice status shows
its count and share of all invoices, including cancelled ones. Email statistics
count each attempt separately. **Delivery unknown** appears when at least one
attempt may have reached the recipient without confirmation. Open **Invoices**
for individual records or **System health** to investigate email delivery issues.

In the ZEV, account, OAuth-provider and VAT-rate lists, the pencil is **Edit**
and the bin is **Delete** where deletion is offered. Use **⋯** for more actions.

## ZEV Management

1. Go to **Platform → Overview → ZEVs**
2. The list shows all ZEVs with their name, type, responsible person, and status. A
   **Missing or invalid IBAN** badge marks ZEVs with no valid IBAN configured — billing
   cannot issue payable QR invoices for them yet. The badge reports IBAN status only,
   not overall setup or period readiness.
3. Click **Manage** on a row to enter that ZEV's working scope (selects the ZEV and opens its dashboard)

### Creating a ZEV (with Responsible Person Wizard)

Create a ZEV and assign a new or existing account to manage it.

![Admin ZEV management](screenshots/15-admin-zevs.png)

1. Click **New ZEV**
2. **Step 1** — fill in ZEV details (name, start date, type, billing interval, etc.).
3. **Step 2** — fill in the responsible person details (name, address, email),
   or choose **Existing account** to make someone who already has an account
   the responsible person. Choose a non-admin account with an independent
   sign-in method or a pending invitation.
   The payment section belongs with this person because the participant record
   supplies the creditor name and address on QR-Rechnungen. Enter the optional
   **Bank Name** and **Bank IBAN** for the account receiving participant payments.
   Skipping the IBAN leaves the **Missing or invalid IBAN** list
   badge and the Overview QR warning until the fields are filled under
   ZEV Settings → Billing & payment
4. **Step 3** — add at least one metering point for the responsible person
5. **Step 4** — review, then click **Create ZEV**

openZEV creates the community, a participant record for the issuer and the listed
metering points. The issuer’s account can manage the community.

For a **new account**, confirm your identity before creating the community.
Copy the temporary password shown once at the end and pass it
securely to the responsible person. They have **24 hours** to sign in and
choose a different password. If the password expires, they can
[request a reset link](12-troubleshooting.md#forgot-password).
An **existing account** keeps its name and email address and receives no
temporary password. A pending invitation must still be accepted.
When openZEV first protects an account for management
access, it keeps independent sign-in methods, removes credentials set up through
participant links, ends sessions and revokes API keys, [price feed tokens](23-price-feed.md)
and participant sign-in links.

Admins can also create a bare ZEV (without the wizard) through the API. Nobody
manages it until an admin grants access in **ZEV Settings → People & access**.

The ZEV list shows each community's **issuer** — whom its invoices and contracts
are from.

## Dynamic Price Sources

**Platform → Overview → Dynamic prices** (`/admin/dynamic-sources`) is the
operational console for dynamic tariff sources — the fetched, quarter-hourly
price series described in [Tariff Configuration](07-tariff-configuration.md#dynamic-tariffs).
A source is **global**: it is not owned by any one ZEV, and any number of
communities on the same operator product share one fetch, so this console is
the only place to see and manage all of them at once.

![Admin dynamic price sources](screenshots/17b-admin-dynamic-sources.png)

Use **New source** in the empty list to add the first source. Once a source
exists, the same action appears above the table. If any fetch failed, a count
appears above the affected list. The table lists every
source with its protocol version, billed component/product, current fetch
status, last fetch time, stored point count and usage. **Platform usage**
counts every tariff version that uses the source, including those that use
it as a quarterly reference price. Each community counts once, even when
several versions use the same source. Click the column heading to sort by
the combined count, largest first.

From a tariff's details, **Manage source in platform admin**
opens this tab filtered to that source. **Show all sources** returns to the
complete list. The filter survives reload. A missing source has an explanation
and the same control to return to all sources. Usage counts are platform-wide,
not counts for the selected community.

The **View fetch log** dialog links to **View source activity**,
which opens the platform Audit tab with the source's Target type and
Target ID filled in. Those filters survive reload; **Clear filters** removes
them while keeping other bookmark context.
If activity cannot load, use **Retry**. A failed refresh keeps the last loaded
events visible with a warning.

Each row's menu offers:

- **View prices** — the fetched interval history: a date-range chart,
  interval table, min/max/average statistics, negative-price count, and any
  coverage gaps.
- **View fetch log** — audit events for this source only (fetch outcomes,
  edits, and destructive actions).
- **Fetch now** / **Fetch available history** — queue an immediate refresh,
  or a backfill of everything the endpoint still has. **Fetch available
  history** only appears when the endpoint supports ranged history requests.
- **Re-check capabilities** — re-probes the endpoint to correct how openZEV
  talks to it (in particular, whether it supports ranged/history requests)
  without changing the source's URL, protocol version, or billed component.
  Useful if backfill looked unsupported at creation (so **Fetch available
  history** is missing) but the endpoint was simply empty at that moment.
- **Edit** — change the source's display label. The endpoint, protocol
  version, and billed component/product cannot be changed in place; create a
  new source instead so two price series are never mixed under one label.
- **Clear fetched prices** — deletes the stored prices but keeps the source,
  which refills on the next scheduled fetch. Use this to recover from a
  wrong endpoint or product configuration.
- **Delete source** — removes the source entirely. Disabled, and labeled
  accordingly, while any tariff still uses it.

Both destructive actions ask you to type the source's own display label back
before confirming — no separate reason field, since the label has to be read
off the row you are about to affect, which is what actually prevents picking
the wrong one. Both are refused while a fetch for that source is already
running, and clearing is refused while a non-cancelled invoice was billed
from a tariff linked to that source — the fetched prices are that invoice's
supporting evidence and openZEV does not let you remove it out from under
one.

<span id="system-settings"></span>

## Settings

Regional display settings, feature flags, OAuth providers, and VAT rates are consolidated
under **Platform → Settings**.

Backups are configured in **Platform → Settings → Backup**; see [Backups](18-backups.md).

### Regional

Configure regional display settings in **Platform → Settings → Regional**:

![Regional settings](screenshots/12-admin-regional-settings.png)

- **Short Date Format** — Compact date display (e.g. `DD.MM.YYYY`)
- **Long Date Format** — Expanded date display (e.g. `D MMMM YYYY`)
- **Date/Time Format** — Combined date and time display

> **Note:** The legacy route `/admin/settings/regional` redirects here.

### Functions

Feature flags are managed in **Platform → Settings → Functions**.
See [Feature Flags](#feature-flags) below.

### OAuth

The server needs `CREDENTIAL_ENCRYPTION_KEYS` to store or use client secrets.
If a key becomes unavailable, restore it or enter a replacement client secret
after configuring a new key. See [Backups](18-backups.md).
Verify the token URL with the provider before saving. If you leave the secret
blank while changing that URL, openZEV sends the existing secret to the new
endpoint at the next exchange.

Configure external OAuth login providers in **Platform → Settings → OAuth**:

- **Name** — Provider identifier (e.g. `github`)
- **Display Name** — Human-readable label shown on the login page
- **Client ID / Client Secret** — Credentials obtained from the provider. The
  secret is never shown again after saving: enter it when creating the
  provider, and leave the field blank when editing to keep the existing secret.
- **Authorization / Token / Userinfo URLs** — Provider endpoint URLs
- **Redirect URL** — The callback URL registered with the provider (e.g.
  `https://app.example.com/api/v1/auth/oauth/callback/github/`). The URL path
  must use `/api/v1/auth/oauth/callback/<slug>/` on the API host that started
  sign-in. The production cookie covers the whole host. If the callback
  arrives without it, sign-in fails with `invalid_state`.
- **Scope** — Space-separated OIDC scopes (default `openid email profile`)
- **Enabled** — Toggle to activate or deactivate the provider

**Before upgrading**, check the provider’s documentation for `S256` PKCE support
for sign-in and account linking. The provider must check the verifier when
openZEV sends a challenge. A successful sign-in alone cannot confirm this.

Pause OAuth and update all backend replicas together using the same `SECRET_KEY`.
Remove any `code_verifier` from token URLs in the **updated** console. Only then
enable a policy requiring PKCE for this client, if available, and resume OAuth.
Restart interrupted attempts. A rollback to a version without PKCE can block
sign-in while the policy is active. See [Helm upgrades](https://github.com/splattner/openzev/blob/main/charts/openzev/README.md#oauth-upgrades).

New accounts and email codes for a first password or passkey normally require
`email_verified: true`. Enable **Allow missing email-verification claim** only
if the provider verifies email ownership but omits the claim. An explicit
`false` never qualifies. A verified email match cannot link an existing account.
Users sign in with an existing method and confirm the link on their account page.
If you require a second factor from the provider, it must report it for both sign-in and linking.

A local password or passkey still works after you disable the provider login.
When someone leaves, deactivate their openZEV account too.

Use the final HTTPS URLs for token and userinfo. openZEV refuses redirects,
checks every address for each endpoint and connects directly to a checked
address. It verifies the TLS certificate against the provider hostname.
Production requires public addresses by default.

**When upgrading:** these rules can stop new provisioning through providers
that omit the verification claim, and stop login through private, HTTP, or
redirecting endpoints. Already-linked identities bypass the provisioning claim
check, but still need reachable, allowed endpoints. Review the provider's final
HTTPS URLs and the trust option before upgrading, and verify that an admin has
a working alternative login. For a trusted private provider, Compose deployments
pass `OAUTH_ALLOW_PRIVATE_HOSTS=True` through the release `.env` file
(`backend/.env` for source builds). Helm deployments use
`backend.extraEnv.OAUTH_ALLOW_PRIVATE_HOSTS: "True"`. The private-host option
applies to every provider and does not permit production HTTP.

Check [outbound proxy settings](01-getting-started.md#outbound-proxies) for both
the token and userinfo hosts, including private providers.

> **Note:** The legacy routes `/admin/features`, `/admin/oauth`, and `/admin/settings/vat` redirect to
> the matching tab on the Settings page.

### Security

Choose whether every account must use two-factor authentication, and the grace
period they get, in **Platform → Settings → Security**. See
[Roles and Permissions → Requiring it for everyone](11-roles-and-permissions.md#requiring-it-for-everyone-administrators).
The grace period has no effect on [privileged access](11-roles-and-permissions.md#privileged-access).

If the policy cannot be loaded initially, the controls stay disabled. Choose **Retry** in the error notice to load it again without reloading the page.

### Privacy

Appendix B of the standard [participation contract](03-participant-management.md#participation-contract)
covers membership, metering and billing. Use **Platform → Settings → Privacy**
to explain how the portal handles data for sign-in, security logs and any
external services you use. Keep both notices consistent. Editing the public
notice leaves the contract unchanged.

Tell readers who is responsible, how to get in touch, why you use their data
and who receives it. Anyone can read the notice. Leave out account details
and credentials.

If your installation runs in Switzerland, you can write “Diese Plattform
wird in der Schweiz betrieben.” Check external services separately. If you
share personal data abroad, name the destination countries and any applicable
safeguards or exceptions.

Enter up to 4,000 characters of plain text per language and choose **Save**.
Invitations use the reader's language and invoices use the invoice language.
If a translation is missing, openZEV tries English, German, French, then Italian.
If all fields are empty, readers see that the operator has yet to publish a notice.
Review each translation via **Privacy notice** in the login footer or account menu.

Under **Building map tiles**, enter an HTTPS template such as
`https://tiles.example.org/{z}/{x}/{y}.png` and the provider's credit.
The `{s}.` subdomain and `{r}` suffix are optional. Viewers can see the URL,
so omit secret keys. The provider sees the viewer's IP address and map area.
Choose a provider that accepts plain-text credit on the map alongside
OpenStreetMap. Custom links and logos are unsupported.

To restore the default, choose **Use OpenStreetMap** to clear both fields,
then **Save**. Open maps pick up changes on their next settings refresh.
Reload the participants page to refresh immediately.

Enable the [participants map](03-participant-management.md#map) under **Functions**.
When enabled, automatic lookup sends the building's street, postcode and city
to OpenStreetMap Nominatim regardless of tile provider. **Locate from address**
sends the same data even when the map is off. Enter coordinates manually to
avoid this request. Keep personal and confidential data out of
[public Nominatim queries](https://operations.osmfoundation.org/policies/nominatim/).

**Installation statistics** counts each billing relationship separately,
even when several share one party. Close and reopen the preview to refresh it.
Operators with backend shell access can print the same JSON with
`python manage.py preview_installation_statistics`.

### VAT

Configure VAT rates in **Platform → Settings → VAT**. See [VAT Settings](#vat-settings) for validity-window behavior and the workflow.

## Audit Logs

The audit log is the cross-cutting, append-only event stream of privileged,
billing-relevant, and destructive actions.

- **Platform → Overview → Audit log** (`/admin/audit`) — admins can view **all**
  events across the platform.
- **Setup → Settings → Audit log** (`/zev-settings/audit`) — admins, managers
  and viewers see the events of the currently selected community.
  Managers and viewers only see events for communities they can access;
  they cannot see global or other-community events.
  There is no community selector here (it follows the community chosen above
  the page title). The toolbar has search, category, actor, status, and date
  range. (The legacy route `/audit-logs`
  redirects here.)

**Platform → Overview → Audit log** adds a community (ZEV) selector and a
**Technical filters** disclosure below the toolbar for action type, target type
and target ID. Search matches summary, target and action type, ignoring case. Use up to
50 characters. All text filters apply with **Enter** or by leaving the field.
Switching communities in **Setup → Settings → Audit log** clears search;
the platform community filter preserves it. **Clear filters** discards unfinished
text. Events are read-only.
If the list is rate-limited, wait for the indicated time before retrying; see
[rate limits](16-api-keys.md#rate-limits).
Open an event by clicking its summary or focusing it and pressing
**Enter** or **Space**. Its details (time, status, category, action, actor,
target, request and event IDs, reason, the field changes and metadata) appear in
a panel beside the log. On a wide window the log stays visible next to the panel,
showing only the columns that identify a row, and clicking another row swaps the
details in place, so you can step through events. On a narrower window the panel
replaces the log until you close it with **×** or **Esc**.

The quickest way in is from the account itself: **View activity** on a row
under **Platform → Accounts → Users** opens the audit log already filtered to
what that account has done.

Filter by account and action type `auth.login` to find completed sign-ins.
Event metadata shows the method and any second factor.
Email verification, OAuth callbacks and link use log separate events.
Older sign-ins may only have one of those events.

For email-change delivery failures, filter action type `auth.email_change.failed`
and status **Failed**. The event metadata identifies `mail_failed`.

Signup and password reset confirmations give no delivery status. Monitor API
logs for `Could not queue account link`. Cache outages return `503` for signup
and the usual `202` for password reset. Alert on queue delays approaching five
minutes and repeated missing or expired requests from `accounts.tasks.deliver_account_link`.
Keep worker capacity available during backups and invoice runs. If no email
arrives, ask the person to try again 15 minutes after the last request.

### Download a filtered audit log

Set **From** and **To** for whole Swiss calendar days, including both dates.
Leave either end open if needed. Apply your filters and choose **Download JSON**.
The file contains all matching events, newest first. The community view exports
only the selected community. In the platform view, select a ZEV to do the same.

If more than **5,000 events** match, shorten the date range or add filters.
You won't receive a partial file. Download is disabled while filters are
pending or when nothing matches.

The file includes event, account and community IDs, timestamps, roles and codes.
It omits names, object IDs, free text, network details, changes and metadata.
Treat the identifiers as confidential. openZEV records each nonempty export
when it prepares the file.

The API provides `GET /api/v1/audit/events/` (list),
`GET /api/v1/audit/events/export/` (JSON download) and
`GET /api/v1/audit/events/{id}/` (detail). See the access spec
[2026-05-audit-log-and-operational-traceability.md](../specs/2026-05-audit-log-and-operational-traceability.md)
for the data model and redaction rules.

### How long IP addresses are kept

Each event records the IP address and browser (user agent) of the request that
caused it. Those two details are personal data and are not needed once an
incident can no longer be investigated, so a daily job blanks them after 365
days. The event itself — who did what, to which record, and when — is kept.
The same job blanks the recipient address of invoice email attempts after 730
days (the delivery status stays) and the payer's name and message on
[imported bank payments](09-invoice-management.md#importing-payments-from-the-bank)
after 730 days (date, amount and reference stay), and deletes used, revoked or expired sign-in,
verification and onboarding links 30 days after they stopped working.

An operator sets the windows with environment variables; `0` switches a step
off:

| Setting | Purpose |
|---|---|
| `PRIVACY_AUDIT_NETWORK_RETENTION_DAYS` | Days before an audit event's IP address and user agent are blanked. Default 365. |
| `PRIVACY_EMAIL_LOG_RETENTION_DAYS` | Days before an invoice email attempt's recipient and error text are blanked. Default 730. |
| `PRIVACY_BANK_PAYER_RETENTION_DAYS` | Days before the payer's name and message on an imported bank payment are blanked. Default 730. |
| `PRIVACY_TOKEN_GRACE_DAYS` | Days after a one-time link stopped working before it is deleted. Default 30. |
| `PRIVACY_NOTIFICATION_READ_RETENTION_DAYS` | Days after a notification was read before it is deleted. Default 30. |
| `PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS` | Days after a notification arrived before an unread one is deleted. Default 180. |

To see what the windows would remove before the daily job does it, or to run
it where no scheduler is running, use `manage.py openzev_privacy_sweep
--dry-run` and `manage.py openzev_privacy_sweep`. Blanking cannot be undone.
A failed invoice email whose recipient has been blanked cannot be retried;
send the invoice again instead.

## System Health

**Platform → Overview → System health** (`/admin/health`) shows a read-only
snapshot of platform infrastructure:

![System health](screenshots/10b-admin-health.png)

- **OAuth and access links** — whether the server key configuration is valid. Use the [offline check](18-backups.md#protecting-oauth-and-reusable-links) to verify stored credentials.
- **Database** — engine (PostgreSQL/SQLite) and size; `degraded` if the probe
  fails
- **Celery** — workers responding to a ping and messages waiting in the
  default queue. Zero queued means the queue is empty. A missing count means
  the depth could not be read. The status is `unknown` if the ping fails.
- **Two-factor auth** — whether `MFA_ENCRYPTION_KEYS` is set; `unknown` without a
  key, `degraded` if a key is malformed
- **Email** — the configured backend mode (SMTP, console, in-memory, custom)
- **Energy data** — whether participants' [own energy data](20-energy-data.md) is
  switched on, how many sources are configured (disconnected ones included),
  whether the encryption key is set, and sources that have not synced for a long
  time; `unknown` means either that the feature is switched off or that the check
  itself could not run, and the card says which.
  Forecast health covers only sources scheduled to refresh. With the default
  schedule, allow up to four hours between forecast.solar updates.

The snapshot is taken when the tab is opened (no auto-refresh). Probes are
best-effort — a failing probe never breaks the page.

### Critical job alerts

[Enable operator email](10-email-configuration.md#operator-alerts) for terminal
failures in backups, restores, billing, mail, exports, privacy cleanup and data
source updates and SDAT reception. [Job coverage](https://github.com/splattner/openzev/blob/main/docs/specs/2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
includes failed backup and export file cleanup and malformed price feeds.
Skips and refusals to overwrite billed prices stay quiet.

Each email gives the UTC time, job type, task ID for the worker logs and a
suggested check. It omits arguments, error text, customer details and files.
Before rerunning billing, check the [audit log](#audit-logs), saved drafts,
PDFs and delivery history. A recipient may already have received the invoice.

Workers sharing a cache publish at most one alert per job type every 15 minutes
(24 hours for tariff, energy source and SDAT pickup jobs). A failed publish holds the slot
for one minute. Delivery is attempted once per task ID and job type in 24 hours.
Cache eviction can reset these limits. Mail may arrive late. There is no replay.

**If no email arrives**, check the recipient, shared cache, broker and SMTP.
Search worker logs for `Could not queue job failure alert` or
`Could not deliver job failure alert`. A surviving worker parent can report a
lost child. If the whole worker stops, only later recovery of stalled jobs can
alert. Monitor these services independently.

## API Keys

Automated integrations (imports, monitoring scripts) authenticate with per-user
API keys.

- **Account → Tokens & keys** — a user manages their own keys (create with a
  name and expiry, and revoke). See [API Keys](16-api-keys.md).
- **Platform → Accounts → Tokens & keys** (`/admin/accounts/tokens`) — admins can
  filter credentials by user, type or status above the list and **revoke** any
  of them. An empty inventory has no counts or filters. If your filters
  exclude every credential, choose **Clear filters** to restore the list.
  Credential owners create their own credentials. The older API key routes
  redirect here.

> **Security:** API keys grant at most the access of the owning account. Treat them
> like passwords, and revoke unused or exposed keys promptly.

## VAT Settings

Admins configure VAT rates in **Platform → Settings → VAT**.

![VAT settings](screenshots/13-admin-vat-settings.png)

Choose **Add VAT rate** or the pencil on an existing row to open the VAT rate
dialog. Enter the rate, **Valid from**, and optional **Valid to**. Select either
date field to open its calendar. Leave **Valid to** empty for an open-ended rate.

The table marks today's rate **Valid today**. If rates are configured but none
applies today, a note appears above the table. Invoices use the rate valid on
the invoice period's end date.

### How VAT Works

1. A manager chooses the ZEV's **VAT treatment** in [ZEV Settings](02-zev-setup.md#vat-configuration)
   (*VAT-registered* also needs the **VAT Number**)
2. An admin configures the applicable VAT rate(s) in **Platform → Settings → VAT**
3. When invoices are generated, the system looks up the rate active on the invoice period's end date

Invoices for a ZEV that is *Not VAT-registered* have no separate VAT line. If no rate applies on
the last day of the billing period, openZEV uses **0%** in every mode.

## Invoice PDF Templates

Admins can manage the HTML/CSS template used for invoice PDF generation in **Platform → Templates → PDF** (`/admin/templates/pdf`).

![PDF templates](screenshots/14-admin-pdf-templates.png)

- Edit the template used for PDF rendering (tabs for invoice, participant contract, annual statement, and credit note templates)
- The **Available Fields** panel lists supported fields with preview examples. In source view, search by token or description and click a token to insert it at the caret. Shift-click keeps the caret in its original position. Loop tags insert a ready-to-fill block.
- **Preview** shows a real, sample-data PDF rendered through the same pipeline as issued documents; a source toggle reveals the raw template markup
- **Built-in default** means no platform override is saved; **Customized** means an override is saved. **Unsaved changes** describes edits in the current editor separately.
- **Reset to built-in default** appears for a saved override. Confirming removes it immediately and replaces current edits with the current shipped template. Canceling keeps the editor as it is.
- Template changes affect future PDF renders. Existing stored PDFs remain
  unchanged until **regenerated** — individual invoices can be regenerated, and
  administrators can regenerate PDFs for an entire billing period.

In a custom annual statement, add `{{ cross_year_warning }}` above the invoice
table to show which billing periods the totals exclude. The preview shows an
example. The field is empty when all bills fall within the year.

On narrow screens, PDF and email editors place the field reference below the
editor. PDF previews are shorter to keep the reference within easier reach.

Open the preview PDF at 100% zoom to check the A4 layout.
The preview omits the QR slip. To warn users when a draft has incomplete
payment details, include `{% if draft_payment_warning %}{{ tr.draft_payment_warning }}{% endif %}`
in custom invoice templates.

The default invoice PDF includes the recipient's optional second address line.
For custom templates, insert this after the first address line, or reset the
template to the default:

```html
{% if participant.address_line2 %}{{ participant.address_line2 }}<br>{% endif %}
```

Use the signed `producer_credit_chf` for local sales and feed-in excluded
from the stored VAT base. Use `pass_through_chf` for expenses. Show the
supplies subtotal if either amount is nonzero.
Reset the template to the default or use the following rows.

```html
<tr>
  {% if producer_credit_chf or pass_through_chf %}
  <td>{{ tr.supplies_subtotal }}</td><td>CHF {{ invoice.vat_base_chf|floatformat:2 }}</td>
  {% else %}
  <td>{{ tr.subtotal }}</td><td>CHF {{ invoice.subtotal_chf|floatformat:2 }}</td>
  {% endif %}
</tr>
{% if invoice.vat_rate > 0 %}
<tr><td>{{ tr.vat }} ({{ vat_rate_percent|floatformat:1 }}%)</td><td>CHF {{ invoice.vat_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if pass_through_chf %}
<tr><td>{{ tr.pass_through }}</td><td>CHF {{ pass_through_chf|floatformat:2 }}</td></tr>
{% endif %}
{% if producer_credit_chf %}
<tr><td>{{ tr.producer_credit }}</td><td>CHF {{ producer_credit_chf|floatformat:2 }}</td></tr>
{% endif %}
```

## Email Templates

Admins manage system-wide default email templates in **Platform → Templates → Email** (`/admin/templates/email`).

> **Note:** Managers can also customize email templates for their own ZEV in **ZEV Settings → Documents & emails**. See [ZEV Setup](02-zev-setup.md#email-templates) for per-ZEV customization, and [Email Configuration](10-email-configuration.md) for SMTP setup and delivery tracking.

### Overview

openZEV uses eight email templates.

| Template | Purpose |
| --- | --- |
| **Invoice Email** | Sent to participants when invoices are delivered |
| **Onboarding Email** | Sent when a manager chooses **Send onboarding link** on a participant, with a reusable onboarding link |
| **Verification Email** | Sent for email address verification |
| **Sign-in Link Email** | Sent when a participant asks for a sign-in link from the QR code on their invoice (see [Participant Access from the Invoice](02-zev-setup.md#participant-access-from-the-invoice)) |
| **Team invitation** | Invites a new member to set up their account. Use `{team_name}`, `{link_url}` and `{valid_days}`. |
| **ZEV Access Invitation Email** | Sent when someone is given access to a community (as manager or viewer) and has no account yet; its link, valid for 7 days, activates the account and asks for a password |
| **ZEV Access Notice Email** | Sent when an existing account is given access to a community |
| **Document Delivered Email** | Sent when a manager ticks **Also notify participants by email** while delivering a document (see [Delivered documents](09-invoice-management.md#delivered-documents)); a link to **My documents**, without the file |

Invoice emails, sign-in links, access emails and document notifications use the community’s
invoice language by default. Team invitations use the sender’s app language. Participant
invitations and registration verification emails use French or Italian when the sender uses
openZEV in that language and English otherwise.

If you change only the subject of a built-in template, the English body also becomes
the default for every language. A custom template replaces all translations of that message.

Password resets, email changes and security notices use the requester’s app language
(French or Italian, otherwise English). These notices have fixed text.

The **Sign-in Link Email** is the one template whose recipient never sees a copy
of anything else you send — it exists only to carry `{link_url}`. If your edit
uses a placeholder that does not exist, openZEV sends the shipped default
instead, so the link always works even when the wording is not yours.

Administrators can edit the default subject and body for each template. Managers can override the invoice-email subject and body independently for their community.

### Accessing Email Templates

1. Navigate to **Platform → Templates → Email**
2. The email row has eight tabs — one per template type

![Admin Email Templates](screenshots/14b-admin-email-templates.png)

### Editing a Template

1. Select the tab for the template you want to edit (e.g. **Invoice Email**)
2. Edit the **Subject** or **Body**. Placeholders count towards the 500-character subject limit.
3. Click **Save**

The body editor uses a monospace font to make placeholder variables easier to read and edit.

### Template Variables

Each template supports placeholder variables. Use `{variable_name}` syntax in the subject or body — they are replaced with actual values when the email is sent.

The **Available Fields** panel lists the supported variables for the selected template, with translated descriptions, sample values, and a usage count. The panel is keyboard-focusable and scrollable. Use the search box to filter by token or description. Click a token to insert it at the editor caret; Shift-click keeps the caret in its original position.

#### Invoice Email Variables

See [Email Configuration → Email Templates](10-email-configuration.md#email-templates) for the invoice email placeholders.

#### Onboarding Email Variables

| Variable | Description |
| --- | --- |
| `{participant_name}` | Full name of the participant |
| `{inviter_name}` | Name of the person who added the participant |
| `{zev_name}` | Name of the ZEV |
| `{link_url}` | Reusable onboarding link |
| `{expiry_date}` | Formatted onboarding-link expiry date |

#### Document Delivered Email Variables

| Variable | Description |
| --- | --- |
| `{participant_name}` | Full name of the participant |
| `{zev_name}` | Name of the ZEV |
| `{title}` | Title of the delivered document |
| `{inbox_url}` | Link to the participant's **My documents** page |

#### Verification Email Variables

| Variable | Description |
| --- | --- |
| `{verify_url}` | Email verification link URL |

#### Sign-in Link Email Variables

| Variable | Description |
| --- | --- |
| `{participant_name}` | Full name of the participant |
| `{zev_name}` | Name of the ZEV |
| `{link_url}` | One-time sign-in link |
| `{valid_minutes}` | Sign-in-link lifetime in minutes |

If saving fails, the editor keeps your changes and shows the server’s validation
message when available, so you can correct the template and retry.

### Customization Indicator

Each editor shows **Built-in default** when no platform override is saved or **Customized** when one is saved. **Unsaved changes** marks local edits; typing alone does not change the saved source.

### Resetting to Default

If a template has a saved override, **Reset to built-in default** appears alongside Save. A confirmation names the selected template. Confirming removes that platform override immediately, discards current edits, and loads the current built-in text. It does not clear a ZEV's own invoice-email overrides or change messages already sent.

Templates that have not been customized do not show the reset button.

## Invoice Management

Admins can view and manage all invoices across all ZEVs in **Platform → Overview → Invoices** (`/admin/invoices`).

![Admin invoice management](screenshots/17-admin-invoices.png)

### Overview

The admin invoice page provides a searchable, sortable table of **every invoice in the system**, regardless of which ZEV it belongs to.

| Column | Description |
|---|---|
| **Number** | Linked invoice number (e.g. `INV-00001`); details return to the platform invoice tab |
| **ZEV** | The ZEV the invoice belongs to |
| **Participant** | Participant name |
| **Period** | Billing period date range |
| **Total (CHF)** | Invoice total; the header names the currency, so the cells show the amount only |
| **Status** | Badge showing `Draft`, `Approved`, `Sent`, `Paid`, or `Cancelled` |
| **Actions** | Trash icon where the invoice can be deleted |

### Searching and Filtering

- Use the **search** field above the table to find invoices by number, ZEV, participant or period.
- Use the **status** dropdown beside it to show only invoices in one status.
- Click on a column header to **sort** by that column.

### Deleting Invoices

Admins can delete an invoice directly from this page unless payments were
recorded for it or credit notes issued for it; those rows show no Delete
button (correct such an invoice by credit note instead):

1. Select the trash icon in the **Actions** column.
2. Check the invoice number, community and participant before confirming deletion.

> **Warning:** Deleting an invoice is permanent and cannot be undone. The invoice and its associated PDF are removed.

## Feature Flags

Feature flags are runtime switches that allow you to enable or disable specific functionality without changing code.

Feature flags can be controlled by:

1. Code defaults (defined in backend code)
2. Environment variable overrides
3. Platform toggles (Settings → Functions)

The backend and frontend both read the same feature flag state.

### Current Feature Flags

| Flag name | Default | Purpose |
| --- | --- | --- |
| `zev_self_registration_enabled` | `true` | Allows self-registration (setting up one's own ZEV) from the login page |
| `feasibility_calculator_enabled` | `false` | Shows the [feasibility calculator](13-feasibility-calculator.md) to admins, managers and viewers |
| `participant_geocoding_enabled` | `false` | Looks up building outlines on OpenStreetMap for the [participants map](03-participant-management.md#map); sends building addresses to the public Nominatim service |
| `supplementary_energy_data_enabled` | `true` once `INTEGRATION_ENCRYPTION_KEYS` is set, otherwise `false` | Lets participants with a PV system behind their meter connect their [own energy data](20-energy-data.md) (Solar Manager, push or file) for statistics, never for billing; Solar Manager sources call the vendor's cloud and need `INTEGRATION_ENCRYPTION_KEYS`. Switching it off here stays off, whatever the key |
| `live_energy_data_enabled` | `false` | Enables live energy, production forecasts and community-managed sources. Requires `supplementary_energy_data_enabled`. These data do not affect billing. |
| `analytics_tokens_enabled` | `false` | Read-only [analytics tokens](21-analytics-and-grafana.md) give external tools access to meter data. Admins, managers and viewers can share an entire community’s data. Participants can share their own. |
| `price_feed_enabled` | `false` | Lets members of every enabled community issue read-only [price feed tokens](23-price-feed.md) for one community. Switching it off blocks creation and use. Existing tokens remain visible and revocable. |
| `mcp_server_enabled` | `false` | Lets AI assistants read openZEV data through the [MCP endpoint](19-ai-assistants.md) using a user's API key; answers are sent to the assistant's LLM provider |

### How State Is Resolved

For each flag, openZEV resolves the final state in this order:

1. Environment variable `FEATURE_<FLAG_NAME_IN_UPPERCASE>`
2. Value stored in database (set via Platform → Settings → Functions)
3. Code default (for `supplementary_energy_data_enabled`: on when `INTEGRATION_ENCRYPTION_KEYS` is set, until you change it in Functions)
4. `false` fallback

For `zev_self_registration_enabled`, the environment variable key is:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=true
```

### Managing flags via the UI

Manage flags in **Platform → Settings → Functions**.

Each flag has:

- Name
- Description
- Toggle switch (On/Off)

When you toggle a flag, openZEV applies the new value immediately.

### Environment Variable Override

Use environment variables when you want an ops-level override that should win over UI settings. A flag set this way shows the variable's name in **Functions** and its switch is disabled, because changing it there would have no effect.

Example:

```dotenv
FEATURE_ZEV_SELF_REGISTRATION_ENABLED=false
```

Apply changes to `.env` to both the application and the Celery worker. A
restart keeps the old values. Run the following in the release directory to
recreate the affected containers.

```bash
docker compose up -d
```

### Example: Disable ZEV Self Registration

If `zev_self_registration_enabled` is disabled:

- The login page hides the "New here?" panel
- The registration button/modal is not shown
- `POST /api/v1/auth/register/` is blocked by the backend (HTTP 403)

This ensures the feature is disabled in both UI and API layers.

### API Access

#### Read feature flags

- `GET /api/v1/auth/feature-flags/`
- Admin only (returns the full flag list; used by the Platform system settings)

#### Read self-registration status (public)

- `GET /api/v1/auth/registration-enabled/`
- Public, returns only `{"enabled": bool}` (used by the login page; does not
  enumerate the flag table)

#### Update a feature flag

- `PATCH /api/v1/auth/feature-flags/<id>/`
- Admin only

Payload example:

```json
{
  "enabled": false
}
```

### Developer Usage

Feature flags are registered in backend code and synchronized to the database.

Add a new flag in `backend/accounts/models.py`:

```python
FeatureFlag.register(
    "my_new_feature",
    default=False,
    description="Explain what this feature controls.",
)
```

Check a flag in backend code:

```python
if FeatureFlag.is_enabled("my_new_feature"):
    # feature-on path
    ...
```

Frontend admin pages read the full list via `GET /api/v1/auth/feature-flags/`
(admin only). Public, unauthenticated code (e.g. the login page) must use the
minimal `GET /api/v1/auth/registration-enabled/` endpoint instead.
