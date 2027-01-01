# ZEV Export and Import

Move a community between openZEV instances using one archive.
To transfer only tariffs, select **Tariffs**.

![Export dialog with the sections to include](screenshots/06e-zev-export.png)

## What it is for

- **Moving a community between instances** — from a trial installation to a
  production one, or between hosting providers.
- **Taking a copy off the instance** — an archive is a readable record of a
  community. The default export captures the structure (settings, participants,
  metering points, tariffs and charges); tick readings and invoices for a full copy
  including billing history, and invoice PDFs too if you need the original
  issued documents rather than a reprint.
- **Starting a new community from an existing one** — export the tariffs and the
  metering-point layout, import them, then add participants by hand.

An import creates a **new ZEV** with new internal identifiers. Bookmarks,
audit log entries and references in other systems still point to the original.
To restore data in place, use [Backups](18-backups.md).

## Exporting

1. Open **Setup → Settings → Export / transfer** for the community.
2. In the **Transfer archive** card, click **Export ZEV**.
3. Pick the sections you want. The **structure sections are pre-ticked** — ZEV
   settings, participants, metering points, tariffs and charges — and readings,
   invoices, invoice PDFs and participant documents start unticked, because they are the bulk of the
   file and can take a while to stream.
4. Click **Download archive**.

Check the community name in the Export panel. Switching tabs preserves
unsaved settings and leaves **Save** available. Admins, managers and viewers
can export even when the community is disabled. Only admins can import an
archive, from the platform’s ZEV list.

**Deactivate** on the same tab keeps the community’s data. Managers and
viewers retain read access. Participants can still open delivered documents
in **My documents** but lose access to other community data. Only an admin can
reactivate the community.

You get a file named `openzev-export-<community>-<date>.zip`.

> **An export is a personal-data extract.** It contains participants' names,
> addresses, email addresses and their full consumption profiles in one file.
> Treat it the way you would treat the participant list itself: encrypt it in
> transit, and delete it once the transfer is done. Every export is recorded in
> the audit log with the sections that left the instance.

### Sections

| Section | What travels |
|---|---|
| **ZEV settings** | Name, type, grid operator, billing interval, invoice prefix and language, payment term, bank details, VAT number, notes, the invoice email template, and the contract-PDF notes |
| **Participants** | Names, addresses, contact details and validity windows |
| **Metering points & assignments** | The community's buildings, meters (each in its building) and which participant held each one over which period |
| **Tariffs** | Every tariff, all its versions, and their price bands |
| **Charges** | The community's [one-off charges](07-tariff-configuration.md#one-off-charges) and who each is billed to — needs Participants |
| **Meter readings** | Billable and held SDAT-CH readings, with delivery provenance and quality, as CSVs per meter. Includes physical grid readings and comparison settings. |
| **Own energy data** | Personal and community-operated sources and any recorded 15-minute history — opt-in, see below |
| **Invoices** | Invoices, line items, payments (also those from [bank files](09-invoice-management.md#importing-payments-from-the-bank)), and reading-correction review flags with their source evidence |
| **Invoice PDFs** | The original PDF for each invoice or credit note that has one — needs Invoices |
| **Participant documents** | Everything in the participants' document inboxes — invoices, contracts, statements and operator documents, with the exact files delivered — needs Participants |

### Bank payments on a shared account

Export all communities sharing an account before resuming payment imports.
The archive preserves spending at the time of export. A second community
from the same snapshot brings its own bookings without deducting them twice.
Separate installations cannot track each other's subsequent bookings.
If an import would spend the same money twice, openZEV refuses the transfer.
Check the bank statement and reconcile any changes between exports.

To find earlier bookings after a move, choose **Booked** under **Billing →
Payments received**. The original file history stays on the old installation.

### Own energy data

Select [Own energy data](20-energy-data.md) explicitly to transfer sources
and their history. It requires **Participants** and **Metering points &
assignments**. A request with no section list omits it.

The archive includes source details such as the Solar Manager ID or name.
It excludes keys, push tokens and live connections. Imported sources start
disconnected.

Retained readings stay linked to their original source after a provider
change or meter retirement.
Reactivate the meter before reconnecting live data or forecasts.
Including a grid connection creates a physical ZEV even if you omit ZEV settings.

- Participants reconnect their own sources under **My metering points**.
- Managers reconnect community-operated sources, including the grid connection
  point, under **Settings → Energy data**.

The dialog disables sections with unmet prerequisites and explains what to
select. For example, **Invoice PDFs** requires **Invoices**.

**Participant invoice QR codes start disabled** on an imported community.
Enable them on the new instance if needed.

Tariffs and invoices are deliberately **independent** of one another: an invoice
records what was charged rather than pointing at a live tariff, so billing
history can travel without the pricing structure and vice versa.

### What deliberately does not travel

- **Teams and access grants.** Memberships and links between organisations
  and teams stay on the original instance. Review access after import.
- **User accounts.** Participants are exported without any link to a login, so an
  archive can never grant anybody access to anything.
- **Generated invoice PDFs — unless you explicitly tick Invoice PDFs.** Left
  unticked, an imported invoice reports "not generated" until one is next
  rendered, and that render uses *today's* template — it will not be
  byte-identical to the document the participant received. If you have a
  retention obligation for the original documents (or are retiring the
  community and want to keep exactly what was issued), tick the section and
  the original bytes travel with the archive instead.
- **Email and PDF templates** stored in the admin console. These are
  instance-wide customisations rather than ZEV data. The per-ZEV invoice email
  template and contract notes *do* travel, in the ZEV settings section.
- **Audit events, import logs and system settings.** Instance-scoped.

## Importing

Importing is **admin-only**, because it creates a ZEV and only admins create
ZEVs on an openZEV instance.

1. Open **Platform → Overview → ZEVs**.
2. Click **Import ZEV**.
3. Choose the `.zip` archive. openZEV reads its manifest and shows what is inside,
   with a row count per section.
4. Optionally rename the new community.
5. Untick anything you do not want.
6. Click **Import**.

The importing admin becomes the manager of the new ZEV. The participants section
also brings the community's people and organisations (also those who are not
participants) and who was its issuer, representative and landowner, and since
when. An archive from an older openZEV version has no issuer, so its documents
carry the community's name until one is set.

> **Each successful import creates a new community.** If you are unsure
> whether an import went through, check the ZEV list before trying again.

### Participants arrive unlinked

Even when an account with the same email address already exists on the instance,
imported participants are **not** connected to it. Matching on an email address
found inside an uploaded file would let anyone who can edit that file hand an
existing account access to a community's data. Link accounts by hand afterwards —
see [Participant Management](03-participant-management.md).

### Invoice numbering

Numbering resumes above the highest imported invoice number. With no invoices
to import, numbering starts at 1.

Imported invoices keep their payment references and creditor accounts. If
the destination already has the same reference on that account, the import
identifies the affected invoice and rolls back. For a trial copy on the same
instance, untick **Invoices**. This also deselects **Invoice PDFs**. Check
for [duplicate meter IDs](#meter-ids-are-unique-across-the-whole-instance)
too. To keep the full history, import into a separate instance.

## When an import is rejected

A validation error rolls back the entire import. The dialog groups the problems
it found by section and entry and explains each error.

### Overlapping tariff bands

If a tariff has a flat rate and a timed rate for the same month, the import
names the tariff and the overlapping months. Correct the bands in the source
community so the two rates cover different months, or use timed bands for
those months. Then export the community again and import the new archive.

### Meter IDs are unique across the whole instance

This is the most common rejection. A meter ID identifies a physical meter, and
openZEV allows it to exist only once per instance — so a community cannot be
imported alongside one that already holds the same meters:

```
Metering point 'CH-DEMO-CONS-0001' already exists on this instance.
Meter ids are unique instance-wide, so this ZEV cannot be imported
alongside the one that already holds this meter.
```

The dialog names each conflicting meter. For a trial copy, untick **Metering
points & assignments**. To keep the meters and their readings, import into a
different instance.

### Format versions

Every archive records the format version it was written with. An archive from a
newer openZEV than the one you are importing into is **refused outright** rather
than partially understood:

```
Unsupported archive format version 2. This instance reads version(s): 1.
```

Upgrade the target instance and try again.

**Archives without buildings.** Archives written before buildings existed
(format 5 and older) import fine. Their metering points are placed the way
openZEV placed existing communities when it added buildings: a ZEV gets one
building, a vZEV one building per distinct participant address. That is a
**guess** from billing addresses; check the
[buildings](04-metering-points.md#buildings) after importing. If you import
without the metering-points section, the new community gets a single building.

### Corrupt or inconsistent archives

An archive that cannot be read — a file that is not really a ZIP, a manifest
that is damaged, a readings file that is unreadable — is refused with a clear
message instead of failing halfway through. Nothing is created unless
everything validates, and the import also checks that each section really
contains the number of entries its manifest promises; if the archive's own
declaration disagrees with its contents, it is rejected as inconsistent.

### Readings member names

Inside the archive, each meter's readings live in a file named after the meter
ID, with a short checksum suffix so two meter IDs that look similar after
sanitising still get separate files (e.g. `A/B` and `A_B`).

## Archive contents

The archive is an ordinary ZIP; you can open it to check what you are about to
move.

```
openzev-export-demo-community-2026-08-04.zip
  manifest.json          format version, export time, sections, row counts
  zev.json               community settings
  participants.json
  buildings.json         the community's buildings
  metering_points.json   including assignments and each meter's building
  tariffs.json           versions and price bands
  invoices.json          invoices, line items and payments
  bank_transactions.json bank payments, shared balances and itemised batch identifiers
  boundary_config.json   grid meters and internal comparison settings
  boundary_readings.csv  grid readings including superseded versions
  readings/<meter>.csv   one file per meter (name includes a short checksum)
  supplementary_sources.json            energy data sources, if ticked
  supplementary_readings/<meter>.csv    15-minute readings, one file per meter with history
  invoices/pdf/<invoice>.pdf   one file per invoice that has a rendered PDF, if ticked
  delivered_documents.json     the participant documents, if ticked
  delivered_documents/<id>.pdf the delivered files, one per document
```

Readings use the same column layout the
[metering import](05-metering-import.md) reads — `meter_id`, `timestamp`,
`energy_kwh`, `direction` — plus `resolution` and `import_source` so nothing is
lost in a round trip. An individual CSV can therefore be fed to the normal
metering import if you only want one meter's data.

## Size and timing

Archives compress well, because meter readings are highly repetitive. As a
reference point, a three-meter community with four months of 15-minute data —
34,848 readings — produces a 180 KB archive in about a second, and imports in
about seven.

A transfer can include up to 2,000 PDF files and 500 other files. An issued
invoice and its copy in a participant’s inbox count separately. The upload
limit is 50 MiB. The default limit after decompression is 500 MiB.

If the export exceeds a limit or times out, deselect sections you can leave
behind. **Each import creates a new community.** Keep everything you need
together in one archive. A second import cannot add files to the first.
If the complete set will not fit, keep the original instance available.

## Related

- [ZEV Setup](02-zev-setup.md) — creating a community from scratch
- [Participant Management](03-participant-management.md) — linking accounts after an import
- [Metering Imports](05-metering-import.md) — loading readings on their own
- [Platform Administration](14-admin-console.md) — where the import lives (sidebar group **Platform**)


## Import diagnostics

Normal import notices follow the selected interface language. Uncommon technical
details are available by opening **Technical details** and may remain in English.
