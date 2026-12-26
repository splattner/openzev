# How Energy Allocation and Billing Work {#how-energy-allocation-and-billing-works}

## Key Principle: Fair Sharing

openZEV shares the available solar energy in proportion to each participant’s
consumption in the same reading interval. The grid supplies the rest.
An interval can be 15 minutes, 30 minutes, an hour or a day.

![Energy balance: how solar and grid energy reach the participants](screenshots/02c-energy-balance.png)

## Inputs for One Invoice

For each interval in the billing period, openZEV totals consumption (`IN`)
and production (`OUT`) from all relevant meters in the community. A meter
with no assignment in that interval still contributes to the totals.

For a personal meter, the reading goes to the participant whose assignment
covers the reading’s **Swiss calendar date**, including the first and last
days of the assignment. If no assignment covers that date, nobody is billed
for that reading. [Common-area consumption](#common-area-community-metering-points)
is shared. openZEV applies the community’s tariffs for the billing period.

## Timestamp-Level Allocation

At each moment $t$ (e.g., one hour), openZEV calculates:

### 1) Local Pool

The local pool is the smaller of production and consumption in the same interval.

$$L(t) = \min(P_z(t), C_z(t))$$

Where:
- $P_z(t)$ = total ZEV production at timestamp $t$
- $C_z(t)$ = total ZEV consumption at timestamp $t$
- $L(t)$ = local pool

### 2) Participant's Local Energy Share

A participant who uses 20% of the community’s electricity in an interval
receives 20% of the local pool, capped at their own consumption.

$$E_{local,p}(t) = \begin{cases}
\min\left(C_p(t),\; L(t) \cdot \frac{C_p(t)}{C_z(t)}\right) & \text{if } C_z(t) > 0 \\
0 & \text{if } C_z(t) = 0
\end{cases}$$

Where:
- $C_p(t)$ = participant consumption at time $t$
- $C_z(t)$ = total ZEV consumption at time $t$
- $E_{local,p}(t)$ = participant's local energy

### 3) Participant's Grid Energy

The grid supplies the rest of each participant’s consumption.

$$E_{grid,p}(t) = C_p(t) - E_{local,p}(t)$$

Production goes into the community pool. A participant who produces more
than they consume can still have a grid charge if the community as a whole
needs grid energy in that interval.

## Period Aggregation

Over a full billing period (e.g., calendar month), readings are summed:

- **Total period local energy:** Sum of $E_{local,p}(t)$ for all timestamps
- **Total period grid energy:** Sum of $E_{grid,p}(t)$ for all timestamps
- **Total period feed-in:** The participant's share of the surplus exported to the grid, summed across intervals

Example: Over January (744 hours)
- Alice accumulated: 168 kWh local + 98 kWh grid = 266 kWh total
- Bob accumulated: 240 kWh local + 147 kWh grid = 387 kWh total

## Tariff Application

Once energy is allocated, tariffs are applied per energy type:

| Energy Type | Tariff Applied | Price |
| --- | --- | --- |
| Local energy | Local tariff, for example HT/NT or fixed producer share | e.g., 0.10–0.12 CHF/kWh |
| Grid energy | Grid tariff (HT/NT by hour) | e.g., 0.18–0.28 CHF/kWh |
| Exported production | Feed-in rate or [percentage of the grid price](07-tariff-configuration.md#percentage-of-energy-tariff) | e.g., 0.08 CHF/kWh |

With a [fixed producer share](07-tariff-configuration.md#fixed-producer-share),
the local price starts at the reference feed-in price plus the producer’s share
times (grid price − reference feed-in price). Include add-ons if configured.
For each interval, openZEV applies the optional floor of zero, then the optional cap.
For this tariff, buyers pay and producers receive the same price before separate
charges. Invoice lines show the average weighted by
their own kWh, so two participants can see different averages.

**Continuing the example:**

Alice's charges (Jan, sample rates):
- Local energy: 168 kWh × 0.11 CHF/kWh (average HT/NT) = **CHF 18.48**
- Grid energy: 98 kWh × 0.23 CHF/kWh (average HT/NT) = **CHF 22.54**
- Feed-in credit (if any): 5 kWh × 0.08 CHF/kWh = **CHF −0.40**
- Fixed fee: CHF 50/month = **CHF 50.00**

**Invoice subtotal:** 18.48 + 22.54 − 0.40 + 50.00 = **CHF 90.62**

For a VAT-registered ZEV at 8.1%, the CHF 0.40 feed-in credit reduces the
amount Alice pays. Her VAT base covers the energy she consumed and the fee.

- **VAT base** = 18.48 + 22.54 + 50.00 = **CHF 91.02**
- **VAT** = 91.02 × 0.081 = **CHF 7.37** (rounded)
- **Invoice total** = 90.62 + 7.37 = **CHF 97.99** before any 5-Rappen rounding

## Fixed-Fee Behavior

For per-participant and shared [fees](07-tariff-configuration.md#fixed-fee-tariff),
one day of overlap between membership, the billing period and the tariff version
counts as a full month. Shared fees are split among eligible members.
For yearly fees, the monthly amount is one twelfth of the annual price.
Negative prices appear as credits.

| Fee applies to | Monthly tariff | Yearly tariff |
| --- | --- | --- |
| Each participant | `monthly_fee` | `yearly_fee` |
| Each metering point assigned during the billable part of the month | `per_metering_point_monthly_fee` | `per_metering_point_yearly_fee` |
| The whole community, split equally or by weight | `shared_monthly_fee` | `shared_yearly_fee` |

**Example:** ZEV with 3 participants, each with 1 meter

January, per participant:
- Monthly admin fee: CHF 50 → **CHF 50 each**
- Meter fee (1 meter each): CHF 5 → **CHF 5 each**
- Shared caretaker fee, CHF 90 for the community → **CHF 30 each**

So each January invoice carries CHF 85 of fixed fees, and the ZEV collects
3 × 50 + 3 × 5 + 90 = **CHF 255**.

Note the difference: a **monthly fee** of CHF 50 is CHF 50 *per participant*
(CHF 150 collected), while a **shared** fee of CHF 90 is CHF 90 for the
community however many members it has.

### Shared Fees and Changing Membership

openZEV recalculates the split **each month** for each tariff version.
If nobody is eligible, nobody pays that month's fee.

**Example — CHF 60/month shared, billed January to March:**

| | Jan | Feb | Mar | Total |
|---|---|---|---|---|
| Alice (whole period) | 20.00 | 20.00 | 20.00 | 60.00 |
| Bob (whole period) | 20.00 | 20.00 | 20.00 | 60.00 |
| Carol (joins Feb 1) | — | 20.00 | 20.00 | 40.00 |
| Dave (leaves Jan 31) | 20.00 | — | — | 20.00 |
| **Collected** | 60.00 | 60.00 | 60.00 | **180.00** |

Dave receives an invoice for January, his only month of membership, assuming his
participation has not been archived. The fee is divided three ways in each month,
with Carol replacing Dave from February.

If the amount does not divide evenly, each invoice rounds to the centime on its
own, so the community may collect a few centimes less or more: CHF 100 across 3
participants bills 33.33 each and collects CHF 99.99; across 6 it bills 16.67
each and collects CHF 100.02. See
[Rounding and VAT](#rounding-and-vat) below.

A shared fee can also be divided by **allocation weight** instead of per head —
see [Split key](07-tariff-configuration.md#how-a-shared-fee-is-split). The
monthly share is the fee multiplied by the participant’s weight and divided by
the sum of all eligible participants’ weights for that month.

## Common-Area (Community) Metering Points

A common-area meter measures shared consumption, for example in a stairwell,
lift, laundry room or shared heat pump.

For a [Community assignment](04-metering-points.md#shared-common-area-metering-points),
openZEV splits the meter's consumption into local and grid energy. It divides
each portion among eligible participants by
[allocation weight](03-participant-management.md#allocation-weight) and
applies the usual tariffs to each participant's share. The meter holder
pays their share like everyone else.

**Example — a 12 kWh common-area draw on one day, four participants:**

| Participant | Weight | Share | Billed |
| --- | --- | --- | --- |
| Alice | 1 | 12.5 % | 1.5 kWh |
| Bob | 1 | 12.5 % | 1.5 kWh |
| Carol | 2 | 25.0 % | 3.0 kWh |
| Dave | 4 | 50.0 % | 6.0 kWh |
| **Total** | **8** | **100 %** | **12 kWh** |

These kWh are added to each participant's own `total_local_kwh` /
`total_grid_kwh` totals, and their invoice lines carry a
**Gemeinschaftsanteil** (*Community share*) marker so the shared portion is
visible next to their personal consumption.

### Eligibility is checked per day

Community energy uses the reading's **date**, not the month. A participant who
joins on 16 February pays nothing towards common-area energy measured on
15 February, and a leaver's share stops on their leave date.

> **Metering-point fees are monthly.** The current status of the point is irrelevant.
> If assignments change, the last assignment to start among those overlapping the
> billable part of the month determines who pays the fee and whether it is shared.
> For energy, openZEV uses the Swiss date of the reading to determine eligibility
> and divides each interval’s kWh among the eligible participants.

### Production is shared symmetrically

If the community meter is a production or bidirectional meter, its output is
credited to eligible participants using the same weights and the same
eligibility rule as consumption.

### A meter can change mid-period

Allocation is resolved per reading, so a meter that is `Personal` in January
and `Community` from February bills correctly on both sides: the holder is
charged in full for January, and February is split. Nothing is lost and
nothing is billed twice.

## Rounding and VAT

**Precision:**
- Energy quantities: 4 decimals (0.0001 kWh), rounded half-up
- Unit prices: 5 decimals (e.g., 0.12345 CHF/kWh)
- Line amounts: openZEV rounds the total for each tariff and item type to the
  centime and distributes any rounding differences across price bands.
- The invoice subtotal is the sum of the lines.

**VAT** depends on the ZEV's [VAT treatment](02-zev-setup.md#vat-configuration).

- **VAT-registered** — openZEV adds VAT on the ZEV's supplies to the participant.
  Consumption, fees and taxable charges count towards the VAT base. Discounts
  on these supplies reduce it. Producer remuneration and
  [pass-through expenses](07-tariff-configuration.md#vat) stay outside it.
- **Not registered — fold VAT into prices** — grid energy, grid fees, levies
  and metering lines are grossed up by the rate; no VAT line
- **Not VAT-registered** — no VAT at all
- The rate is the one active on the invoice period's end date, from
  [Platform → Settings → VAT](14-admin-console.md#vat-settings)
- If no rate is active, VAT defaults to 0%

Personal and shared feed-in stay outside the participant's VAT base, even
when a negative export price creates a charge. Check your grid agreement
and producer VAT obligations with your accountant.

**Final total**

$$\text{Invoice Total} = \text{Subtotal} + \text{VAT} + \text{Rounding adjustment}$$

## Billing Flow Diagram

```mermaid
flowchart TD
  A[Start invoice generation] --> B[Load participant IN/OUT readings in period]
  B --> C[Load ZEV total IN/OUT per timestamp]
  C --> D[Load active tariffs + price bands]
  D --> E[For each consumption or production interval]
  E --> F[Compute local pool = min ZEV production, ZEV consumption]
  F --> G[Allocate participant local share proportionally]
  G --> H[Compute participant grid remainder]
  H --> I[Apply local/grid energy tariffs at timestamp]
  I --> J[Credit local sales and price exports at feed-in tariffs]
  J --> K[Apply fixed-fee tariffs by month / metering point rules]
  K --> P[Allocate additional charges by date]
  P --> L[Round amounts and distribute rounding differences across lines]
  L --> M[Apply VAT per the ZEV's VAT treatment]
  M --> Q[Apply optional final rounding]
  Q --> N[Create invoice + line items]
  N --> O[End]
```

Implementation reference: `backend/invoices/engine.py` (`generate_invoice`).

## Participant Trust & Verification

Check the invoice period, then compare the readings and tariffs with the invoice.

1. Local energy plus grid energy equals consumption. Check feed-in separately.
2. Prices match the applicable tariffs. A positive feed-in price gives a credit
   and a negative price gives a charge.
3. Line totals and VAT are rounded to centimes. The subtotal plus any separately
   listed VAT and rounding adjustment equals the invoice total.

## Why Timestamp-Level Allocation?

Two households can use the same amount in a month and pay different amounts.
With quarter-hour, half-hour or hourly readings, solar energy produced at noon can supply
appliances running then. It cannot cover use after sunset. Daily readings pool
the whole day, so even evening use can receive a share of midday production.

## Edge Cases

### Zero Community Consumption

When nobody consumes energy, the local pool is zero. All production goes
to the grid and is settled at the feed-in tariff.

### Partial Metering

If a participant's meter is missing readings in a period:
- Nothing is estimated — the missing intervals count as no energy
- The period's readiness check on **Overview** flags the gap before you generate
- Import the missing data, then regenerate the (draft) invoice

### Meter Replacement

Assignment dates include both endpoints. If the new meter starts on
1 February, set **Valid To** on the old assignment to 31 January and
**Valid From** on the new one to 1 February.

## Worked Example With Two One-Hour Intervals {#worked-example-two-timestamp-period}

| Interval | Production | Consumption | Local pool | Alice (local + grid) | Bob (local + grid) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Morning | 10 kWh | 20 kWh | 10 kWh | 4 + 4 kWh | 6 + 6 kWh |
| Afternoon | 30 kWh | 12 kWh | 12 kWh | 6 + 0 kWh | 6 + 0 kWh |
| **Total** | **40 kWh** | **32 kWh** | **22 kWh** | **10 + 4 kWh** | **12 + 6 kWh** |

In the afternoon, the community exports the remaining 18 kWh. Participants
pay for only the 12 kWh they consume.

At CHF 0.10/kWh for local energy and CHF 0.30/kWh for grid energy,
Alice pays 10 × 0.10 + 4 × 0.30 = **CHF 2.20** for energy.
