import { formatKwh, formatPercent } from './numbers'

/** Tooltip entry of an energy mix chart: its share line in percent, its stacked energy in kWh. */
export function formatEnergyMixTooltip(value: unknown, name: string, isShare: boolean): [string, string] {
    return [isShare ? formatPercent(Number(value)) : `${formatKwh(Number(value), { maxDecimals: 2 })} kWh`, name]
}
