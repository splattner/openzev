# Feature spec for team access

- Spec ID: SPEC-2026-12-access-teams
- Status: Completed
- Scope: Major
- Type: Feature
- Created: 2026-12-19
- Related issue: [#961](https://github.com/splattner/openzev/issues/961)
- Related ADRs: [0058](../adr/0058-team-access.md), 0027, 0028, 0034, 0035
- Impacted areas: backend, frontend, audit, notifications, backup, docs

## 1. Problem and outcome

An agency can add or remove an employee once for all communities it runs.
Each employee uses an individual login and appears as the actor in the trail.

## 2. Scope

Both dated team grants and access through a linked organisation are included.
No nested teams, team participation, shared credentials, team MFA policy or
membership date ranges. A team's members never become participants by joining.

## 3. Authority

All team views inherit `TeamBase` with DRF `IsAuthenticated`. Platform admins
see and administer all teams, but cannot be members or receive an access
grant through the grant endpoint. Members see their teams and can leave
them. Only team admins and platform admins can read the roster or manage
other memberships via the team API. Unrelated teams
return 404, insufficient authority on a visible team returns 403. Team admin
status alone confers no rights over a ZEV. Existing impersonation and API
key restrictions still apply. An impersonated account acts with its own
rights and the audit event records the impersonator.

| Operation | Who can do it |
|---|---|
| Offer a grant, earlier start, extension, promotion or organisation link | ZEV manager or platform admin |
| Accept the exact offer | Active team admin only, on an enabled ZEV. The sender must still be active and able to manage it. |
| Withdraw or decline an offer | ZEV manager, team admin or platform admin |
| Reduce, revoke or unlink one source | ZEV manager or platform admin |
| End the team’s entire access to one ZEV | ZEV manager, team admin or platform admin |
| Read roster through the ZEV | ZEV manager or platform admin, only on an active grant or managing role |

A disabled ZEV allows only platform writes to access. Either side may
dismiss a pending offer. Ordinary accounts have no team directory.
A shared link identifies a team and preselects it. No access, team name or
roster is returned for a pending offer. Team administrators see the ZEV
name and sender email in **Account → Teams**. Offers do not send email.

## 4. Storage and evaluation

Migration `zev.0052_access_teams` preserves existing grants. All three new models
use non-editable UUID primary keys with uuid4 defaults.

| Model | Fields and rules |
|---|---|
| `Team` | `name` (120 characters, required, names can repeat), nullable `created_by` user FK with SET_NULL and no reverse relation, `created_at` on insert. Nullable non-editable `retired_at` datetime. Order by name then id. |
| `TeamMembership` | `team` FK CASCADE (`memberships`), `user` FK PROTECT (`team_memberships`), unique pair. `role` (10 characters) checked against `admin` and `member`, default `member`. A role edit cannot move or resurrect a membership. |
| `TeamAccessOffer` | Required team and ZEV FKs (CASCADE, reverse `offers` and `team_offers`, unique pair), `requested_by` user FK (CASCADE), `role` (viewer or manager), nullable `valid_from` and `valid_to` dates, inclusive `expires_on` date. Snapshots are nullable UUIDs `replaces_id` (grant) and `organisation_id` (party), plus `organisation_name` (200 characters, blank for grants). |
| `ZevAccessGrant` | Nullable user FK and nullable team FK, both CASCADE and both named `zev_grants` in reverse. Database XOR and one open row per ZEV per user or team. Recipient and ZEV immutable. Existing roles, inclusive Swiss dates, revoke and change semantics apply to both. |
| `Party` | Optional `team` FK SET_NULL (`parties`), database check requires `kind=organisation` when populated. Own login and participation links remain independent. |

Access checks combine direct and team grants with current managing roles
through a party login, participation or team. Manager takes precedence
over viewer. The memo holds the day, generation and per-ZEV team sources.
Saving or deleting a team or membership also invalidates the memo.
Participation, former-participant and default-deny write scopes stay
unchanged. `party_accounts` still selects only individual logins for an email
grant. `role_managers` also includes the linked team's accounts.
`has_manager` counts active users only, including members, across both paths.
`is_last_manager` excludes the whole grant under consideration.

## 5. API

Managers send one offer via `POST /api/v1/zev/zevs/{id}/access/` with
`{team, role, valid_to?}`. Use `{team, role: "manager", organisation}` for an
available, unlinked organisation of this ZEV, with no end date. Refuse
another pending offer for the same organisation or team in the community,
unknown teams, and duplicate unended grants (400). As for personal grants,
exactly one of `email`, `party` and `team` is required.

Return 202 with `{offer}`. Managers list pending offers with
`GET /api/v1/zev/zevs/{id}/team-offers/`. Each contains `id`, `team`, `role`,
`valid_from` (null means on acceptance), `valid_to`, `expires_on`,
`organisation`, `organisation_name` and `replaces`. Hide expired offers and
replace them on the next request. The deadline is the sixth Swiss calendar
day after sending, shortened to either grant end date or the day before a
scheduled start for early-start offers.

Accepting once creates a grant from the later of acceptance and its scheduled
start, with the original manager as `granted_by`, or sets `Party.team`. A
link grants management whenever the organisation is issuer or representative,
including future mandates until unlinked. Never create a grant for a link.
Check the same organisation ID, name, availability and vacant team slot,
or the same unended grant ID. Reject stale or expired terms (409), disabled
ZEV or lost team authority (403), and already consumed offers (404).

Grant PATCH returns 202 with an offer for promotion, extension (including
removing an end date) or `start_today`. Retain the existing grant until
acceptance. Extensions preserve the original start date. A reduction applies immediately (200). Reject combined
demotion and extension. Reducing or revoking cancels any offer to replace
that grant. Other sources remain independent.

Under `/api/v1/zev/teams/`, IDs are UUIDs. A team response has `id`,
`name` and `can_edit`. Members also get their own `membership_id`. Only team
and platform admins get `members` and `communities`.
Each community lists `zev`, `name`, `is_disabled`, nullable `offer` (adds `requester`
email), nullable unended `grant` with role and dates, and `links` with
organisation name and active managing roles.
Each member has `id`, `role`, `active` (account enabled) and a `user` summary with numeric `id`, `email`,
`first_name`, `last_name`, `pending_invitation`. Lists are arrays.

| Relative route | Contract |
|---|---|
| root | GET visible teams. POST `{name, admin_email}` as platform admin creates a team and its first active admin atomically (201 team with `email_sent`). Require existing independent credentials. |
| `{team_id}/` | GET one. Platform admin PATCH `{name}` (200), DELETE (204). Deletion removes offers, memberships and organisation links, revokes unended grants and retains a retired identity only if history remains. |
| `{team_id}/offers/{pk}/` | POST accepts the immutable terms. DELETE withdraws or declines the offer. Both consume it (204). |
| `{team_id}/communities/{zev_id}/` | DELETE ends the team’s unended grants, links and outstanding offers here atomically (204). Refuse loss of the last manager (400). |
| `{team_id}/members/` | GET roster. POST `{email, role?}` adds or invites (201 member with `email_sent`). Match case-insensitively. Reject duplicates, inactive accounts and platform admins. |
| `{team_id}/members/{pk}/` | Admins GET one or PATCH `{role}` to return the member. Admins or the member themselves can DELETE (204). Refuse loss of the last active team admin or any last community manager (400). |
| `{team_id}/members/{pk}/resend-invitation/` | POST rotates a pending invitation and returns 202 with `email_sent`. A completed or cancelled invitation cannot be resent. |

List and revoke grants through the [existing endpoints](2026-10-zev-access-grants.md).
Each entry has a nullable `user` and `team`. A team summary has `id`, `name`
and, for managers listing an active source, `members` as user summaries.
A role-derived team entry has `source=role`, `party_role` and a synthetic
`role-{role UUID}-{team UUID}` ID. It has no grant actions.
`PartySerializer` returns nullable `team` and `team_name`. Only null can be
written via `PATCH /api/v1/zev/parties/{id}/` to unlink. Replacing a
team requires a handover, unlink and new offer.

`/api/v1/auth/me/` and the admin accounts list retain one membership per ZEV.
`access` is the strongest active level. Optional `direct_access` records
the account's own strongest grant or managing role. Optional `via_teams`
lists `{team, name, role, party_role}` with a team UUID, name, access level
and null or the managing role name. Preserve distinct paths for the same
team. Prefetch for the admin list in a fixed number of queries.

## 6. Invitations, audit and integration

Unknown addresses get an inactive account, unusable password and a seven-day
invitation via `issue_invitation`. An existing active account with independent
credentials joins immediately. Send a fixed notice with a link to Account →
Teams, including for the first team admin. Mention credential revocation
only on first promotion. Only platform admins may invite an existing
unprotected passwordless account. Never repurpose a protected passwordless
login. Membership creation always calls `protect_account_login` under the user
lock, even with no ZEVs. First promotion ends sessions and revokes API keys,
price feed tokens, participant credentials and sign-in links. Pending
membership blocks participant sign-in.
Verification sets permanent protection. Cancellation under lock removes an
unused pending account or spends the token and reactivates a linked participant
when no independent access remains. An invitation send failure keeps the
audited change and permits resend. The editable `team_invitation` template
uses `team_name`, `link_url` and `valid_days` from the invitation lifetime.
Both messages use the request language by default (de, fr, it, en, fallback
en). Send after the write transaction. Audit delivery failures and return
`email_sent: false` even if the secondary audit write fails. Log that failure.

Offer actions `team.offer`, `team.accept`, `team.decline` (including withdrawal)
and `team.disconnect` are written at instance scope and in the affected ZEV.
Record both IDs and, for offers, the exact terms and sender. Acceptance also
writes `zev_access.grant`, `zev_access.change` or `party.update` under the
accepting actor. Other governance
actions are `team.create`, `team.rename`, `team.delete`, `team.add`,
`team.invite`, `team.change_role`, `team.remove`, `team.resend_invitation` and
failed `team.delivery`. Self-removal uses `team.remove` with the departing
member as actor before deletion. Keep an instance event and a scoped copy for each
currently affected ZEV. Include team identity, membership user ID and role
where applicable. Never copy the roster or other communities into metadata.
Grant events retain `zev_access.*` and carry team identity. Team deletion
records revocation of each unended grant in the same transaction. Role assignment
carries `manager_team`. ZEV events preserve the actor and applicable
`via_teams` at authorization, including overlapping grants and self-revocation.
Each request or individual MCP tool call keeps the team paths for each
actor and ZEV, including an empty result for direct access. A successful
`can_manage` or `can_view` check records only the requested ZEV.
`managed_zev_ids` and `viewable_zev_ids` record the ZEVs they return.
The last successful management check takes precedence over reads of
the same ZEV. Otherwise the last successful view check supplies the paths.
For ZEVs without either check, team administration uses the first audit
lookup for the actor. `refresh_write_access` discards preliminary paths
after lock waits.

Within a scope, the audit keeps the loaded paths if the cache generation
or Swiss date changes during lookup or between authorization and audit.
The next grant check revalidates access. Outside HTTP, wrap the check and
audit together in `audit_access_scope()` to retain paths across changes.
Without a scope the audit uses the current access memo.
The standard audit limit retains 20 paths and an omitted-count marker.

Manager notifications include current members once per account. Transfer
archives omit teams, offers, memberships, links and grants. Full backups include
teams and memberships after users in the accounts section. Offers share the grants section.
A live organisation link blocks scoped restore even with force. Once
explicitly unlinked, keep current grants and offers and clear every
team reference in the restored parties.

## 7. Frontend

- **Account → Teams** (`TeamsSection`, `/account?tab=teams`) is available to
  signed-in accounts. Cache teams per account. Members can copy their team
  link and confirm **Leave team** using their own membership ID. Team admins
  leave from their row menu. Platform admins provision teams. Explain first-time
  credential revocation before creation or member addition. Show rosters and inherited rights
  only with `can_edit`. Team admins review the sender, community, terms and
  deadline before accepting or declining. Show pending, disabled and active
  accounts distinctly. Confirm role changes and removals and explain the
  last-active-admin handover. On disabled communities allow decline, hide
  acceptance and reserve **End team access** for platform admins.
- **People & access** uses one **Give access** form for an email address,
  local party or team. `TeamPicker` accepts a visible team, UUID or shared
  `/zev-settings/people?team={uuid}` link. Default to read-only, until revoked.
  Offer a fixed end date or, for managers, follow an organisation’s role.
  Warn about future members and mandates. Show pending terms separately.
- `groupTeamAccess` combines grants and organisation links by team ID.
  `TeamAccessCard` shows one roster and the strongest of overlapping active
  sources. Keep grant and unlink actions separate. Role changes preserve
  expiry and scheduled starts. Confirm earlier starts separately. Refresh
  access, parties and session data after changes. Refresh both sides' offer
  and access data on 403, 404 or 409 responses to offer actions. Suppress
  repeat acceptance of a rejected offer while its error is shown. `CommunitySwitcher` shows
  direct and team sources. Translate controls in de, fr, it and en.

## 8. Risks and recovery

Membership additions, removals and team deletion can affect several ZEVs. Discover affected grants and parties
regardless of dates. Use `keeping_a_manager` to lock ZEVs in sorted order
before locking the team. Return 409 for new relationships outside the locked set.
Rename, team role changes and resend only need the team and relevant user
locks. Offer decisions and withdrawal lock the ZEV before the team.
Lock target users, refresh authority after waits and roll back the entire
change and audit on loss of any last manager today. Grant and organisation
link writes lock the ZEV before the team. Block account deletion or promotion
to platform admin until memberships have been explicitly removed. A platform
admin can still deactivate a compromised account immediately, even the last
manager or team admin. This keeps the administrative override of the grant
spec. The team admin row remains. Platform admins can add a replacement.
Resend requires a pending invitation even on an individual grant, so a
manager cannot reactivate a disabled member by requesting another email.

Before downgrading, take a full backup and arrange replacement managers.
Remove team grants (including historical rows before restoring the non-null
user constraint) and organisation links. Reverting loses membership data.
Do not reset permanent independent-login protection.

## 9. Verification

`zev/test_teams.py` exercises database constraints, visibility, independent
administration, union, revocation, audit attribution and rollback, party roles,
invitations, notices, self-removal, disabled communities, consent and participant
protection. Two midnight regressions cover a team manager revoking a
direct viewer grant and a team viewer creating an analytics token.
Other tests cover invalidation during lookup, revocation during archive
export, post-lock attribution, the first audit lookup, explicit scopes
outside HTTP, isolation between ZEVs for single and bulk checks, and
cleanup on request completion or exception.
PostgreSQL tests cover team deletion
versus direct revocation, relationship discovery during roster removal
and authority lost while waiting. The migration regression preserves
manager and viewer grants across the schema upgrade. Backup tests cover full round trip, live
link refusal and scoped restore after deletion. Frontend regressions cover the
account tab, switcher sources and overlapping role and grant access.
`teams-section.test.ts` checks acceptance, stale offers, disabled actions,
leaving and copying without roster visibility, last-admin
guidance, the default invitation role and creation by a platform admin.
`zev-people-section.test.ts` exercises manual and named selection, invalid
input, viewer visibility, offer withdrawal and refresh, role-based access and confirmed unlinking.
