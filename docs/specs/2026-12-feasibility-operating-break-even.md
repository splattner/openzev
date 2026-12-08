# Feasibility operating break-even

- Spec ID: SPEC-2026-feasibility-operating-break-even
- Status: Completed
- Scope: Minor
- Type: Change
- Created: 2026-12-08
- Impacted areas: backend, frontend, docs

For self-consumption rate `r` in `[0, 1]`, annual operating net benefit is
`min(r × P, C) × M − O`. Here `P` and `C` are annual production and consumption,
`M` is retail minus feed-in price, and `O` is annual operating cost.

1. With zero operating cost, return zero as the first break-even rate, even with a negative margin.
2. With positive cost, return no rate if `min(P, C) × M < O`.
3. Otherwise compute `O / (P × M)` using Decimal. If maximum benefit equals cost, the first zero is at `min(1, C/P)`.

With 10,000 kWh production, 300 kWh consumption, a CHF 1/kWh margin and
CHF 200 operating costs, break-even is 2%. Consumption saturates at 3%.

The API returns `break_even_self_consumption_rate` as a four-decimal string
or `null`. The chart places the marker at the returned rate and labels it
with up to two decimal places in percent. Its 5% sample intervals can make
the plotted curve cross zero away from the marker.
