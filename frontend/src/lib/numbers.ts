/** Decimal formatting (`de-CH`, no thousands grouping). */
export function formatNumber(
    value: number,
    { maxDecimals = 2, minDecimals }: { maxDecimals?: number; minDecimals?: number } = {},
): string {
    return new Intl.NumberFormat('de-CH', {
        minimumFractionDigits: minDecimals ?? 0,
        maximumFractionDigits: Math.max(maxDecimals, minDecimals ?? 0),
        useGrouping: false,
    }).format(value)
}

type DecimalValue = number | string | null | undefined

/** Keep missing or blank readings distinct from real zeroes. */
export function finiteDecimal(value: unknown): number | null {
    if (typeof value === 'number') return Number.isFinite(value) ? value : null
    if (typeof value !== 'string' || !/^[\d.e+-]+$/i.test(value.trim())) return null
    const numeric = Number(value)
    return Number.isFinite(numeric) ? numeric : null
}

/** Format kWh — up to 1 decimal by default. */
export function formatKwh(
    value: DecimalValue,
    { maxDecimals = 1, withUnit = false }: { maxDecimals?: number; withUnit?: boolean } = {},
): string {
    const numeric = finiteDecimal(value)
    if (numeric == null) return '—'
    const figure = formatNumber(numeric, { maxDecimals })
    return withUnit ? `${figure} kWh` : figure
}

export const PERCENT_SUFFIX = '\u00a0%'

type PercentPrecision = { minDecimals?: number; maxDecimals?: number }

/** Numbers default to one decimal. Preserve quoted precision unless a limit is requested. */
export function formatPercent(
    value: DecimalValue,
    { minDecimals, maxDecimals }: PercentPrecision = {},
): string {
    const numeric = finiteDecimal(value)
    if (numeric == null) return '—'
    const quoted = typeof value === 'string' ? value.trim() : ''
    const figure = minDecimals == null && maxDecimals == null && /^-?\d+(?:\.\d+)?$/.test(quoted)
        ? quoted : formatPercentFigure(numeric, { minDecimals, maxDecimals })
    return `${figure}${PERCENT_SUFFIX}`
}

/** A percentage without the sign, for a figure whose unit is set apart (`StatCard`). */
export function formatPercentFigure(
    value: number,
    { minDecimals, maxDecimals = 1 }: PercentPrecision = {},
): string {
    if (!Number.isFinite(value)) return '—'
    return formatNumber(value, { minDecimals, maxDecimals })
}

type ChfPrecision = { minDecimals?: number; maxDecimals?: number }

export const CHF_PREFIX = 'CHF '

/** Pass a decimal string when quoting a source price at its original precision. */
export function formatChf(value: string): string
export function formatChf(value: number, precision?: ChfPrecision): string
export function formatChf(value: number | string, precision?: ChfPrecision): string {
    const figure = typeof value === 'string' ? value.replace(/^-/, '\u2212') : formatChfAmount(value, precision)
    return CHF_PREFIX + figure
}

/** A CHF figure with two decimals by default and a typographic minus on negative amounts. */
export function formatChfAmount(
    value: number,
    precision: ChfPrecision = {},
): string {
    const minDecimals = precision.minDecimals ?? Math.min(2, precision.maxDecimals ?? 2)
    const maxDecimals = precision.maxDecimals ?? minDecimals
    const absolute = Number.isFinite(value) ? Math.abs(value) : 0
    const figure = formatNumber(absolute, { minDecimals, maxDecimals })
    return value < 0 && Number(figure) !== 0 ? `\u2212${figure}` : figure
}

/** Use binary prefixes and one decimal place, except for exact byte counts. */
export function formatBytes(value: number | null | undefined): string {
    if (value == null || !Number.isFinite(value) || value < 0) return '—'
    if (value < 1024) return `${Math.round(value)} B`
    const units = ['KiB', 'MiB', 'GiB', 'TiB']
    let scaled = value
    let unitIndex = -1
    do {
        scaled /= 1024
        unitIndex += 1
    } while (scaled >= 1024 && unitIndex < units.length - 1)
    return `${formatNumber(scaled, { minDecimals: 1, maxDecimals: 1 })} ${units[unitIndex]}`
}
