# Feature spec: Local installation statistics preview

- Spec ID: SPEC-2026-12-installation-statistics
- Status: Completed (local preview only) · Scope: Minor · Type: Feature
- Owners: Core maintainers · Created: 2026-12-29 · Target release: Unscheduled
- Related: [#1034](https://github.com/splattner/openzev/issues/1034), [ADR 0082](../adr/0082-local-installation-statistics-preview.md), [Swiss civil time](../adr/0026-swiss-civil-time-for-billing.md), [parties and roles](../adr/0028-zev-parties-and-dated-roles.md)
- Impacted areas: Backend, frontend, image builds and documentation

## 1. Outcome and scope

Platform administrators and backend operators can inspect what a future
adoption survey could collect. The UI and command produce the same local
JSON. There is no opt-in, registration, scheduled work or outbound reporting.
The [reporting pilot](2026-12-installation-reporting-pilot.md) is approved separately and not yet implemented.

## 2. Access and API

`GET /api/v1/auth/installation-statistics/preview/` maps to
`accounts.views_system.InstallationStatisticsPreviewView`, URL name
`installation-statistics-preview`. No input or ZEV selector. A successful
read returns HTTP 200 with `Cache-Control: private, no-store` via the shared
API middleware. Writes return 405 for an authorized admin.

| Caller | Access |
|---|---|
| Signed-in platform administrator | Whole installation. `IsAdmin` requires authentication and `user.is_admin` (admin role or superuser). |
| Manager, viewer or participant without that privilege | 403, regardless of ZEV grants |
| Anonymous | 401 |
| Valid API key, including an admin's | 403. Keep the route out of `ACCOUNTS_API_KEY_ALLOWLIST`. |
| Backend operator with shell and database access | Local command, §4 |

Use the standard authenticators and account restrictions. Advertise only
`CookieJwtAuth` (session cookie or bearer JWT) on this OpenAPI operation.
Keep the fields out of both settings serializers and the public privacy notice.

## 3. Version 1 contract and counting

`accounts.installation_statistics.installation_statistics_preview()` returns
the eight read-only fields of `InstallationStatisticsPreviewSerializer`.
Schema version and both example IDs are fixed literals. The IDs are invalid
UUIDs. Counts are nonnegative integers, including zero.

```json
{
  "schema_version": 1,
  "installation_id": "preview-installation",
  "report_id": "preview-report",
  "release_version": "1.32.0",
  "zevs_total": 3,
  "zevs_enabled": 2,
  "participations_total": 47,
  "participations_current": 39
}
```

Compute one Swiss date with `allocation.validity.civil_date(now())`. Use
one SQL statement so a concurrent enable or disable cannot split the snapshot.
Start from `Zev` with a left join on `participants` to include empty ZEVs.

| Field | Count |
|---|---|
| `zevs_total` | Distinct ZEV primary keys, including disabled ZEVs |
| `zevs_enabled` | Distinct ZEV primary keys where `disabled_at IS NULL`, independent of start date |
| `participations_total` | All participation rows, including expired, future and disabled-ZEV relationships |
| `participations_current` | Rows on enabled ZEVs in `Participant.objects.active_on(today)`. Both date bounds are inclusive. A null end date is open. |

Count each billing relationship separately even when several share a party.
These figures do not measure unique people, linked accounts or activity.
Exclude host and network details, credentials, raw build inputs, timestamps,
personal identifiers, business records and per-ZEV breakdowns.

## 4. Runtime release and operator command

Release Images checks out `RELEASE_SHA` and passes `OPENZEV_RELEASE=true`
with `OCI_VERSION` from the Release Please tag or published release event.
The backend and fullstack Dockerfiles default the marker to `false` and run
`python -I config/release.py` after copying the backend.

- `build_version` returns `dev` for any marker except literal `true`, even for a
  tag-shaped branch. Marked tags must match `vMAJOR.MINOR.PATCH` in full.
  Each component has one to six ASCII digits with no leading zeros except zero.
  Strip `v` on success. All other marked inputs yield `unknown`.
- The build writes the sanitized ASCII value to `config/release-version`
  without a newline. `release_version()` accepts a canonical version or `dev`,
  returns `dev` for a missing file and `unknown` for unreadable or invalid data.
  Ignore `OPENZEV_VERSION` and do not inspect Docker metadata at runtime.

Run `python manage.py preview_installation_statistics` in the backend or
`docker compose -f docker-compose.dev.yml exec -T backend python manage.py preview_installation_statistics`
on the dev stack. The command skips all Django system checks and prints the
object with two-space indentation. Database errors fail the command. Treat terminal captures as installation data.

## 5. Admin UI

`AppRoutes` protects `/admin/system-settings?tab=privacy` with the admin role.
`AdminSystemSettingsPage` places `InstallationStatisticsSection` after the
privacy form. Only opening its lazy `Disclosure` mounts `StatisticsPreview`.
Call `fetchInstallationStatisticsPreview(signal)` with TanStack Query's abort
signal and `queryKeys.auth.installationStatisticsPreview()`. The API helper
returns `Promise<InstallationStatisticsPreview>`.

```typescript
export interface InstallationStatisticsPreview {
    schema_version: 1
    installation_id: 'preview-installation'
    report_id: 'preview-report'
    release_version: string
    zevs_total: number
    zevs_enabled: number
    participations_total: number
    participations_current: number
}
```

Use `PageState` for loading and manual retry after failure (`retry: false`).
A paused query shows an offline status and resumes on reconnect while open.
Show four translated counts, explain the snapshot and label the sample IDs
beside the wrapping JSON. Keep results fixed while open (`staleTime: Infinity`).
Closing unmounts the query, cancels pending work and schedules immediate
cache removal (`gcTime: 0`). Reopen to refresh. Session transitions cancel and
clear queries. Use `adminSystemSettings.installationStatistics` in EN, DE, FR and IT.

## 6. Risks and recovery

Exact counts can distinguish small installations. Avoid logging the payload.
Normal local access logging still applies. Reverting the API, UI, command
and build step leaves no consent, identity, credentials or stored reports
to clean up. Backups and ZEV transfers are unchanged. Existing images retain
their version until replaced.

## 7. Acceptance

| Test | Expected result |
|---|---|
| `accounts/test_installation_statistics.py` · `test_only_platform_admins_can_preview` | Deny anonymous callers, managers, viewers, participants and administrator keys. |
| `test_preview_schema_requires_jwt` | Full schema lists only the registered JWT scheme. |
| `test_preview_is_read_only_and_separate_from_settings` | Reject POST/PATCH and keep settings and public notices separate. |
| `test_empty_installation_has_no_identity` | Exact fields, zeros, no-store and safe fallback despite configured host and version. |
| `test_preview_and_command_only_read_local_counts` | Identical API/CLI results at Swiss midnight with shared party, inclusive, open, future, expired, empty and disabled cases. One SELECT in the command. Guard DNS, socket connections and datagrams. |
| `config/test_release.py` · `test_ambiguous_release_tag_is_unknown` (10), `test_release_tag_boundaries_and_exact_marker` (4), `test_runtime_version_only_uses_release_build_inputs` (1) | Reject malformed tags, check boundaries and marker, run writer and handle missing or corrupt files. |
| `config/test_workflow_permissions.py` · `test_release_images_and_files_use_the_tagged_commit` | Release tag and marker wiring. PR Quality also checks both runtime images with and without the marker. |
| `system-settings-tabs.test.ts` · `loads on demand, retries a failed preview and drops it on close` | Lazy read, error, retry, exact JSON, four counts, no form controls and cache eviction. |
| `explains an offline pause and resumes on reconnect only while open` | Announce the pause and discard closed requests. |
| `aborts a pending preview and ignores its late response after reopening` | Cancel and preserve the fresh result. |

Review keyboard focus, wrapping, console and requests at desktop and 400px.
Compare the seeded preview with the operator command.
