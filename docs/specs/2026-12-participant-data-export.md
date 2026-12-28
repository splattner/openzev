# Participant data ZIP

- Spec ID: SPEC-2026-12-participant-data-export
- Status: Completed
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-12-12
- Related issue: [#794](https://github.com/splattner/openzev/issues/794)
- Related ADRs: 0017, 0026, 0027, 0028, 0045, [0050](../adr/0050-participant-data-export.md)
- Impacted areas: backend, async jobs, frontend, docs

## 1. Outcome and scope

An operator can prepare a response for one membership, including an ended
one until [anonymisation](2026-12-participant-retention.md). Never expand
through a party, account, address, building or shared meter. Self-service,
bulk export, restore, login data, live sources,
supplementary sources and quarantined readings are excluded.

## 2. Permissions and lifecycle

| Job | Current access required for creation, generation, publication, list, status and download |
| --- | --- |
| Annual statements | Readable ZEV, including viewers |
| Participant data | Active admin or current manager of an enabled ZEV by grant or dated role |

Only the requester may read a job. Apply [ADR 0017](../adr/0017-async-export-jobs.md)
and recheck requester and binding before rendering and publication. Discard
unpublished files. Missing expiry on a completed participant job means expired.
Community restore refuses active jobs. Keep media private at every proxy and
storage layer. The debug media handler denies `exports/`.

Migration `exports.0002_participant_data` adds the type, `error_code`,
`redacted_count` and nullable indexed `participant` FK (`SET_NULL`). Annual
jobs leave the FK empty. For participant jobs the FK must match the sole
canonical UUID in params. Membership, party and job must share a ZEV.
Filter out archived memberships before applying the list limit, even for admins.

### Interaction with anonymisation

- After parsing the ID, lock the participant row through job creation or reuse.
  Recheck requester access after waiting. The worker checks the binding
  before rendering and reads only an eligible participant in its snapshot.
- Render and save without holding the participant lock. Reacquire it in a
  short transaction, recheck authority and publish only if still running.
  Discard a late file. Redelivery can only claim a queued job.
- Under the same membership lock, anonymisation fails queued and running
  personal jobs with `access_lost` and brings future expiry times on completed
  jobs forward to `anonymized_at`. Keep job rows. Delete the expired artifacts
  for this membership after commit. If storage fails, keep the file reference
  for the normal expiry sweep. Rollback preserves the jobs and files.
  Other memberships and annual statements are unaffected.
- After waiting for the membership lock, recheck the authenticated requester's
  session or key and current authority before opening the file. Revocation
  applies even before the privileged MFA cutover. A rejected request cannot
  record a successful handover.
- Hold the membership lock through opening the file and auditing the download
  start. Release it before streaming. Anonymisation cannot recall a transfer
  that has already started or a copy held by a recipient.

## 3. API

Use authenticated `/api/v1/exports/jobs/` endpoints.

- POST `{export_type: "participant_data", zev_id, params: {participant_id}}`
  returns 202 with a new or identical active job. Invalid input returns 400,
  including `code=participant_unavailable` for missing, foreign or archived targets.
  Lost authority returns 403, unknown ZEV 404 and immediate enqueue failure 503.
  [Deferred enqueue failures](2026-03-invoice-lifecycle-and-communication.md)
  are visible on the job.
- GET lists owned jobs newest first. Filter by `export_type`, `zev_id` and
  `participant_id` before `limit` (1–100, default 20, use 1 for latest).
  Malformed UUID filters return 400.
- GET `{id}/` returns the shared job fields plus `error_code` and
  `redacted_count` for participant jobs. Success counts one membership,
  `omitted_count` files and no omitted participant IDs. Known failure codes
  are `overlap`, `invalid_reading`, `size_limit`, `access_lost` and
  `participant_unavailable`. Otherwise the code is empty.
- GET `{id}/download/` streams `participant-data-{participant_id}.zip`.
  Other owners, broken bindings and incomplete downloads return 404, lost
  authority 403 and unavailable or expired files 410. Successful GETs use
  `Cache-Control: private, no-store`. Archived memberships have a broken
  binding, so even an authorised requester gets 404 on a saved job URL.

Audit `participant_data_export.created`, `.completed`, `.failed` and
`.downloaded` on `exports.ExportJob` in category `participant`. Creation and
download identify the membership. Completion counts omissions and redactions.
GET requires a successful audit write before streaming. HEAD emits no event.

## 4. Archive

Read in one outer transaction with PostgreSQL repeatable read. Stream readings
and large tables to a spooled ZIP. Buffer bounded assignment and document rows.

| Limit | Result if exceeded |
| --- | --- |
| 16 MiB per PDF | Omit that original |
| 256 MiB uncompressed, 500 assignments, 1,000 file attempts or deliveries, 100,000 rows per array | Fail without a partial ZIP |
| 65,536 membership note characters or 16,384 characters per stored recipient snapshot | Fail before fetching that field |

### Format version 1

All metadata uses UTF-8 JSON and Django's date, decimal and UUID encoding.
The following names except `readings.csv` have a `.json` extension. Emit
empty arrays and the CSV header when no records match.

| Entry | Selection and fields |
| --- | --- |
| `manifest` | Object with `format_version`, `exported_at`, `participant_id`, `zev_id`, row `counts` per array and CSV, `omissions`, `redactions` and a `readings` scope and timezone note. |
| `participant` | Object with `id`, `zev_id`, `kind`, `title`, `first_name`, `last_name`, `organisation_name`, `name_addition`, `email`, `phone`, `address_line1`, `address_line2`, `postal_code`, `city`, `valid_from`, `valid_to`, `allocation_weight`, membership `notes`, `created_at`, `updated_at` and boolean `account_linked`. |
| `assignments` | Membership assignments to same-ZEV meters with `id`, `metering_point_id`, exact inclusive `valid_from`, nullable `valid_to`, `allocation_mode`, `created_at`, `updated_at`. Preserve every return to the same meter. |
| `metering_points` | Once per assigned meter with `id`, `meter_id`, `secondary_meter_id`, `meter_type`, `is_active`, `has_behind_meter_generation`. Exclude descriptions and building data. |
| `readings.csv` | `assignment_id,id,metering_point_id,timestamp,energy_kwh,direction,resolution` from committed readings. No source identifiers or user-controlled text columns. |
| `invoices` | Same-ZEV membership invoices in all states. Include ID, number, period, status, energy totals, local sales, subtotal, VAT and base, pass-through, embedded tax, rounding and due rounding, total, credit applied and amount due, PDF status, sent, approved, invoice, due, creation and update dates, filtered `recipient` and `pdf`. |
| `invoice_items` | Scoped invoice lines with `id`, `invoice_id`, `item_type`, `tariff_category`, `description`, `quantity_kwh`, `unit`, `unit_price_chf`, `total_chf`, `sort_order`. |
| `payments` | Scoped invoice payments with `id`, `invoice_id`, `amount_chf`, `paid_on`, `source`, `created_at`. |
| `bank_payments` | [Bank payments](2026-12-bank-reconciliation-camt054.md) booked on a scoped invoice or carrying the reference of one, reversed ones included. Fields `id`, `booked_on`, `value_date`, `amount`, `currency`, `is_reversal`, `reference`, `status`, `created_at`, `debtor_name`, `remittance`. Only include a reference belonging to a scoped invoice. The last two fields are null unless the nonempty payer name matches the participant, ignoring case, word order and an optional personal title. Repeated words count. Withhold both fields when a known reference candidate or a reference in the text is outside the membership. |
| `credits` | Same membership and ZEV. Require any linked source invoice to be in scope. Include ID, number, kind, source invoice ID, amount, rounding, VAT mode, rate, VAT, embedded tax, refund amount and date, PDF status, creation time and `pdf`. |
| `credit_applications` | Both credit and invoice in scope. Include `id`, `credit_id`, `invoice_id`, `amount_chf`, `released_at`, `created_at`. |
| `email_logs` | Scoped invoice AND a nonempty recipient matching the current or that invoice's frozen email after trimming and case folding. Include `id`, `invoice_id`, `recipient`, `status`, `sent_at`, `created_at`. |
| `contracts` | All same-ZEV membership issues in version order with `id`, `version`, `document_number`, `language`, `rendered_on`, `issued_at`, `pdf`. |
| `documents` | Same-ZEV membership deliveries including superseded versions. Include `id`, `kind`, `document_number`, `period_start`, `period_end`, `invoice_id`, `contract_issue_id`, `delivered_at`, `superseded_at`, `withdrawn_at`, `pdf`. Skip contradictory invoice, contract or credit-number links. |
| `audit_events` | Same ZEV, exact `target_type=zev.Participant` and `target_id` equal to this membership UUID. Include only `id`, `created_at`, `action_category`, `action_type`, `status`, `target_type`, `target_id`. |

Read each personal assignment separately in start-date order. Intersect
its dates with membership validity. Select interval starts from local
midnight through, exclusively, midnight after the final day in Europe/Zurich.
Use UTC timestamps in the CSV, retaining both repeated autumn hours. Fail on
overlap with any other assignment, invalid direction or resolution, a daily
start outside local midnight, or a 15-minute, 30-minute or hourly interval crossing the
upper bound. Exclude gaps and raw community-wide readings.

Exclude party notes, actors, logins, tokens, issuer data, audit payloads,
mail contents and raw errors. Recipient fields allow contact keys except
phone, plus name, as strings up to 254 characters. Legacy contact values
without a party ID are allowed. Null text matching web links, access routes,
openZEV keys or credential patterns, including pasted `#s=` and `#token=`
fragments. Record suppressed fields in `redactions`
as `{section, id, field, reason}` with `possible_link_or_credential`,
`invalid_value`, `unverified_recipient` or `possible_third_party`. Never log the
original value.

Somebody else can pay an invoice. Mark the name and message as
`possible_third_party` unless the payer matches the participant under the
name rules above. For example, “Anna Muster und Beat Muster” does not match
“Anna Muster”. Use the same redaction reason for a reference outside the
membership when one payment covers several participants’ invoices.

### Documents

Store unchanged originals at `{invoices,credits,contracts,documents}/{uuid}.pdf`.
Never render replacements. A delivery may differ from the current invoice.
An active contract reference points to the issue file. Withdrawing a delivery
does not remove a separately issued contract. A withheld or absent file has
`pdf: null` and a `{file, reason}` entry in `omissions`.

| Reason | Rule |
| --- | --- |
| `missing`, `unavailable`, `too_large` | Empty or absent, storage read failure, or individual size limit |
| `invalid` | Unsafe path, missing PDF header or mismatched inbox digest |
| `withdrawn` | Withdrawn delivery, including contract references |
| `unverified_recipient` | Malformed or conflicting billing snapshot |
| `access_link`, `possible_access_link` | Any invoice token including revoked, its delivery, an invoice delivery without a source, or suspicious snapshot text |
| `unverified_origin` | Transferred files, missing billing party ID, operator uploads, unmatched credit copies or missing local delivery receipt |

Billing originals require a matching party UUID and a [local render name](2026-03-invoice-lifecycle-and-communication.md#81-pipeline)
verified against the record UUID and stored bytes. Withhold legacy billing
files without this evidence. File-backed deliveries require a successful
local event for the same ZEV, membership, document and SHA-256. Billing
deliveries additionally require `local_billing_pdf: true` on that event.
Never export the event.

## 5. Operator dialog

The writable participant row menu opens `ParticipantDataExportModal`. Hide the
action on archived rows. Unmount the dialog and abort an outstanding download
if a refresh shows the membership has been archived. Restore
the requester’s latest job on open. Prepare explicitly, then poll by job ID
every 2.5 seconds while pending. Reject mismatched responses and stale
downloads. Show expiry, separate omission and redaction warnings, localized
failure advice and a new preparation action after 410. For failed jobs, link
`overlap` to `/metering/points` and `invalid_reading` to `/metering/chart`.
Neither code identifies the affected meter or dates. Access failures offer
no recovery links. Closing leaves the job
running. Verify identity and review original documents before handover.

## 6. Verification

Cover requester isolation and revocation, annual viewer access, moves and
DST, conflicting records, original bytes, omission reasons, redactions,
resource limits, expiry, recovery, stale downloads and private media routes.
`ParticipantDataTests` covers revocation across requesters, isolation, rollback,
storage retries and delayed rendering. `RetentionLockTests` races creation and
download against anonymisation on PostgreSQL.
