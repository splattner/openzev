# Analytics Data and Grafana

!!! warning "Beta"
    Columns, query limits, token setup and the example dashboard may change.
    Check the release notes when upgrading and report issues on the
    [issue tracker](https://github.com/splattner/openzev/issues/1058).

Use the read-only **analytics series** endpoint to connect Grafana, a
spreadsheet or a script. openZEV applies your permissions and splits
meter readings into local energy, grid energy and feed-in. [Direct database
connections](#grafana-on-the-database-not-supported) are unsupported.

## What the data looks like

Each row covers one time interval and direction, grouped by metering point,
participant or ZEV.

| Column | Meaning |
| --- | --- |
| `bucket_start` | Start of the bucket, Swiss time with offset (`2026-06-10T12:00:00+02:00`) |
| `metering_point` | Meter id (only when grouped by metering point) |
| `participant`, `participant_id` | Who the energy is attributed to |
| `direction` | `in` is consumption, `out` is production |
| `total_kwh` | Energy in the bucket |
| `local_kwh` | `in`: covered by the community's own production. `out`: used inside the community |
| `grid_kwh` | `in` only: drawn from the grid |
| `feed_in_kwh` | `out` only: exported to the grid |
| `source` | `metering` |

Hourly consumption in JSON grouped by participant or ZEV also includes
`hourly_load_coverage`. For hourly mean load, use only `complete` rows.
`partial` flags incomplete or overlapping intervals. For daily totals,
request daily or coarser buckets. A meter missing entirely can still understate load.

Days, weeks, months and years follow the Swiss calendar, so the days the clocks
change are 23 or 25 hours long. A meter shared by the whole community (a common-area
meter allocated by weight) is split across the participants by weight, exactly as on
the invoices.

## Who sees what

- **Administrators, managers and viewers** of a ZEV see every row of that ZEV.
- **Participants** see only their own rows. A share of a meter that belongs to a
  neighbour is included in their consumption, but the meter is not named.
- **ZEV-wide totals** (`group_by=zev`) are available to participants only
  when the community meets the privacy threshold every day in the range.
  This prevents a household in a two-member community from inferring its
  neighbour’s consumption by subtraction.

The default threshold is five participants. Admins can adjust it under
**Platform → Settings → Security → Analytics privacy**. An empty setting
uses `ANALYTICS_MIN_PARTICIPANTS_FOR_ZEV_AGGREGATE`. The minimum is three.

Data from your own system behind the meter (see [Your Own Energy Data](20-energy-data.md))
is not part of the dataset.

## Limits

- `insufficient_resolution` (422) means the time step is shorter than a
  reading. Choose a longer step, such as a day for daily readings.
- `inconsistent_readings` (422) means the split is unreliable. Check negative
  values and assignments. All meters must use the same interval on a Swiss
  calendar day. Daily readings must also start at the same instant.

Numbers are computed when you ask, so a request is bounded:

| Granularity | Longest range |
| --- | --- |
| 15 minutes | 14 days |
| hour | 100 days |
| day | 400 days |
| week, month, year | 10 years |

By default, openZEV refuses requests that cover more than 300,000 readings
in the ZEV or return more than 200,000 rows. At 15-minute intervals, 25 meters
with one reading per interval reach the first limit in about four months.
If you reach either limit, request shorter date ranges even for monthly or yearly charts.

## Reading the data with your account or an API key

Use your normal sign-in or an [API key](16-api-keys.md) (a read-only one is enough):

```bash
curl -H "Authorization: Api-Key ozv_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?zev=<zev-id>&from=2026-01-01&to=2026-12-31&granularity=month&group_by=zev&direction=in"
```

Add `&format=csv` for a CSV file, for example to open in a spreadsheet.

| Parameter | Values |
| --- | --- |
| `zev` | the ZEV id (see `GET /api/v1/zev/zevs/`) |
| `from`, `to` | first and last day, `YYYY-MM-DD` |
| `granularity` | `15min`, `hour`, `day` (default), `week`, `month`, `year` |
| `group_by` | `metering_point` (default), `participant`, `zev` |
| `direction` | `in` or `out`; both when omitted |
| `participant`, `metering_point` | only these rows (ids) |

## Analytics tokens

When privileged MFA starts, replace tokens for a whole community or another
participant after signing in with two factors. Update the token in your dashboard.
A token for your own active participation keeps working. Resetting factors
revokes analytics tokens issued after two-factor sign-in.

An API key carries your whole account. For a tool that only needs to draw charts,
create an **analytics token** instead. It can read this one endpoint for one ZEV (or
one participant of it) and nothing else, expires, and can be revoked on its own.

![Tokens & keys tab with an analytics token](screenshots/16c-account-api-keys.png)

An administrator first switches on **Platform → Settings → Functions → analytics
tokens**, because a token lets data leave openZEV for wherever the tool runs.

Open **Account → Tokens & keys → New analytics token**, give it a name,
choose what it may read (a whole community you can view, or only your own data in it)
and an expiry. Administrators can choose any community. The token is shown **once**:

```text
oza_3f9a1c04b7e2_kR8vN2pQ...
```

Copy it now; openZEV keeps only a hash. Use it as a bearer token:

```bash
curl -H "Authorization: Bearer oza_3f9a1c04b7e2_kR8vN2pQ..." \
  "https://your-openzev.example.com/api/v1/analytics/series/?from=2026-06-01&to=2026-06-30"
```

The token identifies its ZEV, so you can omit the `zev` parameter.
List and revoke your own tokens under **Account → Tokens & keys** or via
`GET /api/v1/analytics/tokens/` and `DELETE /api/v1/analytics/tokens/<id>/`.
Admins can list and revoke all tokens. Creation and revocation appear in
the audit log. A token stops working when its creator loses the required
community or participant access.

## Grafana

1. Install the [Infinity datasource](https://grafana.com/grafana/plugins/yesoreyeram-infinity-datasource/)
   (`GF_INSTALL_PLUGINS=yesoreyeram-infinity-datasource`).
2. Create an analytics token as above.
3. Add the datasource. Either provision it from
   [`deploy/grafana/provisioning/datasources/openzev.yaml`](https://github.com/splattner/openzev/blob/main/deploy/grafana/provisioning/datasources/openzev.yaml)
   (set `OPENZEV_URL` and `OPENZEV_ANALYTICS_TOKEN` in Grafana's environment), or in the
   UI: authentication **Bearer token**, and your openZEV address under **Allowed hosts**.
4. Import the example dashboard
   [`deploy/grafana/dashboards/openzev-analytics.json`](https://github.com/splattner/openzev/blob/main/deploy/grafana/dashboards/openzev-analytics.json)
   and set its `baseUrl` variable to your address, or provision the whole
   `deploy/grafana/` folder.

The monthly charts for self-sufficiency and consumption per participant follow the
dashboard range. The hourly chart compares local and grid energy over the **last 7 days**.
If you set both dates explicitly, all three charts use that range. The [hourly limit](#limits)
is **100 days**, including both dates.

To update an imported dashboard, set the hourly panel's **Query options → Relative time**
to `7d`. For a provisioned dashboard, add `"timeFrom": "7d"` to panel 3 in the source JSON.

For your own panels, use query type **JSON**, source **URL** and **Root selector** `results`.
Query `https://your-openzev.example.com/api/v1/analytics/series/` with
`from` = `${__from:date:YYYY-MM-DD}`, `to` = `${__to:date:YYYY-MM-DD}`, plus
`granularity`, `group_by` and `direction`. Grafana formats dates in your browser's time
zone. openZEV reads them as Swiss dates.

Map `bucket_start` as a **Timestamp** column and the kWh columns as **Number** columns.
For one line per participant, apply *Partition by values* to `participant`.

### Grafana on the database (not supported)

Direct PostgreSQL access bypasses openZEV’s community permissions.
The API also calculates the local/grid split and groups readings by the
Swiss calendar. Use the analytics endpoint for both.

## Privacy

Every chart request sends your data to the tool that asks. For Grafana that is your own
server or Grafana Cloud — check where yours runs before connecting a ZEV with other
people's consumption in it.
