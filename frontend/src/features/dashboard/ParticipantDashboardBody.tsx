import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useQuery } from '@tanstack/react-query'
import { readingErrorKey } from '../../lib/api/errors'
import { useReadingData } from '../../lib/useReadingData'
import { fetchHourlyProfile, fetchMeteringDashboardSummary } from '../../lib/api/metering'
import { queryKeys } from '../../lib/api/queryKeys'
import { formatKwh, formatPercentFigure } from '../../lib/numbers'
import { dashboardKwhFigure, fromZevRate, kwhTick } from '../../lib/dashboardFormatting'
import { useAuth } from '../../lib/auth'
import { selectedCommunityName } from '../../lib/membership'
import { useManagedZev } from '../../lib/managedZev'
import { behindMeterHintKey, useEnergyDataEligibility } from '../../lib/supplementary'
import { PageSkeleton } from '../../components/PageSkeleton'
import { Notice } from '../../components/Notice'
import { StatCard } from '../../components/StatCard'
import { DashboardViews } from './DashboardViews'
import { ConsumptionSplitCard } from '../../components/dashboard/ConsumptionSplitCard'
import { OwnSystemNote } from '../../components/dashboard/OwnSystemNote'
import { EnergyFlowCard } from '../../components/dashboard/EnergyFlowCard'
import { HourlyProfileSection } from '../../components/dashboard/HourlyProfileSection'
import { type DashboardBodyProps, type DashboardBucket, useBucketLabelFormatters, useHourlyProfileRows } from './dashboardShared'
import { ResolutionSelect } from './ResolutionSelect'

export function ParticipantDashboardBody(props: DashboardBodyProps) {
    const { period, periodReady, tab = 'balance' } = props
    const { t } = useTranslation()
    const { user } = useAuth()
    const { entries, selectedZevId, selectedZev } = useManagedZev()
    const energyData = useEnergyDataEligibility()

    const [bucket, setBucket] = useState<DashboardBucket>('day')
    const hasMultipleCommunities = (entries?.length ?? 0) > 1
    const participantZevId = hasMultipleCommunities ? selectedZevId : undefined
    const { formatBucketLabel, formatBucketTooltipLabel } = useBucketLabelFormatters(bucket)

    const summaryQuery = useQuery({
        queryKey: queryKeys.metering.dashboardSummary({
            role: user?.role,
            zevId: selectedZevId,
            participantId: '',
            from: period.from,
            to: period.to,
            bucket,
        }),
        queryFn: () =>
            fetchMeteringDashboardSummary({
                dateFrom: period.from,
                dateTo: period.to,
                bucket,
                zevId: participantZevId,
            }),
        enabled: periodReady && tab === 'balance',
    })
    const hourlyProfileQuery = useQuery({
        queryKey: queryKeys.metering.hourlyProfile(period.from, period.to, selectedZevId || undefined),
        queryFn: () =>
            fetchHourlyProfile({
                dateFrom: period.from,
                dateTo: period.to,
                zevId: participantZevId,
            }),
        enabled: periodReady && tab === 'balance',
    })

    const readingError = readingErrorKey(summaryQuery.error)
    const summary = useReadingData(summaryQuery)
    const currentParticipantId = summary?.summary_kind === 'participant' ? summary.current_participant_id : null
    const highlightParticipantIds = useMemo(() => {
        const ids = (user?.memberships ?? []).flatMap(membership =>
            membership.participants.filter(participant => participant.live).map(participant => participant.id),
        )
        return ids.length ? ids : currentParticipantId ? [currentParticipantId] : []
    }, [user?.memberships, currentParticipantId])
    const scopeName = selectedCommunityName({ selectedZev, entries, selectedZevId })
    const participantTimeline = useMemo(
        () =>
            summary?.summary_kind === 'participant'
                ? summary.timeline.map((entry) => ({
                      ...entry,
                      from_zev_rate: summary.has_behind_meter_generation
                          ? null
                          : fromZevRate(entry.consumed_from_zev_kwh, entry.total_consumed_kwh),
                  }))
                : [],
        [summary],
    )
    const participantFromZev = useMemo(() => {
        if (summary?.summary_kind !== 'participant' || summary.has_behind_meter_generation) return null
        const { consumed_from_zev_kwh, total_consumed_kwh } = summary.totals
        const pct = fromZevRate(consumed_from_zev_kwh, total_consumed_kwh)
        return pct === null ? null : { pct, zevKwh: consumed_from_zev_kwh, totalKwh: total_consumed_kwh }
    }, [summary])
    const profile = useReadingData(hourlyProfileQuery, readingError ? summaryQuery.errorUpdatedAt : undefined)
    const hourlyProfileData = useHourlyProfileRows(profile?.hourly_profile)

    return (
        <DashboardViews
            {...props}
            resolution={<ResolutionSelect value={bucket} onChange={setBucket} />}
        >
            {summaryQuery.isLoading && <PageSkeleton variant="kpiRow" />}
            {readingError ? <Notice tone="warning">{t(readingError)}</Notice> : summaryQuery.isError && (
                <Notice tone="error" onRetry={() => void summaryQuery.refetch()} isRetrying={summaryQuery.isFetching}>
                    {t('pages.dashboard.failedAnalytics')}
                </Notice>
            )}
            {summary && summary.summary_kind === 'participant' && (
                <>
                    <section className="stat-grid stat-grid--wide">
                        <StatCard label={t('pages.dashboard.participantStats.consumedFromZev')} value={dashboardKwhFigure(summary.totals.consumed_from_zev_kwh)} unit="kWh" />
                        <StatCard label={t('pages.dashboard.participantStats.importedFromGrid')} value={dashboardKwhFigure(summary.totals.imported_from_grid_kwh)} unit="kWh" />
                        <StatCard
                            label={t('pages.dashboard.participantStats.totalConsumption')}
                            value={dashboardKwhFigure(summary.totals.total_consumed_kwh)} unit="kWh"
                            hint={summary.has_behind_meter_generation ? t(behindMeterHintKey('own', summary.gross_energy)) : undefined}
                        />
                        <StatCard
                            label={t('pages.dashboard.participantStats.fromZevShare')}
                            value={participantFromZev ? formatPercentFigure(participantFromZev.pct) : null}
                            unit="%"
                            hint={
                                summary.has_behind_meter_generation
                                    ? t(behindMeterHintKey('own', summary.gross_energy))
                                    : participantFromZev
                                      ? t('pages.dashboard.hints.fromZevShare', {
                                            zev: formatKwh(participantFromZev.zevKwh, { maxDecimals: 0 }),
                                            total: formatKwh(participantFromZev.totalKwh, { maxDecimals: 0 }),
                                        })
                                      : undefined
                            }
                        />
                    </section>
                    {summary.zev_has_behind_meter_generation && <p className="muted">{t('behindMeter.zevNote')}</p>}
                    {summary.has_behind_meter_generation && (summary.gross_energy || energyData.canConnect) && (
                        <OwnSystemNote period={period} />
                    )}
                    {summary.zev_participant_stats.length > 0 && summary.current_participant_id && (
                        <EnergyFlowCard
                            totals={summary.zev_totals}
                            participantStats={summary.zev_participant_stats}
                            highlightParticipantIds={highlightParticipantIds}
                            zevName={scopeName}
                        />
                    )}
                    <ConsumptionSplitCard
                        data={participantTimeline}
                        formatBucketLabel={formatBucketLabel}
                        formatBucketTooltipLabel={formatBucketTooltipLabel}
                        kwhTick={kwhTick}
                    />
                </>
            )}
            {!readingError && <HourlyProfileSection query={hourlyProfileQuery} data={hourlyProfileData} />}
        </DashboardViews>
    )
}
