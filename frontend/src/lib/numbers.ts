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

/** Format kWh — up to 1 decimal by default. */
export function formatKwh(
    value: number,
    { maxDecimals = 1 }: { maxDecimals?: number } = {},
): string {
    if (!Number.isFinite(value)) return '–'
    return formatNumber(value, { maxDecimals, minDecimals: 0 })
}

/** Format a percentage — up to one decimal by default, with % appended. */
export function formatPercent(
    value: number,
    { maxDecimals = 1 }: { maxDecimals?: number } = {},
): string {
    if (!Number.isFinite(value)) return '–'
    return `${formatPercentFigure(value, { maxDecimals })}\u00a0%`
}

/** A percentage without the sign, for a figure whose unit is set apart (`StatCard`). */
export function formatPercentFigure(
    value: number,
    { maxDecimals = 1 }: { maxDecimals?: number } = {},
): string {
    if (!Number.isFinite(value)) return '–'
    return formatNumber(value, { maxDecimals })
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

/** Human-readable byte size for the admin system-health tab (phase 3):
 * binary prefixes (KiB…), one decimal except for exact bytes. */
export function formatBytes(value: number): string {
    if (!Number.isFinite(value) || value < 0) return '–'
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
