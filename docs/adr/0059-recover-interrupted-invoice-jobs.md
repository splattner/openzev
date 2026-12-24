# ADR 0059: Recover interrupted invoice jobs with deadlines, never with a resend

- Status: Accepted
- Date: 2026-12-22

## Context

Celery acknowledges a job when it starts. A worker that is killed (out of
memory, the end of a container's stop grace, a lost node) takes its job with
it, and no exception handler runs. With a real worker and `SIGKILL` this left:

- invoice and credit note PDFs `pending` for ever, whole batches included;
- an email killed before SMTP with no trace, and one killed during SMTP with a
  `pending` log although the mail server may have accepted it;
- a half-finished `generate-all` that nobody was told about;
- emails the killed worker had fetched but not started, invisible until Valkey
  delivered them again an hour later. Someone who had sent them by hand by then
  caused a duplicate.

Batches mark every document `pending` up front and render one after another, and
jobs queue behind others, so the age of a row says little about its health.

## Decision

- **Pending work has a deadline.** Queueing sets it (`QUEUED_FOR`: four hours,
  or the longest backup plus one hour). A running job moves the deadlines of
  everything it still has to finish to 30 minutes ahead (`RUNNING_FOR`), before
  each step and at most every five minutes.
- **A sweep settles what is past its deadline**, every ten minutes from beat.
  Each update repeats its condition, so a job that renewed its deadline in the
  meantime is left alone. The sweep records and audits. It never renders, sends
  or requeues anything.
- **A late worker still publishes its PDF.** Publication does not depend on
  `pdf_status`.
- **An email attempt is recorded when it is queued and claimed right before the
  message goes to the mail server**, after rendering and connecting. Only one
  job can claim an attempt. A job that is delivered twice, was replaced by a
  newer send or was given up by the sweep sends nothing.
- **Only a message that was certainly not accepted is retried.** A lost attempt
  that was never claimed is `failed`. A claimed one is `unknown`, whether its
  worker died or the connection broke before the server answered, and a person
  decides whether to send again. **Send all** leaves it out.
- **An email that did go out marks its invoice as sent**, by the sweep if the
  worker died in between.
- `generate-all` keeps an `InvoiceGenerationRun` row while it is queued or
  running. One left past its deadline is reported like an aborted batch, and its
  job no longer starts: managers may have billed the period again.

## Consequences

Positive:
- Every interrupted job ends in a state that a manager can see and act on.
- No email goes out twice without a person's decision, except as noted below.

Trade-offs:
- A lost job shows after 30 to 40 minutes if it had started, and after four
  hours or more if it had not.
- The sweep needs the scheduler (beat).
- A worker that hangs for more than 30 minutes while it hands the message over
  can still complete it after a person has sent the invoice again. SMTP
  timeouts make this unlikely; it cannot be excluded.
- During a rolling upgrade, workers of the previous version reject the new email
  and `generate-all` jobs. The sweep reports these, and nothing is sent. An email
  queued before the upgrade is skipped if a newer attempt covers it, but one for
  an invoice that has been sent since looks like a resend and goes out. Letting
  the queue drain first avoids both.

## Alternatives considered

1. `acks_late` with `reject_on_worker_lost`, or `task_retry_on_worker_lost`
   (Celery 5.7).
   - Repeats the job, so it would send an email twice and restart a render that
     ran out of memory. Valkey would also redeliver any job that runs longer
     than its visibility timeout.
2. Compare `updated_at` or the queueing time with a fixed limit.
   - Fails the last invoices of a long batch. `updated_at` also changes for
     other reasons.
3. Track every invoice job in one job table.
   - The documents and email logs already hold the state. Only `generate-all`
     had none.
4. Resend when the mail server probably did not get the message.
   - Nothing in openZEV can tell. Asking the recipient can.
