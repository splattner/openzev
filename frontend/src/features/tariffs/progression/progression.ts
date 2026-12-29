import type {
    TariffProgression,
    TariffProgressionFixedFee,
    TariffProgressionIncompleteReason,
    TariffProgressionInterval,
    TariffProgressionRule,
    TariffProgressionSlot,
    TariffProgressionVatMode,
} from '../../../types/api'
import { businessDayStartMs, nextIsoDate } from '../../../lib/dates'
import { parseChf } from '../../../lib/numbers'
import { DAY_MS, dayMs, needsClosingPoint } from '../chartSteps'
import { formatSeason, formatWeekdays } from '../recurrence'
import type { Translate } from '../../../lib/translate'

/** Which of the two values a progression shows. */
export type PriceBasis = 'net' | 'gross'

/** Whether the ZEV has a second, gross value to switch to. */
export function hasGross(vatMode: TariffProgressionVatMode): boolean {
    return vatMode !== 'not_registered'
}

/** The value of a slot (or subtotal) on the chosen basis; gross falls back to net where there is none. */
export function valueOf(item: { net: string, gross: string | null }, basis: PriceBasis): string {
    return basis === 'gross' && item.gross !== null ? item.gross : item.net
}

export type ProgressionPoint = { t: number } & Record<string, number | null>

export type ProgressionChartData = {
    points: ProgressionPoint[]
    /** Stretches whose total is understated or missing, as epoch ms (end exclusive). */
    flagged: Array<{ from: number, to: number }>
}

/**
 * Turn a progression into a step-chart dataset: a point at every interval
 * boundary, `null` for a line that does not exist in that interval (so it
 * breaks instead of implying the old price continued), and a last point at the
 * end so the final step is visible.
 */
export function buildChartData(progression: TariffProgression, basis: PriceBasis): ProgressionChartData {
    const { intervals, lines } = progression
    const keys = lines.map(line => line.key)
    const points: ProgressionPoint[] = []
    const flagged: ProgressionChartData['flagged'] = []

    const valuesOf = (interval: TariffProgressionInterval): Record<string, number | null> => {
        const byLine = new Map(interval.slots.map((slot) => [slot.line, slot]))
        return Object.fromEntries(lines.map((line) => {
            const slot = byLine.get(line.key)
            return [line.key, slot ? parseChf(valueOf(slot, basis)) : null]
        }))
    }

    intervals.forEach((interval) => {
        const previous = points.at(-1)
        const values = valuesOf(interval)
        const start = dayMs(interval.from)
        if (previous && needsClosingPoint(previous.t, start, keys, previous, values)) {
            points.push({ ...previous, t: start - DAY_MS })
        }
        points.push({ t: start, ...values })
        if (interval.slots.length === 0 || interval.missing_categories.length > 0 || interval.incomplete.length > 0) {
            flagged.push({ from: dayMs(interval.from), to: dayMs(interval.to) + DAY_MS })
        }
    })
    const last = points.at(-1)
    const end = dayMs(progression.to)
    if (last && last.t < end) points.push({ ...last, t: end })
    return { points, flagged }
}

/** The interval containing `day`, or `undefined` outside the range. */
export function intervalOn(progression: TariffProgression, day: string): TariffProgressionInterval | undefined {
    return progression.intervals.find((interval) => interval.from <= day && day <= interval.to)
}

/** `day` moved into `[from, to]`. */
export function clampDay(day: string, from: string, to: string): string {
    return day < from ? from : day > to ? to : day
}

/** An interval can span several seasons. The detail table describes just one Swiss day. */
export function slotsOn(progression: TariffProgression, day: string): TariffProgressionSlot[] {
    const slots = intervalOn(progression, day)?.slots
    if (!slots?.length) return []
    const date = new Date(dayMs(day))
    const month = date.getUTCMonth() + 1
    const weekday = (date.getUTCDay() + 6) % 7
    // A window entirely within 02:00–03:00 never occurs on the short Swiss day.
    const shortDay = month === 3 && businessDayStartMs(nextIsoDate(day)) - businessDayStartMs(day) < DAY_MS
    const applicable = new Set(progression.lines.filter(line => line.rules.some(rule =>
        rule.months.includes(month) && rule.weekdays.includes(weekday)
        && (!shortDay || rule.windows.some(({ from, to }) => from > to || from < '02:00' || to > '03:00')),
    )).map(line => line.key))
    return slots.filter(slot => applicable.has(slot.line))
}

const ALL_HOURS = { from: '00:00', to: '24:00' }

function isAllDay(rule: TariffProgressionRule): boolean {
    return rule.windows.length === 1
        && rule.windows[0].from === ALL_HOURS.from
        && rule.windows[0].to === ALL_HOURS.to
}

export function appliesAllHours(rules: TariffProgressionRule[]): boolean {
    return rules.length === 1 && rules[0].months.length === 12 && rules[0].weekdays.length === 7 && isAllDay(rules[0])
}

/**
 * How a line is named: when it applies, from its rules. `Mon–Fri 07:00–20:00`,
 * `Oct–Mar, Sat–Sun`, or "All hours" for a line that always applies.
 */
export function lineLabel(
    rules: TariffProgressionRule[],
    t: Translate,
    dayNames: string[],
    monthNames: string[],
): string {
    if (appliesAllHours(rules)) {
        return t('pages.tariffs.progression.allHours')
    }
    return rules
        .map((rule) => [
            formatSeason(rule.months.join(','), monthNames),
            formatWeekdays(rule.weekdays.join(','), dayNames),
            isAllDay(rule) ? '' : rule.windows.map((window) => `${window.from}–${window.to}`).join(', '),
        ].filter(Boolean).join(' '))
        .map((part) => part || t('pages.tariffs.progression.allHours'))
        .join('; ')
}

export type ProgressionIssue = {
    kind: 'missing' | TariffProgressionIncompleteReason
    /** The category (for `missing`) or tariff name. */
    subject: string
    from: string
    to: string
}

/**
 * What is missing from the totals, merged across consecutive intervals: a
 * category with nothing in force, or a tariff that could not be priced here.
 * An understated total must never read as the real price.
 */
export function progressionIssues(progression: TariffProgression): ProgressionIssue[] {
    const open = new Map<string, ProgressionIssue>()
    const done: ProgressionIssue[] = []
    progression.intervals.forEach((interval) => {
        const present = new Set<string>()
        const found: Array<Pick<ProgressionIssue, 'kind' | 'subject'>> = [
            ...interval.missing_categories.map((category) => ({ kind: 'missing' as const, subject: category })),
            ...interval.incomplete.map((item) => ({ kind: item.reason, subject: item.name })),
        ]
        found.forEach(({ kind, subject }) => {
            const key = `${kind}|${subject}`
            present.add(key)
            const current = open.get(key)
            if (current && nextIsoDate(current.to) === interval.from) current.to = interval.to
            else {
                if (current) done.push(current)
                open.set(key, { kind, subject, from: interval.from, to: interval.to })
            }
        })
        open.forEach((issue, key) => {
            if (!present.has(key)) {
                done.push(issue)
                open.delete(key)
            }
        })
    })
    done.push(...open.values())
    return done.sort((left, right) => (left.from < right.from ? -1 : left.from > right.from ? 1 : 0))
}

export type FeeGroups = { month: TariffProgressionFixedFee[], year: TariffProgressionFixedFee[] }

export function groupFees(fees: TariffProgressionFixedFee[]): FeeGroups {
    return {
        month: fees.filter((fee) => fee.unit === 'month'),
        year: fees.filter((fee) => fee.unit === 'year'),
    }
}

/** The fee row in force on `day`, else the latest one that started before it, else the first. */
export function feeVersionOn(fee: TariffProgressionFixedFee, day: string): TariffProgressionFixedFee['versions'][number] {
    const inForce = fee.versions.find((version) => version.valid_from <= day && (!version.valid_to || version.valid_to >= day))
    if (inForce) return inForce
    const started = fee.versions.filter((version) => version.valid_from <= day)
    return started[started.length - 1] ?? fee.versions[0]
}
