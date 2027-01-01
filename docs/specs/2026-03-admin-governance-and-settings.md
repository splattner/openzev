# Feature Spec: Admin governance and platform settings

- Spec ID: SPEC-2026-admin-governance
- Status: Approved
- Scope: Major
- Type: Feature
- Owners: Core maintainers
- Created: 2026-03-24
- Target Release: Ongoing baseline
- Related Issues: n/a (baseline)
- Related ADRs: 0003, 0007, 0008
- Impacted Areas: backend, frontend, docs

---

## 1. Problem and outcome

Global settings (date formats, VAT rates) and ZEV-level configuration (billing interval, invoice numbering, email templates, contract notes) drive how every invoice is formatted, taxed, numbered, emailed, and printed. These settings must be consistent, admin-controlled where global, and ZEV-owner-editable where per-community.

**Outcome:** Admins manage a global singleton for regional date formats, a VAT-rate validity table, user accounts, invoice/contract/annual-statement/credit-note PDF HTML templates, and global email-template defaults. ZEV owners manage their own community billing, invoicing, email-template, and contract-note settings. A platform-wide dashboard gives admins an at-a-glance view of system health.

---

## 2. Scope

### In scope

| Area | Details |
|---|---|
| Global AppSettings singleton | Date formats, two-factor policy, analytics privacy threshold, map tile provider and localized public privacy notice |
| VAT rate table | Non-overlapping validity windows, `active_for_day()` lookup |
| Admin dashboard | ZEV, participant, invoice, and email statistics |
| User account management | Admin-only CRUD with linked-account safety |
| PDF templates | DB-backed override of the on-disk HTML templates (invoice, contract, annual statement, credit note) with preview and reset |
| ZEV-level settings | Billing interval, invoice prefix/counter/language, banking, email templates, contract notes |
| Contract PDF generation | Multi-language participation agreement using ZEV config |

### Out of scope

- Multi-country tax engines with jurisdiction-specific filing
- External policy synchronisation systems
- Audit-log data model — now implemented; see [2026-05-audit-log-and-operational-traceability.md](2026-05-audit-log-and-operational-traceability.md) and ADR 0010

---

## 3. Actors, permissions, and ZEV scope

| Actor | Global settings | VAT rates | Dashboard | PDF templates | Global email templates | User accounts | ZEV-level settings |
|---|---|---|---|---|---|---|---|
| `admin` | Read + Write | Full CRUD | Read | Read + Write | List + Read + Write | Full CRUD | Read + Write (all ZEVs) |
| `zev_owner` | Read only | No access | No access | No access | Read one detail + `fields`; no list/write | No access | Read + Write (own ZEVs) |
| `participant` | Read only | No access | No access | No access | No access | No access | No access |
| `guest` | Read only | No access | No access | No access | No access | No access | No access |

The frontend `AppSettingsProvider` loads `GET /api/v1/auth/app-settings/` after sign-in and any required password setup. Non-admins receive only date formats and the update time. Anonymous readers use the separate notice endpoint (§5.1).

Admin-only frontend routes are wrapped in `<ProtectedRoute allowedRoles={['admin']}>`. On the backend, VAT rates, the invoice dashboard, PDF templates, the email-template list, and email-template mutations use `IsAdmin`. The invoice-email detail `GET` is the one exception: `EmailTemplateView.get_permissions()` returns `HasZevAccess` for `invoice_email` GET, allowing ZEV owners to read their effective global fallback and catalog; other global email-template details remain admin-only. This intentional read exception exposes only global template text and static catalog metadata needed for the per-ZEV editor, not per-ZEV overrides, recipient data, credentials, or other communities' data. Participants receive `403` and unauthenticated callers `401`. The `app_settings` endpoint uses `IsAuthenticated` with a manual `request.user.is_admin` check in the view body.

---

## 4. Data model

### 4.1 AppSettings (global singleton)

**Model:** `accounts.models.AppSettings`

Singleton pattern with `pk=1` enforced by `save()` plus a `singleton_enforcer = BooleanField(default=True, unique=True, editable=False)`.

| Field | Type | Default | Choices |
|---|---|---|---|
| `date_format_short` | CharField(20) | `dd.MM.yyyy` | `dd.MM.yyyy`, `dd/MM/yyyy`, `MM/dd/yyyy`, `yyyy-MM-dd` |
| `date_format_long` | CharField(20) | `d MMMM yyyy` | `d MMMM yyyy`, `d. MMMM yyyy`, `MMMM d, yyyy`, `yyyy-MM-dd` |
| `date_time_format` | CharField(25) | `dd.MM.yyyy HH:mm` | `dd.MM.yyyy HH:mm`, `dd/MM/yyyy HH:mm`, `MM/dd/yyyy HH:mm`, `yyyy-MM-dd HH:mm` |
| `map_tile_url` | CharField(2048) | `""` | Optional HTTPS tile template |
| `map_tile_attribution` | CharField(250) | `""` | Plain-text credit, required with a custom URL |
| `privacy_notice_en`, `privacy_notice_de`, `privacy_notice_fr`, `privacy_notice_it` | TextField(max_length=4000) each | `""` | Optional, public plain text |
| `updated_at` | DateTimeField | auto_now | — |

**Key methods:**
- `save()` — Forces `pk=1` and `singleton_enforcer=True` before calling `super().save()`.
- `load(*, for_update=False)` returns the singleton via `get_or_create(pk=1)` using model defaults. Admin PATCH calls `load(for_update=True)` inside a transaction to lock the row through validation, save and audit. On PostgreSQL this serializes concurrent updates from different settings tabs.
- Migration `accounts.0032_appsettings_map_and_privacy` adds the six optional fields. Blank tile fields select `https://tile.openstreetmap.org/{z}/{x}/{y}.png` with OpenStreetMap credit.
- Model `clean()` and DRF share `validate_map_tiles`. A custom provider requires a nonblank credit and an HTTPS URL with `{z}`, `{x}` and `{y}` outside the authority. Allow a leading `{s}.` subdomain and `{r}` for retina tiles. Reject credentials, fragments, whitespace, control characters, backslashes, double quotes, angle brackets and other or unmatched braces. Validate a sample URL with Django's `URLValidator` without contacting the provider. Partial updates use the stored value of the omitted field.

The two-factor policy fields `mfa_required`, `mfa_grace_period_days` and `mfa_policy_changed_at` live on the same singleton; they are specified in `2026-09-two-factor-authentication.md` §4.4.
Changing them cannot relax [privileged MFA](2026-09-two-factor-authentication.md#73b-privileged-access),
which protects administration and billing reads and writes independently.

`analytics_min_participants_for_aggregate` (`PositiveSmallIntegerField`, null = the platform default, 3 to 100) also lives there: the smallest community whose ZEV-wide analytics totals a participant may see. It is specified in `2026-10-analytics-dataset-api.md` §6a; admin-only, shown with its read-only `analytics_min_participants_default` and `analytics_min_participants_floor`.

**Serializers:**
- `PublicAppSettingsSerializer` — what a non-admin reads: `date_format_short`, `date_format_long`, `date_time_format`, `updated_at`, all read-only.
- `AppSettingsSerializer` reads and writes the date formats, both tile fields, the four notice fields, `mfa_required`, `mfa_grace_period_days` and `analytics_min_participants_for_aggregate` for admins. `analytics_min_participants_default`, `analytics_min_participants_floor` and `updated_at` are read-only. `validate_mfa_required` delegates to `AppSettings.validate_mfa_required`.

### 4.2 VatRate

**Model:** `accounts.models.VatRate`

| Field | Type | Constraints |
|---|---|---|
| `rate` | DecimalField(5, 4) | `MinValueValidator(0)`, `MaxValueValidator(1)`. Stored as fraction (e.g. `0.0810` = 8.10 %). |
| `valid_from` | DateField | Required. |
| `valid_to` | DateField | Nullable. `None` = open-ended / currently active. |
| `created_at` | DateTimeField | auto_now_add |
| `updated_at` | DateTimeField | auto_now |

**Ordering:** `["-valid_from", "-created_at"]`

**Validation (`clean()`):**
1. If `valid_to` is set, `valid_to >= valid_from`, else `ValidationError({"valid_to": "…"})`.
2. No overlapping ranges: `VatRate.objects.exclude(pk=self.pk).filter(valid_from__lte=candidate_end).filter(Q(valid_to__isnull=True) | Q(valid_to__gte=self.valid_from))` must be empty.
3. `save()` calls `full_clean()` to enforce validation on every create/update.

**Key methods:**
- `active_for_day(day)` (classmethod) — Returns the first `VatRate` where `valid_from <= day` and (`valid_to IS NULL` or `valid_to >= day`), ordered by `-valid_from`, `-created_at`. Returns `None` if no match.

**Installed defaults (`accounts/migrations/0015_seed_vat_rates.py`):**
- Fresh and upgraded databases receive the standard Swiss history through a
  data migration (dependency `("accounts", "0014_user_preferred_zev")`):
  `0.0770` for `2018-01-01..2023-12-31` and `0.0810` open-ended from
  `2024-01-01` — the same tuples `seed_demo` installs.
- Preservation: each candidate is processed in order and skipped entirely if
  any stored row overlaps it (inclusive boundaries, mirroring
  `allocation.validity.active_during`); existing rows keep their IDs,
  values, and timestamps. Reverse is a no-op (rows are kept — there is no
  provenance field to tell migration-owned rows from later edits), and
  reapplying adds nothing. A partial custom history can therefore leave some
  periods without a rate; those need manual completion. One-time step, not reconciliation: deleting a
  default later via the admin API does not recreate it on `migrate`.
- The migration is self-contained (stdlib + Django only) and binds every
  read/write to `schema_editor.connection.alias`.
- Missing rates still resolve to zero in the billing engine; pre-2018 days
  have no seeded rate (see `2026-03-tariffs-and-billing-engine.md` §4.8).

**Serializers:**
- `VatRateSerializer` — fields: `id`, `rate`, `valid_from`, `valid_to`, `created_at`, `updated_at` (id/created_at/updated_at read-only). Used for both input and output; there is no separate input serializer.

### 4.3 Zev governance fields

Changing `zev_type` away from a physical ZEV is blocked while it has active grid
readings or comparison profiles. See [physical ZEV reconciliation](2026-12-physical-zev-reconciliation.md).

**Model:** `zev.models.Zev` (selected fields relevant to admin/governance)

| Field | Type | Default | Notes |
|---|---|---|---|
| `billing_interval` | CharField(20) | `monthly` | Choices: `monthly`, `quarterly`, `semi_annual`, `annual` (from `BillingInterval` TextChoices) |
| `invoice_prefix` | CharField(10) | `INV` | Prefix of `next_invoice_number()`. API writes must match `\A[A-Z0-9-]{1,10}\Z`; updates preserve unchanged raw legacy values (including blanks/whitespace), and a blank wizard value means the default. Newly assigned whitespace is refused on updates. Migration `0043` only reports invalid legacy values. |
| `invoice_counter` | PositiveIntegerField | `1` | Next invoice sequence value; read-only via API |
| `contract_counter` | PositiveIntegerField | `1` | Next participation-contract sequence value; read-only via API |
| `invoice_language` | CharField(2) | `de` | Choices: `de`, `fr`, `it`, `en` (from `InvoiceLanguage` TextChoices). Used for PDF + contract translation lookups. |
| `payment_term_days` | PositiveIntegerField | `30` | Days from the invoice date until payment is due. Validators: min 1, max 365. See the invoice lifecycle spec §3.1. |
| `scor_enabled` | BooleanField | true for new ZEVs | Generate SCOR references on new invoices using an ordinary CH/LI account. Migration `zev.0051` sets this to false for existing ZEVs. QR-IBANs always use QRR. |
| `qr_creditor_number` | CharField(6) | blank | Optional six ASCII digits including leading zeros, supplied by the bank for QRR. |
| `bank_iban` | CharField(34) | blank | For QR-Rechnung generation; model and API validation normalize whitespace/case and validate the ISO 13616 MOD-97 checksum |
| `bank_name` | CharField(200) | blank | Informational name of the bank holding the payment account |
| `vat_mode` | CharField(20) | `not_registered` | Choices `not_registered`, `registered`, `inclusive` (from `VatMode` TextChoices). Drives VAT handling in the billing engine — see `2026-03-tariffs-and-billing-engine.md` §4.8. |
| `invoice_rounding` | CharField(20) | `none` | Choices `none`, `five_rappen` (`InvoiceRounding` TextChoices). `five_rappen` rounds the invoice total, the amount due after credit and each credit note to the nearest CHF 0.05; see `2026-03-tariffs-and-billing-engine.md` §5.1. Writable settings field; changes only affect documents generated afterwards. |
| `vat_number` | CharField(50) | blank | Swiss UID. `Zev.clean()` requires it when `vat_mode = registered` and forbids it otherwise. Shown on invoice/contract PDFs only when set. |
| `itemize_tariff_bands` | BooleanField | `False` | Bill each price band of a multi-band tariff as its own invoice line at its own rate, instead of one line at the blended average — see `2026-03-tariffs-and-billing-engine.md` §4.7a. Applies to invoices generated after the change. |
| `email_subject_template` | CharField(500) | `""` (blank) | Per-ZEV bare-placeholder template, rendered with `config.safe_format.safe_format`. Resolution is ZEV value → global `EmailTemplate(template_key="invoice_email")` override → shipped default in the ZEV's `invoice_language` (`invoices.models.INVOICE_EMAIL_DEFAULTS_BY_LANGUAGE`). |
| `email_body_template` | TextField | `""` (blank) | Per-ZEV bare-placeholder template, rendered with `config.safe_format.safe_format`. Resolution is ZEV value → global `EmailTemplate(template_key="invoice_email")` override → shipped default in the ZEV's `invoice_language`. |
| `local_tariff_notes` | TextField | blank | Free-text shown on contract PDF |
| `additional_contract_notes` | TextField | blank | Additional agreements on contract PDF |
| `tariff_overview_note` | TextField(1000) | blank | Printed on the tariff overview of valid tariffs; edited in the overview dialogs ([spec](2026-09-tariff-overview-pdf.md) §8.2) |
| `notes` | TextField | blank | General notes |

**Shipped invoice email (`invoices.models`):** `INVOICE_EMAIL_DEFAULTS_BY_LANGUAGE` holds subject and body for `de`, `fr`, `it` and `en`; `invoice_email_defaults(language)` returns the English text for an unknown language. The former `zev.models.DEFAULT_EMAIL_*` constants are gone. A per-ZEV or global override is one text for every language.

**Invoice numbering:**
- `next_invoice_number()` generates `"{prefix}-{counter:05d}"` (e.g. `INV-00001`).
- Numbering is **per ZEV**: each community has its own prefix and counter (default
  `1`). `Invoice` enforces `unique_invoice_number_per_zev`.
  Two ZEVs may therefore both hold an `INV-00001`; a number identifies an invoice
  only together with its ZEV.
- Inside `transaction.atomic()`, reads the persisted prefix/counter under a
  `select_for_update(no_key=True)` ZEV row lock and increments with `F()`.
  On PostgreSQL this serializes allocators while allowing foreign-key inserts
  referencing the ZEV (e.g. audit events).
- Successful calls retain the lock until transaction completion; rolling back
  to a savepoint releases locks acquired after that savepoint.
- Rollback restores the counter, allowing reuse. Standalone calls commit their
  allocation. The calling instance is refreshed after increment.

**Serializer:** `ZevSerializer` — `fields = "__all__"`, read-only: `id`, `created_at`, `updated_at`, `invoice_counter`, `contract_counter`, `disabled_at`, `disabled_by`, `disabled_reason` (the last three change only through `ZevViewSet.disable`/`enable` — see `2026-03-community-and-access.md` §7.1a). Read-only `issuer` (`{party, display_name}` of today's issuer, or `null`); there is no `owner` (removed in #761, see `2026-03-community-and-access.md` §7.1).

POST, PUT, and PATCH ignore both counters; creation uses model defaults.
Updates save validated fields plus `updated_at`, preserving concurrent allocations
and omitted settings. Submitting either VAT field saves the validated pair together
with last-write-wins semantics. Empty or counter-only updates still advance
`updated_at`. The response reloads persisted settings. Transfer import and
Django admin can still write counters directly.

---

## 5. API contracts

### 5.1 AppSettings

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/auth/app-settings/` | GET | `IsAuthenticated` | Returns the singleton via `AppSettings.load()` using `AppSettingsSerializer` for an admin and `PublicAppSettingsSerializer` (date formats + `updated_at` only) for anyone else |
| `/api/v1/auth/app-settings/` | PATCH | `IsAuthenticated`, manual admin check | Partial update through `AppSettingsSerializer` (§4.1), returning the updated singleton. The `app_settings.update` audit event lists changed tile and notice field names in `metadata_json.changed_fields` without copying their values. |
| `/api/v1/auth/privacy-notice/` | GET | `AllowAny`, empty authentication classes | `accounts.views.privacy_notice` selects only the four notice columns and returns `{en, de, fr, it}` strings. Missing singleton gives four empty strings without creating a row. No link or session required. |

**View:** `accounts.views.app_settings` — function-based view decorated with `@api_view(["GET", "PATCH"])` and `@permission_classes([IsAuthenticated])`. GET picks the serializer by `request.user.is_admin`. Admin check for PATCH: `if not request.user.is_admin: raise PermissionDenied(…)` — produces a DRF `{"detail": "…"}` 403 response.

### 5.1a Local installation statistics

`GET /api/v1/auth/installation-statistics/preview/` uses `InstallationStatisticsPreviewView`
and `IsAdmin`. Its [local counts, sample IDs and runtime version](2026-12-installation-statistics.md)
are unavailable to API keys and excluded from both settings serializers.

### 5.2 VAT Rates

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/auth/vat-rates/` | GET | `IsAdmin` | List all rates ordered by `-valid_from`, `-created_at`. Paginated (`PaginatedResponse<VatRate>`). |
| `/api/v1/auth/vat-rates/` | POST | `IsAdmin` | Create rate. `perform_create` wraps Django `ValidationError` → DRF `ValidationError`. Returns 201. |
| `/api/v1/auth/vat-rates/{id}/` | GET | `IsAdmin` | Single rate detail. |
| `/api/v1/auth/vat-rates/{id}/` | PATCH | `IsAdmin` | Partial update. Wraps validation errors. Returns 200. |
| `/api/v1/auth/vat-rates/{id}/` | DELETE | `IsAdmin` | Delete rate. Returns 204. |

**Views:**
- `VatRateListCreateView(ListCreateAPIView)` — queryset: `VatRate.objects.all().order_by("-valid_from", "-created_at")`, serializer: `VatRateSerializer`, permission: `[IsAdmin]`.
- `VatRateDetailView(RetrieveUpdateDestroyAPIView)` — same queryset/permission, wraps `full_clean()` errors on update.

### 5.3 Admin Dashboard

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/invoices/invoices/dashboard/` | GET | `IsAdmin` | Aggregated platform statistics |

**Response shape (`DashboardStats`):**
```json
{
  "zevs": { "total": int },
  "participants": { "total": int },
  "invoices": {
    "draft": int, "approved": int, "sent": int, "paid": int, "cancelled": int,
    "total_revenue": float   // billed revenue less adjustment credits
  },
  "emails": { "total": int, "sent": int, "failed": int, "pending": int, "unknown": int },
  "recent_invoices": [
    { "invoice_number": str, "participant_name": str, "zev_name": str,
      "total_chf": float, "status": str, "created_at": str }
  ]  // 10 most recent, ordered by -created_at
}
```

**Implementation:** `InvoiceDashboardView(APIView)` in `views_dashboard.py` (`permission_classes = [IsAdmin]`). Each invoice status has its own filtered count, including cancelled invoices. Revenue sums `total_chf` for invoices matching `issued()` with cancelled invoices excluded, then subtracts `amount_chf` for `ADJUSTMENT` credits against those invoices.

### 5.4 PDF Templates (invoice, contract, annual statement, credit note)

PDF template endpoints are served by `PdfTemplateView` (`views_templates.py`), a subclass of the shared `_AdminTemplateView` base (`permission_classes = [IsAdmin]`). Templates are stored in the `PdfTemplate` model (unique `template_name`); on-disk Django template files are immutable defaults. Authenticated non-admin denials, including PDF reads, return `403` and are audit-logged as `DENIED`; unauthenticated `401` responses are not audited. Preview and email-list denial paths do not use the PDF denial hook.

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/invoices/invoices/pdf-template/` | GET | `IsAdmin` | Returns `{ template_name, content, is_customized, is_stale, fields }`; `is_stale` compares the stored digest with the on-disk default |
| `/api/v1/invoices/invoices/pdf-template/` | PATCH | `IsAdmin` | Validates and stores `content` with `default_digest`; returns `{ template_name, content, is_customized: true, is_stale: false, detail }`. Syntax errors/unknown output variables, blank/non-string content, or content above `MAX_TEMPLATE_CHARS` → `400`, nothing stored |
| `/api/v1/invoices/invoices/pdf-template/` | DELETE | `IsAdmin` | Deletes the override; returns `{ template_name, content, is_customized: false, detail }` (no `is_stale`) |
| `/api/v1/invoices/invoices/contract-pdf-template/` | GET/PATCH/DELETE | same | Same response contract for `contracts/participant_contract_pdf.html` (audit prefix `template.contract_pdf`) |
| `/api/v1/invoices/invoices/annual-statement-pdf-template/` | GET/PATCH/DELETE | same | Same response contract for `invoices/annual_statement_pdf.html` (audit prefix `template.annual_statement_pdf`) |
| `/api/v1/invoices/invoices/credit-note-pdf-template/` | GET/PATCH/DELETE | same | Same response contract for `invoices/credit_note_pdf.html` (audit prefix `template.credit_note_pdf`) |
| `/api/v1/invoices/invoices/preview-pdf-template/` | POST | `IsAdmin` | Renders submitted `content` with sample data (`template_type`: `invoice` (default) / `contract` / `annual_statement` / `credit_note`; `output`: `html` (default) / `pdf`). Render errors, missing content, unknown types/output, or content above `MAX_TEMPLATE_CHARS` (500,000) → `400`; PDF-stage failures → generic `500` |

**Implementation:** The default content is read from the Django template loader via `_read_default_template(template_name)`. PDF rendering prefers the DB override (`invoices.pdf._render_template`); see §8.

**Response type (`PdfTemplateResponse`):**
```typescript
interface TemplateField {
    variable: string
    description_key: string
    example: string | null
}

interface TemplateFieldGroup {
    group_key: string
    group_title_key: string | null
    fields: TemplateField[]
}

interface PdfTemplateResponse {
    template_name: string   // e.g. "invoices/invoice_pdf.html"
    content: string         // raw HTML
    is_customized: boolean  // true when a DB override exists
    is_stale?: boolean      // GET/PATCH only; DELETE omits it
    detail?: string         // success message on PATCH/DELETE
    fields: TemplateFieldGroup[]
}

type PdfTemplateMutationResponse = Omit<PdfTemplateResponse, 'fields'> & { detail: string }
```

**Validation and staleness semantics** (migration `invoices/0009` added
`PdfTemplate.default_digest`): save-time validation catches syntax errors and
unknown *output* variables only — a variable consulted solely inside
`{% if %}`/`{% for %}` control flow is not detected, and validation runs Django
HTML rendering only (WeasyPrint/PDF-render failures surface at preview or
render time). `default_digest` is compared on read, so a release that changes
an on-disk default flags stale overrides on the next GET. Legacy rows are
backfilled by the migration with the digest of the default shipping in that
release (treated as current); a blank digest means unknown provenance and is
never stale. The admin UI (`AdminPdfTemplatesPage.tsx`) shows a stale banner
when `is_customized && is_stale`. Save requires a change unless the override
is stale. Saving it unchanged acknowledges the current default digest.
`DELETE` always reverts to the on-disk default. See `2026-08-contract-pdf-redesign.md` §5.2.

### 5.4a Global email templates

`EmailTemplateListView` and `EmailTemplateView` are served from
`views_templates.py`. The list remains `IsAdmin` and returns a bare array of
`{template_key, subject, body, is_customized}` without `fields`. Single-template
`GET` uses `HasZevAccess` for `invoice_email` and `IsAdmin` for other keys, and returns
`{template_key, subject, body, is_customized, fields}`. `PATCH` and `DELETE`
use `IsAdmin`, return the template values and `detail` without recomputing
the catalog, and reject unknown keys with `404`. The
[invoice spec §7.4](2026-03-invoice-lifecycle-and-communication.md#74-system-email-template-management)
defines the write contract, subject limit and language fallback.
Denied mutations are governance `DENIED` audit events. The recognized
keys are `invoice_email`, `participant_onboarding`, `email_verification`, `participant_magic_link`, `team_invitation`, `zev_access_invitation`, `zev_access_granted` (the two since #761, SPEC-2026-10-zev-access-grants §8) and `document_delivered` (SPEC-2026-11-participant-document-inbox §6.5).

### 5.5 ZEV Settings (per-community)

| Endpoint | Method | Permission | Behaviour |
|---|---|---|---|
| `/api/v1/zev/zevs/{id}/` | PATCH | `ZevManagementPermission` (a manager of that ZEV, or an admin) | Update writable ZEV settings (§4.3) |

Handled by `ZevViewSet` with `ZevSerializer`. Settings fields (billing_interval, invoice_prefix, invoice_language, payment_term_days, bank_iban, bank_name, scor_enabled, qr_creditor_number, vat_mode, vat_number, invoice_rounding, itemize_tariff_bands, email_subject_template, email_body_template, local_tariff_notes, additional_contract_notes, notes) are writable; document counters are read-only (§4.3). `ZevSerializer.validate()` enforces the `vat_mode`/`vat_number` pairing; non-empty IBANs that fail the ISO 13616 MOD-97 checksum are rejected by the shared `BankIbanValidationMixin.validate_bank_iban` (same mixin on `ZevCreateWithOwnerSerializer`, same message as `Zev.clean()`).

---

## 6. Email template rendering

**Celery task:** `invoices.tasks.send_invoice_email_task` (shared_task, `bind=True`, `max_retries=3`).

Template variable resolution:
1. Loads `AppSettings` for date formatting.
2. Formats `period_start`, `period_end`, and `due_date` with the active short-date pattern; absent due dates become `""`.
3. Builds `template_ctx` with seven variables:

| Variable | Source |
|---|---|
| `{invoice_number}` | `invoice.invoice_number` |
| `{zev_name}` | `invoice.zev.name` |
| `{participant_name}` | `invoice.participant.full_name` |
| `{period_start}` | Formatted date |
| `{period_end}` | Formatted date |
| `{due_date}` | Formatted date or empty string |
| `{total_chf}` | `invoice.total_chf` |

4. Resolves subject and body independently: nonblank per-ZEV template → global `invoice_email` override → hardcoded default.
5. Calls `config.safe_format.safe_format(template, template_ctx)`. Only bare
   named fields resolve; attribute (`.`) and item (`[`) traversal raise
   `KeyError`. On `KeyError`/`IndexError`/`ValueError`, the task falls back to the
   shipped defaults and logs a warning. Templates are limited to 20,000 characters;
   numeric format width/precision components must have at most four digits and
   a value no greater than 1,000, checked before formatting. Total rendered output
   is not capped; repeated fields can amplify it. Magic-link, onboarding, verification
   and ZEV-access invitation/notification mails use the same formatter and
   fallback policy.
6. Attaches the invoice PDF, sends via `EmailMessage`, and logs to `EmailLog`.

---

## 7. Contract PDF generation

**Module:** `invoices.contract_pdf`

Uses `CONTRACT_TEMPLATE_NAME = "contracts/participant_contract_pdf.html"` rendered with WeasyPrint.

**Snapshot issuance (redesign, SPEC-2026-08-contract-pdf-redesign):** the
download endpoint `POST /api/v1/zev/participants/{pk}/contract-pdf/` no longer
generates a throwaway render — it issues or reuses a persisted versioned
snapshot (`ContractIssue`, migration `invoices/0010`): first download
mints version 1 with a per-ZEV document number `CTR-YYYY-NNNN`
(`Zev.contract_counter`, migration `zev/0017`), unchanged re-downloads reuse
the frozen PDF, data changes mint a new version, and every receipt is
audited (`contract.issue` / `contract.download`). The response filename
carries the version: `contract_{last}_{first}_v{n}.pdf`, with an
organisation's name in place of last and first name. `GET` on the same
path is a pure read of an already-issued snapshot — issuance is a `POST` so
the write stays under CSRF protection (#448).

**Multi-language support:** `CONTRACT_TRANSLATIONS` dict with keys `de`, `fr`, `it`, `en`. Language is determined by `zev.invoice_language or "de"`.

**Context built by `_build_contract_context(participant)`:**

| Key | Source |
|---|---|
| `participant` | The participant record |
| `issuer` | The issuer on the contract date (`build_issuer(zev, as_of)`, SPEC-2026-10-zev-parties §7.1) |
| `representative` | The representative toward the grid operator on the contract date, or `None` |
| `owner_participant` | Deprecated alias of `issuer` (`IssuerView`) |
| `zev` | The ZEV record |
| `consumption_mps` | Consumption/bidirectional metering points from assignments that are current or start in the future |
| `production_mps` | Production metering points from assignments that are current or start in the future |
| `local_tariff_rows` | Active local energy tariffs (rate + calculation display) |
| `billing_interval_display` | Translated billing interval string |
| `contract_date` | Today formatted as `dd.mm.yyyy` |
| `tr` | Translation dict for chosen language |
| `lang` | Language code |
| `local_tariff_notes` | `zev.local_tariff_notes or ""` |
| `additional_contract_notes` | `zev.additional_contract_notes or ""` |

**Local tariff display:** `_build_local_tariff_display(zev, lang, tr)` iterates active local-energy tariffs, handles both fixed-price and percentage-of-energy billing modes. For percentage mode, it computes effective Rp/kWh by multiplying the percentage by the sum of active grid-tariff HT/flat prices.

---

## 8. Invoice PDF generation

**Module:** `invoices.pdf`

Template: `TEMPLATE_NAME = "invoices/invoice_pdf.html"` — editable by admins via the PDF template API.

**Context built by `_build_template_context(invoice)`:**
- Loads `AppSettings.load()` for date formatting
- Language: `invoice.zev.invoice_language or "de"`, uses `INVOICE_TRANSLATIONS[lang]`
- Dates formatted as `_format_date_value(date, app_settings.date_format_short)` for invoice_date, period_start, period_end, due_date
- Includes: invoice, `vat_rate_percent` (`invoice.vat_rate × 100`), items grouped by category (`grouped_items`), zev, participant, issuer, recipient, representative, owner_participant (deprecated alias), QR-Rechnung SVG, `inline_qr_payment` flag, invoice-number prefix/suffix split, localized `status_display`, energy comparison chart SVG, hourly profile chart SVG, energy-flow Sankey SVG, energy summary KPIs, savings data, and the translation dict (`tr`)

`generate_pdf(invoice)` renders HTML via `_render_template()`, which prefers a DB `PdfTemplate` override (rendered with `Template(content).render(Context(context))`) and falls back to `render_to_string()` for the on-disk default, then converts to PDF/A-3b via `render_pdf()` (`invoices/pdf_render.py`, shared with contract/annual-statement/financial-summary rendering).
`save_invoice_pdf(invoice)` attaches `invoice_{number}.pdf`, writing only `pdf_file`, `pdf_status` and `updated_at` when status and party copies still match. Publication conflicts retry once; rejected files are cleaned up without undoing workflow changes or recreating deleted rows ([invoice lifecycle §8.1](2026-03-invoice-lifecycle-and-communication.md#81-pipeline)).

---

## 9. Frontend

Record tables for VAT, OAuth providers, accounts, access credentials and communities use the shared sorting contract in [management-page design §7.2](2026-04-frontend-management-page-design.md#72-information-architecture-rules). Sorting uses raw values (numbers, dates and identities); actions remain attached to their original records and are not sortable.

Record actions follow the [management-page icon contract](2026-04-frontend-management-page-design.md#43-icon-contract).
Account and dynamic-source overflow use an ellipsis.

### 9.1 AppSettings provider

**File:** `frontend/src/lib/appSettings.tsx`

- `useAppSettings()` provides `{ settings, hasSettings, query, isLoading, isError, applySettings }`. `hasSettings` is true when the query holds server data. Otherwise `settings` supplies display defaults. `query` exposes `data`, `isFetched`, `isFetching`, `isPaused` and `refetch` for load and retry notices. Pending password setup disables fetching and loading/error indicators. For other authenticated users the initial load stays pending while offline. Authenticated fetch failures set `isError`, including failed refreshes with cached settings.
- Regional, MFA, analytics and privacy saves call `applySettings(data)`. It checks `isCurrentSession()` and caches the admin response under `queryKeys.auth.appSettings()` unless the cached `updated_at` is newer, even within the same millisecond. Skipping that write preserves any refresh error. Restart an overlapping GET to pick up other edits and prevent an older read from undoing the save. A late response after a session change returns `false` and leaves the new session's cache untouched.
- `DEFAULT_APP_SETTINGS`: `date_format_short: 'dd.MM.yyyy'`, `date_format_long: 'd MMMM yyyy'`, `date_time_format: 'dd.MM.yyyy HH:mm'`. Defaults omit MFA policy fields.
- `SHORT_DATE_FORMAT_OPTIONS`, `LONG_DATE_FORMAT_OPTIONS`, `DATE_TIME_FORMAT_OPTIONS` — arrays of `{ value, label }` for dropdowns.
- `formatDateByPattern(value, pattern)` — Formats ISO dates using the configured pattern. Month names use the app's Swiss locale.
- `formatShortDate(value, settings)` — Convenience wrapper.
- `formatDateTime(value, settings)` — Formats ISO datetime strings.

### 9.2 Admin routes

All admin routes are nested under `/admin/*` and wrapped with `<ProtectedRoute allowedRoles={['admin']}>`.
The admin console is organized into four hubs with routed sections; legacy URLs redirect to the matching section:

| Route | Page component | Purpose |
|---|---|---|
| `/admin` | `AdminOverviewHubPage` | Overview hub (default tab `overview`) |
| `/admin/overview` | `AdminOverviewHubPage tab="overview"` | KPIs dashboard (embedded `AdminDashboardPage`, see §9.3) |
| `/admin/zevs` | `AdminOverviewHubPage tab="zevs"` | ZEV list (embedded `ZevListPage`; “Missing or invalid IBAN” issue text (`IssueText`, no capsule) when `bank_iban` is missing or invalid — IBAN status only, not overall setup or period readiness) |
| `/admin/invoices` | `AdminOverviewHubPage tab="invoices"` | All invoices (embedded `AdminInvoicesContent`) |
| `/admin/dynamic-sources` | `AdminOverviewHubPage tab="dynamic-sources"` | Global dynamic price-source health and operations (`AdminDynamicSourcesPanel`; see the dynamic-tariff spec §10) |
| `/admin/audit` | `AdminOverviewHubPage tab="audit"` | Platform audit log with filtered JSON export (embedded `AuditLogsPage scope="admin"`) |
| `/admin/health` | `AdminOverviewHubPage tab="health"` | System health (`AdminSystemHealthPanel`, see §9.3a) |
| `/admin/accounts` | `AdminAccountsHubPage` | Accounts hub (default tab `users`) |
| `/admin/accounts/users` · `/admin/accounts/api-keys` | `AdminAccountsHubPage tab=…` | Embedded `AdminAccountsPage` / `AdminApiKeysPage` |
| `/admin/templates` | `AdminTemplatesHubPage` | Templates hub (default category `pdf`) |
| `/admin/templates/pdf` · `/admin/templates/email` | `AdminTemplatesHubPage tab=…` | Embedded `AdminPdfTemplatesPage` / `AdminEmailTemplatesPage` |
| `/admin/system-settings` | `AdminSystemSettingsPage` | Standard settings tabs including privacy (§9.4) |

Legacy routes `/admin/settings/regional`, `/admin/settings/vat`, `/admin/features`,
`/admin/oauth`, `/admin/audit-logs`, `/admin/api-keys`, `/admin/pdf-templates`,
and `/admin/email-templates` remain available as redirects into the
corresponding hub tab or `/admin/system-settings` tab.

Hub tab navigation uses `usePageNavigation`, retaining unrelated query
parameters and the hash. Routed hubs keep replace history; System keeps
query-based push history (the default Regional tab removes only `tab`).
Admin invoice numbers use the shared invoice link. Detail returns admins to
the platform invoice tab. The list retains DataTable sorting and pagination
over the full dataset. The Total heading names CHF. For rows permitting
`delete`, `IconActionButton` shows a trash icon and includes the invoice number
and community in the accessible name and tooltip. The confirmation repeats both
alongside the participant name.

The Accounts and ZEV tables have a single **Needs attention** key below
the visible rows when they show MFA or IBAN warning triangles. On the
Dynamic prices tab the hub supplies the heading. **New source** moves
from the empty state to the toolbar once sources exist.

The Overview hub's header description follows the active tab and names the
platform-wide scope.

### 9.3 AdminDashboardPage

**File:** `frontend/src/pages/AdminDashboardPage.tsx`

- `AdminOverviewHubPage` renders the Overview tab with `embedded` and supplies the header. The standalone header remains visible during loading, errors and empty states.
- `fetchDashboardStats` refreshes `queryKeys.invoices.dashboard()` every 30 seconds. A failed refresh keeps cached statistics visible with a retry notice.
- Three `StatCard` components show ZEVs, participants and total revenue. The dark revenue card uses `formatChfAmount` with `currency="CHF"` and spans the next row at viewport widths up to 56rem.
- The breakdowns stack unless two 26rem columns fit with their gap.
- The invoice breakdown links to `/admin/invoices`. A description list shows counts in order of draft, approved, sent, paid and cancelled. A translated hint explains that shares include cancelled invoices. Each decorative bar shows its count divided by the sum of all five counts. A zero total leaves all bars empty. Forced colours use `CanvasText` for the fill.
- Email statistics link to `/admin/health`. A two-column grid of flat `StatCard` components counts all `EmailLog` attempts. Total and zero counts are neutral. Positive sent, pending and failed counts use success, warning and danger respectively. A fifth card shows **Delivery unknown** in the warning tone only when `emails.unknown` is positive.

### 9.3a AdminSystemHealthPanel

**File:** `frontend/src/pages/AdminSystemHealthPanel.tsx`

- Query: `useQuery({ queryKey: queryKeys.auth.systemHealth(), queryFn: fetchSystemHealth, staleTime: 60_000 })`
  — a point-in-time snapshot fetched when the tab opens, no auto-refresh.
- Seven probe cards in `.grid.grid-3` show a dot beside the translated status
  below the title. The dot is green for `ok`, muted for `unknown` and matches
  the warning text for `degraded`. Screen readers get the status text once.
  The cards cover
  Database (engine + `formatBytes` size; SQLite uses page count × page size,
  including in-memory databases), Celery (workers responding, Valkey/Redis
  default-queue depth shown even at zero and hidden when unknown,
  exception-class-only `detail` on broker errors), MFA
  (whether its encryption key is configured and well-formed), Backups (latest successful backup,
  staleness, and whether creation is blocked by a missing required key or a
  rejected key), Energy data (feature and source health), and Email (backend
  mode label) and OAuth and access links (server key configuration only,
  with a separate [offline check](2026-12-stored-credentials.md) for row readability).
  The Backups card shows the
  unencrypted warning only when plaintext creation is permitted.
- The Energy data card shows `supplementary.status` and [scheduled forecast health](2026-10-live-energy-data.md#65-operations).
- Backend: `GET /api/v1/auth/system-health/` (admin-only; see the access spec
  §10.1). Probes are best-effort — an unreachable broker reports
  `status: "unknown"`, never a 500, mirroring the readiness cockpit's
  soft-gating philosophy.

[Operator alerts](2026-09-observability-logging-and-metrics.md#61-critical-job-alerts)
are configured outside AppSettings and the health response.

### 9.4 AdminSystemSettingsPage

**File:** `frontend/src/pages/AdminSystemSettingsPage.tsx`

- Canonical route: `/admin/system-settings`
- The `tab` query parameter selects the panel.
- Renders one standard Mantine `Tabs` strip (`.app-tabs` contract, bare under the
  page header — no wrapping card, no strip-level description) with one
  `AppTabs.Panel` per tab. Each panel is full-width and carries its own title.
  Inactive panels unmount by default. After a restore submission, the Backups
  panel stays mounted and hidden when inactive until the next preview so
  polling and the outcome survive a tab switch.
- `TAB_ORDER = ['regional', 'features', 'oauth', 'security', 'privacy', 'vat', 'backup']`. `getValidTab()` falls back to `regional`.
- `system-settings-tabs.test.ts` covers tab switching during restore, invalid-tab fallback, privacy edits, [preview loading, cancellation and retry](2026-12-installation-statistics.md#7-acceptance), token URL and map field errors, provider reset, the shared discard prompt, regional load recovery, partial and superseded saves, built-in and custom flag descriptions and query invalidation after toggles.
- **Regional tab:**
    - Show the form only with server settings. Explain a paused initial load and resume when back online. An initial failure offers **Retry**. A failed refresh keeps the form and draft visible with a warning and **Retry**.
    - Form with 3 dropdowns: short date format, long date format, date & time format.
    - Live preview section showing formatted output for a sample date (`2026-03-18`) and datetime (`2026-03-18T14:35:00Z`).
    - Overlay edits on the latest settings. Remove reverted or confirmed edits. Preserve drafts across tab switches and guard unsaved changes and pending saves on navigation away or reload.
    - Disable save without edits. Freeze the form and show progress during submission. PATCH only edited fields via `updateAppSettings` and apply the response through the provider (§9.1). Show an inline error on failure.
    - If newer settings superseded any submitted values, retain only those edits and warn instead of announcing success. **Discard** shows the current settings. Saving again submits the remaining edits. Unrelated newer values do not prevent confirmation.
    - If focus is lost during retry or save, return it to the action when still available, otherwise to the first format.
- **Privacy tab** (#796, #1034)
    - `InstallationStatisticsSection` follows the settings form. Opening its lazy `Disclosure` loads `queryKeys.auth.installationStatisticsPreview()` and shows total and enabled ZEVs, total and current participations and the complete JSON. The preview has no save or enable action.
    - `PrivacySettingsSection` edits four public texts, tile template and credit. Explain foreign transfers and tile visibility. Show localized errors beside the affected field. **Use OpenStreetMap** clears both tile inputs in the draft. Share a navigation guard with Regional, warning before a tab change loses a privacy draft. Send changed fields via `updateAppSettings`, apply the response (§9.1) and invalidate the public notice and map configuration.
    - `PrivacyNotice` calls `fetchPrivacyNotice()` without credentials or referrer. Render plain text with line breaks. Prefer the page language (document language on valid invoices), then the first nonblank translation in `APP_LANGUAGES` order (EN, DE, FR, IT). Mark the text's language. Show a localized placeholder if all four fields are blank. Request failures offer a retry in the page language without blocking the document.
    - `PrivacyPage` at `/privacy` is public with a language selector. Both the login footer and the signed-in sidebar account menu link to it. Invitation and invoice links render the notice inline, including invalid links.
- **Features tab:**
    - Uses `fetchFeatureFlags` with query key `queryKeys.auth.featureFlags()` (`['auth', 'feature-flags']`).
    - Displays the registered feature flags in a table with toggle switches inside the shared `.table-scroll` wrapper. Load states follow the catalogue (§10.2 of SPEC-2026-ui-patterns-and-component-catalog): a `tableRows` `PageSkeleton`, `Notice tone="error"` (`features.loadError`) with **Retry**, and an `EmptyState` titled `features.emptyTitle` when none is registered.
    - At up to 48rem of card content width, stack each flag's name, description and switch. Use the flag name as a stable switch label and associate the description and override hint. Localize all eight built-in descriptions in English, German, French and Italian. Unknown flags retain the server description or a dash when blank. `admin-form-grid.spec.ts` covers the 400px layout, keyboard toggle and server override.
    - A flag whose row has `follows_default` (a flag with a computed default, such as `supplementary_energy_data_enabled`, until an admin chooses) shows its current effective value and a hint that it follows the instance's default; toggling it stores a choice (`follows_default` becomes `false`). Every flag reads as its effective value, so a flag whose `controlled_by_env` is true (a `FEATURE_<NAME>` variable is set) shows the variable's name and a disabled switch. See [ADR 0033](../adr/0033-energy-data-flag-follows-the-integration-key.md).
    - Toggling uses `updateFeatureFlag`. After a successful toggle the flag list, account and admin credential queries, system health, energy data (eligibility, sources, metering points) and the nav's Feasibility and Live entries (`queryKeys.feasibility.enabled()`, `queryKeys.live.enabled()`) refresh.
    - The Accounts hub's second tab is **Tokens & keys** (`/admin/accounts/tokens`; `/admin/accounts/api-keys` and `/admin/api-keys` redirect): API keys, analytics tokens, price feed tokens and energy data tokens of every account with owner, type, scope and status, filters for owner, type and status, and revoke through each kind's endpoint (SPEC-2026-tokens-and-keys §7.4). An empty inventory hides filters. A filtered empty result retains the filters and offers **Clear filters**. Counts appear when the result contains credentials.
    - `price_feed_enabled` (default off) gates [price feed token](2026-12-price-feed.md) creation and authentication. Users can still list and revoke their own tokens, and admins can list and revoke all of them.
    - `analytics_tokens_enabled` (default off) gates creating analytics tokens and authenticating with them ([SPEC-2026-analytics-dataset-api](2026-10-analytics-dataset-api.md) §4.2).
- **OAuth tab:**
    - Uses `fetchOAuthProviderConfigs` with query key `['oauth-provider-configs']`.
    - Displays configured providers in a table with enabled badges and compact Edit/Delete actions. Load states follow the catalogue (§10.2): a `tableRows` `PageSkeleton`, `Notice tone="error"` (`adminSystemSettings.oauth.loadError`) with **Retry**, and an `EmptyState` titled `adminOAuth.emptyTitle` when none is configured (the **Add provider** button stays in the section header).
    - Provider create/edit uses a shared modal form and delete uses `ConfirmDialog`.
      All three writes require [fresh admin confirmation](2026-12-sensitive-action-reauthentication.md).
    - Login and linking use [S256 PKCE](2026-10-account-creation-and-sign-in.md#57-oauth).
      Operators verify that the provider checks the verifier for challenged codes.
      The API rejects a `code_verifier` query parameter in a submitted token URL
      ([HTTP 400](2026-12-api-error-codes.md#contract)). The form keeps its values,
      focuses the token URL and clears the translated error when the URL changes.
      The backend also checks saved URLs before exchange. A PATCH omitting
      `redirect_url` keeps the registered callback.
    - `require_mfa_claim` and `trust_missing_email_verified` are admin-editable,
      audited switches. The MFA claim applies to sign-in and linking. New accounts and
      first local credential setup by email need `email_verified is True`, unless
      `trust_missing_email_verified` is set and the claim is absent (false,
      null and non-boolean values are always refused). Existing accounts
      require explicit linking even for a verified address match. Token and userinfo endpoints must
      be HTTPS outside DEBUG (an unchanged stored URL may be re-saved), resolve
      to public addresses unless `OAUTH_ALLOW_PRIVATE_HOSTS` is set (default
      `DEBUG`, applies to every provider), and are final URLs: redirects are
      refused. For each request `_open_oauth_json` attaches the result of
      `config.net.resolve_destination` to the request. The opener shares a 10 s
      TCP connection budget across those addresses, preserves the HTTP Host
      and TLS hostname and uses a 10 s read timeout. Private providers follow
      the same [direct connection policy](../adr/0055-connect-to-checked-outbound-addresses.md).
      `_open_oauth_json` reads at most 1 MiB + 1 byte and rejects responses over
      1 MiB or non-object JSON before callback processing.
      The callback requires a nonblank string `access_token` before fetching
      userinfo. `_parse_user_info` accepts a string `sub`, or a string/integer
      `id` when `sub` is absent, null or empty (booleans are refused); identifiers
      are limited to 500 characters and cannot be whitespace-only. Missing or
      null email/names become empty strings; other values must be strings within
      the model limits (`email`: 254, `given_name`/`family_name`: 150 each).
      Nonempty email is trimmed, lowercased and syntax-validated. Malformed fields
      redirect with `token_exchange_failed` before account/link writes; a missing
      identifier redirects with `missing_uid`. Already-linked identities can
      sign in without email.
    - `client_secret` is write-only: API responses never contain it (only
      `has_client_secret`), create without a secret is refused (400), and the
      edit form shows the secret field blank with a hint — a blank submit omits
      the key from the PATCH payload so the stored secret stays unchanged.
      Changing the token URL with the secret left blank shows a warning
      that the next sign-in sends the stored secret to that address.
      Omitting the callback URL on edit preserves the custom URL. An explicit
      empty callback requests the generated default.
      `OAuthProvider.client_secret_encrypted` holds Fernet ciphertext under
      `CREDENTIAL_ENCRYPTION_KEYS`. An unreadable secret can be replaced using
      a working key. See [credential storage](2026-12-stored-credentials.md).

- **VAT tab:** renders `VatSettingsSection` (`frontend/src/features/settings/VatSettingsSection.tsx`) — legacy routes see §9.2.

### 9.5 VatSettingsSection (VAT tab)

**File:** `frontend/src/features/settings/VatSettingsSection.tsx`

- Query: `useQuery({ queryKey: ['vat-rates'], queryFn: fetchVatRates })`.
- Layout: a `.page-stack` with **Add VAT rate** beside the rate list heading.
- Load states follow the catalogue (§10.2). The rate list uses a `table`
  `PageSkeleton` while loading and `adminVatSettings.loadError` with Retry
  if the initial load fails. An empty result shows an `EmptyState`.
- Add and Edit open the same `FormModal` at `xs`. Add starts with 8.1%,
  today's business date, and an empty optional end date. Edit loads the selected
  rate. Two `CivilDateInput` controls use the app's date format and calendar
  locale. On submit the percentage is converted to a fraction with
  `(percentage / 100).toFixed(4)`. Save closes the modal and invalidates the
  rate list.
- **Rate table:** inside `.table-card > .table-scroll`, a `data-table` (same shared table styling
  as the Features and OAuth tabs) displays the rate with two decimal places
  (e.g. `8.10 %`). The table shows formatted
  `valid_from` and `valid_to` dates or "Open" for an unset end date. The
  wrapper contains overflow and keeps the header flush with the sheet.
- **Today’s rate:** `Valid today` appears in the rate cell for the row whose
  inclusive validity window covers the current business date. If the list
  loads successfully and has rates but none covers today, a note appears
  above the table.
- **Delete:** Uses `ConfirmDialog` component for destructive confirmation.
- The rate accepts 0–100 with up to four decimal places. Field errors appear
  by the affected control. Other save failures stay in the dialog.

### 9.6 AdminPdfTemplatesPage

**File:** `frontend/src/pages/AdminPdfTemplatesPage.tsx`

- `AdminTemplatesHubPage` renders one standard Mantine `Tabs` strip (`.app-tabs` contract) with two labelled rows — PDF on one line, Email on the next. A fixed tag column keeps both rows left-bound; on narrow screens each tag stacks above its tabs. Tab labels keep font weight `500` in both states so selecting one does not reflow the wrapping rows; the active color and underline still mark the selection. There are no icons. The active tab's `Tabs.Panel` mounts the matching embedded editor; `keepMounted={false}` unmounts the rest. There are no repeated editor titles and no hub description.
- Category routes remain `/admin/templates/{pdf,email}`; `?template=` selects PDF key `invoice`, `contract`, `annual_statement`, or `credit_note`, and email key `invoice_email`, `participant_onboarding`, `email_verification`, `participant_magic_link`, `team_invitation`, `zev_access_invitation`, `zev_access_granted`, or `document_delivered`. Missing, invalid, or other-category values fall back to `invoice` on the PDF route and `invoice_email` on the email route. Tab changes replace the URL, preserving unrelated query parameters.
- The hub passes the selected key as `template`. Both editors use `TemplateNavigation` with `useDraftConfirm` and `DraftNavigationBlock`. Tabs, links and browser history prompt before leaving a changed editor. Navigation that keeps the same editor preserves its draft without prompting. The confirmation opens outside the mobile drawer’s inert content. Reload and tab close use the browser warning. Unmounting a PDF editor aborts pending renders and revokes preview URLs.
- Save and reset use separate mutation keys under the template query key. A pending write blocks edits only to that template, including after leaving and returning. The discard prompt warns that the operation can still complete. A failure while the prompt is open cancels navigation and exposes the error. A failure after departure shows a toast and leaves a dismissible notice on the affected template. Session changes clear those notices and suppress late results.
- Both editors use the shared `.content-with-aside` wrapping flex layout: the editor has a `40rem` basis and grows twice as fast as the reference (`20rem` basis), with a `1.5rem` gap. When both bases no longer fit, the reference moves below the editor and both fill the available width. At container widths up to `61.5rem`, the PDF preview is capped at `40vh` rather than its usual `70vh`, keeping the reference closer. The PDF preview toolbar wraps its controls and rendering status as needed.
- A typed endpoint map selects invoice, contract, annual statement, or credit note; one query, save mutation, and reset mutation serve the selected PDF template.
- The selected template shows `Built-in default` without a DB override or `Customized` with one. `TemplateSourceStatus` (`templates.source.*`) displays this persisted state separately from unsaved editor changes; shared `useTemplateDraft` accepts clean background updates while preserving dirty buffers. A large monospace `TemplateTextarea` has an overlay that highlights cataloged `{{ }}`/`{% %}` tokens and shows descriptions/examples on hover. Base-variable lookup ignores whitespace and optional Django filters. Unlisted tokens remain unmarked because valid loop-local variables also occur in the default template; save-time strict validation checks output variables.
- The shared `FieldReference` renders the selected response's backend `fields`: search, occurrence badges, computed examples, and click-to-insert at the caret. Loop tags insert an indented block; Shift-click inserts without moving focus, and the helper leaves the caret at the insertion start.
- `AdminEmailTemplatesPage` shows the English built-in text and explains that saving sets both fields for all languages. Only built-in templates show language hints. Invoice, sign-in, community access and document emails follow the invoice language. Team invitations follow the sender’s app language. Customized templates explain their global scope. Per-community invoice settings still take precedence independently for each field.
- Email Save requires a change to the subject or body. Reverting both fields disables Save again. A live counter includes pasted text and inserted placeholders. An oversized subject shows a translated field error and Save focuses it. Coded API rejections use the same association (`aria-invalid` and `aria-describedby`) without changing the input’s accessible name. Successful writes reset cached language variants before refetching active previews, so an unavailable refresh cannot seed an override with obsolete text.
- **Preview:** `previewPdfTemplateBlob(content, templateType, signal)` POSTs the current editor content to `preview-pdf-template/` with `output: "pdf"`, fetches the returned bytes as a Blob, and renders them through `PdfPreview`. A source toggle displays the submitted template source (escaped in a `<pre>`), not rendered HTML; render errors show an error banner. Abort/revision guards run before and after asynchronous error-body parsing so a superseded error cannot overwrite a newer success or error.
- **Load states (both editors):** the editor card shows a `card` `PageSkeleton` while the template loads, and the field reference beside it shows one too. If the template cannot be loaded, the editor card shows one `Notice tone="error"` (`admin.templateLoadError`) with **Retry** (`refetch`) and the reference stays empty, so the failure is reported once. A failed refresh keeps the loaded editor under the catalogue's refresh warning (`common.refreshError`, with **Retry**; SPEC-2026-ui-patterns-and-component-catalog §10.2). In an open editor, save, reset and preview failures show a `Notice tone="error"` except for subject length errors, which appear beside the field.
- **Save** sends the content string to the matching update endpoint; success toast displays the API `detail` message.
- **Reset to built-in default** (visible only when `is_customized`) confirms the selected template before DELETE. Save and reset use the mutation response as the saved state and update the query cache, retaining its field catalog; an in-flight GET is cancelled so a stale response cannot replace that state. If the cache no longer holds the catalog, the active editor requests it again. Cancel leaves the buffer intact; a failed mutation leaves the draft and source available for retry. Failures show one inline error with the backend validation message when available (including unaltered template variable names); other failures use the shared API error formatter with a translated fallback. Pending mutations disable conflicting edits and insertion. Background refetch preserves a dirty editor buffer.

### 9.7 ZevSettingsPage (per-community)

**File:** `frontend/src/pages/ZevSettingsPage.tsx`

Accessible to `admin`, community managers and viewers at `/zev-settings` (General) and
`/zev-settings/:tab`. The `h1` is "Settings" on every tab with a description true for every role
(details, people, billing and documents of the community); the browser tab title adds the tab
("Billing & payment · Settings · Community – openZEV", `PageHeader` `documentTitle`). The disabled-ZEV
message is a shared `Notice` (warning) with the admin's *Reactivate* action (`actions`). `ZevSettingsTabRoute` rejects unknown tabs. Uses the
globally selected ZEV from `useManagedZev()`; the three editing tabs share one
draft and saved baseline tied to a ZEV id and selection epoch, with derived dirty
state, persisted through a single save bar (one PATCH). Tab switches preserve
the draft; same-ZEV refresh preserves a dirty draft and is accepted when
clean; selecting another ZEV re-initializes and clears errors before editing
is possible. Save validates the whole draft and sends only changes from the baseline
for the captured ZEV id and epoch. Both editors use `changedZevFields` and send
`grid_operator` and `grid_operator_elcom_id` together if either changed, including
a null id for a typed name. On success the returned `Zev`
becomes draft and baseline, the list cache entry is updated in place, and list
+ both readiness queries invalidate. A refetch older than the accepted save's
`updated_at` cannot replace its draft. Late responses for a previous selection
never touch the new draft. Discard restores the baseline with no request.
Switching communities confirms while dirty through `Layout`; leaving settings
through an in-app route uses a navigation blocker, while tab switches proceed.
Browser reload and close use `beforeunload`. A pending save disables controls and actions for its
own draft only. `ZevGeneralSettingsFields` accepts `group: general | billing |
documents`; omitting it renders every group for existing full-form consumers.
Every validated control carries a `data-zev-field` anchor for focus jumps.

- **General** (`general`): name, start date, ZEV type, grid operator (including
  ElCom ID and tariff-source URL), grid connection point.
  The grid-connection section uses Mantine `TextInput` for postal code,
  tariff-source URL, and connection point, plus `GridOperatorField` autocomplete.
  Name, start date and ZEV type share one three-column row (`grid-3`, one column at 400 px) under no caption; the
  start date's `CivilDateInput` has `clearable={false}` because `Zev.start_date` is required. The grid-connection
  section's two-column grid aligns fields at the top, with descriptions below the
  controls and a full-width tariff URL whose guidance ends in a `.text-link` to `/tariffs` (the import runs there; omitted when `readOnly`). Native fields, autocomplete, and the
  shared civil-date picker inherit the same field tokens and neutral border;
  no caller-specific Mantine size prop is required. URL placeholders are
  translated in all four locales.
- **Billing & payment** (`billing`): three captioned `.form-section`s, no box
  inside the sheet (SPEC-2026-10-ui-patterns §8.1). *Invoices*: billing
  interval, invoice language, payment term, invoice- and credit-note-number
  prefixes (one even three-column grid), `itemize_tariff_bands` and
  `participant_invoice_access` (one-sentence helper each; the long
  explanations are in the user guide). *Payment recipient*: bank name (internal
  only) and IBAN, a note that the creditor address on QR-bills is the invoice
  issuer's, linking to the People tab, and the IBAN hint. An ordinary CH/LI IBAN
  enables **Add a payment reference to new invoices** (SCOR, on for new
  ZEVs). A QR-IBAN hides the checkbox without changing the saved preference.
  A hint explains that QRR applies automatically. Enter the six-digit prefix if the bank supplies one.
  The admin edit dialog shows field errors inline, reserves the banner for
  other errors and prevents dismissal while saving. The row at opening is the
  baseline. In both the admin list and settings, edit, enable and disable replace
  the cached row with the response. Purge removes it. A failed list refresh keeps the updated rows
  and offers Retry (`zev-manage-action.test.ts`, 9 cases).
  *VAT and rounding*:
  VAT treatment (`vat_mode`, its explanatory hint only for the fold-in mode),
  VAT number (only when registered) and rounding. An invalid IBAN shows its
  error under the field and focuses it on save.
- **Documents & emails** (`documents`): three `.form-section`s — *Invoice email*
  (`ZevEmailTemplateFields`, which asks for the shipped default in the draft's
  invoice language, `GET …/email-template/invoice_email/?language=`; the source
  badge sits beside the label, the reset/customise action is a quiet button at
  the row's end, and only what saving will do is stated — the save bar carries
  "unsaved changes"), *Contract PDF* (`local_tariff_notes`,
  `additional_contract_notes`, labelled fields, one note saying where they
  print) and *Notes* (`notes`, internal, with a note saying it appears on no
  document).
- **Energy data** (`energy`) shows `ZevEnergySources`. The tab appears when
  supplementary energy data is enabled or the route selects it directly.
  The tab accepts `?source=<id>` to open a source in the
  selected community. See [Live energy data](2026-10-live-energy-data.md).
- **Audit log** (`audit`): embedded `AuditLogsPage scope="owner"`, locked to
  the selected ZEV; no platform-wide log. One filter row (search, category,
  actor, status, date range) and a filtered JSON download.
  See `2026-05-audit-log-and-operational-traceability.md` §7.1.
- **Export / transfer** (`export`): a "Transfer archive" card that opens `ZevExportModal` for the
  selected ZEV, and a card that deactivates the ZEV (quiet destructive action, `ConfirmDialog`; only an
  admin can reactivate, which the card and the confirmation say with one composed sentence).
  The export dialog shares the page navigation guard so an unsaved settings draft
  stays protected. See [transfer §9](2026-08-zev-transfer-archive.md) for the dialog and its section choices. Import is on
  the platform ZEVs tab (the card links admins there).

**Cross-tab validation:** `attemptSave` runs `validateZevForm` over the whole
draft first (required name/start date, IBAN checksum, six-digit or blank bank prefix, required payment term 1–365
integer, VAT number required when registered, and email subject at most 500 Unicode code points after trimming outer whitespace). On failure the
page sets per-field inline messages (`fieldErrors`, cleared per field on
edit), navigates to the first invalid field's tab (`ZEV_FIELD_TABS`), and
focuses it via its `data-zev-field` anchor after the target tab and error UI
render and pending-save controls are enabled. The hidden VAT number falls back
to the VAT mode; the ElCom ID falls back to the grid-operator autocomplete.
DRF 400 payloads go through the same jump via `parseZevFieldErrors` + the
flattened generic banner. Every editable field exposes its inline server error
through `aria-invalid` and `aria-describedby`; grid-operator name and ElCom ID
errors share the autocomplete. Email subject and body errors appear beside
their fields even when a field uses the platform default. Focus prefers the
input/textarea over reset actions; an inherited email field falls back to
its Customize button, and dates use their date-picker trigger.

**Save bar:** one compact sticky bottom bar (`.zev-settings-save-bar`,
opaque `var(--surface-card)`, safe-area padding), rendered on every tab only
while dirty, saving, or showing a save error — `Unsaved changes in <tabs>` (`dirtyZevTabs`:
the General, Billing and Documents tabs holding edits, each also marked with a dot in the tab
strip) plus `Discard` / `Save` (saving shows the saving label with both actions
disabled; the two short actions keep the bar to two rows on a phone). Leaving settings and
switching communities ask with the standard discard dialog (`common.unsavedChanges.*`, danger style). Returning the draft to its baseline clears a stale save error and
hides the bar. On editing tabs the external Save button submits the active form
with native constraint validation disabled, so click and Enter use the same
whole-draft validation. Audit and Export keep the same in-place actions; no
back-to-settings detour. Disabled ZEVs are fully read-only for owners; admins
keep edit rights.

**Email template fields** (via `ZevEmailTemplateFields`):
- **Draft:** Subject and body change independently. An inherited field shows the platform text read-only (DB override when present, otherwise the hardcoded default); `Customize` seeds its editor with that text. `Use platform default` stages `''`; Save persists it and Discard restores the saved value. Clearing an editor while typing keeps it mounted and focused, even when the saved field inherits the default. `ZevSettingsPage` increments `emailEditorRevision` on a successful save or Discard and passes it as `resetRevision`; only that explicit reset clears both fields’ local editing modes. Community changes remount the fields using the ZEV id and selection epoch.
- **Source:** Each field's badge reports its saved source (`Using platform default` / `Customized for this ZEV`) via the shared `TemplateSourceStatus` labels (`templates.source.*`), decoupled from the ZEV settings copy so rewording one surface cannot silently change the other. Draft changes show a separate `Unsaved changes` cue; a cleared unsaved field says inheritance starts after Save. Text matching today's platform default still counts as a saved override. Notes fields have no source badges.
- **Validation:** Inline subject/body errors stay beside their fields, including inherited fields. The admin community edit dialog uses the same `validateZevForm` subject check. Both editors request the fallback in the draft invoice language (default `de`). Managers and viewers can read the fallback (`HasZevAccess` on the `invoice_email` detail GET); a failed fetch shows one `Notice tone="error"` (`pages.zevSettings.emailTemplateLoadError`, with **Retry**) in place of the `Insert field` toggle and permits customization from a blank editor; while the fallback loads, a `lines` `PageSkeleton` stands in that place.
- **Field insertion:** The shared `FieldReference` hides behind an `Insert field` toggle (default closed; with no editor focused and the body on default, a token click starts the body from the default text on a new line). Open, it renders from the owner-readable global response's `fields` catalog with search, examples, occurrence badges, and caret insertion for all nine invoice email placeholders from `backend/invoices/field_catalog_data.py`. The same component is used by both admin email and PDF editors. Enter in the live search does not submit the surrounding settings or admin edit form. Enter on a token button still inserts it and form submission from ordinary inputs remains available.

### 9.8 TypeScript types

**File:** `frontend/src/types/api.ts`

```typescript
type ShortDateFormat = 'dd.MM.yyyy' | 'dd/MM/yyyy' | 'MM/dd/yyyy' | 'yyyy-MM-dd'
type LongDateFormat = 'd MMMM yyyy' | 'd. MMMM yyyy' | 'MMMM d, yyyy' | 'yyyy-MM-dd'
type DateTimeFormat = 'dd.MM.yyyy HH:mm' | 'dd/MM/yyyy HH:mm' | 'MM/dd/yyyy HH:mm' | 'yyyy-MM-dd HH:mm'

type PrivacyNotices = Record<'en' | 'de' | 'fr' | 'it', string>
type PrivacySettings = Partial<Record<`privacy_notice_${keyof PrivacyNotices}` | 'map_tile_url' | 'map_tile_attribution', string>>

interface AppSettings extends PrivacySettings {
    date_format_short: ShortDateFormat
    date_format_long: LongDateFormat
    date_time_format: DateTimeFormat
    mfa_required?: boolean          // admin-only; absent for everyone else
    mfa_grace_period_days?: number  // admin-only; absent for everyone else
    analytics_min_participants_for_aggregate?: number | null
    analytics_min_participants_default?: number
    analytics_min_participants_floor?: number
    updated_at: string
}

interface AppSettingsInput extends PrivacySettings {
    date_format_short?: ShortDateFormat
    date_format_long?: LongDateFormat
    date_time_format?: DateTimeFormat
    mfa_required?: boolean
    mfa_grace_period_days?: number
    analytics_min_participants_for_aggregate?: number | null
}

interface VatRate {
    id: number
    rate: string        // decimal string e.g. "0.0810"
    valid_from: string
    valid_to?: string | null
    created_at: string
    updated_at: string
}

interface VatRateInput {
    rate: string
    valid_from: string
    valid_to?: string | null
}

interface DashboardStats {
    zevs: { total: number }
    participants: { total: number }
    invoices: {
        draft: number; approved: number; sent: number; paid: number; cancelled: number
        total_revenue: number
    }
    emails: { total: number; sent: number; failed: number; pending: number; unknown: number }
    recent_invoices: Array<{
        invoice_number: string; participant_name: string; zev_name: string
        total_chf: number; status: string; created_at: string
    }>
}

interface EmailTemplateResponse {
    template_key: string
    subject: string
    body: string
    is_customized: boolean
    detail?: string
    fields: TemplateFieldGroup[]
}

type EmailTemplateMutationResponse = Omit<EmailTemplateResponse, 'fields'> & { detail: string }
```

### 9.9 API client functions

**File:** `frontend/src/lib/api/invoices.ts` (settings/auth functions live in `frontend/src/lib/api/auth.ts`)

| Function | Method | Endpoint |
|---|---|---|
| `fetchAppSettings()` | GET | `/auth/app-settings/` |
| `fetchInstallationStatisticsPreview(signal)` | GET | `/auth/installation-statistics/preview/` |
| `fetchPrivacyNotice()` in `lib/api/public.ts` | GET | `/auth/privacy-notice/` |
| `updateAppSettings(payload)` | PATCH | `/auth/app-settings/` |
| `fetchVatRates()` | GET | `/auth/vat-rates/` |
| `createVatRate(payload)` | POST | `/auth/vat-rates/` |
| `updateVatRate(id, payload)` | PATCH | `/auth/vat-rates/{id}/` |
| `deleteVatRate(id)` | DELETE | `/auth/vat-rates/{id}/` |
| `fetchDashboardStats()` | GET | `/invoices/invoices/dashboard/` |
| `fetchInvoicePdfTemplate()` | GET | `/invoices/invoices/pdf-template/` |
| `updateInvoicePdfTemplate(content)` | PATCH | `/invoices/invoices/pdf-template/` |
| `resetInvoicePdfTemplate()` | DELETE | `/invoices/invoices/pdf-template/` |
| `fetchContractPdfTemplate()` | GET | `/invoices/invoices/contract-pdf-template/` |
| `updateContractPdfTemplate(content)` | PATCH | `/invoices/invoices/contract-pdf-template/` |
| `resetContractPdfTemplate()` | DELETE | `/invoices/invoices/contract-pdf-template/` |
| `fetchAnnualStatementPdfTemplate()` | GET | `/invoices/invoices/annual-statement-pdf-template/` |
| `updateAnnualStatementPdfTemplate(content)` | PATCH | `/invoices/invoices/annual-statement-pdf-template/` |
| `resetAnnualStatementPdfTemplate()` | DELETE | `/invoices/invoices/annual-statement-pdf-template/` |
| `previewPdfTemplateBlob(content, templateType, signal)` | POST | `/invoices/invoices/preview-pdf-template/` |
| `fetchEmailTemplate(templateKey)` | GET | `/invoices/invoices/email-template/{key}/` |
| `updateEmailTemplate(templateKey, subject, body)` | PATCH | `/invoices/invoices/email-template/{key}/` |
| `resetEmailTemplate(templateKey)` | DELETE | `/invoices/invoices/email-template/{key}/` |

---

## 10. Django Admin

**File:** `backend/accounts/admin.py`

| Admin class | Model | list_display |
|---|---|---|
| `CustomUserAdmin` | `User` | `username`, `email`, `first_name`, `last_name`, `role`, `is_active` |
| `AppSettingsAdmin` | `AppSettings` | `date_format_short`, `date_format_long`, `date_time_format`, `updated_at` |
| `VatRateAdmin` | `VatRate` | `rate`, `valid_from`, `valid_to`, `updated_at` (ordering: `-valid_from`, `-created_at`) |

The optional Django admin uses `StaffSite` and refuses staff with pending password
setup at login and on existing sessions. `CustomUserAdmin` exposes `role` and
read-only `must_change_password`. Creating a user here with a usable password
requires [first password setup](2026-03-community-and-access.md#58-first-password-setup).

---

## 11. Cross-cutting: date formatting in generated documents

Both invoice PDFs and invoice emails use `AppSettings.load()` to resolve the active `date_format_short` at render time.

- **Invoice PDF:** `_format_date_value(date, app_settings.date_format_short)` in `invoices.pdf._build_template_context` for `invoice_date`, `period_start`, `period_end`, `due_date`.
- **Invoice email:** `invoices.tasks.send_invoice_email_task` formats `period_start`, `period_end`, and `due_date` with the active short-date pattern; `due_date` is an empty string when the invoice has none.
- **Frontend:** All date rendering uses `formatDateByPattern()` / `formatShortDate()` / `formatDateTime()` from `appSettings.tsx`, which reads from the React context backed by the GET endpoint.

Changing date formats does NOT retroactively modify already-generated PDF files or previously sent emails — it only affects future rendering.

---

## 12. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Wrong VAT rate selected for invoice period | High | Non-overlapping validation in `clean()`. `active_for_day()` returns deterministic result. Test coverage for boundary dates. |
| Unauthorized settings changes | High | Admin routes use frontend role guards; backend settings, dashboard, PDF templates, email list, and email mutations use `IsAdmin`. Only invoice-email detail GET uses `HasZevAccess`; participants and guests remain denied. |
| Template regressions in generated PDFs | Medium | Admin can edit and preview HTML template. Template is a Django template file readable in plain text. |
| Email template rendering failure | Medium | On `KeyError`/`ValueError`, the invoice-email task falls back to the shipped defaults and logs a warning; other uncaught formatting errors are not guaranteed to degrade gracefully. |
| VAT overlap allowing double taxation | High | `clean()` checks all existing ranges. `full_clean()` called in `save()`. API wraps validation errors for clear feedback. |
| Document-counter rewind on settings save | High — number reuse or invoice-generation failures | Read-only API counters and updates restricted to validated settings (§4.3). |

---

## 13. Test plan

### 13.1 Backend — `accounts/tests.py`

**`AppSettingsTests`** (5 tests):
| Test | Asserts |
|---|---|
| `test_authenticated_user_can_read_settings` | ZEV owner can GET `/auth/app-settings/` → 200, returns default format values |
| `test_non_admin_read_omits_the_mfa_policy` | With the policy on, a non-admin GET returns exactly `date_format_short`, `date_format_long`, `date_time_format`, `updated_at` |
| `test_admin_read_includes_the_mfa_policy` | Admin GET returns `mfa_required` and `mfa_grace_period_days` alongside the date formats |
| `test_admin_can_update_settings` | Admin PATCH all 3 format fields → 200, response includes the policy fields, `AppSettings.load()` reflects new values |
| `test_non_admin_cannot_update_settings` | ZEV owner PATCH → 403 |

`accounts/test_map_privacy.py` covers the public projection without writes, expired credentials, admin-only changes, audit metadata, the role and flag gates, template validation, partial updates and reset to OpenStreetMap.

**`VatRateSettingsTests`** (4 tests — `setUp` clears the migration-installed defaults so the class owns its VAT fixtures):
| Test | Asserts |
|---|---|
| `test_admin_can_crud_vat_rates` | POST → 201, GET list → 1 result, PATCH rate → 200 with updated value, DELETE → 204 and row gone. Check audit text and the rate diff. |
| `test_non_admin_cannot_manage_vat_rates` | ZEV owner GET → 403, POST → 403 |
| `test_vat_rate_ranges_cannot_overlap` | Pre-existing 2024–2025 rate. POST overlapping 2025-12–2026-12 → 400, error contains "overlap" |
| `test_vat_rate_valid_to_must_be_after_valid_from` | POST with valid_to < valid_from → 400, error contains "valid_to" |

**`accounts/test_vat_rate_seed.py`** (13 tests — drives the real `0015_seed_vat_rates.seed_vat_rates` against historical models):
| Test | Asserts |
|---|---|
| `SeedVatRatesMigrationTests::test_forward_migration_seeds_empty_table` | Real predecessor → new migration installs exactly the two canonical tuples; runtime lookup resolves them |
| `SeedVatRatesMigrationTests::test_reverse_and_reapply_preserve_rates` | Reverse retains rows (incl. an admin edit); reapply adds no duplicate |
| `SeedVatRatesForwardFunctionTests::test_forward_function_is_idempotent` | Second call leaves values, IDs, and timestamps unchanged |
| `SeedVatRatesForwardFunctionTests::test_adds_missing_non_overlapping_default` | Each single existing canonical row gains only its missing counterpart |
| `SeedVatRatesForwardFunctionTests::test_preserves_edited_canonical_rate` | Custom `0.0850` 2024 row unchanged; only the 2018 default added |
| `SeedVatRatesForwardFunctionTests::test_preserves_custom_overlapping_windows` | Open-ended 2025 / pre-2018 and bounded-interior customs preserved per the skip policy |
| `SeedVatRatesForwardFunctionTests::test_preserves_non_overlapping_history` | Bounded 2017 row survives alongside both defaults |
| `SeedVatRatesForwardFunctionTests::test_overlap_boundaries_are_inclusive` | Shared boundary days block insertion; one-day-adjacent rows do not |
| `SeedVatRatesForwardFunctionTests::test_seed_uses_schema_editor_database_alias` | Historical queryset is routed via the supplied (sentinel) alias |
| `SeedVatRatesForwardFunctionTests::test_seed_does_not_modify_existing_invoice` | Persisted invoice fields and line items identical before/after seeding |
| `SeededVatLookupTests::test_lookup_boundaries_against_seeded_table` | `active_for_day` + engine rate for 2017-12-31 / 2018-01-01 / 2023-12-31 / 2024-01-01 / 2026-09-11 |
| `SeededVatLookupTests::test_missing_rate_falls_back_to_zero` | Empty table → `None` lookup and `Decimal("0")` engine rate |
| `SchemaLeftFullyMigratedTests::test_a_user_can_still_be_created_afterwards` | Migration tests use disposable copies so the worker keeps the current schema and can still insert a user |

**`RbacEndpointMatrixTests`** (6 tests):
Tests cover dashboard access (`test_invoice_dashboard_is_admin_only`) confirming admin→200, owner/participant/guest→403. Plus list/create/update/delete/unauthenticated endpoint matrices that include settings-adjacent endpoints.

### 13.1a Template administration backend coverage

- `backend/invoices/test_template_admin.py`: 55 methods across 8 classes cover
  declarative permissions, DENIED mutation audits, admin/ZEV-owner email reads,
  participant `403` and unauthenticated `401` read denials, CRUD validation, and
  catalog responses for every PDF/email detail GET endpoint. PATCH/DELETE tests
  assert the reduced mutation response without recomputed fields. The email list
  is covered separately and intentionally omits `fields`.
- `backend/invoices/test_field_catalog.py`: 14 methods across 3 classes cover
  sample-path resolution, unique/current catalog entries, the four shared
  production email context builders, selected response-key smoke checks, unknown
  keys, and representative preview parity. The shared builders live in
  `backend/invoices/email_context.py`.
- `backend/invoices/test_email_formatting.py` covers configured date formatting,
  per-ZEV subject/body overrides, populated `{due_date}`, and empty `{due_date}`
  when absent, including every invoice-email context key. `test_template_admin.py`
  covers global override CRUD. Magic-link language and all-field send behavior
  are covered in `test_public_invoice_access.py`; onboarding send behavior and
  all-field context coverage are in `zev/test_onboarding.py`; verification
  context coverage is in `accounts/tests.py`.

### 13.1b ZEV settings counter regressions

`backend/zev/test_zev_counters.py` covers stale settings saves and responses,
ignored counter input on create/update, timestamps, and concurrent VAT edits.

### 13.2 Frontend

- AdminSystemSettingsPage: tab selector switches between regional settings, feature flags, OAuth providers, and VAT rates. Regional format selector renders all 4 options per format type, preview updates live, and save mutation calls `updateAppSettings`.
- `frontend/tests/analytics-privacy-section.test.ts` (11 tests): platform default as placeholder and the floor as `min`, a stored value, save payload, clearing sends `null`, six out-of-range inputs refused client-side without a request, disabled until the admin settings load. The card sits under the Security tab below the two-factor policy.
- `frontend/tests/mfa-policy-section.test.ts` (5 cases): disabled controls before loading, initial fetch-error recovery (including `false` and `0`), preserved local edits and the Save payload after a failed refresh, and a polite missing-key or malformed-key warning with disabled controls.
- `frontend/tests/app-settings-provider.test.ts` covers six cases including late admin saves after a session change, paused initial loading, stale reads and same-millisecond saves, initial fetch failure and recovery, retained policy after a failed refresh and in-place retry.
- VatSettingsSection (VAT tab): the dialog validates percentage 0–100, converts
  to a fraction, and retains the draft on save errors. Edit pre-fills the rate.
- `frontend/tests/settings-load-states.test.ts` covers the VAT list's load
  failure, retry, empty state, active row, and dates with no applicable rate.
  It also covers the two-factor status skeleton and recovery action.
- `templates-hub.test.ts` covers the two-row hub, all PDF/email template keys, category switching, and fallbacks. `field-reference.test.ts` covers token parsing, whitespace/filter normalization, syntax-aware occurrence counting, and caret insertion; `zev-email-template-fields.test.ts` checks keyboard focusability, example rendering, catalog loading/error states, insertion into the last-focused subject, and the pending per-field inheritance cue. `admin-email-template-source.test.ts` and `admin-pdf-template-source.test.ts` cover dirty refetches, definitive mutation responses after failed refreshes, reset confirmation, single failure reporting, and preservation of server validation messages. `admin-pdf-template-source.test.ts` also verifies that delayed error bodies from older previews cannot overwrite a newer successful or failed render. `zev-email-template-fields.test.ts` also covers clearing and retyping inherited subject/body text without losing focus; `zev-settings-tabs.test.ts` covers returning to the inherited preview after Discard or Save. `email-template-parity.test.ts` checks frontend/backend email-key parity, tabs, and that every backend email/PDF catalog description key has an English translation; `locale-parity.test.ts` covers structural parity across all four locales. The editor tests also cover unchanged drafts, stale PDF overrides, the Unicode subject boundary, reload warnings, localized preview eviction, pending resets and session-scoped results after departure.
- `screenshots/template-editing.spec.ts` uses mock APIs with the real editors. It checks that both editors share the hub’s single page heading and scoped browser title. It also exercises manager and admin searches, deliberate saves, subject length after token insertion, browser history, mobile navigation, pending and failed writes, and PDF draft protection.
- `locale-parity.test.ts` also checks the annual statement label across navigation,
  the inbox, the report heading and the PDF field reference in German, English, French
  and Italian. The annual and monthly energy labels include the community abbreviation
  used by the field reference (ZEV in German and English, RCP in French and Italian).
- `frontend/tests/admin-dashboard-page.test.ts` covers status order and counts, shares including cancellations, zero totals, unknown deliveries, both links and cached counts with retry after a failed 30-second poll.
- `accounts/test_system_health.py` (20 tests, 26 cases): 401 unauthenticated,
  403 for owner/participant, response shape for all probes, the `credentials` and `mfa` probes
  (unconfigured by default, configured key, malformed key), unknown-broker
  degradation (bounded connection retries and credential-safe diagnostics),
  configured queue selection, empty versus unavailable depth, database and
  zero-worker degradation, Kombu publication failure without reconnect
  retries, and supplementary, live and scheduled forecast sources.
- `system-health-backups.test.ts` checks the difference between a displayed
  zero queue depth and a hidden unknown reading, and the two-factor and OAuth cards
  for configured, missing and malformed keys.
  Forecast cases cover missing counts, zero stale, exactly half versus a majority stale and other causes of degradation.
- `accounts/test_system_health_latency.py` (1 test, 3 cases): with real Kombu
  pidbox nodes on the in-memory transport, the Celery ping returns once every
  bound worker answered and waits out the timeout for a bound worker that does
  not answer and when no worker is bound.
- ZevSettingsPage: `zev-settings-tabs.test.ts` covers shared draft saves, Discard, refresh/version ordering, validation focus, email errors, pending saves across ZEV switches, in-app navigation blocking, audit/export actions, `beforeunload`, and disabled-ZEV read-only. Its real field components cover delayed save rejections, same-tab and cross-tab email editor focus, live IBAN association, and server-error associations for native, autocomplete and date controls. `layout-nav.test.ts` covers dirty community-switch confirmation/cancellation for owners and admins, and clean/current-community switches. `zev-email-template-fields.test.ts` covers field insertion, fallback loading/failure, customization, and read-only mode.

### 13.3 Acceptance criteria

- [x] Platform admin can view and edit regional date formats; changes take effect system-wide for new renderings
- [x] Platform admin can create, edit, and delete VAT rates with non-overlapping validity windows
- [x] VAT rate overlap and invalid date range produce clear error messages
- [x] Non-admin users cannot access VAT management, dashboard, PDF templates, email-template list/mutations, or account management
- [x] ZEV owners can read the global invoice-email detail and its `fields`, but no other global email template; participants and unauthenticated users cannot
- [x] Admin dashboard refreshes ZEV and participant counts, revenue, invoice status counts and shares, and email statistics every 30 seconds
- [x] Admin can view and edit the invoice PDF HTML template through the browser
- [x] ZEV owner can configure billing interval, invoice prefix, language, banking, email templates, and contract notes for their ZEV
- [x] Invoice email resolution falls back per ZEV override → global `invoice_email` override → shipped default; `KeyError`/`ValueError` rendering failures fall back, while other formatting errors are not guaranteed to degrade gracefully
- [x] Contract PDFs render in the ZEV's configured language (de/fr/it/en) and include local tariff notes and additional contract notes
- [x] Invoice PDFs use `AppSettings.date_format_short` for all formatted dates
- [x] Changing settings does not retroactively modify already-generated PDFs or sent emails
