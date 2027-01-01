/** Decimal formatting (`de-CH`, no thousands grouping). */
export function formatNumber(
    value: number | Intl.StringNumericLiteral,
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
type ChfValue = number | string | null | undefined

export const CHF_PREFIX = 'CHF '

/** Return null for a missing or invalid amount. */
export function parseChf(value: unknown): number | null {
    if (typeof value === 'number') return Number.isFinite(value) ? value : null
    if (typeof value !== 'string') return null
    const decimal = value.trim().replace(/^−/, '-')
    if (!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i.test(decimal)) return null
    const amount = Number(decimal)
    return Number.isFinite(amount) ? amount : null
}

/** Currency and amount are one display value. An unavailable amount has no prefix. */
export function formatChf(value: ChfValue, precision?: ChfPrecision): string {
    const figure = formatChfAmount(value, precision)
    return figure === '—' ? figure : CHF_PREFIX + figure
}

/** A CHF figure with two decimals by default and a typographic minus on negative amounts. */
export function formatChfAmount(
    value: ChfValue,
    precision: ChfPrecision = {},
): string {
    const amount = parseChf(value)
    if (amount === null) return '—'
    const minDecimals = precision.minDecimals ?? Math.min(2, precision.maxDecimals ?? 2)
    const maxDecimals = precision.maxDecimals ?? minDecimals
    const figure = formatNumber(Math.abs(amount), { minDecimals, maxDecimals })
    return amount < 0 && Number(figure) !== 0 ? `\u2212${figure}` : figure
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
