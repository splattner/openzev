# ADR 0058: Grant ZEV access to teams of independent accounts

- Status: Proposed
- Date: 2026-12-19
- Extends ADRs 0027, 0028, 0034 and 0035

## Context

An agency may run several communities. Each employee needs an individual
login, and leaving the agency must withdraw all access through it at once.
Billing organisations belong to one ZEV. The agency's roster spans ZEVs.

## Decision

Platform admins provision teams. Team admins control membership, and ZEV
managers control delegation. A manager offers one specific grant or
management through one named organisation. Acceptance by a team admin
applies the offer atomically after rechecking both parties’ authority.
An offer expires within seven days and confers no rights while pending.
Expanding access requires a fresh offer. Managers can reduce or revoke
access immediately and a team admin can leave a community, subject to
the last-manager rule.

An existing account with its own sign-in joins immediately, as with a
personal grant. We trust the provisioned team's admins to assign staff
without a second acceptance step for each employee. Email the person,
including the first admin, and let them leave subject to the last active
admin and last manager rules. New accounts must verify their invitation.

An organisation link follows all current and future issuer and representative
terms until explicitly removed. This avoids manual offboarding at a role
handover and retains the distinction between the agency and a local party.

Evaluate dated grants and managing roles against current membership on
each request. Keep personal grants and participation independent. Protect
logins on joining even an empty team because a later grant applies immediately.
Keep each individual as the audit actor and record their applicable team
paths under the existing audit limits.

## Consequences

A manager can inspect the roster while the team holds access and must trust
its admins with future membership. Adding someone can end their sessions
and revoke keys before they read the notice. Leaving cannot restore those
credentials or participant sign-in links (ADRs 0034 and 0035).
A roster removal can affect several
communities and must preserve their managers atomically. Retain ended grants
and a retired team identity for history, without the roster. A scoped restore
requires explicit handover of live links and never reinstates past delegation.

## Alternatives considered

- Sharing a login loses individual attribution. Copying grants onto users
  complicates revocation and historical changes.
- Relying on a shared team UUID lets another community obtain roster details
  without consent. Restricting grants to insiders excludes independent clients.
- A standing approval limit requires a separate grant step and could let a
  manager restart access after revocation without fresh consent.
- A global billing contact crosses community boundaries. A nullable team
  reference lets each community keep its own contacts and contracts.
- A second account-creation privilege needs its own management workflow.
  Existing platform provisioning is enough for the initial rollout.

[Feature spec](../specs/2026-12-access-teams.md) · [Issue 961](https://github.com/splattner/openzev/issues/961)
