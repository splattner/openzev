# Metering Imports

## Import Overview

- **CSV or Excel** — Upload the file and check the column mapping and preview. openZEV writes readings only after you confirm.
- **SDAT-CH via New Import** — openZEV imports the ebIX XML file immediately. If it skips any data or encounters an error, the import protocol opens automatically.

![Imports page](screenshots/09-imports.png)

Every import has a protocol in the import history. Switching communities or losing write
access resets the wizard and closes delete and overwrite confirmations. An import or
deletion already underway can finish in the original community without affecting dialogs
in the new one.

A disabled ZEV is read-only for its managers: CSV preview remains available, but
CSV/Excel and SDAT-CH imports are rejected until an administrator re-enables
the ZEV. Administrators may still import into a disabled ZEV.

## CSV/Excel Import

### Sample files

The import wizard offers two downloadable samples that match the demo data
(`CH-DEMO-CONS-0001`, `CH-DEMO-CONS-0002`, `CH-DEMO-PROD-0001`):

- `standard-readings.csv` — 15-minute readings, one per row (`meter_id,timestamp,energy_kwh,direction`)
- `daily-15min-profile.csv` — one day per row with 96 quarter-hour values; set
  **First interval column** to `00:00` after selecting it

Legacy `.xls` files are rejected — save them as `.xlsx` or CSV first. Maximum
file size is 50 MB.

### Check the units

- Choose **kWh per interval** for the energy used or supplied during each interval.
  A value of 4 kWh stays 4 kWh. Daily totals must be in kWh.
- Choose **kW averaged over the interval** only when the provider confirms
  these are averages. Select the actual interval. For example, an average of 4 kW
  gives 1 kWh over 15 minutes or 2 kWh over 30 minutes. Gaps add no energy.
- Ask for an interval export if the file contains instantaneous power or
  cumulative meter readings. A kW label alone cannot confirm an average.
- Import separate value columns or intervals separately. Each daily block
  must use one unit. Both signs of a signed series share a unit.
- Keep unit information in the export. openZEV checks named unit columns
  and standalone unit symbols such as `KWH` beside an OBIS code in files
  without headings. Missing or conflicting entries in a unit column block
  the file. Check the detected value column. In German exports, `KW` can
  mean calendar week. A heading such as `kWh/15min` requires a matching interval.
- Use load profiles such as `1.29.0` and `2.29.0`. Maximum demand,
  instantaneous power and register codes such as `1.6.0`, `1.7.0` and
  `1.8.0` cannot be imported as interval readings.

### File Format

Prepare your data as CSV or Excel. Two row layouts are supported
(select **Row format** in the wizard):

**Standard — one reading per row**

For interval kWh you can leave **Interval** on **Automatic** under **Options**. Preview checks the whole file
per meter and direction. Signed readings from a bidirectional meter form one
series. Rows may be out of order except for the repeated autumn hour.

- If a series has gaps or a single timestamp, check the source and select
  **15 minutes**, **30 minutes** or **1 hour**. Missing readings stay missing. Your choice
  must match the shortest spacing in every series with two or more timestamps.
  Longer gaps must be whole multiples of that interval.
- Import different intervals separately. For daily totals, use **Daily profile**
  with one value per day and **1 day**.
- Some grid-operator portals label each value with the **end** of its interval:
  a day then runs from 00:15 to 00:00 instead of 00:00 to 23:45. Set
  **Timestamps mark** under **Options** to **Interval end** — see
  [Timestamp Handling](#timestamp-handling).

| Column | Required | Format | Example |
| --- | --- | --- | --- |
| `meter_id` | ✓ | Meter ID string | `CH-DEMO-CONS-0001` |
| `timestamp` | ✓ | ISO 8601 or **Date/time format** below | `2026-01-15 14:00:00` |
| `energy_kwh` or `Average [kW]` | ✓ | Map one value column. Its heading must agree with the selected unit. Decimal commas are accepted. | `1.2500` |
| `direction` | ✗ | `in`, `out`, or an OBIS code (inferred from meter type when blank) | `in` |

**Daily profile — one day per row with N interval values:**

| Column | Required | Format | Example |
| --- | --- | --- | --- |
| `meter_id` | ✓ | Meter ID string | `CH-DEMO-CONS-0001` |
| `date` | ✓ | Calendar date (see **Date/time format**) | `15.01.2026` |
| `direction` | ✗ | `in`, `out`, or an OBIS code — applies to the whole row | `1-1:1.29.0*255` |
| `00:00` … `23:45` | ✓ | N decimal interval values (default 96 × 15 min) | `0.2500` |

Use consecutive start times, end times or ranges for clock headings.
For example, `00:00 Uhr` and `00:00-00:15` can each label the first quarter-hour.
Both ends of a range must match the interval. Label a trailing total
(for example, `Total` or `Summe`) or remove it from a file without headers.
Extra numeric values outside the selected intervals cause a row error.

Empty interval cells are skipped. A daily row with no values at all is
rejected with `Row contains no interval values.` — in preview and import
alike. Delimiter may be any single character (for example `,`, `;`, `|`, or tab), or `\t` (typed escape for tab).

### Step-by-Step Import

1. **Go to Import history** (sidebar **Metering** → tab **Import history**, or `/metering/imports` directly). Select the target ZEV with the community name above the page title — CSV preview and import require it (`zev_id`, API 400 without it) and only meters in that ZEV are imported; other meters are reported as missing.

2. **Upload File**
   - Choose **New Import** beside the filters or in the empty history.
     Viewers can read protocols but cannot start or delete imports.
   - Select your CSV or Excel file — or several at once (Ctrl/Shift-click in the file dialog). Each file gets its own card with a **Remove** button
   - Click **Next: Configuration**.

   All selected files are imported with the **same settings** (column mapping,
   date format, overwrite mode), so select files that share one layout. Each
   file becomes its own entry in the import history and protocol. Selecting
   files again replaces the current selection.

3. **Check the detected settings**
   - openZEV reads the first file and fills in the settings for you: delimiter, header row, one value per line or one day per row (with its interval and number of values), the meter ID, date/time and direction columns, and the date format. A note above the settings says what was detected.
   - Check any settings the wizard could not detect. For daily profiles, select the source interval if **Interval** is blank.
   - Change anything that is wrong; your changes are kept when you go back and forth. **Detect again** discards them and re-reads the file.
   - With several files, the settings come from the first file. Import different intervals separately. Preview checks each file for conflicting clock headings and extra interval columns.

   **Configure Mapping** (only needed where the detection is wrong)
   - Assign columns in your file to openZEV fields:
     - `Meter ID column` → which column?
     - `Timestamp`/`Date column` → which column?
     - `Value column` or `First interval column` → which column?
     - `Direction column` (optional) → which column says consumption vs. feed-in?
   - Enter a column name or index for each required mapping. Preview treats whitespace-only entries as missing.
   - Set **Date/time format** as a Python `strptime` pattern (e.g. `%d.%m.%Y`, `%Y-%m-%dT%H:%M:%S%z`), or leave empty for auto-detect. The format must capture the full calendar date (year + month + day); `%d.%m` is rejected. Day-of-year (`%Y-%j`) is accepted.
   - Set **Timestamps without an offset are** to *Swiss time (CET/CEST)* (the
     default) or *UTC* — see [Timestamp Handling](#timestamp-handling).
   - For daily profiles set **Intervals per row** and **Interval**.
     Choose **15 minutes**, **30 minutes**, **1 hour**, or **1 day**. Put a daily total in
     the first interval column. Set **Intervals per row** to **1** or leave
     all other interval cells blank.
     On the Swiss spring clock change, a file with 23 hourly values and
     no clock headings needs an explicit **1 hour** selection.
   - Under **Source units**, check the export and choose the unit for each file. If the files share a unit, choose it for the first file and click **Apply this unit to all files**. Load a preview to set exceptions under **Units by meter and direction**. Changing the file default keeps these exceptions. Changing the column mapping clears them.

   Native Excel datetime cells ignore **Date/time format** — they are read
   as-is, in the zone chosen above. The format only applies to text cells.

4. **Preview (required for CSV and Excel)**

   - Click **Load Preview**. Configuration changes, including toggling overwrite, invalidate the preview — reload before importing. Selecting new files requires a new preview. Removing a file preserves the others’ previews. With several files, each gets its own preview section; one file with errors blocks the whole import, and a meter missing from any file is listed once.
   - On narrow screens, scroll across the preview table. With a keyboard,
     press **Tab** to focus the table, then use the left and right arrow keys.
   - Check the sample source values, interval and converted energy. The totals show consumption and feed-in in the file. The change shows how much each total in openZEV will increase or decrease after skipping or replacing existing readings.
   - For daily power values without clock headings, a warning appears if the values cover only part of the day. Check the interval and number of columns. Continue only if the shorter profile is intentional.
   - Check **Interval** for each file against the original export. Automatic detection warns if the latest stored reading uses a different interval. A quarter-hour export missing three of every four readings looks hourly. If the interval is wrong, request a complete export.
   - For standard files, compare **Date/Timestamp** from your file with **Interval (Swiss time)**, the period openZEV stores the value for.
   - Check **Metering point exists** per row; missing IDs are listed with copy/download actions and block **Start Import** until the meters exist.
   - Check **Direction**. Consumption meters accept `in`, production meters accept `out`, and bidirectional meters accept both.
     A nonzero mismatch rejects the entire row, including all daily intervals, and blocks **Start Import** for all selected files. Check the **Direction column** mapping and meter type, then reload the preview. openZEV skips all-zero rows in the wrong direction.
   - Check **Existing data**: the database already holds that reading (standard rows), or the day already holds readings for that meter/direction (daily rows). Enabling overwrite shows how many existing readings the preview matched. Overwrite replaces changed values or intervals. A measurement also replaces an estimate at the same value. An unchanged merged hour keeps its original source and batch.
   - Review **Errors**: parse failures and empty daily rows. Values above 99999999.9999 kWh are rejected: they cannot be stored. Partially duplicate daily rows show no error — the existing slots are skipped and missing ones are imported (gap-fill).

5. **Review Import Options**
   - **Timestamps mark** (standard files): see [Timestamp Handling](#timestamp-handling).
   - **Overwrite existing readings** for the same metering point + timestamp +
     direction (unchecked by default). When checked, re-importing replaces changed
     existing readings that match; when unchecked, existing readings are kept
     and duplicates are skipped per slot. Overwrites are reported as a protocol
     **Note** (`Overwrote N existing readings.`), not as errors.
   - After changing this option, reload the preview. Fully existing daily rows
     are skipped by default and replaced with overwrite enabled. Invalid values
     block import in either mode.

6. **Confirm Import**
   - Previews expire after 30 minutes. If a file is refused or readings change, reload the preview and check the totals. A refused file changes no readings.
   - If a response is lost, keep the settings and select **Start Import** again. A retry returns the original result if the upload succeeded. In a batch, only unsuccessful files remain. You can refresh refused files without losing the original confirmation for a retry.
   - Click **Start Import** (blocked while the preview is missing, outdated, has errors, or lists missing meters)
   - With overwrite enabled, a confirmation names the files, the community and the preview's matching readings; click **Import and Overwrite** to proceed
   - The system writes data and shows a result notification. Imports with errors
     or overwrite notes also open **Import Protocol**; other protocols can be
     opened from the history table.

### Repairing older hourly imports

Older imports may have saved hourly readings as quarter-hours. After verifying
the original export, use the same ZEV, row format, column mapping, direction
and time zone. Select **1 hour**, enable **Overwrite existing readings** and
reload the preview. Check the matching readings before confirming.

Overwrite only corrects matching timestamps. For standard files, an unmatched
reading at another interval on the same Swiss day, meter and direction blocks
the import. For example, an hourly file cannot remove a stored 00:15 reading.
Check the original batch and resolve those readings separately.

For the same meter and direction, an hourly reading at 10:30 overlaps one
at 10:00, even if the two files use different row formats.

Check the full billing period for mixed intervals before billing again.
The import flags affected invoices for [review](09-invoice-management.md#metering-corrections-on-issued-invoices).
A changed SDAT reading becomes a CSV correction that future SDAT imports cannot replace.

### Import Protocol

Choose **Open protocol** (the eye icon) in the history table. Press **Escape** to close it.

![SDAT-CH import protocol with the structured correction outcome](screenshots/09b-import-protocol.png)

The **Import Protocol** shows totals
(**Total rows / Imported rows / Skipped rows**), an informational
**Notes** section (e.g. overwrite counts), and a **Skipped row reasons**
table (row, meter, reason). Overwrites show a success toast; only true
failures show an error toast. Both errors and overwrite notes auto-open the protocol.

For SDAT-CH files the protocol shows the structured outcome instead of row
totals: **Accepted** (billable data written), **Held** (only non-billable
quarantine values written — still a success), **No changes** (valid replay),
**Corrections applied** (only overwrites, no new rows), or **Rejected**
(nothing written). An observation accounting lists new, overwritten, held,
promoted, duplicate, stale, excluded and rejected observations — promoted
values are a subset of the created/overwritten rows, not extra energy. Each
finding carries its stable cause plus the source meter, block/document,
delivery and position needed to resolve it, and the delivery identity
(delivery ID, creation, sender/receiver) is shown for traceability.

Duplicate handling: the same metering point + timestamp + direction is stored
once. Fully existing daily rows show a non-blocking preview notice, so a file
with existing days and newly appended days can be imported together.
Re-importing without overwrite skips existing slots and imports missing
ones; fully duplicate rows are skipped with a `Duplicate reading` error.

## SDAT inbox

Open **Metering → Import history → SDAT inbox** to check deliveries for the selected
community. The inbox appears when you have receipts or an available upload route.
Viewers can check delivery status. Managers and administrators can submit files for
an enabled community with a configured route.

1. Choose the sender and profile and select the first and last delivery dates, both
   inclusive. For a late upload, use the receipt reference provided by the operator
   if an earlier receipt was verified.
2. Select one XML file for this community only, up to 500 MB before compression and
   50 MB if compressed with gzip. Choose **Upload for review**.
3. After an interruption, select the identical file on the incomplete submission and
   choose **Continue upload**. If all bytes arrived, choose **Submit for review**.
   To cancel, check the short reference before confirming **Cancel submission**.
   This deletes the uploaded data and mappings for that submission. Use **Retry review**
   for a failed check or **Retry processing** for a failed readings job when offered.
4. If a metering point needs confirmation, verify the source and direction before
   choosing an existing local point. Choose **Review mapping**, check both full
   identifiers, then **Confirm mapping**. The choice applies to this delivery only.

The inbox tracks pending readings and refreshes import history when processing finishes.
Use **Refresh status** to check for new deliveries. **Processed** means that the import
finished. Choose **Open protocol** to see its result.
**Rejected — nothing written** means that no readings were
imported. The protocol explains why. LEG settlement is separate.

If a delivery is rejected or cannot continue, the inbox shows the reason:

- **Waiting for approval** means that the approval of this community for the route is
  missing or has expired. On an active route, processing retries within an hour of
  renewal. If the route itself has expired or been revoked, ask the operator to
  arrange a new delivery for the outstanding readings.
- **On hold** has one of two causes. If the person who uploaded the file can no longer
  manage the community, choose **Cancel submission** and upload the file again. If a metering
  point ID or direction has changed since receipt, check the metering points and choose
  **Retry processing**. The inbox then asks for any metering point it cannot find.
- An original deleted after 30 days without a result can be uploaded again.
- If the inbox is full, complete or cancel open submissions. A community can have
  four incomplete uploads and 1 GB of stored files at a time.
- A delivery is too large if it holds more than 100 MB of readings for this community,
  about 370 metering points for one month of quarter-hours. Ask the sender for shorter periods.
- Files with exchange metering points need **New Import**.

openZEV deletes the original file once all its readings are imported, and otherwise
after 30 days.

## SDAT-CH Format

openZEV imports **E66 `ValidatedMeteredData` files for ZEV/vZEV billing**:
validated active-energy customer/producer deliveries uploaded manually as
XML (`.xml`) or gzipped XML (`.xml.gz`, `.gz`). This section describes the immediate **New Import** workflow. The SDAT inbox
handles receipt separately. Market acknowledgements and LEG settlement remain
outside the import wizard.

1. Go to **Metering → Import history** and click **New Import**
2. Choose the **SDAT-CH (ebIX XML)** format
3. Upload your SDAT-CH file, or several at once (one import per file)
4. openZEV reads the metering point IDs, UTC timestamps
   (ending in `Z`) and values (kWh)
5. There is no preview: the import runs immediately, and the import protocol
   opens automatically if any rows were skipped or failed. With several files
   they are imported one after another; if some fail, the others stay
   imported and only the failed files remain selected so you can retry.

### Supported profile

openZEV recognises both E66 editions. The
[VSE exchange dates](https://www.strom.ch/de/media/13631/download) are
24 March 2026 through 12 April 2027 for **SDAT-CH 2025 (1p6)** and
from 13 April 2027 for **SDAT-CH 2026 (2p0)**. You can still import
historical readings and corrections in either format after the changeover.

| Aspect | Supported | Excluded / deferred |
| --- | --- | --- |
| Message | E66 original (`9`) or replacement (`5`) | Cancellations (`1`), E31 aggregates, acknowledgements, error reports, other roots |
| Sender and sector | MDR, ASP or DEC sending electricity data (`23`) | Other sender roles or sectors |
| Business reason | `E88` billing, `C38` information | `C40` community management, queries, switching, master data |
| Product / unit | Active energy (`8716867000030`) in kWh | Reactive energy, LEG products, other units |
| Direction | Customer/producer consumption (`IN`) and production (`OUT`) | Grid-interconnection (exchange) points |
| Resolution | 15-minute intervals | Hourly and other resolutions |
| Quality | Unflagged and estimated (`56`) E88 values are billable | Temporary (`21`) and all C38 values are held |
| Transport | Manual file upload (XML, gzip) | Automated exchange, ACK/error messages |

Both editions require a document ID of 1 to 35 characters for the delivery
and each block. Files with a document type declaration (`DOCTYPE`) are rejected.
If the protocol reports an invalid ID, sender or sector, ask the grid
operator for a corrected export.

Unsupported message types, reasons, products and units reject the file;
reactive-energy, LEG and exchange blocks are reported skips. Automated exchange,
acknowledgements and other market roles remain outside this manual receiver.

Real DSO production file variants and the full 50 MB exchange volume have not
been exercised in production yet.

### Complete intervals and atomic rejection

Each billing block must carry **every position of its declared interval**
and fit within the delivery's ReportPeriod. Its IN/OUT direction must match
the configured meter type; bidirectional points accept both. An invalid file (unknown or ambiguous meter,
incompatible unit, out-of-range or missing position, conflicting values,
unknown product) rejects the **whole file**: no observations are written,
existing data is unchanged, and the protocol names the cause with the
affected meter, block and position. Reactive-energy, LEG and exchange blocks
are intentional skips, reported as notes rather than failures. Separate files
in a multi-file upload keep independent outcomes.

### Corrections

Changing the schema version alone has no effect on existing readings.

A replacement delivery (`Status 5`) with a newer `Creation` overwrites the
billable values it names; an identical repeat is idempotent and changes
nothing, while a different value at equal `Creation` rejects the file and
reports both document identities. Overlaps with CSV/manual readings reject
the file and preserve the existing data. Corrections that touch already
invoiced periods flag those invoices for review instead of changing them —
see [Invoice Management](09-invoice-management.md#metering-corrections-on-issued-invoices).

Cancellation deliveries (`Status 1`) are rejected with a cancellation error in
the import protocol, without changing readings or invoices or blocking billing.
For corrected readings, request a replacement delivery (`Status 5`) from your
grid operator.

SDAT-CH uploads open the result protocol even for held-only files and
unchanged replays. Its counters distinguish billable writes, held values and
intentional skips. A multi-file upload opens one protocol; the other files
remain available in history.

### Recorded reading changes

Open an import's **Protocol** and go to **Reading changes**. The history shows
the meter, timestamp, direction, energy values, and source document when
available. Resolution corrections show the old and new interval when recorded.
Promotion means a held reading became billable.

Pages show up to 50 events and the retained count. An incompleteness warning
means additional events were not saved; their number is unknown and pagination
cannot recover them. Empty historical logs do not prove there were no changes;
confirmed unchanged imports and metadata-only histories are labelled separately.

If loading fails, use **Retry**. Previously loaded history stays visible after
a temporary refresh failure, but is hidden if the import is deleted or access
is denied. The view is available to admins, managers and viewers.

### Held (non-billable) values

Values from information-only deliveries (`C38`) and temporary values (condition `21`) are
**held in quarantine** and excluded from billing, charts and invoices. A file
that only holds values is still a successful import (`held`, not a failure).
A validated delivery can write billable data for a held slot when it is new
enough, removing the eligible held predecessor. A newer held observation can
remain.

You can read the held values themselves:

- **In the import protocol.** **Remaining held observations** lists current
  rows associated with that import. Its counters describe the original import;
  later deliveries may replace or promote held rows, so fewer rows—or none—may
  remain. The accepted counterpart shown is also current, not an import-time
  snapshot.
- **On the raw readings table.** Open **Metering → Chart**, pick the meter and
  period, and use **Held observations** below the raw readings table — see
  [Reading Quality and Held Observations](06-metering-analysis.md#reading-quality).

Held values never appear in accepted consumption, feed-in or billing totals,
and a held value does not replace an accepted reading for the same interval.
Held values cannot be managed from the UI: correcting one requires a
validated replacement delivery from your grid operator. The list is read-only
and available to admins, managers and viewers; participants do not see it.

XML and gzip uploads are limited to 50 MB, with a 100 MB limit after
decompression.

## Complete readings for supply and demand

In **Data Quality**, check the meter list, including unassigned points.
Document a connection or removal with the operator’s reference and the
start and end including UTC offsets. Include any quarter hour that overlaps
service. Ownership stays unchanged. Bidirectional meters need IN and OUT
even when one value is zero.

Request redelivery first. If the download exceeds the row limit, choose a shorter period.
For permanent gaps, download the missing slots,
fill every blank with an agreed kWh value and import the file as standard CSV
with the approval reference. These are 15-minute interval starts. A blank,
held or existing slot blocks the file. Withdraw that import before replacing
it. Without agreement, settle manually. Estimated inputs are marked on bills.

If a Swiss autumn day lists 96 slots, compare the total with the register.
Keep **One hour is missing** unless the source added the two hours together.
Only then choose **Both hours combined** and preview again. openZEV divides each of four values
between the two hours, marks all eight as estimates and preserves total kWh.
This can change prices. To correct the split, overwrite both hours together.
Withdrawing the import removes the entire batch.

## Timestamp Handling

openZEV stores every reading as an exact moment in time and does all
calendar work — days, billing periods, tariff hours, charts — in **Swiss
time**. What matters on import is how a timestamp in your file is read:

- A timestamp **with** an offset (`2026-01-15T14:00:00+01:00`, as in SDAT-CH
  files, or `…Z` for UTC) is read exactly as written.
- A timestamp **without** an offset (`2026-01-15 14:00:00`) is read in the zone
  you choose under **Timestamps without an offset are**: *Swiss time
  (CET/CEST)* by default, which is what Swiss meter and grid-operator exports
  use. Choose *UTC* only for a source that really exports UTC without saying so.
- A daily-profile row covers its Swiss calendar day: its first interval starts
  at 00:00 Swiss time.

**Start or end of the interval.** openZEV stores each reading with the start of
its interval. If a standard file uses the end, choose **Interval end** under
**Timestamps mark**. For 15-minute readings, the value at `01.02.2026 00:00` then counts for 23:45–00:00 on
31 January, so it belongs to January's bill. `31.01.2026 24:00` means the same.
A wrong choice moves every value by one interval. The import protocol records the choice.

To correct earlier imports, [delete all affected imports](#deleting-imports) first, then
import the files again. An import that overwrote readings cannot be deleted.
Overwrite updates only matching meters, timestamps and directions. After a correction,
old readings can remain at gaps, direction changes and period boundaries. Importing
the following period may leave these in place. Before billing, check both directions
and adjacent periods against the source and resolve any discrepancies.

**Daylight saving time** is handled for Swiss-time files:

- On the last Sunday of **October**, 02:00–02:59 happens twice. When a file
  lists that hour twice for a meter, the first occurrence is read as summer
  time and the second as winter time — both are imported.
  If a standard quarter-hour file lists it once, check the register total
  before choosing **One hour is missing** or **Both hours combined**. This
  gap alone needs no manual interval selection.
- On the last Sunday of **March**, 02:00–02:59 does not exist. Rows at those
  times with energy 0 are skipped with a warning in the import protocol; a row
  with energy there is reported as an error.
- A daily-profile row has 92 quarter-hours on the March day, 96 on ordinary
  days and 100 on the October day. On the March day, a 96-column row may leave
  the missing 02:00 hour empty (or 0), or leave the last four columns empty.
  Half-hour data has 46, 48 or 50 slots respectively.
  A full October day needs 100 quarter-hour, 50 half-hour or 25 hourly columns
  in chronological order, including both occurrences of the 02:00 hour.
  Keep a blank cell for each missing reading. A daily total such as
  `Summe` cannot fill a missing interval.
- If the October row has time headings in order, such as `02:00 CEST`
  followed by `02:00 CET` in an hourly file, you can keep the ordinary-day
  setting for **Intervals per row**. For a file without time headings,
  check that the October row contains all the intervals, then import it
  separately with **Intervals per row** set to 100, 50 or 25. Keep any declared
  total column in its own field, even if its value is blank.


The import protocol shows which zone each CSV import used. Check **Source units** under **Reading changes** for the selected quantity and interval. Expand it to review multiple series.

The **Date/time format** field is a Python
`strptime` pattern controlling how text timestamps are parsed; empty means
auto-detect (ISO first, then day-first European fallback for dates like
`07.01.2026`). The pattern must include the full date — `%d.%m.%Y`,
`%Y-%m-%dT%H:%M:%S%z`, `%Y-%j` — while `%d.%m` or `%H:%M` are rejected.

Pick the zone per file to match what the file contains: a UTC file imported as
Swiss time lands one or two hours early, and a Swiss-time file imported as UTC
one or two hours late.

### Imports from before October 2026

Earlier versions read timestamps without an offset as UTC. If your files were
in Swiss time, those readings sit one hour (winter) or two hours (summer) late:
the first hours of a month show up on the last day of the previous month, and
tariff hours and period boundaries are off by the same amount. The protocol of
such an import shows *UTC (imported before October 2026)*.

Your server operator can move these imports to the right time with a
management command. It lists the affected imports, shows what would change
without writing anything, and only applies when asked:

```bash
python manage.py reanchor_readings --list
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id>
python manage.py reanchor_readings --batch <batch-id> --batch <batch-id> --apply
```

Select all months of a meter together — a month's first hours move onto the
previous month's last hours. Each import can be moved only once. If invoices
that are already approved, sent or paid cover the moved readings, the command
asks for `--allow-invoiced`; those invoices themselves never change. Regenerate
draft invoices afterwards.

## Common Import Scenarios

### Scenario 1: Hourly Solar + Consumption

**File:** `readings_2026-01.csv`

```
meter_id,timestamp,energy_kwh
CH12345-solar,2026-01-15 00:00:00,0.000
CH12345-solar,2026-01-15 01:00:00,0.000
CH12345-solar,2026-01-15 12:00:00,2.150
CH12346-load,2026-01-15 00:00:00,0.750
CH12346-load,2026-01-15 01:00:00,0.630
```

1. Upload file
2. Map columns (meter_id, timestamp, energy_kwh)
3. Choose **kWh per interval**. Select **1 hour** because the solar readings have a gap. Check the timestamp format and preview (2 meters, one row per reading).
4. Import

### Scenario 2: Utility SDAT-CH Export

Utility provides file: `20260315_metering.xml` (or `.xml.gz`)

1. Click **New Import** and choose **SDAT-CH (ebIX XML)** (select the target ZEV first)
2. openZEV auto-parses metadata
3. The import runs without a preview; check the protocol for skipped rows

## Handling Import Errors

### "Metering point not found"

The CSV references a meter ID that doesn't exist in the selected ZEV. Solutions:
1. Check metering point ID spelling in CSV
2. Create missing metering points in **Metering Points** — the preview banner
   lets you copy or download the missing IDs and links straight there
3. Re-run import (preview first — **Start Import** stays blocked while meters are missing)

### "Duplicate reading for metering_point + timestamp + direction"

The reading already exists. Without overwrite, fully duplicate rows are
skipped; partially duplicate daily rows gap-fill the missing slots. With
**Overwrite existing readings** checked, matching readings with different values are updated and the
protocol notes `Overwrote N existing readings.`

**Two files for the same meter, one consumption and one feed-in?** Grid
operators often deliver a profile export as one file per OBIS code — grid
import as `1.29.0`, feed-in as `2.29.0` — with the same metering point ID and
positive values in both. Imported without a **Direction column**, the second
file looks like a duplicate of the first and every row is skipped.

For a bidirectional meter, map the OBIS column as the **Direction column**
(in these exports it is the second column, index `1`). Check that the preview
shows consumption for one file and feed-in for the other.

Do **not** use **Overwrite existing readings** to force the second file
through: it replaces the first file's readings with the second file's values
under the first file's direction, which silently destroys the data you already
imported.

### "Row contains no interval values."

A daily-profile row carried no interval values at all. Fill in at least one
slot — preview and import both reject the empty row.

### "Date is out of range for a daily profile"

The row's day, or one of its interval times, falls outside the supported
timestamp range. The whole file is refused. Correct the date in the source
file and load a new preview before importing it again.

### "Invalid numeric value"

A value such as `N/A` blocks the whole file. Check the row shown in the
preview and correct the reading from the source export. Enter zero only
for a measured zero. In a daily profile, leave a missing slot blank and
keep at least one reading in the row. Load a new preview and check the
totals before confirming.

## Re-importing (Corrections & Updates)

If you find errors in imported data:

1. Prepare corrected CSV
2. Go to **Metering → Import history**
3. Tick **Overwrite existing readings** only to replace matching
   readings (same metering point + timestamp + direction). Unticked (default,
   safe): new readings are added, existing ones kept, duplicates skipped per
   slot.
4. Upload and preview
5. Confirm

> **Best practice:** Leave overwrite off unless you mean to change history.
> To remove bad imports entirely, delete the import log (single or period
> bulk-delete) — period deletion uses the **Swiss calendar days** on which
> the imports were created, the same days the history shows.

## Deleting imports

Select **Delete import** on a row to remove its log and all readings still linked to
the batch, including held SDAT-CH values. Bulk deletion removes the same data for
each selected import. Both refresh the metering data and flag affected invoices for
[review](09-invoice-management.md#metering-corrections-on-issued-invoices).

**Imports that replaced billable or held values cannot be deleted.** openZEV cannot
restore the previous values. The protocol explains why the delete action is unavailable.
To correct the readings, import the corrected values with overwrite enabled or request
a newer SDAT-CH correction from your provider.

- One protected import blocks the entire bulk deletion. The dialog lists up to
  five blocking files with their creation times and counts the rest. Choose a
  date range that excludes all protected imports. Table filters do not narrow
  the deletion range.
- The preview and deletion both use the import creation date in Swiss time, including
  the first and last days selected.
- Managers cannot delete imports from a disabled community.

## Data Quality Checks

After import, review **Metering → Data Quality** (`/metering/quality`) to see:
- Coverage per metering point
- Missing readings
- Gaps vs. assignment/participant validity windows
- Unassigned readings / assignment overlap warnings

See [Metering Analysis](06-metering-analysis.md) for details.

## Generating Sample Data (CLI)

Use the management command below to generate sample readings with daily consumption patterns.

### Usage

```bash
python manage.py generate_metering_data <meter_id> <type> --start <date> --days <n> [--interval <interval>]
```

| Argument | Required | Description |
| --- | --- | --- |
| `meter_id` | ✓ | Meter ID (e.g. `CH1234567890120000000006666665030`) or metering point UUID |
| `type` | ✓ | `consumption`, `production`, or `bidirectional` |
| `--start` | ✓ | Start date in `YYYY-MM-DD` format |
| `--days` | ✓ | Number of days to generate |
| `--interval` | | `15min` (default) or `hourly` |
| `--peak-kwh` | | Override auto-scaled peak kWh per interval |
| `--net-metering` | | Simulate grid connection meter: production offsets consumption. Auto-enabled for `bidirectional` type |
| `--dry-run` | | Show statistics without writing to the database |

### Examples

```bash
# 30 days of consumption at 15-minute intervals
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --interval 15min

# 90 days of solar production at hourly intervals
python manage.py generate_metering_data CH9876543210987000000000044440859 production \
    --start 2026-01-01 --days 90 --interval hourly

# 60 days of bidirectional data (net metering auto-enabled)
python manage.py generate_metering_data CH1234567890120000000006666665030 bidirectional \
    --start 2026-01-01 --days 60

# Consumption meter behind a solar system (grid connection meter)
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 30 --net-metering

# Preview without writing
python manage.py generate_metering_data CH1234567890120000000006666665030 consumption \
    --start 2026-01-01 --days 7 --dry-run
```

For the demo launcher use its saved project name. For the development stack
use `docker compose -f docker-compose.dev.yml exec backend` instead.

```bash
(
  unset COMPOSE_PROJECT_NAME OPENZEV_DB_SECRETS_DIR
  docker compose --env-file .db-secrets-demo/compose.env -f docker-compose.yml \
    exec backend python manage.py generate_metering_data \
    CH1234567890120000000006666665030 consumption --start 2026-01-01 --days 30
)
```

### Data Profiles

The generated data uses realistic patterns:

- **Consumption:** Household load profile with morning and evening peaks, low overnight usage, and weekday/weekend variation.
- **Production:** Solar generation bell curve peaking around 13:00, with seasonal variation (higher in summer) and random cloud effects.
- **Bidirectional:** Generates both consumption and production readings using net metering (auto-enabled).
- **Net metering (`--net-metering`):** Simulates a grid connection meter where local solar production offsets consumption. Only the surplus is recorded — `IN` readings reflect grid import (consumption exceeding production), `OUT` readings reflect grid export (production exceeding consumption).

Duplicate readings (same metering point, timestamp, and direction) are skipped automatically.

## Next Steps

- **Check data quality:** [Metering Analysis](06-metering-analysis.md)
- **Set up tariffs:** [Tariff Configuration](07-tariff-configuration.md)
- **Generate invoices:** [Invoice Management](09-invoice-management.md)

### Protected correction paths

Individual readings and importer provenance are read-only through the API and
Django admin. Correct quantities through an explicit CSV overwrite or a newer
SDAT replacement delivery. A newer original delivery cannot replace existing
values; the protocol reports those skipped originals separately from replays.
The SDAT protocol shows translated findings and relevant identifiers, values
and XML error locations when recorded. Older logs may contain fewer details.
Original diagnostic text stays in the API log; it is not appended in English
to the translated message. Unknown finding codes have a translated fallback
with the code. The filename and result come first; an accepted correction is a
successful import. Reading changes appear before the reading summary, technical
identifiers and findings.

Cancellation deliveries remain unsupported. For an exceptional removal, an
admin can delete a point's readings for a date range using **Delete data**;
this is a deletion, not an undo of a replacement, and affected invoices still
require review. Request corrected source data before reimporting.


The supported E66 profile requires an explicit 15-minute resolution and complete
interval positions. Other schema-valid E66 volumes without a resolution, hourly
series and tariff-band observations are not supported. Held observations remain
non-billable staging evidence: inspect the uploaded source or community archive;
a validated delivery can promote them. There is no manual release action.

Direct reading API create/update/delete operations return `405`; corrections use
imports or the protected deletion workflow. PostgreSQL is required for production
metering correction and identity concurrency guarantees.


CSV overwrite keeps source evidence and import ownership for readings with
matching energy and resolution. Changing an SDAT reading's energy or resolution
transfers it to CSV, clears SDAT provenance, and protects the slot from SDAT replacement.
The confirmation explains this before import. CSV meter lookup uses primary IDs;
secondary SDAT aliases are not CSV identifiers.

The completion message distinguishes new readings, corrections, held values and
unchanged files. Batch messages count these separately. Reading changes and
deletions refresh invoice-review and billing-readiness state. **Delete data**
removes billable and held observations in the chosen range and reports both counts.

[Date range presets](06-metering-analysis.md#date-range-presets) use Swiss dates.
The dates you select stay fixed. Check them before confirming deletion.

Historical assignment edits remain a separate management operation: the reading
correction flags described here track imports, protected deletion and timestamp
repair, not every change to assignment windows. Review affected billing periods
when changing historical assignments.
