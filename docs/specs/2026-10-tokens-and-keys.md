# Feature Spec: Tokens & keys — one place to see and manage credentials

- Spec ID: SPEC-2026-tokens-and-keys
- Status: Completed
- Scope: Major
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-10-17
- Target Release: 1.26.0
- Related Issues: follow-up to [#1058](https://github.com/splattner/openzev/issues/1058) (analytics tokens had no UI)
- Related specs: [analytics dataset API](2026-10-analytics-dataset-api.md), [supplementary energy data](2026-10-supplementary-energy-data.md), [admin governance](2026-03-admin-governance-and-settings.md), [community and access](2026-03-community-and-access.md)
- Related ADRs: [ADR 0039](../adr/0039-analytics-through-a-scoped-dataset-api.md), [ADR 0031](../adr/0031-integration-credentials-encrypted-under-a-dedicated-key.md)
- Impacted Areas: backend | frontend | docs

---

## 1. Problem and outcome

The original inventory covered three kinds of bearer credential. Each had its own model, prefix and screen (or none).

| | API key | Energy data (push) token | Analytics token |
|---|---|---|---|
| Prefix | `ozv_` | `ozs_` | `oza_` |
| Acts as | the user, with their permissions | one source (anonymous), delivers readings | the creator, narrowed to one ZEV or participant |
| Access | read, or read and write (`read_only` narrows) | write only: readings into one metering point | read only: the analytics series |
| Lifecycle | standalone | bound 1:1 to a `SupplementarySource`; issued with it, rotated, dropped by disconnect | standalone |
| Expiry, last used | yes, yes | no, no | yes, yes |
| UI before this spec | Account → API keys; admin list | inside the source card | none (API only) |

A user cannot answer "which credentials of mine exist, what can each do, which did I forget?" without visiting
three places, and analytics tokens have no screen at all.

Outcome: one **Tokens & keys** tab on the account page lists all kinds with the same columns, status and
revoke action, and creates API keys, analytics tokens and [price feed tokens](2026-12-price-feed.md) (`ozp_`). Energy data tokens are listed there, but are
created with their source, because a token cannot exist without a metering point and a provider. The admin
console gets the same overview across users. Each credential keeps its own model.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Aggregator | `GET /api/v1/auth/me/credentials/` (own) and `GET /api/v1/auth/credentials/` (admin: all users), normalized rows (§5) |
| Energy token metadata | `push_token_created_at`, `push_token_last_used_at` on `SupplementarySource`; new action `revoke-push-token` (§4, §6) |
| Analytics token privacy | an analytics token is visible to its creator only (and, for oversight, to admins); managers no longer see participants' tokens (§3) |
| Account UI | tab `api-keys` becomes `tokens` ("Tokens & keys"), unified list, filter chips, create forms for API keys, analytics and price feed tokens, shared one-time secret panel (§7) |
| Admin UI | the "API keys" tab of the Accounts hub becomes "Tokens & keys", all four kinds, user/type/status filters (§7.4) |
| Docs | user guide (16, 20, 21), baseline and feature specs (§10) |

### Out of scope

- Merging the four models or prefixes, or one creation wizard (an energy token needs its source).
- Expiry for energy push tokens (`null` is shown as "no expiry"). Devices already pushing must not start failing.
- Managers or admins creating tokens for others in the UI (the analytics API still allows a manager to create a
  participant-scoped token; the UI offers own tokens only).
- Listing other people's tokens to managers. A manager still sees *sources* of their ZEVs in the energy data UI.
- Changing how any token authenticates.

## 3. Actors, permissions, and visibility

| Actor | Own list (`/auth/me/credentials/`) | Admin list (`/auth/credentials/`) |
|---|---|---|
| any signed-in account (session) | the account's API keys, the analytics and price feed tokens it created, the push tokens of sources whose participant is linked to the account, and, for a manager, the push tokens of ZEV-held sources in the ZEVs they manage (SPEC-2026-live-energy-data §3) | `403` |
| `admin` | same as above | every API key, analytics token, price feed token and push token, with owner |
| API key, analytics token, price feed token, push token | `401`: only a session authenticates (`CookieJWTAuthentication` is the one authentication class), so a credential cannot enumerate credentials | same |

Privileged accounts need a verified session to administer credentials.
During the [MFA rollout](2026-09-two-factor-authentication.md#73b-privileged-access)
replace API keys of privileged owners and analytics tokens with access beyond
the creator's own live participation. An MFA reset or removal of the final
factor revokes MFA-issued keys and analytics tokens. Price-only and supplementary
push credentials retain their existing scope.

**Analytics tokens are private to their creator.** `AnalyticsTokenViewSet.get_queryset` returns the caller's own
non-revoked tokens, or all non-revoked tokens for an admin. The earlier rule that a ZEV manager sees and
revokes tokens of their ZEV is removed: a participant's token is their own business, and a manager has no need
for it (a manager can already read everything in the ZEV, and an account losing its access takes its tokens
with it, SPEC-2026-analytics-dataset-api §8). Admin oversight is kept, as for API keys.

Issuing an API key requires fresh confirmation (§5). Analytics tokens follow
`analytics.scope.can_create_token`, price feed tokens follow [their scope rules](2026-12-price-feed.md#2-access-and-credential-lifecycle)
and push tokens are created with a source. An
impersonation session is refused all four (`403`): each one outlives the impersonation
(`SPEC-2026-10-account-creation-and-sign-in` §5.10). Revocation remains available for all four kinds.

## 4. Data model

### 4.1 `metering.SupplementarySource` (migration `metering/00xx`)

| Field | Type | Default | Meaning |
|---|---|---|---|
| `push_token_created_at` | DateTime, null | `None` | when the current push token was issued; set by `issue_push_token()`, cleared with the token. Existing tokens stay `null` (shown as "—") |
| `push_token_last_used_at` | DateTime, null | `None` | last accepted authentication of the token, rewritten at most every `API_KEY_LAST_USED_RESOLUTION` by `accounts.api_keys.touch_last_used` |

`SupplementarySourceSerializer` gains both as read-only fields. New method `revoke_push_token()` (not saving)
clears `push_token_prefix`, `push_token_hash` and both timestamps; `clear_credential()` and `issue_push_token()`
keep them consistent.

The [privileged MFA policy](2026-09-two-factor-authentication.md#73b-privileged-access)
adds `issued_with_mfa` to `ApiKey` and `AnalyticsToken` with application and database defaults of false.

### 4.2 Aggregated row (not stored)

```jsonc
{
  "kind": "api_key" | "analytics" | "price_feed" | "energy_push",
  "id": "<uuid>",
  "name": "…",                       // api_key/analytics/price_feed: name; energy_push: source label or "Energy data <meter id>"
  "prefix": "ozv_3f9a1c04b7e2",      // namespace + prefix, never the secret
  "access": "read_write" | "read_only" | "read" | "write_readings",
  "held_by": "account" | "zev",      // zev: push token of a ZEV-held energy data source (no participant)
  "scope": {                         // all keys always present, null when not applicable
    "zev": "<uuid>" | null, "zev_name": "…" | null,
    "participant": "<uuid>" | null, "participant_name": "…" | null,
    "metering_point": "<uuid>" | null, "meter_id": "…" | null
  },
  "created_at": "<iso>" | null,
  "expires_at": "<iso>" | null,
  "last_used_at": "<iso>" | null,
  "status": "active" | "expired",
  "actions": ["revoke"] | ["rotate", "revoke"],
  "requires_mfa_rotation": true | false, // API keys and analytics only
  "manage_url": "/…" | null          // frontend path where the owner manages the thing behind the credential
}
```

`access`: API key `read_only` → `read_only`, else `read_write` (it acts with the owner's permissions);
analytics and price feed → `read`; energy push → `write_readings`. `status`: `expired` when `expires_at` has passed; revoked
credentials are not listed.

The admin list adds `owner: {id, username, email}` to each row; it is `null` for a ZEV-held push token, which
belongs to the ZEV rather than to one account, and a `user` filter leaves such rows out.

## 5. API

Issuing an API key at `POST /api/v1/auth/me/api-keys/` requires
[fresh credential confirmation](2026-12-sensitive-action-reauthentication.md).
The owner receives an email after creation. Revocation remains available
without this extra step.

### 5.1 `GET /api/v1/auth/me/credentials/`

`accounts.views_credentials.MyCredentialsView`, `CookieJWTAuthentication` only, `IsAuthenticated`, route name
`credential-list` (absent from `ACCOUNTS_API_KEY_ALLOWLIST`, so an API key is refused). Response (not paginated):

```json
{
  "credentials": [<row>, …],
  "can_create": {"api_key": true, "analytics": false, "price_feed": false}
}
```

During impersonation all `can_create` flags are false and each credential offers only `revoke`.

`credentials` is sorted by `created_at` descending, rows without one last, then `kind`, `id`. Sources:

- API keys: `ApiKey` of the account, not revoked.
- Price feed tokens use `PriceFeedToken` with `created_by` = account. Include unrevoked tokens even when disabled. Only the ZEV appears in the scope.
- Analytics tokens: `AnalyticsToken` with `created_by` = account, not revoked, only while the flag is on.
- Energy push tokens: `SupplementarySource` with a `push_token_prefix` and either `participant__user` = account,
  or `held_by = zev` in a ZEV the account manages (`zev.access.managed_zev_ids`; an admin without a grant sees
  those only in the admin list), only while the energy data feature is on
  (`metering.supplementary.permissions.feature_enabled()`). `manage_url` is `/me/metering-points?source=<id>` for a
  participant's source and `/zev-settings/energy?source=<id>` for a ZEV-held one. A ZEV-held row's `name` falls back to the
  meter id, or the ZEV name for the grid connection point. The managers rotate and revoke it through the
  source's own actions, on which they hold owner rights.

`can_create.analytics` and `can_create.price_feed` each require their respective flag. Admins qualify automatically when enabled. Other users need a live participant link or a viewable ZEV, which must be enabled for the price feed. Analytics keeps its existing membership check. Both forms exclude disabled communities from the available choices.
`can_create.api_key` is true for an ordinary session. All are false during impersonation.

### 5.2 `GET /api/v1/auth/credentials/` (admin)

`AdminCredentialsView`, admin only (`403` otherwise). Query parameters: `user` (id), `kind`, `status`
(`active`|`revoked`|`expired`; default all, revoked included, as the existing admin key list). Not paginated: an
instance has tens of credentials, not thousands. Response `{"credentials": [<row>, …]}`; rows add `owner` and `revoked_at`, and
`status` may be `revoked`. Replaces the admin page's use of `GET /auth/api-keys/` (which stays for compatibility).

### 5.3 Actions reuse existing endpoints

| Kind | Revoke | Rotate |
|---|---|---|
| `api_key` | `DELETE /auth/me/api-keys/{id}/` (admin: `DELETE /auth/api-keys/{id}/`) | – |
| `price_feed` | `DELETE /price-feed/tokens/{id}/` (admin allowed) | – |
| `analytics` | `DELETE /analytics/tokens/{id}/` (admin allowed, §3) | – |
| `energy_push` | **new** `POST /metering/supplementary/sources/{id}/revoke-push-token/` | `POST …/rotate-push-token/` (exists) |

`revoke-push-token`: holder or admin (the rule of `rotate_push_token`, `viewer_allowed_actions`), push sources
only (`400` otherwise), a ZEV that is disabled refuses it (`_refuse_if_zev_disabled`), audited
`supplementary_source.revoke_push_token` with the prefix. It drops the token and leaves the source and its readings
in place; the source stops receiving until a new token is issued with rotate, which also re-enables it (existing
behaviour).

`SupplementaryPushAuthentication` touches `push_token_last_used_at` after a successful token check.

## 6. Backend structure

- `accounts/credentials.py`: `list_credentials(user=None)`, building rows from four querysets; imports
  `analytics`, `tariffs` and `metering` lazily to keep `accounts` free of app-load cycles.
- `accounts/views_credentials.py`: `MyCredentialsView`, `AdminCredentialsView`; routes in `accounts/urls.py`
  (`me/credentials/`, `credentials/`).
- `analytics/views.py`: queryset change (§3).
- `metering/supplementary/`: model fields, `revoke_push_token()`, action, authentication touch, serializer fields.
- OpenAPI: `extend_schema` on both views.

## 7. Frontend

### 7.1 Account tab

In `features/account/accountTabs.ts`, `resolveAccountTab` maps
the old `?tab=api-keys` to `tokens`, so existing links keep working. `AccountProfilePage` shows the tab
"Tokens & keys" (`account.tabs.tokens`) with `TokensSection`.

### 7.2 `features/account/TokensSection.tsx` (replaces `ApiKeysSection.tsx`)

- Query `queryKeys.auth.credentials()` → `fetchMyCredentials()`.
- The selected tab names the panel. It starts with the description, one-time secret panel, "New" buttons, `FilterTabs` (`All`, `API key`, `Analytics token`,
  `Price feed token`, `Energy data token`), then the list. Filter recovery follows SPEC-2026-08 §15.3.
- Load states follow the [component catalogue §10.2](2026-10-ui-patterns-and-component-catalog.md#102-feedback-and-wording).
  The list shows a `tableRows` skeleton on first load, `account.tokens.loadError` if that load fails,
  and a refresh warning above cached results if a refresh fails. An empty selection shows
  `account.tokens.noFilteredResults`. With `All` selected and no credentials, an `EmptyState` titled
  `account.tokens.emptyTitle` appears below the "New" buttons.
- A row shows: name; type badge; scope line (ZEV, participant and/or meter as present); access badge (`Read-only`,
  `Read and write`, `Read`, `Delivers readings`); `prefix…`; created; last used (or "never used"); expiry (or "no
  expiry"). Both lists flag `requires_mfa_rotation` with a warning. It is true for active unverified
  credentials of active owners with privileged reach (account authority for API keys, live token scope
  for analytics), including before enforcement. Own-participation analytics stay exempt. Show an "expired" / "expires soon" badge as `apiKeyStatus` does today (reused for any row with `expires_at`).
- Row actions by `actions`: **Revoke** (confirmation dialog, danger) calling the endpoint of §5.3; **Rotate** for
  energy tokens. Rotation and revocation cannot overlap. While a rotation is pending or a new secret
  is visible, creation and source navigation are hidden. Revoking the displayed credential clears its secret.
  The rotation response supplies `provides_history` and `provides_live` for the shared
  `PushTokenPanel`. Retrying the live feature check keeps the token visible and does not rotate it again.
  **Manage source** follows `manage_url` only when it exactly matches this source's local path, with
  `?source=<id>` on `/me/metering-points` for a personally held meter in the eligibility response,
  or `/zev-settings/energy` for a ZEV-held source the manager or admin can access.
  A source in another selectable community gets **Open in** followed by the community name, switching with
  `setSelectedZevId` before navigation. The switch is temporary during impersonation.
  Former access and a required password change outside impersonation hide the action.
- **New price feed token** uses the shared `CreateScopedTokenForm` when `can_create.price_feed` is true. `priceFeedOptions` offers one choice per eligible ZEV. The panel shows the secret once, with current and 15-minute forecast URLs. Impersonation keeps the creation button disabled.
- The **New API key** (shown when `can_create.api_key`; name, expiry, read-only) and
  **New analytics token** (shown when `can_create.analytics`) buttons open `FormModal` forms.
  On success the form closes and the credential appears in the one-time secret panel.
  **Connect energy data** offers one destination per selectable, non-former community with a free
  history or live capability on a personal meter. Both legacy and per-capability assignments count.
  With multiple communities the actions name the destination. Choosing another community selects it
  before opening `/me/metering-points`. Impersonation and forced password changes hide these actions.
  An eligibility failure offers Retry independently of the credential list, retaining cached eligibility on refresh.
- During impersonation, both "New" buttons and energy-token **Rotate** remain visible but disabled
  with the `account.impersonationRestrictions` tooltip, matching connect/rotate on the energy-data
  page. Revocation stays enabled. Ordinary sessions still use the capability flags and row actions.
- Analytics form: name; scope select built by `analyticsScopeOptions(memberships, allZevs?)`: "Whole community:
  <zev>" for each membership with `access` or a managing role, "Only my data: <zev>" for each live participant
  record, a disabled community offers none; an **administrator** also gets every enabled community
  (`fetchZevs`, queried only for admins), because the backend lets an admin create a token for any ZEV;
  expiry select as for keys. The selected scope is derived from the current options, so a list that grows after
  first render (the admin's communities) still has a valid choice.
  Posts `{name, zev, participant?, expires_at}`. The secret panel shows the token and a ready-to-copy
  `curl` line for the series endpoint.
- Shared `components/SecretReveal.tsx` shows a secret the server keeps only as a hash: its name, the value with
  **Copy**, and a warning that it is shown only once and what to do if it is lost. The plaintext lives only in the
  host's state. On a page (Account → Tokens & keys, the recovery codes, a new account's password, a rotated push
  token in the source pane) **Saved, remove** clears it. In the ZEV wizard, **Done** or Escape clears it.
  When connecting a push source, **Done** closes directly. Escape, X, a click outside the dialog
  or in-app navigation asks whether the user saved the token. **Keep open** leaves it visible.
  Copy reports the result in a toast, so a later or failed copy is never shown as done.

### 7.3 Types and API client

`types/api.ts`: `CredentialKind`, `CredentialAccess`, `CredentialScope`, `AccessCredential`,
`MyCredentialsResponse`, `AdminAccessCredential`, `ScopedTokenInput`,
`ScopedTokenWithSecret`; `SupplementarySource` gains `push_token_created_at`/`push_token_last_used_at`.
`lib/api/credentials.ts`: `fetchMyCredentials`, `fetchAllCredentials`, `createAnalyticsToken`, `createPriceFeedToken`,
`revokeAnalyticsToken`, `revokeCredential(row)` (dispatch by kind). `lib/api/supplementary.ts`:
`revokeSupplementaryPushToken`. `queryKeys.auth.credentials()` and `allCredentials(...)`; creating, revoking or
rotating invalidates both prefixes and the supplementary sources query.

### 7.4 Admin console

`AdminAccountsHubPage`: the second tab becomes `tokens` (label `pages.adminAccounts.tabs.tokens`, "Tokens & keys");
route `admin/accounts/tokens`, with `admin/accounts/api-keys` and `admin/api-keys` as aliases
(`AliasNavigate`). `AdminApiKeysPage` becomes `AdminCredentialsPage`: stat cards (active, expiring soon,
revoked) unchanged in meaning; labelled selects filter by user, type and status. The table gains
type, scope and owner, with Revoke per
row through the kind's admin endpoint (energy tokens: `revoke-push-token`).
Show counts only for non-empty results. Show filters when credentials are
present or a filter is active, including a search with no matches. An initial
load, error or empty inventory has neither counts nor filters. Load states follow the catalogue (§10.2): a `table` skeleton,
`pages.adminCredentials.loadError` for a failed first load, and the refresh warning above a loaded list. An empty
result is an `EmptyState`: with any filter set, *Nothing matches these filters* (`noMatchesTitle`) with **Clear
filters** (`clearFilters`, resets all three); with none, *No tokens or keys yet* (`emptyTitle`, with
`emptyDescription` saying accounts create them on their account page and they can be revoked here) and no action,
since an admin never creates a credential here.
All data headings are sortable by raw values through the shared
[sorting contract](2026-04-frontend-management-page-design.md#72-information-architecture-rules);
Scope ordering uses the complete raw community/participant/meter text, omitting
empty parts; an empty scope stays last in both directions. Revoke remains
attached to the original credential.

### 7.5 i18n and accessibility

All text through `react-i18next`, added to `en`, `de`, `fr`, `it` (`account.tokens.*`, `account.tabs.tokens`,
`pages.adminAccounts.tabs.tokens`, `pages.adminCredentials.*`; existing `account.apiKeys.*` strings are reused where
they still fit). The list is a semantic list (not a div table) that wraps on a 400 px viewport; the chips are a
labelled group of buttons with `aria-pressed`; revoke buttons name the credential.

## 8. Tests

Backend (near the affected modules):

The [price feed tests](2026-12-price-feed.md#6-validation-and-recovery) also cover the fourth kind in the account and admin inventories, including revocation after disabling the feed.

| Module | Count | Covers |
|---|---|---|
| `accounts/test_credentials.py` | 25 | `MyCredentialsTests` (13): the three kinds in one row shape, no secret or hash listed, newest first, revoked excluded and expired flagged, push token created/last-used, a revoked push token leaves the list, flags off hide analytics and energy rows, only the account's own credentials appear, a manager sees no participant's tokens, `can_create`, impersonation offers revocation only, anonymous 401 and an API key or analytics token cannot list; `AdminCredentialsTests` (5): non-admin 403, every kind of every owner with the owner, revoked included and filterable, `kind`/`user` filters, bad filters 400; `ZevHeldPushTokenTests` (7): a manager of the ZEV sees the token in their own list with `held_by = zev` and the metering-points link, gains no participant's tokens, participants/viewers/strangers do not see it, an admin without a grant sees it only in the admin list with `owner = null`, the `user` filter leaves it out, participant-held rows say `account`, the manager rotates and revokes it |
| `analytics/test_tokens.py` | 36 | MFA cutover, reset and scope changes during reads, `test_a_manager_neither_sees_nor_revokes_a_participants_token` replaces the manager-sees-ZEV-tokens test, `test_a_manager_sees_the_tokens_they_made_themself` added; admin still sees all; impersonation refuses and audits creation but allows attributed revocation |
| `metering/test_supplementary_api.py` | +9 | `RevokePushTokenTests`: creation time on issue, holder revokes and keeps source and readings, the token stops working, rotate issues a new one afterwards, revoking twice 400, admin only besides the holder, audited without the secret, solar manager source 400, a disabled ZEV hides the source from its participant |
| `metering/test_supplementary_ingest.py` | +1 | `push_token_last_used_at` set on first use and not rewritten within the window |
| `zev/test_transfer.py` | – | `SchemaParityTests` lists the two new fields as excluded from the archive (transfer archives carry no credentials) |

Frontend (`frontend/tests/`):

| File | Count | Covers |
|---|---|---|
| `tokens-section.test.ts` | 23 | price feed creation, empty administrator scope, scoped request and one-time secret, list rows with type, access, scope and prefix; filter chips; expiring badge; empty state; a failed load says so with a retry instead of the empty state; rotate and manage link only on energy tokens; revoke through confirmation and the kind's endpoint; rotate shows the new token once; create API key and analytics token (scope options, participant scope, ready-made command); an administrator can pick any community and an ordinary account triggers no community lookup; impersonation shows disabled creation/rotation with explanatory tooltips, including stale creation capabilities, and preserves revocation; link to the energy data page; a ZEV-held push token is marked as operated by the community |
| `credentials-helpers.test.ts` | 6 | price feed option binding, counts and filters; `analyticsScopeOptions` for grants, roles, participant records, ended rows, disabled communities, the administrator's extra communities, no memberships |
| `secret-reveal.test.ts` | 3 | shows, copies and dismisses; copy failure; caller wording and test id |
| `admin-credentials-page.test.ts` | 10 | complete scope ordering; every kind with owner and counts; a ZEV-held push token shows the community as owner; revoke only for non-revoked; revoke as admin through the kind after confirmation; type filter reaches the server; initial load and error hide filters and counts, with retry on error; an empty inventory without filters versus a filter matching nothing, with Clear filters |
| `account-tabs.test.ts` | 18 | `tokens` tab, the old `?tab=api-keys` still opens it; `route-guard-matrix.test.ts` gains `/admin/accounts/tokens` |

Validation: backend `ruff check .`, `manage.py check`, `makemigrations --check`, `pytest -q`; frontend `npm run lint`,
`lint:style`, hex sweep, `test:unit`, `build`; the tab in the running dev stack at desktop and ~400 px, console clean.

## 9. Risks

| Risk | Mitigation |
|---|---|
| The aggregator drifts from the four sources of truth | it only reads; each kind's mutations stay on its own endpoint; tests cover each kind |
| Revoking a push token silently stops a device | confirmation text names the consequence; the source card shows "no token" and offers rotate |
| Admin oversight of private analytics tokens | admin only, read and revoke, same as API keys; documented |
| `accounts` importing app models | lazy imports inside `list_credentials` |

## 10. Documentation and spec updates

- User guide: `16-api-keys.md` (the tab is now Tokens & keys), `20-energy-data.md` (revoke and last used),
  `21-analytics-and-grafana.md` (create the token in the UI; remove "created through the API for now").
- `2026-10-analytics-dataset-api.md`: §8 list visibility (own only, admin all), §2 out-of-scope token UI struck,
  §13 follow-up 2 updated.
- `2026-10-supplementary-energy-data.md`: new fields, action `revoke-push-token`, `last used`.
- `2026-03-community-and-access.md`: the credentials endpoints; `2026-03-admin-governance-and-settings.md`: the admin tab.
- `2026-05-audit-log-and-operational-traceability.md`: `supplementary_source.revoke_push_token`.
- `docs/specs/README.md`: this spec listed under completed feature specs.
- Refresh the Tokens & keys tab with `npm run screenshots -- --grep '16c-account-api-keys$'`
  when the guide image is outdated. Flag any missing capture in the PR.

## 11. Follow-ups

1. Optional expiry for push tokens once there is a way to warn a device's owner.
2. A manager overview of *sources* (not tokens) with token age, for stale-credential hygiene.
3. Notify a user by email shortly before a token or key they have used recently expires.
