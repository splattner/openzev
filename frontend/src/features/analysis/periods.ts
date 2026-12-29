import {
    getPreviousBillingPeriod, isBillingAlignedPeriod, shiftBillingPeriod,
    type BillingInterval, type BillingRange,
} from '../../lib/billingPeriod'
import { daysInPeriod, shiftIsoDate } from '../../lib/dates'
import { lastCompleteDays, MAX_DAYS, type ComparisonMode } from './consumption'

const rollingDays = [7, 28, 91]

function calendarUnit({ from, to }: BillingRange) {
    return (['monthly', 'quarterly'] as const).find(unit => isBillingAlignedPeriod(from, to, unit))
}

export function analysisShortcuts(today: string, interval: BillingInterval) {
    const month = getPreviousBillingPeriod('monthly', today)
    const quarter = getPreviousBillingPeriod('quarterly', today)
    const shortcuts = [
        ...rollingDays.map(days => ({ id: String(days), range: lastCompleteDays(today, days) })),
        { id: 'month', range: month },
        { id: 'quarter', range: quarter },
    ]
    if (interval === 'monthly' || interval === 'quarterly') {
        shortcuts.push({ id: 'billing', range: interval === 'monthly' ? month : quarter })
    }
    return shortcuts.filter(({ range }) => daysInPeriod(range.from, range.to) <= MAX_DAYS)
}

export function analysisPeriod(period: BillingRange, today: string, interval: BillingInterval | undefined, params?: URLSearchParams) {
    const { from, to } = period
    const days = daysInPeriod(from, to)
    // Never let a stale shortcut or an implicit 28-day fallback redefine the dates.
    const explicit = !!params && params.get('period_start') === from && params.get('period_end') === to
    const preset = explicit ? params.get('analysis_period') : null
    // A day-count marker keeps fixed-length steps reversible through exact months/quarters.
    const rolling = !explicit || preset === String(days)
    // Keep the arrows reversible if the user steps into the current month.
    const unit = rolling ? undefined : calendarUnit(period)
    const calendar = to < today ? unit : undefined
    const active = unit
        ? preset === 'billing' && unit === interval ? 'billing' : unit === 'monthly' ? 'month' : 'quarter'
        : rollingDays.includes(days) ? String(days) : null
    const requested = params?.get('compare')
    const offerWeeks = !!calendar || days % 7 !== 0
    const compare: ComparisonMode = requested === 'year' ? 'year'
        : offerWeeks && (requested === 'weeks' || (!calendar && requested !== 'previous')) ? 'weeks'
        : 'previous'

    function stepPreset(next: BillingRange) {
        if (active === 'billing') return 'billing'
        // Only a step onto an exact calendar range needs disambiguation.
        return !unit && calendarUnit(next) ? String(days) : undefined
    }

    function step(direction: -1 | 1) {
        if (unit) return shiftBillingPeriod(from, unit, direction)
        if (interval && (!params || days > MAX_DAYS) && isBillingAlignedPeriod(from, to, interval)) {
            return shiftBillingPeriod(from, interval, direction)
        }
        return { from: shiftIsoDate(from, direction * days), to: shiftIsoDate(to, direction * days) }
    }
    return { days, calendar, active, compare, offerWeeks, step, stepPreset }
}
