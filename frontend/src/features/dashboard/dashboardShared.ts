import { useMemo } from 'react'
import { formatMeteringBucketLabel } from '../../lib/meteringLabels'
import { useAppSettings } from '../../lib/appSettings'
import { trendPeriod } from '../analysis/consumption'
import { formatNumber } from '../../lib/numbers'
import { formatIsoDate, formatMonthYear } from '../../lib/dates'
import { shiftBillingPeriod, startOfBillingPeriod, type BillingInterval } from '../../lib/billingPeriod'
import type { BillingRange } from '../../lib/useBillingPeriodParams'
import type { HourlyProfileEntry, MembershipParticipant } from '../../types/api'

export function savingsMonth(iso: string) {
    return formatMonthYear(new Date(iso), { timeZone: 'UTC' })
}

export function savingsUnitPrice(price: string) {
    return `${formatNumber(Number(price), { minDecimals: 2, maxDecimals: 5 })} CHF/kWh`
}

export function savingsPeriods(today: string, interval: BillingInterval) {
    const year = Number(today.slice(0, 4)) - 1
    const start = formatIsoDate(startOfBillingPeriod(new Date(today + 'T00:00:00'), interval))
    return {
        previous: shiftBillingPeriod(start, interval, -1),
        year: { from: `${year}-01-01`, to: `${year}-12-31` },
        twelve: trendPeriod(today, today),
    }
}

export type SavingsScope = { userId: number; zevId: string; canManage: boolean; participants: MembershipParticipant[] }

export type DashboardBucket = 'hour' | 'day' | 'month'

/** The billing period the page owns and hands to either body. */
export type DashboardBodyProps = {
    interval: BillingInterval | undefined
    period: BillingRange
    onPeriodChange: (range: BillingRange) => void
    periodReady: boolean
    tab?: 'balance' | 'analysis' | 'savings'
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
