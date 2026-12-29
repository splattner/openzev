import type { TariffPeriod, TariffSeries, TariffVersion } from '../../types/api'
import { parseChf } from '../../lib/numbers'
import { bandName, bandWindow } from './bands'
import { parseMonths } from './recurrence'

export type PriceUnit = 'chf_per_kwh' | 'chf_per_kw_month' | 'chf' | 'percent'

/**
 * Use positional band-N keys for custom prices, with display names in bandLabels. Avoid dots in
 * keys because Recharts interprets them as property paths.
 */
export type BandKey = 'flat' | 'high' | 'low' | 'amount' | 'producer' | 'effective' | `band-${number}`

type PriceHistoryPoint = {
    /** Boundary as an epoch millisecond value, so the x-axis can be proportional. */
    t: number
    date: string
    /** Band value at this boundary; `null` means the band does not apply then. */
    values: Partial<Record<BandKey, number | null>>
}

type PriceHistory = {
    unit: PriceUnit
    bands: BandKey[]
    /** Display name per band key; only `band-N` keys need one. */
    bandLabels: Partial<Record<BandKey, string>>
    points: PriceHistoryPoint[]
    /** Uncovered stretches, as epoch ms, for shading. */
    gaps: Array<{ from: number, to: number }>
    /** True when the values are computed rather than configured directly. */
    derived: boolean
}

const BAND_ORDER: BandKey[] = ['flat', 'high', 'low']
const DAY_MS = 24 * 60 * 60 * 1000

function ms(isoDate: string): number {
    // Parsed as UTC midnight on purpose: every boundary goes through the same
    // conversion, so the axis stays consistent regardless of the viewer's zone.
    return Date.parse(`${isoDate}T00:00:00Z`)
}

function isoFromMs(value: number): string {
    return new Date(value).toISOString().slice(0, 10)
}

function num(value: string | null | undefined): number | null {
    if (value === null || value === undefined || !value.trim()) return null
    const parsed = Number(value)
    return Number.isFinite(parsed) ? parsed : null
}

function byValidFrom(left: { valid_from: string }, right: { valid_from: string }): number {
    return left.valid_from < right.valid_from ? -1 : left.valid_from > right.valid_from ? 1 : 0
}

/**
 * The one price that stands for a whole tariff version.
 *
 * Prefer the flat band, else the high band, else whatever comes first — the same
 * rule the invoice engine and the contract PDF use, so a charted grid base
 * matches what participants are actually billed against.
 */
function representativePrice(periods: TariffPeriod[]): number | null {
    if (periods.length === 0) return null
    const flat = periods.find((period) => period.period_type === 'flat')
    const high = periods.find((period) => period.period_type === 'high')
    return parseChf((flat ?? high ?? periods[0]).price_chf_per_kwh)
}

/** Version of `versions` in force on `day`, or `undefined` inside a gap. */
function versionOn<T extends { valid_from: string, valid_to?: string | null }>(
    versions: T[], day: string,
): T | undefined {
    return versions.find(
        (version) => version.valid_from <= day && (!version.valid_to || version.valid_to >= day),
    )
}

/**
 * Sum of the representative prices of every grid-energy tariff in force on
 * `day` — the base a percentage-of-energy tariff is a fraction of.
 */
function gridBaseOn(gridSeries: TariffSeries[], day: string): number | null {
    let total = 0
    for (const series of gridSeries) {
        const version = versionOn(series.versions, day)
        if (!version) continue
        // An absent tariff contributes nothing. An unpriced active one makes the sum unknown.
        const price = representativePrice(version.periods)
        if (price === null) return null
        total += price
    }
    return total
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
    const versions = [...series.versions].sort(byValidFrom)
    const gaps = series.gaps.map((gap) => ({ from: ms(gap.start), to: ms(gap.end) }))

    if (series.billing_mode === 'fixed_share') {
        return {
            unit: 'percent', bands: ['producer'], bandLabels: {}, derived: false, gaps,
            points: assemble(versions, ['producer'], today, version => ({ producer: num(version.producer_share_percent) })),
        }
    }
    if (series.billing_mode === 'percentage_of_energy') {
        const { bands, bandLabels, points } = percentagePoints(versions, allSeries, today)
        return {
            unit: 'chf_per_kwh',
            bands,
            bandLabels,
            derived: true,
            // A percentage tariff with no grid tariff behind it prices at zero —
            // the engine's base sum is zero, so it genuinely bills nothing. That
            // is faithful but reads like a crash, so those stretches are shaded
            // like the tariff's own gaps.
            gaps: [...gaps, ...zeroBaseStretches(points)],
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

    // A seasonal tariff really does charge different prices at different times
    // of year, so it belongs on a time series as a step. Splitting each version
    // at its season boundaries lets the existing step-chart assembly draw that
    // without knowing seasons exist; a tariff with no seasonal band is handed
    // through untouched.
    const segments = versions.flatMap((version) => seasonalSegments(version, today))
    const { named, positional, bands, bandLabels } = bandKeysFor(segments)

    const points = assemble(segments, bands, today, (version) => {
        const values: Partial<Record<BandKey, number | null>> = {}
        named.forEach((band) => {
            const period = version.periods.find((entry) => entry.period_type === band)
            values[band] = parseChf(period?.price_chf_per_kwh)
        })
        positional.forEach((key, index) => {
            const period = plainBands(version)[index]
            values[key] = parseChf(period?.price_chf_per_kwh)
        })
        return values
    })

    return {
        unit: 'chf_per_kwh',
        bands: bands.length ? bands : ['flat'],
        bandLabels,
        derived: false,
        gaps,
        points,
    }
}

/**
 * Named (`flat`/`high`/`low`) and positional (`band-N`) keys for a set of
 * segments, shared by energy and percentage tariffs alike (§5.7): a
 * percentage tariff's bands recur exactly like an energy tariff's, so they
 * are told apart the same way.
 */
function bandKeysFor(segments: TariffVersion[]): {
    named: BandKey[]
    positional: BandKey[]
    bands: BandKey[]
    bandLabels: Partial<Record<BandKey, string>>
} {
    const named = BAND_ORDER.filter(
        (band) => segments.some((segment) => segment.periods.some((period) => period.period_type === band)),
    )
    // A tariff with three or more prices has no named bands, so each gets a
    // series of its own keyed by position. Position is meaningful because the
    // backend orders bands by start time: `band-0` is the same band of the day
    // in every version, which is what makes a line across versions honest.
    const bandCount = Math.max(
        0, ...segments.map((segment) => plainBands(segment).length),
    )
    const positional = Array.from({ length: bandCount }, (_, index) => `band-${index}` as BandKey)
    const bands: BandKey[] = [...named, ...positional]

    const bandLabels: Partial<Record<BandKey, string>> = {}
    positional.forEach((key, index) => {
        const sample = segments.map((segment) => plainBands(segment)[index]).find(Boolean)
        if (sample) bandLabels[key] = bandName(sample, bandWindow(sample) ?? key)
    })

    return { named, positional, bands, bandLabels }
}

/** The unnamed bands of a version, in the start-time order the backend stores. */
function plainBands(version: TariffVersion): TariffPeriod[] {
    return version.periods.filter((period) => period.period_type === 'band')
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
 * Stretches where a derived price sits at zero because nothing backs it.
 *
 * Reported as gaps rather than left as a plunge to the axis: the number is what
 * would really be billed, but without shading it looks like the price collapsed
 * rather than like its basis went missing.
 */
function zeroBaseStretches(points: PriceHistoryPoint[]): Array<{ from: number, to: number }> {
    const stretches: Array<{ from: number, to: number }> = []
    points.forEach((point, index) => {
        const next = points[index + 1]
        if (!next) return
        const values = Object.values(point.values)
        const defined = values.filter((value) => value !== null)
        // Every band is a fraction of the same grid base, so a base of zero
        // sends every one of them to zero at once — checking that none is
        // still positive is equivalent to (and, with several bands, simpler
        // than) checking each band's own value individually.
        if (defined.length > 0 && defined.every((value) => value === 0)) {
            stretches.push({ from: point.t, to: next.t })
        }
    })
    return stretches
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

    versions.forEach((version, index) => {
        const values = valuesFor(version)
        points.push({ t: ms(version.valid_from), date: version.valid_from, values })

        const next = versions[index + 1]
        const endsOn = version.valid_to ? ms(version.valid_to) : null
        if (next && endsOn !== null && ms(next.valid_from) === endsOn + DAY_MS) {
            return // contiguous: the next point continues this step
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
    versions: TariffVersion[], allSeries: TariffSeries[], today: string,
): { bands: BandKey[], bandLabels: Partial<Record<BandKey, string>>, points: PriceHistoryPoint[] } {
    const segments = versions.flatMap((version) => seasonalSegments(version, today))
    const { named, positional, bands: bandKeys, bandLabels } = bandKeysFor(segments)
    // No bands configured yet: one line that is a gap throughout, rather than
    // fabricating a percentage nothing was ever billed at.
    const bands = bandKeys.length ? bandKeys : (['effective'] as BandKey[])

    const gridSeries = allSeries.filter(
        (series) => series.billing_mode === 'energy' && series.energy_type === 'grid',
    )
    const boundaries = new Set<string>()
    segments.forEach((segment) => {
        boundaries.add(segment.valid_from)
        // The day after a segment ends is a boundary too, so a gap in the
        // percentage tariff's own timeline breaks the line.
        if (segment.valid_to) boundaries.add(isoFromMs(ms(segment.valid_to) + DAY_MS))
    })
    gridSeries.forEach((series) => series.versions.forEach((version) => {
        boundaries.add(version.valid_from)
        if (version.valid_to) boundaries.add(isoFromMs(ms(version.valid_to) + DAY_MS))
    }))

    const first = versions[0]?.valid_from
    const end = versions.length ? isoFromMs(terminalBoundary(versions, today)) : today
    const relevant = [...boundaries]
        .filter((day) => first !== undefined && day >= first && day <= end)
        .sort()
    if (first !== undefined && !relevant.includes(end)) relevant.push(end)

    const points = relevant.map((day) => {
        const segment = versionOn(segments, day)
        if (!segment) {
            return { t: ms(day), date: day, values: Object.fromEntries(bands.map((band) => [band, null])) }
        }
        const base = gridBaseOn(gridSeries, day)
        const values: Partial<Record<BandKey, number | null>> = Object.fromEntries(
            bands.map((band) => [band, null]),
        )
        const valueOf = (period: TariffPeriod | undefined): number | null => {
            if (!period) return null
            const pct = num(period.percentage)
            if (base === null || pct === null) return null
            return Number(((base * pct) / 100).toFixed(5))
        }
        named.forEach((band) => {
            values[band] = valueOf(segment.periods.find((entry) => entry.period_type === band))
        })
        positional.forEach((key, index) => {
            values[key] = valueOf(plainBands(segment)[index])
        })
        return { t: ms(day), date: day, values }
    })

    return { bands, bandLabels, points: closePriceSteps(points) }
}
