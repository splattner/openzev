# ADR 0011: Asynchronous bulk invoice and PDF generation

- Status: Accepted
- Date: 2026-06-26
- Amended by: [ADR 0059](0059-recover-interrupted-invoice-jobs.md) (batches whose worker was killed)

## Context

`POST /invoices/generate-all/` and `POST /invoices/generate-pdfs-all/` ran the
full billing engine (or WeasyPrint PDF rendering) synchronously inside the
request/response cycle, once per participant. For a ZEV with many participants
and a year-long period this means thousands of meter-reading rows per
participant and multi-second PDF renders, risking gateway timeouts and tying up
web workers. Email delivery already runs asynchronously via Celery (ADR 0004).

## Decision

Run bulk generation asynchronously via Celery, mirroring the email pattern.

- `generate-all` validates input and permissions, then queues
  `generate_zev_invoices_task` and returns `202 Accepted` with
  `{detail, queued: true, participant_count}`.
- `generate-pdfs-all` queues `generate_zev_pdfs_task` and returns `202` with
  `{detail, queued: true, invoice_count}`.
- The view records a `queued` audit event; the task records a final
  `success`/`failed` audit event with `source = celery`, including counts and
  error details. Per-participant failures (e.g. locked invoices) are
  isolated: the batch continues, and the task's audit event reports
  generated/failed counts plus per-participant errors instead of an HTTP 409.
- The frontend shows a "generation started" toast and re-polls the period
  overview a few times so results appear without a manual reload.
- Single-invoice `generate/` stays synchronous: its latency is acceptable and
  immediate 409 feedback for locked invoices is valuable in the UI.

## Consequences

Positive:
- No request timeouts on large ZEVs/periods; web workers stay responsive.
- Operational visibility through queued/success/failed audit events.
- Consistent async architecture with email delivery.

Trade-offs:
- Results are eventually consistent; the UI relies on period-overview refresh
  rather than a direct response payload.
- Engine validation errors surface in the audit log, not as HTTP errors.
- The period overview retains every period-active participant after a partial
  batch failure. The row shows the existing invoice, if any. The final
  `invoice.generate_all` event in the ZEV's Audit Log records generated and
  failed counts and each participant's error. Retrying the batch uses the
  same membership dates and regeneration rules.

## Alternatives considered

1. Keep synchronous generation with a higher gateway timeout.
   - Rejected: does not scale and blocks web workers.
2. Per-participant fan-out (one Celery task per invoice).
   - Rejected for now: complicates completion tracking; a single task per ZEV
     period is sufficient and keeps audit semantics simple.
3. Job-status polling endpoint.
   - Deferred: period-overview already reflects generated invoices; a generic
     job API can be added later if needed.
