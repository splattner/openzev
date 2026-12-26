import type { RawMeteringDailyRow } from '../types/api'
import { businessDayStartMs, formatUtcIsoDate, nextIsoDate } from './dates'

export const MIN_COMPARABLE_DAYS = 14

export interface DailyOutlier {
    kind: 'high' | 'low'
    median: number
}

// A combined count can match a complete series even if one direction has gaps.
// Group by the equivalent count on a 24-hour day, including Swiss clock changes.
function readingCountGroup({ date, readings_count: count }: RawMeteringDailyRow): number | null {
    if (!Number.isInteger(count) || count <= 0) return null
    const day = new Date(`${date}T00:00:00Z`)
    if (!Number.isFinite(day.getTime()) || formatUtcIsoDate(day) !== date) return null
    if (count === 1 || count === 2) return count
    const tomorrow = nextIsoDate(date)
    if (tomorrow.length !== 10) return null // The day after 9999-12-31 is outside YYYY-MM-DD.
    const hours = (businessDayStartMs(tomorrow) - businessDayStartMs(date)) / 3_600_000
    const perHour = count / hours
    return [1, 2, 4, 8].includes(perHour) ? perHour * 24 : null
}

function median(sorted: number[]): number {
    const mid = Math.floor(sorted.length / 2)
    return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

// Compare in stored units so decimal rounding cannot turn a tie into a spike.
const UNITS_PER_KWH = 10_000

function flagDirection(
    days: RawMeteringDailyRow[],
    field: 'in_kwh' | 'out_kwh',
    flags: Map<string, DailyOutlier>,
) {
    // Zero also represents an absent direction. Neither score it nor let
    // inactive days set the baseline for the days when energy did flow.
    const sample = new Map<string, number>()
    for (const day of days) {
        if (!Number.isFinite(day[field])) continue
        const value = Math.round(day[field] * UNITS_PER_KWH)
        if (Number.isSafeInteger(value) && value > 0) sample.set(day.date, value)
    }
    if (sample.size < MIN_COMPARABLE_DAYS) return

    const sorted = [...sample.values()].sort((a, b) => a - b)
    const half = Math.floor(sorted.length / 2)
    const q1 = median(sorted.slice(0, half))
    const q3 = median(sorted.slice(-half))
    const center = median(sorted)
    const margin = Math.max(center / 2, UNITS_PER_KWH)
    const upper = Math.max(q3 + 3 * (q3 - q1), center + margin)
    // Subtracting three IQRs can put the lower fence below zero. Apply the
    // quartile ratio three times instead, rounding to the meter's precision.
    const lower = Math.min(Math.round(q1 * (q1 / q3) ** 3), center - margin)
    for (const [date, value] of sample) {
        if (value < lower || value > upper) {
            flags.set(date, { kind: value < lower ? 'low' : 'high', median: center / UNITS_PER_KWH })
        }
    }
}

/** One meter's entire visible period, before sorting or paging. */
export function dailyOutliers(days: readonly RawMeteringDailyRow[]) {
    const inFlags = new Map<string, DailyOutlier>()
    const outFlags = new Map<string, DailyOutlier>()
    const groups = new Map<number, RawMeteringDailyRow[]>()
    for (const day of days) {
        const key = readingCountGroup(day)
        if (key === null) continue
        const group = groups.get(key) ?? []
        group.push(day)
        groups.set(key, group)
    }
    for (const group of groups.values()) {
        flagDirection(group, 'in_kwh', inFlags)
        flagDirection(group, 'out_kwh', outFlags)
    }
    return { inFlags, outFlags }
}
