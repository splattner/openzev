# Participant retention and anonymisation

- Spec ID: SPEC-2026-12-participant-retention
- Status: Completed
- Scope: Major
- Type: Change
- Owners: Core maintainers
- Created: 2026-12-12
- Related issue: [#793](https://github.com/splattner/openzev/issues/793)
- Related ADRs: 0027, 0028, 0037, 0038, 0045, 0049
- Impacted areas: backend, frontend, docs

## 1. Problem and outcome

Deleting a membership could delete even a paid invoice and its payment trail.
Protect accounting data at the foreign keys. Give operators a separate,
irreversible way to remove the live billing contact after the last settlement.

## 2. Scope

A departure is still recorded by dating the membership and assignments.
Anonymisation applies to one ended membership. It does not erase accounts,
other memberships, dated roles, accounting records, earlier audit snapshots,
email logs, notifications, exports or backups. No retention deadline, bulk
process or legal guarantee is implied.

## 3. Actors and scope

`ParticipantViewSet` uses `IsAuthenticated` and `BaseZevScopedPermission`.
Platform admins may write in any community. Managers can write in a managed,
enabled community. Viewers and participant-only accounts cannot perform either
action. Recheck authority and disabled state after acquiring the existing
manager-removal and party → account → participant locks. Preserve the last
manager rule. Resolve the target through the scoped queryset before returning
any retention details. The manager guard acquires the exclusive participant-link
lock before any row locks ([ADR 0049](../adr/0049-coordinate-participant-links-and-invoice-numbering.md)).
An in-flight generation can finish numbering its invoice before removal checks billing.

## 4. Data model

- `Invoice.participant` and `Credit.participant` use Django `PROTECT` at every
  status, even draft, cancelled or without a source invoice. This covers
  queryset deletes and Django admin. The disabled-community purge still deletes
  applications, credits and invoices explicitly before the community.
- `Participant.anonymized_at` is a nullable, non-editable DateTimeField. Existing
  rows start null. An anonymised row cannot have a user. Transfer archives carry
  the timestamp starting at format 15. Normal edits, account linking and onboarding cannot reactivate
  a row. Placeholder parties are excluded from contact selection and editing.
- Keep ID, ZEV, dates, allocation weight and meter history. Clear membership
  notes. Use a person placeholder with `#` and the first eight hex digits of the
  membership UUID in the surname and
  blank contact, address, title, organisation, name addition and notes. Where
  the party has another participation, a role of any date or its own login,
  leave that party intact and detach only this membership to a new placeholder.
  Otherwise remove identifying fields from the sole party, including sort name.

## 5. API contracts

The participant serializer exposes read-only `anonymized_at` (nullable datetime),
`has_issued_contract` (boolean), `deletion_blocker` and `anonymization_blocker`
(nullable reason codes). `zev.retention.with_retention` calculates blockers in
SQL with `Case` and `Exists` on lists and under lock on both writes. The first
applicable reason for each action wins.

| Code | Action | Condition |
|---|---|---|
| `already_anonymized` | Both | `anonymized_at` is set |
| `accounting_history` | Delete | Any invoice or credit |
| `participant_history` | Delete | Any meter assignment, selected charge, all-participant charge dated during membership, personal energy source, issued contract or delivered document |
| `not_ended` | Anonymise | Missing, current, future or invalid end date |
| `open_assignments` | Anonymise | An assignment has no end or extends outside the membership |
| `open_invoices` | Anonymise | Any invoice outside paid and cancelled |
| `unbilled_charges` | Anonymise | A one-off charge applies on a membership date without a settled share (§6) |
| `managing_role` | Anonymise | A current or future issuer or representative role derives the linked user's access only through this membership. Preserve a direct party link or another participation linking the same account to that party |
| `confirmation_mismatch` | Anonymise request only | Missing or incorrect confirmation |

- `DELETE /api/v1/zev/participants/{id}/` returns 204 for a mistaken entry
  without history.
- `POST /api/v1/zev/participants/{id}/anonymize/` requires `confirm_name`
  as a nonempty string matching the current `full_name` after trimming outer
  whitespace, case sensitive. The end date is inclusive in Zurich.
- The listed refusals return 400 with `code` and an English `detail` fallback.
  Independent permission, concurrency and last-manager guards retain their
  existing error responses. Anonymisation returns 200 with `id` (UUID),
  `anonymized_at` (ISO datetime), `shared_party_preserved` and `account_unlinked`
  (booleans), `onboarding_links_revoked`, `invoice_links_revoked` and
  `sources_disconnected` (counts), and `retained` (plain-language notice).
  The `participant.anonymize` audit event (category `participant`, target
  `zev.Participant`) includes the same metadata and the replacement display
  name. Its summary warns that PDFs and document titles may still identify
  the participant. It omits the confirmation and former contact. An audit failure rolls
  back the operation.

## 6. Integrations and risks

Unlink the user, revoke onboarding and invoice bearer links and disconnect
participant-owned supplementary sources. Preserve the account and its separate
access. Leave invoice and credit snapshots, payments, items, assignments, meter
readings, PDFs, contracts and delivered documents unchanged. Names may remain
in these records, including operator document titles
([inbox §6.3](2026-11-participant-document-inbox.md#63-interaction-with-anonymisation-793)).
Do not render replacement PDFs or change delivered titles. The old printed QR
links stop resolving. Existing staff access, grants and any separate login
remain. Anonymisation cannot recall messages already in transit. Prevent
new drafts, public access, retries and new manager deliveries.

- Keep historical allocation weights and [one-off charge](2026-10-variable-charges.md)
  splits. For every all-participant or selected charge in the membership window,
  require a paid invoice covering its date, generated since the charge's last
  change and carrying a charge line. A cancellation alone leaves the share open.
  Charge writes take the same ZEV lock as removal before checking recipients.
- [Contract issuance](2026-08-contract-pdf-redesign.md) rechecks the membership
  under the ZEV lock. Manager deliveries lock recipients before writing or
  superseding inbox rows. Source updates and token changes read the holder
  after locking the source and cannot reconnect an archived membership.
- [Assignment writes and meter deletion](2026-03-metering-point-management.md)
  lock holders before assignments. Deleting a meter cannot
  cascade into an archived assignment, even without readings. The assignment,
  source and invoice serializers expose `participant_anonymized_at` so clients
  can hide the corresponding controls. Whole-community purge and the independent
  invoice workflow retain their own permissions and confirmation rules.

## 7. Frontend

`ParticipantsPage` at `/participants` uses `queryKeys.zev.participants(selectedZevId)`.
`ParticipantCardsSection` shows disabled destructive actions with reasons, a
separate typed confirmation for anonymisation under Ended, and read-only
archived rows. Check the submitting write scope and invalidate participant,
inbox, billing and metering queries on success. Explain remaining data in
all four locales and the user guide.

## 8. Verification

- `ParticipantRetentionTests` covers all invoice statuses at the instance,
  queryset and API boundaries, credits without invoices, mistaken entries,
  assignments and deliveries, dates and draft rules, confirmation, stale
  writes, audit rollback, shared identities and roles, permissions, billing,
  charge shares, source disconnection, archived documents, stale recipients,
  meter deletion, replacement previews, bearer links and transfer.
- `test_purge_removes_protected_invoice_and_payments` covers intentional
  disabled-community purge.
- `participant-row-menu.test.ts` covers the two independent actions, reasons
  and archived status. `participant-write-scope.test.ts` covers name entry,
  community switching and a late server refusal. Desktop and narrow layouts
  must show both reasons, the retention notice and the archived result.
