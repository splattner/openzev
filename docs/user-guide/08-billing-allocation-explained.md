# How Energy Allocation and Billing Work {#how-energy-allocation-and-billing-works}

## Key Principle: Fair Sharing

For each 15-minute or hourly interval, OpenZEV shares the available solar energy
in proportion to each participant’s consumption. The grid supplies the rest.
The timing matters even when two households use the same monthly total.

## Inputs for One Invoice

OpenZEV uses the participant’s consumption (`IN`) and production (`OUT`)
readings, the ZEV’s active tariffs and the community totals for each interval.
The totals include **all meters in the ZEV**, even those without a current
assignment.

## Timestamp-Level Allocation

At each moment $t$ (e.g., one hour), OpenZEV calculates:

### 1) Local Pool

The local pool is the smaller of production and consumption in the same interval.

$$L(t) = \min(P_z(t), C_z(t))$$

Where:
- $P_z(t)$ = total ZEV production at timestamp $t$
- $C_z(t)$ = total ZEV consumption at timestamp $t$
- $L(t)$ = local pool

### Example: Local Pool Calculation

| Production | Consumption | Local pool | Grid exchange |
| ---: | ---: | ---: | --- |
| 15 kWh | 25 kWh | 15 kWh | Import 10 kWh |
| 30 kWh | 20 kWh | 20 kWh | Export 10 kWh |

### 2) Participant's Local Energy Share

A participant who uses 20% of the community’s energy in an interval gets 20% of its local pool.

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

## Worked Example

In the hour starting at 14:00, the community uses 25 kWh and produces 15 kWh.
Alice uses 40% of the total, so she receives 40% of the 15 kWh local pool.

| Participant | Consumption | Share | Local energy | Grid energy |
| --- | ---: | ---: | ---: | ---: |
| Alice | 10 kWh | 40% | 6 kWh | 4 kWh |
| Bob | 15 kWh | 60% | 9 kWh | 6 kWh |
| **Total** | **25 kWh** | **100%** | **15 kWh** | **10 kWh** |

## Period Aggregation

Over a full billing period (e.g., calendar month), readings are summed:

- **Total period local energy:** Sum of $E_{local,p}(t)$ for all timestamps
- **Total period grid energy:** Sum of $E_{grid,p}(t)$ for all timestamps
- **Total period feed-in:** Sum of any participant production (`OUT` readings)

Example: Over January (744 hours)
- Alice accumulated: 168 kWh local + 98 kWh grid = 266 kWh total
- Bob accumulated: 240 kWh local + 147 kWh grid = 387 kWh total

## Tariff Application

Once energy is allocated, tariffs are applied per energy type:

| Energy Type | Tariff Applied | Price |
| --- | --- | --- |
| Local energy | Local tariff (HT/NT by hour) | e.g., 0.10–0.12 CHF/kWh |
| Grid energy | Grid tariff (HT/NT by hour) | e.g., 0.18–0.28 CHF/kWh |
| Feed-in production | Feed-in tariff | e.g., 0.08 CHF/kWh |

**Continuing the example:**

Alice's charges (Jan, sample rates):
- Local energy: 168 kWh × 0.11 CHF/kWh (average HT/NT) = **CHF 18.48**
- Grid energy: 98 kWh × 0.23 CHF/kWh (average HT/NT) = **CHF 22.54**
- Feed-in credit (if any): 5 kWh × 0.08 CHF/kWh = **CHF −0.40**
- Fixed fee: CHF 50/month = **CHF 50.00**

**Invoice subtotal:** 18.48 + 22.54 − 0.40 + 50.00 = **CHF 90.62**

If the ZEV is VAT-registered (8.1%):
- VAT: 90.62 × 0.081 = **CHF 7.34** (rounded)
- **Invoice total:** CHF 97.96

## Fixed-Fee Behavior

OpenZEV applies fixed fees for each month that overlaps the billing period.
For yearly fees, the monthly amount is one twelfth of the annual price.
Negative prices appear as credits.

| Fee applies to | Monthly tariff | Yearly tariff |
| --- | --- | --- |
| Each participant | `monthly_fee` | `yearly_fee` |
| Each active metering point | `per_metering_point_monthly_fee` | `per_metering_point_yearly_fee` |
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

A shared fee is divided **per month**, so the split follows membership as it
changes. Each participant is charged only for the months they were a member,
and each month's amount is collected exactly once.

**Example — CHF 60/month shared, billed January to March:**

| | Jan | Feb | Mar | Total |
|---|---|---|---|---|
| Alice (whole period) | 20.00 | 20.00 | 20.00 | 60.00 |
| Bob (whole period) | 20.00 | 20.00 | 20.00 | 60.00 |
| Carol (joins Feb 1) | — | 20.00 | 20.00 | 40.00 |
| Dave (leaves Jan 31) | 20.00 | — | — | 20.00 |
| **Collected** | 60.00 | 60.00 | 60.00 | **180.00** |

Dave still receives an invoice for the period — anyone active at any point in it
does — and pays for the single month he was a member of. January is divided
three ways because Dave was there; February and March are divided three ways
because Carol has replaced him.

If the amount does not divide evenly, each invoice rounds to the centime on its
own, so the community may collect a few centimes less or more: CHF 100 across 3
participants bills 33.33 each and collects CHF 99.99; across 6 it bills 16.67
each and collects CHF 100.02. See
[Rounding and VAT](#rounding-and-vat) below.

A shared fee can also be divided by **allocation weight** instead of per head —
see [Split key](07-tariff-configuration.md#how-a-shared-fee-is-split). The
month-by-month logic above is identical; only the denominator changes.

## Common-Area (Community) Metering Points

Everything above attributes each reading to **one** participant: whoever held
the meter at that moment. A common-area meter — stairwell, lift, laundry,
shared heat pump — measures energy nobody uses alone.

Marking an assignment as
[Community](04-metering-points.md#shared-common-area-metering-points) changes
how those readings are billed:

1. **Price once.** The meter's reading is split into local and grid energy
   against the community pool, and priced with the ordinary tariffs — exactly
   the same arithmetic as any other meter. Nothing special happens here.
2. **Allocate second.** The resulting kWh and francs are then divided between
   every eligible participant by their
   [allocation weight](03-participant-management.md#allocation-weight).

The holder of record gets no special treatment: they pay their weighted share
like everybody else.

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

> **Fees work per month, energy per day.** A per-metering-point fee on a
> community meter is a monthly charge, so anyone who was a member for *any*
> part of the month shares it. Community *energy* is date-accurate. This is the
> same distinction that already applies to personal fees versus personal
> energy.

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
- Line item totals: Rounded to 2 decimals (CHF 0.01)
- Invoice subtotal: Rounded to 2 decimals

**VAT** depends on the ZEV's [VAT treatment](02-zev-setup.md#vat-configuration):
- **VAT-registered** — VAT is added on top of the subtotal as its own line
- **Not registered — fold VAT into prices** — grid energy, grid fees, levies
  and metering lines are grossed up by the rate; no VAT line
- **Not VAT-registered** — no VAT at all
- The rate is the one active on the invoice period's end date, from
  [Platform → Settings → VAT](14-admin-console.md#vat-settings)
- If no rate is active, VAT defaults to 0%

**Final total:**
$$\text{Invoice Total} = \text{Subtotal} + \text{VAT}$$

## Billing Flow Diagram

```mermaid
flowchart TD
  A[Start invoice generation] --> B[Load participant IN/OUT readings in period]
  B --> C[Load ZEV total IN/OUT per timestamp]
  C --> D[Load active tariffs + price bands]
  D --> E[For each participant IN reading timestamp]
  E --> F[Compute local pool = min ZEV production, ZEV consumption]
  F --> G[Allocate participant local share proportionally]
  G --> H[Compute participant grid remainder]
  H --> I[Apply local/grid energy tariffs at timestamp]
  I --> J[Apply feed-in tariffs to participant OUT readings]
  J --> K[Apply fixed-fee tariffs by month / metering point rules]
  K --> L[Round item totals + subtotal]
  L --> M[Apply VAT per the ZEV's VAT treatment]
  M --> N[Create invoice + line items]
  N --> O[End]
```

Implementation reference: `backend/invoices/engine.py` (`generate_invoice`).

## Participant Trust & Verification

Check the invoice period, then compare the readings and tariffs with the invoice.

1. Local energy plus grid energy equals consumption. Check feed-in separately.
2. Prices match the applicable tariffs. Credits reduce the amount due.
3. Amounts are rounded to centimes. The subtotal plus any separately listed VAT
   equals the invoice total.

## Why Timestamp-Level Allocation?

Two households can consume the same amount in a month and pay different
amounts. A household that runs its appliances at noon can use solar energy
produced then. A household that runs them after sunset draws from the grid.

## Edge Cases

### Zero Community Consumption

When nobody consumes energy, the local pool is zero. All production goes
to the grid.

### Partial Metering

If a participant's meter is missing readings in a period:
- Nothing is estimated — the missing intervals count as no energy
- The period's readiness check on **Overview** flags the gap before you generate
- Import the missing data, then regenerate the (draft) invoice

### Meter Replacement

Assignment dates include both endpoints. If the new meter starts on
1 February, set **Valid To** on the old assignment to 31 January and
**Valid From** on the new one to 1 February.

## Worked Example: Two-Timestamp Period

These two one-hour intervals show how the same households draw from the
grid in the morning and use only local energy in the afternoon.

| Interval | Production | Consumption | Local pool | Alice (local + grid) | Bob (local + grid) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Morning | 10 kWh | 20 kWh | 10 kWh | 4 + 4 kWh | 6 + 6 kWh |
| Afternoon | 30 kWh | 12 kWh | 12 kWh | 6 + 0 kWh | 6 + 0 kWh |
| **Total** | **40 kWh** | **32 kWh** | **22 kWh** | **10 + 4 kWh** | **12 + 6 kWh** |

At CHF 0.10/kWh for local energy and CHF 0.30/kWh for grid energy,
Alice pays 10 × 0.10 + 4 × 0.30 = **CHF 2.20** for energy.
