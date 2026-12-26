# Tariff Configuration

Open **Tariff components** to manage individual tariffs or **Price progression**
to see their combined prices over time.

![Tariffs page](screenshots/07-tariffs.png)

Select a column heading to sort within each category. **Price** uses the lowest
listed CHF rate across bands, with unavailable prices last. **Unit** sorts by kWh,
month or year. **Applies** can show several schedules and does not sort.

In card view, **Sort by** appears only if a category in the group has at least two tariffs.

Sorting an import preview preserves your selections and billing choices.

## Compare a price with ElCom

Choose the listed grid operator and enter the connection postcode in
community settings. Match the participant’s equipment and connection as
well as consumption. H3 and H4 both use 4,500 kWh per year, but only H3
has an electric water heater.

The [ElCom standard product](https://energy.ld.admin.ch/elcom/electricityprice)
includes annual charges. A gap in the variable price alone cannot identify
a missing levy. Check the tariff sheet. A dated warning can cover one
flat local price even when annual ratios are unavailable. Weight varying
rates by actual consumption. For tenants and lessees, check the agreement
and all internal costs against the same quantity without participation.

## What is a Tariff?

A **tariff** is a pricing rule that defines how to charge participants for energy.

Each tariff has:
- a **Category** — `Energy`, `Grid Fees`, `Levies` or `Metering Tariff`
  (groups the lines on the invoice)
- a **Billing mode** — per kWh (*By energy*), a *Percentage of energy
  tariffs*, a *fixed producer share* for local energy, or a fixed fee (monthly, yearly, per metering point, or shared
  across the community)
- for per-kWh tariffs, an **Energy type** — which energy it prices:
  - **Local** — energy supplied within the community (solar)
  - **Grid** — energy imported from the external grid
  - **Feed-in** — credit for production fed back

The list is grouped by what applies when, with one row per tariff. The first
group, with no heading of its own, shows each tariff's version in force today;
**Upcoming** shows tariffs that have nothing in force yet but a version that starts later (for
example next year's grid tariff, once imported); **Ended tariffs** is folded away and
shows tariffs that have ended altogether — open it to look at or edit one that
ended by mistake. When a tariff in force has a later
version, its row says so under the validity — *From 01.01.2027: 0.315 per kWh
(+6.8 %)* when the same bands get new prices (the change in brackets, one
figure per band, in the order of the prices), *Prices and schedule change from
01.01.2027* when the bands themselves change — and clicking that line opens the
later version. **Ended tariffs** opens by itself when you follow a link to the past
version of a tariff that has ended.

Where the community adds upstream VAT on invoices, a plain note beside the
actions explains that the displayed prices are net.

Each category is a rate card, set like the tariff overview PDF, with one row
per tariff:

- **Tariff** — the name, with a small icon for its energy type (a plug for
  grid, a solar panel for local, an arrow for feed-in; hover it for the name),
  and the first line of its note
- **Applies** — when each band applies (for example *High (HT) Mon–Fri,
  07:00–21:00*, one line per band), the percentage and the grid price used as
  its base (with “incomplete base average” when dynamic coverage is partial),
  or a fee’s allocation basis
- **Price (CHF)** and **Unit** — the displayed version’s rate, per kWh, per
  month or per year
- **Valid** — the version's validity: since when it applies (*since 01.07.2026*),
  until when (*until …*), from when it will (*starts 01.01.2027*, with the year
  in bold, and the month too when it starts this year), or when it ended

An unnamed band shows its time window once. A high, low or time band with
**no time window** (both times left empty) is the band for **all other hours**:
it prices every hour the other bands of its months and weekdays do not cover,
so "HT Mon–Fri 07:00–21:00, NT the rest" needs only the HT window. Only one
band per season and weekday can do this. Hours that no band covers, and no
such band catches, are billed as one of the other bands of that season (or of
the tariff if no season matches). The detail
pane and the band form say which hours are affected and which band they are
billed as — for example *No band covers 00:00–07:00, 21:00–24:00; 07:00–21:00 · Sat–Sun.
Those hours are billed as High (HT) 07:00–21:00 at CHF 0.295/kWh* — and warn
when more than one band matches the same hour (the first match applies).
If the order is still unknown, check the fallback price after saving.
Managers can select **Add a band for these hours** under the uncovered-hours warning, then
enter a price: the form preselects the weekdays and months with a gap and leaves the
times blank, so the band prices all other hours. The button is not offered when
such a band would clash with another band without times; add or change a band
yourself then. While
you fill in a band, the form shows whether the version's bands together cover
every hour of the year. A version of a few weeks is only checked against the
days it can contain.

Warnings next to the name identify a gap between
versions, a failed price fetch, or **Hours without a band** — some hours of the
year have no band of their own and are billed at the fallback band (see below). Rows under **Ended tariffs** are grey but readable.
Click a row to open the tariff's detail pane beside the list, where **Edit**
and the other actions are; from **Upcoming** it opens on the upcoming version.
On a narrow screen (a phone, or a small window) the pane takes the whole area
and the list is hidden until you close it with **X** or the browser's **Back**
button.

The list waits for the selected community to load. If loading fails, use **Retry**.
If a refresh fails while editing, select **Retry** in the warning. Your draft
stays open. If a save succeeds but the list can’t refresh, select **Retry**
before editing an existing tariff.

## Comparing tariff dates for a billing period

On **Tariff components**, scroll below the list to **Validity by billing
period**. The chart follows the current Swiss billing period until you
choose one. Use the arrows to change periods or pick a recent one from
the menu. The list above stays unchanged.

Each tariff has its own bar, so you can spot a missing levy even when
another levy still applies. Stripes and a **Gap** label mark dates between
versions. Blank space before a tariff starts or after it ends is normal.
Scroll sideways if the bars need more room to show short versions.

Select an underlined name or date range to check that version's prices and
price bands. If a gap fills the period, **View previous version** opens the
last version before the gap.

## Creating a Tariff

**Managers** create tariffs in **Tariffs**.

Switching community asks first when a tariff form has unsaved changes or a save is still running. Switching community or losing write access closes the open tariff pane, its form and any import dialog or delete confirmation.

The forms for creating and changing tariffs open in the detail pane, in the
place you were just looking at the tariff, and the list stays beside them.
If you leave with unsaved input — **X**, **Cancel**, **Escape**, the browser's
**Back** button, picking another tariff or version, or reloading the page —
openZEV asks whether to discard it; choosing **Keep editing** leaves your input
and the selection as they were.

1. Click **New Tariff**
2. Enter details:
   - **Name** — Tariff identifier, printed on invoice lines (e.g., "Local solar")
   - **Category**, **Billing mode** and — for per-kWh tariffs — **Energy type**
     (see above)
   - **Notes** (optional)

3. Set **Validity Period**:
   - **Valid From** — Start date
   - **Valid To** — End date (leave blank for ongoing)

   > **Tip:** Leave **Valid To** blank. When the price changes, use
   > **Schedule price change** to create a new version of the same tariff. See
   > [Tariff Versions](#tariff-versions).

4. Configure the [fixed producer share](#fixed-producer-share), the fixed amount for a fee, the **initial percentage**
   for a percentage tariff (the tariff starts with one flat band at that
   percentage — you can split it into time-of-use bands afterwards, see
   [Percentage of Energy Tariff](#percentage-of-energy-tariff)), or — for a
   per-kWh tariff — a [dynamic price source](#dynamic-tariffs) if it has one

5. For a **By energy** tariff without a dynamic source, add its **Price bands** right in
   the form. Choose **Add price band**, enter the price and select the months.
   For any band type except **Flat**, you can also choose weekdays and times.
   Choose **Keep price band**. The form warns about hours without a band
   (see [Price bands](#tariff-periods))

   ![The create form with an HT and an NT band entered before saving](screenshots/07f-tariff-create-bands.png)

6. Click **Create Tariff**; the tariff and all its bands are created together,
   or — if the server rejects a band — not at all. The rejected band is marked
   in the list with the reason; fix it and save again. The new tariff opens in
   the pane

   A per-kWh tariff created without a band prices nothing until you add one
   later as a [price band](#tariff-periods); a percentage tariff starts with
   its one flat band and takes more later

## Importing Tariffs from Your Grid Operator

Swiss grid operators publish their tariffs in machine-readable form every year
(Art. 7b StromVV). Rather than transcribing next year's prices by hand, point
openZEV at that file and it will show you exactly what it would create.

### Running an import

1. Go to **Tariffs** and click **Import from grid operator**.
2. Paste the **Tariff document URL** — usually a `.json` file linked from your
   operator's tariff page. If you stored it under
   **Settings → Grid Connection → Tariff document URL**, it is filled in for
   you.
3. Click **Read document**. **Nothing is saved at this point.** You get a table
   of everything the document offers, with a **Status** for each row.
4. Tick what you want. **Select standard tariffs** ticks only what the operator
   itself flags as its standard product — a document can carry 35 rows when
   your community needs four, so nothing is pre-ticked wholesale.
   If the document covers more than one year — operators often publish next
   year's prices beside this year's — pick a year in the year filter to see
   only the tariffs valid in it. Changing the year resets the ticks to that
   year's standard tariffs.
5. Click **Import N tariffs**.

Leave **Remember this address for next year's tariffs** ticked and the URL is
stored on the ZEV, so next year's refresh is one click.

### Comparing your selection with ElCom

The preview compares your selection with the price of your grid operator’s
standard product for consumption profile H4 in your municipality, as
[published by ElCom](https://energy.ld.admin.ch/elcom/electricityprice).
It spreads monthly base fees over 4,500 kWh per year. Both prices exclude VAT and metering.

The surcharge check compares energy and grid costs without regional charges.
A gap close to that year's federal grid surcharge may mean it is missing
from the grid price. The preview never changes imported prices.

The comparison needs a matching operator, postcode and tariff year, with
unrestricted flat rates for the full year.

### One published tariff can become two

A published tariff often carries both a monthly **base price** (Grundpreis) and
a variable **per-kWh charge** (Arbeitspreis). Both cover grid use in this
example. Each openZEV tariff has one billing mode, so the import creates **two tariffs**.

```
Netznutzung Basis (Grundpreis)     CHF 7.00/month
Netznutzung Basis (Arbeitspreis)   CHF 0.284/kWh
```

During import, openZEV adds “Grundpreis” or “Arbeitspreis” to the tariff name.
These suffixes also appear on invoice lines.

### Choosing how a fee is billed

The document says a base price is CHF per month. It cannot say *who* pays it —
that depends on how your community relates to its operator. So each fee row has
a **Billed as** picker, and the choice is yours:

| Billed as | When it is right |
| --- | --- |
| **Shared monthly fee** *(default)* | The usual ZEV: the operator bills the community once for its connection, and the fee is split across participants |
| **Monthly fee** | Each participant owes the full amount, for example an individual administration fee |
| **Per metering point, monthly** | A charge levied per metering point — a metering fee is the typical case |

Getting this wrong bills the same connection several times over, so the picker
never guesses on your behalf beyond the default.

### What the statuses mean

| Status | Meaning | Imported? |
| --- | --- | --- |
| **New** | Nothing like it in this community yet | Yes |
| **New version** | You already have this tariff; the document carries a later price. See [Tariff Versions](#tariff-versions) | Yes |
| **Already imported** | A version already starts on that date, possibly from an earlier import | No |
| **Name conflict** | A tariff of that name exists but means something else (a different category or energy type), which cannot be reconciled automatically | No |
| **Not supported** | The entry cannot be represented — the row says why | No |

Only **New** and **New version** rows can be ticked.

### Importing next year's document

Re-importing is the normal yearly workflow, and it is safe to run twice:

- Rows you have already imported come back as **Already imported** and are left
  alone. Nothing is rewritten.
- A newer price arrives as **New version**. If the existing version would
  overlap, it ends the day before the new one starts.
- **If you renamed a tariff after importing it**, the new version still lands in
  it. openZEV records which published price each tariff came from, so it
  recognises your renamed tariff as the same one; the row says *Will be added
  to "your name"*, and it keeps the name you gave it.
- **The way you chose to bill a fee is remembered.** Next year's document
  proposes the default again, but the import matches what you already decided
  rather than refusing the row.

### Monthly connection demand

Select the **Leistungspreis** row yourself during import, or create a monthly
grid demand tariff under grid fees. The rate alone does not determine the
peak. For each completed Swiss month, open the tariff and choose **Review
monthly demand**. Check the operator’s terms and net bill. A price of
CHF 7/kW with an 18 kW peak and a 30 kW minimum gives CHF 210.

Use the operator’s actual peak or a complete import CSV from the physical or
virtual connection. Use interval starts with offsets, including both autumn
hours. Keep the original export. For example, the first row after the header
could be `C1,2026-01-01T00:00+01:00,1.25,measured`. Use `substitute` only for
operator-approved replacements. Never substitute the sum of internal meters.

A monthly rate may hide an annual peak, restricted hours or a free allowance.
Leave these products unselected. Managers confirm the split by grid kWh
only when no other rate includes this cost. If rounded peak values do not
match the bill, obtain the precise values from the operator.

After a correction, review the whole month, including people who moved out.
Cancel conflicting unpaid invoices or fully reverse settled ones first.
Preview again, confirm and regenerate the affected drafts. Reconfirm each
month after a transfer using the same connection ID. A change to the bill
reference alone leaves issued invoices intact. Regenerate any drafts that
still show the previous terms.

### What is not imported

These are reported in the preview rather than skipped silently — a row that
cannot be imported always says why:

- Demand prices marked as yearly, capacity-based, seasonal or time-restricted in the file.
- **Reactive-power charges** (CHF/kVarh).
- **Storage grid-usage refunds.**
- A **dynamic tariff with no fetchable URL**, or a component with no billable
  energy value in CHF/kWh. V2 metering components are supported when they
  publish an energy price.
- Prices in a unit that cannot be billed — an energy price not in CHF/kWh, or a
  base price not in CHF/month — and negative prices.

Where a published price is more precise than openZEV stores, it is rounded and
the row tells you so.

### Dynamic tariffs

Some operators no longer publish a fixed price at all — they publish a URL
that serves a new price every quarter-hour. Importing one of these creates a
tariff linked to that price source instead of to fixed bands; openZEV fetches
it on a schedule and bills each reading at whatever the series says for that
moment, negative prices included.

![A dynamic tariff's detail pane with its source facts](screenshots/07d-tariff-dynamic-source.png)

- The import preview marks a dynamic row with a **Dynamic** badge and shows
  the URL it will fetch from, instead of a list of prices — there is nothing
  to list yet.
- The document never names which *product* the source should use (an
  operator like Groupe E publishes several, at materially different prices).
  Enter the correct product name in the preview before importing. Leaving the
  visible product field blank explicitly confirms the endpoint default. V2
  product names returned by discovery are retained with the source.
- On the Tariffs page, a dynamic tariff reads **Dynamic, average** and
  the dates the average covers (the most recent 30 days) under **Applies**,
  beside its average price. These dates are not the tariff's validity, which
  the **Valid** column shows. If the source's last scheduled fetch
  failed, **Price fetch failed** appears next to the name, with
  the failure shown as a tooltip.
- You can also link a plain energy tariff to an existing dynamic source by
  hand, from the tariff's edit form — useful once a source has already been
  created by an earlier import.

Managers can choose an existing shared source or create a new source from
the energy-tariff form. Viewers can inspect linked sources and price history.
Click a dynamic tariff to see its source name, fetch status and last
successful fetch, followed by the endpoint, protocol, product,
stored coverage and usage. Usage counts cover the whole platform.

Below the source, the pane charts the fetched prices of the last 30 days of the
tariff's validity. The chart shows up to six dates in Swiss time, depending on
the available width. If the source has **no price for time that has already
passed**, the source summary names the dates (for example *No prices for
03.10.2026 – 05.10.2026*). The chart shades those stretches red and breaks the
line there.
Invoice generation stops for a period that needs a missing price, so fetch the
prices again or wait for them to fill in. Dates in the future are not reported,
as prices may not be published yet. Change the date range above the chart to look
further back. If the period contains prices, **Fetched interval prices** opens
the statistics and the interval table, twelve rows at a time. Use the arrows
below the table or enter a page number and press **Go** to jump to a later interval.
The chart tooltip displays interval prices at five decimals, for example
`CHF 0.08450/kWh`.
Administrators can follow **Manage source in platform admin** to its operational
row; managers create and reuse sources in the tariff form.

### Reading a dynamic tariff's price

An operator's fetched price can change every quarter-hour, so the Tariffs page
shows a **representative average** instead of a rate: `Avg CHF 0.123/kWh`,
with a tooltip explaining the reference window. It is weighted by interval
duration over the trailing 30 days within the tariff's validity — not a fixed
rate, and the contract and tariff overview say so in a footnote.

For the quarterly series, BFE publishes the reference market price by noon on
the tenth working day after the quarter ends. The 30-day average ends on the
last day with complete prices. The dates beside the average show the period covered.

For [feed-in with a statutory premium](#feed-in-with-a-statutory-premium),
read the quarter and dates beside the average. The average covers one
quarter within the tariff's validity and includes that quarter's premium.
Price history shows the market prices before the premium. The invoice
uses the amount actually exported in each interval, so the realised rate
can differ from the time-weighted average on the Tariffs page.

For a percentage tariff, the base uses grid tariffs and prices at today, clamped
to the displayed version's validity. A historical percentage version therefore
uses its historical base, not the latest average of an ongoing grid tariff.

- **Partial** means the window has gaps; the average covers only what was
  fetched.
- **Price unavailable** (or **base price unavailable** on a percentage
  tariff) means nothing was fetched for the window. No substitute number is
  shown, and a percentage tariff built on it has no base either — printing a
  partial sum would understate the rate.

Invoices require a price for the entire meter reading interval. For example,
an hourly reading can use an hourly price or four uninterrupted quarter-hour
prices that all give the same billed rate. [Feed-in with a statutory premium](#feed-in-with-a-statutory-premium)
always requires 15-minute readings. If the rate changes during the
reading, import readings that align with the price changes. If part of the
interval has no price, refresh the source or wait for the provider to publish
the missing prices. If finer readings are unavailable, use an applicable
tariff compatible with your readings.

Tariff readiness checks price coverage. For a statutory premium it also
checks the settlement confirmation and the reading intervals. Invoice
generation checks the price for each reading.
openZEV checks the unrounded energy shares before it queues a batch.
Even when total production matches consumption, a participant can have
a small grid share that needs a price but rounds to zero on the invoice.
A missing feed-in price blocks billing for exports. Fixed-share pricing also
requires the feed-in base whenever local energy is shared, even without exports.

### Feed-in at the BFE reference market price

Use this model if your operator pays **the greater of** a guaranteed minimum
and the federal reference market price for the period. Check the product and
effective date in your agreement. For a 15-minute market price with a
quarterly premium, see [Feed-in with a statutory premium](#feed-in-with-a-statutory-premium).

Set this up in two parts:

1. **Add the reference price as a source.** In the dynamic source dialog,
   choose the kind **BFE reference market price** instead of an operator
   endpoint. Pick the series your installation reports on — **quarterly** or
   **monthly** — and the **technology** (photovoltaics for a normal rooftop
   ZEV). There is no URL to enter and nothing to discover: openZEV downloads
   the federal publication and stores its whole history, back to Q3 2023, the
   moment you save.
2. **Link a feed-in tariff to it and enter the minimum.** On a feed-in tariff
   with that source selected, the form shows **Minimum price (CHF/kWh)**.
   Leave it empty if your operator pays the reference price flat.

Every exported kWh is then credited at whichever is higher for that moment.
The Tariffs page shows the reference average with `min. CHF 0.080/kWh` beside
it (up to five decimals, as entered; the price-history note shows the minimum
the same way), and the tariff overview PDF prints the rate together with the
guaranteed minimum.

- **For the quarterly series, wait until BFE publishes the quarter’s price before
  billing it.** Until then the period counts as
  unpriced: readiness names the days and invoice generation refuses, rather
  than falling back to the minimum and under-crediting a producer whose
  reference price later turns out to be higher.
- The minimum is part of a tariff *version*. Renegotiating it means creating
  a new version from the date it changes, exactly like any other price.
- The figures are federal open data (`Opendata BY`). Reusing them outside
  openZEV — a newsletter, your own report — requires naming the source, the
  Swiss Federal Office of Energy (BFE).

### Feed-in with a statutory premium

> **Preview.** Billing with BFE quarter-hour prices remains disabled pending
> the official import and settlement checks. Restored prices cannot unlock
> billing or draft approval. Reference averages and forecasts cannot replace
> the quarter-hour prices.

Use the agreed tariff if the grid operator and producer have set a rate.
Otherwise, from 1 January 2027 the Swiss day-ahead market price for the export
interval applies. Installations without a smart meter on 1 January 2027 keep the
[quarterly reference price with a minimum](#feed-in-at-the-bfe-reference-market-price)
until the meter is installed, at the latest through 31 December 2027.

**First check who receives the payment.** Use this tariff only if the grid
operator has agreed to pay the ZEV, the same technology and minimum apply
to every installation covered, and the producers agree to how openZEV
divides the credit. If the operator pays a producer directly, crediting
that export here would pay the producer twice.

With **Market price plus statutory premium**, each 15-minute interval earns
its own market price plus the same premium per kWh throughout the quarter.
The premium is the statutory minimum minus the quarterly reference price,
with a lower limit of zero. It is calculated after quarter-end and does not
guarantee the minimum in each interval. Keep agreed supplements separate from
the statutory minimum.

![Example solar feed-in tariff with a BFE market price, quarterly solar reference and statutory minimum](screenshots/07h-tariff-feed-in-premium.png)

1. In **New Tariff**, choose **By energy (kWh)** and set **Energy type** to
   **Feed-in**. Choose **Market price plus statutory premium** above the source
   picker.
2. Select the BFE **Market price source** for the 15-minute prices.
3. Under **BFE reference market price (quarterly)**, choose **Solar (PV)** or
   **Hydropower** for your plant. If the technology is missing, choose
   **Add quarterly reference**, enter a display label, select the
   technology and save.
4. Enter the verified **Statutory minimum (CHF/kWh)** directly or use the
   optional calculator below. Switching to premium pricing clears any
   contractual floor. Check the suggested amount against the grid operator's
   terms and adjust it if needed.
5. Set the dates and confirm the agreement before each save, including
   edits, copies and new versions. Changing the minimum or a source clears
   the checkbox.

**Calculating the minimum.** Check each recognised installation separately
before applying a common rate. openZEV saves only the minimum, to five
decimal places.

| Installation | What to enter | Suggested minimum in CHF/kWh |
|---|---|---|
| Solar below 30 kWp | Front-side DC peak capacity in kWp | 0.06000 |
| Solar from 30 to below 150 kWp | The same DC capacity and whether the installation uses any of its production | With self-consumption, 1.80 divided by kWp. For full export, 0.06200 |
| Hydropower below 150 kW | Average gross mechanical power in kW | 0.12000 |

For example, a 70 kWp solar installation with self-consumption gives
CHF 0.02571/kWh. At 150 kW or more the calculator rejects premium pricing.
For the market price alone, choose **Fetched price, optional minimum**,
select the market price source and leave the minimum blank. Switching to
this model clears the quarterly reference. A minimum left in the field acts
as a price floor.

A premium tariff pays the **Base remuneration**. End the previous base
tariff the day before the new one starts.

#### Add a fixed supplement for exported electricity

Create one add-on per supplement, such as guarantees of origin (HKN).
Before using a flat rate, check that it applies even when prices are negative.

1. Choose **New Tariff**, give it a distinct name such as **HKN**, and select
   **By energy (kWh)** and **Feed-in**.
2. Leave **Fetched price, optional minimum** selected and choose **Use fixed
   bands instead**. Set **Remuneration type** to **Add-on**.
3. Set the dates the supplement applies. Choose **Add price band** and **Flat**.
   For 2 Rp/kWh, enter **0.02** in CHF/kWh. Choose **Keep price band** and save.

With a minimum of 6 Rp/kWh and a quarterly reference of 4 Rp/kWh, the premium
is 2 Rp/kWh. At a market price of 3 Rp/kWh, the producer receives
**3 + 2 + 2 = 7 Rp/kWh** (market price + premium + HKN add-on).
The add-on stays at 2 Rp/kWh as the market price changes.

**Percentage of energy tariffs** applies to grid energy prices. It cannot
express a percentage of the feed-in payment.

#### Changing and billing a premium tariff

Use **Schedule price change** to switch from fixed rates or an operator
price on the agreed date. Select the market price and quarterly reference
for the new version. Earlier prices stay unchanged. **Duplicate** leaves
the original active, so end the original base tariff before the copy starts.
Switching back to **Fetched price, optional minimum** restores the original
bands or source. Check the floor, especially if the same market source
remains selected.

You can save a confirmed version even if the previous one is unconfirmed.
Confirm the previous version separately before billing its period.

A correction can keep a disabled market source. For a new version or
duplicate, select an active source or ask your platform administrator for
help. A disabled quarterly reference keeps its stored prices and stops
refreshing automatically.

For billing, import the original 15-minute consumption and production
readings for the entire ZEV, including meters without an assignment that
contribute to the community totals. Both prices must be available before
billing. See [invoice readiness](09-invoice-management.md#billing-work-by-period-overview)
for missing prices or readings.

### Operating a price source (administrators)

Sources live under **Platform → Overview → Dynamic prices** and are shared across
communities: two ZEVs on the same operator product fetch once, together.

- **Status** is `Healthy`, `Failed` (with the user-safe error), `Not
  fetched`, or `Disabled`. A source with an unresolved older window shows
  `Retry from <date>` — the earliest range a refresh still needs to fill.
- **Disable** a dead endpoint with the **Enable scheduled fetches** toggle
  instead of deleting it: stored prices stay as billing evidence, the
  schedule skips it, and the tariff keeps billing from history.
- Refreshes run **every 4 hours** over yesterday → two days ahead (operators
  republish during the day; day-ahead prices arrive in the afternoon). A new
  enabled source additionally fetches up to 400 days of history once, right
  after import. Disabled sources do not start automatic fetches; an explicit
  administrator fetch is still available. Re-enabling an old source fetches
  at most 14 days on a scheduled run; use backfill for older missing history.
- **404 is a failure by default.** If the operator documents that this URL
  uses 404 for an empty publication, an administrator can enable
  **empty_on_not_found** on the source in Django admin. This opt-in treats
  every 404 as empty, including a removed product; verify the URL when gaps
  persist. Rechecking capabilities preserves this setting. **410** always fails.

Fetch failure explanations use your selected interface language in tariff details,
status tooltips and source administration. Older saved failures may show a general
message until the next fetch records a specific cause; the original message
stays available under **Technical details**.

### Recovering a refused price series

- **BilledPriceChanged:** an operator changed a price or interval already
  retained for an invoice. The original remains stored. Check the operator's
  publication and affected invoices before correcting or cancelling invoices;
  retries cannot reconcile conflicting billing evidence.
  A failed **BFE reference price** refresh can still store other quarters.
  Check coverage and review the disputed price with the affected invoices.
  openZEV protects the original prices while an invoice retains them.
- **PriceIntervalConflict:** a replacement is overlapping or incomplete.
  Backfill the complete unbilled range. A complete replacement can change
  interval resolution atomically while preserving billed historical intervals.
  A partial replacement that changes a price is refused without clipping either
  boundary. A same-priced response clipped at a fetch boundary safely extends
  only the uncovered portion and keeps the existing stored boundary. If the
  endpoint no longer serves the complete interval, keep the old series and
  create a replacement source/version for future pricing.
- **PriceSeriesConflict:** the run reports one or more such refusals. Independent
  valid intervals may have been stored, but the source remains failed. Examine
  the price history and first reported conflict, then retry manually once the
  cause is resolved. Deterministic schema/product errors also need configuration
  or upstream correction; Celery does not retry them as outages.
- **Clear fetched prices** is available only when no non-cancelled invoice
  retains the source. Drafts count too. Editing or deleting a tariff cannot
  release its invoice's stored provenance. Clearing waits for any invoice
  generation transaction using the source before rechecking protection.

Republishing the same prices at another interval resolution is harmless: the
original stored rows remain as evidence. Cancelled invoices release price
protection but still retain the source itself; disable an obsolete source
instead of deleting invoice provenance. Evidence covers applicable tariff
windows conservatively, including tariffs that produced no invoice line.
Sources shared by several ZEVs serialize invoice generation and maintenance;
a long invoice transaction can delay a fetch or clear operation.

### If migration 0014 refuses existing intervals

1. Keep the previous release running with invoice generation and price-fetch
   jobs paused. Take a database backup before correcting any stored prices.
2. Use the row/source IDs in the error to inspect the affected source. For
   example, in `python manage.py shell`, read
   `DynamicPricePoint.objects.filter(source_id=source_id).order_by("valid_from").values("pk", "valid_from", "valid_to", "price_chf_per_kwh")`
   after importing the model from `tariffs.dynamic.models` and setting
   `source_id` to the reported UUID. For invalid-range errors that only name
   row IDs, first inspect those rows to find their source.
3. Compare the overlapping or inverted intervals with the original operator
   publication and retained invoices. Do not bulk-delete or clip billed
   history to make the migration pass. If the correct historical inputs
   cannot be established, retain the backup and resolve the invoice evidence
   with the operator before proceeding. There is no safe generic repair.
4. For verified unbilled data, have the administrator apply the reviewed
   correction while writers remain paused. Record the original rows and the
   correction. Retry `python manage.py migrate` (in production Compose,
   `docker compose up -d migrate`). The preflight checks again
   before adding constraints. Resume jobs only after migration succeeds.

Migration 0015 can similarly refuse an exact-URL source that incorrectly claims
range-query support. Its error names the source UUID and URL. Verify that the
endpoint must be fetched verbatim, set `supports_range=False` for that source,
and retry the migration; do not change the source URL or tariff identity.

Version 2 sources need an explicit operator product name, even when the
endpoint has no published prices yet. An old blank v2 source must be disabled
and replaced with a named source. Missing product metadata in a v2 response is
a provider/schema error, distinct from the provider returning a different product.

Transfers preserve invoice totals and source provenance, but do not include
the original price points. Keep a database backup when retaining the fetched
billing inputs is required; an operator may no longer publish that history.

> **Tip:** Import prices exactly as published — they are net of VAT. If your
> community pays VAT it cannot reclaim, set the VAT treatment in
> [ZEV settings](02-zev-setup.md#vat-configuration) to avoid having to adjust
> each newly imported version by hand.

### Outbound URL checks

Tariff downloads require public addresses. For each URL, including redirects,
openZEV checks every address and connects directly to one of them. This applies
to imports and scheduled price updates.

If a download fails after an upgrade, check [outbound proxy settings](01-getting-started.md#outbound-proxies)
for every redirect target on both the app and the worker.

## Energy Tariff Types

### Local Energy Tariff

Charges for energy consumed from the ZEV's own production.

**Pricing options:**
- **Flat rate** — Single price per kWh (e.g., CHF 0.12/kWh)
- **Time-of-use (HT/NT)** — Different rates by time-of-day
  - HT (high tariff) — Peak hours (e.g., 06:00–22:00)
  - NT (night tariff) — Off-peak (e.g., 22:00–06:00)

Example:
```
Local Energy Tariff "Summer Local"
├─ HT (06:00–22:00): CHF 0.10/kWh
├─ NT (22:00–06:00): CHF 0.05/kWh
```

### Fixed producer share

A fixed share splits the difference between the grid price and the feed-in price
in every interval with shared energy. With grid at 27.6 Rp/kWh and feed-in at
8 Rp/kWh, a **50%** share gives 8 + 9.8 = **17.8 Rp/kWh**. Zero percent is the
feed-in price, 100% the grid price.

1. Keep one feed-in tariff as the base. Mark separate payments such as HKN as
   **Add-on** and end any other overlapping feed-in base.
2. End the previous local energy tariff the day before the switch. Then create a
   **New Tariff** under **Energy**, choose **Fixed producer share** and enter the
   producer’s share, with up to two decimal places.
3. Turn on **Include feed-in add-ons in the reference price** if the producer
   gives up those payments by selling locally. A 2 Rp/kWh HKN payment then raises
   the local price in the example to **18.8 Rp/kWh**. Every active add-on counts and
   needs a price. Payments for exported energy do not change.
4. Leave **Floor the local price at zero** off to allow negative prices.
5. To limit the local price, enter a **Price cap** as a percentage of the grid price.
   **100%** keeps this tariff at or below the grid price. Separate local fees come on top.
   Leave the field empty for no cap.

To change these settings later, use **Schedule price change**.

The grid price includes direct per-kWh grid fees and levies, and input VAT if your
ZEV bills with VAT included.

The cap applies in every interval, to what buyers pay and producers receive. With
feed-in at 30 Rp/kWh, grid at 20 Rp/kWh and a 50% share, the local price is
25 Rp/kWh without a cap, **20 Rp/kWh** with 100% and **16 Rp/kWh** with 80%. The
floor can also put the price above the grid price if there is no cap. With both, the
cap takes precedence, so a negative grid price makes the local price negative too.

The participation contract states your cap, or that there is none. Check separately
which limits apply to your community.

The tariff list shows the average for the day named, and only if the whole day has
prices. Invoices use the kWh of each interval. Check **Overview** for missing
prices: both inputs are required even if nothing is exported, and quarterly BFE
prices can delay a monthly bill until after quarter-end.

### Grid Energy Tariff

Charges for energy consumed from the external grid (not covered by local production).

Usually higher than local tariff to reflect grid cost.

Example:
```
Grid Tariff "Grid 2026"
├─ HT: CHF 0.28/kWh (includes distribution)
├─ NT: CHF 0.18/kWh
```

### Feed-In Tariff

The feed-in tariff credits surplus exported to the public grid. Local sales to
other participants use the local energy tariff.

Often lower than local tariff (encourages consumption of own production).

Example:
```
Feed-in Tariff "Solar Credit"
├─ Flat: CHF 0.08/kWh
```

### Percentage of Energy Tariff

A percentage tariff derives its price from other active tariffs rather than specifying a fixed CHF/kWh rate.

Set a **percentage** (0–100%). For each interval openZEV adds up all applicable
grid tariffs billed per kWh, including grid fees, levies and metering charges
per kWh. Fixed fees and other percentage tariffs are excluded. The percentage
of this sum gives the effective price per kWh.

When the community includes input VAT in prices, a local tariff in the **Energy**
category uses the grid price including VAT. At 8.1% VAT, 65% of a CHF 0.2000/kWh
net grid price bills CHF 0.1405/kWh instead of CHF 0.1300/kWh. The invoice
shows the gross base (for example, "65% von CHF 0.2162/kWh") without adding VAT
again. If the percentage tariff itself bears input VAT, openZEV applies the
percentage to the net base and adds VAT once.

With **Feed-in**, 50% of a CHF 0.20/kWh grid price gives a CHF 1.00 credit
for 10 exported kWh. The grid price and percentage band at each reading apply
to personal exports and your share of community exports. Negative rates
produce charges. In the **Energy** category, VAT-inclusive communities use
the grid price including VAT.

Check all grid components. A remaining grid fee can still supply the base
when the energy price expires. Generation stops if a reading billed at a
non-zero percentage has no priced grid component. A grid price of zero is
valid. A 0% band needs no base. After fixing a gap, regenerate affected
drafts before approval. Approval uses the amounts already on the draft.

A percentage feed-in tariff cannot be an add-on or overlap a statutory
premium tariff. Adjust the validity dates if they overlap.

**Configuration:**
- **Billing Mode** — Select `Percentage of energy tariffs`
- **Energy Type** — `Local Energy`, `Grid Energy`, or `Feed-in` (determines which energy stream the tariff applies to)
- **Initial percentage** — The percentage value to start with (e.g., 50%), only asked when creating the tariff

Saving creates the tariff with one flat percentage band. Like a per-kWh
tariff, a percentage tariff can be split into several **time-of-use bands** —
edit the original band to cover the first time range, then use **Add price band**
for the remaining ranges. Check that no flat band still covers the whole day.
Enter a **percentage** instead of a CHF/kWh price. A local-energy
surcharge that is cheaper at midday and dearer in the morning and evening, for
example, can be modelled as three bands (00:00–10:00 at 90%, 10:00–16:00 at
60%, 16:00–00:00 at 90%) instead of a single flat percentage — see
[Price bands](#tariff-periods) for how bands, weekdays and months combine;
everything there applies to a percentage tariff's bands exactly as it does to
a per-kWh tariff's.

Example:
```
Percentage Tariff "Local Energy 50%"
├─ Energy type: Local Energy
├─ Band: Flat, 50%
├─ Effective price: 50% of grid energy rate
│   (if Grid HT = CHF 0.28/kWh → Local = CHF 0.14/kWh)
│   (if Grid NT = CHF 0.18/kWh → Local = CHF 0.09/kWh)
```

Example with time-of-use bands:
```
Percentage Tariff "Local Solar Surcharge"
├─ Energy type: Local Energy
├─ Band "Morning": 00:00–10:00, 90%
├─ Band "Midday":  10:00–16:00, 60%
├─ Band "Evening": 16:00–00:00, 90%
```

> **Cover the whole day.** The bands should together cover all 24 hours. Give
> every band a time window, or leave both times empty on one band to make it
> the band for **all other hours** ("the rest of the day"). Without such a
> band, an hour no band covers is billed as one of the other bands instead,
> which is usually not what you meant. The warning in the detail pane names
> that band.

This is useful when you want to set local energy prices as a fraction of the grid energy rate, so that price changes to the grid tariff are automatically reflected.

### Fixed Fee Tariff

Fixed fees are independent of energy use. For **Monthly fee** and **Yearly fee**,
openZEV charges a full month if the participant was a member on at least one
day covered by both the invoice period and the tariff version. If no days
overlap, the fee does not appear.

At CHF 12 per month for January to March, a member who leaves on 15 January
pays CHF 12. If the tariff starts on 16 January, they pay nothing.

**Charge types:**

- **Monthly fee** — CHF X per month per member
- **Yearly fee** — CHF X per year per member, billed monthly at CHF X/12
- **Per-metering-point fee** — CHF Y per assigned metering point per month. A
  [community metering point](04-metering-points.md#shared-common-area-metering-points)
  is charged once and split across the community by allocation weight, instead
  of being charged to its holder.
- **Per-metering-point yearly fee** — CHF Y per assigned metering point per year, billed in
  monthly instalments (CHF Y/12). Split the same way as the monthly variant.
- **Shared monthly fee** — CHF X per month for the *whole community*, divided between the participants
- **Shared yearly fee** — CHF X per year for the whole community, divided and paid monthly

Example:
```
Fixed Fees 2026
├─ Community admin fee: CHF 50/month     (each participant pays 50)
├─ Meter maintenance:   CHF 5 per meter/month
├─ Caretaker contract:  CHF 90/month shared  (3 participants → 30 each)
```

### Shared Fees

Use a shared fee for a cost the community carries **jointly** — a caretaker
contract, an insurance premium, the ZEV's own administration — rather than one
attributable to a participant's consumption or meters.

> **Enter the total for the whole community for shared fees.** Monthly and
> yearly fees are per participant, and metering-point fees are per assigned
> point. A shared monthly fee of CHF 20 bills CHF 20 in total. To bill each
> participant CHF 20 per month, choose **Monthly fee**.

#### How a shared fee is split

- The amount is divided between the participants **active in each billed month**.
- The division is recalculated every month, so somebody joining in February does
  not change what January cost.
- Each participant is charged only for the months they were actually a member.

**Split key.** When you pick one of the two shared billing modes, a **Split
key** selector appears with two options:

![Split key selector on a shared fee tariff](screenshots/07c-tariff-split-key.png)

| Split key | Divides the amount by |
| --- | --- |
| **Equally between participants** (default) | Headcount — everybody pays the same share |
| **By allocation weight** | Each participant's [allocation weight](03-participant-management.md#allocation-weight) |

`Equally` is the original behaviour and stays the default, so existing shared
fees are untouched. Choose *By allocation weight* when the community has agreed
that a joint cost should follow the same key as common-area energy — for
example, billing the caretaker contract by floor area rather than per head.

With every participant left at the default weight of `1`, both keys produce
exactly the same amounts.

> **Switching the key can change what people pay.** The selector only appears for
> the two shared modes, and the change is recorded in the audit log along with
> the rest of the tariff edit. Regenerate draft invoices to apply it.

The split key applies **only** to the two shared fee modes. Per-metering-point
fees on a [community metering point](04-metering-points.md#shared-common-area-metering-points)
always divide by allocation weight — there is nothing to configure, because the
cost belongs to a shared *meter* rather than to the community as a whole.

For a worked example of how a shared fee splits as members join and leave, and
how rounding works, see
[How Energy Allocation and Billing Work](08-billing-allocation-explained.md#shared-fees-and-changing-membership).

**A note on the issuer:** the issuer is counted like anyone else, provided
they have a participant record in the ZEV. An issuer that is not a participant
(a property management company, say) is not counted and not charged.

**Credits:** enter a negative amount to distribute a community-wide *rebate*
across the participants. It appears on invoices as a credit line.

## Price bands { #tariff-periods }

**Price bands** hold a per-kWh tariff's prices. There are no default
bands: a new per-kWh tariff has none until you add one. A [percentage
tariff](#percentage-of-energy-tariff) uses the same bands and the same
**Add price band** form, entering a **percentage** instead of a **CHF/kWh**
price. Each band has a type:

| Band type | Use for |
| --- | --- |
| **Flat** | One price around the clock on every day of the selected months |
| **High (HT)** / **Low (NT)** | The usual two-rate tariff, e.g. HT 06:00–22:00 and NT for the rest |
| **Time band** | Any further price — a weekend rate, a winter price — named with its own **Band name** |

To add one:

1. Click the tariff to open its detail pane
2. Click **Add price band** under the version's bands
3. Enter:
   - **Band type** (see above) and, for a time band, a **Band name**
   - **Months** (all selected means all year)
   - For all types except **Flat**, **Weekdays** and optionally **Time from** / **Time to**
     in HH:MM (24-hour format), in Swiss time (CET/CEST). 06:00 means 06:00
     on the clock in Switzerland in winter and summer alike, whatever format
     the readings were imported in
   - **CHF/kWh** (per-kWh tariff), or **Percentage** (percentage tariff)
4. Click **Save price band**

Older flat bands may have saved times or weekdays. These never limited billing.

> **Crossing midnight:** If the end time is not after the start time, the
> band wraps past midnight: 22:00–06:00 covers the night, and an end time of
> 00:00 means the end of the day (16:00–00:00 is the evening). The weekdays
> you select refer to the day of each hour itself, so a Monday–Friday
> 22:00–06:00 band covers Friday night up to midnight and the early hours of
> Monday to Friday, but not Saturday morning.

## Multi-Tariff Configuration

Most ZEVs use multiple tariffs simultaneously:

| Tariff | Purpose | Typical Price |
| --- | --- | --- |
| Local Energy (HT) | Community supply, daytime | CHF 0.10/kWh |
| Local Energy (NT) | Community supply, night | CHF 0.05/kWh |
| Grid Energy (HT) | External grid, daytime | CHF 0.28/kWh |
| Grid Energy (NT) | External grid, night | CHF 0.18/kWh |
| Feed-in | Participant solar credits | CHF 0.08/kWh |
| Fixed Fee | Monthly admin cost, per participant | CHF 50/month |
| Shared Fee | Joint community cost, divided between participants | CHF 90/month total |

During billing, openZEV automatically selects the right tariff for each timestamp and energy type.

## Tariff Versions

Prices change — usually every year. Rather than creating a new tariff each time,
add a **version** to the existing one.

All versions of a tariff share its **name**. That is what makes them versions:
the name identifies the tariff, and the validity windows say which version
applied when.

```
Local Energy                                    ← one tariff, three versions
├─ 2025-01-01 → 2025-12-31   0.10 CHF/kWh
├─ 2026-01-01 → 2026-12-31   0.11 CHF/kWh
└─ 2027-01-01 → (open)       0.12 CHF/kWh       ← active
```

### Adding a New Version

1. Click the tariff to open its detail pane, then click **Schedule price change**
2. Enter the date the new prices take effect (defaults to today)
3. Adjust the prices pre-filled from the selected version. If you switch to
   [feed-in with a statutory premium](#feed-in-with-a-statutory-premium),
   choose the BFE sources and enter the applicable minimum.
4. Click **Schedule price change**

If the previous version would overlap, openZEV ends it the day before the
change. If it ended earlier, the form shows the dates that would remain
uncovered.

**Check gaps before billing.** Charges or credits for this tariff may be
missing from the invoice. Other tariffs may still apply. A fixed fee can
still cover a whole month if the version applies for part of it.

Find the dates under [Validity by billing period](#comparing-tariff-dates-for-a-billing-period).
If the old rate should have continued, choose **Edit previous version**
beside the gap in the detail pane and adjust **Valid to**. If the price
changed, schedule the new rate from the first missing day.

You can also insert a version *between* two existing ones; openZEV bounds it on
both sides.

### Comparing Versions

The Tariffs page shows **one entry per tariff**, using the version selected by
the current list view rather than listing every version separately. Click it
to open the detail pane beside the list with
everything else.

Each current or scheduled version has its own card. Open the tariff name
to select the listed version, the scheduled change to select that version,
or a row in **History** to select an older one.

**Schedule price change** and **Duplicate** start from the selected version.
A thicker left border marks it when there are several versions. Expanding
another card or folding **History** keeps the selection. **Rename** applies
to all versions.

![A tariff's current version and the scheduled change](screenshots/07e-tariff-scheduled-change.png)

- The card opens with its status — **Current** or **Upcoming** — and its
  validity window, so you can't mistake a future version for the current rate,
  and has its own pencil button (**Edit**). Hover or focus it to see the action
  and validity window. Below come the dynamic source if there is
  one, or the price bands with a pencil on each and **Add price band** under them.
  The notes appear on a card only when they differ from the ones the list row
  already shows.
- A **scheduled** version starts as a single line — its prices, what they change
  against the version before (for example *−1.7 % / −2.2 %*) and a red
  **Hours without a band** badge if it has uncovered hours. Click it to open the
  card and edit its bands. It is open from the start when you came to it from
  the list's *From 01.01.2027: …* line.
- Next to each band price, a scheduled card shows how that price moves against
  the version it replaces (*−0.005 (−1.7 %)*); a fixed fee shows its amount.

**History** is folded away under the cards.
Open it for the price chart and the list of past versions with their window and
price; click one to show its card underneath. A tariff
without ended versions has no history. Switching versions in the pane does not
change the version shown in the list.

![Tariff version history and price chart](screenshots/07b-tariff-versions.png)

Use the pencil to edit or the trash icon to delete. For bands with the same
name, hover or Tab to the icon to check the schedule and version dates.
**F2** hides the label without moving focus. Before deleting a saved band
or version, check the target in the confirmation. Existing invoices keep
their original amounts.
You can edit any version, including the end date of a superseded version.

The pane stays open across a reload or a shared link. With focus in the pane,
press **Escape** or choose **X** to close it. If you opened it from the list
or the comparison, you can also use **Back**. Focus returns to the control that
opened the pane, even after you switch versions. If changing the billing
period removed that control, focus returns to **Validity by billing period**.
In forced colours an outline marks the selected tariff beside the pane.

While editing, **Escape** closes an open calendar first, then cancels the edit.
If you made changes, you can keep editing or discard them.

### Price History

**History** appears once a version has expired. If there are multiple versions,
open **History** in the detail pane to see the chart.

- For fixed price bands, the line is **stepped**. Each price holds for its
  version’s entire validity window.
- HT and NT are **separate lines**, so you can see the spread widen or narrow.
- The chart tooltip shows saved band prices with three to five decimals, just
  like the detail pane (for example, `CHF 0.295/kWh`).
- **Red shading and a break in the line** mark a gap between versions of
  this tariff. The same gap appears in the list and the date comparison.
  For percentage tariffs, the chart also shades stretches where all
  calculated band prices are zero.
- For a **percentage tariff** the chart shows one line per band, each the
  *effective* price it worked out to, derived from the grid tariffs in force
  at each point — so it moves when those move, even in months this tariff
  itself did not change. A note under the title says so. A tariff with a
  single flat band still shows one line, exactly as before bands existed.

### Price Progression

The price history above follows **one** tariff. For the combined price per kWh
over time, select **Price progression**. This read-only tab sums the applicable
per-kWh tariffs using the same pricing rules as invoices.

![The price progression page](screenshots/07g-tariff-progression.png)

- **One energy type at a time.** Choose grid, local or feed-in. Energy, grid
  fees, levies and metering tariffs of that type are summed; types are never
  mixed, and a feed-in credit is its own view.
- **One line per band.** The total depends on when the energy is used, so each
  distinct time of use (for example *Mon–Fri 07:00–20:00* and *all other
  hours*) is its own stepped line. When a tariff changes its hours, the old
  line ends and a new one starts.
- **Net and gross.** The community's VAT setting decides what you can switch
  between. *VAT-registered:* **Excl. VAT** and **Incl. VAT**. Both views show
  the same **Feed-in** price because openZEV excludes feed-in from the
  participant's VAT base. Switching views still changes taxable fixed fees.
  The local price shows what a consumer pays. *Not registered,
  upstream VAT folded into prices:* the **published price** and the **billed
  price**, where only the tariffs that carry VAT (grid energy, grid fees,
  levies, metering) are grossed. *Not registered:* one value, because prices are
  billed as entered. The VAT rate in force on each day is used, so a rate change
  can cause a step in prices that include VAT even when no tariff changed.
- **The price on a day.** Under the chart, the table breaks one line down on a
  chosen day into **subtotals per category** and the tariffs behind them. Click
  the chart, or pick the line, to change what it shows. A percentage tariff
  states its share and the grid price it was taken of.
- **What is missing is marked.** A stretch where a category has a gap in its own
  history (nothing in force between two versions), or where a tariff cannot be
  priced here, is shaded red and explained under the chart. The displayed total
  can differ from the actual price. A category that simply starts later or was
  discontinued is not a gap.
- **Dynamic tariffs are included as a monthly average.** A dynamic tariff has a
  fetched price every 15 minutes or hour, not bands, so the progression uses the
  **average of the fetched prices for each line, month by month**; the day's
  table says so and how much of the month's hours were covered. A month with
  only some prices is marked and averaged over what was fetched; a month with
  none is marked and left out. A percentage tariff based on a dynamic grid price
  takes its share of that average. A price that is valid for a whole period, such
  as a quarterly reference market price, applies to every month of the period.
  Until the price is published, the chart shows it as missing.
- **Fixed fees are separate.** Monthly, yearly, per-metering-point and shared
  fees are not per kWh, so they are listed below with their own unit and never
  added to the price. A shared fee shows what the **whole community** pays, split
  by headcount or weight, not one participant's share.

The view is kept in the address, so you can share a link to it, and a date range
limits both the chart and the fixed fees.

### Renaming

Renaming is done for the **whole tariff**, not per version — the name is what
holds the versions together, so renaming just one would split it into two
unrelated tariffs. Click **Rename** at the top of the detail pane to see how
many versions are affected.

### Duplicating

Use **Duplicate** (also at the top of the detail pane) to create a *different*
tariff starting from an existing one's numbers. It asks for a new name and leaves
the original untouched. (Use **Schedule price change** instead when the prices of the
*same* tariff have changed.)

### Which Version Gets Billed

For energy, openZEV picks the version in force **at the time of each reading**.
If the price changes on 1 February, a January–March invoice uses the old price
for January and the new one from February.

For all fixed fees, openZEV counts months separately for each version.
A mid-month price change can charge the same month twice, once at each price.
Schedule fee changes for the first of a month to avoid this.

## Tariff Validation

When saving a tariff, openZEV checks:

| Check | Requirement |
| --- | --- |
| **Valid From ≤ Valid To** | Validity period must be in order |
| **No overlapping windows for the same name** | Two tariffs *called the same thing* can't both be valid on the same date — see below |
| **One base feed-in payment with a premium** | A [statutory premium](#feed-in-with-a-statutory-premium) tariff can overlap a feed-in add-on, but no other base feed-in tariff. |
| **Versions agree on identity** | All versions of a name share one category, billing mode and energy type |
| **Price format** | Numeric, up to 5 decimals (e.g., `0.12345` CHF/kWh) |
| **Mandatory fields** | Name, category, billing mode, start date and mode-specific fields. A per-kWh tariff without a dynamic source needs a band for a price to apply. |

If validation fails, you'll see a clear error message. Fix and retry.

### Several Tariffs at Once Is Normal

Several tariffs can apply simultaneously, including
in the same category, with the same billing mode and the same energy type. This
is the usual shape of a Swiss tariff sheet:

```
Grid Fees
├─ Netznutzung Arbeit         0.09000 CHF/kWh
└─ Systemdienstleistung SDL   0.00750 CHF/kWh

Levies
├─ Netzzuschlag               0.02300 CHF/kWh
└─ Kantonale Abgabe           0.00500 CHF/kWh
```

All four apply at once, and each becomes its own line on the invoice, so
participants see what they are paying for rather than one merged figure.

openZEV treats tariffs with the **same name** as versions of the same tariff.
It blocks overlapping dates so two versions cannot charge for the same day.

```
✗ Local Energy   2026-01-01 → (open)      ← old version, never closed
  Local Energy   2026-04-01 → (open)      ← new version
    Overlap rejected because both versions would bill the same energy.

✓ Local Energy   2026-01-01 → 2026-03-31  ← closed automatically
  Local Energy   2026-04-01 → (open)
```

Use **Schedule price change** to close the old window automatically. Give
separate components different names so participants can identify them on
the invoice. The base feed-in payment rule also applies across different names.

Because a shared name makes two tariffs versions of each other, they must also
**agree on what the tariff is** — same category, same billing mode, same energy
type. openZEV rejects a version that disagrees and tells you which value the
others use. If you meant a genuinely different tariff, give it a different name.

## Copying Tariffs to Another Community

The tariff-only JSON export has been replaced by a whole-ZEV transfer. To move a
tariff structure to another instance, export the ZEV with **only the Tariffs
section** selected and import it there — the result is a new ZEV carrying just
the pricing. See [ZEV Export and Import](17-zev-transfer.md).

## Editing and Deactivating Tariffs

### Updating a Tariff

Tariff errors use your selected language where supported. Invalid bands are
identified by number, and failed saves preserve your entries.
Errors on the **Price progression** page also use your selected language where supported.

Click the tariff to open its detail pane.

- To correct a fixed price per kWh or its schedule, click the pencil beside the price band.
- To correct validity dates or notes, click **Edit** on the version's card, make your changes and click **Save**.

Changes apply to **new invoices only**. Past invoices keep original tariffs.

**Edit** works on one **version**: the form is titled *Correct this version*,
with the tariff's name and the version's validity window under the title, and
says again that existing invoices are not recalculated. The fields that
identify the tariff — name, category, billing mode, energy type — are not in the
form at all: they are shared by every version, so changing them on one alone
would break the series. Use **Rename** for the name; for a different category,
billing mode or energy type, create a separate tariff. The cursor starts in the
first field, and **Notes** is a multi-line box.

> **Prices changed from a certain date?** Use **Schedule price change** instead of editing.
> Editing rewrites what the *current* version has always charged; a new version
> records the change, keeps the old prices on the record, and lets invoices
> spanning the switch bill each part correctly. See
> [Tariff Versions](#tariff-versions).

### Deactivating a Tariff

Check any upcoming versions as well as the current one.

1. Click the tariff to open its detail pane
2. Click **Edit** on the version's card
3. Set **Valid To** to the last day the tariff should apply
4. Click **Save**

> **Important.** To preserve billing history, keep any version used for invoicing.

**Delete this version** can leave a gap and cause missing charges or credits.
Reserve it for a version created by mistake that you have never used for billing.

## Tariff Application During Billing

When openZEV generates an invoice:

1. **For each timestamp in billing period:**
   - Identify energy type (local vs. grid)
   - Find applicable tariff by validity date
   - Find applicable price band (HT vs. NT) by timestamp
   - Multiply energy × price

2. **Fixed fees:**
   - Count [months of membership](#fixed-fee-tariff) for per-participant fees
   - Count assigned metering points and split shared costs for each billed month

3. **Final invoice:**
   - Sum all line items
   - Apply VAT if configured
   - Create PDF invoice

> **See also:** [How Energy Allocation Works](08-billing-allocation-explained.md) for detailed billing logic.

## Printing a Tariff Overview

Click **Tariff overview (PDF)** on the Tariffs page toolbar and choose
**Valid on a date…**. Pick the date (today is preselected) and download every tariff in force on it,
grouped by category (Energy, Grid Fees, Levies, Metering) — the same grouping and order as an invoice's line
items. To give participants next year's prices, pick a date in that year.

The ElCom comparison follows the date chosen for download or inbox delivery.
It does not assess every version in an all-versions download.

- Each price band is listed and named on its own line, using the exact same
  wording as the participation contract (HT/NT, a seasonal band's month
  range, or a plain band's time window) — the two documents describe a
  tariff the same way.
- A **percentage-of-energy tariff** prints one row per band — a tariff with
  a single flat band prints one formula (e.g. `18.00 % × 29.50 Rp./kWh`), and
  a tariff with several time-of-use bands prints one row per band, each
  named the same way a per-kWh band is. Each is computed from the same grid
  tariffs the participation contract uses. If the grid tariff it is based on
  has more than one price band, a footnote explains that the figure shown is
  the tariff's base rate, not what any single reading is actually billed at.
- A **shared fee** states how it is split (equally, or by weight) — the
  figure printed is what the whole community pays, not one participant's
  share.
- The document states the ZEV's VAT treatment. Under **VAT inclusive**, an
  explicit note says the prices shown are net and that VAT is added on the
  invoice — the number on this document is deliberately not the number a
  participant is billed.
- **All versions, including superseded and future ones** adds the tariff
  versions not in force today. It takes no date. They are shown greyed out with their full validity span
  instead of "from …". For expired or future percentage tariffs, any price
  shown is illustrative and uses the grid rates on the document date.

For a **date in the future**, a [dynamic tariff](#dynamic-tariffs) shows no price, because the price data
for that date does not exist yet. The document explains how dynamic pricing works instead. This also applies
to percentage and fixed-share prices that are based on a dynamic tariff.

To explain what the prices alone cannot, for example that your grid operator merged several tariffs into
one, enter a **Note on the overview** in the same dialog (up to 1000 characters). It is printed above the
prices, as you wrote it, and saved for the next overview, including one you
[issue to participants](09-invoice-management.md#delivered-documents). Update or clear it when it no
longer applies. The "All versions" overview does not carry it.

Only the
community's managers and viewers, and admins, can download it; there is nothing on this document a
participant does not already see broken out on their own participation
contract or invoice.

## One-off Charges

A tariff describes a price that recurs. A cost that happens **once** — postage
for the invoice run, a repair, a one-time fee — is not a tariff. Record it as a
**charge** in the **Charges** section under the period's invoices
(**Billing → Invoices**, pick the period) and openZEV puts it on the right
invoices as its own line, under **Other charges**.

![The Charges section under a period's invoices, with the note that an approved invoice freezes it](screenshots/08j-period-charges.png)

Because the charge lives apart from the invoice, it **survives regeneration**:
regenerate a draft as often as you like and the line comes back.

### Adding a charge

Choose **Add charge** and fill in:

| Field | Meaning |
| --- | --- |
| **Description** | What appears on the invoice line, e.g. *Postage, March invoice run* |
| **Total amount (CHF)** | The whole cost, greater than zero |
| **Date** | Decides who pays (see below); limited to the period you are working in |
| **Who pays** | *All participants*, or *Selected participants* |
| **Split** | *Equally* or *By weight* (the participants' [allocation weight](03-participant-management.md#allocation-weight)); only shown when more than one person pays |
| **VAT** | *Taxable* or *Pass-through* (see below) |

A live **Who pays what** table under the form shows each participant's share
before you save. It uses the same calculation the invoice does.

### The date decides

A charge is billed on the invoice whose period contains its **date**, and the
people who pay are the members **on that date**. Somebody who joined after the
date is not charged; somebody who left before it is not either. Both a single
invoice and a batch run therefore agree on who pays what.

If **All participants** includes someone whose membership was
[archived](03-participant-management.md#removing-contact-details-after-departure),
openZEV blocks the new charge. Use **Selected participants** if the cost
belongs to other members. Existing charges keep the original split.

### Rounding

Each share is rounded to the centime on its own, exactly as for
[shared fees](#shared-fees). CHF 10.00 divided between three people bills
CHF 3.33 each, CHF 9.99 in total. The form tells you when rounding leaves part
of the amount unrecovered (or bills slightly more than the total). A share that
rounds to zero is left off.

### VAT

| Treatment | Use it for | Effect on a VAT-registered community |
| --- | --- | --- |
| **Taxable** (default) | Your own service or cost | Part of the VAT base: VAT is added on top |
| **Pass-through** | An expense incurred in the participant’s name and on their behalf, billed separately at cost | No VAT is added |

> **Check with your tax adviser** that a cost really qualifies as a
> pass-through before you use it. openZEV applies the choice you make; it does
> not judge it.

If the community is not VAT-registered, or folds VAT into its prices, the
charge is billed as entered.

### Changing and deleting

Edit or delete a charge from the row's actions menu. Draft invoices that
already carry it keep the old line until you regenerate them — the
[Overview](09-invoice-management.md#billing-work-by-period-overview) lists
those drafts under the **Charges** step so you don't forget.

### The period locks with the first approval

As soon as **any** invoice of the period is approved (or sent or paid; a
cancelled one does not count), the period's charges are **frozen**: you cannot
add, edit or delete any of them, and the **Add charge** button is replaced by a
warning. This holds for the whole community, not only the people who pay the
charge, so the period is always billed from one set of charges. To change
something afterwards, correct the invoice (see
[Correcting a paid invoice](09-invoice-management.md#correcting-a-paid-invoice-with-a-credit-note)),
or record the cost in a later period.

Add every charge **before** you approve the first invoice of the period, then
regenerate the drafts.

Charges are part of a [ZEV export archive](17-zev-transfer.md) and of backups.

## Tariff Tips

**Use consistent naming:** Helps operators find right tariff.
- ❌ Bad: `Tariff1`, `FeeX`, `new_rate`
- ✓ Good: `Local Energy HT 2026-Q2`, `Grid Energy 2026`, `Fixed Fees Monthly`

**Plan ahead:** Create seasonal tariffs before the season starts.

**Test with draft invoices:** Generate test invoices before finalizing.

**Review after each quarter:** Check if tariffs align with actual ZEV costs.

## Next Steps

- **Check data quality:** [Metering Analysis](06-metering-analysis.md)
- **Understand allocation:** [How Energy Allocation Works](08-billing-allocation-explained.md)
- **Bill a one-off cost:** [One-off Charges](#one-off-charges)
- **Generate invoices:** [Invoice Management](09-invoice-management.md)

## Import diagnostics

Normal import notices follow the selected interface language. Uncommon technical
details are available by opening **Technical details** and may remain in English.
