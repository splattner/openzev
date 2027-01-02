import type { TFunction } from 'i18next'
import { formatNumber } from '../../lib/numbers'

export function formatPaybackYears(t: TFunction, value: number): string {
    const years = formatNumber(value, { minDecimals: 1, maxDecimals: 1 })
    // Choose the plural form for the rounded number shown to the reader.
    return t('pages.feasibility.results.years', { count: Number(years), years })
}
