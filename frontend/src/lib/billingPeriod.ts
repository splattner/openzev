import { formatMonthName, formatMonthYear, formatUtcIsoDate } from './dates'

export type BillingInterval = 'monthly' | 'quarterly' | 'semi_annual' | 'annual'
export type BillingRange = { from: string; to: string }

const INTERVAL_MONTHS: Record<BillingInterval, number> = {
    monthly: 1,
    quarterly: 3,
    semi_annual: 6,
    annual: 12,
}

// Normalize calendar fields in UTC. setUTCFullYear preserves years below 100.
function monthBoundary(iso: string, offset: number, day: 0 | 1): string {
    const [year, month] = iso.split('-').map(Number)
    const boundary = new Date(0)
    boundary.setUTCFullYear(year, month - 1 + offset, day)
    return formatUtcIsoDate(boundary)
}

export function startOfBillingPeriod(iso: string, interval: BillingInterval): string {
    const monthIndex = Number(iso.slice(5, 7)) - 1
    return monthBoundary(iso, -(monthIndex % INTERVAL_MONTHS[interval]), 1)
}

export function endOfBillingPeriod(start: string, interval: BillingInterval): string {
    return monthBoundary(start, INTERVAL_MONTHS[interval], 0)
}

export function billingPeriodContaining(interval: BillingInterval, iso: string): BillingRange {
    const from = startOfBillingPeriod(iso, interval)
    return { from, to: endOfBillingPeriod(from, interval) }
}

/** The whole period immediately before the one containing the Swiss business date. */
export function getPreviousBillingPeriod(interval: BillingInterval, iso: string): BillingRange {
    return shiftBillingPeriod(startOfBillingPeriod(iso, interval), interval, -1)
}

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/

function isValidIsoDay(iso: string): boolean {
    if (!ISO_DAY.test(iso)) return false
    const [year, month, day] = iso.split('-').map(Number)
    const check = new Date(Date.UTC(year, month - 1, day))
    return check.getUTCFullYear() === year && check.getUTCMonth() === month - 1 && check.getUTCDate() === day
}

/**
 * Any real range from the URL ({from} ≤ {to}, calendar-valid dates), or null.
 * Accepts custom (unaligned) windows; malformed dates (e.g. 2026-02-30) fall back.
 */
export function billingRangeFromParams(
    fromIso: string | null | undefined,
    toIso: string | null | undefined,
): { from: string; to: string } | null {
    if (!fromIso || !toIso || !isValidIsoDay(fromIso) || !isValidIsoDay(toIso)) return null
    if (fromIso > toIso) return null
    return { from: fromIso, to: toIso }
}

/**
 * Invoice-page URL ranges: like `billingRangeFromParams`, but rejected before
 * the community start. Historical invoice periods from an earlier interval
 * may predate today's aligned floor, so the bound is the start, not the floor.
 */
export function invoiceRangeFromParams(
    fromIso: string | null | undefined,
    toIso: string | null | undefined,
    communityStartIso: string | null | undefined,
): { from: string; to: string } | null {
    const range = billingRangeFromParams(fromIso, toIso)
    if (!range || (communityStartIso && range.from < communityStartIso)) return null
    return range
}

/** The current period and up to `count` earlier ones, newest first, starting no earlier than `minFrom`. */
export function recentBillingPeriods(
    interval: BillingInterval,
    current: BillingRange,
    count = 5,
    minFrom?: string | null,
): BillingRange[] {
    const periods = [current]
    for (let i = 0; i < count; i += 1) {
        periods.push(shiftBillingPeriod(periods[periods.length - 1].from, interval, -1))
    }
    return periods.filter((range) => !minFrom || range.from >= minFrom)
}

/** Localized labels for whole-month ranges, including ranges across years. */
export function billingPeriodName(fromIso: string, toIso: string, locale: string): string {
    const month = (date: Date) => formatMonthName(date, { locale, timeZone: 'UTC' })
    const monthYear = (date: Date) => formatMonthYear(date, { locale, timeZone: 'UTC' })
    const from = new Date(`${fromIso}T00:00:00Z`)
    const to = new Date(`${toIso}T00:00:00Z`)
    const name = fromIso.slice(0, 7) === toIso.slice(0, 7)
        ? monthYear(from)
        : fromIso.slice(0, 4) === toIso.slice(0, 4)
            ? `${month(from)} – ${monthYear(to)}`
            : `${monthYear(from)} – ${monthYear(to)}`
    return name.charAt(0).toLocaleUpperCase(locale) + name.slice(1)
}

/** True when {from, to} spans one whole billing period. */
export function isBillingAlignedPeriod(from: string, to: string, interval: BillingInterval): boolean {
    if (!from || !to) return false
    return startOfBillingPeriod(from, interval) === from && endOfBillingPeriod(from, interval) === to
}

export function shiftBillingPeriod(fromIso: string, interval: BillingInterval, periods: number): BillingRange {
    const from = monthBoundary(fromIso, INTERVAL_MONTHS[interval] * periods, 1)
    return { from, to: endOfBillingPeriod(from, interval) }
}

/** Steps to the nearest whole period starting before or after fromIso. */
export function adjacentBillingPeriod(
    fromIso: string,
    interval: BillingInterval,
    direction: -1 | 1,
): BillingRange {
    const containing = billingPeriodContaining(interval, fromIso)
    if (direction === -1 && containing.from < fromIso) return containing
    return shiftBillingPeriod(containing.from, interval, direction)
}

/** Every whole billing period of the given calendar year, in order. */
export function billingPeriodsOfYear(fromIso: string, interval: BillingInterval): BillingRange[] {
    const january = `${fromIso.slice(0, 4)}-01-01`
    return Array.from({ length: 12 / INTERVAL_MONTHS[interval] }, (_, i) => shiftBillingPeriod(january, interval, i))
}

/**
 * The earliest billable aligned period for a community: the first aligned
 * boundary on/after its start date (a mid-period start skips its partial
 * containing period). Mirrors the backend's period_starts rule.
 */
export function firstAlignedBillingPeriod(
    startIso: string | null | undefined,
    interval: BillingInterval,
): { from: string; to: string } | null {
    if (!startIso || !isValidIsoDay(startIso)) return null
    const containing = billingPeriodContaining(interval, startIso)
    return containing.from === startIso ? containing : shiftBillingPeriod(containing.from, interval, 1)
}

/** Whole billing period containing the range's last day. */
export function alignedPeriodEndingWith(range: BillingRange, interval: BillingInterval): BillingRange {
    return billingPeriodContaining(interval, range.to)
}
