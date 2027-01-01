import type { TariffPeriod, TariffSeries, TariffVersion } from '../../types/api'
import { formatChfAmount, parseChf, PERCENT_SUFFIX } from '../../lib/numbers'
import { kwhPricePrecision } from './rateLines'
import { bandsForDisplay, MONTH_KEYS, parseMonthMask } from './recurrence'

/** How a price moves from one version to the next. */
export type PriceDelta = {
    diff: number
    /** Relative to the old price; `null` when that was zero, or for percentage points. */
    percent: number | null
    unit: 'price' | 'chf' | 'points'
}

export type VersionDeltas = {
    /** The fixed fee of a flat-fee tariff. */
    version: PriceDelta | null
    /** Per band of the new version, by band id. */
    bands: Map<string, PriceDelta>
    /** A missing comparison cannot stand for an unchanged price in the summary. */
    incomplete?: boolean
}

const round = (value: number, digits: number) => Number(value.toFixed(digits))

function delta(from: number, to: number, unit: PriceDelta['unit']): PriceDelta | null {
    const diff = round(to - from, unit === 'chf' ? 2 : 5)
    if (diff === 0) return null
    return { diff, percent: unit === 'points' || from === 0 ? null : round((diff / from) * 100, 1), unit }
}

const allMonths = MONTH_KEYS.map((_, index) => index + 1)

function comparableBands(periods: TariffPeriod[]) {
    const byKey = new Map<string, TariffPeriod | null>()
    const flatByMonth = new Map<number, string>()
    for (const period of periods) {
        if (period.period_type !== 'flat') {
            const key = [period.period_type, period.label, period.time_from, period.time_to, period.weekdays, period.months].join('|')
            byKey.set(key, byKey.has(key) ? null : period)
            continue
        }
        const { values, valid } = parseMonthMask(period.months)
        // An unreadable season cannot be compared or ruled out as an overlap.
        const months = valid && values.length ? values : allMonths
        const key = `flat|${months.join(',')}`
        byKey.set(key, valid ? period : null)
        // Even a partial overlap can change which price the first-match rule picks.
        for (const month of months) {
            const previous = flatByMonth.get(month)
            if (previous) {
                byKey.set(previous, null)
                byKey.set(key, null)
            }
            flatByMonth.set(month, key)
        }
    }
    return byKey
}

/**
 * What `to` changes against `from`, band by band. A band that did not exist
 * before has nothing to compare with and gets no entry; a dynamic version has
 * no stored price to compare at all.
 */
export function versionDeltas(series: TariffSeries, from: TariffVersion, to: TariffVersion): VersionDeltas {
    const none: VersionDeltas = { version: null, bands: new Map() }
    if (from.dynamic_source || to.dynamic_source) return none
    if (series.billing_mode === 'demand') {
        return { ...none, version: delta(Number(from.price_chf_per_kw), Number(to.price_chf_per_kw), 'price') }
    }
    if (series.billing_mode === 'fixed_share') {
        return { ...none, version: delta(Number(from.producer_share_percent), Number(to.producer_share_percent), 'points') }
    }
    if (series.billing_mode === 'energy' || series.billing_mode === 'percentage_of_energy') {
        const percentage = series.billing_mode === 'percentage_of_energy'
        const before = comparableBands(from.periods)
        const after = comparableBands(to.periods)
        const bands = new Map<string, PriceDelta>()
        let incomplete = false
        for (const [key, period] of after) {
            if (!period) {
                incomplete = true
                continue
            }
            const old = before.get(key)
            const [a, b] = percentage
                ? [parseChf(old?.percentage), parseChf(period.percentage)]
                : [parseChf(old?.price_chf_per_kwh), parseChf(period.price_chf_per_kwh)]
            if (a == null || b == null) {
                incomplete = true
                continue
            }
            const change = delta(a, b, percentage ? 'points' : 'price')
            if (change) bands.set(period.id, change)
        }
        return { version: null, bands, incomplete }
    }
    const before = parseChf(from.fixed_price_chf)
    const after = parseChf(to.fixed_price_chf)
    if (before === null || after === null) return none
    return { version: delta(before, after, 'chf'), bands: none.bands }
}

/**
 * A change as a person reads it: `+0.020 (+6.8 %)`, or just the relative part
 * where the row has no room for the amount.
 */
export function formatDelta(value: PriceDelta, points: (diff: number) => string, short = false): string {
    const sign = value.diff > 0 ? '+' : '\u2212'
    const size = Math.abs(value.diff)
    const percent = value.percent != null ? `${sign}${Math.abs(value.percent)}${PERCENT_SUFFIX}` : null
    if (short && percent) return percent
    const amount = value.unit === 'points' ? points(size) : formatChfAmount(size, value.unit === 'price' ? kwhPricePrecision : undefined)
    return percent ? `${sign}${amount} (${percent})` : `${sign}${amount}`
}

/**
 * The relative change of each price of `to`, in the order the overview lists
 * them (`+6.8 % / ±0`); `null` when nothing moved or there is nothing to compare.
 */
export function deltaSummary(
    series: TariffSeries, from: TariffVersion, to: TariffVersion, points: (diff: number) => string,
): string | null {
    const deltas = versionDeltas(series, from, to)
    if (deltas.incomplete) return null
    const banded = series.billing_mode === 'energy' || series.billing_mode === 'percentage_of_energy'
    const parts = banded ? bandsForDisplay(to.periods).map((period) => deltas.bands.get(period.id) ?? null) : [deltas.version]
    if (parts.every((part) => part === null)) return null
    return parts.map((part) => (part ? formatDelta(part, points, true) : '\u00b10')).join(' / ')
}
