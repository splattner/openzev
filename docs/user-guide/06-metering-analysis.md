# Metering Analysis

This guide covers analyzing metering data through charts and data quality views.

## Data Visualization

OpenZEV provides charts of consumption and production per metering point.

![Metering data charts](screenshots/05-metering-data.png)

### Accessing Metering Charts

Navigate to **Metering** to see charts.

### Filtering Your View

Use the selectors above the chart:

| Selector | Purpose | Default |
| --- | --- | --- |
| **Metering Point** | Single meter, or (admins, managers and viewers) **Whole ZEV total** to sum every meter in the selected ZEV into one series | **Whole ZEV total** for admins, managers and viewers; a participant's only meter; none when a participant has several |
| **Date Range** | Period to display | Current billing period (matches the ZEV's billing interval) |
| **Resolution** | Aggregation level (`Hourly`, `Daily`, `Monthly`) | Daily |

The chart selects a default automatically: admins, managers and viewers see
the **Whole ZEV total**, and a participant with one metering point sees that
meter. A participant with several metering points picks one from the
selector; until then the chart area shows a prompt. If the community has no
metering points yet, the page says so instead of showing a chart — admins,
managers and viewers get a link to **Metering points**. Selecting the **Whole
ZEV total** hides the Raw Readings Table below, since raw readings only make
sense for one physical meter.

Bookmark or share the chart URL to retain its exact date range and selected
meter, including **Whole ZEV total** while the community is loading. Links use
`period_start` and `period_end`; older `from`/`to` links still
open, and choosing a new period updates them to the current format. Custom
ranges survive reload, browser Back, and changes between Chart and Data
Quality. Switching community keeps the dates and clears a meter that is not
available in the new community after its meter list loads.

If the selected metering point has no readings at all in the chosen period
but does have data elsewhere, the empty state offers a button to jump
straight to the period it actually covers instead of a dead end.

#### Date Range Presets

The date range picker offers:
- **Current period** — the ZEV's billing period containing today
- **This month** / **Last month**
- **This quarter** / **Last quarter**
- **This year** / **Last year**
- A calendar to pick a custom start/end date

Selecting a period updates the page's URL, so a link to a specific
metering point and period can be shared or bookmarked.

#### Resolution Levels

- **Hourly:** Each bar = 1 hour of data (detailed view)
- **Daily:** Each bar = 24 hours (weekly/monthly view, less detail)
- **Monthly:** Each bar = 1 month (yearly view, highest level)

Choose hourly for troubleshooting; daily/monthly for trend analysis. Hourly
resolution is only available for periods of 31 days or less — for a longer
period the option is disabled and the view falls back to daily, since an
hourly chart over e.g. a full year would be thousands of bars.

### Chart Display

The chart shows:

- **X-axis:** Time periods
- **Y-axis:** Energy (kWh)
- **Grouped bars** (side by side, not stacked):
  - **Green:** Production or feed-in (`OUT`) — only shown when the meter
    has exported energy in the period. The label reads "Production" for a
    pure production meter and "Feed-in" for a bidirectional one.
  - **Grey:** Consumption (`IN`)
- **Tooltips:** Hover to see exact values
- **Summary cards** above the chart: total consumption, average and peak
  consumption per bar (with the peak card naming which bar it was), total
  production/feed-in (when present), and the number of bars shown

### Raw Readings Table

Below the chart (single meter only — not shown for a whole-ZEV total), the
**Raw Data by Day** table shows one row per day in the selected period — day,
consumption total, feed-in/production total (when the meter exports), and the
number of readings. Bars show each day's total relative to the largest total
for that direction in the selected period, so an outlier stands out without
reading every value. Long periods are paginated a month
(31 days) at a time.

**Download daily totals (CSV)** saves one row per day with readings for the
whole selected period, not just the page you are on: date, consumption,
feed-in/production and number of readings. Individual readings are not
included; for 15-minute values, use the
[analytics data](21-analytics-and-grafana.md) CSV.
In Excel, open the file with **Data → From Text/CSV**: a double-click may put
every value in one column.

Two flags can appear next to a day's date:

- **Zero consumption** — the day has an assignment holder but recorded no
  energy at all, which usually means a meter or import problem rather than
  genuinely nothing used. Only admins, managers and viewers see this flag:
  assignment holders are not shown to participants. Production meters never
  show it.
- **Negative total** — the day's consumption or feed-in total is below zero,
  which should not happen for a normal reading.

Click a date to open that day; several days can be open at once. An open day
shows an intraday chart and a readings table with one row per hour. For
15-minute data the table has one column per quarter-hour plus the hour's total
(Σ); an empty cell means no reading. The table lets you spot an individual
anomalous reading the aggregated chart may hide. If the meter records both
consumption and production/feed-in, the day's total for each is shown at the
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
| **Direction** | Consumption (IN) or production / feed-in (OUT) |
| **Held (kWh)** | The value that was held back |
| **Quality** | The stored condition and its meaning |
| **Current accepted reading** | The current accepted value for the same interval, or **No accepted reading**. An accepted `0.0000` is shown as zero, not as missing |
| **Delivery purpose** | Billing energy (`E88`) or information-only delivery (`C38`); quality is shown separately |
| **Source** | Delivery and document identities, where available, and when the delivery was created |
| **Recorded** | When OpenZEV created the held record; retained when a later delivery updates it |

Held values never count toward the accepted consumption, feed-in or billing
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

At the top, three cards summarize the selected period:

| Card | Meaning | Ideal |
| --- | --- | --- |
| 🟢 Complete | Metering points with a reading on every day in the period | High |
| 🟡 Partial | Points with at least one reading, but missing some days | Medium |
| 🔴 Missing | Points with no readings in the period at all | Zero |

**Coverage is day-level, not reading-level**: a metering point counts a day
as covered if it has *any* reading that day, regardless of the meter's
resolution or how many readings were expected. A meter that has never
received a single reading still appears here — as Missing at 0%.

Each card is also a filter: click one to narrow the table below to only that
severity, and click the active card again to clear the filter. The number's
color indicates severity; an outline marks the selected filter. Use **Tab** to
reach a card and **Enter** or **Space** to toggle it.

If the selection contains no metering points, use the **Metering Points** link
to inspect them. Managers can add points there; viewers can ask a manager to
add them. A point with no readings appears in the **Missing** group.

### Status Table

Below the summary cards, a table shows per-metering-point details. With at
least two rows in the filtered result, click a column header to sort. Status
sorts worst severity first; Missing Days sorts by total missing days, largest
first. Filtering down to one row hides the sort controls and preserves the
order for when the filter is cleared.

| Column | Shows |
| --- | --- |
| **Meter ID** | Equipment identifier — click it to jump to that meter's Chart tab with the same period |
| **Participant** | The most recent holder within the selected period — not necessarily today's holder, if the meter has since changed hands |
| **Data Completeness** | Percentage of days in the period with at least one reading |
| **Status** | 🟢 Complete, 🟡 Partial, 🔴 Missing |
| **Missing Days** | The number of missing days; click it to open a dialog with the missing date ranges and their duration |

The dialog identifies the meter and holder for the selected period. It shows
the first three gap ranges; click **And N more gaps** to reveal the rest.
**Go to imports** opens the **Import history** tab with the current period and
filters preserved. Managers can import a metering file covering the missing
dates; files may contain readings for several meters. Viewers can inspect import
history and ask a manager to import the data.

Two additional warnings can appear under a meter's status, independent of
its coverage:

- **Overlapping assignment windows** — the meter has two assignments that
  overlap in time, a data problem that needs fixing before its billing can
  be trusted. Reassign the affected meter to resolve it.
- **Unassigned readings** — some of the meter's readings fall on a day with
  no assignment holder at all. Those readings are not billed to anyone; see
  [Billing Impact of Data Quality Issues](#billing-impact-of-data-quality-issues).

### How Gaps Are Detected

A gap is a **calendar day** in the selected period with zero readings for
that metering point — detection does not look at hours, and does not
consider whether the meter had an assignment on that day (that's the
separate "unassigned readings" warning above, not a gap).

Example, for a metering point importing daily readings:

| Date | Status | Reason |
| --- | --- | --- |
| Jan 1–5 | ✓ Covered | At least one reading each day |
| Jan 6 | ✗ Gap | No reading at all that day |
| Jan 7–31 | ✓ Covered | At least one reading each day |

This period would show 96% data completeness (30 of 31 days) and a single
one-day gap on Jan 6.

## Data Quality Troubleshooting

### High percentage of "Missing" meters

**Causes:**
- Metering data not yet imported
- The meter has never received a reading (e.g. newly created, not yet wired
  into an import)
- Assignment validity period doesn't overlap billing period

**Fixes:**
1. Check **Metering Points** — is the meter defined and active?
2. Check [import status](05-metering-import.md) — were readings imported?
3. Review participant [validity dates](03-participant-management.md) — is the member active?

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

OpenZEV does not run general anomaly detection (no statistical outlier
scoring) — the Raw Readings Table flags a fixed set of known problem
patterns instead (zero consumption with an assignment holder, negative
totals or individual readings, duplicate timestamps; see
[Raw Readings Table](#raw-readings-table)), which won't catch every kind of
spike or drop. To investigate one that isn't flagged, review the raw
readings on the chart and confirm the value with the metering source.

## Billing Impact of Data Quality Issues

OpenZEV generates invoices even if some metering data is incomplete. The period
overview reports data quality with a severity indicator (green / yellow / red)
and coverage percentage, so you can see which metering points were incomplete
for the period.

Participants affected by incomplete data should be informed which meters were
affected and how billing was handled for those readings.

## Next Steps

- **Fix import issues:** [Metering Imports](05-metering-import.md)
- **Set metering point details:** [Metering Points](04-metering-points.md)
- **Configure tariffs:** [Tariff Configuration](07-tariff-configuration.md)
- **Generate invoices:** [Invoice Management](09-invoice-management.md)
