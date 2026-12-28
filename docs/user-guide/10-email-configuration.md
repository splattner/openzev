# Email Configuration

## Email Overview

openZEV sends invoice emails in the background. Each community can customize the
subject and body. openZEV records delivery attempts and failures and automatically
retries failed sends up to three times.

![Email delivery and retries](screenshots/08e-billing-emails.png)

## SMTP Configuration (Environment Variables)

Email delivery is configured entirely through environment variables in your `.env` file (or Docker environment). There is no admin UI for SMTP settings.

### Required Variables

| Variable | Purpose | Example |
| --- | --- | --- |
| `EMAIL_BACKEND` | Django email backend class | `django.core.mail.backends.smtp.EmailBackend` |
| `EMAIL_HOST` | SMTP server hostname | `smtp.gmail.com` |
| `EMAIL_PORT` | SMTP server port | `587` |
| `EMAIL_USE_TLS` | Enable TLS encryption | `True` |
| `EMAIL_HOST_USER` | SMTP authentication username | `your-email@gmail.com` |
| `EMAIL_HOST_PASSWORD` | SMTP authentication password or app token | `app-specific-password` |
| `DEFAULT_FROM_EMAIL` | Sender address for all outgoing emails | `openzev@example.com` |
| `EMAIL_TIMEOUT` | Seconds to wait for the SMTP server (optional) | `20` |

### Development vs. Production

| Environment | `EMAIL_BACKEND` value | Effect |
| --- | --- | --- |
| Development | `django.core.mail.backends.console.EmailBackend` | Prints emails to console/logs (no actual delivery) |
| Production | `django.core.mail.backends.smtp.EmailBackend` | Sends emails via configured SMTP server |

Example `.env` for production:

```dotenv
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=your-email@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=openzev@example.com
```

When `DEBUG=False`, `manage.py check` rejects the console backend and an SMTP
configuration without `EMAIL_HOST` or `DEFAULT_FROM_EMAIL`. The production
template includes these variables so mail delivery cannot silently fall back to
container logs.

After changing the email settings, recreate the services that send mail.
For a release, run the command in the directory containing the downloaded
Compose file. For source builds, run it from the repository root.

| Stack | Environment file | Command |
| --- | --- | --- |
| Release | `.env` | `docker compose up -d app worker` |
| Fullstack source build | `backend/.env` | `docker compose -f docker-compose.fullstack.yml -f docker-compose.override.yml up -d app worker` |
| Separate frontend and backend | `backend/.env` | `docker compose up -d backend worker` |

For a fullstack build without an override file, omit `-f docker-compose.override.yml`.

The development stack uses the console backend. Read messages in the
backend and worker logs with `docker compose -f docker-compose.dev.yml logs backend worker`.
Keep SMTP credentials out of the tracked example file.

### Operator alerts

Set `JOB_FAILURE_ALERT_EMAIL=operations@example.org` on every worker, using one
mailbox restricted to installation operators. Leave it empty to disable
[critical job alerts](14-admin-console.md#critical-job-alerts) (the default).
Recreate all workers after changes. Check their startup logs for a warning if
the setting is malformed or contains multiple addresses.
Use the same Valkey cache database and key prefix on every worker for duplicate
suppression. Alerts use the mail backend above and fixed text independent of
community templates.

## Email Templates

Managers customize invoice emails under **ZEV Settings → Documents & emails**.

![Document and email settings](screenshots/06c-zev-documents-settings.png)

Admins set the platform defaults in **Platform → Templates → Email templates**.
Six other templates apply across the platform. They cover onboarding, email
verification, invoice QR sign-in links, community invitations, access notices
and document delivery. See [Email Templates](14-admin-console.md#email-templates)
for their placeholders.

### Template Fields

| Field | Purpose | Default |
| --- | --- | --- |
| **Subject** | Email subject line | `Rechnung {invoice_number} – {zev_name}` (in the community's invoice language, see below) |
| **Body** | Email message body | See default template below |

Set the subject and body independently. **Customize** starts from the platform
text. **Use platform default** clears the override when you save.

A saved override takes precedence even if it matches the current platform
default. Later platform changes affect only inherited fields. **Discard changes**
restores the saved text or inherited preview.

### Template Variables

Use placeholders to personalize emails:

| Placeholder | Replaced With | Example |
| --- | --- | --- |
| `{invoice_number}` | Invoice number | `INV-2026-001` |
| `{zev_name}` | ZEV community name | `Solar Cooperative` |
| `{participant_name}` | Participant full name | `Alice Mueller` |
| `{period_start}` | Billing period start date (formatted per regional settings) | `01.01.2026` |
| `{period_end}` | Billing period end date (formatted per regional settings) | `31.01.2026` |
| `{due_date}` | Payment due date (formatted per regional settings; empty when unset) | `14.02.2026` |
| `{total_chf}` | Invoice total in CHF | `123.45` |
| `{amount_due_chf}` | Amount still to pay in CHF: the total less any credit note applied | `98.45` |
| `{inbox_url}` | Link to the participant's **My documents** page; empty when the participant has no account | `https://app.example.com/me/documents` |

### Default Template

The shipped text follows the community's **invoice language** (Billing &
payment tab): German, French, Italian or English. **Use platform default**
shows it in that language. A text you or the platform administrator saved is
used as written for every language, so it opts out of translation. The English
text is shown below.

**Subject:**
```
Invoice {invoice_number} – {zev_name}
```

**Body:**
```
Dear {participant_name},

Please find your energy invoice for the period {period_start} to {period_end} attached.

Amount due: CHF {amount_due_chf}

Kind regards,
{zev_name}
```

If a template contains an invalid placeholder (typo or unsupported variable), the system logs a warning and falls back to the default template above.

Use plain named placeholders; attribute/item expressions are refused. Templates
may contain up to 20,000 characters. Format widths and precision may contain at
most four digits and have a value no greater than 1,000; larger values also fall
back to the default. Subject and body fall back independently. These limits do
not cap total rendered output; repeating a variable can amplify it.

## Metering alerts

Run the scheduler and worker, configure SMTP and set `FRONTEND_URL` to
the public app address so links open Data Quality. Each active manager
[opts in separately](06-metering-analysis.md#alerts-for-managers).
Messages use fixed text and go only to the manager’s account address.
Delivery is attempted once. If email fails, the bell still shows the event.

## Sending Invoices

When you [send an approved invoice](09-invoice-management.md#sending-invoices-by-email),
openZEV creates a `pending` email log entry and queues the recipient and invoice
for a Celery worker.

### Delivery Process

1. The worker generates the PDF if needed. For each field it uses the community
   override, the platform override or the built-in text, in that order.
2. It attaches `invoice_<number>.pdf` and sends the message through SMTP.
3. When the server accepts the message, openZEV records the send time and
   moves an approved invoice to `Sent`. If the server refuses the message or
   cannot be reached, openZEV records the error and
   [retries automatically](#retry-behavior). If the server's answer is lost,
   [delivery is unknown](#delivery-unknown).

## Email Delivery Status

| Status | Meaning | Action |
| --- | --- | --- |
| **pending** | Queued or being sent | Wait for the status to update |
| **sent** | The SMTP server accepted the message | Check spam filters if it did not arrive |
| **failed** | The mail server refused the email or could not be reached, or sending did not start | Check error, retry or fix recipient email |
| **delivery unknown** | Sending was interrupted and the email may have arrived | [Decide what to do](#delivery-unknown) |

Showing affected invoices from a warning changes the status filter. It never resends an email.

### Email History

Choose **View history** in **Billing → Emails** or **View email history** on
the [invoice row](09-invoice-management.md#email-history). Each attempt shows
the recipient, subject, time, status and any error.

In **Billing → Emails → View history**, managers and admins with write
access can retry the latest attempt if it failed on an approved, sent or
paid invoice. **Retry** uses the original address. It is unavailable if
that address was removed or the participant was anonymised.

## Handling Email Failures

### Email Failed or Not Received

Open **Billing → Emails → View history** and check the latest attempt.
Compare its recipient with the address in [Participants](03-participant-management.md).

- **Failed, correct address.** Wait for [automatic retries](#retry-behavior)
  to finish, then choose **Retry** to send to the same address. This also
  works on a paid invoice if the failed attempt still has a recipient.
- **Wrong or missing address.** Check the participant’s email and correct it
  if needed. Already queued sends, automatic retries and **Retry** still use
  the original address. To use the current address, choose **Send Email** on
  an approved invoice or **More → Resend Email** on a sent invoice. For a
  paid invoice, send the PDF manually.
- **Sent, no message received.** Ask the participant to check their junk folder.
  SMTP acceptance does not confirm arrival in the inbox.
- **Manual delivery.** Download the PDF and deliver it to the participant.
  If the invoice is still approved, choose **More → Mark as Sent**.

### Delivery unknown

If openZEV stops while it is sending an email, or loses the connection before
the mail server answers, it cannot tell whether the email went out. It never sends
such an email again by itself, because the participant could get the invoice twice.
**Send all** leaves the invoice out as well.

The invoice shows **Email delivery unknown** in the period list and on
**Overview**: right away after a lost connection, about half an hour after
openZEV stopped. To settle it:

1. Ask the participant whether the email arrived, or check your mail server's log.
2. Open the invoice with **Review delivery**. If the meter readings also need
   review, the delivery choices appear below the correction notice.
3. Click **Mark as Sent** if it arrived, or **Resend Email** if it did not.

An email that was interrupted earlier, before it went to the mail server, shows
as **Failed** with the note *Interrupted before sending*. It was not sent, so you
can retry it. If the job was still waiting in the queue, this can take four hours
or longer.

### Common Issues

| Problem | Likely Cause | Fix |
| --- | --- | --- |
| Delivery stays `pending` | The worker is waiting or has not recorded an outcome | Check the worker, scheduler and SMTP logs before resending. openZEV [marks interrupted emails](#delivery-unknown) automatically |
| All emails failing | SMTP misconfigured or credentials wrong | Check `.env` and recreate the application and worker containers |
| Emails failing for specific participant | Invalid email address | Update email in [Participants](03-participant-management.md) |
| Emails failing for a whole domain | Provider blocking/rate-limiting | Contact provider, check SPF/DKIM/DMARC records |

## Retry Behavior

If the mail server refuses an email or cannot be reached, Celery retries up to
three times, about 60 seconds apart. Each attempt has its own log entry.
The invoice shows **Sending…** while the next attempt waits. After five minutes
the invoice page stops checking automatically. Refreshing the status there
doesn't send another email. If the last attempt fails, check the address
before retrying manually. An email whose
[delivery is unknown](#delivery-unknown) is never retried automatically.

After a manual retry, the status updates automatically.
If it has not changed after 90 seconds, choose **Check status** to refresh
without sending again. A delay alone does not mean delivery failed.

## Archiving and Compliance

Delivery history lists the most recent attempts first. The daily privacy
sweep clears recipients and error messages after 730 days by default
(`PRIVACY_EMAIL_LOG_RETENTION_DAYS`). A log entry with no recipient cannot
be retried. See [Platform Administration](14-admin-console.md).

## Best Practices

- Preview messages with the console email backend **in development only**.
- Use an app-specific password when the mail provider supports one.
- Failed invoice deliveries appear on **Overview**. Check the attempt history
  under **Billing → Emails** and keep addresses current in
  [Participants](03-participant-management.md).

## Next Steps

- **Send invoices:** [Invoice Management](09-invoice-management.md#sending-invoices-by-email)
- **Manage participants:** [Participant Management](03-participant-management.md)
- **ZEV setup:** [ZEV Setup](02-zev-setup.md)
