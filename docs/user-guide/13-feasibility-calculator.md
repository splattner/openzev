# vZEV Feasibility Calculator

Estimate the costs and savings of a proposed vZEV and see how they split
between producers and consumers. You can start without meter readings.
The calculator leaves your ZEV unchanged.

![Feasibility calculator with inputs and results](screenshots/18-feasibility-calculator.png)

## Who can use it and how to open it

- Available in the sidebar to **admins**, **managers** and **viewers**.
- Open **Feasibility** in the sidebar. It works standalone — you do not need an existing ZEV to use it.
- It is **off by default**. If the sidebar has no entry, an admin turns it on
  under **Platform → Settings → Functions**
  (`feasibility_calculator_enabled`).

If availability cannot be checked, choose **Retry**. A disabled message means
the calculator is turned off on this instance.

## What it compares against (the baseline)

The baseline assumes producers sell all their output to the grid at the
feed-in tariff and consumers buy all their electricity at retail prices.
Savings, payback, return on investment (ROI) and net present value (NPV)
compare your vZEV with that baseline.

## Entering your scenario

On wide screens, inputs sit to the left of the results. On narrow screens,
results follow the inputs. The three input sections are described below, and
results update live as you type.

### System & energy

A toggle at the top switches between **Aggregate** and **Participants**.

- **Aggregate** — one total for the whole community:
  - **Annual PV production** — enter kWh directly, or switch to **from kWp** and enter the system size and a specific yield (roughly 850–1050 kWh/kWp/year in Switzerland, depending on orientation and location).
  - **Annual consumption** — the total across all participants.
- **Participants** — add a named row for each producer, consumer, or prosumer (a member with both) you want to include. The scenario totals use only the named rows, and the results show a breakdown by member.
- **Self-consumption rate** — the share of production consumed on-site at the same time it is produced. This is the single biggest driver of the result; a typical range is 30–70%. Prefill can measure it from real data — see below.

### Tariffs

All prices are in CHF/kWh.

| Field | Meaning |
| --- | --- |
| **Retail price, all-in** | What a consumer pays the grid: energy + grid fees + levies |
| **Feed-in tariff** | What the grid pays for exported surplus energy |
| **Internal energy price** | What consumers pay the producer for local energy inside the vZEV |

The internal energy price can be entered as **CHF/kWh** or as a **% of retail** ("local = 60% of Netzstrom"). Switching between the two modes keeps the effective price the same. Within a vZEV, local energy is priced as energy only — there is no separate internal grid fee.

### Costs & assumptions

- **Annual operating cost** — metering service, administration, platform.
- **Setup cost** — the one-time metering/admin cost to form the vZEV.
- **Horizon (years)** and **Discount rate (%)** — used to compute the NPV.

## Prefill from a real ZEV

Select a ZEV you can view under **Prefill from a real ZEV** and click **Load**. Check these estimates before relying on the results.

- **Participants** — one row per active member, with production and consumption extrapolated from whatever metering history exists. Members with no readings yet are flagged and get a rough default.
- **Self-consumption rate** — the calculator confirms the rate when it can derive it from readings.
- **Tariffs** — from the ZEV's currently active tariffs: retail as the full all-in price (energy + grid fees + levies, including percentage-based levies), the feed-in tariff, and the internal price (including local prices configured as a percentage of the grid price).

For fixed-share pricing, the internal price is today’s time average when
the full day is available. Check the date and price before using it as an
annual estimate. If a price is negative, the calculator hides the previous
results. Enter a non-negative planning value to continue. This does not
change your tariff or invoices.

Anything it cannot determine keeps the calculator's own default, so you can fill it in yourself.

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

A Sankey diagram showing where the energy goes: producers → total local production → self-consumed versus exported, and grid import → consumers. Shown in Participants mode.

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
