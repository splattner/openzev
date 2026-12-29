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

## Results near break-even

Use the unrounded annual net benefit for payback and ROI. A non-positive
benefit gives null payback. With zero investment ROI is null and positive
benefit gives zero payback. Serialize payback in years and ROI as decimal
strings with four places, NPV and cumulative cash flow with two places.
These fields have no fixed integer digit cap. For example, CHF 10,000
divided by CHF 0.01 per year gives `1000000.0000` years. Format the decimal
string directly for the payback figure. If a positive annual benefit rounds
to CHF 0.00, explain that payback uses the unrounded amount.
