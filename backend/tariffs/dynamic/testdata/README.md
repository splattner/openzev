# Dynamic tariff fixtures

Real responses, captured live on 2026-09-11 unless the table gives another date, plus
synthetic files for the shapes a single real day does not contain.

## Captured

| File | Endpoint | What it is |
|---|---|---|
| `groupe_e_v2_day.json` | `https://api.tariffs.groupe-e.ch/v2/tariffs` | One day of the `vario` product: 96 quarter-hours carrying `grid` and `integrated`. Timestamps are local Swiss time with offset. **22 of the 96 `grid` values are negative** (min `-0.0543`) — that is the fixture's whole point, negative grid-usage prices are how a dynamic tariff steers consumption into the solar peak, and no synthetic file would be believed. |
| `bfe_rmp_quarterly.csv` | `https://www.bfe-ogd.ch/ogd60_rmp_quartalspreise.csv` | Full published history (2023-Q3 onward) of the BFE reference market price, quarterly, per technology. Captured 2026-09-14; re-takeable any time, BFE keeps the whole series. |
| `bfe_rmp_monthly.csv` | `https://www.bfe-ogd.ch/ogd60_rmp_monatspreise.csv` | Same series, monthly. Captured 2026-09-14. |

The Groupe E capture is re-takeable for roughly nine months, after which the operator
drops it too.

## Synthetic

Use generated feed-in prices. [BKW's API terms](https://api.bkw.ch/api/dyntariffs/swagger/v1/swagger.json)
require authorisation for reproduction or disclosure. Historical API observations are
documented in the [feed-in premium spec](../../../../docs/specs/2026-11-feed-in-spot-premium.md) §5.2.

Run the synthetic 2027 rehearsal from the backend directory with Python 3.11+
and the Europe/Zurich time zone database. No application setup is needed.

```sh
python -m tariffs.dynamic.testdata.market_prices
```

The rehearsal checks coverage and exact CHF/MWh conversion in memory.
It accepts no files, makes no requests and stores nothing. Expect 8,636,
8,736, 8,832 and 8,836 intervals, including 92 on 28 March and 100 on
31 October. Official units and precision still need confirmation.

| File | Shape |
|---|---|
| `market_prices.py` | `synthetic_quarter` produces decoded 15-minute intervals with invented signed and zero prices for each Zurich quarter of 2027. |
| `feed_in.py` | `feed_in_day` generates 96 quarter-hours in UTC for one Zurich day. The hourly variant repeats each price four times. The quarter-hourly variant changes every interval and crosses zero. |
| `vse_v1_multi_unit.json` | One component carrying `CHF_kWh` *and* `CHF_m` in the same interval — the reason the component is an array at all, and the case that makes reading `[0]` wrong |
| `vse_v1_gap.json` | A day with intervals missing in the middle |
| `vse_v1_dst_spring.json` | The spring-forward day: 92 intervals, not 96 — `01:45+01:00` is followed by `03:00+02:00` |
| `vse_v1_dst_autumn.json` | The fall-back day: 100 intervals, with `02:00`–`03:00` appearing twice under different offsets |
| `vse_v1_empty.json` | `{"publication_timestamp": "", "prices": []}` — what Groupe E answers with HTTP 200 for a range it has no data for |
| `vse_v2_grid.json` | A v2 (2027) payload, where the component is an object rather than an array — the parser must refuse it by name rather than misread it |
