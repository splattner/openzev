# Roles and Permissions

## Accounts and Access

**Admins** operate the platform and can manage every community. Everyone
else has the **User** platform role. A user can manage one community, view
another and be a participant in a third. [Accounts without a community](#accounts-without-a-community)
can still sign in.

![People & access tab](screenshots/06d-zev-people.png)

## Access Control Matrix

| Feature | Admin | Manager | Viewer | Participant |
| --- | --- | --- | --- | --- |
| **Participants** | Manage across ZEVs | Manage in the ZEV | View in the ZEV | Own account profile only |
| [**Participant data ZIP**](03-participant-management.md#exporting-participant-data) | Prepare for any community | Prepare in an enabled community | — | — |
| **Metering Points** | Manage across ZEVs | Manage in the ZEV | View in the ZEV | View own meters |
| **Metering Data** | Import and view across ZEVs | Import and view in the ZEV | View in the ZEV | View own readings |
| [**Savings**](06-metering-analysis.md#estimate-your-savings) | Official readings in enabled ZEVs | Official readings in the ZEV, own solar data as a participant | Own participation only | Own participation only |
| **Tariffs** | Manage across ZEVs | Create/edit in the ZEV | View, download the overview | Prices on invoices and delivered tariff overviews |
| **Invoices** | Manage across ZEVs | Create, approve, send in the ZEV | View, download PDFs | Delivered copies in My documents |
| **Email Templates** | Manage defaults | Customize in the ZEV | View | — |
| **Settings** | Global and ZEV settings | ZEV settings, give access | View | Account profile |
| **Admin Panel** | Full access | — | — | — |

### Granting Access {#access-per-community-managers-and-viewers}

Managers and admins give people manager or viewer access under
[Setup → Settings → People & access](02-zev-setup.md#people-and-access-tab).
The **issuer** and **representative to the grid operator** also have management
access while they hold those roles. Landownership alone grants no access.

Give reviewers **viewer** access to read the audit log or download reports
and transfer archives. The page shows *Viewer (read only)* next to the
community name. A participant data ZIP requires a manager or admin.

For a **participant**, [link the membership to an account](#give-a-participant-an-account).
A participant who also manages or views a community can find their own
documents under **Personal**.

### Switching Communities {#multi-zev-setups}

Select the community name above the page title to switch. The list shows
your relationship to each community. The navigation and permissions follow
your selection. With just one community, the name is plain text.

### Former Participants

After your membership ends, you can still open delivered invoices, credit
notes, statements, contracts and notices in **My documents** unless the
community withdraws them. You lose access to the community’s meter readings
through that membership. See also [disabled communities](#zev-isolation).

## Teams

A team lets several people work for the same communities with their own
logins. Open **Account → Teams** and choose **Copy link** beside the team ID.
Share the link with the community manager who will
[give the team access](02-zev-setup.md#team-access). If you don't see
your team, ask its admin to add the email address you use to sign in.

![Team membership and community access](screenshots/16d-account-teams.png)

Review the community, sender, level and duration. A team admin can
**Accept access** or **Decline** by the date shown. Acceptance applies the
offer to current and future members. An organisation link includes future
issuer or representative terms. While access is active, community managers
can see member names and email addresses.

**End team access** withdraws all grants, links and open offers for this
team in that community. Personal access and other teams remain independent.
If the community is disabled, you can still decline an offer. Only a
platform admin can end access until the community is enabled again.

- **Platform admins** can create, rename and delete teams. To create one,
  enter the name and the email of the first team admin. Choose an active
  account with its own sign-in. Platform admins cannot join a team.
- **Team admins** choose **Add member**, enter an email address and select
  **Member** or **Team admin**. An existing account with its own login
  joins immediately and gets an email. A new person receives a seven-day invitation. Use
  the member's menu to resend it or change their role. Ask a platform
  admin for help with someone who signs in only through participant links.
- **Members and team admins** get the same community access through the
  team. Each action is recorded under the person's own name.

To leave, choose **Leave team** beside the team name. Team admins find
this action in their own row's menu. To remove someone else, choose
**Remove member** in their menu. Either action immediately ends access
through this team in every community. Other access stays in place.

The first time your account requires independent sign-in, openZEV signs
you out on all devices and revokes existing API keys, [price feed tokens](23-price-feed.md)
and participant sign-in links. Leaving a team does not restore them.

To hand over the last admin role, choose **Make team admin** on another active member's row
first. A pending invitation does not count. Arrange a replacement manager
before ending access or deleting a team that is a community's only manager.
Deleting a team removes its roster. Ended grants remain in access history.

## Admin Role

Reserve admin access for platform operators. The [Admin Console](14-admin-console.md)
covers account management, platform settings, templates, system health and
audit logs.

### Platform Overview

**Platform → Overview** shows the number of ZEVs and participants, total
revenue, invoice counts and shares by status, and email delivery statistics
across all communities.

![Admin dashboard](screenshots/10-admin-dashboard.png)

## Participant Role

Use [Dashboard → Analysis](06-metering-analysis.md#analysis) to compare
electricity use by hour, source and period. **My metering points** links to
your [readings](06-metering-analysis.md). **My energy system** appears when
the relevant features are available. **Annual statement** shows statements
and tax overviews issued to you.

[Dashboard → Savings](06-metering-analysis.md#estimate-your-savings) compares
your electricity costs with and without the ZEV. If you also have manager or
viewer access in that community, open **Energy balance → Savings**.

For help signing in, see [password setup and recovery](03-participant-management.md#a-participant-forgot-their-password).

### Reaching a Participant Without an Account

If [participant invoice access](02-zev-setup.md#participant-access-from-the-invoice)
is enabled, anyone with the printed QR code can open that one invoice.
Scanning it does not sign them in. A manager or admin can
[revoke the link](09-invoice-management.md#participant-access-links).

**Send me a sign-in link** requests a one-time link to the address on file.
Open it within 10 minutes of your request. If it expires, request a new link.
Accounts that [require independent sign-in](#giving-a-participant-independent-access)
must use their own sign-in method.

## Admin Impersonation

Admins can act as an active non-admin account after password setup. A gold strip at the top identifies
the account and stays visible while scrolling. Select **Stop** to return to your
admin account. If your admin session has expired, sign in again. This does not
sign the other account out on other devices.

The admin login continues to age while you act as another account. Save your work
and stop before its remaining inactivity period ends, at most 30 minutes.
**Logout** signs the other account out everywhere and ends this admin login.

![Impersonation while viewing participant documents](screenshots/08l-my-documents.png)

While impersonating, you cannot create credentials, rotate tokens, change account security
settings, or connect a new energy data source. Token creation and rotation buttons and energy-data
connection buttons stay visible but disabled, with an explanation on hover. You can still
edit profile names, manage existing energy data, and revoke API keys, analytics tokens,
[price feed tokens](23-price-feed.md), or energy data push tokens.

## Accounts Without a Community

Without community access, you can still sign in and manage your profile under
**Account**. Eligible users can [set up their own ZEV](02-zev-setup.md). Otherwise,
ask a community manager for access under **Setup → Settings → People & access**
or an admin to link the account to a participant. Unlinking revokes existing
onboarding links, so the participant may need a new one.

Reload the page after someone changes your access in another session.

## Managing Accounts

**Only Admins** manage accounts and platform roles. Managers give access to
their own community under **Setup → Settings → People & access**.

### The Accounts list

![Admin accounts page](screenshots/11-admin-accounts.png)

**Platform → Accounts → Users** lists every account on the platform, one row
each:

- **Account** — name, username, email and the account's **platform role**.
  Inactive accounts have a grey row and an **Inactive** label; their
  action buttons remain available, including **Activate** in the menu.
- **Communities** — one chip per community the account belongs to, marked
  *Manager*, *Viewer*, *Participant* or *Former participant*. A manager through a
  role says which: *Manager · Issuer* or *Manager · Representative*. An account
  that belongs to several communities
  still has a single row. Click a chip to open that community's Participants
  page.
- **Security** — which second factors the account has (authenticator app,
  passkey), or *No two-factor*; whether it is still within its grace period or
  overdue, while two-factor authentication is required (see below); and when it
  last signed in, or *Never signed in*.

Use **Search**, **Platform role**, **Community** and **Two-factor** to narrow
the list — the community filter finds everyone who has access or takes part
there, and the two-factor filter narrows to accounts that still need to set it
up. The **Never signed in** stat at the top counts accounts nobody has ever
signed into — useful for spotting a stale invitation or an account that can be
cleaned up. **Accounts without a community** counts the accounts that still
need access or a participant link.

> **Platform role vs. community access.** The platform role (Admin or User)
> belongs to the *account*. Which communities an account belongs to, and how,
> is set in each community — under **Setup → Settings → People & access** for managers and
> viewers, on the **Participants** page for participants — not here.

### Change an Account's Role

1. Go to **Platform → Accounts → Users**
2. Click **Edit** on the account
3. Change the **Platform role** between Admin and User (and name or email if needed)
4. Click **Save account**

Changes take effect immediately. You cannot change your own role.

### Create a New Account

Click **New account** on **Platform → Accounts → Users** for an account that is
not tied to any community — a second administrator, a service account, or any
account you want ready before it is needed. Enter a username, email, first and
last name, and the platform role, then click **Create account** and confirm
your identity. You also confirm your identity when you change a platform role,
reactivate an account, change sign-in details or reset two-factor authentication.

openZEV shows the temporary password once. Use **Copy**, share it securely
with the account holder, then select **Saved, remove**. It expires **24 hours
after creation**. If it expires, the account holder can
[request a reset link](12-troubleshooting.md#forgot-password).

When a password change is required, existing API keys, analytics tokens
and price feeds pause. Credentials revoked during the
[setup migration](../credential-provenance-upgrade.md#initial-password-setup)
must be replaced after setup.

To create an account **for a specific participant**, use the community's
Participants page instead — see below.

### Give a Participant an Account

Switch to the community, open **Participants** and select **⋯** on the participant’s row.

- Choose **Send onboarding link** or **Copy onboarding link** to give a participant-only
  account a sign-in link.
- As an admin, choose **Link existing** to attach a non-admin account. A person who
  rents in two communities can use the same account in both.
- As an admin, choose **Unlink** to detach the account and revoke its onboarding link. The account remains.

### Giving a Participant Independent Access

Independent-access accounts are admins, accounts allowed to create a community,
team members and current/former manager/viewer grant or issuer/representative role holders.
They use their normal login; participant links are refused, including after
accepted access is revoked or admin/self-setup privileges are removed.

An existing linked account without an independently established password, enabled
sign-in provider or passkey needs an access invitation before you assign a managing
role. Credentials enrolled through participant links do not count. A party
without an account can hold a role; invite it to enable sign-in. Giving manager/viewer access
sends that invitation and ends their earlier participant links, sessions and API keys.
It also removes passwords, authenticator setup, passkeys and recovery codes enrolled
through participant links. The participant opens the invitation in their own inbox
and sets up fresh credentials. Independently established logins survive promotion;
external providers that verified the account email count even if linked while the
account was participant-only. Participant-session linking requires that proof;
an unrelated provider identity cannot establish ownership of the participant account.
The upgrade signs existing participant-only accounts out once. Their older local
credentials require an invitation before promotion unless an independent identity
qualifies; existing independent-access accounts keep their login. Recovery codes
created through participant links are removed too, even if an independent factor
survives. Sign in with that factor and regenerate recovery codes before relying on
them again.
Managers can start this flow only for participant accounts confined to their
community; ask an admin for other accounts. Failed delivery leaves the invitation
pending: use **Resend invitation** on the access row.

Cancelling an invitation that was never accepted restores participant login when
no other grant, managing role or independent-login requirement remains, even
if it was sent on an earlier day. Send a fresh onboarding link. Remaining
protected relationships keep the account in the invitation flow. Cancelling a
reinvitation restores a previously protected account's active state when no open
access remains; participant links stay refused. Use [account recovery](#user-cannot-login) if it has no independent credentials.

### Other Account Actions

Open **More** on an account row for:

- **Impersonate** — view the platform as that account sees it, in every
  community it belongs to (active non-admin accounts that have completed password setup).
- **Reset two-factor** — removes the account's passkeys, authenticator app and
  recovery codes, so someone locked out can sign in with their password again.
- **View activity** — opens the platform audit log filtered to this account's
  own actions.
- **Sign out everywhere** — ends every session the account holds, on every
  browser and device, so it has to sign in again. Use it when you suspect
  someone else has access. It is recorded in the audit log and is not offered
  on your own row (use **Sign out other sessions** on your account page).
- **Deactivate** — the account can no longer sign in, and every session it
  holds ends immediately. Its data and history are kept, and you can
  **Activate** it again later. Not offered on your own row: openZEV refuses to
  let you deactivate yourself, since it would sign you out with no way back in
  except another administrator.
- **Delete** — only available for accounts that do not belong to a community; otherwise
  the menu says to remove the account from all communities.
  Unlink the account from its participant first. An account that is a
  community's last manager cannot be deleted either: give someone else manager
  access first. If the account's relationships change while deletion is waiting,
  openZEV refuses the deletion; review its community access and retry.

## Data Privacy and Scoping

### Participant Privacy

Participants can see their own readings and delivered documents. API keys
inherit the account’s permissions. The [analytics endpoint](21-analytics-and-grafana.md#who-sees-what)
can also show community totals when the privacy threshold is met.

### ZEV Isolation

Managing or viewing one community gives no access to another community’s
tariffs, meters or invoices. Access is granted separately for each community.
Admins can view all communities.

When a community is disabled, managers and viewers keep read access. Participants
can still open delivered documents in **My documents** but lose access to other
community data.
Only admins can edit its settings or re-enable it. Managers can still revoke invoice
access links.
Bulk deletion of import history fails if the selection includes a disabled community.

### Audit Trail

openZEV records who performed an action, when it happened and, where available,
what changed. Refused and failed actions carry a status label.

- **Platform → Overview → Audit log** shows all events to admins.
- **Setup → Settings → Audit log** shows events for the selected community
  to admins, managers and viewers.

Search or filter by category, actor, status or dates. Select an event to see
its details. **Technical details** contains codes, IDs and stored log text.
Admins can also filter the platform log by action code, object type or ID.

## Best Practices

- Give each person their own account so you can trace actions in the audit log.
- Grant only the access each person needs. Review it regularly and remove
  access when responsibilities change.
- Use a strong password and enable two-factor authentication under **Account → Security**.

## Passwords

Under **Account → Security**, you can paste a passphrase or use a password
manager. Spaces at either end count. If an older saved password fails, try it
without those spaces. Earlier versions sometimes removed them.

openZEV checks new passwords locally against common and exposed passwords,
login terms and your account details. Use unrelated words or generate a new
password. You cannot keep a temporary password.

## Two-Factor Authentication

If your session ends or changes in another tab during setup, sign in again.

Every user can protect their account with a **passkey**, an **authenticator app**, or both. Set them
up under **My Account → Security → Two-Factor Authentication**.

![Account security tab](screenshots/16b-account-security.png)

### Privileged access

Two-factor sign-in is required for administrators, people who can create
communities, team administrators and anyone who can manage or view a whole
community. This includes access through teams and active issuer or representative
roles. The rule covers the entire account, including viewing invoices. Ordinary
participant access is unchanged.

1. Sign in again if your access has changed. Set or change your password first
   if prompted. You have 15 minutes from sign-in to finish setup.
2. Add a passkey or authenticator app and save your recovery codes offline.
   If time runs out, sign in again. If you have yet to set a first password,
   choose **Forgot your password?**. You must keep at least one factor.
3. Sign in again with a passkey, or use your password or external
   provider followed by an authenticator or recovery code. Your provider's
   own two-factor prompt can appear as well. If you just configured your app,
   wait for its next code.

If you sign in only through an external provider, choose **Add a passkey**
and confirm with the code sent to your verified email address. To start
with an authenticator app instead, set a password before enforcement starts.

**Before upgrading**, test passkeys at the exact HTTPS address or configure
`MFA_ENCRYPTION_KEYS` for authenticator apps. Check a second administrator
can sign in and recover access. Without a working method you can be locked
out. Enforcement starts immediately by default. To allow time for preparation,
set `PRIVILEGED_MFA_ENFORCE_AT` on every server to the same fixed timestamp
with time zone, for example `2027-01-15T09:00:00+01:00`. Until then single-factor
access remains possible. Run `python manage.py privileged_mfa_status` after
migration to check readiness. Enrol under **Account → Security**, sign in again
with two factors and replace existing API keys, including read-only and MCP
keys. Replace analytics tokens for whole communities or other participants too.
Under **Platform → Accounts → Users**, the setup filter includes privileged
accounts even when the optional requirement for everyone is off.
At cutover, privileged accounts need keys created after two-factor
sign-in. The separate Django admin site closes. Use **Platform** in openZEV.

### Confirming your identity

Before you change sign-in methods, manage two-factor authentication, replace
recovery codes or create an API key, openZEV asks you to confirm your identity.
Use an existing passkey, or enter your current password and any requested
authenticator or recovery code. A recovery code works once. When changing
your email or password, you still need your current password.

Finish the change within five minutes in the same browser. If your session
refreshes or you switch accounts, start the change again.
If you activated an invitation or signup more than 15 minutes ago and still
need a first password, choose **Forgot your password?** on the sign-in page.

If you only sign in through an external provider, set up a password or
passkey under **Security** first. Request a code at your verified account
email address and enter it within five minutes. If you cannot receive a code,
contact your administrator. To add a provider to an existing account, sign in
using an existing method and link the provider from your account page.
Add another way to sign in before removing the last one.

### Passkeys (no password needed)

A passkey lets you sign in with your fingerprint, face or device PIN — no password. It is
phishing-resistant: it only works on the real openZEV address.

1. Click **Add a passkey**, give it a name (for example "MacBook Touch ID"), choose **Continue**, and confirm on your device
2. Add a second one on another device, so a lost phone does not lock you out
3. Save the **recovery codes** shown once when you add your first factor

To sign in, click **Sign in with a passkey** on the login page. The button only appears in browsers
that support passkeys.

### Authenticator app

1. Click **Set up two-factor authentication**, scan the QR code with your authenticator app
   (Google Authenticator, Aegis, 1Password, …) or type the key in by hand
2. Enter the 6-digit code the app shows to confirm
3. Save the ten **recovery codes** if you have no other factor yet — each works a single time

Afterwards, signing in with your password asks for the 6-digit code as a second step. Use
**Use a recovery code instead** if you don't have your phone. The same code is asked when you sign in
through an emailed invoice link or onboarding link. If you have privileged access
and have enrolled a factor, signing in through a provider also requires your
openZEV code, even during a staged upgrade. An administrator can require an
additional check at the provider.

If you can remove your last factor, doing so deletes the recovery codes,
signs you out everywhere and revokes API keys and analytics tokens created after two-factor sign-in.

If a code fails just after it changes, wait a few seconds and try the code on screen.
Use automatic time on your phone. If failures continue, ask your administrator to
check the server clock.

New recovery codes have four groups of five characters. Enter the whole code, including
the first two digits. Hyphens are optional. Unused older codes with two groups still work.
If the Security tab flags an older list, replace it with
**Regenerate codes** under **Recovery codes**. Once you confirm,
all previous codes stop working. Save the new list somewhere safe while it is on screen.
You can only see it once.

By default, you have ten attempts per hour to confirm an authenticator app, finish adding
a passkey or regenerate recovery codes. These actions share a limit. You can still sign
in with your existing factors while you wait.

> **Note:** Adding a passkey protects your password too. Signing in with your password (or an
> emailed link) then asks for a second step: a recovery code if you only have a passkey, or the
> 6-digit code if you also have an authenticator app. The login page offers **Sign in with a passkey
> instead** at that point. Keep your recovery codes somewhere safe — they are what gets you in with a
> password if you can't use your passkey.

### Requiring it for everyone (administrators)

Under **Platform → Settings → Security**, tick **Require two-factor
authentication for every account** and set a grace period in days. Users see a reminder on their
account page and a set-up screen they can postpone until the grace period ends. The period counts from
the later of the account's creation and the day you last changed the policy, so switching it on never
locks anyone out immediately. While it is required, nobody can remove their last factor.

To see who has not enrolled yet, go to **Platform → Accounts → Users**: an account the policy names
gets a badge in the Security column — "2FA required · due `<date>`" during the grace period, "2FA
overdue" once it has passed — and the **Two-factor** filter narrows the list to exactly those
accounts. The "Needs two-factor" stat at the top of the page counts them.

After the grace period this setting also blocks most changes through the API.
It leaves ordinary reads and existing API keys available. The stronger rules
for privileged access apply independently of this setting and its grace period.

### Locked out?

On the second step of a password sign-in, enter one of your recovery codes. If you have lost your devices and your recovery codes, ask an
administrator: **Platform → Accounts → Users → More → Reset two-factor** removes every passkey, the authenticator app
and all recovery codes for that user, and is recorded in the audit log. An administrator can never see
or recover your secrets, and cannot set up a factor on your behalf.

Administrators cannot reset their own factors. Resetting factors ends sessions
and revokes API keys and analytics tokens issued after two-factor
sign-in. If every administrator is locked out, an authorised server operator
can verify the administrator's identity separately, record the approval and
run `python manage.py recover_password USER --reset-mfa` for that active admin.
Enter a new password at the prompt and deliver it securely. The reset is
audited and triggers a security notification. Enrol again immediately and
review the audit log. Leaving out `--reset-mfa` preserves the factors.

If openZEV says that **codes from your authenticator app can't be checked right now**, your code is not
the problem: the server cannot read your authenticator setup. Stay on that screen and use a recovery
code, or sign in with a passkey. If you opened an emailed link, choose **Back to sign-in** first to use a
passkey. Without either, contact an administrator.

> **For operators:** this follows a restore or a key change that left `MFA_ENCRYPTION_KEYS` missing,
> malformed or without the original key. The backend log says `Could not read authenticator secret` with
> the cause as its error code: `mfa_key_missing`, `mfa_key_invalid` or `mfa_key_mismatch`. The audit event
> *Two-factor check failed* has it too. Correct the setting so that it includes the original key, then
> restart the backend. Reset an account only if its authenticator still can't be read.

The server needs an encryption key (`MFA_ENCRYPTION_KEYS`) before authenticator apps can be enrolled
or the optional policy for everyone can be enabled. The passkey domain settings (`WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`)
must match the address users open openZEV on. When the MFA key is missing or malformed, the
Security settings explain this above the disabled policy controls. See `backend/.env.example` and the Helm chart README.

## Email Address and Sessions

### Changing your email address

Your email address is what you sign in with and where sign-in links are sent, so changing
it takes a few extra steps. Under **My Account → Profile → Email address**:

1. Click **Change email** and enter the new address and your **current password**
2. Open the confirmation link openZEV sends to the **new** address (valid for 24 hours)
3. Sign in again with the new address — the change signs you out everywhere

The old address is emailed afterwards, so a change you did not make does not go unnoticed. The
link works once, and stops working if your password or address changes before you use it.

Participant-only email addresses remain manager-maintained after choosing a password.
Other accounts without an independently established password also cannot change
their email themselves. An administrator can change an account's address under
**Platform → Accounts → Edit**.

### Reviewing and ending sessions

Open **My Account → Security → Sessions**. Enter your password and choose **Review sessions**
or use a registered passkey. If you sign in through a provider and have neither, set one up
under **Security**.

Identify a session by its approximate browser name, start time and last activity.

- **Sign out** ends that session in all its tabs. Check **This session** before confirming.
- **Sign out other sessions** keeps only this login. Verify your identity again for each change.

If sign-out fails, retry before leaving the device. If another tab switched accounts, reload
to check which account is active.

Sessions end after 30 minutes of inactivity or 12 hours in total. Background updates do not
extend them. Save your work when the two-minute warning appears. After the upgrade, sign in
again on each device. An external provider may still have its own session.

After a recovery code is used to sign in, openZEV emails you the number of unused codes
left. If you did not sign in, sign out other devices, change your password if you have
one, replace the list and contact your administrator.

openZEV also emails you whenever how your account is secured changes — a passkey or authenticator
app added or removed, recovery codes regenerated, an API key created, an external
account linked or unlinked, your password changed, or an administrator
resetting your two-factor authentication or signing you out everywhere. It always goes to your own
address, says what happened and when, and cannot be turned off — think of it as a smoke detector for
your account. If one of these arrives and you did not do it, change your password and check with
your administrator.

For changes you make yourself and sign-ins with a recovery code, the notice includes
the IP address when known.
For changes by an administrator, it omits the administrator’s IP address.

Sessions on other devices also end automatically when you:

- change your password (you stay signed in on the device you used),
- confirm an email change, or
- have your two-factor authentication reset by an administrator, or your account deactivated.

**Logout** in the user menu signs the account out on every device, including
the one you are using — you will have to sign back in everywhere. API keys are separate
credentials and stay valid — see [API keys](16-api-keys.md).

## Troubleshooting

### "Cannot access [feature]" (permission error)

Ask an admin to check your account's **Platform role** and communities under
**Platform → Accounts → Users**. If the role is wrong, they can change it there.

### "Cannot see other ZEVs"

**Expected behavior:** you see the communities you manage, view or take part
in — nothing else.

**If you need access:** ask a manager of that ZEV (or an admin) to give you
access under **Setup → Settings → People & access**.

### A User Can’t Sign In {#user-cannot-login}

Check whether the account is active under **Platform → Accounts → Users** and
whether the person has signed in before. For active accounts, choose a recovery
method based on how they sign in.

1. **Participant link.** For a participant-only account, a manager can send or
   copy an onboarding link from **⋯** on the participant’s row. After signing in
   and completing any two-factor check, open **Account → Security**.
   Use **Reset password** within 15 minutes to replace an existing password.
   The same window applies to **Set password** for a first password.
   If it expires, sign in through the link again.
2. **Email.** Accounts with a password or independent access can use
   **Forgot your password?** on the sign-in page. This also works if someone
   activated an independent account but left before choosing a password.
   The link requires [email delivery](10-email-configuration.md).
3. **External provider.** For an external account, use the provider’s password recovery process.
4. **Operator recovery.** If email and other sign-in methods are unavailable,
   someone with server access must verify the account holder’s identity before
   setting a new password. For a two-container source build, replace `app` with
   `backend` in this command.

   ```bash
   docker compose exec app python manage.py recover_password <username>
   ```

   The username is shown in the **Account** column of the accounts list. This
   operation establishes an independent password and signs out existing sessions.
   Accounts awaiting signup or invitation confirmation must first complete activation.
   Resetting someone else’s password from the Django admin user list performs the same recovery.
   Selecting your own account takes you to the form that requires your current password.
   Changing your own password from the Django admin menu keeps that admin session open.
   Both the menu action and `changepassword` end openZEV sessions and retire participant
   sign-in links. They keep the original login restrictions and any required password change.
   `changepassword` keeps the original deadline. If the temporary password has
   expired, verify the account holder’s identity and use `recover_password`.
4. **Locked out by two-factor:** see [Locked out?](#locked-out)

## Next Steps

- **User management:** Admin controls at **Platform → Accounts**
- **ZEV settings:** [ZEV Setup and Configuration](02-zev-setup.md)
- **Participant management:** [Managing Participants](03-participant-management.md)
