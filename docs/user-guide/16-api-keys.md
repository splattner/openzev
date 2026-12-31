# API Keys

Use an API key to call openZEV from a script without storing your password or
refreshing a session token. Each key has its own name in the audit log and can
be revoked independently.

![Account API keys tab](screenshots/16c-account-api-keys.png)

!!! note "Tokens & keys"
    **Account → Tokens & keys** lists API keys, [price feed tokens](23-price-feed.md),
    [analytics tokens](21-analytics-and-grafana.md#analytics-tokens)
    and [energy data tokens](20-energy-data.md#send-the-data-yourself-push-or-file).
    Check their permissions, last use and expiry, or revoke a credential here.
    Select a type to filter the list. **All** or **Clear filter** restores it.

## Creating a key

1. Open **Account → Tokens & keys**.
2. Choose **New API key**.
3. Name the script or task, for example `nightly consumption export`.
4. Pick an expiry. The default is one year.
5. Tick **Read-only key** if the script only reads (see below).
6. Choose **Create key**.
7. Confirm your identity with an existing passkey or your password and any requested
   second factor.

The key is shown **once**:

```text
ozv_3f9a1c04b7e2_kR8vN2pQ...
```

Copy it now. openZEV stores only a hash, so there is no way to show it again —
if you lose it, revoke the key and create a new one.

## Using a key

Send it in the `Authorization` header with the `Api-Key` scheme:

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
     https://your-openzev.example.com/api/v1/zev/zevs/
```

A full working example — the ZEVs you can see, and the invoices for one of them:

```bash
#!/usr/bin/env bash
set -euo pipefail

OPENZEV_URL="https://your-openzev.example.com"
OPENZEV_KEY="ozv_3f9a1c04b7e2_kR8vN2pQ..."

api() {
  curl -sS -H "Authorization: Api-Key ${OPENZEV_KEY}" "${OPENZEV_URL}/api/v1/$1"
}

# Which ZEVs can this key see?
api "zev/zevs/" | jq -r '.results[] | "\(.id)  \(.name)"'

# Invoices, narrowed to one ZEV
ZEV_ID=$(api "zev/zevs/" | jq -r '.results[0].id')
api "invoices/invoices/" \
  | jq -r --arg zev "$ZEV_ID" \
      '.results[] | select(.zev == $zev) | "\(.invoice_number)  \(.status)  CHF \(.total_chf)"'
```

Note the filtering happens in `jq`, not in the query string. The list endpoints
return everything your account can see and **ignore unknown query parameters**
rather than rejecting them — so `?zev_id=...` looks like it works and silently
returns unfiltered results. Filter client-side, or narrow by paging.

Responses are paginated at 50 items (`count`, `next`, `previous`, `results`);
follow `next` if you expect more.

An API key is also what an AI assistant uses to read your openZEV data — see
[Connecting an AI Assistant](19-ai-assistants.md) if you want to ask Claude,
Cursor or n8n questions about a ZEV instead of calling the API by hand.

For charts, [Analytics and Grafana](21-analytics-and-grafana.md) describes the read-only
analytics endpoint and the narrower analytics tokens, which suit a dashboard better than a
key that carries your whole account.

## Finding endpoints

The OpenAPI schema at `/api/schema/` on your installation lists the endpoints with
their request and response fields. It is generated from the code and leaves out some
filters and response bodies. Reading it needs no key. Download it as JSON (without
`?format=json` you get YAML):

```bash
curl -fsS -o openzev-schema.json \
     "https://your-openzev.example.com/api/schema/?format=json"

# List all endpoints
jq -r '.paths | to_entries[] | .key as $path | .value | keys[]
       | ascii_upcase + " " + $path' openzev-schema.json
```

To browse the fields and try calls, import the file into an API client on your computer
that reads OpenAPI 3.0. Set the client's base URL to your installation, such as
`https://your-openzev.example.com`: the file does not name a server, and its paths already
include `/api/v1/`. Do not paste a key into a website that displays schemas, or into
Swagger UI if your operator has turned it on: third-party scripts there could use it.

## What a key can and cannot do

A key **acts with your permissions**. A participant's key sees only that
participant's data; a manager's key sees the ZEVs they have access to. Creating a key never
grants access you did not already have.

### Read-only keys

The REST API rejects `POST`, `PUT`, `PATCH` and `DELETE` with a read-only
key (`403 This API key is read-only.`). The [MCP endpoint](19-ai-assistants.md)
accepts `POST` with a read-only key because all its tools only read data.

A read-only key can expose participant names, addresses, email addresses
and consumption profiles within your account’s scope. Protect it as carefully
as an export of that data.

### Endpoints closed to keys

Some endpoints refuse key authentication regardless of your role, returning
`403` with `This endpoint cannot be used with an API key. Sign in instead.`:

| Endpoint | Why |
| --- | --- |
| `auth/token/refresh/` | A key must not be upgradeable into a browser session |
| `auth/me/change-password/`, `auth/me/set-initial-password/`, `auth/me/reset-password/` | Otherwise a leaked key locks the real owner out |
| `auth/me/` (PATCH), `auth/me/email-change/` | Moving the account email moves password recovery with it |
| `auth/me/sessions/revoke/`, `auth/users/<id>/revoke-sessions/` | A key must not be able to sign its owner out |
| `auth/users/` writes, `auth/users/<id>/impersonate/` | An admin's key must not be able to become somebody else |
| `auth/me/api-keys/` | A key that can issue keys makes revoking a leaked one pointless |
| `auth/me/reauth/` | Confirmation requires a signed-in person with an existing credential |

An administrator's write key can use `zev/zevs/create-with-owner/` with an existing
owner account. Creating a **new owner login** returns `403 reauth_unavailable`
to a key. Sign in as an administrator and complete the wizard in the browser.

The rule behind the list: a key may not touch credentials or sessions. That is
what keeps a leaked key a revocable credential rather than a permanent account
takeover.

Reading is still open where it is useful — `GET auth/me/` works for any key.
`GET auth/users/` is the instance-wide user list and is restricted to admin
keys; a non-admin key is refused there.

## Rate limits

Key-authenticated requests are limited to **600 requests per hour per key**
(configurable by your administrator via `API_KEY_THROTTLE_RATE`). Exceeding it
returns HTTP 429 with `"code": "throttled"` and a readable `detail` message.

This general limit is per key. The audit list and JSON export share a separate limit of
60 requests per minute per account by default, shared across all that account's
keys and browser sessions (`AUDIT_LIST_THROTTLE_RATE`).
Browser sessions are exempt from the general per-key limit; the login, registration,
refresh, verification and OAuth login/exchange endpoints carry their own
per-IP limits (see `AUTH_*_THROTTLE_RATE` settings).

When the server can estimate the wait, the `Retry-After` header and
`params.wait_seconds` give the same number of seconds. Wait that long
before retrying. If both are absent, use your script's usual retry delay.

## Expiry

Every key shows its expiry in the list, and is flagged **Expires soon** for the
last 14 days. A key past its expiry is refused with `401` exactly as a revoked
one is.

There is no automatic renewal: create a new key, switch the script over, then
revoke the old one. Doing it in that order means no gap.

## Revoking a key

Choose **Revoke** next to the key. It takes effect on the **next request** —
nothing is cached, so there is no window in which a revoked key still works.

Revoke a key when:

- the script using it is retired
- it may have been exposed — committed to a repository, pasted into a ticket, or
  sent over chat
- somebody with access to it leaves

Revocation cannot be undone. Any script still using the key starts failing with
`401` immediately, so make sure you know what uses it first — the **last used**
column is the quickest way to tell whether anything still does.

### An administrator can revoke your key

Under **Platform → Accounts → Tokens & keys** (`/admin/accounts/tokens`),
admins can inspect the owner, prefix, scope, last use and expiry of each key
and revoke it. The audit log records the key and the admin who revoked it.
Only you can create a key for your account under **Account → Tokens & keys**.
A key can outlast a sign-in session, and requests made with it are attributed
to your account.

### Changing your password does not revoke your keys

Changing your password signs out your other browser sessions, but keys are
separate credentials. That is deliberate: a routine password rotation should not
silently break every automation you have. It also means that if you are changing
your password **because you think your account was compromised**, you should
revoke your keys as well — changing the password alone does not lock an attacker
out of them.

## Audit trail

Audit entries identify the source as **API key** and include the key’s name.
Revocation preserves the record so you can still trace past actions.

## Troubleshooting

| Symptom | Cause |
| --- | --- |
| `401 Invalid or expired API key.` | Wrong, revoked, expired, or truncated key; or the owning account was deactivated. The message is deliberately identical in each case. |
| `403 This API key is read-only.` | The key was created read-only and the request is not a `GET`/`HEAD`/`OPTIONS`. Create a new key without the flag. |
| `403 This endpoint cannot be used with an API key.` | See [Endpoints closed to keys](#endpoints-closed-to-keys). |
| `429 Request was throttled.` | Over the hourly limit. Wait for `Retry-After`, or slow the script down. |
| `401` on a key that worked yesterday | Check expiry first. After a change in permissions or an MFA rollout, sign in with two factors, replace any key marked for replacement and update your script. |

## Security notes

- **Treat a key like a password.** Put it in an environment variable or a secret
  store, never in a committed file. The `ozv_` prefix exists so that secret
  scanners can recognise a leaked key.
- **One key per use.** Separate keys mean you can revoke the compromised one
  without breaking anything else, and the audit log tells you which script did
  what.
- **Prefer read-only** whenever the script only reads.
- **Set an expiry** so unused credentials stop working automatically.
