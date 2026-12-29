# Notifications

The bell at the top right shows your unread count. Select it to see recent
notifications. Invoice alerts omit amounts. Document alerts can show the
title entered by the sender.

![Open notification bell](screenshots/19-notifications.png)

## What you are told

The bell reports events. For current issues such as missing prices or readings,
check the **Billing** overview and the data quality page.

| You are | You are told when |
|---|---|
| Participant | an invoice is sent to you, a document is delivered to you (an annual statement, a notice, your contract…), an invoice of yours is paid, new data arrived for one of your metering points |
| Manager | an import finished or failed (not the one you started yourself), invoices were generated for a period or the generation failed, or the daily check found a new gap in assigned metering days |

Participant notifications appear as soon as the membership is linked to your
account, even before its start date. Invoice and document notifications open
**My documents**. Unread notifications for imports on the same meter and day
combine the dates covered.

## Missing metering days

Select a gap alert to open **Data Quality** for the community and the dates
with missing readings. Two points without readings on the same day count as two
missing days. The alert records what the check found. A later import may
already have fixed it.

See [Alerts for managers](06-metering-analysis.md#alerts-for-managers) for what
is checked and how to turn on email.

## Using the bell

- Selecting an unread notification marks it as read and follows its link, if available.
- **Unread only** appears when you have more than 20 notifications. Reopening the bell clears the filter.
- Import and invoice generation notifications open the relevant community without changing your saved preference.
- **Mark all as read** clears the count. It appears only when you have unread notifications.
- If loading fails, select **Retry**. Previously loaded notifications stay visible during a temporary connection failure.
- The count updates about once a minute while the page is open.

Notifications disappear when the relevant participation or management access
ends or the community is disabled. Restoring access makes any retained
notifications visible again. After leaving a community, open **My documents**
to find delivered documents that have not been withdrawn.

## How long they are kept

By default, openZEV deletes read notifications 30 days after you read them and unread ones after 180 days. See [Platform Administration](14-admin-console.md) for retention settings.
