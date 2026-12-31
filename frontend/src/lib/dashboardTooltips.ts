import { finiteDecimal, formatKwh, formatPercent } from './numbers'

/** Tooltip entry of an energy mix chart: its share line in percent, its stacked energy in kWh. */
export function formatEnergyMixTooltip(value: unknown, name: string, isShare: boolean): [string, string] {
    const figure = finiteDecimal(value)
    return [isShare ? formatPercent(figure) : formatKwh(figure, { maxDecimals: 2, withUnit: true }), name]
}
