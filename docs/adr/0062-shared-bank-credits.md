# ADR 0062: One spendable balance per shared bank credit

- Status: Proposed
- Date: 2026-12-27

## Context

Several communities can receive payments on the same account. A short
notification may omit the reference that identifies the community. Two
managers could then assign the same money. A later report may identify the
owner, split an entry into details or reverse a credit.

## Decision

Keep bank rows scoped to the community. Identify a numbered transaction by
account, direction and bank transaction number. Serialize imports by account,
then lock all copies in primary-key order before changing the balance. Refuse
conflicting amounts, currencies or references. A total and its details cannot
both fund bookings.

Count payments on all copies while exposing only local invoice links.
Keep the total spent and each community's share when moving communities.
Reserve spending that has no live copy yet. After a purge, surviving copies
remember the removed bank row's UUID and share so that a scoped restore can
replace the reservation with live payments. Only a backup preserves those
UUIDs, as described in [ADR 0023](0023-backup-archives-preserve-keys.md).

## Consequences

A CHF 100 payment with CHF 35 booked in one community and CHF 5 in another
has CHF 60 left before purge, after purge and after restoring the first
community. The second community never needs the first one's invoices.
Transfers are snapshots. Operators must coordinate moves across instances
and reconcile later bookings. See the [matching and recovery rules](../specs/2026-12-bank-reconciliation-camt054.md).

## Alternatives considered

- Independent balances would allow double booking.
- Closing every other copy on first use would discard legitimate remainders.
- A single shared payment record would put payer data and ownership outside
  the existing community access, retention and backup boundaries.
