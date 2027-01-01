# Metering Analysis

Use **Analysis** to spot consumption patterns and compare periods. Use **Metering**
to inspect individual meters or check data quality.

## Analysis

Open **Energy balance → Analysis** as an admin, manager or viewer. Select
a participant to focus on their metered consumption. As a participant, open
**Dashboard → Analysis** to see your own readings, including your share of
common meters. Electricity used directly behind the meter is excluded.

![Analysis with the matched comparison, ZEV feed-in and weekday heatmap](screenshots/02e-analysis.png)

### Compare periods

Analysis starts with the **last 28 days** ending yesterday, unless you have
already selected dates. Both tabs share your date selection and participant
filter. Changing community resets them. Use the calendar for 1–100 days.

Choose **Last month**, **Last quarter** or, for monthly or quarterly billing,
**Previous billing period**. Selecting a completed month or quarter in the
calendar works the same way. **Previous period** compares all of November
with all of October. Check daily averages and coverage when lengths differ.
Each day with a reading counts, even if some hours are missing.

The **7**, **28** and **91** day shortcuts keep matching hours by weekday,
even when the dates coincide with a month or quarter. Other custom ranges
default to the nearest non-overlapping weekday match. Choose **5 weeks
earlier** for November to compare it with 27 September–26 October by hour,
or **52 weeks earlier** for the same weekdays about a year ago.

### When do I draw from the grid?

Your personal view starts with your average day. Compare grid use with the
hours you drew from the ZEV. The bars use all recorded hours in the selected
period, even if the comparison period is empty. The time with the highest
mean grid use includes its sample size.

In a community view, **Grid feed-in · whole ZEV** ranks hours by median
feed-in, including measured zeros. It always covers the whole community,
even when one participant is selected. Hours with production but no
consumption reading are listed as exclusions. These patterns cannot tell
you how much extra demand could be covered or what it would cost.

**Hourly load duration** ranks recorded hours by average consumption load.
For example, 3 kW at hour 100 means that at least 100 recorded hours averaged
3 kW or more. Both autumn 02:00 hours count. The chart skips gaps, incomplete
hours. If the range includes daily totals, choose another range or use the monthly trend. A missing meter can understate the load.
Billing may use shorter intervals.

### What changed in my grid use?

For hourly comparisons, check both date ranges and the matched hours in the headline. A single
reading counts for that hour, even if other meters or intervals are missing.
Unmatched hours are excluded. The calendar includes days outside a
participant’s membership. With very few pairs, open **Change** to inspect
the available dates.

In the community view, the summary separates changes in demand and supply
mix. For example, if consumption falls from 100 to 80 kWh, a steady 60%
grid share gives a drop of 12 kWh. If the mix adds 8 kWh, the net change
is **4 kWh less** from the grid.

Select a time under **Largest grid-use changes** to see the dates, both
values and each difference. The list shows **totals**. The heatmap shows
**averages** by weekday and hour. Select an hour or use Tab, the arrow keys
and Enter. Escape returns to your selection. A table is available below the map.

If three Mondays at 08:00 have readings of 2, 4 and 0 kWh and the fourth has
no reading, the average is **2 kWh**. Stripes and dashes indicate gaps. The
Swiss spring clock change skips an hour. The second autumn 02:00 can pair
only with another second 02:00.

Open **Compare hourly profiles** for matched hours or **Last 12 complete
months** for the longer trend. Check how many days had readings before
interpreting low totals.

## Estimate your savings

Open **Dashboard → Savings** or, if you also manage the community,
**Energy balance → Savings**. The previous billing period opens by default.
You can also choose last year, the last 12 complete months or a custom
period of up to 366 days. If you pay separately for a flat and a parking
space, for example, choose which **Consumption site** to compare. The
estimate includes all its personal meters and its share of common meters.

![Savings estimate at CHF 0.32 per kWh comparing the recorded ZEV mix, grid purchases and 20 extra percentage points of local energy](screenshots/02f-participant-savings.png)

1. Choose the **Price without the ZEV**. Check the suggested price and
   year, or choose **My own price**. If no reference matches the location
   and period, enter the price directly. Include variable grid charges,
   levies and VAT. Leave out fixed fees. For 32 cents per kWh, enter **0.32**.
2. Choose how many percentage points to add to your local share. The default
   of **20** raises a 25% share to 45% and caps a 95% share at 100%.
   This assumes extra local energy is available even at night.
3. Select **Estimate savings**. After changing the dates or a field,
   select **Estimate savings** again.

Each row shows one month. For longer periods, the last row shows the total.
In the example above, the estimated cost with the ZEV is CHF 230.93. Buying the same electricity
at the grid rate would have cost CHF 292.20, so you saved **CHF 61.27**.
With more local energy the estimated cost falls to CHF 213.50, an additional
saving of **CHF 17.43**. A negative saving means higher costs.

On a phone, open **With more local energy** to see the monthly comparison.
Enter **0** extra percentage points to compare only the costs with and
without the ZEV. Open **Electricity purchases in kWh** to see how much
electricity came from the grid and how much came from the ZEV.

If readings are missing, the estimate lists the affected months. It only
counts recorded purchases. Fixed fees, capacity charges, one-off costs and
export credits can make your invoice differ.

### Choosing a reference price

Open **Price without the ZEV** to see each year's rate in CHF/kWh.
The Swiss electricity regulator [ElCom](https://energy.ld.admin.ch/elcom/electricityprice)
compares prices for example households (H1–H8) and businesses (C1–C7).
For example, **C1** is a microbusiness using 8,000 kWh a year.

Look for a similar annual consumption and check the description. **H3**
and **H4** both use 4,500 kWh per year. H3 assumes electric water heating
and H4 assumes a tumble dryer without electric water heating. The estimate
uses your recorded purchases even if the example uses more or less.

openZEV suggests **H4** when available. Choose **My own price** for your
actual rate. Only profiles covering the entire period appear. Each month
uses its year's rate, including VAT and excluding fixed, metering and
capacity fees. The rates shown are rounded for readability.

### Comparing costs for a participant

Admins and managers can open **Energy balance → Savings** and select a
participant by name and consumption site. The estimate uses official meter
readings only. If you also participate in the ZEV, select your own entry
marked **You** to see your solar data.

If the list is empty, open **Participants**. If prices are missing, open
**Tariffs**. For missing readings or an allocation problem, **Data Quality**
opens with the same dates. Only admins and managers see these links.

![Admin comparing Ben's flat with the ElCom H4 profile](screenshots/02g-managed-savings.png)

### If you have your own solar panels

**Without ZEV** keeps your solar self-use unchanged. It prices the electricity
you still bought at your grid rate. With [your own energy data](20-energy-data.md),
you can also estimate the grid purchases avoided by using solar power directly.
For longer periods, open **Solar self-use** to check each month's dates and
coverage when solar data is available. Your solar readings may cover different
intervals from the official meter, so the two estimates are shown separately.

The default minimum coverage is 95% of the expected intervals in each
source window. Missing or insufficient data replaces the monthly solar
value and the solar total with a dash.
You can still compare purchases and check other months.

## Grid meter check

For a physical ZEV, **Energy balance → Grid meter check** compares the grid operator's meter with all
internal meters. A persistent difference can point to a missing meter, a wrong direction or a wrong
service date. The check never changes invoices or blocks approval, and it always uses the latest
readings, even for closed periods.

- **Period totals** needs only the two figures from the operator's statement. The dates must match exactly
  and all internal readings must be complete.
- **15-minute readings** needs a CSV import and shows on which days the difference arises.

The difference is **(grid import − grid export) − (consumption − production)**. With 10 kWh consumed and
6 kWh produced, 4 kWh of grid import balances exactly. With 6 kWh, 2 kWh are unexplained, a third of the
grid flow. A warning appears only when the difference is above both 2% of the grid flow and 1 kWh. You can
check up to one year at a time.

![Grid meter check showing a 2 kWh difference over 96 quarter-hours](screenshots/02e-grid-balance.png)

### Importing grid readings

Convert the operator's file, including SDAT-CH, to these five columns:

```csv
meter_id,start,import_kwh,export_kwh,quality
CH123,2026-01-01T00:00:00+01:00,1.25,0,W
CH123,2026-01-01T00:15:00+01:00,0,0.1,E
```

Enter 0 for a measured zero and leave out intervals with unknown values. Use `end` instead of `start` if
the operator labels the end of each quarter-hour. The UTC offset is required because one hour repeats
when the clocks go back. A file can hold up to 8 MiB, about three years. The instance's
row limit (200,000 by default) also applies.

Do not also add the grid meter under **Metering points**, or its energy counts twice. After a meter
replacement, import the new meter's file: it takes over the quarter-hours it contains.

Removing an import leaves a gap. The values it had replaced do not come back, so import the correct
file again. Before switching to a vZEV, remove all grid imports and reset the internal meters.

### Internal meters

The check expects a reading from every internal meter for every quarter-hour. Enter service dates for a
meter that was installed or removed during the period. A bidirectional meter needs both IN and OUT. Choose
**One signed reading** only if the source reports a single net value per quarter-hour. These settings
affect only this check.

## Data Visualization

Open **Metering** to chart consumption and production for each metering point.

![Metering data charts](screenshots/05-metering-data.png)

### Filtering Your View

Use the selectors above the chart:

| Selector | Purpose | Default |
| --- | --- | --- |
| **Metering Point** | One meter or **Community total (all meters)** | Community total for admins, managers and viewers. Participants with one meter see it automatically. |
| **Date Range** | Period to display | Current billing period (matches the ZEV's billing interval) |
| **Resolution** | Aggregation level (`Hourly`, `Daily`, `Monthly`) | Daily |

Participants with one meter see its ID and type under **Metering point**.
Participants with several meters must select one. If the community has no
meters yet, admins, managers and viewers see a link to **Metering points**.
The raw readings table appears only for individual meters.

Individual charts show all stored readings. Like billing, the community
total, dashboards and annual report exclude readings in the wrong direction.
If totals differ, check the meter type and the recorded directions.

Bookmark or share the chart URL to keep the date range and meter selection,
including the community total. Links use
`period_start` and `period_end`; older `from`/`to` links still
open, and choosing a new period updates them to the current format. Custom
ranges survive reload, browser Back, and changes between Chart and Data
Quality. Switching community keeps the dates and clears a meter that is not
available in the new community after its meter list loads.

If the selected metering point has no readings at all in the chosen period
but does have data elsewhere, the empty state offers a button to jump
straight to the period it actually covers instead of a dead end.

#### Date Range Presets

Presets and defaults update at Swiss midnight, even when you are abroad.
Dates you picked or opened from a link stay fixed.

**Current period** covers the whole billing period, including future days.
**This** month, quarter or year runs through today. **Last** covers the
whole previous one.

Scroll inside the picker to reach the calendar and choose custom dates. Press **Escape** to close
the picker without changing the dates.

Selecting a period updates the page's URL, so a link to a specific
metering point and period can be shared or bookmarked.

#### Resolution

Choose **Hourly**, **Daily** or **Monthly** for any date range. The chart
opens in **Daily** view and keeps your choice when you change the dates.

### Chart Display

The chart shows energy in kWh. When bars would be too thin, the chart
switches to lines. Missing intervals are skipped and break the line.
Hover or tap to see exact values. Zoom in to see more readings.

- **Green** shows consumption (`IN`).
- **Gold** shows energy leaving the meter (`OUT`). A bidirectional meter
  may record only the surplus after on-site use.

In the ZEV total, production includes energy used locally. The energy balance
counts only the surplus left after local use in each interval as grid export.

The count, average and highest consumption cover only hours, days or
months with readings.

### Zoom

Drag across the chart to preview a range. Release to zoom or press **Esc**
to cancel. To choose the endpoints without dragging, use **Select range**,
adjust **Start** and **End** with the arrows or sliders, then press **Apply range**.

The magnifying glasses zoom in and out. The arrows beside the dates move
to earlier or later readings. **Show all** restores the full chart.

Zoom leaves the summary and raw readings on the full period.
Changing the meter, period or resolution resets zoom.

### Raw Readings Table

Select one meter to see **Raw Data by Day**. Each row shows consumption,
any production or meter output, and the reading count. Bars compare each total
with the period maximum for that direction. Each page covers up to 31 days.

Both CSV downloads cover all pages for the selected meter and dates.
Participants see only readings from their assignment periods.

- **Download daily totals (CSV)** saves the date, consumption, meter output or
  production and reading count for each day with readings.
- **Download readings (CSV)** saves one row per accepted reading for up to
  3,660 days at a time. Each row includes the interval start in Swiss time
  with its UTC offset, direction (`in` for consumption, `out` for meter output or
  production), kWh, original resolution, import source and condition.
  Condition `56` means estimated. A blank means unflagged.
  [Held observations](#held-observations) are excluded.

If Excel puts all values in one column, use **Data → From Text/CSV** and
select the comma delimiter.

For the split between local and grid energy, use the
[analytics data](21-analytics-and-grafana.md) CSV.

Two flags can appear next to a day's date:

- **Zero consumption** — the day has an assignment holder but recorded no
  energy at all, which usually means a meter or import problem rather than
  genuinely nothing used. Only admins, managers and viewers see this flag:
  assignment holders are not shown to participants. Production meters never
  show it.
- **Negative total** — the day's consumption or meter output total is below zero,
  which should not happen for a normal reading.

Totals far outside the meter's usual range appear in **bold**. On phones,
**High** or **Low** appears below the total in place of the bar. The list
above the table covers all pages. If more than three days stand out, expand
the count to see them. Select a date to jump to its readings and see the
median for each flagged value.

Consumption and meter output (or production) are compared separately. The flags
do not change how readings are billed or what appears in CSV downloads.
Each comparison needs at least 14 days with positive totals and similar
reading counts. Zero and negative totals are skipped. Counts cannot reveal
every gap. Changing the dates can change the flags, especially if the
period spans seasons with different usage or production.

You can open several days at once. Daily totals have no hourly breakdown.
For shorter intervals, each day shows a chart and a table with one row per hour. For
15-minute data the table has one column per quarter-hour plus the hour's total
(Σ). Half-hour readings have columns for :00 and :30. An empty cell means no reading. The table lets you spot an individual
anomalous reading the aggregated chart may hide. If the meter records both
consumption and production or meter output, the day's total for each is shown at the
top, and two buttons above the table choose which of them it lists. The open
day also flags negative individual readings and duplicate (timestamp,
direction) readings, if any.

Readings are grouped by their Swiss calendar day, the same day used for billing
periods and tariffs. The day on which clocks go forward has 92 quarter-hours
and an empty 02 row. The day they go back has 100, and each repeated time from
02:00 to 02:45 shares a cell; open the cell to see both readings with their
UTC offsets.

### Reading Quality

Each quarter-hour cell exposes its stored quality in interval detail.
Estimated intervals are marked individually, including within mixed-quality hours:

| Marker | Meaning |
| --- | --- |
| *(no ≈ marker)* | No estimated-value marker; inspect interval detail for the stored quality |
| **≈** | The reading is an estimated replacement value (SDAT-CH condition `56`); it still counts toward billing |
| **·2** | The cell holds more than one reading for the same Swiss time — such as 02:00–02:45 on the day the clocks go back — and shows their sum |

Click a cell to open its **interval detail**. It lists every constituent
reading with its Swiss timestamp and UTC offset, value, translated quality
(**Unflagged**, **Estimated**, **Temporary**, or **Condition `<code>`** for an unrecognised
code) and the stored code itself. Nothing on this table changes what billing
uses: it shows the stored quality, it does not reinterpret it.

### Held Observations

Some SDAT-CH values are not billable — temporary (`21`) or information-only
observations. They are **held** rather than stored as readings. Below the raw
data table, **Held observations** opens a paginated list for the selected meter
and period. The collapsed section is hidden when the list is empty:

| Column | Meaning |
| --- | --- |
| **Interval start** | The meter and Swiss timestamp with UTC offset, so repeated autumn intervals stay distinct |
| **Direction** | Consumption (IN) or meter output (OUT) |
| **Held (kWh)** | The value that was held back |
| **Quality** | The stored condition and its meaning |
| **Current accepted reading** | The current accepted value for the same interval, or **No accepted reading**. An accepted `0.0000` is shown as zero, not as missing |
| **Delivery purpose** | Billing energy (`E88`) or information-only delivery (`C38`); quality is shown separately |
| **Source** | Delivery and document identities, where available, and when the delivery was created |
| **Recorded** | When openZEV created the held record; retained when a later delivery updates it |

Held values never count toward the accepted consumption, meter output or billing
totals, and a held value does not replace an accepted reading for the same
interval: when both exist, both are shown. Later deliveries may replace or
promote held rows. The import protocol shows only those remaining from its
batch, alongside historical counters — see
[Held (non-billable) values](05-metering-import.md#held-non-billable-values).

## Data Quality View

Use the **Data Quality** tab to assess completeness and health of metering
data. Unlike the Chart tab, selecting a metering point here is optional —
leave it blank to see every metering point you can access.

### Summary Cards

If meters fall into more than one group, the page shows a filter card for
each group that contains at least one meter.

| Card | Share of complete days |
| --- | --- |
| Complete | 100% |
| Some gaps | At least 50% but below 100% |
| Major gaps | Below 50%, including meters with no readings |

The percentage measures **complete days**. A meter that sends 95 of 96
expected readings every day has 0% complete days. **Data gaps** shows each
of those days as partial.

Select a card to show only meters in that group. Select it again to clear
the filter, even if the group now has no matches. The number’s color
indicates severity and an outline marks the selected filter. Use **Tab** to
reach a card and **Enter** or **Space** to toggle it.

If the selection contains no metering points, use the **Metering Points** link
to inspect them. Managers can add points there; viewers can ask a manager to
add them. A point with no readings appears under **Major gaps**.

### Status Table

With at least two rows, click a column header to sort. **Status** shows the
worst severity first. **Data gaps** sorts by the combined number of missing
and partial days, largest first. Filtering down to one row hides the sort
controls and preserves the order for when the filter is cleared.

| Column | Shows |
| --- | --- |
| **Meter ID** | Equipment identifier — click it to jump to that meter's Chart tab with the same period |
| **Participant** | The most recent holder within the selected period, or **No assignment** if nobody held the point during that period |
| **Complete days** | Percentage of days with enough readings, rounded down |
| **Status** | Complete, Some gaps, Major gaps |
| **Data gaps** | Select the counts to see which dates are missing or partial. A dash means all days are complete. |

The **Data gaps** dialog identifies the meter and holder for the selected period. It shows
the first three gap ranges. Click **N more gaps** to reveal the rest.
**Go to imports** opens the **Import history** tab with the current period and
filters preserved. Managers can import a metering file covering the affected
dates for several meters at once. Viewers can inspect import
history and ask a manager to import the data.

Warnings under **Status** can appear even with complete readings. With
write access, select a warning to search **Metering Points** by meter ID.
Check the full ID if several results match.

- **Overlapping assignment windows** — the meter has two assignments that
  overlap in time, a data problem that needs fixing before its billing can
  be trusted. Reassign the affected meter to resolve it.
- **Unassigned readings** — some of the meter's readings fall on a day with
  no assignment holder at all. Those readings are not billed to anyone; see
  [Billing Impact of Data Quality Issues](#billing-impact-of-data-quality-issues).

### How Gaps Are Detected

Data Quality checks every selected Swiss calendar day, including unassigned
days. A **missing day** has no accepted readings. A **partial day** has too
few readings or a mix of intervals. A measured zero counts as a reading.
Coverage is based on counts. An extra reading at an unexpected time can
hide a missing interval.

| Stored interval | Normal day | Spring clock change | Autumn clock change |
| --- | ---: | ---: | ---: |
| 15 minutes | 96 | 92 | 100 |
| 30 minutes | 48 | 46 | 50 |
| 1 hour | 24 | 23 | 25 |
| 1 day | 1 | 1 | 1 |

For example, if a quarter-hour meter sends 48 readings on 6 January and none
on 7 January, with all other days complete, January shows **93%** (29 of 31
days). Open **Data gaps** to see 6 January as partial and 7 January as missing.

A bidirectional meter can report one value per interval, with the direction
changing as the flow reverses. When both directions have a reading at the
same time on a day, each direction needs its full count for that day. If
only one direction appears all day, openZEV cannot tell whether another
stream was expected. Check the original file if you expect both.

**Hourly CSV imports** stored with a 15-minute interval appear as partial
days (24 of 96 on a normal day). Select the meter, choose
[Download readings (CSV)](#raw-readings-table) and compare the `resolution`
column with the source file. If the interval is wrong, see
[Repairing older hourly imports](05-metering-import.md#repairing-older-hourly-imports).

### Alerts for managers

Every day at 08:00 Swiss time, openZEV looks for whole days without readings
and reports new gaps in the [bell](22-notifications.md#missing-metering-days).
You can import daily, weekly or monthly:

- **A meter has a gap.** openZEV reports a day without readings if any monitored
  meter in the community has a reading for that day or a later one. A later
  reading from the same meter also counts. You have at least two full days
  after the missing day to upload readings.
- **Nothing has arrived.** While the whole community has no new readings,
  openZEV assumes that the import is still to come. It reports the delivery as
  overdue after 45 days.

The check covers about two months. It counts only days when the point was
assigned to a billable participant. The table above can therefore show more
gaps. It also shows partial days, which raise no alert because one reading
covers a day. Check **Data Quality** for partial days before billing.

All affected points appear in one notice per community. A continuing gap is
not reported again. The check never changes readings or invoices.

To also receive email, select **Email me about new gaps in this community**
below the table on **Data Quality**. The choice applies only to your account in this
community and starts with the next new gap. Opt in again after changing your
account address. Email uses the community’s invoice language and requires
[working email delivery](10-email-configuration.md#metering-alerts).

## Data Quality Troubleshooting

### Many meters with major gaps

**Causes:**
- Metering data not yet imported
- The meter has never received a reading (e.g. newly created, not yet wired
  into an import)
- Readings stored with the wrong interval

**Fixes:**
1. Check **Metering Points** — is the meter defined and active?
2. Check [import status](05-metering-import.md) — were readings imported?
3. Compare the interval in the raw readings with the original file.

### Partial coverage with gaps

**Causes:**
- Meter malfunction or power outage
- File upload incomplete
- Timestamp mismatch during import (wrong format interpretation)

**Fixes:**
1. Ask participants to verify meter status
2. Review the import protocol for parse errors
3. Re-import the affected readings with the correct timestamp format

### Sudden spikes or drops

Open the date in the [Raw Readings Table](#raw-readings-table) and compare
the intervals with nearby days. A flagged total can reflect a
real change, such as charging a car or a sunny day. A short peak can also
disappear in a daily total. Check unexpected readings against the metering
source before making corrections.

## Billing Impact of Data Quality Issues

Missing readings trigger a warning. You can still generate invoices.
**Mixed intervals block billing** until all consumption and production readings
used for the period have the same interval. Readiness and the invoice table
check only assigned days for gaps. Data Quality checks the whole date range.

Check the gaps before approval. Missing consumption can lower a participant’s
bill. Missing production can reduce the share of local energy allocated to
everyone. If you import corrections, review the affected invoices.

## Next Steps

- **Fix import issues:** [Metering Imports](05-metering-import.md)
- **Set metering point details:** [Metering Points](04-metering-points.md)
- **Configure tariffs:** [Tariff Configuration](07-tariff-configuration.md)
- **Generate invoices:** [Invoice Management](09-invoice-management.md)
