# Feature Spec: Participant document inbox

- Spec ID: SPEC-2026-11-participant-document-inbox
- Status: Implemented (phases 1–6b)
- Scope: Major
- Type: Feature
- Owners: Sebastian Plattner
- Created: 2026-11-05
- Target Release: 1.31.0 (all phases)
- Related Issues: [#862](https://github.com/splattner/openzev/issues/862); see also #761 (parties vs. accounts, shipped), #861 (draft invoices, shipped), #793 (anonymisation), #989 (notification center, shipped)
- Related ADRs: [ADR 0045](../adr/0045-delivered-documents-are-immutable-and-addressed-to-the-participant.md), [ADR 0037](../adr/0037-issued-invoices-are-corrected-not-deleted.md), [ADR 0027](../adr/0027-per-zev-access-grants.md)
- Impacted Areas: backend | frontend | async jobs | docs

### Increments

| # | Delivered | PRs |
|---|---|---|
| 0 | This spec and ADR 0045 | — |
| 1 | `inbox` app: model, `deliver()` service, scoping, read and outbox API, backups (incl. per-ZEV restore), ZEV purge, audit | — |
| 1b | Transfer archive format 11 (`delivered_documents`) | stacked on #1206 |
| 2 | Producers: invoice sent, explicit contract delivery, backfill command | stacked on #1207 |
| 3 | Operator documents (upload, withdraw), issued annual statement / financial summary / tariff overview | #1209, stacked on #1208 |
| 4 | Frontend: participant *My documents* page, manager *Delivered documents* tab, upload and issue dialogs, deliver-contract action; `deliver-contract` also by participant; demo seed | stacked on #1209 |
| 5 | Links and the bell: the public invoice PDF serves the delivered snapshot, `{inbox_url}` in the invoice email, `invoice.sent` carries `document_id`, new `document.delivered` notification | stacked on #1210 |
| 5b | Email for documents: opt-in `notify` on upload, issue and deliver-contract (checkbox on upload and issue), `document_delivered` template | stacked on #1213 |
| 6a | Credit notes: kind `credit_note`, delivered when the credit note's PDF first exists, backfill, bell | stacked on #1214 |
| 6b | Cut-over: participants lose the live invoice, credit note and report endpoints; *Annual statement* reads the inbox, there is no *My invoices* page or dashboard invoice list any more (*My documents* shows invoices and credit notes), and their rows carry live figures | stacked on #1215 |

Each increment is its own PR and can ship alone. Phases 1–6a add; only phase 6b removes anything.

---

## 1. Problem and outcome

A participant reaches their documents through four unrelated paths, each with its own access rule:

- invoices through the live, ZEV-scoped `InvoiceViewSet` (sent-only since #861, kept after the link ends since #761, through `participant_visible` and `participant_access_survives_end` in `ZevScopedQuerySetMixin`);
- the annual statement, financial summary and tariff overview, rendered on demand from current data (`AnnualStatementView`, `FinancialSummaryView`, `TariffOverviewView`);
- the participation contract, stored as a fixed PDF in `ContractIssue`;
- the login-free invoice link (`InvoiceAccessToken`, the QR on the invoice).

Two consequences:

1. **There is nowhere for a document the operator wants to hand over**: the ZEV rules, a letter announcing a tariff change, minutes of a landowners' meeting.
2. **What a participant downloads later is not guaranteed to be what they received.** `Invoice.pdf_file` is cleared on approval and re-rendered by `save_invoice_pdf`, which the `generate-pdf` action runs at any status; the statement and summary re-render from current data on every download.

The access rules also differ by endpoint, so every new participant-visible resource needs its own exception in the scoping mixin.

**Outcome:** a per-participant **document inbox**: a list of documents that were actually delivered, each held as a fixed file. Two rules replace the per-endpoint exceptions:

- **Live data** (metering, dashboard, current tariffs) follows the participant link and ends at `valid_to`.
- **The inbox** holds what was delivered. Whoever is linked to that participant row can read it, with no end date, even after the ZEV is disabled.

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Model | `inbox.DeliveredDocument`, one row per participant and delivered document |
| Service | `inbox.services.deliver()`, `supersede()`, `withdraw()`: the only writers |
| API | participant list / detail / download; manager outbox (same endpoints, wider scope); operator upload and withdraw; statement, summary and tariff-overview issue actions |
| Producers | invoice sent (`mark_invoice_sent`, `record_email_delivery`); invoice cancelled / replaced; explicit contract delivery |
| Public link | the login-free invoice page prefers the delivered PDF (§5.4) |
| Notifications | `invoice.sent` links to the inbox entry; new `document.delivered` for every other kind; opt-in email for documents (increment 5b) |
| Backfill | idempotent command that creates entries for invoices already sent and credit notes already issued |
| Backup, transfer | the model and its files are covered by both archives |
| Audit | delivery, supersession and withdrawal events |
| Frontend | participant *Documents* page, manager outbox, operator upload, issue dialogs |
| Cut-over | remove participant access to the live invoice and report endpoints (phase 6) |
| Docs | user guide, baseline specs |

### Out of scope

- Two-way messaging or replies from participants.
- Documents addressed to accounts rather than participants (platform notices from an admin).
- **Read receipts.** Decided: not built. `delivered_at` is the only fact stored. See §8.
- Per-ZEV or per-participant storage quotas, running an antivirus service, and file types other than PDF.
- Automatic issue of annual statements at year end. Decided: the operator issues them explicitly (§4.1, §5.3).
- Anonymisation itself (#793). This spec states what the inbox needs from it (§6.3).
- Retrofitting the notification visibility rule for documents (§3, last paragraph).

## 3. Actors, permissions, and ZEV scope

| Actor | Capability |
|---|---|
| `admin` | Everything below, for every ZEV |
| manager grant (ADR 0027) | Reads the outbox of managed ZEVs; uploads, issues, delivers contracts, withdraws operator documents |
| viewer grant | Reads the outbox of viewable ZEVs; no writes |
| participant link | Reads the entries of every participant row linked to the account, with no `valid_to` condition and regardless of a disabled ZEV; downloads them |
| no account | Nothing, and nothing is lost: entries are addressed to the participant row and become visible when an account is linked |

**Scoping.** `DocumentViewSet` uses `ZevScopedQuerySetMixin` with `zev_lookup = "zev"`, `participant_path = "participant"` and `participant_access_survives_end = True`. One new mixin attribute is needed, `participant_survives_disabled_zev = False` by default, set to `True` here: `_participant_q` then omits `_not_disabled_q()`. The change is additive and every other viewset keeps today's behaviour. Writes use the existing managed-ZEV narrowing, so a participant or viewer reaches no write action (404 before view code runs).

**What a participant sees.** Rows where `participant__user` is the account, `withdrawn_at` is null. Superseded rows stay visible, marked as superseded, with the replacement linked. Managers and admins also see withdrawn rows, marked as such.

**An account linked to several participant rows** sees the union. Rows carry `zev` and `participant` so the UI can group.

**Relinking.** The inbox belongs to the participant row, not the account. Linking a different account to a row (`link_account`) therefore gives that account the row's history. This is intended (the row *is* the relationship) and is audited by the existing link events; see §8.

**Notifications.** The notification center (SPEC-2026-11-notification-center §3) hides participant notices once the link ends. This spec does **not** change that: a notification is an event for current members, the inbox is the durable record. The §3 bullet "Document inbox (#862). Not built" of that spec is updated to say so when phase 5 lands.

**Frontend.** Participant route `/me/documents` (the participant pages all live under `/me/`) inside `ProtectedRoute`; manager outbox is a tab of the existing invoices hub (§7.2). No change to role gating.

## 4. Data model

New Django app `inbox` (`backend/inbox/`, registered in `INSTALLED_APPS`). One model; documents are immutable once delivered. Only `superseded_*` and `withdrawn_*` ever change.

### 4.1 `DeliveredDocument`

**Model:** `inbox.models.DeliveredDocument`

| Field | Type | Default | Constraints / Notes |
|---|---|---|---|
| `id` | `UUIDField` | `uuid4` | PK |
| `zev` | `FK(zev.Zev, CASCADE)` | — | `related_name="delivered_documents"`. Denormalised copy of `participant.zev`, set in `save()` as `ContractIssue.save` does. `CASCADE`, unlike `ContractIssue.zev`: once the ZEV is purged nobody is left who could reach the document, and the purge erases what is under a ZEV (§4.2) |
| `participant` | `FK(zev.Participant, SET_NULL)` | — | `null=True`, `related_name="delivered_documents"`. `SET_NULL`, never `CASCADE`: deleting a participant must not delete what was delivered (#793) |
| `kind` | `CharField(32)` | — | `DocumentKind` choices: `invoice`, `contract`, `annual_statement`, `financial_summary`, `tariff_overview`, `credit_note`, `operator` |
| `title` | `CharField(200)` | — | Shown in the list. Invoice: invoice number; contract: document number; statement: localised title with the year; operator: the manager's title |
| `document_number` | `CharField(64)` | `""` | Invoice or contract number; blank otherwise |
| `period_start` / `period_end` | `DateField` | — | `null=True`. Invoice period, statement year (1 Jan – 31 Dec); blank for contract, credit note and operator documents (a credit note sorts under the year it was issued) |
| `file` | `FileField(upload_to=inbox_upload_to, max_length=255)` | `""` | `blank=True`, not null (Django stores an empty `FileField` as `""`). Stored copy; empty only for a contract held by reference, whose bytes stay in `ContractIssue.pdf` |
| `file_name` | `CharField(255)` | `""` | Download name, sanitised with `config.http.sanitize_filename` |
| `content_type` | `CharField(100)` | `"application/pdf"` | |
| `size_bytes` | `PositiveBigIntegerField` | — | |
| `sha256` | `CharField(64)` | — | Of the stored bytes; fixes "this is what was delivered" |
| `invoice` | `FK(invoices.Invoice, SET_NULL)` | — | `null=True`, `related_name="delivered_documents"` |
| `contract_issue` | `FK(invoices.ContractIssue, PROTECT)` | — | `null=True`, `related_name="delivered_documents"`. `PROTECT`: a contract row has no file, so a vanished issue would leave a document with no body |
| `delivered_at` | `DateTimeField` | `timezone.now` | Invoice: its `sent_at` |
| `delivered_by` | `FK(AUTH_USER_MODEL, SET_NULL)` | — | `null=True`; null for system deliveries (invoice email task) |
| `batch_id` | `UUIDField` | — | `null=True`, indexed. Groups the rows of one broadcast upload or one bulk issue |
| `superseded_at` | `DateTimeField` | — | `null=True` |
| `superseded_by` | `FK("self", SET_NULL)` | — | `null=True`, `related_name="supersedes"` |
| `withdrawn_at` | `DateTimeField` | — | `null=True`; operator documents only |
| `withdrawn_by` | `FK(AUTH_USER_MODEL, SET_NULL)` | — | `null=True` |

**Meta:** `ordering = ["-delivered_at", "id"]`; indexes on `(participant, -delivered_at)` and `(zev, kind, -delivered_at)`.

**Constraints:**

- `inbox_document_has_one_body`: `CheckConstraint` — either `kind="contract"` with `contract_issue` not null and `file=""`, or `contract_issue` null and a non-empty `file`. The second branch also holds a contract that arrived through a transfer archive (migration `0002`).
- `inbox_one_per_invoice`: `UniqueConstraint(fields=["invoice"], condition=Q(invoice__isnull=False))`. Delivery is idempotent: a resent email does not add a row.
- `inbox_one_per_credit_note`: `UniqueConstraint(fields=["zev", "document_number"], condition=Q(kind=credit_note))` (migration `0003`). A credit note is keyed by its number, which is unique per ZEV, and carries no foreign key to `Credit`: a document is a fact and survives the row it came from. Delivery is idempotent on it, so re-rendering the credit note's PDF never replaces the delivered copy.
- `inbox_one_per_contract_issue`: `UniqueConstraint(fields=["contract_issue", "participant"], condition=Q(contract_issue__isnull=False))`.
- `inbox_one_current_report`: `UniqueConstraint(fields=["participant", "kind", "period_start", "period_end"], condition=Q(kind__in=[annual_statement, financial_summary, tariff_overview], superseded_at__isnull=True))`. Re-issuing a year, or a tariff overview for the same date, supersedes the earlier one instead of duplicating it. A tariff overview's period is the single day its prices are valid on (`period_start == period_end`), so overviews for different dates stay current side by side. `deliver()` fills in the delivery date when an overview is given no period, and so does the transfer-archive import. Migration `0004` dated the existing overviews by their delivery day (they showed that day's prices).

**Why a copy for invoices and reports, a reference for contracts.** The invoice PDF is not stable: `approve_invoice` clears it, `generate-pdf` and the email task re-render it. The inbox therefore stores its own copy of the bytes that were delivered (for an emailed invoice, the exact attachment). `ContractIssue` is already an immutable snapshot (`BinaryField`, versioned), so a second copy would only be able to disagree with it.

**Methods.**

- `is_current` — `superseded_at is None and withdrawn_at is None`.
- `open_file()` — returns a binary file object: `file.open("rb")` or `io.BytesIO(contract_issue.pdf)`.

**Serializer:** `DeliveredDocumentSerializer` — fields `id, zev, zev_name, participant, participant_name, kind, title, document_number, period_start, period_end, file_name, size_bytes, sha256, delivered_at, delivered_by_name, superseded_at, superseded_by, withdrawn_at, batch_id, invoice, contract_issue`. All read-only, plus `invoice_status` (the source invoice's raw status, `null` for other kinds, so a cancelled invoice reads as cancelled) and, since phase 6b, the live figures `invoice_figures` and `credit_figures` (below). A participant only ever receives their own rows, so `participant_name` is their own name.

### 4.2 Retention and storage

Files are archival records: they are not touched by the privacy sweep, and the privacy-sweep spec stays unchanged. A ZEV purge (`zev.purge.purge_zev`) deletes the rows by cascade and, after commit, the stored files of those rows (a file shared by a broadcast is deleted once); `deleted_counts` gains `delivered_documents`. Storage is `MEDIA_ROOT/inbox/documents/<zev_id>/<uuid>.pdf`, never served from a media URL; every download goes through the API (§5.1). A broadcast upload writes **one** file and N rows pointing at it, so a deletion of a row never deletes a file another row still uses: `inbox.services.remove_file_if_unreferenced()` checks references first.

## 5. API contracts

Router `/api/v1/inbox/`, registered in `config/urls.py`. Its application
operations are covered by the [checked OpenAPI contract](../../backend/openapi.yaml)
([ADR 0056](../adr/0056-generate-api-contract-from-drf.md)).

### 5.1 Read: participant inbox and manager outbox

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/inbox/documents/` | GET | `IsAuthenticated` + scoping | Paginated list. Filters: `kind` (repeatable or comma-separated), `participant_id`, `zev_id`, `year` (`period_start` year or, if there is no period, `delivered_at` year), `include_superseded` (default true), `include_withdrawn` (default false, management access only). Ordered newest first |
| `/api/v1/inbox/documents/{id}/` | GET | same | Detail |
| `/api/v1/inbox/documents/{id}/file/` | GET | same | `FileResponse`, `Content-Type: application/pdf`, `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`. 404 when out of scope or withdrawn (for participants). Downloads are **not** audited: that would be the read receipt decided against in §8 |

Page-number pagination defaults to 50 rows. Responses always include `next` and
`previous`, with `null` when there is no page in that direction. Participant access follows
`participant__user` on the delivered document. The inbox queries those rows
directly without combining the invoice, contract and report tables.

### 5.2 Write: operator documents

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/inbox/documents/` | POST (`multipart/form-data`) | manager of `zev` | Deliver an operator document. Fields: `zev` (required), `title` (required, ≤200), `file` (required), `audience` (`all` \| `selected`, default `all`), `participant_ids` (required when `selected`), `notify` (boolean, default `false`: also email the participants, §6.5) |
| `/api/v1/inbox/documents/{id}/withdraw/` | POST | manager of the row's ZEV | Sets `withdrawn_at` / `withdrawn_by` on an `operator` row and answers 200 with the document; any other kind → 400. Idempotent. A participant, a viewer and a manager of another ZEV get 404; a disabled ZEV refuses a manager (400) but not an admin |

Validation for `POST`:

- For `create`, append `InboxUploadThrottle` to the existing API key throttle. Count attempts per account across ZEVs and API keys, by default six per minute (`INBOX_UPLOAD_THROTTLE_RATE`). On exhaustion return 429 `throttled` before parsing. Reads and other actions keep their existing budgets.
- After `manageable_zev`, `inbox.uploads.validated_upload` requires a final `.pdf` suffix (case-insensitive) and a nonempty file within `INBOX_MAX_UPLOAD_BYTES` (default 10 MiB). Read at most that limit plus one byte, check against the uploaded size and require the PDF signature at byte zero. Ignore client MIME. Store the checked bytes once under a generated name, with the sanitised download name and server-set PDF content type.
- Before storage, run `inbox/pdf_check.py` once per upload with isolated Python, empty environment, bytes on stdin and discarded output. Require a PDF 1.0–1.7 or 2.0 header, final `%%EOF` with only trailing whitespace, strict pypdf parsing, an unencrypted catalog, page tree matching its count (1–500), numeric media boxes and stream references for non-null page contents. Follow reachable dictionaries and arrays from the trailer. Check references again when used in a different context. Resource, glyph, role and destination names are arbitrary. Inspect their values and allow page destinations as arrays or dictionaries with `/D`. Permit an empty `/AcroForm` field array, but reject fields, widgets, XFA, scripts, embedded files, external streams, multimedia and active actions. Permit initial page destinations, direct page jumps and absolute HTTP(S) and mail links. Named viewer commands are unsupported. Do not render pages, follow links or decode image data for inspection.
- The reader has a 160 MiB address-space limit, three CPU seconds (hard stop at four), a six-second wall timeout and disabled core dumps. Limit the trailer size and cross-reference stream entries to 50,000, page tree entries to 2,000, page dictionary copies and graph traversal (including scalar values) to 250,000 entries each, and pypdf decoding work to 32 MiB per stream. Reject on parser error or resource exhaustion.
- An optional local scan follows structural validation ([ADR 0072](../adr/0072-check-operator-pdfs-before-delivery.md)). After checking the file, refresh the caller's write access, repeat `manageable_zev` and resolve the recipients. No validation failure writes a blob or delivery, emits a delivery audit event or announces the document.
- A PDF rejection returns 400 with `file: [detail]`, `detail` and `code` (`inbox_pdf_invalid` for unreadable files or an invalid extension, `inbox_pdf_unsupported` for excluded features or encryption, `inbox_pdf_too_large`, `inbox_pdf_limits` for page, complexity or CPU limits, or `inbox_pdf_blocked` for a detection). Checker startup failures, unexpected exits, wall timeouts and scan errors return 503 `inbox_check_unavailable`. Log detections and outages as fixed events. Responses and application logs omit filenames, parser diagnostics and scanner replies.
- `audience="all"`: one row for every **person** in the ZEV whose link is current **now** (`live_participant_q`, excluding anonymised memberships). A person who holds several participant rows (a flat and a parking space) has one account and one inbox, so `issuing.one_per_person` keeps the first row, in the participants' usual order, for each linked user; rows without a linked account are kept, because nothing says two of them are the same person. `selected` is reduced the same way, and `delivered` counts the rows written. No participant to deliver to → 400 on `audience`. A participant who joins later gets nothing (same rule as notification recipients).
- `selected`: the server requires at least one `participant_ids` value. Repeat the multipart field for additional recipients. Each ID must belong to a non-anonymised participant in `zev`. Otherwise the API returns a 400 field error. The field is optional in the snapshot because `all` needs no IDs.
- The ZEV must not be disabled (`assert_zev_not_disabled`).
- Response `201`: `{ batch_id, delivered: <n>, without_account: <m>, emailed: <e>, without_email: <w>, email_queue_unconfirmed: [<document UUID>, ...], email_queue_skipped: [<document UUID>, ...], documents: [...] }`. `without_account` counts rows whose participant has no linked account, so the manager sees "3 of 12 will see this once an account is linked". `emailed` and `without_email` are 0 unless `notify` was set: emails queued, and recipients skipped for want of an address (§6.5). `email_queue_unconfirmed` lists delivered document IDs whose email publication raised. `email_queue_skipped` lists documents whose publication was never attempted after an outage or timeout. Neither counts towards `emailed`. Both lists are empty without `notify`.

#### Deployment and rollback

The Linux images already include pypdf and Python's `resource` module.
Allow local child processes. For synchronous workers, budget up to
`GUNICORN_WORKERS × 160 MiB` for concurrent checkers on top of the web
workers and uploads. DRF's cache-based throttle can allow concurrent bursts.
The bundled fullstack and Compose proxies allow 11 MiB on the exact collection
path to accommodate one default-sized file and multipart fields. Match outer
proxy limits to the upload policy, since Django processes multipart requests
before file validation. No migration or change to existing files,
issued PDFs, restore or transfer is involved.

`INBOX_CLAMD_SOCKET` defaults to empty (no malware scan). To require scanning,
mount a trusted local clamd socket directory in every web replica, grant the
web user access, set the absolute socket path and restart the web processes.
Keep signatures current, restrict scanner logs and temporary storage, disable
external submissions and configure `StreamMaxLength`, file and scan limits to
cover accepted files, with alerts on exceeded limits. The client streams the
bytes using `zINSTREAM` and accepts only a single NUL-terminated `stream: OK`
reply followed by EOF within five seconds. A detection blocks the file.
An unavailable socket, malformed reply or timeout blocks delivery until
the scanner recovers. Clear the setting and restart to disable scanning.
Reverting the release removes the new checks for future uploads only.

### 5.3 Write: issue reports, deliver a contract

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/inbox/issue/annual-statement/` | POST | manager of `zev` | Body `{ zev, year, participant_ids?, notify? }`; omitted `participant_ids` = every participant with a billed invoice that year **that reached them** (`billed_invoices` and `sent_to_participant()`, because the statement is rendered with `sent_only=True` and would otherwise list nothing). Renders with the existing `generate_annual_statement_pdf(..., sent_only=True)` and stores the bytes. Re-issuing a year supersedes the earlier row |
| `/api/v1/inbox/issue/financial-summary/` | POST | manager of `zev` | Same, for producers. `FinancialSummaryView` has no eligibility rule of its own (it renders for whoever is named), so the inbox defines one from what the summary reports: a participant with a billed invoice in the year that carries a `feed_in` item or a `local_energy` item marked `is_local_sale=True`, including zero and negative rates. Legacy local items with no direction still qualify on a negative amount (`issuing.summary_participant_ids`) |
| `/api/v1/inbox/issue/tariff-overview/` | POST | manager of `zev` | Body `{ zev, as_of?, participant_ids?, notify? }`; delivers the tariff overview valid on `as_of` (`YYYY-MM-DD`, year 1900–9998, default today; `scope=valid`) to every current person, or to the named ones (one row per person, as for an upload, §5.2). It is rendered once and every row shares the file. The annual statement and the financial summary are not reduced this way: their content is per participant row. Re-issuing for the same date supersedes each participant's earlier overview for it; other dates stay current |
| `/api/v1/inbox/documents/deliver-contract/` | POST | manager of `zev` | Required body with exactly one of `contract_issue` and `participant`, plus optional `notify`. A `participant` selects their latest issued version. An unknown issue, an issue outside the manager's ZEVs, or a participant without an issued contract returns 404. A stale version returns 409 with a `detail` message. A disabled ZEV refuses a manager (400) and allows an admin. Repeated delivery of the same version returns 200 with `delivered: 0`. The first delivery returns 201 |

**Contracts are delivered explicitly, not on issue.** A `ContractIssue` is minted whenever a manager downloads the contract (`issue_contract_pdf` in the participant `contract` action), including to preview or print it for signing. Delivering at that moment would put a contract into the participant's inbox before the operator has handed it over. (This refines #862, which proposed delivery "when a `ContractIssue` version is issued".)

If supplied on a report request, `participant_ids` must contain at least one ID.
Naming participants of another ZEV or people with nothing to report returns a
400 on `participant_ids`. A year without any eligible recipients returns a 400
with `detail`. Successful report requests return 201 with the shape in §5.2,
including when a new report supersedes one for the same participant, kind
and period. Only a repeat delivery of the same contract version returns 200.

After checking the recipients, annual statement issuing checks the
[community readings](2026-03-metering-import-and-quality.md) once for the
whole year. An invalid split returns HTTP 422 `inconsistent_readings`
without delivering or superseding any document.

Everything is rendered before anything is written, in one transaction: a generator that fails delivers nothing and leaves no file behind. The calls are synchronous; a ZEV with very many participants would be better served by a task, which this spec does not yet need.

### 5.4 Links already sent out

- [Public invoice links](2026-09-participant-invoice-access.md#52-tier-1--the-pdf) prefer the snapshot linked by `DeliveredDocument.invoice`. The invoice file remains a fallback, including for invoices sent before the backfill.
- The invoice email template variable set gains `{inbox_url}`: `{FRONTEND_URL}/me/documents` (`inbox.links.inbox_url`) for a participant with a login, empty otherwise. It points at the list, not at one entry, because the email is rendered before the invoice is delivered, so there is no row to name yet. It is in the field catalogue (`admin.emailTemplates.fields.inboxUrl`), not in the default body: stored templates and the shipped text keep reading as they do. The attachment is unchanged.

**Live figures (phase 6b).** The delivered file is a copy and never changes, but what a participant owes does. So that the pages that used to list live invoices keep their amounts, the serializer reads two read-only objects **from the invoice or credit at request time** and never stores them in the row (the file stays the immutable fact, ADR 0045):

| Field | Present for | Content |
|---|---|---|
| `invoice_figures` | rows with an `invoice` | `{status, due_date, total_chf, credit_applied_chf, amount_due_chf, paid_chf, outstanding_chf, open_data_impact_count}`: money as 2-decimal strings; `paid_chf` is the sum of the invoice's payments, `outstanding_chf` is `amount_due_chf − paid_chf` (`"0.00"` when cancelled); `open_data_impact_count` is how many unresolved reading corrections may have outdated the invoice (the count only: the import evidence stays with managers) |
| `credit_figures` | `credit_note` rows | `{amount_chf, remaining_chf, status, source_invoice_number, applied_to: [{invoice_number, amount_chf}]}`: found by `(zev, credit number)`; `applied_to` lists the applications that were not released; `null` when the credit note no longer exists |

Both are `null` otherwise. The list adds one query for the invoices' payments (`prefetch_related("invoice__payments")`), one for the open corrections (a subquery annotation) and, through `DeliveredDocumentListSerializer`, one for the credit notes of the page, so the query count does not grow with the rows.

### 5.5 Phase 6b: removed for participants

After the cut-over a participant reaches no live invoice, credit note or report. The viewsets have no participant path (`participant_path = None`, "a manager-only resource" in `ZevScopedQuerySetMixin`), which is the existing scoping answer rather than a new rule:

- `GET /api/v1/invoices/invoices/` is an empty list; `/{id}/`, `/{id}/pdf/` and the other detail routes are 404 (the actions that already demand a manager stay 403, `payments/` among them);
- `GET /api/v1/invoices/credits/` is an empty list and `credits/{id}/`, `credits/{id}/pdf/` are 404;
- `GET /api/v1/invoices/invoices/annual-statement/` and `/financial-summary/` answer a participant call with 404 `{"error": "Participant not found."}` (`_is_participant_call` in `views_reports.py`, which replaces `_self_service`): an account that only participates, a participant of the ZEV it names, and a former participant. The tariff overview never had a self-service branch. An account that never took part is still served as a manager (400 without ids, 403 for a ZEV it may not read). The `sent_only` argument of `generate_annual_statement_pdf` stays, for the inbox issuing.

This also holds for a manager who is a participant of another community: that community's invoices are not reachable live, and their own are in their inbox.

Managers and admins keep every route. `participant_visible` and `participant_access_survives_end` stay in `ZevScopedQuerySetMixin` (the inbox uses both); `sent_to_participant()` stays, because the inbox backfill and the annual statement decide by it.

## 6. Async and integration behavior

### 6.1 `inbox.services`

- `deliver(*, participant, kind, title, body=None, stored=None, file_name="", delivered_by=None, batch_id=None, invoice=None, contract_issue=None, period=None, document_number="", delivered_at=None, local_billing_pdf=False) -> (DeliveredDocument, created)`. Give exactly one of `body` (bytes, stored under a server-chosen name) and `stored` (a `StoredFile` from `store_file()`, so a broadcast writes one file for many rows); a contract takes neither and a `contract_issue`. Computes `sha256`, creates the row and records the audit event in one transaction. Idempotent for an invoice and a contract version: the second call returns `(existing, False)`. A report kind with a current row for the period supersedes it. A lost race on a constraint returns the winner.
- `store_file(zev, body, file_name)`, `discard_file(name)`, `remove_file_if_unreferenced(name)`.
- `supersede(old, new, *, user=None)` links two delivered documents. It is idempotent and refuses a self-link. Report re-issuance is handled in `deliver()`: it sets `old.superseded_at`, inserts `new`, then sets `old.superseded_by`; setting the flag first is what lets the `inbox_one_current_report` constraint hold.
- `withdraw(document, by)`.
- `deliver()` writes the file **before** the row and removes it again if the row insert fails, so an orphaned file cannot outlive a failed delivery (the `save_invoice_pdf` pattern). A file passed in as `stored` stays the caller's to discard. Audit events use category `participant` and action types `inbox.document.delivered`, `.superseded` and `.withdrawn`; no new audit category is added, so no audit migration or filter change.

Billing producers record `local_billing_pdf: true` on the delivery event
only for a fresh inbox render or bytes matching a local render name. This
preserves provenance for [participant exports](2026-12-participant-data-export.md)
even after the source file changes.

### 6.2 Producers

| Source | Hook | Behaviour |
|---|---|---|
| Invoice emailed | `workflow.record_email_delivery` when `first_delivery` | `deliver(kind="invoice", body=<the attachment bytes>, delivered_at=sent_at)`. The email task already reads `invoice.pdf_file`; it passes those same bytes. A resent email does not create a row |
| Invoice marked sent by hand | `workflow.mark_invoice_sent` | Delivers `invoice.pdf_file`, or a render from `generate_pdf` when it is missing (not stored on the invoice). If rendering fails the transition still succeeds (the invoice is the deliverable), the failure is audited, and `inbox_backfill` picks it up |
| Invoice cancelled | `cancel_invoice` | A delivered invoice stays in the inbox and shows `cancelled` through `invoice_status`. Invoice corrections follow ADR 0037. Any issued credit note or replacement invoice gets its own inbox entry. Invoice producers do not set `superseded_by` |
| Credit note issued | `invoices.tasks.generate_credit_pdf_task`, after a successful render | `deliver(kind="credit_note", body=<the rendered bytes>, document_number=<credit number>, delivered_at=credit.created_at)` through `inbox.producers.deliver_credit_note`, which never raises. A credit note has no "sent" step: today a participant reads it from the moment it exists, so the first render that succeeds is the delivery. The row is made once (by number); a manager's re-render later does not touch it, and a failed render delivers nothing until a render succeeds. A failed delivery is audited like an invoice's. The participant gets a `document.delivered` notification when the row is new |
| Contract | `POST /inbox/documents/deliver-contract/` | `deliver(kind="contract", contract_issue=...)`; no copy. Title and document number are the contract's document number |
| Reports | `POST /inbox/issue/*` | `deliver(...)` supersedes the previous report of the same kind and year for that participant. A tariff overview supersedes their previous overview for the same date |
| Operator document | `POST /inbox/documents/` | one `deliver` per recipient, same stored file |

The two invoice producers live in `inbox/producers.py` (`deliver_sent_invoice`, which never raises): a failure to deliver is logged, audited as a `FAILED` `inbox.document.delivered` event on the invoice, and never rolls back the workflow transition it hangs off. `record_email_delivery(invoice, sent_at, *, document=None)` takes the attached bytes from the email task (which keeps what it attached), delivers on the first delivery whatever the status has become, and passes `delivered_at=sent_at`; a resend is a no-op. `mark_invoice_sent` delivers the stored PDF, or a render of the invoice from `generate_pdf` when there is none. The render is not stored on the invoice: `pdf_file` stays empty (cleared on approval, generated on request), so marking an invoice as sent changes nothing about the invoice's own PDF.

### 6.3 Interaction with anonymisation (#793)

The [participant retention workflow](2026-12-participant-retention.md) implements these rules.

- Anonymising a participant **leaves the inbox rows and files untouched**: they are the accounting record, as `ContractIssue` already is.
- It unlinks the account (`Participant.user = None`), ending access through
  this membership (`participant__user`). Independently authorised staff keep
  their access. Exclude the row from all and selected deliveries, report
  audiences and new contract deliveries.
- Before a manager delivery or report supersession, lock the recipient and
  recheck its ZEV and `anonymized_at` in the write transaction. A stale audience
  returns 400 on `participant_ids`, leaving the current report in place. For
  individually rendered batches, lock the entire audience in primary-key
  order before storing the first file. Invoice and credit-note producers
  still record accounting events under §6.2.
- `DeliveredDocument.title` for `operator` rows may contain a name; `title` of invoice, contract and report rows does not (it is a number or a localised type and year).
- The response, audit summary and confirmation explain that PDF bytes and operator titles may still carry the participant's name.

### 6.4 Backups, transfer, MCP

- **Backups.** `inbox.DeliveredDocument` is a ZEV-scoped part (`ZevPart("inbox.DeliveredDocument", "zev")`) in `backups/registry.py`, and `("inbox.DeliveredDocument", "file", "zev")` joins the file-field list beside `invoices.Invoice`. The coverage test (`backups/test_archive.py`) fails until both are in place, as intended. The section `delivered_documents` comes after `invoices` and `contract_issues`, which its rows point at. A per-ZEV restore gains the overridable conflict `delivered_document_deleted` (a delivered document the backup lacks would be deleted, as for `contract_issue_deleted`), with the new key in `RestoreConflictKind` and in the four locale files.
- **Transfer archive (increment 1b).** `FORMAT_VERSION` 10 → 11 adds the `delivered_documents` section (`delivered_documents.json` and one `delivered_documents/<id>.pdf` per document; it depends on `participants` only), specified in `2026-08-zev-transfer-archive.md`. Documents arrive as they were (delivery time, supersession, withdrawal), with no account reference and no audit event, and the importer checks each file against its `sha256`. Participants and invoices are remapped by archive id and invoice number. The transfer archive carries no `ContractIssue`, so a contract arrives holding its own file: `inbox_document_has_one_body` allows a document with no issue to carry a file (migration `inbox/0002`). Version 10 archives import unchanged and create no rows; a re-imported ZEV re-derives nothing, because delivery is a fact, not a derivation.
- **MCP.** Decided in phase 6b: nothing moves. The MCP endpoint refuses an account that manages or views nothing (403, `2026-09-mcp-server.md` §5), so a participant never reached `find_invoices` or `explain_invoice`, and both stay manager and viewer tools over the live endpoints, which keep serving managers.

### 6.5 Notifications and email

- `invoice.sent` (exists) gains `document_id` in its payload (absent when the invoice could not be delivered into the inbox), so the bell links to `/me/documents` instead of the live invoice list. It is raised after the inbox delivery for that reason, in both `mark_invoice_sent` and `record_email_delivery`. No second event for the same fact.
- New registry type `document.delivered` (audience `participant`, not mandatory) for `contract`, `annual_statement`, `financial_summary`, `tariff_overview`, `credit_note`, `operator`; payload `{ document_id, kind, title }`; `dedupe_key = f"document.delivered:{document.pk}"`.
- The notification is raised by `inbox.views.delivery_response` for the rows a call wrote (`Delivery.fresh`), so every delivering route announces and an idempotent repeat does not. The bell page link is `/me/documents` for both types.
- **Email for non-invoice documents is opt-in per delivery** (`notify`, default off), link-only and without an attachment. It is queued by `delivery_response` through `inbox.emails.queue_document_emails` for the rows the call wrote (`Delivery.fresh`), once the transaction commits, so a repeated idempotent delivery and a refused one send nothing, and an invoice never goes through it (its own email carries the PDF). A participant with no email address is skipped and counted in `without_email`; one without a login is still emailed, the link then leads to sign-in.
- Queue failures leave the HTTP delivery result intact. Never republish an uncertain job. Continue after an isolated failure, but stop starting jobs after a broker outage or five seconds per batch. Use a dedicated connection with one-second connect and socket timeouts, no connection or publish retries and no result subscription. Report uncertain and skipped recipients separately and warn against repeating delivery. Attempt a failed `inbox.document.emailed` event for each (source `api`, stage `queue`, exception class only, never the address).
- [Operational logs](2026-09-observability-logging-and-metrics.md#4-json-lines-field-contract) identify template fallback, uncertain publication, send errors and failed audit writes by document UUID and exception class. A separate event distinguishes a sent email whose audit write failed. Omit the recipient, title and exception text.
- New `EmailTemplate` key `document_delivered`, variables `{participant_name}`, `{zev_name}`, `{title}`, `{inbox_url}` (`build_document_email_context`, field catalogue `admin.emailTemplates.fields.*`). Like the sign-in mail it is sent to one participant of one ZEV, so the shipped default follows the ZEV's `invoice_language` (`DOCUMENT_EMAIL_DEFAULTS_BY_LANGUAGE`, with `DEFAULT_DOCUMENT_EMAIL_SUBJECT` / `_BODY` as the English default in `EMAIL_TEMPLATE_DEFAULTS`); a saved override replaces every language, and an invalid override falls back to the language default. Admins edit it beside the others, in `TRANSLATED_TEMPLATE_KEYS` for the language note.
- Sent by the Celery task `inbox.tasks.send_document_email_task(document_id)` (`max_retries=3`, 60 s apart). It sends nothing for a document that is gone, withdrawn or superseded, or whose participant has lost the address. Only integer 1 means success. Retry zero (`DocumentEmailNotSent`) and send errors except invalid input (`ValueError`). Other results (`DocumentEmailUnconfirmed`) are uncertain and never retried. The retry is handed to Celery as a fresh `RuntimeError` naming only the exception class, so the worker log carries neither the error text nor its chain.
- **Traceability.** Document email uses the audit trail. `EmailLog` requires an invoice. Record `inbox.document.emailed` (category `participant`, source `celery`) with status `SUCCESS` after acceptance or `FAILED` on terminal failure. Store only the exception class in `metadata.error`, never the address or SMTP response. An audit failure after acceptance does not change the successful task result or trigger a resend.

### 6.6 Backfill

`python manage.py openzev_inbox_backfill [--zev ID] [--dry-run]`, also callable as the Celery task `inbox.tasks.inbox_backfill_task` (logic in `inbox/backfill.py`, `backfill_invoices()` and `backfill_credits()`, each returning a `BackfillReport`; the task answers the combined figures plus the credit notes under `credit_notes`, and the command prints one block per kind). For each invoice matching `sent_to_participant()` with a stored `pdf_file` and no row, it delivers with `delivered_at = sent_at or approved_at or updated_at`; for each credit note with a stored `pdf_file` and no row, with `delivered_at = created_at`. It never renders. Invoices and credit notes with no `pdf_file` (`no_document`; for a credit note this also means its render failed or is still queued, and regenerating the PDF delivers it) or whose file is missing from storage (`file_missing`) are listed in the report and skipped. A storage error while checking or reading one file lists that document as failed and the run goes on. If either report lists skipped or failed documents, the command tells the operator to restore or generate the missing PDFs, fix any delivery errors and run it. It does not touch contracts (explicit delivery) or reports (never issued before). Idempotent by the unique constraints.

## 7. Frontend

### 7.1 Participant *My documents* page

**Files:** `frontend/src/pages/DocumentsPage.tsx`, `frontend/src/features/inbox/DocumentsList.tsx`, `documentPresentation.ts`, and the shared `DocumentCards.css`.

- `/me/documents` is available to current and former participants, including
  staff who also participate. `queryKeys.inbox.list('mine')` caches all pages
  returned by `listInboxDocuments`. Staff may receive outbox rows in that
  response. Keep only rows belonging to `ownParticipantIds`.
- The table lists the newest deliveries first with their title, caption,
  size, date and **Download**. Show the community when listing across
  communities. Include amount (CHF) and status columns only when needed.
- Invoice and credit figures are live (§5.1). Invoices show the total, amount
  due after credit, payment state and a warning for open data impacts.
  Credit notes identify the corrected invoice, amount, remaining credit,
  status and applications. `documentStanding` gives withdrawal precedence
  over invoice cancellation, then supersession.
- When a former participation is selected, **Switch community** in the header
  lets the user return to another available role even with no deliveries.
  It leaves the cross-community list and its filters intact.
- The toolbar starts with the community selector when the account has participations
  in several communities. The year selector follows when the filtered documents
  span several years. Kind tabs come last.
  Kind counts reflect the selected year and community. An empty kind selection stays
  clearable (SPEC-2026-08 §15.3). Switching community clears a year it does not offer.
- In the personal inbox, show one **Needs attention** key when visible
  documents have overdue payment or data-review warnings.
- The list sorts by title, community, delivery timestamp, amount or status. Desktop rows and phone cards use the same order and keep the download attached to its document. See [management-page design §7.2](2026-04-frontend-management-page-design.md#72-information-architecture-rules).
- Download fetches the PDF through the API as a blob and saves it under the row's `file_name`; nothing is served from a media URL.
- Show a skeleton during initial loading, an offline notice for a paused
  initial request and a retry action for errors. Keep loaded rows visible
  after a failed refresh.
- In both lists, desktop rows and phone cards show the document type icon
  beside the title for quick scanning. Hide the icon from assistive technology
  (`aria-hidden="true"`) because the title or caption names the type.
- Both lists use `documentCaption` on desktop and mobile. Use the period
  start year, falling back to delivery year. Omit the caption for a matching
  generated statement or tax overview title (case insensitive) or a matching
  dated tariff overview. Keep the translated type for a report in another
  language. Invoice numbers ending in the year still get a separate year.
- On phones (≤640px) a card per document replaces the table rows. The cards show
  the title, remaining type and year information, size, delivery date, any amount and
  status, and a full-width **Download**. Filters and sortable headings wrap above.
- The *Issued on …* line on the participant *Reports* page moved with phase 6b (§7.3).

### 7.2 Manager outbox and upload

**Files:** `frontend/src/pages/ParticipantDocumentsPage.tsx`, `frontend/src/features/inbox/Outbox.tsx`, `UploadDocumentDialog.tsx`, `IssueReportsDialog.tsx`, `DeliveryDialog.tsx`, `AudienceFields.tsx`, `DeliveryResultNotice.tsx`, `inbox.css`.

- *Documents* (`/documents`, after *Billing*) uses `ScopeGuard` for the selected
  community. `/billing/documents` redirects here. Viewers can filter by
  participant, kind and year and download delivered files. Withdrawn entries
  stay visible. The page description and actions reflect `canWriteSelectedCommunity`.
  Changing community or write access resets the filters and dialogs.
- `groupOutbox` combines notices and tariff overviews by kind and `batch_id`.
  Show up to three names inline, otherwise expand the count to see the names.
  A badge identifies or counts recipients without an account. Hide the status
  column when no badge is needed. **Clear filters** recovers from no matches.
- A failed participant lookup leaves delivered documents accessible. Both
  delivery dialogs block submission during loading, a paused request, a
  background refresh (even with cached choices) or an error. **Retry**
  reloads only the list. It preserves the draft and email preference without
  making a clean draft dirty.
- The picker excludes anonymized participants and those past their end date.
  Uploads and tariff overviews require current participants. Annual statements
  and tax overviews can still go to all eligible recipients when there are no
  current participants. Former participants may qualify for the year.
- Missing selected IDs block delivery. **Remove unavailable recipients**
  keeps the other IDs selected. A refresh never changes the audience to
  everyone. When a retry or removal replaces the focused control, focus
  returns to the selected audience radio if present.
- Offline submission requires an explicit retry. `useDelivery` checks
  connectivity and bypasses the offline mutation queue. During submission,
  prevent edits, dismissal and repeat submission. Success clears the discard
  guard and focuses **Close**.
- The outbox sorts by title, recipient, delivery timestamp or status. Broadcasts stay grouped and use the first recipient's name for sorting. Long recipient names wrap. At ≤640px, the ordered rows become cards under the sortable headings, with download and withdrawal actions still attached to their entries.
- *Upload document* (`FormModal` size md) asks for a title, a PDF and an audience (everyone currently in the community or selected participants). Check the extension and 10 MiB default in the browser. Show missing fields after submit. Disable editing and dismissal during delivery. Submit only while online with a two-minute request timeout and no mutation retries. The HTTP client can repeat a 401 after refreshing credentials. Reconnecting never submits a delivery.
- Focus the file picker for 400 file errors and proxy 413 responses. Keep the translated error until the file changes or the operator retries. A checker outage is safe to retry. Missing or unreadable confirmation and other server errors leave delivery uncertain. Keep this warning even if the operator picks another file. Advise clearing filters and checking the outbox before retrying. Success shows how many received the document and how many have no account.
- After success or uncertain delivery, cancel pending first outbox reads for this community before invalidating inbox queries. A paused first load explains how to reconnect. While paused or refreshing invalidated data, label cached rows as potentially incomplete and withhold empty results. Routine background refreshes leave the list in place.
- *Issue documents* (dialog): which document (annual statement, financial summary, tariff overview), the year (`YearPicker` over this year and the five before, defaulting to the year just ended) or, for the tariff overview, the date it is valid on (`CivilDateInput`, default today) and the ZEV's saved overview note ([tariff overview spec](2026-09-tariff-overview-pdf.md) §8.2; saved before issuing), all eligible or selected participants, and a note that issuing again supersedes (for an overview: the same date only). Selecting individual recipients shows the minimum selection requirement while none are selected. The same result view.
- For tariff overviews, the [ElCom comparison](2026-12-elcom-advisory.md) follows the selected date. No recipient data enters the comparison. Its availability and profile do not affect issuance or the saved note.
- Refresh the year choices at Swiss New Year, keeping any selected year visible.
  The issue form starts on the last completed year and holds it until changed.
  Both forms use the opening date for the recipient list. A membership ending
  overnight does not invalidate a named recipient (§5.2–5.3).
- **Withdraw** beside **Download** asks for confirmation for current operator documents in the filtered entry. A changed list or community invalidates the confirmation. Report confirmed withdrawals in the originating community after all requests settle. Show the withdrawn count and each recipient’s standing in mixed groups, inline for up to three people. Only attempted rows without a confirmed result show *Withdrawal unconfirmed*.
- Refresh inbox lists after every withdrawal batch. Retain confirmed timestamps in cached filters. Block further withdrawals on failed or paused refreshes and in any filter with unresolved replies until that filter reloads successfully. Offer retry on refresh errors. A new confirmation includes only remaining recipients.
- A denied list read (401, 403 or 404) clears every outbox filter for that account and community. Neither an older response nor a failed retry may bring those rows back. Other accounts, communities and *My documents* are unaffected.
- *Deliver contract to inbox* in the Participants row menu posts `{ participant }` to `deliver-contract` for the latest issued version (§5.3). With no issued contract, the page explains the 404 and prompts the writer to download one first. Downloading a version from [participant history](2026-03-metering-point-management.md#89-participant-history) never delivers it.
- **`notify`:** a `NotifyField` checkbox (off by default, "Also notify participants by email", with a hint that the email has a link and no file) in the upload and issue dialogs, and the result view adds `inbox.result.emailed` and `inbox.result.withoutEmail`. `inbox.result.emailUnconfirmed` identifies affected recipients from the delivered rows and makes clear the documents have arrived. The bell notification is not optional. Deliver contract does not offer the checkbox: a single, deliberate action that the participant is told about by the bell; the API accepts `notify` for it.
- All user-facing text in the locale files (`frontend/src/i18n/locales`), a top-level `inbox` block in `de`, `fr`, `it` and `en` (plus `nav.myDocuments` and `pages.billingHub.tabs.documents`).
- `seed_demo` rebuilds the demo inbox after writing invoice PDFs. In the
  main community it gives current account holders a notice and a tariff
  overview. Each broadcast shares its own batch ID across recipients.

### 7.3 Participant pages on the inbox (phase 6b)

**Files:** `frontend/src/pages/DocumentsPage.tsx`, `frontend/src/features/inbox/DocumentsList.tsx`, `DocumentCards.css`, `frontend/src/features/reports/ParticipantYearDocuments.tsx`.

- *My documents* and *Annual statement* read the inbox with separate cache entries. *Annual statement* filters the request to `annual_statement` and `financial_summary`. Both pages keep the account's own participations with `ownParticipantIds`.
- **There is no *My invoices* page and no invoice list on the dashboard.** Both listed the same rows as *My documents*, and a third and fourth list only repeated them. What they showed moved into *My documents* (§7.1): the amount, the amount due after credit, the payment state, the data-review warning, and the credit notes with what is left. The `/me/invoices` address redirects to `/me/documents`; so do the bell (`notificationLink` sends a participant's invoice notification there), the former participant's `/` and a participant's failed request for an invoice. The filter tab *Invoice* (and *Credit note*) gives the old view.
- **The empty state** says that documents appear when the community delivers them. It does not say the operator issued nothing: an invoice that was sent but has no stored PDF is not delivered (§6.6).
- **Annual statement** (`/me/statement`, `ReportsPage`) reads the newest current
  annual statement and financial summary of the selected year from the inbox.
  `issuedDocumentFor` checks the participant, community when scoped, period start
  year and absence of supersession or withdrawal. The panel shows the issue
  date and the PDF retrieved by `downloadInboxDocument`.
- The participant year selector includes every year with either document type,
  newest first. It defaults to the last completed year if issued, otherwise the
  newest available year. A single year appears as text. An empty inbox shows an
  explanation without a year selector or tabs.
- Only years with both types show tabs. With one type, the document heading
  identifies it and includes the year when there is no selector. Changing years
  preserves the preferred type when available and otherwise displays the only
  issued document, including a standalone tax overview. When a refresh adds
  the other type, keep the open PDF in place. The next year with both types
  uses the last explicit tab selection, defaulting to the annual statement.
- A paused initial request shows an offline notice. A failed PDF download
  offers a retry for that file without discarding the other preview.
- Deleted with the live reads: the invoice detail link and the participant's live credit note list. `InvoiceDetailPage` is for managers; a participant (an account with no management or viewer access and not an admin, `hasCommunityWideAccess`) whose request for it fails is redirected to *My documents* instead of seeing an error a retry cannot fix.

### TypeScript types

The generated `DeliveredDocument` fields follow §4.1. Every row has a ZEV. If the participant is removed,
`participant` and `participant_name` are null. The source invoice status and
both sets of live figures are nullable. Delivery results follow §5.2.

`InboxFilters`, `UploadInboxDocumentInput` and `IssueReportInput` describe the UI
inputs. The client maps their camelCase fields to query parameters, multipart
fields or JSON as appropriate.

### API client functions

**File:** `frontend/src/lib/api/inbox.ts`

| Function | Method | Endpoint |
|---|---|---|
| `listInboxDocuments(filters)` | GET | `/inbox/documents/` |
| `downloadInboxDocument(id)` | GET | `/inbox/documents/{id}/file/` |
| `uploadInboxDocument(form)` | POST | `/inbox/documents/` |
| `withdrawInboxDocument(id)` | POST | `/inbox/documents/{id}/withdraw/` |
| `issueAnnualStatements(body)` | POST | `/inbox/issue/annual-statement/` |
| `issueFinancialSummaries(body)` | POST | `/inbox/issue/financial-summary/` |
| `issueTariffOverview(body)` | POST | `/inbox/issue/tariff-overview/` |
| `deliverContract(participantId)` | POST | `/inbox/documents/deliver-contract/` |

## 8. Decisions, risks and mitigations

Decisions the issue left open, and how this spec settles them:

| Question (#862) | Decision | Why |
|---|---|---|
| Retention and anonymisation (#793) | Files stay; anonymisation unlinks the account (§6.3) | Accounting retention wins over metadata; the account link is what grants access |
| Annual statement automatic or issued | **Issued by the operator**, bulk action available | Figures can still be corrected after year end; a wrong statement must not arrive unreviewed |
| Read receipts | **No.** The outbox shows `delivered_at`. | The timestamp records when the document entered the inbox. Whether the participant opened it is unknown. |
| Upload limits and types | Check extension, size, structure and interactive features before delivery (§5.2). Optionally require local malware scanning. | Structural checks cannot guarantee safety in every viewer. Scoped downloads remain attachments with `X-Content-Type-Options: nosniff`. |
| Notification | `invoice.sent` reused; `document.delivered` new; email opt-in, link-only, no attachment | The invoice email already attaches the PDF; a second mail for the same fact is noise |
| Contract delivery | Explicit action, not on issue (§5.3) | `ContractIssue` also records manager previews |

| Risk | Impact | Mitigation |
|---|---|---|
| A document sent to the wrong participant cannot be taken back (invoices) | Medium | Operator documents can be withdrawn (hidden from participants, audited, file kept). Cancelled invoices stay visible and any credit note appears separately (§6.2). Reissued reports supersede the prior report. |
| Relinking an account gives a new person the row's history | Medium | Existing link / unlink audit events; the unlink dialog states that documents stay with the participant row; no automatic relinking exists |
| An emailed PDF and the stored copy diverge | High | The stored bytes are the email attachment bytes, `sha256` is recorded, and a test asserts equality |
| `generate-pdf` on a sent invoice changes `Invoice.pdf_file` | Medium | The inbox no longer reads `pdf_file` for participants, so the delivered file cannot change; the manager keeps the live PDF |
| A participant's browser or proxy caches a downloaded document | Low | `Cache-Control: private, no-store`; `nosniff`; `attachment` |
| Disk growth from uploads | Low | 10 MiB limit, one file per broadcast; quotas out of scope |
| A hidden deletion path destroys a file another row uses | Medium | `remove_file_if_unreferenced()`; the only deletion is the failed-insert rollback |
| Phase 6 breaks saved links or the amounts a participant sees | High | Separate release (1.31.0), whose upgrade notes have the operator run the backfill first; the invoice link and public page already resolve to the inbox (phase 5); *My documents* and *Annual statement* are rebuilt on the inbox and its live figures; the MCP tools never served participants. A participant who opens a saved `/billing/invoices/{id}` or `/me/invoices` link lands on *My documents* |
| The disabled-ZEV exception in the mixin is copied elsewhere | Medium | Off by default, named for what it does, and the inbox is the only user; a scoping regression test pins every other viewset |

## 9. Test plan

### Backend — `inbox/test_models.py` (9, increment 1)

`test_contract_row_has_no_file_and_references_issue`, `test_a_contract_without_an_issue_holds_its_own_file`, `test_other_kinds_require_a_file`, `test_one_row_per_invoice`, `test_one_current_report_per_participant_kind_period` (superseded rows excluded, other year and kind independent), `test_one_current_tariff_overview_per_participant_and_date`, `test_zev_is_derived_from_participant`, `test_participant_delete_keeps_the_row`, `test_open_file_reads_the_stored_copy_or_the_contract_bytes`.

### Backend — `inbox/test_services.py` (12, increment 1)

`test_deliver_stores_bytes_and_sha256`, `test_deliver_is_idempotent_for_invoice`, `test_deliver_contract_references_the_issue_without_a_copy`, `test_a_contract_with_a_body_or_an_other_kind_without_one_is_refused`, `test_deliver_removes_the_file_when_the_row_cannot_be_written`, `test_redelivering_a_report_supersedes_the_earlier_one`, `test_a_shared_stored_file_backs_several_rows_and_survives_deleting_one`, `test_audit_event_written_per_delivery`, `test_supersede_links_both_rows_and_is_idempotent`, `test_a_document_cannot_supersede_itself`, `test_withdraw_only_operator_documents`, `test_withdraw_hides_but_keeps_row_and_file_and_is_idempotent`.

### Backend — `inbox/test_visibility.py` (19, increment 1)

| Test | Asserts |
|---|---|
| `test_participant_sees_only_own_rows` | tenant isolation (list, detail, file) |
| `test_account_with_two_participant_rows_sees_both` | union, `zev_id` narrows |
| `test_row_stays_after_valid_to_passes` | no end date |
| `test_row_stays_when_zev_is_disabled` | the new mixin attribute |
| `test_other_viewsets_still_hide_a_disabled_zev` | regression: invoices stay hidden |
| `test_row_appears_when_account_is_linked_later` | addressed to the participant |
| `test_unlinking_the_account_removes_access` | `participant__user` |
| `test_participant_cannot_see_withdrawn_but_manager_can` | withdrawn handling |
| `test_participant_include_withdrawn_does_not_widen` | filters only narrow |
| `test_superseded_row_visible_with_link` | `superseded_by`, `include_superseded` |
| `test_manager_outbox_covers_the_zev_and_filters` | outbox, `participant_id`, `kind`, and required nullable pagination links in the OpenAPI snapshot |
| `test_viewer_reads_but_cannot_write` | a viewer reads the outbox; an upload is refused (404) and delivers nothing |
| `test_manager_of_another_zev_sees_nothing` | 404 |
| `test_admin_sees_all` | |
| `test_anonymous_is_refused` | 401 |
| `test_bad_filters_are_validation_errors` | `kind`, `year`, `participant_id` |
| `test_year_filter_matches_period_or_delivery_year` | |
| `test_download_headers` | exact bytes, PDF media type, attachment, nosniff, and no-store as advertised in the snapshot |
| `test_contract_download_serves_the_issue_bytes` | reference, no copy |

### Backend — `backups/test_inbox_documents.py` (4) and `zev/test_purge.py` (1), increment 1

`test_rows_and_files_travel_and_contracts_go_by_reference`, `test_another_zev_does_not_carry_the_documents`, `test_restoring_brings_documents_back_with_their_bytes`, `test_a_document_the_restore_would_delete_needs_force`; `test_deletes_delivered_documents_and_their_files_once` (a shared file counts once). Kept out of the shared `build_world` fixture, whose counts other backup tests pin.

### Backend — `inbox/test_api_upload.py` (47 tests)

`UploadTests` (41) cover broadcast and selected recipients, account deduplication,
managers and admins, a disabled ZEV or revoked grant during validation,
unauthorised calls, account and API key budgets,
one shared file, rollback, per-recipient audit, attachment headers and exact
download bytes. Synthetic PDFs exercise extension and size checks, MIME
independence, linearized documents, compressed printing with links, named destinations and Type 3
glyphs, resource names, null page contents, empty form fields, malformed and unsupported files, page count, object and graph budgets,
encryption, forms, attachments and actions. Checker limits, scanner framing,
private diagnostics, detections and outages include rejection without delivery or storage.
`WithdrawTests` (6) cover retention, scoped visibility, idempotence, document kind,
permissions and audit.

### Backend — `inbox/test_producers.py` (increment 2, 9 tests)

`EmailDeliveryTests`: `test_email_delivery_delivers_attachment_bytes`, `test_stored_bytes_equal_email_attachment`, `test_resent_email_does_not_add_a_row`, `test_a_later_render_does_not_change_the_delivered_file`, `test_a_failed_delivery_does_not_break_recording_the_email`. `MarkSentTests`: `test_mark_sent_delivers_stored_pdf`, `test_mark_sent_renders_missing_pdf`, `test_mark_sent_survives_render_failure`, `test_a_sent_invoice_that_is_cancelled_stays_in_the_inbox_marked_cancelled`.

### Backend — `inbox/test_deliver_contract.py` (increments 2 and 4, 16 tests)

Tests check the first delivery (201), repeat delivery (200, `delivered: 0`)
and stale version (409) against the OpenAPI responses. Issuing alone delivers
nothing. A participant can open a delivered contract by reference. A delivery
to a participant without an account counts towards `without_account`.

Exactly one selector is required (400). A participant ID selects the latest
version. No issued version, an unknown issue, a caller with participant access
alone or a manager of another ZEV gets a 404. Malformed IDs return 400. A
disabled ZEV blocks managers and allows admins. Anonymous callers are refused.

### Backend — `inbox/test_issue_reports.py` (increment 3, 28 tests)

All three report endpoints return 201 with a delivery result checked against the snapshot. Tests mock the statement and summary generators. One test runs the real tariff-overview generator. `AnnualStatementTests` (13): eligibility is sent invoices of the year, the statement is rendered `sent_only`, one batch reads the community totals once, mixed intervals stop the batch before rendering, a cancelled or unsent invoice alone is not eligible, re-issuing supersedes, another year is a separate document, named participants must belong to the ZEV and have something to report, `year` is required and bounded, only a manager may issue, a disabled ZEV refuses a manager, a failing render delivers nothing and leaves no file, recipients without an account are counted. `FinancialSummaryTests` (6): producers only (feed-in, or a credit for local energy), nobody producing is a 400, naming a consumer is refused, re-issuing supersedes, a statement and a summary of one year coexist. `TariffOverviewTests` (9): a chosen date reaches the generator, title, file name and period; another date keeps the earlier overview; an unusable date is refused; one shared file for every current participant, one overview for a person with two participant rows, re-issuing supersedes per participant and keeps the old bytes, an empty ZEV is refused and leaves no file, only a manager may issue, the real generator renders a PDF.

### Backend — other

- `inbox/test_openapi.py` (6 cases): required contract-delivery body and exclusive selectors, multipart uploads with a required file and optional recipient IDs, field errors (including indexed UUID errors) or a PDF rejection requiring `file`, `code` and `detail`, and nonempty explicit recipients for the three reports.
- `inbox/test_figures.py`: the invoice, credit, and credit-application fields match the OpenAPI snapshot, which also accepts document rows with null figures.
- `inbox/test_credit_notes.py` (increment 6a, 17 tests): `DeliveryOnRenderTests` (6) the first render delivers the credit note with its number and issue date, no period, and the exact bytes, a re-render leaves the delivered copy alone, a failed render delivers nothing and a later one does, the participant is told once, a failing delivery neither raises nor undoes the render (and is audited), a credit note with no document is not delivered; `ServiceTests` (4) the number is required, the same number returns the row, another ZEV's identical number is its own document, the database refuses a second row; `BackfillTests` (7) the stored PDF is delivered dated by issue, missing documents are reported, a storage error is reported as failed, idempotent and `--dry-run` writes nothing, a note delivered by the render is not delivered again, `--zev` limits the run, the command and the task cover credit notes.
- `inbox/test_backfill.py` (increment 2, 9 tests): creates rows for sent invoices dated by `sent_at`, leaves drafts and approved invoices alone, skips and reports missing documents (`no_document`, `file_missing`), a storage error is reported as failed and the run goes on, `--dry-run` writes nothing, idempotent, the date falls back to approval, `--zev` limits the run, the command prints what it skipped.
- `backups/test_archive.py`: the existing coverage tests pass with the model and file field registered (increment 1).
- `zev/test_transfer_delivered_documents.py` (increment 1b, 20 tests): export / import round trip at format 11 (bytes, history, supersession chain, contract held as a file, invoice link), a v10 archive imports without rows, and rejected archives (checksum, missing member, non-PDF, kind, participant, count) leave no files behind.
- `notifications/test_producers.py` (increment 5, 3 changed or added): `invoice.sent` payload carries `document_id`, names the inbox entry of the invoice, and omits it when the delivery failed.
- `inbox/test_issue_reports.py::AnnouncementTests` (increment 5, 5 tests): an upload notifies participants with a login only, the tariff overview notifies per row, a contract delivered twice notifies once, a refused delivery notifies nobody, a re-issued statement notifies again.
- `inbox/test_document_email.py` (26 tests) covers opt-in delivery and templates (`NotifyFlagTests`, 10), isolated publication failure, broker setup, outage and batch deadline (`QueueFailureTests`, 4), rollback, audit redaction, send results and retries (`SendTaskTests`, 12). Plain and JSON log checks use the production formatter. `invoices/test_field_catalog.py` and `test_template_admin.py` cover the template key.
- `invoices/test_public_invoice_access.py` checks that `has_pdf` and the download agree with and without a usable snapshot.
- `frontend/tests/inbox-notify.test.ts` (8 tests) covers the tariff date, upload timeout and rejection of an unreadable success response, opt-in email, delivery counts and separate notices for unconfirmed and skipped recipients, including missing names.
- `frontend/tests/notifications.test.ts` (increment 5, 2 added): links for `invoice.sent` with and without `document_id`, and for `document.delivered`.
- Phase 6b: `invoices/test_participant_invoice_visibility.py` is rewritten (13 tests) so a participant gets an empty list or 404 on every live endpoint, a former participant too, a manager who rents elsewhere no live access there, and managers are unchanged; the statement and summary tests (`test_reports.py`, `test_disabled_zev_reports.py`, `tests.py`) assert 404 for a participant call. About 35 existing tests that expected participant access were changed to the new answer (`test_access_regression`, `test_access_scoping`, `test_credits`, `test_credit_application`, `test_reading_impact`, `test_payments`, `test_invoice_list_filter`, `test_pdf_approval`, `test_template_admin`, the seed test). `inbox/test_figures.py` (10 tests): what an invoice row carries (total, credit applied, amount due, paid, outstanding), that it is read live while the file's checksum stays, a cancelled invoice owes nothing, open corrections are counted without their evidence, other kinds carry no figures, a credit note's balance and applications, a released application is not listed, the invoice it corrects, the detail route, and a query count that does not grow with the rows.

### Frontend

- `tests/inbox-documents.test.ts` (12) covers document years, captions in all four languages, standing,
  counts by kind, upload checks and issue years. Three of those tests
  cover `groupOutbox`. Notices and tariff overviews group by delivery at the
  position of the first row. Statements and rows without a batch stay separate.
- `tests/inbox-documents-page.test.ts` covers own-document visibility, document
  rows and downloads, recovery from an empty kind selection, and year and community
  filtering, including when the next community has no documents for the selected year.
- `tests/participant-invoices-inbox.test.ts` (increment 6b, 14 tests): *My documents* lists an invoice with the total, the amount due beneath it, the payment state and a download and no link to a live invoice, shows only the account's own rows and leaves the amount column out when nothing has one, says what an overdue and a cancelled invoice need, flags open reading corrections without evidence, shows a credit note with what is left, where it was set off and the invoice it corrects, names the community per row for an account in several, and renders a card per document for a phone; and `issuedYears` (2) and `issuedDocumentFor` (4) (the annual document a participant reads: right kind, year, person and community, the newest current one, never a superseded or withdrawn one).
- `tests/participant-documents.test.ts` (27) covers issued years, single and
  paired previews, a second type arriving on refresh, offline recovery,
  lazy loading, retries, download reuse and cleanup.
- `tests/invoice-detail-participant-redirect.test.ts` (3: a participant lands on *My documents*, a manager and an admin keep the error), `tests/layout-nav.test.ts` and `tests/route-guard-matrix.test.ts` (*My documents* for a manager or viewer who holds a participation, and the route is open to the management shells), `tests/dashboard-behavior.test.ts` (the invoice card and its polling tests are gone with the card), `tests/inbox-documents-page.test.ts` (an invoice row is not a link). The *My invoices* tests in `readiness-cockpit.test.ts` and `invoice-presentation.test.ts` moved to the new file.
- `tests/inbox-outbox.test.ts` (24) covers uncertain delivery, offline and invalidated refreshes, partial withdrawals, lost replies, stale filters,
  changed confirmations, community switches, access denial, the status column, wrapping actions,
  write access, grouped recipients on desktop and mobile, clearing filters,
  Swiss New Year, offline submission, lookup retry and the selected IDs submitted after a delayed refresh.
- `tests/inbox-upload-dialog.test.ts` (14) covers file rejections, proxy limits, uncertain delivery, checker outages, upload field validation, recipient
  lookup and retry in both dialogs, changed and empty recipient lists, file and email
  drafts, offline submission, the pending state and dismissal after success.
- `tests/participant-documents-page.test.ts` (3) covers the standalone page,
  read-only description and reset on community or access changes.
- `tests/route-guard-matrix.test.ts` (`/documents` for management shells only, `/billing/documents` redirects) and `tests/billing-hub-order.test.ts` (the hub is two tabs again).
- Changed: `tests/layout-nav.test.ts` (*Documents* for management shells, not for a participant; a participant has *My documents* and no *My invoices*, and a former participant keeps one entry), `tests/notifications.test.ts`, `tests/home-page.test.ts`, `tests/community-eyebrow.test.ts`, `tests/nav-labels.test.ts` and the Playwright fixture for `shared-page-behavior.spec.ts` (the participant's documents). The `08c-my-invoices` capture and image are gone.
- `npm run lint`, `npm run lint:style`, `node ../scripts/check-frontend-hex.mjs`, `npm run test:unit`, `npm run build`.
- Screenshots (`08k-delivered-documents`, `08l-my-documents`, `23b-participant-annual-statement` in the guide set) and a check in a running stack, including a ~400px viewport: neither page overflows horizontally. A `ui-review` pass is still open for the PR review.

### Acceptance criteria

- [ ] An invoice that is emailed appears in the participant's inbox with the exact bytes of the attachment, and re-rendering the invoice PDF later does not change what the inbox serves.
- [ ] A cancelled invoice stays in the inbox with its cancelled status. A later replacement invoice and any issued credit note appear as separate entries.
- [ ] A participant whose link has ended, or whose ZEV is disabled, can still list and download every entry delivered to them, and sees no live data.
- [ ] An entry delivered before an account existed is visible as soon as an account is linked.
- [ ] An operator can deliver one accepted PDF to everyone or selected participants and sees how many have no account. Rejected files produce a field error and failed checks leave no delivery or stored upload.
- [ ] A contract enters the inbox only through the explicit action; downloading a contract as a manager delivers nothing.
- [ ] An annual statement enters the inbox only when the operator issues it, and re-issuing supersedes the earlier one.
- [ ] A manager can see what was delivered to whom and when, and can withdraw an operator document without losing the file.
- [ ] The backup and transfer archives contain the rows and files and restore them; the backup coverage test passes.
- [ ] Phase 6b only: a participant gets an empty list or 404 from the live invoice, credit note, annual statement and financial summary endpoints; managers and admins are unchanged; a participant still sees amounts and payment state through the inbox rows.
- [ ] The user guide chapter, `2026-03-invoice-lifecycle-and-communication.md`, `2026-03-community-and-access.md`, `2026-08-zev-transfer-archive.md`, `2026-11-notification-center.md` and the `docs/specs/README.md` index are updated in the phase that changes them.
