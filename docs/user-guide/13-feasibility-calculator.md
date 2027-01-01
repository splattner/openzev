# vZEV Feasibility Calculator

Estimate the costs and savings of a proposed vZEV and see how they split
between producers and consumers. You can start without meter readings.
The calculator leaves your ZEV unchanged.

![Feasibility calculator with inputs and results](screenshots/18-feasibility-calculator.png)

## Who can use it and how to open it

- Available in the sidebar to **admins**, **managers** and **viewers**.
- Open **Feasibility** in the sidebar. You can enter a scenario without loading an existing ZEV.
- It is **off by default**. If the sidebar has no entry, an admin turns it on
  under **Platform → Settings → Functions**
  (`feasibility_calculator_enabled`).

## What it compares against (the baseline)

The baseline assumes producers sell all their output to the grid at the
feed-in tariff and consumers buy all their electricity at retail prices.
Savings, payback, return on investment (ROI) and net present value (NPV)
compare your vZEV with that baseline.

## Entering your scenario

### System & energy

- **Aggregate** — one total for the whole community:
  - **Annual PV production** — enter kWh directly, or switch to **from kWp** and enter the system size and a specific yield (roughly 850–1050 kWh/kWp/year in Switzerland, depending on orientation and location).
  - **Annual consumption** — the total across all participants.
- **Participants** — enter zero if a member only produces or only consumes energy. A blank amount in a named row stops the calculation.
  - Clearing the last name restores the previous community totals and choice of kWh or kWp.
  - Duplicate names are numbered in entry order. The numbers stay with their rows when you sort the table.
- **Self-consumption rate** — the share of production consumed on-site at the same time it is produced. This is the single biggest driver of the result; a typical range is 30–70%. Prefill can measure it from real data — see below.

### Tariffs

All prices are in CHF/kWh.

| Field | Meaning |
| --- | --- |
| **Retail price, all-in** | What a consumer pays the grid: energy + grid fees + levies |
| **Feed-in tariff** | What the grid pays for exported surplus energy |
| **Internal energy price** | What consumers pay the producer for local energy inside the vZEV |

Enter the internal energy price in **CHF/kWh** or as a **% of retail**.
With a positive retail price, switching modes preserves the effective price
apart from rounding. If retail is zero, check the value after switching.
The vZEV charges no separate grid fee for local energy.

### Costs & assumptions

- **Annual operating cost** — metering service, administration, platform.
- **Setup cost** — the one-time metering/admin cost to form the vZEV.
- **Horizon (years)** and **Discount rate (%)** — used to compute the NPV.

## Prefill from a ZEV

Prefill requires access to a ZEV. Loading it replaces the participant rows in your scenario.

- **Participants** — the calculator projects annual production and consumption from each active member’s readings. The load message counts members who received default estimates because they had no readings.
- **Self-consumption rate** — the calculator confirms the rate when it can derive it from readings.
- **Tariffs** — retail includes grid fees and levies. Local and feed-in estimates include energy prices based on a percentage of the grid price.

Dynamic tariffs use the tariff overview’s time-weighted average of priced
intervals. Fixed-share pricing uses today’s average only if the full day
is priced. Check whether these prices suit your annual estimate.

Daily totals cannot show when production and consumption overlap.
If a price or the self-consumption rate is unavailable, the calculator keeps
your setting. A retained internal price percentage follows the updated retail
price. If the ZEV supplies an internal price, even zero, the calculator
switches to CHF/kWh.

For negative prices or prices of 1,000 CHF/kWh or more, the calculator
hides results until you adjust the planning value or percentage.

## Reading the results

### Headline figures

| Figure | Meaning |
| --- | --- |
| **Annual net benefit** | The yearly value the vZEV creates, after operating costs |
| **Payback** | Years for the net benefit to recover the setup cost |
| **ROI** | Annual net benefit ÷ setup cost |
| **NPV** | Discounted value over the horizon, net of the setup cost |
| **Self-consumed** | kWh produced and used locally |
| **Autarky** | Share of consumption covered by local energy |

### Who benefits

Splits the annual value between **consumers** (what they save versus buying from the grid) and **producers** (what they earn extra versus feeding surplus into the grid). Each member's local contribution follows their share of community production, and their draw from the pool follows their share of community consumption.

### Energy flow

The chart requires at least one named row with production or consumption above zero.
It shows how much local energy is used or exported and how much is drawn from the grid.

### Charts

- **Self-consumption sensitivity** — see how annual net benefit changes when self-consumption differs from your estimate. The chart marks your scenario and, when reachable, the estimated rate needed to cover annual operating costs, excluding setup costs.
- **Internal price fairness** — how the value splits between producer and consumers as the internal energy price moves, with a recommended range and an "equal split" marker. The equal split is not necessarily fair: the producer alone carries the setup cost and operating responsibility, so the recommended range ensures the producer's gain also covers their share of the running costs.
- **Cumulative cashflow** — the running balance over the horizon, starting negative from the setup cost and crossing zero at payback.

## Good to know

- Everything here is a **planning estimate**, not a billed figure. The calculator changes nothing in your ZEV.
- The internal energy price only *redistributes* the benefit between producer and consumers — it does not change the total value the vZEV creates.
- The NPV assumes a constant annual benefit across the horizon (it does not model PV degradation or tariff escalation).
- Prefill approximates high/low (HT/NT) tariffs with a representative rate and treats the internal price as energy-only, so review the prefilled values before relying on them.

## Related

- [Tariff Configuration](07-tariff-configuration.md) — the tariffs prefill reads from
- [How Energy Allocation and Billing Work](08-billing-allocation-explained.md) — the self-consumption model the calculator mirrors
- [Glossary](15-glossary.md) — terms such as vZEV, self-consumption, and autarky
