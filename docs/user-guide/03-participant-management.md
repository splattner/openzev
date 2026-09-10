# Managing Participants

This guide covers adding, editing, and managing community members (participants) in OpenZEV.

The list waits for the selected community to load. If loading fails, use **Retry**;
when a community refresh fails after loading, your existing scope and draft remain available.
Onboarding-link notices clear when you switch community or lose write access.

## What is a Participant?

A **participant** is a member of a ZEV community:
- Owns one or more metering devices (metering points)
- Consumes and/or produces energy within the community
- Receives invoices based on their energy allocation
- Can view their own data and invoices in the portal

![Participants with meter assignments and issued contracts expanded](screenshots/03-participants.png)

## Adding a Participant

**Managers** add new participants in **Participants**.

Switching community or losing write access closes open participant forms and confirmations. Save your draft before switching. A save already started can still finish in
the original community; its completion leaves a new draft in another community open.

1. Click **New Participant**, or **Create first participant** if the list is empty.
2. Enter participant details:
   - **Type** — a **Person**, or an **Organisation** (a company, an association).
     An organisation is billed under its **Organisation name**; first and last
     name are then its contact person and optional.
   - **Title**, **First Name** and **Last Name** (required for a person)
   - **Second name line** (optional) — another member of the household, or
     "c/o …". It is printed under the name on invoices, contracts and the QR
     bill.
   - **Email** (where onboarding links and invoice emails go)
   - **Phone** (optional)
   - **Address** — address lines, postal code and city (needed on the invoice).
     It is the billing address, not necessarily where
     the participant's meters are: that is the metering point's
     [building](04-metering-points.md#buildings). When the community has a
     building with an address, **Copy address from building** fills the
     fields from it.
   - **Notes** (optional, internal)

3. Set **Validity Period**:
   - **Valid From:** Participant entry date (defaults to today)
   - **Valid To:** Participant exit date (leave empty for ongoing)

   > **Tip:** Validity periods ensure participants are only billed during active membership.

4. Set **Allocation Weight** (optional — leave empty for the default `1`).
   See [Allocation Weight](#allocation-weight) below.

5. Click **Save Participant**

![The participant form for an organisation](screenshots/03c-participant-organisation.png)

**Same person or organisation as** (at the top of the form) adds a second
participation of someone already in the community — for example after a move
to another flat within it. Name, contact and address are then taken from the
existing party and stay shared: editing them on one entry changes them on every
entry of that party.

The participant is added to the list. Each row shows the name with the
participant's roles and contact details, the address, the membership dates,
then four status icons: **Email**, **Address** and **Metering point** carry
a green check when present and a red mark when missing; **Invitation** is
checked once the participant has used their onboarding link (see below). A
row flagged **Needs attention** is missing an email address, a postal
address or a metering point, and names what is missing in red. Click that
red text to fix it: a missing email or address opens the participant's
form, a missing metering point opens **Metering Points**.

The tabs above the list count the rows and narrow the list: **Current &
upcoming** (the default), **Needs attention**, **No metering point** and
**Ended**. Participants whose membership has ended appear only under
**Ended**. Select the active tab again or choose **Current & upcoming** to return
to the default list.

When someone has several entries, a row with a single meter shows its
location or meter ID below the name. This helps tell a flat and a parking
space apart.

Search by name, email, postal address or the meter label shown in the row.
You can combine a town and surname in either order and omit accents.
If another tab has a match and this one has none,
choose **Show ended** or **Show current and upcoming** to switch tabs and
keep your search. **Clear filters** clears the search and returns to the
default list. If every participation has ended, it opens **Ended** instead.

## Exporting participant data

Administrators and managers can prepare a ZIP for one membership. Only
administrators can do so for a disabled community. Download requires the
same account and current permission. If you need a ZIP for an ended
membership, download it before you [remove contact details](#removing-contact-details-after-departure).

1. In **Participants**, check the membership dates. Use **Ended** for a
   former participant.
2. Choose **More** (⋯) → **Export participant data** → **Prepare ZIP**.
   Reopen the same menu to check progress.
3. Choose **Download ZIP** before the expiry shown (24 hours by default).
   Prepare a new ZIP if the data has changed.
4. Review **manifest.json** for withheld fields and omitted documents.
   Verify the recipient’s identity and review notes and PDFs before
   sharing the files securely.

Account and login data are excluded. Check separately whether the request
covers those records. Readings cover personal assignment periods only.
See the [archive contents](https://github.com/splattner/openzev/blob/main/docs/specs/2026-12-participant-data-export.md)
for details.

### Check assignments and issued contracts

Select the arrow or click the address in a participant's row. **Meter assignments**
shows each assignment's dates alongside the meter's current ID and location.
Select the ID to search for it in **Metering Points**.

Under **Issued contracts**, find the document number, version and date.
Anyone with access to the page can download the exact PDF without issuing
a new version or sending anything to the participant.

## Participant Account Access

Onboarding and invoice sign-in links are available to participant-only accounts.
[Independent-access accounts](11-roles-and-permissions.md#give-a-participant-an-account)
use their normal login; sending or copying an onboarding link is refused.

Participants can:
- Sign in through their onboarding link, and afterwards with their email and
  a password they choose themselves
- View their own consumption and production data
- Download invoices
- Update their account profile

Participants **cannot**:
- See other participants' data
- Manage ZEV settings
- Create tariffs or invoices

Every participant gets an account when they are added; the onboarding link
is how they first sign in to it. The invitation page shows the operator's
[privacy notice](14-admin-console.md#privacy). After direct sign-in, choose
**Open my account** when ready. In **Account → Security**, they can choose a
password without entering an old one. Their chosen password survives changes
to participant details and subsequent link sign-ins. Their email address remains
manager-maintained on the participant record. The **Invitation** status icon shows that
link's state: *Not invited* (no link
sent yet), *Invited* (sent, not used yet, with its expiry date), *Invitation
link used*, *Expired* (with the expiry date) or *Revoked* (by you, or
because the participant set their own password). It is optional: invoices
go out by email either way. Open **⋯** on an entry to send or copy the
participant's onboarding link, or to revoke it. Revoking asks you to confirm
first: the link stops working immediately; the participant's account is not
affected. Sending needs an email address on the participant; until there is
one, the menu says so under **Send onboarding link**. Copying works without
one. The link stays usable for 30 days and can be
reused within that time — copying or resending it hands out the same link,
unless it has expired, in which case a fresh one is issued automatically. Once
the participant sets their own password, the link is revoked. Administrators can also **Link existing** — attach
any existing account other than an admin's, including one that is already a
participant elsewhere, so one person keeps one login — or **Unlink** the current one. Platform → Accounts lists every account and which communities
it belongs to; see [Roles and Permissions](11-roles-and-permissions.md).
Unlinking also revokes the old onboarding link.

If sending or copying a link fails because the participant changed in the meantime,
refresh the list and try again. If the participant was removed, it will no longer appear.

If unlinking fails, an error notification appears even if you closed the
confirmation while it was processing. Open **Unlink** again to retry.

An entry also shows the roles the participant holds in the community today:
**Issuer** (the invoices and contracts are from them), **Representative**
(toward the grid operator) and **Landowner**. The issuer's entry comes first.

### A Participant Forgot Their Password

An account with a chosen password can use **Forgot your password?** on the login
page to request an emailed reset link. For a participant-only account, you can also send or copy the
onboarding link for a participant-only account from **⋯** on their entry: it signs
them in. After completing any two-factor check, they open **Account → Security**
and choose **Reset password**, then enter and confirm
a new password. This action is available for **15 minutes after link sign-in**;
if it expires, they sign in through a participant link again. Signing in through a link
keeps an existing password unless an administrator has required a password change.
If their invoices carry the
[participant QR code](02-zev-setup.md#participant-access-from-the-invoice),
they can also request a sign-in link themselves from the page it opens.

Successful recovery signs out other devices and revokes all onboarding and
invoice sign-in links for the account across its communities. The device used
for recovery stays signed in. If an earlier version already removed a password,
it cannot be restored; the participant chooses a new one. The emailed reset also
revokes sign-in links, then asks the participant to sign in normally with the new
password and any required second factor.

For active accounts with independent access, use **Forgot your password?**
even if the person has yet to set a password. If they use an external sign-in
provider, they can also sign in there. See
[Roles and Permissions](11-roles-and-permissions.md#user-cannot-login).

### Give a Participant Independent Access

Credentials created through participant links cannot carry independent access.
Giving manager/viewer access sends an invitation unless an independent login
already exists; see [promotion and recovery](11-roles-and-permissions.md#giving-a-participant-independent-access)
for the required steps and upgrade effects.

## Participation Contract

With write access, **Contract PDF** issues and downloads a participation
contract using the participant's details, tariffs and ZEV settings, including
the contract notes on the **Documents & emails** tab. If the content has
changed, the next download issues a new numbered version. Otherwise it
returns the existing PDF.

For viewers and archived memberships, **Contract PDF** downloads the latest
issued version. To retrieve a particular version, expand the row and look under
[Issued contracts](#check-assignments-and-issued-contracts).

## Editing Participant Details

1. Go to **Participants**
2. Click the participant's name (or **Edit** in its **⋯** menu)
3. Update fields as needed
4. Click **Save Participant**

Name, contact and address belong to the participant's party. If the party has
several participations, the change shows on all of them.

### Updating Validity Periods

To mark a participant as active/inactive:

- **Ongoing membership:** Leave **Valid To** blank
- **End membership:** Set **Valid To** to the participant's last active day

Both dates count. **Valid To** must be on or after **Valid From**. If an
older record has these dates reversed, batch billing skips the participant.
Correct the dates before generating invoices.

> **Important:** Changing validity dates does not change existing invoices on its
> own. Regenerating a **draft** invoice recalculates it with the new dates;
> invoices that have been approved, sent or paid stay as they are.

## Allocation Weight

**Allocation weight** decides how much of a shared cost a participant carries.
It is used for:

- [Community (common-area) metering points](04-metering-points.md#shared-common-area-metering-points) — always
- Shared fees whose split key is set to *By allocation weight*
  (see [Tariff Configuration](07-tariff-configuration.md#how-a-shared-fee-is-split))

It is a **plain relative number, not a percentage.** Weights of `1`, `1`, `2`
mean the third participant carries twice what each of the others does — the
shares work out as 25 % / 25 % / 50 %. Weights of `10`, `10`, `20` give
exactly the same result. There is no requirement that weights add up to
anything in particular.

> **Not a Wertquote.** The allocation weight is not the legal value quota
> under Art. 712e ZGB, and OpenZEV does not treat it as one. If your community
> has agreed to bill common-area costs by value quota, you may enter those
> figures as weights — but that is your decision, recorded here as a plain
> number.

The default is `1`. Leave the field empty when adding a participant and every
member shares common costs equally — the behaviour you get if you never touch
this setting at all.

![Allocation weight on the participant form](screenshots/03b-participant-allocation-weight.png)

The **Allocation weight** column shows each current participant's share by
allocation weight today, with the weight and the total below it. For example,
with three current participants weighted `1`, `1`, and `2`, the first two rows
show `25 %` over `1 / 4`.

Shares use memberships valid today in Swiss time, including their first and
last day. Ended and upcoming memberships show `–` over their weight.
Search and filters do not affect the total.

Invoice shares may differ: common-area energy uses membership on each reading's
date, while shared fixed fees use eligibility for each billed month.

### Choosing weights

Common bases a community might agree on:

| Basis | Example weights |
| --- | --- |
| Equal split (default) | `1` for everyone |
| Floor area (m²) | `85`, `120`, `64` |
| Number of rooms | `2.5`, `4.5`, `3.5` |
| Agreed value quota | `142`, `210`, `98` |

Use whichever your community's regulations specify. Only one weight per
participant is supported — you cannot bill the lift by value quota and the
laundry by floor area.

> **Editing a weight is retroactive on regeneration.** Changing a weight does
> not alter invoices that have already been sent. But if you regenerate a
> **draft** invoice for an earlier period, it is recalculated with the *new*
> weight. Agree weights before a billing run rather than during one.

## Participant Metering Points

Metering points are assigned to participants on the **Metering Points** page,
each assignment with its own validity period. A participant without any
metering point is flagged **Needs attention**. See
[Metering Points](04-metering-points.md).

## Map

The map shows the community's [buildings](04-metering-points.md#buildings).
An admin can enable it under **Platform → Settings → Functions**. It is off by default.
When you add or change a building address, the enabled map looks up its outline
using OpenStreetMap. Participants' billing addresses are never sent.
See [Privacy](14-admin-console.md#privacy) for the data shared with external services.

- Click an outline for the building's name, its address and the participants who currently hold its meters (or "No participant has meters here"). Two buildings at the same place share a single outline.
- An address that can't be located (typo, incomplete, or simply not entered yet) is just left off the map — a note below it says how many buildings aren't shown. There's no manual pin-placement in this iteration.
- Locating a building can take a short while after saving a new or changed building address, since it happens in the background — refresh the page if a just-added building hasn't appeared yet.

## Removing a Participant

When someone leaves the community, **end their membership instead of deleting
them**:

1. Go to **Participants**
2. Click the participant's name (or **Edit** in its **⋯** menu)
3. Set **Valid To** to the participant's last active date
4. Click **Save Participant**

Past invoices and data remain intact. Invoice periods after **Valid To** skip
the participant.

End the corresponding assignments under **Metering Points** too. Ending a
membership leaves the former participant's access to past documents in place.

### Deleting an entry made by mistake

Use **⋯ → Delete** only for an entry created by mistake. This permanently
removes the membership. The contact and login account remain. OpenZEV refuses
to delete a membership with any invoice (even a draft or a cancelled invoice),
credit, meter assignment, personal energy source, issued contract or inbox
document. A charge also prevents deletion if it names the participant or
applies to everyone on a date during their membership.

### Removing contact details after departure

Managers and platform administrators can remove an ended membership’s contact
details. **This cannot be undone.** You can no longer create invoices or change
assignments for that membership. [Some records still identify the person](#participant-data-retention).

1. Wait until the day after **Valid To**. End each assignment within the membership dates.
2. Finish billing. Paid invoices must cover personal and shared meter assignments
   and recurring fees. Cancelling a draft leaves those dates open.
   OpenZEV applies open credits when it generates the final invoice. If a balance remains,
   pay it out and [record the refund](09-invoice-management.md#refunding-a-credit-note).
3. Check [one-off charges](07-tariff-configuration.md#one-off-charges).
   A share rounded to CHF 0.00 needs no invoice. Each positive share needs
   its own verified line on a paid invoice. Older invoices may lack the link
   to the original charge. Without that evidence, removal can remain blocked
   indefinitely. Keep the membership and review the records. Do not bill again.
4. Hand over any issuer or representative role that depends on this membership.
5. Open **Participants → Ended** and choose **⋯ → Remove contact details**.
   Read the warning, type the displayed name and confirm.

The row shows **Archived**, a date and a short identifier. OpenZEV clears
membership notes, unlinks the account and revokes invitation and invoice links.
Personal energy sources are disconnected. Access through this membership ends,
including inbox access. Separate roles, grants and other memberships still work.

OpenZEV cancels pending participant data ZIPs for this membership and blocks
new requests and downloads, including those by administrators. It deletes
finished ZIPs after saving the change and retries failed deletions.
Downloads already underway may finish.

## Participant Communication

### Onboarding Email

**Send onboarding link** (in the entry's **⋯** menu) emails the participant
their onboarding link. Nothing is sent automatically when you add a
participant. The email text is an admin-managed template — see
[Email Configuration](10-email-configuration.md).

### Invoice Emails

A participant receives an email with the invoice PDF when you send the
invoice (status **Sent**). No email is sent when an invoice is marked paid.
How often invoices go out depends on your ZEV's
[billing interval](02-zev-setup.md#billing-interval).

## Participant Data Retention

Review what remains before responding to a request to erase personal data.

- OpenZEV replaces the name, address and other contact fields with an identifier
  and clears the contact notes when only this membership uses the contact.
  If another membership, a dated role or a separate account link uses it,
  OpenZEV keeps the contact and gives this membership its own placeholder.
  The login account and its details remain.
- Membership dates, weights, meter assignments and readings preserve the basis
  for historical calculations. Invoices, credits, payments and their recorded
  recipient details preserve the accounting trail.
- Issued PDFs, contracts, delivered documents and their titles stay as delivered.
  They can still identify the person. Authorised staff retain access to them.
- The audit log records who performed the action and when. Earlier logs,
  messages, annual exports, backups and copies already downloaded or sent
  may still contain names.

OpenZEV does not decide which records you must keep or for how long. Review
these remaining records and any separate access rights under your own policy.

## Troubleshooting

**Participant cannot login**
- Check that the participant's email is correct — it is their sign-in name
- Hover the **Invitation** icon in the **Status** column to check the link's
  state: *Expired* or *Revoked* links no longer work; send a new one
- For a forgotten password, see [above](#a-participant-forgot-their-password)

**Participant invoices are wrong**
- Check participant validity period (**Valid From/To**)
- Verify metering points are correctly assigned
- See [Metering Analysis](06-metering-analysis.md) to check data quality

## Next Steps

- **Assign metering points:** [Metering Points](04-metering-points.md)
- **Import consumption data:** [Metering Imports](05-metering-import.md)
- **Check billing:** [How Energy Allocation Works](08-billing-allocation-explained.md)
