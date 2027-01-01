# Feature Spec: Read-only electricity price feed

- Spec ID: SPEC-2026-price-feed
- Status: Completed
- Scope: Major
- Type: Feature
- Created: 2026-12-19
- Related issue: [#1023](https://github.com/splattner/openzev/issues/1023)
- Related decisions: [ADR 0026](../adr/0026-swiss-civil-time-for-billing.md) (civil time), [ADR 0039](../adr/0039-analytics-through-a-scoped-dataset-api.md) (scoped reads), [Tokens & keys](2026-10-tokens-and-keys.md)
- Impacted areas: backend, frontend, docs

## 1. Outcome and scope

A dedicated bearer token reads one community’s prices in CHF/kWh. Participants share unit rates. The participant link controls access only. The feed exposes no identifiers, tariff names, underlying sources, meter readings, allocations or invoices. Blended prices, writes and billing changes are out of scope.

## 2. Access and credential lifecycle

`price_feed_enabled` (default off, override `FEATURE_PRICE_FEED_ENABLED`) gates issuance and reads across **all** communities. Disabling it preserves inventory and revocation.

Migration `tariffs.0025_price_feed_token` adds `PriceFeedToken` with a UUID primary key, name (100), unique prefix (16), SHA-256 `hashed_key` (64), creation timestamp and nullable expiry, last use and revocation timestamps. Deleting `created_by`, `zev` or the optional `participant` cascades. Model validation checks ownership and community. Issuance and every read independently enforce the following rules.

| Binding | Who may create and continue using it |
|---|---|
| No participant | Admin or account with `zev.access.can_view` for this ZEV (including managers and viewers) |
| Participant UUID | Only the account linked to that exact participant in that ZEV. Use `access.live_participant_q()` as for membership, including future starts and excluding ended links. A grant cannot substitute for this check. |

Both require an active creator with password setup complete and an enabled community. Failed access checks suspend use until access returns. Explicit revocation is permanent. Independent-login protection (`protect_account_login`) retires price credentials alongside API keys. Transfer archives and backups exclude them so a restore cannot reactivate a revoked token. Issue replacements after restore.

Existing price-only feeds remain usable at the privileged MFA cutover under these checks. New credentials for privileged accounts require a verified session ([ADR 0068](../adr/0068-privileged-mfa.md)).

All paths below are under `/api/v1/price-feed/`. Credential management uses `CookieJWTAuthentication`, `IsAuthenticated` and `NotWhileImpersonating` with `destroy` exempt. The views apply `never_cache` at dispatch. The [API response middleware](2026-09-production-hardening.md#http-response-caching) sets the final `Cache-Control: private, no-store` header, including on errors.

| Request | Contract |
|---|---|
| `POST tokens/` | Accept `name`, `zev` UUID, optional `participant` UUID or null, optional `expires_at` (future timestamp, null for no expiry, omitted uses `default_api_key_expiry()`, normally 365 days). Lock and recheck the session in the transaction. Invalid input or scope 400, impersonation 403, disabled flag 404. Return 201 with `id`, `name`, `zev`, `participant`, `prefix`, `created_at`, `expires_at`, `last_used_at` and the one-time `token`. |
| `DELETE tokens/{id}/` | Creator or admin sets `revoked_at` and receives 204. Unknown, foreign or already revoked 404. |

Generate `ozp_<12 hex prefix>_<secret>` with `accounts.api_keys.generate_key`. Store the secret’s SHA-256 hash only. Audit `price_feed_token.create` and `price_feed_token.revoke` atomically in category `auth` on `tariffs.PriceFeedToken`, with the ZEV, prefix and expiry. No secret or hash in metadata. Reads update last_used_at at most once per `API_KEY_LAST_USED_RESOLUTION` in normal polling and emit no audit event.

## 3. Feed contract

Only `PriceFeedAuthentication` with `HasPriceFeedToken` on `CurrentView` and `SeriesView` accepts `Authorization: Bearer ozp_…`. It keeps the user anonymous, verifies the secret with `verify_secret` and supplies the token as request.auth. No fallback to cookies, account keys or JWT. Missing, invalid, expired, disabled, out-of-scope or revoked credentials yield 401. `PriceFeedThrottle` shares a per-token budget between both endpoints (`PRICE_FEED_THROTTLE_RATE`, default `240/hour`, 429 on exhaustion). Private, no-store responses prevent shared reuse after revocation.

Both GETs take `component=grid|local|feed_in` (default grid) and `vat=incl|excl` (default incl). The token alone selects the ZEV. DRF negotiates the last `format` before authentication and query validation. Unsupported formats give 404, incompatible `Accept` gives 406. Both endpoints support `json`, only current supports `plain`. After negotiation, invalid values, scope selectors, unknown or repeated keys (including `format`) give 400. JSON prices are numbers encoded from Decimal via DRF’s float conversion. Plain text uses the full decimal without exponent or invoice rounding.

- `current/` returns the slot containing now. Example
  `{"price":0.3,"unit":"CHF/kWh","valid_from":"2026-06-10T12:00:00+02:00","valid_until":"2026-06-10T12:15:00+02:00","component":"grid","vat":"incl"}`.
  `?format=plain` or `Accept: text/plain` returns a bare decimal. Unavailable gives 404 with `complete: false` and a detail in JSON, empty body in plain text.
- `series/` returns a flat JSON array, for example
  `[{"start":"2026-06-10T12:00:00+02:00","end":"2026-06-10T12:15:00+02:00","price":0.3}]`.
  A 200 response omits unavailable slots. Response header `X-Price-Feed-Complete` is `false` if any are omitted, including an empty result, otherwise `true`.
- Series bounds `from` (inclusive) and `to` (exclusive) accept ISO timestamps with offset or `YYYY-MM-DD` at Swiss midnight. UTC years 1 and 9999 are excluded. Default from the beginning of the current quarter hour to 48 elapsed hours after start, so clients can locate the current slot. Require a positive span up to 168 hours. A seven-day autumn window of 169 hours exceeds the limit.
- Iterate UTC quarters, emitting Zurich timestamps with offsets (96 quarters per ordinary day, 92 or 100 at DST changes). Series `resolution=exact` (default) clips explicit bounds and splits a quarter only where an effective price or its availability changes. `resolution=15m` omits clipped or mixed quarters and marks the series incomplete. Current always uses exact transitions.

## 4. Resolution and gaps

[Supply and demand](2026-12-supply-demand-local.md#7-outside-settlement) has no
meter-free quote. For affected local slots return incomplete current (404) or
omit the interval and set `X-Price-Feed-Complete: false` on series, including
historical requests and either resolution. Never return just the additional fees.

`tariffs.price_feed.prices.price_slots` reads only per-kWh tariff versions overlapping the civil days of the request, with prefetched bands, source configuration, one bounded price point query per linked source and applicable VAT rates. No provider calls, asynchronous jobs or meter lookups.

1. Select the versions active on the slot's Swiss date. Sum **all** matching `energy` and `percentage_of_energy` tariffs for that energy type across categories, including per-kWh fees, levies, metering and export add-ons. Exclude fixed, shared and one-off amounts. Use Decimal arithmetic without invoice rounding. Feed-in keeps the tariff sign.
   Include [fixed share](2026-12-fixed-share-local.md) for local slots.
   Resolve all direct grid prices and the single feed-in base, including
   zero percentage bands. Include active feed-in add-ons in that reference
   only if the local version opts in. Split at band edges on
   either side and omit the slot if a required price is unavailable.
2. Resolve static prices and percentage bands by `resolve_band`. For a nonzero share, use all active grid `energy` tariffs across categories as the base, never another percentage. A zero percentage band needs no base when billed independently. Both fixed-share endpoints require both inputs.
3. `price_at` applies stored VSE/BFE prices, contractual floors and statutory premium rules. For each required source, look up the whole underlying quarter hour even at clipped bounds. Exactly one point may intersect it and must cover it fully. Overlap invalidates only affected quarters. A premium also requires confirmation and an exact quarterly reference. No estimated or previous-quarter substitutions. Missing applicable tariffs, missing bands, required bases or points, or invalid dynamic settings make the dependent slot unavailable. A published zero and negative prices remain valid.
4. Excluding VAT uses entered rates. Including VAT follows [tariff progression](2026-11-tariff-progression.md) using `daily_vat_rate` and the shared `gross_price`. In not_registered mode the entered prices are final. Registered mode grosses consumption and leaves exports at net. Inclusive mode applies `with_input_vat` to bearing tariffs and `percentage_base` to choose the net or gross grid base before applying the share. An invoice can use a different period-end rate.

## 5. UI and integrations

Account and admin inventories list `price_feed` with read access, `ozp_` prefix and community only. Both support filtering and revocation. `TokensSection` offers creation when `can_create.price_feed` is true. Impersonation keeps creation disabled. The form offers one choice per enabled community, preferring a viewing grant over any participant link. Ending a participant link alone leaves a grant-based token usable. The one-time panel shows the token and both URLs. Dismissal clears the secret.

The [guide](../user-guide/23-price-feed.md) maps `price` to evcc’s `value` with jq and requests full quarters. Home Assistant Energy takes the numeric REST sensor in `CHF/kWh` with CHF configured.

## 6. Validation and recovery

`tariffs/test_price_feed.py` covers the contract, credential isolation and pricing (26 functions, 48 cases). [Tokens & keys](2026-10-tokens-and-keys.md) covers UI tests. Verify client recipes against complete and missing prices.

Disable the flag to suspend access. Revoke affected tokens before re-enabling. Keep the additive table on application rollback. Dropping it discards all token records.
