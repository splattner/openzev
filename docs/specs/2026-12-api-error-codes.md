# Feature Spec: API error codes and localization

- Spec ID: SPEC-2026-api-error-codes
- Status: Completed
- Scope: Minor
- Type: Change
- Created: 2026-12-10
- Related ADR: [ADR 0057](../adr/0057-api-error-codes.md)
- Impacted Areas: backend | frontend | docs

## Contract

A rate limit can look like a rejected password, second factor or link. Return
a stable code and keep the English `detail` for existing clients. OpenAPI uses
`config.api_errors.ApiErrorSerializer`. The corresponding type in
`frontend/src/types/api.ts` is

```typescript
export interface ApiErrorResponse {
    code: string
    detail: string
    params?: Record<string, unknown>
}
```

Provider configuration and participant onboarding return 503
`credentials_unavailable` when a required stored credential cannot be read
or written. The exception handler maps this to a DRF exception with a safe
detail. A delivery failure after onboarding link creation returns 503
`onboarding_delivery_failed`. The client translates both codes. Neither
response includes configuration names, credentials or the failed message.

These POSTs under `/api/v1/auth/` declare coded errors in OpenAPI.

| Path and view | Permission | Request | Coded errors |
|---|---|---|---|
| `token/` · `CustomTokenObtainPairView` | `SignInCsrf` | `password` and either `email` or `username` | 401 `invalid_credentials`, 403 `csrf_failed`, 429 `throttled`, 503 `login_unavailable` |
| `token/refresh/` · `CookieTokenRefreshView` | `AllowAny` | refresh cookie | 401 `impersonation_session_expired` |
| `users/{user_id}/impersonate/` · `ImpersonateParticipantView` | `IsAuthenticated`, `IsAdmin` | empty | 403 `initial_password_required` during rollout |
| `users/stop-impersonation/` · `StopImpersonationView` | `IsAuthenticated` | parked refresh cookie | 400 `impersonation_session_expired` |
| `token/mfa/` · `TokenMfaView` | `SignInCsrf` | `mfa_token`, `code` | 403 `csrf_failed`, 429 `throttled`, 503 `totp_unavailable` |
| `me/mfa/totp/` · `TotpDeviceView` | `IsAuthenticated` | empty | 403 `privileged_mfa_required`, 429 `throttled`, 503 `totp_not_configured` |
| `me/mfa/totp/confirm/` · `TotpEnrolConfirmView` | `IsAuthenticated` | `code` | 429 `throttled`, 503 `totp_setup_unavailable` |
| `me/mfa/recovery-codes/` · `MfaRecoveryCodesView` | `IsAuthenticated` | None | 429 `throttled` |
| `me/passkeys/register/begin/` · `PasskeyRegisterBeginView` | `IsAuthenticated` | None | 429 `throttled` |
| `me/passkeys/register/complete/` · `PasskeyRegisterCompleteView` | `IsAuthenticated` | `credential`, optional `name` | 429 `throttled` |
| `register/` · `register` | `AllowAny`, self-registration enabled | `email` | 429 `throttled`, 503 `registration_unavailable` |

Refresh and impersonation use `SessionRejectionSerializer` with optional
`code` because some pre-existing rejections only return `detail`. The
browser clears cached data on terminal impersonation expiry.

JWT authentication can also return 403 `privileged_mfa_required` on reads
and writes. Clear stale application data and prompt for sign-in. A
`totp_not_configured` response directs the user to try a passkey or ask
an operator to configure TOTP. Deleting the last passkey without another way
to sign in returns 409 `last_login_method` and prompts for another sign-in method.
A key denied by the privileged policy gets the normal invalid-key 401,
including when the policy changes while waiting on a lock.

The shared API CSRF check answers 403 `csrf_failed` for
[sign-in](2026-03-community-and-access.md#51-jwt-authentication), cookie writes,
refresh and logout when the token or origin check fails. It omits the
submitted values and advises allowing cookies and trying again. OpenAPI
uses `SignInDeniedSerializer` with required `detail` and optional `code`
because an earlier authentication check can return an uncoded 403.

`POST invoices/invoices/{id}/send-email/` and `…/retry-email/{email_log_id}/` answer
409 `email_in_progress` (`invoices.email_attempts.EmailInProgress`) while an earlier
email for the invoice is at the mail server. `retry-email` answers 409
`email_attempt_outdated` (`EmailAttemptOutdated`) if the attempt is no longer the
newest one ([invoice spec §5.4](2026-03-invoice-lifecycle-and-communication.md#54-pdf-and-email)).
Invoice routes are not in the OpenAPI contract yet.

`PATCH invoices/invoices/email-template/{key}/` returns 400
`email_template_subject_too_long` with `params.limit` (500) when a nonblank subject
exceeds the model limit. The platform editor shows the translated error at the
subject input ([invoice spec §7.4](2026-03-invoice-lifecycle-and-communication.md#74-system-email-template-management)).

- `CustomTokenObtainPairSerializer` returns the same 401 body and
  `WWW-Authenticate: Bearer realm="api"` for all rejected credentials.
  For a missing or ambiguous account or a private cross-alias delay, run the
  password hasher once and reject it. Network and submitted-name delays
  return 429. If the [password limits](2026-03-community-and-access.md#password-sign-in-limits)
  cannot admit checks, `LoginUnavailable` returns 503 before verification.
  The client translates `login_unavailable` with `apiErrors.loginUnavailable`.
  Every `invalid_credentials` message gives the same advice to wait 30 seconds
  after several attempts. It never signals whether a delay applies.
  Missing passwords, malformed email addresses and absent identifiers keep 400
  field lists under `password`, `email` and `non_field_errors` respectively.
- On any endpoint, `api_exception_handler` delegates status, headers and rollback
  to DRF. It adds `throttled` to string-detail `Throttled` exceptions. Only a
  positive delay adds `params.wait_seconds`, matching the rounded-up integer
  `Retry-After` header. Direct responses, including invalid MFA codes (400), keep their shape.
- `totp_unavailable` and `totp_setup_unavailable` mean that the server cannot read the TOTP
  secret with its [MFA keys](2026-09-two-factor-authentication.md#45-secret-encryption--the-key-and-why-it-is-not-secret_key).
  The status is 503, not 400, because the code was never checked. The response does not name the cause.
  Sign-in returns it only for a valid challenge, so after the first factor.
- `totp_not_configured` means that setup cannot start because the MFA keys are missing or malformed.
  Its English `detail` names the setting for API clients. The translated message does not.
- The five setup POSTs share the [MFA setup limit](2026-09-two-factor-authentication.md#52-self-service-enrolment).
  Both starts check the budget without spending it. Confirmation, registration completion
  and regeneration consume an attempt. A 429 includes the retry delay as above.
- `RegistrationUnavailable` returns 503 before issuance if the registration
  throttle, mail reservation or encrypted job cache fails. Success responses stay unchanged.

A [Forecast.solar source](2026-10-live-energy-data.md#5-api-contracts) whose plant has no roof planes or whose
building has no coordinates is refused with HTTP 400 and `forecast_setup_missing`.
`ForecastConnectDialog` shows its own translated text, which says who adds what.

The [audit export](2026-05-audit-log-and-operational-traceability.md#57-filtered-json-export)
returns HTTP 422 with `audit_export_limit_exceeded` and a positive integer
`params.limit` for too many matching events. The client translates the limit
and suggests shortening the date range or adding filters.

Participant creation with `party_email_if_missing` returns 400
`participant_contact_changed` if the locked contact is unavailable or has an email.
The form refreshes the contact list and asks the user to check the selection.

[Community transfers](2026-08-zev-transfer-archive.md) return HTTP 400 with
`transfer_archive_limit` at the top level for export or in `diagnostic` for
inspection and import. `params.reason` is `pdfs`, `members` (general entries),
`total`, `compressed_mb`, `expanded_mb` or `compression_ratio`. `params.limit`
is the maximum in files, MiB or ratio to one. Ratio refusals also include
`params.member` and `params.section` (null for an unknown member). Identify
the section by its translated name when known and fall back to the member name.
Export returns `transfer_invalid_source` if supplementary readings do not belong
to a valid source. Decode JSON blob errors before translation and keep the
selection available for correction.

[Energy data sources](2026-10-live-energy-data.md) return HTTP 400
`supplementary_meter_inactive` on creation, PATCH or push-token rotation if
a live or forecast connection requires an active meter. Include `detail` and
the existing `metering_point` error array. Translate the code first.

The [participant CSV actions](2026-03-community-and-access.md#821-participant-csv-import)
return 400 `participant_csv_invalid` for a file-level error, or 403 with reason
`community` for a community the user cannot import into. The client translates
`params.reason` (community, file, size, rows, encoding, empty, column, missing,
syntax) with optional field and line. Confirmation uses
409 `participant_csv_stale` to require another preview. Row issues are part
of a successful preview and are translated next to the submitted values.

Admin OAuth provider creation (`POST /api/v1/auth/oauth/providers/config/`)
and edits (`PUT` or `PATCH` at `…/config/<id>/`) return 400 `oauth_static_verifier`
for a `code_verifier` token URL query key, including encoded and mixed-case names.
The response keeps the `token_url` field list alongside `code` and `detail` and
omits the submitted value. The form shows `adminOAuth.staticVerifier` at that field.

`PUT notifications/metering-email/{zev_id}/` (`MeteringAlertEmailView`) answers 400
`invalid_metering_alert_email` for an invalid body, or when enabling alerts with an
invalid account address ([notification spec §5](2026-11-notification-center.md)).

Billing endpoints document their codes where they are defined:
[bank files](2026-12-bank-reconciliation-camt054.md#error-codes) (400 with
`params`) and [bank payments](2026-12-bank-reconciliation-camt054.md#7-matching)
(409). `PLAIN_CODES` and `VALUE_CODES` in `errors.ts` map them to translations. If a named value is missing, the client
shows `detail`.

[Bulk import deletion](2026-03-metering-import-and-quality.md#57-import-logs)
returns 400 `import_review_required` for a missing or malformed review and
409 `import_selection_changed` for a stale selection. Both require another review.

[Supplementary CSV](2026-10-supplementary-energy-data.md#5-api-contracts)
returns 400 `supplementary_csv_header`, `supplementary_csv_width` or
`supplementary_csv_syntax`. Parameters are strings. `line` identifies the
one-based starting line. Missing headers include comma-separated field names
in `columns`. Width errors include `expected` and `actual` field counts.

The [backup API](2026-09-backup-and-restore.md#5-api-contracts) returns 409
for stored files (`backup_destination_in_use`), pending writes
(`backup_destination_busy`), an unverified S3 connection change
(`backup_destination_unverified`), a concurrent edit or new archive during a
repair (`backup_destination_changed`), an outdated preview
(`backup_restore_preview_stale`) or a competing restore (`backup_restore_active`).
A 503 with `backup_restore_enqueue_failed` confirms that the restore cannot run.
The client translates these codes through `PLAIN_CODES`.

A readable, otherwise valid `POST /api/v1/metering/import/csv/` without a
confirmation returns 400 `unit_confirmation`. A stale or invalid confirmation
or a late collision returns 409 with the same code. The wizard prompts for a
fresh preview. See [metering import §5.6](2026-03-metering-import-and-quality.md)
for rejected logs and replay.

[First password setup](2026-03-community-and-access.md#58-first-password-setup)
returns 403 `initial_password_required` on restricted JWT requests and 400 with
the same code for impersonating a pending target. Reusing an issued first
password on setup, change or recovery returns 400 `initial_password_reused`.
Expired password login retains the generic 401 `invalid_credentials` response.

[Physical ZEV reconciliation](2026-12-physical-zev-reconciliation.md) adds
HTTP 400 codes on `metering/zevs/{zev_id}/boundary/`. POST can return
`boundary_format` or `boundary_limit` with optional integer `params.row`,
`boundary_conflict` or `boundary_stale`. PUT can return `boundary_profile`.
DELETE uses `boundary_withdrawal` for invalid input (400) or a changed count (409).
The `grid-balance/` GET returns `boundary_period` for invalid dates (400).
ZEV and metering point updates use `boundary_history` and
`boundary_reset_profile` to explain blocked type or community changes.
`BoundaryApiTests` exercises these refusals and `grid-balance.test.ts`
checks localized messages in the four supported languages.

For [operator uploads](2026-11-participant-document-inbox.md#52-write-operator-documents),
`POST inbox/documents/` keeps the `file` list on 400 and adds `detail` and
`code` for PDF checks (`inbox_pdf_invalid` for unreadable files, `inbox_pdf_unsupported` for excluded features,
`inbox_pdf_too_large`, `inbox_pdf_limits`,
`inbox_pdf_blocked`). Other field errors keep their existing shapes.
An exhausted upload budget returns 429 `throttled`. An unavailable checker
returns 503 `inbox_check_unavailable`. The upload dialog translates these
codes, placing file errors and upstream 413 size errors beside the file picker.

### Password validation

New-password policy rejections on `users/`, `me/change-password/`,
`me/set-initial-password/`, `me/reset-password/` and `password-reset/confirm/`
under `/api/v1/auth/` return HTTP 400 with `code` and an English `detail` string.
Admin creation and change retain the `password` or `new_password` field list.
Map DRF’s NUL and surrogate rejections on those fields to `password_invalid`.
The change form shows both errors when the current and new passwords fail.
The initial and participant endpoints previously returned a list in `detail`.
The existing `ApiErrorResponse` type covers the coded response. The client
still reads older list responses. These routes are outside the checked snapshot.

`password_too_short` and `password_too_long` report the allowed range,
`password_whitespace` rejects an all-whitespace value,
`password_too_common` covers common and breach-derived entries,
`password_too_similar` covers service or personal context, and
`password_invalid` covers CR, LF, NUL and invalid Unicode in new passwords.
`initial_password_reused` rejects the still-pending issued password.
Missing or malformed fields may fail before the policy runs. Neither the
candidate nor its digest appears in the error. `NewPasswordFields` shows
translated guidance and retains the controls for retry.

## Client behavior

The [credential confirmation contract](2026-12-sensitive-action-reauthentication.md)
defines 403 `reauth_required` with `params.challenge`, `params.methods` and
`params.user_id`, plus `reauth_expired`, `reauth_failed`, `reauth_unavailable`,
`reauth_link_expired`, `reauth_setup_expired`, `reauth_mail_failed` and
`last_login_method`. Only the challenge starts a confirmation dialog.
Starting TOTP setup can require confirmation. Completing it after expiry
returns 403 `reauth_expired`. The SPA uses `reauth_cancelled` locally on
dismissal or navigation and leaves the original form intact on dismissal.

`frontend/src/lib/api/errors.ts` translates known codes. Only positive safe integer
delays qualify for a timed message. Show seconds below 60 and round up to whole minutes otherwise.
`formatApiError` falls back to nonblank JSON `detail`, then `error`, then fields or
arrays. Preserve punctuation and localize `non_field_errors`. Only a string root
`code` marks itself and `params` as metadata. For text bodies and transport failures
use the caller's fallback or the translated request failure.

- `requestFailureMessage` handles coded errors, uncoded 429s, connection failures
  and 5xx responses. Bootstrap failures and uncoded 403 or 415 sign-in refusals
  use the translated request failure, including on `VerifyEmailPage`. `LoginPage` (`/login`) uses it for password, MFA, passkeys and
  OAuth initiation, `TotpBlock` for confirming an authenticator app. Registration uses `formatApiError` in both dialog and toast.
- `MagicSignInPage` (`/signin/:token?`), `ParticipantOnboardingPage` (`/join/:prefix`),
  `OAuthCallbackPage` (`/oauth/callback`) and `ConfirmEmailChangePage` (`/confirm-email-change`)
  show temporary errors with a sign-in link. Never replay a link automatically.
  Rejections retain the form's credential, link or second-factor explanation.
- The invoice sign-in email action confirms a 202 without revealing whether an
  address exists. Transport failures and throttling show a translated message
  and leave the action available for a manual retry.
- Public invoice reads use Fetch. The detail and PDF requests use the same
  `throttleMessage` formatter as the Axios client for a 429, including the
  generic rate-limit message when the response has no usable delay.
- Tariff and import forms prefer translated request errors to domain diagnostics.
  Archive inspection distinguishes network failures and oversized uploads from invalid files.

To add a code, raise it at its source, document the response with `ApiErrorSerializer`,
and expose only public JSON parameters. Extend `translateApiError`, translate the
message in en, de, fr and it, and test the endpoint and displayed message.

## Coverage

| Tests | Contract checked |
|---|---|
| `accounts/tests.py` · `PasswordLoginAuditTests` (7) | `test_a_wrong_password_is_audited_without_revealing_which_part_was_wrong` compares the 401, header and audit for wrong passwords and unknown emails. `test_an_unknown_username_is_audited_with_the_attempted_identifier` and `test_an_inactive_account_login_is_audited_as_a_failure` check the same code. `test_missing_password_and_malformed_email_keep_field_errors` checks both 400 field lists. |
| `accounts/tests.py` · `RegistrationTests` (35) | `test_cache_outages_return_a_controlled_error_before_issuance` checks the coded 503 for throttle and reservation failures. `test_link_mail.py::test_failed_cache_write_does_not_publish_or_leak_a_reservation` covers the job cache write. |
| `accounts/test_throttling.py` · `AuthEndpointThrottleTests` (7) and `accounts/test_mfa.py` · `MfaThrottleTests` (4) | `test_login_past_its_budget_gets_429` and `test_budget_is_per_account_not_per_ip` check the 429 code and delay against the header. |
| `accounts/test_mfa.py` · `UnreadableTotpSecretTests` (4) | Both 503 codes for a missing, wrong and malformed key, and the uncoded 400 without a valid challenge. |
| `accounts/test_api_keys.py` · `ApiKeyThrottleTests` (3) | `test_a_key_past_its_limit_gets_429` verifies the code and retry delay for API clients. |
| `config/test_api_errors.py` (9 cases) | `test_throttled_wait_matches_rounded_retry_after`, `test_throttled_without_a_wait_omits_retry_parameters`, `test_legacy_validation_errors_keep_their_field_shape`, `test_other_authentication_failures_keep_their_detail`, `test_unhandled_exceptions_still_propagate`, `test_openapi_documents_coded_auth_errors` and `test_openapi_documents_anonymous_sign_in_csrf` check the exception boundary and schema. |
| `invoices/test_batch_actions.py` · `TestInvoiceSendEmailAction` | `test_send_email_waits_while_an_attempt_is_at_the_mail_server` checks the 409 code of both email endpoints. |
| `invoices/test_batch_actions.py` · `TestInvoiceRetryEmailAction` | `test_retry_email_refuses_an_attempt_that_is_no_longer_the_newest` checks `email_attempt_outdated`. |
| `api-errors.test.ts` (74 cases), `login-errors.test.ts` (26 cases), `totp-block.test.ts` (3 cases) | Sign-in provider retry with the typed address preserved, four locales, import review errors, supplementary CSV line diagnostics, inbox PDF checks, backup destination and restore conflicts, contact changes during participant creation, CSRF and bootstrap failures, sign-out checks, profile recovery, returning from an OAuth provider, credential and delivery errors, email template subject limits, audit export limit guidance, invoice email conflicts, bank import errors, retired meters, metering alert address, unavailable authenticator setup, unreadable authenticators and the recovery code after one, retry validation, unknown and legacy errors, JSON and text fallbacks, MFA and sign-in link throttling, generic password rejection, offline and gateway errors. |
| `notifications/test_metering_alerts.py` · `MeteringAlertTests` | `test_invalid_email_and_invalid_request_are_coded` checks the 400 code and schema. |
| `tariff-errors.test.ts`, `import-diagnostics.test.ts`, `registration-dialog.spec.ts` | Field lists, retry delays, upload and connection errors, registration toast and reopened dialog, password 401, 429 and 503 messages with recovery access at 1440 and 400 pixels. |
