import type { TariffPeriod, TariffSeries, TariffVersion } from '../../types/api'
import { parseChf } from '../../lib/numbers'
import { bandName, bandWindow } from './bands'
import { DAY_MS, dayMs as ms, needsClosingPoint } from './chartSteps'
import { percentagePrice } from './rateLines'
import { parseMonths } from './recurrence'

export type PriceUnit = 'chf_per_kwh' | 'chf_per_kw_month' | 'chf' | 'percent'

/**
 * Use positional band-N keys for custom prices, with display names in bandLabels. Avoid dots in
 * keys because Recharts interprets them as property paths.
 */
export type BandKey = 'flat' | 'high' | 'low' | 'amount' | 'producer' | 'effective' | `band-${number}` | `window-${number}`

type PriceHistoryPoint = {
    /** Boundary as an epoch millisecond value, so the x-axis can be proportional. */
    t: number
    date: string
    /** Null when the band is absent or the price cannot be estimated. */
    values: Partial<Record<BandKey, number | null>>
    unavailable?: 'dynamic' | 'missing'
    /** Active shares without a base, distinct from bands absent on this date. */
    unpriced?: BandKey[]
}

type PriceHistory = {
    unit: PriceUnit
    bands: BandKey[]
    /** Display name per band key; only `band-N` keys need one. */
    bandLabels: Partial<Record<BandKey, string>>
    windows?: Partial<Record<BandKey, TariffPeriod>>
    points: PriceHistoryPoint[]
    /** Inclusive civil dates as epoch ms, for shading and accessible notices. */
    gaps: Array<{ from: number, to: number, reason?: PriceHistoryPoint['unavailable'] }>
    /** True when the values are computed rather than configured directly. */
    derived: boolean
}

const BAND_ORDER: BandKey[] = ['flat', 'high', 'low']

function isoFromMs(value: number): string {
    return new Date(value).toISOString().slice(0, 10)
}

function num(value: string | null | undefined): number | null {
    if (value == null || value.trim() === '') return null
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : null
}

function byValidFrom(left: { valid_from: string }, right: { valid_from: string }): number {
    return left.valid_from < right.valid_from ? -1 : left.valid_from > right.valid_from ? 1 : 0
}

/**
 * The one price that stands for a whole tariff version.
 *
 * Match the static display summary. Invoice pricing resolves the actual
 * band at each reading, so this chart can only show a representative price.
 */
function representativePrice(periods: TariffPeriod[]): number | null {
    if (periods.length === 0) return null
    const flat = periods.find((period) => period.period_type === 'flat')
    const high = periods.find((period) => period.period_type === 'high')
    const low = periods.find((period) => period.period_type === 'low')
    return parseChf((flat ?? high ?? low ?? periods[0]).price_chf_per_kwh)
}

/** Look up a day in a non-overlapping history sorted oldest first. */
function versionOn(versions: TariffVersion[], day: string): TariffVersion | undefined {
    let left = 0
    let right = versions.length
    while (left < right) {
        const middle = Math.floor((left + right) / 2)
        if (versions[middle].valid_from <= day) left = middle + 1
        else right = middle
    }
    const version = versions[left - 1]
    return version?.valid_to && version.valid_to < day ? undefined : version
}

/**
 * A dynamic summary is dated to one reference window. Neither that average
 * nor the static remainder can stand for the whole version's history.
 */
function gridBaseOn(grids: TariffVersion[][], day: string): number | 'dynamic' | 'missing' {
    let total: number | null = null
    let missing = false
    for (const versions of grids) {
        const version = versionOn(versions, day)
        if (!version) continue
        if (version.dynamic_source) return 'dynamic'
        if (!version.periods.length) continue
        const price = representativePrice(version.periods)
        if (price == null) missing = true
        else total = (total ?? 0) + price
    }
    return missing || total == null ? 'missing' : total
}

/** Where the last step should be drawn to, so an open-ended version is visible. */
function terminalBoundary(versions: TariffVersion[], today: string): number {
    const last = versions[versions.length - 1]
    if (last.valid_to) return ms(last.valid_to)
    return Math.max(ms(today), ms(last.valid_from))
}

/**
 * Step prices at version boundaries and break the line with nulls during gaps. Percentage
 * tariffs also need allSeries because the effective rate changes whenever the underlying grid
 * tariffs change.
 */
export function buildPriceHistory(
    series: TariffSeries,
    allSeries: TariffSeries[],
    today: string,
): PriceHistory {
    // As in the progression API, treat the far-future placeholder as open.
    // Otherwise every seasonal band repeats until the year 9999.
    const versions = series.versions
        .map(version => version.valid_to === '9999-12-31' ? { ...version, valid_to: null } : version)
        .sort(byValidFrom)
    const gaps: PriceHistory['gaps'] = series.gaps.map((gap) => ({ from: ms(gap.start), to: ms(gap.end) }))

    if (series.billing_mode === 'fixed_share') {
        return {
            unit: 'percent', bands: ['producer'], bandLabels: {}, derived: false, gaps,
            points: assemble(versions, ['producer'], today, version => ({ producer: num(version.producer_share_percent) })),
        }
    }
    if (series.billing_mode === 'percentage_of_energy') {
        const grids = allSeries
            .filter(grid => grid.zev === series.zev && grid.billing_mode === 'energy' && grid.energy_type === 'grid')
            .map(grid => [...grid.versions].sort(byValidFrom))
        const { bands, bandLabels, windows, points } = percentagePoints(versions, grids, today)
        points.forEach((point, index) => {
            if (!point.unavailable) return
            const next = points[index + 1]
            const to = next ? next.t - DAY_MS : point.t
            const last = gaps.at(-1)
            if (last?.reason === point.unavailable && last.to + DAY_MS === point.t) last.to = to
            else gaps.push({ from: point.t, to, reason: point.unavailable })
        })
        return {
            unit: 'chf_per_kwh',
            bands,
            bandLabels,
            windows,
            derived: true,
            gaps,
            points,
        }
    }

    if (series.billing_mode !== 'energy') {
        return {
            unit: series.billing_mode === 'demand' ? 'chf_per_kw_month' : 'chf',
            bands: ['amount'],
            bandLabels: {},
            derived: false,
            gaps,
            points: assemble(versions, ['amount'], today,
                (version) => ({ amount: parseChf(series.billing_mode === 'demand' ? version.price_chf_per_kw : version.fixed_price_chf) })),
        }
    }

    const segments = versions.flatMap((version) => seasonalSegments(version, today))
    const { bands, bandLabels, windows, periodsFor } = bandKeysFor(segments)
    const points = assemble(segments, bands, today, version => {
        const periods = periodsFor(version)
        return Object.fromEntries(bands.map(key => [key, parseChf(periods.get(key)?.price_chf_per_kwh)]))
    })

    return {
        unit: 'chf_per_kwh',
        bands: bands.length ? bands : ['flat'],
        bandLabels,
        windows,
        derived: false,
        gaps,
        points,
    }
}

/** Repeated high or low bands need separate lines for their distinct windows. */
function bandKeysFor(segments: TariffVersion[]) {
    const repeated = BAND_ORDER.filter(key =>
        segments.some(segment => segment.periods.filter(period => period.period_type === key).length > 1),
    )
    const keys = new Set<BandKey>()
    const bandLabels: PriceHistory['bandLabels'] = {}
    const windows: NonNullable<PriceHistory['windows']> = {}
    const byWindow = new Map<string, BandKey>()
    const bySegment = new Map<TariffVersion, Map<BandKey, TariffPeriod>>()
    for (const segment of segments) {
        const periods = new Map<BandKey, TariffPeriod>()
        let position = 0
        for (const period of segment.periods) {
            const type = period.period_type
            let key: BandKey
            if (type === 'band') {
                key = `band-${position++}`
                bandLabels[key] ??= bandName(period, bandWindow(period) ?? key)
            } else if (repeated.includes(type)) {
                const signature = [type, period.weekdays, period.time_from, period.time_to].join('|')
                key = byWindow.get(signature) ?? `window-${byWindow.size}`
                byWindow.set(signature, key)
                windows[key] = period
            } else key = type
            keys.add(key)
            periods.set(key, period)
        }
        bySegment.set(segment, periods)
    }
    const bands = [...BAND_ORDER.filter(key => keys.has(key)), ...[...keys].filter(key => !BAND_ORDER.includes(key))]
    return { bands, bandLabels, windows, periodsFor: (version: TariffVersion) => bySegment.get(version)! }
}

/** Bands of `version` that apply in `month` (1-12). Blank months = every month. */
function bandsInMonth(version: TariffVersion, month: number): TariffPeriod[] {
    return version.periods.filter((period) => {
        const months = parseMonths(period.months)
        return months.length === 0 || months.includes(month)
    })
}

function bandSignature(version: TariffVersion, month: number): string {
    return bandsInMonth(version, month).map((period) => period.id).sort().join('|')
}

function isoDay(year: number, month: number, day: number): string {
    return new Date(Date.UTC(year, month - 1, day)).toISOString().slice(0, 10)
}

/**
 * Seasonal bands change only at month boundaries. Compute the changing months once, then repeat
 * them over the version's lifetime. Leave non-seasonal versions intact.
 */
function seasonalSegments(version: TariffVersion, today: string): TariffVersion[] {
    if (!version.periods.some((period) => parseMonths(period.months).length > 0)) {
        return [version]
    }

    const changeMonths = Array.from({ length: 12 }, (_, index) => index + 1).filter(
        (month) => bandSignature(version, month) !== bandSignature(version, month === 1 ? 12 : month - 1),
    )
    if (changeMonths.length === 0) return [version]

    const end = version.valid_to ?? (today > version.valid_from ? today : version.valid_from)
    const boundaries: string[] = []
    for (let year = Number(version.valid_from.slice(0, 4)); year <= Number(end.slice(0, 4)); year += 1) {
        changeMonths.forEach((month) => {
            const day = isoDay(year, month, 1)
            if (day > version.valid_from && day <= end) boundaries.push(day)
        })
    }
    boundaries.sort()

    const segments: TariffVersion[] = []
    let from = version.valid_from
    const close = (to: string | null | undefined) => {
        segments.push({
            ...version,
            valid_from: from,
            valid_to: to ?? null,
            periods: bandsInMonth(version, Number(from.slice(5, 7))),
        })
    }
    boundaries.forEach((boundary) => {
        // The day before the boundary: the last day of the preceding month.
        close(isoDay(Number(boundary.slice(0, 4)), Number(boundary.slice(5, 7)), 0))
        from = boundary
    })
    close(version.valid_to)
    return segments
}

/**
 * With stepAfter, adjacent versions meet at the next start. Before a gap, repeat the price at
 * the true end date and then insert a null. Without that last value, Recharts can reduce a whole
 * version to a single dot.
 */
function assemble(
    versions: TariffVersion[],
    bands: BandKey[],
    today: string,
    valuesFor: (version: TariffVersion) => Partial<Record<BandKey, number | null>>,
): PriceHistoryPoint[] {
    const points: PriceHistoryPoint[] = []
    const nulls = () => Object.fromEntries(bands.map((band) => [band, null]))
    const prices = versions.map(valuesFor)

    versions.forEach((version, index) => {
        const values = prices[index]
        points.push({ t: ms(version.valid_from), date: version.valid_from, values })

        const next = versions[index + 1]
        const endsOn = version.valid_to ? ms(version.valid_to) : null
        if (next && endsOn !== null && ms(next.valid_from) === endsOn + DAY_MS) {
            if (needsClosingPoint(ms(version.valid_from), ms(next.valid_from), bands, values, prices[index + 1])) {
                points.push({ t: endsOn, date: isoFromMs(endsOn), values })
            }
            return
        }

        const runEnd = endsOn ?? Math.max(ms(today), ms(version.valid_from))
        if (runEnd > ms(version.valid_from)) {
            points.push({ t: runEnd, date: isoFromMs(runEnd), values })
        }
        if (next && endsOn !== null) {
            const uncoveredFrom = endsOn + DAY_MS
            points.push({ t: uncoveredFrom, date: isoFromMs(uncoveredFrom), values: nulls() })
        }
    })

    return closePriceSteps(points)
}

/** A contiguous version can lose just one band. Close its last step before the null. */
function closePriceSteps(points: PriceHistoryPoint[]): PriceHistoryPoint[] {
    const result: PriceHistoryPoint[] = []
    for (const point of points) {
        const previous = result.at(-1)
        const end = point.t - DAY_MS
        if (previous && previous.t < end && (Object.keys(previous.values) as BandKey[]).some(
            band => previous.values[band] != null && point.values[band] == null,
        )) {
            result.push({ ...previous, t: end, date: isoFromMs(end) })
        }
        result.push(point)
    }
    return result
}

/**
 * Recompute effective CHF/kWh whenever the percentage, season or underlying grid price changes.
 * Resolve seasonal segments before assigning named and positional band keys (§5.7).
 */
function percentagePoints(
    versions: TariffVersion[], grids: TariffVersion[][], today: string,
) {
    const segments = versions.flatMap((version) => seasonalSegments(version, today))
    const { bands: bandKeys, bandLabels, windows, periodsFor } = bandKeysFor(segments)
    // No bands configured yet: one line that is a gap throughout, rather than
    // fabricating a percentage nothing was ever billed at.
    const bands = bandKeys.length ? bandKeys : (['effective'] as BandKey[])

    const boundaries = new Set<string>()
    segments.forEach((segment) => {
        boundaries.add(segment.valid_from)
        // The day after a segment ends is a boundary too, so a gap in the
        // percentage tariff's own timeline breaks the line.
        if (segment.valid_to) boundaries.add(isoFromMs(ms(segment.valid_to) + DAY_MS))
    })
    grids.forEach((grid) => grid.forEach((version) => {
        boundaries.add(version.valid_from)
        if (version.valid_to && version.valid_to !== '9999-12-31') boundaries.add(isoFromMs(ms(version.valid_to) + DAY_MS))
    }))

    const first = versions[0]?.valid_from
    const end = versions.length ? isoFromMs(terminalBoundary(versions, today)) : today
    const relevant = [...boundaries]
        .filter((day) => first !== undefined && day >= first && day <= end)
        .sort()
    if (first !== undefined && !relevant.includes(end)) relevant.push(end)

    const boundariesWithPrices = relevant.map((day): PriceHistoryPoint => {
        const segment = versionOn(segments, day)
        if (!segment) {
            return { t: ms(day), date: day, values: Object.fromEntries(bands.map((band) => [band, null])) }
        }
        const base = gridBaseOn(grids, day)
        const values: Partial<Record<BandKey, number | null>> = Object.fromEntries(
            bands.map((band) => [band, null]),
        )
        const unpriced: BandKey[] = []
        for (const [key, period] of periodsFor(segment)) {
            const price = percentagePrice(period.percentage, typeof base === 'number' ? base : null)
            values[key] = price == null ? null : Number(price.toFixed(5))
            if (price == null && typeof base !== 'number' && num(period.percentage) != null) unpriced.push(key)
        }
        const point = { t: ms(day), date: day, values }
        return unpriced.length && typeof base !== 'number' ? { ...point, unavailable: base, unpriced } : point
    })

    const points: PriceHistoryPoint[] = []
    boundariesWithPrices.forEach((point, index) => {
        const next = boundariesWithPrices[index + 1]
        points.push(point)
        if (next && needsClosingPoint(point.t, next.t, bands, point.values, next.values)) {
            const lastDay = next.t - DAY_MS
            points.push({ ...point, t: lastDay, date: isoFromMs(lastDay) })
        }
    })
    return { bands, bandLabels, windows, points }
}
