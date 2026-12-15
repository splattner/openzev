import { businessDayStartMs, daysInPeriod, formatUtcIsoDate, nextIsoDate, zonedParts } from '../../lib/dates'
import { fromZevRate } from '../../lib/dashboardFormatting'
import { lastDaysRange, shiftIsoDate } from '../../lib/myEnergy'
import type { BillingRange } from '../../lib/useBillingPeriodParams'
import type { AnalysisRow } from '../../types/api'

export const MAX_DAYS = 100 // analytics.dataset.MAX_SPAN_DAYS['hour']
const HOUR = 3_600_000

export function lastCompleteDays(today: string, days: number): BillingRange {
    return lastDaysRange(shiftIsoDate(today, -1), days)
}

export type ComparisonMode = 'previous' | 'weeks' | 'year'

export function comparisonPeriod(period: BillingRange, compare: ComparisonMode): BillingRange {
    const length = daysInPeriod(period.from, period.to)
    // The nearest earlier non-overlapping period starting on the same weekday.
    const days = compare === 'year' ? 52 * 7 : compare === 'weeks' ? Math.ceil(length / 7) * 7 : length
    return { from: shiftIsoDate(period.from, -days), to: shiftIsoDate(period.to, -days) }
}

export type Energy = { total: number; local: number; grid: number }
export type Hour = Energy & {
    date: string
    weekday: number
    hour: number
    repeated: boolean
}
type Sample = Energy & { count: number }

const emptySample = (): Sample => ({ total: 0, local: 0, grid: 0, count: 0 })

function accumulate(sum: Sample, energy: Energy) {
    sum.total += energy.total
    sum.local += energy.local
    sum.grid += energy.grid
    sum.count++
}

export function mean(sample: Sample, metric: keyof Energy) {
    return sample.count ? sample[metric] / sample.count : null
}

export function consumptionHours(period: BillingRange, rows: AnalysisRow[]) {
    // Multiple current participations may contribute to the same physical hour.
    // Add their energy before counting the hour as a single observation.
    const instants = new Map<number, Energy>()
    const exports = new Map<number, number>()
    for (const row of rows) {
        const instant = Date.parse(row.bucket_start)
        if (row.direction === 'out') {
            exports.set(instant, (exports.get(instant) ?? 0) + row.feed_in_kwh)
            continue
        }
        const sum = instants.get(instant) ?? { total: 0, local: 0, grid: 0 }
        sum.total += row.total_kwh
        sum.local += row.local_kwh
        sum.grid += row.grid_kwh
        instants.set(instant, sum)
    }

    const start = businessDayStartMs(period.from)
    const end = businessDayStartMs(nextIsoDate(period.to))
    const hours = new Map<string, Hour>()
    const expectedByHour = Array<number>(24).fill(0)
    const feedIn = Array.from({ length: 24 }, () => [] as number[])
    let productionOnly = 0
    const cells = Array.from({ length: 7 * 24 }, emptySample)
    // Walk the real timeline, including absent readings. A second 02:00 has
    // its own comparison slot even when the first occurrence has no data.
    let day = 0
    let date = period.from
    let lastHour = -1
    const firstWeekday = (new Date(period.from).getUTCDay() + 6) % 7
    for (let ms = start; ms < end; ms += HOUR) {
        const hour = zonedParts(new Date(ms)).hours
        if (hour < lastHour) {
            day++
            date = nextIsoDate(date)
        }
        expectedByHour[hour]++
        const repeated = hour === lastHour
        lastHour = hour
        const energy = instants.get(ms)
        // Feed-in is derived with absent consumption treated as zero by the API.
        // Count those production hours separately, without assuming net export.
        const exported = exports.get(ms)
        if (exported !== undefined) {
            if (energy) feedIn[hour].push(exported)
            else productionOnly++
        }
        if (!energy) continue
        const weekday = (firstWeekday + day) % 7
        hours.set(`${day}:${hour}:${repeated}`, {
            ...energy, hour, date, weekday, repeated,
        })
        accumulate(cells[weekday * 24 + hour], energy)
    }
    return { hours, cells, feedIn, productionOnly, expectedByHour, expected: (end - start) / HOUR }
}

export type Consumption = ReturnType<typeof consumptionHours>

function profile() {
    const total = emptySample()
    const byHour = Array.from({ length: 24 }, emptySample)
    return {
        add(hour: Hour) {
            accumulate(total, hour)
            accumulate(byHour[hour.hour], hour)
        },
        summary() {
            return {
                ...total,
                share: fromZevRate(total.local, total.total),
                profile: byHour.map((sample, hour) => ({
                    hour, local: mean(sample, 'local'), grid: mean(sample, 'grid'), count: sample.count,
                })),
            }
        },
    }
}

export function dailyProfile(data: Consumption) {
    const daily = profile()
    for (const hour of data.hours.values()) daily.add(hour)
    return daily.summary()
}

export function compareConsumption(selected: Consumption, comparison: Consumption) {
    const current = profile()
    const earlier = profile()
    let shifted = false
    const differences = Array.from({ length: 7 * 24 }, emptySample)
    for (const [slot, hour] of selected.hours) {
        const other = comparison.hours.get(slot)
        if (!other) continue
        if (hour.weekday !== other.weekday) shifted = true
        current.add(hour)
        earlier.add(other)
        accumulate(differences[hour.weekday * 24 + hour.hour], {
            total: hour.total - other.total, local: hour.local - other.local, grid: hour.grid - other.grid,
        })
    }
    const now = current.summary()
    const before = earlier.summary()
    // Hold the earlier grid fraction fixed, then change the supply mix.
    const atOldMix = before.total > 0 ? now.total * before.grid / before.total : null
    // Below a day's worth of pairs, show the readings without a verdict or ranking.
    const sparse = now.count < Math.min(24, selected.expected, comparison.expected)
    return { current: now, earlier: before, differences, shifted, atOldMix, sparse, expected: selected.expected, previousExpected: comparison.expected }
}

export type Comparison = ReturnType<typeof compareConsumption>

// Rank by the contribution to the total, not the mean displayed in a map cell.
export function gridChanges({ differences }: Comparison) {
    const ranked = differences.map(({ grid, count }, index) => ({ index, count, grid: Math.round(grid * 1000) / 1000 }))
        .filter(row => row.grid !== 0)
        .sort((a, b) => Math.abs(b.grid) - Math.abs(a.grid))
    return { changes: ranked.slice(0, 3), remainder: ranked.slice(3).reduce((sum, row) => sum + row.grid, 0) }
}

export function feedInHours(data: Consumption) {
    return data.feedIn.flatMap((values, hour) => {
        const count = values.length
        if (!count) return []
        const sorted = [...values].sort((a, b) => a - b)
        const value = (sorted[Math.floor((count - 1) / 2)] + sorted[Math.floor(count / 2)]) / 2
        const positive = sorted.filter(kwh => kwh > 0).length
        return [{ hour, value, count, expected: data.expectedByHour[hour], positive }]
    }).sort((a, b) => b.value - a.value || b.positive - a.positive)
}

export function trendPeriod(end: string, today: string): BillingRange {
    const until = end < today ? nextIsoDate(end) : today
    const nextMonth = until.slice(0, 7) + '-01'
    const from = new Date(nextMonth)
    from.setUTCFullYear(from.getUTCFullYear() - 1)
    return { from: formatUtcIsoDate(from), to: shiftIsoDate(nextMonth, -1) }
}

export function monthlyTotals(period: BillingRange, rows: AnalysisRow[]) {
    const months = new Map<string, Energy & { dates: Set<string> }>()
    for (const row of rows) {
        if (row.direction !== 'in') continue
        const month = row.bucket_start.slice(0, 7)
        const sum = months.get(month) ?? { total: 0, local: 0, grid: 0, dates: new Set<string>() }
        sum.dates.add(row.bucket_start.slice(0, 10))
        sum.total += row.total_kwh
        sum.local += row.local_kwh
        sum.grid += row.grid_kwh
        months.set(month, sum)
    }
    const day = new Date(period.from)
    return Array.from({ length: 12 }, () => {
        const date = formatUtcIsoDate(day)
        day.setUTCMonth(day.getUTCMonth() + 1)
        const energy = months.get(date.slice(0, 7))
        return { date, energy, days: energy?.dates.size ?? 0, expected: (day.getTime() - Date.parse(date)) / 86_400_000 }
    })
}
