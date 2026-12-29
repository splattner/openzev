import { finiteDecimal, formatKwh } from './numbers'

/** Period-bucket Y axes match tooltip precision (up to two decimals). */
export const kwhTick = (value: number): string => formatKwh(value, { maxDecimals: 2 })

/** Hourly-profile Y axes match tooltip precision (up to four decimals). */
export const hourlyKwhTick = (value: number): string => formatKwh(value, { maxDecimals: 4 })

/** Hourly-profile tooltip (up to four decimals). */
export const hourlyKwhTooltipValue = (value: unknown): string =>
    formatKwh(finiteDecimal(value), { maxDecimals: 4, withUnit: true })

/** Dashboard KPI/table precision: up to two decimals. */
export const dashboardKwhStat = (value: number): string =>
    formatKwh(value, { maxDecimals: 2, withUnit: true })

/** `dashboardKwhStat` without the unit, for a `StatCard` that sets it apart. */
export const dashboardKwhFigure = (value: number): string => formatKwh(value, { maxDecimals: 2 })

/** Share (0-100, one decimal) of consumption covered by the ZEV; null when nothing was consumed. */
export const fromZevRate = (fromZevKwh: number, totalConsumedKwh: number): number | null =>
    totalConsumedKwh > 0 ? Math.round((fromZevKwh / totalConsumedKwh) * 1000) / 10 : null
