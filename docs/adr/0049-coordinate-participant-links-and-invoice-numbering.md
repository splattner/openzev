# ADR 0049: Coordinate participant links and invoice numbering

- Status: Accepted
- Date: 2026-12-12
- Related: ADR 0038, ADR 0041

## Context

Generation locks a participant before it needs the ZEV row for numbering.
Link, unlink and participant deletion lock the ZEV before the participant.
ZEV key-share allows both transactions to start, so each can end up waiting
for the other's row.

## Decision

Before taking row locks, generation and issued-invoice replacement take a
shared PostgreSQL transaction advisory lock per ZEV. Link, unlink and
participant deletion take it exclusively. `lock_participant_links` uses
namespace 1641414 and the same signed CRC32 of the ZEV UUID as billing.

## Consequences

Account changes can wait for pricing to finish anywhere in their ZEV.
Generators can still acquire participant locks concurrently. Reading imports
and calculation previews do not take this lock.

## Alternatives considered

Taking the numbering lock before pricing would invert the order with credit
notes, which lock the invoice before the ZEV. A separate advisory lock keeps
that order and allows concurrent foreign-key inserts.
