import type { TariffPeriod } from '../../types/api'

/**
 * Store months and weekdays as comma-separated numbers. Blank means unrestricted. Keep month
 * labels in sync with the contract PDF in tariffs/periods.py.
 */

/** 0 = Monday, matching `Date#getDay()` shifted and the backend's mask. */
export const WEEKDAY_KEYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'] as const

export const MONTH_KEYS = [
    'jan', 'feb', 'mar', 'apr', 'may', 'jun',
    'jul', 'aug', 'sep', 'oct', 'nov', 'dec',
] as const

export function parseMonths(raw?: string | null): number[] {
    if (!raw) return []
    return raw
        .split(',')
        .map((part) => Number(part.trim()))
        .filter((month) => Number.isInteger(month) && month >= 1 && month <= 12)
        .sort((left, right) => left - right)
}

/**
 * Contiguous runs of months as `[first, last]` pairs, treating December and
 * January as adjacent — a winter season is one `Oct–Mar` range, not the two
 * ranges a reader would have to piece together themselves.
 *
 * A band covering every month (or none) has no season to name, so returns [].
 */
export function monthRanges(months: number[]): Array<[number, number]> {
    if (months.length === 0 || months.length === 12) return []

    const runs: number[][] = []
    months.forEach((month) => {
        const last = runs[runs.length - 1]
        if (last && month === last[last.length - 1] + 1) last.push(month)
        else runs.push([month])
    })

    if (runs.length > 1 && runs[0][0] === 1 && runs[runs.length - 1].at(-1) === 12) {
        runs[runs.length - 1].push(...runs.shift()!)
    }

    return runs.map((run) => [run[0], run[run.length - 1]] as [number, number])
}

/**
 * `"Oct–Mar"`, or `''` for a band that applies all year.
 *
 * `monthNames` is passed in rather than translated here so this stays a pure
 * function — it is the piece worth testing, and the twelve lookups belong to
 * whichever component is rendering.
 */
export function formatSeason(raw: string | undefined | null, monthNames: string[]): string {
    return monthRanges(parseMonths(raw))
        .map(([first, last]) => (
            first === last
                ? monthNames[first - 1]
                : `${monthNames[first - 1]}\u2013${monthNames[last - 1]}`
        ))
        .join(', ')
}

/**
 * `"Mon–Fri"`, or `''` for a band that applies every day — the weekday half
 * of how the tariff overview PDF names a band (`Mo–Fr, 07:00–21:00`).
 */
export function formatWeekdays(raw: string | undefined | null, dayNames: string[]): string {
    const days = [...new Set((raw ?? '').split(',').map((part) => part.trim()).filter(Boolean).map(Number))]
        .filter((day) => Number.isInteger(day) && day >= 0 && day <= 6)
        .sort((left, right) => left - right)
    if (days.length === 0 || days.length === 7) return ''
    const runs: number[][] = []
    days.forEach((day) => {
        const last = runs[runs.length - 1]
        if (last && day === last[last.length - 1] + 1) last.push(day)
        else runs.push([day])
    })
    return runs
        .map((run) => (run.length === 1 ? dayNames[run[0]] : `${dayNames[run[0]]}\u2013${dayNames[run[run.length - 1]]}`))
        .join(', ')
}

/**
 * Sort key putting year-round bands first, then seasons by the month they
 * start in.
 */
export function seasonSortKey(raw?: string | null): number {
    const ranges = monthRanges(parseMonths(raw))
    return ranges.length === 0 ? -1 : ranges[0][0]
}

const PERIOD_TYPE_ORDER = { flat: 0, high: 1, low: 2, band: 3 }
export type BandSchedule = Pick<TariffPeriod, 'period_type' | 'months' | 'time_from' | 'time_to' | 'weekdays'>

/** Sorts a copy: price history and coverage need the API order. */
export function bandsForDisplay<T extends BandSchedule>(bands: readonly T[]): T[] {
    return [...bands].sort((left, right) =>
        seasonSortKey(left.months) - seasonSortKey(right.months)
        || (left.months ?? '').localeCompare(right.months ?? '')
        || PERIOD_TYPE_ORDER[left.period_type] - PERIOD_TYPE_ORDER[right.period_type]
        || (left.time_from ?? '').localeCompare(right.time_from ?? '')
        || (left.time_to ?? '').localeCompare(right.time_to ?? '')
        || (left.weekdays ?? '').localeCompare(right.weekdays ?? ''))
}

/**
 * Which options a stored mask has selected, for a toggle group.
 *
 * Blank means "no restriction", which is every option — so an unrestricted
 * band shows every chip lit rather than none, and turning one off reads as
 * "not this one" instead of "now only this one".
 */
export function selectedRecurrence(value: string | undefined | null, allValues: number[]): string[] {
    const parsed = (value ?? '').split(',').map((part) => part.trim()).filter(Boolean)
    return parsed.length > 0 ? parsed : allValues.map(String)
}

/** Store all options selected as a blank restriction. Return null to reject an empty selection. */
export function recurrenceValue(next: string[], optionCount: number): string | null {
    if (next.length === 0) return null
    if (next.length >= optionCount) return ''
    return [...next].sort((left, right) => Number(left) - Number(right)).join(',')
}
