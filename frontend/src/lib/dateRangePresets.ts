import { getPreviousBillingPeriod, startOfBillingPeriod, type BillingRange } from './billingPeriod'

export const QUICK_PRESETS = [
    { preset: 'this_month', labelKey: 'thisMonth' },
    { preset: 'last_month', labelKey: 'lastMonth' },
    { preset: 'this_quarter', labelKey: 'thisQuarter' },
    { preset: 'last_quarter', labelKey: 'lastQuarter' },
    { preset: 'this_year', labelKey: 'thisYear' },
    { preset: 'last_year', labelKey: 'lastYear' },
] as const

type QuickRangePreset = typeof QUICK_PRESETS[number]['preset']

/** "This" includes today, while "last" covers the entire previous interval. */
export function quickRangeToDates(preset: QuickRangePreset, today: string): BillingRange {
    switch (preset) {
        case 'this_month': return { from: startOfBillingPeriod(today, 'monthly'), to: today }
        case 'this_quarter': return { from: startOfBillingPeriod(today, 'quarterly'), to: today }
        case 'this_year': return { from: startOfBillingPeriod(today, 'annual'), to: today }
        case 'last_month': return getPreviousBillingPeriod('monthly', today)
        case 'last_quarter': return getPreviousBillingPeriod('quarterly', today)
        case 'last_year': return getPreviousBillingPeriod('annual', today)
    }
}

/** Keep an explicit choice visible even if a New Year moves it outside the usual list. */
export function reportYears(today: string, count: number, selected?: number): number[] {
    const year = Number(today.slice(0, 4))
    const years = Array.from({ length: count }, (_, i) => year - i)
    if (selected !== undefined && !years.includes(selected)) years.push(selected)
    return years
}
