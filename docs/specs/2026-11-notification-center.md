# Feature Spec: Notification center (#989)

- Spec ID: SPEC-2026-11-notification-center
- Status: Completed
- Scope: Major
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-11-04
- Target Release: 1.30.0
- Related Issues: #989 (see also #862 document inbox, #761 parties vs. accounts, #861 draft invoices, #925 supplementary sync)
- Related ADRs: none (the "store type and payload, render in the client" decision is recorded in §4.1)
- Impacted Areas: backend | frontend | async jobs | docs

---

## 1. Problem and outcome

Things happen in openZEV that the people involved only learn about by looking: new metering data arrives,
an invoice is sent or paid, an import fails. Participants have to come back and check. Managers have the
readiness/attention cockpit (`2026-03-invoice-lifecycle-and-communication.md` §5.6a), which shows what is
wrong *now* but not what *happened* since they last looked. Email covers some of this, nothing in the web UI does.

Outcome: a bell in the shell header with an unread count and a list of recent notifications, each linking to
the thing it is about. A notification is an **event** ("this happened"), never a **state** ("this is wrong");
the cockpit stays the place for current problems and is not duplicated.

## 2. Scope

### In scope (first version)

| Area | Details |
|---|---|
| Model and service | `notifications.Notification`, one `notify()` function, an event registry |
| API | list (paginated, unread filter), unread count, mark one read, mark all read |
| Participant events | `invoice.sent`, `invoice.paid`, `metering.data` |
| Manager events | `import.finished`, `import.failed`, `invoices.generated`, `invoices.generation_failed`, `metering.gap` with optional email |
| Frontend | bell and panel in the shell header, polling, one renderer per type through `react-i18next` |
| Retention | read and unread windows, as a step of the privacy sweep |
| Backup and transfer | excluded from both the backup archive (`EXCLUDED_MODELS`) and the ZEV transfer archive: notifications are transient |

### Out of scope

- Every other candidate event in #989 (overdue, cancelled/replaced, annual statement, contract, tariff change,
  assignment change, security, period ready, email failed, dynamic price gap, sync failure, new
  participant, admin events). The registry makes each a small follow-up.
- General email delivery, push and SMS. Only metering gaps have an email opt-in.
- Real-time delivery (WebSocket/SSE), replies, manager-authored announcements (#862).
- Per-type muting. The registry carries a `mandatory` flag so that security types can never become mutable
  when preferences arrive.
- Feeding the audit stream. Audit is for traceability, not user-facing; the two stay separate.

## 3. Actors, permissions, and ZEV scope

Every endpoint requires authentication and returns only the caller's own notifications. There is no admin
or cross-account view. Impersonation reads as the impersonated account, like every other endpoint.

A notification has an **audience** (`manager` or `participant`) fixed when it is created. **Visibility is
decided at read time**, so a notification never reveals more than the account may see now:

| Audience | Visible while |
|---|---|
| `manager` | the recipient currently manages the notification's ZEV (`zev.access.managed_zev_ids`, i.e. an active manager grant or a managing party role) **and** the ZEV is not disabled |
| `participant` | the notification's `participant` row has `user` = the recipient and is current (`live_participant_q`: `valid_to` open or not passed) **and** the ZEV is not disabled |

Consequences:

- When a participant link ends (`valid_to` passes), or a manager grant is revoked, older notifications about
  live data disappear from the list and from the unread count. They are not deleted; if the access returns
  they reappear. The retention sweep removes them eventually.
- A manager who is also a participant sees manager notices through the grant and participant notices through
  their own participant row, and not the other way round.
- **Recipients are resolved when the event happens**, not when it is read: an account added later gets no
  backlog, and a participant without an account gets no notification and none retroactively once linked.
- **Document inbox (#862).** Built (SPEC-2026-11-participant-document-inbox). The inbox is the durable record
  and survives the end of the link; a notification stays an event for current members, so **this rule is
  unchanged for every type**, `document.delivered` included. A former participant finds the document in
  *My documents*, not in the bell.

Frontend: the bell renders for every signed-in account in a scoped shell. The authentication guard preserves metering alert queries for sign-in.

## 4. Data model

### 4.1 Notification

**Model:** `notifications.models.Notification` (new app `notifications`).

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | UUID | `uuid4` | primary key |
| `recipient` | FK `accounts.User` | | `CASCADE`, `related_name="notifications"` |
| `zev` | FK `zev.Zev` | | `CASCADE`, `related_name="notifications"` |
| `participant` | FK `zev.Participant` | `null` | `CASCADE`; set for the `participant` audience, null for `manager` |
| `audience` | char(12) | | `NotificationAudience`: `manager`, `participant` |
| `type` | char(40) | | a key of the registry, e.g. `invoice.sent` |
| `payload` | JSON | `{}` | small, ids and the minimum needed to render the line; never amounts or names |
| `target_type` | char(40) | `""` | `invoice`, `document`, `metering_point`, `import_log`, `period`, `data_quality`, or empty |
| `target_id` | char(64) | `""` | id of the target |
| `dedupe_key` | char(120) | `""` | see §4.2 |
| `created_at` | datetime | `now` | refreshed when a notification is coalesced |
| `read_at` | datetime | `null` | null = unread |

Indexes: `(recipient, read_at, -created_at)`; `(zev)`. Constraint
`notifications_one_unread_per_dedupe_key`: unique `(recipient, dedupe_key)` where `dedupe_key != ""` and
`read_at IS NULL`. Ordering: `-created_at`, `-id`.

**Store the type and payload, not rendered text.** The frontend renders through `react-i18next`, so each
account sees its own language and no user-facing string is stored. The payload may hold ids, dates, counts
and a meter id; it holds no amount, name, address or email, because those are personal data and would
outlive their source. Anything else is looked up through the normal scoped endpoints when the user opens
the target.

### 4.2 Event registry and `notify()`

**File:** `notifications/registry.py` — `EventType` dataclass (`key`, `audience`, `mandatory`, `coalesce`,
`target_type`, `payload_keys`) and `EVENTS: dict[str, EventType]`.

| Type | Audience | Target | Payload keys | Dedupe |
|---|---|---|---|---|
| `invoice.sent` | participant | `invoice` | `invoice_number`, `period_start`, `period_end`, `document_id` (the inbox entry; absent when the invoice could not be delivered into the inbox) | once per invoice: `invoice.sent:<invoice id>` |
| `document.delivered` | participant | `document` | `document_id`, `kind`, `title` | once per delivered document: `document.delivered:<document id>` |
| `invoice.paid` | participant | `invoice` | `invoice_number` | once per invoice: `invoice.paid:<invoice id>` |
| `metering.data` | participant | `metering_point` | `meter_id`, `first_day`, `last_day` | coalesced per metering point per local day: `metering.data:<metering point id>:<YYYY-MM-DD>` |
| `metering.gap` | manager | `data_quality` | `period_start`, `period_end`, `missing_days`, `affected_points` | coalesce unread snapshots per manager and community via `metering.gap:<zev id>`, independent of the gap state in §6.1 |
| `import.finished` | manager | `import_log` | `import_log_id`, `source`, `rows_imported`, `rows_skipped`, `issues` | none |
| `import.failed` | manager | `import_log` | `import_log_id`, `source`, `rows_skipped`, `issues` | none |
| `invoices.generated` | manager | `period` | `period_start`, `period_end`, `created`, `failed` | none |
| `invoices.generation_failed` | manager | `period` | `period_start`, `period_end` | none |

A `dedupe_key` has two meanings, chosen by the registry's `coalesce` flag:

- `coalesce=False` ("once"): if the recipient already has a notification with that key, read or not,
  nothing is created.
- `coalesce=True`: if the recipient has an **unread** one, it is updated in place (payload merged by the
  type's `merge`, `created_at` refreshed); otherwise a new one is created. A daily sync therefore produces
  one line per metering point per day, not a pile; reading it and receiving more data the same day creates
  a fresh one. `metering.data` merges `first_day` as the minimum and `last_day` as the maximum.

**Function:** `notify(type, *, zev, recipients, participant_for=None, payload, target_id="", dedupe_key="", exclude=())`.

- `recipients` is an iterable of accounts, or of `(account, participant)` pairs for the participant audience;
  the resolvers `manager_accounts(zev)` and `participant_account(participant)` (in
  `notifications/recipients.py`) build them. `manager_accounts` is the accounts with an active manager grant
  directly or through a team, plus individual and team accounts of a managing party role (`zev.access.role_managers`), de-duplicated.
- It validates the type and payload keys against the registry (an unknown type or key raises, so tests
  catch it), then runs inside `transaction.on_commit`, so a rolled-back business transaction notifies
  nobody.
- Writing **never raises into the caller**: a failed write is logged and skipped. A notification is a
  convenience, and an invoice must not fail to send because a bell could not be written. The producer
  functions in `notifications/producers.py` are wrapped the same way (`best_effort`), so a failing
  recipient query cannot fail the action either. Unknown types and payload keys are the exception: they
  raise at once, as programming errors that the tests catch.
- Disabled ZEVs notify nobody.
- `exclude` removes accounts, used so that the manager who ran an import is not notified of their own action.
- `notify()` only writes the bell row. The metering gap scan has its own optional email (§6.1).

### 4.3 Producers (call sites)

| Event | Where | Rule |
|---|---|---|
| `invoice.sent` | `invoices.workflow.record_email_delivery` and `mark_invoice_sent` | only when `sent_at` was empty before (first delivery, not a resend), and the invoice status is `sent` afterwards; recipient is the invoice's participant account. Raised after the inbox delivery so the payload can carry `document_id` |
| `document.delivered` | `inbox.views.delivery_response`, through `notifications.producers.notify_documents_delivered(delivery.fresh)` | every route that delivers (upload, the three issue endpoints, deliver-contract), for the rows that call wrote (a repeat of an idempotent delivery writes none); an invoice is announced by `invoice.sent` and skipped here; recipients are the participants with a login |
| `invoice.paid` | `workflow.record_payment`, `workflow.mark_invoice_paid` and `bank_reconciliation._notify_settled` | when the status becomes `paid`. Automatic bank bookings set `Payment.paid_notice_pending`. A completed import drains pending notices from this and earlier interrupted imports for invoices still paid |
| `metering.data` | `metering.views.ImportView._do_import` and [SDAT readings reception](2026-12-sdat-reception.md#consumer-transactions) after commit, through `notifications.producers.notify_metering_data(log)` | per metering point that received readings of the batch (`MeterReading.import_batch == log.batch_id`); recipients are accounts of participants whose assignment overlaps the covered days. Reversed assignments have no recipients |
| `import.finished` / `import.failed` | the same place | `import.failed` when no row was imported and the log has errors or `result_status == "rejected"`; otherwise `import.finished` (its `rows_skipped` and `issues` tell a partial failure). The importing account is excluded |
| `invoices.generated` / `invoices.generation_failed` | `invoices.tasks.generate_zev_invoices_task` | `generated` at the end (with `failed` = participants that failed); `generation_failed` where the task records an aborted batch, or from `invoices.job_recovery` when its worker was killed |
| `metering.gap` | `notifications.tasks.check_metering_coverage` | New gaps at scan time (§6.1) |

Central SDAT pickup has no uploader to exclude. Transfer archive restore, seeding and backups do not notify.

## 5. API contracts

Router `notifications/urls.py`, mounted at `/api/v1/notifications/` (`config/urls.py`). Permission:
`IsAuthenticated`. Querysets are built by `notifications.visibility.visible_to(user)`, the one place that
implements §3. The four bell endpoints support an optional `?zev=<uuid>` filter and are covered by the
[checked OpenAPI contract](../../backend/openapi.yaml) ([ADR 0056](../adr/0056-generate-api-contract-from-drf.md)).

| Endpoint | Method | Behaviour |
|---|---|---|
| `/api/v1/notifications/` | GET | Paginated list (`PageNumberPagination`, 20 per page), newest first. `?unread=true` filters to unread. False or omission includes both read and unread notifications. |
| `/api/v1/notifications/unread-count/` | GET | `{"count": n}`, same visibility rules. Cheap: polled. |
| `/api/v1/notifications/<id>/read/` | POST | Sets `read_at` if empty; returns the notification. 404 for another account's or an invisible one. |
| `/api/v1/notifications/read-all/` | POST | Marks every visible unread notification read. Returns `{"updated": n}`. |

The checked contract also includes `GET` and `PUT /api/v1/notifications/metering-email/<zev_id>/`.
`MeteringAlertEmailSerializer` returns `{"enabled": boolean}` and accepts the same shape
on PUT. Only the authenticated account via `CookieJWTAuthentication` can set
its own choice. Impersonation, participant links, disabled communities and
absence from `managed_zev_ids` give 404, including admins without an explicit
management relationship. Invalid input or enabling with an invalid account
address returns 400 with `invalid_metering_alert_email`. This private preference
and the scan snapshots stay outside the shared community audit stream.

**Serializer `NotificationSerializer`** — `id`, `type`, `audience`, `zev` (id), `zev_name`, `payload`,
`target_type`, `target_id`, `created_at`, `read_at`; all read-only. `zev_name` is shown so that an account in
several communities can tell them apart.

List responses always include `next` and `previous`, with `null` when there is
no page in that direction.

## 6. Async and integration behavior

- Bell rows are written in the request or task that raises the event.
- **Retention** (`privacy/sweep.py`, step `notifications`, `PRIVACY_NOTIFICATION_READ_RETENTION_DAYS` default
  `30`, `PRIVACY_NOTIFICATION_UNREAD_RETENTION_DAYS` default `180`; `0` keeps everything, like the other
  steps). Read rows are deleted when `read_at` is older than the read window; unread rows when `created_at`
  is older than the unread window. The step reports a count and the `privacy.swept` audit event includes it.
- **Backup** (`backups/registry.py`): `notifications.Notification` is in `EXCLUDED_MODELS`: transient events,
  pruned by the sweep, and a restored one would announce something that happened before the backup.
- **ZEV transfer archive**: notifications are per-account and not portable, so they are not part of it.

### 6.1 Missing metering days

Celery Beat runs `notifications.tasks.check_metering_coverage` daily at 08:00
Europe/Zurich. It scans each enabled community in its own transaction and skips
communities without active managers (`manager_accounts`).

**Missing days.** `missing_dates` looks at the 62 days (`LOOKBACK_DAYS`) that end
three days ago, but not before the community's start. That leaves two full
upload days (`GRACE_DAYS`) and still covers a whole month delivered late in the
next one. Only days when a point is assigned to a
`Participant.objects.for_billing_period` holder count, within both the assignment
and the holder's validity. One accepted reading covers its Swiss civil date,
whatever its direction, value or interval. Partial days raise no alert.

**Awaiting delivery.** Communities import daily, weekly or monthly, so a day
without readings is not a gap until its data was due. `reportable_gaps` splits
the missing days at the last day on which any assigned point has a reading.

- Up to that day the data was delivered, so a point without readings has a gap.
- Later days are pending. Once the oldest is 45 days old (`PENDING_DAYS`), all
  pending days are reported as an overdue delivery. A monthly import up to the
  14th of the next month therefore stays quiet. The cost is that a complete
  standstill is also reported only after 45 days.
- Points delivered on different schedules can still raise an alert per delivery.

**New gaps.** `has_new_gap` notifies when a point has a missing day that was not
in the previous snapshot and does not continue the day before. A continuing
outage, a correction, reading the notice or its expiry repeats nothing. Overdue
days are stored under `undelivered` instead of the points, so a point that is
still missing once the delivery arrives raises its own alert.

`MeteringAlertState` holds one row per manager and community:

| Field | Type | Default | Notes |
|---|---|---|---|
| `zev`, `recipient` | FK, cascade | | unique together |
| `gaps` | JSON | `{}` | last snapshot: point UUID or `undelivered` to sorted ISO dates |
| `email_key` | char(64) | `""` | empty without consent, otherwise the SHA-256 of account ID and address |

The key ties consent to the address in use, so a changed address turns email off
until the manager opts in again. It does not depend on `SECRET_KEY`, which may be
rotated at any time (ADR 0021). A new manager gets one summary of the current
window. The scan deletes the rows of departed or inactive managers, so a returning
manager opts in again. Backups and transfers exclude the model, consent included.

**Consistency.** The scan locks the community (`select_for_update(no_key=True)`),
as does the preference endpoint. `record_manager_event` writes the bell row in the
same transaction as the snapshot, so a failed write leaves the snapshot unchanged
and the next scan tries again. A failed community is logged with its ID and
exception class, reported through [job alerts](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
and does not stop the others.

**Email.** With consent, `notifications.tasks.send_metering_alert` runs after
commit, separate from the scan so that a slow mail server delays no other
community. `notifications.emails.deliver_metering_alert` rechecks access, consent,
address and that the notice is still current. It sends one plain-text message in
the community's invoice language, with dates in the configured short format and a
`FRONTEND_URL` link. The text and logs never contain names, meter IDs or
addresses. Delivery is attempted once: a failure is logged and the bell remains.

## 7. Frontend

### 7.1 NotificationBell

**File:** `frontend/src/components/NotificationBell.tsx`, owned by `Layout.tsx`.

- Above 768px, the bell sits at the right of the `PageHeader` scope row, including a plain community or platform label. Pages without that row use a dedicated bell row. At 768px and below it sits in the sticky app bar.
- Count: `useQuery({ queryKey: queryKeys.notifications.unreadCount(), queryFn: fetchUnreadNotificationCount, refetchInterval: 60_000, refetchIntervalInBackground: false })`.
- The unread badge uses `--danger-700` fill and `--surface-card` counter text.
- Panel: a popover with dialog semantics. Moving focus out or clicking outside closes it. Escape
  closes it and returns focus to the bell. Opening it returns to page one with
  both read and unread rows, and refreshes the count.
  `queryKeys.notifications.list(page, unreadOnly)` separates the one-based
  pages and filters. Populated, successfully loaded pages refresh every minute.
  Above 20 rows, show `TablePaginationFooter` and **Unread only**. Filtering
  requests `unread=true` from page one. Keep the checkbox while filtering.
  Page turns retain the count and focus the heading. A 401, 403 or 404 clears
  the page. An empty or missing (404) later page returns to page one with
  the same filter. If a refresh removes or disables the focused control,
  focus moves to the heading.
  Each row shows text and time. Show the community for managers and on pages spanning
  multiple communities. Activating an unread row marks it read and follows its target, when present.
  Read rows without targets are static. Unknown types use a neutral fallback.
- Show “Mark all as read” only with unread items. Move focus to the heading on
  activation or if polling removes the focused button. Announce failures and
  leave the action available. Success cancels outstanding list queries and
  resets to the unfiltered first page. Failure preserves the page and filter.
- Offer Retry if loading fails or an empty result conflicts with the unread count.
  Retain cached rows with a warning on transient refresh failure. Retry focuses the heading
  and refreshes the count and list. Show “Nothing new” only after a successful,
  settled empty result with no unread items.
- Marking items read invalidates the count and list queries. After marking
  all read, refresh only the count and unfiltered first page.
- On a narrow viewport the panel is full-width under the header.

### 7.2 Rendering and links

`frontend/src/lib/notifications.ts` holds `notificationText(t, notification, settings?)` (key
`notifications.types.<type>` with the payload as interpolation values; `period_start`, `period_end`,
`first_day` and `last_day` follow the platform's short date format when they hold a date, so `null`
stays `null`) and `notificationLink(notification)`:

| `target_type` | Link |
|---|---|
| `invoice` | `/billing/invoices/<id>` for managers and `/me/documents` for participants, even if the payload has no `document_id` |
| `document` | `/me/documents` |
| `metering_point` | `/me/metering-points` |
| `import_log` | `/metering/imports?zev=<id>&import=<log>` for a manager import outcome whose target ID matches the payload. Only open the protocol within that community. |
| `period` | `/billing/invoices?zev=<id>&period_start=<start>&period_end=<end>` for a manager generation outcome with valid ordered dates. Preserve historical intervals from the community start onward. |
| `data_quality` | `/metering/quality?zev=<id>&period_start=<start>&period_end=<end>` for a valid manager gap snapshot. [Select community before mounting](2026-03-community-and-access.md) and consume the ZEV parameter. |

Manager links recheck membership and community status before mounting the page.
The saved preference stays unchanged. Missing or disabled communities, lost
management access and invoice periods before community start return home with
a notice. A failed check offers retry. The resolved history entry rechecks
the source on reload. A manual switch supersedes it.
Opening a delivery refreshes the personal inbox even on the same page. Bell
navigation and actions on the retry screen focus the destination heading or
main unless a dialog or another page control already took focus.

An unknown `type` (for example a newer server) renders `notifications.types.unknown` and no link.
Strings live in all four locale files (`de`, `en`, `fr`, `it`) under `notifications.*`.

### TypeScript types

The client uses generated query and response types. `NotificationAudience`
and `NotificationPayload` come from the generated `Notification` type. Payload
values are strings, numbers or null. The wire field `type` remains a string so
a new server event can reach the fallback. `NotificationType` lists the keys
this UI knows how to render (§4.2).

### API client functions

**File:** `frontend/src/lib/api/notifications.ts`

| Function | Method | Endpoint |
|---|---|---|
| `fetchMeteringAlertEmail(zev)`, `updateMeteringAlertEmail(zev, body)` | GET, PUT | `/notifications/metering-email/<zev_id>/` |
| `fetchNotifications(params)` | GET | `/notifications/` |
| `fetchUnreadNotificationCount()` | GET | `/notifications/unread-count/` |
| `markNotificationRead(id)` | POST | `/notifications/<id>/read/` |
| `markAllNotificationsRead(zevId?)` | POST | `/notifications/read-all/` |

## 8. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| A notification leaks data after access ends | High | Visibility decided at read time (§3), one queryset function, tested per role and per ended link |
| Notification failure breaks a business action | High | `notify()` swallows and logs; runs in `on_commit` |
| Pile-up from frequent syncs | Medium | Coalescing per metering point per day; retention |
| Polling load | Low | One count request per minute per visible tab, plus a list request while a populated, healthy panel is open |
| Personal data in payloads | Medium | Registry whitelists payload keys; ids and counts only |
| A new model forgotten in backup coverage | Low | `backups` coverage test fails until it is registered (done in this change) |

## 9. Test plan

### Backend — `notifications/`

- `test_metering_alerts.py` replays daily, weekly and monthly deliveries with complete, absent and
  overdue meters. It also covers grace, DST, validity, query count, manager selection, revocation,
  opt-in, address and key changes, coalescing, concurrent scans on PostgreSQL, rollback, operator
  alerts, email redaction and French delivery in the community’s invoice language.
- `test_visibility.py`: a manager sees manager notices of their ZEV and not of another; a viewer does not;
  a participant sees their own and not a colleague's; an ended participant link hides older notices and a
  restored one shows them again; a revoked grant hides; a disabled ZEV hides; a manager-and-participant
  account sees each audience only through the matching access; unread count follows the same rules.
- `test_service.py`: unknown type and payload key raise; `on_commit` (nothing on rollback); a failing write
  does not raise into the caller; "once" dedupe; coalescing updates an unread row and starts a new one
  after it was read; `exclude`; disabled ZEV notifies nobody; participants without an account get nothing.
- `test_api.py`: OpenAPI responses for all four endpoints, list pagination, `unread`, `zev` filter, unread count, mark read (own, other account's →
  404, invisible → 404), read all, unauthenticated 401.
- `test_producers.py`: `invoice.sent` on first delivery only, not on resend, not for a draft; `invoice.paid`
  from mark-paid and from the closing partial payment; `metering.data` per point, per day, only for
  participants whose assignment overlaps, including a regression for reversed dates.
  An import excludes its uploader. The tests distinguish `import.failed` from
  `import.finished`, cover task success and abort, and check that transfers notify nobody.
- `privacy/test_sweep.py`: the notification step (windows, `0` off, idempotent, dry run).
- `backups/test_archive.py` coverage tests keep passing with the model excluded.

### Frontend

- `tests/notification-bell.test.ts`: badge count and accessible name, empty state, mark read and navigate,
  no second mark for a read one, mark all read, community names, Escape, pagination,
  filter reset and retry focus.
- `tests/api-notifications.test.ts` checks the query string with `unread` true, false and omitted.
- `tests/notifications.test.ts`, `tests/route-guard-matrix.test.ts`: translation keys, payloads, date formats,
  French metering alerts and document titles, unknown type fallback,
  links, community switching, denied targets and the retry when communities fail to load.
- `tests/sign-in-destination.test.ts`: a signed-out alert link opens the right community and dates
  after password and OAuth sign-in without saving the community as the account preference.
  Document and Teams links survive sign-in, including second-factor, passkey
  and OAuth error paths. Explicit logout drops the destination.
- `screenshots/notification-navigation.spec.ts` checks invoice scope on reload
  and opening a new delivery while already in My documents.
- `tests/metering-alert-preference.test.ts`, `tests/api-notifications.test.ts` and
  `screenshots/metering-gaps.spec.ts`: loading, saving and failed preference requests, and the layout.
- `screenshots/notification-bell-layout.spec.ts`: wrapped scope alignment, desktop and mobile
  placement, paging at 400px, mouse and keyboard access, and panel dismissal on Tab and Escape.
- `npm run lint`, `lint:style`, hex sweep, `test:unit`, `build`; screenshots at desktop and ~400px.

### Acceptance criteria

- [ ] A participant with an account sees a notification when an invoice is sent, when it is paid, and when
      new readings arrive for their metering point (one per point per day).
- [ ] Managers see import and invoice-generation outcomes; the uploader is not told of their own import.
- [ ] After a participant link ends, or a grant is revoked, their notifications stop appearing.
- [ ] No notification carries an amount, name or email address.
- [ ] A failure to write a notification never fails the action that raised it.
- [ ] Read notifications are removed after 30 days and unread after 180 by the daily sweep.
- [ ] Strings exist in `de`, `en`, `fr`, `it`; the bell works at ~400px.
