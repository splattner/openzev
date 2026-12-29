import { useMemo } from 'react'
import { formatMeteringBucketLabel } from '../../lib/meteringLabels'
import { useAppSettings } from '../../lib/appSettings'
import { trendPeriod } from '../analysis/consumption'
import { formatChfAmount } from '../../lib/numbers'
import { formatMonthYear } from '../../lib/dates'
import { getPreviousBillingPeriod, type BillingInterval, type BillingRange } from '../../lib/billingPeriod'
import type { HourlyProfileEntry, MembershipParticipant } from '../../types/api'

export function savingsMonth(iso: string) {
    return formatMonthYear(new Date(iso), { timeZone: 'UTC' })
}

export function savingsUnitPrice(price: string) {
    const figure = formatChfAmount(price, { maxDecimals: 5 })
    return figure === '—' ? figure : `${figure} CHF/kWh`
}

export function savingsPeriods(today: string, interval: BillingInterval) {
    return {
        previous: getPreviousBillingPeriod(interval, today),
        year: getPreviousBillingPeriod('annual', today),
        twelve: trendPeriod(today, today),
    }
}

export type SavingsScope = { userId: number; zevId: string; canManage: boolean; participants: MembershipParticipant[] }

export type DashboardBucket = 'hour' | 'day' | 'month'

/** The billing period the page owns and hands to either body. */
export type DashboardBodyProps = {
    interval: BillingInterval | undefined
    period: BillingRange
    onPeriodChange: (range: BillingRange, preset?: string) => void
    periodReady: boolean
    tab?: 'balance' | 'analysis' | 'savings' | 'grid-balance'
    gridZevId?: string
    savingsScope?: SavingsScope
}

export function useBucketLabelFormatters(bucket: DashboardBucket) {
    const { settings } = useAppSettings()
    const formatBucketLabel = (value: string) => formatMeteringBucketLabel(value, bucket, settings)
    const formatBucketTooltipLabel = (label: unknown) => formatBucketLabel(String(label ?? ''))
    return { formatBucketLabel, formatBucketTooltipLabel }
}

export function useHourlyProfileRows(hourlyProfile: HourlyProfileEntry[] | null | undefined) {
    return useMemo(
        () => hourlyProfile?.map((entry) => ({ ...entry, label: `${String(entry.hour).padStart(2, '0')}:00` })) ?? [],
        [hourlyProfile],
    )
}
