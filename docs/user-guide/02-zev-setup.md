# ZEV Setup and Configuration

![ZEV settings](screenshots/06-zev-settings.png)

## What is a ZEV?

A ZEV or vZEV is a self-consumption community under Swiss energy law:
- Members (participants) share locally produced solar energy
- Energy is allocated fairly using a timestamp-level allocation model
- Billing is transparent and community-auditable

openZEV supports operating one or many ZEVs, each with independent:
- Participants
- Metering points
- Tariffs
- Invoicing schedules

There are two types:
- **ZEV** — Zusammenschluss zum Eigenverbrauch: the members sit behind one shared grid connection
- **vZEV** — virtueller Zusammenschluss zum Eigenverbrauch: the members keep their own grid connections and are combined through the grid operator's meters

## Creating a ZEV

There are two ways to create a ZEV:

### Option A: Self-Registration { #option-a-self-registration }

New users can register themselves and create their ZEV without admin involvement.

**Step 1: Register on the login page**

1. On the login page, select **Create account**.
2. Enter your **Email address**. It is your sign-in name.
3. Select **Request verification link**.

The dialog shows the same confirmation for every accepted request.
The email may take a few minutes. A pending
registration can receive a fresh verification link. openZEV normally sends at
most one link per address every 15 minutes. Established accounts receive no
registration email.

**Create account** is shown only while self-registration is enabled (an admin
can turn it off under **Platform → Settings → Functions**).

**Step 2: Verify your email**

1. Open the verification email. The default subject is “Verify your openZEV account”, or its translation if you use openZEV in French or Italian. An administrator can change the subject.
2. Click the verification link (valid for 24 hours)
3. openZEV takes you to **Set your password**. If it reports an incomplete
   link, open the original link directly from the email.

If your account fails to load after verification, choose **Retry**. If that
fails, choose **Reset your password** and use the same email address. Sign in
with the new password to continue ZEV setup without reopening the verification link.

**Step 3: Set your password (Step 1 of 2)**

1. Enter a new password.
2. Confirm the password
3. Click **Set password**.

If prompted, finish two-factor enrolment in **Account → Security**. Choose
**Set up your ZEV** in Account to continue, even if you already participate
in another community. You can return to **Account settings** if you are
waiting to join an existing community. You don't need to reopen the email link.

**Step 4: Create your ZEV (Step 2 of 2)**

1. Fill in the ZEV details:
   - **ZEV Name** — Community identifier (required)
   - **Start Date** — When the ZEV begins operation (defaults to today)
   - **ZEV Type** — `ZEV` or `vZEV`
   - **Billing Interval** — Monthly, quarterly, semi-annual, or annual
   - **Postal Code** — Postal code of the grid connection (optional); suggests
     the grid operator below from ElCom's official register
   - **Grid Operator** — Your VNB name (optional)
   - **Bank Name** — Bank holding the payment account (optional)
   - **Bank IBAN** — Account receiving participant payments (optional; required for QR payment details)
   - **Payment recipient address** — printed as the creditor address on QR-bills.
2. Click **Create ZEV & finish**
3. You are redirected to the dashboard as the issuer and manager of your new ZEV

> **Note:** A self-registered account may set up a ZEV of its own, and becomes its manager. It can create one ZEV this way; to run more, an admin creates them or another manager gives access.
>
> The IBAN belongs to the account that receives participant payments. If you enter one, provide the payment recipient's address as well so QR-Rechnungen can be generated. Skipping it leaves invoices without payment details until you add it under **Billing & payment** in ZEV Settings.

### Option B: Admin-Created ZEV (with Responsible Person Wizard)

Admins can create a ZEV together with a new responsible-person account in a single wizard. See [Platform → Overview → ZEVs](14-admin-console.md#zev-management) for details.

## ZEV Settings

**Managers** configure their community in **ZEV Settings** (sidebar entry
**Setup → Settings**, `/zev-settings`). The settings are organized into tabs:

- **General** — name, start date, ZEV type, grid connection
- **People & access** — who issues the invoices, who represents the ZEV toward
  the grid operator, the landowners, who may manage or view the ZEV, and other
  contacts (see [People & access tab](#people-and-access-tab))
- **Billing & payment** — billing interval, invoice language, payment term,
  invoice presentation, participant QR code, invoice prefix, bank details, VAT
- **Documents & emails** — invoice email template, notes, contract notes
- **Energy data** — manage [energy data sources](20-energy-data.md) when the feature is enabled.
- **Audit log** — this ZEV's audit events (see
  [Audit Logs](14-admin-console.md#audit-logs))
- **Export / transfer** — whole-ZEV export archive (see
  [ZEV Export and Import](17-zev-transfer.md))

One save bar serves the General, Billing & payment and Documents & e-mails
tabs. A dot on a tab marks unsaved edits, and the bar names the tabs that hold
them. Switching tabs keeps your edits; **Save** checks all settings and opens
the first invalid field. Switching communities or leaving settings asks for
confirmation while edits are unsaved. The People & access and Energy data tabs
save each action as you make it. If you only have read access, the fields are
shown as flat read-only values.

### General tab

Name, start date and ZEV type come first, in one row, without a heading of their own (the tab is already called
General). The start date is required, so its field has no clear button.

| Setting | Purpose | Required |
| --- | --- | --- |
| **Name** | Community identifier | Yes |
| **Start date** | When the ZEV begins operation | Yes |
| **ZEV type** | `ZEV` or `vZEV` | Yes |

#### Grid Connection

In **Grid Connection**, each field's guidance appears directly beneath it.

| Setting | Purpose | Required |
| --- | --- | --- |
| **Postal Code** | The grid connection postcode helps suggest a grid operator and tariff URL. It also helps [compare imported rates with ElCom](07-tariff-configuration.md#comparing-your-selection-with-elcom) | No |
| **Grid Operator** | VNB name (Verteilnetzbetreiber) | No |
| **Tariff document URL** | Where this operator publishes its machine-readable tariffs (Art. 7b StromVV). Used by the [tariff import](07-tariff-configuration.md#importing-tariffs-from-your-grid-operator); the field's guidance ends in a link to it (not shown to read-only roles) | No |
| **Grid Connection Point** | Verknüpfungspunkt / EAN identifier | No |

> **Tip:** Enter a **Postal Code** and openZEV suggests the grid operator that
> serves it, sourced from ElCom's official register. Click the suggestion to
> fill in **Grid Operator**. If that operator has a registered tariff
> document URL, a second suggestion offers to fill in **Tariff document
> URL** too — but only after **Test this URL** confirms the address actually
> serves a tariff document. Operators sometimes move the file without
> ElCom's copy being updated, so an untested suggestion is never saved
> automatically, and an address you already entered is never overwritten.

### People & access tab { #people-and-access-tab }

**People & access** shows, on one page, who the community deals with and what
each of them may do in openZEV — on the same row: whether a person manages
the community, can only read, or has no access, and the buttons to change it.
Look under **Roles**, **Teams** and **Other people**. Viewers can read
the tab. Only managers and platform admins can inspect team rosters here
or change access.

![People & access tab](screenshots/06d-zev-people.png)

#### Roles

Every role has a start date (and, once it ends, an end date), so documents
always name whoever held a role on their own date:

| Role | What it does | Which date counts |
|---|---|---|
| **Issuer** | Invoices, contracts and annual statements are from this party: its name and address head the document, and it is the creditor on the QR bill. Its login manages the community | An invoice: the last day of its period. A contract: the day it is issued. An annual statement: 31 December |
| **Representative toward the grid operator** | Who acts for the community toward the grid operator (VNB). Its login manages the community | — |
| **Landowners** | The owners of the plots or buildings in the community — several when it spans several plots, as a vZEV usually does. Each landowner can be linked to the [building](04-metering-points.md#buildings) it owns | — |

- **Change issuer** and **Change representative** (**Set issuer** / **Set
  representative** while nobody holds the role) open a form that picks a party
  and a date. The current holder ends the day before. Invoices for earlier periods
  keep naming the earlier issuer, and an invoice that is already approved never
  changes.
- **The issuer and the representative manage the community.** While a party
  holds one of these roles, its login — its own, or the one of its participant
  entry — has manager access, shown on its row (see
  [Access on each row](#access-on-each-row)), and loses it when the role ends. Before a change takes
  effect, a confirmation names the login that gets access, or says that nobody
  does because the party has no login. A change that would leave the community
  without any manager is refused: give someone manager access first.
  A passwordless participant needs an access invitation before you assign the
  role; see [participant account access](11-roles-and-permissions.md#give-a-participant-an-account).
- **Landowners get no access** through their role: a landowner does not see
  other participants' data.
- Without an issuer, documents carry only the community's name. The page says
  so until one is set.
- **Add landowner** adds a party from a date, optionally with the building it
  owns; **Set building** / **Change building** on a landowner's row links or
  re-links it (choose the building in the dialog, then **Save**), and **End** asks for the
  landowner's last day and a confirmation. **End** appears as a button or under
  **⋯** when the row also has access actions. A party that owns two
  buildings has two landowner rows. Ending a role before it started removes
  it.
- Whoever a ZEV is created for — through self-registration or the admin
  wizard — is its issuer and a landowner from the start date, and manages it
  through the issuer role. A ZEV that starts later gives them manager access
  until the start date, so they can set it up beforehand.

#### Access on each row

Every person on the tab shows its access to openZEV on its own row:

- **Issuer and representative** — the login that manages, for as long as the
  role lasts; that access changes with the role. A holder
  without a login says so, and **Invite** sends it an invitation to set one up
  (as manager).
- **Landowners and other people** — **Manages in openZEV** (through a role),
  **Manager** or **Read only** with the login, or **No access to openZEV**.
  Without access, press **Give access** (or **Invite**, when the person has no
  login yet — the invitation goes to the email address on the person): a dialog
  opens with the person selected and asks for the level (**Manager** or **Read only**)
  and, optionally, an end date. With access, the **⋯** menu on the row has
  **Make manager** / **Make viewer** (making a manager a viewer asks for
  confirmation), **Resend invitation** for an invitation that has not been
  accepted, and **Remove access**, after a confirmation.

Changing the level keeps any scheduled start and end dates. To bring a
future start forward, choose **Start today** from the **⋯** menu and confirm.

**Invitation pending** marks a login that has not been set up yet. A ZEV
keeps at least one manager — by access or through a role — unless an admin
deactivates that account. Removing the last one, or making them a viewer, is
refused, and so is anything else that would take the last manager away: ending
or handing over the issuer role, unlinking the account of the issuer's
participant, deleting that participant, or deleting the account. Give someone
else manager access first. Before removing your own manager access, make sure
another manager can sign in. If you invited them, wait until they accept.
Every change is recorded in the ZEV's audit log.

#### Team access

1. Open the [team link](11-roles-and-permissions.md#teams) and check the
   selected community. Or choose **Give access → Team** under **Other people**
   and select the team or paste the link.
2. Choose **Read only** or **Manager** and a duration. For a managing agency,
   choose **Follow an organisation’s role** and select the organisation.
   Members then manage the community whenever that organisation is issuer
   or representative, including future terms.
3. Choose **Send offer**. Ask the team admin to accept under **Account →
   Teams** by the date shown. No email is sent. You can **Withdraw offer**
   while it’s pending.

Acceptance applies the offer to **all current and future members**. Expand
the member count to see who has access. Trust the team admins to decide
who can see residents’ personal data.

Changing a grant’s level keeps its planned dates. Promotion or an earlier
team start needs a new acceptance. **Make viewer** and **Remove access**
apply immediately. **Unlink team** ends only the organisation link and keeps
its roles. If several sources overlap, **End team access** removes them
together. Personal grants and access through other teams remain.

#### Other people

**Other people** lists the contacts that are not participants — such as a
property management company that represents the community — and everyone else
who has access: a participant given read-only access, or a login added by email
(a bookkeeper). **Add contact** creates a contact (a person, or an organisation
with a contact person); the pencil on a contact's row edits it, and a contact that holds no role
and has no access can be removed with the **Delete** trash icon on its row. In a role's party picker, **New contact…** creates one on the spot.

**Give access** in the header opens the same dialog. To add someone, pick a
**party of the community** or enter an **email address**, choose **Manage** or
**Read only** and, if the access should end, a last day. Someone with an
openZEV login gets access straight away and a notice by email; anyone else
gets an invitation email to set up their account — a party at its own email
address, after which the new login belongs to that party.

### Billing & payment tab

![Billing and payment settings](screenshots/06b-zev-billing-settings.png)

The tab has three sections.

#### Invoices

| Setting | Purpose | Required |
| --- | --- | --- |
| **Billing interval** | Invoice frequency (see below) | Yes |
| **Invoice language** | Language for generated PDFs (de/fr/it/en) | Yes |
| **Payment term (days)** | Days from the invoice date until payment is due (default 30, 1–365). The invoice date is the day you approve the invoice | Yes |
| **Invoice-number prefix** | Prefix for invoice numbers (default: `INV`); 1–10 uppercase letters, digits or hyphens | No |
| **Credit-note-number prefix** | Prefix for credit-note numbers | No |
| **Itemise price bands on the invoice** | Show each price band of a multi-band tariff as its own line (see [below](#price-bands-on-the-invoice)) | No |
| **Participant QR code on the invoice** | Print a QR code that opens the invoice online (see [below](#participant-access-from-the-invoice)) | No |

#### Payment recipient

| Setting | Purpose | Required |
| --- | --- | --- |
| **Bank name** | Internal reference for the payment account (never printed) | No |
| **Bank IBAN** | Account participants pay into; without it invoices carry no payment details or QR payment slip. An invalid IBAN is flagged next to the field and keeps you from saving | No |

With an ordinary Swiss or Liechtenstein IBAN, **Add a payment reference to new invoices**
prints an RF reference on the QR payment slip to help match payments.
The setting starts enabled for new ZEVs. Existing ZEVs keep their preference.

A QR-IBAN always uses a QR reference (QRR). If your bank gives you a six-digit
prefix, enter it with any leading zeros.

After changing the issuer or bank account, check **Overview** for drafts
that need regeneration before approval.

A structured reference requires both addresses before approval. Edit the
issuer’s address under **People & access** and the recipient’s in their
participant record.

#### VAT and rounding

| Setting | Purpose | Required |
| --- | --- | --- |
| **VAT treatment** | How VAT is applied when billing participants (see [below](#vat-configuration)) | No |
| **VAT number** | Swiss UID — shown only when VAT treatment is *VAT-registered* | If registered |
| **Rounding of amounts** | Round what participants pay to 5 Rappen (see [below](#rounding-to-5-rappen)) | No |

#### Document numbering

Invoice and participation-contract numbers are assigned automatically. Their
counters cannot be reset through settings or the standard API.

### Documents & emails tab

Three sections:

- **Invoice email** — the subject and text of the email that carries each invoice
  (see [Email Templates](#email-templates) below). Until you customise it, the
  shipped text is used in the community's invoice language.
- **Contract PDF** — free-text fields printed in the contract participants receive:

  | Setting | Purpose |
  | --- | --- |
  | **Local tariff notes** | Free-text conditions for the local tariff |
  | **Additional contract notes** | Extra text for the participation contract |

- **Notes** — your own notes about the community. They appear on no document.

### Billing Interval

Choose how often invoices are generated:

- **Monthly** — One invoice per month
- **Quarterly** — One invoice per 3 months
- **Semi-Annual** — One invoice every 6 months
- **Annual** — One invoice per year

> **Tip:** Monthly is most common for community billing; annual works for smaller communities or cooperatives with annual settlements.

### VAT Configuration

**VAT treatment** has three options:

- **Not VAT-registered** (default) — tariff prices are billed exactly as you
  entered them. No VAT line appears. Use this when the prices you entered are
  already the final amounts your participants should pay.

- **VAT-registered** — enter your **VAT Number** (UID format), and ask an admin
  to configure VAT rates ([Platform → Settings → VAT](14-admin-console.md#vat-settings)).
  openZEV applies the active rate to what the ZEV supplies to the participant.
  See the [billing examples](08-billing-allocation-explained.md#rounding-and-vat).

- **Not registered — fold VAT into prices** — for the common case of a small
  ZEV that is *not* registered but whose grid operator invoices it **with VAT
  it cannot reclaim**. Enter tariff prices net, exactly as the operator
  publishes them (this is also what the [tariff import](07-tariff-configuration.md#importing-tariffs-from-your-grid-operator)
  writes). At invoice time openZEV grosses up grid energy, grid fees, levies
  and metering by the active VAT rate. Your own local (solar) energy and
  feed-in prices stay unchanged. In any tariff category, a negative feed-in
  price charges the producer at the net rate. No VAT line appears — a non-registered
  issuer must not show one — but the amounts billed are gross, so you recover
  what the operator charged you. The folded-in VAT is recorded per invoice for
  your bookkeeping.

  An admin still has to configure the VAT rate for this to take effect; with no
  active rate, prices are billed unchanged.

If no VAT rate is active for an invoice period, VAT defaults to **0%** in every mode.

### Rounding to 5 Rappen

Switzerland has no coin below 5 Rappen. Set **Rounding of amounts** to
*Round to 5 Rappen* and the amounts participants pay are rounded to the
nearest CHF 0.05:

- the **invoice total**,
- the **amount due** after a credit note was set against the invoice, and
- every **credit note**.

A net payout to a producer (a negative total) is rounded the same way.

Line items and VAT stay exactly as calculated. The difference (at most
CHF 0.02) appears as its own **Rounding** line on the invoice and credit note,
so VAT is never calculated on it. The QR payment slip and payments use the
rounded amount. The setting is off by default, and changing it only affects
invoices and credit notes created afterwards.

### Price bands on the invoice

A tariff can carry several price bands — peak and off-peak, a weekend rate, a
different winter price. By default such a tariff appears on the invoice as
**one line**, priced at the average of the bands your participant actually
used, weighted by how much they used in each.

That average is nobody's published rate. It also differs from participant to
participant: someone who runs their washing machine at night gets a lower
figure than their neighbour, from the same tariff. Neither can check the
invoice against the tariff sheet they were given.

Tick **Itemise price bands on the invoice** and each band that was used gets
its own line at its own rate:

```
Netznutzung – HT (Hochtarif)    412.0000 kWh × 0.28400   117.01
Netznutzung – NT (Niedertarif)  638.0000 kWh × 0.19100   121.86
```

The bands are named the way your participation contracts name them, so the two
documents agree.

The invoice costs exactly the same either way — a tariff's total is worked out
first and then divided across its band lines, never the other way round. A
tariff with only one band is never split.

Fixed monthly and yearly fees are not affected: they have no bands. Neither
are percentage-of-energy tariffs, whose price comes from the grid rate rather
than from a band of their own.

This changes invoices **generated from now on**. Invoices you have already
generated are left exactly as they are; regenerate one (only possible while it
is still a draft) if you want it in the new shape.

### Participant Access from the Invoice

Enable **Participant QR code on the invoice** under **Settings → Billing &
payment** to add a second QR code to newly generated invoices. The setting
is off by default. Existing PDFs stay unchanged.

**Before issuing real links**, ask the operator to try a dummy invoice link.
Keep the full QR link private. Older QR codes still work and can expose
the secret in the first page request. New codes keep it after the `#`.
Check that proxies forward the `Authorization` header to the API and
that logs and monitoring omit private links, headers and request bodies,
including on failed requests. Disable email click tracking for private links.

The access code appears on the insights page, separate from the payment QR
code. Fee-only invoices without consumption and invoices for anonymized
participants have no access code.

**Anyone with a copy of the code can open that invoice without signing in.**
They can see the amount, payment status, line items, consumption and charts,
and choose **Invoice as PDF** to download the file if available.
The browser removes the private part of the link when the page opens.
To reopen it after a refresh, scan the original code again.
They cannot change the invoice or open other invoices. The link has no
expiry date. Disabling the community or switching off participant invoice
access blocks the link while that setting is off. To stop a shared code
from working again when you re-enable access,
[revoke the link](09-invoice-management.md#participant-access-links).

**Invoice as PDF** opens the delivered copy if available, otherwise the
PDF saved on the invoice. If neither copy is available, the page hides
the download link.

**Send me a sign-in link** requests a one-time link for the participant.
openZEV sends it only to the address on file and only if the account can
use participant links. The page gives the same response either way. If
two-factor authentication is enabled, the participant must complete it
before opening the portal.

### Email Templates

**Managers** can customize invoice email templates in **ZEV Settings → Documents & emails**:

![Document and email settings](screenshots/06c-zev-documents-settings.png)

- **Subject line** — Email subject sent with invoices
- **Email body** — Message body sent with invoice PDF attachment

Both fields support variable placeholders such as `{invoice_number}`, `{zev_name}`, `{participant_name}`, `{period_start}`, `{period_end}`, `{total_chf}`, and `{amount_due_chf}`. See [Email Configuration → Email Templates](10-email-configuration.md#email-templates) for the full variable reference.

Subject and body can inherit the platform template or use your own text
independently. Their badges show the saved choice; **Unsaved changes** marks a
staged edit. **Use platform default** takes effect after **Save**. See
[Email Configuration](10-email-configuration.md#email-templates) for details.

If a template contains an invalid placeholder, the system falls back to defaults automatically.

For more details on email delivery, see [Email Configuration](10-email-configuration.md). For system-wide default email templates managed by admins, see [Platform → Templates → Email templates](14-admin-console.md#email-templates).

## Access Control

Access to a ZEV is given per community:

| Relation | Access |
| --- | --- |
| **Admin** | Global access to all ZEVs, users, and settings |
| **Manager** | Full operational management of this ZEV (whoever created it manages it as its issuer) |
| **Viewer** | Reads community data and can download reports and transfer archives. Participant data ZIPs require management access. |
| **Participant** | Read-only access to own metering data and invoices |

Who may manage or view a ZEV is set on the
[People & access tab](#people-and-access-tab).

Admins manage user accounts in **Platform → Accounts**.

Participants automatically see only their own metering data and invoices (ZEV-scoped access).

## Data Ownership and Privacy

- All metering data is scoped to the ZEV — participants cannot see other participants' readings
- Invoices are private to their recipient and the community's managers and viewers
- Admins have global read access for monitoring and compliance

## Multi-ZEV Operations

If running multiple ZEVs:

1. **Choosing the ZEV:** The selected community is named above the page title on every page; click the name (it has a small arrow when you have more than one community) and pick another from the list. Platform pages (`/admin/*`) show **Platform administration** there instead — enter a ZEV via **Platform → Overview → ZEVs → Manage**
2. **Each ZEV is independent:** Tariffs, participants, and invoices are isolated
3. **One account, several communities:** an account can manage or view several ZEVs and take part in others; the list behind the community name shows each with your relation to it

## Next Steps

- **Add participants:** [Managing Participants](03-participant-management.md)
- **Configure metering points:** [Metering Points](04-metering-points.md)
- **Import readings:** [Metering Imports](05-metering-import.md)
- **Set up tariffs:** [Tariff Configuration](07-tariff-configuration.md)
- **Email setup:** [Email Configuration](10-email-configuration.md)
