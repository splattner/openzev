# Roles and Permissions

## Accounts and Access

Every account has one **platform role**:

| Platform role | Scope | Typical User | Purpose |
| --- | --- | --- | --- |
| **Admin** | Global system | Platform operator, IT | Full access to all ZEVs, settings, accounts |
| **User** | What it has access to | Everyone else | Manages, views or takes part in communities |

An account can manage one ZEV, view another and rent a flat in a third.
See [Accounts without a community](#accounts-without-a-community) for first steps.

### Access per community: managers and viewers

| Relation | What it allows in that community |
| --- | --- |
| **Manager** | Everything in the community: participants, metering, tariffs, invoices, settings, and giving others access |
| **Issuer** or **representative** | The same as a manager, while the role lasts |
| **Viewer** | Reads community data and can download reports and transfer archives. Participant data ZIPs require management access. Pages show *Viewer (read only)* next to the community name above the title. |
| **Participant** | Own consumption, own invoices, annual statement and delivered documents |
| **Former participant** | Delivered documents that the community has not withdrawn |

Managers and admins grant access under [Setup → Settings → People & access](02-zev-setup.md#people-and-access-tab).
The issuer and the representative to the grid operator manage the ZEV while
they hold their roles. Landownership alone grants no access. Participants get
access when their participant record is linked to an account.

## Admin Role

### Admin Capabilities

Admins can manage every community. See the [Admin Console](14-admin-console.md)
for API keys, the platform audit log and system health.

- **Accounts** — Manage users and platform roles, review credentials and revoke them.
- **Settings** — Configure regional formats, VAT rates, features, OAuth and backups.
- **Templates** — Edit PDF templates and platform-wide email defaults.

### Platform Overview

**Platform → Overview** shows the number of ZEVs and participants, total
revenue, invoice counts and shares by status, and email delivery statistics
across all communities.

![Admin dashboard](screenshots/10-admin-dashboard.png)

### Who Should Be Admin?

Reserve admin access for people who operate the platform. Someone reviewing
a single community’s audit log needs only viewer access.

## Managers

### Manager Capabilities

For each community they manage, managers can:

- Add participants, assign meters, import readings and check data quality.
- Configure tariffs, billing settings and invoice emails.
- Generate, approve and send invoices and track delivery.
- Turn [participant QR codes](02-zev-setup.md#participant-access-from-the-invoice)
  on or off for new invoices and revoke existing invoice links.
- Give others manager or viewer access.

Platform settings and global account management require an admin.

### ZEV Scope

If you have access to several communities, select the community name above
the page title to switch. Your permissions depend on the selected community.

### Who Should Be a Manager?

- Community president or board representative
- Energy manager for a specific community
- Finance officer responsible for invoicing
- Metering and tariff specialist

## Participant Role

**Participants** are community members with read-only access to their own data.

### Participant Capabilities

Participants can set a password or recover a forgotten one in **Account → Security**;
see [password setup and recovery](03-participant-management.md#a-participant-forgot-their-password).

- **Dashboard** shows your consumption and production.
- [**Dashboard → Analysis**](06-metering-analysis.md#analysis) compares your metered electricity use by hour, source and period.
- **My metering points** lists your meters and links to your [readings](06-metering-analysis.md).
  **My energy system** appears when the relevant energy features are available.
- **My documents** contains delivered invoices, credit notes, statements,
  contracts and notices. You can still open delivered documents after leaving
  the community unless they have been withdrawn.
- **Annual statement** shows statements and tax overviews issued to you.
- **Account** lets you update your profile.

If you also manage or view a ZEV, look under **Personal** for **My documents**.
**My metering points** appears there when you hold an eligible meter in the
selected community.

### Participant Restrictions

- Cannot see other participants' data
- Cannot see metering data from other ZEVs
- Cannot modify tariffs, metering points, or settings
- Cannot generate or approve invoices
- Cannot access admin features

### Who Are Participants?

- Household members with metering points
- Small businesses with energy meters
- Anyone with meter(s) in a ZEV community

### Reaching a Participant Without an Account

Participants do not have to hold an account to see their own bill. If the ZEV
has [participant invoice access](02-zev-setup.md#participant-access-from-the-invoice)
switched on, the QR code printed on an invoice opens **that one invoice** — no
username, no password, no session.

This is not a role. Whoever holds the printed invoice can open the page, and the
page is limited to what that sheet of paper already shows: the total, whether it
is paid, the line items, the consumption figures and the charts printed on the
same insights page. It cannot reach another invoice, and it cannot change
anything.

From there, **Send me a sign-in link** emails a one-time link to the address on
file, which does start a normal participant session with the ordinary
participant scoping above. The requester never names the destination address —
the invoice identifies who they are — so there is no way to use it to find out
whether an address has an account.

A manager or admin can revoke any printed link; see
[Invoice Management → Participant access links](09-invoice-management.md#participant-access-links).

## Admin Impersonation

Admins can act as an active non-admin account. A gold strip at the top identifies
the account and stays visible while scrolling. Select **Stop** to return to your
admin account. If your admin session has expired, sign in again. This does not
sign the other account out on other devices.

![Impersonation while viewing participant documents](screenshots/08l-my-documents.png)

While impersonating, you cannot create credentials, rotate tokens, change account security
settings, or connect a new energy data source. Token creation and rotation buttons and energy-data
connection buttons stay visible but disabled, with an explanation on hover. You can still
edit profile names, manage existing energy data, and revoke API keys, analytics tokens,
[price feed tokens](23-price-feed.md), or energy data push tokens.

## Accounts Without a Community

A user without a community can sign in and manage their profile under
**Account**. Eligible users can [set up their own ZEV](02-zev-setup.md). Otherwise,
ask a community manager for access under **Setup → Settings → People & access**
or an admin to link the account to a participant. Unlinking revokes existing
onboarding links, so the participant may need a new one.

Reload the page after someone changes your access in another session.

## Access Control Matrix

| Feature | Admin | Manager | Viewer | Participant |
| --- | --- | --- | --- | --- |
| **Participants** | Manage across ZEVs | Manage in the ZEV | View in the ZEV | Own account profile only |
| [**Participant data ZIP**](03-participant-management.md#exporting-participant-data) | Prepare for any community | Prepare in an enabled community | — | — |
| **Metering Points** | View all | Manage in the ZEV | View in the ZEV | View own meters |
| **Metering Data** | View all | Import and view in the ZEV | View in the ZEV | View own readings |
| **Tariffs** | Manage across ZEVs | Create/edit in the ZEV | View, download the overview | Prices on invoices and delivered tariff overviews |
| **Invoices** | View all | Create, approve, send in the ZEV | View, download PDFs | Delivered copies in My documents |
| **Email Templates** | Manage defaults | Customize in the ZEV | View | — |
| **Settings** | Global settings | ZEV settings, give access | View | Account profile |
| **Admin Panel** | Full access | — | — | — |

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
last name, and the platform role, then click **Create account**.

There is no password field: OpenZEV generates one and shows it once, with a
**Copy** button beside it — share it with the account holder however you
normally would, then select **Saved, remove**. They set their own password the first time they sign in.

If the form identifies a field error, correct it and submit again without reopening the form.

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
and current/former manager/viewer grant or issuer/representative role holders.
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
  community it belongs to (any active account except an admin).
- **Reset two-factor** — removes the account's passkeys, authenticator app and
  recovery codes, so someone locked out can sign in with their password again.
- **View activity** — opens the platform audit log filtered to this account's
  own actions.
- **Sign out everywhere** — ends every session the account holds, on every
  browser and device, so it has to sign in again. Use it when you suspect
  someone else has access. It is recorded in the audit log and is not offered
  on your own row (use **Sign out other devices** on your account page).
- **Deactivate** — the account can no longer sign in, and every session it
  holds ends immediately. Its data and history are kept, and you can
  **Activate** it again later. Not offered on your own row: OpenZEV refuses to
  let you deactivate yourself, since it would sign you out with no way back in
  except another administrator.
- **Delete** — only available for accounts that do not belong to a community; otherwise
  the menu says to remove the account from all communities.
  Unlink the account from its participant first. An account that is a
  community's last manager cannot be deleted either: give someone else manager
  access first. If the account's relationships change while deletion is waiting,
  OpenZEV refuses the deletion; review its community access and retry.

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

OpenZEV records who performed an action, when it happened and, where available,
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

## Two-Factor Authentication

Every user can protect their account with a **passkey**, an **authenticator app**, or both. Set them
up under **My Account → Security → Two-Factor Authentication**.

![Account security tab](screenshots/16b-account-security.png)

### Passkeys (no password needed)

A passkey lets you sign in with your fingerprint, face or device PIN — no password. It is
phishing-resistant: it only works on the real OpenZEV address.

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
through an emailed invoice link or onboarding link. Signing in through an external identity provider
is unaffected unless the administrator requires the provider to assert a second factor.

**Regenerate codes** under **Recovery codes** asks you to confirm first: your current codes stop
working immediately, and the new ones are shown only once.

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

Once the grace period ends, an account with no factor is also refused any change it tries to make
through the API, not only in the web app — so this is enforced, not just suggested. Reading data is
never affected, and neither is an API key: a key cannot complete the enrolment ceremony this policy
pushes someone toward, so it is a separate credential this policy does not reach. An account whose
day-to-day access is entirely through an API key it minted before the policy applied to it is
therefore not forced to enrol by this alone.

### Locked out?

On the second step of a password sign-in, enter one of your recovery codes. If you have lost your devices and your recovery codes, ask an
administrator: **Platform → Accounts → Users → More → Reset two-factor** removes every passkey, the authenticator app
and all recovery codes for that user, and is recorded in the audit log. An administrator can never see
or recover your secrets, and cannot set up a factor on your behalf.

The server needs an encryption key (`MFA_ENCRYPTION_KEYS`) before authenticator apps can be enrolled
or a requirement can be set, and the passkey domain settings (`WEBAUTHN_RP_ID`, `WEBAUTHN_ORIGIN`)
must match the address users open OpenZEV on. When the MFA key is missing, the
Security settings explain this above the disabled policy controls. See `backend/.env.example` and the Helm chart README.

## Email Address and Sessions

### Changing your email address

Your email address is what you sign in with and where sign-in links are sent, so changing
it takes a few extra steps. Under **My Account → Profile → Email address**:

1. Click **Change email** and enter the new address and your **current password**
2. Open the confirmation link OpenZEV sends to the **new** address (valid for 24 hours)
3. Sign in again with the new address — the change signs you out everywhere

The old address is emailed afterwards, so a change you did not make does not go unnoticed. The
link works once, and stops working if your password or address changes before you use it.

Participant-only email addresses remain manager-maintained after choosing a password.
Other accounts without an independently established password also cannot change
their email themselves. An administrator can change an account's address under
**Platform → Accounts → Edit**.

### Signing out other devices

Under **My Account → Security → Sessions**, **Sign out other devices** ends every session except the
one you are using. Do it if you lost a device or suspect someone else has access. There is no list
of individual devices — the action always covers all of them.

OpenZEV also emails you whenever how your account is secured changes — a passkey or authenticator
app added or removed, recovery codes regenerated, your password changed, or an administrator
resetting your two-factor authentication or signing you out everywhere. It always goes to your own
address, says what happened and when, and cannot be turned off — think of it as a smoke detector for
your account. If one of these arrives and you did not do it, change your password and check with
your administrator.

Sessions on other devices also end automatically when you:

- change your password (you stay signed in on the device you used),
- confirm an email change, or
- have your two-factor authentication reset by an administrator, or your account deactivated.

**Logout** in the user menu signs the account out on every device, including
the one you are using — you will have to sign back in everywhere. API keys are separate
credentials and stay valid — see [API keys](16-api-keys.md).

## Multi-ZEV Setups

If operating multiple communities:

**Admin perspective:**
- Can oversee all ZEVs
- Can give managers and viewers access to specific communities
- Can monitor cross-ZEV metrics and KPIs

**Manager, viewer and participant perspective:**
- The community name above the page title opens a list of every community
  your account relates to, with your relation (Manager, Viewer, Participant, Former
  participant) under each name
- The navigation follows the selected community: management pages for a
  manager or viewer, your dashboard and invoices for a participant, only your
  invoices for a former participant
- Each ZEV has isolated data
- With only one community there is nothing to choose, and the name is plain
  text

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
   If the window expires, sign in through the link again. **Set password**
   lets someone choose a first password without this time limit.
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
   Django admin's password-change form performs the same recovery. Plain Django
   `changepassword` changes only the hash and does not establish independent ownership.
4. **Locked out by two-factor:** see [Locked out?](#locked-out)

## Next Steps

- **User management:** Admin controls at **Platform → Accounts**
- **ZEV settings:** [ZEV Setup and Configuration](02-zev-setup.md)
- **Participant management:** [Managing Participants](03-participant-management.md)
